"""Acpira `@` mention sources and structured quote `Draft` builders for `WorkbenchService`."""

from __future__ import annotations

import base64
import contextlib
import re
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core import ClaimPriority, EpistemicStatus, normalize_prose_escapes
from lemmata_kg import effective_claim_status, parse_claim_markdown

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import truncate_word_boundary
from lemmata_cli.service_hooks import (
    _first_paragraph_excerpt,
    _format_artifact_source_hint,
)

if TYPE_CHECKING:
    from lemmata_core import ClaimNode, ClaimStaleness, KnowledgeEdge

_MAX_CACHED_CLAIMS = 40
_MAX_CACHED_STUDIES = 24
_MAX_CACHED_FIGURES = 24
_MAX_SEARCH_ITEMS = 64
_MAX_INLINE_IMAGE_BYTES = 2 * 1024 * 1024  # stays well under Acpira's 4 MB ui/composer cap

_IMAGE_MIME_BY_EXT: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

_FIGURE_QUOTE_RE = re.compile(
    r'^Figure\s+"(?P<title>[^"]+)"\s+\((?P<path>[^)]+)\)(?:\s+from\s+study\s+"(?P<study>[^"]+)")?$'
)
_STUDY_QUOTE_RE = re.compile(r'^Study\s+"(?P<title>[^"]+)"')
_SECTION_QUOTE_RE = re.compile(r"^\(§(?P<index>\d+)(?::\s*(?P<label>.+))?\)$")
_EDGE_QUOTE_RE = re.compile(
    r"^\((?P<src>[A-Za-z0-9._-]+)\s*(?:→|->)\s*(?P<tgt>[A-Za-z0-9._-]+)(?:,\s*(?P<rel>.+))?\)$"
)


def _compact_label(raw: str, max_chars: int = 36) -> str:
    clean = re.sub(r"\s+", " ", (raw or "").strip())
    if not clean:
        return "item"
    return truncate_word_boundary(clean, max_chars)


def _format_claim_status(status: str) -> str:
    clean = (status or "working").strip().lower()
    if clean == "verified":
        return "accepted"
    if clean == "proposed":
        return "working"
    return clean


def _format_study_health(study: dict[str, Any]) -> str:
    if (study.get("running_count") or 0) > 0:
        return "running"
    health = str(study.get("overall_health") or "unverified").strip().lower()
    if health == "pass":
        return "converged" if (study.get("converged_count") or 0) > 0 else "passed"
    if health == "warn":
        return "warning"
    if health == "fail":
        return "failed"
    return "unchecked"


