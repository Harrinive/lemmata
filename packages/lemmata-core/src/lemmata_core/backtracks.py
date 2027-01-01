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
    """Parse structured `yaml backtrack` blocks from `BACKTRACKS.md`."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    entries: list[BacktrackEntry] = []
    for match in _ENTRY_BLOCK_RE.finditer(text):
        raw = yaml.safe_load(match.group(2))
        if isinstance(raw, dict):
            entries.append(BacktrackEntry.model_validate(raw))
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
