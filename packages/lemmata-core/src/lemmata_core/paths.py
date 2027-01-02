"""Canonical workspace path resolution and confinement helpers."""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

PYTHON_ENV_DIR_NAMES: frozenset[str] = frozenset(
    {".venv", "venv", "site-packages", "dist-packages", "__pycache__"}
)
_PYTHON_PROJECT_MANIFESTS: frozenset[str] = frozenset({"pyproject.toml", "setup.py", "setup.cfg"})

_TEX_COMMENT_RE = re.compile(r"(?<!\\)%[^\n]*")
_TEX_STANDALONE_CLASS_RE = re.compile(r"\\documentclass(?:\s*\[[^\]]*\])?\s*\{\s*standalone\s*\}")
_TEX_BEGIN_DOC_RE = re.compile(r"\\begin\s*\{\s*document\s*\}")
_NON_FIGURE_TEX_STEMS = frozenset({"caption", "captions", "macros", "preamble", "palette", "style"})
_MAX_TEX_INSPECT_BYTES = 262_144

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


def is_standalone_tex_figure(path: Path) -> bool:
    """Return True iff `path` is a standalone LaTeX/TikZ figure (`\\documentclass[...]{standalone}`)."""
    if path.suffix.lower() != ".tex" or not path.is_file():
        return False
    stem = path.stem.lower()
    if stem in _NON_FIGURE_TEX_STEMS or stem.endswith(("-style", "_style")):
        return False
    try:
        with path.open("rb") as fh:
            raw = fh.read(_MAX_TEX_INSPECT_BYTES)
    except OSError:
        return False
    text = raw.decode("utf-8", errors="ignore")
    stripped = _TEX_COMMENT_RE.sub("", text)
    return bool(
        _TEX_STANDALONE_CLASS_RE.search(stripped) and _TEX_BEGIN_DOC_RE.search(stripped)
    )


def is_pyvenv_dir(path: Path) -> bool:
    """Return True iff `path` is a non-symlink PEP 405 virtualenv directory (`pyvenv.cfg`)."""
    try:
        return not path.is_symlink() and (path / "pyvenv.cfg").is_file()
    except OSError:
        return False


def is_third_party_python_dir(path: Path) -> bool:
    """Return True iff `path` is a PEP 405 virtualenv or PEP 376 `--target` package bundle."""
    try:
        if path.is_symlink():
            return False
        has_dist_info = False
        has_manifest = False
        with os.scandir(path) as entries:
            for entry in entries:
                name = entry.name
                if name == "pyvenv.cfg" and entry.is_file(follow_symlinks=False):
                    return True
                if name.endswith(".dist-info") and entry.is_dir(follow_symlinks=False):
                    has_dist_info = True
                elif name in _PYTHON_PROJECT_MANIFESTS and entry.is_file(follow_symlinks=False):
                    has_manifest = True
        return has_dist_info and not has_manifest
    except OSError:
        return False


def is_in_third_party_python_tree(workspace_root: Path, rel_path: str) -> bool:
    """Return True iff any parent directory of `rel_path` inside `workspace_root` is a Python env or package bundle."""
    parts = Path(rel_path).parts[:-1]
    curr = workspace_root
    for part in parts:
        if part in PYTHON_ENV_DIR_NAMES:
            return True
        curr = curr / part
        if is_third_party_python_dir(curr):
            return True
    return False
