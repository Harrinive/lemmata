"""Physics simulation provenance, AST code versioning, sillon guards, and bounded complex HDF5."""

from lemmata_runs import track_run
from lemmata_runs.codehash import (
    CodeVersion,
    classify_code_change,
    hash_python_file,
    hash_python_files,
    hash_python_source,
)
from lemmata_runs.dataset_browser import (
    extract_hdf5_dataset_labels,
    extract_hdf5_dataset_units,
    inspect_data_file,
    slice_data_file,
)
from lemmata_runs.hdf5 import (
    H5GroveClientAdapter,
    LocalHdf5Adapter,
    format_hdf5_selection,
    parse_hdf5_selection,
    summarize_array_slice,
)
from lemmata_runs.sillon_guard import (
    InvalidFilterKeyError,
    ZipSlipError,
    canonical_array_sha256,
    canonical_value_sha256,
    check_safe_prune_targets,
    connect_wal_sqlite,
    enforce_sqlite_wal,
    safe_excepthook_scope,
    safe_extract_bundle_zip,
    safe_json_extract_path,
    sha256_file,
    validate_bundle_zip,
    validate_filter_key,
)
from lemmata_runs.store import (
    FigureProvenance,
    LemmataRunStore,
    MatchedPointDiff,
    SweepIntersectionComparison,
    compare_runcards_intersection,
)
from lemmata_runs.track_run import reconcile_stale_running_runs

__version__ = "0.9.0"

__all__ = [
    "CodeVersion",
    "FigureProvenance",
    "H5GroveClientAdapter",
    "InvalidFilterKeyError",
    "LocalHdf5Adapter",
    "MatchedPointDiff",
    "LemmataRunStore",
    "SweepIntersectionComparison",
    "ZipSlipError",
    "__version__",
    "canonical_array_sha256",
    "canonical_value_sha256",
    "check_safe_prune_targets",
    "classify_code_change",
    "compare_runcards_intersection",
    "connect_wal_sqlite",
    "enforce_sqlite_wal",
    "extract_hdf5_dataset_labels",
    "extract_hdf5_dataset_units",
    "format_hdf5_selection",
    "hash_python_file",
    "hash_python_files",
    "hash_python_source",
    "inspect_data_file",
    "parse_hdf5_selection",
    "reconcile_stale_running_runs",
    "safe_excepthook_scope",
    "safe_extract_bundle_zip",
    "safe_json_extract_path",
    "sha256_file",
    "slice_data_file",
    "summarize_array_slice",
    "track_run",
    "validate_bundle_zip",
    "validate_filter_key",
]
