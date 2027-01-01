"""Negative-result and pitfall memory (`lemmata/BACKTRACKS.md`)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

_ENTRY_BLOCK_RE = re.compile(
    r"^(`{3,})yaml\s+backtrack[ \t]*\r?\n(.*?)^\1[ \t]*(?:\r?\n|$)",
    re.DOTALL | re.MULTILINE,
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_PROSE_HEADING_RE = re.compile(
    r"^##\s+(?:\[)?(BT-[A-Za-z0-9._-]+)(?:\])?(?:\s*[:\-–—]?\s*(.+?))?\s*$",
    re.MULTILINE,
)
_RULED_OUT_RE = re.compile(
    r"^-\s*\*\*Ruled out:\*\*\s*(.+)$|^Ruled out:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_RECONSIDER_RE = re.compile(
    r"^-\s*\*\*Reconsider when:\*\*\s*(.+)$|^Reconsider when:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)


class BacktrackEntry(BaseModel):
    """Structured record of a ruled-out approach, parameter regime, or solver pitfall."""

    id: str
    title: str
    regime: dict[str, Any] = Field(default_factory=dict)
    hypothesis: str = ""
    reason_ruled_out: str
    evidence_refs: list[str] = Field(default_factory=list)
    reconsider_when: str = ""
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


def load_backtracks(path: Path) -> list[BacktrackEntry]:
    """Parse structured `yaml backtrack` blocks (plus prose `## [BT-...]` fallback) from `BACKTRACKS.md`."""
    if not path.exists():
        return []
    raw_text = path.read_text(encoding="utf-8")
    text = _HTML_COMMENT_RE.sub("", raw_text)
    entries: list[BacktrackEntry] = []
    seen_ids: set[str] = set()
    for match in _ENTRY_BLOCK_RE.finditer(text):
        raw = yaml.safe_load(match.group(2))
        if isinstance(raw, dict):
            entry = BacktrackEntry.model_validate(raw)
            entries.append(entry)
            seen_ids.add(entry.id)

    headings = list(_PROSE_HEADING_RE.finditer(text))
    for idx, hmatch in enumerate(headings):
        bt_id = hmatch.group(1).strip()
        if bt_id in seen_ids:
            continue
        title = (hmatch.group(2) or "").strip() or bt_id
        sec_start = hmatch.end()
        sec_end = headings[idx + 1].start() if idx + 1 < len(headings) else len(text)
        body = text[sec_start:sec_end].strip()
        if _ENTRY_BLOCK_RE.search(body):
            continue
        m_ro = _RULED_OUT_RE.search(body)
        if m_ro:
            reason = (m_ro.group(1) or m_ro.group(2) or "").strip()
        else:
            first_lines = [
                ln.strip()
                for ln in body.splitlines()
                if ln.strip() and not ln.strip().startswith(("```", "~~~"))
            ]
            reason = " ".join(first_lines[:3]).strip()[:400]
        if not reason:
            continue
        m_rec = _RECONSIDER_RE.search(body)
        reconsider = (m_rec.group(1) or m_rec.group(2) or "").strip() if m_rec else ""
        entries.append(
            BacktrackEntry(
                id=bt_id,
                title=title,
                reason_ruled_out=reason,
                reconsider_when=reconsider,
            )
        )
        seen_ids.add(bt_id)
    return entries


def _backtrack_fence(payload: str) -> str:
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", payload)), default=0)
    return "`" * max(3, longest + 1)


def append_backtrack(path: Path, entry: BacktrackEntry) -> None:
    """Append a human-readable Markdown section plus structured YAML block to `BACKTRACKS.md`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if not path.exists():
        path.write_text(
            "# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)\n\n"
            "Surfaced automatically before new parameter sweeps so agents do not repeat dead ends.\n\n",
            encoding="utf-8",
        )
    else:
        existing_tail = path.read_text(encoding="utf-8", errors="ignore")
        if existing_tail and not existing_tail.endswith("\n\n"):
            prefix = "\n" if existing_tail.endswith("\n") else "\n\n"
    yaml_payload = yaml.safe_dump(entry.model_dump(mode="json"), sort_keys=False).strip()
    fence = _backtrack_fence(yaml_payload)
    block = (
        f"{prefix}## [{entry.id}] {entry.title}\n\n"
        f"- **Ruled out:** {entry.reason_ruled_out}\n"
        + (f"- **Reconsider when:** {entry.reconsider_when}\n" if entry.reconsider_when else "")
        + f"\n{fence}yaml backtrack\n"
        + yaml_payload
        + f"\n{fence}\n\n"
    )
    with path.open("a", encoding="utf-8") as fh:
        fh.write(block)


def regime_value_matches(target: Any, rule: Any) -> bool:
    """Check whether a candidate parameter matches a scalar, list, or `[min, max]` interval rule."""
    if isinstance(rule, dict) and ("min" in rule or "max" in rule):
        try:
            val = float(target)
        except (TypeError, ValueError):
            return False
        if "min" in rule and val < float(rule["min"]):
            return False
        return not ("max" in rule and val > float(rule["max"]))
    if isinstance(rule, list):
        return target in rule or str(target) in [str(x) for x in rule]
    if isinstance(target, (int, float)) and isinstance(rule, (int, float)):
        return abs(float(target) - float(rule)) <= 1e-12 * max(1.0, abs(float(rule)))
    return str(target).lower() == str(rule).lower()


def find_matching_backtracks(
    entries: list[BacktrackEntry], candidate_params: dict[str, Any]
) -> list[BacktrackEntry]:
    """Return prior negative-result entries whose regime rules match `candidate_params`."""
    hits: list[BacktrackEntry] = []
    for entry in entries:
        if not entry.regime:
            continue
        matched_keys = 0
        for key, rule in entry.regime.items():
            if key in candidate_params and regime_value_matches(candidate_params[key], rule):
                matched_keys += 1
        if matched_keys == len(entry.regime):
            hits.append(entry)
    return hits
