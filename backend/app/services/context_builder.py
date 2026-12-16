"""Stage 4: Structured context construction for LLM reasoning."""

import math
from typing import List

from app.schemas.job import JobConfigRequest
from app.schemas.recommendation import RetrievalSummary, RetrievedJobItem
from app.services.retriever_service import _compute_percentile


def build_recommendation_context(
    job_config: JobConfigRequest,
    retrieved_jobs: List[RetrievedJobItem],
    summary: RetrievalSummary,
) -> str:
    """Build a concise, high-signal evidence context strictly from Top-K retrieved records."""
    completed_peaks = sorted(
        float(job.maxrss)
        for job in retrieved_jobs
        if job.state == "completed"
        and job.maxrss is not None
        and math.isfinite(float(job.maxrss))
        and float(job.maxrss) > 0
    )
    oom_records = [job for job in retrieved_jobs if job.state == "out_of_memory"]

    lines: List[str] = [
        "=== INCOMING HPC JOB CONFIGURATION ===",
        f"Allocated CPUs (alloccpus): {job_config.alloccpus}",
        f"Allocated GPUs (allocgpus): {job_config.allocgpus}",
        f"Requested Memory (allocmem): {job_config.allocmem:.2f} MB",
        f"Time Limit (timelimit): {job_config.timelimit} seconds",
        f"Partition (partition): {job_config.partition}",
        f"Number of Steps (nsteps): {job_config.nsteps}",
        "",
        "=== RETRIEVAL EVIDENCE SUMMARY ===",
        f"Top-K Retrieved Records: {summary.top_k_returned} (from {summary.total_kb_records} indexed KB jobs)",
        f"Distinct Resource Configurations Represented: {summary.unique_configs_in_top_k}",
        f"Similarity Range: avg={summary.avg_similarity * 100:.1f}%, max={summary.max_similarity * 100:.1f}%",
        f"Completed Jobs with Valid MaxRSS: {summary.completed_valid_maxrss_count}",
        f"Out-Of-Memory (OOM) Risk Signals in Retrieved Set: {summary.oom_count}",
        f"Other Non-Completed Jobs (failed/cancelled/timeout): {summary.non_completed_count - summary.oom_count}",
    ]

    if completed_peaks:
        p50 = _compute_percentile(completed_peaks, 50.0)
        p75 = _compute_percentile(completed_peaks, 75.0)
        p90 = _compute_percentile(completed_peaks, 90.0)
        lines.extend(
            [
                "",
                "=== COMPLETED JOBS PEAK MEMORY (MaxRSS) DISTRIBUTION IN TOP-K ===",
                f"Min: {completed_peaks[0]:.2f} MB | Median (P50): {p50:.2f} MB | "
                f"P75: {p75:.2f} MB | P90: {p90:.2f} MB | Max: {completed_peaks[-1]:.2f} MB",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "=== COMPLETED JOBS PEAK MEMORY (MaxRSS) DISTRIBUTION IN TOP-K ===",
                "No completed jobs with valid positive maxrss were found in the retrieved records.",
            ]
        )

    if oom_records:
        lines.extend(
            [
                "",
                "=== OOM RISK SIGNALS IN RETRIEVED RECORDS ===",
            ]
        )
        for oom in oom_records:
            peak_str = f"{oom.maxrss:.2f} MB" if oom.maxrss is not None else "missing"
            lines.append(
                f"- {oom.record_id} (sim={oom.similarity * 100:.1f}%): "
                f"requested={oom.features.allocmem:.2f} MB, observed_maxrss={peak_str}, state=OUT_OF_MEMORY"
            )

    lines.extend(
        [
            "",
            "=== RETRIEVED HISTORICAL JOBS (ORDERED BY SIMILARITY) ===",
            "Format: record_id | sim% | cpus | gpus | req_mem_mb | timelimit_s | partition | nsteps | actual_maxrss_mb | state | cluster_summary",
        ]
    )

    for job in retrieved_jobs:
        f = job.features
        maxrss_str = f"{job.maxrss:.2f}" if job.maxrss is not None else "missing"
        cluster_note = f"unique_in_kb"
        if job.config_group_size > 1 and job.config_group_stats is not None:
            gs = job.config_group_stats
            cluster_note = (
                f"cluster_n={gs.total_occurrences}(completed={gs.completed_count},"
                f"oom={gs.oom_count},p90_maxrss={gs.p90_maxrss_mb or 'N/A'})"
            )
        lines.append(
            f"{job.record_id} | {job.similarity * 100:.2f}% | "
            f"{int(f.alloccpus)} | {int(f.allocgpus)} | {f.allocmem:.1f} | "
            f"{int(f.timelimit)} | {f.partition} | {int(f.nsteps)} | "
            f"{maxrss_str} | {job.state} | {cluster_note}"
        )

    return "\n".join(lines)
