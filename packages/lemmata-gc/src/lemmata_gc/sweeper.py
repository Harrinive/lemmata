"""Reference-aware two-phase reversible workspace sweeper and Unix `-pgid` process reaper."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import shutil
import signal
import stat
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from lemmata_core.config import TRASH_REL
from lemmata_core.models import (
    CleanupCandidate,
    CleanupPlan,
    ProtectedReference,
    TrashRecord,
)

from lemmata_gc.git_guard import (
    DEFAULT_SCIENTIFIC_BINARY_GLOBS,
    check_worktree_safety,
    is_scientific_binary,
    require_untracked,
)
from lemmata_gc.reachability import ReachabilityCollector


def validate_cleanup_path(path: Path, root: Path) -> None:
    """Require a lexical descendant with no symlink components, including the leaf."""
    if path == root or not path.is_relative_to(root) or ".." in path.parts:
        raise ValueError(f"Path is workspace root or escapes workspace root: {path}")
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if part.casefold() == ".git":
            raise ValueError("Protected internal Git directory.")
        if current.is_symlink():
            raise ValueError(f"Refusing cleanup through symlink: {current}")


def _snapshot(path: Path) -> tuple[int, str]:
    rows = []
    size = 0
    pending = [path]
    while pending:
        entry = pending.pop()
        st = entry.lstat()
        if stat.S_ISLNK(st.st_mode):
            raise ValueError(f"Refusing cleanup of symlink: {entry}")
        if entry.name.casefold() == ".git":
            raise ValueError("Protected internal Git directory.")
        if stat.S_ISDIR(st.st_mode):
            pending.extend(sorted(entry.iterdir(), reverse=True))
        elif stat.S_ISREG(st.st_mode):
            size += st.st_size
        rows.append((str(entry.relative_to(path)), st.st_dev, st.st_ino,
                     st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
    return size, json.dumps(rows, separators=(",", ":"))


@contextlib.contextmanager
def _directory_fd(path: Path) -> Iterator[int]:
    if os.rename not in os.supports_dir_fd:
        raise ValueError("Cleanup requires directory-relative rename support.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _quarantine(src: Path, dst: Path, candidate: CleanupCandidate, root: Path) -> str | None:
    validate_cleanup_path(src, root)
    with _directory_fd(src.parent) as parent, _directory_fd(dst.parent) as slot:
        digest = None
        if stat.S_ISREG(os.stat(src.name, dir_fd=parent, follow_symlinks=False).st_mode):
            fd = os.open(src.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            with os.fdopen(fd, "rb") as fh:
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
        validate_cleanup_path(src, root)
        require_untracked(src)
        if _snapshot(src) != (candidate.size_bytes, candidate.file_identity):
            raise ValueError(f"Cleanup plan is stale: {candidate.path} changed.")
        os.rename(src.name, dst.name, src_dir_fd=parent, dst_dir_fd=slot)
        return digest


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _compute_plan_token(
    workspace_root: str,
    eligible: Sequence[CleanupCandidate],
    blocked: Sequence[CleanupCandidate],
    protect_gitignored_binaries: bool,
    binary_globs: Sequence[str],
) -> str:
    """Compute a deterministic SHA-256 confirmation token binding exact eligible & blocked paths."""
    canonical = {
        "version": 2,
        "workspace_root": workspace_root,
        "protect_gitignored_binaries": protect_gitignored_binaries,
        "binary_globs": list(binary_globs),
        "eligible": sorted(
            [
                {
                    "path": c.path,
                    "size_bytes": c.size_bytes,
                    "file_identity": c.file_identity,
                    "is_gitignored_binary": c.is_gitignored_binary,
                }
                for c in eligible
            ],
            key=lambda x: str(x["path"]),
        ),
        "blocked": sorted(c.path for c in blocked),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_iso_utc(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def kill_process_group(
    pid: int,
    *,
    grace_seconds: float = 2.0,
    poll_interval: float = 0.1,
    dry_run: bool = False,
    allow_self_pgid: bool = False,
    getpgid_fn: Callable[[int], int] | None = None,
    killpg_fn: Callable[[int, int], None] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Unix safe `-pgid` cascade kill helper (SIGTERM -> grace period -> SIGKILL).

    Supports `dry_run=True` and injectable `getpgid_fn`/`killpg_fn`/`sleep_fn` hooks
    so unit tests verify full escalation logic without spawning or killing real processes.
    """
    if pid <= 1:
        raise ValueError(f"Refusing to signal system/invalid PID: {pid}")

    if getpgid_fn is None and not hasattr(os, "getpgid"):
        if dry_run:
            return {
                "pid": pid,
                "pgid": pid,
                "signals_sent": [],
                "planned_signals": ["SIGTERM"],
                "grace_seconds": grace_seconds,
                "terminated": False,
                "dry_run": True,
            }
        os.kill(pid, signal.SIGTERM)
        return {
            "pid": pid,
            "pgid": pid,
            "signals_sent": ["SIGTERM"],
            "terminated": True,
            "dry_run": False,
        }

    _getpgid = getpgid_fn or os.getpgid
    _killpg = killpg_fn or os.killpg
    _sleep = sleep_fn or time.sleep

    try:
        pgid = _getpgid(pid)
    except ProcessLookupError:
        return {
            "pid": pid,
            "pgid": None,
            "signals_sent": [],
            "terminated": True,
            "dry_run": dry_run,
            "detail": "Process already exited.",
        }

    if pgid <= 1:
        raise ValueError(f"Refusing to signal system/invalid PGID: {pgid}")

    if not allow_self_pgid and getpgid_fn is None and hasattr(os, "getpgrp") and pgid == os.getpgrp():
        raise ValueError(f"Refusing to kill current process group (pgid={pgid}).")

    if dry_run:
        return {
            "pid": pid,
            "pgid": pgid,
            "signals_sent": [],
            "planned_signals": ["SIGTERM", "SIGKILL"],
            "grace_seconds": grace_seconds,
            "terminated": False,
            "dry_run": True,
        }

    signals_sent: list[str] = []
    try:
        _killpg(pgid, signal.SIGTERM)
        signals_sent.append("SIGTERM")
    except ProcessLookupError:
        return {
            "pid": pid,
            "pgid": pgid,
            "signals_sent": signals_sent,
            "terminated": True,
            "dry_run": False,
        }

    # Wait up to grace_seconds for the process group to exit cleanly.
    waited = 0.0
    step = max(0.01, min(poll_interval, grace_seconds if grace_seconds > 0 else 0.01))
    still_alive = True
    while waited < grace_seconds:
        try:
            _killpg(pgid, 0)
        except ProcessLookupError:
            still_alive = False
            break
        sleep_chunk = min(step, grace_seconds - waited)
        _sleep(sleep_chunk)
        waited += sleep_chunk

    if still_alive:
        try:
            _killpg(pgid, 0)
        except ProcessLookupError:
            still_alive = False

    if still_alive:
        try:
            force_sig = getattr(signal, "SIGKILL", signal.SIGTERM)
            _killpg(pgid, force_sig)
            signals_sent.append("SIGKILL" if force_sig != signal.SIGTERM else "SIGTERM")
        except ProcessLookupError:
            pass

    return {
        "pid": pid,
        "pgid": pgid,
        "signals_sent": signals_sent,
        "terminated": True,
        "dry_run": False,
    }


