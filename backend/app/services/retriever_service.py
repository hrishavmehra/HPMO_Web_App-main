"""Structured feature parsing, similarity calculation, and diversity-aware Top-K retrieval.

Implements Stage 2 (strict separation of submission-time features and outcomes)
and Stage 3 (local structured similarity without regex and without calling external
embedding APIs).
"""

import math
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.job import JobFeatures
from app.schemas.recommendation import (
    ConfigGroupStats,
    RetrievalSummary,
    RetrievedJobItem,
)

DEFAULT_WEIGHTS: Dict[str, float] = {
    "allocmem": 0.35,
    "alloccpus": 0.30,
    "timelimit": 0.15,
    "partition": 0.10,
    "allocgpus": 0.05,
    "nsteps": 0.05,
}

LABEL_MAPPING: Dict[str, str] = {
    "CPUs Requested": "alloccpus",
    "GPUs Requested": "allocgpus",
    "Memory Requested": "allocmem",
    "Time Limit": "timelimit",
    "Partition": "partition",
    "Number of Steps": "nsteps",
}


def parse_job_features(document: str) -> Dict[str, Any]:
    """Extract the six submission-time job features using Python string operations only.

    No regular expressions are used, preserving compatibility with the existing
    research implementation in `src/retriever.py`.
    """
    if not document or not isinstance(document, str):
        raise ValueError("Document content must be a non-empty string.")

    features: Dict[str, Any] = {}

    for line in document.splitlines():
        if ":" not in line:
            continue

        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()

        if label not in LABEL_MAPPING:
            continue

        feature = LABEL_MAPPING[label]
        value = value.replace("MB", "").replace("seconds", "").strip()

        if feature == "partition":
            cleaned_partition = value.lower()
            if not cleaned_partition:
                raise ValueError("Empty partition value in job document.")
            features[feature] = cleaned_partition
        else:
            parsed_num = float(value)
            if not math.isfinite(parsed_num):
                raise ValueError(f"Non-finite value for feature '{feature}': {value}")
            features[feature] = parsed_num

    missing = set(LABEL_MAPPING.values()) - set(features.keys())
    if missing:
        raise ValueError(f"Incomplete job features found. Missing: {sorted(missing)}")

    return features


def normalize_weights(weights: Optional[Dict[str, float]]) -> Dict[str, float]:
    """Return normalized similarity weights across all six submission features."""
    base = dict(DEFAULT_WEIGHTS)
    if weights:
        for key, value in weights.items():
            if key in base:
                base[key] = float(value)

    total = sum(base.values())
    if total <= 0:
        raise ValueError("Feature weights must sum to a positive value.")

    return {key: val / total for key, val in base.items()}


def calculate_similarity(
    query: Dict[str, Any],
    candidate: Dict[str, Any],
    weights: Optional[Dict[str, float]] = None,
) -> float:
    """Calculate normalized weighted similarity in [0.0, 1.0] using submission-time features only."""
    active_weights = normalize_weights(weights)
    total_distance = 0.0

    for feature, weight in active_weights.items():
        if feature not in query or feature not in candidate:
            raise ValueError(f"Missing feature '{feature}' during similarity calculation.")

        query_value = query[feature]
        candidate_value = candidate[feature]

        if feature == "partition":
            distance = (
                0.0
                if str(query_value).strip().lower() == str(candidate_value).strip().lower()
                else 1.0
            )
        else:
            q_num = float(query_value)
            c_num = float(candidate_value)
            denominator = max(abs(q_num), abs(c_num), 1.0)
            distance = abs(q_num - c_num) / denominator

        total_distance += weight * distance

    similarity = 1.0 - total_distance
    return round(max(0.0, min(1.0, similarity)), 6)


def _config_signature(features: Dict[str, Any]) -> Tuple[float, float, float, float, str, float]:
    """Canonical key for grouping identical submission-time job configurations."""
    return (
        float(features["alloccpus"]),
        float(features["allocgpus"]),
        float(features["allocmem"]),
        float(features["timelimit"]),
        str(features["partition"]).strip().lower(),
        float(features["nsteps"]),
    )


