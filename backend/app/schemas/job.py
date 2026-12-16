"""Schemas for HPC job configurations and historical knowledge-base records."""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class JobFeatures(BaseModel):
    """Six submission-time HPC job features (excludes outcome variables)."""

    alloccpus: float = Field(..., gt=0, le=4096, description="Allocated CPUs")
    allocgpus: float = Field(..., ge=0, le=64, description="Allocated GPUs")
    allocmem: float = Field(..., gt=0, le=4194304, description="Requested memory in MB")
    timelimit: float = Field(..., gt=0, le=31536000, description="Time limit in seconds")
    partition: str = Field(..., min_length=1, max_length=64, description="Cluster partition name")
    nsteps: float = Field(..., ge=1, le=10000, description="Number of job steps")

    @field_validator("partition")
    @classmethod
    def normalize_partition(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("Partition cannot be empty.")
        return cleaned


class JobConfigRequest(BaseModel):
    """Incoming job configuration submitted for memory recommendation."""

    alloccpus: int = Field(default=4, ge=1, le=4096, description="Allocated CPUs (1 - 4096)")
    allocgpus: int = Field(default=0, ge=0, le=64, description="Allocated GPUs (0 - 64)")
    allocmem: float = Field(default=32000.0, gt=0, le=4194304, description="Requested memory in MB")
    timelimit: int = Field(default=432000, ge=60, le=31536000, description="Time limit in seconds")
    partition: str = Field(default="htc", min_length=1, max_length=64, description="Target HPC partition")
    nsteps: int = Field(default=1, ge=1, le=10000, description="Number of job steps")
    top_k: Optional[int] = Field(default=None, ge=1, le=50, description="Optional override for Top-K retrieved jobs")
    weights: Optional[Dict[str, float]] = Field(
        default=None,
        description="Optional custom feature weights for similarity retrieval",
    )

    @field_validator("partition")
    @classmethod
    def clean_partition(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("Partition must be a non-empty string.")
        return cleaned

    @field_validator("weights")
    @classmethod
    def validate_weights(cls, value: Optional[Dict[str, float]]) -> Optional[Dict[str, float]]:
        if value is None:
            return None
        expected = {"alloccpus", "allocgpus", "allocmem", "timelimit", "partition", "nsteps"}
        unknown = set(value.keys()) - expected
        if unknown:
            raise ValueError(f"Unknown weight keys: {sorted(unknown)}")
        for k, v in value.items():
            if v < 0:
                raise ValueError(f"Weight for '{k}' must be non-negative.")
        if sum(value.values()) <= 0:
            raise ValueError("Custom weights must sum to a positive value.")
        return value

    def to_feature_dict(self) -> Dict[str, object]:
        return {
            "alloccpus": float(self.alloccpus),
            "allocgpus": float(self.allocgpus),
            "allocmem": float(self.allocmem),
            "timelimit": float(self.timelimit),
            "partition": self.partition.lower(),
            "nsteps": float(self.nsteps),
        }


class HistoricalJobRecord(BaseModel):
    """Historical job stored in the ChromaDB knowledge base."""

    record_id: str
    features: JobFeatures
    maxrss: Optional[float] = Field(default=None, description="Actual peak RSS memory in MB")
    state: str = Field(..., description="Historical job execution state")
    utilization_percent: Optional[float] = Field(
        default=None,
        description="Percentage of requested memory actually used (maxrss / allocmem * 100)",
    )
    wastage_mb: Optional[float] = Field(
        default=None,
        description="Unutilized requested memory (max(allocmem - maxrss, 0))",
    )


class JobListResponse(BaseModel):
    """Paginated response for historical job exploration."""

    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[HistoricalJobRecord]
    available_states: List[str]
    available_partitions: List[str]


class PartitionsResponse(BaseModel):
    """Available partitions discovered from the dataset and knowledge base."""

    partitions: List[str]
    source_counts: Dict[str, int]
