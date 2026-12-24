"""Permission write guards and quiet prompt hooks for `WorkbenchService`."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from lemmata_core import (
    ArtifactRef,
    evaluate_write_request,
    file_lock,
    load_backtracks,
    load_conventions,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    compute_research_frontier,
    match_relevant_claims,
    parse_claim_markdown,
)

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
_MAX_FIRST_TURN_HEADER_CHARS = 580
_MAX_FIRST_TURN_CONV_CHARS = 280
_MAX_FRONTIER_IDS_PER_QUEUE = 4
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
    if art.zotero_key and art.zotero_key.strip():
        return f"zotero:{art.zotero_key.strip()}"
    return None


class _HooksMixin(_ServiceBase):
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
        wm_path = self.workspace / ".research" / "session_watermarks.json"
        history_path = self.workspace / ".research" / "change_history.json"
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
        claims_dir = self.workspace / "knowledge" / "claims"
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

        blocks: list[str] = []
        injected_ids: set[str] = set()
        for cid in ordered_valid[:_MAX_QUOTED_CLAIMS_IN_CONTEXT]:
            claim_md = claims_dir / f"{cid}.md"
            node = None
            with contextlib.suppress(Exception):
                node, _ = parse_claim_markdown(
                    claim_md.read_text(encoding="utf-8"), default_id=cid
                )
            if node is None:
                continue
            injected_ids.add(node.id)
            title = re.sub(r"\s+", " ", node.title).strip() or node.id
            lines = [
                f"- [{node.id}] {title} ({node.kind.value}, {node.status.value})"
                f" — knowledge/claims/{node.id}.md"
            ]
            raw_summary = node.summary.strip() or node.statement.strip()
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
            blocks.append(f"- (+{overflow} more quoted claims in knowledge/claims/)")

        return (
            "Referenced Knowledge Map claims (quoted in this prompt):\n" + "\n".join(blocks),
            injected_ids,
        )

    def _format_first_turn_header(self) -> str | None:
        """Build a compact (<600 char) Turn-1 summary of conventions and frontier state."""
        conv_path = self.workspace / "conventions.yaml"
        claims_dir = self.workspace / "knowledge" / "claims"
        has_conv = conv_path.is_file()
        has_claims_dir = claims_dir.is_dir()
        if not has_conv and not has_claims_dir:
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
                if pairs:
                    conv_text = truncate_word_boundary(", ".join(pairs), _MAX_FIRST_TURN_CONV_CHARS)
                    lines.append(f"- Conventions: {conv_text}")

        if has_claims_dir:
            with contextlib.suppress(Exception):
                claim_files = list(claims_dir.glob("*.md"))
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
                elif lines:
                    lines.append("- Frontier: 0 claims")

        bt_path = self.workspace / "knowledge" / "BACKTRACKS.md"
        if lines and bt_path.is_file():
            with contextlib.suppress(Exception):
                bt_entries = load_backtracks(bt_path)
                if bt_entries:
                    shown_bt = ", ".join(e.id for e in bt_entries[:3])
                    extra_bt = f" +{len(bt_entries) - 3}" if len(bt_entries) > 3 else ""
                    lines.append(f"- Backtracks ({len(bt_entries)}): {shown_bt}{extra_bt}")

        if not lines:
            return None

        header = "Workspace context (Turn 1):\n" + "\n".join(lines)
        if len(header) > _MAX_FIRST_TURN_HEADER_CHARS:
            header = truncate_word_boundary(header, _MAX_FIRST_TURN_HEADER_CHARS)
        return header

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

        bt_path = self.workspace / "knowledge" / "BACKTRACKS.md"
        if bt_path.is_file():
            try:
                entries = load_backtracks(bt_path)
                prompt_tokens = {
                    t.lower()
                    for t in re.findall(r"[A-Za-z0-9_-]{3,}", prompt_text)
                    if t.lower() not in _STOPWORDS
                }
                matched = []
                for e in entries:
                    if e.id.lower() in prompt_text.lower():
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
                        "Known dead ends from knowledge/BACKTRACKS.md:\n" + "\n".join(bt_lines)
                    )
            except Exception:
                pass

        if (self.workspace / "knowledge" / "claims").is_dir():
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
                        "Relevant stale or refuted claims in knowledge/claims/:\n"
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

