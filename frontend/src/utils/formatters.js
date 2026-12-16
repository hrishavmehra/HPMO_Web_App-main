export function formatMb(mb) {
  if (mb === null || mb === undefined || Number.isNaN(Number(mb))) return 'N/A';
  const num = Number(mb);
  return `${num.toLocaleString(undefined, { maximumFractionDigits: 0 })} MB`;
}

export function formatGbFromMb(mb) {
  if (mb === null || mb === undefined || Number.isNaN(Number(mb))) return 'N/A';
  const gb = Number(mb) / 1024;
  return `${gb.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} GB`;
}

export function formatDuration(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return 'N/A';
  const s = Number(seconds);
  if (s < 3600) return `${Math.round(s / 60)}m`;
  const hours = s / 3600;
  if (hours < 24) return `${hours.toFixed(1)}h`;
  return `${(hours / 24).toFixed(1)}d`;
}

export function formatPercent(val, digits = 1) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  return `${Number(val).toFixed(digits)}%`;
}

export function formatTimestamp(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function stateLabel(state) {
  const s = String(state || 'unknown').toLowerCase();
  if (s === 'out_of_memory') return 'Out of Memory';
  return s.charAt(0).toUpperCase() + s.slice(1);
}
