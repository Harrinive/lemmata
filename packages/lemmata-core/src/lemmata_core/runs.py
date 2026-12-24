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
    PLANNED = "planned"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CRASHED = "crashed"
    CANCELLED = "cancelled"


class RunProgress(BaseModel):
    """Live programmatic execution progress for an active or recently finished run."""

    state: str = "running"
    completed: int | None = None
    total: int | None = None
    pct: float | None = None
    stage: str = ""
    elapsed_seconds: float | None = None
    pid: int | None = None
    exit_code: int | None = None
    started_at: str | None = None
    updated_at: str | None = None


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
    progress: RunProgress | None = None
    figures: list[str] = Field(default_factory=list)
    hdf5_datasets: list[str] = Field(default_factory=list)
    data_files: list[str] = Field(default_factory=list)
    custom_views: list[str] = Field(default_factory=list)
    inspectors: list[str] = Field(default_factory=list)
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
    planned_count: int = 0
    running_count: int = 0
    converged_count: int = 0
    failed_count: int = 0
    overall_health: HealthStatus = HealthStatus.UNVERIFIED
    live_progress: RunProgress | None = None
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


ComplexMode = Literal["magnitude", "phase", "real", "imag", "both"]
AxisScale = Literal["linear", "log"]
DataFileFormat = Literal["hdf5", "npz", "npy", "csv", "json"]


class DataEntryInfo(BaseModel):
    """Metadata for one inspectable entry inside a scientific data file."""

    path: str
    shape: list[int]
    dtype: str
    nbytes: int
    is_complex: bool = False
    ndim: int = 0
    kind: Literal["array", "table", "scalar", "json"] = "array"
    columns: list[str] = Field(default_factory=list)
    attrs: dict[str, Any] = Field(default_factory=dict)
    axis_labels: list[str] = Field(default_factory=list)
    axis_names: list[str] = Field(default_factory=list)
    coords_inferred: bool = False
    is_coordinate: bool = False


class DataFileInspection(BaseModel):
    """Unified metadata listing for an HDF5, NPZ/NPY, CSV/TSV, or JSON data file."""

    file_path: str
    name: str
    format: DataFileFormat
    size_bytes: int
    entries: list[DataEntryInfo] = Field(default_factory=list)
    root_attrs: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class DatasetSlicePayload(BaseModel):
    """Bounded, JSON-safe 1D/2D/table/scalar/JSON slice payload for physics data inspection."""

    file_path: str
    dataset_path: str
    format: str
    selection: str
    shape: list[int]
    sliced_shape: list[int]
    dtype: str
    is_complex: bool = False
    complex_mode: ComplexMode = "magnitude"
    has_nan: bool = False
    has_inf: bool = False
    min_value: float | None = None
    max_value: float | None = None
    mean_value: float | None = None
    truncated: bool = False
    downsampled: bool = False
    view_kind: Literal["scalar", "1d", "2d", "table", "json"] = "1d"
    values_1d: list[float | None] = Field(default_factory=list)
    coords_1d: list[float] = Field(default_factory=list)
    grid_2d: list[list[float | None]] = Field(default_factory=list)
    x_coords_2d: list[float] = Field(default_factory=list)
    y_coords_2d: list[float] = Field(default_factory=list)
    axis_labels: list[str] = Field(default_factory=list)
    axis_names: list[str] = Field(default_factory=list)
    full_axis_labels: list[str] = Field(default_factory=list)
    full_axis_names: list[str] = Field(default_factory=list)
    coords_inferred: bool = False
    table_columns: list[str] = Field(default_factory=list)
    table_rows: list[dict[str, Any]] = Field(default_factory=list)
    scalar_value: Any = None
    attrs: dict[str, Any] = Field(default_factory=dict)
    root_attrs: dict[str, Any] = Field(default_factory=dict)


class ReferenceLineSpec(BaseModel):
    """Declarative reference line overlay for study views and inspector plots."""

    axis: Literal["x", "y"] = "y"
    value: float
    label: str = ""
    style: Literal["dashed", "solid"] = "dashed"


