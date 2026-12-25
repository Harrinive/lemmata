"""Frontend Playwright + local Chrome + offline `axe-core` UI/UX Hillclimb Harness.

Evaluates BOTH visual surfaces against all 7 Layer-1/2 Hard Invariants (I1–I7) from
`docs/canons/UI_UX_CANON.md` across dark & light themes on either the primary adversarial
Fluxonium fixture or the held-out Transmon readout fixture:

1. **Acpira 320×820 Research Manager Panels (`Compute` & `Knowledge`):**
   Compiled from `plugins/lemmata/ui/*.tsx` with a faithful `@acpira/plugin-ui`
   bridge and served inside an `<iframe>` carrying Acpira's EXACT Content-Security-Policy:
   `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:`
2. **Full-Width Visual Workbench (1440×900 via `lemmata_cli.view_server`):**
   Knowledge Map (Sections/Compact/Detailed view modes, Focus-Cone dimming, Side Inspector)
   and Compute / Sweep Matrix (Overview Figures, Data Browser, Sweep 2D Heatmap WCAG >= 4.5:1 contrast & 1D Curve, Runs Table & Compare).

CLI:
    python -m evals.ui_hillclimb --fixture fluxonium|transmon --out evals/runs/<round_dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from lemmata_cli.view_server import (
    ACPIRA_THEME_CSS,
    create_view_server,
    dispatch_canvas_rpc,
    sanitize_json_payload,
)
from lemmata_cli.workbench_service import WorkbenchService
from playwright.sync_api import ConsoleMessage, Error, Frame, Page, Response, sync_playwright

from evals.fixtures import (
    MIN_HIGH_DPI_BYTES,
    build_fluxonium_adversarial_fixture,
    build_transmon_heldout_fixture,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
AXE_PATH = Path(__file__).resolve().parent / "vendor" / "axe.min.js"
def _resolve_chrome_binary() -> Path:
    env_bin = os.environ.get("LEMMATA_CHROME_BIN")
    if env_bin:
        return Path(env_bin).expanduser()
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


CHROME_BINARY = _resolve_chrome_binary()

ACPIRA_IFRAME_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src data: blob:; "
    "font-src data:; "
    "media-src data: blob:"
)

# Forbidden raw physics variable keys, grammar errors, host paths, UUIDs, and retired UI chrome (I3)
FORBIDDEN_RAW_KEY_PATTERNS: list[tuple[str, str]] = [
    ("raw_snake_case_key", r"\babs_n_01_half\b"),
    ("raw_snake_case_key", r"\babs_n_01_transmon\b"),
    ("raw_snake_case_key", r"\babs_n_01\b"),
    ("raw_snake_case_key", r"\bf01_GHz\b"),
    ("raw_snake_case_key", r"\bf02_GHz\b"),
    ("raw_snake_case_key", r"\bE_C_GHz\b"),
    ("raw_snake_case_key", r"\bE_J_GHz\b"),
    ("raw_snake_case_key", r"\bE_L_GHz\b"),
    ("raw_snake_case_key", r"\bchi_01_MHz\b"),
    ("raw_snake_case_key", r"\bT1_Purcell_us\b"),
    ("raw_snake_case_key", r"\bT1_us\b"),
    ("raw_snake_case_key", r"\bg_qr_MHz\b"),
    ("raw_snake_case_key", r"\bDelta_GHz\b"),
    ("raw_snake_case_key", r"\btruncation_err_Hz\b"),
    ("raw_snake_case_key", r"\bnum\.N_cut_ladder\b"),
    ("raw_snake_case_key", r"\bnum\.N_cut\b"),
    ("raw_snake_case_key", r"\bnum\.N_fock_cutoff\b"),
    ("raw_snake_case_key", r"\bN_cut_ladder\b"),
    ("raw_snake_case_key", r"\bN_fock_cutoff\b"),
    ("grammar_error", r"\b1\s+runs\b"),
    ("grammar_error", r"\bplot\(s\)"),
    ("grammar_error", r"\brun\(s\)"),
    ("grammar_error", r"\bclaim\(s\)"),
    ("host_path_leak", r"/Users/"),
    ("host_path_leak", r"/home/"),
    ("host_path_leak", r"/var/folders/"),
    ("raw_uuid_leak", r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"),
    ("retired_ui_chrome", r"\bCapture Claim\b"),
    ("retired_ui_chrome", r"\bPlan Selective Pull\b"),
    ("retired_ui_chrome", r"\bSide-Chat\b"),
    ("retired_ui_chrome", r"Quest\s*\(quest\)"),
    ("ai_jargon_shorthand", r"\bKG\b"),
]

# Full unwrapped adversarial study intents (used to detect mid-word truncation without ellipsis)
UNWRAPPED_INTENT_PREFIXES: dict[str, str] = {
    "fluxonium": (
        "Evaluate heavy-fluxonium half-flux sweet-spot spectrum, harmonic-basis convergence "
        "stability, and charge-matrix selection rules"
    ),
    "transmon": (
        "Verify nominal transmon dispersive readout point, bandpass Purcell filter suppression "
        "factor, and Fock-space truncation stability"
    ),
}

# Faithful @acpira/plugin-ui shim using authentic Acpira CSS tokens & parent postMessage RPC
ACPIRA_PLUGIN_UI_SHIM_TSX = r"""
import React, { useEffect, useState } from 'react';

type RpcPending = {
  resolve: (value: any) => void;
  reject: (err: Error) => void;
};

const pending = new Map<string, RpcPending>();
let rpcSeq = 0;

if (typeof window !== 'undefined') {
  window.addEventListener('message', (ev: MessageEvent) => {
    const data = ev.data;
    if (!data || typeof data !== 'object' || !data.__acpira_rpc_reply__) return;
    const entry = pending.get(String(data.id));
    if (!entry) return;
    pending.delete(String(data.id));
    if (data.error) {
      entry.reject(new Error(String(data.error)));
    } else {
      entry.resolve(data.result);
    }
  });
}

export function call<T = any>(method: string, params?: Record<string, any>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const id = `rpc-${++rpcSeq}`;
    pending.set(id, { resolve, reject });
    window.parent.postMessage(
      { __acpira_rpc__: true, id, method, params: params ?? {} },
      '*',
    );
  });
}

export const rpc = call;

export function useSession() {
  return {
    session: 'eval-session-01',
    id: 'eval-session-01',
    cwd: (window as any).__ACPIRA_WORKSPACE__ || '',
  };
}

export function useMessage<T = any>(): T | null {
  const [msg, setMsg] = useState<T | null>(null);
  useEffect(() => {
    const handler = (ev: MessageEvent) => {
      if (ev.data && ev.data.__acpira_push__) {
        setMsg(ev.data.payload as T);
      }
    };
    window.addEventListener('message', handler);
    return () => window.removeEventListener('message', handler);
  }, []);
  return msg;
}

export function useTheme(): 'dark' | 'light' {
  const t = document.documentElement.getAttribute('data-theme');
  return t === 'light' ? 'light' : 'dark';
}

export function open(uri: string): void {
  const w = window as any;
  w.__acpiraOpenedUris = w.__acpiraOpenedUris || [];
  w.__acpiraOpenedUris.push(uri);
}

export const openExternal = open;

export function toast(message: string): void {
  const w = window as any;
  w.__acpiraToasts = w.__acpiraToasts || [];
  w.__acpiraToasts.push(message);
}

export function Stack({
  children,
  gap,
  row,
  wrap,
  align,
  justify,
  style,
  className,
  ...rest
}: any) {
  return (
    <div
      className={`a-stack ${className || ''}`.trim()}
      style={{
        ...(row ? { flexDirection: 'row', alignItems: align ?? 'center' } : {}),
        ...(wrap ? { flexWrap: 'wrap' } : {}),
        ...(align && !row ? { alignItems: align } : {}),
        ...(justify ? { justifyContent: justify } : {}),
        ...(gap !== undefined ? { gap } : {}),
        ...style,
      }}
      {...rest}
    >
      {children}
    </div>
  );
}

export function Line({ children, gap, style, className, ...rest }: any) {
  return (
    <div
      className={`a-line ${className || ''}`.trim()}
      style={{ ...(gap !== undefined ? { gap } : {}), ...style }}
      {...rest}
    >
      {children}
    </div>
  );
}

export function Card({ children, style, className, onClick, ...rest }: any) {
  return (
    <div
      className={`a-card ${className || ''}`.trim()}
      style={{ ...(onClick ? { cursor: 'pointer' } : {}), ...style }}
      onClick={onClick}
      {...rest}
    >
      {children}
    </div>
  );
}

export function Title({ children, style, className, ...rest }: any) {
  return (
    <h3 className={`a-title ${className || ''}`.trim()} style={style} {...rest}>
      {children}
    </h3>
  );
}

export function Text({
  children,
  muted,
  mono,
  tone,
  size,
  style,
  className,
  ...rest
}: any) {
  const toneColor =
    tone === 'ok'
      ? 'var(--ok)'
      : tone === 'warn'
        ? 'var(--warn)'
        : tone === 'danger'
          ? 'var(--danger)'
          : tone === 'brand'
            ? 'var(--brand)'
            : undefined;
  return (
    <span
      className={`${muted ? 'a-muted' : ''} ${mono ? 'a-mono' : ''} ${className || ''}`.trim()}
      style={{
        ...(toneColor ? { color: toneColor } : {}),
        ...(size ? { fontSize: size } : {}),
        ...style,
      }}
      {...rest}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  primary,
  variant,
  size,
  tone,
  compact,
  style,
  className,
  type = 'button',
  ...rest
}: any) {
  const isPrimary = primary || variant === 'primary';
  const isSm = size === 'sm' || compact;
  const compactStyle = isSm ? { height: 'var(--ctl-sm)', padding: '0 8px', fontSize: 'var(--text-3)' } : {};
  const toneStyle =
    tone === 'danger'
      ? { color: 'var(--danger)' }
      : tone === 'warn'
        ? { color: 'var(--warn)' }
        : tone === 'ok'
          ? { color: 'var(--ok)' }
          : {};
  return (
    <button
      type={type}
      className={`a-btn ${isPrimary ? 'primary' : ''} ${className || ''}`.trim()}
      style={{ ...compactStyle, ...toneStyle, ...style }}
      {...rest}
    >
      {children}
    </button>
  );
}

export function Chip({ children, on, active, tone, style, className, onClick, ...rest }: any) {
  const cls = `a-chip ${on || active ? 'on' : ''} ${className || ''}`.trim();
  const toneStyle =
    tone === 'danger'
      ? { color: 'var(--danger)' }
      : tone === 'warn'
        ? { color: 'var(--warn)' }
        : tone === 'ok'
          ? { color: 'var(--ok)' }
          : {};
  if (onClick) {
    return (
      <button type="button" className={cls} style={{ ...toneStyle, ...style }} onClick={onClick} {...rest}>
        {children}
      </button>
    );
  }
  return (
    <span className={cls} style={{ ...toneStyle, ...style }} {...rest}>
      {children}
    </span>
  );
}

