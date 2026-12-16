"""SQLite persistence store for generated HPMO memory recommendations."""

import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from app.core.config import Settings, get_settings
from app.schemas.recommendation import RecommendationHistoryItem, RecommendationResponse


class RecommendationHistoryStore:
    """Thread-safe SQLite store for saving and querying past recommendations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recommendations (
                    recommendation_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    partition TEXT NOT NULL,
                    alloccpus INTEGER NOT NULL,
                    allocgpus INTEGER NOT NULL,
                    original_requested_memory_mb REAL NOT NULL,
                    estimated_peak_memory_mb REAL NOT NULL,
                    recommended_memory_mb REAL NOT NULL,
                    safety_margin_percent REAL NOT NULL,
                    memory_savings_mb REAL NOT NULL,
                    memory_savings_percent REAL NOT NULL,
                    confidence TEXT NOT NULL,
                    recommendation_status TEXT NOT NULL,
                    llm_model TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save(self, recommendation: RecommendationResponse) -> None:
        """Persist a completed recommendation record."""
        payload_json = recommendation.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO recommendations (
                    recommendation_id,
                    created_at,
                    partition,
                    alloccpus,
                    allocgpus,
                    original_requested_memory_mb,
                    estimated_peak_memory_mb,
                    recommended_memory_mb,
                    safety_margin_percent,
                    memory_savings_mb,
                    memory_savings_percent,
                    confidence,
                    recommendation_status,
                    llm_model,
                    payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recommendation.recommendation_id,
                    recommendation.created_at,
                    recommendation.job_config.partition,
                    recommendation.job_config.alloccpus,
                    recommendation.job_config.allocgpus,
                    recommendation.original_requested_memory_mb,
                    recommendation.estimated_peak_memory_mb,
                    recommendation.recommended_memory_mb,
                    recommendation.safety_margin_percent,
                    recommendation.memory_savings_mb,
                    recommendation.memory_savings_percent,
                    recommendation.confidence,
                    recommendation.recommendation_status,
                    recommendation.llm_model,
                    payload_json,
                ),
            )
            conn.commit()

    def list_recent(
        self,
        limit: int = 20,
        include_payload: bool = False,
    ) -> List[RecommendationHistoryItem]:
        """Return most recent recommendations ordered newest-first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM recommendations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        items: List[RecommendationHistoryItem] = []
        for row in rows:
            payload = (
                RecommendationResponse.model_validate_json(row["payload_json"])
                if include_payload
                else None
            )
            items.append(
                RecommendationHistoryItem(
                    recommendation_id=row["recommendation_id"],
                    created_at=row["created_at"],
                    partition=row["partition"],
                    alloccpus=row["alloccpus"],
                    allocgpus=row["allocgpus"],
                    original_requested_memory_mb=row["original_requested_memory_mb"],
                    estimated_peak_memory_mb=row["estimated_peak_memory_mb"],
                    recommended_memory_mb=row["recommended_memory_mb"],
                    safety_margin_percent=row["safety_margin_percent"],
                    memory_savings_mb=row["memory_savings_mb"],
                    memory_savings_percent=row["memory_savings_percent"],
                    confidence=row["confidence"],
                    recommendation_status=row["recommendation_status"],
                    llm_model=row["llm_model"],
                    payload=payload,
                )
            )
        return items

    def get_by_id(self, recommendation_id: str) -> Optional[RecommendationResponse]:
        """Fetch a single saved recommendation by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM recommendations WHERE recommendation_id = ?",
                (recommendation_id,),
            ).fetchone()
        if row is None:
            return None
        return RecommendationResponse.model_validate_json(row["payload_json"])

    def count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM recommendations").fetchone()
            return int(row["cnt"]) if row else 0


@lru_cache(maxsize=1)
def get_history_store() -> RecommendationHistoryStore:
    settings: Settings = get_settings()
    return RecommendationHistoryStore(db_path=settings.recommendations_db_file)