def _compute_percentile(sorted_values: List[float], percentile: float) -> Optional[float]:
    if not sorted_values:
        return None
    pos = (len(sorted_values) - 1) * (percentile / 100.0)
    lower = math.floor(pos)
    upper = math.ceil(pos)
    if lower == upper:
        return round(sorted_values[lower], 2)
    interpolated = sorted_values[lower] * (upper - pos) + sorted_values[upper] * (pos - lower)
    return round(interpolated, 2)


def _build_group_stats(records: List[Dict[str, Any]]) -> ConfigGroupStats:
    completed_vals = sorted(
        float(r["maxrss"])
        for r in records
        if r.get("state") == "completed"
        and r.get("maxrss") is not None
        and math.isfinite(float(r["maxrss"]))
        and float(r["maxrss"]) > 0
    )
    completed_count = sum(1 for r in records if r.get("state") == "completed")
    oom_count = sum(1 for r in records if r.get("state") == "out_of_memory")
    other_count = len(records) - completed_count - oom_count

    return ConfigGroupStats(
        total_occurrences=len(records),
        completed_count=completed_count,
        oom_count=oom_count,
        other_non_completed_count=other_count,
        median_maxrss_mb=_compute_percentile(completed_vals, 50.0),
        p90_maxrss_mb=_compute_percentile(completed_vals, 90.0),
        max_maxrss_mb=round(completed_vals[-1], 2) if completed_vals else None,
    )


