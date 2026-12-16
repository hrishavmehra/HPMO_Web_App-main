"""Shared pytest fixtures for HPMO backend tests."""

import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.services.history_store import RecommendationHistoryStore  # noqa: E402


class FakeChromaCollection:
    """In-memory mock of the underlying Chroma collection."""

    def __init__(self, records: List[Dict[str, Any]]) -> None:
        self._records = records

    def count(self) -> int:
        return len(self._records)


class FakeLangChainChroma:
    """In-memory mock of langchain_chroma.Chroma supporting `.get()` and `._collection.count()`."""

    def __init__(self, records: List[Dict[str, Any]]) -> None:
        self._records = records
        self._collection = FakeChromaCollection(records)

    def get(self, include=None):
        return {
            "ids": [r["record_id"] for r in self._records],
            "documents": [r["document"] for r in self._records],
            "metadatas": [
                {
                    "record_id": r["record_id"],
                    "maxrss": r["maxrss"],
                    "state": r["state"],
                }
                for r in self._records
            ],
        }


def make_doc(cpus, gpus, mem, timelimit, partition, nsteps) -> str:
    return (
        f"CPUs Requested: {cpus}\n"
        f"GPUs Requested: {gpus}\n"
        f"Memory Requested: {mem} MB\n"
        f"Time Limit: {timelimit} seconds\n"
        f"Partition: {partition}\n"
        f"Number of Steps: {nsteps}"
    )


@pytest.fixture
def sample_chroma_records() -> List[Dict[str, Any]]:
    """Deterministic historical records including duplicate configs and OOM signals."""
    records: List[Dict[str, Any]] = []
    # 10 identical jobs matching a 4-CPU, 32GB HTC config (with 1 OOM + 9 completed)
    for i in range(10):
        records.append(
            {
                "record_id": f"hpmo_kb_{i:05d}",
                "document": make_doc(4, 0, 32000.0, 432000, "htc", 1),
                "maxrss": 33500.0 if i == 0 else 12000.0 + i * 750.0,
                "state": "out_of_memory" if i == 0 else "completed",
            }
        )
    # Distinct nearby HTC jobs
    records.append(
        {
            "record_id": "hpmo_kb_00010",
            "document": make_doc(4, 0, 40000.0, 432000, "htc", 1),
            "maxrss": 18500.0,
            "state": "completed",
        }
    )
    records.append(
        {
            "record_id": "hpmo_kb_00011",
            "document": make_doc(8, 0, 32000.0, 432000, "htc", 1),
            "maxrss": 21000.0,
            "state": "completed",
        }
    )
    records.append(
        {
            "record_id": "hpmo_kb_00012",
            "document": make_doc(20, 0, 72000.0, 86400, "hpc", 1),
            "maxrss": 41000.0,
            "state": "completed",
        }
    )
    records.append(
        {
            "record_id": "hpmo_kb_00013",
            "document": make_doc(8, 1, 64000.0, 172800, "gpu", 2),
            "maxrss": 29000.0,
            "state": "failed",
        }
    )
    return records


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Isolated Settings instance using temp directories and no real API calls."""
    chroma_dir = tmp_path / "chroma_db"
    chroma_dir.mkdir(parents=True, exist_ok=True)
    (chroma_dir / "chroma.sqlite3").write_bytes(b"sqlite-placeholder")

    csv_path = tmp_path / "kb.csv"
    csv_path.write_text(
        "alloccpus,allocgpus,allocmem,timelimit,partition,nsteps,maxrss,state\n"
        "4,0,32000.0,432000,htc,1,15000.0,completed\n"
        "20,0,72000.0,86400,hpc,1,41000.0,completed\n"
        "8,1,64000.0,172800,gpu,2,29000.0,out_of_memory\n",
        encoding="utf-8",
    )

    heldout_path = tmp_path / "heldout.txt"
    heldout_path.write_text(
        "HPMO HELD-OUT VALIDATION RESULTS\n"
        "Reference jobs: 80\n"
        "Validation jobs: 20\n"
        "Top-K: 5\n"
        "Prediction method: Median of top-5 retrieved outcomes\n\n"
        "MAE:\n"
        "Semantic Retrieval:   259.7583 GB\n"
        "Structured Retrieval: 261.4933 GB\n"
        "Global Median:        271.9459 GB\n\n"
        "RMSE:\n"
        "Semantic Retrieval:   1111.7820 GB\n"
        "Structured Retrieval: 1119.2786 GB\n"
        "Global Median:        1118.5885 GB\n",
        encoding="utf-8",
    )

    return Settings(
        google_api_key="test-key-mocked",
        chroma_persist_directory=str(chroma_dir),
        knowledge_base_csv_path=str(csv_path),
        heldout_results_path=str(heldout_path),
        recommendations_db_path=str(tmp_path / "history.sqlite3"),
        top_k=5,
        max_records_per_config=2,
    )


@pytest.fixture
def temp_history_store(tmp_path: Path) -> RecommendationHistoryStore:
    return RecommendationHistoryStore(db_path=tmp_path / "recommendations.sqlite3")
