"""Real workload analytics and dashboard aggregation service."""

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.analytics import (
    AnalyticsResponse,
    DashboardResponse,
    HeldoutEvaluationMetrics,
    LiveRecommendationComparison,
    PartitionTrendItem,
    RequestedVsActualPoint,
    StateDistributionItem,
    UtilizationBucket,
)
from app.schemas.job import HistoricalJobRecord, JobFeatures, PartitionsResponse
from app.services.history_store import RecommendationHistoryStore, get_history_store
from app.services.retriever_service import _compute_percentile
from app.services.vector_store_service import VectorStoreService, get_vector_store_service

logger = get_logger(__name__)


def _to_historical_record(rec: Dict[str, Any]) -> HistoricalJobRecord:
    features = JobFeatures(**rec["features"])
    maxrss = rec.get("maxrss")
    allocmem = features.allocmem
    utilization: Optional[float] = None
    wastage: Optional[float] = None

    if maxrss is not None and allocmem > 0:
        utilization = round((maxrss / allocmem) * 100.0, 2)
        wastage = round(max(allocmem - maxrss, 0.0), 2)

    return HistoricalJobRecord(
        record_id=rec["record_id"],
        features=features,
        maxrss=maxrss,
        state=rec["state"],
        utilization_percent=utilization,
        wastage_mb=wastage,
    )


def _compute_utilization_buckets(records: List[Dict[str, Any]]) -> List[UtilizationBucket]:
    buckets = {
        "<25%": 0,
        "25–50%": 0,
        "50–75%": 0,
        "75–100%": 0,
        ">100% (Over Peak)": 0,
    }
    valid_total = 0

    for rec in records:
        maxrss = rec.get("maxrss")
        allocmem = float(rec["features"]["allocmem"])
        if maxrss is None or allocmem <= 0:
            continue
        valid_total += 1
        util = (float(maxrss) / allocmem) * 100.0
        if util < 25.0:
            buckets["<25%"] += 1
        elif util < 50.0:
            buckets["25–50%"] += 1
        elif util < 75.0:
            buckets["50–75%"] += 1
        elif util <= 100.0:
            buckets["75–100%"] += 1
        else:
            buckets[">100% (Over Peak)"] += 1

    return [
        UtilizationBucket(
            bucket=label,
            count=cnt,
            percentage=round((cnt / valid_total) * 100.0, 2) if valid_total > 0 else 0.0,
        )
        for label, cnt in buckets.items()
    ]


def _compute_state_distribution(records: List[Dict[str, Any]]) -> List[StateDistributionItem]:
    total = len(records)
    counts = Counter(str(r.get("state", "unknown")) for r in records)
    ordered_states = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        StateDistributionItem(
            state=state,
            count=cnt,
            percentage=round((cnt / total) * 100.0, 2) if total > 0 else 0.0,
        )
        for state, cnt in ordered_states
    ]


def _compute_partition_trends(records: List[Dict[str, Any]]) -> List[PartitionTrendItem]:
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        grouped[str(rec["features"]["partition"])].append(rec)

    trends: List[PartitionTrendItem] = []
    for partition, items in grouped.items():
        req_vals = [float(r["features"]["allocmem"]) for r in items]
        actual_vals = [float(r["maxrss"]) for r in items if r.get("maxrss") is not None]
        wastage_vals = [
            max(float(r["features"]["allocmem"]) - float(r["maxrss"]), 0.0)
            for r in items
            if r.get("maxrss") is not None
        ]
        util_vals = [
            (float(r["maxrss"]) / float(r["features"]["allocmem"])) * 100.0
            for r in items
            if r.get("maxrss") is not None and float(r["features"]["allocmem"]) > 0
        ]
        oom_cnt = sum(1 for r in items if r.get("state") == "out_of_memory")

        trends.append(
            PartitionTrendItem(
                label=partition,
                job_count=len(items),
                avg_requested_mb=round(sum(req_vals) / len(req_vals), 2) if req_vals else 0.0,
                avg_actual_mb=round(sum(actual_vals) / len(actual_vals), 2) if actual_vals else 0.0,
                avg_wastage_mb=round(sum(wastage_vals) / len(wastage_vals), 2) if wastage_vals else 0.0,
                avg_utilization_percent=round(sum(util_vals) / len(util_vals), 2) if util_vals else 0.0,
                oom_count=oom_cnt,
            )
        )

    trends.sort(key=lambda t: (-t.job_count, t.label))
    return trends


