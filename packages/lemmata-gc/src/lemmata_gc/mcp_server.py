"""MCP server (`lemmata-gc-mcp`) exposing reference-aware reversible cleanup and worktree checks."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.models import CleanupPlan

from lemmata_gc.git_guard import check_worktree_safety as _check_worktree_safety
from lemmata_gc.reachability import collect_protected_references as _collect_protected_references
from lemmata_gc.sweeper import ReferenceAwareSweeper

mcp = create_mcp_server(
    "lemmata-gc",
    instructions=(
        "Reference-aware reversible workspace cleanup (two-phase SHA-256 confirmation tokens, "
        "14-day soft-trash quarantine) and gitignored-binary / unmerged-commit worktree guard."
    ),
)


@mcp.tool()
def plan_cleanup(
    candidate_paths: list[str],
    workspace_root: str = ".",
    protect_gitignored_binaries: bool = False,
) -> dict[str, Any]:
    """Plan cleanup for `candidate_paths`, returning eligible/blocked lists and `plan_token`."""
    sweeper = ReferenceAwareSweeper(Path(workspace_root).expanduser().resolve())
    plan = sweeper.plan_cleanup(
        [Path(p) for p in candidate_paths],
        protect_gitignored_binaries=protect_gitignored_binaries,
    )
    return dict(plan.model_dump(mode="json"))


@mcp.tool()
def execute_cleanup(
    plan: dict[str, Any],
    confirm_token: str,
    workspace_root: str = ".",
) -> list[dict[str, Any]]:
    """Execute a verified `CleanupPlan` by moving eligible items to `.research/trash/`."""
    sweeper = ReferenceAwareSweeper(Path(workspace_root).expanduser().resolve())
    parsed_plan = CleanupPlan.model_validate(plan)
    records = sweeper.execute_cleanup(parsed_plan, confirm_token=confirm_token)
    return [r.model_dump(mode="json") for r in records]


@mcp.tool()
def restore_trash(
    trash_id: str,
    workspace_root: str = ".",
    overwrite: bool = False,
) -> dict[str, Any]:
    """Restore a quarantined item from `.research/trash/` back to its original path."""
    sweeper = ReferenceAwareSweeper(Path(workspace_root).expanduser().resolve())
    restored = sweeper.restore_trash(trash_id, overwrite=overwrite)
    return {"trash_id": trash_id, "restored_path": str(restored)}


@mcp.tool()
def list_trash(workspace_root: str = ".") -> list[dict[str, Any]]:
    """List quarantined items currently held in `.research/trash/`."""
    sweeper = ReferenceAwareSweeper(Path(workspace_root).expanduser().resolve())
    return [r.model_dump(mode="json") for r in sweeper.list_trash()]


@mcp.tool()
def purge_expired_trash(
    workspace_root: str = ".",
    now_iso: str | None = None,
) -> list[dict[str, Any]]:
    """Permanently purge ONLY expired trash entries past their 14-day retention period."""
    sweeper = ReferenceAwareSweeper(Path(workspace_root).expanduser().resolve())
    now = datetime.fromisoformat(now_iso) if now_iso else None
    purged = sweeper.purge_expired(now=now)
    return [r.model_dump(mode="json") for r in purged]


@mcp.tool()
def check_worktree_safety(
    target_path: str = ".",
    base_ref: str | None = None,
) -> dict[str, Any]:
    """Inspect a worktree or directory for gitignored scientific binaries and unmerged commits."""
    report = _check_worktree_safety(Path(target_path).expanduser().resolve(), base_ref=base_ref)
    return report.model_dump(mode="json")


@mcp.tool()
def collect_protected_references(workspace_root: str = ".") -> list[dict[str, Any]]:
    """Return every artifact currently protected by manuscripts, KG claims, pinned runs, leases, or user pins."""
    idx = _collect_protected_references(Path(workspace_root).expanduser().resolve())
    return [r.model_dump(mode="json") for r in idx.all_references()]


def main() -> None:
    """Run the `lemmata-gc-mcp` server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
