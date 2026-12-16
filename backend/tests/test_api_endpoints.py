"""Integration tests for FastAPI endpoints, mocked LLM responses, and failure modes."""

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services.analytics_service import AnalyticsService, get_analytics_service
from app.services.history_store import get_history_store
from app.services.llm_service import LLMService, get_llm_service
from app.services.recommendation_service import RecommendationService, get_recommendation_service
from app.services.vector_store_service import (
    KnowledgeBaseUnavailableError,
    VectorStoreService,
    get_vector_store_service,
)
from tests.conftest import FakeLangChainChroma


class MockSuccessChatModel:
    """Mock LangChain ChatModel returning valid structured JSON without calling external APIs."""

    def invoke(self, _messages):
        payload = {
            "recommended_memory_mb": 22500,
            "estimated_peak_memory_mb": 18750,
            "safety_margin_percent": 20.0,
            "confidence": "high",
            "reasoning": (
                "Completed matches hpmo_kb_00009 and hpmo_kb_00010 peaked near 18,750 MB; "
                "one OOM event (hpmo_kb_00000) occurred at 33,500 MB and is treated as a tail risk signal."
            ),
            "supporting_records": ["hpmo_kb_00009", "hpmo_kb_00010", "hpmo_kb_00000"],
            "risk_assessment": "20% safety buffer reduces wastage by ~29.7% while guarding typical peak usage.",
        }
        return SimpleNamespace(content=json.dumps(payload))


class MockFailingChatModel:
    """Mock ChatModel simulating an unavailable external LLM API."""

    def invoke(self, _messages):
        raise ConnectionError("429 RESOURCE_EXHAUSTED: Upstream LLM quota exceeded")


class MockTimeoutChatModel:
    """Mock ChatModel simulating an upstream LLM timeout."""

    def invoke(self, _messages):
        raise TimeoutError("504 DEADLINE_EXCEEDED: Model request timed out")


def _build_test_client(test_settings, sample_chroma_records, temp_history_store, chat_model):
    app = create_app()
    fake_store = FakeLangChainChroma(sample_chroma_records)
    vs_service = VectorStoreService(settings=test_settings, vector_store=fake_store)
    llm_service = LLMService(settings=test_settings, chat_model=chat_model)
    analytics_service = AnalyticsService(
        settings=test_settings,
        vector_store_service=vs_service,
        history_store=temp_history_store,
    )
    rec_service = RecommendationService(
        settings=test_settings,
        vector_store_service=vs_service,
        llm_service=llm_service,
        history_store=temp_history_store,
    )

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_vector_store_service] = lambda: vs_service
    app.dependency_overrides[get_llm_service] = lambda: llm_service
    app.dependency_overrides[get_history_store] = lambda: temp_history_store
    app.dependency_overrides[get_analytics_service] = lambda: analytics_service
    app.dependency_overrides[get_recommendation_service] = lambda: rec_service
    return TestClient(app)


