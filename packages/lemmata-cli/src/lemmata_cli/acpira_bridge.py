"""Loopback HTTP bridge connecting local visual workbenches to a live Acpira plugin runtime."""

from __future__ import annotations

import contextlib
import hmac
import inspect
import json
import os
import secrets
import socketserver
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from lemmata_cli.vscode_workspace import normalize_workspace_key, parse_remote_ssh_workspace

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
MAX_BRIDGE_BODY_BYTES = 6 * 1024 * 1024
MAX_QUOTE_DRAFTS = 16
MAX_QUOTE_DRAFTS_BYTES = 4 * 1024 * 1024
_VALID_DRAFT_KINDS = frozenset({"text", "image", "file", "selection", "quote"})

QuoteHandler = Callable[..., dict[str, Any] | None]
VerifyHandler = Callable[..., dict[str, Any] | None]
FocusHandler = Callable[[str], dict[str, Any] | None]


def validate_quote_drafts(drafts: Any, *, cwd: str | None = None) -> list[dict[str, Any]]:
    """Validate prebuilt Acpira composer drafts at the bridge/runtime boundary."""
    if not isinstance(drafts, list):
        raise ValueError("'drafts' must be a list of draft objects")
    if len(drafts) > MAX_QUOTE_DRAFTS:
        raise ValueError(f"'drafts' exceeds maximum of {MAX_QUOTE_DRAFTS} items")

    is_remote_ssh = bool(
        isinstance(cwd, str)
        and (
            cwd.strip().lower().startswith("ssh://")
            or parse_remote_ssh_workspace(cwd) is not None
        )
    )

    validated: list[dict[str, Any]] = []
    for idx, entry in enumerate(drafts):
        if not isinstance(entry, dict):
            raise ValueError(f"drafts[{idx}] must be an object")
        kind = entry.get("kind")
        if not isinstance(kind, str) or kind not in _VALID_DRAFT_KINDS:
            raise ValueError(f"drafts[{idx}] has unsupported kind {kind!r}")
        if kind == "text":
            name = entry.get("name")
            body = entry.get("text")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"drafts[{idx}] ('text') requires non-empty 'name'")
            if not isinstance(body, str) or not body.strip():
                raise ValueError(f"drafts[{idx}] ('text') requires non-empty 'text'")
            ctx = entry.get("context")
            if ctx is not None:
                if not isinstance(ctx, dict):
                    raise ValueError(f"drafts[{idx}].context must be an object")
                for ck in ("sourceId", "sourceName", "uri", "comment"):
                    cv = ctx.get(ck)
                    if cv is not None and not isinstance(cv, str):
                        raise ValueError(f"drafts[{idx}].context.{ck} must be a string")
        elif kind == "image":
            mime = entry.get("mimeType")
            b64_data = entry.get("data")
            if not isinstance(mime, str) or not mime.strip().startswith("image/"):
                raise ValueError(f"drafts[{idx}] ('image') requires valid 'mimeType'")
            if not isinstance(b64_data, str) or not b64_data.strip():
                raise ValueError(f"drafts[{idx}] ('image') requires non-empty base64 'data'")
            img_name = entry.get("name")
            if img_name is not None and not isinstance(img_name, str):
                raise ValueError(f"drafts[{idx}] ('image') 'name' must be a string")
        elif kind == "file":
            if is_remote_ssh:
                raise ValueError(
                    f"drafts[{idx}] ('file') is not permitted for remote ssh:// workspaces"
                )
            uri = entry.get("uri")
            name = entry.get("name")
            if not isinstance(uri, str) or not uri.strip():
                raise ValueError(f"drafts[{idx}] ('file') requires non-empty 'uri'")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"drafts[{idx}] ('file') requires non-empty 'name'")
        elif kind == "selection":
            uri = entry.get("uri")
            body = entry.get("text")
            if not isinstance(uri, str) or not uri.strip():
                raise ValueError(f"drafts[{idx}] ('selection') requires non-empty 'uri'")
            if not isinstance(body, str) or not body.strip():
                raise ValueError(f"drafts[{idx}] ('selection') requires non-empty 'text'")
        elif kind == "quote":
            body = entry.get("text")
            if not isinstance(body, str) or not body.strip():
                raise ValueError(f"drafts[{idx}] ('quote') requires non-empty 'text'")
        validated.append(dict(entry))

    try:
        serialized = json.dumps(validated, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid JSON value in 'drafts': {exc}") from exc
    if len(serialized) > MAX_QUOTE_DRAFTS_BYTES:
        raise ValueError(
            f"'drafts' serialized payload exceeds {MAX_QUOTE_DRAFTS_BYTES} bytes limit"
        )
    return validated


def _call_with_supported_kwargs(
    fn: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    session_value: str | None = None,
) -> Any:
    """Invoke `fn(*args, ...)` forwarding only keyword arguments accepted by `fn`'s signature."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(*args)
    params = sig.parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    filtered: dict[str, Any] = {}
    for key, val in kwargs.items():
        if accepts_var_kw or (
            key in params
            and params[key].kind
            in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        ):
            filtered[key] = val
    if session_value is not None:
        if "session_id" in params and params["session_id"].kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            filtered["session_id"] = session_value
        elif (
            "session" in params
            and params["session"].kind
            in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        ) or accepts_var_kw:
            filtered["session"] = session_value
    return fn(*args, **filtered)


def bridge_state_path() -> Path:
    """Resolve the canonical Acpira bridge state path shared by Acpira and local workbenches.

    Precedence:
    1. `$ACPIRA_HOME/plugins/.data/lemmata/bridge.json` when `ACPIRA_HOME` is set.
    2. `~/.acpira/plugins/.data/lemmata/bridge.json`.
    """
    raw_home = os.environ.get("ACPIRA_HOME", "").strip()
    if raw_home:
        return Path(raw_home).expanduser() / "plugins" / ".data" / "lemmata" / "bridge.json"
    return Path.home() / ".acpira" / "plugins" / ".data" / "lemmata" / "bridge.json"


def is_loopback_host_header(host_header: str | None) -> bool:
    """Return True if an HTTP `Host` header resolves to a loopback host (blocks DNS rebinding)."""
    if not host_header:
        return True
    raw = host_header.strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        hostname = raw[1:end] if end != -1 else raw
    else:
        hostname = raw.split(":", 1)[0]
    return hostname in LOOPBACK_HOSTS


def _atomic_write_json_0600(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.chmod(tmp_name, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


class AcpiraLocalBridge:
    """Authenticated loopback HTTP bridge receiving `/quote`, `/verify`, and `/focus` actions for Acpira."""

    def __init__(
        self,
        *,
        on_quote: QuoteHandler,
        on_verify: VerifyHandler,
        on_focus: FocusHandler | None = None,
        state_path: Path | None = None,
    ) -> None:
        self._on_quote = on_quote
        self._on_verify = on_verify
        self._on_focus = on_focus
        self.state_path = state_path or bridge_state_path()
        self.port: int | None = None
        self.token: str | None = None
        self._server: ReusableThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> tuple[int, str]:
        if self._server is not None and self.port is not None and self.token is not None:
            return self.port, self.token

        token = secrets.token_urlsafe(32)
        on_quote = self._on_quote
        on_verify = self._on_verify
        on_focus = self._on_focus

        class _BridgeHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: N802
                if not is_loopback_host_header(self.headers.get("Host")):
                    self._send_json(
                        {"error": "Forbidden Host header"}, status=HTTPStatus.FORBIDDEN
                    )
                    return

                auth = (self.headers.get("Authorization") or "").strip()
                prefix = "Bearer "
                provided = auth[len(prefix) :] if auth.startswith(prefix) else ""
                if not provided or not hmac.compare_digest(provided, token):
                    self._send_json({"error": "Unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
                    return

                ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if ctype != "application/json":
                    self._send_json(
                        {"error": "Content-Type must be application/json"},
                        status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                    )
                    return

                try:
                    length = int(self.headers.get("Content-Length", "0") or "0")
                except ValueError:
                    self._send_json(
                        {"error": "Invalid Content-Length"}, status=HTTPStatus.BAD_REQUEST
                    )
                    return
                if length < 0 or length > MAX_BRIDGE_BODY_BYTES:
                    self._send_json(
                        {"error": f"Payload exceeds {MAX_BRIDGE_BODY_BYTES} bytes limit"},
                        status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    )
                    return

                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    self._send_json(
                        {"error": f"Invalid JSON body: {exc}"}, status=HTTPStatus.BAD_REQUEST
                    )
                    return
                if not isinstance(data, dict):
                    self._send_json(
                        {"error": "JSON body must be an object"}, status=HTTPStatus.BAD_REQUEST
                    )
                    return

                path = urllib.parse.urlparse(self.path).path
                if path == "/quote":
                    text = data.get("text")
                    if not isinstance(text, str) or not text.strip():
                        self._send_json(
                            {"error": "Missing non-empty 'text'"}, status=HTTPStatus.BAD_REQUEST
                        )
                        return
                    cwd_raw = data.get("cwd")
                    cwd = str(cwd_raw).strip() if isinstance(cwd_raw, str) and cwd_raw.strip() else None
                    raw_cids = data.get("claim_ids")
                    claim_ids = (
                        [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
                        if isinstance(raw_cids, list)
                        else None
                    )
                    raw_quote = data.get("quote")
                    quote_meta = raw_quote if isinstance(raw_quote, dict) else None
                    raw_drafts = data.get("drafts")
                    validated_drafts: list[dict[str, Any]] | None = None
                    if raw_drafts is not None:
                        try:
                            validated_drafts = validate_quote_drafts(raw_drafts, cwd=cwd)
                        except ValueError as exc:
                            self._send_json(
                                {"error": str(exc)}, status=HTTPStatus.BAD_REQUEST
                            )
                            return
                    raw_sess = (
                        data.get("session")
                        if data.get("session") is not None
                        else data.get("session_id")
                    )
                    explicit_session = (
                        str(raw_sess).strip()
                        if isinstance(raw_sess, str) and raw_sess.strip()
                        else None
                    )
                    opt_quote_kwargs: dict[str, Any] = {}
                    if quote_meta is not None:
                        opt_quote_kwargs["quote"] = quote_meta
                    if validated_drafts is not None:
                        opt_quote_kwargs["drafts"] = validated_drafts
                    if "require_session" in data:
                        opt_quote_kwargs["require_session"] = bool(data.get("require_session"))
                    try:
                        extra = _call_with_supported_kwargs(
                            on_quote,
                            (text, cwd, claim_ids),
                            opt_quote_kwargs,
                            session_value=explicit_session,
                        )
                    except Exception as exc:
                        self._send_json(
                            {"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR
                        )
                        return
                    resp: dict[str, Any] = {"ok": True}
                    if isinstance(extra, dict):
                        resp.update(extra)
                    self._send_json(resp, status=HTTPStatus.OK)
                    return

                if path in {"/crosscheck", "/verify"}:
                    prompt = data.get("prompt")
                    cwd_raw = data.get("cwd")
                    if not isinstance(prompt, str) or not prompt.strip():
                        self._send_json(
                            {"error": "Missing non-empty 'prompt'"}, status=HTTPStatus.BAD_REQUEST
                        )
                        return
                    if not isinstance(cwd_raw, str) or not cwd_raw.strip():
                        self._send_json(
                            {"error": "Missing non-empty 'cwd'"}, status=HTTPStatus.BAD_REQUEST
                        )
                        return
                    cid_raw = data.get("claim_id")
                    claim_id = (
                        str(cid_raw).strip() if isinstance(cid_raw, str) and cid_raw.strip() else None
                    )
                    raw_cids = data.get("claim_ids")
                    claim_ids = (
                        [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
                        if isinstance(raw_cids, list)
                        else None
                    )
                    if claim_id and claim_ids is None:
                        claim_ids = [claim_id]
                    elif claim_ids and not claim_id:
                        claim_id = claim_ids[0]
                    raw_title = data.get("claim_title")
                    claim_title = (
                        str(raw_title).strip()
                        if isinstance(raw_title, str) and raw_title.strip()
                        else None
                    )
                    opt_verify_kwargs: dict[str, Any] = {}
                    if claim_ids:
                        opt_verify_kwargs["claim_ids"] = claim_ids
                    if claim_title is not None:
                        opt_verify_kwargs["claim_title"] = claim_title
                    try:
                        extra = _call_with_supported_kwargs(
                            on_verify,
                            (prompt, cwd_raw.strip(), claim_id),
                            opt_verify_kwargs,
                        )
                    except Exception as exc:
                        self._send_json(
                            {"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR
                        )
                        return
                    resp = {"ok": True}
                    if isinstance(extra, dict):
                        resp.update(extra)
                    self._send_json(resp, status=HTTPStatus.OK)
                    return

                if path == "/focus":
                    sid_raw = data.get("session_id")
                    if not isinstance(sid_raw, str) or not sid_raw.strip():
                        self._send_json(
                            {"error": "Missing non-empty 'session_id'"},
                            status=HTTPStatus.BAD_REQUEST,
                        )
                        return
                    if on_focus is None:
                        self._send_json(
                            {"error": "Focus handler not configured"},
                            status=HTTPStatus.NOT_IMPLEMENTED,
                        )
                        return
                    try:
                        extra = on_focus(sid_raw.strip())
                    except Exception as exc:
                        self._send_json(
                            {"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR
                        )
                        return
                    resp = {"ok": True, "session_id": sid_raw.strip()}
                    if isinstance(extra, dict):
                        resp.update(extra)
                    self._send_json(resp, status=HTTPStatus.OK)
                    return

                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        server = ReusableThreadingHTTPServer(("127.0.0.1", 0), _BridgeHandler)
        port = int(server.server_address[1])
        try:
            _atomic_write_json_0600(
                self.state_path,
                {"port": port, "token": token, "pid": os.getpid()},
            )
            thread = threading.Thread(
                target=server.serve_forever,
                name="lemmata-acpira-bridge",
                daemon=True,
            )
            thread.start()
        except Exception:
            with contextlib.suppress(Exception):
                server.server_close()
            if self.state_path.is_file():
                with contextlib.suppress(OSError, json.JSONDecodeError):
                    raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                    if (
                        isinstance(raw, dict)
                        and raw.get("pid") == os.getpid()
                        and raw.get("token") == token
                    ):
                        self.state_path.unlink(missing_ok=True)
            raise

        self._server = server
        self.port = port
        self.token = token
        self._thread = thread
        return port, token

    def stop(self) -> None:
        server = self._server
        thread = self._thread
        token = self.token
        path = self.state_path
        self._server = None
        self._thread = None
        self.port = None
        self.token = None

        if server is not None:
            with contextlib.suppress(Exception):
                server.shutdown()
            with contextlib.suppress(Exception):
                server.server_close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

        if token is None or not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if (
                isinstance(raw, dict)
                and raw.get("pid") == os.getpid()
                and raw.get("token") == token
            ):
                path.unlink(missing_ok=True)
        except (OSError, json.JSONDecodeError):
            pass


def _read_bridge_state(state_path: Path | None = None) -> tuple[int, str] | None:
    candidates: list[Path]
    if state_path is not None:
        candidates = [state_path]
    else:
        canonical = bridge_state_path()
        candidates = [canonical]
        raw_data = os.environ.get("ACPIRA_PLUGIN_DATA", "").strip()
        if raw_data:
            fallback_path = Path(raw_data).expanduser() / "bridge.json"
            if fallback_path != canonical:
                candidates.append(fallback_path)

    for path in candidates:
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        port = raw.get("port")
        token = raw.get("token")
        if (
            isinstance(port, int)
            and not isinstance(port, bool)
            and 1 <= port <= 65535
            and isinstance(token, str)
            and token.strip()
        ):
            return port, token.strip()
    return None


def _post_bridge(
    endpoint: str,
    payload: dict[str, Any],
    *,
    timeout: float,
    state_path: Path | None = None,
    fallback_via: str = "clipboard_fallback",
) -> dict[str, Any]:
    state = _read_bridge_state(state_path)
    if state is None:
        return {
            "delivered": False,
            "via": fallback_via,
            "reason": "Acpira local bridge is not running",
        }
    port, token = state
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    url = f"http://127.0.0.1:{port}{endpoint}"
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Host": f"127.0.0.1:{port}",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw_resp = resp.read().decode("utf-8")
            if resp.status != 200:
                return {
                    "delivered": False,
                    "via": fallback_via,
                    "reason": f"Bridge returned HTTP {resp.status}",
                }
            parsed = json.loads(raw_resp) if raw_resp.strip() else {}
            out: dict[str, Any] = {"delivered": True, "via": "acpira"}
            if isinstance(parsed, dict):
                out.update(parsed)
            return out
    except urllib.error.HTTPError as exc:
        return {
            "delivered": False,
            "via": fallback_via,
            "reason": f"HTTP {exc.code}: {exc.reason}",
        }
    except (urllib.error.URLError, OSError, TimeoutError, json.JSONDecodeError) as exc:
        return {
            "delivered": False,
            "via": fallback_via,
            "reason": str(exc),
        }


def send_quote_to_acpira(
    text: str,
    *,
    cwd: Path | str | None = None,
    claim_ids: list[str] | None = None,
    quote: dict[str, Any] | None = None,
    drafts: list[dict[str, Any]] | None = None,
    session: str | None = None,
    require_session: bool = False,
    timeout: float = 3.5,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Send a formatted claim/study/figure quote to the live Acpira composer or return clipboard fallback."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Quote text must be a non-empty string")
    resolved_cwd = normalize_workspace_key(cwd)
    payload: dict[str, Any] = {"text": text, "cwd": resolved_cwd}
    cleaned_claims = [str(c).strip() for c in (claim_ids or []) if str(c).strip()]
    if cleaned_claims:
        payload["claim_ids"] = cleaned_claims
    if isinstance(quote, dict) and quote:
        payload["quote"] = quote
    if drafts is not None:
        payload["drafts"] = drafts
    if isinstance(session, str) and session.strip():
        payload["session"] = session.strip()
    if require_session:
        payload["require_session"] = True
    return _post_bridge(
        "/quote",
        payload,
        timeout=timeout,
        state_path=state_path,
    )


def start_crosscheck_in_acpira(
    prompt: str,
    *,
    cwd: Path | str,
    claim_id: str | None = None,
    claim_ids: list[str] | None = None,
    claim_title: str | None = None,
    timeout: float = 12.0,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Start a cross-check chat in Acpira or return clipboard fallback."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Cross-check prompt must be a non-empty string")
    resolved_cwd = normalize_workspace_key(cwd)
    if not resolved_cwd:
        raise ValueError("Cross-check cwd must be a non-empty path or ssh:// URI")
    cleaned_ids = list(dict.fromkeys(str(c).strip() for c in (claim_ids or []) if str(c).strip()))
    primary_id = (claim_id or "").strip() or (cleaned_ids[0] if cleaned_ids else None)
    if primary_id and primary_id not in cleaned_ids:
        cleaned_ids.insert(0, primary_id)
    payload: dict[str, Any] = {"prompt": prompt, "cwd": resolved_cwd, "claim_id": primary_id}
    if cleaned_ids:
        payload["claim_ids"] = cleaned_ids
    if isinstance(claim_title, str) and claim_title.strip():
        payload["claim_title"] = claim_title.strip()
    res = _post_bridge(
        "/crosscheck",
        payload,
        timeout=timeout,
        state_path=state_path,
    )
    if not res.get("delivered") and "HTTP 404" in str(res.get("reason") or ""):
        return _post_bridge(
            "/verify",
            payload,
            timeout=timeout,
            state_path=state_path,
        )
    return res


def start_verify_in_acpira(
    prompt: str,
    *,
    cwd: Path | str,
    claim_id: str | None = None,
    claim_ids: list[str] | None = None,
    claim_title: str | None = None,
    timeout: float = 12.0,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Backward-compatible alias for `start_crosscheck_in_acpira`."""
    return start_crosscheck_in_acpira(
        prompt,
        cwd=cwd,
        claim_id=claim_id,
        claim_ids=claim_ids,
        claim_title=claim_title,
        timeout=timeout,
        state_path=state_path,
    )


def focus_session_in_acpira(
    session_id: str,
    *,
    timeout: float = 1.5,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Focus an existing chat session in Acpira or report it unavailable."""
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id must be a non-empty string")
    sid = session_id.strip()
    res = _post_bridge(
        "/focus",
        {"session_id": sid},
        timeout=timeout,
        state_path=state_path,
        fallback_via="unavailable",
    )
    res.setdefault("session_id", sid)
    return res


__all__ = [
    "LOOPBACK_HOSTS",
    "MAX_BRIDGE_BODY_BYTES",
    "MAX_QUOTE_DRAFTS",
    "MAX_QUOTE_DRAFTS_BYTES",
    "AcpiraLocalBridge",
    "FocusHandler",
    "QuoteHandler",
    "ReusableThreadingHTTPServer",
    "VerifyHandler",
    "bridge_state_path",
    "focus_session_in_acpira",
    "is_loopback_host_header",
    "send_quote_to_acpira",
    "start_crosscheck_in_acpira",
    "start_verify_in_acpira",
    "validate_quote_drafts",
]
