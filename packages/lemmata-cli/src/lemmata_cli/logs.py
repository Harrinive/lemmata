"""Unified observability reader merging Lemmata traces with Acpira state, logs, and sessions."""

from __future__ import annotations

import collections
import contextlib
import importlib
import json
import math
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote

from lemmata_core.telemetry import (
    read_traces,
    resolve_log_dir,
    sanitize_detail,
    workspace_matches,
)

_SINCE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([smhd])\s*$", re.IGNORECASE)
_SINCE_MULTIPLIERS: dict[str, float] = {
    "s": 1.0,
    "m": 60.0,
    "h": 3600.0,
    "d": 86400.0,
}


def parse_since_duration(spec: str) -> float:
    """Parse a relative duration like `30s`, `15m`, `2h`, or `7d` into seconds."""
    match = _SINCE_RE.match(spec)
    if match is None:
        raise ValueError(
            f"Invalid duration {spec!r}. Expected `<number><s|m|h|d>` (e.g. '30m', '2h', '7d')."
        )
    amount = float(match.group(1))
    unit = match.group(2).lower()
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError(f"Duration must be positive, got {spec!r}.")
    return amount * _SINCE_MULTIPLIERS[unit]


def read_acpira_plugin_status(
    acpira_home: Path, *, plugin_id: str = "lemmata"
) -> dict[str, Any]:
    """Read `<acpira_home>/plugins/state.json` and report enabled vs proposed plugin state."""
    state_path = acpira_home.expanduser() / "plugins" / "state.json"
    base: dict[str, Any] = {
        "state_present": False,
        "activation_status": "absent",
        "plugin_id": plugin_id,
        "enabled": False,
        "proposed": False,
        "enabled_plugins": [],
        "proposed_plugins": [],
        "snapshot": None,
        "proposed_snapshot": None,
    }
    if not state_path.is_file():
        return base
    base["state_present"] = True
    try:
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
    except OSError as exc:
        return {**base, "activation_status": "unreadable", "error": str(exc)}
    except (json.JSONDecodeError, UnicodeError) as exc:
        return {**base, "activation_status": "invalid", "error": str(exc)}
    if not isinstance(loaded, dict) or any(
        key in loaded and not isinstance(loaded[key], dict) for key in ("plugins", "proposals")
    ):
        return {**base, "activation_status": "invalid", "error": "Expected state mappings"}

    plugins = loaded.get("plugins")
    proposals = loaded.get("proposals")
    plugins_map = plugins if isinstance(plugins, dict) else {}
    proposals_map = proposals if isinstance(proposals, dict) else {}

    enabled_plugins = sorted(
        str(pid)
        for pid, entry in plugins_map.items()
        if isinstance(entry, dict) and entry.get("enabled") is True
    )
    proposed_plugins = sorted(
        str(pid) for pid, entry in proposals_map.items() if isinstance(entry, dict)
    )

    plugin_entry = plugins_map.get(plugin_id)
    proposal_entry = proposals_map.get(plugin_id)

    enabled = bool(isinstance(plugin_entry, dict) and plugin_entry.get("enabled") is True)
    proposed = isinstance(proposal_entry, dict)
    snapshot = (
        plugin_entry.get("snapshot")
        if isinstance(plugin_entry, dict) and isinstance(plugin_entry.get("snapshot"), str)
        else None
    )
    proposed_snapshot = (
        proposal_entry.get("snapshot")
        if isinstance(proposal_entry, dict) and isinstance(proposal_entry.get("snapshot"), str)
        else None
    )

    return {
        "state_present": True,
        "activation_status": "active" if enabled else "pending" if proposed else "disabled",
        "plugin_id": plugin_id,
        "enabled": enabled,
        "proposed": proposed,
        "enabled_plugins": enabled_plugins,
        "proposed_plugins": proposed_plugins,
        "snapshot": snapshot,
        "proposed_snapshot": proposed_snapshot,
    }


def read_acpira_engine_log(acpira_home: Path, *, limit: int = 30) -> list[str]:
    """Return the last `limit` lines of `<acpira_home>/run/engine.log`."""
    if limit <= 0:
        return []
    log_path = acpira_home.expanduser() / "run" / "engine.log"
    if not log_path.is_file():
        return []
    try:
        with log_path.open("r", encoding="utf-8", errors="replace") as fh:
            tail = collections.deque((line.rstrip("\r\n") for line in fh), maxlen=limit)
        return list(tail)
    except OSError:
        return []


def _connect_sqlite_ro(db_path: Path) -> sqlite3.Connection:
    resolved = db_path.expanduser().resolve()
    encoded = quote(str(resolved), safe="/:")
    return sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=2.0)


