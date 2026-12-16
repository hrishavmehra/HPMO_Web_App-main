"""End-to-end RAG memory recommendation orchestrator with validation & guardrails."""

import math
import uuid
from datetime import datetime, timezone
from typing import List, Tuple

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.job import JobConfigRequest
from app.schemas.recommendation import (
    ConfidenceLevel,
    LLMRecommendationOutput,
    RecommendationResponse,
    RetrievalSummary,
    RetrievedJobItem,
)
from app.services.context_builder import build_recommendation_context
from app.services.history_store import RecommendationHistoryStore, get_history_store
from app.services.llm_service import LLMService, get_llm_service
from app.services.retriever_service import retrieve_top_k
from app.services.vector_store_service import VectorStoreService, get_vector_store_service

logger = get_logger(__name__)


def validate_and_apply_guardrails(
    llm_output: LLMRecommendationOutput,
    job_config: JobConfigRequest,
    retrieved_jobs: List[RetrievedJobItem],
    summary: RetrievalSummary,
    settings: Settings,
) -> Tuple[float, float, float, ConfidenceLevel, str, List[str], List[str]]:
    """Validate LLM-generated numbers against retrieved evidence and safety bounds.

    Returns:
        (recommended_mb, estimated_peak_mb, safety_margin_pct, confidence,
         status, verified_supporting_records, warnings)
    """
    warnings: List[str] = []
    status = "recommended"
    confidence: ConfidenceLevel = llm_output.confidence  # type: ignore[assignment]

    retrieved_ids = {job.record_id for job in retrieved_jobs}
    verified_supporting = [
        rid for rid in llm_output.supporting_records if rid in retrieved_ids
    ]
    unverified = [
        rid for rid in llm_output.supporting_records if rid not in retrieved_ids
    ]
    if unverified:
        warnings.append(
            f"Filtered {len(unverified)} cited record ID(s) not present in Top-K retrieved context."
        )

    recommended_mb = float(llm_output.recommended_memory_mb)
    estimated_peak_mb = float(llm_output.estimated_peak_memory_mb)
    safety_margin_pct = float(llm_output.safety_margin_percent)

    if not math.isfinite(estimated_peak_mb) or estimated_peak_mb < 0:
        estimated_peak_mb = 0.0
        warnings.append("LLM estimated peak memory was invalid and reset to 0.")

    if not math.isfinite(safety_margin_pct) or safety_margin_pct < 0:
        safety_margin_pct = 0.0

    # Evidence sufficiency checks
    insufficient_reasons: List[str] = []
    if summary.completed_valid_maxrss_count == 0:
        insufficient_reasons.append(
            "no completed historical jobs with valid peak memory (maxrss) were retrieved"
        )
    if summary.max_similarity < settings.min_similarity_threshold:
        insufficient_reasons.append(
            f"maximum similarity ({summary.max_similarity * 100:.1f}%) is below threshold "
            f"({settings.min_similarity_threshold * 100:.1f}%)"
        )

    if insufficient_reasons:
        status = "insufficient_evidence"
        confidence = "insufficient"
        warnings.append(
            "Insufficient historical evidence for a reliable memory target: "
            + "; ".join(insufficient_reasons)
            + "."
        )
        # Do not fabricate a tight allocation when evidence is insufficient; preserve safe bounded value
        if not math.isfinite(recommended_mb) or recommended_mb <= 0:
            recommended_mb = float(job_config.allocmem)
    else:
        if summary.completed_valid_maxrss_count < settings.min_completed_evidence:
            if confidence in ("high", "medium"):
                confidence = "low"
            warnings.append(
                f"Only {summary.completed_valid_maxrss_count} completed jobs with valid maxrss found "
                f"(recommended minimum: {settings.min_completed_evidence}). Confidence capped at 'low'."
            )

        if not math.isfinite(recommended_mb) or recommended_mb <= 0:
            raise ValueError(
                "LLM returned a non-positive recommended_memory_mb despite available evidence."
            )

    # Configurable memory bounds check
    min_bound = float(settings.min_recommended_memory_mb)
    max_bound = float(settings.max_recommended_memory_mb)
    if recommended_mb < min_bound:
        recommended_mb = min_bound
        if status == "recommended":
            status = "clamped_to_bounds"
        warnings.append(
            f"Recommended memory clamped up to configured minimum limit ({min_bound:.0f} MB)."
        )
    elif recommended_mb > max_bound:
        recommended_mb = max_bound
        if status == "recommended":
            status = "clamped_to_bounds"
        warnings.append(
            f"Recommended memory clamped down to configured maximum limit ({max_bound:.0f} MB)."
        )

    # Ensure safety margin stays consistent with estimated peak when both are positive
    if estimated_peak_mb > 0 and recommended_mb >= estimated_peak_mb:
        computed_margin = ((recommended_mb - estimated_peak_mb) / estimated_peak_mb) * 100.0
        safety_margin_pct = round(computed_margin, 2)
    else:
        safety_margin_pct = round(safety_margin_pct, 2)

    recommended_mb = round(recommended_mb, 2)
    estimated_peak_mb = round(estimated_peak_mb, 2)

    return (
        recommended_mb,
        estimated_peak_mb,
        safety_margin_pct,
        confidence,
        status,
        verified_supporting,
        warnings,
    )


