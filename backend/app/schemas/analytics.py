"""Schemas for health, dashboard KPIs, and workload analytics."""

from typing import Dict, List, Optional
from pydantic import BaseModel

from app.schemas.recommendation import RecommendationHistoryItem


class HealthResponse(BaseModel):
    """Backend and knowledge-base readiness report."""

    status: str  # "healthy" | "degraded"
    chromadb_connected: bool
    collection_name: str
    indexed_records: int
    dataset_available: bool
    dataset_records: int
    llm_provider: str
    llm_model: str
    llm_configured: bool
    message: str


class UtilizationBucket(BaseModel):
    """Histogram bucket for memory utilization percentage."""

    bucket: str
    count: int
    percentage: float


class StateDistributionItem(BaseModel):
    """Job execution state count and share."""

    state: str
    count: int
    percentage: float


class RequestedVsActualPoint(BaseModel):
    """Comparison item between requested memory and actual peak RSS."""

    record_id: str
    partition: str
    state: str
    alloccpus: int
    requested_mb: float
    actual_peak_mb: float
    utilization_percent: float


class PartitionTrendItem(BaseModel):
    """Aggregated memory statistics grouped by partition or resource tier."""

    label: str
    job_count: int
    avg_requested_mb: float
    avg_actual_mb: float
    avg_wastage_mb: float
    avg_utilization_percent: float
    oom_count: int


class DashboardResponse(BaseModel):
    """Real backend-computed dashboard statistics and chart series."""

    data_source: str
    total_historical_jobs: int
    chroma_indexed_jobs: int
    completed_jobs: int
    oom_jobs: int
    failed_jobs: int
    cancelled_jobs: int
    timeout_jobs: int
    avg_memory_utilization_percent: float
    total_memory_wastage_mb: float
    total_memory_wastage_gb: float
    avg_requested_memory_mb: float
    avg_peak_memory_mb: float
    utilization_distribution: List[UtilizationBucket]
    state_distribution: List[StateDistributionItem]
    requested_vs_actual: List[RequestedVsActualPoint]
    partition_trends: List[PartitionTrendItem]
    recent_recommendations: List[RecommendationHistoryItem]


class HeldoutEvaluationMetrics(BaseModel):
    """Parsed evaluation results from existing research output files (if present)."""

    available: bool
    source_file: Optional[str] = None
    note: str
    reference_jobs: Optional[int] = None
    validation_jobs: Optional[int] = None
    top_k: Optional[int] = None
    prediction_method: Optional[str] = None
    semantic_mae_gb: Optional[float] = None
    structured_mae_gb: Optional[float] = None
    baseline_mae_gb: Optional[float] = None
    semantic_rmse_gb: Optional[float] = None
    structured_rmse_gb: Optional[float] = None
    baseline_rmse_gb: Optional[float] = None


class LiveRecommendationComparison(BaseModel):
    """Comparison between user baseline allocations and live HPMO recommendations."""

    available: bool
    total_recommendations: int
    avg_baseline_requested_mb: Optional[float] = None
    avg_hpmo_recommended_mb: Optional[float] = None
    avg_estimated_peak_mb: Optional[float] = None
    total_memory_saved_mb: Optional[float] = None
    avg_savings_percent: Optional[float] = None
    note: str


class AnalyticsResponse(BaseModel):
    """Comprehensive workload analytics payload."""

    knowledge_base_scope: str
    total_kb_jobs: int
    full_csv_jobs: int
    completed_jobs: int
    oom_jobs: int
    oom_rate_percent: float
    under_allocated_jobs: int
    under_allocated_rate_percent: float
    over_allocated_jobs: int
    total_wastage_mb: float
    total_wastage_gb: float
    avg_wastage_per_job_mb: float
    avg_utilization_percent: float
    median_utilization_percent: float
    utilization_distribution: List[UtilizationBucket]
    state_distribution: List[StateDistributionItem]
    cpu_tier_comparison: List[PartitionTrendItem]
    partition_breakdown: List[PartitionTrendItem]
    requested_vs_actual_scatter: List[RequestedVsActualPoint]
    heldout_evaluation: HeldoutEvaluationMetrics
    live_hpmo_comparison: LiveRecommendationComparison
