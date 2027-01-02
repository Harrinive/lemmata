#!/usr/bin/env python3
"""Programmatic live progress tracker and run auto-completer for simulation scripts (pure Python stdlib).

Wraps any local script or command, streams stdout/stderr live without buffering,
parses standard progress lines (`[12/50]`, `12/50`, `step 12 of 50`, `42%`,
`tqdm` bars, or `LEMMATA_PROGRESS: {...}`), and atomically writes
`.lemmata/progress/<run_id>.json` so the Lemmata Compute Matrix renders a live
progress bar without manual agent status reports.

On exit, automatically discovers newly created or updated figure (`.png`, `.svg`, `.pdf`)
and data (`.h5`, `.hdf5`, `.npz`, `.npy`, `.csv`, `.tsv`, output `.json`) artifacts, records `source_files`
and elapsed runtime, falls back to the script's module docstring for `scientific_intent`,
updates the `RunCard` cleanly, and exports `LEMMATA_TRACKED_RUN_ID` in the subprocess env
so any follow-up `log_study_run` updates the same run in place.

Print one `METRICS_JSON: {"gap":1.23}` line for a subsequent `verify={}` call.
The wrapper saves only the numeric report, never a receipt. Raw logs remain opt-in.

    lemmata track --study "Bare Spectrum" --claim SPEC-01 -- scripts/sweep.py
    lemmata track auto --study "Bare Spectrum" -- scripts/sweep.py
    lemmata track <run_id> -- scripts/sweep.py [args...]
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import ctypes
import hashlib
import json
import math
import os
import re
import shlex
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_fcntl: Any
try:
    import fcntl as _fcntl
except ImportError:
    _fcntl = None

_CONVENTIONS_REL = "lemmata/conventions.yaml"
_CLAIMS_DIR_REL = "lemmata/claims"
_SETTLED_CLAIM_STATUSES = frozenset({"accepted", "verified", "refuted", "superseded"})
_FRONTMATTER_STATUS_KEY_RE = re.compile(r"^status\s*:", re.IGNORECASE)
_FRONTMATTER_STATUS_RE = re.compile(
    r"^status\s*:\s*(?:'([^']*)'|\"([^\"]*)\"|([^\s#]+))",
    re.IGNORECASE,
)
_RUNS_JSONL_REL = "lemmata/runs.jsonl"
_RUNS_DB_REL = ".lemmata/runs.sqlite"
_PROGRESS_DIR_REL = ".lemmata/progress"
_RUN_METRICS_DIR_REL = ".lemmata/run-metrics"
_RUN_STDOUT_DIR_REL = ".lemmata/run-stdout"

_STRUCTURED_RE = re.compile(r"LEMMATA_PROGRESS\s*:\s*(\{.*\})\s*$")
_TQDM_RE = re.compile(
    r"(?:(?P<stage>[^:|]{1,48}):\s*)?(?P<pct>\d{1,3})%\|[^|]*\|\s*(?P<done>\d+)\s*/\s*(?P<total>\d+)"
)
_BRACKET_FRAC_RE = re.compile(
    r"[\[(]\s*(?P<done>\d+)\s*/\s*(?P<total>\d+)\s*[\])](?:\s*[:\-–—]?\s*(?P<stage>[^\r\n]*))?"
)
_WORD_FRAC_RE = re.compile(
    r"\b(?:phase|step|pt|point|iter|iteration|sweep|batch|stage|run|grid|task|progress)\b"
    r"[^\d\r\n]{0,12}(?P<done>\d+)\s*(?:/|of)\s*(?P<total>\d+)"
    r"(?:\s*[\])]?\s*[:\-–—]?\s*(?P<stage>[^\r\n]*))?",
    re.IGNORECASE,
)
_PCT_RE = re.compile(
    r"(?:(?P<stage>[A-Za-z][A-Za-z0-9 _\-/]{1,48}?)\s*[:\-–—]\s*)?(?P<pct>\d{1,3}(?:\.\d+)?)\s*%"
)

_FIGURE_EXTS = frozenset({".png", ".svg", ".pdf"})
_DATA_EXTS = frozenset({".h5", ".hdf5", ".npz", ".npy", ".csv", ".tsv", ".json"})
_TRACKED_ARTIFACT_EXTS = _FIGURE_EXTS | _DATA_EXTS
_SCAN_SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "site-packages",
        "dist-packages",
        ".agents",
        ".lemmata",
        "lemmata",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)
_PYTHON_MANIFESTS = frozenset({"pyproject.toml", "setup.py", "setup.cfg"})


def _is_third_party_python_dir(path: Path) -> bool:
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
                elif name in _PYTHON_MANIFESTS and entry.is_file(follow_symlinks=False):
                    has_manifest = True
        return has_dist_info and not has_manifest
    except OSError:
        return False

_RUNS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    logic_hash TEXT,
    ast_hash TEXT,
    source_hash TEXT,
    conventions_sha256 TEXT,
    overall_health TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    parameters_json TEXT NOT NULL,
    observables_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    figures_json TEXT NOT NULL,
    hdf5_datasets_json TEXT NOT NULL,
    card_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_runs_pinned ON runs(pinned);
CREATE INDEX IF NOT EXISTS ix_runs_logic_hash ON runs(logic_hash);
CREATE INDEX IF NOT EXISTS ix_runs_status ON runs(status);

CREATE TABLE IF NOT EXISTS figures (
    figure_id TEXT PRIMARY KEY,
    fig_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    run_ids_json TEXT NOT NULL,
    used_datasets_json TEXT NOT NULL,
    caption TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_figures_sha256 ON figures(sha256);
CREATE INDEX IF NOT EXISTS ix_figures_path ON figures(fig_path);
"""


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _clean_stage(raw: str | None, max_chars: int = 80) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"\s+", " ", raw).strip(" \t\r\n:|-–—=*")
    if sum(1 for ch in cleaned if ch.isalnum()) < 2:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 3:
        return cleaned[:max_chars]
    budget = max_chars - 1  # reserve room for ellipsis
    cut = cleaned[:budget]
    if budget < len(cleaned) and not cleaned[budget].isspace():
        last_space = cut.rfind(" ")
        if last_space >= max(1, budget // 2):
            cut = cut[:last_space]
    cut = cut.rstrip(" \t,;:(=-–—>[")
    return f"{cut}…" if cut else cleaned[:budget] + "…"


_RUNNING_MAX_PCT = 99.0
_DEFAULT_HEARTBEAT_INTERVAL = 10.0


class _ProgressTracker:
    """Monotonic multi-phase progress accumulator preventing nested `[i/N]` loops from regressing `pct`."""

    def __init__(self) -> None:
        self.max_pct: float = 0.0
        self.active_total: int | None = None
        self.active_completed: int | None = None
        self.phase_base_pct: float = 0.0
        self.phase_ceil_pct: float = _RUNNING_MAX_PCT
        self.in_subphase: bool = False
        self.outer_phase: tuple[int, int] | None = None  # (done, total)

    def apply(self, parsed: dict[str, Any], state: dict[str, Any]) -> None:
        done = parsed.get("completed")
        total = parsed.get("total")
        raw_pct = parsed.get("pct")
        stage = parsed.get("stage") or ""

        if isinstance(done, int) and isinstance(total, int) and total >= 1:
            if self.active_total is None:
                self.active_total = total
                self.active_completed = done
                self.phase_base_pct = 0.0
                self.phase_ceil_pct = _RUNNING_MAX_PCT
                self.in_subphase = False
                if done < total:
                    self.outer_phase = (done, total)
                eff_pct = round(
                    min(
                        _RUNNING_MAX_PCT,
                        max(self.max_pct, float(raw_pct) if raw_pct is not None else 100.0 * done / total),
                    ),
                    1,
                )
            elif total == self.active_total and (
                self.active_completed is None or done >= self.active_completed
            ):
                self.active_completed = done
                if not self.in_subphase:
                    if done <= total and self.outer_phase is not None and self.outer_phase[1] == total:
                        self.outer_phase = (done, total)
                    eff_pct = round(
                        min(
                            _RUNNING_MAX_PCT,
                            max(
                                self.max_pct,
                                float(raw_pct) if raw_pct is not None else 100.0 * done / total,
                            ),
                        ),
                        1,
                    )
                else:
                    span = max(0.0, self.phase_ceil_pct - self.phase_base_pct)
                    interp = self.phase_base_pct + span * (done / total)
                    eff_pct = round(max(self.max_pct, min(_RUNNING_MAX_PCT, interp)), 1)
            elif (
                self.outer_phase is not None
                and total == self.outer_phase[1]
                and done >= self.outer_phase[0]
            ):
                self.active_total = total
                self.active_completed = done
                self.outer_phase = (done, total)
                self.in_subphase = False
                self.phase_base_pct = 0.0
                self.phase_ceil_pct = _RUNNING_MAX_PCT
                eff_pct = round(
                    min(
                        _RUNNING_MAX_PCT,
                        max(
                            self.max_pct,
                            float(raw_pct) if raw_pct is not None else 100.0 * done / total,
                        ),
                    ),
                    1,
                )
            else:
                if (
                    not self.in_subphase
                    and self.active_completed is not None
                    and self.active_total is not None
                    and self.active_completed < self.active_total
                ):
                    self.outer_phase = (self.active_completed, self.active_total)
                self.active_total = total
                self.active_completed = done
                self.in_subphase = True
                self.phase_base_pct = self.max_pct
                if self.outer_phase is not None and self.outer_phase[0] < self.outer_phase[1]:
                    next_outer_pct = 100.0 * (self.outer_phase[0] + 1) / self.outer_phase[1]
                    if next_outer_pct > self.phase_base_pct:
                        self.phase_ceil_pct = min(_RUNNING_MAX_PCT, next_outer_pct)
                    else:
                        self.phase_ceil_pct = min(
                            _RUNNING_MAX_PCT, self.phase_base_pct + (100.0 - self.phase_base_pct) * 0.5
                        )
                else:
                    self.phase_ceil_pct = _RUNNING_MAX_PCT
                span = max(0.0, self.phase_ceil_pct - self.phase_base_pct)
                interp = self.phase_base_pct + span * (done / total)
                eff_pct = round(max(self.max_pct, min(_RUNNING_MAX_PCT, interp)), 1)

            self.max_pct = max(self.max_pct, eff_pct)
            state["completed"] = done
            state["total"] = total
            state["pct"] = self.max_pct
        elif raw_pct is not None:
            eff_pct = round(min(_RUNNING_MAX_PCT, max(self.max_pct, float(raw_pct))), 1)
            self.max_pct = max(self.max_pct, eff_pct)
            state["pct"] = self.max_pct

        if stage:
            state["stage"] = stage


def parse_progress_line(line: str) -> dict[str, Any] | None:
    """Extract structured progress fields from one stdout/stderr line, or return None."""
    text = line.strip()
    if not text:
        return None

    m_json = _STRUCTURED_RE.search(text)
    if m_json:
        try:
            payload = json.loads(m_json.group(1))
            if isinstance(payload, dict):
                done = payload.get("completed")
                total = payload.get("total")
                pct = payload.get("pct")
                done_i = int(done) if isinstance(done, (int, float)) and not isinstance(done, bool) else None
                total_i = int(total) if isinstance(total, (int, float)) and not isinstance(total, bool) else None
                pct_f: float | None = None
                if isinstance(pct, (int, float)) and not isinstance(pct, bool):
                    pct_f = max(0.0, min(100.0, float(pct)))
                elif done_i is not None and total_i is not None and total_i > 0:
                    pct_f = max(0.0, min(100.0, 100.0 * done_i / total_i))
                stage = _clean_stage(str(payload.get("stage") or payload.get("label") or ""))
                return {
                    "completed": done_i,
                    "total": total_i,
                    "pct": round(pct_f, 1) if pct_f is not None else None,
                    "stage": stage,
                }
        except (ValueError, TypeError):
            pass

    m_tqdm = _TQDM_RE.search(text)
    if m_tqdm:
        done_i = int(m_tqdm.group("done"))
        total_i = int(m_tqdm.group("total"))
        if total_i > 0 and 0 <= done_i <= total_i:
            pct_f = max(0.0, min(100.0, float(m_tqdm.group("pct"))))
            return {
                "completed": done_i,
                "total": total_i,
                "pct": round(pct_f, 1),
                "stage": _clean_stage(m_tqdm.group("stage")),
            }

    for pat in (_BRACKET_FRAC_RE, _WORD_FRAC_RE):
        m = pat.search(text)
        if m:
            done_i = int(m.group("done"))
            total_i = int(m.group("total"))
            if total_i >= 1 and 0 <= done_i <= total_i:
                pct_f = max(0.0, min(100.0, 100.0 * done_i / total_i))
                return {
                    "completed": done_i,
                    "total": total_i,
                    "pct": round(pct_f, 1),
                    "stage": _clean_stage(m.group("stage")),
                }

    m_pct = _PCT_RE.search(text)
    if m_pct and "100%" not in text[: m_pct.start()]:
        pct_val = float(m_pct.group("pct"))
        if 0.0 <= pct_val <= 100.0:
            return {
                "completed": None,
                "total": None,
                "pct": round(pct_val, 1),
                "stage": _clean_stage(m_pct.group("stage")),
            }

    return None


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _input_hashes(ws: Path, source_files: list[str]) -> dict[str, str] | None:
    hashes: dict[str, str] = {}
    try:
        for name in [*source_files, _CONVENTIONS_REL]:
            path = ws / name
            if name == _CONVENTIONS_REL and not path.exists():
                continue
            if not path.is_file() or not path.resolve().is_relative_to(ws):
                return None
            with path.open("rb") as stream:
                hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    except (OSError, RuntimeError):
        return None
    return hashes


def _save_metrics(
    ws: Path, run_id: str, started_at: str, hashes: dict[str, str], stdout: bytes,
) -> str | None:
    reports = [
        line.partition(b":")[2] for line in stdout.splitlines()
        if line.startswith((b"METRICS_JSON:", b"JSON_VERIFY:"))
    ]
    if len(reports) != 1:
        return None

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate metric key")
        return obj

    def numeric(value: Any, depth: int = 0) -> bool:
        if depth > 8:
            return False
        if isinstance(value, dict):
            return bool(value) and all(k.strip() and numeric(v, depth + 1) for k, v in value.items())
        if isinstance(value, list):
            return bool(value) and all(numeric(v, depth + 1) for v in value)
        return type(value) in (int, float) and math.isfinite(value)

    try:
        metrics = json.loads(reports[0].decode("utf-8"), object_pairs_hook=unique)
        if not isinstance(metrics, dict) or not numeric(metrics):
            return None
        record = json.dumps({
            "run_id": run_id, "started_at": started_at, "input_sha256": hashes,
            "metrics": metrics,
        }, separators=(",", ":"))
        directory = ws / _RUN_METRICS_DIR_REL
        if len(record) > 256 * 1024 or directory.resolve() != directory:
            return None
        digest = hashlib.sha256(record.encode()).hexdigest()
        _atomic_write_text(directory / f"{digest}.json", record)
        return f"run_metrics:{digest}"
    except (OSError, ValueError, RuntimeError, OverflowError):
        return None


def _sanitize_run_id(run_id: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", run_id.strip())
    if not clean or clean in {".", ".."}:
        raise ValueError(f"Invalid run_id: {run_id!r}")
    return clean


def _workspace_venv_python(workspace: Path) -> Path | None:
    """Return the workspace's `.venv` Python executable without dereferencing its symlink."""
    venv_dir = workspace / ".venv"
    candidate = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    try:
        if (candidate.is_file() or (candidate.is_symlink() and not candidate.is_dir())) and os.access(
            candidate, os.X_OK
        ):
            return candidate
    except OSError:
        return None
    return None


def _build_command(cmd: list[str], workspace: Path | None = None) -> list[str]:
    if not cmd:
        raise ValueError("Missing command after '--'")
    if cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise ValueError("Missing command after '--'")
    if cmd[0].endswith(".py"):
        venv_python = _workspace_venv_python(workspace) if workspace is not None else None
        python_exe = str(venv_python) if venv_python is not None else sys.executable
        return [python_exe, *cmd]
    return list(cmd)


def _parse_claim_args(raw_claims: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in raw_claims or []:
        for tok in item.split(","):
            cid = tok.strip()
            if cid and cid not in seen:
                seen.add(cid)
                out.append(cid)
    return out


def _parse_scalar(raw: str) -> Any:
    text = raw.strip()
    if not text:
        return ""
    try:
        return json.loads(text)
    except ValueError:
        return text


def _validate_finite_json(value: Any, flag_name: str) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"Non-finite float {value!r} is not allowed in {flag_name}.")
    if isinstance(value, dict):
        for v in value.values():
            _validate_finite_json(v, flag_name)
    elif isinstance(value, list):
        for v in value:
            _validate_finite_json(v, flag_name)


def _parse_params_args(
    raw_params: list[str] | None, *, flag_name: str = "--params"
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for entry in raw_params or []:
        text = entry.strip()
        if not text:
            continue
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
            except ValueError as exc:
                raise ValueError(f"Invalid JSON for {flag_name}: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"{flag_name} JSON value must be an object/dict.")
            _validate_finite_json(parsed, flag_name)
            for k, v in parsed.items():
                out[str(k)] = v
            continue
        for pair in text.split(","):
            chunk = pair.strip()
            if not chunk:
                continue
            if "=" not in chunk:
                raise ValueError(
                    f"Invalid {flag_name} item {chunk!r}; expected JSON object or key=value."
                )
            k, v = chunk.split("=", 1)
            key = k.strip()
            if not key:
                raise ValueError(f"Empty key in {flag_name} item {chunk!r}.")
            scalar = _parse_scalar(v)
            _validate_finite_json(scalar, flag_name)
            out[key] = scalar
    return out


def _extract_stdout_observables(stdout: bytes) -> dict[str, Any]:
    """Extract and merge lightweight scalar observables from stdout JSON marker lines."""
    prefixes = (b"METRICS_JSON:", b"JSON_VERIFY:", b"LEMMATA_OBS:")
    extracted: dict[str, Any] = {}
    for raw_line in stdout.splitlines():
        stripped = raw_line.strip()
        matched_prefix = next((p for p in prefixes if stripped.startswith(p)), None)
        if matched_prefix is None:
            continue
        payload_bytes = stripped[len(matched_prefix) :].strip()
        if not payload_bytes:
            continue
        try:
            parsed = json.loads(payload_bytes.decode("utf-8", errors="ignore"))
        except (ValueError, TypeError):
            continue
        if not isinstance(parsed, dict):
            continue
        for k, v in parsed.items():
            key = str(k).strip()
            if not key:
                continue
            if (
                isinstance(v, (bool, int))
                or (isinstance(v, float) and math.isfinite(v))
                or (isinstance(v, str) and len(v) <= 120)
            ):
                extracted[key] = v
    return extracted


def _compute_code_and_convention_hashes(
    ws: Path, source_files: list[str]
) -> tuple[str | None, str | None, str | None, str | None]:
    """Best-effort computation of `(logic_hash, ast_hash, source_hash, conventions_sha256)`."""
    logic_hash: str | None = None
    ast_hash: str | None = None
    source_hash: str | None = None
    conventions_sha256: str | None = None

    ws_res = ws.resolve()
    local_py_paths: list[Path] = []
    for src in source_files:
        if not src or not src.endswith(".py"):
            continue
        p = Path(src)
        try:
            resolved = p.expanduser().resolve() if p.is_absolute() else (ws_res / p).resolve()
        except OSError:
            continue
        if resolved.is_relative_to(ws_res) and resolved.is_file():
            local_py_paths.append(resolved)

    if local_py_paths:
        try:
            from lemmata_core.codehash import hash_python_files

            cv = hash_python_files(local_py_paths, root=ws_res)
            logic_hash = cv.logic_hash
            ast_hash = cv.ast_hash
            source_hash = cv.source_hash
        except Exception:
            pass

    conv_path = ws_res / _CONVENTIONS_REL
    if conv_path.is_file():
        try:
            from lemmata_core.conventions import load_conventions

            conventions_sha256 = load_conventions(conv_path).canonical_sha256()
        except Exception:
            pass

    return logic_hash, ast_hash, source_hash, conventions_sha256


_PYTHON_EXE_RE = re.compile(r"^python(?:\d+(?:\.\d+)*)?(?:\.exe)?$", re.IGNORECASE)
_MODULE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
_PR_SET_PDEATHSIG = 1
_LINUX_PRCTL: Any | None = None
_LINUX_PRCTL_RESOLVED = False
_PY_ARG_OPTS = frozenset({"-W", "-X", "--check-hash-based-pycs"})
_PY_FLAG_CHARS = frozenset("bBdEiIOqRsSuvP")


def _resolve_linux_prctl() -> Any | None:
    global _LINUX_PRCTL, _LINUX_PRCTL_RESOLVED
    if not _LINUX_PRCTL_RESOLVED:
        _LINUX_PRCTL_RESOLVED = True
        if sys.platform.startswith("linux"):
            try:
                libc = ctypes.CDLL(None)
                prctl = libc.prctl
                prctl.argtypes = (
                    ctypes.c_int,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                )
                prctl.restype = ctypes.c_int
                _LINUX_PRCTL = prctl
            except Exception:
                _LINUX_PRCTL = None
    return _LINUX_PRCTL


def _make_linux_pdeathsig_preexec() -> Callable[[], None] | None:
    if not sys.platform.startswith("linux") or threading.active_count() != 1:
        return None
    prctl = _resolve_linux_prctl()
    if prctl is None:
        return None
    parent_pid = os.getpid()
    sig_term = int(signal.SIGTERM)
    reset_sigs = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):
        reset_sigs.append(signal.SIGHUP)

    def _set_pdeathsig() -> None:
        for sig in reset_sigs:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(sig, signal.SIG_DFL)
        prctl(_PR_SET_PDEATHSIG, sig_term, 0, 0, 0)
        if os.getppid() != parent_pid:
            os._exit(128 + sig_term)

    return _set_pdeathsig


def _normalize_grace_seconds(value: float, *, default: float) -> float:
    val = float(value)
    if not math.isfinite(val) or val < 0:
        return default
    return max(0.05, val)


def _terminate_process_group(pgid: int, *, grace_seconds: float = 1.0) -> None:
    if os.name != "posix" or pgid <= 0:
        return
    try:
        os.killpg(pgid, 0)
    except OSError:
        return
    with contextlib.suppress(OSError):
        os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + _normalize_grace_seconds(grace_seconds, default=1.0)
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except OSError:
            return
        time.sleep(0.05)
    with contextlib.suppress(OSError):
        os.killpg(pgid, signal.SIGKILL)


def _scan_python_module_invocation(tokens: list[str], start_idx: int) -> tuple[str | None, int]:
    j = start_idx + 1
    while j < len(tokens):
        opt = tokens[j].strip("'\"")
        if not opt or opt in {"-", "--"}:
            return None, j
        if opt == "-m":
            if j + 1 < len(tokens):
                return tokens[j + 1], j + 2
            return None, j + 1
        if opt.startswith("-m") and len(opt) > 2:
            return opt[2:], j + 1
        if opt == "-c" or opt.startswith("-c"):
            return None, j
        if opt in _PY_ARG_OPTS:
            j += 2 if j + 1 < len(tokens) else 1
            continue
        if opt.startswith(("-W", "-X", "--check-hash-based-pycs=")):
            j += 1
            continue
        if opt.startswith("-") and not opt.startswith("--") and len(opt) > 1:
            flags = opt[1:]
            if "m" in flags:
                prefix, rest = flags.split("m", 1)
                if all(ch in _PY_FLAG_CHARS for ch in prefix):
                    if rest:
                        return rest, j + 1
                    if j + 1 < len(tokens):
                        return tokens[j + 1], j + 2
                    return None, j + 1
            if all(ch in _PY_FLAG_CHARS for ch in flags):
                j += 1
                continue
        return None, j
    return None, j


def _extract_source_files(cmd: list[str], ws: Path) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    ws_res = ws.resolve()
    _shell_names = {"bash", "sh", "zsh"}

    def _add_py_token(tok: str, *, require_existing_for_shell: bool = False) -> None:
        cleaned = tok.strip().strip("'\"")
        if not cleaned or cleaned.startswith("-") or not cleaned.endswith(".py"):
            return
        p = Path(cleaned)
        try:
            full = p.expanduser().resolve() if p.is_absolute() else (ws_res / p).resolve()
        except OSError:
            return
        if require_existing_for_shell and (not full.is_relative_to(ws_res) or not full.is_file()):
            return
        try:
            rel = full.relative_to(ws_res).as_posix()
        except ValueError:
            rel = cleaned
        if rel not in seen:
            seen.add(rel)
            found.append(rel)

    def _add_module_token(mod_name: str) -> None:
        cleaned = mod_name.strip().strip("'\"")
        if not cleaned or not _MODULE_NAME_RE.match(cleaned):
            return
        mod_rel = Path(*cleaned.split("."))
        for base in (ws_res, ws_res / "src"):
            pkg_dir = base / mod_rel
            if (pkg_dir / "__init__.py").is_file():
                pkg_candidates = (pkg_dir / "__main__.py", pkg_dir / "__init__.py")
            else:
                pkg_candidates = (
                    base / mod_rel.with_suffix(".py"),
                    pkg_dir / "__main__.py",
                )
            for cand in pkg_candidates:
                try:
                    full = cand.resolve()
                except OSError:
                    continue
                if full.is_relative_to(ws_res) and full.is_file():
                    rel = full.relative_to(ws_res).as_posix()
                    if rel not in seen:
                        seen.add(rel)
                        found.append(rel)
                    return

    _shell_long_arg_opts = {"--rcfile", "--init-file"}
    i = 0
    while i < len(cmd):
        tok = cmd[i]
        if tok and Path(tok).name in _shell_names:
            j = i + 1
            saw_c = False
            while j < len(cmd):
                opt = cmd[j]
                if opt == "--":
                    j += 1
                    break
                if opt.startswith("--"):
                    if opt in _shell_long_arg_opts and j + 1 < len(cmd):
                        j += 2
                    else:
                        j += 1
                    continue
                if opt.startswith(("+", "-")) and len(opt) > 1:
                    flags = opt[1:]
                    if opt.startswith("-") and "c" in flags:
                        saw_c = True
                    j += 2 if "o" in flags else 1
                    continue
                break
            if saw_c and j < len(cmd):
                script_str = cmd[j]
                try:
                    lexer = shlex.shlex(script_str, posix=True, punctuation_chars=True)
                    lexer.whitespace_split = True
                    inner_tokens = list(lexer)
                except ValueError:
                    inner_tokens = re.findall(r"[\w./-]+\.py\b", script_str)
                k = 0
                while k < len(inner_tokens):
                    inner = inner_tokens[k]
                    if _PYTHON_EXE_RE.match(Path(inner.strip("'\"")).name):
                        mod_name, next_k = _scan_python_module_invocation(inner_tokens, k)
                        if mod_name is not None:
                            _add_module_token(mod_name)
                            k = next_k
                            continue
                    _add_py_token(inner, require_existing_for_shell=True)
                    k += 1
                i = j + 1
                continue
            i = max(i + 1, j)
            continue
        if _PYTHON_EXE_RE.match(Path(tok.strip("'\"")).name):
            mod_name, next_i = _scan_python_module_invocation(cmd, i)
            if mod_name is not None:
                _add_module_token(mod_name)
                i = next_i
                continue
        _add_py_token(tok)
        i += 1
    return found


def _extract_script_docstring(ws: Path, source_files: list[str], *, max_chars: int = 240) -> str:
    """Extract the first paragraph of the first Python script's module docstring as fallback intent."""
    ws_res = ws.resolve()
    for src in source_files:
        if not src or not src.endswith(".py"):
            continue
        p = Path(src)
        try:
            resolved = p.expanduser().resolve() if p.is_absolute() else (ws_res / p).resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(ws_res) or not resolved.is_file():
            continue
        try:
            tree = ast.parse(resolved.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, SyntaxError):
            continue
        doc = ast.get_docstring(tree)
        if not doc:
            continue
        first_para = doc.strip().split("\n\n", 1)[0]
        cleaned = _clean_stage(first_para, max_chars=max_chars)
        if cleaned:
            return cleaned
    return ""


def _snapshot_artifact_mtimes(ws: Path) -> dict[str, tuple[int, int, int]]:
    """Snapshot `(mtime_ns, size, ino)` for workspace figure and data files before execution."""
    ws_res = ws.resolve()
    snap: dict[str, tuple[int, int, int]] = {}
    for dirpath, dirnames, filenames in os.walk(ws_res, followlinks=False):
        base = Path(dirpath)
        dirnames[:] = [
            d
            for d in dirnames
            if d not in _SCAN_SKIP_DIRS
            and not d.startswith(".")
            and not _is_third_party_python_dir(base / d)
        ]
        for fname in filenames:
            suffix = Path(fname).suffix.lower()
            if suffix not in _TRACKED_ARTIFACT_EXTS:
                continue
            fpath = base / fname
            try:
                if fpath.is_symlink() or not fpath.is_file():
                    continue
                st = fpath.stat()
                rel = fpath.relative_to(ws_res).as_posix()
                if suffix == ".json" and not rel.startswith(("runs/", "outputs/", "data/")):
                    continue
            except (OSError, ValueError):
                continue
            snap[rel] = (st.st_mtime_ns, st.st_size, st.st_ino)
    return snap


def _discover_new_artifacts(
    ws: Path,
    before: dict[str, tuple[int, int, int]],
) -> tuple[list[str], list[str]]:
    """Return sorted `(figures, data_files)` newly created or modified during script execution."""
    after = _snapshot_artifact_mtimes(ws)
    new_figures: list[str] = []
    new_data: list[str] = []
    for rel in sorted(after.keys()):
        if before.get(rel) == after[rel]:
            continue
        suffix = Path(rel).suffix.lower()
        if suffix in _FIGURE_EXTS:
            new_figures.append(rel)
        elif suffix in _DATA_EXTS:
            new_data.append(rel)
    return new_figures, new_data


def _merge_unique(existing: Any, additions: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for seq in (existing if isinstance(existing, list) else [], additions):
        for item in seq:
            val = str(item).strip()
            if val and val not in seen:
                seen.add(val)
                out.append(val)
    return out


def _read_claim_status(claim_path: Path) -> str:
    try:
        lines = claim_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return ""
    if not lines or lines[0].lstrip("\ufeff").strip() != "---":
        return ""
    for line in lines[1:]:
        stripped = line.strip()
        if stripped in {"---", "..."}:
            break
        if _FRONTMATTER_STATUS_KEY_RE.match(line):
            match = _FRONTMATTER_STATUS_RE.match(line)
            if not match:
                return ""
            val = match.group(1) or match.group(2) or match.group(3) or ""
            return val.strip().lower()
    return ""


def _claim_link_warnings(ws: Path, claim_ids: list[str]) -> list[str]:
    cleaned_ids = list(dict.fromkeys(cid.strip() for cid in claim_ids if cid and cid.strip()))
    if not cleaned_ids:
        return []
    claims_dir = (ws / _CLAIMS_DIR_REL).resolve()
    if not claims_dir.is_dir():
        return []
    settled: list[str] = []
    missing: list[str] = []
    has_open = False
    for cid in cleaned_ids:
        if "/" in cid or "\\" in cid:
            missing.append(cid)
            continue
        candidate = (claims_dir / f"{cid}.md").resolve()
        if (
            not candidate.is_relative_to(claims_dir)
            or candidate.parent != claims_dir
            or not candidate.is_file()
        ):
            missing.append(cid)
            continue
        if _read_claim_status(candidate) in _SETTLED_CLAIM_STATUSES:
            settled.append(cid)
        else:
            has_open = True
    warnings: list[str] = []
    if settled and not has_open:
        noun = "claim" if len(settled) == 1 else "claims"
        verb = "is" if len(settled) == 1 else "are"
        warnings.append(
            f"Lemmata: linked {noun} {', '.join(settled)} {verb} already settled; "
            "create or link an open question or draft claim for new findings."
        )
    if missing:
        noun = "claim" if len(missing) == 1 else "claims"
        verb = "does" if len(missing) == 1 else "do"
        warnings.append(
            f"Lemmata: linked {noun} {', '.join(missing)} {verb} not exist under {_CLAIMS_DIR_REL}/ yet."
        )
    return warnings


def _derive_run_name(
    explicit_name: str | None,
    study: str | None,
    source_files: list[str],
    run_id: str,
) -> str:
    if explicit_name and explicit_name.strip():
        return explicit_name.strip()
    if source_files:
        stem = Path(source_files[0]).stem
        if stem:
            return stem
    if study and study.strip():
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", study.strip().lower()).strip("-._")
        if slug:
            return slug[:60]
    return run_id


def _build_runcard_dict(
    *,
    run_id: str,
    name: str,
    status: str,
    started_at: str,
    study: str | None,
    claim_ids: list[str],
    physical_params: dict[str, Any],
    source_files: list[str],
    scientific_intent: str,
    progress: dict[str, Any] | None,
    figures: list[str] | None = None,
    data_files: list[str] | None = None,
    observables: dict[str, Any] | None = None,
    logic_hash: str | None = None,
    ast_hash: str | None = None,
    source_hash: str | None = None,
    conventions_sha256: str | None = None,
    overall_health: str = "unverified",
    runtime_seconds: float | None = None,
) -> dict[str, Any]:
    tags: list[str] = []
    if study and study.strip():
        tags.append(f"study:{study.strip()}")
    tags.append("track_run_wrapper")
    return {
        "run_id": run_id,
        "name": name,
        "status": status,
        "scientific_intent": scientific_intent.strip(),
        "claim_ids": list(claim_ids),
        "logic_hash": logic_hash,
        "ast_hash": ast_hash,
        "source_hash": source_hash,
        "conventions_sha256": conventions_sha256,
        "parameters": {"physical": dict(physical_params), "numerical": {}},
        "observables": dict(observables or {}),
        "source_files": list(source_files),
        "health_checks": [],
        "overall_health": overall_health,
        "coverage": None,
        "progress": progress,
        "figures": list(figures or []),
        "hdf5_datasets": [],
        "data_files": list(data_files or []),
        "pinned": False,
        "tags": tags,
        "host": socket.gethostname(),
        "started_at": started_at,
        "runtime_seconds": runtime_seconds,
    }


def _upsert_runs_jsonl(jsonl_path: Path, card: dict[str, Any]) -> None:
    run_id = str(card["run_id"])
    serialized = json.dumps(card, separators=(",", ":"), ensure_ascii=False)
    lines: list[str] = []
    replaced = False
    if jsonl_path.is_file():
        for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except ValueError:
                lines.append(stripped)
                continue
            if isinstance(parsed, dict) and parsed.get("run_id") == run_id:
                if not replaced:
                    lines.append(serialized)
                    replaced = True
                continue
            lines.append(stripped)
    if not replaced:
        lines.append(serialized)
    _atomic_write_text(jsonl_path, "\n".join(lines) + "\n")


def _upsert_runs_sqlite(db_path: Path, card: dict[str, Any]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    now = _utc_now_iso()
    card_json = json.dumps(card, separators=(",", ":"), ensure_ascii=False)
    params_json = json.dumps(card.get("parameters") or {"physical": {}, "numerical": {}}, separators=(",", ":"))
    obs_json = json.dumps(card.get("observables") or {}, sort_keys=True, default=str)
    tags_json = json.dumps(card.get("tags") or [])
    figs_json = json.dumps(card.get("figures") or [])
    h5_json = json.dumps(card.get("hdf5_datasets") or [])

    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(_RUNS_SCHEMA_SQL)

        existing = conn.execute(
            "SELECT created_at FROM runs WHERE run_id = ?",
            (card["run_id"],),
        ).fetchone()
        created_at = str(existing["created_at"]) if existing is not None else now

        conn.execute(
            """
            INSERT INTO runs (
                run_id, name, status, logic_hash, ast_hash, source_hash,
                conventions_sha256, overall_health, pinned, started_at,
                created_at, updated_at, parameters_json, observables_json,
                tags_json, figures_json, hdf5_datasets_json, card_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                name = excluded.name,
                status = excluded.status,
                logic_hash = excluded.logic_hash,
                ast_hash = excluded.ast_hash,
                source_hash = excluded.source_hash,
                conventions_sha256 = excluded.conventions_sha256,
                overall_health = excluded.overall_health,
                pinned = excluded.pinned,
                started_at = excluded.started_at,
                updated_at = excluded.updated_at,
                parameters_json = excluded.parameters_json,
                observables_json = excluded.observables_json,
                tags_json = excluded.tags_json,
                figures_json = excluded.figures_json,
                hdf5_datasets_json = excluded.hdf5_datasets_json,
                card_json = excluded.card_json
            """,
            (
                card["run_id"],
                card["name"],
                str(card["status"]),
                card.get("logic_hash"),
                card.get("ast_hash"),
                card.get("source_hash"),
                card.get("conventions_sha256"),
                str(card.get("overall_health") or "unverified"),
                1 if card.get("pinned") else 0,
                card.get("started_at"),
                created_at,
                now,
                params_json,
                obs_json,
                tags_json,
                figs_json,
                h5_json,
                card_json,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _read_existing_runcard(ws: Path, run_id: str) -> dict[str, Any] | None:
    db_path = ws / _RUNS_DB_REL
    if db_path.is_file():
        with contextlib.suppress(sqlite3.Error, ValueError, OSError):
            conn = sqlite3.connect(str(db_path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT card_json FROM runs WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
                if row is not None:
                    parsed = json.loads(str(row[0]))
                    if isinstance(parsed, dict):
                        return parsed
            finally:
                conn.close()

    jsonl_path = ws / _RUNS_JSONL_REL
    if jsonl_path.is_file():
        found: dict[str, Any] | None = None
        for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            with contextlib.suppress(ValueError):
                parsed = json.loads(stripped)
                if isinstance(parsed, dict) and parsed.get("run_id") == run_id:
                    found = parsed
        return found
    return None


@contextlib.contextmanager
def _runs_lock(ws: Path) -> Iterator[None]:
    lock_path = (ws.expanduser().resolve() / _RUNS_DB_REL).parent / ".runs.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as fh:
        if _fcntl is not None:
            _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX)
        try:
            yield
        finally:
            if _fcntl is not None:
                _fcntl.flock(fh.fileno(), _fcntl.LOCK_UN)


def _persist_runcard_unlocked(ws: Path, card: dict[str, Any]) -> None:
    _upsert_runs_jsonl(ws / _RUNS_JSONL_REL, card)
    _upsert_runs_sqlite(ws / _RUNS_DB_REL, card)


def _persist_runcard(ws: Path, card: dict[str, Any]) -> None:
    with _runs_lock(ws):
        _persist_runcard_unlocked(ws, card)


def _is_pid_definitely_dead(pid: int) -> bool:
    if pid <= 1:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def _elapsed_from_iso(started_at: Any, updated_at: Any) -> float | None:
    if not isinstance(started_at, str) or not isinstance(updated_at, str):
        return None
    try:
        t0 = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        return round(max(0.0, (t1 - t0).total_seconds()), 2)
    except ValueError:
        return None


def _read_progress_sidecar(root: Path, run_id: str) -> tuple[Path | None, dict[str, Any] | None]:
    try:
        safe_id = _sanitize_run_id(run_id)
    except ValueError:
        return None, None
    sidecar_path = root / _PROGRESS_DIR_REL / f"{safe_id}.json"
    if not sidecar_path.is_file():
        return sidecar_path, None
    try:
        parsed = json.loads(sidecar_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return sidecar_path, None
    return sidecar_path, (parsed if isinstance(parsed, dict) else None)


def reconcile_stale_running_runs(ws: Path) -> list[str]:
    """Mark dead-PID `track_run_wrapper` RunCards stuck in `running` as `cancelled`."""
    root = Path(ws).expanduser().resolve()
    jsonl_path = root / _RUNS_JSONL_REL
    db_path = root / _RUNS_DB_REL
    if not jsonl_path.is_file() and not db_path.is_file():
        return []
    if jsonl_path.exists() and not os.access(jsonl_path, os.W_OK):
        return []

    local_host = socket.gethostname()
    my_pid = os.getpid()
    reconciled: list[str] = []

    with _runs_lock(root):
        cards_by_id: dict[str, dict[str, Any]] = {}
        non_running_ids: set[str] = set()

        if db_path.is_file():
            with contextlib.suppress(sqlite3.Error, OSError):
                conn = sqlite3.connect(str(db_path), timeout=5.0)
                try:
                    rows = conn.execute("SELECT card_json FROM runs").fetchall()
                    for row in rows:
                        with contextlib.suppress(ValueError):
                            parsed = json.loads(str(row[0]))
                            if isinstance(parsed, dict) and parsed.get("run_id"):
                                rid = str(parsed["run_id"])
                                cards_by_id[rid] = parsed
                                if parsed.get("status") != "running":
                                    non_running_ids.add(rid)
                finally:
                    conn.close()

        if jsonl_path.is_file():
            with contextlib.suppress(OSError):
                for raw_line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    stripped = raw_line.strip()
                    if not stripped:
                        continue
                    with contextlib.suppress(ValueError):
                        parsed = json.loads(stripped)
                        if isinstance(parsed, dict) and parsed.get("run_id"):
                            rid = str(parsed["run_id"])
                            if parsed.get("status") != "running":
                                non_running_ids.add(rid)
                            cards_by_id[rid] = parsed

        for run_id, card in cards_by_id.items():
            if run_id in non_running_ids or card.get("status") != "running":
                continue
            tags = card.get("tags") or []
            if not isinstance(tags, list) or "track_run_wrapper" not in tags:
                continue
            host = card.get("host")
            if host not in (None, "", local_host):
                continue
            prog = card.get("progress")
            if not isinstance(prog, dict):
                continue
            pid = prog.get("pid")
            if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1 or pid == my_pid:
                continue
            if not _is_pid_definitely_dead(pid):
                continue

            sidecar_path, sidecar = _read_progress_sidecar(root, run_id)
            if isinstance(sidecar, dict) and sidecar.get("state") not in (None, "running"):
                continue

            now_iso = _utc_now_iso()
            updated_prog = dict(prog)
            if isinstance(sidecar, dict):
                for key in ("completed", "total", "pct", "stage", "elapsed_seconds", "updated_at"):
                    if sidecar.get(key) is not None:
                        updated_prog[key] = sidecar[key]
            freshest_updated = updated_prog.get("updated_at")
            updated_prog["state"] = "cancelled"
            updated_prog["pid"] = None
            updated_prog["updated_at"] = now_iso

            updated_card = dict(card)
            updated_card["status"] = "cancelled"
            updated_card["progress"] = updated_prog
            if updated_card.get("runtime_seconds") is None:
                elapsed = updated_prog.get("elapsed_seconds")
                if (
                    isinstance(elapsed, (int, float))
                    and not isinstance(elapsed, bool)
                    and math.isfinite(float(elapsed))
                    and float(elapsed) > 0.0
                ):
                    updated_card["runtime_seconds"] = round(float(elapsed), 2)
                else:
                    iso_elapsed = _elapsed_from_iso(updated_card.get("started_at"), freshest_updated)
                    if iso_elapsed is not None:
                        updated_card["runtime_seconds"] = iso_elapsed
                    elif (
                        isinstance(elapsed, (int, float))
                        and not isinstance(elapsed, bool)
                        and math.isfinite(float(elapsed))
                    ):
                        updated_card["runtime_seconds"] = round(max(0.0, float(elapsed)), 2)

            _persist_runcard_unlocked(root, updated_card)
            if sidecar_path is not None and isinstance(sidecar, dict):
                updated_sidecar = dict(sidecar)
                updated_sidecar["state"] = "cancelled"
                updated_sidecar["pid"] = None
                updated_sidecar["updated_at"] = now_iso
                with contextlib.suppress(OSError):
                    _atomic_write_json(sidecar_path, updated_sidecar)
            reconciled.append(run_id)
    return reconciled


def _progress_snapshot(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "state": state["state"],
        "completed": state["completed"],
        "total": state["total"],
        "pct": state["pct"],
        "stage": state["stage"],
        "elapsed_seconds": state["elapsed_seconds"],
        "pid": state["pid"],
        "exit_code": state["exit_code"],
        "started_at": state["started_at"],
        "updated_at": state["updated_at"],
    }


def _maybe_trigger_milestone_curation(ws: Path) -> bool:
    """Best-effort non-blocking trigger for standalone milestone curation on tracked run exit."""
    if os.environ.get("LEMMATA_DISABLE_AUTO_CURATE", "").strip().lower() in {"1", "true", "yes"}:
        return False
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    try:
        from lemmata_kg import trigger_async_curation

        return bool(trigger_async_curation(ws, reason="track_run_complete"))
    except Exception:
        return False


def run_tracked(
    run_id: str | None,
    cmd: list[str],
    *,
    workspace: Path | None = None,
    min_write_interval: float = 0.2,
    heartbeat_interval: float = _DEFAULT_HEARTBEAT_INTERVAL,
    study: str | None = None,
    claim_ids: list[str] | None = None,
    name: str | None = None,
    params: dict[str, Any] | None = None,
    observables: dict[str, Any] | None = None,
    scientific_intent: str = "",
    auto_register: bool | None = None,
    trigger_curate: bool = True,
    cancel_grace_seconds: float = 3.0,
    max_wall_seconds: float | None = None,
) -> int:
    """Execute `cmd` while tracking live progress and auto-completing the `RunCard` on exit.

    When `run_id` is omitted or `"auto"`, or when registration metadata (`study`, `claim_ids`,
    `name`, `params`, `scientific_intent`) is provided, automatically registers a `running`
    RunCard in `lemmata/runs.jsonl` and `.lemmata/runs.sqlite`, prints `LEMMATA_RUN_ID=<run_id>`,
    exports `LEMMATA_TRACKED_RUN_ID`, and auto-discovers new/updated figures & data files on exit.
    """
    is_auto_id = run_id is None or not run_id.strip() or run_id.strip().lower() == "auto"
    has_meta = bool(study or claim_ids or name or params or observables or scientific_intent.strip())
    should_register = auto_register if auto_register is not None else (is_auto_id or has_meta)

    safe_id = f"run-{uuid.uuid4().hex[:8]}" if is_auto_id else _sanitize_run_id(run_id or "")
    ws = (workspace or Path.cwd()).expanduser().resolve()
    progress_path = ws / _PROGRESS_DIR_REL / f"{safe_id}.json"
    exec_cmd = _build_command(cmd, ws)
    venv_python = _workspace_venv_python(ws)
    using_project_venv = (
        venv_python is not None and bool(exec_cmd) and exec_cmd[0] == str(venv_python)
    )
    source_files = _extract_source_files(cmd, ws)
    eff_intent = scientific_intent.strip() or _extract_script_docstring(ws, source_files)
    logic_hash, ast_hash, source_hash, conventions_sha256 = _compute_code_and_convention_hashes(
        ws, source_files
    )

    started_mono = time.monotonic()
    started_iso = datetime.now(UTC).isoformat(timespec="microseconds")
    state_lock = threading.Lock()
    state: dict[str, Any] = {
        "schema_version": 1,
        "run_id": safe_id,
        "state": "running",
        "completed": None,
        "total": None,
        "pct": None,
        "stage": "",
        "elapsed_seconds": 0.0,
        "pid": None,
        "exit_code": None,
        "started_at": started_iso,
        "updated_at": started_iso,
    }
    last_write_mono = 0.0

    def _flush(force: bool = False) -> None:
        nonlocal last_write_mono
        now_m = time.monotonic()
        if not force and (now_m - last_write_mono) < min_write_interval:
            return
        state["elapsed_seconds"] = round(max(0.0, now_m - started_mono), 2)
        state["updated_at"] = _utc_now_iso()
        with contextlib.suppress(OSError):
            _atomic_write_json(progress_path, dict(state))
        last_write_mono = now_m

    tracker = _ProgressTracker()
    capture_dir = ws / _RUN_STDOUT_DIR_REL
    capture = capture_dir.is_dir() and capture_dir.resolve() == capture_dir
    tail_lock = threading.Lock()
    tail = bytearray()
    tail_limit = 256 * 1024
    stdout_bytes = 0
    stdout_complete = False

    def _pump(stream: Any, target: Any) -> None:
        nonlocal stdout_bytes, stdout_complete
        buf = bytearray()
        while True:
            chunk = stream.read(1024)
            if not chunk:
                break
            if target is sys.stdout:
                with tail_lock:
                    stdout_bytes += len(chunk)
                    tail.extend(chunk)
                    if len(tail) > 2 * tail_limit:
                        del tail[:-tail_limit]
            try:
                target.buffer.write(chunk)
                target.buffer.flush()
            except Exception:
                with contextlib.suppress(Exception):
                    target.write(chunk.decode("utf-8", errors="replace"))
                    target.flush()
            buf.extend(chunk)
            while True:
                idx_n = buf.find(b"\n")
                idx_r = buf.find(b"\r")
                splits = [i for i in (idx_n, idx_r) if i >= 0]
                if not splits:
                    break
                cut = min(splits)
                raw_line = bytes(buf[:cut])
                del buf[: cut + 1]
                line_str = raw_line.decode("utf-8", errors="replace")
                parsed = parse_progress_line(line_str)
                if parsed is not None:
                    with state_lock:
                        if state["state"] == "running":
                            tracker.apply(parsed, state)
                            _flush(force=(state.get("pct") == _RUNNING_MAX_PCT))
        if buf:
            parsed = parse_progress_line(bytes(buf).decode("utf-8", errors="replace"))
            if parsed is not None:
                with state_lock:
                    if state["state"] == "running":
                        tracker.apply(parsed, state)
                        _flush(force=True)
        if target is sys.stdout:
            stdout_complete = True

    stop_heartbeat = threading.Event()

    def _heartbeat() -> None:
        interval = max(0.05, float(heartbeat_interval))
        while not stop_heartbeat.wait(interval):
            with state_lock:
                if state["state"] == "running":
                    _flush(force=True)

    proc: subprocess.Popen[bytes] | None = None
    interrupted: int | None = None
    interrupted_at: float | None = None
    if not math.isfinite(cancel_grace_seconds) or cancel_grace_seconds < 0:
        raise ValueError(
            f"cancel_grace_seconds must be finite and non-negative, got {cancel_grace_seconds!r}"
        )
    if max_wall_seconds is not None and (
        isinstance(max_wall_seconds, bool)
        or not math.isfinite(max_wall_seconds)
        or max_wall_seconds <= 0
    ):
        raise ValueError(
            f"max_wall_seconds must be finite and positive, got {max_wall_seconds!r}"
        )
    grace_s = max(0.05, float(cancel_grace_seconds))

    def _forward_signal(signum: int, _frame: Any) -> None:
        nonlocal interrupted, interrupted_at
        interrupted = signum
        if interrupted_at is None:
            interrupted_at = time.monotonic()
        if proc is not None and proc.poll() is None:
            if os.name == "posix":
                with contextlib.suppress(OSError):
                    os.killpg(proc.pid, signum)
                    return
            with contextlib.suppress(OSError):
                proc.send_signal(signum)

    previous_handlers: dict[int, Any] = {}
    signals: list[int] = [signal.SIGINT, signal.SIGTERM]
    if hasattr(signal, "SIGHUP"):
        signals.append(signal.SIGHUP)
    if threading.current_thread() is threading.main_thread():
        for sig in signals:
            previous_handlers[sig] = signal.signal(sig, _forward_signal)

    try:
        initial_card: dict[str, Any] | None = None
        existing_legacy_card = None if should_register else _read_existing_runcard(ws, safe_id)
        retry = existing_legacy_card is not None and "track_run_wrapper" in existing_legacy_card.get("tags", [])
        if should_register or existing_legacy_card is not None:
            with contextlib.suppress(Exception):
                reconcile_stale_running_runs(ws)
        if should_register or retry:
            state["pid"] = os.getpid()
            _flush(force=True)
            run_name = _derive_run_name(name, study, source_files, safe_id)
            initial_card = _build_runcard_dict(
                run_id=safe_id,
                name=run_name,
                status="running",
                started_at=started_iso,
                study=study,
                claim_ids=list(claim_ids or []),
                physical_params=dict(params or {}),
                source_files=source_files,
                scientific_intent=eff_intent,
                progress=_progress_snapshot(state),
                observables=dict(observables or {}),
                logic_hash=logic_hash,
                ast_hash=ast_hash,
                source_hash=source_hash,
                conventions_sha256=conventions_sha256,
            )
            if existing_legacy_card is not None:
                for field in ("name", "claim_ids", "parameters", "pinned", "scientific_intent"):
                    if field in existing_legacy_card:
                        initial_card[field] = existing_legacy_card[field]
                initial_card["tags"] = [
                    t for t in existing_legacy_card["tags"] if not t.startswith("run_metrics:")
                ]
            _persist_runcard(ws, initial_card)
            if should_register:
                print(f"LEMMATA_RUN_ID={safe_id}", flush=True)
                for warning in _claim_link_warnings(ws, list(claim_ids or [])):
                    print(warning, file=sys.stderr, flush=True)

        track_artifacts = should_register or existing_legacy_card is not None
        before_artifacts = _snapshot_artifact_mtimes(ws) if track_artifacts else {}
        hashes = _input_hashes(ws, source_files) if initial_card and source_files else None

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        env["LEMMATA_RUN_ID"] = safe_id
        env["LEMMATA_TRACKED_RUN_ID"] = safe_id
        env["LEMMATA_PROGRESS_FILE"] = str(progress_path)
        if using_project_venv and venv_python is not None:
            venv_dir = ws / ".venv"
            venv_bin = venv_python.parent
            env["VIRTUAL_ENV"] = str(venv_dir)
            env.pop("PYTHONHOME", None)
            existing_path = env.get("PATH", "")
            path_parts = [p for p in existing_path.split(os.pathsep) if p and p != str(venv_bin)]
            env["PATH"] = os.pathsep.join([str(venv_bin), *path_parts])

        rc = 1
        escalated = False
        group_torn_down = False
        try:
            if interrupted is not None:
                rc = -interrupted
            else:
                proc = subprocess.Popen(
                    exec_cmd,
                    cwd=str(ws),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                    start_new_session=(os.name == "posix"),
                    preexec_fn=_make_linux_pdeathsig_preexec(),
                )
                wall_deadline = (
                    time.monotonic() + float(max_wall_seconds)
                    if max_wall_seconds is not None
                    else None
                )
                if interrupted is not None:
                    _forward_signal(interrupted, None)

                with state_lock:
                    state["pid"] = proc.pid
                    _flush(force=True)

                t_out = threading.Thread(target=_pump, args=(proc.stdout, sys.stdout), daemon=True)
                t_err = threading.Thread(target=_pump, args=(proc.stderr, sys.stderr), daemon=True)
                t_hb = threading.Thread(target=_heartbeat, daemon=True)
                t_out.start()
                t_err.start()
                t_hb.start()

                while True:
                    wait_slice = 0.2
                    if wall_deadline is not None and interrupted is None and proc.poll() is None:
                        wall_rem = wall_deadline - time.monotonic()
                        if wall_rem <= 0:
                            _forward_signal(signal.SIGTERM, None)
                        else:
                            wait_slice = min(wait_slice, max(0.01, wall_rem))
                    if interrupted is not None and not escalated:
                        base_t = interrupted_at if interrupted_at is not None else time.monotonic()
                        remaining = (base_t + grace_s) - time.monotonic()
                        if remaining <= 0:
                            if os.name == "posix":
                                with contextlib.suppress(OSError):
                                    os.killpg(proc.pid, signal.SIGKILL)
                            else:
                                with contextlib.suppress(OSError):
                                    proc.kill()
                            escalated = True
                        else:
                            wait_slice = min(0.2, max(0.01, remaining))
                    try:
                        rc = proc.wait(timeout=wait_slice)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                if (
                    escalated
                    and interrupted is not None
                    and os.name == "posix"
                    and hasattr(signal, "SIGKILL")
                    and rc == -signal.SIGKILL
                ):
                    rc = -interrupted
                if os.name == "posix" and not escalated and (interrupted is not None or rc < 0):
                    rem_grace = (
                        max(0.05, (interrupted_at + grace_s) - time.monotonic())
                        if interrupted_at is not None
                        else min(1.0, grace_s)
                    )
                    _terminate_process_group(proc.pid, grace_seconds=min(1.0, rem_grace))
                    group_torn_down = True
                stop_heartbeat.set()
                t_out.join(timeout=2.0)
                t_err.join(timeout=2.0)
                t_hb.join(timeout=1.0)
        finally:
            stop_heartbeat.set()
            if proc is not None:
                if proc.poll() is None:
                    if os.name == "posix":
                        with contextlib.suppress(OSError):
                            os.killpg(proc.pid, signal.SIGTERM)
                        try:
                            proc.wait(timeout=min(1.0, grace_s))
                        except subprocess.TimeoutExpired:
                            with contextlib.suppress(OSError):
                                os.killpg(proc.pid, signal.SIGKILL)
                            with contextlib.suppress(subprocess.TimeoutExpired):
                                proc.wait(timeout=2.0)
                    else:
                        with contextlib.suppress(OSError):
                            proc.kill()
                        with contextlib.suppress(subprocess.TimeoutExpired):
                            proc.wait(timeout=2.0)
                    group_torn_down = True
                elif os.name == "posix" and not escalated and not group_torn_down and (
                    interrupted is not None or rc < 0
                ):
                    _terminate_process_group(proc.pid, grace_seconds=min(1.0, grace_s))
                for stream in (proc.stdout, proc.stderr):
                    if stream is not None:
                        with contextlib.suppress(OSError):
                            stream.close()
            cancel_sigs = {signal.SIGINT, signal.SIGTERM}
            was_cancelled = (interrupted in cancel_sigs) or (rc in (-signal.SIGINT, -signal.SIGTERM))
            with state_lock:
                state["exit_code"] = rc
                state["pid"] = None
                if rc == 0:
                    state["state"] = "completed"
                    if state["total"] is not None:
                        state["completed"] = state["total"]
                    state["pct"] = 100.0
                elif was_cancelled:
                    state["state"] = "cancelled"
                else:
                    state["state"] = "failed"
                _flush(force=True)
                final_progress = _progress_snapshot(state)
                elapsed_s = float(state["elapsed_seconds"])

            with tail_lock:
                tail_snapshot = bytes(tail)
                stdout_bytes_snap = stdout_bytes
                stdout_complete_snap = stdout_complete

            if capture:
                try:
                    _atomic_write_json(capture_dir / f"{uuid.uuid4().hex}.json", {
                        "run_id": safe_id,
                        "started_at": started_iso,
                        "exit_code": rc,
                        "truncated": not stdout_complete_snap or stdout_bytes_snap > tail_limit,
                        "stdout": tail_snapshot[-tail_limit:].decode("utf-8", errors="replace"),
                    })
                except OSError as exc:
                    print(f"Could not save run output: {exc}", file=sys.stderr)

            if track_artifacts:
                base_card = initial_card if initial_card is not None else existing_legacy_card
                current = _read_existing_runcard(ws, safe_id) or (dict(base_card) if base_card is not None else None)
                if current is not None and (not initial_card or current.get("started_at") == started_iso):
                    new_figures, new_data = _discover_new_artifacts(ws, before_artifacts)
                    current["source_files"] = _merge_unique(current.get("source_files"), source_files)
                    if not current.get("logic_hash") and logic_hash:
                        current["logic_hash"] = logic_hash
                    if not current.get("ast_hash") and ast_hash:
                        current["ast_hash"] = ast_hash
                    if not current.get("source_hash") and source_hash:
                        current["source_hash"] = source_hash
                    if not current.get("conventions_sha256") and conventions_sha256:
                        current["conventions_sha256"] = conventions_sha256
                    if rc == 0 or was_cancelled:
                        current["figures"] = _merge_unique(current.get("figures"), new_figures)
                        if rc == 0 and hashes and stdout_complete_snap and stdout_bytes_snap <= tail_limit:
                            tag = _save_metrics(ws, safe_id, started_iso, hashes, tail_snapshot)
                            if tag:
                                current["tags"] = _merge_unique(current.get("tags"), [tag])
                        merged_obs = dict(current.get("observables") or {})
                        for k, v in _extract_stdout_observables(tail_snapshot).items():
                            merged_obs.setdefault(k, v)
                        for k, v in (observables or {}).items():
                            merged_obs.setdefault(k, v)
                        current["observables"] = merged_obs
                    current["data_files"] = _merge_unique(current.get("data_files"), new_data)
                    if not str(current.get("scientific_intent") or "").strip() and eff_intent:
                        current["scientific_intent"] = eff_intent
                    current["progress"] = final_progress
                    if current.get("runtime_seconds") is None:
                        current["runtime_seconds"] = elapsed_s
                    if rc == 0:
                        if current.get("status") in {"planned", "running", None}:
                            current["status"] = "success"
                    elif was_cancelled:
                        current["status"] = "cancelled"
                    else:
                        current["status"] = "failed"
                        current["overall_health"] = "fail"
                    _persist_runcard(ws, current)
                    if current.get("status") == "cancelled" and not current.get("observables"):
                        print(
                            f"lemmata track: run {safe_id} ended cancelled without observables; "
                            "emit periodic METRICS_JSON lines or save checkpoints before timeout.",
                            file=sys.stderr,
                            flush=True,
                        )
                    if trigger_curate and (
                        rc == 0
                        or (
                            was_cancelled
                            and (current.get("observables") or new_data or new_figures)
                        )
                    ):
                        _maybe_trigger_milestone_curation(ws)
    finally:
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)

    return rc


def _build_arg_parser(*, include_command: bool) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Track live execution progress for a Lemmata study run."
    )
    parser.add_argument(
        "run_id",
        nargs="?",
        default=None,
        help="Existing run_id, 'auto', or omit with --study to auto-register",
    )
    parser.add_argument(
        "--workspace",
        "-w",
        default=None,
        help="Workspace root directory (defaults to current working directory)",
    )
    parser.add_argument(
        "--study",
        default=None,
        help="Study title (<= 60 chars) for auto-registering a running RunCard",
    )
    parser.add_argument(
        "--claim",
        "--claims",
        dest="claims",
        action="append",
        default=None,
        help="Linked claim ID(s) (repeatable or comma-separated)",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Optional run slug/name (defaults to script stem)",
    )
    parser.add_argument(
        "--params",
        action="append",
        default=None,
        help="Physical params as JSON object or comma-separated key=value pairs",
    )
    parser.add_argument(
        "--obs",
        "--observables",
        dest="observables",
        action="append",
        default=None,
        help="Scalar observables as JSON object or comma-separated key=value pairs",
    )
    parser.add_argument(
        "--intent",
        "--scientific-intent",
        dest="scientific_intent",
        default="",
        help="Optional short scientific intent (defaults to script module docstring)",
    )
    parser.add_argument(
        "--no-curate",
        action="store_true",
        help="Skip triggering background milestone curation when this run finishes",
    )
    parser.add_argument(
        "--max-wall-seconds",
        type=float,
        default=None,
        help="Optional wall-clock timeout in seconds; terminates the process group cleanly on expiry",
    )
    if include_command:
        parser.add_argument(
            "command",
            nargs=argparse.REMAINDER,
            help="Command to run (prefix with --, e.g. -- scripts/sweep.py)",
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in raw_argv:
        sep = raw_argv.index("--")
        head = raw_argv[:sep]
        command = raw_argv[sep + 1 :]
        parser = _build_arg_parser(include_command=False)
        args = parser.parse_args(head)
    else:
        parser = _build_arg_parser(include_command=True)
        args = parser.parse_args(raw_argv)
        command = list(args.command)

    ws = Path(args.workspace) if args.workspace else None
    try:
        claim_ids = _parse_claim_args(args.claims)
        params = _parse_params_args(args.params, flag_name="--params")
        obs = _parse_params_args(args.observables, flag_name="--obs")
        rc = run_tracked(
            args.run_id,
            command,
            workspace=ws,
            study=args.study,
            claim_ids=claim_ids or None,
            name=args.name,
            params=params or None,
            observables=obs or None,
            scientific_intent=args.scientific_intent or "",
            trigger_curate=not bool(args.no_curate),
            max_wall_seconds=args.max_wall_seconds,
        )
        return 128 - rc if rc < 0 else rc
    except ValueError as exc:
        print(f"lemmata track: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
