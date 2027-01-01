"""Living knowledge graph feed, DAG layout, proposals, and provenance checks."""

from __future__ import annotations

import logging
import math
import re
import uuid
from collections import defaultdict, deque
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from lemmata_core import (
    ArtifactRef,
    ClaimCrosscheck,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    RunCard,
    StudyViewSpec,
    clean_figure_caption,
    normalize_prose_escapes,
    normalize_regime_values,
    parse_card_template,
    parse_claim_priority,
    parse_claim_status,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    compute_research_frontier,
    derive_core_order_map,
    effective_claim_status,
    evaluate_graph_staleness,
    list_active_work,
    load_crosschecks,
    parse_claim_file,
)
from lemmata_kg.activity import serialize_activity_with_progress
from lemmata_kg.observation import load_state
from lemmata_kg.review_findings import review_findings

from lemmata_cli.figure_render import resolve_rendered_figure_path, warm_rendered_figures
from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import (
    _PRIORITY_SORT_ORDER,
    _STATUS_SORT_ORDER,
    _UUID_RE,
    CARD_PREVIEW_WIDTH,
    IMAGE_EXTENSIONS,
    RASTER_PREVIEW_EXTENSIONS,
    _clean_proposal_text,
    _extract_first_prose_paragraph,
    _is_numeric,
    _read_json_safe,
    _summarize_proposal_changes,
    _vscode_file_uri,
    format_physics_key,
    format_regime_value,
)

_TAKEAWAY_MAX_CHARS = 240
_SINGLE_SENTENCE_MAX_CHARS = 480
_FALLBACK_MAX_CHARS = 360
_EXPLICIT_SUMMARY_MAX_CHARS = 360
_ABBREV_END_RE = re.compile(
    r"(?:^|\s)(?:fig|figs|eq|eqs|ref|refs|sec|secs|app|al|e\.g|i\.e|vs|approx|no|vol)\.$",
    re.IGNORECASE,
)
_TEX_WRAPPER_CMD_RE = re.compile(
    r"\\(?:mathrm|text|textrm|textbf|textit|mathcal|mathbf|mathit|mathsf|mathtt|"
    r"operatorname|tilde|widetilde|hat|widehat|bar|overline|underline|vec|bm|boldsymbol|left|right)\b"
)
_TEX_SPACE_CMD_RE = re.compile(r"\\(?:[,;:! ]|q?quad\b)")
_TEX_ESCAPED_PUNCT_RE = re.compile(r"\\([%&_#$])")
_TEX_SYMBOL_CMD_RE = re.compile(r"\\[A-Za-z]+")
_MATH_SPAN_RE = re.compile(r"\$\$(.*?)\$\$|\$([^$]*?)\$", re.DOTALL)
_REGIME_UNIT_SUFFIX_RE = re.compile(
    r"(?:^|[_\-\s])(?:thz|ghz|mhz|khz|hz|fs|ps|ns|us|ms|s|mk|k|tev|gev|mev|kev|uev|ev|"
    r"rad|deg|dbm|db|mv|v|ma|a|mt|t|pa|j|w)$",
    re.IGNORECASE,
)


