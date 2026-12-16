"""Tests for LLM JSON parsing, Pydantic validation, guardrails, and context building."""

import pytest

from app.schemas.job import JobConfigRequest
from app.schemas.recommendation import LLMRecommendationOutput
from app.services.context_builder import build_recommendation_context
from app.services.llm_service import LLMResponseParseError, extract_json_object
from app.services.recommendation_service import validate_and_apply_guardrails
from app.services.retriever_service import parse_job_features, retrieve_top_k


def test_extract_json_object_handles_fenced_and_raw_text():
    fenced = """Here is my analysis:
```json
{
  "recommended_memory_mb": 22000,
  "estimated_peak_memory_mb": 18000,
  "safety_margin_percent": 22.2,
  "confidence": "high",
  "reasoning": "Based on hpmo_kb_00001.",
  "supporting_records": ["hpmo_kb_00001"],
  "risk_assessment": "Low OOM risk."
}
```"""
    extracted = extract_json_object(fenced)
    parsed = LLMRecommendationOutput.model_validate_json(extracted)
    assert parsed.recommended_memory_mb == 22000
    assert parsed.confidence == "high"


def test_extract_json_object_invalid_raises():
    with pytest.raises(LLMResponseParseError):
        extract_json_object("No JSON object here at all.")


def test_llm_service_parses_unescaped_newlines_in_json_strings(test_settings):
    import json
    from types import SimpleNamespace
    from app.services.llm_service import LLMService

    raw = (
        '{\n'
        '  "recommended_memory_mb": 20000,\n'
        '  "estimated_peak_memory_mb": 16000,\n'
        '  "safety_margin_percent": 25.0,\n'
        '  "confidence": "medium",\n'
        '  "reasoning": "Line one\nLine two with unescaped newline.",\n'
        '  "supporting_records": ["hpmo_kb_00001"],\n'
        '  "risk_assessment": "Moderate risk."\n'
        '}'
    )

    class _NewlineChatModel:
        def invoke(self, _msgs):
            return SimpleNamespace(content=[{"type": "text", "text": raw}])

    service = LLMService(settings=test_settings, chat_model=_NewlineChatModel())
    parsed = service.generate_recommendation("context")
    assert parsed.recommended_memory_mb == 20000
    assert "Line two" in parsed.reasoning


def test_guardrails_filter_hallucinated_ids_and_clamp_bounds(test_settings, sample_chroma_records):
    parsed = [
        {
            "record_id": rec["record_id"],
            "features": parse_job_features(rec["document"]),
            "maxrss": rec["maxrss"],
            "state": rec["state"],
        }
        for rec in sample_chroma_records
    ]
    req = JobConfigRequest(
        alloccpus=4,
        allocgpus=0,
        allocmem=32000,
        timelimit=432000,
        partition="htc",
        nsteps=1,
    )
    retrieved, summary = retrieve_top_k(req.to_feature_dict(), parsed, k=5, max_per_config=2)
    context = build_recommendation_context(req, retrieved, summary)
    assert "INCOMING HPC JOB CONFIGURATION" in context
    assert "OOM RISK SIGNALS" in context

    llm_out = LLMRecommendationOutput(
        recommended_memory_mb=5000000,  # exceeds max_recommended_memory_mb (2097152)
        estimated_peak_memory_mb=18000,
        safety_margin_percent=20,
        confidence="high",
        reasoning="Test reasoning",
        supporting_records=[retrieved[0].record_id, "hallucinated_id_999"],
        risk_assessment="Moderate risk",
    )

    rec_mb, peak_mb, margin, conf, status, supporting, warnings = validate_and_apply_guardrails(
        llm_output=llm_out,
        job_config=req,
        retrieved_jobs=retrieved,
        summary=summary,
        settings=test_settings,
    )
    assert rec_mb == float(test_settings.max_recommended_memory_mb)
    assert status == "clamped_to_bounds"
    assert supporting == [retrieved[0].record_id]
    assert len(warnings) >= 2


def test_guardrails_flag_insufficient_evidence(test_settings):
    req = JobConfigRequest(
        alloccpus=4,
        allocgpus=0,
        allocmem=32000,
        timelimit=432000,
        partition="htc",
        nsteps=1,
    )
    # Only failed / missing-maxrss records -> 0 completed valid maxrss
    only_failed = [
        {
            "record_id": "hpmo_kb_99999",
            "features": {
                "alloccpus": 4.0,
                "allocgpus": 0.0,
                "allocmem": 32000.0,
                "timelimit": 432000.0,
                "partition": "htc",
                "nsteps": 1.0,
            },
            "maxrss": None,
            "state": "failed",
        }
    ]
    retrieved, summary = retrieve_top_k(req.to_feature_dict(), only_failed, k=5)
    llm_out = LLMRecommendationOutput(
        recommended_memory_mb=0,
        estimated_peak_memory_mb=0,
        safety_margin_percent=0,
        confidence="high",  # should be overridden to "insufficient"
        reasoning="No completed jobs observed.",
        supporting_records=[],
        risk_assessment="Cannot establish safe target.",
    )
    rec_mb, _, _, conf, status, _, warnings = validate_and_apply_guardrails(
        llm_output=llm_out,
        job_config=req,
        retrieved_jobs=retrieved,
        summary=summary,
        settings=test_settings,
    )
    assert status == "insufficient_evidence"
    assert conf == "insufficient"
    assert rec_mb == 32000.0
    assert any("Insufficient historical evidence" in w for w in warnings)
