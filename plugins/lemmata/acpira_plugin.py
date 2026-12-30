"""Self-contained stdlib-only Acpira v2.2.4 ndjson JSON-RPC 2.0 plugin runtime SDK."""

from __future__ import annotations

import contextlib
import datetime as _dt
import importlib
import importlib.util
import json
import math
import os
import posixpath
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, TextIO

Handler = Callable[[dict[str, Any]], Any]

_TELEMETRY_UNSET = object()
_TELEMETRY_MOD: Any = _TELEMETRY_UNSET
_TELEMETRY_LOCK = threading.Lock()


def _get_telemetry() -> Any | None:
    global _TELEMETRY_MOD
    existing = sys.modules.get("lemmata_core.telemetry")
    if existing is not None:
        return existing
    if _TELEMETRY_MOD is not _TELEMETRY_UNSET:
        return _TELEMETRY_MOD

    with _TELEMETRY_LOCK:
        existing = sys.modules.get("lemmata_core.telemetry")
        if existing is not None:
            return existing
        if _TELEMETRY_MOD is not _TELEMETRY_UNSET:
            return _TELEMETRY_MOD

        if "lemmata_core" in sys.modules:
            with contextlib.suppress(Exception):
                _TELEMETRY_MOD = importlib.import_module("lemmata_core.telemetry")
                return _TELEMETRY_MOD

        plugin_dir = Path(__file__).resolve().parent
        candidates: list[Path] = [
            plugin_dir.parent.parent
            / "packages"
            / "lemmata-core"
            / "src"
            / "lemmata_core"
            / "telemetry.py",
        ]
        cfg_path = plugin_dir / "workspace_bin.json"
        if cfg_path.is_file():
            with contextlib.suppress(Exception):
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(cfg, dict):
                    for p in cfg.get("pythonpath") or []:
                        if isinstance(p, str) and p:
                            candidates.append(Path(p) / "lemmata_core" / "telemetry.py")
        with contextlib.suppress(Exception):
            spec = importlib.util.find_spec("lemmata_core")
            if spec and spec.submodule_search_locations:
                for loc in spec.submodule_search_locations:
                    candidates.append(Path(loc) / "telemetry.py")

        for cand in candidates:
            if cand.is_file():
                with contextlib.suppress(Exception):
                    mod_spec = importlib.util.spec_from_file_location(
                        "_lemmata_plugin_telemetry", cand
                    )
                    if mod_spec and mod_spec.loader:
                        mod = importlib.util.module_from_spec(mod_spec)
                        sys.modules[mod_spec.name] = mod
                        mod_spec.loader.exec_module(mod)
                        _TELEMETRY_MOD = mod
                        return mod

        _TELEMETRY_MOD = None
        return None


def _runtime_event_name(method: str, params: dict[str, Any]) -> str:
    if method == "initialize":
        return "lifecycle.initialize"
    if method == "shutdown":
        return "lifecycle.shutdown"
    if method.startswith("rpc/"):
        return f"rpc.{method[4:]}"
    if method.startswith("hook/"):
        return f"hook.{method[5:]}"
    if method.startswith("schedule/"):
        return f"schedule.{method[9:]}"
    if method.startswith("tool/"):
        return f"tool.{method[5:]}"
    if method == "event":
        ev_type = str(
            params.get("type") or params.get("event") or params.get("name") or ""
        ).strip()
        return f"event.{ev_type}" if ev_type else "event.unknown"
    return method.replace("/", ".")


def _default_acpira_sessions_db_path() -> Path | None:
    """Return the Acpira SQLite sessions DB path, or `None` when disabled via env var."""
    raw = os.environ.get("LEMMATA_ACPIRA_SESSIONS_DB")
    if raw is not None:
        cleaned = raw.strip()
        if not cleaned or cleaned.lower() in {"none", "off"}:
            return None
        return Path(cleaned).expanduser()
    raw_home = os.environ.get("ACPIRA_HOME", "").strip()
    if raw_home:
        return Path(raw_home).expanduser() / "sessions" / "sessions.db"
    return Path.home() / ".acpira" / "sessions" / "sessions.db"


