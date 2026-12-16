"""FastAPI endpoints for the HPMO platform."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.core.config import Settings, get_settings
from app.schemas.analytics import AnalyticsResponse, DashboardResponse, HealthResponse
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    SignUpRequest,
    UserProfile,
)
from app.schemas.job import HistoricalJobRecord, JobConfigRequest, JobListResponse, PartitionsResponse
from app.schemas.recommendation import RecommendationListResponse, RecommendationResponse
from app.services.analytics_service import AnalyticsService, get_analytics_service
from app.services.auth_store import (
    AuthStore,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    get_auth_store,
)
from app.services.history_store import RecommendationHistoryStore, get_history_store
from app.services.llm_service import LLMService, get_llm_service
from app.services.recommendation_service import RecommendationService, get_recommendation_service
from app.services.vector_store_service import (
    KnowledgeBaseUnavailableError,
    VectorStoreService,
    get_vector_store_service,
)

router = APIRouter(prefix="/api", tags=["HPMO API"])


@router.get("/health", response_model=HealthResponse, summary="Check backend, ChromaDB, and LLM status")
def get_health(
    settings: Settings = Depends(get_settings),
    vector_store_service: VectorStoreService = Depends(get_vector_store_service),
    llm_service: LLMService = Depends(get_llm_service),
) -> HealthResponse:
    """Inspect ChromaDB collection connectivity, dataset presence, and LLM provider readiness."""
    chroma_ok = False
    indexed_records = 0
    chroma_msg = ""
    try:
        indexed_records = vector_store_service.get_indexed_count()
        chroma_ok = True
    except KnowledgeBaseUnavailableError as exc:
        chroma_msg = str(exc)

    csv_path = settings.kb_csv_file
    dataset_ok = csv_path.exists()
    dataset_records = 0
    if dataset_ok:
        try:
            with csv_path.open("r", encoding="utf-8") as fh:
                # Subtract header line
                dataset_records = max(sum(1 for _ in fh) - 1, 0)
        except OSError:
            dataset_ok = False

    llm_ok = llm_service.is_configured()

    if chroma_ok and llm_ok:
        overall = "healthy"
        msg = "ChromaDB knowledge base connected and LLM provider configured."
    elif chroma_ok:
        overall = "degraded"
        msg = "ChromaDB connected, but LLM API key/endpoint is not configured."
    else:
        overall = "degraded"
        msg = chroma_msg or "ChromaDB knowledge base is unavailable."

    return HealthResponse(
        status=overall,
        chromadb_connected=chroma_ok,
        collection_name=settings.chroma_collection_name,
        indexed_records=indexed_records,
        dataset_available=dataset_ok,
        dataset_records=dataset_records,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        llm_configured=llm_ok,
        message=msg,
    )


@router.get("/dashboard", response_model=DashboardResponse, summary="Dashboard KPIs and charts")
def get_dashboard(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> DashboardResponse:
    """Return real historical metrics, distributions, and recent recommendations."""
    return analytics_service.get_dashboard()


@router.get("/partitions", response_model=PartitionsResponse, summary="Available HPC partitions")
def get_partitions(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> PartitionsResponse:
    """Return available HPC cluster partitions discovered from the dataset and ChromaDB."""
    return analytics_service.get_partitions()


@router.get("/jobs", response_model=JobListResponse, summary="Explore historical jobs")
def list_jobs(
    search: Optional[str] = Query(default=None, description="Search by record ID"),
    state: Optional[str] = Query(default=None, description="Filter by execution state"),
    partition: Optional[str] = Query(default=None, description="Filter by partition"),
    min_cpus: Optional[int] = Query(default=None, ge=1, description="Minimum allocated CPUs"),
    max_cpus: Optional[int] = Query(default=None, ge=1, description="Maximum allocated CPUs"),
    min_mem: Optional[float] = Query(default=None, ge=0, description="Minimum requested memory (MB)"),
    max_mem: Optional[float] = Query(default=None, ge=0, description="Maximum requested memory (MB)"),
    page: int = Query(default=1, ge=1, description="1-based page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Records per page"),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> JobListResponse:
    """Search, filter, and paginate historical HPC jobs from the ChromaDB knowledge base."""
    items, total, available_states, available_partitions = analytics_service.query_jobs(
        search=search,
        state=state,
        partition=partition,
        min_cpus=min_cpus,
        max_cpus=max_cpus,
        min_mem=min_mem,
        max_mem=max_mem,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return JobListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=items,
        available_states=available_states,
        available_partitions=available_partitions,
    )


@router.get(
    "/jobs/{record_id}",
    response_model=HistoricalJobRecord,
    summary="Get historical job details",
)
def get_job_detail(
    record_id: str,
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> HistoricalJobRecord:
    """Return full submission features and historical outcomes for a single record ID."""
    record = analytics_service.get_job_detail(record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Historical job record '{record_id}' was not found.",
        )
    return record


@router.post(
    "/recommend",
    response_model=RecommendationResponse,
    summary="Generate RAG + LLM memory recommendation",
)
def create_recommendation(
    payload: JobConfigRequest,
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> RecommendationResponse:
    """Retrieve similar historical HPC jobs via LangChain Chroma and generate LLM memory recommendation."""
    return recommendation_service.recommend(payload)


@router.get(
    "/recommendations",
    response_model=RecommendationListResponse,
    summary="List recent memory recommendations",
)
def list_recommendations(
    limit: int = Query(default=20, ge=1, le=100),
    include_payload: bool = Query(default=False),
    history_store: RecommendationHistoryStore = Depends(get_history_store),
) -> RecommendationListResponse:
    """Return persisted historical recommendation runs."""
    items = history_store.list_recent(limit=limit, include_payload=include_payload)
    total = history_store.count()
    return RecommendationListResponse(total=total, items=items)


@router.get(
    "/recommendations/{recommendation_id}",
    response_model=RecommendationResponse,
    summary="Get a saved recommendation by ID",
)
def get_recommendation_detail(
    recommendation_id: str,
    history_store: RecommendationHistoryStore = Depends(get_history_store),
) -> RecommendationResponse:
    """Retrieve a previously generated recommendation payload."""
    item = history_store.get_by_id(recommendation_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Recommendation '{recommendation_id}' was not found.",
        )
    return item


@router.get("/analytics", response_model=AnalyticsResponse, summary="Workload & evaluation analytics")
def get_analytics(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsResponse:
    """Return utilization, wastage, under-allocation, OOM frequency, and research evaluation metrics."""
    return analytics_service.get_analytics()


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


@router.post(
    "/auth/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new HPMO user account",
)
def sign_up(
    payload: SignUpRequest,
    auth_store: AuthStore = Depends(get_auth_store),
) -> AuthResponse:
    """Register a new user account and issue a bearer session token."""
    try:
        return auth_store.register_user(payload)
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/auth/login",
    response_model=AuthResponse,
    summary="Sign in to an existing HPMO account",
)
def log_in(
    payload: LoginRequest,
    auth_store: AuthStore = Depends(get_auth_store),
) -> AuthResponse:
    """Authenticate with email and password and return a bearer session token."""
    try:
        return auth_store.authenticate_user(payload.email, payload.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


@router.get(
    "/auth/me",
    response_model=UserProfile,
    summary="Get the currently signed-in user",
)
def get_current_user(
    authorization: Optional[str] = Header(default=None),
    auth_store: AuthStore = Depends(get_auth_store),
) -> UserProfile:
    """Validate bearer token and return the active user's profile."""
    token = _extract_bearer_token(authorization)
    user = auth_store.get_user_by_token(token) if token else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required or session expired.",
        )
    return user


@router.post(
    "/auth/logout",
    response_model=LogoutResponse,
    summary="Sign out of the current HPMO session",
)
def log_out(
    authorization: Optional[str] = Header(default=None),
    auth_store: AuthStore = Depends(get_auth_store),
) -> LogoutResponse:
    """Revoke the current bearer session token if provided."""
    token = _extract_bearer_token(authorization)
    if token:
        auth_store.revoke_token(token)
    return LogoutResponse()