export const Badge = Chip;

export function Dot({ tone, size = 8, style, ...rest }: any) {
  const color =
    tone === 'ok'
      ? 'var(--ok)'
      : tone === 'warn'
        ? 'var(--warn)'
        : tone === 'danger'
          ? 'var(--danger)'
          : tone === 'brand'
            ? 'var(--brand)'
            : 'var(--fg-3)';
  return (
    <span
      aria-hidden="true"
      style={{
        display: 'inline-block',
        width: size,
        height: size,
        borderRadius: '50%',
        background: color,
        flexShrink: 0,
        ...style,
      }}
      {...rest}
    />
  );
}

export function Input({ style, className, ...rest }: any) {
  return <input className={`a-input ${className || ''}`.trim()} style={style} {...rest} />;
}

export function Row({ children, style, className, onClick, ...rest }: any) {
  if (onClick) {
    return (
      <button type="button" className={`a-row ${className || ''}`.trim()} style={style} onClick={onClick} {...rest}>
        {children}
      </button>
    );
  }
  return (
    <div className={`a-row ${className || ''}`.trim()} style={style} {...rest}>
      {children}
    </div>
  );
}

export function Divider({ style }: any) {
  return <hr style={{ border: 0, borderTop: '1px solid var(--line)', margin: '4px 0', ...style }} />;
}
"""


@dataclass
class InvariantBucket:
    """Tracks deterministic pass/fail assertions for one Hard Invariant (I1–I7)."""

    id: str
    name: str
    passed_checks: int = 0
    failed_checks: int = 0
    violations: list[dict[str, Any]] = field(default_factory=list)

    def ok(self) -> None:
        self.passed_checks += 1

    def fail(self, surface: str, theme: str, message: str, detail: Any = None) -> None:
        self.failed_checks += 1
        rec: dict[str, Any] = {"surface": surface, "theme": theme, "message": message}
        if detail is not None:
            rec["detail"] = detail
        self.violations.append(rec)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "passed": self.failed_checks == 0,
            "passed_checks": self.passed_checks,
            "failed_checks": self.failed_checks,
            "violations": self.violations,
        }


# ---------------------------------------------------------------------------
# Offline-First Acpira TSX Panel Bundler (uses temp cache, never touches plugins/)
# ---------------------------------------------------------------------------


def _ensure_panel_bundler_dir() -> Path:
    """Ensure `react`, `react-dom`, and `esbuild` are available in a temp cache directory."""
    # Prefer existing vscode-extension/node_modules if it already provides react + esbuild
    ext_nm = REPO_ROOT / "vscode-extension" / "node_modules"
    if (
        (ext_nm / ".bin" / "esbuild").is_file()
        and (ext_nm / "react" / "package.json").is_file()
        and (ext_nm / "react-dom" / "package.json").is_file()
    ):
        return ext_nm.parent

    cache_dir = Path(tempfile.gettempdir()) / "phys-evals-panel-bundler"
    esbuild_bin = cache_dir / "node_modules" / ".bin" / "esbuild"
    if (
        esbuild_bin.is_file()
        and (cache_dir / "node_modules" / "react" / "package.json").is_file()
        and (cache_dir / "node_modules" / "react-dom" / "package.json").is_file()
    ):
        return cache_dir

    cache_dir.mkdir(parents=True, exist_ok=True)
    pkg_json = {
        "name": "phys-evals-panel-bundler",
        "private": True,
        "type": "module",
        "dependencies": {"react": "19.1.0", "react-dom": "19.1.0"},
        "devDependencies": {"esbuild": "0.25.2"},
    }
    (cache_dir / "package.json").write_text(json.dumps(pkg_json, indent=2) + "\n", encoding="utf-8")
    # Try offline npm cache first, falling back to standard install on cold machines
    res = subprocess.run(
        ["npm", "install", "--prefer-offline", "--no-audit", "--no-fund", "--silent"],
        cwd=cache_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"Failed to prepare esbuild panel bundler: {res.stderr or res.stdout}")
    return cache_dir


def resolve_acpira_panel_tsx(panel_kind: str) -> Path:
    """Locate the Acpira panel TSX file (`compute` -> compute_panel.tsx or studies_panel.tsx)."""
    ui_dir = REPO_ROOT / "plugins" / "lemmata" / "ui"
    if panel_kind == "compute":
        cand = ui_dir / "compute_panel.tsx"
        if cand.is_file():
            return cand
        legacy = ui_dir / "studies_panel.tsx"
        if legacy.is_file():
            return legacy
        raise FileNotFoundError(f"Neither compute_panel.tsx nor studies_panel.tsx found in {ui_dir}")
    if panel_kind == "knowledge":
        cand = ui_dir / "knowledge_panel.tsx"
        if cand.is_file():
            return cand
        raise FileNotFoundError(f"knowledge_panel.tsx not found in {ui_dir}")
    raise ValueError(f"Unknown panel kind: {panel_kind!r}")


def bundle_acpira_panel_js(panel_tsx: Path) -> str:
    """Compile one Acpira TSX panel + `@acpira/plugin-ui` shim into an inlineable IIFE JS string."""
    bundler_dir = _ensure_panel_bundler_dir()
    esbuild_bin = bundler_dir / "node_modules" / ".bin" / "esbuild"
    nm_dir = bundler_dir / "node_modules"

    # Compute cache key over panel file + sibling shared files so edits invalidate immediately
    ui_dir = panel_tsx.parent
    hasher = hashlib.sha256()
    hasher.update(ACPIRA_PLUGIN_UI_SHIM_TSX.encode("utf-8"))
    shared_files = list((ui_dir / "shared").glob("*")) if (ui_dir / "shared").is_dir() else []
    for p in sorted([panel_tsx, *shared_files]):
        if p.is_file():
            st = p.stat()
            hasher.update(f"{p}:{st.st_mtime_ns}:{st.st_size}".encode())
    cache_key = hasher.hexdigest()[:16]

    out_cache = Path(tempfile.gettempdir()) / "phys-evals-panel-bundles"
    out_cache.mkdir(parents=True, exist_ok=True)
    cached_bundle = out_cache / f"{panel_tsx.stem}-{cache_key}.js"
    if cached_bundle.is_file():
        return cached_bundle.read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="phys-acpira-bundle-") as td:
        tmp = Path(td)
        shim_path = tmp / "acpira_plugin_ui_shim.tsx"
        shim_path.write_text(ACPIRA_PLUGIN_UI_SHIM_TSX, encoding="utf-8")

        entry_path = tmp / "entry.tsx"
        panel_import = str(panel_tsx.resolve()).replace("\\", "/")
        entry_path.write_text(
            f"""import React from 'react';
import {{ createRoot }} from 'react-dom/client';
import Panel from '{panel_import}';

const host = document.getElementById('root') ?? document.body.appendChild(document.createElement('div'));
createRoot(host).render(<Panel />);
""",
            encoding="utf-8",
        )

        # Resolve react/react-dom from bundler node_modules and @acpira/plugin-ui from our shim
        build_script = tmp / "build.mjs"
        build_script.write_text(
            f"""import {{ build }} from '{(nm_dir / "esbuild" / "lib" / "main.js").as_posix()}';
const nmDir = {json.dumps(str(nm_dir))};
const shimPath = {json.dumps(str(shim_path))};
const reactPkg = {json.dumps(str(nm_dir / "react"))};
const reactDomPkg = {json.dumps(str(nm_dir / "react-dom"))};

await build({{
  entryPoints: [{json.dumps(str(entry_path))}],
  bundle: true,
  format: 'iife',
  jsx: 'automatic',
  target: 'es2020',
  outfile: {json.dumps(str(cached_bundle))},
  nodePaths: [nmDir],
  plugins: [
    {{
      name: 'acpira-shim',
      setup(b) {{
        b.onResolve({{ filter: /^@acpira\\/plugin-ui$/ }}, () => ({{ path: shimPath }}));
        b.onResolve({{ filter: /^react$/ }}, () => ({{ path: reactPkg + '/index.js' }}));
        b.onResolve({{ filter: /^react\\/jsx-runtime$/ }}, () => ({{ path: reactPkg + '/jsx-runtime.js' }}));
        b.onResolve({{ filter: /^react\\/jsx-dev-runtime$/ }}, () => ({{ path: reactPkg + '/jsx-dev-runtime.js' }}));
        b.onResolve({{ filter: /^react-dom$/ }}, () => ({{ path: reactDomPkg + '/index.js' }}));
        b.onResolve({{ filter: /^react-dom\\/client$/ }}, () => ({{ path: reactDomPkg + '/client.js' }}));
      }},
    }},
  ],
}});
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(build_script)],
            cwd=tmp,
            env={**os.environ, "NODE_PATH": str(nm_dir)},
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Failed to bundle Acpira panel {panel_tsx} with {esbuild_bin}: "
                f"{proc.stderr or proc.stdout}"
            )

    return cached_bundle.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Local Acpira Iframe Harness HTTP Server (Exact Acpira CSP + WorkbenchService RPC)
# ---------------------------------------------------------------------------


class _AcpiraHarnessServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _dispatch_acpira_panel_rpc(workspace: Path, method: str, params: dict[str, Any]) -> Any:
    """Handle Acpira panel RPC methods safely offline without spawning external apps or SSH."""
    svc = WorkbenchService(workspace)
    if method == "workbench.open_vscode":
        view = str(params.get("view") or "knowledge")
        return {
            "ok": True,
            "uri": f"vscode://lemmata.lemmata/open?workspace={urllib.parse.quote(str(workspace))}&view={view}",
        }
    if method == "cluster.poll":
        # Safe offline poll during UI evals (never triggers live SSH)
        return svc.get_cluster_status()
    if method == "cluster.reset_breaker":
        return {"ok": True}
    return dispatch_canvas_rpc(workspace, method, params)