def _visible_math_text(inner: str) -> str:
    cleaned = _TEX_WRAPPER_CMD_RE.sub("", inner)
    cleaned = _TEX_SPACE_CMD_RE.sub(" ", cleaned)
    cleaned = _TEX_ESCAPED_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = _TEX_SYMBOL_CMD_RE.sub("x", cleaned)
    cleaned = cleaned.replace("{", "").replace("}", "").replace("^", "").replace("_", "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _visible_text_len(text: str) -> int:
    """Return approximate human-readable visible character count (stripping LaTeX markup overhead)."""
    if not text:
        return 0

    def _replace_math(match: re.Match[str]) -> str:
        inner = match.group(1) if match.group(1) is not None else (match.group(2) or "")
        return _visible_math_text(inner)

    plain = _MATH_SPAN_RE.sub(_replace_math, text)
    plain = _TEX_ESCAPED_PUNCT_RE.sub(r"\1", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    return len(plain)


def _cap_takeaway_latex_safe(
    text: str,
    max_chars: int = _TAKEAWAY_MAX_CHARS,
    *,
    single_sentence_grace_chars: int = _SINGLE_SENTENCE_MAX_CHARS,
) -> str:
    """Cap takeaway prose by visible character length without breaking `$...$` or `` `...` ``."""
    if _visible_text_len(text) <= max_chars:
        return text

    in_math = False
    in_code = False
    sentence_ends: list[int] = []
    safe_spaces: list[int] = []
    first_math_open: int | None = None

    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "\\" and in_math and i + 1 < n:
            i += 2
            continue
        if ch == "`" and not in_math:
            in_code = not in_code
            i += 1
            continue
        if ch == "$" and not in_code:
            if not in_math and first_math_open is None:
                first_math_open = i
            in_math = not in_math
            i += 1
            continue
        if not in_math and not in_code:
            if ch.isspace():
                safe_spaces.append(i)
            if ch in ".!?":
                nxt = text[i + 1] if i + 1 < n else " "
                prev = text[i - 1] if i > 0 else ""
                is_decimal = ch == "." and prev.isdigit() and nxt.isdigit()
                if (nxt.isspace() or i + 1 == n) and not is_decimal:
                    prefix = text[: i + 1]
                    if not _ABBREV_END_RE.search(prefix):
                        sentence_ends.append(i + 1)
        i += 1

    fitting_sentences = [
        end for end in sentence_ends if _visible_text_len(text[:end]) <= max_chars
    ]
    if fitting_sentences:
        chosen = fitting_sentences[min(1, len(fitting_sentences) - 1)]
        if chosen >= 15:
            return text[:chosen].strip()

    # Preserve a single complete opening sentence up to the grace ceiling instead of chopping mid-sentence.
    if sentence_ends:
        first_end = sentence_ends[0]
        if _visible_text_len(text[:first_end]) <= max(max_chars, single_sentence_grace_chars):
            return text[:first_end].strip()

    fallback_budget = max(max_chars, _FALLBACK_MAX_CHARS)
    for sp in reversed(safe_spaces):
        head = text[:sp].rstrip(" ,;:-(")
        if (
            head
            and _visible_text_len(head) + 1 <= fallback_budget
            and head.count("$") % 2 == 0
            and head.count("`") % 2 == 0
        ):
            return f"{head}…"

    if first_math_open is not None and first_math_open > 0:
        head = text[:first_math_open].rstrip(" ,;:-(")
        if head and _visible_text_len(head) + 1 <= fallback_budget:
            return f"{head}…"

    cut = max(1, min(len(text), fallback_budget - 1))
    while cut > 1 and _visible_text_len(text[:cut]) + 1 > fallback_budget:
        cut -= 1
    return text[:cut].rstrip(" ,;:-(") + "…"


def _derive_takeaway(statement: str, legacy_summary: str = "") -> str:
    """Return a concise slide takeaway without mid-sentence truncation on short explicit summaries.

    Preserves a concise explicit `summary` (`<= 360` visible chars) or complete opening sentence
    in full; longer passages prefer clean sentence-boundary truncation.
    """
    raw_summary = (legacy_summary or "").strip()
    if raw_summary:
        clean_summary = re.sub(
            r"\s+", " ", normalize_prose_escapes(raw_summary, single_line=True)
        ).strip()
        if clean_summary:
            if _visible_text_len(clean_summary) <= _EXPLICIT_SUMMARY_MAX_CHARS:
                return clean_summary
            return _cap_takeaway_latex_safe(clean_summary, max_chars=_EXPLICIT_SUMMARY_MAX_CHARS)

    first = _extract_first_prose_paragraph(statement)
    if first:
        return _cap_takeaway_latex_safe(first)
    return ""


def _canonical_regime_key(key: str) -> str:
    """Normalize a physical regime key for case/separator/unit-suffix deduplication."""
    cleaned = str(key).strip().lower()
    cleaned = cleaned.replace("/", "_over_")
    cleaned = _REGIME_UNIT_SUFFIX_RE.sub("", cleaned)
    return re.sub(r"[^a-z0-9]+", "", cleaned)


def _base_symbol_key(canon_key: str) -> str:
    """Strip trailing numeric state/transition indices (e.g. `g01` -> `g`) when alpha prefix exists."""
    base = re.sub(r"\d+$", "", canon_key)
    return base if base else canon_key


def _regime_values_equivalent(val_a: Any, val_b: Any) -> bool:
    if isinstance(val_a, bool) or isinstance(val_b, bool):
        return isinstance(val_a, bool) and isinstance(val_b, bool) and val_a == val_b
    if _is_numeric(val_a) and _is_numeric(val_b):
        return math.isclose(float(val_a), float(val_b), rel_tol=1e-6, abs_tol=1e-12)
    return str(val_a).strip().lower() == str(val_b).strip().lower()


def _is_scalar_regime_constant(value: Any) -> bool:
    """Return True iff `value` is a scalar physical constant (not a sweep list, range, or dict)."""
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return _is_numeric(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return False
        return not (
            (stripped.startswith("[") and stripped.endswith("]"))
            or (stripped.startswith("{") and stripped.endswith("}"))
        )
    return False


def _is_regime_band(value: Any) -> bool:
    if isinstance(value, list):
        return len(value) == 2 and all(_is_numeric(endpoint) for endpoint in value)
    if isinstance(value, dict):
        return value.keys() == {"min", "max"} and all(
            _is_numeric(endpoint) for endpoint in value.values()
        )
    return False


class _KnowledgeMixin(_ServiceBase):
    if TYPE_CHECKING:
        def _load_study_runs(self) -> list[RunCard]: ...

        def _group_runs_by_study(
            self, runs: list[RunCard]
        ) -> dict[str, tuple[str, list[RunCard]]]: ...

        def _load_workspace_view_specs(
            self,
        ) -> tuple[list[tuple[Path, StudyViewSpec]], list[dict[str, str]]]: ...

        def _discover_custom_views(
            self,
            study_id: str,
            study_title: str,
            study_tags: list[str],
            run_view_paths: list[str],
            *,
            preloaded_workspace_views: tuple[
                list[tuple[Path, StudyViewSpec]], list[dict[str, str]]
            ]
            | None = None,
        ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]: ...

    def _load_kg_nodes_and_edges(self) -> tuple[list[ClaimNode], list[KnowledgeEdge]]:
        nodes, edges, _ = self._load_kg_with_errors()
        return nodes, edges

    def _load_kg_with_errors(
        self,
    ) -> tuple[list[ClaimNode], list[KnowledgeEdge], list[dict[str, str]]]:
        claims_dir = self.workspace / "lemmata" / "claims"
        if not claims_dir.is_dir():
            return [], [], []
        nodes: list[ClaimNode] = []
        edges: list[KnowledgeEdge] = []
        parse_errors: list[dict[str, str]] = []
        for md_path in sorted(claims_dir.glob("*.md")):
            try:
                node, node_edges = parse_claim_file(md_path, default_id=md_path.stem)
                nodes.append(node)
                edges.extend(node_edges)
            except (ValueError, yaml.YAMLError, OSError) as exc:
                parse_errors.append({"file": md_path.name, "error": str(exc)})
        return nodes, edges, parse_errors

    def _format_artifact_chip(
        self,
        art: ArtifactRef,
        *,
        skip_thumbnail_paths: set[str] | None = None,
    ) -> dict[str, Any]:
        meta = {
            "role": art.role,
            "line_end": art.line_end,
            "human_label": art.label,
            "anchor": art.anchor,
        }
        if art.file:
            rel_path = self._normalize_rel_path(art.file) or art.file
            p = Path(rel_path)
            is_img = p.suffix.lower() in IMAGE_EXTENSIONS
            label = p.name + (f":{art.line_start}" if art.line_start else "")
            omit_thumb = skip_thumbnail_paths is not None and rel_path in skip_thumbnail_paths
            return {
                "kind": "plot" if is_img else "file",
                "label": label,
                "path": rel_path,
                "target": rel_path,
                "line_start": art.line_start,
                "full_url": self._api_file_url(rel_path),
                "vscode_uri": _vscode_file_uri(self.workspace, rel_path, art.line_start),
                "thumbnail_data_uri": (
                    self._cached_thumbnail_data_uri(art.file)
                    if (is_img and not omit_thumb)
                    else None
                ),
                **meta,
            }
        if art.hdf5_path:
            file_part, _, dset = art.hdf5_path.partition("#")
            rel_file = self._normalize_rel_path(file_part) or file_part
            return {
                "kind": "hdf5",
                "label": f"{Path(rel_file).name}#{dset}" if dset else Path(rel_file).name,
                "path": rel_file,
                "target": f"{rel_file}#{dset}" if dset else rel_file,
                "line_start": art.line_start,
                "full_url": self._api_file_url(rel_file),
                "vscode_uri": _vscode_file_uri(self.workspace, rel_file),
                "thumbnail_data_uri": None,
                **meta,
            }
        if art.arxiv_id:
            return {
                "kind": "paper",
                "label": f"arXiv:{art.arxiv_id}",
                "path": None,
                "target": f"https://arxiv.org/abs/{art.arxiv_id}",
                "line_start": None,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
                **meta,
            }
        if art.doi:
            return {
                "kind": "paper",
                "label": f"DOI:{art.doi}",
                "path": None,
                "target": f"https://doi.org/{art.doi}",
                "line_start": None,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
                **meta,
            }
        if art.zotero_key:
            return {
                "kind": "paper",
                "label": f"Zotero:{art.zotero_key}",
                "path": None,
                "target": art.zotero_key,
                "line_start": None,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
                **meta,
            }
        if art.run_id:
            run_label = "Linked run" if _UUID_RE.match(art.run_id) else art.run_id
            return {
                "kind": "run",
                "label": run_label,
                "path": None,
                "target": art.run_id,
                "line_start": None,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
                **meta,
            }
        return {
            "kind": "ref",
            "label": "artifact",
            "path": None,
            "target": "",
            "line_start": None,
            "full_url": None,
            "vscode_uri": None,
            "thumbnail_data_uri": None,
            **meta,
        }

    @staticmethod
    def _read_image_dimensions(path: Path) -> tuple[int | None, int | None]:
        if not path.is_file() or path.suffix.lower() == ".svg":
            return None, None
        try:
            from PIL import Image

            with Image.open(path) as img:
                w, h = img.size
                return int(w), int(h)
        except Exception:
            return None, None

    @staticmethod
    def _logical_figure_key(rel_path: str) -> tuple[str, str]:
        p = Path(rel_path)
        parent_parts = [
            part.lower()
            for part in p.parts[:-1]
            if part.lower() not in {".latex-out", "output", "outputs", "manuscript_panels"}
        ]
        return ("/".join(parent_parts), p.stem.lower())

    def _load_figure_captions_map(self) -> dict[str, str]:
        loader = getattr(self, "_load_figure_registry", None)
        if not callable(loader):
            return {}
        registry = loader()
        if not isinstance(registry, Mapping):
            return {}
        captions: dict[str, str] = {}
        for rel_fig, meta in registry.items():
            if not isinstance(rel_fig, str) or not isinstance(meta, Mapping):
                continue
            cap = clean_figure_caption(meta.get("caption"), rel_fig)
            if not cap:
                continue
            captions[rel_fig] = cap
        return captions

    def _build_figure_previews(
        self,
        artifacts: list[ArtifactRef],
        *,
        figure_captions: Mapping[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        previews: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        seen_logical: dict[tuple[str, str], int] = {}
        reg_captions = figure_captions or {}
        for art in artifacts:
            if not art.file:
                continue
            rel_path = self._normalize_rel_path(art.file)
            if not rel_path:
                continue
            suffix = Path(rel_path).suffix.lower()
            render_rel: str | None = None
            source_path: str | None = None
            if suffix in IMAGE_EXTENSIONS:
                render_rel = rel_path
            elif suffix in {".tex", ".pdf"}:
                rendered = resolve_rendered_figure_path(
                    self.workspace, rel_path, allow_compile=True
                )
                if rendered is not None:
                    render_rel = self._normalize_rel_path(rendered)
                    source_path = rel_path
            if not render_rel or render_rel in seen_paths:
                continue
            logical_key = self._logical_figure_key(source_path or render_rel)
            if logical_key in seen_logical:
                existing_idx = seen_logical[logical_key]
                existing_is_cached_render = previews[existing_idx]["path"].startswith(
                    ".lemmata/rendered_figures/"
                )
                new_is_cached_render = render_rel.startswith(".lemmata/rendered_figures/")
                if not (new_is_cached_render and not existing_is_cached_render):
                    continue
                replace_idx: int | None = existing_idx
            else:
                replace_idx = None

            seen_paths.add(render_rel)
            render_suffix = Path(render_rel).suffix.lower()
            width, height = self._read_image_dimensions(self.workspace / render_rel)
            full_url = self._api_file_url(render_rel)
            preview_url = (
                self._api_file_url(render_rel, width=CARD_PREVIEW_WIDTH)
                if render_suffix in RASTER_PREVIEW_EXTENSIONS
                else full_url
            )
            primary_path = source_path or render_rel
            caption = clean_figure_caption(art.label, source_path, render_rel)
            if not caption:
                caption = clean_figure_caption(
                    reg_captions.get(primary_path) or reg_captions.get(render_rel),
                    source_path,
                    render_rel,
                )
            if not caption and replace_idx is not None:
                caption = str(previews[replace_idx].get("caption") or "")
            entry: dict[str, Any] = {
                "path": render_rel,
                "name": Path(primary_path).name,
                "data_uri": self._cached_thumbnail_data_uri(render_rel),
                "preview_url": preview_url,
                "full_url": full_url,
                "width": width,
                "height": height,
            }
            if caption:
                entry["caption"] = caption
            if source_path is not None:
                entry["source_path"] = source_path
            if replace_idx is not None:
                previews[replace_idx] = entry
            else:
                seen_logical[logical_key] = len(previews)
                previews.append(entry)
        return previews

    @staticmethod
    def _format_regime_chips(
        regime: dict[str, Any], *, convention_labels: dict[str, str] | None = None
    ) -> list[str]:
        chips: list[str] = []
        for k, v in regime.items():
            label = format_physics_key(k, convention_labels=convention_labels)
            if isinstance(v, list) and v and all(_is_regime_band(band) for band in v):
                bands = " ∪ ".join(format_regime_value(band) for band in v)
                chips.append(f"{label}: {bands}")
            elif isinstance(v, list) and len(v) == 2:
                chips.append(f"{label}: {format_regime_value(v[0])}–{format_regime_value(v[1])}")
            elif isinstance(v, dict) and set(v.keys()) <= {"min", "max"} and v:
                if "min" in v and "max" in v:
                    chips.append(
                        f"{label}: {format_regime_value(v['min'])}–{format_regime_value(v['max'])}"
                    )
                elif "min" in v:
                    chips.append(f"{label} ≥ {format_regime_value(v['min'])}")
                else:
                    chips.append(f"{label} ≤ {format_regime_value(v['max'])}")
            else:
                formatted = format_regime_value(v)
                if isinstance(formatted, str) and (
                    "=" in formatted or "≥" in formatted or "≤" in formatted
                ):
                    chips.append(f"{label}: {formatted}")
                else:
                    chips.append(f"{label} = {formatted}")
        return chips

    @staticmethod
    def _merge_linked_run_regime(
        node: ClaimNode,
        runs_by_id: dict[str, RunCard],
        conv_labels: dict[str, str],
        shared_run_ids: set[str],
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Fill in physical constants common to runs scoped exclusively to this claim.

        A shared run can contain parameters relevant to different claims. Its run-level
        metadata cannot establish individual claim scope.
        """
        clean_regime = normalize_regime_values(node.regime)
        existing_canon = {_canonical_regime_key(k) for k in clean_regime}
        existing_canon_entries: list[tuple[str, str, Any]] = [
            (_canonical_regime_key(k), _base_symbol_key(_canonical_regime_key(k)), v)
            for k, v in clean_regime.items()
        ]

        linked_runs: list[RunCard] = []
        seen_rids: set[str] = set()
        for art in node.artifacts:
            rid = (art.run_id or "").strip()
            if rid and rid not in seen_rids and rid in runs_by_id:
                seen_rids.add(rid)
                linked_runs.append(runs_by_id[rid])

        run_param_labels: dict[str, str] = {}
        if linked_runs and not seen_rids.intersection(shared_run_ids):
            physical = [run.parameters.physical for run in linked_runs]
            common_keys = set(physical[0]).intersection(*physical[1:])
            for run in linked_runs:
                for pk, plbl in run.parameter_labels.items():
                    if plbl and plbl.strip():
                        run_param_labels[pk] = plbl.strip()
            for pk in sorted(common_keys):
                pk_canon = _canonical_regime_key(pk)
                if not pk_canon or pk_canon in existing_canon:
                    continue
                resolved_val = physical[0][pk]
                if not all(
                    _is_scalar_regime_constant(params[pk])
                    and isinstance(params[pk], bool) == isinstance(resolved_val, bool)
                    and params[pk] == resolved_val
                    for params in physical
                ):
                    continue

                # Skip base-vs-indexed aliases with identical scalar value (e.g. `g_ghz` vs `g_01_GHz`).
                pk_base = _base_symbol_key(pk_canon)
                if any(
                    (ex_canon == pk_base or ex_base == pk_canon)
                    and _regime_values_equivalent(ex_val, resolved_val)
                    for ex_canon, ex_base, ex_val in existing_canon_entries
                ):
                    continue

                clean_regime[pk] = resolved_val
                existing_canon.add(pk_canon)
                existing_canon_entries.append((pk_canon, pk_base, resolved_val))

        regime_labels = {
            k: format_physics_key(k, run_param_labels, conv_labels)
            for k in clean_regime
        }
        return clean_regime, regime_labels

    def _load_obs_state_safe(self) -> dict[str, Any] | None:
        try:
            return load_state(self.workspace)
        except (OSError, ValueError):
            return None

    def _evaluate_staleness(
        self,
        nodes: list[ClaimNode],
        edges: list[KnowledgeEdge],
        *,
        obs_state: dict[str, Any] | None = None,
    ) -> dict[str, ClaimStaleness]:
        state = obs_state if obs_state is not None else self._load_obs_state_safe()
        nodes_by_id = {n.id: n for n in nodes}
        return evaluate_graph_staleness(nodes_by_id, edges, state)

    def _load_crosschecks(
        self,
        nodes: list[ClaimNode],
        edges: list[KnowledgeEdge],
        *,
        obs_state: dict[str, Any] | None = None,
    ) -> dict[str, ClaimCrosscheck]:
        state = obs_state if obs_state is not None else self._load_obs_state_safe()
        nodes_by_id = {n.id: n for n in nodes}
        return load_crosschecks(self.workspace, nodes_by_id, edges, state)

    @staticmethod
    def _claim_sort_key(
        node: ClaimNode,
        core_order_map: dict[str, int] | None = None,
        staleness: ClaimStaleness | None = None,
    ) -> tuple[int, int, int, int, str, str]:
        derived_order = (core_order_map or {}).get(node.id)
        eff_status = effective_claim_status(node, staleness)
        if eff_status == EpistemicStatus.STALE:
            sev = staleness.severity if staleness is not None else "hard"
            stale_sev_rank = 0 if sev == "hard" else 1
        else:
            stale_sev_rank = 2
        return (
            _PRIORITY_SORT_ORDER.get(node.priority.value, 1),
            derived_order if derived_order is not None else 10**9,
            _STATUS_SORT_ORDER.get(eff_status.value, 9),
            stale_sev_rank,
            node.title.lower(),
            node.id,
        )

    @staticmethod
    def _knowledge_counts(
        nodes: list[ClaimNode],
        edges: list[KnowledgeEdge],
        pending_proposals: int,
        staleness_by_id: dict[str, ClaimStaleness] | None = None,
        crosschecks_by_id: dict[str, ClaimCrosscheck] | None = None,
    ) -> dict[str, Any]:
        smap = staleness_by_id or {}
        cc_map = crosschecks_by_id or {}

        def _st(node: ClaimNode) -> ClaimStaleness:
            if node.id in smap:
                return smap[node.id]
            if node.status == EpistemicStatus.STALE:
                return ClaimStaleness(claim_id=node.id, level="direct", severity="hard")
            return ClaimStaleness(claim_id=node.id)

        rows = [(n, (st := _st(n)), effective_claim_status(n, st)) for n in nodes]
        return {
            "total": len(nodes),
            "accepted": sum(1 for _, _, eff in rows if eff == EpistemicStatus.ACCEPTED),
            "draft": sum(1 for _, _, eff in rows if eff == EpistemicStatus.DRAFT),
            "clean_draft": sum(
                1
                for n, _, eff in rows
                if eff == EpistemicStatus.DRAFT
                and n.kind != ClaimKind.QUESTION
                and (cc := cc_map.get(n.id)) is not None
                and cc.outcome == "clean"
            ),
            "stale": sum(1 for _, st, _ in rows if st.level == "direct"),
            "stale_hard": sum(
                1 for _, st, _ in rows if st.level == "direct" and st.severity == "hard"
            ),
            "stale_soft": sum(
                1 for _, st, _ in rows if st.level == "direct" and st.severity == "soft"
            ),
            "stale_indirect": sum(1 for _, st, _ in rows if st.level == "indirect"),
            "refuted": sum(1 for _, _, eff in rows if eff == EpistemicStatus.REFUTED),
            "superseded": sum(1 for _, _, eff in rows if eff == EpistemicStatus.SUPERSEDED),
            "quarantined": sum(1 for _, _, eff in rows if eff == EpistemicStatus.QUARANTINED),
            "priority_counts": {
                "core": sum(1 for n in nodes if n.priority == ClaimPriority.CORE),
                "supporting": sum(1 for n in nodes if n.priority == ClaimPriority.SUPPORTING),
                "archived": sum(1 for n in nodes if n.priority == ClaimPriority.ARCHIVED),
            },
            "edges": len(edges),
            "pending_proposals": pending_proposals,
        }

    def get_knowledge_overview_counts(self) -> dict[str, int]:
        """Fast claim & edge counts for `workbench.overview` (zero thumbnails/PIL/proposals)."""
        nodes, edges = self._load_kg_nodes_and_edges()
        staleness_by_id = self._evaluate_staleness(nodes, edges)
        return {
            "total": len(nodes),
            "stale": sum(
                1
                for n in nodes
                if (st := staleness_by_id.get(n.id)) is not None and st.level == "direct"
            ),
            "stale_hard": sum(
                1
                for n in nodes
                if (st := staleness_by_id.get(n.id)) is not None
                and st.level == "direct"
                and st.severity == "hard"
            ),
            "stale_soft": sum(
                1
                for n in nodes
                if (st := staleness_by_id.get(n.id)) is not None
                and st.level == "direct"
                and st.severity == "soft"
            ),
            "stale_indirect": sum(
                1
                for n in nodes
                if (st := staleness_by_id.get(n.id)) is not None and st.level == "indirect"
            ),
            "edges": len(edges),
        }

    def get_knowledge_feed(
        self,
        *,
        status_filter: str | None = None,
        priority_filter: str | None = None,
        group_by: str = "topic",
        query: str | None = None,
    ) -> dict[str, Any]:
        """Return scannable, lightweight Knowledge Feed for the slim 320 px Acpira Knowledge tab."""
        nodes, edges = self._load_kg_nodes_and_edges()
        obs_state = self._load_obs_state_safe()
        staleness_by_id = self._evaluate_staleness(nodes, edges, obs_state=obs_state)
        crosschecks_by_id = self._load_crosschecks(nodes, edges, obs_state=obs_state)
        core_order_map = derive_core_order_map(nodes, edges)
        outgoing_map: dict[str, list[KnowledgeEdge]] = defaultdict(list)
        incoming_map: dict[str, list[KnowledgeEdge]] = defaultdict(list)
        for e in edges:
            outgoing_map[e.source].append(e)
            incoming_map[e.target].append(e)

        q_lower = (query or "").strip().lower()
        p_filter = (priority_filter or "").strip().lower()
        if p_filter == "exploratory":
            p_filter = "supporting"
        normalized_status_filter: str | None = None
        if status_filter and status_filter != "all":
            try:
                normalized_status_filter = parse_claim_status(status_filter).value
            except ValueError:
                normalized_status_filter = status_filter.strip().lower()
        findings = review_findings(self.workspace, nodes)
        items: list[dict[str, Any]] = []
        for n in sorted(
            nodes,
            key=lambda node: self._claim_sort_key(
                node, core_order_map, staleness_by_id.get(node.id)
            ),
        ):
            st = staleness_by_id.get(n.id, ClaimStaleness(claim_id=n.id))
            eff_status = effective_claim_status(n, st)
            if normalized_status_filter and eff_status.value != normalized_status_filter:
                continue
            if p_filter and p_filter != "all":
                if p_filter == "main":
                    if n.priority not in {ClaimPriority.CORE, ClaimPriority.SUPPORTING}:
                        continue
                elif n.priority.value != p_filter:
                    continue
            if q_lower:
                hay = f"{n.title} {n.summary} {n.statement} {' '.join(n.tags)} {n.cluster or ''} {n.priority_rationale}".lower()
                if q_lower not in hay:
                    continue
            takeaway = _derive_takeaway(n.statement, n.summary)
            derived_order = core_order_map.get(n.id)
            items.append(
                {
                    "id": n.id,
                    **({"review_finding": findings[n.id]} if n.id in findings else {}),
                    **(
                        {"crosscheck": crosschecks_by_id[n.id].model_dump(mode="json")}
                        if n.id in crosschecks_by_id
                        else {}
                    ),
                    "title": normalize_prose_escapes(n.title, single_line=True),
                    "kind": n.kind.value,
                    "status": n.status.value,
                    "effective_status": eff_status.value,
                    "staleness": st.model_dump(mode="json"),
                    "priority": n.priority.value,
                    "priority_rationale": normalize_prose_escapes(
                        n.priority_rationale, single_line=True
                    ),
                    "core_order": derived_order,
                    "spine_order": derived_order,
                    "is_stale": st.level == "direct",
                    "is_refuted": n.status == EpistemicStatus.REFUTED,
                    "cluster": n.cluster,
                    "topic": n.cluster or (n.tags[0] if n.tags else "General"),
                    "curated_by": n.curated_by,
                    "user_locked": n.user_locked,
                    "file": f"lemmata/claims/{n.id}.md",
                    "summary": takeaway,
                    "takeaway": takeaway,
                    "incoming_count": len(incoming_map[n.id]),
                    "outgoing_count": len(outgoing_map[n.id]),
                    "updated_at": n.updated_at,
                }
            )

        def _item_sort_key(item: dict[str, Any]) -> tuple[int, int, int, int, str, str]:
            spine = item.get("core_order")
            eff_st = str(item.get("effective_status") or item.get("status") or "draft")
            st_raw = item.get("staleness")
            if eff_st == "stale":
                sev = st_raw.get("severity") if isinstance(st_raw, dict) else "hard"
                stale_sev_rank = 0 if sev == "hard" else 1
            else:
                stale_sev_rank = 2
            return (
                _PRIORITY_SORT_ORDER.get(str(item.get("priority") or "supporting"), 1),
                int(spine) if isinstance(spine, int) else 10**9,
                _STATUS_SORT_ORDER.get(eff_st, 9),
                stale_sev_rank,
                str(item.get("title") or "").lower(),
                str(item.get("id") or ""),
            )

        items.sort(key=_item_sort_key)
        groups_dict: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            eff_st = str(item.get("effective_status") or item.get("status") or "draft")
            gkey = eff_st.capitalize() if group_by == "status" else str(item["topic"])
            groups_dict[gkey].append(item)

        def _group_sort_key(kv: tuple[str, list[dict[str, Any]]]) -> tuple[int, int, int, int, str]:
            gname, gitems = kv
            if group_by == "status":
                return (0, 0, 0, _STATUS_SORT_ORDER.get(gname.lower(), 10), gname.lower())
            core_spines = [
                int(x["core_order"])
                for x in gitems
                if x.get("priority") == "core" and isinstance(x.get("core_order"), int)
            ]
            has_core = any(x.get("priority") == "core" for x in gitems)
            has_supporting = any(x.get("priority") == "supporting" for x in gitems)
            min_spine = min(core_spines) if core_spines else 10**9
            spine_tier = 0 if core_spines else (1 if has_core else (2 if has_supporting else 3))
            return (
                spine_tier,
                min_spine,
                0 if any(x["is_stale"] for x in gitems) else 1,
                _STATUS_SORT_ORDER.get(gname.lower(), 10),
                gname.lower(),
            )

        groups: list[dict[str, Any]] = []
        for gname, gitems in sorted(groups_dict.items(), key=_group_sort_key):
            gitems.sort(key=_item_sort_key)
            groups.append({"label": gname, "count": len(gitems), "items": gitems})

        counts = self._knowledge_counts(
            nodes,
            edges,
            len(self.list_knowledge_proposals()),
            staleness_by_id,
            crosschecks_by_id,
        )
        return {
            "groups": groups,
            "counts": counts,
            "group_by": group_by,
        }

    def get_knowledge_graph(
        self,
        *,
        focus_id: str | None = None,
        depth: int = 2,
    ) -> dict[str, Any]:
        """Return full interactive DAG nodes, typed edges, figure previews, curator fields, counts, and proposals."""
        nodes, edges = self._load_kg_nodes_and_edges()
        obs_state = self._load_obs_state_safe()
        staleness_by_id = self._evaluate_staleness(nodes, edges, obs_state=obs_state)
        crosschecks_by_id = self._load_crosschecks(nodes, edges, obs_state=obs_state)
        conv_labels = self._load_convention_labels()
        runs_by_id = {r.run_id: r for r in self._load_run_cards()}
        claims_by_run = {run.run_id: set(run.claim_ids) for run in runs_by_id.values()}
        for node in nodes:
            for artifact in node.artifacts:
                run_id = (artifact.run_id or "").strip()
                if run_id in claims_by_run:
                    claims_by_run[run_id].add(node.id)
        shared_run_ids = {run_id for run_id, claim_ids in claims_by_run.items() if len(claim_ids) > 1}
        core_order_map = derive_core_order_map(nodes, edges)

        visible_ids: set[str] | None = None
        if focus_id:
            adj_undirected: dict[str, set[str]] = defaultdict(set)
            for e in edges:
                adj_undirected[e.source].add(e.target)
                adj_undirected[e.target].add(e.source)
            visible_ids = {focus_id}
            frontier = deque([(focus_id, 0)])
            while frontier:
                cur, d = frontier.popleft()
                if d >= depth:
                    continue
                for nxt in adj_undirected.get(cur, ()):
                    if nxt not in visible_ids:
                        visible_ids.add(nxt)
                        frontier.append((nxt, d + 1))

        filtered_nodes = sorted(
            (n for n in nodes if visible_ids is None or n.id in visible_ids),
            key=lambda node: self._claim_sort_key(
                node, core_order_map, staleness_by_id.get(node.id)
            ),
        )
        filtered_id_set = {n.id for n in filtered_nodes}
        filtered_edges = [e for e in edges if e.source in filtered_id_set and e.target in filtered_id_set]

        findings = review_findings(self.workspace, filtered_nodes)
        warm_rendered_figures(
            self.workspace,
            (
                rel
                for n in filtered_nodes
                for a in n.artifacts
                if a.file
                and Path(a.file).suffix.lower() in {".tex", ".pdf"}
                and (rel := self._normalize_rel_path(a.file)) is not None
            ),
        )
        figure_captions = self._load_figure_captions_map()

        run_to_study: dict[str, tuple[str, str]] = {}
        claim_to_studies: dict[str, list[tuple[str, str]]] = defaultdict(list)
        view_count_by_study: dict[str, int] = {}
        if hasattr(self, "_load_study_runs") and hasattr(self, "_group_runs_by_study"):
            try:
                all_study_runs = self._load_study_runs()
                grouped_studies = self._group_runs_by_study(all_study_runs)
                preloaded_workspace_views = (
                    self._load_workspace_view_specs()
                    if hasattr(self, "_load_workspace_view_specs")
                    else None
                )
                for sid, (stitle, grp_runs) in grouped_studies.items():
                    study_tags: list[str] = []
                    run_view_paths: list[str] = []
                    for r in grp_runs:
                        run_to_study[r.run_id] = (sid, stitle)
                        for cid in r.claim_ids:
                            entry = (sid, stitle)
                            if entry not in claim_to_studies[cid]:
                                claim_to_studies[cid].append(entry)
                        for t in r.tags:
                            if t not in study_tags:
                                study_tags.append(t)
                        for vp in r.custom_views:
                            if vp not in run_view_paths:
                                run_view_paths.append(vp)
                    if hasattr(self, "_discover_custom_views"):
                        discovered_views, _ = self._discover_custom_views(
                            sid,
                            stitle,
                            study_tags,
                            run_view_paths,
                            preloaded_workspace_views=preloaded_workspace_views,
                        )
                        view_count_by_study[sid] = sum(
                            1 for v in discovered_views if v.get("id")
                        )
            except (OSError, ValueError, yaml.YAMLError) as exc:
                logging.getLogger(__name__).debug(
                    "Unable to resolve claim-linked study views: %s", exc
                )

        graph_nodes: list[dict[str, Any]] = []
        for n in filtered_nodes:
            figure_previews = self._build_figure_previews(
                n.artifacts, figure_captions=figure_captions
            )
            preview_paths = {fp["path"] for fp in figure_previews if fp.get("path")}
            chips = [
                self._format_artifact_chip(a, skip_thumbnail_paths=preview_paths)
                for a in n.artifacts
            ]
            plot_thumb = (
                None
                if figure_previews
                else next((c["thumbnail_data_uri"] for c in chips if c.get("thumbnail_data_uri")), None)
            )
            clean_regime, regime_labels = self._merge_linked_run_regime(
                n, runs_by_id, conv_labels, shared_run_ids
            )
            takeaway = _derive_takeaway(n.statement, n.summary)
            derived_order = core_order_map.get(n.id)
            st = staleness_by_id.get(n.id, ClaimStaleness(claim_id=n.id))
            eff_status = effective_claim_status(n, st)
            candidate_studies: list[tuple[str, str]] = []
            for art in n.artifacts:
                if art.run_id and art.run_id in run_to_study:
                    cand = run_to_study[art.run_id]
                    if cand not in candidate_studies:
                        candidate_studies.append(cand)
            for cand in claim_to_studies.get(n.id, ()):
                if cand not in candidate_studies:
                    candidate_studies.append(cand)
            linked_study = next(
                (cand for cand in candidate_studies if view_count_by_study.get(cand[0], 0) > 0),
                candidate_studies[0] if candidate_studies else None,
            )
            linked_study_id = linked_study[0] if linked_study else None
            linked_study_title = linked_study[1] if linked_study else None
            linked_view_count = (
                view_count_by_study.get(linked_study_id, 0) if linked_study_id else 0
            )
            graph_nodes.append(
                {
                    "id": n.id,
                    **({"review_finding": findings[n.id]} if n.id in findings else {}),
                    **(
                        {"crosscheck": crosschecks_by_id[n.id].model_dump(mode="json")}
                        if n.id in crosschecks_by_id
                        else {}
                    ),
                    "title": normalize_prose_escapes(n.title, single_line=True),
                    "kind": n.kind.value,
                    "status": n.status.value,
                    "effective_status": eff_status.value,
                    "staleness": st.model_dump(mode="json"),
                    "priority": n.priority.value,
                    "priority_rationale": normalize_prose_escapes(
                        n.priority_rationale, single_line=True
                    ),
                    "core_order": derived_order,
                    "spine_order": derived_order,
                    "cluster": n.cluster,
                    "topic": n.cluster or (n.tags[0] if n.tags else "General"),
                    "curated_by": n.curated_by,
                    "user_locked": n.user_locked,
                    "file": f"lemmata/claims/{n.id}.md",
                    "summary": takeaway,
                    "takeaway": takeaway,
                    "statement": normalize_prose_escapes(n.statement),
                    "regime": clean_regime,
                    "regime_labels": regime_labels,
                    "regime_chips": self._format_regime_chips(
                        clean_regime, convention_labels=regime_labels
                    ),
                    "artifacts": chips,
                    "figure_previews": figure_previews,
                    "plot_thumbnail": plot_thumb,
                    "linked_study_id": linked_study_id,
                    "linked_study_title": linked_study_title,
                    "linked_view_count": linked_view_count,
                    "updated_at": n.updated_at,
                }
            )

        graph_edges = [
            {
                "id": f"{e.source}->{e.target}:{e.kind.value}",
                "source": e.source,
                "target": e.target,
                "kind": e.kind.value,
                "note": normalize_prose_escapes(e.note, single_line=True),
            }
            for e in filtered_edges
        ]

        proposals = self.list_knowledge_proposals()
        counts = self._knowledge_counts(
            nodes, edges, len(proposals), staleness_by_id, crosschecks_by_id
        )
        active_work = [
            serialize_activity_with_progress(self.workspace, item)
            for item in list_active_work(self.workspace, include_unlinked_compute=True)
        ]
        history_path = self.workspace / ".lemmata" / "change_history.json"
        if history_path.is_file():
            hist = KnowledgeGraphEngine(self.workspace).list_change_history(limit=40)
        else:
            hist = {"changes": [], "seen_change_seq": 0, "unseen_agent_changes": 0}
        return {
            "nodes": graph_nodes,
            "edges": graph_edges,
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "counts": counts,
            "focus_id": focus_id,
            "depth": depth,
            "proposals": proposals,
            "active_work": active_work,
            "change_history": hist["changes"],
            "seen_change_seq": hist["seen_change_seq"],
            "unseen_agent_changes": hist["unseen_agent_changes"],
        }

    def enrich_proposal(
        self,
        data: dict[str, Any],
        *,
        title_by_id: dict[str, str] | None = None,
        conv_labels: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if title_by_id is None:
            nodes, _ = self._load_kg_nodes_and_edges()
            title_by_id = {n.id: n.title for n in nodes}
        if conv_labels is None:
            conv_labels = self._load_convention_labels()
        enriched = dict(data)
        affected_ids = [str(cid) for cid in (enriched.get("affected_nodes") or [])]
        change_summaries = _summarize_proposal_changes(enriched, title_by_id, conv_labels)
        affected_titles = [title_by_id.get(cid, cid.replace("_", " ")) for cid in affected_ids]
        unique_targets = list(dict.fromkeys(c["target"] for c in change_summaries if c.get("target")))
        enriched["affected_titles"] = affected_titles or unique_targets
        enriched["affected_count"] = len(affected_ids) if affected_ids else len(unique_targets)
        enriched["clean_rationale"] = _clean_proposal_text(
            str(enriched.get("rationale") or ""), title_by_id, conv_labels
        )
        enriched["change_summaries"] = change_summaries
        return enriched

    def list_knowledge_proposals(self) -> list[dict[str, Any]]:
        prop_dir = self.workspace / ".lemmata" / "proposals"
        if not prop_dir.is_dir():
            return []
        nodes, _ = self._load_kg_nodes_and_edges()
        title_by_id = {n.id: n.title for n in nodes}
        conv_labels = self._load_convention_labels()
        proposals: list[dict[str, Any]] = []
        engine = KnowledgeGraphEngine(self.workspace)
        for p in sorted(prop_dir.glob("*.json")):
            data = _read_json_safe(p, None)
            if not isinstance(data, dict):
                continue
            try:
                proposal = engine.load_proposal(p.stem)
            except (OSError, ValueError):
                continue
            if proposal is None:
                continue
            is_outdated, stale_claims, stale_reason = engine.inspect_proposal_staleness(proposal)
            data["outdated"] = is_outdated
            data["concurrency_conflict"] = proposal.concurrency_conflict or is_outdated
            data["stale_claims"] = stale_claims
            data["stale_reason"] = stale_reason
            proposals.append(
                self.enrich_proposal(data, title_by_id=title_by_id, conv_labels=conv_labels)
            )
        return proposals

    def capture_claim(
        self,
        *,
        title: str,
        statement: str,
        summary: str = "",
        kind: str = "numeric",
        status: str = "draft",
        priority: str = "supporting",
        priority_rationale: str = "",
        spine_order: int | None = None,
        regime: dict[str, Any] | None = None,
        artifacts: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
        cluster: str | None = None,
        card_template: str | None = None,
        claim_id: str | None = None,
    ) -> dict[str, Any]:
        """Create or update a grounded Markdown claim using real `KnowledgeGraphEngine`."""
        try:
            parsed_kind = ClaimKind(kind)
        except ValueError as exc:
            valid = ", ".join(k.value for k in ClaimKind)
            raise ValueError(f"Invalid claim kind {kind!r}; expected one of: {valid}") from exc
        parsed_status = parse_claim_status(status)
        parsed_priority = parse_claim_priority(priority)
        parsed_card_template = parse_card_template(card_template)

        parsed_edges: list[tuple[str, EdgeKind, float, str]] = []
        for raw_edge in edges or []:
            target = str(raw_edge.get("target") or "").strip()
            ekind_str = str(raw_edge.get("kind") or "depends_on").strip()
            if not target:
                continue
            try:
                ekind = EdgeKind(ekind_str)
            except ValueError as exc:
                valid = ", ".join(e.value for e in EdgeKind)
                raise ValueError(
                    f"Invalid edge kind {ekind_str!r}; expected one of: {valid}"
                ) from exc
            parsed_edges.append(
                (target, ekind, float(raw_edge.get("valence", 1.0)), str(raw_edge.get("note", "")))
            )

        eng = KnowledgeGraphEngine(self.workspace)
        cid = claim_id or f"C-{uuid.uuid4().hex[:8].upper()}"
        art_objs = [ArtifactRef.model_validate(a) for a in (artifacts or [])]
        node = ClaimNode(
            id=cid,
            kind=parsed_kind,
            title=title.strip(),
            summary=summary.strip(),
            statement=statement.strip(),
            status=parsed_status,
            priority=parsed_priority,
            priority_rationale=priority_rationale.strip(),
            spine_order=spine_order,
            regime=regime or {},
            artifacts=art_objs,
            tags=tags or [],
            cluster=cluster,
            card_template=parsed_card_template,
        )
        eng.upsert_node(node, actor="lemmata")
        created_edges: list[dict[str, Any]] = []
        for target, ekind, valence, note in parsed_edges:
            edge = KnowledgeEdge(
                source=cid,
                target=target,
                kind=ekind,
                valence=valence,
                note=note,
            )
            eng.add_edge(edge, actor="lemmata")
            created_edges.append(edge.model_dump(mode="json"))
        return {
            "id": cid,
            "title": node.title,
            "summary": node.summary,
            "status": node.status.value,
            "priority": node.priority.value,
            "priority_rationale": node.priority_rationale,
            "spine_order": node.spine_order,
            "card_template": node.card_template.value if node.card_template is not None else None,
            "file": f"lemmata/claims/{cid}.md",
            "edges": created_edges,
        }

    def get_research_frontier(
        self,
        *,
        lens_id: str | None = None,
        max_explore: int = 5,
    ) -> dict[str, Any]:
        """Compute deterministic verify/explore research frontier for workbench panels."""
        frontier = compute_research_frontier(
            self.workspace,
            lens_id=lens_id,
            max_explore=max_explore,
        )
        return dict(frontier.model_dump(mode="json"))