def _compute_cpu_tier_comparison(records: List[Dict[str, Any]]) -> List[PartitionTrendItem]:
    tiers = ["1–2 CPUs", "3–8 CPUs", "9–32 CPUs", "33+ CPUs"]
    grouped: Dict[str, List[Dict[str, Any]]] = {t: [] for t in tiers}

    for rec in records:
        cpus = float(rec["features"]["alloccpus"])
        if cpus <= 2:
            grouped["1–2 CPUs"].append(rec)
        elif cpus <= 8:
            grouped["3–8 CPUs"].append(rec)
        elif cpus <= 32:
            grouped["9–32 CPUs"].append(rec)
        else:
            grouped["33+ CPUs"].append(rec)

    result: List[PartitionTrendItem] = []
    for tier in tiers:
        items = grouped[tier]
        if not items:
            continue
        req_vals = [float(r["features"]["allocmem"]) for r in items]
        actual_vals = [float(r["maxrss"]) for r in items if r.get("maxrss") is not None]
        wastage_vals = [
            max(float(r["features"]["allocmem"]) - float(r["maxrss"]), 0.0)
            for r in items
            if r.get("maxrss") is not None
        ]
        util_vals = [
            (float(r["maxrss"]) / float(r["features"]["allocmem"])) * 100.0
            for r in items
            if r.get("maxrss") is not None and float(r["features"]["allocmem"]) > 0
        ]
        oom_cnt = sum(1 for r in items if r.get("state") == "out_of_memory")
        result.append(
            PartitionTrendItem(
                label=tier,
                job_count=len(items),
                avg_requested_mb=round(sum(req_vals) / len(req_vals), 2),
                avg_actual_mb=round(sum(actual_vals) / len(actual_vals), 2) if actual_vals else 0.0,
                avg_wastage_mb=round(sum(wastage_vals) / len(wastage_vals), 2) if wastage_vals else 0.0,
                avg_utilization_percent=round(sum(util_vals) / len(util_vals), 2) if util_vals else 0.0,
                oom_count=oom_cnt,
            )
        )
    return result