def start_acpira_panel_server(
    workspace: Path,
    bundles: dict[str, str],
) -> tuple[ThreadingHTTPServer, str]:
    """Start a local loopback HTTP server hosting Acpira 320 px panels under Acpira's EXACT CSP."""
    resolved_ws = workspace.expanduser().resolve()

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send(
            self,
            body: bytes,
            content_type: str,
            status: int = 200,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            panel = (qs.get("panel") or ["compute"])[0]
            theme = (qs.get("theme") or ["dark"])[0]
            if theme not in ("dark", "light"):
                theme = "dark"

            if parsed.path == "/favicon.ico":
                self._send(b"", "image/x-icon", status=HTTPStatus.NO_CONTENT)
                return

            if parsed.path == "/host":
                html = f"""<!doctype html>
<html lang="en" data-theme="{theme}">
<head>
  <meta charset="utf-8" />
  <title>Acpira Panel Host — {panel} ({theme})</title>
  <style>
    html, body {{ margin: 0; padding: 0; width: 320px; height: 820px; overflow: hidden; background: {'#18181b' if theme == 'dark' else '#fafaf9'}; }}
    iframe {{ width: 320px; height: 820px; border: 0; display: block; }}
  </style>
</head>
<body>
  <iframe id="acpira-panel" title="Acpira {panel} panel" src="/iframe?panel={urllib.parse.quote(panel)}&theme={theme}"></iframe>
  <script>
    window.__hostCspViolations = [];
    window.addEventListener('message', async (ev) => {{
      const data = ev.data;
      if (!data || typeof data !== 'object') return;
      if (data.__acpira_csp_violation__) {{
        window.__hostCspViolations.push(data.detail);
        return;
      }}
      if (!data.__acpira_rpc__) return;
      const frame = document.getElementById('acpira-panel');
      try {{
        const resp = await fetch('/api/rpc/' + encodeURIComponent(data.method), {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify(data.params || {{}}),
        }});
        const payload = await resp.json();
        if (!resp.ok || payload.error) {{
          frame.contentWindow.postMessage({{ __acpira_rpc_reply__: true, id: data.id, error: payload.error || ('HTTP ' + resp.status) }}, '*');
        }} else {{
          frame.contentWindow.postMessage({{ __acpira_rpc_reply__: true, id: data.id, result: payload.result }}, '*');
        }}
      }} catch (err) {{
        frame.contentWindow.postMessage({{ __acpira_rpc_reply__: true, id: data.id, error: String(err) }}, '*');
      }}
    }});
  </script>
</body>
</html>"""
                self._send(html.encode("utf-8"), "text/html; charset=utf-8")
                return

            if parsed.path == "/iframe":
                bundle_js = bundles.get(panel)
                if bundle_js is None:
                    self._send(b"Unknown panel", "text/plain", status=HTTPStatus.NOT_FOUND)
                    return
                # Escape any literal `</script>` sequence inside the compiled JS bundle
                safe_js = bundle_js.replace("</script>", "<\\/script>")
                html = f"""<!doctype html>
<html lang="en" data-theme="{theme}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Acpira {panel} Panel</title>
  <style>{ACPIRA_THEME_CSS}</style>
  <script>
    window.__cspViolations = [];
    window.__ACPIRA_WORKSPACE__ = {json.dumps(str(resolved_ws))};
    document.addEventListener('securitypolicyviolation', (ev) => {{
      const detail = {{
        violatedDirective: ev.violatedDirective,
        effectiveDirective: ev.effectiveDirective,
        blockedURI: ev.blockedURI,
        sourceFile: ev.sourceFile,
        lineNumber: ev.lineNumber,
      }};
      window.__cspViolations.push(detail);
      try {{ window.parent.postMessage({{ __acpira_csp_violation__: true, detail }}, '*'); }} catch (_) {{}}
    }});
  </script>
</head>
<body>
  <main id="root"></main>
  <script>{safe_js}</script>
</body>
</html>"""
                self._send(
                    html.encode("utf-8"),
                    "text/html; charset=utf-8",
                    extra_headers={"Content-Security-Policy": ACPIRA_IFRAME_CSP},
                )
                return

            self._send(b"Not found", "text/plain", status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if not parsed.path.startswith("/api/rpc/"):
                self._send(b'{"error":"Not found"}', "application/json", status=HTTPStatus.NOT_FOUND)
                return
            method = urllib.parse.unquote(parsed.path[len("/api/rpc/") :])
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                params = json.loads(raw.decode("utf-8")) if raw else {}
                result = _dispatch_acpira_panel_rpc(resolved_ws, method, params if isinstance(params, dict) else {})
                payload = json.dumps({"result": sanitize_json_payload(result)}, ensure_ascii=False).encode("utf-8")
                self._send(payload, "application/json; charset=utf-8")
            except Exception as exc:
                payload = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self._send(payload, "application/json; charset=utf-8", status=HTTPStatus.INTERNAL_SERVER_ERROR)

    server = _AcpiraHarnessServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


# ---------------------------------------------------------------------------
# In-Browser Deterministic DOM / Contrast / Overflow / Math / Image Auditors
# ---------------------------------------------------------------------------

DOM_AUDIT_JS = r"""
() => {
  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity || '1') <= 0.01) {
      return false;
    }
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function isSkippedForText(node) {
    let el = node.parentElement;
    while (el) {
      const tag = el.tagName ? el.tagName.toUpperCase() : '';
      if (
        tag === 'SCRIPT' ||
        tag === 'STYLE' ||
        tag === 'NOSCRIPT' ||
        tag === 'ANNOTATION' ||
        tag === 'TEMPLATE'
      ) {
        return true;
      }
      if (el.classList && (el.classList.contains('katex-mathml') || el.classList.contains('sr-only'))) {
        return true;
      }
      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden') return true;
      el = el.parentElement;
    }
    return false;
  }

  // 1. Collect all visible text nodes
  const visibleTexts = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let cur;
  while ((cur = walker.nextNode())) {
    const val = (cur.nodeValue || '').trim();
    if (!val) continue;
    if (isSkippedForText(cur)) continue;
    visibleTexts.push(val);
  }
  const fullVisibleText = visibleTexts.join('\n');

  // 2. Rendered math nodes count (I1)
  const mathNodes = document.querySelectorAll('.katex, math, [data-math-rendered="true"]');

  // 3. Images audit (I2)
  const images = [];
  for (const img of Array.from(document.querySelectorAll('img'))) {
    const style = window.getComputedStyle(img);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const src = img.getAttribute('src') || '';
    images.push({
      src_kind: src.startsWith('data:') ? 'data_uri' : src.startsWith('blob:') ? 'blob' : 'url',
      src_preview: src.startsWith('data:') ? src.slice(0, 48) : src,
      src_len: src.length,
      complete: Boolean(img.complete),
      naturalWidth: img.naturalWidth || 0,
      naturalHeight: img.naturalHeight || 0,
      alt: img.getAttribute('alt') || '',
    });
  }

  // 4. H5Web button deduplication audit (I4)
  const h5Buttons = [];
  for (const el of Array.from(document.querySelectorAll('button, a, [role="button"]'))) {
    if (!isVisible(el)) continue;
    const txt = (el.textContent || '').trim();
    const h5Attr = el.getAttribute('data-h5-file') || el.getAttribute('data-h5web-file') || '';
    if (!/h5web|\.h5\b/i.test(txt) && !h5Attr) continue;
    const studyAncestor = el.closest('[data-study-id], [data-claim-id], .a-card, section, article') || document.body;
    const containerKey =
      studyAncestor.getAttribute('data-study-id') ||
      studyAncestor.getAttribute('data-claim-id') ||
      studyAncestor.getAttribute('data-testid') ||
      (studyAncestor === document.body ? 'page' : 'card-' + Array.from(document.querySelectorAll('.a-card')).indexOf(studyAncestor));
    const fileMatch = (h5Attr || txt).match(/([A-Za-z0-9_./-]+\.h5)/i);
    h5Buttons.push({
      text: txt,
      container: containerKey,
      h5_file: fileMatch ? fileMatch[1] : (h5Attr || 'h5'),
    });
  }

  // 5. Overflow & clipped button audit (I6)
  const vw = document.documentElement.clientWidth;
  const scrollW = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
  const clippedButtons = [];
  for (const btn of Array.from(document.querySelectorAll('button, a.a-btn, [role="button"]'))) {
    if (!isVisible(btn)) continue;
    const rect = btn.getBoundingClientRect();
    // Skip elements inside horizontally scrollable containers or zoomed canvas viewport
    if (btn.closest('.react-flow__viewport, [data-allow-pan="true"]')) continue;
    if (rect.right > vw + 2 || rect.left < -2) {
      clippedButtons.push({
        text: (btn.textContent || '').trim().slice(0, 60),
        left: Math.round(rect.left),
        right: Math.round(rect.right),
        viewportWidth: vw,
        reason: 'outside_viewport',
      });
    } else if (btn.scrollWidth > btn.clientWidth + 3) {
      const style = window.getComputedStyle(btn);
      if (style.overflowX === 'hidden' || style.textOverflow === 'clip') {
        clippedButtons.push({
          text: (btn.textContent || '').trim().slice(0, 60),
          scrollWidth: btn.scrollWidth,
          clientWidth: btn.clientWidth,
          reason: 'text_clipped_in_button',
        });
      }
    }
  }

  // 6. Heatmap cell WCAG contrast audit (I5)
  function parseRgba(str) {
    const m = (str || '').match(/rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*[,/]\s*([\d.]+))?\s*\)/i);
    if (!m) return null;
    return [parseFloat(m[1]), parseFloat(m[2]), parseFloat(m[3]), m[4] === undefined ? 1 : parseFloat(m[4])];
  }
  function blend(fg, bg) {
    const a = fg[3];
    return [
      fg[0] * a + bg[0] * (1 - a),
      fg[1] * a + bg[1] * (1 - a),
      fg[2] * a + bg[2] * (1 - a),
      1,
    ];
  }
  function effectiveBg(el) {
    const layers = [];
    let node = el;
    while (node && node.nodeType === 1) {
      const c = parseRgba(window.getComputedStyle(node).backgroundColor);
      if (c && c[3] > 0) layers.push(c);
      node = node.parentElement;
    }
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    let acc = isLight ? [250, 250, 249, 1] : [24, 24, 27, 1];
    for (let i = layers.length - 1; i >= 0; i--) {
      acc = blend(layers[i], acc);
    }
    return acc;
  }
  function relLum(rgb) {
    const c = rgb.slice(0, 3).map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }
  function contrastRatio(fg, bg) {
    const l1 = relLum(fg);
    const l2 = relLum(bg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  const heatmapSelector = '[data-heatmap-cell], .heatmap-cell, [data-heatmap] td, [data-testid*="heatmap"] td';
  let hmCells = Array.from(document.querySelectorAll(heatmapSelector)).filter(isVisible);
  if (hmCells.length === 0) {
    // Fallback: detect colored numeric table cells inside any heatmap table
    for (const td of Array.from(document.querySelectorAll('table td'))) {
      if (!isVisible(td)) continue;
      const bg = parseRgba(window.getComputedStyle(td).backgroundColor);
      const txt = (td.textContent || '').trim();
      if (bg && bg[3] > 0.2 && /^-?\d+(?:\.\d+)?/.test(txt)) {
        // Ignore neutral grey surfaces where R==G==B
        if (Math.abs(bg[0] - bg[1]) > 8 || Math.abs(bg[1] - bg[2]) > 8) {
          hmCells.push(td);
        }
      }
    }
  }

  const heatmapContrasts = [];
  for (const cell of hmCells) {
    const txt = (cell.textContent || '').trim();
    if (!txt || txt === '—' || txt === '-') continue;
    const fgRaw = parseRgba(window.getComputedStyle(cell).color);
    if (!fgRaw) continue;
    const bg = effectiveBg(cell);
    const fg = fgRaw[3] < 1 ? blend(fgRaw, bg) : fgRaw;
    const ratio = contrastRatio(fg, bg);
    heatmapContrasts.push({
      text: txt.slice(0, 24),
      ratio: Math.round(ratio * 100) / 100,
      color: window.getComputedStyle(cell).color,
      backgroundColor: `rgb(${Math.round(bg[0])}, ${Math.round(bg[1])}, ${Math.round(bg[2])})`,
    });
  }

  return {
    visibleTexts,
    fullVisibleText,
    mathCount: mathNodes.length,
    images,
    h5Buttons,
    viewportWidth: vw,
    scrollWidth: scrollW,
    clippedButtons,
    heatmapContrasts,
    cspViolations: Array.isArray(window.__cspViolations) ? window.__cspViolations : [],
  };
}
"""


def _find_raw_latex_leaks(visible_texts: list[str]) -> list[str]:
    """Return any visible strings containing unrendered paired or unclosed/truncated LaTeX math."""
    leaks: list[str] = []
    block_re = re.compile(r"\$\$[^$]{2,300}\$\$")
    inline_re = re.compile(r"(?<!\\)\$([^$\n]{1,140})(?<!\\)\$")
    unclosed_re = re.compile(
        r"(?<!\\)\$\s*(?:\\[A-Za-z]+|[A-Za-z0-9|][_^][{A-Za-z0-9\\])[^$\n]{0,120}"
    )
    bare_macro_re = re.compile(
        r"\\(?:Phi|varphi|phi|chi|Omega|omega|Delta|mathrm|text|langle|rangle|hat|frac)\b"
    )
    math_hint_re = re.compile(
        r"(\\[A-Za-z]+|[_^{}=|<>]|\\langle|\\rangle|^[A-Za-z](?:_[A-Za-z0-9{}]+|\^[A-Za-z0-9{}]+)$)"
    )
    for snippet in visible_texts:
        for m in block_re.finditer(snippet):
            leaks.append(m.group(0)[:100])
        stripped = block_re.sub(" ", snippet)
        matched_spans: list[tuple[int, int]] = []
        for m in inline_re.finditer(stripped):
            inner = m.group(1).strip()
            if re.fullmatch(r"\d+(?:[.,]\d+)?\s*[kKmMbB]?", inner):
                continue
            if math_hint_re.search(inner):
                leaks.append(m.group(0)[:100])
                matched_spans.append((m.start(), m.end()))
        # Check residual text for unclosed/truncated `$...` (e.g. `$\Phi_{\mathrm{e...`) or bare LaTeX macros
        remainder = inline_re.sub(" ", stripped)
        for m in unclosed_re.finditer(remainder):
            leaks.append(m.group(0)[:100])
        remainder_after_unclosed = unclosed_re.sub(" ", remainder)
        for m in bare_macro_re.finditer(remainder_after_unclosed):
            start = max(0, m.start() - 12)
            end = min(len(remainder_after_unclosed), m.end() + 24)
            leaks.append(remainder_after_unclosed[start:end].strip()[:100])
    return leaks


def _check_mid_word_truncation(visible_texts: list[str], fixture_name: str) -> list[str]:
    """Detect mid-word truncation without ellipsis on the >95-char unwrapped study intent."""
    full_intent = UNWRAPPED_INTENT_PREFIXES.get(fixture_name, "")
    if not full_intent:
        return []
    lead = " ".join(full_intent.split()[:3])  # e.g. "Evaluate heavy-fluxonium half-flux"
    issues: list[str] = []
    for txt in visible_texts:
        if not txt.startswith(lead):
            continue
        if len(txt) >= len(full_intent):
            continue
        # Text was shortened: MUST end with `…` or `...` AND cut cleanly at a word boundary
        if not (txt.endswith("…") or txt.endswith("...")):
            issues.append(f"Truncated title missing ellipsis: {txt!r}")
            continue
        stem = txt[:-1] if txt.endswith("…") else txt[:-3]
        stem = stem.rstrip()
        if full_intent.startswith(stem) and len(stem) < len(full_intent):
            next_ch = full_intent[len(stem)]
            if next_ch not in (" ", ",", ".", ";", ":", ")", "—", "-"):
                issues.append(f"Mid-word truncation before ellipsis: {txt!r}")
    return issues


def _measure_map_tier_metrics(page: Page) -> dict[str, Any]:
    """Measure rendered on-screen font sizes, card overlaps, and KaTeX ellipsis clipping in the Knowledge Map."""
    return dict(
        page.evaluate(
            """() => {
                const vpEl = document.querySelector('.react-flow__viewport');
                let scale = 1;
                if (vpEl) {
                    const m = /scale\\(([-\\d.]+)\\)/.exec(window.getComputedStyle(vpEl).transform || vpEl.style.transform || '');
                    if (m) {
                        scale = parseFloat(m[1]) || 1;
                    } else {
                        const mat = /matrix\\(([-\\d.]+),/.exec(window.getComputedStyle(vpEl).transform || '');
                        if (mat) scale = parseFloat(mat[1]) || 1;
                    }
                }
                const median = (vals) => {
                    if (!vals.length) return null;
                    const s = [...vals].sort((a, b) => a - b);
                    return Math.round(s[Math.floor(s.length / 2)] * 100) / 100;
                };
                const fontSizes = (selector) => {
                    const out = [];
                    for (const el of document.querySelectorAll(selector)) {
                        const st = window.getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden') continue;
                        const r = el.getBoundingClientRect();
                        if (r.width <= 0 || r.height <= 0) continue;
                        const px = parseFloat(st.fontSize || '0');
                        if (px > 0) out.push(px * scale);
                    }
                    return out;
                };
                const cards = Array.from(document.querySelectorAll('.wb-claim-card')).map((el) => {
                    const r = el.getBoundingClientRect();
                    return { id: el.getAttribute('data-claim-id') || '', x1: r.left, y1: r.top, x2: r.right, y2: r.bottom };
                }).filter((c) => (c.x2 - c.x1) > 0 && (c.y2 - c.y1) > 0);
                const overlaps = [];
                for (let i = 0; i < cards.length; i++) {
                    for (let j = i + 1; j < cards.length; j++) {
                        const a = cards[i];
                        const b = cards[j];
                        const ox = Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1);
                        const oy = Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1);
                        if (ox > 3 && oy > 3) {
                            overlaps.push({ a: a.id, b: b.id, ox: Math.round(ox), oy: Math.round(oy) });
                        }
                    }
                }
                const katexEllipsisClips = [];
                for (const card of document.querySelectorAll('.wb-claim-card')) {
                    const cid = card.getAttribute('data-claim-id') || '';
                    for (const k of card.querySelectorAll('.katex, [data-math-rendered="true"]')) {
                        let cur = k;
                        while (cur && cur !== card) {
                            const st = window.getComputedStyle(cur);
                            if (
                                st.textOverflow === 'ellipsis' &&
                                st.whiteSpace === 'nowrap' &&
                                cur.scrollWidth > cur.clientWidth + 1
                            ) {
                                katexEllipsisClips.push({
                                    claimId: cid,
                                    className: cur.className || '',
                                    scrollWidth: cur.scrollWidth,
                                    clientWidth: cur.clientWidth,
                                });
                                break;
                            }
                            cur = cur.parentElement;
                        }
                    }
                }
                return {
                    scale: Math.round(scale * 1000) / 1000,
                    tier:
                        (document.querySelector('[data-view-mode]') || {}).getAttribute?.('data-view-mode') ||
                        (document.querySelector('[data-zoom-tier]') || {}).getAttribute?.('data-zoom-tier') ||
                        '',
                    topicPx: median(fontSizes('.wb-topic-title')),
                    titlePx: median(fontSizes('.wb-claim-title, .wb-micro-title')),
                    bodyPx: median(fontSizes('.wb-claim-micro-text, .wb-claim-micro-body')),
                    cardCount: cards.length,
                    overlaps,
                    katexEllipsisClips,
                };
            }"""
        )
    )


def _run_axe_audit(target: Page | Frame, axe_js: str) -> list[dict[str, Any]]:
    """Inject offline `axe-core` and return all `critical`/`serious` WCAG violations."""
    has_axe = bool(target.evaluate("() => typeof window.axe !== 'undefined'"))
    if not has_axe:
        target.add_script_tag(content=axe_js)
    raw = target.evaluate(
        """async () => {
            const res = await window.axe.run(document, {
                runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa'] }
            });
            return res.violations
                .filter(v => v.impact === 'critical' || v.impact === 'serious')
                .map(v => ({
                    id: v.id,
                    impact: v.impact,
                    help: v.help,
                    nodes: v.nodes.slice(0, 3).map(n => ({
                        target: n.target,
                        failureSummary: n.failureSummary,
                    })),
                }));
        }"""
    )
    return list(raw) if isinstance(raw, list) else []


def _evaluate_dom_invariants(
    *,
    surface: str,
    theme: str,
    fixture_name: str,
    audit: dict[str, Any],
    axe_violations: list[dict[str, Any]],
    console_errors: list[str],
    page_errors: list[str],
    failed_requests: list[str],
    invariants: dict[str, InvariantBucket],
    expect_math: bool = True,
    expect_images: bool = True,
    expect_high_dpi_url_bytes: int | None = None,
) -> dict[str, Any]:
    """Score I1–I6 deterministically from one surface DOM snapshot + axe output."""
    visible_texts: list[str] = audit["visibleTexts"]
    full_text: str = audit["fullVisibleText"]

    # I1: Zero Raw LaTeX Leaks + rendered math nodes present
    raw_leaks = _find_raw_latex_leaks(visible_texts)
    if raw_leaks:
        invariants["I1"].fail(surface, theme, f"Unrendered LaTeX leaked ({len(raw_leaks)} hit(s))", raw_leaks[:5])
    else:
        invariants["I1"].ok()

    math_count = int(audit.get("mathCount", 0))
    if expect_math:
        if math_count > 0:
            invariants["I1"].ok()
        else:
            invariants["I1"].fail(
                surface,
                theme,
                "Expected rendered math DOM nodes (.katex / <math> / [data-math-rendered='true']), found 0",
            )

    # I2: Zero Dropped Plots
    images: list[dict[str, Any]] = audit.get("images", [])
    broken = [img for img in images if not (img.get("complete") and int(img.get("naturalWidth", 0)) > 0)]
    if broken:
        invariants["I2"].fail(surface, theme, f"{len(broken)} broken <img> element(s)", broken[:3])
    else:
        invariants["I2"].ok()

    if expect_images:
        if len(images) > 0:
            invariants["I2"].ok()
        else:
            invariants["I2"].fail(surface, theme, "Expected at least 1 rendered study/claim plot <img>, found 0")

    if expect_high_dpi_url_bytes is not None:
        if expect_high_dpi_url_bytes > MIN_HIGH_DPI_BYTES:
            invariants["I2"].ok()
        else:
            invariants["I2"].fail(
                surface,
                theme,
                f"Expected full-DPI plot > {MIN_HIGH_DPI_BYTES} bytes, got {expect_high_dpi_url_bytes}",
            )

    # I3: Zero Raw Keys / Plumbing Jargon / Grammar / Truncation
    jargon_hits: list[dict[str, str]] = []
    for kind, pattern in FORBIDDEN_RAW_KEY_PATTERNS:
        m = re.search(pattern, full_text)
        if m:
            jargon_hits.append({"kind": kind, "match": m.group(0)})
    trunc_issues = _check_mid_word_truncation(visible_texts, fixture_name)
    for ti in trunc_issues:
        jargon_hits.append({"kind": "mid_word_truncation", "match": ti})

    if jargon_hits:
        invariants["I3"].fail(surface, theme, f"{len(jargon_hits)} forbidden key/jargon/grammar leak(s)", jargon_hits[:8])
    else:
        invariants["I3"].ok()

    # I4: Zero Duplicate H5Web Buttons (at most 1 per unique .h5 file per study container)
    h5_buttons: list[dict[str, str]] = audit.get("h5Buttons", [])
    counts_by_container_file: dict[tuple[str, str], int] = {}
    for btn in h5_buttons:
        key = (btn["container"], btn["h5_file"].lower())
        counts_by_container_file[key] = counts_by_container_file.get(key, 0) + 1
    dups = {f"{c}:{f}": n for (c, f), n in counts_by_container_file.items() if n > 1}
    if dups:
        invariants["I4"].fail(surface, theme, "Duplicate H5Web buttons for same .h5 file", dups)
    else:
        invariants["I4"].ok()

    # I5: Contrast & Accessibility (axe-core + heatmap cell WCAG >= 4.5:1)
    if axe_violations:
        invariants["I5"].fail(
            surface,
            theme,
            f"{len(axe_violations)} critical/serious axe-core violation(s)",
            axe_violations[:5],
        )
    else:
        invariants["I5"].ok()

    hm_cells: list[dict[str, Any]] = audit.get("heatmapContrasts", [])
    low_contrast_cells = [c for c in hm_cells if float(c.get("ratio", 0.0)) < 4.5]
    if low_contrast_cells:
        invariants["I5"].fail(
            surface,
            theme,
            f"{len(low_contrast_cells)} heatmap cell(s) below WCAG AA 4.5:1 contrast",
            low_contrast_cells[:5],
        )
    elif hm_cells:
        invariants["I5"].ok()

    # I6: Zero Overflow / Clipping / Console / Page / Network / CSP Errors
    vw = int(audit.get("viewportWidth", 0))
    sw = int(audit.get("scrollWidth", 0))
    if sw > vw + 1:
        invariants["I6"].fail(surface, theme, f"Horizontal overflow: scrollWidth={sw} > clientWidth={vw}")
    else:
        invariants["I6"].ok()

    clipped = audit.get("clippedButtons", [])
    if clipped:
        invariants["I6"].fail(surface, theme, f"{len(clipped)} clipped button(s)", clipped[:5])
    else:
        invariants["I6"].ok()

    csp_violations = audit.get("cspViolations", [])
    if csp_violations:
        invariants["I6"].fail(surface, theme, f"{len(csp_violations)} CSP violation(s)", csp_violations[:5])
    else:
        invariants["I6"].ok()

    if console_errors or page_errors or failed_requests:
        invariants["I6"].fail(
            surface,
            theme,
            "Runtime console/page/network errors detected",
            {
                "console_errors": console_errors[:5],
                "page_errors": page_errors[:5],
                "failed_requests": failed_requests[:5],
            },
        )
    else:
        invariants["I6"].ok()

    return {
        "surface": surface,
        "theme": theme,
        "math_nodes": math_count,
        "raw_latex_leaks": len(raw_leaks),
        "images_count": len(images),
        "broken_images": len(broken),
        "jargon_hits": len(jargon_hits),
        "h5_buttons_count": len(h5_buttons),
        "axe_violations": len(axe_violations),
        "heatmap_cells_checked": len(hm_cells),
        "heatmap_min_contrast": min((float(c["ratio"]) for c in hm_cells), default=None),
        "viewport_width": vw,
        "scroll_width": sw,
        "clipped_buttons": len(clipped),
        "csp_violations": len(csp_violations),
        "console_errors": len(console_errors),
        "page_errors": len(page_errors),
        "failed_requests": len(failed_requests),
    }


def _check_idle_quest_hidden(frame_or_page: Page | Frame) -> tuple[bool, str]:
    """Verify idle Quest workspace renders zero active Quest job strip / dead cluster banner."""
    text = str(frame_or_page.evaluate("() => document.body ? document.body.innerText : ''") or "")
    # An idle cluster MUST hide active Quest job strips and never show 'Quest (quest)', '0 running', or job IDs
    bad_patterns = [
        r"\bfluxonium_ncut_sweep\b",
        r"\btransmon_purcell_sweep\b",
        r"\b4829104\b",
        r"\b4829210\b",
        r"Quest\s*\(quest\)",
        r"\b0\s+running\b",
        r"\bNo active jobs\b",
    ]
    for pat in bad_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return False, f"Idle cluster leaked dead Quest chrome: {m.group(0)!r}"
    # Also verify no element explicitly marked as active Quest strip is visible
    visible_strip = bool(
        frame_or_page.evaluate(
            """() => {
                const els = document.querySelectorAll('[data-quest-strip], [data-active-jobs-strip], [data-testid="quest-strip"]');
                return Array.from(els).some(el => {
                    const st = window.getComputedStyle(el);
                    return st.display !== 'none' && st.visibility !== 'hidden' && el.getBoundingClientRect().height > 0;
                });
            }"""
        )
    )
    if visible_strip:
        return False, "Active Quest jobs strip remained visible in idle workspace"
    return True, "Idle Quest strip cleanly hidden"


def _click_first_matching(
    target: Page | Frame,
    selectors: list[str],
    *,
    timeout_ms: int = 2500,
) -> bool:
    """Click the first visible locator matching any selector in `selectors`."""
    for sel in selectors:
        loc = target.locator(sel).first
        try:
            if loc.is_visible(timeout=timeout_ms):
                loc.click(timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


def _attach_page_monitors(
    page: Page,
) -> tuple[list[str], list[str], list[str]]:
    """Attach typed console/pageerror/response listeners and intercept `/favicon.ico`."""
    console_errs: list[str] = []
    page_errs: list[str] = []
    failed_reqs: list[str] = []

    def _on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            console_errs.append(msg.text)

    def _on_pageerror(err: Error) -> None:
        page_errs.append(str(err))

    def _on_response(resp: Response) -> None:
        if resp.status >= 400:
            failed_reqs.append(f"{resp.status} {resp.url}")

    page.route("**/favicon.ico", lambda route: route.fulfill(status=204, body=b""))
    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    page.on("response", _on_response)
    return console_errs, page_errs, failed_reqs


# ---------------------------------------------------------------------------
# Main Hillclimb Runner
# ---------------------------------------------------------------------------


def run_ui_hillclimb(
    *,
    fixture: str = "fluxonium",
    out_dir: Path,
    themes: tuple[str, ...] = ("dark", "light"),
) -> dict[str, Any]:
    """Execute the complete Layer-1/2 Playwright + local Chrome + `axe-core` UI evaluation."""
    if not AXE_PATH.is_file():
        raise FileNotFoundError(f"Offline axe-core bundle missing at {AXE_PATH}")
    axe_js = AXE_PATH.read_text(encoding="utf-8")

    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    screenshots_dir = out_dir / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    invariants: dict[str, InvariantBucket] = {
        "I1": InvariantBucket("I1", "Zero Raw LaTeX Leaks"),
        "I2": InvariantBucket("I2", "Zero Dropped Plots"),
        "I3": InvariantBucket("I3", "Zero Raw Physics Keys / Plumbing Jargon / Grammar / Truncation"),
        "I4": InvariantBucket("I4", "Zero Duplicate H5Web Action Affordances"),
        "I5": InvariantBucket("I5", "Strict Contrast & Accessibility (axe-core + Heatmap WCAG AA)"),
        "I6": InvariantBucket("I6", "Zero Overflow, Clipping, Console, Page, or CSP Errors"),
        "I7": InvariantBucket("I7", "Interactive Cognitive Walkthroughs"),
    }

    surface_metrics: list[dict[str, Any]] = []
    screenshots: list[str] = []

    with tempfile.TemporaryDirectory(prefix=f"phys-ui-eval-{fixture}-") as td:
        tmp_root = Path(td)
        active_ws = tmp_root / "active_workspace"
        idle_ws = tmp_root / "idle_workspace"

        if fixture == "fluxonium":
            fixture_info = build_fluxonium_adversarial_fixture(active_ws, idle_cluster=False)
            build_fluxonium_adversarial_fixture(idle_ws, idle_cluster=True)
            sample_fig_rel = "figs/fluxonium_spectrum.png"
        elif fixture == "transmon":
            fixture_info = build_transmon_heldout_fixture(active_ws, idle_cluster=False)
            build_transmon_heldout_fixture(idle_ws, idle_cluster=True)
            sample_fig_rel = "figs/transmon_dispersive_chi.png"
        else:
            raise ValueError(f"Unknown fixture: {fixture!r} (expected 'fluxonium' or 'transmon')")

        # Bundle Acpira panels once
        compute_tsx = resolve_acpira_panel_tsx("compute")
        knowledge_tsx = resolve_acpira_panel_tsx("knowledge")
        acpira_bundles = {
            "compute": bundle_acpira_panel_js(compute_tsx),
            "knowledge": bundle_acpira_panel_js(knowledge_tsx),
        }

        # Start local servers:
        # 1) Active Acpira CSP iframe harness
        # 2) Idle Acpira CSP iframe harness (for idle-Quest hiding check)
        # 3) Active ViewServer (1440x900 full-width Workbench)
        # 4) Idle ViewServer (for idle-Quest hiding check on Compute Matrix)
        acpira_srv, acpira_url = start_acpira_panel_server(active_ws, acpira_bundles)
        acpira_idle_srv, acpira_idle_url = start_acpira_panel_server(idle_ws, acpira_bundles)
        view_srv = create_view_server(active_ws, host="127.0.0.1", port=0)
        view_port = view_srv.server_address[1]
        view_url = f"http://127.0.0.1:{view_port}"
        view_thread = threading.Thread(target=view_srv.serve_forever, daemon=True)
        view_thread.start()

        view_idle_srv = create_view_server(idle_ws, host="127.0.0.1", port=0)
        view_idle_port = view_idle_srv.server_address[1]
        view_idle_url = f"http://127.0.0.1:{view_idle_port}"
        view_idle_thread = threading.Thread(target=view_idle_srv.serve_forever, daemon=True)
        view_idle_thread.start()

        try:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if CHROME_BINARY.is_file():
                launch_kwargs["executable_path"] = str(CHROME_BINARY)

            with sync_playwright() as p:
                browser = p.chromium.launch(**launch_kwargs)
                try:
                    # ==============================================================
                    # SURFACE A: Acpira 320×820 Panels (Compute & Knowledge, Exact CSP)
                    # ==============================================================
                    for theme in themes:
                        for panel_name in ("compute", "knowledge"):
                            ctx = browser.new_context(viewport={"width": 320, "height": 820})
                            page = ctx.new_page()
                            console_errs, page_errs, failed_reqs = _attach_page_monitors(page)

                            page.goto(f"{acpira_url}/host?panel={panel_name}&theme={theme}", wait_until="networkidle")
                            page.wait_for_timeout(800)

                            iframe_el = page.locator("#acpira-panel").element_handle()
                            assert iframe_el is not None
                            frame = iframe_el.content_frame()
                            assert frame is not None

                            # Wait for panel content to finish loading RPCs
                            frame.wait_for_timeout(500)

                            shot_path = screenshots_dir / f"acpira_{panel_name}_{theme}.png"
                            page.screenshot(path=str(shot_path), full_page=False)
                            screenshots.append(str(shot_path))

                            audit = frame.evaluate(DOM_AUDIT_JS)
                            host_csp = page.evaluate("() => window.__hostCspViolations || []")
                            if host_csp:
                                audit["cspViolations"] = list(audit.get("cspViolations", [])) + list(host_csp)

                            axe_v = _run_axe_audit(frame, axe_js)

                            # Slimmed 320 px Acpira panels omit base64 thumbnails (full plots audited on 1440 px Workbench)
                            metrics = _evaluate_dom_invariants(
                                surface=f"acpira_{panel_name}",
                                theme=theme,
                                fixture_name=fixture,
                                audit=audit,
                                axe_violations=axe_v,
                                console_errors=console_errs,
                                page_errors=page_errs,
                                failed_requests=failed_reqs,
                                invariants=invariants,
                                expect_math=True,
                                expect_images=False,
                            )
                            surface_metrics.append(metrics)

                            # I7 Interactive Walkthrough on Acpira 320 px Compute panel (dark)
                            if theme == "dark" and panel_name == "compute":
                                study_row_ok = _click_first_matching(
                                    frame,
                                    [
                                        "[data-study-card] button",
                                        "[data-study-card]",
                                    ],
                                )
                                frame.wait_for_timeout(250)
                                open_wb_ok = _click_first_matching(
                                    frame,
                                    [
                                        "button[aria-label='Open Compute Matrix']",
                                        "button:has-text('Open Compute Matrix')",
                                    ],
                                )
                                frame.wait_for_timeout(250)
                                if study_row_ok and open_wb_ok and not console_errs and not failed_reqs:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "acpira_compute",
                                        theme,
                                        "320px Compute panel study row or Open Compute Matrix jump failed",
                                        {"study_row_ok": study_row_ok, "open_wb_ok": open_wb_ok},
                                    )

                            # I7 Interactive Walkthrough on Acpira 320 px Knowledge panel (dark)
                            if theme == "dark" and panel_name == "knowledge":
                                review_ok = _click_first_matching(
                                    frame,
                                    [
                                        "[data-attention-proposals='true'] button:has-text('Review')",
                                    ],
                                )
                                frame.wait_for_timeout(250)
                                hide_ok = _click_first_matching(
                                    frame,
                                    [
                                        "[data-attention-proposals='true'] button:has-text('Hide')",
                                    ],
                                )
                                frame.wait_for_timeout(200)
                                if review_ok and hide_ok:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "acpira_knowledge",
                                        theme,
                                        "320px Knowledge panel Attention Queue Review/Hide toggle failed",
                                        {"review_ok": review_ok, "hide_ok": hide_ok},
                                    )

                            ctx.close()

                    # I7 Idle-Quest Hiding Verification on Acpira 320 px Compute panel
                    idle_ctx = browser.new_context(viewport={"width": 320, "height": 820})
                    idle_page = idle_ctx.new_page()
                    idle_page.goto(f"{acpira_idle_url}/host?panel=compute&theme=dark", wait_until="networkidle")
                    idle_page.wait_for_timeout(700)
                    idle_iframe = idle_page.locator("#acpira-panel").element_handle()
                    assert idle_iframe is not None
                    idle_frame = idle_iframe.content_frame()
                    assert idle_frame is not None
                    idle_shot = screenshots_dir / "acpira_compute_idle_dark.png"
                    idle_page.screenshot(path=str(idle_shot))
                    screenshots.append(str(idle_shot))
                    idle_ok, idle_msg = _check_idle_quest_hidden(idle_frame)
                    if idle_ok:
                        invariants["I7"].ok()
                    else:
                        invariants["I7"].fail("acpira_compute_idle", "dark", idle_msg)
                    idle_ctx.close()

                    # ==============================================================
                    # SURFACE B: Full-Width Visual Workbench (1440×900, Dark & Light)
                    # ==============================================================
                    # Probe /api/file full-DPI serving once via browser request context
                    api_file_bytes: int | None = None
                    probe_ctx = browser.new_context()
                    try:
                        resp = probe_ctx.request.get(
                            f"{view_url}/api/file?path={urllib.parse.quote(sample_fig_rel)}"
                        )
                        api_file_bytes = len(resp.body()) if resp.status == 200 else 0
                    finally:
                        probe_ctx.close()

                    font_scale_metrics: dict[str, Any] = {}
                    for theme in themes:
                        # --- B1: Knowledge Map (Sections / Compact / Detailed + Focus-Cone + Side Inspector) ---
                        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                        page = ctx.new_page()
                        console_errs, page_errs, failed_reqs = _attach_page_monitors(page)

                        page.add_init_script(f"localStorage.setItem('lemmata-view-theme', {json.dumps(theme)});")
                        page.goto(f"{view_url}/?tab=knowledge&theme={theme}", wait_until="networkidle")
                        page.wait_for_timeout(1000)
                        cur_theme = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
                        if cur_theme != theme:
                            _click_first_matching(
                                page,
                                [
                                    "button[aria-label*='theme' i]",
                                    "button:has-text('Light')",
                                    "button:has-text('Dark')",
                                ],
                                timeout_ms=1000,
                            )
                            page.wait_for_timeout(300)

                        compact_shot = screenshots_dir / f"workbench_knowledge_compact_{theme}.png"
                        page.screenshot(path=str(compact_shot))
                        screenshots.append(str(compact_shot))

                        compact_metrics = _measure_map_tier_metrics(page)
                        if theme == "dark":
                            font_scale_metrics["compact"] = compact_metrics
                        if compact_metrics["overlaps"]:
                            invariants["I6"].fail(
                                "workbench_knowledge_compact",
                                theme,
                                f"{len(compact_metrics['overlaps'])} overlapping claim card(s) in Compact",
                                compact_metrics["overlaps"][:4],
                            )
                        else:
                            invariants["I6"].ok()

                        kg_audit = page.evaluate(DOM_AUDIT_JS)
                        kg_axe = _run_axe_audit(page, axe_js)
                        surface_metrics.append(
                            _evaluate_dom_invariants(
                                surface="workbench_knowledge_map",
                                theme=theme,
                                fixture_name=fixture,
                                audit=kg_audit,
                                axe_violations=kg_axe,
                                console_errors=console_errs,
                                page_errors=page_errs,
                                failed_requests=failed_reqs,
                                invariants=invariants,
                                expect_math=True,
                                expect_images=False,  # Compact map keeps plots in Detailed cards & Side Inspector
                                expect_high_dpi_url_bytes=api_file_bytes,
                            )
                        )

                        # I7 Walkthrough: Simplified View Modes (Sections -> Detailed -> Compact) with full Detailed DOM + screenshot audit
                        seen_modes: set[str] = set()
                        initial_mode = page.evaluate(
                            "() => (document.querySelector('[data-view-mode]') || {}).getAttribute?.('data-view-mode') || ''"
                        )
                        if initial_mode:
                            seen_modes.add(str(initial_mode))

                        sections_metrics: dict[str, Any] | None = None
                        detailed_metrics: dict[str, Any] | None = None

                        for mode_name in ("sections", "detailed", "compact"):
                            clicked = _click_first_matching(
                                page,
                                [
                                    f"button[data-view-action='{mode_name}']",
                                    f"button:has-text('{mode_name.capitalize()}')",
                                ],
                                timeout_ms=1500,
                            )
                            if clicked:
                                page.wait_for_timeout(550)
                                m_val = page.evaluate(
                                    "() => (document.querySelector('[data-view-mode]') || {}).getAttribute?.('data-view-mode') || ''"
                                )
                                if m_val:
                                    seen_modes.add(str(m_val))
                                if mode_name == "sections":
                                    if theme == "dark":
                                        sections_metrics = _measure_map_tier_metrics(page)
                                        font_scale_metrics["sections"] = sections_metrics
                                        sections_shot = screenshots_dir / "workbench_knowledge_sections_dark.png"
                                        page.screenshot(path=str(sections_shot))
                                        screenshots.append(str(sections_shot))
                                elif mode_name == "detailed":
                                    detailed_shot = screenshots_dir / f"workbench_knowledge_detailed_{theme}.png"
                                    page.screenshot(path=str(detailed_shot))
                                    screenshots.append(str(detailed_shot))

                                    detailed_metrics = _measure_map_tier_metrics(page)
                                    if theme == "dark":
                                        font_scale_metrics["detailed"] = detailed_metrics

                                    detailed_audit = page.evaluate(DOM_AUDIT_JS)
                                    detailed_axe = _run_axe_audit(page, axe_js)
                                    surface_metrics.append(
                                        _evaluate_dom_invariants(
                                            surface="workbench_knowledge_detailed",
                                            theme=theme,
                                            fixture_name=fixture,
                                            audit=detailed_audit,
                                            axe_violations=detailed_axe,
                                            console_errors=console_errs,
                                            page_errors=page_errs,
                                            failed_requests=failed_reqs,
                                            invariants=invariants,
                                            expect_math=True,
                                            expect_images=True,
                                            expect_high_dpi_url_bytes=api_file_bytes,
                                        )
                                    )
                                    if detailed_metrics["overlaps"]:
                                        invariants["I6"].fail(
                                            "workbench_knowledge_detailed",
                                            theme,
                                            f"{len(detailed_metrics['overlaps'])} overlapping claim card(s) in Detailed",
                                            detailed_metrics["overlaps"][:4],
                                        )
                                    else:
                                        invariants["I6"].ok()

                                    if detailed_metrics["katexEllipsisClips"]:
                                        invariants["I6"].fail(
                                            "workbench_knowledge_detailed",
                                            theme,
                                            f"CSS nowrap ellipsis clipped KaTeX in {len(detailed_metrics['katexEllipsisClips'])} Detailed card(s)",
                                            detailed_metrics["katexEllipsisClips"][:4],
                                        )
                                    else:
                                        invariants["I6"].ok()

                                    if page.locator(".wb-regime-chip").count() == 0:
                                        invariants["I7"].ok()
                                    else:
                                        invariants["I7"].fail(
                                            "workbench_knowledge_detailed",
                                            theme,
                                            "Removed regime chips still rendered on canvas claim cards",
                                        )

                        if theme == "dark":
                            if {"sections", "compact", "detailed"}.issubset(seen_modes):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_map",
                                    theme,
                                    f"View modes incomplete (seen={sorted(seen_modes)}, expected sections/compact/detailed)",
                                )

                            # Verify legible section headers & detailed card title > body font hierarchy
                            sections_topic = (sections_metrics or {}).get("topicPx")
                            detailed_title = (detailed_metrics or {}).get("titlePx")
                            detailed_body = (detailed_metrics or {}).get("bodyPx")
                            if (
                                isinstance(sections_topic, (int, float))
                                and isinstance(detailed_title, (int, float))
                                and isinstance(detailed_body, (int, float))
                                and sections_topic >= 12.0
                                and detailed_title > detailed_body
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_font_scale",
                                    theme,
                                    "Knowledge Map typography hierarchy below threshold (require sectionsTopic>=12px, detailedTitle>detailedBody)",
                                    {
                                        "sections_topic_px": sections_topic,
                                        "detailed_title_px": detailed_title,
                                        "detailed_body_px": detailed_body,
                                    },
                                )

                            # Peripheral chrome: Minimap off by default; Legend behind ? popover
                            legend_closed_default = page.locator('[data-testid="map-legend"]').count() == 0
                            minimap_closed_default = page.locator(".wb-minimap").count() == 0
                            legend_opened = _click_first_matching(
                                page, ["button[aria-label='Map legend']"], timeout_ms=1200
                            )
                            page.wait_for_timeout(200)
                            legend_visible_after = page.locator('[data-testid="map-legend"]').is_visible()
                            _click_first_matching(page, ["button[aria-label='Hide legend']"], timeout_ms=1200)
                            page.wait_for_timeout(200)
                            if (
                                legend_closed_default
                                and minimap_closed_default
                                and legend_opened
                                and legend_visible_after
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_chrome",
                                    theme,
                                    "Peripheral chrome check failed (expected Minimap off & Legend behind ? popover)",
                                    {
                                        "legend_closed_default": legend_closed_default,
                                        "minimap_closed_default": minimap_closed_default,
                                        "legend_opened": legend_opened,
                                        "legend_visible_after": legend_visible_after,
                                    },
                                )

                            graph_payload = WorkbenchService(active_ws).get_knowledge_graph()
                            all_nodes = graph_payload.get("nodes", [])
                            expected_all = len(all_nodes)
                            expected_active = sum(
                                1
                                for n in all_nodes
                                if str(n.get("priority") or "supporting").lower() in {"core", "supporting"}
                            )
                            expected_core = sum(
                                1
                                for n in all_nodes
                                if str(n.get("priority") or "supporting").lower() == "core"
                            )
                            expected_archived = sum(
                                1
                                for n in all_nodes
                                if str(n.get("priority") or "supporting").lower() == "archived"
                            )
                            retired_scope_btns = (
                                page.locator("button.wb-scope-btn:has-text('Core Spine')").count()
                                + page.locator("button.wb-scope-btn:has-text('Core + Supporting')").count()
                            )
                            if retired_scope_btns == 0:
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_priority_scope",
                                    theme,
                                    f"Retired priority buttons still rendered ({retired_scope_btns} found)",
                                )

                            idle_edge_state = page.evaluate(
                                """() => ({
                                    crossPaths: document.querySelectorAll('.wb-edge-cross-claim').length,
                                    bundlePaths: document.querySelectorAll('.wb-edge-meso-bundle').length,
                                    intraPaths: document.querySelectorAll('.wb-edge-intra-claim').length,
                                    bundleLabels: document.querySelectorAll('.wb-edge-label.is-bundle').length,
                                })"""
                            )
                            if (
                                int(idle_edge_state["crossPaths"]) == 0
                                and int(idle_edge_state["bundlePaths"]) > 0
                                and int(idle_edge_state["intraPaths"]) > 0
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_hybrid_edges",
                                    theme,
                                    "Idle Compact view expected 0 cross-claim paths, >0 meso-bundle paths, and >0 intra-claim paths",
                                    idle_edge_state,
                                )

                            # Verify archived hidden by default, Core only toggle, and Show archived (N) toggle
                            core_clicked = _click_first_matching(
                                page,
                                ["button.wb-scope-btn:has-text('Core only')"],
                                timeout_ms=1500,
                            )
                            if core_clicked:
                                page.wait_for_timeout(450)
                                core_metrics = _measure_map_tier_metrics(page)
                                font_scale_metrics["core_only"] = core_metrics
                                core_shot = screenshots_dir / "workbench_knowledge_core_only_dark.png"
                                page.screenshot(path=str(core_shot))
                                screenshots.append(str(core_shot))
                                if core_metrics.get("cardCount") == expected_core and not core_metrics.get("overlaps"):
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "workbench_knowledge_priority_scope",
                                        theme,
                                        f"Core only filter expected {expected_core} non-overlapping cards, got {core_metrics.get('cardCount')} (overlaps={len(core_metrics.get('overlaps', []))})",
                                    )
                                _click_first_matching(
                                    page,
                                    ["button.wb-scope-btn:has-text('Core only')"],
                                    timeout_ms=1500,
                                )
                                page.wait_for_timeout(450)
                                restored_metrics = _measure_map_tier_metrics(page)
                                if restored_metrics.get("cardCount") == expected_active:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "workbench_knowledge_priority_scope",
                                        theme,
                                        f"Untoggling Core only expected {expected_active} active cards, got {restored_metrics.get('cardCount')}",
                                    )
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_priority_scope",
                                    theme,
                                    "Priority 'Core only' toggle button not found",
                                )

                            if expected_archived > 0:
                                arch_clicked = _click_first_matching(
                                    page,
                                    [f"button.wb-scope-btn:has-text('Show archived ({expected_archived})')"],
                                    timeout_ms=1500,
                                )
                                if arch_clicked:
                                    page.wait_for_timeout(450)
                                    arch_metrics = _measure_map_tier_metrics(page)
                                    if arch_metrics.get("cardCount") == expected_all and not arch_metrics.get("overlaps"):
                                        invariants["I7"].ok()
                                    else:
                                        invariants["I7"].fail(
                                            "workbench_knowledge_priority_scope",
                                            theme,
                                            f"Show archived expected {expected_all} non-overlapping cards, got {arch_metrics.get('cardCount')}",
                                        )
                                    _click_first_matching(
                                        page,
                                        [f"button.wb-scope-btn:has-text('Show archived ({expected_archived})')"],
                                        timeout_ms=1500,
                                    )
                                    page.wait_for_timeout(400)
                                else:
                                    invariants["I7"].fail(
                                        "workbench_knowledge_priority_scope",
                                        theme,
                                        f"Show archived ({expected_archived}) toggle button not found",
                                    )

                        target_claim = "C-SPEC-01" if fixture == "fluxonium" else "T-DISP-02"
                        node_clicked = _click_first_matching(
                            page,
                            [
                                f"[data-claim-id='{target_claim}']",
                                f"[data-id='{target_claim}']",
                                ".wb-claim-card",
                                ".react-flow__node-claimCard",
                            ],
                            timeout_ms=2000,
                        )
                        page.wait_for_timeout(500)
                        if node_clicked:
                            insp_shot = screenshots_dir / f"workbench_knowledge_inspector_{theme}.png"
                            page.screenshot(path=str(insp_shot))
                            screenshots.append(str(insp_shot))

                            focus_check = page.evaluate(
                                """() => {
                                    const dimmed = Array.from(document.querySelectorAll('[data-focus-dimmed="true"]'));
                                    const opacities = dimmed.map(el => parseFloat(window.getComputedStyle(el).opacity || '1'));
                                    const imgs = Array.from(document.querySelectorAll('img')).filter(img => {
                                        const st = window.getComputedStyle(img);
                                        return st.display !== 'none' && st.visibility !== 'hidden';
                                    });
                                    const loadedImgs = imgs.filter(i => i.complete && i.naturalWidth > 0).length;
                                    const mathNodes = document.querySelectorAll('.katex, math, [data-math-rendered="true"]').length;
                                    const activeCrossPaths = document.querySelectorAll('.wb-edge-cross-claim.is-focus-active').length;
                                    const idleBundleLabels = document.querySelectorAll('.wb-edge-label.is-bundle').length;
                                    const regimeDl = document.querySelectorAll('[data-testid="claim-inspector"] dl.wb-regime-table').length;
                                    const archiveNote = document.querySelectorAll('[data-testid="claim-inspector"] .wb-archive-note').length;
                                    return {
                                        dimmedCount: dimmed.length,
                                        minOpacity: opacities.length ? Math.min(...opacities) : null,
                                        loadedImgs,
                                        mathNodes,
                                        activeCrossPaths,
                                        idleBundleLabels,
                                        regimeDl,
                                        archiveNote,
                                    };
                                }"""
                            )
                            if (
                                int(focus_check["dimmedCount"]) > 0
                                and focus_check["minOpacity"] is not None
                                and float(focus_check["minOpacity"]) <= 0.35
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_inspector",
                                    theme,
                                    "Focus-Cone dimming did not dim unrelated nodes to opacity <= 0.35",
                                    focus_check,
                                )
                            if (
                                int(focus_check["activeCrossPaths"]) > 0
                                and int(focus_check["idleBundleLabels"]) == 0
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_hybrid_edges",
                                    theme,
                                    "Focus-Cone selection expected >0 active cross-claim wires and 0 idle bundle pills",
                                    focus_check,
                                )
                            if (
                                int(focus_check["loadedImgs"]) > 0
                                and int(focus_check["mathNodes"]) > 0
                                and int(focus_check["regimeDl"]) == 1
                                and int(focus_check["archiveNote"]) == 0
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_knowledge_inspector",
                                    theme,
                                    "Side Inspector missing loaded full-DPI image, KaTeX math, or Parameter Regime <dl> (or leaked archive note on active claim)",
                                    focus_check,
                                )
                        else:
                            invariants["I7"].fail(
                                "workbench_knowledge_map",
                                theme,
                                "Could not locate/click a claim node to open Side Inspector",
                            )

                        switched_compute = _click_first_matching(
                            page,
                            [
                                "button[data-tab='compute']",
                                "button:has-text('Compute')",
                                "button:has-text('Sweep Matrix')",
                                "button:has-text('Studies')",
                            ],
                            timeout_ms=2000,
                        )
                        if not switched_compute:
                            page.goto(f"{view_url}/?tab=compute&theme={theme}", wait_until="networkidle")
                        page.wait_for_timeout(700)

                        # Select the 50-run (or 24-run) 2D sweep study so Overview, Data, Sweep, and Runs are populated
                        _click_first_matching(
                            page,
                            [
                                "button:has-text('50 runs')",
                                "button:has-text('24 runs')",
                                "[data-study-card]:has-text('50 runs')",
                                "[data-study-card]:has-text('24 runs')",
                                "button:has-text('2D Sweep')",
                                "button:has-text('Readout Sweep')",
                            ],
                            timeout_ms=1800,
                        )
                        page.wait_for_timeout(500)

                        # Audit Overview tab on dark theme (curated figures + zero dropped plots + simplified chrome)
                        if theme == "dark":
                            ov_audit = page.evaluate(DOM_AUDIT_JS)
                            ov_axe = _run_axe_audit(page, axe_js)
                            surface_metrics.append(
                                _evaluate_dom_invariants(
                                    surface="workbench_compute_overview",
                                    theme=theme,
                                    fixture_name=fixture,
                                    audit=ov_audit,
                                    axe_violations=ov_axe,
                                    console_errors=console_errs,
                                    page_errors=page_errs,
                                    failed_requests=failed_reqs,
                                    invariants=invariants,
                                    expect_math=True,
                                    expect_images=True,
                                    expect_high_dpi_url_bytes=api_file_bytes,
                                )
                            )
                            phys_chips = page.locator(".wb-const-bar .wb-const-chip:not(.wb-const-more-btn)").count()
                            if (
                                phys_chips <= 5
                                and page.locator(".wb-study-headline").count() == 0
                                and page.locator(".wb-overview-hdf5-hint").count() == 0
                                and page.get_by_role("tab", name="Custom Views").count() == 0
                            ):
                                invariants["I7"].ok()
                            else:
                                invariants["I7"].fail(
                                    "workbench_compute_overview",
                                    theme,
                                    "Simplified Compute Overview contract violated (headline/hint/Custom Views/FIXED > 5)",
                                    {"phys_chips": phys_chips},
                                )

                        # Switch to Sweep tab -> 2D Heatmap mode (strict WCAG >= 4.5:1 heatmap contrast audit)
                        sweep_clicked = _click_first_matching(
                            page,
                            [
                                "button[data-subview='sweep']",
                                "button[role='tab']:has-text('Sweep')",
                            ],
                            timeout_ms=1800,
                        )
                        page.wait_for_timeout(350)
                        hm_clicked = _click_first_matching(
                            page,
                            [
                                "button:has-text('2D Heatmap')",
                                "button:has-text('Heatmap')",
                            ],
                            timeout_ms=1800,
                        )
                        page.wait_for_timeout(450)

                        hm_shot = screenshots_dir / f"workbench_compute_heatmap_{theme}.png"
                        page.screenshot(path=str(hm_shot))
                        screenshots.append(str(hm_shot))

                        hm_audit = page.evaluate(DOM_AUDIT_JS)
                        hm_axe = _run_axe_audit(page, axe_js)
                        surface_metrics.append(
                            _evaluate_dom_invariants(
                                surface="workbench_compute_heatmap",
                                theme=theme,
                                fixture_name=fixture,
                                audit=hm_audit,
                                axe_violations=hm_axe,
                                console_errors=console_errs,
                                page_errors=page_errs,
                                failed_requests=failed_reqs,
                                invariants=invariants,
                                expect_math=True,
                                expect_images=False,
                            )
                        )
                        if sweep_clicked and hm_clicked and len(hm_audit.get("heatmapContrasts", [])) > 0:
                            invariants["I7"].ok()
                        else:
                            invariants["I7"].fail(
                                "workbench_compute_heatmap",
                                theme,
                                f"Sweep -> 2D Heatmap interaction did not render measurable cells (sweep={sweep_clicked}, hm={hm_clicked}, cells={len(hm_audit.get('heatmapContrasts', []))})",
                            )

                        # Dark-theme walkthroughs for Sweep -> 1D Curve, Data tab, and Runs tab
                        if theme == "dark":
                            curve_clicked = _click_first_matching(
                                page,
                                [
                                    "button:has-text('1D Curve')",
                                ],
                                timeout_ms=1800,
                            )
                            page.wait_for_timeout(400)
                            if curve_clicked:
                                curve_shot = screenshots_dir / "workbench_compute_curve_dark.png"
                                page.screenshot(path=str(curve_shot))
                                screenshots.append(str(curve_shot))
                                svg_count = page.locator(".wb-explore-pane svg.wb-chart-svg").count()
                                pin_visible = page.locator(".wb-explore-pane").get_by_role(
                                    "button", name="Pin to Overview"
                                ).is_visible()
                                if svg_count > 0 and pin_visible:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "workbench_compute_curve",
                                        theme,
                                        f"Sweep 1D Curve missing chart SVG or Pin to Overview (svg={svg_count}, pin={pin_visible})",
                                    )
                            else:
                                invariants["I7"].fail(
                                    "workbench_compute_curve", theme, "Could not switch to Sweep -> 1D Curve mode"
                                )

                            # Audit Data tab (All|1D|2D|N-D filters, single deduplicated Open in H5Web, Pin to Overview)
                            data_clicked = _click_first_matching(
                                page,
                                [
                                    "button[data-subview='data']",
                                    "button[role='tab']:has-text('Data')",
                                ],
                                timeout_ms=1800,
                            )
                            page.wait_for_timeout(500)
                            if data_clicked:
                                data_shot = screenshots_dir / "workbench_compute_data_dark.png"
                                page.screenshot(path=str(data_shot))
                                screenshots.append(str(data_shot))
                                data_audit = page.evaluate(DOM_AUDIT_JS)
                                data_axe = _run_axe_audit(page, axe_js)
                                surface_metrics.append(
                                    _evaluate_dom_invariants(
                                        surface="workbench_compute_data",
                                        theme=theme,
                                        fixture_name=fixture,
                                        audit=data_audit,
                                        axe_violations=data_axe,
                                        console_errors=console_errs,
                                        page_errors=page_errs,
                                        failed_requests=failed_reqs,
                                        invariants=invariants,
                                        expect_math=True,
                                        expect_images=False,
                                    )
                                )
                                dim_filters_ok = page.get_by_role(
                                    "group", name="Filter datasets by dimensionality"
                                ).is_visible()
                                h5_ok = page.get_by_role("button", name="Open in H5Web").is_visible()
                                if dim_filters_ok and h5_ok:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "workbench_compute_data",
                                        theme,
                                        "Data tab missing dimensionality filter pills or Open in H5Web button",
                                    )
                            else:
                                invariants["I7"].fail(
                                    "workbench_compute_data", theme, "Could not switch to Data tab"
                                )

                            # Switch to Runs tab (Run Table + Compare sub-toggle)
                            runs_clicked = _click_first_matching(
                                page,
                                [
                                    "button[data-subview='runs']",
                                    "button[role='tab']:has-text('Runs')",
                                ],
                                timeout_ms=1800,
                            )
                            page.wait_for_timeout(400)
                            if runs_clicked:
                                runs_shot = screenshots_dir / "workbench_compute_runs_dark.png"
                                page.screenshot(path=str(runs_shot))
                                screenshots.append(str(runs_shot))
                                row_count = int(page.evaluate("() => document.querySelectorAll('table tbody tr').length"))
                                compare_ok = _click_first_matching(
                                    page,
                                    ["button:has-text('Compare')"],
                                    timeout_ms=1200,
                                )
                                page.wait_for_timeout(300)
                                if row_count > 0 and compare_ok:
                                    invariants["I7"].ok()
                                else:
                                    invariants["I7"].fail(
                                        "workbench_compute_runs",
                                        theme,
                                        f"Runs tab failed (rows={row_count}, compare_clicked={compare_ok})",
                                    )
                            else:
                                invariants["I7"].fail(
                                    "workbench_compute_runs", theme, "Could not switch to Runs tab"
                                )

                        ctx.close()

                    # Idle-Quest Hiding Verification on 1440 px Compute Matrix
                    idle_wb_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                    idle_wb_page = idle_wb_ctx.new_page()
                    idle_wb_page.goto(f"{view_idle_url}/?tab=compute&theme=dark", wait_until="networkidle")
                    idle_wb_page.wait_for_timeout(700)
                    wb_idle_ok, wb_idle_msg = _check_idle_quest_hidden(idle_wb_page)
                    if wb_idle_ok:
                        invariants["I7"].ok()
                    else:
                        invariants["I7"].fail("workbench_compute_idle", "dark", wb_idle_msg)
                    idle_wb_ctx.close()
                finally:
                    browser.close()
        finally:
            acpira_srv.shutdown()
            acpira_srv.server_close()
            acpira_idle_srv.shutdown()
            acpira_idle_srv.server_close()
            view_srv.shutdown()
            view_srv.server_close()
            view_idle_srv.shutdown()
            view_idle_srv.server_close()

    inv_dicts = {k: v.to_dict() for k, v in invariants.items()}
    total_passed = sum(v.passed_checks for v in invariants.values())
    total_failed = sum(v.failed_checks for v in invariants.values())
    overall_passed = total_failed == 0

    report: dict[str, Any] = {
        "schema_version": 1,
        "fixture": fixture,
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "chrome_binary": str(CHROME_BINARY) if CHROME_BINARY.is_file() else "playwright-chromium",
        "acpira_csp": ACPIRA_IFRAME_CSP,
        "overall_passed": overall_passed,
        "total_checks": total_passed + total_failed,
        "passed_checks": total_passed,
        "failed_checks": total_failed,
        "invariants": inv_dicts,
        "font_scale_metrics": font_scale_metrics,
        "surfaces": surface_metrics,
        "screenshots": screenshots,
        "fixture_summary": {
            "claims_count": fixture_info["claims_count"],
            "edges_count": fixture_info["edges_count"],
            "figures": {k: v["bytes"] for k, v in fixture_info["figures"].items()},
            "studies": fixture_info["studies"],
        },
    }

    report_path = out_dir / "ui_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Playwright + local Chrome + offline axe-core UI/UX hillclimb invariants (I1–I7)."
    )
    parser.add_argument("--fixture", choices=("fluxonium", "transmon"), default="fluxonium")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for screenshots and ui_report.json")
    parser.add_argument(
        "--themes",
        default="dark,light",
        help="Comma-separated theme list (default: dark,light)",
    )
    parser.add_argument(
        "--no-fail-exit",
        action="store_true",
        help="Always exit 0 even when invariants fail (useful for freezing Round-0 baseline).",
    )
    args = parser.parse_args(argv)
    theme_tuple = tuple(t.strip() for t in args.themes.split(",") if t.strip() in {"dark", "light"})
    if not theme_tuple:
        theme_tuple = ("dark", "light")

    report = run_ui_hillclimb(fixture=args.fixture, out_dir=args.out, themes=theme_tuple)
    summary = {
        "fixture": report["fixture"],
        "overall_passed": report["overall_passed"],
        "passed_checks": report["passed_checks"],
        "failed_checks": report["failed_checks"],
        "per_invariant": {
            k: {"passed": v["passed"], "ok": v["passed_checks"], "fail": v["failed_checks"]}
            for k, v in report["invariants"].items()
        },
        "report": str((args.out / "ui_report.json").resolve()),
    }
    print(json.dumps(summary, indent=2))
    if not report["overall_passed"] and not args.no_fail_exit:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
