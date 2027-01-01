"""Math- and code-aware prose escape normalization for claims and run metadata.

LLM JSON tool calls frequently emit literal backslash-escaped newlines (``\\n``,
``\\n\\n``, ``\\r\\n``) or tabs (``\\t``) inside prose strings. Naive string
replacement would corrupt LaTeX macros such as ``\\nu``, ``\\nabla``, ``\\neq``,
``\\text``, or ``\\times``. The helpers here split text into protected math/code
spans and prose spans so only genuine prose escapes are normalized.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# Protected spans: fenced code, inline code, display math, inline math.
# Kept verbatim so LaTeX macros and code literals are never altered.
_PROTECTED_SPAN_RE = re.compile(
    r"```[\s\S]*?```"
    r"|``[^`\n]+``"
    r"|`[^`\n]+`"
    r"|\$\$[\s\S]*?\$\$"
    r"|\\\[[\s\S]*?\\\]"
    r"|\\\([\s\S]*?\\\)"
    r"|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$"
)

# Known LaTeX macros beginning with `\n` (protected even if accidentally written bare outside `$...$`).
_LATEX_N_MACRO_TAIL = (
    r"(?:u|abla|eq|e|eg|ot|ewline|less|gtr|mid|parallel|ormalsize|oindent|atural"
    r"|subset|supset|subseteq|supseteq|sim|cong|approx|vdash|models|i|otag|umber"
    r"|onumber|orm|ewcommand|ewenvironment|ewtheorem|ode)\b"
)

_LITERAL_CRLF_RE = re.compile(r"(?<!\\)\\r\\n")
_LITERAL_LF_RE = re.compile(rf"(?<!\\)\\n(?!{_LATEX_N_MACRO_TAIL})")
_LITERAL_TAB_RE = re.compile(r"(?<!\\)\\t(?![A-Za-z])")


def _unescape_prose_chunk(chunk: str) -> str:
    if "\\" not in chunk:
        return chunk
    out = _LITERAL_CRLF_RE.sub("\n", chunk)
    out = _LITERAL_LF_RE.sub("\n", out)
    out = _LITERAL_TAB_RE.sub(" ", out)
    return out


def normalize_prose_escapes(text: str, *, single_line: bool = False) -> str:
    """Normalize literal ``\\n`` / ``\\r\\n`` / ``\\t`` escapes outside math and code spans.

    When ``single_line=True`` (titles, summaries, edge notes, regime values), newlines
    are collapsed into single spaces. Multi-line fields (statements, descriptions) keep
    real paragraph and bullet breaks intact.
    """
    if not text:
        return ""
    raw = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\\" in raw:
        parts: list[str] = []
        last = 0
        for match in _PROTECTED_SPAN_RE.finditer(raw):
            if match.start() > last:
                parts.append(_unescape_prose_chunk(raw[last : match.start()]))
            parts.append(match.group(0))
            last = match.end()
        if last < len(raw):
            parts.append(_unescape_prose_chunk(raw[last:]))
        raw = "".join(parts)

    if single_line:
        raw = re.sub(r"\s*\n+\s*", " ", raw)
        return raw.strip()
    return raw.strip()


def normalize_regime_values(regime: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize string values inside a claim `regime` dict without altering non-string types."""
    if not regime:
        return {}
    out: dict[str, Any] = {}
    for k, v in regime.items():
        if isinstance(v, str):
            out[k] = normalize_prose_escapes(v, single_line=True)
        else:
            out[k] = v
    return out


GENERIC_FIGURE_LABELS = frozenset(
    {"figure", "plot", "chart", "image", "attached plot", "claim figure"}
)


def clean_figure_caption(raw: str | None, *paths: str | None) -> str:
    """Return a single-line figure caption, or '' for empty, generic, or filename-only labels."""
    text = re.sub(r"\s+", " ", normalize_prose_escapes(str(raw or ""), single_line=True)).strip()
    if not text:
        return ""
    low = text.lower()
    if low in GENERIC_FIGURE_LABELS:
        return ""
    for candidate in paths:
        if not candidate:
            continue
        norm = str(candidate).strip().replace("\\", "/")
        if not norm:
            continue
        cp = Path(norm)
        if low in {norm.lower(), cp.name.lower(), cp.stem.lower()}:
            return ""
    return text


_CODE_OR_WINPATH_SPAN_RE = re.compile(
    r"```[\s\S]*?```"
    r"|~~~[\s\S]*?~~~"
    r"|``(?:[^`\n]|`(?!`))+``"
    r"|`[^`\n]+`"
    r"|\b[A-Za-z]:\\{1,2}[^\s\"'`${}|\\]+\\{1,2}[^\s\"'`${}|]+"
)
_MATH_SPAN_RE = re.compile(
    r"\$\$[\s\S]*?\$\$"
    r"|\\\[[\s\S]*?\\\]"
    r"|\\\([\s\S]*?\\\)"
    r"|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+(?<!\\)\$"
)
_DOUBLE_ESCAPED_LATEX_CMD_RE = re.compile(r"(\\+)(?=[A-Za-z]{2,})")
_DOUBLE_ESCAPED_MATH_DELIM_RE = re.compile(r"(\\+)(?=[{}|])")


def _collapse_even_backslashes(match: re.Match[str]) -> str:
    slashes = match.group(1)
    if len(slashes) >= 2 and len(slashes) % 2 == 0:
        return "\\"
    return slashes


def normalize_double_escaped_latex(text: str) -> str:
    """Collapse even-count double-escaped LaTeX macros (e.g. ``\\\\frac`` -> ``\\frac``) outside code spans.

    Preserves odd backslash counts (``\\frac``, ``\\\\\\frac``), line-break ``\\\\`` followed by
    whitespace, newlines, or brackets (e.g. ``a \\\\ b``, ``a \\\\[2pt]``), code spans (including
    tilde fences), and Windows drive paths. Also normalizes ``\\\\{``, ``\\\\}``, and ``\\\\|``
    inside math spans.
    """
    if not text or "\\\\" not in text:
        return text

    def _fix_chunk(chunk: str) -> str:
        if "\\\\" not in chunk:
            return chunk
        fixed = _MATH_SPAN_RE.sub(
            lambda m: _DOUBLE_ESCAPED_MATH_DELIM_RE.sub(_collapse_even_backslashes, m.group(0)),
            chunk,
        )
        return _DOUBLE_ESCAPED_LATEX_CMD_RE.sub(_collapse_even_backslashes, fixed)

    parts: list[str] = []
    last = 0
    for match in _CODE_OR_WINPATH_SPAN_RE.finditer(text):
        if match.start() > last:
            parts.append(_fix_chunk(text[last : match.start()]))
        parts.append(match.group(0))
        last = match.end()
    if last < len(text):
        parts.append(_fix_chunk(text[last:]))
    return "".join(parts)


__all__ = [
    "GENERIC_FIGURE_LABELS",
    "clean_figure_caption",
    "normalize_double_escaped_latex",
    "normalize_prose_escapes",
    "normalize_regime_values",
]
