"""Self-contained stdlib-only Acpira v2.2.2 ndjson JSON-RPC 2.0 plugin runtime SDK."""

from __future__ import annotations

import contextlib
import datetime as _dt
import json
import math
import os
import sys
import threading
import traceback
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, TextIO

Handler = Callable[[dict[str, Any]], Any]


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


class Plugin:
    """Acpira v2.2.2 resident plugin runtime speaking bidirectional ndjson JSON-RPC 2.0."""

    def __init__(self, name: str, version: str = "0.4.0") -> None:
        self.name = name
        self.version = version
        self.info: dict[str, Any] = {}
        self.engine_connected = False
        self._closed = False
        self._hooks: dict[str, Handler] = {}
        self._rpcs: dict[str, Handler] = {}
        self._tools: dict[str, Handler] = {}
        self._schedules: dict[str, Handler] = {}
        self._events: list[tuple[str, Handler]] = []
        self._lock = threading.Lock()
        self._waits_lock = threading.Lock()
        self._waits: dict[str, Future[Any]] = {}
        self._next_req_id = 1
        self._session_cwd_cache: dict[str, str] = {}
        self._last_active_cwd: str | None = None
        self._out: TextIO = sys.stdout
        self.rows = _RowsSurface(self)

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
        resp = self.request("session/start", payload, timeout=8.0)
        if isinstance(resp, dict) and isinstance(resp.get("session"), str) and resp["session"]:
            return resp["session"]
        raise RuntimeError("Acpira did not return a session id from session/start")

    def ui_open(self, session_id: str) -> bool:
        if not self.engine_connected:
            return False
        self.request("ui/open", {"session": session_id}, timeout=2.0)
        return True

    def ui_toast(self, text: str, level: str = "info") -> None:
        if not self.engine_connected:
            return
        with contextlib.suppress(Exception):
            self.request("ui/toast", {"text": text, "level": level}, timeout=1.5)

    def ui_composer(
        self, text: str, *, session: str | None = None, replace: bool = False
    ) -> bool:
        if not self.engine_connected:
            return False
        payload: dict[str, Any] = {"text": text, "replace": replace}
        if session:
            payload["session"] = session
        self.request("ui/composer", payload, timeout=2.0)
        return True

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

    def resolve_cwd(self, params: dict[str, Any]) -> Path:
        """Resolve active project directory from explicit `cwd`, Acpira `session`, cache, or env."""
        explicit_cwd = params.get("cwd")
        if isinstance(explicit_cwd, str) and explicit_cwd.strip():
            self._last_active_cwd = explicit_cwd.strip()
            return Path(explicit_cwd.strip())

        session_id = params.get("session")
        if isinstance(session_id, str) and session_id.strip():
            cached = self._session_cwd_cache.get(session_id)
            if cached:
                self._last_active_cwd = cached
                return Path(cached)
            sess_obj = self.session_get(session_id, turns=0)
            if isinstance(sess_obj, dict) and isinstance(sess_obj.get("cwd"), str):
                cwd_val = sess_obj["cwd"].strip()
                if cwd_val:
                    self._session_cwd_cache[session_id] = cwd_val
                    self._last_active_cwd = cwd_val
                    return Path(cwd_val)

        if self._last_active_cwd:
            return Path(self._last_active_cwd)

        if self.engine_connected:
            sessions = self.session_list()
            if sessions:
                for s in sessions:
                    scwd = s.get("cwd")
                    if isinstance(scwd, str) and scwd.strip():
                        self._last_active_cwd = scwd.strip()
                        return Path(scwd.strip())

        fallback = (
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or os.getcwd()
        )
        return Path(fallback)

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
            if isinstance(params.get("plugin"), dict):
                self.engine_connected = True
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
            return True, fn(self._unwrap_rpc_params(params))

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
        try:
            keep_going, result = self.dispatch(method, params)
            if has_id:
                self._reply(req_id, result)
            if not keep_going:
                stop_event.set()
        except MethodNotFoundError as exc:
            if has_id:
                self._reply_error(req_id, -32601, str(exc))
        except Exception as exc:
            self.log(traceback.format_exc(), level="error")
            if has_id:
                self._reply_error(req_id, -32000, str(exc))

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
