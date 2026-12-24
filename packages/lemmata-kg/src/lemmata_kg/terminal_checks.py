"""Deterministic terminal pre/post checks; these do not mediate filesystem writes."""
from __future__ import annotations

import importlib.util
import os
from functools import lru_cache
from pathlib import Path
from types import ModuleType

from lemmata_core.models import ContextPacket

from lemmata_kg.synthesizer import _find_repo_root

_CHECKED_SUFFIXES = {'.py', '.tex', '.md', '.json', '.csv'}


@lru_cache(maxsize=1)
def _checks() -> ModuleType:
    # Reuse the packaged host hook's parsers, even when no host installed hooks.
    assets = _find_repo_root()
    path = assets / 'hooks/check_nan_and_conventions.py' if assets else None
    if path is None or not path.is_file():
        raise RuntimeError('Packaged convention/summary checks are unavailable.')
    spec = importlib.util.spec_from_file_location('lemmata_terminal_checks', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
    return dict(_checks().load_locked_conventions(root / 'conventions.yaml'))


def check_sources(root: Path, paths: set[str], locked: dict[str, str]) -> list[str]:
    checks = _checks()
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
                errors.extend(checks.check_conventions_text(text, locked, rel))
            elif path.suffix == '.json':
                errors.extend(checks.check_json_nonfinite(text, rel))
            elif path.suffix == '.csv':
                errors.extend(checks.check_csv_nonfinite(text, rel))
        except (OSError, UnicodeError) as exc:
            errors.append(f'{rel}: cannot check text ({exc}).')
    return errors
