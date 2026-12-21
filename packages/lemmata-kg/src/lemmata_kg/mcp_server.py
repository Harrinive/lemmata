"""MCP server (`lemmata-kg-mcp`) for the Living Logical Knowledge Graph."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.models import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
)

from lemmata_kg.engine import KnowledgeGraphEngine


def _resolve_engine(project_root: str | None = None) -> KnowledgeGraphEngine:
    root = Path(project_root or os.environ.get("LEMMATA_PROJECT_ROOT") or Path.cwd())
    return KnowledgeGraphEngine(root)


def build_mcp_server(default_project_root: Path | None = None) -> Any:
    """Create and configure the `lemmata-kg` MCP server with all knowledge-graph tools."""
    mcp = create_mcp_server(
        "lemmata-kg",
        instructions=(
            "Living Logical Knowledge Graph backed by Git-diffable knowledge/claims/*.md, "
            "hash-chained knowledge/events.jsonl, and a disposable WAL SQLite cache."
        ),
    )

    def _engine(project_root: str | None) -> KnowledgeGraphEngine:
        if project_root:
            return KnowledgeGraphEngine(Path(project_root))
        if default_project_root is not None:
            return KnowledgeGraphEngine(default_project_root)
        return _resolve_engine(None)

    @mcp.tool()
    def upsert_claim(
        claim_id: str,
        title: str,
        statement: str = "",
        kind: str = "claim",
        status: str = "proposed",
        regime: dict[str, Any] | None = None,
        artifacts: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
        conventions_sha256: str | None = None,
        layout_x: float | None = None,
        layout_y: float | None = None,
        cluster: str | None = None,
        color: str | None = None,
        pinned_layout: bool = False,
        actor: str = "agent",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Create or update a claim node (visual-only edits trigger zero staleness)."""
        engine = _engine(project_root)
        node = ClaimNode(
            id=claim_id,
            kind=ClaimKind(kind),
            title=title,
            statement=statement,
            status=EpistemicStatus(status),
            regime=regime or {},
            artifacts=[ArtifactRef.model_validate(a) for a in (artifacts or [])],
            tags=list(tags or []),
            conventions_sha256=conventions_sha256,
            layout_x=layout_x,
            layout_y=layout_y,
            cluster=cluster,
            color=color,
            pinned_layout=pinned_layout,
        )
        saved = engine.upsert_node(node, actor=actor)
        out: dict[str, Any] = dict(saved.model_dump(mode="json"))
        out["semantic_sha256"] = saved.semantic_sha256()
        return out

    @mcp.tool()
    def add_edge(
        source: str,
        target: str,
        kind: str,
        valence: float = 1.0,
        note: str = "",
        actor: str = "agent",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Add or update a directed typed edge between two knowledge-graph claims."""
        engine = _engine(project_root)
        edge = KnowledgeEdge(
            source=source,
            target=target,
            kind=EdgeKind(kind),
            valence=valence,
            note=note,
        )
        saved = engine.add_edge(edge, actor=actor)
        return dict(saved.model_dump(mode="json"))

    @mcp.tool()
    def get_claim(
        claim_id: str,
        project_root: str | None = None,
    ) -> dict[str, Any] | None:
        """Retrieve a claim node, its semantic SHA-256 hash, and its outgoing edges."""
        engine = _engine(project_root)
        result = engine.get_claim(claim_id)
        if result is None:
            return None
        node, edges = result
        return {
            "node": node.model_dump(mode="json"),
            "semantic_sha256": node.semantic_sha256(),
            "edges": [e.model_dump(mode="json") for e in edges],
        }

    @mcp.tool()
    def list_claims(
        kind: str | None = None,
        status: str | None = None,
        cluster: str | None = None,
        tag: str | None = None,
        project_root: str | None = None,
    ) -> list[dict[str, Any]]:
        """List claims in the knowledge graph with optional kind/status/cluster/tag filters."""
        engine = _engine(project_root)
        nodes = engine.list_nodes(
            kind=ClaimKind(kind) if kind else None,
            status=EpistemicStatus(status) if status else None,
            cluster=cluster,
            tag=tag,
        )
        return [
            {
                **node.model_dump(mode="json"),
                "semantic_sha256": node.semantic_sha256(),
            }
            for node in nodes
        ]

    @mcp.tool()
    def propagate_staleness(
        trigger_id: str,
        reason: str,
        actor: str = "agent",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Cycle-safe transitive staleness propagation reporting affected claims and manuscript files."""
        engine = _engine(project_root)
        report = engine.propagate_staleness(trigger_id, reason, actor=actor)
        return dict(report.model_dump(mode="json"))

    @mcp.tool()
    def refute_claim(
        claim_id: str,
        reason: str,
        evidence_id: str | None = None,
        actor: str = "agent",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Refute a claim/assumption and return full downstream blast radius and bottleneck assumptions."""
        engine = _engine(project_root)
        report = engine.refute_claim(
            claim_id, reason, evidence_id=evidence_id, actor=actor
        )
        return dict(report.model_dump(mode="json"))

    @mcp.tool()
    def slice_cone(
        target_claim_id: str,
        include_evidence: bool = True,
        max_depth: int | None = None,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Return the minimal clutter-sliced dependency subgraph for one claim or figure."""
        engine = _engine(project_root)
        cone = engine.slice_cone(
            target_claim_id,
            include_evidence=include_evidence,
            max_depth=max_depth,
        )
        return cone.model_dump(mode="json")

    @mcp.tool()
    def propose_refactor(
        title: str,
        rationale: str,
        operations: list[dict[str, Any]],
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Generate a reviewable Knowledge PR unified diff without mutating canonical files."""
        engine = _engine(project_root)
        proposal = engine.propose_refactor(title, rationale, operations)
        return dict(proposal.model_dump(mode="json"))

    @mcp.tool()
    def apply_proposal(
        proposal_id: str,
        actor: str = "human",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Apply a previously reviewed Knowledge PR proposal by ID to canonical Markdown files."""
        engine = _engine(project_root)
        applied = engine.apply_proposal(proposal_id, actor=actor)
        return {"proposal_id": proposal_id, "applied_nodes": applied}

    @mcp.tool()
    def verify_event_log(project_root: str | None = None) -> dict[str, Any]:
        """Verify the SHA-256 hash chain of `knowledge/events.jsonl` for tampering or corruption."""
        engine = _engine(project_root)
        return engine.verify_event_log().model_dump(mode="json")

    @mcp.tool()
    def rebuild_index(project_root: str | None = None) -> dict[str, Any]:
        """Rebuild the disposable `.research/kg.sqlite` cache strictly from `knowledge/claims/*.md`."""
        engine = _engine(project_root)
        count = engine.rebuild_index()
        return {"indexed_claims": count, "db_path": str(engine.db_path)}

    return mcp


mcp = build_mcp_server()


def main() -> None:
    """Run the `lemmata-kg-mcp` server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