class RecommendationService:
    """Coordinates retrieval, context construction, LLM inference, validation, and persistence."""

    def __init__(
        self,
        settings: Settings,
        vector_store_service: VectorStoreService,
        llm_service: LLMService,
        history_store: RecommendationHistoryStore,
    ) -> None:
        self.settings = settings
        self.vector_store_service = vector_store_service
        self.llm_service = llm_service
        self.history_store = history_store

    def recommend(self, job_config: JobConfigRequest) -> RecommendationResponse:
        """Execute full 5-stage RAG recommendation pipeline."""
        top_k = job_config.top_k or self.settings.top_k
        weights = job_config.weights or self.settings.get_feature_weights()

        # Stage 1 & 2: Fetch records from existing ChromaDB via LangChain
        records = self.vector_store_service.fetch_all_records()

        # Stage 3: Local structured similarity + diversity-aware Top-K selection
        retrieved_jobs, retrieval_summary = retrieve_top_k(
            query=job_config.to_feature_dict(),
            records=records,
            k=top_k,
            weights=weights,
            max_per_config=self.settings.max_records_per_config,
        )

        # Stage 4: Context construction strictly from retrieved evidence
        context = build_recommendation_context(
            job_config=job_config,
            retrieved_jobs=retrieved_jobs,
            summary=retrieval_summary,
        )

        # Stage 5: LLM reasoning + structured JSON response
        llm_output = self.llm_service.generate_recommendation(context)

        # Post-LLM validation and guardrails
        (
            recommended_mb,
            estimated_peak_mb,
            safety_margin_pct,
            confidence,
            rec_status,
            supporting_records,
            warnings,
        ) = validate_and_apply_guardrails(
            llm_output=llm_output,
            job_config=job_config,
            retrieved_jobs=retrieved_jobs,
            summary=retrieval_summary,
            settings=self.settings,
        )

        original_mb = float(job_config.allocmem)
        savings_mb = round(original_mb - recommended_mb, 2)
        savings_pct = round((savings_mb / original_mb) * 100.0, 2) if original_mb > 0 else 0.0

        reasoning = llm_output.reasoning.strip()
        risk_assessment = llm_output.risk_assessment.strip()
        if rec_status == "insufficient_evidence":
            reasoning = (
                "Reliable memory optimization could not be confirmed due to insufficient "
                "historical evidence. " + reasoning
            )

        response = RecommendationResponse(
            recommendation_id=f"rec_{uuid.uuid4().hex[:12]}",
            created_at=datetime.now(timezone.utc).isoformat(),
            job_config=job_config,
            recommended_memory_mb=recommended_mb,
            original_requested_memory_mb=original_mb,
            estimated_peak_memory_mb=estimated_peak_mb,
            safety_margin_percent=safety_margin_pct,
            memory_savings_mb=savings_mb,
            memory_savings_percent=savings_pct,
            confidence=confidence,
            recommendation_status=rec_status,  # type: ignore[arg-type]
            reasoning=reasoning,
            supporting_records=supporting_records,
            risk_assessment=risk_assessment,
            retrieval_summary=retrieval_summary,
            retrieved_jobs=retrieved_jobs,
            llm_provider=self.settings.llm_provider,
            llm_model=self.settings.llm_model,
            warnings=warnings,
        )

        self.history_store.save(response)

        logger.info(
            "Generated HPMO memory recommendation",
            extra={
                "extra_fields": {
                    "recommendation_id": response.recommendation_id,
                    "partition": job_config.partition,
                    "original_mb": original_mb,
                    "recommended_mb": recommended_mb,
                    "confidence": confidence,
                    "status": rec_status,
                }
            },
        )
        return response


def get_recommendation_service() -> RecommendationService:
    """Dependency factory for RecommendationService."""
    return RecommendationService(
        settings=get_settings(),
        vector_store_service=get_vector_store_service(),
        llm_service=get_llm_service(),
        history_store=get_history_store(),
    )
