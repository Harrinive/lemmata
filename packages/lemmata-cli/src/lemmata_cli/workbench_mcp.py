"""Unified lean high-level intent MCP server (`lemmata-mcp`).

Assembles the 13 local physics workflow tools plus auto-gated `cluster_jobs` from
focused domain modules (`mcp_verify`, `mcp_compute`, `mcp_knowledge`).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lemmata_core import create_mcp_server

from lemmata_cli.mcp_compute import register_compute_tools
from lemmata_cli.mcp_knowledge import register_knowledge_tools
from lemmata_cli.mcp_schemas import (
    ArtifactInput,
    ArtifactRoleLiteral,
    BatchClaimInput,
    BatchEdgeInput,
    ClaimKindLiteral,
    ClaimPriorityLiteral,
    EdgeKindLiteral,
    EpistemicStatusLiteral,
    InlineEdgeInput,
    RefactorOperationInput,
    UpdateNodeFieldsInput,
)
from lemmata_cli.mcp_verify import register_verify_tools
from lemmata_cli.workbench_service import detect_configured_clusters


def build_workbench_mcp_server(
    default_workspace: Path | None = None,
    *,
    include_cluster_tool: bool | None = None,
) -> Any:
    """Build the lean high-level intent MCP server (`lemmata-mcp`)."""
    default_root = (
        default_workspace.expanduser().resolve()
        if default_workspace is not None
        else Path(
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or Path.cwd()
        ).resolve()
    )
    cluster_configured = (
        include_cluster_tool
        if include_cluster_tool is not None
        else bool(detect_configured_clusters(default_root))
    )
    mcp = create_mcp_server(
        "lemmata",
        instructions=(
            "High-level computational and theoretical physics workbench. "
            "Use these tools silently under the hood and present pure physics prose, equations, and figures to the researcher. "
            "Knowledge Graph contract: node kinds are question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure; "
            "statuses are proposed|verified|stale|refuted|superseded|quarantined (verified requires a passing VerificationReceipt for claim/evidence, "
            "or at least one grounded workspace artifact for assumption/lemma/derivation/negative_result/regime); "
            "priorities are core|supporting|exploratory|archived (orthogonal to status); "
            "edge kinds are supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites; "
            "staleness flows target->source for depends_on/assumes/derived_from/valid_in, source->target for supports, "
            "figure --visualizes--> claim (staleness claim->figure); new_claim --supersedes--> old_claim."
        ),
    )

    register_verify_tools(mcp, default_root)
    register_compute_tools(mcp, default_root, cluster_configured=cluster_configured)
    register_knowledge_tools(mcp, default_root)
    return mcp


def main() -> None:
    """Run the unified `lemmata-mcp` server over stdio."""
    server = build_workbench_mcp_server()
    server.run(transport="stdio")


__all__ = [
    "ArtifactInput",
    "ArtifactRoleLiteral",
    "BatchClaimInput",
    "BatchEdgeInput",
    "ClaimKindLiteral",
    "ClaimPriorityLiteral",
    "EdgeKindLiteral",
    "EpistemicStatusLiteral",
    "InlineEdgeInput",
    "RefactorOperationInput",
    "UpdateNodeFieldsInput",
    "build_workbench_mcp_server",
    "main",
]


if __name__ == "__main__":
    main()
