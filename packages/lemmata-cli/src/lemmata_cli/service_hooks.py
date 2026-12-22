"""Permission write guards and quiet prompt hooks for `WorkbenchService`."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from lemmata_core import evaluate_write_request, file_lock, load_backtracks
from lemmata_kg import KnowledgeGraphEngine, match_relevant_claims

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import _STOPWORDS, _read_json_safe, _write_json_safe

_NEW_SESSION_LOOKBACK_MINUTES = 15
_MAX_SESSION_WATERMARKS = 200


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

    def check_prompt_hooks(
        self,
        *,
        prompt_text: str,
        session_id: str | None = None,
        live_sessions: list[dict[str, Any]] | None = None,
        is_first_turn: bool = False,
    ) -> dict[str, Any] | None:
        """Quiet prompt hook injecting backtracks, stale or refuted claims, and one-shot researcher map updates."""
        _ = (live_sessions, is_first_turn)
        if not prompt_text.strip():
            return None
        sections: list[str] = []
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
                    if c["status"] in {"stale", "refuted"}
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

