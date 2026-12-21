"""Workspace and `.venv` path resolution helpers for `lemmata-cli`."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def find_lemmata_root(start: Path | None = None) -> Path:
    """Locate the `lemmata` root containing `templates/` and `plugins/`."""
    env_root = os.environ.get("LEMMATA_ROOT")
    if env_root:
        candidate = Path(env_root).expanduser().resolve()
        if candidate.exists():
            return candidate

    probe = (start or Path(__file__).resolve()).resolve()
    for parent in [probe, *probe.parents]:
        if (parent / "templates").is_dir() and (parent / "plugins").is_dir():
            return parent

    bundled = Path(__file__).resolve().parent / "_bundled"
    if (bundled / "templates").is_dir() and (bundled / "plugins").is_dir():
        return bundled

    return Path.cwd().resolve()


def find_venv_bin(lemmata_root: Path | None = None) -> Path:
    """Locate the virtual environment executable directory without dereferencing symlinks."""
    root = lemmata_root or find_lemmata_root()
    for rel in ((".venv", "bin"), (".venv", "Scripts")):
        venv_bin = root.joinpath(*rel)
        if venv_bin.is_dir():
            return Path(os.path.abspath(venv_bin))
    return Path(os.path.abspath(sys.executable)).parent