def _sample_requested_vs_actual(
    records: List[Dict[str, Any]],
    max_points: int = 80,
) -> List[RequestedVsActualPoint]:
    valid = [r for r in records if r.get("maxrss") is not None and float(r["features"]["allocmem"]) > 0]
    if not valid:
        return []

    step = max(1, len(valid) // max_points)
    sampled = valid[::step][:max_points]
    points: List[RequestedVsActualPoint] = []
    for rec in sampled:
        req = float(rec["features"]["allocmem"])
        actual = float(rec["maxrss"])
        points.append(
            RequestedVsActualPoint(
                record_id=rec["record_id"],
                partition=str(rec["features"]["partition"]),
                state=str(rec["state"]),
                alloccpus=int(rec["features"]["alloccpus"]),
                requested_mb=round(req, 2),
                actual_peak_mb=round(actual, 2),
                utilization_percent=round((actual / req) * 100.0, 2),
            )
        )
    return points


def parse_heldout_evaluation(results_file: Path) -> HeldoutEvaluationMetrics:
    """Parse existing heldout_validation_results.txt using Python string ops (no regex)."""
    if not results_file.exists():
        return HeldoutEvaluationMetrics(
            available=False,
            note="Held-out validation results file not found.",
        )

    try:
        lines = results_file.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return HeldoutEvaluationMetrics(
            available=False,
            note=f"Unable to read held-out validation results: {exc}",
        )

    data: Dict[str, Any] = {}
    section = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == "PER-JOB RESULTS":
            break
        if stripped in ("MAE:", "RMSE:"):
            section = stripped[:-1]
            continue
        if ":" not in stripped:
            continue

        key, raw_val = stripped.split(":", 1)
        key = key.strip()
        val = raw_val.strip()

        if key == "Reference jobs":
            data["reference_jobs"] = int(val)
        elif key == "Validation jobs":
            data["validation_jobs"] = int(val)
        elif key == "Top-K":
            data["top_k"] = int(val)
        elif key == "Prediction method":
            data["prediction_method"] = val
        elif section in ("MAE", "RMSE") and key in (
            "Semantic Retrieval",
            "Structured Retrieval",
            "Global Median",
        ):
            num_val = float(val.replace("GB", "").strip())
            prefix = "semantic" if "Semantic" in key else ("structured" if "Structured" in key else "baseline")
            metric = section.lower()
            data[f"{prefix}_{metric}_gb"] = round(num_val, 4)

    return HeldoutEvaluationMetrics(
        available=bool(data),
        source_file=results_file.name,
        note=(
            "Actual historical pilot evaluation from existing research output "
            "(80 reference vs 20 held-out jobs using derived peak proxy)."
        ),
        **data,
    )


class AnalyticsService:
    """Builds dashboard, partition, job exploration, and analytics payloads from real data."""

    def __init__(
        self,
        settings: Settings,
        vector_store_service: VectorStoreService,
        history_store: RecommendationHistoryStore,
    ) -> None:
        self.settings = settings
        self.vector_store_service = vector_store_service
        self.history_store = history_store

    def get_partitions(self) -> PartitionsResponse:
        """Return partitions from ChromaDB and the processed dataset CSV."""
        counts: Counter = Counter()

        # Always include ChromaDB partitions
        records = self.vector_store_service.fetch_all_records()
        for rec in records:
            counts[str(rec["features"]["partition"])] += 1

        # Enrich with full processed KB CSV partitions if file is accessible
        csv_path = self.settings.kb_csv_file
        if csv_path.exists():
            try:
                df = pd.read_csv(csv_path, usecols=["partition"])
                csv_counts = df["partition"].dropna().astype(str).str.strip().str.lower().value_counts()
                counts = Counter({k: int(v) for k, v in csv_counts.items()})
            except Exception as exc:
                logger.warning(
                    "Could not read CSV partitions; falling back to ChromaDB partitions",
                    extra={"extra_fields": {"error": str(exc)}},
                )

        ordered = sorted(counts.keys(), key=lambda p: (-counts[p], p))
        return PartitionsResponse(partitions=ordered, source_counts=dict(counts))

    def get_dashboard(self) -> DashboardResponse:
        """Compute dashboard metrics strictly from live ChromaDB records and saved recommendations."""
        records = self.vector_store_service.fetch_all_records()
        total = len(records)

        state_counts = Counter(str(r.get("state", "unknown")) for r in records)
        req_vals = [float(r["features"]["allocmem"]) for r in records]
        peak_vals = [float(r["maxrss"]) for r in records if r.get("maxrss") is not None]
        util_vals = [
            (float(r["maxrss"]) / float(r["features"]["allocmem"])) * 100.0
            for r in records
            if r.get("maxrss") is not None and float(r["features"]["allocmem"]) > 0
        ]
        wastage_vals = [
            max(float(r["features"]["allocmem"]) - float(r["maxrss"]), 0.0)
            for r in records
            if r.get("maxrss") is not None
        ]

        total_wastage_mb = round(sum(wastage_vals), 2)
        recent_recs = self.history_store.list_recent(limit=8, include_payload=False)

        return DashboardResponse(
            data_source=f"ChromaDB collection '{self.settings.chroma_collection_name}'",
            total_historical_jobs=total,
            chroma_indexed_jobs=total,
            completed_jobs=state_counts.get("completed", 0),
            oom_jobs=state_counts.get("out_of_memory", 0),
            failed_jobs=state_counts.get("failed", 0),
            cancelled_jobs=state_counts.get("cancelled", 0),
            timeout_jobs=state_counts.get("timeout", 0),
            avg_memory_utilization_percent=round(sum(util_vals) / len(util_vals), 2) if util_vals else 0.0,
            total_memory_wastage_mb=total_wastage_mb,
            total_memory_wastage_gb=round(total_wastage_mb / 1024.0, 2),
            avg_requested_memory_mb=round(sum(req_vals) / len(req_vals), 2) if req_vals else 0.0,
            avg_peak_memory_mb=round(sum(peak_vals) / len(peak_vals), 2) if peak_vals else 0.0,
            utilization_distribution=_compute_utilization_buckets(records),
            state_distribution=_compute_state_distribution(records),
            requested_vs_actual=_sample_requested_vs_actual(records, max_points=60),
            partition_trends=_compute_partition_trends(records),
            recent_recommendations=recent_recs,
        )

    def _load_full_csv_records_if_available(self) -> Optional[List[Dict[str, Any]]]:
        csv_path = self.settings.kb_csv_file
        if not csv_path.exists():
            return None
        try:
            df = pd.read_csv(csv_path)
            required = {"alloccpus", "allocgpus", "allocmem", "timelimit", "partition", "nsteps", "maxrss", "state"}
            if not required.issubset(df.columns):
                return None
            out: List[Dict[str, Any]] = []
            for idx, row in df.iterrows():
                maxrss_val = float(row["maxrss"]) if pd.notna(row["maxrss"]) else None
                out.append(
                    {
                        "record_id": f"hpmo_kb_{idx:05d}",
                        "features": {
                            "alloccpus": float(row["alloccpus"]),
                            "allocgpus": float(row["allocgpus"]),
                            "allocmem": float(row["allocmem"]),
                            "timelimit": float(row["timelimit"]),
                            "partition": str(row["partition"]).strip().lower(),
                            "nsteps": float(row["nsteps"]),
                        },
                        "maxrss": maxrss_val,
                        "state": str(row["state"]).strip().lower(),
                    }
                )
            return out
        except Exception as exc:
            logger.warning(
                "Failed loading full CSV for extended analytics",
                extra={"extra_fields": {"error": str(exc)}},
            )
            return None

    def get_analytics(self) -> AnalyticsResponse:
        """Compute deep workload analytics across the historical knowledge base."""
        chroma_records = self.vector_store_service.fetch_all_records()
        full_records = self._load_full_csv_records_if_available()
        active_records = full_records if full_records else chroma_records
        scope = (
            f"Full Processed Knowledge Base CSV ({len(full_records):,} jobs; "
            f"{len(chroma_records):,} indexed in ChromaDB)"
            if full_records
            else f"ChromaDB Collection '{self.settings.chroma_collection_name}' ({len(chroma_records):,} jobs)"
        )

        total = len(active_records)
        completed = sum(1 for r in active_records if r.get("state") == "completed")
        oom_jobs = sum(1 for r in active_records if r.get("state") == "out_of_memory")

        under_allocated = sum(
            1
            for r in active_records
            if r.get("state") == "out_of_memory"
            or (r.get("maxrss") is not None and float(r["maxrss"]) > float(r["features"]["allocmem"]))
        )
        over_allocated = sum(
            1
            for r in active_records
            if r.get("maxrss") is not None and float(r["maxrss"]) < float(r["features"]["allocmem"])
        )

        wastage_vals = [
            max(float(r["features"]["allocmem"]) - float(r["maxrss"]), 0.0)
            for r in active_records
            if r.get("maxrss") is not None
        ]
        util_vals = sorted(
            (float(r["maxrss"]) / float(r["features"]["allocmem"])) * 100.0
            for r in active_records
            if r.get("maxrss") is not None and float(r["features"]["allocmem"]) > 0
        )

        total_wastage_mb = round(sum(wastage_vals), 2)
        heldout = parse_heldout_evaluation(self.settings.heldout_results_file)

        saved_recs = self.history_store.list_recent(limit=500, include_payload=False)
        if saved_recs:
            avg_base = round(sum(r.original_requested_memory_mb for r in saved_recs) / len(saved_recs), 2)
            avg_hpmo = round(sum(r.recommended_memory_mb for r in saved_recs) / len(saved_recs), 2)
            avg_peak = round(sum(r.estimated_peak_memory_mb for r in saved_recs) / len(saved_recs), 2)
            total_saved = round(sum(r.memory_savings_mb for r in saved_recs), 2)
            avg_sav_pct = round(sum(r.memory_savings_percent for r in saved_recs) / len(saved_recs), 2)
            live_cmp = LiveRecommendationComparison(
                available=True,
                total_recommendations=len(saved_recs),
                avg_baseline_requested_mb=avg_base,
                avg_hpmo_recommended_mb=avg_hpmo,
                avg_estimated_peak_mb=avg_peak,
                total_memory_saved_mb=total_saved,
                avg_savings_percent=avg_sav_pct,
                note=f"Aggregated from {len(saved_recs)} live HPMO recommendation session(s).",
            )
        else:
            live_cmp = LiveRecommendationComparison(
                available=False,
                total_recommendations=0,
                note="No live HPMO recommendations generated yet. Submit a job configuration to populate baseline vs HPMO comparison.",
            )

        return AnalyticsResponse(
            knowledge_base_scope=scope,
            total_kb_jobs=len(chroma_records),
            full_csv_jobs=len(full_records) if full_records else len(chroma_records),
            completed_jobs=completed,
            oom_jobs=oom_jobs,
            oom_rate_percent=round((oom_jobs / total) * 100.0, 2) if total > 0 else 0.0,
            under_allocated_jobs=under_allocated,
            under_allocated_rate_percent=round((under_allocated / total) * 100.0, 2) if total > 0 else 0.0,
            over_allocated_jobs=over_allocated,
            total_wastage_mb=total_wastage_mb,
            total_wastage_gb=round(total_wastage_mb / 1024.0, 2),
            avg_wastage_per_job_mb=round(total_wastage_mb / len(wastage_vals), 2) if wastage_vals else 0.0,
            avg_utilization_percent=round(sum(util_vals) / len(util_vals), 2) if util_vals else 0.0,
            median_utilization_percent=_compute_percentile(util_vals, 50.0) or 0.0,
            utilization_distribution=_compute_utilization_buckets(active_records),
            state_distribution=_compute_state_distribution(active_records),
            cpu_tier_comparison=_compute_cpu_tier_comparison(active_records),
            partition_breakdown=_compute_partition_trends(active_records),
            requested_vs_actual_scatter=_sample_requested_vs_actual(active_records, max_points=100),
            heldout_evaluation=heldout,
            live_hpmo_comparison=live_cmp,
        )

    def query_jobs(
        self,
        search: Optional[str] = None,
        state: Optional[str] = None,
        partition: Optional[str] = None,
        min_cpus: Optional[int] = None,
        max_cpus: Optional[int] = None,
        min_mem: Optional[float] = None,
        max_mem: Optional[float] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[HistoricalJobRecord], int, List[str], List[str]]:
        """Filter and paginate historical jobs stored in ChromaDB."""
        records = self.vector_store_service.fetch_all_records()

        available_states = sorted({str(r["state"]) for r in records})
        available_partitions = sorted({str(r["features"]["partition"]) for r in records})

        search_term = search.strip().lower() if search else None
        state_filter = state.strip().lower() if state else None
        part_filter = partition.strip().lower() if partition else None

        filtered: List[Dict[str, Any]] = []
        for rec in records:
            f = rec["features"]
            if search_term and search_term not in rec["record_id"].lower():
                continue
            if state_filter and rec["state"].lower() != state_filter:
                continue
            if part_filter and str(f["partition"]).lower() != part_filter:
                continue
            if min_cpus is not None and float(f["alloccpus"]) < min_cpus:
                continue
            if max_cpus is not None and float(f["alloccpus"]) > max_cpus:
                continue
            if min_mem is not None and float(f["allocmem"]) < min_mem:
                continue
            if max_mem is not None and float(f["allocmem"]) > max_mem:
                continue
            filtered.append(rec)

        total = len(filtered)
        start = (page - 1) * page_size
        end = start + page_size
        page_items = [_to_historical_record(r) for r in filtered[start:end]]

        return page_items, total, available_states, available_partitions

    def get_job_detail(self, record_id: str) -> Optional[HistoricalJobRecord]:
        rec = self.vector_store_service.get_record_by_id(record_id)
        if rec is None:
            return None
        return _to_historical_record(rec)


def get_analytics_service() -> AnalyticsService:
    return AnalyticsService(
        settings=get_settings(),
        vector_store_service=get_vector_store_service(),
        history_store=get_history_store(),
    )
