"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Minor Project root (backend/app/core/config.py -> ../../..)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = PROJECT_ROOT / "backend"

# Load project .env first; fall back (without overriding) to research .env if present
_primary_env = PROJECT_ROOT / ".env"
if _primary_env.exists():
    load_dotenv(_primary_env, override=False)

_research_env = PROJECT_ROOT.parent / "HPMO" / "Gen AI Exp" / ".env"
if _research_env.exists():
    load_dotenv(_research_env, override=False)


class Settings(BaseSettings):
    """Typed, validated configuration for the HPMO backend."""

    model_config = SettingsConfigDict(
        env_file=str(_primary_env),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # Application
    app_name: str = "HPMO – HPC Memory Optimization Platform"
    app_version: str = "1.0.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    port: Optional[int] = Field(default=None)
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    frontend_url: Optional[str] = Field(default=None)
    cors_origin_regex: Optional[str] = Field(default=None)

    # LLM Configuration
    llm_provider: str = Field(default="google_genai")
    llm_model: str = Field(default="gemini-3.5-flash-lite")
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    llm_timeout_seconds: int = Field(default=45, ge=5, le=300)
    llm_max_tokens: int = Field(default=2500, ge=256, le=8192)
    llm_base_url: Optional[str] = Field(default=None)

    llm_api_key: Optional[str] = Field(default=None)
    google_api_key: Optional[str] = Field(default=None)
    google_api_key_1: Optional[str] = Field(default=None)
    openai_api_key: Optional[str] = Field(default=None)

    # ChromaDB & Knowledge Base Paths
    chroma_collection_name: str = Field(default="hpmo_jobs_pilot_1000")
    collection_name: Optional[str] = Field(default=None)
    chroma_persist_directory: str = Field(
        default="./backend/data/chroma_db"
    )
    chroma_auto_restore: bool = Field(default=False)
    chroma_bundle_path: str = Field(
        default="./backend/data/knowledge_base/chroma_db_bundle.tar.gz"
    )
    chroma_archive_url: Optional[str] = Field(default=None)
    chroma_expected_min_records: int = Field(default=1, ge=1)

    knowledge_base_csv_path: str = Field(
        default="./backend/data/knowledge_base/hpmo_processed_knowledge_base.csv"
    )
    validation_csv_path: str = Field(
        default="./backend/data/knowledge_base/hpmo_processed_validation_data.csv"
    )
    heldout_results_path: str = Field(
        default="./backend/data/knowledge_base/heldout_validation_results.txt"
    )

    # Retrieval Settings
    top_k: int = Field(default=20, ge=1, le=100)
    max_records_per_config: int = Field(default=3, ge=1, le=20)

    # Feature Weights
    weight_allocmem: float = Field(default=0.35, ge=0.0, le=1.0)
    weight_alloccpus: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_timelimit: float = Field(default=0.15, ge=0.0, le=1.0)
    weight_partition: float = Field(default=0.10, ge=0.0, le=1.0)
    weight_allocgpus: float = Field(default=0.05, ge=0.0, le=1.0)
    weight_nsteps: float = Field(default=0.05, ge=0.0, le=1.0)

    # Recommendation Guardrails
    min_recommended_memory_mb: int = Field(default=128, ge=1)
    max_recommended_memory_mb: int = Field(default=2097152, ge=1024)
    min_completed_evidence: int = Field(default=3, ge=1, le=20)
    min_similarity_threshold: float = Field(default=0.35, ge=0.0, le=1.0)

    # Persistent Recommendation History DB
    recommendations_db_path: str = Field(
        default="./backend/data/recommendations_history.sqlite3"
    )

    @field_validator("llm_provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"google_genai", "openai", "openai_compatible"}
        if normalized not in allowed:
            raise ValueError(
                f"Unsupported LLM_PROVIDER '{value}'. Must be one of {sorted(allowed)}."
            )
        return normalized

    @model_validator(mode="after")
    def apply_cloud_aliases(self) -> "Settings":
        """Support COLLECTION_NAME and PORT aliases without breaking direct Settings kwargs."""
        if self.collection_name and self.collection_name.strip():
            # Apply COLLECTION_NAME when CHROMA_COLLECTION_NAME was left at default
            if (
                "chroma_collection_name" not in self.model_fields_set
                or self.chroma_collection_name == "hpmo_jobs_pilot_1000"
            ):
                self.chroma_collection_name = self.collection_name.strip()
        if self.port is not None and "api_port" not in self.model_fields_set:
            self.api_port = self.port
        return self

    @staticmethod
    def _clean_secret(candidate: Optional[str]) -> Optional[str]:
        if (
            candidate
            and candidate.strip()
            and "your_" not in candidate.lower()
            and not candidate.strip().lower().startswith("replace_")
        ):
            return candidate.strip()
        return None

    @property
    def effective_llm_api_key(self) -> Optional[str]:
        """Return generic LLM_API_KEY if configured."""
        return self._clean_secret(self.llm_api_key)

    @property
    def effective_google_api_key(self) -> Optional[str]:
        """Preserve compatibility with GOOGLE_API_KEY, GOOGLE_API_KEY_1, and LLM_API_KEY."""
        for candidate in (self.google_api_key, self.google_api_key_1, self.llm_api_key):
            cleaned = self._clean_secret(candidate)
            if cleaned is not None:
                return cleaned
        return None

    @property
    def effective_openai_api_key(self) -> Optional[str]:
        """Preserve compatibility with OPENAI_API_KEY and LLM_API_KEY."""
        for candidate in (self.openai_api_key, self.llm_api_key):
            cleaned = self._clean_secret(candidate)
            if cleaned is not None:
                return cleaned
        return None

    @property
    def cors_origins_list(self) -> List[str]:
        origins: List[str] = []
        for raw in self.cors_origins.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
        if self.frontend_url:
            for raw in self.frontend_url.split(","):
                cleaned = raw.strip().rstrip("/")
                if cleaned and cleaned not in origins:
                    origins.append(cleaned)
        return origins

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return (PROJECT_ROOT / path).resolve()

    @property
    def chroma_dir_path(self) -> Path:
        return self.resolve_path(self.chroma_persist_directory)

    @property
    def chroma_bundle_file(self) -> Path:
        return self.resolve_path(self.chroma_bundle_path)

    @property
    def kb_csv_file(self) -> Path:
        return self.resolve_path(self.knowledge_base_csv_path)

    @property
    def validation_csv_file(self) -> Path:
        return self.resolve_path(self.validation_csv_path)

    @property
    def heldout_results_file(self) -> Path:
        return self.resolve_path(self.heldout_results_path)

    @property
    def recommendations_db_file(self) -> Path:
        return self.resolve_path(self.recommendations_db_path)

    def get_feature_weights(self) -> Dict[str, float]:
        """Return normalized feature weights summing to 1.0."""
        raw = {
            "allocmem": self.weight_allocmem,
            "alloccpus": self.weight_alloccpus,
            "timelimit": self.weight_timelimit,
            "partition": self.weight_partition,
            "allocgpus": self.weight_allocgpus,
            "nsteps": self.weight_nsteps,
        }
        total = sum(raw.values())
        if total <= 0:
            raise ValueError("Feature similarity weights must sum to a positive value.")
        return {key: val / total for key, val in raw.items()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
