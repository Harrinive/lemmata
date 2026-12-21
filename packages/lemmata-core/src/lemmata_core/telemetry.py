"""Pure-stdlib structured JSONL telemetry for Lemmata runtime, MCP, guard, and curator.

Deliberately avoids third-party dependencies (no pydantic, pyyaml, mcp, rich) so
lightweight entrypoints such as `guard_hook.py` and `acpira_plugin.py` can load
this module directly via `importlib.util.spec_from_file_location`.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import json
import math
import os
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

TraceSource = Literal["runtime", "mcp", "guard", "curator"]
TraceOutcome = Literal["ok", "error", "denied", "skipped"]

VALID_SOURCES: frozenset[str] = frozenset({"runtime", "mcp", "guard", "curator"})
VALID_OUTCOMES: frozenset[str] = frozenset({"ok", "error", "denied", "skipped"})

DEFAULT_RETENTION_DAYS = 14
_OFF_SENTINELS: frozenset[str] = frozenset({"off", "0", "false", "none"})
_SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "private_key",
)
_TRACE_FILE_RE = re.compile(r"^([a-z0-9_-]+)-(\d{4}-\d{2}-\d{2})\.jsonl$")

_UTC = _dt.timezone(_dt.timedelta(0))
_WRITE_LOCK = threading.Lock()
_PRUNED_KEYS: set[tuple[str, str, str]] = set()


@dataclass(frozen=True)
class TraceEvent:
    """One structured observability event persisted to `<log_dir>/<source>-<YYYY-MM-DD>.jsonl`."""

    ts: str
    source: TraceSource
    event: str
    outcome: TraceOutcome
    duration_ms: float | None = None
    workspace: str | None = None
    session: str | None = None
    pid: int = 0
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        dur: float | None = None
        if self.duration_ms is not None and math.isfinite(self.duration_ms):
            dur = round(float(self.duration_ms), 3)
        return {
            "ts": self.ts,
            "source": self.source,
            "event": self.event,
            "outcome": self.outcome,
            "duration_ms": dur,
            "workspace": self.workspace,
            "session": self.session,
            "pid": self.pid,
            "detail": self.detail,
        }


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 millisecond precision (`...Z`)."""
    return _dt.datetime.now(_UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def resolve_log_dir(data_dir: str | Path | None = None) -> Path | None:
    """Resolve the active Lemmata trace directory or return `None` when telemetry is disabled.

    Precedence:
    1. `LEMMATA_LOG_DIR` env (`off`/`0`/`false`/`none` disables; non-empty path overrides).
    2. Explicit `data_dir` argument -> `<data_dir>/logs`.
    3. `ACPIRA_PLUGIN_DATA` env -> `<ACPIRA_PLUGIN_DATA>/logs`.
    4. Default fallback -> `~/.acpira/plugins/.data/lemmata/logs`.
    """
    raw_env = os.environ.get("LEMMATA_LOG_DIR")
    if raw_env is not None:
        stripped = raw_env.strip()
        if stripped.lower() in _OFF_SENTINELS:
            return None
        if stripped:
            return Path(stripped).expanduser()

    if data_dir is not None:
        raw_data = str(data_dir).strip()
        if raw_data:
            return Path(raw_data).expanduser() / "logs"

    plugin_data = os.environ.get("ACPIRA_PLUGIN_DATA")
    if plugin_data is not None and plugin_data.strip():
        return Path(plugin_data.strip()).expanduser() / "logs"

    return Path.home() / ".acpira" / "plugins" / ".data" / "lemmata" / "logs"


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(tok in normalized for tok in _SENSITIVE_KEY_TOKENS)


def _truncate_str(text: str, max_str: int) -> str:
    if len(text) <= max_str:
        return text
    if max_str <= 3:
        return text[:max_str]
    return text[: max_str - 3] + "..."


def sanitize_detail(
    value: Any,
    *,
    max_str: int = 240,
    max_items: int = 12,
    max_keys: int = 20,
    max_depth: int = 4,
) -> Any:
    """Sanitize arbitrary values into compact, secret-redacted, strict-JSON-safe data."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return _truncate_str(value, max_str)
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    if isinstance(value, Path):
        return _truncate_str(str(value), max_str)
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        if max_depth <= 0:
            return "<truncated>"
        out: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= max_keys:
                break
            k_str = _truncate_str(str(k), max_str)
            if _is_sensitive_key(k_str):
                out[k_str] = "[REDACTED]"
            else:
                out[k_str] = sanitize_detail(
                    v,
                    max_str=max_str,
                    max_items=max_items,
                    max_keys=max_keys,
                    max_depth=max_depth - 1,
                )
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        if max_depth <= 0:
            return "<truncated>"
        seq = list(value)
        return [
            sanitize_detail(
                item,
                max_str=max_str,
                max_items=max_items,
                max_keys=max_keys,
                max_depth=max_depth - 1,
            )
            for item in seq[:max_items]
        ]
    return _truncate_str(str(value), max_str)


def _retention_days() -> int:
    raw = os.environ.get("LEMMATA_LOG_RETENTION_DAYS")
    if raw is None or not raw.strip():
        return DEFAULT_RETENTION_DAYS
    try:
        parsed = int(raw.strip())
    except ValueError:
        return DEFAULT_RETENTION_DAYS
    return parsed if parsed >= 0 else DEFAULT_RETENTION_DAYS


def _prune_old_files_locked(target_dir: Path, source: str, utc_day: str) -> None:
    key = (str(target_dir), source, utc_day)
    if key in _PRUNED_KEYS:
        return
    _PRUNED_KEYS.add(key)

    try:
        today = _dt.date.fromisoformat(utc_day)
    except ValueError:
        return

    cutoff = today - _dt.timedelta(days=_retention_days())
    prefix = f"{source}-"
    with contextlib.suppress(OSError):
        for entry in target_dir.iterdir():
            name = entry.name
            if not name.startswith(prefix) or not name.endswith(".jsonl"):
                continue
            m = _TRACE_FILE_RE.match(name)
            if m is None or m.group(1) != source:
                continue
            try:
                file_day = _dt.date.fromisoformat(m.group(2))
            except ValueError:
                continue
            if file_day < cutoff:
                with contextlib.suppress(OSError):
                    entry.unlink(missing_ok=True)


def emit_trace(
    source: TraceSource,
    event: str,
    outcome: TraceOutcome = "ok",
    *,
    duration_ms: float | None = None,
    workspace: str | Path | None = None,
    session: str | None = None,
    detail: Mapping[str, Any] | None = None,
    data_dir: str | Path | None = None,
    log_dir: str | Path | None = None,
    ts: str | None = None,
) -> Path | None:
    """Append one compact JSONL trace event to `<log_dir>/<source>-<YYYY-MM-DD>.jsonl`.

    Never raises to the caller; returns the written path or `None` if disabled or failed.
    """
    try:
        target_dir = (
            Path(log_dir).expanduser()
            if log_dir is not None
            else resolve_log_dir(data_dir=data_dir)
        )
        if target_dir is None:
            return None

        event_ts = ts.strip() if isinstance(ts, str) and ts.strip() else utc_now_iso()
        utc_day = event_ts[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", utc_day):
            utc_day = _dt.datetime.now(_UTC).strftime("%Y-%m-%d")

        clean_dur: float | None = None
        if duration_ms is not None:
            d_val = float(duration_ms)
            if math.isfinite(d_val):
                clean_dur = round(d_val, 3)

        clean_ws = str(workspace).strip() or None if workspace is not None else None
        clean_sess = str(session).strip() or None if session is not None else None

        sanitized_detail = sanitize_detail(dict(detail)) if detail else {}
        if not isinstance(sanitized_detail, dict):
            sanitized_detail = {"value": sanitized_detail}

        record = TraceEvent(
            ts=event_ts,
            source=source,
            event=str(event),
            outcome=outcome,
            duration_ms=clean_dur,
            workspace=clean_ws,
            session=clean_sess,
            pid=os.getpid(),
            detail=sanitized_detail,
        )
        payload = (
            json.dumps(
                record.to_dict(),
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")

        file_path = target_dir / f"{source}-{utc_day}.jsonl"
        with _WRITE_LOCK:
            target_dir.mkdir(parents=True, exist_ok=True)
            _prune_old_files_locked(target_dir, source, utc_day)
            fd = os.open(file_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            try:
                view = memoryview(payload)
                written = 0
                while written < len(view):
                    written += os.write(fd, view[written:])
            finally:
                os.close(fd)
        return file_path
    except Exception:
        return None


def _parse_iso_utc(ts_str: Any) -> _dt.datetime | None:
    if not isinstance(ts_str, str) or not ts_str.strip():
        return None
    raw = ts_str.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = _dt.datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=_UTC)
    return parsed.astimezone(_UTC)


def workspace_matches(candidate: str | None, query: str) -> bool:
    """Return True if `candidate` matches `query` by case-insensitive substring or resolved path."""
    if not candidate or not candidate.strip():
        return False
    q_stripped = query.strip()
    if not q_stripped:
        return True
    cand_stripped = candidate.strip()
    q_low = q_stripped.lower()
    if q_low in cand_stripped.lower():
        return True
    with contextlib.suppress(OSError):
        q_res = str(Path(q_stripped).expanduser().resolve()).lower()
        c_res = str(Path(cand_stripped).expanduser().resolve()).lower()
        if q_res == c_res or q_res in c_res:
            return True
    return False


def read_traces(
    log_dir: Path,
    *,
    sources: set[str] | None = None,
    workspace: str | None = None,
    session: str | None = None,
    outcomes: set[str] | None = None,
    since_seconds: float | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Read, filter, and merge per-source daily trace files in chronological order."""
    if limit <= 0:
        return []
    resolved_dir = log_dir.expanduser()
    if not resolved_dir.is_dir():
        return []

    sources_norm = {s.strip().lower() for s in sources if s.strip()} if sources else None
    outcomes_norm = {o.strip().lower() for o in outcomes if o.strip()} if outcomes else None
    session_prefix = session.strip().lower() if session and session.strip() else None
    ws_query = workspace.strip() if workspace and workspace.strip() else None

    cutoff_dt: _dt.datetime | None = None
    cutoff_file_day: _dt.date | None = None
    if since_seconds is not None:
        cutoff_dt = _dt.datetime.now(_UTC) - _dt.timedelta(seconds=max(0.0, float(since_seconds)))
        cutoff_file_day = cutoff_dt.date() - _dt.timedelta(days=1)

    matched: list[tuple[str, int, dict[str, Any]]] = []
    seq = 0
    try:
        entries = sorted(resolved_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return []

    for path in entries:
        if not path.is_file():
            continue
        m = _TRACE_FILE_RE.match(path.name)
        if m is None:
            continue
        file_source = m.group(1).lower()
        if sources_norm is not None and file_source not in sources_norm:
            continue
        if cutoff_file_day is not None:
            try:
                if _dt.date.fromisoformat(m.group(2)) < cutoff_file_day:
                    continue
            except ValueError:
                pass

        try:
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                for raw_line in fh:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    ts_val = obj.get("ts")
                    if not isinstance(ts_val, str) or not ts_val.strip():
                        continue
                    src_val = str(obj.get("source") or file_source).lower()
                    if sources_norm is not None and src_val not in sources_norm:
                        continue
                    out_val = str(obj.get("outcome") or "").lower()
                    if outcomes_norm is not None and out_val not in outcomes_norm:
                        continue
                    if cutoff_dt is not None:
                        parsed_dt = _parse_iso_utc(ts_val)
                        if parsed_dt is None or parsed_dt < cutoff_dt:
                            continue
                    if ws_query is not None:
                        rec_ws = obj.get("workspace")
                        if not isinstance(rec_ws, str) or not workspace_matches(rec_ws, ws_query):
                            continue
                    if session_prefix is not None:
                        rec_sess = obj.get("session")
                        if (
                            not isinstance(rec_sess, str)
                            or not rec_sess.strip().lower().startswith(session_prefix)
                        ):
                            continue
                    seq += 1
                    matched.append((ts_val, seq, obj))
        except OSError:
            continue

    matched.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in matched[-limit:]]


__all__ = [
    "DEFAULT_RETENTION_DAYS",
    "TraceEvent",
    "TraceOutcome",
    "TraceSource",
    "VALID_OUTCOMES",
    "VALID_SOURCES",
    "emit_trace",
    "read_traces",
    "resolve_log_dir",
    "sanitize_detail",
    "utc_now_iso",
    "workspace_matches",
]
