"""Tests for cloud deployment readiness: /health, env aliases, KB restore, and secret redaction."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.kb_bootstrap import ensure_chromadb_restored, verify_collection_exists_readonly
from app.services.llm_service import LLMService, LLMUnavailableError
from app.services.vector_store_service import KnowledgeBaseUnavailableError, VectorStoreService
from tests.conftest import FakeLangChainChroma


def test_settings_support_cloud_env_aliases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    for key in (
        "GOOGLE_API_KEY",
        "GOOGLE_API_KEY_1",
        "OPENAI_API_KEY",
        "LLM_API_KEY",
        "CHROMA_COLLECTION_NAME",
        "COLLECTION_NAME",
        "API_PORT",
        "PORT",
        "FRONTEND_URL",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("LLM_API_KEY", "cloud-secret-key-123")
    monkeypatch.setenv("COLLECTION_NAME", "custom_collection")
    monkeypatch.setenv("FRONTEND_URL", "https://hpmo-frontend.vercel.app/")
    monkeypatch.setenv("PORT", "10000")

    settings = Settings(
        _env_file=None,
        llm_provider="google_genai",
        chroma_persist_directory=str(tmp_path / "chroma"),
        recommendations_db_path=str(tmp_path / "hist.sqlite3"),
    )
    assert settings.effective_google_api_key == "cloud-secret-key-123"
    assert settings.chroma_collection_name == "custom_collection"
    assert settings.api_port == 10000
    assert "https://hpmo-frontend.vercel.app" in settings.cors_origins_list


def test_chromadb_bundle_restore_and_readonly_collection_guard(tmp_path: Path):
    repo_root = Path(__file__).resolve().parents[2]
    bundle_path = repo_root / "backend" / "data" / "knowledge_base" / "chroma_db_bundle.tar.gz"
    assert bundle_path.exists(), "Packaged ChromaDB bundle must exist in backend/data/knowledge_base/"

    target_dir = tmp_path / "restored_chroma_db"
    restored = ensure_chromadb_restored(target_dir=target_dir, bundle_path=bundle_path)
    assert restored is True
    assert (target_dir / "chroma.sqlite3").exists()

    # Second call should be a no-op (never overwrites existing DB)
    restored_again = ensure_chromadb_restored(target_dir=target_dir, bundle_path=bundle_path)
    assert restored_again is False

    # Valid collection passes read-only verification and connects via LangChain Chroma
    verify_collection_exists_readonly(target_dir / "chroma.sqlite3", "hpmo_jobs_pilot_1000")

    settings = Settings(
        chroma_collection_name="hpmo_jobs_pilot_1000",
        chroma_persist_directory=str(target_dir),
        chroma_expected_min_records=1000,
        recommendations_db_path=str(tmp_path / "hist.sqlite3"),
    )
    vs = VectorStoreService(settings=settings)
    assert vs.get_indexed_count() == 1000

    # Wrong collection name must fail BEFORE creating an empty collection
    bad_settings = Settings(
        chroma_collection_name="nonexistent_collection",
        chroma_persist_directory=str(target_dir),
        recommendations_db_path=str(tmp_path / "hist.sqlite3"),
    )
    bad_vs = VectorStoreService(settings=bad_settings)
    with pytest.raises(KnowledgeBaseUnavailableError):
        bad_vs.get_indexed_count()

    # Confirm nonexistent_collection was NOT silently inserted into chroma.sqlite3
    with pytest.raises(RuntimeError):
        verify_collection_exists_readonly(target_dir / "chroma.sqlite3", "nonexistent_collection")


def test_llm_service_redacts_api_keys_in_errors(test_settings: Settings):
    secret = "super-secret-api-key-999"
    settings = Settings(
        llm_provider="google_genai",
        llm_api_key=secret,
        chroma_persist_directory=test_settings.chroma_persist_directory,
        recommendations_db_path=test_settings.recommendations_db_path,
    )

    class FailingKeyEchoModel:
        def invoke(self, _messages):
            raise RuntimeError(f"Request failed with key={secret}")

    service = LLMService(settings=settings, chat_model=FailingKeyEchoModel())
    with pytest.raises(LLMUnavailableError) as exc_info:
        service.generate_recommendation("test context")
    assert secret not in str(exc_info.value)


def test_root_health_and_unhandled_exception_json(test_settings, sample_chroma_records):
    app = create_app()
    fake_store = FakeLangChainChroma(sample_chroma_records)
    vs_service = VectorStoreService(settings=test_settings, vector_store=fake_store)

    from app.core.config import get_settings
    from app.services.llm_service import get_llm_service
    from app.services.vector_store_service import get_vector_store_service

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_vector_store_service] = lambda: vs_service
    app.dependency_overrides[get_llm_service] = lambda: LLMService(settings=test_settings)

    @app.get("/_test_boom")
    def boom():
        raise RuntimeError("sensitive internal trace")

    client = TestClient(app, raise_server_exceptions=False)
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"
    assert health_resp.json()["indexed_records"] == 14

    boom_resp = client.get("/_test_boom")
    assert boom_resp.status_code == 500
    assert boom_resp.json()["error"] == "internal_server_error"
    assert "sensitive internal trace" not in boom_resp.text
