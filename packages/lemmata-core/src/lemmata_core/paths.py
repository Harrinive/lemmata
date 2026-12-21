"""Canonical workspace path resolution and confinement helpers."""

from __future__ import annotations

from pathlib import Path


def resolve_workspace_file(workspace_root: Path, raw_path: str) -> str | None:
    """Return workspace-relative POSIX path iff `raw_path` exists strictly inside `workspace_root`."""
    cleaned = raw_path.strip()
    if not cleaned:
        return None
    root_resolved = Path(workspace_root).resolve()
    candidate = Path(cleaned)
    if not candidate.is_absolute() and ".." in candidate.parts:
        return None
    try:
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (root_resolved / candidate).resolve()
        )
    except OSError:
        return None
    if not resolved.is_relative_to(root_resolved) or not resolved.exists():
        return None
    return resolved.relative_to(root_resolved).as_posix()