class _MentionsMixin(_ServiceBase):
    """Provides Acpira `@` mention sources (`claims`, `studies`, `figures`) and structured quote drafts."""

    if TYPE_CHECKING:
        def _load_kg_nodes_and_edges(self) -> tuple[list[ClaimNode], list[KnowledgeEdge]]: ...

        def _evaluate_staleness(
            self, nodes: list[ClaimNode], edges: list[KnowledgeEdge]
        ) -> dict[str, ClaimStaleness]: ...

        def list_studies(
            self,
            *,
            filter_mode: str = "active",
            include_thumbnails: bool = True,
        ) -> dict[str, Any]: ...

    def is_lemmata_workspace(self) -> bool:
        """True when this directory has Lemmata knowledge, study, or project markers."""
        ws = self.workspace
        if not ws.is_dir():
            return False
        if (ws / "lemmata" / "config.yaml").is_file() or (ws / "lemmata" / "conventions.yaml").is_file():
            return True
        claims_dir = ws / "lemmata" / "claims"
        if claims_dir.is_dir() and any(claims_dir.glob("*.md")):
            return True
        runs_dir = ws / ".lemmata" / "runs"
        if runs_dir.is_dir() and any(runs_dir.iterdir()):
            return True
        return (ws / "lemmata" / "runs.jsonl").is_file()

    def _confine_workspace_file(self, rel_or_abs: str) -> tuple[Path, str] | None:
        raw = (rel_or_abs or "").strip()
        if not raw:
            return None
        try:
            root = self.workspace.expanduser().resolve()
            cand = Path(raw).expanduser()
            resolved = cand.resolve() if cand.is_absolute() else (root / cand).resolve()
        except OSError:
            return None
        if not resolved.is_relative_to(root) or not resolved.is_file():
            return None
        rel = resolved.relative_to(root).as_posix()
        return resolved, rel

    def _collect_claim_entries(
        self, *, include_archived: bool = False, query: str = "", limit: int = _MAX_SEARCH_ITEMS
    ) -> list[dict[str, Any]]:
        nodes, edges = self._load_kg_nodes_and_edges()
        if not nodes:
            return []
        staleness_by_id = self._evaluate_staleness(nodes, edges)
        q = query.strip().lower()

        def _entry_sort_key(n: ClaimNode) -> tuple[int, int, int, str]:
            st = staleness_by_id.get(n.id)
            eff = effective_claim_status(n, st)
            if eff == EpistemicStatus.STALE:
                status_rank = 0
                sev_rank = 0 if (st is None or st.severity == "hard") else 1
            elif eff == EpistemicStatus.ACCEPTED:
                status_rank = 1
                sev_rank = 2
            else:
                status_rank = 2
                sev_rank = 2
            prio_rank = (
                0
                if n.priority == ClaimPriority.CORE
                else (1 if n.priority == ClaimPriority.SUPPORTING else 2)
            )
            return (prio_rank, status_rank, sev_rank, n.id.lower())

        ordered = sorted(nodes, key=_entry_sort_key)
        out: list[dict[str, Any]] = []
        for node in ordered:
            if not include_archived and node.priority == ClaimPriority.ARCHIVED and not q:
                continue
            eff_status = effective_claim_status(node, staleness_by_id.get(node.id))
            title = normalize_prose_escapes(node.title, single_line=True) or node.id
            summary = _first_paragraph_excerpt(node.statement, node.summary)
            cluster = (node.cluster or "").strip()
            tags_str = " ".join(node.tags)
            if q:
                hay = f"{node.id} {title} {summary} {cluster} {tags_str} {node.kind.value} {eff_status.value} {node.status.value}".lower()
                if q not in hay:
                    continue
            sources: list[str] = []
            for art in node.artifacts:
                hint = _format_artifact_source_hint(art)
                if hint and hint not in sources:
                    sources.append(hint)
                    if len(sources) >= 3:
                        break
            detail_parts = [node.kind.value, _format_claim_status(eff_status.value)]
            if cluster:
                detail_parts.append(cluster)
            preview_lines: list[str] = []
            if summary:
                preview_lines.append(truncate_word_boundary(summary, 280))
            if sources:
                preview_lines.append(f"Sources: {', '.join(sources)}")
            short_title = truncate_word_boundary(title, 72)
            label = f"{node.id} · {short_title}" if title != node.id else node.id
            item: dict[str, Any] = {
                "id": node.id,
                "label": label[:120],
                "detail": " · ".join(detail_parts)[:160],
                "icon": "check-circle" if eff_status == EpistemicStatus.ACCEPTED else "bookmark",
            }
            if preview_lines:
                item["preview"] = "\n".join(preview_lines)[:1000]
            out.append(item)
            if len(out) >= limit:
                break
        return out

    def _collect_study_entries(
        self, *, query: str = "", limit: int = _MAX_SEARCH_ITEMS
    ) -> list[dict[str, Any]]:
        try:
            listing = self.list_studies(filter_mode="active", include_thumbnails=False)
        except Exception:
            return []
        studies = listing.get("studies") or []
        if not studies:
            return []
        q = query.strip().lower()
        out: list[dict[str, Any]] = []
        for st in studies:
            study_id = str(st.get("study_id") or "").strip()
            title = normalize_prose_escapes(str(st.get("title") or study_id), single_line=True)
            if not study_id or not title:
                continue
            intent = normalize_prose_escapes(str(st.get("scientific_intent") or ""), single_line=True)
            varying = [str(v) for v in (st.get("varying_summary") or []) if str(v).strip()]
            source_files = [str(sf) for sf in (st.get("source_files") or []) if str(sf).strip()]
            if q:
                hay = f"{study_id} {title} {intent} {' '.join(varying)} {' '.join(source_files)}".lower()
                if q not in hay:
                    continue
            run_count = int(st.get("run_count") or 0)
            health = _format_study_health(st)
            run_word = "run" if run_count == 1 else "runs"
            detail_parts = [f"{run_count} {run_word}", health]
            if varying:
                detail_parts.append(varying[0])
            preview_lines: list[str] = []
            if intent and intent != title:
                preview_lines.append(truncate_word_boundary(intent, 280))
            if varying:
                preview_lines.append("Sweep: " + "; ".join(varying[:3]))
            if source_files:
                preview_lines.append("Scripts: " + ", ".join(source_files[:3]))
            item: dict[str, Any] = {
                "id": study_id,
                "label": title[:120],
                "detail": " · ".join(detail_parts)[:160],
                "icon": "layers",
            }
            if preview_lines:
                item["preview"] = "\n".join(preview_lines)[:1000]
            out.append(item)
            if len(out) >= limit:
                break
        return out

    def _collect_figure_entries(
        self, *, query: str = "", limit: int = _MAX_SEARCH_ITEMS
    ) -> list[dict[str, Any]]:
        q = query.strip().lower()
        seen_paths: set[str] = set()
        out: list[dict[str, Any]] = []

        def _maybe_add(
            raw_path: str,
            *,
            title: str = "",
            subtitle: str = "",
            caption: str = "",
            dims: tuple[int | None, int | None] = (None, None),
        ) -> bool:
            confined = self._confine_workspace_file(raw_path)
            if confined is None:
                return False
            _, rel_path = confined
            if rel_path in seen_paths:
                return False
            display_title = normalize_prose_escapes(title, single_line=True) or Path(rel_path).name
            clean_caption = normalize_prose_escapes(caption, single_line=True)
            if q:
                hay = f"{display_title} {rel_path} {subtitle} {clean_caption}".lower()
                if q not in hay:
                    return False
            seen_paths.add(rel_path)
            detail_parts = [rel_path]
            if subtitle:
                detail_parts.append(subtitle)
            preview_parts: list[str] = []
            if clean_caption:
                preview_parts.append(truncate_word_boundary(clean_caption, 280))
            w, h = dims
            if w and h:
                preview_parts.append(f"{w}×{h} px")
            item: dict[str, Any] = {
                "id": rel_path,
                "label": display_title[:120],
                "detail": " · ".join(detail_parts)[:160],
                "icon": "diamond",
            }
            if preview_parts:
                item["preview"] = "\n".join(preview_parts)[:1000]
            out.append(item)
            return len(out) >= limit

        with contextlib.suppress(Exception):
            listing = self.list_studies(filter_mode="active", include_thumbnails=False)
            for st in listing.get("studies") or []:
                st_title = normalize_prose_escapes(str(st.get("title") or ""), single_line=True)
                for fig in st.get("figure_items") or []:
                    if not isinstance(fig, dict):
                        continue
                    rel_fig = str(fig.get("path") or "").strip()
                    if not rel_fig:
                        continue
                    w = fig.get("width") if isinstance(fig.get("width"), int) else None
                    h = fig.get("height") if isinstance(fig.get("height"), int) else None
                    if _maybe_add(
                        rel_fig,
                        title=str(fig.get("title") or fig.get("name") or ""),
                        subtitle=st_title,
                        caption=str(fig.get("caption") or ""),
                        dims=(w, h),
                    ):
                        return out

        with contextlib.suppress(Exception):
            nodes, _ = self._load_kg_nodes_and_edges()
            for node in nodes:
                for art in node.artifacts:
                    if not art.file:
                        continue
                    ext = Path(art.file).suffix.lower()
                    if ext not in {*_IMAGE_MIME_BY_EXT, ".svg", ".pdf"}:
                        continue
                    if _maybe_add(
                        art.file,
                        title=art.anchor or Path(art.file).stem.replace("_", " ").replace("-", " "),
                        subtitle=f"Claim {node.id}",
                    ):
                        return out

        return out

    def build_mention_sources(self) -> list[dict[str, Any]]:
        """Build Acpira `mentions/set` source descriptors for this workspace.

        Returns an empty list for non-Lemmata workspaces so bare `@` keeps listing workspace files directly.
        """
        if not self.is_lemmata_workspace():
            return []

        sources: list[dict[str, Any]] = []
        claim_items = self._collect_claim_entries(limit=_MAX_CACHED_CLAIMS)
        if claim_items or (self.workspace / "lemmata" / "claims").is_dir():
            sources.append(
                {
                    "id": "claims",
                    "label": "Claims",
                    "description": "Knowledge Map claims, assumptions, and derivations",
                    "icon": "bookmark",
                    "aliases": ["claim", "claims", "kg", "c"],
                    "searchMethod": "mentions.search",
                    "resolveMethod": "mentions.resolve",
                    "items": claim_items,
                }
            )

        study_items = self._collect_study_entries(limit=_MAX_CACHED_STUDIES)
        if study_items:
            sources.append(
                {
                    "id": "studies",
                    "label": "Studies",
                    "description": "Tracked simulation sweeps and parameter studies",
                    "icon": "layers",
                    "aliases": ["study", "studies", "sweep", "run"],
                    "searchMethod": "mentions.search",
                    "resolveMethod": "mentions.resolve",
                    "items": study_items,
                }
            )

        figure_items = self._collect_figure_entries(limit=_MAX_CACHED_FIGURES)
        if figure_items:
            sources.append(
                {
                    "id": "figures",
                    "label": "Figures",
                    "description": "Generated plots and study figures",
                    "icon": "diamond",
                    "aliases": ["fig", "figs", "figure", "figures", "plot"],
                    "searchMethod": "mentions.search",
                    "resolveMethod": "mentions.resolve",
                    "items": figure_items,
                }
            )

        return sources

    def search_mention_items(self, source_id: str, query: str = "") -> list[dict[str, Any]]:
        """Handle Acpira `@` mention dynamic search (`mentions.search`)."""
        src = (source_id or "").strip().lower()
        if src == "claims":
            return self._collect_claim_entries(include_archived=True, query=query, limit=_MAX_SEARCH_ITEMS)
        if src == "studies":
            return self._collect_study_entries(query=query, limit=_MAX_SEARCH_ITEMS)
        if src == "figures":
            return self._collect_figure_entries(query=query, limit=_MAX_SEARCH_ITEMS)
        return []

    def _build_claim_draft(self, claim_id: str) -> dict[str, Any] | None:
        cid = (claim_id or "").strip()
        if not cid:
            return None
        claim_md = self.workspace / "lemmata" / "claims" / f"{cid}.md"
        if not claim_md.is_file():
            return None
        try:
            node, _ = parse_claim_markdown(claim_md.read_text(encoding="utf-8"), default_id=cid)
        except Exception:
            return None

        all_nodes, all_edges = self._load_kg_nodes_and_edges()
        staleness_by_id = self._evaluate_staleness(all_nodes, all_edges)
        eff_status = effective_claim_status(node, staleness_by_id.get(node.id))
        title = normalize_prose_escapes(node.title, single_line=True) or node.id
        lines = [
            f"[{node.id}] {title}",
            f"Kind: {node.kind.value} | Status: {eff_status.value} | File: lemmata/claims/{node.id}.md",
        ]
        if node.cluster and node.cluster.strip():
            lines.append(f"Section: {node.cluster.strip()}")
        statement = (node.statement or "").strip()
        summary = (node.summary or "").strip()
        body = statement or summary
        if body:
            lines.append("")
            lines.append(truncate_word_boundary(body, 2400))
        sources: list[str] = []
        seen_src: set[str] = set()
        for art in node.artifacts:
            hint = _format_artifact_source_hint(art)
            if hint and hint not in seen_src:
                seen_src.add(hint)
                sources.append(hint)
        if sources:
            lines.append("")
            lines.append("Sources:")
            lines.extend(f"- {s}" for s in sources[:8])

        ctx: dict[str, Any] = {
            "sourceId": "plugin:lemmata:claims",
            "sourceName": "Lemmata · Claim",
            "uri": f"lemmata/claims/{node.id}.md",
        }
        if title != node.id:
            ctx["comment"] = truncate_word_boundary(title, 120)
        return {
            "kind": "text",
            "name": node.id,
            "text": "\n".join(lines),
            "context": ctx,
        }

    def _build_study_draft(
        self, *, study_id: str | None = None, title: str | None = None, fallback_text: str | None = None
    ) -> dict[str, Any] | None:
        matched: dict[str, Any] | None = None
        with contextlib.suppress(Exception):
            listing = self.list_studies(filter_mode="all", include_thumbnails=False)
            studies = listing.get("studies") or []
            if study_id:
                for st in studies:
                    if str(st.get("study_id") or "") == study_id:
                        matched = st
                        break
            if matched is None and title:
                t_norm = re.sub(r"\s+", " ", title).strip().lower()
                for st in studies:
                    st_t = normalize_prose_escapes(str(st.get("title") or ""), single_line=True).lower()
                    if st_t == t_norm or (t_norm and t_norm in st_t):
                        matched = st
                        break

        if matched is None:
            if not fallback_text:
                return None
            clean_title = _compact_label(title or "Study", 32)
            return {
                "kind": "text",
                "name": clean_title,
                "text": fallback_text.strip(),
                "context": {
                    "sourceId": "plugin:lemmata:studies",
                    "sourceName": "Lemmata · Study",
                    **({"comment": truncate_word_boundary(title, 120)} if title else {}),
                },
            }

        st_title = normalize_prose_escapes(str(matched.get("title") or matched.get("study_id") or "Study"), single_line=True)
        run_count = int(matched.get("run_count") or 0)
        health = _format_study_health(matched)
        lines = [
            f"Study: {st_title}",
            f"Study ID: {matched.get('study_id')} | Runs: {run_count} | Status: {health}",
        ]
        intent = normalize_prose_escapes(str(matched.get("scientific_intent") or ""), single_line=True)
        if intent and intent != st_title:
            lines.append(f"Intent: {intent}")
        varying = [str(v) for v in (matched.get("varying_summary") or []) if str(v).strip()]
        if varying:
            lines.append("Sweep axes: " + "; ".join(varying))
        source_files = [str(sf) for sf in (matched.get("source_files") or []) if str(sf).strip()]
        if source_files:
            lines.append("Scripts: " + ", ".join(source_files[:6]))
        data_files = [
            str(df.get("path") or "")
            for df in (matched.get("data_files") or [])
            if isinstance(df, dict) and str(df.get("path") or "").strip()
        ]
        if data_files:
            lines.append("Data files: " + ", ".join(data_files[:6]))
        fig_paths = [
            str(f.get("path") or "")
            for f in (matched.get("figure_items") or [])
            if isinstance(f, dict) and str(f.get("path") or "").strip()
        ]
        if fig_paths:
            lines.append("Figures: " + ", ".join(fig_paths[:6]))

        return {
            "kind": "text",
            "name": _compact_label(st_title, 32),
            "text": "\n".join(lines),
            "context": {
                "sourceId": "plugin:lemmata:studies",
                "sourceName": "Lemmata · Study",
                "comment": truncate_word_boundary(st_title, 120),
            },
        }

    def _build_figure_draft(self, raw_path: str) -> dict[str, Any] | None:
        confined = self._confine_workspace_file(raw_path)
        if confined is None:
            return None
        resolved, rel_path = confined
        mime = _IMAGE_MIME_BY_EXT.get(resolved.suffix.lower())
        if mime is not None:
            try:
                raw_bytes = resolved.read_bytes()
            except OSError:
                raw_bytes = b""
            if raw_bytes and len(raw_bytes) <= _MAX_INLINE_IMAGE_BYTES:
                return {
                    "kind": "image",
                    "mimeType": mime,
                    "data": base64.b64encode(raw_bytes).decode("ascii"),
                    "name": resolved.name,
                }
        return {
            "kind": "file",
            "uri": resolved.as_uri(),
            "name": rel_path,
        }

    def _build_section_draft(
        self,
        index_str: str,
        label: str,
        fallback_text: str,
        claim_ids: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        clean_label = re.sub(r"\s+", " ", (label or "").strip())
        name = f"§{index_str}: {_compact_label(clean_label, 28)}" if clean_label else f"§{index_str}"
        lines = [f"Knowledge Map Section {name}"]
        explicit_ids = [str(c).strip() for c in (claim_ids or []) if isinstance(c, str) and str(c).strip()]
        with contextlib.suppress(Exception):
            nodes, edges = self._load_kg_nodes_and_edges()
            staleness_by_id = self._evaluate_staleness(nodes, edges)
            by_id = {n.id: n for n in nodes}
            matched = [by_id[cid] for cid in dict.fromkeys(explicit_ids) if cid in by_id]
            if not matched and clean_label:
                lbl_lower = clean_label.lower()
                matched = [
                    n
                    for n in nodes
                    if (n.cluster or "").strip().lower() == lbl_lower
                    or (
                        len(lbl_lower) >= 6
                        and (n.cluster or "").strip().lower().startswith(lbl_lower.rstrip("…"))
                    )
                ]
            if matched:
                lines.append("")
                for n in matched[:12]:
                    t = normalize_prose_escapes(n.title, single_line=True) or n.id
                    eff_st = effective_claim_status(n, staleness_by_id.get(n.id))
                    lines.append(
                        f"- [{n.id}] {t} ({n.kind.value}, {eff_st.value}) — lemmata/claims/{n.id}.md"
                    )
        if len(lines) == 1:
            lines.append(fallback_text.strip())
        return {
            "kind": "text",
            "name": name,
            "text": "\n".join(lines),
            "context": {
                "sourceId": "plugin:lemmata:sections",
                "sourceName": "Lemmata · Section",
                **({"comment": truncate_word_boundary(clean_label, 120)} if clean_label else {}),
            },
        }

    def _build_edge_draft(
        self, src_id: str, tgt_id: str, relation: str, fallback_text: str
    ) -> dict[str, Any]:
        clean_rel = re.sub(r"\s+", " ", (relation or "").strip())
        name = f"{src_id} → {tgt_id}"
        lines = [f"Knowledge Map Link: {src_id} → {tgt_id}" + (f" ({clean_rel})" if clean_rel else "")]
        with contextlib.suppress(Exception):
            nodes, edges = self._load_kg_nodes_and_edges()
            staleness_by_id = self._evaluate_staleness(nodes, edges)
            by_id = {n.id: n for n in nodes}
            for cid in (src_id, tgt_id):
                n = by_id.get(cid)
                if n is not None:
                    t = normalize_prose_escapes(n.title, single_line=True) or n.id
                    eff_st = effective_claim_status(n, staleness_by_id.get(n.id))
                    lines.append(
                        f"- [{n.id}] {t} ({n.kind.value}, {eff_st.value}) — lemmata/claims/{n.id}.md"
                    )
            for e in edges:
                if e.source == src_id and e.target == tgt_id and (e.note or "").strip():
                    lines.append(f"Note: {e.note.strip()}")
                    break
        if len(lines) == 1:
            lines.append(fallback_text.strip())
        return {
            "kind": "text",
            "name": name,
            "text": "\n".join(lines),
            "context": {
                "sourceId": "plugin:lemmata:links",
                "sourceName": "Lemmata · Link",
                **({"comment": clean_rel} if clean_rel else {}),
            },
        }

    def resolve_mention_draft(self, source_id: str, item_id: str) -> dict[str, Any] | None:
        """Handle Acpira `@` mention draft resolution (`mentions.resolve`)."""
        src = (source_id or "").strip().lower()
        ident = (item_id or "").strip()
        if not ident:
            return None
        if src == "claims":
            return self._build_claim_draft(ident)
        if src == "studies":
            return self._build_study_draft(study_id=ident)
        if src == "figures":
            return self._build_figure_draft(ident)
        return None

    def build_quote_drafts(
        self,
        text: str,
        *,
        claim_ids: Sequence[str] | None = None,
        quote: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Build structured Acpira `Draft` attachment(s) for an external workbench quote."""
        clean_text = (text or "").strip()
        meta = quote if isinstance(quote, dict) else {}
        kind = str(meta.get("kind") or "").strip().lower()

        # 1. Explicit structured figure(s) or parsed Figure "..." (<path>)
        if kind == "figures" and isinstance(meta.get("paths"), list):
            fig_drafts: list[dict[str, Any]] = []
            seen_figs: set[str] = set()
            for raw_p in meta["paths"]:
                p_str = str(raw_p).strip()
                if not p_str or p_str in seen_figs:
                    continue
                seen_figs.add(p_str)
                fd = self._build_figure_draft(p_str)
                if fd is not None:
                    fig_drafts.append(fd)
            if fig_drafts:
                return fig_drafts

        fig_path = str(meta.get("path") or "").strip() if kind == "figure" else ""
        if not fig_path:
            m_fig = _FIGURE_QUOTE_RE.match(clean_text)
            if m_fig:
                fig_path = m_fig.group("path").strip()
        if fig_path:
            fig_draft = self._build_figure_draft(fig_path)
            if fig_draft is not None:
                return [fig_draft]

        # 2. Section quote(s) (§N: Label) — check before claim_ids so quoting sections stages section chips
        if kind == "sections" and isinstance(meta.get("sections"), list):
            sec_drafts: list[dict[str, Any]] = []
            for entry in meta["sections"]:
                if not isinstance(entry, dict):
                    continue
                sec_cids = entry.get("claim_ids") if isinstance(entry.get("claim_ids"), list) else None
                sec_drafts.append(
                    self._build_section_draft(
                        str(entry.get("index") or "1"),
                        str(entry.get("label") or ""),
                        clean_text,
                        claim_ids=sec_cids,
                    )
                )
            if sec_drafts:
                return sec_drafts

        if kind == "section":
            return [
                self._build_section_draft(
                    str(meta.get("index") or "1"),
                    str(meta.get("label") or ""),
                    clean_text,
                    claim_ids=claim_ids,
                )
            ]
        m_sec = _SECTION_QUOTE_RE.match(clean_text)
        if m_sec:
            return [
                self._build_section_draft(
                    m_sec.group("index"),
                    m_sec.group("label") or "",
                    clean_text,
                    claim_ids=claim_ids,
                )
            ]

        # 3. Edge / link quote(s) (SRC → TGT, relation)
        if kind == "edges" and isinstance(meta.get("edges"), list):
            edge_drafts: list[dict[str, Any]] = []
            for entry in meta["edges"]:
                if not isinstance(entry, dict):
                    continue
                src_s = str(entry.get("source") or "").strip()
                tgt_s = str(entry.get("target") or "").strip()
                if not src_s or not tgt_s:
                    continue
                edge_drafts.append(
                    self._build_edge_draft(
                        src_s,
                        tgt_s,
                        str(entry.get("relation") or ""),
                        clean_text,
                    )
                )
            if edge_drafts:
                return edge_drafts

        if kind == "edge" and meta.get("source") and meta.get("target"):
            return [
                self._build_edge_draft(
                    str(meta["source"]).strip(),
                    str(meta["target"]).strip(),
                    str(meta.get("relation") or ""),
                    clean_text,
                )
            ]
        m_edge = _EDGE_QUOTE_RE.match(clean_text)
        if m_edge:
            return [
                self._build_edge_draft(
                    m_edge.group("src"),
                    m_edge.group("tgt"),
                    m_edge.group("rel") or "",
                    clean_text,
                )
            ]

        # 4. Explicit or claim_ids-tagged Knowledge Map claim(s)
        cleaned_cids = [str(c).strip() for c in (claim_ids or []) if isinstance(c, str) and str(c).strip()]
        if kind == "claim" and isinstance(meta.get("id"), str) and meta["id"].strip():
            cid = meta["id"].strip()
            if cid not in cleaned_cids:
                cleaned_cids.insert(0, cid)
        if cleaned_cids:
            claim_drafts: list[dict[str, Any]] = []
            seen_cids: set[str] = set()
            for cid in cleaned_cids:
                if cid in seen_cids:
                    continue
                seen_cids.add(cid)
                cd = self._build_claim_draft(cid)
                if cd is not None:
                    claim_drafts.append(cd)
            if claim_drafts:
                return claim_drafts

        # 5. Study quote(s) (explicit or parsed Study "...")
        if kind == "studies" and isinstance(meta.get("study_ids"), list):
            st_drafts: list[dict[str, Any]] = []
            seen_sids: set[str] = set()
            for raw_sid in meta["study_ids"]:
                sid_str = str(raw_sid).strip()
                if not sid_str or sid_str in seen_sids:
                    continue
                seen_sids.add(sid_str)
                sd = self._build_study_draft(study_id=sid_str)
                if sd is not None:
                    st_drafts.append(sd)
            if st_drafts:
                return st_drafts

        if kind == "study":
            st_draft = self._build_study_draft(
                study_id=str(meta.get("study_id") or "").strip() or None,
                title=str(meta.get("title") or "").strip() or None,
                fallback_text=clean_text,
            )
            if st_draft is not None:
                return [st_draft]
        else:
            m_study = _STUDY_QUOTE_RE.match(clean_text)
            if m_study:
                st_draft = self._build_study_draft(
                    title=m_study.group("title").strip(),
                    fallback_text=clean_text,
                )
                if st_draft is not None:
                    return [st_draft]

        # 6. Generic structured quote draft
        return [
            {
                "kind": "text",
                "name": _compact_label(clean_text.strip("()"), 32),
                "text": clean_text,
                "context": {
                    "sourceId": "plugin:lemmata:quote",
                    "sourceName": "Lemmata · Quote",
                },
            }
        ]
