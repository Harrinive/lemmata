#!/usr/bin/env python3
"""Programmatic live progress tracker for simulation scripts (pure Python stdlib).

Wraps any local script or command, streams stdout/stderr live without buffering,
parses standard progress lines (`[12/50]`, `12/50`, `step 12 of 50`, `42%`,
`tqdm` bars, or `LEMMATA_PROGRESS: {...}`), and atomically writes
`.research/progress/<run_id>.json` so the Lemmata Compute Matrix renders a live
progress bar without requiring manual agent status reports.

Usage:
    uv run python hooks/track_run.py <run_id> -- scripts/sweep.py [args...]
    uv run python hooks/track_run.py <run_id> -- uv run python scripts/sweep.py
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_STRUCTURED_RE = re.compile(r"LEMMATA_PROGRESS\s*:\s*(\{.*\})\s*$")
_TQDM_RE = re.compile(
    r"(?:(?P<stage>[^:|]{1,48}):\s*)?(?P<pct>\d{1,3})%\|[^|]*\|\s*(?P<done>\d+)\s*/\s*(?P<total>\d+)"
)
_BRACKET_FRAC_RE = re.compile(
    r"[\[(]\s*(?P<done>\d+)\s*/\s*(?P<total>\d+)\s*[\])](?:\s*[:\-–—]?\s*(?P<stage>[^\r\n]{0,80}))?"
)
_WORD_FRAC_RE = re.compile(
    r"\b(?:step|pt|point|iter|iteration|sweep|batch|stage|run|grid|task|progress)\b"
    r"[^\d\r\n]{0,12}(?P<done>\d+)\s*(?:/|of)\s*(?P<total>\d+)"
    r"(?:\s*[:\-–—]?\s*(?P<stage>[^\r\n]{0,80}))?",
    re.IGNORECASE,
)
_PCT_RE = re.compile(
    r"(?:(?P<stage>[A-Za-z][A-Za-z0-9 _\-/]{1,48}?)\s*[:\-–—]\s*)?(?P<pct>\d{1,3}(?:\.\d+)?)\s*%"
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _clean_stage(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"\s+", " ", raw).strip(" \t\r\n:|-–—")
    return cleaned[:80]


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


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _sanitize_run_id(run_id: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", run_id.strip())
    if not clean or clean in {".", ".."}:
        raise ValueError(f"Invalid run_id: {run_id!r}")
    return clean


def _normalize_command(cmd: list[str]) -> list[str]:
    if not cmd:
        raise ValueError("Missing command after '--'")
    if cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise ValueError("Missing command after '--'")
    if cmd[0].endswith(".py"):
        return [sys.executable, *cmd]
    return cmd


def run_tracked(
    run_id: str,
    cmd: list[str],
    *,
    workspace: Path | None = None,
    min_write_interval: float = 0.2,
) -> int:
    """Execute `cmd` while tracking live progress into `.research/progress/<run_id>.json`."""
    safe_id = _sanitize_run_id(run_id)
    ws = (workspace or Path.cwd()).expanduser().resolve()
    progress_path = ws / ".research" / "progress" / f"{safe_id}.json"
    exec_cmd = _normalize_command(cmd)

    started_mono = time.monotonic()
    started_iso = _utc_now_iso()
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

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["LEMMATA_RUN_ID"] = safe_id
    env["LEMMATA_PROGRESS_FILE"] = str(progress_path)

    proc = subprocess.Popen(
        exec_cmd,
        cwd=str(ws),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )

    with state_lock:
        state["pid"] = proc.pid
        _flush(force=True)

    def _forward_signal(signum: int, _frame: Any) -> None:
        with contextlib.suppress(OSError):
            proc.send_signal(signum)

    prev_int = signal.getsignal(signal.SIGINT)
    prev_term = signal.getsignal(signal.SIGTERM)
    with contextlib.suppress(ValueError):
        signal.signal(signal.SIGINT, _forward_signal)
        signal.signal(signal.SIGTERM, _forward_signal)

    def _pump(stream: Any, target: Any) -> None:
        buf = bytearray()
        while True:
            chunk = stream.read(1024)
            if not chunk:
                break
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
                        if parsed["completed"] is not None:
                            state["completed"] = parsed["completed"]
                        if parsed["total"] is not None:
                            state["total"] = parsed["total"]
                        if parsed["pct"] is not None:
                            state["pct"] = parsed["pct"]
                        if parsed["stage"]:
                            state["stage"] = parsed["stage"]
                        _flush(force=(parsed.get("pct") == 100.0))
        if buf:
            parsed = parse_progress_line(bytes(buf).decode("utf-8", errors="replace"))
            if parsed is not None:
                with state_lock:
                    if parsed["completed"] is not None:
                        state["completed"] = parsed["completed"]
                    if parsed["total"] is not None:
                        state["total"] = parsed["total"]
                    if parsed["pct"] is not None:
                        state["pct"] = parsed["pct"]
                    if parsed["stage"]:
                        state["stage"] = parsed["stage"]
                    _flush(force=True)

    t_out = threading.Thread(target=_pump, args=(proc.stdout, sys.stdout), daemon=True)
    t_err = threading.Thread(target=_pump, args=(proc.stderr, sys.stderr), daemon=True)
    t_out.start()
    t_err.start()

    try:
        rc = proc.wait()
        t_out.join(timeout=2.0)
        t_err.join(timeout=2.0)
    finally:
        with contextlib.suppress(ValueError):
            signal.signal(signal.SIGINT, prev_int)
            signal.signal(signal.SIGTERM, prev_term)

    with state_lock:
        state["exit_code"] = rc
        state["pid"] = None
        if rc == 0:
            state["state"] = "completed"
            if state["total"] is not None:
                state["completed"] = state["total"]
            state["pct"] = 100.0
        else:
            state["state"] = "failed"
        _flush(force=True)

    return rc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Track live execution progress for a Lemmata study run."
    )
    parser.add_argument("run_id", help="Run ID returned by log_study_run")
    parser.add_argument(
        "--workspace",
        "-w",
        default=None,
        help="Workspace root directory (defaults to current working directory)",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Command to run (prefix with --, e.g. -- scripts/sweep.py)",
    )
    args = parser.parse_args(argv)
    ws = Path(args.workspace) if args.workspace else None
    try:
        return run_tracked(args.run_id, list(args.command), workspace=ws)
    except ValueError as exc:
        print(f"track_run.py: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