def test_api_health_dashboard_partitions_jobs_analytics_and_recommend(
    test_settings, sample_chroma_records, temp_history_store
):
    client = _build_test_client(
        test_settings, sample_chroma_records, temp_history_store, MockSuccessChatModel()
    )

    # 1. Health
    health = client.get("/api/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "healthy"
    assert h_json["chromadb_connected"] is True
    assert h_json["indexed_records"] == 14

    # 2. Partitions
    parts = client.get("/api/partitions")
    assert parts.status_code == 200
    assert set(parts.json()["partitions"]) == {"htc", "hpc", "gpu"}

    # 3. Dashboard
    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    d_json = dash.json()
    assert d_json["total_historical_jobs"] == 14
    assert d_json["completed_jobs"] == 12
    assert d_json["oom_jobs"] == 1

    # 4. Jobs filtering & pagination & detail
    jobs = client.get("/api/jobs?state=out_of_memory&page=1&page_size=10")
    assert jobs.status_code == 200
    j_json = jobs.json()
    assert j_json["total"] == 1
    assert j_json["items"][0]["record_id"] == "hpmo_kb_00000"

    detail = client.get("/api/jobs/hpmo_kb_00010")
    assert detail.status_code == 200
    assert detail.json()["features"]["allocmem"] == 40000.0

    missing_detail = client.get("/api/jobs/does_not_exist")
    assert missing_detail.status_code == 404

    # 5. Recommendation POST + persisted history GET
    rec_resp = client.post(
        "/api/recommend",
        json={
            "alloccpus": 4,
            "allocgpus": 0,
            "allocmem": 32000,
            "timelimit": 432000,
            "partition": "htc",
            "nsteps": 1,
        },
    )
    assert rec_resp.status_code == 200
    r_json = rec_resp.json()
    assert r_json["recommended_memory_mb"] == 22500.0
    assert r_json["memory_savings_mb"] == 9500.0
    assert r_json["confidence"] == "high"
    assert len(r_json["retrieved_jobs"]) == 5

    history_resp = client.get("/api/recommendations")
    assert history_resp.status_code == 200
    assert history_resp.json()["total"] == 1

    detail_rec = client.get(f"/api/recommendations/{r_json['recommendation_id']}")
    assert detail_rec.status_code == 200
    assert detail_rec.json()["recommendation_id"] == r_json["recommendation_id"]

    # 6. Analytics (includes heldout evaluation & live HPMO comparison)
    analytics = client.get("/api/analytics")
    assert analytics.status_code == 200
    a_json = analytics.json()
    assert a_json["heldout_evaluation"]["available"] is True
    assert a_json["live_hpmo_comparison"]["available"] is True
    assert a_json["live_hpmo_comparison"]["total_recommendations"] == 1


def test_api_recommend_validation_error(test_settings, sample_chroma_records, temp_history_store):
    client = _build_test_client(
        test_settings, sample_chroma_records, temp_history_store, MockSuccessChatModel()
    )
    bad = client.post(
        "/api/recommend",
        json={
            "alloccpus": -2,
            "allocgpus": 0,
            "allocmem": 0,
            "timelimit": 10,
            "partition": "",
            "nsteps": 0,
        },
    )
    assert bad.status_code == 422
    assert bad.json()["error"] == "validation_error"


def test_api_handles_llm_unavailable_and_timeout(
    test_settings, sample_chroma_records, temp_history_store
):
    payload = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }

    client_unavailable = _build_test_client(
        test_settings, sample_chroma_records, temp_history_store, MockFailingChatModel()
    )
    resp_unavail = client_unavailable.post("/api/recommend", json=payload)
    assert resp_unavail.status_code == 503
    assert resp_unavail.json()["error"] == "llm_unavailable"

    client_timeout = _build_test_client(
        test_settings, sample_chroma_records, temp_history_store, MockTimeoutChatModel()
    )
    resp_timeout = client_timeout.post("/api/recommend", json=payload)
    assert resp_timeout.status_code == 504
    assert resp_timeout.json()["error"] == "llm_timeout"


def test_api_handles_chromadb_unavailable(tmp_path, temp_history_store):
    broken_settings = get_settings.__wrapped__() if hasattr(get_settings, "__wrapped__") else None
    from app.core.config import Settings

    settings = Settings(
        google_api_key="test-key",
        chroma_persist_directory=str(tmp_path / "missing_chroma_dir"),
        knowledge_base_csv_path=str(tmp_path / "missing.csv"),
        recommendations_db_path=str(tmp_path / "history.sqlite3"),
    )

    app = create_app()
    vs_service = VectorStoreService(settings=settings)
    llm_service = LLMService(settings=settings, chat_model=MockSuccessChatModel())
    analytics_service = AnalyticsService(
        settings=settings,
        vector_store_service=vs_service,
        history_store=temp_history_store,
    )
    rec_service = RecommendationService(
        settings=settings,
        vector_store_service=vs_service,
        llm_service=llm_service,
        history_store=temp_history_store,
    )

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_vector_store_service] = lambda: vs_service
    app.dependency_overrides[get_llm_service] = lambda: llm_service
    app.dependency_overrides[get_analytics_service] = lambda: analytics_service
    app.dependency_overrides[get_recommendation_service] = lambda: rec_service

    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["chromadb_connected"] is False

    dash = client.get("/api/dashboard")
    assert dash.status_code == 503
    assert dash.json()["error"] == "knowledge_base_unavailable"

    rec = client.post(
        "/api/recommend",
        json={
            "alloccpus": 4,
            "allocgpus": 0,
            "allocmem": 32000,
            "timelimit": 432000,
            "partition": "htc",
            "nsteps": 1,
        },
    )
    assert rec.status_code == 503
    assert rec.json()["error"] == "knowledge_base_unavailable"