class ReferenceAwareSweeper:
    """Reference-aware, two-phase, reversible workspace cleaner implementing `CleanupOracleAdapter`."""

    adapter_id: str = "lemmata-gc"

    def __init__(
        self,
        workspace_root: Path,
        *,
        trash_dir: Path | None = None,
        retention_days: int = 14,
        binary_globs: Sequence[str] = DEFAULT_SCIENTIFIC_BINARY_GLOBS,
    ) -> None:
        self.workspace_root = workspace_root.expanduser().resolve()
        self.trash_dir = (
            trash_dir.expanduser().resolve()
            if trash_dir is not None
            else self.workspace_root / TRASH_REL
        )
        self.index_path = self.trash_dir / "index.json"
        self.retention_days = retention_days
        self.binary_globs = tuple(binary_globs)

    def _display_path(self, resolved: Path) -> str:
        try:
            return resolved.relative_to(self.workspace_root).as_posix()
        except ValueError:
            return str(resolved)

    def _load_index(self) -> list[TrashRecord]:
        if self.index_path.is_relative_to(self.workspace_root):
            validate_cleanup_path(self.index_path, self.workspace_root)
        if not self.index_path.is_file():
            return []
        raw = json.loads(self.index_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [TrashRecord.model_validate(item) for item in raw]

    def _save_index(self, records: Sequence[TrashRecord]) -> None:
        payload = json.dumps([r.model_dump(mode="json") for r in records], indent=2) + "\n"
        _atomic_write_text(self.index_path, payload)

    def list_trash(self) -> list[TrashRecord]:
        """Return all currently quarantined `TrashRecord` items."""
        return self._load_index()

    def plan_cleanup(
        self,
        candidate_paths: list[Path],
        *,
        protect_gitignored_binaries: bool = False,
        now: datetime | None = None,
    ) -> CleanupPlan:
        """Partition `candidate_paths` into `eligible` vs `blocked` and sign a SHA-256 plan token."""
        reach = ReachabilityCollector(self.workspace_root, now=now).collect()

        eligible: list[CleanupCandidate] = []
        blocked: list[CleanupCandidate] = []
        seen: set[Path] = set()

        for raw in candidate_paths:
            path = self.workspace_root / raw
            if path in seen:
                continue
            seen.add(path)
            display = self._display_path(path)
            try:
                validate_cleanup_path(path, self.workspace_root)
                if path.is_relative_to(self.trash_dir) or self.trash_dir.is_relative_to(path):
                    raise ValueError("Protected trash quarantine directory.")
                size_bytes, identity = _snapshot(path)
                require_untracked(path)
            except (OSError, ValueError) as exc:
                blocked.append(CleanupCandidate(path=display, size_bytes=0, reason=str(exc)))
                continue

            refs: list[ProtectedReference] = reach.references_for(path)

            # Check whether candidate is (or contains) a gitignored scientific binary or unmerged repo.
            guard = check_worktree_safety(path, binary_globs=self.binary_globs)
            has_gitignored_bin = bool(guard.gitignored_binaries) or (
                is_scientific_binary(path, self.binary_globs)
                and bool(guard.gitignored_binaries or guard.untracked_binaries)
            )

            if refs:
                ref_summary = "; ".join(f"{r.root_kind.value}:{r.referrer}" for r in refs)
                blocked.append(
                    CleanupCandidate(
                        path=display,
                        size_bytes=size_bytes,
                        reason=f"Protected by active reference(s): {ref_summary}",
                        is_gitignored_binary=has_gitignored_bin,
                        protected_by=refs,
                    )
                )
                continue

            if guard.unmerged_commits:
                blocked.append(
                    CleanupCandidate(
                        path=display,
                        size_bytes=size_bytes,
                        reason=(
                            f"Git worktree/repo contains {len(guard.unmerged_commits)} "
                            f"unmerged commit(s)."
                        ),
                        is_gitignored_binary=has_gitignored_bin,
                    )
                )
                continue

            if protect_gitignored_binaries and has_gitignored_bin:
                blocked.append(
                    CleanupCandidate(
                        path=display,
                        size_bytes=size_bytes,
                        reason=(
                            "Contains gitignored/untracked scientific binary artifact(s); "
                            "archive or explicitly allow before cleanup."
                        ),
                        is_gitignored_binary=True,
                    )
                )
                continue

            reason = (
                "Unreferenced gitignored scientific binary (will be soft-trashed for "
                f"{self.retention_days} days)"
                if has_gitignored_bin
                else f"Unreferenced artifact eligible for {self.retention_days}-day soft-trash"
            )
            eligible.append(
                CleanupCandidate(
                    path=display,
                    size_bytes=size_bytes,
                    reason=reason,
                    file_identity=identity,
                    is_gitignored_binary=has_gitignored_bin,
                )
            )

        selected = {Path(c.path) for c in eligible}
        eligible = [c for c in eligible if selected.isdisjoint(Path(c.path).parents)]
        plan_token = _compute_plan_token(
            str(self.workspace_root), eligible, blocked,
            protect_gitignored_binaries, self.binary_globs,
        )
        total_reclaim = sum(c.size_bytes for c in eligible)
        return CleanupPlan(
            plan_token=plan_token,
            workspace_root=str(self.workspace_root),
            eligible=eligible,
            blocked=blocked,
            total_reclaim_bytes=total_reclaim,
            protect_gitignored_binaries=protect_gitignored_binaries,
            binary_globs=list(self.binary_globs),
        )

    def execute_cleanup(
        self,
        plan: CleanupPlan,
        confirm_token: str,
        *,
        now: datetime | None = None,
    ) -> list[TrashRecord]:
        """Execute a verified `CleanupPlan` by moving eligible items to `.lemmata/trash/<id>/`.

        Fail-closed: rejects empty, mismatched, or tampered plan tokens without touching any files.
        """
        if not confirm_token or not plan.plan_token:
            raise ValueError("Confirmation token is required to execute cleanup.")

        recomputed = _compute_plan_token(
            plan.workspace_root, plan.eligible, plan.blocked,
            plan.protect_gitignored_binaries, plan.binary_globs,
        )
        if not (
            hmac.compare_digest(confirm_token, plan.plan_token)
            and hmac.compare_digest(plan.plan_token, recomputed)
        ):
            raise ValueError(
                "Cleanup confirmation token mismatch or tampered plan (fail-closed)."
            )

        if Path(plan.workspace_root).resolve() != self.workspace_root:
            raise ValueError(
                f"Plan workspace_root '{plan.workspace_root}' does not match sweeper root "
                f"'{self.workspace_root}'."
            )

        if list(self.binary_globs) != plan.binary_globs:
            raise ValueError("Cleanup protection settings changed; generate a fresh plan.")
        fresh = self.plan_cleanup(
            [Path(c.path) for c in [*plan.eligible, *plan.blocked]],
            protect_gitignored_binaries=plan.protect_gitignored_binaries,
            now=now,
        )
        if fresh.plan_token != plan.plan_token:
            reasons = "; ".join(c.reason for c in fresh.blocked)
            raise ValueError(f"Cleanup plan is stale: files or references changed. {reasons}")

        ts_now = now or datetime.now(UTC)
        if ts_now.tzinfo is None:
            ts_now = ts_now.replace(tzinfo=UTC)
        expires_at = ts_now + timedelta(days=self.retention_days)

        existing_records = self._load_index()
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        created: list[TrashRecord] = []

        for candidate in plan.eligible:
            src = self.workspace_root / candidate.path
            trash_id = f"tr-{ts_now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
            slot_dir = self.trash_dir / trash_id
            dst = slot_dir / src.name
            try:
                slot_dir.mkdir()
                digest = _quarantine(src, dst, candidate, self.workspace_root)
            except (ValueError, OSError) as exc:
                if not isinstance(exc, FileExistsError):
                    with contextlib.suppress(OSError):
                        slot_dir.rmdir()
                if created:
                    self._save_index(existing_records)
                raise ValueError(f"Cleanup refused for {candidate.path}: {exc}") from exc

            rec = TrashRecord(
                trash_id=trash_id,
                original_path=str(src),
                trash_path=str(dst),
                sha256=digest,
                size_bytes=candidate.size_bytes,
                deleted_at=ts_now.isoformat(timespec="seconds"),
                expires_at=expires_at.isoformat(timespec="seconds"),
                reason=candidate.reason,
            )
            created.append(rec)
            existing_records.append(rec)

        self._save_index(existing_records)
        return created

    def restore_trash(self, trash_id: str, *, overwrite: bool = False) -> Path:
        """Atomically restore a quarantined item from `.lemmata/trash/` back to its original path."""
        records = self._load_index()
        target_idx: int | None = None
        for idx, rec in enumerate(records):
            if rec.trash_id == trash_id:
                target_idx = idx
                break
        if target_idx is None:
            raise KeyError(f"Unknown trash_id: {trash_id}")

        rec = records[target_idx]
        trash_path = Path(rec.trash_path)
        original_path = Path(rec.original_path)

        validate_cleanup_path(trash_path, self.trash_dir)
        validate_cleanup_path(original_path, self.workspace_root)
        if not trash_path.exists() and not trash_path.is_symlink():
            raise FileNotFoundError(f"Quarantined payload missing on disk: {trash_path}")
        if (original_path.exists() or original_path.is_symlink()) and not overwrite:
            raise FileExistsError(
                f"Original path already exists (refusing to overwrite): {original_path}"
            )

        original_path.parent.mkdir(parents=True, exist_ok=True)
        if overwrite and (original_path.exists() or original_path.is_symlink()):
            require_untracked(original_path)
            if original_path.is_dir() and not original_path.is_symlink():
                shutil.rmtree(original_path)
            else:
                original_path.unlink()

        shutil.move(str(trash_path), str(original_path))
        slot_dir = trash_path.parent
        if slot_dir != self.trash_dir and slot_dir.is_dir():
            with contextlib.suppress(OSError):
                slot_dir.rmdir()

        remaining = [r for i, r in enumerate(records) if i != target_idx]
        self._save_index(remaining)
        return original_path

    def purge_expired(self, now: datetime | None = None) -> list[TrashRecord]:
        """Permanently delete ONLY expired trash items past their retention deadline."""
        ts_now = now or datetime.now(UTC)
        if ts_now.tzinfo is None:
            ts_now = ts_now.replace(tzinfo=UTC)

        records = self._load_index()
        kept: list[TrashRecord] = []
        purged: list[TrashRecord] = []

        for rec in records:
            exp = _parse_iso_utc(rec.expires_at)
            if exp <= ts_now:
                trash_path = Path(rec.trash_path)
                validate_cleanup_path(trash_path, self.trash_dir)
                slot_dir = trash_path.parent
                if slot_dir != self.trash_dir:
                    if slot_dir.exists():
                        shutil.rmtree(slot_dir)
                elif trash_path.exists() or trash_path.is_symlink():
                    if trash_path.is_dir() and not trash_path.is_symlink():
                        shutil.rmtree(trash_path)
                    else:
                        trash_path.unlink()
                purged.append(rec)
            else:
                kept.append(rec)

        if purged:
            self._save_index(kept)
        return purged
