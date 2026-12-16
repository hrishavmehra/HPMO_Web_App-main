"""Tests for submission-time feature parsing (no regex) and input validation."""

import pytest
from pydantic import ValidationError

from app.schemas.job import JobConfigRequest
from app.services.retriever_service import parse_job_features


def test_parse_job_features_standard_document():
    doc = (
        "CPUs Requested: 36\n"
        "GPUs Requested: 0\n"
        "Memory Requested: 53250.0 MB\n"
        "Time Limit: 604800 seconds\n"
        "Partition: HTC\n"
        "Number of Steps: 1"
    )
    features = parse_job_features(doc)
    assert features == {
        "alloccpus": 36.0,
        "allocgpus": 0.0,
        "allocmem": 53250.0,
        "timelimit": 604800.0,
        "partition": "htc",
        "nsteps": 1.0,
    }


def test_parse_job_features_ignores_outcome_lines_if_present():
    doc = (
        "CPUs Requested: 4\n"
        "GPUs Requested: 0\n"
        "Memory Requested: 32000 MB\n"
        "Time Limit: 432000 seconds\n"
        "Partition: htc\n"
        "Number of Steps: 1\n"
        "MaxRSS: 20000 MB\n"
        "State: completed"
    )
    features = parse_job_features(doc)
    assert set(features.keys()) == {
        "alloccpus",
        "allocgpus",
        "allocmem",
        "timelimit",
        "partition",
        "nsteps",
    }


def test_parse_job_features_missing_field_raises():
    incomplete = "CPUs Requested: 4\nPartition: htc\n"
    with pytest.raises(ValueError, match="Incomplete job features"):
        parse_job_features(incomplete)


def test_job_config_request_validation():
    req = JobConfigRequest(
        alloccpus=8,
        allocgpus=1,
        allocmem=64000,
        timelimit=3600,
        partition=" GPU ",
        nsteps=2,
    )
    assert req.partition == "gpu"

    with pytest.raises(ValidationError):
        JobConfigRequest(alloccpus=0, allocgpus=0, allocmem=32000, timelimit=3600, partition="htc", nsteps=1)

    with pytest.raises(ValidationError):
        JobConfigRequest(alloccpus=4, allocgpus=-1, allocmem=32000, timelimit=3600, partition="htc", nsteps=1)

    with pytest.raises(ValidationError):
        JobConfigRequest(alloccpus=4, allocgpus=0, allocmem=0, timelimit=3600, partition="htc", nsteps=1)

    with pytest.raises(ValidationError):
        JobConfigRequest(alloccpus=4, allocgpus=0, allocmem=32000, timelimit=10, partition="htc", nsteps=1)

    with pytest.raises(ValidationError):
        JobConfigRequest(
            alloccpus=4,
            allocgpus=0,
            allocmem=32000,
            timelimit=3600,
            partition="htc",
            nsteps=1,
            weights={"unknown_field": 1.0},
        )