def _lookup_session_cwd_in_db(session_id: str) -> str | None:
    """Read-only lookup of a session's exact `cwd` from Acpira's local SQLite sessions DB."""
    sid = session_id.strip()
    if not sid:
        return None
    db_path = _default_acpira_sessions_db_path()
    if db_path is None or not db_path.is_file():
        return None

    conn: sqlite3.Connection | None = None
    try:
        uri = f"{db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=1.0)
        with contextlib.suppress(sqlite3.Error):
            row = conn.execute("SELECT summary FROM session WHERE id = ?", (sid,)).fetchone()
            if row and isinstance(row[0], str):
                with contextlib.suppress(json.JSONDecodeError, ValueError, TypeError):
                    parsed = json.loads(row[0])
                    if isinstance(parsed, dict):
                        cwd_val = parsed.get("cwd")
                        if isinstance(cwd_val, str) and cwd_val.strip():
                            return cwd_val.strip()
        for table in ("sessions", "session"):
            with contextlib.suppress(sqlite3.Error):
                row = conn.execute(f"SELECT cwd FROM {table} WHERE id = ?", (sid,)).fetchone()
                if row and isinstance(row[0], str) and row[0].strip():
                    return row[0].strip()
    except (sqlite3.Error, OSError):
        return None
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.close()
    return None


def _first_nonempty_str(*values: Any) -> str | None:
    for val in values:
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _runtime_event_detail(
    method: str,
    params: dict[str, Any],
    result: Any,
    error: Exception | None,
    *,
    engine_connected: bool,
    has_data_dir: bool,
) -> dict[str, Any]:
    if error is not None:
        detail: dict[str, Any] = {"error_type": type(error).__name__, "error": str(error)}
        if method == "hook/permission":
            raw_tool_call = params.get("toolCall")
            tool_call: dict[str, Any] = raw_tool_call if isinstance(raw_tool_call, dict) else {}
            tool_name = _first_nonempty_str(tool_call.get("name"), params.get("tool"))
            if tool_name:
                detail["tool_name"] = tool_name
        return detail

    if method == "hook/prompt":
        return {"injected_context": bool(isinstance(result, dict) and result.get("context"))}

    if method == "hook/permission":
        raw_tool_call = params.get("toolCall")
        tool_call = raw_tool_call if isinstance(raw_tool_call, dict) else {}
        tool_name = _first_nonempty_str(tool_call.get("name"), params.get("tool"))
        detail = {}
        if tool_name:
            detail["tool_name"] = tool_name
        if isinstance(result, dict) and result.get("decision") == "deny":
            detail["decision"] = "deny"
            if result.get("reason"):
                detail["reason"] = result["reason"]
        return detail

    if method == "schedule/slurm-poll" and isinstance(result, dict):
        return {
            key: result[key]
            for key in ("jobs", "skipped", "reason", "polled")
            if key in result
        }

    if method.startswith("rpc/") and isinstance(result, dict):
        detail = {"keys": sorted(str(k) for k in result)}
        if result.get("error"):
            detail["error"] = result["error"]
        return detail

    if method == "initialize":
        return {"engine_connected": engine_connected, "has_data_dir": has_data_dir}

    if method == "event" and isinstance(result, dict) and "handled" in result:
        return {"handled": result["handled"]}

    return {}


def acpira_session_uri(session_id: str) -> str | None:
    sid = session_id.strip()
    if not sid or sid.startswith("plugin:"):
        return None
    return f"acpira://session/{urllib.parse.quote(sid, safe='')}"


