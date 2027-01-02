"""Negative-result and pitfall memory (`lemmata/BACKTRACKS.md`)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

_OPEN_FENCE_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})([^\r\n]*)$")
_YAML_BACKTRACK_INFO_RE = re.compile(r"^\s*yaml\s+backtrack\s*$")
_SECTION_HEADING_RE = re.compile(r"^#{1,2}\s+")
_PROSE_HEADING_RE = re.compile(
    r"^##\s+(?:\[)?(BT-[A-Za-z0-9._-]+)(?:\])?(?:\s*[:\-–—]\s*(.*?)|\s+(.+?))?\s*$",
    re.IGNORECASE,
)
_RULED_OUT_RE = re.compile(
    r"^-\s*\*\*Ruled out:\*\*\s*(.+)$|^Ruled out:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_RECONSIDER_RE = re.compile(
    r"^-\s*\*\*Reconsider when:\*\*\s*(.+)$|^Reconsider when:\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)


_SCAFFOLD_EXAMPLE_TITLE = "under-resolved grid at strong coupling"
_CLOSE_COMMENT_MARKER = "-->"


def _advance_inline_code_span(line: str, pos: int) -> int | None:
    if pos >= len(line) or line[pos] != "`":
        return None
    end_ticks = pos
    while end_ticks < len(line) and line[end_ticks] == "`":
        end_ticks += 1
    tick_len = end_ticks - pos
    scan = end_ticks
    while scan < len(line):
        idx = line.find("`", scan)
        if idx == -1:
            return end_ticks
        close_end = idx
        while close_end < len(line) and line[close_end] == "`":
            close_end += 1
        if close_end - idx == tick_len:
            return close_end
        scan = close_end
    return end_ticks


def _strip_html_comments_line(line: str, in_comment: bool) -> tuple[str, bool]:
    out: list[str] = []
    pos = 0
    length = len(line)
    while pos < length:
        if in_comment:
            end_idx = line.find(_CLOSE_COMMENT_MARKER, pos)
            if end_idx == -1:
                return "".join(out), True
            pos = end_idx + 3
            in_comment = False
            continue
        if line[pos] == "`":
            next_pos = _advance_inline_code_span(line, pos)
            assert next_pos is not None
            out.append(line[pos:next_pos])
            pos = next_pos
            continue
        if line.startswith("<!--", pos):
            pos += 4
            in_comment = True
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), in_comment


def _line_has_unquoted_close_comment(line: str) -> bool:
    pos = 0
    length = len(line)
    while pos < length:
        if line[pos] == "`":
            next_pos = _advance_inline_code_span(line, pos)
            assert next_pos is not None
            pos = next_pos
            continue
        if line.startswith(_CLOSE_COMMENT_MARKER, pos):
            return True
        pos += 1
    return False


def _find_last_close_comment_line(lines: list[str]) -> int:
    in_fence: tuple[str, int] | None = None
    last_close_line = -1
    for idx, raw_line in enumerate(lines):
        if in_fence is not None:
            fchar, flen = in_fence
            stripped_close = raw_line.strip()
            if (
                len(raw_line) - len(raw_line.lstrip(" ")) <= 3
                and stripped_close
                and set(stripped_close) == {fchar}
                and len(stripped_close) >= flen
            ):
                in_fence = None
            continue
        fm = _OPEN_FENCE_RE.match(raw_line)
        if fm and not (fm.group(1)[0] == "`" and "`" in fm.group(2)):
            in_fence = (fm.group(1)[0], len(fm.group(1)))
            continue
        if _line_has_unquoted_close_comment(raw_line):
            last_close_line = idx
    return last_close_line


def _scan_backtracks_with_comment_state(
    raw_text: str,
) -> tuple[list[str], list[tuple[str, str, list[str], bool]], int | None]:
    yaml_blocks: list[str] = []
    prose_sections: list[tuple[str, str, list[str], bool]] = []
    current_prose: list[Any] | None = None
    in_fence: tuple[str, int, bool] | None = None
    yaml_buf: list[str] = []
    in_comment = False
    in_unclosed_comment = False
    unclosed_close_line: int | None = None

    lines = raw_text.splitlines()
    last_close_line = _find_last_close_comment_line(lines)

    for idx, raw_line in enumerate(lines):
        if in_fence is not None:
            fchar, flen, is_bt_yaml = in_fence
            stripped_close = raw_line.strip()
            if (
                len(raw_line) - len(raw_line.lstrip(" ")) <= 3
                and stripped_close
                and set(stripped_close) == {fchar}
                and len(stripped_close) >= flen
            ):
                if is_bt_yaml:
                    yaml_blocks.append("\n".join(yaml_buf))
                    if current_prose is not None:
                        current_prose[3] = True
                yaml_buf = []
                in_fence = None
            elif is_bt_yaml:
                yaml_buf.append(raw_line)
            continue

        if in_unclosed_comment:
            fm_recover = _OPEN_FENCE_RE.match(raw_line)
            hm_recover = _PROSE_HEADING_RE.match(raw_line)
            is_real_yaml_fence = bool(
                fm_recover
                and fm_recover.group(1)[0] == "`"
                and "`" not in fm_recover.group(2)
                and _YAML_BACKTRACK_INFO_RE.match(fm_recover.group(2))
            )
            is_real_bt_heading = bool(
                hm_recover
                and (
                    (hm_recover.group(2) or hm_recover.group(3) or "").strip().lower()
                    != _SCAFFOLD_EXAMPLE_TITLE
                )
            )
            if is_real_yaml_fence or is_real_bt_heading:
                in_unclosed_comment = False
                in_comment = False
                unclosed_close_line = idx
            else:
                continue

        visible, next_in_comment = _strip_html_comments_line(raw_line, in_comment)
        if next_in_comment and idx >= last_close_line:
            in_unclosed_comment = True
            in_comment = False
            if not visible.strip():
                continue
        else:
            in_comment = next_in_comment
        if not visible.strip():
            if current_prose is not None:
                current_prose[2].append("")
            continue

        fm = _OPEN_FENCE_RE.match(visible)
        if fm:
            fence_seq, info = fm.group(1), fm.group(2)
            if fence_seq[0] == "`" and "`" in info:
                pass
            else:
                is_bt = fence_seq[0] == "`" and bool(_YAML_BACKTRACK_INFO_RE.match(info))
                in_fence = (fence_seq[0], len(fence_seq), is_bt)
                yaml_buf = []
                continue

        if _SECTION_HEADING_RE.match(visible):
            if current_prose is not None:
                prose_sections.append(
                    (current_prose[0], current_prose[1], current_prose[2], current_prose[3])
                )
                current_prose = None
            hm = _PROSE_HEADING_RE.match(visible)
            if hm:
                bt_id = hm.group(1).strip()
                title = (hm.group(2) or hm.group(3) or "").strip() or bt_id
                current_prose = [bt_id, title, [], False]
            continue

        if current_prose is not None:
            current_prose[2].append(visible)

    if current_prose is not None:
        prose_sections.append(
            (current_prose[0], current_prose[1], current_prose[2], current_prose[3])
        )
    if in_unclosed_comment:
        unclosed_close_line = len(lines)
    return yaml_blocks, prose_sections, unclosed_close_line


def _scan_backtracks_markdown(
    raw_text: str,
) -> tuple[list[str], list[tuple[str, str, list[str], bool]]]:
    yaml_blocks, prose_sections, _ = _scan_backtracks_with_comment_state(raw_text)
    return yaml_blocks, prose_sections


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
    yaml_blocks, prose_sections = _scan_backtracks_markdown(raw_text)
    entries: list[BacktrackEntry] = []
    seen_ids_lower: set[str] = set()
    for block in yaml_blocks:
        raw = yaml.safe_load(block)
        if isinstance(raw, dict):
            entry = BacktrackEntry.model_validate(raw)
            entries.append(entry)
            seen_ids_lower.add(entry.id.strip().lower())

    for bt_id, title, body_lines, has_yaml_block in prose_sections:
        if has_yaml_block or bt_id.lower() in seen_ids_lower:
            continue
        body = "\n".join(body_lines).strip()
        if not body:
            continue
        m_ro = _RULED_OUT_RE.search(body)
        if m_ro:
            reason = (m_ro.group(1) or m_ro.group(2) or "").strip()
        else:
            first_lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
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
        seen_ids_lower.add(bt_id.lower())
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
        if existing_tail:
            _, _, close_idx = _scan_backtracks_with_comment_state(existing_tail)
            if close_idx is not None:
                existing_lines = existing_tail.splitlines()
                if close_idx < len(existing_lines):
                    healed_lines = [
                        *existing_lines[:close_idx],
                        _CLOSE_COMMENT_MARKER,
                        "",
                        *existing_lines[close_idx:],
                    ]
                    healed_text = "\n".join(healed_lines) + "\n"
                    path.write_text(healed_text, encoding="utf-8")
                    prefix = "" if healed_text.endswith("\n\n") else "\n"
                else:
                    sep = "" if existing_tail.endswith("\n") else "\n"
                    prefix = f"{sep}{_CLOSE_COMMENT_MARKER}\n\n"
            elif not existing_tail.endswith("\n\n"):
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
