"""Standalone loopback HTTP Visual Workbench server for `lemmata view`.

Serves the shared MIT React/xyflow/elkjs/KaTeX Visual Workbench (Knowledge Map +
Compute & Sweep Matrix) backed by `WorkbenchService` over `/api/rpc/<method>`.
Works 100% offline with zero CDN dependencies, workspace-confined `/api/file`
serving for full-DPI plots, offline KaTeX `.woff2` fonts under `/assets/fonts/`,
and URL-controlled `?tab=knowledge|compute` & `?theme=dark|light` support.
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import mimetypes
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from lemmata_hpc import AuthCircuitBreaker
from lemmata_kg import KnowledgeGraphEngine

from lemmata_cli.workbench_service import WorkbenchService

ASSET_DIR = Path(__file__).resolve().parent / "assets"
BUNDLE_PATH = ASSET_DIR / "research_canvas.js"
MAX_RPC_BODY_BYTES = 1024 * 1024  # 1 MiB cap for local RPC JSON payloads
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

ASSET_MIME_TYPES: dict[str, str] = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
}

FILE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".md": "text/markdown; charset=utf-8",
    ".tex": "text/plain; charset=utf-8",
    ".py": "text/plain; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".yaml": "text/plain; charset=utf-8",
    ".yml": "text/plain; charset=utf-8",
    ".toml": "text/plain; charset=utf-8",
    ".h5": "application/octet-stream",
    ".hdf5": "application/octet-stream",
}

SVG_SANDBOX_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
SANDBOX_CSP_EXTS = frozenset({".svg", ".html", ".htm", ".xhtml", ".xml"})
SENSITIVE_FILENAMES = frozenset({".env", ".npmrc", ".netrc", ".pypirc", "id_rsa", "id_ed25519"})
SENSITIVE_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx"})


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


class RpcMethodNotFoundError(Exception):
    """Raised when an HTTP `/api/rpc/<method>` route does not exist."""


def sanitize_json_payload(val: Any) -> Any:
    """Recursively convert NaN/Inf floats and date/Path values for strict RFC-8259 JSON."""
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, (_dt.datetime, _dt.date)):
        return val.isoformat()
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, dict):
        return {str(k): sanitize_json_payload(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [sanitize_json_payload(v) for v in val]
    return val


def is_loopback_origin(origin: str) -> bool:
    """Return True if an HTTP `Origin` header belongs to loopback (`127.0.0.1`, `localhost`, `[::1]`)."""
    parsed = urllib.parse.urlparse(origin)
    return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in LOOPBACK_HOSTS


def resolve_asset_path(asset_root: Path, subpath: str) -> Path | None:
    """Safely resolve a static asset path under `asset_root`, rejecting any traversal."""
    decoded = urllib.parse.unquote(subpath)
    if not decoded or "\x00" in decoded or decoded.startswith(("/", "\\")):
        return None
    parts = [p for p in decoded.replace("\\", "/").split("/") if p]
    if not parts or any(p in {".", ".."} for p in parts):
        return None
    # Alias `/assets/katex/fonts/<name>` cleanly to `/assets/fonts/<name>`
    if len(parts) >= 3 and parts[0] == "katex" and parts[1] == "fonts":
        parts = ["fonts", *parts[2:]]
    root_resolved = asset_root.resolve()
    candidate = (root_resolved / Path(*parts)).resolve()
    if not candidate.is_relative_to(root_resolved):
        return None
    rel_parts = candidate.relative_to(root_resolved).parts
    if any(part == ".git" for part in rel_parts):
        return None
    name_low = candidate.name.lower()
    if (
        name_low in SENSITIVE_FILENAMES
        or name_low.startswith(".env.")
        or candidate.suffix.lower() in SENSITIVE_SUFFIXES
    ):
        return None
    return candidate


def resolve_workspace_file(workspace_root: Path, raw_path: str) -> Path | None:
    """Safely resolve a workspace-confined file path, strictly rejecting escapes or symlinks out."""
    if not raw_path or "\x00" in raw_path:
        return None
    root_resolved = workspace_root.resolve()
    raw = Path(raw_path)
    try:
        candidate = raw.resolve() if raw.is_absolute() else (root_resolved / raw).resolve()
    except OSError:
        return None
    if not candidate.is_relative_to(root_resolved):
        return None
    rel_parts = candidate.relative_to(root_resolved).parts
    if any(part == ".git" for part in rel_parts):
        return None
    name_low = candidate.name.lower()
    if (
        name_low in SENSITIVE_FILENAMES
        or name_low.startswith(".env.")
        or candidate.suffix.lower() in SENSITIVE_SUFFIXES
    ):
        return None
    return candidate


# Authentic dark + light CSS token palettes aligned with Acpira & VS Code
ACPIRA_THEME_CSS = """
:root, :root[data-theme="dark"] {
  color-scheme: dark;
  --bg-0: #141519;
  --bg-1: #1c1d23;
  --bg-2: #252730;
  --bg-code: #1f2027;
  --fg-1: #eceef2;
  --fg-2: #b8bcc8;
  --fg-3: #8c92a2;
  --fg-strong: #ffffff;
  --line: rgba(255, 255, 255, 0.10);
  --line-strong: rgba(255, 255, 255, 0.22);
  --hover: rgba(255, 255, 255, 0.06);
  --active: rgba(255, 255, 255, 0.11);
  --focus: #6ca4ff;
  --chip: rgba(255, 255, 255, 0.08);
  --chip-hover: rgba(255, 255, 255, 0.15);
  --ok: #3fb97a;
  --warn: #e0a93b;
  --danger: #e06c6c;
  --brand: #6ca4ff;
  --input-bg: #22242c;
  --font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
  --font-mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, monospace;
  --ui-font-size: 13px;
  --code-font-size: 12px;
}
:root[data-theme="light"] {
  color-scheme: light;
  --bg-0: #f8f8f6;
  --bg-1: #ffffff;
  --bg-2: #f0f0ec;
  --bg-code: #f2f2ee;
  --fg-1: #181a20;
  --fg-2: #464b57;
  --fg-3: #646a78;
  --fg-strong: #0b0d12;
  --line: rgba(20, 22, 28, 0.10);
  --line-strong: rgba(20, 22, 28, 0.22);
  --hover: rgba(20, 22, 28, 0.045);
  --active: rgba(20, 22, 28, 0.09);
  --focus: #2563eb;
  --chip: rgba(20, 22, 28, 0.065);
  --chip-hover: rgba(20, 22, 28, 0.125);
  --ok: #1b7f4c;
  --warn: #a66a06;
  --danger: #bf3434;
  --brand: #2563eb;
  --input-bg: #ffffff;
}
*,*::before,*::after{box-sizing:border-box}
html,body{margin:0;padding:0;height:100%;width:100%;overflow:hidden;background:var(--bg-0);color:var(--fg-1);font-family:var(--font);font-size:var(--ui-font-size)}
#root{height:100%;width:100%}
"""


def render_index_html(*, theme: str = "dark") -> str:
    """Render the zero-CDN offline HTML shell with initial theme attribute."""
    safe_theme = "light" if theme == "light" else "dark"
    return f"""<!doctype html>
