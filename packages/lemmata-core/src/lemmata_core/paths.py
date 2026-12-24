"""Canonical workspace path resolution and confinement helpers."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

fcntl: Any
try:
    import fcntl as _fcntl

    fcntl = _fcntl
except ImportError:
    fcntl = None


@contextlib.contextmanager
def file_lock(target_path: Path) -> Iterator[None]:
    """Acquire an exclusive advisory lock on a sibling `.lock` file across processes and threads."""
    resolved = Path(target_path).expanduser().resolve()
    lock_path = resolved.parent / f".{resolved.name}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as fh:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def resolve_workspace_file(workspace_root: Path, raw_path: str, *,
                           line_start: int | None = None, line_end: int | None = None) -> str | None:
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
    if line_start is not None or line_end is not None:
        try:
            count = len(resolved.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeError):
            return None
        first = line_start if line_start is not None else 1
        last = line_end if line_end is not None else first
        if not 1 <= first <= last <= count:
            return None
    return resolved.relative_to(root_resolved).as_posix()
