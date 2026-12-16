"""Stage 5: Configurable LLM reasoning service for HPC memory recommendation."""

import json
from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.recommendation import LLMRecommendationOutput

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are HPMO (HPC Memory Optimization AI Architect), an expert High-Performance Computing (HPC) resource optimization advisor.

Your objective is to analyze an incoming Slurm/HPC job configuration alongside Top-K retrieved historical HPC jobs and recommend an optimal memory allocation (in MB) that balances reducing memory wastage against preventing Out-Of-Memory (OOM) failures.

You MUST follow these 12 reasoning principles strictly:
1. Understand the incoming HPC job requirements (CPUs, GPUs, user-requested memory, time limit, partition, and number of steps).
2. Analyze the retrieved historical jobs and their cluster summaries carefully.
3. Compare resource configurations between the incoming job and retrieved records (especially CPU count, GPU usage, requested memory scale, partition, time limit, and step count).
4. Examine historical peak memory utilization (maxrss) across the retrieved jobs.
5. Give strong preference to relevant `completed` jobs that have valid positive `maxrss` measurements.
6. Treat `out_of_memory` records strictly as RISK SIGNALS indicating that the allocated memory was insufficient — NEVER treat an OOM job's requested memory or maxrss as a safe memory target.
7. Do NOT use `failed`, `cancelled`, or `timeout` jobs as successful memory targets; treat them only as cautionary context.
8. Consider the spread, variance, upper tail (e.g., P75/P90/Max of completed jobs), and similarity scores of historical memory observations.
9. Incorporate a justified safety margin above the estimated peak memory based on observed variance, OOM risk signals, and similarity strength.
10. Produce a concrete `recommended_memory_mb` (integer/float in MB). Do NOT simply copy the user's `allocmem` or blindly take a naive mean of all retrieved records.
11. Explain your reasoning clearly using specific retrieved `record_id` values and observed numbers as evidence.
12. Clearly communicate uncertainty when historical evidence is insufficient (e.g., too few completed jobs with valid maxrss, low similarity scores, or high variance/unexplained OOM risk). If evidence is insufficient, set `"confidence": "low"` (or `"insufficient"`) and explicitly state this limitation in `reasoning` and `risk_assessment`.

OUTPUT FORMAT REQUIREMENT:
Respond with ONLY a valid JSON object matching this exact schema (no markdown commentary outside JSON):
{
  "recommended_memory_mb": <number>,
  "estimated_peak_memory_mb": <number>,
  "safety_margin_percent": <number>,
  "confidence": "<high | medium | low | insufficient>",
  "reasoning": "<clear evidence-based explanation referencing retrieved record IDs>",
  "supporting_records": ["<record_id_1>", "<record_id_2>"],
  "risk_assessment": "<assessment of OOM risk, wastage tradeoff, and data uncertainty>"
}
"""


class LLMUnavailableError(RuntimeError):
    """Raised when the configured LLM provider is missing credentials or unreachable."""


class LLMTimeoutError(RuntimeError):
    """Raised when the LLM invocation exceeds the configured timeout."""


class LLMResponseParseError(RuntimeError):
    """Raised when the LLM output cannot be parsed or validated against the schema."""


def extract_json_object(raw_text: str) -> str:
    """Extract the top-level JSON object from an LLM response using string operations (no regex)."""
    if not raw_text or not isinstance(raw_text, str):
        raise LLMResponseParseError("LLM returned an empty response.")

    cleaned = raw_text.strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            stripped = part.strip()
            if stripped.startswith("json"):
                stripped = stripped[4:].strip()
            if stripped.startswith("{") and stripped.endswith("}"):
                return stripped

    start_idx = cleaned.find("{")
    end_idx = cleaned.rfind("}")
    if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
        raise LLMResponseParseError("No JSON object found in LLM response.")

    return cleaned[start_idx : end_idx + 1]


def _stringify_content(content: Any) -> str:
    """Convert LangChain AIMessage.content (str or list of content blocks) to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, str):
                chunks.append(item)
            elif isinstance(item, dict) and "text" in item:
                chunks.append(str(item["text"]))
        return "\n".join(chunks)
    return str(content)


