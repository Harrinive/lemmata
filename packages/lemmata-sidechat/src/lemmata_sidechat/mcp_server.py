"""MCP server (`lemmata-sidechat-mcp`) for the Recursive Artifact-Anchored Side-Chat Tree."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.models import ClaimKind
from lemmata_core.sidechat import ContextMode, SideChatTurn
from lemmata_kg.engine import KnowledgeGraphEngine

from lemmata_sidechat.tree import SideChatTreeStore, parse_artifact_anchor


def _resolve_store(project_root: str | None = None) -> SideChatTreeStore:
    root = Path(project_root or os.environ.get("LEMMATA_PROJECT_ROOT") or Path.cwd())
    return SideChatTreeStore(root)


def build_mcp_server(default_project_root: Path | None = None) -> Any:
    """Create and configure the `lemmata-sidechat` MCP server with all 10 required tools."""
    mcp = create_mcp_server(
        "lemmata-sidechat",
        instructions=(
            "Recursive artifact-anchored Side-Chat Tree with 3-mode KV-cache-safe prompt "
            "prefix assembly, host-enforced read-only tool guards, draft-only merge-back, "
            "and Knowledge Graph claim promotion."
        ),
    )

    def _store(project_root: str | None) -> SideChatTreeStore:
        if project_root:
            return SideChatTreeStore(Path(project_root))
        if default_project_root is not None:
            return SideChatTreeStore(default_project_root)
        return _resolve_store(None)

    def _kg(project_root: str | None) -> KnowledgeGraphEngine:
        if project_root:
            return KnowledgeGraphEngine(Path(project_root))
        if default_project_root is not None:
            return KnowledgeGraphEngine(default_project_root)
        return KnowledgeGraphEngine(
            Path(os.environ.get("LEMMATA_PROJECT_ROOT") or Path.cwd())
        )

    @mcp.tool()
    def create_tree(
        title: str,
        initial_turns: list[dict[str, Any]] | None = None,
        tree_id: str | None = None,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Create a new Level-0 side-chat tree root."""
        store = _store(project_root)
        turns = [
            SideChatTurn(
                turn_index=idx,
                role=t["role"],
                content=str(t["content"]),
            )
            for idx, t in enumerate(initial_turns or [])
        ]
        root = store.create_root(title, initial_turns=turns, tree_id=tree_id)
        tree = store.get_tree(root.id)
        return {
            "tree_id": tree.tree_id if tree else tree_id,
            "root": dict(root.model_dump(mode="json")),
        }

    @mcp.tool()
    def spawn_sidechat(
        parent_id: str,
        title: str,
        parent_turn_index: int | None = None,
        anchor_target: str | None = None,
        anchor_kind: Literal[
            "turn", "file_span", "equation", "hdf5_slice", "run_card", "claim", "plot"
        ]
        | None = None,
        anchor_excerpt: str = "",
        context_mode: str = "prefix_fork",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Spawn an arbitrary-depth side-chat branch from any parent turn or artifact anchor."""
        store = _store(project_root)
        anchor = (
            parse_artifact_anchor(
                anchor_target, kind=anchor_kind, excerpt=anchor_excerpt
            )
            if anchor_target
            else None
        )
        node = store.spawn_branch(
            parent_id,
            title,
            parent_turn_index=parent_turn_index,
            anchor=anchor,
            context_mode=ContextMode(context_mode),
        )
        return dict(node.model_dump(mode="json"))

    @mcp.tool()
    def append_turn(
        branch_id: str,
        role: Literal["user", "assistant", "tool"],
        content: str,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Append a user, assistant, or tool turn to a side-chat branch."""
        store = _store(project_root)
        turn = store.append_turn(branch_id, role, content)
        return dict(turn.model_dump(mode="json"))

    @mcp.tool()
    def assemble_prompt(
        branch_id: str,
        static_system_prompt: str,
        recent_verbatim_turns: int = 2,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Assemble KV-cache-safe prompt prefix + tail messages across the 3 context modes."""
        store = _store(project_root)
        return store.assemble_prompt_prefix(
            branch_id,
            static_system_prompt=static_system_prompt,
            recent_verbatim_turns=recent_verbatim_turns,
        )

    @mcp.tool()
    def toggle_context_edge(
        branch_id: str,
        ancestor_id: str,
        connected: bool,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Disconnect or reconnect an ancestor's context contribution on a branch."""
        store = _store(project_root)
        node = (
            store.reconnect_ancestor(branch_id, ancestor_id)
            if connected
            else store.disconnect_ancestor(branch_id, ancestor_id)
        )
        return dict(node.model_dump(mode="json"))

    @mcp.tool()
    def set_fold_state(
        branch_id: str,
        fold_state: Literal["dot", "capsule", "expanded"],
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Set UI fold state (`dot`, `capsule`, or `expanded`) on a branch."""
        store = _store(project_root)
        node = store.set_fold_state(branch_id, fold_state)
        return dict(node.model_dump(mode="json"))

    @mcp.tool()
    def distill_draft(
        branch_id: str,
        bullets: list[str],
        suggested_claim_title: str | None = None,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Produce a draft-only XML-escaped quote takeaway (never mutates parent thread)."""
        store = _store(project_root)
        draft = store.distill_to_draft(
            branch_id, bullets, suggested_claim_title=suggested_claim_title
        )
        return dict(draft.model_dump(mode="json"))

    @mcp.tool()
    def promote_to_claim(
        branch_id: str,
        title: str,
        bullets: list[str],
        claim_id: str | None = None,
        kind: str = "claim",
        actor: str = "sidechat",
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Promote a distilled side-chat takeaway into a grounded `ClaimNode` in `lemmata-kg`."""
        store = _store(project_root)
        kg = _kg(project_root)
        saved = store.promote_to_claim(
            branch_id,
            kg,
            title,
            bullets,
            claim_id=claim_id,
            kind=ClaimKind(kind),
            actor=actor,
        )
        return dict(saved.model_dump(mode="json"))

    @mcp.tool()
    def cascade_delete(
        branch_id: str,
        project_root: str | None = None,
    ) -> dict[str, Any]:
        """Cascade-delete a branch and all descendants bottom-up (deepest first)."""
        store = _store(project_root)
        deleted = store.cascade_delete(branch_id)
        return {"deleted_order": deleted, "count": len(deleted)}

    @mcp.tool()
    def get_tree(
        tree_or_branch_id: str,
        project_root: str | None = None,
    ) -> dict[str, Any] | None:
        """Retrieve a full side-chat tree plus breadcrumbs if `tree_or_branch_id` is a branch."""
        store = _store(project_root)
        tree = store.get_tree(tree_or_branch_id)
        if tree is None:
            return None
        out: dict[str, Any] = dict(tree.model_dump(mode="json"))
        if tree_or_branch_id in tree.nodes:
            out["breadcrumbs"] = store.breadcrumbs(tree_or_branch_id)
        return out

    return mcp


mcp = build_mcp_server()


def main() -> None:
    """Run the `lemmata-sidechat-mcp` server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