def _parse_session_summary(raw_summary: Any, row_id: str) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    if isinstance(raw_summary, str) and raw_summary.strip():
        with contextlib.suppress(json.JSONDecodeError):
            loaded = json.loads(raw_summary)
            if isinstance(loaded, dict):
                parsed = loaded
    return {
        "id": str(parsed.get("id") or row_id),
        "title": str(parsed.get("title") or ""),
        "cwd": str(parsed.get("cwd") or ""),
        "agent": str(parsed.get("agent") or ""),
        "updated_at": str(parsed.get("updatedAt") or parsed.get("updated_at") or ""),
        "archived": bool(parsed.get("archived", False)),
    }


def read_acpira_sessions(
    acpira_home: Path,
    *,
    workspace: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Query `<acpira_home>/sessions/sessions.db` strictly read-only, newest-first."""
    if limit <= 0:
        return []
    db_path = acpira_home.expanduser() / "sessions" / "sessions.db"
    if not db_path.is_file():
        return []

    ws_query = workspace.strip() if workspace and workspace.strip() else None
    sessions: list[dict[str, Any]] = []
    try:
        conn = _connect_sqlite_ro(db_path)
        try:
            rows = conn.execute(
                "SELECT s.id, s.summary, COUNT(i.turn) "
                "FROM session s LEFT JOIN item i ON i.session_id = s.id "
                "GROUP BY s.id"
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []

    for row_id, raw_summary, item_count in rows:
        meta = _parse_session_summary(raw_summary, str(row_id))
        if ws_query is not None and not workspace_matches(meta["cwd"], ws_query):
            continue
        meta["item_count"] = int(item_count or 0)
        sessions.append(meta)

    sessions.sort(key=lambda item: (item["updated_at"], item["id"]), reverse=True)
    return sessions[:limit]


def _decompress_zstd(raw: bytes) -> bytes | None:
    try:
        zstandard = importlib.import_module("zstandard")
    except ImportError:
        zstandard = None

    if zstandard is not None:
        try:
            dctx = zstandard.ZstdDecompressor()
            try:
                return bytes(dctx.decompress(raw))
            except Exception:
                with dctx.stream_reader(raw) as reader:
                    return bytes(reader.read())
        except Exception:
            pass

    zstd_bin = shutil.which("zstd")
    if zstd_bin:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            proc = subprocess.run(
                [zstd_bin, "-dc"],
                input=raw,
                capture_output=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout
    return None


def _decode_item_payload(codec: int, payload: bytes | memoryview | str) -> dict[str, Any]:
    raw_bytes = (
        payload.encode("utf-8")
        if isinstance(payload, str)
        else bytes(payload)
    )
    if codec == 0:
        try:
            loaded = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            if isinstance(loaded, dict):
                return loaded
            return {"text": str(loaded)}
        except json.JSONDecodeError:
            return {"text": raw_bytes.decode("utf-8", errors="replace")}

    if codec == 1:
        decompressed = _decompress_zstd(raw_bytes)
        if decompressed is not None:
            with contextlib.suppress(json.JSONDecodeError):
                loaded = json.loads(decompressed.decode("utf-8", errors="replace"))
                if isinstance(loaded, dict):
                    return loaded
                return {"text": str(loaded)}
        return {"compressed": True, "bytes": len(raw_bytes)}

    return {"compressed": True, "codec": codec, "bytes": len(raw_bytes)}


def _collapse_preview(value: Any, *, max_chars: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    compact = " ".join(value.split())
    if not compact:
        return None
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def _summarize_transcript_item(
    turn: int, block: int, decoded: dict[str, Any]
) -> dict[str, Any]:
    if decoded.get("compressed") is True:
        byte_len = int(decoded.get("bytes") or 0)
        return {
            "turn": turn,
            "block": block,
            "kind": "compressed",
            "role": None,
            "verb": None,
            "target": None,
            "text_preview": f"<compressed {byte_len} bytes>",
            "usage": None,
            "compressed": True,
            "bytes": byte_len,
        }

    role = decoded.get("role") if isinstance(decoded.get("role"), str) else None
    raw_type = decoded.get("type") if isinstance(decoded.get("type"), str) else None
    raw_kind = decoded.get("kind") if isinstance(decoded.get("kind"), str) else None
    kind = raw_type or raw_kind or role or "item"

    verb = decoded.get("verb") if isinstance(decoded.get("verb"), str) else None
    target = _collapse_preview(decoded.get("target"), max_chars=160)
    text_preview = (
        _collapse_preview(decoded.get("text"))
        or _collapse_preview(decoded.get("markdown"))
        or _collapse_preview(decoded.get("content"))
    )
    usage_raw = decoded.get("usage")
    usage = sanitize_detail(usage_raw) if isinstance(usage_raw, dict) else None

    return {
        "turn": turn,
        "block": block,
        "kind": kind,
        "role": role,
        "verb": verb,
        "target": target,
        "text_preview": text_preview,
        "usage": usage,
    }


def read_acpira_session_transcript(
    acpira_home: Path,
    session_prefix: str,
    *,
    limit: int = 40,
) -> dict[str, Any] | None:
    """Read compact transcript items for the unique or latest session matching `session_prefix`."""
    prefix = session_prefix.strip().lower()
    if not prefix:
        return None
    db_path = acpira_home.expanduser() / "sessions" / "sessions.db"
    if not db_path.is_file():
        return None

    try:
        conn = _connect_sqlite_ro(db_path)
        try:
            all_sessions = conn.execute("SELECT id, summary FROM session").fetchall()
            matches: list[dict[str, Any]] = []
            for row_id, raw_summary in all_sessions:
                meta = _parse_session_summary(raw_summary, str(row_id))
                if meta["id"].lower().startswith(prefix) or str(row_id).lower().startswith(prefix):
                    meta["_row_id"] = str(row_id)
                    matches.append(meta)
            if not matches:
                return None
            matches.sort(key=lambda item: (item["updated_at"], item["id"]), reverse=True)
            chosen = matches[0]
            chosen_row_id = str(chosen.pop("_row_id"))

            rows = conn.execute(
                "SELECT turn, block, codec, payload "
                "FROM item WHERE session_id = ? "
                "ORDER BY turn ASC, block ASC",
                (chosen_row_id,),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return None

    non_meta_rows = [r for r in rows if int(r[0]) >= 0]
    selected_rows = non_meta_rows if non_meta_rows else rows
    entries = [
        _summarize_transcript_item(int(turn), int(block), _decode_item_payload(int(codec), payload))
        for turn, block, codec, payload in selected_rows
    ]
    sliced = entries[-limit:] if limit > 0 else []
    return {
        "session": chosen,
        "total_items": len(entries),
        "entries": sliced,
    }


def build_logs_report(
    *,
    log_dir: Path | None = None,
    acpira_home: Path | None = None,
    sources: set[str] | None = None,
    workspace: str | None = None,
    session: str | None = None,
    errors_only: bool = False,
    since: str | None = None,
    tail: int = 40,
    include_acpira: bool = False,
    engine_tail: int = 30,
    session_limit: int = 10,
) -> dict[str, Any]:
    """Assemble a unified diagnostics report combining Lemmata traces and optional Acpira data."""
    since_seconds = parse_since_duration(since) if since is not None and since.strip() else None

    if log_dir is not None:
        resolved_log_dir: Path | None = log_dir.expanduser()
    else:
        inferred_data_dir = (
            acpira_home.expanduser() / "plugins" / ".data" / "lemmata"
            if acpira_home is not None
            else None
        )
        resolved_log_dir = resolve_log_dir(data_dir=inferred_data_dir)

    outcomes = {"error", "denied"} if errors_only else None
    traces = (
        read_traces(
            resolved_log_dir,
            sources=sources,
            workspace=workspace,
            session=session,
            outcomes=outcomes,
            since_seconds=since_seconds,
            limit=tail,
        )
        if resolved_log_dir is not None
        else []
    )

    report: dict[str, Any] = {
        "log_dir": str(resolved_log_dir) if resolved_log_dir is not None else None,
        "trace_count": len(traces),
        "traces": traces,
    }

    resolved_acpira = (acpira_home or Path("~/.acpira")).expanduser()
    if include_acpira:
        acpira_section: dict[str, Any] = {
            "home": str(resolved_acpira),
            "plugin_status": read_acpira_plugin_status(resolved_acpira),
            "engine_log": read_acpira_engine_log(resolved_acpira, limit=engine_tail),
            "sessions": read_acpira_sessions(
                resolved_acpira, workspace=workspace, limit=session_limit
            ),
        }
        if session and session.strip():
            acpira_section["session_transcript"] = read_acpira_session_transcript(
                resolved_acpira, session, limit=tail
            )
        report["acpira"] = acpira_section
    elif session and session.strip():
        transcript = read_acpira_session_transcript(resolved_acpira, session, limit=tail)
        if transcript is not None:
            report["acpira"] = {
                "home": str(resolved_acpira),
                "session_transcript": transcript,
            }

    return report


__all__ = [
    "build_logs_report",
    "parse_since_duration",
    "read_acpira_engine_log",
    "read_acpira_plugin_status",
    "read_acpira_session_transcript",
    "read_acpira_sessions",
]