class LLMService:
    """Provider-agnostic LangChain LLM client for HPMO memory recommendations."""

    def __init__(
        self,
        settings: Settings,
        chat_model: Optional[BaseChatModel] = None,
    ) -> None:
        self.settings = settings
        self._chat_model: Optional[BaseChatModel] = chat_model

    def is_configured(self) -> bool:
        """Return True if credentials/endpoint exist for the configured provider."""
        provider = self.settings.llm_provider
        if provider == "google_genai":
            return self.settings.effective_google_api_key is not None
        if provider == "openai":
            return self.settings.effective_openai_api_key is not None
        if provider == "openai_compatible":
            return bool(self.settings.llm_base_url)
        return False

    def _sanitize_error_text(self, raw_message: str) -> str:
        """Redact any configured API keys from exception text before logging or returning."""
        sanitized = raw_message
        for secret in (
            self.settings.effective_llm_api_key,
            self.settings.effective_google_api_key,
            self.settings.effective_openai_api_key,
        ):
            if secret and secret in sanitized:
                sanitized = sanitized.replace(secret, "[REDACTED]")
        return sanitized

    def _build_chat_model(self) -> BaseChatModel:
        if self._chat_model is not None:
            return self._chat_model

        provider = self.settings.llm_provider

        if provider == "google_genai":
            api_key = self.settings.effective_google_api_key
            if not api_key:
                raise LLMUnavailableError(
                    "Google Gemini API key is not configured (set LLM_API_KEY or GOOGLE_API_KEY)."
                )
            from langchain_google_genai import ChatGoogleGenerativeAI

            self._chat_model = ChatGoogleGenerativeAI(
                model=self.settings.llm_model,
                google_api_key=api_key,
                temperature=self.settings.llm_temperature,
                timeout=self.settings.llm_timeout_seconds,
                max_output_tokens=self.settings.llm_max_tokens,
                max_retries=2,
            )
            return self._chat_model

        if provider == "openai":
            api_key = self.settings.effective_openai_api_key
            if not api_key:
                raise LLMUnavailableError(
                    "OpenAI API key is not configured (set LLM_API_KEY or OPENAI_API_KEY)."
                )
            from langchain_openai import ChatOpenAI

            self._chat_model = ChatOpenAI(
                model=self.settings.llm_model,
                api_key=api_key,
                temperature=self.settings.llm_temperature,
                timeout=self.settings.llm_timeout_seconds,
                max_tokens=self.settings.llm_max_tokens,
                max_retries=1,
            )
            return self._chat_model

        if provider == "openai_compatible":
            if not self.settings.llm_base_url:
                raise LLMUnavailableError(
                    "LLM_BASE_URL is required for openai_compatible provider."
                )
            from langchain_openai import ChatOpenAI

            self._chat_model = ChatOpenAI(
                model=self.settings.llm_model,
                api_key=self.settings.effective_openai_api_key or "not-needed",
                base_url=self.settings.llm_base_url,
                temperature=self.settings.llm_temperature,
                timeout=self.settings.llm_timeout_seconds,
                max_tokens=self.settings.llm_max_tokens,
                max_retries=1,
            )
            return self._chat_model

        raise LLMUnavailableError(f"Unsupported LLM provider: {provider}")

    def generate_recommendation(self, context: str) -> LLMRecommendationOutput:
        """Invoke the configured LLM on the constructed context and validate JSON output."""
        model = self._build_chat_model()
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Analyze the following HPC job request and historical evidence, "
                    "then return your structured JSON recommendation.\n\n"
                    f"{context}"
                )
            ),
        ]

        try:
            response = model.invoke(messages)
        except Exception as exc:
            safe_err = self._sanitize_error_text(str(exc))
            err_str = safe_err.upper()
            logger.error(
                "LLM invocation failed",
                extra={
                    "extra_fields": {
                        "provider": self.settings.llm_provider,
                        "model": self.settings.llm_model,
                        "error_type": type(exc).__name__,
                        "error": safe_err[:300],
                    }
                },
            )
            if "DEADLINE_EXCEEDED" in err_str or "TIMEOUT" in err_str or "TIMED OUT" in err_str:
                raise LLMTimeoutError(
                    f"LLM request timed out after {self.settings.llm_timeout_seconds}s."
                ) from exc
            raise LLMUnavailableError(
                f"LLM provider '{self.settings.llm_provider}' ({self.settings.llm_model}) "
                "is currently unavailable. Please verify API credentials/quota and retry."
            ) from exc

        raw_text = _stringify_content(getattr(response, "content", response))
        json_str = extract_json_object(raw_text)

        try:
            parsed = json.loads(json_str, strict=False)
        except json.JSONDecodeError as exc:
            raise LLMResponseParseError(f"Invalid JSON returned by LLM: {exc}") from exc

        try:
            return LLMRecommendationOutput(**parsed)
        except ValidationError as exc:
            raise LLMResponseParseError(
                f"LLM JSON failed schema validation: {exc}"
            ) from exc


def get_llm_service() -> LLMService:
    """Create LLMService using current settings."""
    return LLMService(settings=get_settings())
