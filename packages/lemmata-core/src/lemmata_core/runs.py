"""Physics-native simulation provenance, Run Cards, HDF5 slice, and artifact manifest contracts."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    UNVERIFIED = "unverified"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CRASHED = "crashed"
    CANCELLED = "cancelled"


class ParameterSplit(BaseModel):
    """Explicit separation between physical system parameters and numerical discretization knobs."""

    physical: dict[str, Any] = Field(default_factory=dict)
    numerical: dict[str, Any] = Field(default_factory=dict)


class ToleranceCheck(BaseModel):
    """One tolerance-based numerical health check (never an ML scalar win/loss flag)."""

    name: str
    value: float | None = None
    tolerance: float | None = None
    status: HealthStatus = HealthStatus.UNVERIFIED
    detail: str = ""


class RegimeCoverage(BaseModel):
    """Structured coverage summary across parameter points."""

    total_points: int = 0
    converged_points: int = 0
    failed_points: int = 0
    oom_points: int = 0
    unconverged_reason: str = ""


class RunCard(BaseModel):
    """Physics-native Run Card decoupled from Git commit ancestry and ML leaderboards."""

    run_id: str
    name: str
    status: RunStatus = RunStatus.SUCCESS
    scientific_intent: str = ""
    claim_ids: list[str] = Field(default_factory=list)
    logic_hash: str | None = None
    ast_hash: str | None = None
    source_hash: str | None = None
    conventions_sha256: str | None = None
    parameters: ParameterSplit = Field(default_factory=ParameterSplit)
    observables: dict[str, Any] = Field(default_factory=dict)
    primary_observable: str | None = None
    observable_labels: dict[str, str] = Field(default_factory=dict)
    parameter_labels: dict[str, str] = Field(default_factory=dict)
    source_files: list[str] = Field(default_factory=list)
    health_checks: list[ToleranceCheck] = Field(default_factory=list)
    overall_health: HealthStatus = HealthStatus.UNVERIFIED
    coverage: RegimeCoverage | None = None
    figures: list[str] = Field(default_factory=list)
    hdf5_datasets: list[str] = Field(default_factory=list)
    pinned: bool = False
    tags: list[str] = Field(default_factory=list)
    host: str | None = None
    started_at: str | None = None
    runtime_seconds: float | None = None


class ArtifactManifest(BaseModel):
    """Declarative selective pull-back rules keeping multi-GB checkpoints safely on cluster scratch."""

    job_id: str | None = None
    run_id: str | None = None
    remote_dir: str
    local_target_dir: str
    pull_globs: list[str] = Field(
        default_factory=lambda: ["*.json", "*.yaml", "*.png", "*.svg", "*.pdf", "summary*.h5"]
    )
    keep_remote_globs: list[str] = Field(
        default_factory=lambda: ["*checkpoint*.h5", "*.ckpt", "full_state*.h5", "*.zarr"]
    )
    max_file_mb: float = 20.0
    recorded_checksums: dict[str, str] = Field(default_factory=dict)


class SweepAxisSummary(BaseModel):
    """N-way sweep decomposition partitioning constant vs. varying physical & numerical parameters."""

    run_ids: list[str] = Field(default_factory=list)
    constant_params: dict[str, Any] = Field(default_factory=dict)
    varying_params: dict[str, list[Any]] = Field(default_factory=dict)
    unique_logic_hashes: list[str] = Field(default_factory=list)


class StudyGroup(BaseModel):
    """Study/sweep-level aggregation grouping related runs by solver `logic_hash` or study tag."""

    study_id: str
    title: str
    logic_hash: str | None = None
    scientific_intent: str = ""
    run_ids: list[str] = Field(default_factory=list)
    run_count: int = 0
    converged_count: int = 0
    failed_count: int = 0
    overall_health: HealthStatus = HealthStatus.UNVERIFIED
    pinned: bool = False
    archived: bool = False
    constant_params: dict[str, Any] = Field(default_factory=dict)
    varying_params: dict[str, list[Any]] = Field(default_factory=dict)
    headline_observable: str | None = None
    headline_observable_label: str | None = None
    headline_range: str | None = None
    observable_labels: dict[str, str] = Field(default_factory=dict)
    parameter_labels: dict[str, str] = Field(default_factory=dict)
    source_files: list[str] = Field(default_factory=list)
    representative_figure: str | None = None
    figures: list[str] = Field(default_factory=list)
    hdf5_datasets: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    updated_at: str | None = None


class Hdf5DatasetInfo(BaseModel):
    """Metadata summary for one HDF5 dataset (supports complex64/complex128 cleanly)."""

    path: str
    shape: list[int]
    dtype: str
    nbytes: int
    is_complex: bool = False
    attrs: dict[str, Any] = Field(default_factory=dict)


class Hdf5SliceRequest(BaseModel):
    """Bounded slice query over a local or remote h5grove HDF5 dataset."""

    file_path: str
    dataset_path: str
    selection: str = ":"
    complex_mode: Literal["magnitude", "phase", "real", "imag", "both"] = "magnitude"
    max_bytes: int = 8 * 1024 * 1024


class Hdf5SliceResult(BaseModel):
    """Summary statistics and bounded preview values returned to agents or Run Cards."""

    file_path: str
    dataset_path: str
    shape: list[int]
    dtype: str
    is_complex: bool
    has_nan: bool
    has_inf: bool
    min_value: float | None = None
    max_value: float | None = None
    mean_value: float | None = None
    preview: list[Any] = Field(default_factory=list)
    truncated: bool = False
