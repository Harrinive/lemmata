"""Supervisor-owned policy for the local managed HPC submission boundary.

This state does not govern direct SSH, external schedulers, or other workspaces.
Remote jobs retain their reservations when the originating supervisor exits.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from lemmata_core.paths import file_lock


def write_state(path: Path, data: dict[str, Any]) -> None:
    """Durably replace one domain record. Callers own the read/modify/write lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f'.{path.name}.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def configure_admission(root: Path, scope: str, max_cluster_jobs: int | None) -> None:
    """Create an immutable named policy from the supervisor's selected task estimate."""
    if not scope or (max_cluster_jobs is not None and (type(max_cluster_jobs) is not int or max_cluster_jobs < 0)):
        raise ValueError('Expected scope and nonnegative job estimate (or None)')
    path = Path(root) / '.research/cluster_admission.json'
    policy = {'max_cluster_jobs': max_cluster_jobs}
    with file_lock(path):
        data = json.loads(path.read_text()) if path.exists() else {'scopes': {}}
        previous = data['scopes'].get(scope)
        if previous is not None and previous != policy:
            raise ValueError('Admission scope already has a different policy')
        data['scopes'][scope] = policy
        write_state(path, data)
