"""Reference-aware reversible workspace cleanup and gitignored-binary guard."""

from lemmata_gc.git_guard import (
    DEFAULT_SCIENTIFIC_BINARY_GLOBS,
    WorktreeGuardReport,
    check_worktree_safety,
    is_scientific_binary,
    scan_gitignored_binaries,
)
from lemmata_gc.reachability import (
    ReachabilityCollector,
    ReachabilityIndex,
    collect_protected_references,
)
from lemmata_gc.sweeper import ReferenceAwareSweeper, kill_process_group

__version__ = "0.4.0"

__all__ = [
    "DEFAULT_SCIENTIFIC_BINARY_GLOBS",
    "ReachabilityCollector",
    "ReachabilityIndex",
    "ReferenceAwareSweeper",
    "WorktreeGuardReport",
    "__version__",
    "check_worktree_safety",
    "collect_protected_references",
    "is_scientific_binary",
    "kill_process_group",
    "scan_gitignored_binaries",
]
