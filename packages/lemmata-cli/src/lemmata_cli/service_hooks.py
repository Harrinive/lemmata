"""Permission write guards and quiet prompt hooks for `WorkbenchService`."""

from __future__ import annotations

import re
from typing import Any

from lemmata_core import evaluate_write_request, load_backtracks
from lemmata_kg import match_relevant_claims

from lemmata_cli.service_base import _ServiceBase
from lemmata_cli.service_formatting import _STOPWORDS


class _HooksMixin(_ServiceBase):
    # -----------------------------------------------------------------------
    # 5. Silent Guards (Gitignored Scientific Binary Protection & Backtracks)
    # -----------------------------------------------------------------------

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

    def check_prompt_hooks(
        self,
        *,
        prompt_text: str,
        session_id: str | None = None,
        live_sessions: list[dict[str, Any]] | None = None,
        is_first_turn: bool = False,
    ) -> dict[str, Any] | None:
        """Quiet prompt hook injecting relevant `BACKTRACKS.md` and stale or refuted claim warnings."""
        _ = (session_id, live_sessions, is_first_turn)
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

        if sections:
            return {"context": "\n\n".join(sections)}
        return None