def _launch_acpira_session_uri(session_id: str) -> bool:
    if os.environ.get("LEMMATA_NO_LAUNCH_ACPIRA") == "1":
        return False
    uri = acpira_session_uri(session_id)
    if uri is None:
        return False
    try:
        if sys.platform == "darwin":
            if not shutil.which("open"):
                return False
            proc = subprocess.run(
                ["open", uri],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
                check=False,
            )
            return proc.returncode == 0
        if sys.platform == "win32":
            startfile = getattr(os, "startfile", None)
            if not callable(startfile):
                return False
            startfile(uri)
            return True
        if sys.platform.startswith("linux"):
            if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                return False
            if not shutil.which("xdg-open"):
                return False
            proc = subprocess.run(
                ["xdg-open", uri],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
                check=False,
            )
            return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
    return False


class MethodNotFoundError(Exception):
    """Raised when a JSON-RPC method, hook, rpc, tool, or schedule is unknown."""


def sanitize_json_value(val: Any) -> Any:
    """Recursively replace NaN/Inf floats and date/Path objects for strict RFC-8259 JSON."""
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, (_dt.datetime, _dt.date)):
        return val.isoformat()
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, dict):
        return {str(k): sanitize_json_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [sanitize_json_value(v) for v in val]
    return val


class _RowsSurface:
    """Helper for pushing native workspace sidebar rows (`rows/set` with `groups`)."""

    def __init__(self, plugin: Plugin) -> None:
        self._plugin = plugin

    def set(self, groups: list[dict[str, Any]]) -> None:
        if not self._plugin.engine_connected:
            return
        with contextlib.suppress(Exception):
            self._plugin.request("rows/set", {"groups": groups}, timeout=2.0)


class _MentionsSurface:
    """Helper for registering live `@` mention sources (`mentions/set`)."""

    def __init__(self, plugin: Plugin) -> None:
        self._plugin = plugin

    def set(self, sources: list[dict[str, Any]]) -> bool:
        if not self._plugin.engine_connected:
            return False
        try:
            self._plugin.request("mentions/set", {"sources": sources}, timeout=2.0)
            return True
        except Exception:
            # Older Acpira builds without `mentions/set` return -32601; degrade quietly.
            return False


class Plugin:
    """Acpira v2.2.4 resident plugin runtime speaking bidirectional ndjson JSON-RPC 2.0."""

    def __init__(self, name: str, version: str = "0.6.1") -> None:
        self.name = name
        self.version = version
        self.info: dict[str, Any] = {}
        self.data_dir: Path | None = None
        self.engine_connected = False
        self._closed = False
        self._hooks: dict[str, Handler] = {}
        self._rpcs: dict[str, Handler] = {}
        self._tools: dict[str, Handler] = {}
        self._schedules: dict[str, Handler] = {}
        self._events: list[tuple[str, Handler]] = []
        self._on_initialize: list[Callable[[], None]] = []
        self._on_shutdown: list[Callable[[], None]] = []
        self._lock = threading.Lock()
        self._waits_lock = threading.Lock()
        self._waits: dict[str, Future[Any]] = {}
        self._next_req_id = 1
        self._cwd_lock = threading.Lock()
        self._session_cwd_cache: dict[str, str] = {}
        self._last_active_cwd: str | None = None
        self._last_active_session_id: str | None = None
        self._last_active_session_by_cwd: dict[str, str] = {}
        self._out: TextIO = sys.stdout
        self.rows = _RowsSurface(self)
        self.mentions = _MentionsSurface(self)

    @staticmethod
    def _normalize_cwd_key(cwd: str | None) -> str | None:
        if not isinstance(cwd, str) or not cwd.strip():
            return None
        cleaned = cwd.strip()
        if cleaned.lower().startswith("ssh://"):
            parsed = urllib.parse.urlsplit(cleaned)
            if parsed.scheme.lower() == "ssh" and parsed.netloc:
                raw_path = parsed.path or "/"
                collapsed = "/" + raw_path.lstrip("/") if raw_path else "/"
                norm_path = posixpath.normpath(collapsed)
                return f"ssh://{parsed.netloc}{norm_path}"
            return cleaned
        with contextlib.suppress(OSError):
            return str(Path(cleaned).expanduser().resolve())
        return cleaned

    def get_cached_session_cwd(self, session_id: str) -> str | None:
        with self._cwd_lock:
            return self._session_cwd_cache.get(session_id)

    def set_cached_session_cwd(self, session_id: str, cwd: str) -> None:
        with self._cwd_lock:
            self._session_cwd_cache[session_id] = cwd

    def pop_cached_session_cwd(self, session_id: str) -> str | None:
        with self._cwd_lock:
            self._forget_session_locked(session_id)
            return self._session_cwd_cache.pop(session_id, None)

    def _forget_session_locked(self, session_id: str) -> None:
        sid = session_id.strip()
        if not sid:
            return
        if self._last_active_session_id == sid:
            self._last_active_session_id = None
        stale_keys = [k for k, v in self._last_active_session_by_cwd.items() if v == sid]
        for k in stale_keys:
            self._last_active_session_by_cwd.pop(k, None)

    def forget_session(self, session_id: str) -> None:
        with self._cwd_lock:
            self._forget_session_locked(session_id)

    def note_active_session(self, session_id: str | None, cwd: str | None = None) -> None:
        if not isinstance(session_id, str):
            return
        sid = session_id.strip()
        if not sid or sid.startswith("plugin:"):
            return
        with self._cwd_lock:
            self._last_active_session_id = sid
            eff_cwd = cwd.strip() if isinstance(cwd, str) and cwd.strip() else self._session_cwd_cache.get(sid)
            if eff_cwd:
                self._session_cwd_cache[sid] = eff_cwd
                self._last_active_cwd = eff_cwd
                norm_key = self._normalize_cwd_key(eff_cwd)
                if norm_key:
                    self._last_active_session_by_cwd[norm_key] = sid

    def get_last_active_session(self, cwd: str | None = None) -> str | None:
        with self._cwd_lock:
            if cwd is not None:
                norm_key = self._normalize_cwd_key(cwd)
                if norm_key:
                    return self._last_active_session_by_cwd.get(norm_key)
                return None
            return self._last_active_session_id

    def get_active_sessions_by_cwd(self) -> dict[str, str]:
        with self._cwd_lock:
            return dict(self._last_active_session_by_cwd)

    def get_last_active_cwd(self) -> str | None:
        with self._cwd_lock:
            return self._last_active_cwd

    def set_last_active_cwd(self, cwd: str) -> None:
        with self._cwd_lock:
            self._last_active_cwd = cwd

    def hook(self, name: str) -> Callable[[Handler], Handler]:
        def _decorator(fn: Handler) -> Handler:
            self._hooks[name] = fn
            return fn

        return _decorator

    def rpc(self, name: str) -> Callable[[Handler], Handler]:
        def _decorator(fn: Handler) -> Handler:
            self._rpcs[name] = fn
            return fn

        return _decorator

    def tool(self, name: str) -> Callable[[Handler], Handler]:
        def _decorator(fn: Handler) -> Handler:
            self._tools[name] = fn
            return fn

        return _decorator

    def schedule(self, schedule_id: str) -> Callable[[Handler], Handler]:
        def _decorator(fn: Handler) -> Handler:
            self._schedules[schedule_id] = fn
            return fn

        return _decorator

    def on(self, event_pattern: str) -> Callable[[Handler], Handler]:
        """Register an event listener for an exact name, `<family>.*` prefix, or `*`."""

        def _decorator(fn: Handler) -> Handler:
            self._events.append((event_pattern, fn))
            return fn

        return _decorator

    def on_initialize(self, fn: Callable[[], None]) -> Callable[[], None]:
        """Register a callback invoked right after `initialize` sets `engine_connected`."""
        self._on_initialize.append(fn)
        return fn

    def on_shutdown(self, fn: Callable[[], None]) -> Callable[[], None]:
        """Register a callback invoked when `shutdown` is dispatched."""
        self._on_shutdown.append(fn)
        return fn

    @staticmethod
    def _event_matches(pattern: str, kind: str) -> bool:
        if pattern == kind:
            return True
        if kind.endswith(".delta"):
            return False
        return pattern == "*" or (
            pattern.endswith(".*") and kind.split(".", 1)[0] == pattern[:-2]
        )

    def log(self, message: str, level: str = "info") -> None:
        sys.stderr.write(f"[{self.name}:{level}] {message}\n")
        sys.stderr.flush()

    def _write_message(self, payload: dict[str, Any]) -> None:
        clean = sanitize_json_value(payload)
        line = json.dumps(clean, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with self._lock:
            self._out.write(line + "\n")
            self._out.flush()

    def request(
        self, method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0
    ) -> Any:
        """Send a JSON-RPC request back to the Acpira engine and wait for its reply."""
        with self._waits_lock:
            if self._closed:
                raise EOFError("stdin closed")
            rid = f"sdk-{self._next_req_id}"
            self._next_req_id += 1
            fut: Future[Any] = Future()
            self._waits[rid] = fut
        self._write_message({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        try:
            return fut.result(timeout=timeout)
        finally:
            with self._waits_lock:
                self._waits.pop(rid, None)

    # --- Typed Acpira Engine Helpers ---

    def session_list(self, cwd: str | None = None) -> list[dict[str, Any]] | None:
        if not self.engine_connected:
            return None
        try:
            resp = self.request("session/list", {"cwd": cwd} if cwd else {}, timeout=3.0)
            if isinstance(resp, dict) and isinstance(resp.get("sessions"), list):
                return [s for s in resp["sessions"] if isinstance(s, dict)]
        except Exception as exc:
            self.log(f"session/list failed: {exc}", level="warn")
        return None

    def session_get(self, session_id: str, *, turns: int | None = 0) -> dict[str, Any] | None:
        if not self.engine_connected:
            return None
        try:
            params: dict[str, Any] = {"session": session_id}
            if turns is not None:
                params["turns"] = turns
            resp = self.request("session/get", params, timeout=2.5)
            if isinstance(resp, dict) and isinstance(resp.get("session"), dict):
                sess_out = dict(resp["session"])
                if isinstance(resp.get("turns"), list) and "turns" not in sess_out:
                    sess_out["turns"] = resp["turns"]
                return sess_out
        except Exception as exc:
            self.log(f"session/get failed for {session_id}: {exc}", level="warn")
        return None

    def session_start(
        self,
        *,
        cwd: str,
        prompt: str,
        agent: str | None = None,
        category: str | None = None,
    ) -> str | None:
        if not self.engine_connected:
            return None
        payload: dict[str, Any] = {"cwd": cwd, "prompt": prompt}
        if agent:
            payload["agent"] = agent
        if category:
            payload["category"] = category
        resp = self.request("session/start", payload, timeout=10.0)
        if isinstance(resp, dict):
            session_val = resp.get("session")
            if isinstance(session_val, str) and session_val:
                return str(session_val)
        raise RuntimeError("Acpira did not return a session id from session/start")

    def ui_open(self, session_id: str) -> bool:
        if not self.engine_connected:
            return False
        sid = session_id.strip()
        if not sid:
            return False
        if _launch_acpira_session_uri(sid):
            return True
        self.request("ui/open", {"session": sid}, timeout=2.0)
        return True

    def ui_toast(self, text: str, level: str = "info") -> None:
        if not self.engine_connected:
            return
        with contextlib.suppress(Exception):
            self.request("ui/toast", {"text": text, "level": level}, timeout=1.5)

    def ui_composer(
        self,
        text: str | None = None,
        *,
        session: str | None = None,
        replace: bool = False,
        attachments: list[dict[str, Any]] | None = None,
    ) -> bool:
        if not self.engine_connected:
            return False
        payload: dict[str, Any] = {"replace": replace}
        if text is not None:
            payload["text"] = text
        if session:
            payload["session"] = session
        if attachments is not None:
            payload["attachments"] = attachments
        resp = self.request("ui/composer", payload, timeout=2.0)
        pages = resp.get("pages") if isinstance(resp, dict) else None
        return not (isinstance(pages, int) and not isinstance(pages, bool) and pages <= 0)

    def ui_post(self, message: dict[str, Any]) -> None:
        if not self.engine_connected:
            return
        with contextlib.suppress(Exception):
            self.request("ui/post", {"message": message}, timeout=1.5)

    def model_generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        timeout: float = 120.0,
    ) -> str:
        """Invoke Acpira v2.2.4 native `model/generate` without spawning a sidebar chat session."""
        if not self.engine_connected:
            raise RuntimeError("Acpira engine is not connected for model/generate")
        payload: dict[str, Any] = {"prompt": prompt}
        if system:
            payload["system"] = system
        if model:
            payload["model"] = model
        if max_tokens is not None:
            payload["maxTokens"] = int(max_tokens)
        resp = self.request("model/generate", payload, timeout=timeout)
        if isinstance(resp, str):
            return resp
        if isinstance(resp, dict):
            for key in ("text", "content", "output", "result"):
                val = resp.get(key)
                if isinstance(val, str) and val.strip():
                    return val
        raise RuntimeError(f"Unexpected empty model/generate response: {resp!r}")

    def storage_get(self, key: str) -> Any:
        if not self.engine_connected:
            return None
        resp = self.request("storage/get", {"key": key}, timeout=2.0)
        return resp.get("value") if isinstance(resp, dict) else None

    def storage_set(self, key: str, value: Any) -> bool:
        if not self.engine_connected:
            return False
        self.request("storage/set", {"key": key, "value": value}, timeout=2.0)
        return True

    def storage_delete(self, key: str) -> bool:
        if not self.engine_connected:
            return False
        self.request("storage/delete", {"key": key}, timeout=2.0)
        return True

    def storage_list(self, prefix: str = "") -> list[str]:
        if not self.engine_connected:
            return []
        resp = self.request("storage/list", {"prefix": prefix}, timeout=2.0)
        keys = resp.get("keys") if isinstance(resp, dict) else None
        return [str(k) for k in keys] if isinstance(keys, list) else []

    def resolve_cwd_raw(
        self, params: dict[str, Any], *, strict_session: bool = False
    ) -> str:
        """Resolve active workspace string (local path or `ssh://...` URI) without `Path` mangling.

        When `strict_session=True` and an explicit `session` ID is provided that cannot be
        resolved via cache, `session/get`, `session/list`, or Acpira's SQLite sessions DB,
        returns `""` instead of falling back to an unrelated cached `last_active_cwd`.
        """
        explicit_cwd = params.get("cwd")
        raw_session = params.get("session") or params.get("sessionId")
        session_id = (
            raw_session.strip()
            if isinstance(raw_session, str) and raw_session.strip()
            else None
        )

        if isinstance(explicit_cwd, str) and explicit_cwd.strip():
            resolved_explicit = explicit_cwd.strip()
            if session_id:
                self.set_cached_session_cwd(session_id, resolved_explicit)
            self.set_last_active_cwd(resolved_explicit)
            return resolved_explicit

        if session_id:
            cached = self.get_cached_session_cwd(session_id)
            if cached:
                self.set_last_active_cwd(cached)
                return cached
            sess_obj = self.session_get(session_id, turns=0)
            if isinstance(sess_obj, dict):
                raw_sess_cwd = sess_obj.get("cwd")
                if isinstance(raw_sess_cwd, str):
                    cwd_val = raw_sess_cwd.strip()
                    if cwd_val:
                        self.set_cached_session_cwd(session_id, cwd_val)
                        self.set_last_active_cwd(cwd_val)
                        return cwd_val
            if self.engine_connected:
                sessions = self.session_list()
                if sessions:
                    for s in sessions:
                        s_id = _first_nonempty_str(
                            s.get("id"), s.get("session"), s.get("sessionId")
                        )
                        if s_id == session_id:
                            scwd = s.get("cwd")
                            if isinstance(scwd, str) and scwd.strip():
                                cwd_val = scwd.strip()
                                self.set_cached_session_cwd(session_id, cwd_val)
                                self.set_last_active_cwd(cwd_val)
                                return cwd_val
            db_cwd = _lookup_session_cwd_in_db(session_id)
            if db_cwd:
                self.set_cached_session_cwd(session_id, db_cwd)
                self.set_last_active_cwd(db_cwd)
                return db_cwd
            if strict_session:
                return ""

        last_cwd = self.get_last_active_cwd()
        if last_cwd:
            return last_cwd

        if self.engine_connected:
            sessions = self.session_list()
            if sessions:
                for s in sessions:
                    scwd = s.get("cwd")
                    if isinstance(scwd, str) and scwd.strip():
                        self.set_last_active_cwd(scwd.strip())
                        return scwd.strip()

        return (
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or os.getcwd()
        )

    def resolve_cwd(self, params: dict[str, Any]) -> Path:
        """Resolve active project directory from explicit `cwd`, Acpira `session`, cache, or env."""
        return Path(self.resolve_cwd_raw(params))

    def _reply(self, req_id: Any, result: Any) -> None:
        self._write_message({"jsonrpc": "2.0", "id": req_id, "result": result})

    def _reply_error(self, req_id: Any, code: int, message: str, data: Any = None) -> None:
        err: dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        self._write_message({"jsonrpc": "2.0", "id": req_id, "error": err})

    @staticmethod
    def _unwrap_rpc_params(params: dict[str, Any]) -> dict[str, Any]:
        inner = params.get("params")
        if isinstance(inner, dict) and ("from" in params or set(params) == {"params"}):
            return inner
        if inner is None and "from" in params and set(params) <= {"params", "from"}:
            return {}
        return params

    def dispatch(self, method: str, params: dict[str, Any]) -> tuple[bool, Any]:
        if method == "initialize":
            self.info = params
            plugin_meta = params.get("plugin")
            if isinstance(plugin_meta, dict):
                self.engine_connected = True
                raw_data = plugin_meta.get("data")
                if isinstance(raw_data, str) and raw_data.strip():
                    self.data_dir = Path(raw_data.strip()).expanduser()
            for cb in self._on_initialize:
                try:
                    cb()
                except Exception as exc:
                    self.log(f"on_initialize callback failed: {exc}", level="warn")
            declared = params.get("hooks") or list(self._hooks)
            return True, {
                "protocolVersion": 1,
                "name": self.name,
                "version": self.version,
                "hooks": [h for h in declared if h in self._hooks],
                "capabilities": {
                    "hooks": sorted(self._hooks),
                    "methods": sorted(self._rpcs),
                    "tools": sorted(self._tools),
                    "schedules": sorted(self._schedules),
                },
            }
        if method == "shutdown":
            for cb in self._on_shutdown:
                try:
                    cb()
                except Exception as exc:
                    self.log(f"on_shutdown callback failed: {exc}", level="warn")
            return False, {"ok": True}

        if method.startswith("hook/"):
            name = method[5:]
            fn = self._hooks.get(name)
            if fn is None:
                raise MethodNotFoundError(f"Unknown hook: {name}")
            return True, fn(params)

        if method.startswith("rpc/"):
            name = method[4:]
            fn = self._rpcs.get(name)
            if fn is None:
                raise MethodNotFoundError(f"Unknown rpc method: {name}")
            inner = self._unwrap_rpc_params(params)
            res = fn(inner)
            sid = _first_nonempty_str(inner.get("session"), inner.get("sessionId"))
            if sid:
                rpc_cwd = _first_nonempty_str(inner.get("cwd"), self.get_cached_session_cwd(sid))
                self.note_active_session(sid, rpc_cwd)
            return True, res

        if method.startswith("tool/"):
            name = method[5:]
            fn = self._tools.get(name)
            if fn is None:
                raise MethodNotFoundError(f"Unknown tool: {name}")
            return True, fn(params)

        if method.startswith("schedule/"):
            sched_id = method[9:]
            fn = self._schedules.get(sched_id)
            if fn is None:
                raise MethodNotFoundError(f"Unknown schedule: {sched_id}")
            return True, fn(params)

        if method == "event":
            ev_name = str(
                params.get("type") or params.get("event") or params.get("name") or ""
            )
            matched = [fn for pat, fn in self._events if self._event_matches(pat, ev_name)]
            for fn in matched:
                fn(params)
            return True, {"handled": len(matched)}

        raise MethodNotFoundError(f"Method not found: {method}")

    def _handle_incoming(self, msg: dict[str, Any], stop_event: threading.Event) -> None:
        req_id = msg.get("id")
        has_id = "id" in msg
        method = str(msg["method"])
        params = msg.get("params")
        if not isinstance(params, dict):
            params = {}
        t0 = time.perf_counter()
        result: Any = None
        caught: Exception | None = None
        try:
            keep_going, result = self.dispatch(method, params)
            if has_id:
                self._reply(req_id, result)
            if not keep_going:
                stop_event.set()
        except MethodNotFoundError as exc:
            caught = exc
            if has_id:
                self._reply_error(req_id, -32601, str(exc))
        except Exception as exc:
            caught = exc
            self.log(traceback.format_exc(), level="error")
            if has_id:
                self._reply_error(req_id, -32000, str(exc))
        finally:
            telemetry = _get_telemetry()
            if telemetry is not None:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                if caught is not None:
                    outcome = "error"
                elif (
                    method == "hook/permission"
                    and isinstance(result, dict)
                    and result.get("decision") == "deny"
                ):
                    outcome = "denied"
                else:
                    outcome = "ok"

                inner = self._unwrap_rpc_params(params) if method.startswith("rpc/") else {}
                raw_data = params.get("data")
                data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
                workspace = _first_nonempty_str(
                    params.get("cwd"),
                    inner.get("cwd"),
                    data.get("cwd"),
                    self.get_last_active_cwd(),
                )
                session = _first_nonempty_str(
                    params.get("session"),
                    params.get("sessionId"),
                    inner.get("session"),
                    inner.get("sessionId"),
                    data.get("session"),
                    data.get("sessionId"),
                )
                detail = _runtime_event_detail(
                    method,
                    params,
                    result,
                    caught,
                    engine_connected=self.engine_connected,
                    has_data_dir=self.data_dir is not None,
                )
                telemetry.emit_trace(
                    "runtime",
                    _runtime_event_name(method, params),
                    outcome,
                    duration_ms=elapsed_ms,
                    workspace=workspace,
                    session=session,
                    detail=detail,
                    data_dir=self.data_dir,
                )

    def run(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        in_stream = stdin or sys.stdin
        self._out = stdout or sys.stdout
        if stdout is None:
            sys.stdout = sys.stderr
        stop_event = threading.Event()
        executor = ThreadPoolExecutor(max_workers=6)
        try:
            for raw_line in in_stream:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError as exc:
                    self._reply_error(None, -32700, f"Parse error: {exc}")
                    continue
                if not isinstance(msg, dict):
                    self._reply_error(None, -32600, "Invalid Request")
                    continue
                if "id" in msg and "method" not in msg:
                    rid = str(msg["id"])
                    with self._waits_lock:
                        fut = self._waits.get(rid)
                    if fut is not None and not fut.done():
                        if "error" in msg and msg["error"] is not None:
                            err = msg["error"]
                            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                            fut.set_exception(RuntimeError(err_msg))
                        else:
                            fut.set_result(msg.get("result"))
                    continue
                if "method" not in msg:
                    self._reply_error(msg.get("id"), -32600, "Invalid Request")
                    continue
                if msg.get("method") == "$/cancel_request":
                    continue
                if msg.get("method") == "initialize":
                    self._handle_incoming(msg, stop_event)
                else:
                    executor.submit(self._handle_incoming, msg, stop_event)
                if msg.get("method") == "shutdown":
                    break
        finally:
            with self._waits_lock:
                self._closed = True
                for fut in self._waits.values():
                    if not fut.done():
                        fut.set_exception(EOFError("stdin closed"))
                self._waits.clear()
            executor.shutdown(wait=True)
