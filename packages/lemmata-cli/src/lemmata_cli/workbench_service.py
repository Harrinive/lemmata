"""Unified backend service facade powering Acpira, MCP, VS Code, and `lemmata view`."""

from __future__ import annotations

from typing import Any

from lemmata_core import load_conventions, load_lemmata_config
from lemmata_gc import ReachabilityCollector, check_worktree_safety
from lemmata_runs import LocalHdf5Adapter, hash_python_files
from lemmata_verify import (
    PhysicsVerificationGate,
    ZoteroArxivAdapter,
    check_convergence_ladder,
    check_latex_hardcoded_numbers,
)

from lemmata_cli.service_cluster import _ClusterMixin
from lemmata_cli.service_formatting import (
    IMAGE_EXTENSIONS,
    SVG_MAX_INLINE_BYTES,
    THUMBNAIL_MAX_WIDTH,
    THUMBNAIL_TARGET_MAX_BYTES,
    _normalize_slurm_state,
    _slurm_to_ui_state,
    detect_configured_clusters,
    encode_image_data_uri,
    format_physics_key,
    format_regime_value,
    rank_observable_key,
    truncate_word_boundary,
)
from lemmata_cli.service_hooks import _HooksMixin
from lemmata_cli.service_inspectors import _InspectorsMixin
from lemmata_cli.service_knowledge import _KnowledgeMixin
from lemmata_cli.service_mentions import _MentionsMixin
from lemmata_cli.service_studies import _StudiesMixin


class WorkbenchService(
    _StudiesMixin,
    _InspectorsMixin,
    _KnowledgeMixin,
    _ClusterMixin,
    _HooksMixin,
    _MentionsMixin,
):
    """Unified backend service composing studies, knowledge graph, cluster, and hooks."""

    def get_overview(self) -> dict[str, Any]:
        """Compact workspace overview for status checks & Visual Workbench header."""
        studies = self.list_studies(filter_mode="active")
        kg = self.get_knowledge_feed()
        cluster = self.get_cluster_status()
        project_name = self.workspace.name
        domain = "physics"
        hpath = self.workspace / "lemmata" / "config.yaml"
        if hpath.is_file():
            try:
                cfg = load_lemmata_config(hpath)
                project_name = cfg.project_name
                domain = cfg.domain
            except Exception:
                pass
        return {
            "project_name": project_name,
            "domain": domain,
            "studies_count": studies["counts"]["active"],
            "runs_count": studies["counts"]["total_runs"],
            "claims_count": kg["counts"]["total"],
            "stale_claims": kg["counts"]["stale"],
            "edges_count": kg["counts"]["edges"],
            "cluster_configured": cluster["configured"],
            "active_jobs_count": len(cluster.get("active_jobs", [])),
        }



__all__ = [
    "IMAGE_EXTENSIONS",
    "LocalHdf5Adapter",
    "PhysicsVerificationGate",
    "ReachabilityCollector",
    "SVG_MAX_INLINE_BYTES",
    "THUMBNAIL_MAX_WIDTH",
    "THUMBNAIL_TARGET_MAX_BYTES",
    "WorkbenchService",
    "ZoteroArxivAdapter",
    "_normalize_slurm_state",
    "_slurm_to_ui_state",
    "check_convergence_ladder",
    "check_latex_hardcoded_numbers",
    "check_worktree_safety",
    "detect_configured_clusters",
    "encode_image_data_uri",
    "format_physics_key",
    "format_regime_value",
    "hash_python_files",
    "load_conventions",
    "rank_observable_key",
    "truncate_word_boundary",
]