def _order_group_representatives(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Order records within an identical-config bucket to surface diverse, informative outcomes.

    Ensures:
    1. Highest valid completed maxrss (upper-tail safe memory target)
    2. Out-of-memory signal (if present in the bucket)
    3. Median completed maxrss (typical memory footprint)
    4. Remaining completed jobs (descending maxrss), followed by other non-completed jobs.
    """
    completed_valid = sorted(
        [
            r
            for r in records
            if r.get("state") == "completed"
            and r.get("maxrss") is not None
            and float(r["maxrss"]) > 0
        ],
        key=lambda r: (float(r["maxrss"]), str(r["record_id"])),
    )
    oom_records = sorted(
        [r for r in records if r.get("state") == "out_of_memory"],
        key=lambda r: (float(r["maxrss"] or 0.0), str(r["record_id"])),
        reverse=True,
    )
    other_records = sorted(
        [
            r
            for r in records
            if r not in completed_valid and r not in oom_records
        ],
        key=lambda r: (
            1 if r.get("state") == "completed" else 0,
            float(r["maxrss"] or 0.0),
            str(r["record_id"]),
        ),
        reverse=True,
    )

    ordered: List[Dict[str, Any]] = []
    seen_ids = set()

    def _add(item: Dict[str, Any]) -> None:
        rid = item["record_id"]
        if rid not in seen_ids:
            seen_ids.add(rid)
            ordered.append(item)

    if completed_valid:
        _add(completed_valid[-1])  # Upper tail completed
    if oom_records:
        _add(oom_records[0])       # OOM risk signal
    if len(completed_valid) >= 3:
        _add(completed_valid[len(completed_valid) // 2])  # Median completed
    elif len(completed_valid) == 2:
        _add(completed_valid[0])

    # Append remaining records deterministically
    for item in reversed(completed_valid):
        _add(item)
    for item in oom_records:
        _add(item)
    for item in other_records:
        _add(item)

    return ordered


def retrieve_top_k(
    query: Dict[str, Any],
    records: List[Dict[str, Any]],
    k: int = 20,
    weights: Optional[Dict[str, float]] = None,
    max_per_config: int = 3,
) -> Tuple[List[RetrievedJobItem], RetrievalSummary]:
    """Rank historical records using structured similarity with diversity-aware selection."""
    if k <= 0:
        raise ValueError("Top-K must be greater than zero.")

    normalized_weights = normalize_weights(weights)

    if not records:
        empty_summary = RetrievalSummary(
            total_kb_records=0,
            top_k_requested=k,
            top_k_returned=0,
            unique_configs_in_top_k=0,
            completed_count=0,
            completed_valid_maxrss_count=0,
            oom_count=0,
            non_completed_count=0,
            avg_similarity=0.0,
            max_similarity=0.0,
            feature_weights=normalized_weights,
        )
        return [], empty_summary

    # Group records by identical 6-feature job configuration
    groups: Dict[Tuple[float, float, float, float, str, float], List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        sig = _config_signature(record["features"])
        groups[sig].append(record)

    scored_groups = []
    for sig, group_records in groups.items():
        similarity = calculate_similarity(
            query=query,
            candidate=group_records[0]["features"],
            weights=normalized_weights,
        )
        ordered_reps = _order_group_representatives(group_records)
        stats = _build_group_stats(group_records)
        scored_groups.append(
            {
                "signature": sig,
                "similarity": similarity,
                "records": ordered_reps,
                "stats": stats,
            }
        )

    # Sort groups by highest similarity, then by larger historical support, then signature
    scored_groups.sort(
        key=lambda g: (g["similarity"], g["stats"].total_occurrences, g["signature"]),
        reverse=True,
    )

    selected_items: List[RetrievedJobItem] = []
    selected_ids = set()
    group_cursors: Dict[int, int] = {idx: 0 for idx in range(len(scored_groups))}

    # Pass 1: Diversity-aware cap per identical configuration bucket
    for idx, group in enumerate(scored_groups):
        if len(selected_items) >= k:
            break
        take_limit = min(max_per_config, len(group["records"]), k - len(selected_items))
        for offset in range(take_limit):
            rec = group["records"][offset]
            selected_ids.add(rec["record_id"])
            selected_items.append(
                RetrievedJobItem(
                    record_id=rec["record_id"],
                    similarity=group["similarity"],
                    features=JobFeatures(**rec["features"]),
                    maxrss=rec["maxrss"],
                    state=rec["state"],
                    config_group_size=group["stats"].total_occurrences,
                    config_group_stats=group["stats"],
                )
            )
            group_cursors[idx] = offset + 1

    # Pass 2: If fewer than k records were selected, fill from remaining records in top groups
    while len(selected_items) < k:
        progressed = False
        for idx, group in enumerate(scored_groups):
            if len(selected_items) >= k:
                break
            cursor = group_cursors[idx]
            if cursor < len(group["records"]):
                rec = group["records"][cursor]
                group_cursors[idx] = cursor + 1
                progressed = True
                if rec["record_id"] not in selected_ids:
                    selected_ids.add(rec["record_id"])
                    selected_items.append(
                        RetrievedJobItem(
                            record_id=rec["record_id"],
                            similarity=group["similarity"],
                            features=JobFeatures(**rec["features"]),
                            maxrss=rec["maxrss"],
                            state=rec["state"],
                            config_group_size=group["stats"].total_occurrences,
                            config_group_stats=group["stats"],
                        )
                    )
        if not progressed:
            break

    state_rank = {
        "completed": 0,
        "out_of_memory": 1,
        "timeout": 2,
        "failed": 3,
        "cancelled": 4,
    }
    selected_items.sort(
        key=lambda item: (
            -item.similarity,
            state_rank.get(item.state, 5),
            item.record_id,
        )
    )

    unique_configs = len({_config_signature(item.features.model_dump()) for item in selected_items})
    completed_count = sum(1 for item in selected_items if item.state == "completed")
    completed_valid = sum(
        1
        for item in selected_items
        if item.state == "completed" and item.maxrss is not None and item.maxrss > 0
    )
    oom_count = sum(1 for item in selected_items if item.state == "out_of_memory")
    non_completed_count = len(selected_items) - completed_count
    similarities = [item.similarity for item in selected_items]

    summary = RetrievalSummary(
        total_kb_records=len(records),
        top_k_requested=k,
        top_k_returned=len(selected_items),
        unique_configs_in_top_k=unique_configs,
        completed_count=completed_count,
        completed_valid_maxrss_count=completed_valid,
        oom_count=oom_count,
        non_completed_count=non_completed_count,
        avg_similarity=round(sum(similarities) / len(similarities), 4) if similarities else 0.0,
        max_similarity=round(max(similarities), 4) if similarities else 0.0,
        feature_weights=normalized_weights,
    )

    return selected_items, summary
