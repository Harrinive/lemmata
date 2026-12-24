"""Recoverable multi-file publication, with all-member conflict preflight.

Advisory locking coordinates Lemmata writers. Noncooperating writers can still
race a filesystem check and replacement; conflicts already visible are preserved.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from lemmata_core.admission import write_state


def journal_path(target: Path) -> Path:
    return target.parent / f'.{target.name}.lemmata-publish.json'


def receipt_path(target: Path, transfer_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", transfer_id):
        raise ValueError("Invalid transfer identity")
    return target.parent / f'.{target.name}.lemmata-receipts' / f'{transfer_id}.json'


def identity(path: Path):
    if path.is_symlink():
        raise ValueError(f'Publication conflict: symlink {path}')
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f'Publication conflict: not a regular file {path}')
    st = path.stat()
    return [st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns,
            hashlib.sha256(path.read_bytes()).hexdigest()]


def sync_file(path: Path):
    with path.open('rb') as stream:
        os.fsync(stream.fileno())


def sync_dir(path: Path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def recover(target: Path) -> dict[str, Any] | None:
    """Rollback an interrupted batch, or return its already-committed receipt."""
    journal = journal_path(target)
    if not journal.exists():
        return None
    plan = json.loads(journal.read_text())
    if plan['target'] != str(target):
        raise ValueError('Publication journal target conflict')
    stage, backup = Path(plan['stage']), Path(plan['backup'])
    for directory, prefix in [(stage, '.lemmata-pull-'), (backup, '.lemmata-backup-')]:
        if directory.parent != target.parent or not directory.name.startswith(prefix) or directory.is_symlink():
            raise ValueError('Publication journal directory conflict')
    if plan['state'] == 'publishing':
        restore = []
        # Preflight the complete batch before touching ANY member.
        for member in plan['members']:
            rel = Path(member['path'])
            destination = target / rel
            if rel.is_absolute() or '..' in rel.parts or not destination.resolve().is_relative_to(target):
                raise ValueError('Publication path conflict')
            current = identity(destination)
            if current == member['before'] or current == member['backup_identity']:
                continue
            if current != member['after']:
                raise ValueError(f'Publication recovery conflict: changed {destination}')
            previous = backup / rel
            if member['before'] is not None and identity(previous) != member['backup_identity']:
                raise ValueError(f'Publication backup changed: {previous}')
            restore.append((destination, previous, member['before']))
        for destination, previous, before in restore:
            if before is None:
                destination.unlink()
            else:
                os.replace(previous, destination)
            sync_dir(destination.parent)
        receipt = None
    else:
        receipt = dict(plan['receipt'])
        if plan.get('transfer_id'):
            write_state(receipt_path(target, plan['transfer_id']), receipt)
    # The journal remains until all restoring writes are durable.
    if stage.exists():
        shutil.rmtree(stage)
    if backup.exists():
        shutil.rmtree(backup)
    journal.unlink()
    sync_dir(journal.parent)
    return receipt


def publish(stage: Path, target: Path, receipt: dict[str, Any], transfer_id: str | None = None) -> dict[str, Any]:
    target.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='.lemmata-backup-', dir=target.parent))
    journal = journal_path(target)
    members = []
    for source in sorted(stage.rglob('*')):
        if not source.is_file():
            continue
        rel = source.relative_to(stage)
        destination = target / rel
        before = identity(destination)
        saved = backup / rel
        if before is not None:
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, saved)
            sync_file(saved)
            sync_dir(saved.parent)
        sync_file(source)
        sync_dir(source.parent)
        members.append({'path': rel.as_posix(), 'before': before,
                        'after': identity(source), 'backup_identity': identity(saved)})
    plan = {'state': 'publishing', 'target': str(target), 'stage': str(stage),
            'backup': str(backup), 'members': members, 'receipt': receipt, 'transfer_id': transfer_id}
    write_state(journal, plan)
    try:
        for member in members:
            destination = target / member['path']
            if identity(destination) != member['before']:
                raise ValueError(f'Publication conflict: changed {destination}')
        for member in members:
            destination = target / member['path']
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / member['path'], destination)
            sync_dir(destination.parent)
        plan['state'] = 'completed'
        write_state(journal, plan)
    except BaseException:
        recover(target)
        raise
    result = recover(target)
    assert result is not None
    return result
