"""Deterministic terminal pre/post checks; these do not mediate filesystem writes."""
from __future__ import annotations

import os
from pathlib import Path

import lemmata_core.hooks.check_conventions as _checks_mod
from lemmata_core.config import CONVENTIONS_REL
from lemmata_core.models import ContextPacket

_CHECKED_SUFFIXES = {'.py', '.tex', '.md', '.json', '.csv'}


def source_snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Metadata inventory for changed-text detection, excluding hidden/build trees.

    This deliberately does not claim an adversarial file-write boundary. Files
    with unchanged size and restored mtime or writes inside excluded trees need
    native host interception or an explicitly invoked check.
    """
    found = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in {'node_modules', '__pycache__'}
                   and not (Path(directory) / d).is_symlink()]
        for name in files:
            path = Path(directory) / name
            if path.suffix not in _CHECKED_SUFFIXES or path.is_symlink():
                continue
            stat = path.stat()
            found[str(path.relative_to(root))] = (stat.st_mtime_ns, stat.st_size)
    return found


def artifact_sources(root: Path, packet: ContextPacket) -> set[str]:
    return {artifact['file'] for node in packet.cone_nodes for artifact in node.get('artifacts', [])
            if artifact.get('file') and Path(artifact['file']).suffix in _CHECKED_SUFFIXES}


def load_terminal_conventions(root: Path) -> dict[str, str]:
    return dict(_checks_mod.load_locked_conventions(root / CONVENTIONS_REL))


def check_sources(root: Path, paths: set[str], locked: dict[str, str]) -> list[str]:
    errors: list[str] = []
    for rel in sorted(paths):
        path = (root / rel).resolve()
        if not path.is_relative_to(root):
            errors.append(f'{rel}: source lies outside the workspace; not checked.')
            continue
        if not path.is_file():
            errors.append(f'{rel}: source is missing; not checked.')
            continue
        try:
            text = path.read_text(encoding='utf-8')
            if path.suffix in {'.py', '.tex', '.md'}:
                errors.extend(_checks_mod.check_conventions_text(text, locked, rel))
            elif path.suffix == '.json':
                errors.extend(_checks_mod.check_json_nonfinite(text, rel))
            elif path.suffix == '.csv':
                errors.extend(_checks_mod.check_csv_nonfinite(text, rel))
        except (OSError, UnicodeError) as exc:
            errors.append(f'{rel}: cannot check text ({exc}).')
    return errors
