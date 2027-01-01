"""Cross-host single-flight debounced curation trigger and worker (ADR 0009 W3)."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lemmata_core.config import (
    LOCAL_STATE_DIR,
    CuratorConfig,
    is_initialized_workspace,
    load_lemmata_config,
    workspace_config_path,
)
from lemmata_core.paths import file_lock
from lemmata_core.telemetry import emit_trace

from lemmata_kg.curator import BackgroundKnowledgeCurator, CurationReport
from lemmata_kg.markdown_store import _atomic_write_text

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None  # type: ignore[assignment]

_WORKER_LOCK_REL = f"{LOCAL_STATE_DIR}/curator_worker.lock"
_WORKER_LOG_REL = f"{LOCAL_STATE_DIR}/curator_worker.log"
_WORKER_LOG_MAX_BYTES = 2 * 1024 * 1024
_DEBOUNCE_REL = f"{LOCAL_STATE_DIR}/curator_debounce.json"
_DISABLE_ENV = "LEMMATA_DISABLE_AUTO_CURATE"
_BACKEND_ERROR_SKIP_REASONS = frozenset(
    {"backend_timeout", "backend_validation_error", "backend_error"}
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _worker_lock_path(root: Path) -> Path:
    return root / _WORKER_LOCK_REL


def _debounce_path(root: Path) -> Path:
    return root / _DEBOUNCE_REL


def _is_worker_lock_held(root: Path) -> bool:
    if fcntl is None:
        return False
    lock_path = _worker_lock_path(root)
    if not lock_path.exists():
        return False
    try:
        with lock_path.open("a+", encoding="utf-8") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                return False
    except OSError:
        return False


def _write_debounce_deadline(root: Path, *, due_epoch: float, reason: str) -> None:
    path = _debounce_path(root)
    with file_lock(path):
        existing: dict[str, Any] = {}
        if path.is_file():
            with contextlib.suppress(OSError, json.JSONDecodeError):
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = dict(raw)
        existing.update(
            {
                "schema_version": 1,
                "due_epoch": round(float(due_epoch), 3),
                "reason": reason,
                "updated_at": _utc_now_iso(),
            }
        )
        _atomic_write_text(path, json.dumps(existing, indent=2) + "\n")


def _record_worker_pass(
    root: Path,
    *,
    duration_ms: float,
    report: CurationReport | None = None,
    exc: Exception | None = None,
) -> None:
    finished_at = _utc_now_iso()
    worker_status: Literal["ok", "error", "skipped"]
    if exc is not None:
        worker_status = "error"
        skip_reason = ""
        created_claims = 0
        updated_claims = 0
        created_edges = 0
        worker_error = f"{type(exc).__name__}: {str(exc)[:400]}"
        trace_detail: dict[str, Any] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    else:
        assert report is not None
        if (
            report.skipped
            and report.backend_used is None
            and report.skip_reason in _BACKEND_ERROR_SKIP_REASONS
        ):
            worker_status = "error"
            worker_error = "; ".join(report.warnings[-2:])[:400] or report.skip_reason
        else:
            worker_status = "skipped" if report.skipped else "ok"
            worker_error = ""
        skip_reason = report.skip_reason
        created_claims = len(report.created_claims)
        updated_claims = len(report.updated_claims)
        created_edges = report.created_edges
        trace_detail = {
            "created_claims": created_claims,
            "updated_claims": updated_claims,
            "created_edges": created_edges,
            "removed_edges": report.removed_edges,
            "proposals_created": len(report.proposals_created),
            "skip_reason": skip_reason,
            "backend": report.backend_used,
        }

    history_entry = {
        "finished_at": finished_at,
        "status": worker_status,
        "skip_reason": skip_reason,
        "created_claims": created_claims,
        "updated_claims": updated_claims,
        "created_edges": created_edges,
        "error": worker_error,
    }
    status_fields: dict[str, Any] = {
        "last_worker_status": worker_status,
        "last_worker_finished_at": finished_at,
        "last_worker_created_claims": created_claims,
        "last_worker_updated_claims": updated_claims,
        "last_worker_skip_reason": skip_reason,
        "last_worker_error": worker_error,
    }
    if worker_status != "skipped":
        status_fields.update(
            {
                "last_non_skipped_status": worker_status,
                "last_non_skipped_finished_at": finished_at,
                "last_non_skipped_created_claims": created_claims,
                "last_non_skipped_updated_claims": updated_claims,
                "last_non_skipped_skip_reason": skip_reason,
                "last_non_skipped_error": worker_error,
            }
        )

    path = _debounce_path(root)
    with contextlib.suppress(OSError), file_lock(path):
        existing: dict[str, Any] = {"schema_version": 1}
        if path.is_file():
            with contextlib.suppress(OSError, json.JSONDecodeError):
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = dict(raw)
        raw_hist = existing.get("worker_history")
        history = list(raw_hist) if isinstance(raw_hist, list) else []
        history.append(history_entry)
        existing.update(status_fields)
        existing["worker_history"] = history[-10:]
        _atomic_write_text(path, json.dumps(existing, indent=2) + "\n")

    emit_trace(
        "curator",
        "curator.cli_pass",
        worker_status,
        duration_ms=duration_ms,
        workspace=str(root),
        detail=trace_detail,
    )


def _read_debounce_due_epoch(root: Path) -> float | None:
    path = _debounce_path(root)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    val = raw.get("due_epoch") if isinstance(raw, dict) else None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def _default_spawn_detached(cmd: list[str], cwd: Path) -> subprocess.Popen[bytes]:
    log_path = cwd / _WORKER_LOG_REL
    log_fh = None
    out_target: Any = subprocess.DEVNULL
    try:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if log_path.is_file() and log_path.stat().st_size > _WORKER_LOG_MAX_BYTES:
                with contextlib.suppress(OSError):
                    os.replace(log_path, log_path.with_suffix(".log.1"))
            log_fh = log_path.open("ab")
            out_target = log_fh
        except OSError:
            out_target = subprocess.DEVNULL
        return subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=out_target,
            stderr=out_target,
            start_new_session=True,
            close_fds=True,
        )
    finally:
        if log_fh is not None:
            with contextlib.suppress(OSError):
                log_fh.close()


def trigger_async_curation(
    workspace: Path | str,
    *,
    reason: str = "milestone",
    debounce_seconds: float | None = None,
    allow_in_tests: bool = False,
    spawner: Callable[[list[str], Path], Any] | None = None,
) -> bool:
    """Schedule a non-blocking, single-flight debounced background curation pass.

    Returns True if a background curation pass was scheduled or coalesced into an active worker.
    Returns False if skipped (disabled, uninitialized workspace, backend=='off', or test guard).
    """
    if os.environ.get(_DISABLE_ENV, "").strip().lower() in {"1", "true", "yes"}:
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not allow_in_tests:
        return False

    root = Path(workspace).expanduser().resolve()
    if not is_initialized_workspace(root):
        return False

    try:
        cfg = load_lemmata_config(workspace_config_path(root)).curator
    except Exception:
        return False

    if cfg.backend == "off" or not cfg.trigger_on_milestones:
        return False

    delay = max(0.0, float(cfg.debounce_seconds if debounce_seconds is None else debounce_seconds))
    _write_debounce_deadline(root, due_epoch=time.time() + delay, reason=reason)

    if _is_worker_lock_held(root):
        return True

    sibling_exe = Path(sys.executable).parent / "lemmata"
    if sibling_exe.is_file() and os.access(sibling_exe, os.X_OK):
        cmd = [str(sibling_exe), "curate", "--workspace", str(root), "--wait-debounce"]
    else:
        cmd = [
            sys.executable,
            "-m",
            "lemmata_cli",
            "curate",
            "--workspace",
            str(root),
            "--wait-debounce",
        ]
    spawn_fn = spawner or _default_spawn_detached
    try:
        spawn_fn(cmd, root)
        return True
    except Exception:
        return False


def run_debounced_curation_worker(
    workspace: Path | str,
    *,
    force: bool = False,
    wait_debounce: bool = False,
    backend: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
    max_wait_seconds: float = 60.0,
    curator_factory: Callable[[Path], BackgroundKnowledgeCurator] | None = None,
) -> CurationReport | None:
    """Run one single-flight background curation pass (coalescing concurrent triggers)."""
    root = Path(workspace).expanduser().resolve()
    if not is_initialized_workspace(root):
        return None

    lock_path = _worker_lock_path(root)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fh = lock_path.open("a+", encoding="utf-8")
    locked = False
    try:
        if fcntl is not None:
            try:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except BlockingIOError:
                return None

        def _wait_until_due() -> None:
            started_wait = time.monotonic()
            while True:
                due = _read_debounce_due_epoch(root)
                if due is None:
                    break
                remaining = due - time.time()
                if remaining <= 0.0:
                    break
                if (time.monotonic() - started_wait) >= max_wait_seconds:
                    break
                time.sleep(min(0.25, remaining))

        if wait_debounce:
            _wait_until_due()

        t0 = time.perf_counter()
        try:
            if curator_factory is not None:
                curator = curator_factory(root)
            else:
                cfg = load_lemmata_config(workspace_config_path(root)).curator
                updates: dict[str, Any] = {}
                if backend:
                    updates["backend"] = backend
                if model:
                    updates["model"] = model
                eff_cfg = (
                    CuratorConfig.model_validate({**cfg.model_dump(), **updates}) if updates else cfg
                )
                if timeout_seconds is not None:
                    if timeout_seconds <= 0:
                        raise ValueError(f"timeout_seconds must be positive, got {timeout_seconds!r}")
                    curator = BackgroundKnowledgeCurator(
                        root, config=eff_cfg, timeout_seconds=timeout_seconds
                    )
                else:
                    curator = BackgroundKnowledgeCurator(root, config=eff_cfg)

            pass_started_epoch = time.time()
            report = curator.curate(force=force)
        except Exception as exc:
            _record_worker_pass(root, duration_ms=(time.perf_counter() - t0) * 1000.0, exc=exc)
            raise
        _record_worker_pass(root, duration_ms=(time.perf_counter() - t0) * 1000.0, report=report)

        if wait_debounce:
            trailing_due = _read_debounce_due_epoch(root)
            if trailing_due is not None and trailing_due > pass_started_epoch:
                _wait_until_due()
                t1 = time.perf_counter()
                try:
                    report = curator.curate(force=force)
                except Exception as exc:
                    _record_worker_pass(
                        root, duration_ms=(time.perf_counter() - t1) * 1000.0, exc=exc
                    )
                    raise
                _record_worker_pass(
                    root, duration_ms=(time.perf_counter() - t1) * 1000.0, report=report
                )
        return report
    finally:
        if locked and fcntl is not None:
            with contextlib.suppress(OSError):
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            lock_fh.close()
