"""Standalone loopback HTTP Lemmata Workbench server for `lemmata view`.

Serves the shared MIT React/xyflow/elkjs/KaTeX Lemmata Workbench (Knowledge Map +
Compute & Data) backed by `WorkbenchService` over `/api/rpc/<method>`.
Works 100% offline with zero CDN dependencies, workspace-confined `/api/file`
serving for full-DPI plots, offline KaTeX `.woff2` fonts under `/assets/fonts/`,
and URL-controlled `?tab=knowledge|compute` & `?theme=dark|light` support.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import html as _html
import io
import json
import math
import mimetypes
import threading
import urllib.parse
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

from lemmata_core import (
    CrosscheckOutcome,
    EdgeKind,
    KnowledgeEdge,
    WorkActivity,
    load_lemmata_config,
    parse_claim_priority,
)
from lemmata_hpc import AuthCircuitBreaker
from lemmata_kg import (
    KnowledgeGraphEngine,
    list_active_work,
    mark_active_session,
    parse_claim_markdown,
    record_activity,
    record_crosscheck,
    unlink_activity_claim,
)
from lemmata_kg.activity import serialize_activity_with_progress

from lemmata_cli.acpira_bridge import (
    LOOPBACK_HOSTS,
    ReusableThreadingHTTPServer,
    focus_session_in_acpira,
    is_loopback_host_header,
    send_quote_to_acpira,
    start_crosscheck_in_acpira,
)
from lemmata_cli.service_formatting import RASTER_PREVIEW_EXTENSIONS
from lemmata_cli.workbench_service import WorkbenchService

ASSET_DIR = Path(__file__).resolve().parent / "assets"
BUNDLE_PATH = ASSET_DIR / "research_canvas.js"
MAX_RPC_BODY_BYTES = 1024 * 1024
PREVIEW_MIN_WIDTH = 128
PREVIEW_MAX_WIDTH = 1600
PREVIEW_CACHE_MAX_ENTRIES = 64
PREVIEW_LOSSY_QUALITY = 88
PREVIEW_CACHE_CONTROL = "private, max-age=60"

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
    ".tsv": "text/tab-separated-values; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".yaml": "text/plain; charset=utf-8",
    ".yml": "text/plain; charset=utf-8",
    ".toml": "text/plain; charset=utf-8",
    ".h5": "application/octet-stream",
    ".hdf5": "application/octet-stream",
    ".npz": "application/octet-stream",
    ".npy": "application/octet-stream",
}

SVG_SANDBOX_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
SANDBOX_CSP_EXTS = frozenset({".svg", ".html", ".htm", ".xhtml", ".xml"})
SENSITIVE_FILENAMES = frozenset({".env", ".npmrc", ".netrc", ".pypirc", "id_rsa", "id_ed25519"})
SENSITIVE_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx"})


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


def _parse_preview_width(raw_w: str | None) -> int | None:
    if raw_w is None:
        return None
    stripped = raw_w.strip()
    if not stripped:
        return None
    try:
        width = int(stripped)
    except ValueError:
        return None
    return max(PREVIEW_MIN_WIDTH, min(PREVIEW_MAX_WIDTH, width))


def _downscale_raster_preview(target: Path, max_width: int) -> tuple[bytes, str] | None:
    suffix = target.suffix.lower()
    if suffix not in RASTER_PREVIEW_EXTENSIONS:
        return None
    try:
        from PIL import Image

        with Image.open(target) as opened:
            if opened.width <= max_width:
                return None
            new_height = max(1, round(opened.height * (max_width / opened.width)))
            has_alpha = "A" in opened.getbands() or "transparency" in opened.info
            is_palette = opened.mode == "P"
            if opened.mode not in {"RGB", "RGBA", "L", "LA"}:
                work = opened.convert("RGBA" if has_alpha else "RGB")
            else:
                work = opened
            resized = work.resize((max_width, new_height), Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            if suffix == ".png" or has_alpha or is_palette:
                resized.save(buf, format="PNG", optimize=True)
                return buf.getvalue(), "image/png"
            if suffix == ".webp":
                try:
                    resized.save(buf, format="WEBP", quality=PREVIEW_LOSSY_QUALITY)
                    return buf.getvalue(), "image/webp"
                except Exception:
                    buf = io.BytesIO()
                    resized.save(buf, format="PNG", optimize=True)
                    return buf.getvalue(), "image/png"
            rgb = resized if resized.mode == "RGB" else resized.convert("RGB")
            rgb.save(buf, format="JPEG", quality=PREVIEW_LOSSY_QUALITY, optimize=True)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        return None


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
    svc_cache: WorkbenchService | None = None

    def _svc() -> WorkbenchService:
        nonlocal svc_cache
        if svc_cache is None:
            svc_cache = WorkbenchService(workspace)
        return svc_cache

    if method == "workbench.overview":
        svc = _svc()
        study_counts = svc.get_studies_overview_counts()
        kg_counts = svc.get_knowledge_overview_counts()
        cluster = svc.get_cluster_status()
        project_name = svc.workspace.name
        domain = "physics"
        hpath = svc.workspace / "lemmata" / "config.yaml"
        if hpath.is_file():
            try:
                cfg = load_lemmata_config(hpath)
                project_name = cfg.project_name
                domain = cfg.domain
            except Exception:
                pass
        return {
            "project_name": project_name,
            "domain": domain,
            "studies_count": study_counts["active"],
            "runs_count": study_counts["total_runs"],
            "claims_count": kg_counts["total"],
            "stale_claims": kg_counts["stale"],
            "edges_count": kg_counts["edges"],
            "cluster_configured": cluster["configured"],
            "active_jobs_count": len(cluster.get("active_jobs", [])),
        }
    if method == "kg.feed":
        return _svc().get_knowledge_feed(
            status_filter=str(params.get("status") or "") or None,
            group_by=str(params.get("group_by") or "topic"),
            query=str(params.get("query") or "") or None,
        )
    if method == "kg.graph":
        focus = str(params.get("focus_id") or "").strip() or None
        depth = int(params.get("depth", 2) or 2)
        return _svc().get_knowledge_graph(focus_id=focus, depth=depth)
    if method == "kg.frontier":
        lens_id = str(params.get("lens_id") or "").strip() or None
        max_explore = int(params.get("max_explore", 5) or 5)
        return _svc().get_research_frontier(lens_id=lens_id, max_explore=max_explore)
    if method == "kg.proposals":
        return {"proposals": _svc().list_knowledge_proposals()}
    if method == "kg.apply_proposal":
        pid = str(params.get("proposal_id") or "").strip()
        if not pid:
            raise ValueError("Missing proposal_id")
        raw_prop = params.get("propagate_staleness")
        propagate_staleness = True if raw_prop is None else bool(raw_prop)
        eng = KnowledgeGraphEngine(workspace)
        applied = eng.apply_proposal(
            pid, actor="researcher", propagate_staleness=propagate_staleness
        )
        return {"applied_ids": applied, "proposal_id": pid, "change_id": eng.last_change_id}
    if method == "kg.dismiss_proposal":
        pid = str(params.get("proposal_id") or "").strip()
        if not pid:
            raise ValueError("Missing proposal_id")
        eng = KnowledgeGraphEngine(workspace)
        eng.dismiss_proposal(pid, actor="researcher")
        return {"dismissed": True, "proposal_id": pid, "change_id": eng.last_change_id}
    if method == "kg.refresh_proposal":
        pid = str(params.get("proposal_id") or "").strip()
        if not pid:
            raise ValueError("Missing proposal_id")
        res = KnowledgeGraphEngine(workspace).refresh_proposal(pid)
        if isinstance(res.get("proposal"), dict):
            prop_data = _svc().enrich_proposal(res["proposal"])
            if res.get("status") == "refreshed":
                prop_data["outdated"] = False
                prop_data["stale_claims"] = []
                prop_data["stale_reason"] = ""
            res["proposal"] = prop_data
        return res
    if method == "kg.move_claim_section":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        raw_cluster = params.get("cluster")
        if raw_cluster is not None and not isinstance(raw_cluster, str):
            raise ValueError("cluster must be a string or null")
        cluster_val = raw_cluster.strip() if isinstance(raw_cluster, str) and raw_cluster.strip() else None
        updated = KnowledgeGraphEngine(workspace).update_visual_layout(
            cid, cluster=cluster_val, actor="researcher"
        )
        return {
            "claim_id": updated.id,
            "cluster": updated.cluster,
            "semantic_sha256": updated.semantic_sha256(),
        }
    if method == "kg.move_claims_section":
        raw_ids = params.get("claim_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("Missing claim_ids list")
        claim_ids = [str(c).strip() for c in raw_ids if isinstance(c, str) and c.strip()]
        raw_cluster = params.get("cluster")
        if raw_cluster is not None and not isinstance(raw_cluster, str):
            raise ValueError("cluster must be a string or null")
        cluster_val = raw_cluster.strip() if isinstance(raw_cluster, str) and raw_cluster.strip() else None
        return KnowledgeGraphEngine(workspace).move_claims_cluster(
            claim_ids, cluster_val, actor="researcher"
        )
    if method == "kg.set_claim_role":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        raw_prio = str(params.get("priority") or "").strip().lower()
        prio = parse_claim_priority(raw_prio)
        updated = KnowledgeGraphEngine(workspace).set_claim_priority(cid, prio, actor="researcher")
        return {
            "claim_id": updated.id,
            "priority": updated.priority.value,
            "spine_order": updated.spine_order,
        }
    if method == "kg.set_claims_role":
        raw_ids = params.get("claim_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("Missing claim_ids list")
        claim_ids = [str(c).strip() for c in raw_ids if isinstance(c, str) and c.strip()]
        raw_prio = str(params.get("priority") or "").strip().lower()
        prio = parse_claim_priority(raw_prio)
        return KnowledgeGraphEngine(workspace).set_claims_priority(
            claim_ids, prio, actor="researcher"
        )
    if method == "kg.mark_claim_stale":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        reason = str(params.get("reason") or "").strip() or "Marked stale by researcher"
        report = KnowledgeGraphEngine(workspace).mark_claim_stale(
            cid, reason=reason, actor="researcher"
        )
        return dict(report.model_dump(mode="json"))
    if method == "kg.mark_claims_stale":
        raw_ids = params.get("claim_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("Missing claim_ids list")
        claim_ids = [str(c).strip() for c in raw_ids if isinstance(c, str) and c.strip()]
        reason = str(params.get("reason") or "").strip() or "Marked stale by researcher"
        return KnowledgeGraphEngine(workspace).mark_claims_stale(
            claim_ids, reason=reason, actor="researcher"
        )
    if method == "kg.accept_claim":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        return KnowledgeGraphEngine(workspace).accept_claim(cid, actor="researcher")
    if method == "kg.accept_claims":
        raw_ids = params.get("claim_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("Missing claim_ids list")
        claim_ids = [str(c).strip() for c in raw_ids if isinstance(c, str) and c.strip()]
        return KnowledgeGraphEngine(workspace).accept_claims(claim_ids, actor="researcher")
    if method == "kg.record_crosscheck":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        outcome = str(params.get("outcome") or "").strip().lower()
        if outcome not in {"clean", "discrepancy"}:
            raise ValueError(
                f"Invalid crosscheck outcome {outcome!r}; expected 'clean' or 'discrepancy'"
            )
        note = str(params.get("note") or "")
        actor = str(params.get("actor") or "acpira").strip() or "acpira"
        raw_sid = params.get("session_id")
        session_id = str(raw_sid).strip() if isinstance(raw_sid, str) and raw_sid.strip() else None
        cc = record_crosscheck(
            workspace,
            cid,
            outcome=cast(CrosscheckOutcome, outcome),
            note=note,
            actor=actor,
            session_id=session_id,
        )
        return {"claim_id": cid, "crosscheck": cc.model_dump(mode="json")}
    if method == "kg.delete_claim":
        cid = str(params.get("claim_id") or "").strip()
        if not cid:
            raise ValueError("Missing claim_id")
        return KnowledgeGraphEngine(workspace).delete_claim(cid, actor="researcher")
    if method == "kg.delete_claims":
        raw_ids = params.get("claim_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("Missing claim_ids list")
        claim_ids = [str(c).strip() for c in raw_ids if isinstance(c, str) and c.strip()]
        return KnowledgeGraphEngine(workspace).delete_claims(claim_ids, actor="researcher")
    if method == "kg.add_edge":
        src = str(params.get("source") or "").strip()
        tgt = str(params.get("target") or "").strip()
        raw_kind = str(params.get("kind") or "").strip()
        note = str(params.get("note") or "").strip()
        if not src or not tgt or not raw_kind:
            raise ValueError("Missing source, target, or kind")
        if src == tgt:
            raise ValueError("Cannot link a claim to itself")
        try:
            ekind = EdgeKind(raw_kind)
        except ValueError as exc:
            valid = ", ".join(k.value for k in EdgeKind)
            raise ValueError(f"Invalid edge kind {raw_kind!r}; expected one of: {valid}") from exc
        eng = KnowledgeGraphEngine(workspace)
        saved_edge = eng.add_edge(
            KnowledgeEdge(source=src, target=tgt, kind=ekind, note=note),
            actor="researcher",
        )
        return {
            "added": True,
            "source": saved_edge.source,
            "target": saved_edge.target,
            "kind": saved_edge.kind.value,
            "note": saved_edge.note,
            "change_id": eng.last_change_id,
        }
    if method == "kg.remove_edge":
        src = str(params.get("source") or "").strip()
        tgt = str(params.get("target") or "").strip()
        raw_kind = str(params.get("kind") or "").strip()
        if not src or not tgt or not raw_kind:
            raise ValueError("Missing source, target, or kind")
        try:
            ekind = EdgeKind(raw_kind)
        except ValueError as exc:
            valid = ", ".join(k.value for k in EdgeKind)
            raise ValueError(f"Invalid edge kind {raw_kind!r}; expected one of: {valid}") from exc
        return KnowledgeGraphEngine(workspace).remove_edge(
            src, tgt, ekind, actor="researcher"
        )
    if method == "kg.remove_edges":
        raw_edges = params.get("edges")
        if not isinstance(raw_edges, list):
            raise ValueError("Missing edges list")
        parsed_edges: list[tuple[str, str, EdgeKind]] = []
        for item in raw_edges:
            if not isinstance(item, dict):
                continue
            src = str(item.get("source") or "").strip()
            tgt = str(item.get("target") or "").strip()
            raw_kind = str(item.get("kind") or "").strip()
            if not src or not tgt or not raw_kind:
                raise ValueError("Each edge requires source, target, and kind")
            try:
                ekind = EdgeKind(raw_kind)
            except ValueError as exc:
                valid = ", ".join(k.value for k in EdgeKind)
                raise ValueError(f"Invalid edge kind {raw_kind!r}; expected one of: {valid}") from exc
            parsed_edges.append((src, tgt, ekind))
        return KnowledgeGraphEngine(workspace).remove_edges(parsed_edges, actor="researcher")
    if method == "kg.changes":
        raw_limit = params.get("limit", 40)
        limit = max(1, min(100, int(raw_limit if raw_limit is not None else 40)))
        return KnowledgeGraphEngine(workspace).list_change_history(limit=limit)
    if method == "kg.mark_changes_seen":
        raw_seq = params.get("up_to_seq")
        up_to_seq = int(raw_seq) if raw_seq is not None else None
        return KnowledgeGraphEngine(workspace).mark_changes_seen(up_to_seq=up_to_seq)
    if method == "kg.revert_change":
        change_id = str(params.get("change_id") or "").strip()
        if not change_id:
            raise ValueError("Missing change_id")
        force = bool(params.get("force", False))
        return KnowledgeGraphEngine(workspace).revert_change(
            change_id, actor="researcher", force=force
        )
    if method == "activity.list":
        include_inactive = bool(params.get("include_inactive", False))
        items = list_active_work(workspace, include_inactive=include_inactive)
        return {
            "activities": [
                serialize_activity_with_progress(workspace, item) for item in items
            ]
        }
    if method == "activity.unlink":
        activity_id = str(params.get("activity_id") or "").strip()
        claim_id = str(params.get("claim_id") or "").strip()
        if not activity_id or not claim_id:
            raise ValueError("Missing activity_id or claim_id")
        unlinked = unlink_activity_claim(workspace, activity_id, claim_id)
        return {"unlinked": unlinked, "activity_id": activity_id, "claim_id": claim_id}
    if method == "kg.rename_section":
        old_cluster = str(params.get("old_cluster") or "").strip()
        new_cluster = str(params.get("new_cluster") or "").strip()
        if not old_cluster or not new_cluster:
            raise ValueError("Missing old_cluster or new_cluster")
        updated_ids = KnowledgeGraphEngine(workspace).rename_cluster(
            old_cluster, new_cluster, actor="researcher"
        )
        return {
            "old_cluster": old_cluster,
            "new_cluster": new_cluster,
            "updated_ids": updated_ids,
            "updated_count": len(updated_ids),
        }
    if method == "kg.merge_sections":
        raw_sources = params.get("source_clusters")
        target_cluster = str(params.get("target_cluster") or "").strip()
        if not isinstance(raw_sources, list) or not target_cluster:
            raise ValueError("Missing source_clusters list or target_cluster")
        sources = [str(s).strip() for s in raw_sources if isinstance(s, str) and s.strip()]
        return KnowledgeGraphEngine(workspace).merge_clusters(
            sources, target_cluster, actor="researcher"
        )
    if method == "acpira.quote":
        text = str(params.get("text") or "")
        if not text.strip():
            raise ValueError("Missing text")
        raw_cids = params.get("claim_ids")
        quote_claim_ids = (
            [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
            if isinstance(raw_cids, list)
            else None
        )
        raw_quote = params.get("quote")
        quote_meta = raw_quote if isinstance(raw_quote, dict) else None
        raw_sess = params.get("session") or params.get("session_id")
        quote_session = str(raw_sess).strip() if isinstance(raw_sess, str) and raw_sess.strip() else None
        require_session = bool(params.get("require_session", False))
        return send_quote_to_acpira(
            text,
            cwd=workspace,
            claim_ids=quote_claim_ids,
            quote=quote_meta,
            session=quote_session,
            require_session=require_session,
        )
    if method == "acpira.prepare_quote":
        text = str(params.get("text") or "")
        if not text.strip():
            raise ValueError("Missing text")
        raw_cids = params.get("claim_ids")
        prep_claim_ids = (
            [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
            if isinstance(raw_cids, list)
            else []
        )
        raw_quote = params.get("quote")
        quote_meta = raw_quote if isinstance(raw_quote, dict) else None
        drafts = _svc().build_quote_drafts(
            text,
            claim_ids=prep_claim_ids or None,
            quote=quote_meta,
            portable=True,
            max_drafts=16,
            max_inline_total_bytes=3_500_000,
        )
        return {
            "text": text,
            "claim_ids": prep_claim_ids,
            "quote": quote_meta,
            "drafts": drafts,
        }
    if method == "acpira.prepare_crosscheck":
        prompt = str(params.get("prompt") or "")
        if not prompt.strip():
            raise ValueError("Missing prompt")
        raw_cid = params.get("claim_id")
        primary_id = (
            str(raw_cid).strip() if isinstance(raw_cid, str) and raw_cid.strip() else None
        )
        raw_cids = params.get("claim_ids")
        cleaned_ids = (
            list(dict.fromkeys(str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()))
            if isinstance(raw_cids, list)
            else []
        )
        if primary_id and primary_id not in cleaned_ids:
            cleaned_ids.insert(0, primary_id)
        elif cleaned_ids and not primary_id:
            primary_id = cleaned_ids[0]
        claim_title: str | None = None
        if primary_id:
            claim_md = workspace / "lemmata" / "claims" / f"{primary_id}.md"
            if claim_md.is_file():
                with contextlib.suppress(Exception):
                    node, _ = parse_claim_markdown(
                        claim_md.read_text(encoding="utf-8"), default_id=primary_id
                    )
                    if node.title.strip():
                        claim_title = node.title.strip()
        return {
            "prompt": prompt,
            "claim_id": primary_id,
            "claim_ids": cleaned_ids,
            "claim_title": claim_title,
        }
    if method == "acpira.record_remote_crosscheck":
        sid = str(params.get("session_id") or "").strip()
        if not sid:
            raise ValueError("Missing session_id")
        raw_cid = params.get("claim_id")
        primary_id = (
            str(raw_cid).strip() if isinstance(raw_cid, str) and raw_cid.strip() else None
        )
        raw_cids = params.get("claim_ids")
        cleaned_ids = (
            list(dict.fromkeys(str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()))
            if isinstance(raw_cids, list)
            else []
        )
        if primary_id and primary_id not in cleaned_ids:
            cleaned_ids.insert(0, primary_id)
        elif cleaned_ids and not primary_id:
            primary_id = cleaned_ids[0]
        raw_title = params.get("title")
        raw_claim_title = params.get("claim_title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()
        elif len(cleaned_ids) > 1:
            preview = ", ".join(cleaned_ids[:2])
            extra_n = len(cleaned_ids) - 2
            suffix = f" +{extra_n}" if extra_n > 0 else ""
            title = f"Cross-check: {len(cleaned_ids)} claims ({preview}{suffix})"
        elif primary_id:
            if isinstance(raw_claim_title, str) and raw_claim_title.strip():
                looked_title = raw_claim_title.strip()
            else:
                looked_title = primary_id
                claim_md = workspace / "lemmata" / "claims" / f"{primary_id}.md"
                if claim_md.is_file():
                    with contextlib.suppress(Exception):
                        node, _ = parse_claim_markdown(
                            claim_md.read_text(encoding="utf-8"), default_id=primary_id
                        )
                        if node.title.strip():
                            looked_title = node.title.strip()
            title = f"Cross-check: {looked_title}"
        else:
            title = "Cross-check chat"
        mark_active_session(workspace, sid, role="verify", title=title)
        record_activity(
            workspace,
            WorkActivity(
                id=sid,
                kind="agent",
                role="verify",
                state="running",
                claim_ids=cleaned_ids,
                title=title,
                summary=(
                    f"Cross-check chat started for {len(cleaned_ids)} claims"
                    if len(cleaned_ids) > 1
                    else "Cross-check chat started"
                ),
                source="acpira",
                session_id=sid,
            ),
        )
        return {"recorded": True, "session_id": sid}
    if method in {"acpira.crosscheck", "acpira.verify"}:
        prompt = str(params.get("prompt") or "")
        if not prompt.strip():
            raise ValueError("Missing prompt")
        raw_cid = params.get("claim_id")
        crosscheck_claim_id: str | None = (
            str(raw_cid).strip() if isinstance(raw_cid, str) and raw_cid.strip() else None
        )
        raw_cids = params.get("claim_ids")
        crosscheck_claim_ids = (
            [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
            if isinstance(raw_cids, list)
            else None
        )
        return start_crosscheck_in_acpira(
            prompt,
            cwd=workspace,
            claim_id=crosscheck_claim_id,
            claim_ids=crosscheck_claim_ids,
        )
    if method == "acpira.focus":
        sid = str(params.get("session_id") or "").strip()
        if not sid:
            raise ValueError("Missing session_id")
        return focus_session_in_acpira(sid)
    if method == "studies.list":
        return _svc().list_studies(filter_mode=str(params.get("filter") or "active"))
    if method == "studies.progress":
        return _svc().get_studies_progress()
    if method == "studies.detail":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        det = _svc().get_study_detail(sid)
        if det is None:
            raise RpcMethodNotFoundError(f"Study not found: {sid}")
        return det
    if method == "studies.toggle_pin":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        return _svc().toggle_study_pin(sid)
    if method == "studies.archive":
        sid = str(params.get("study_id") or "").strip()
        if not sid:
            raise ValueError("Missing study_id")
        return _svc().toggle_study_archive(sid)
    if method == "studies.batch_pin":
        raw_sids = params.get("study_ids")
        if not isinstance(raw_sids, list):
            raise ValueError("Missing study_ids list")
        study_ids = [str(s).strip() for s in raw_sids if isinstance(s, str) and s.strip()]
        return _svc().set_studies_pinned(study_ids, bool(params.get("pinned", True)))
    if method == "studies.batch_archive":
        raw_sids = params.get("study_ids")
        if not isinstance(raw_sids, list):
            raise ValueError("Missing study_ids list")
        study_ids = [str(s).strip() for s in raw_sids if isinstance(s, str) and s.strip()]
        return _svc().set_studies_archived(study_ids, bool(params.get("archived", True)))
    if method == "runs.set_pinned":
        raw_rids = params.get("run_ids")
        if not isinstance(raw_rids, list):
            raise ValueError("Missing run_ids list")
        run_ids = [str(r).strip() for r in raw_rids if isinstance(r, str) and r.strip()]
        return _svc().set_runs_pinned(run_ids, bool(params.get("pinned", True)))
    if method == "runs.diff":
        sid = str(params.get("study_id") or "").strip()
        raw_rids = params.get("run_ids")
        if not sid or not isinstance(raw_rids, list):
            raise ValueError("Missing study_id or run_ids list")
        run_ids = [str(r).strip() for r in raw_rids if isinstance(r, str) and r.strip()]
        return _svc().diff_study_runs(sid, run_ids)
    if method == "studies.compare":
        raw_match_keys = params.get("match_keys")
        match_keys = (
            [str(k).strip() for k in raw_match_keys if str(k).strip()]
            if isinstance(raw_match_keys, list)
            else None
        )
        return _svc().compare_studies_or_slices(
            mode=str(params.get("mode") or "slice"),
            study_id=str(params.get("study_id") or "").strip() or None,
            axis=str(params.get("axis") or "").strip() or None,
            value_a=params.get("value_a"),
            value_b=params.get("value_b"),
            study_a_id=str(params.get("study_a_id") or "").strip() or None,
            study_b_id=str(params.get("study_b_id") or "").strip() or None,
            match_keys=match_keys,
        )
    if method == "data.inspect_file":
        rel_path = str(params.get("path") or params.get("file_path") or "").strip()
        if not rel_path:
            raise ValueError("Missing path")
        return _svc().inspect_workspace_data_file(rel_path)
    if method == "data.slice":
        rel_path = str(params.get("path") or params.get("file_path") or "").strip()
        if not rel_path:
            raise ValueError("Missing path")
        return _svc().slice_workspace_data_file(
            rel_path,
            dataset=str(params.get("dataset") or ""),
            selection=str(params.get("selection") or ":"),
            complex_mode=str(params.get("complex_mode") or "magnitude"),
            max_points_1d=int(params.get("max_points_1d", 512) or 512),
            max_grid_2d=int(params.get("max_grid_2d", 64) or 64),
        )
    if method == "studies.save_view":
        raw_view = params.get("view") if isinstance(params.get("view"), dict) else params
        if not isinstance(raw_view, dict) or not raw_view:
            raise ValueError("Missing view specification")
        return _svc().save_custom_view(raw_view)
    if method == "studies.delete_view":
        vid = str(params.get("view_id") or params.get("id") or "").strip()
        if not vid:
            raise ValueError("Missing view_id")
        return _svc().delete_custom_view(vid)
    if method == "studies.run_inspector":
        sid = str(params.get("study_id") or "").strip()
        iid = str(params.get("inspector_id") or "").strip()
        if not sid or not iid:
            raise ValueError("Missing study_id or inspector_id")
        raw_params = params.get("params")
        insp_params = raw_params if isinstance(raw_params, dict) else None
        raw_timeout = params.get("timeout_s")
        timeout_s = float(raw_timeout) if raw_timeout is not None else 20.0
        return _svc().run_study_inspector(sid, iid, params=insp_params, timeout_s=timeout_s)
    if method == "cluster.status":
        return _svc().get_cluster_status()
    if method == "cluster.poll":
        cluster_name = str(params.get("cluster") or "").strip() or None
        return _svc().poll_cluster_live(cluster=cluster_name)
    if method == "cluster.reset_breaker":
        raw_cluster = str(params.get("cluster") or "").strip()
        if not raw_cluster:
            configured = _svc().get_cluster_status().get("clusters") or []
            raw_cluster = str(configured[0]["name"]) if configured else "slurm"
        AuthCircuitBreaker(workspace).reset(raw_cluster)
        return _svc().get_cluster_status()
    raise RpcMethodNotFoundError(f"Unknown RPC method: {method}")


def create_view_server(
    workspace: Path, *, host: str = "127.0.0.1", port: int = 8765, allow_remote: bool = False
) -> ThreadingHTTPServer:
    """Create a loopback `ThreadingHTTPServer` serving the standalone Lemmata Workbench."""
    resolved_ws = workspace.expanduser().resolve()
    is_loopback_bind = host.strip().lower() in LOOPBACK_HOSTS
    if not is_loopback_bind and not allow_remote:
        raise ValueError(
            f"Refusing to bind unauthenticated Lemmata Workbench server to non-loopback host {host!r}. "
            "Use SSH port forwarding against 127.0.0.1 or pass --allow-remote explicitly."
        )

    preview_cache: OrderedDict[tuple[str, int, int, int], tuple[bytes, str]] = OrderedDict()
    preview_cache_lock = threading.Lock()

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
                w_values = query.get("w")
                req_width = _parse_preview_width(w_values[0] if w_values else None)
                if req_width is not None and suffix in RASTER_PREVIEW_EXTENSIONS:
                    try:
                        st = target.stat()
                    except OSError:
                        self._send_json({"error": "Unable to read file"}, status=HTTPStatus.NOT_FOUND)
                        return
                    cache_key = (str(target), st.st_mtime_ns, st.st_size, req_width)
                    with preview_cache_lock:
                        cached = preview_cache.get(cache_key)
                        if cached is not None:
                            preview_cache.move_to_end(cache_key)
                    preview_payload = cached
                    if preview_payload is None:
                        preview_payload = _downscale_raster_preview(target, req_width)
                        if preview_payload is not None:
                            with preview_cache_lock:
                                preview_cache[cache_key] = preview_payload
                                preview_cache.move_to_end(cache_key)
                                while len(preview_cache) > PREVIEW_CACHE_MAX_ENTRIES:
                                    preview_cache.popitem(last=False)
                    if preview_payload is not None:
                        self._send_bytes(
                            preview_payload[0],
                            preview_payload[1],
                            extra_headers=extra,
                            cache_control=PREVIEW_CACHE_CONTROL,
                        )
                        return
                try:
                    data = target.read_bytes()
                except OSError:
                    self._send_json({"error": "Unable to read file"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_bytes(data, mime, extra_headers=extra)
                return

            if parsed.path == "/api/figure":
                raw_path = (query.get("path", [""])[0] or "").strip()
                theme = "light" if (query.get("theme", ["dark"])[0] or "").strip().lower() == "light" else "dark"
                if not raw_path or "\x00" in raw_path:
                    self._send_json({"error": "Invalid figure path"}, status=HTTPStatus.BAD_REQUEST)
                    return
                target = resolve_workspace_file(resolved_ws, raw_path)
                if target is None or not target.is_file():
                    self._send_json({"error": "Figure not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if target.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}:
                    self._send_json({"error": "Unsupported figure format"}, status=HTTPStatus.BAD_REQUEST)
                    return
                rel_encoded = urllib.parse.quote(raw_path, safe="/")
                safe_title = _html.escape(target.name)
                bg = "#f4f6f9" if theme == "light" else "#12161f"
                fg = "#24292f" if theme == "light" else "#e6edf3"
                border = "#d0d7de" if theme == "light" else "#2d3646"
                page = (
                    "<!doctype html><html><head><meta charset='utf-8'>"
                    f"<title>{safe_title}</title>"
                    "<style>"
                    f"html,body{{margin:0;height:100%;background:{bg};color:{fg};font-family:-apple-system,BlinkMacSystemFont,sans-serif;display:flex;align-items:center;justify-content:center;padding:12px;box-sizing:border-box;}}"
                    f".mat{{background:#ffffff;border:1px solid {border};border-radius:10px;padding:10px;max-width:100%;max-height:100%;display:flex;align-items:center;justify-content:center;box-sizing:border-box;}}"
                    "img{display:block;max-width:calc(100vw - 44px);max-height:calc(100vh - 44px);width:auto;height:auto;object-fit:contain;}"
                    "</style></head><body>"
                    f"<div class='mat'><img src='/api/file?path={rel_encoded}' alt='{safe_title}' /></div>"
                    "</body></html>"
                ).encode()
                self._send_bytes(
                    page,
                    "text/html; charset=utf-8",
                    extra_headers={
                        "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline';"
                    },
                )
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
            except (RpcMethodNotFoundError, FileNotFoundError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except KeyError as exc:
                msg = str(exc.args[0]) if exc.args else str(exc)
                self._send_json({"error": msg}, status=HTTPStatus.NOT_FOUND)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return ReusableThreadingHTTPServer((host, port), _Handler)
