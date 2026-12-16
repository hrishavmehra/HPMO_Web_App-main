"""Schemas for RAG retrieval, LLM structured output, and memory recommendations."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from app.schemas.job import JobConfigRequest, JobFeatures


ConfidenceLevel = Literal["high", "medium", "low", "insufficient"]


class ConfigGroupStats(BaseModel):
    """Aggregate statistics across identical historical job configurations."""

    total_occurrences: int
    completed_count: int
    oom_count: int
    other_non_completed_count: int
    median_maxrss_mb: Optional[float] = None
    p90_maxrss_mb: Optional[float] = None
    max_maxrss_mb: Optional[float] = None


class RetrievedJobItem(BaseModel):
    """A single retrieved historical job returned by similarity search."""

    record_id: str
    similarity: float = Field(..., ge=0.0, le=1.0)
    features: JobFeatures
    maxrss: Optional[float] = None
    state: str
    config_group_size: int = 1
    config_group_stats: Optional[ConfigGroupStats] = None


class RetrievalSummary(BaseModel):
    """Summary metadata describing the retrieved historical context."""

    total_kb_records: int
    top_k_requested: int
    top_k_returned: int
    unique_configs_in_top_k: int
    completed_count: int
    completed_valid_maxrss_count: int
    oom_count: int
    non_completed_count: int
    avg_similarity: float
    max_similarity: float
    feature_weights: Dict[str, float]


class LLMRecommendationOutput(BaseModel):
    """Strict JSON schema expected from the LLM reasoning stage."""

    recommended_memory_mb: float = Field(..., ge=0)
    estimated_peak_memory_mb: float = Field(..., ge=0)
    safety_margin_percent: float = Field(..., ge=0, le=500)
    confidence: str
    reasoning: str = Field(..., min_length=1)
    supporting_records: List[str] = Field(default_factory=list)
    risk_assessment: str = Field(..., min_length=1)

    @field_validator("confidence")
    @classmethod
    def normalize_confidence(cls, value: str) -> str:
        normalized = value.strip().lower()
        mapping = {
            "high": "high",
            "medium": "medium",
            "moderate": "medium",
            "low": "low",
            "insufficient": "insufficient",
            "none": "insufficient",
        }
        if normalized not in mapping:
            return "low"
        return mapping[normalized]


class RecommendationResponse(BaseModel):
    """Full recommendation payload returned to the frontend and stored in history."""

    recommendation_id: str
    created_at: str
    job_config: JobConfigRequest
    recommended_memory_mb: float
    original_requested_memory_mb: float
    estimated_peak_memory_mb: float
    safety_margin_percent: float
    memory_savings_mb: float
    memory_savings_percent: float
    confidence: ConfidenceLevel
    recommendation_status: Literal[
        "recommended",
        "insufficient_evidence",
        "clamped_to_bounds",
    ]
    reasoning: str
    supporting_records: List[str]
    risk_assessment: str
    retrieval_summary: RetrievalSummary
    retrieved_jobs: List[RetrievedJobItem]
    llm_provider: str
    llm_model: str
    warnings: List[str] = Field(default_factory=list)


class RecommendationHistoryItem(BaseModel):
    """Compact recommendation history summary for dashboard & history views."""

    recommendation_id: str
    created_at: str
    partition: str
    alloccpus: int
    allocgpus: int
    original_requested_memory_mb: float
    estimated_peak_memory_mb: float
    recommended_memory_mb: float
    safety_margin_percent: float
    memory_savings_mb: float
    memory_savings_percent: float
    confidence: ConfidenceLevel
    recommendation_status: str
    llm_model: str
    payload: Optional[RecommendationResponse] = None


class RecommendationListResponse(BaseModel):
    """List of recent recommendation runs."""

    total: int
    items: List[RecommendationHistoryItem]