class Hdf5SeriesSource(BaseModel):
    """Typed HDF5/data-file array source for a declarative study curve, scatter, or heatmap view."""

    path: str = Field(description="Workspace-relative path to HDF5 (or NPZ/NPY/CSV/JSON) data file.")
    dataset: str = Field(description="Dataset path inside the file (e.g. '/nt_q_map').")
    x_dataset: str | None = Field(
        default=None,
        description="Optional explicit 1D coordinate dataset for the X axis.",
    )
    y_dataset: str | None = Field(
        default=None,
        description="Optional explicit 1D coordinate dataset for the Y axis of a 2D heatmap.",
    )
    selection: str = Field(
        default=":",
        description="NumPy/HDF5 slice expression (e.g. '0, :, :' or '1, :').",
    )
    slice_axes: list[int] = Field(
        default_factory=list,
        description="Leading axis indices exposed as interactive slice/branch selectors (e.g. [0]).",
    )
    slice_axis_labels: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Optional labels per slice axis index (e.g. {'0': ['|0> branch', '|1> branch']}).",
    )
    label: str | None = Field(
        default=None,
        description="Display legend label for this series or heatmap.",
    )
    complex_mode: ComplexMode = Field(
        default="magnitude",
        description="Projection for complex arrays: magnitude|phase|real|imag|both.",
    )
    mode: Literal["line", "scatter", "both"] = Field(
        default="line",
        description="1D rendering mode: line|scatter|both.",
    )
    reference_lines: list[ReferenceLineSpec] = Field(
        default_factory=list,
        description="Optional reference lines attached directly to this source.",
    )


Hdf5DataSource = Hdf5SeriesSource


class InlineSeriesSpec(BaseModel):
    """Inline 1D series payload for declarative study views and custom inspector cards."""

    label: str
    x: list[float | str]
    y: list[float | None]
    y_err: list[float | None] | None = None
    mode: Literal["line", "scatter", "both"] = "both"


class StudyViewSpec(BaseModel):
    """Tier 2 declarative custom view specification attached to a study or run."""

    id: str
    title: str
    description: str = ""
    study_match: str | None = None
    kind: Literal["curve", "scatter", "heatmap", "table", "comparison", "series_data"]
    data_source: Hdf5SeriesSource | None = None
    series_sources: list[Hdf5SeriesSource] = Field(default_factory=list)
    x: str | None = None
    y: list[str] = Field(default_factory=list)
    z: str | None = None
    color_by: str | None = None
    slice_fixed: dict[str, Any] = Field(default_factory=dict)
    x_scale: AxisScale = "linear"
    y_scale: AxisScale = "linear"
    z_scale: AxisScale = "linear"
    reference_lines: list[ReferenceLineSpec] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    series: list[InlineSeriesSpec] = Field(default_factory=list)
    grid: list[list[float | None]] = Field(default_factory=list)
    x_values: list[float] = Field(default_factory=list)
    y_values: list[float] = Field(default_factory=list)
    x_label: str | None = None
    y_label: str | None = None
    z_label: str | None = None
    source_path: str | None = None


class InspectorParamSpec(BaseModel):
    """Typed parameter control exposed by a Tier 3 custom Python or Marimo inspector."""

    name: str
    label: str = ""
    kind: Literal["number", "slider", "select", "text", "boolean"] = "text"
    default: Any = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: list[Any] = Field(default_factory=list)


class StudyInspectorSpec(BaseModel):
    """Tier 3 custom Python or Marimo inspector registration."""

    id: str
    name: str
    path: str
    kind: Literal["python", "marimo"] = "python"
    description: str = ""
    study_match: str | None = None
    params: list[InspectorParamSpec] = Field(default_factory=list)


class InspectorCard(BaseModel):
    """One rendered output card emitted by a Tier 3 custom inspector."""

    kind: Literal["markdown", "metrics", "table", "curve", "heatmap", "figure"]
    title: str = ""
    markdown: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    series: list[InlineSeriesSpec] = Field(default_factory=list)
    x_label: str = ""
    y_label: str = ""
    x_scale: AxisScale = "linear"
    y_scale: AxisScale = "linear"
    reference_lines: list[ReferenceLineSpec] = Field(default_factory=list)
    grid: list[list[float | None]] = Field(default_factory=list)
    x_values: list[float] = Field(default_factory=list)
    y_values: list[float] = Field(default_factory=list)
    z_label: str = ""
    z_scale: AxisScale = "linear"
    figure_path: str | None = None
    figure_url: str | None = None
    figure_data_uri: str | None = None
    caption: str = ""


class InspectorRunResult(BaseModel):
    """Execution envelope returned by running a Tier 3 custom inspector."""

    ok: bool = True
    inspector_id: str
    title: str = ""
    cards: list[InspectorCard] = Field(default_factory=list)
    error: str | None = None
    stderr_excerpt: str = ""
    duration_ms: float = 0.0
