"""Tests for structured feature similarity, Top-K retrieval, and duplicate handling."""

from app.services.retriever_service import (
    calculate_similarity,
    parse_job_features,
    retrieve_top_k,
)


def _to_parsed_records(raw_records):
    out = []
    for rec in raw_records:
        out.append(
            {
                "record_id": rec["record_id"],
                "features": parse_job_features(rec["document"]),
                "maxrss": rec["maxrss"],
                "state": rec["state"],
            }
        )
    return out


def test_similarity_exact_match_is_one():
    job = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }
    assert calculate_similarity(job, job) == 1.0


def test_similarity_partition_penalty_matches_weight():
    q = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }
    c = dict(q, partition="hpc")
    # Default partition weight is 0.10 -> similarity should be 0.90
    assert calculate_similarity(q, c) == 0.9


def test_similarity_ignores_maxrss_and_state_leakage():
    q = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }
    c1 = dict(q, maxrss=100.0, state="completed")
    c2 = dict(q, maxrss=99999.0, state="out_of_memory")
    assert calculate_similarity(q, c1) == calculate_similarity(q, c2) == 1.0


def test_diversity_aware_top_k_prevents_duplicate_domination(sample_chroma_records):
    parsed = _to_parsed_records(sample_chroma_records)
    query = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }

    # 10 identical jobs exist in the first config; capping at 2 per config must allow
    # nearby distinct configs (40000 MB, 8 CPU, etc.) to appear in Top-5!
    results, summary = retrieve_top_k(query=query, records=parsed, k=5, max_per_config=2)

    assert len(results) == 5
    assert summary.unique_configs_in_top_k >= 3
    ids = {r.record_id for r in results}
    # Distinct nearby records must be surfaced rather than 5 clones of the first config
    assert "hpmo_kb_00010" in ids
    assert "hpmo_kb_00011" in ids
    # Group stats must preserve access to full 10-job cluster metadata and OOM signal
    first_cluster_items = [r for r in results if r.features.allocmem == 32000.0 and r.features.alloccpus == 4.0]
    assert len(first_cluster_items) == 2
    assert first_cluster_items[0].config_group_size == 10
    assert any(r.state == "out_of_memory" for r in first_cluster_items)


def test_top_k_fill_pass_still_returns_k_when_few_groups(sample_chroma_records):
    parsed = _to_parsed_records(sample_chroma_records)
    query = {
        "alloccpus": 4,
        "allocgpus": 0,
        "allocmem": 32000,
        "timelimit": 432000,
        "partition": "htc",
        "nsteps": 1,
    }
    # 14 total records across 5 groups; requesting k=12 with max_per_config=2 should still fill to 12
    results, summary = retrieve_top_k(query=query, records=parsed, k=12, max_per_config=2)
    assert len(results) == 12
    assert summary.top_k_returned == 12
