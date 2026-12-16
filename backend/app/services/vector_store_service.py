"""LangChain Chroma vector store integration for HPMO.

Reuses the existing persisted ChromaDB collection (`hpmo_jobs_pilot_1000`)
through `langchain_chroma.Chroma` without creating a separate
`chromadb.PersistentClient()` and without overwriting or re-indexing data.
"""

from functools import lru_cache
from typing import Any, Dict, List, Optional

from langchain_chroma import Chroma

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.services.kb_bootstrap import (
    ensure_chromadb_restored,
    verify_collection_exists_readonly,
)
from app.services.retriever_service import parse_job_features

logger = get_logger(__name__)


class KnowledgeBaseUnavailableError(RuntimeError):
    """Raised when the persisted ChromaDB collection cannot be accessed."""


class VectorStoreService:
    """Read-only wrapper around the single LangChain Chroma vector store."""

    def __init__(self, settings: Settings, vector_store: Optional[Chroma] = None) -> None:
        self.settings = settings
        self._vector_store: Optional[Chroma] = vector_store
        self._cached_records: Optional[List[Dict[str, Any]]] = None

    def _ensure_persist_dir_exists(self) -> None:
        chroma_dir = self.settings.chroma_dir_path
        sqlite_file = chroma_dir / "chroma.sqlite3"
        if (not chroma_dir.exists() or not sqlite_file.exists()) and self.settings.chroma_auto_restore:
            try:
                ensure_chromadb_restored(
                    target_dir=chroma_dir,
                    bundle_path=self.settings.chroma_bundle_file,
                    archive_url=self.settings.chroma_archive_url,
                )
            except Exception as exc:
                raise KnowledgeBaseUnavailableError(
                    f"Failed to restore read-only ChromaDB archive: {exc}"
                ) from exc

        if not chroma_dir.exists() or not sqlite_file.exists():
            raise KnowledgeBaseUnavailableError(
                f"ChromaDB persistence directory not found or uninitialized at '{chroma_dir}'. "
                "Refusing to create an empty collection."
            )

        try:
            verify_collection_exists_readonly(
                sqlite_file=sqlite_file,
                collection_name=self.settings.chroma_collection_name,
            )
        except RuntimeError as exc:
            raise KnowledgeBaseUnavailableError(str(exc)) from exc

    def get_vector_store(self) -> Chroma:
        """Return the single LangChain Chroma instance."""
        if self._vector_store is not None:
            return self._vector_store

        self._ensure_persist_dir_exists()

        try:
            # Reuse the existing collection via LangChain Chroma.
            # embedding_function=None avoids triggering Gemini embedding quota during read/retrieval.
            store = Chroma(
                collection_name=self.settings.chroma_collection_name,
                persist_directory=str(self.settings.chroma_dir_path),
                embedding_function=None,
            )
            count = store._collection.count()
        except Exception as exc:
            logger.error(
                "Failed to connect to ChromaDB via LangChain",
                extra={"extra_fields": {"error": str(exc)}},
            )
            raise KnowledgeBaseUnavailableError(
                f"Unable to connect to ChromaDB collection '{self.settings.chroma_collection_name}': {exc}"
            ) from exc

        if count <= 0:
            raise KnowledgeBaseUnavailableError(
                f"ChromaDB collection '{self.settings.chroma_collection_name}' is empty (0 records). "
                "Expected pre-indexed historical HPC workload records."
            )

        if count < self.settings.chroma_expected_min_records:
            raise KnowledgeBaseUnavailableError(
                f"ChromaDB collection '{self.settings.chroma_collection_name}' has {count} records, "
                f"below expected minimum ({self.settings.chroma_expected_min_records})."
            )

        self._vector_store = store
        logger.info(
            "Connected to existing LangChain Chroma collection",
            extra={
                "extra_fields": {
                    "collection_name": self.settings.chroma_collection_name,
                    "record_count": count,
                    "persist_directory": str(self.settings.chroma_dir_path),
                }
            },
        )
        return self._vector_store

    def get_indexed_count(self) -> int:
        """Return live count of documents in the Chroma collection."""
        store = self.get_vector_store()
        try:
            return int(store._collection.count())
        except Exception as exc:
            raise KnowledgeBaseUnavailableError(
                f"Failed to query ChromaDB collection count: {exc}"
            ) from exc

    def fetch_all_records(self, use_cache: bool = True) -> List[Dict[str, Any]]:
        """Fetch and parse all historical job records from ChromaDB."""
        if use_cache and self._cached_records is not None:
            return self._cached_records

        store = self.get_vector_store()
        try:
            raw = store.get(include=["documents", "metadatas"])
        except Exception as exc:
            raise KnowledgeBaseUnavailableError(
                f"Failed to retrieve records from ChromaDB: {exc}"
            ) from exc

        ids = raw.get("ids") or []
        documents = raw.get("documents") or []
        metadatas = raw.get("metadatas") or []

        parsed_records: List[Dict[str, Any]] = []
        for idx, (doc_id, document, metadata) in enumerate(zip(ids, documents, metadatas)):
            meta = metadata or {}
            record_id = str(meta.get("record_id") or doc_id or f"record_{idx}")
            features = parse_job_features(document or "")

            raw_maxrss = meta.get("maxrss")
            maxrss_val: Optional[float]
            if raw_maxrss is None or str(raw_maxrss).strip().lower() == "missing":
                maxrss_val = None
            else:
                try:
                    candidate = float(raw_maxrss)
                    maxrss_val = candidate if candidate >= 0 else None
                except (TypeError, ValueError):
                    maxrss_val = None

            state_val = str(meta.get("state") or "unknown").strip().lower()

            parsed_records.append(
                {
                    "record_id": record_id,
                    "features": features,
                    "maxrss": maxrss_val,
                    "state": state_val,
                }
            )

        if use_cache:
            self._cached_records = parsed_records

        return parsed_records

    def get_record_by_id(self, record_id: str) -> Optional[Dict[str, Any]]:
        """Look up a single historical record by record_id."""
        records = self.fetch_all_records()
        target = record_id.strip()
        for record in records:
            if record["record_id"] == target:
                return record
        return None

    def clear_cache(self) -> None:
        """Clear in-memory parsed record cache."""
        self._cached_records = None


@lru_cache(maxsize=1)
def get_vector_store_service() -> VectorStoreService:
    """Return singleton VectorStoreService instance."""
    return VectorStoreService(settings=get_settings())
