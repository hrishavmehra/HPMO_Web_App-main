/**
 * Production-ready API client for the HPMO FastAPI backend.
 * Uses VITE_API_BASE_URL in cloud deployments (e.g. Vercel -> Render)
 * and falls back to relative `/api/...` paths for local Vite dev / Nginx proxy.
 */

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
export const API_DOCS_URL = API_BASE ? `${API_BASE}/docs` : '/docs';

const DEFAULT_TIMEOUT_MS = 75000;
const RECOMMEND_TIMEOUT_MS = 95000;
const COLD_START_HINT_DELAY_MS = 4500;
const GET_RETRY_DELAY_MS = 3000;

const statusListeners = new Set();
let activeRequests = 0;
let wakingUpState = false;

function emitStatus() {
  for (const listener of statusListeners) {
    try {
      listener({ wakingUp: wakingUpState, pendingRequests: activeRequests });
    } catch (_err) {
      // Ignore subscriber callback errors
    }
  }
}

export function subscribeBackendStatus(listener) {
  statusListeners.add(listener);
  listener({ wakingUp: wakingUpState, pendingRequests: activeRequests });
  return () => {
    statusListeners.delete(listener);
  };
}

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'unknown_error', detail = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const AUTH_TOKEN_STORAGE_KEY = 'hpmo_auth_token';

export function getStoredAuthToken() {
  try {
    return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) || '';
  } catch (_err) {
    return '';
  }
}

export function setStoredAuthToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
  } catch (_err) {
    // Ignore storage unavailability
  }
}

async function executeFetch(
  path,
  { method = 'GET', body = null, headers = {}, timeoutMs = DEFAULT_TIMEOUT_MS } = {}
) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        ...headers,
      },
      body: body !== null ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const contentType = response.headers.get('content-type') || '';
    const isJson = contentType.includes('application/json');
    const data = isJson ? await response.json() : await response.text();

    if (!response.ok) {
      const errorCode = (isJson && data?.error) || `http_${response.status}`;
      const detail = isJson ? data?.detail : data;
      const message =
        typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
          ? detail.map((d) => `${(d.loc || []).join('.')}: ${d.msg}`).join('; ')
          : `Request failed with status ${response.status}`;
      throw new ApiError(message, {
        status: response.status,
        code: errorCode,
        detail,
      });
    }

    return data;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err.name === 'AbortError') {
      throw new ApiError(
        'Request timed out while waiting for the HPMO backend. If the free-tier server was asleep, please retry in a few seconds.',
        {
          status: 504,
          code: 'client_timeout',
        }
      );
    }
    throw new ApiError(
      'Unable to reach the HPMO backend server. The service may be waking up from sleep or temporarily unavailable.',
      {
        status: 0,
        code: 'network_error',
      }
    );
  } finally {
    clearTimeout(timer);
  }
}

async function requestJson(
  path,
  { method = 'GET', body = null, headers = {}, timeoutMs = DEFAULT_TIMEOUT_MS } = {}
) {
  activeRequests += 1;
  const coldStartTimer = setTimeout(() => {
    if (activeRequests > 0) {
      wakingUpState = true;
      emitStatus();
    }
  }, COLD_START_HINT_DELAY_MS);

  try {
    const maxAttempts = method === 'GET' ? 2 : 1;
    let lastError = null;

    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
      try {
        const result = await executeFetch(path, { method, body, headers, timeoutMs });
        wakingUpState = false;
        return result;
      } catch (err) {
        lastError = err;
        const isTransientColdStart =
          err instanceof ApiError &&
          (err.code === 'network_error' || err.status === 502 || err.status === 503);
        // Do not retry structured application-level 503 errors (e.g. knowledge_base_unavailable / llm_unavailable)
        const isBackendPayloadError =
          err instanceof ApiError &&
          (err.code === 'knowledge_base_unavailable' || err.code === 'llm_unavailable');

        if (attempt < maxAttempts && isTransientColdStart && !isBackendPayloadError) {
          wakingUpState = true;
          emitStatus();
          await sleep(GET_RETRY_DELAY_MS);
          continue;
        }
        throw err;
      }
    }

    throw lastError;
  } finally {
    clearTimeout(coldStartTimer);
    activeRequests = Math.max(0, activeRequests - 1);
    if (activeRequests === 0) {
      wakingUpState = false;
    }
    emitStatus();
  }
}

export const hpmoApi = {
  getHealth: () => requestJson('/api/health'),
  getDashboard: () => requestJson('/api/dashboard'),
  getPartitions: () => requestJson('/api/partitions'),
  getAnalytics: () => requestJson('/api/analytics'),
  getJobs: (params = {}) => {
    const searchParams = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== '') {
        searchParams.set(key, String(val));
      }
    });
    const qs = searchParams.toString();
    return requestJson(`/api/jobs${qs ? `?${qs}` : ''}`);
  },
  getJobDetail: (recordId) => requestJson(`/api/jobs/${encodeURIComponent(recordId)}`),
  createRecommendation: (jobConfig) =>
    requestJson('/api/recommend', {
      method: 'POST',
      body: jobConfig,
      timeoutMs: RECOMMEND_TIMEOUT_MS,
    }),
  getRecommendations: (limit = 20) => requestJson(`/api/recommendations?limit=${limit}`),
  getRecommendationDetail: (recommendationId) =>
    requestJson(`/api/recommendations/${encodeURIComponent(recommendationId)}`),
  signUp: (payload) =>
    requestJson('/api/auth/signup', {
      method: 'POST',
      body: payload,
    }),
  logIn: (payload) =>
    requestJson('/api/auth/login', {
      method: 'POST',
      body: payload,
    }),
  getCurrentUser: (token) =>
    requestJson('/api/auth/me', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }),
  logOut: (token) =>
    requestJson('/api/auth/logout', {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }),
};