<html lang="en" data-theme="{safe_theme}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Lemmata Workbench — lemmata view</title>
  <style>{ACPIRA_THEME_CSS}</style>
  <link rel="stylesheet" href="/assets/research_canvas.css" />
</head>
<body>
  <div id="root"></div>
  <script src="/assets/research_canvas.js"></script>
</body>
</html>
"""


INDEX_HTML = render_index_html(theme="dark")


def dispatch_canvas_rpc(workspace: Path, method: str, params: dict[str, Any]) -> Any:
    """Dispatch `/api/rpc/<method>` calls to `WorkbenchService`."""
    svc = WorkbenchService(workspace)
    if method == "workbench.overview":
        return svc.get_overview()
    if method == "kg.feed":
        return svc.get_knowledge_feed(
            status_filter=str(params.get("status") or "") or None,
            group_by=str(params.get("group_by") or "topic"),
            query=str(params.get("query") or "") or None,
        )
    if method == "kg.graph":
        focus = str(params.get("focus_id") or "").strip() or None
        depth = int(params.get("depth", 2) or 2)
        return svc.get_knowledge_graph(focus_id=focus, depth=depth)
    if method == "kg.frontier":
        lens_id = str(params.get("lens_id") or "").strip() or None
        max_explore = int(params.get("max_explore", 5) or 5)
        return svc.get_research_frontier(lens_id=lens_id, max_explore=max_explore)
    if method == "kg.proposals":
        return {"proposals": svc.list_knowledge_proposals()}
    if method == "kg.apply_proposal":
        pid = str(params.get("proposal_id") or "").strip()
        if not pid:
            raise ValueError("Missing proposal_id")
        applied = KnowledgeGraphEngine(workspace).apply_proposal(pid, actor="researcher")
        return {"applied_ids": applied, "proposal_id": pid}
    if method == "studies.list":
        return svc.list_studies(filter_mode=str(params.get("filter") or "active"))
    if method == "studies.detail":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        det = svc.get_study_detail(sid)
        if det is None:
            raise RpcMethodNotFoundError(f"Study not found: {sid}")
        return det
    if method == "studies.toggle_pin":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        return svc.toggle_study_pin(sid)
    if method == "studies.archive":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        return svc.toggle_study_archive(sid)
    if method == "cluster.status":
        return svc.get_cluster_status()
    if method == "cluster.poll":
        cluster_name = str(params.get("cluster") or "").strip() or None
        return svc.poll_cluster_live(cluster=cluster_name)
    if method == "cluster.reset_breaker":
        raw_cluster = str(params.get("cluster") or "").strip()
        if not raw_cluster:
            configured = svc.get_cluster_status().get("clusters") or []
            raw_cluster = str(configured[0]["name"]) if configured else "slurm"
        AuthCircuitBreaker(workspace).reset(raw_cluster)
        return svc.get_cluster_status()
    raise RpcMethodNotFoundError(f"Unknown RPC method: {method}")


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_view_server(
    workspace: Path, *, host: str = "127.0.0.1", port: int = 8765, allow_remote: bool = False
) -> ThreadingHTTPServer:
    """Create a loopback `ThreadingHTTPServer` serving the standalone Visual Workbench."""
    resolved_ws = workspace.expanduser().resolve()
    is_loopback_bind = host.strip().lower() in LOOPBACK_HOSTS
    if not is_loopback_bind and not allow_remote:
        raise ValueError(
            f"Refusing to bind unauthenticated Research Canvas server to non-loopback host {host!r}. "
            "Use SSH port forwarding against 127.0.0.1 or pass --allow-remote explicitly."
        )

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_bytes(
            self,
            body: bytes,
            content_type: str,
            status: int = 200,
            *,
            extra_headers: dict[str, str] | None = None,
            cache_control: str = "no-store",
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for hk, hv in extra_headers.items():
                    self.send_header(hk, hv)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, payload: Any, status: int = 200) -> None:
            clean = sanitize_json_payload(payload)
            body = json.dumps(clean, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8", status=status)

        def do_GET(self) -> None:  # noqa: N802
            if is_loopback_bind and not is_loopback_host_header(self.headers.get("Host")):
                self._send_json(
                    {"error": "Forbidden Host header (DNS rebinding protection)"},
                    status=HTTPStatus.FORBIDDEN,
                )
                return
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)

            if parsed.path in {"/", "/index.html"}:
                theme_param = (query.get("theme", [""])[0] or "").strip().lower()
                html = render_index_html(theme=theme_param if theme_param in {"dark", "light"} else "dark")
                self._send_bytes(html.encode("utf-8"), "text/html; charset=utf-8")
                return

            if parsed.path.startswith("/assets/"):
                subpath = parsed.path[len("/assets/") :]
                asset_path = resolve_asset_path(ASSET_DIR, subpath)
                if asset_path is None:
                    self._send_bytes(
                        b"Forbidden asset path",
                        "text/plain; charset=utf-8",
                        status=HTTPStatus.FORBIDDEN,
                    )
                    return
                if not asset_path.is_file():
                    if subpath == "research_canvas.js":
                        self._send_bytes(
                            b"document.getElementById('root').textContent='Run node scripts/build_canvas_bundle.mjs to build research_canvas.js';",
                            "application/javascript; charset=utf-8",
                            status=HTTPStatus.OK,
                        )
                        return
                    if subpath == "research_canvas.css":
                        self._send_bytes(b"", "text/css; charset=utf-8", status=HTTPStatus.OK)
                        return
                    self._send_bytes(
                        b"Asset not found",
                        "text/plain; charset=utf-8",
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                suffix = asset_path.suffix.lower()
                mime = ASSET_MIME_TYPES.get(suffix) or mimetypes.guess_type(str(asset_path))[0] or "application/octet-stream"
                cache = "public, max-age=3600" if suffix in {".woff2", ".woff", ".ttf"} else "no-store"
                extra = {"Content-Security-Policy": SVG_SANDBOX_CSP} if suffix in SANDBOX_CSP_EXTS else None
                self._send_bytes(
                    asset_path.read_bytes(),
                    mime,
                    extra_headers=extra,
                    cache_control=cache,
                )
                return

            if parsed.path == "/api/file":
                raw_path = (query.get("path", [""])[0] or "").strip()
                if not raw_path:
                    self._send_json({"error": "Missing path query parameter"}, status=HTTPStatus.BAD_REQUEST)
                    return
                if "\x00" in raw_path:
                    self._send_json({"error": "Invalid path"}, status=HTTPStatus.FORBIDDEN)
                    return
                target = resolve_workspace_file(resolved_ws, raw_path)
                if target is None:
                    self._send_json(
                        {"error": "Forbidden: requested path escapes workspace"},
                        status=HTTPStatus.FORBIDDEN,
                    )
                    return
                if not target.is_file():
                    self._send_json({"error": "File not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                suffix = target.suffix.lower()
                mime = (
                    FILE_MIME_TYPES.get(suffix)
                    or mimetypes.guess_type(str(target))[0]
                    or "application/octet-stream"
                )
                extra = {"Content-Security-Policy": SVG_SANDBOX_CSP} if suffix in SANDBOX_CSP_EXTS else None
                try:
                    data = target.read_bytes()
                except OSError:
                    self._send_json({"error": "Unable to read file"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_bytes(data, mime, extra_headers=extra)
                return

            if parsed.path == "/health":
                self._send_json({"ok": True, "workspace": str(resolved_ws)})
                return

            if parsed.path == "/favicon.ico":
                self._send_bytes(b"", "image/x-icon", status=HTTPStatus.NO_CONTENT)
                return

            self._send_bytes(b"Not found", "text/plain; charset=utf-8", status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            if is_loopback_bind and not is_loopback_host_header(self.headers.get("Host")):
                self._send_json(
                    {"error": "Forbidden Host header (DNS rebinding protection)"},
                    status=HTTPStatus.FORBIDDEN,
                )
                return
            parsed = urllib.parse.urlparse(self.path)
            if not parsed.path.startswith("/api/rpc/"):
                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                return

            # CSRF boundary guard: block cross-origin browser POSTs and non-JSON content types
            origin = self.headers.get("Origin")
            if origin is not None and not is_loopback_origin(origin):
                self._send_json(
                    {"error": "Forbidden cross-origin RPC request"}, status=HTTPStatus.FORBIDDEN
                )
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
                self._send_json({"error": "Invalid Content-Length"}, status=HTTPStatus.BAD_REQUEST)
                return
            if length < 0 or length > MAX_RPC_BODY_BYTES:
                self._send_json(
                    {"error": f"Payload exceeds {MAX_RPC_BODY_BYTES} bytes limit"},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
                return

            method = urllib.parse.unquote(parsed.path[len("/api/rpc/") :])
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                params = json.loads(raw.decode("utf-8")) if raw else {}
                if not isinstance(params, dict):
                    params = {}
                result = dispatch_canvas_rpc(resolved_ws, method, params)
                self._send_json({"result": result})
            except RpcMethodNotFoundError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return _ReusableThreadingHTTPServer((host, port), _Handler)
