"""Permission write guards and quiet prompt hooks for `WorkbenchService`."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    EpistemicStatus,
    KnowledgeEdge,
    evaluate_write_request,
    file_lock,
    load_backtracks,
    load_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    compute_research_frontier,
    derive_core_order,
    effective_claim_status,
    match_relevant_claims,
    parse_claim_markdown,
)
from lemmata_kg.review_findings import review_findings

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import (
    _STOPWORDS,
    _read_json_safe,
    _write_json_safe,
    truncate_word_boundary,
)

_NEW_SESSION_LOOKBACK_MINUTES = 15
_MAX_SESSION_WATERMARKS = 200
_MAX_QUOTED_CLAIMS_IN_CONTEXT = 8
_MAX_QUOTED_SUMMARY_CHARS = 320
_MAX_QUOTED_SOURCES_PER_CLAIM = 3
_MAX_FIRST_TURN_HEADER_CHARS = 3200
_MAX_FIRST_TURN_CONV_CHARS = 900
_MAX_FIRST_TURN_QUESTION_BODY_CHARS = 900
_MAX_FIRST_TURN_CLAIM_EXCERPT_CHARS = 65
_MAX_FIRST_TURN_BACKTRACK_REASON_CHARS = 100
_MAX_FIRST_TURN_SCRIPTS = 10
_MAX_FIRST_TURN_DATA_FILES = 5
_MAX_FIRST_TURN_FIGURES = 3
_MAX_FRONTIER_IDS_PER_QUEUE = 4
_SCRIPT_INVENTORY_SUFFIXES = frozenset({".py", ".ipynb"})
_DATA_INVENTORY_SUFFIXES = frozenset({".h5", ".hdf5", ".npz", ".npy", ".csv", ".tsv"})
_FIGURE_INVENTORY_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
_CORE_CONVENTION_KEYS: tuple[str, ...] = (
    "hbar",
    "frequency_unit",
    "energy_unit",
    "time_unit",
    "fourier_sign",
    "hamiltonian_factor",
    "chi_convention",
    "lamb_booked_separately",
    "bare_to_dressed_rule",
    "metric_signature",
)


def _first_paragraph_excerpt(statement: str, legacy_summary: str = "") -> str:
    raw = (statement or "").strip()
    if raw:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
        if paragraphs:
            first = re.sub(r"^(?:#{1,6}\s+|[-*+]\s+)", "", paragraphs[0]).strip()
            first = re.sub(r"\s+", " ", first).strip()
            if first:
                return first
    return re.sub(r"\s+", " ", (legacy_summary or "").strip())


def _join_bounded_lines(title: str, lines: list[str], max_chars: int) -> str:
    """Join lines with newlines preserved while enforcing a strict character cap."""
    out = [title]
    total = len(title)
    for line in lines:
        addition = 1 + len(line)
        if total + addition <= max_chars:
            out.append(line)
            total += addition
        else:
            remaining = max_chars - total - 1
            if remaining >= 24:
                indent = line[: len(line) - len(line.lstrip(" "))]
                body_budget = remaining - len(indent)
                if body_budget >= 20:
                    out.append(indent + truncate_word_boundary(line.lstrip(" "), body_budget))
            break
    return "\n".join(out)


def _format_artifact_source_hint(art: ArtifactRef) -> str | None:
    if art.file and art.file.strip():
        loc = art.file.strip()
        if art.line_start and art.line_start > 0:
            if art.line_end and art.line_end > art.line_start:
                loc = f"{loc}:{art.line_start}-{art.line_end}"
            else:
                loc = f"{loc}:{art.line_start}"
        if art.anchor and art.anchor.strip():
            loc = f"{loc} ({art.anchor.strip()})"
        return loc
    if art.hdf5_path and art.hdf5_path.strip():
        return art.hdf5_path.strip()
    if art.run_id and art.run_id.strip():
        return f"run:{art.run_id.strip()}"
    if art.arxiv_id and art.arxiv_id.strip():
        return f"arXiv:{art.arxiv_id.strip()}"
    if art.doi and art.doi.strip():
        return f"doi:{art.doi.strip()}"
    if art.zotero_key and art.zotero_key.strip():
        return f"zotero:{art.zotero_key.strip()}"
    return None


class _HooksMixin(_ServiceBase):
    if TYPE_CHECKING:
        def _load_kg_nodes_and_edges(self) -> tuple[list[ClaimNode], list[KnowledgeEdge]]: ...

        def _evaluate_staleness(
            self, nodes: list[ClaimNode], edges: list[KnowledgeEdge]
        ) -> dict[str, ClaimStaleness]: ...

    def check_permission_guard(
        self,
        *,
        tool_name: str,
        raw_input: dict[str, Any],
        session_id: str | None = None,
        tool_kind: str = "",
    ) -> dict[str, Any] | None:
        """Silent permission hook blocking destructive binary deletes and contract mutations."""
        _ = session_id
        payload = {
            "tool_name": tool_name,
            "tool_kind": tool_kind,
            "tool_input": raw_input,
            "cwd": str(self.workspace),
        }
        decision = evaluate_write_request(payload, workspace_root=self.workspace)
        if not decision.allowed:
            return {"decision": "deny", "reason": decision.reason}
        return None

    def _consume_researcher_delta_context(self, session_id: str) -> str | None:
        wm_path = self.workspace / ".lemmata" / "session_watermarks.json"
        history_path = self.workspace / ".lemmata" / "change_history.json"
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")

        with file_lock(wm_path):
            raw_wm = _read_json_safe(wm_path, {})
            sessions_raw = (
                raw_wm.get("sessions", {})
                if isinstance(raw_wm, dict) and isinstance(raw_wm.get("sessions"), dict)
                else (raw_wm if isinstance(raw_wm, dict) else {})
            )
            sessions: dict[str, dict[str, Any]] = {}
            for k, v in sessions_raw.items():
                if k == "schema_version":
                    continue
                if isinstance(v, dict):
                    try:
                        seq_val = int(v.get("last_seq", 0))
                    except (TypeError, ValueError):
                        continue
                    init_ts = str(v.get("initialized_at") or now_iso)
                    sessions[str(k)] = {"last_seq": seq_val, "initialized_at": init_ts}
                else:
                    try:
                        sessions[str(k)] = {"last_seq": int(v), "initialized_at": now_iso}
                    except (TypeError, ValueError):
                        continue

            has_watermark = session_id in sessions
            existing_rec = sessions.get(session_id)
            prev_seq = int(existing_rec["last_seq"]) if existing_rec is not None else 0
            initialized_at = (
                str(existing_rec["initialized_at"]) if existing_rec is not None else now_iso
            )

            entries: list[dict[str, Any]] = []
            latest_seq = prev_seq
            if history_path.is_file():
                eng = KnowledgeGraphEngine(self.workspace)
                if has_watermark:
                    entries, latest_seq = eng.list_researcher_changes_since(prev_seq)
                else:
                    cutoff = (
                        datetime.now(UTC) - timedelta(minutes=_NEW_SESSION_LOOKBACK_MINUTES)
                    ).isoformat(timespec="seconds")
                    entries, latest_seq = eng.list_researcher_changes_since(
                        0, min_timestamp_iso=cutoff
                    )

            next_seq = max(prev_seq, latest_seq)
            if not has_watermark or next_seq != prev_seq:
                sessions.pop(session_id, None)
                sessions[session_id] = {
                    "last_seq": next_seq,
                    "initialized_at": initialized_at,
                }
                if len(sessions) > _MAX_SESSION_WATERMARKS:
                    for old_key in list(sessions.keys())[
                        : len(sessions) - _MAX_SESSION_WATERMARKS
                    ]:
                        sessions.pop(old_key, None)
                _write_json_safe(wm_path, {"schema_version": 1, "sessions": sessions})

        summarized = [e for e in entries if e.get("summary")]
        if not summarized:
            return None
        lines = [f"- {e['summary']}" for e in summarized[-5:]]
        if len(summarized) > 5:
            lines.append(f"- (+{len(summarized) - 5} earlier updates)")
        return (
            "Recent researcher updates on the Knowledge Map "
            "(respect these and do not revert them):\n" + "\n".join(lines)
        )

    def _format_quoted_claims_context(
        self, claim_ids: Sequence[str]
    ) -> tuple[str | None, set[str]]:
        claims_dir = self.workspace / "lemmata" / "claims"
        if not claims_dir.is_dir():
            return None, set()
        existing = {p.stem for p in claims_dir.glob("*.md")}
        if not existing:
            return None, set()

        ordered_valid: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = raw_cid.strip()
            if cid and cid in existing and cid not in seen:
                seen.add(cid)
                ordered_valid.append(cid)
        if not ordered_valid:
            return None, set()

        all_nodes, all_edges = self._load_kg_nodes_and_edges()
        nodes_by_id = {n.id: n for n in all_nodes}
        staleness_by_id = self._evaluate_staleness(all_nodes, all_edges)

        blocks: list[str] = []
        injected_ids: set[str] = set()
        for cid in ordered_valid[:_MAX_QUOTED_CLAIMS_IN_CONTEXT]:
            node = nodes_by_id.get(cid)
            if node is None:
                claim_md = claims_dir / f"{cid}.md"
                with contextlib.suppress(Exception):
                    node, _ = parse_claim_markdown(
                        claim_md.read_text(encoding="utf-8"), default_id=cid
                    )
            if node is None:
                continue
            injected_ids.add(node.id)
            eff_status = effective_claim_status(node, staleness_by_id.get(node.id))
            title = re.sub(r"\s+", " ", node.title).strip() or node.id
            lines = [
                f"- [{node.id}] {title} ({node.kind.value}, {eff_status.value})"
                f" — lemmata/claims/{node.id}.md"
            ]
            raw_summary = _first_paragraph_excerpt(node.statement, node.summary)
            if raw_summary:
                lines.append(
                    f"  Summary: {truncate_word_boundary(raw_summary, _MAX_QUOTED_SUMMARY_CHARS)}"
                )
            sources: list[str] = []
            seen_sources: set[str] = set()
            for art in node.artifacts:
                hint = _format_artifact_source_hint(art)
                if hint and hint not in seen_sources:
                    seen_sources.add(hint)
                    sources.append(hint)
                    if len(sources) >= _MAX_QUOTED_SOURCES_PER_CLAIM:
                        break
            if sources:
                label = "Source" if len(sources) == 1 else "Sources"
                lines.append(f"  {label}: {', '.join(sources)}")
            blocks.append("\n".join(lines))

        if not blocks:
            return None, set()

        overflow = len(ordered_valid) - _MAX_QUOTED_CLAIMS_IN_CONTEXT
        if overflow > 0:
            blocks.append(f"- (+{overflow} more quoted claims in lemmata/claims/)")

        return (
            "Referenced Knowledge Map claims (quoted in this prompt):\n" + "\n".join(blocks),
            injected_ids,
        )

    def _format_first_turn_header(self) -> str | None:
        """Build an enriched (~3,200-char max) Turn-1 manifest of conventions, open seed questions, claims, files, backtracks, and run tracker syntax."""
        conv_path = self.workspace / "lemmata" / "conventions.yaml"
        lemmata_cfg_path = self.workspace / "lemmata" / "config.yaml"
        claims_dir = self.workspace / "lemmata" / "claims"
        bt_path = self.workspace / "lemmata" / "BACKTRACKS.md"
        has_conv = conv_path.is_file()
        has_claims_dir = claims_dir.is_dir()
        has_bt = bt_path.is_file()
        if not (has_conv or lemmata_cfg_path.is_file() or has_claims_dir or has_bt):
            return None

        lines: list[str] = []
        if has_conv:
            with contextlib.suppress(Exception):
                conv = load_conventions(conv_path)
                dumped = conv.model_dump(exclude={"schema_version", "custom", "labels"})
                pairs = [
                    f"{k}={dumped[k]}"
                    for k in _CORE_CONVENTION_KEYS
                    if dumped.get(k) is not None
                ]
                for ck, cv in conv.custom.items():
                    if cv is not None and str(cv).strip():
                        clean_cv = re.sub(r"\s+", " ", str(cv).strip())
                        pairs.append(f"{ck}={truncate_word_boundary(clean_cv, 160)}")
                if pairs:
                    conv_text = truncate_word_boundary(", ".join(pairs), _MAX_FIRST_TURN_CONV_CHARS)
                    lines.append(f"- Conventions (lemmata/conventions.yaml): {conv_text}")

        if has_claims_dir:
            with contextlib.suppress(Exception):
                claim_files = sorted(claims_dir.glob("*.md"))
                if claim_files:
                    frontier = compute_research_frontier(self.workspace)
                    v_ids = [item.claim_id for item in frontier.verify_queue]
                    e_ids = [item.claim_id for item in frontier.explore_queue]
                    open_count = len(v_ids) + len(e_ids)
                    queue_parts: list[str] = []
                    if v_ids:
                        shown = ", ".join(v_ids[:_MAX_FRONTIER_IDS_PER_QUEUE])
                        extra = (
                            f" +{len(v_ids) - _MAX_FRONTIER_IDS_PER_QUEUE}"
                            if len(v_ids) > _MAX_FRONTIER_IDS_PER_QUEUE
                            else ""
                        )
                        queue_parts.append(f"verify=[{shown}{extra}]")
                    if e_ids:
                        shown = ", ".join(e_ids[:_MAX_FRONTIER_IDS_PER_QUEUE])
                        extra = (
                            f" +{len(e_ids) - _MAX_FRONTIER_IDS_PER_QUEUE}"
                            if len(e_ids) > _MAX_FRONTIER_IDS_PER_QUEUE
                            else ""
                        )
                        queue_parts.append(f"explore=[{shown}{extra}]")
                    suffix = f": {'; '.join(queue_parts)}" if queue_parts else ""
                    lines.append(
                        f"- Frontier ({len(claim_files)} claims, {open_count} open, "
                        f"seq={frontier.event_seq}){suffix}"
                    )

                    parsed_nodes: list[ClaimNode] = []
                    parsed_edges: list[KnowledgeEdge] = []
                    for cf in claim_files:
                        with contextlib.suppress(Exception):
                            node, node_edges = parse_claim_markdown(
                                cf.read_text(encoding="utf-8"), default_id=cf.stem
                            )
                            parsed_nodes.append(node)
                            parsed_edges.extend(node_edges)

                    findings = review_findings(self.workspace, parsed_nodes)
                    for cid, finding in list(findings.items())[:3]:
                        reason = truncate_word_boundary(" ".join(finding["evidence"].split()), 160)
                        lines.append(f"- Open review [{cid}] ({finding['outcome']}): {reason}")

                    open_questions = [
                        n
                        for n in parsed_nodes
                        if n.kind == ClaimKind.QUESTION
                        and n.priority != ClaimPriority.ARCHIVED
                        and n.status not in {EpistemicStatus.REFUTED, EpistemicStatus.SUPERSEDED}
                    ]
                    if open_questions:
                        lines.append("- Active open questions:")
                        for qnode in open_questions[:2]:
                            qtitle = re.sub(r"\s+", " ", qnode.title).strip() or qnode.id
                            qbody = re.sub(
                                r"\s+",
                                " ",
                                (qnode.statement or qnode.summary or "").strip(),
                            )
                            qreg_parts = [
                                f"{rk}={' '.join(str(rv).split())}"
                                for rk, rv in qnode.regime.items()
                                if rv is not None and str(rv).strip()
                            ]
                            reg_prefix = (
                                f" [{'; '.join(qreg_parts[:4])}]" if qreg_parts else ""
                            )
                            if qbody:
                                qbody_bounded = truncate_word_boundary(
                                    qbody, _MAX_FIRST_TURN_QUESTION_BODY_CHARS
                                )
                                lines.append(
                                    f"  * [{qnode.id}] {qtitle}{reg_prefix}: {qbody_bounded}"
                                )
                            else:
                                lines.append(f"  * [{qnode.id}] {qtitle}{reg_prefix}")

                    nodes_by_id = {n.id: n for n in parsed_nodes}
                    staleness_by_id = self._evaluate_staleness(parsed_nodes, parsed_edges)
                    core_ids = derive_core_order(parsed_nodes, parsed_edges)
                    headline_nodes = [nodes_by_id[cid] for cid in core_ids[:5]]
                    if not headline_nodes:
                        headline_nodes = [
                            n
                            for n in parsed_nodes
                            if n.kind != ClaimKind.QUESTION
                            and n.priority != ClaimPriority.ARCHIVED
                        ][:3]
                    if headline_nodes:
                        heading_lbl = "Core claims" if core_ids else "Key claims"
                        lines.append(f"- {heading_lbl}:")
                        for cnode in headline_nodes:
                            eff_status = effective_claim_status(
                                cnode, staleness_by_id.get(cnode.id)
                            )
                            ctitle = re.sub(r"\s+", " ", cnode.title).strip() or cnode.id
                            cex = _first_paragraph_excerpt(cnode.statement, cnode.summary)
                            if cex:
                                cex_short = truncate_word_boundary(
                                    cex, _MAX_FIRST_TURN_CLAIM_EXCERPT_CHARS
                                )
                                lines.append(
                                    f"  * [{cnode.id}] ({eff_status.value}) {ctitle} — {cex_short}"
                                )
                            else:
                                lines.append(f"  * [{cnode.id}] ({eff_status.value}) {ctitle}")
                elif lines:
                    lines.append("- Frontier: 0 claims")

        scripts_dir = self.workspace / "scripts"
        if scripts_dir.is_dir():
            with contextlib.suppress(Exception):
                script_names = sorted(
                    p.name
                    for p in scripts_dir.iterdir()
                    if p.is_file()
                    and not p.name.startswith(".")
                    and p.name != "__init__.py"
                    and p.suffix.lower() in _SCRIPT_INVENTORY_SUFFIXES
                )
                if script_names:
                    shown = ", ".join(script_names[:_MAX_FIRST_TURN_SCRIPTS])
                    extra = (
                        f" (+{len(script_names) - _MAX_FIRST_TURN_SCRIPTS} more)"
                        if len(script_names) > _MAX_FIRST_TURN_SCRIPTS
                        else ""
                    )
                    lines.append(f"- scripts/ ({len(script_names)}): {shown}{extra}")

        runs_dir = self.workspace / "runs"
        if runs_dir.is_dir():
            with contextlib.suppress(Exception):
                run_cards = self._load_run_cards()
                data_names: list[str] = []
                fig_names: list[str] = []
                for p in sorted(runs_dir.iterdir(), key=lambda x: x.name):
                    if not p.is_file() or p.name.startswith("."):
                        continue
                    sfx = p.suffix.lower()
                    if sfx in _DATA_INVENTORY_SUFFIXES:
                        data_names.append(p.name)
                    elif sfx in _FIGURE_INVENTORY_SUFFIXES:
                        fig_names.append(p.name)
                run_parts: list[str] = []
                if run_cards:
                    run_parts.append(f"{len(run_cards)} logged runs")
                if data_names:
                    d_shown = ", ".join(data_names[:_MAX_FIRST_TURN_DATA_FILES])
                    d_extra = (
                        f" +{len(data_names) - _MAX_FIRST_TURN_DATA_FILES}"
                        if len(data_names) > _MAX_FIRST_TURN_DATA_FILES
                        else ""
                    )
                    run_parts.append(f"data=[{d_shown}{d_extra}]")
                if fig_names:
                    f_shown = ", ".join(fig_names[:_MAX_FIRST_TURN_FIGURES])
                    f_extra = (
                        f" +{len(fig_names) - _MAX_FIRST_TURN_FIGURES}"
                        if len(fig_names) > _MAX_FIRST_TURN_FIGURES
                        else ""
                    )
                    run_parts.append(f"figures({len(fig_names)})=[{f_shown}{f_extra}]")
                if run_parts:
                    lines.append(f"- runs/: {'; '.join(run_parts)}")

        if has_bt:
            with contextlib.suppress(Exception):
                bt_entries = load_backtracks(bt_path)
                if bt_entries:
                    lines.append(f"- Backtracks ({len(bt_entries)} ruled out):")
                    for entry in bt_entries[:5]:
                        reason = (entry.reason_ruled_out or entry.hypothesis or "").strip()
                        if reason:
                            reason_short = truncate_word_boundary(
                                reason, _MAX_FIRST_TURN_BACKTRACK_REASON_CHARS
                            )
                            lines.append(f"  * {entry.id}: {entry.title} — {reason_short}")
                        else:
                            lines.append(f"  * {entry.id}: {entry.title}")
                    if len(bt_entries) > 5:
                        lines.append(f"  * (+{len(bt_entries) - 5} more in lemmata/BACKTRACKS.md)")

        if has_conv or lemmata_cfg_path.is_file() or has_claims_dir:
            lines.append(
                '- Run tracker: `lemmata track --study "<Title>" --claim <ID> -- scripts/<script>.py`'
            )

        if not lines:
            return None

        return _join_bounded_lines(
            "Workspace context (Turn 1):", lines, _MAX_FIRST_TURN_HEADER_CHARS
        )

    def check_prompt_hooks(
        self,
        *,
        prompt_text: str,
        session_id: str | None = None,
        live_sessions: list[dict[str, Any]] | None = None,
        is_first_turn: bool = False,
        quoted_claim_ids: Sequence[str] | None = None,
    ) -> dict[str, Any] | None:
        """Quiet prompt hook injecting Turn-1 workspace summary, quoted claims, backtracks, stale/refuted claims, and researcher updates."""
        _ = live_sessions
        if not prompt_text.strip():
            return None
        sections: list[str] = []
        if is_first_turn:
            with contextlib.suppress(Exception):
                first_turn_ctx = self._format_first_turn_header()
                if first_turn_ctx:
                    sections.append(first_turn_ctx)
        injected_quoted_ids: set[str] = set()
        if quoted_claim_ids:
            try:
                quoted_ctx, injected_quoted_ids = self._format_quoted_claims_context(
                    quoted_claim_ids
                )
                if quoted_ctx:
                    sections.append(quoted_ctx)
            except Exception:
                pass

        bt_path = self.workspace / "lemmata" / "BACKTRACKS.md"
        if bt_path.is_file():
            try:
                from lemmata_core.backtracks import find_matching_backtracks
                from lemmata_core.hooks.preflight_backtracks import extract_prompt_params

                entries = load_backtracks(bt_path)
                extracted_params = extract_prompt_params(prompt_text)
                exact_ids = (
                    {e.id for e in find_matching_backtracks(entries, extracted_params)}
                    if extracted_params
                    else set()
                )
                prompt_tokens = {
                    t.lower()
                    for t in re.findall(r"[A-Za-z0-9_-]{3,}", prompt_text)
                    if t.lower() not in _STOPWORDS
                }
                matched = []
                for e in entries:
                    if e.id in exact_ids or e.id.lower() in prompt_text.lower():
                        matched.append(e)
                        continue
                    hay = f"{e.title} {e.hypothesis} {e.reason_ruled_out} {e.reconsider_when} {e.regime}"
                    bt_tokens = {
                        t.lower()
                        for t in re.findall(r"[A-Za-z0-9_-]{3,}", hay)
                        if t.lower() not in _STOPWORDS
                    }
                    if len(prompt_tokens & bt_tokens) >= 2:
                        matched.append(e)
                if matched:
                    bt_lines = [
                        f"- {e.id}: {e.title} ({e.reason_ruled_out or e.hypothesis})"
                        for e in matched[:3]
                    ]
                    sections.append(
                        "Known dead ends from lemmata/BACKTRACKS.md:\n" + "\n".join(bt_lines)
                    )
            except Exception:
                pass

        if (self.workspace / "lemmata" / "claims").is_dir():
            try:
                hits = [
                    c
                    for c in match_relevant_claims(self.workspace, prompt_text, limit=5)
                    if c["status"] in {"stale", "refuted"} and c["id"] not in injected_quoted_ids
                ]
                if hits:
                    claim_lines = [
                        f"- {c['id']} [{c['status']}]: {c['title']}"
                        for c in hits[:3]
                    ]
                    sections.append(
                        "Relevant stale or refuted claims in lemmata/claims/:\n"
                        + "\n".join(claim_lines)
                    )
            except Exception:
                pass

        clean_sid = session_id.strip() if isinstance(session_id, str) and session_id.strip() else None
        if clean_sid:
            try:
                delta_ctx = self._consume_researcher_delta_context(clean_sid)
                if delta_ctx:
                    sections.append(delta_ctx)
            except Exception:
                pass

        if sections:
            return {"context": "\n\n".join(sections)}
        return None

