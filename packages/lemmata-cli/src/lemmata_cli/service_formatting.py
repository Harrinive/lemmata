"""Physics label humanizers, cached plot thumbnails, proposal formatters, and cluster detection helpers."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lemmata_core import (
    load_lemmata_config,
    normalize_prose_escapes,
)

THUMBNAIL_MAX_WIDTH = 480
THUMBNAIL_TARGET_MAX_BYTES = 120 * 1024
SVG_MAX_INLINE_BYTES = 2 * 1024 * 1024
CARD_PREVIEW_WIDTH = 920
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"})
RASTER_PREVIEW_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_JOB_ID_RE = re.compile(r"^[0-9]+(?:_[0-9\[\]-]+)?(?:\.[0-9A-Za-z_+-]+)?$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "have", "what", "when", "where",
        "why", "how", "are", "was", "were", "will", "would", "should", "could", "can", "not",
        "but", "into", "out", "about", "check", "run", "plot", "make", "show", "use", "using",
        "get", "set", "all", "any", "our", "your", "please", "help", "file", "code", "data",
    }
)

_UNIT_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("_GHz", "(GHz)"),
    ("_MHz", "(MHz)"),
    ("_kHz", "(kHz)"),
    ("_THz", "(THz)"),
    ("_Hz", "(Hz)"),
    ("_ns", "(ns)"),
    ("_us", "($\\mu$s)"),
    ("_ms", "(ms)"),
    ("_ps", "(ps)"),
    ("_mK", "(mK)"),
    ("_uK", "($\\mu$K)"),
    ("_K", "(K)"),
    ("_meV", "(meV)"),
    ("_ueV", "($\\mu$eV)"),
    ("_eV", "(eV)"),
    ("_dBm", "(dBm)"),
    ("_dB", "(dB)"),
    ("_rad", "(rad)"),
    ("_mT", "(mT)"),
    ("_T", "(T)"),
    ("_fF", "(fF)"),
    ("_nH", "(nH)"),
    ("_pH", "(pH)"),
    ("_Ohm", "($\\Omega$)"),
    ("_ohm", "($\\Omega$)"),
)
_TIME_BASE_RE = re.compile(r"^(?:T_?[12]|tau|time|duration|delay|pulse)", re.IGNORECASE)

_QUALIFIER_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("_sweet_spot", "(sweet spot)"),
    ("_half_flux", "(half-flux)"),
    ("_zero_flux", "(zero-flux)"),
    ("_ladder", "ladder"),
    ("_prod", "(prod)"),
    ("_ref", "(ref)"),
    ("_purcell", "Purcell"),
    ("_Purcell", "Purcell"),
    ("_echo", "echo"),
    ("_ramsey", "Ramsey"),
    ("_max", "max"),
    ("_min", "min"),
    ("_error", "error"),
    ("_err", "error"),
    ("_rel", "relative"),
    ("_tol", "tolerance"),
)

_EXACT_PHYSICS_SYMBOLS: dict[str, str] = {
    "f01": "$f_{01}$",
    "f_01": "$f_{01}$",
    "f02": "$f_{02}$",
    "f_02": "$f_{02}$",
    "f12": "$f_{12}$",
    "f_12": "$f_{12}$",
    "f_r": "$f_r$",
    "fr": "$f_r$",
    "f_res": "$f_r$",
    "f_q": "$f_q$",
    "fq": "$f_q$",
    "omega_01": "$\\omega_{01}$",
    "w01": "$\\omega_{01}$",
    "omega_r": "$\\omega_r$",
    "omega_q": "$\\omega_q$",
    "omega": "$\\omega$",
    "chi_01": "$\\chi_{01}$",
    "chi01": "$\\chi_{01}$",
    "chi_01_2pi": "$\\chi_{01}/2\\pi$",
    "chi_2pi": "$\\chi/2\\pi$",
    "chi": "$\\chi$",
    "e_j": "$E_J$",
    "ej": "$E_J$",
    "e_c": "$E_C$",
    "ec": "$E_C$",
    "e_l": "$E_L$",
    "el": "$E_L$",
    "phi_ext": "$\\Phi_{\\text{ext}}$",
    "phi_ext_over_phi0": "$\\Phi_{\\text{ext}} / \\Phi_0$",
    "flux_ext": "$\\Phi_{\\text{ext}} / \\Phi_0$",
    "varphi_ext": "$\\varphi_{\\text{ext}}$",
    "phi_0": "$\\Phi_0$",
    "phi0": "$\\Phi_0$",
    "abs_n_01": "$|\\langle 0|\\hat{n}|1\\rangle|$",
    "abs_phi_01": "$|\\langle 0|\\hat{\\varphi}|1\\rangle|$",
    "abs_varphi_01": "$|\\langle 0|\\hat{\\varphi}|1\\rangle|$",
    "t1": "$T_1$",
    "t_1": "$T_1$",
    "t2": "$T_2$",
    "t_2": "$T_2$",
    "t2_star": "$T_2^*$",
    "t_2_star": "$T_2^*$",
    "t_phi": "$T_\\varphi$",
    "tphi": "$T_\\varphi$",
    "n_cut": "$N_{\\text{cut}}$",
    "ncut": "$N_{\\text{cut}}$",
    "n_dim": "$N_{\\text{dim}}$",
    "n_levels": "$N_{\\text{levels}}$",
    "n_g": "$n_g$",
    "ng": "$n_g$",
    "n_th": "$n_{\\text{th}}$",
    "n_bar": "$\\bar{n}$",
    "g_qr": "$g_{\\text{qr}}$",
    "g": "$g$",
    "kappa": "$\\kappa$",
    "gamma_1": "$\\gamma_1$",
    "gamma_phi": "$\\gamma_\\varphi$",
    "gamma": "$\\gamma$",
    "alpha": "$\\alpha$",
    "beta": "$\\beta$",
    "delta": "$\\Delta$",
    "eta": "$\\eta$",
    "lambda": "$\\lambda$",
    "sigma": "$\\sigma$",
    "tau": "$\\tau$",
    "theta": "$\\theta$",
    "psi": "$\\psi$",
}

_GREEK_LATEX_LOWER: dict[str, str] = {
    "psi": "\\psi",
    "phi": "\\phi",
    "chi": "\\chi",
    "omega": "\\omega",
    "delta": "\\delta",
    "alpha": "\\alpha",
    "beta": "\\beta",
    "gamma": "\\gamma",
    "kappa": "\\kappa",
    "lambda": "\\lambda",
    "sigma": "\\sigma",
    "tau": "\\tau",
    "eta": "\\eta",
    "theta": "\\theta",
}

_GREEK_LATEX_UPPER: dict[str, str] = {
    "psi": "\\Psi",
    "phi": "\\Phi",
    "omega": "\\Omega",
    "delta": "\\Delta",
    "gamma": "\\Gamma",
    "lambda": "\\Lambda",
    "sigma": "\\Sigma",
    "theta": "\\Theta",
}

_PROSE_NOUN_SUFFIXES: frozenset[str] = frozenset(
    {
        "parameter", "parameters", "param", "params", "regime", "regimes", "model", "models",
        "scheme", "schemes", "coupling", "couplings", "method", "methods", "framework", "frameworks",
        "ratio", "ratios", "metric", "metrics", "study", "studies", "limit", "limits",
        "application", "applications", "hamiltonian", "hamiltonians", "architecture", "circuit",
        "design", "mode", "modes", "phase", "state", "states", "type", "value", "values", "range",
        "sweep", "scan", "check", "test", "analysis", "condition", "criterion", "approximation",
        "protocol", "mechanism", "effect", "term", "factor", "scale", "shift", "rate", "time",
        "frequency", "energy", "bandwidth", "noise", "loss", "decay", "error", "bound", "threshold",
        "window", "zone", "region", "class", "family", "variant", "version", "config", "setting",
        "option", "flag", "index", "level", "order", "basis", "space", "matrix", "operator",
        "element", "spectrum", "branch", "channel", "path", "loop", "gate", "pulse", "drive",
        "readout", "qubit", "resonator", "system",
    }
)

_PHYSICS_SUBSCRIPT_ABBREVS: frozenset[str] = frozenset(
    {
        "ext", "eff", "osc", "res", "cav", "phot", "rot", "crit", "tot", "int",
        "rms", "avg", "sat", "ref", "lab", "th", "phi", "varphi", "dc", "ac", "rf", "qr", "qd", "qb",
        "min", "max", "bar", "cut", "ion", "safe", "leak", "worst", "bare", "full",
        "lim", "peak", "rel", "abs", "opt", "best", "nom", "win", "band",
        "par", "gnd", "arm", "bot", "top", "rail", "bulk", "sys", "env", "ind",
        "cap", "odd", "even", "sym", "asym", "kin", "pot", "shunt", "sub", "loc",
        "net", "mid", "diag", "lin", "iso", "vac", "cpl", "drv",
    }
)

_SUBSCRIPT_ENGLISH_STOPWORDS: frozenset[str] = frozenset(
    {"in", "at", "of", "to", "by", "on", "or", "is", "as", "no", "vs", "up", "id"}
)

_FILE_EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$")
_SNAKE_VALUE_TOKEN_RE = re.compile(r"\b[A-Za-z0-9]{2,}(?:_[A-Za-z0-9]+)+\b")
_PI_WORD_RE = re.compile(r"^(\d*)pi$")

_ABS_MATEL_RE = re.compile(r"^abs_(n|phi|varphi)_?(\d)(\d)$", re.IGNORECASE)
_FREQ_PAIR_RE = re.compile(r"^f_?(\d)(\d)$", re.IGNORECASE)
_OMEGA_PAIR_RE = re.compile(r"^(?:omega|w)_?(\d)(\d)$", re.IGNORECASE)
_CHI_PAIR_RE = re.compile(r"^chi_?(\d)(\d)$", re.IGNORECASE)
_ENERGY_IDX_RE = re.compile(r"^E_?(\d+)$")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _pluralize(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


_MATH_CONTENT_HINT_RE = re.compile(r"[\\_^={}|<>+\-*/~≈≠≤≥±×·∈∀∃∞∂∇α-ωΑ-Ω]")
_CURRENCY_SPAN_RE = re.compile(
    r"^\d[\d,.]*\s+(?:and|or|to|per|vs|for|in|at|of|with|is|was|are|were|from|by)\b",
    re.IGNORECASE,
)
_UNCLOSED_MATH_OPEN_RE = re.compile(r"^\s*(?:\\[A-Za-z]+|[{(\[]|[A-Za-z][_^=])")
_PRIORITY_SORT_ORDER: dict[str, int] = {
    "core": 0,
    "supporting": 1,
    "archived": 2,
}
_STATUS_SORT_ORDER: dict[str, int] = {
    "stale": 0,
    "accepted": 1,
    "draft": 2,
    "working": 2,
    "verified": 1,
    "proposed": 2,
    "refuted": 3,
    "superseded": 4,
    "quarantined": 5,
}


def _find_unescaped_delim(text: str, start: int, delim: str) -> int:
    """Find the next unescaped occurrence of `delim` starting at `start`."""
    idx = start
    limit = len(text) - len(delim)
    while idx <= limit:
        if text[idx] == "\\":
            if delim.startswith("\\") and text.startswith(delim, idx):
                return idx
            idx += 2
            continue
        if text.startswith(delim, idx):
            return idx
        idx += 1
    return -1


def _find_inline_dollar_end(text: str, open_idx: int) -> int:
    """Find matching closing `$` for an inline math span, preserving currency like `$100`."""
    n = len(text)
    idx = open_idx + 1
    while idx < n:
        ch = text[idx]
        if ch == "\\":
            idx += 2
            continue
        if ch == "\n" and idx + 1 < n and text[idx + 1] == "\n":
            return -1
        if ch == "$":
            if idx + 1 < n and text[idx + 1] == "$":
                return -1
            inner = text[open_idx + 1 : idx]
            trimmed = inner.strip()
            if not trimmed:
                return -1
            if _CURRENCY_SPAN_RE.match(trimmed):
                return -1
            has_edge_space = inner[0].isspace() or inner[-1].isspace()
            has_math_hint = bool(_MATH_CONTENT_HINT_RE.search(trimmed))
            if has_edge_space and not has_math_hint:
                return -1
            if idx + 1 < n and text[idx + 1].isdigit() and (trimmed[0].isdigit() or not has_math_hint):
                return -1
            return idx
        idx += 1
    return -1


def _scan_math_spans(text: str) -> tuple[list[tuple[int, int, str]], list[int]]:
    """Scan balanced math spans (`$$...$$`, `\\[...\\]`, `\\(...\\)`, `$...$`) and any unclosed openers."""
    spans: list[tuple[int, int, str]] = []
    unclosed: list[int] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 < n:
                nxt = text[i + 1]
                if nxt in {"\\", "$"}:
                    i += 2
                    continue
                if nxt == "[":
                    end = _find_unescaped_delim(text, i + 2, "\\]")
                    if end != -1 and text[i + 2 : end].strip():
                        spans.append((i, end + 2, "display"))
                        i = end + 2
                        continue
                    unclosed.append(i)
                    i += 2
                    continue
                if nxt == "(":
                    end = _find_unescaped_delim(text, i + 2, "\\)")
                    if end != -1 and text[i + 2 : end].strip():
                        spans.append((i, end + 2, "inline"))
                        i = end + 2
                        continue
                    unclosed.append(i)
                    i += 2
                    continue
            i += 1
            continue

        if ch == "$":
            if i + 1 < n and text[i + 1] == "$":
                end = _find_unescaped_delim(text, i + 2, "$$")
                if end != -1 and text[i + 2 : end].strip():
                    spans.append((i, end + 2, "display"))
                    i = end + 2
                    continue
                unclosed.append(i)
                i += 2
                continue
            end = _find_inline_dollar_end(text, i)
            if end != -1:
                spans.append((i, end + 1, "inline"))
                i = end + 1
                continue
            tail = text[i + 1 :]
            if _UNCLOSED_MATH_OPEN_RE.match(tail):
                unclosed.append(i)
            i += 1
            continue

        i += 1
    return spans, unclosed


def _strip_math_spans(text: str, spans: list[tuple[int, int, str]]) -> str:
    if not spans:
        return text
    parts: list[str] = []
    cursor = 0
    for start, end, _ in spans:
        parts.append(text[cursor:start])
        cursor = end
    parts.append(text[cursor:])
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _scan_inline_code_spans(
    text: str, math_spans: list[tuple[int, int, str]]
) -> list[tuple[int, int]]:
    """Scan balanced inline backtick spans strictly outside math spans."""
    spans: list[tuple[int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        inside_math = next((e for s, e, _ in math_spans if s <= i < e), None)
        if inside_math is not None:
            i = inside_math
            continue
        if text[i] == "\\" and i + 1 < n and text[i + 1] == "`":
            i += 2
            continue
        if text[i] == "`":
            tick_run = 0
            while i + tick_run < n and text[i + tick_run] == "`":
                tick_run += 1
            if tick_run in {1, 2}:
                j = i + tick_run
                close_idx = -1
                while j <= n - tick_run:
                    if text[j] == "\n":
                        break
                    if any(s <= j < e for s, e, _ in math_spans):
                        break
                    if text[j] == "`":
                        close_run = 0
                        while j + close_run < n and text[j + close_run] == "`":
                            close_run += 1
                        if close_run == tick_run:
                            close_idx = j
                            break
                        j += close_run
                        continue
                    j += 1
                if close_idx != -1 and text[i + tick_run : close_idx].strip():
                    spans.append((i, close_idx + tick_run))
                    i = close_idx + tick_run
                    continue
            i += tick_run
            continue
        i += 1
    return spans


_ATX_HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.*)$")


def _strip_atx_heading_text(raw_line: str) -> str | None:
    """Return heading text if `raw_line` is a non-empty ATX Markdown heading, else None."""
    m = _ATX_HEADING_LINE_RE.match(raw_line)
    if not m:
        return None
    text = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", m.group(1)).strip()
    return text or None


def _extract_first_prose_paragraph(statement: str) -> str:
    """Extract the first non-heading prose paragraph from a Markdown claim statement.

    Skips leading ATX headings (e.g. ``### Overview``) so card takeaways and
    mention previews lead with substance rather than a section label, falling
    back to the first heading text only if the statement has no prose lines.
    """
    raw = normalize_prose_escapes(statement or "").strip()
    if not raw:
        return ""
    heading_fallback = ""
    for block in re.split(r"\n\s*\n", raw):
        block = block.strip()
        if not block:
            continue
        prose_lines: list[str] = []
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            heading_text = _strip_atx_heading_text(stripped)
            if heading_text is not None:
                if not heading_fallback:
                    heading_fallback = heading_text
                continue
            cleaned = re.sub(r"^[-*+•]\s+", "", stripped).strip()
            if cleaned:
                prose_lines.append(cleaned)
        if prose_lines:
            return re.sub(r"\s+", " ", " ".join(prose_lines)).strip()
    return re.sub(r"\s+", " ", heading_fallback).strip()


def truncate_word_boundary(text: str, max_chars: int = 72) -> str:
    """Truncate text cleanly at a word boundary with '…', never mid-word, mid-LaTeX, or mid-code."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"\.{3}$", "\u2026", cleaned)
    if not cleaned:
        return ""

    spans, unclosed_starts = _scan_math_spans(cleaned)
    code_spans = _scan_inline_code_spans(cleaned, spans)
    atomic_spans: list[tuple[int, int]] = [(s, e) for s, e, _ in spans] + code_spans
    if len(cleaned) <= max_chars and not unclosed_starts:
        return cleaned

    cut = max(1, max_chars - 1) if len(cleaned) > max_chars else len(cleaned)
    if unclosed_starts and unclosed_starts[0] < cut:
        cut = unclosed_starts[0]

    for s_start, s_end in atomic_spans:
        if s_start < cut < s_end:
            cut = s_start
            break

    if cut < len(cleaned) and not cleaned[cut].isspace():
        already_after_space = cut > 0 and cleaned[cut - 1].isspace()
        ends_exact_span = any(s_end == cut for _, s_end in atomic_spans) and cleaned[cut] in ",.;:!?)]}"
        if not already_after_space and not ends_exact_span:
            safe_space = -1
            for idx in range(cut - 1, -1, -1):
                if cleaned[idx].isspace() and not any(s <= idx < e for s, e in atomic_spans):
                    safe_space = idx
                    break
            if safe_space > 0:
                cut = safe_space
            elif any(s < cut for s, _ in atomic_spans):
                prev_end = max((e for _, e in atomic_spans if e <= cut), default=0)
                cut = prev_end

    candidate = cleaned[:cut].rstrip()
    ends_with_span = next(
        ((s, e, k) for s, e, k in spans if e == len(candidate)),
        None,
    )
    if ends_with_span is None:
        candidate = candidate.rstrip(" ,;:-–—([/")
        # Drop dangling trailing articles/prepositions/conjunctions when enough context remains
        cand_words = candidate.split()
        dangling_tail = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "by", "with"}
        while len(cand_words) >= 4 and "$" not in cand_words[-1] and cand_words[-1].lower() in dangling_tail:
            cand_words.pop()
        if len(cand_words) < len(candidate.split()):
            candidate = " ".join(cand_words).rstrip(" ,;:-–—([/")
            ends_with_span = next(
                ((s, e, k) for s, e, k in spans if e == len(candidate)),
                None,
            )

    if not candidate:
        plain = _strip_math_spans(cleaned, spans)
        if unclosed_starts:
            plain = plain[: unclosed_starts[0]].strip()
        if plain:
            plain_cut = max(1, max_chars - 1)
            if len(plain) > plain_cut:
                sub = plain[:plain_cut]
                if not plain[plain_cut].isspace() and " " in sub:
                    head, _ = sub.rsplit(" ", 1)
                    if head.strip():
                        sub = head
                return sub.rstrip(" ,;:-–—([/") + "…"
            return f"{plain.rstrip(' ,;:-–—([/')}…"
        if spans:
            first_start, first_end, _ = spans[0]
            return cleaned[first_start:first_end]
        return cleaned[: max(1, max_chars - 1)].rstrip(" ,;:-–—([/") + "…"

    if ends_with_span is not None and ends_with_span[2] == "display":
        return candidate
    return f"{candidate}…"


def _is_all_caps_greek(token: str) -> bool:
    return token.isupper() and token.lower() in _GREEK_LATEX_LOWER


def _format_greek_subscript(head: str, sub: str) -> str | None:
    low_head = head.lower()
    if low_head not in _GREEK_LATEX_LOWER or head.isupper():
        return None
    low_sub = sub.lower()
    if not low_sub or low_sub in _PROSE_NOUN_SUFFIXES or low_sub in _SUBSCRIPT_ENGLISH_STOPWORDS:
        return None
    is_digits = sub.isdigit()
    is_short_index = bool(re.fullmatch(r"[A-Za-z]{1,2}\d*", sub))
    is_abbrev = low_sub in _PHYSICS_SUBSCRIPT_ABBREVS
    if not (is_digits or is_short_index or is_abbrev):
        return None
    if head[0].isupper() and low_head in _GREEK_LATEX_UPPER:
        macro = _GREEK_LATEX_UPPER[low_head]
    else:
        macro = _GREEK_LATEX_LOWER[low_head]
    if is_digits:
        sub_tex = sub if len(sub) == 1 else f"{{{sub}}}"
    elif len(sub) == 1:
        sub_tex = sub
    elif low_sub in {"phi", "varphi"}:
        sub_tex = f"{{\\{low_sub}}}"
    else:
        sub_tex = f"{{\\text{{{sub}}}}}"
    return f"${macro}_{sub_tex}$"


_PROSE_KEY_HINT_RE = re.compile(r"[\s(),/]")
_PROSE_SUBSCRIPT_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_\\$`|])(\|)?([A-Za-z]+(?:_[A-Za-z0-9]+)+)(\|)?(?![A-Za-z0-9_^|]|,[A-Za-z0-9]|\.[A-Za-z])"
)


def _strip_matched_outer_quotes(text: str) -> str:
    """Unwrap redundant matched outer single/double quotes without splitting multi-quoted text."""
    cleaned = text.strip()
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {'"', "'"}:
        q = cleaned[0]
        inner = cleaned[1:-1]
        if q in inner:
            break
        cleaned = inner.strip()
    return cleaned


def _format_latin_subscript(head: str, sub: str) -> str | None:
    if len(head) != 1 or not head.isalpha():
        return None
    low_sub = sub.lower()
    if not low_sub or low_sub in _PROSE_NOUN_SUFFIXES or low_sub in _SUBSCRIPT_ENGLISH_STOPWORDS:
        return None
    is_digits = sub.isdigit()
    is_short_index = bool(re.fullmatch(r"[A-Za-z]{1,2}\d*", sub))
    is_abbrev = low_sub in _PHYSICS_SUBSCRIPT_ABBREVS
    if not (is_digits or is_short_index or is_abbrev):
        return None
    if is_digits:
        sub_tex = sub if len(sub) == 1 else f"{{{sub}}}"
    elif len(sub) == 1:
        sub_tex = sub
    elif low_sub in {"phi", "varphi"}:
        sub_tex = f"{{\\{low_sub}}}"
    elif is_abbrev:
        sub_tex = f"{{\\text{{{sub}}}}}"
    else:
        sub_tex = f"{{{sub}}}"
    return f"${head}_{sub_tex}$"


def _format_inline_physics_token(token: str) -> str | None:
    parts = token.split("_")
    if _is_all_caps_greek(parts[0]):
        return None
    exact = _EXACT_PHYSICS_SYMBOLS.get(token.lower())
    if exact is not None:
        return exact
    if len(parts) == 2:
        greek = _format_greek_subscript(parts[0], parts[1])
        if greek is not None:
            return greek
        return _format_latin_subscript(parts[0], parts[1])
    return None


def _format_prose_physics_key(text: str) -> str:
    """Preserve human prose capitalization and existing math while formatting bare physics subscripts."""
    math_spans, _ = _scan_math_spans(text)
    code_spans = _scan_inline_code_spans(text, math_spans)
    protected = sorted([(s, e) for s, e, _ in math_spans] + code_spans)

    def _replace_token(match: re.Match[str]) -> str:
        open_bar, tok, close_bar = match.group(1), match.group(2), match.group(3)
        formatted = _format_inline_physics_token(tok)
        if formatted is None:
            return match.group(0)
        if open_bar and close_bar and formatted.startswith("$") and formatted.endswith("$"):
            return f"$|{formatted[1:-1]}|$"
        return f"{open_bar or ''}{formatted}{close_bar or ''}"

    if not protected:
        return _PROSE_SUBSCRIPT_TOKEN_RE.sub(_replace_token, text)

    out: list[str] = []
    cursor = 0
    for s_start, s_end in protected:
        if s_start > cursor:
            out.append(_PROSE_SUBSCRIPT_TOKEN_RE.sub(_replace_token, text[cursor:s_start]))
        if s_end > cursor:
            out.append(text[max(cursor, s_start) : s_end])
            cursor = s_end
    if cursor < len(text):
        out.append(_PROSE_SUBSCRIPT_TOKEN_RE.sub(_replace_token, text[cursor:]))
    return "".join(out)


def format_physics_key(
    key: str,
    explicit_labels: dict[str, str] | None = None,
    convention_labels: dict[str, str] | None = None,
    hdf5_labels: dict[str, str] | None = None,
    hdf5_units: dict[str, str] | None = None,
) -> str:
    """Humanize a physics parameter/observable identifier into crisp LaTeX/prose with zero raw snake_case."""
    raw = key.strip()
    if not raw:
        return ""
    unquoted = _strip_matched_outer_quotes(raw)
    if not unquoted:
        return ""
    stripped = unquoted[4:] if unquoted.startswith("num.") else unquoted

    for label_map in (explicit_labels, convention_labels, hdf5_labels):
        if not label_map:
            continue
        for candidate in (raw, unquoted, stripped):
            if candidate in label_map and label_map[candidate].strip():
                return label_map[candidate].strip()

    def _attach_hdf5_unit(rendered: str) -> str:
        if not hdf5_units:
            return rendered
        for candidate in (raw, unquoted, stripped):
            unit = hdf5_units.get(candidate, "").strip()
            if unit and unit.lower() not in rendered.lower():
                return f"{rendered} ({unit})"
        return rendered

    if _PROSE_KEY_HINT_RE.search(stripped):
        return _attach_hdf5_unit(_format_prose_physics_key(stripped))

    if "$" in stripped:
        return _attach_hdf5_unit(stripped)

    work = stripped
    unit_suffix = ""
    low_work_orig = work.lower()
    for suf, display_unit in _UNIT_SUFFIXES:
        # Multi-character units (_ghz, _mhz, _khz, _ns, _mev, ...) match case-insensitively;
        # single-letter units (_K, _T) stay case-sensitive to avoid clobbering indices.
        matched = (
            low_work_orig.endswith(suf.lower())
            if len(suf) >= 3
            else work.endswith(suf)
        )
        if matched and len(work) > len(suf):
            work = work[: -len(suf)]
            unit_suffix = display_unit
            break
    if not unit_suffix and work.endswith("_s") and len(work) > 2 and _TIME_BASE_RE.match(work[:-2]):
        work = work[:-2]
        unit_suffix = "(s)"

    low_work = work.lower()
    if low_work in {"t1_purcell", "t_1_purcell"}:
        return f"$T_1^{{\\text{{Purcell}}}}$ {unit_suffix}".strip()
    if low_work in {"t2_echo", "t_2_echo"}:
        return f"$T_{{2,\\text{{echo}}}}$ {unit_suffix}".strip()

    qualifiers: list[str] = []
    changed = True
    while changed:
        changed = False
        for suf, qlabel in _QUALIFIER_SUFFIXES:
            if work.endswith(suf) and len(work) > len(suf):
                work = work[: -len(suf)]
                qualifiers.insert(0, qlabel)
                changed = True
                break

    low = work.lower()
    first_part = work.split("_", 1)[0]
    base_label: str | None = (
        None
        if (_is_all_caps_greek(work) or _is_all_caps_greek(first_part))
        else _EXACT_PHYSICS_SYMBOLS.get(low)
    )

    if base_label is None and "_over_" in work:
        lhs_raw, rhs_raw = work.split("_over_", 1)
        if lhs_raw and rhs_raw and "_over_" not in rhs_raw:
            lhs_lbl = format_physics_key(lhs_raw)
            rhs_lbl = format_physics_key(rhs_raw)
            if (
                lhs_lbl.startswith("$")
                and lhs_lbl.endswith("$")
                and rhs_lbl.startswith("$")
                and rhs_lbl.endswith("$")
                and lhs_lbl.count("$") == 2
                and rhs_lbl.count("$") == 2
            ):
                base_label = f"${lhs_lbl[1:-1]} / {rhs_lbl[1:-1]}$"

    if base_label is None:
        m_mat = _ABS_MATEL_RE.match(work)
        if m_mat:
            op_raw, i_idx, j_idx = m_mat.group(1).lower(), m_mat.group(2), m_mat.group(3)
            op_tex = "\\hat{n}" if op_raw == "n" else "\\hat{\\varphi}"
            base_label = f"$|\\langle {i_idx}|{op_tex}|{j_idx}\\rangle|$"

    if base_label is None:
        m_f = _FREQ_PAIR_RE.match(work)
        if m_f:
            base_label = f"$f_{{{m_f.group(1)}{m_f.group(2)}}}$"

    if base_label is None and not _is_all_caps_greek(first_part):
        m_w = _OMEGA_PAIR_RE.match(work)
        if m_w:
            base_label = f"$\\omega_{{{m_w.group(1)}{m_w.group(2)}}}$"

    if base_label is None and not _is_all_caps_greek(first_part):
        m_chi = _CHI_PAIR_RE.match(work)
        if m_chi:
            base_label = f"$\\chi_{{{m_chi.group(1)}{m_chi.group(2)}}}$"

    if base_label is None:
        m_e = _ENERGY_IDX_RE.match(work)
        if m_e:
            base_label = f"$E_{{{m_e.group(1)}}}$"

    if base_label is None and re.fullmatch(r"[a-zA-Z]\d+", work) and work.lower() != "h5":
        base_label = _format_latin_subscript(work[0], work[1:])

    if base_label is None and "_" in work:
        parts = work.split("_")
        if len(parts) == 2:
            base_label = _format_greek_subscript(parts[0], parts[1]) or _format_latin_subscript(
                parts[0], parts[1]
            )

    if base_label is None:
        _mixed_case_units = {
            "THz", "GHz", "MHz", "kHz", "Hz",
            "TeV", "GeV", "MeV", "keV", "meV", "ueV", "eV",
            "mK", "mT", "Pa", "mV", "mA", "dBm", "dB",
        }
        tokens: list[str] = []
        for raw_seg in re.split(r"[_.]+", work):
            if not raw_seg:
                continue
            if raw_seg in _mixed_case_units or raw_seg.lower() in _EXACT_PHYSICS_SYMBOLS:
                tokens.append(raw_seg)
                continue
            for sub in re.split(r"(?<=[a-z0-9])(?=[A-Z])", raw_seg):
                if not sub:
                    continue
                if sub in _mixed_case_units:
                    tokens.append(sub)
                else:
                    tokens.extend(p for p in re.split(r"(?<=[A-Z])(?=[A-Z][a-z])", sub) if p)
        if not tokens:
            base_label = stripped.replace("_", " ").strip()
        else:
            rendered_tokens: list[str] = []
            for idx, tok in enumerate(tokens):
                low_tok = tok.lower()
                sym = (
                    None
                    if (low_tok in _GREEK_LATEX_LOWER or tok.isupper())
                    else _EXACT_PHYSICS_SYMBOLS.get(low_tok)
                )
                if sym is not None:
                    rendered_tokens.append(sym)
                elif tok in _mixed_case_units or tok.isupper() and 2 <= len(tok) <= 5:
                    rendered_tokens.append(tok)
                elif idx == 0:
                    rendered_tokens.append(tok.capitalize())
                else:
                    rendered_tokens.append(tok.lower())
            base_label = " ".join(rendered_tokens)

    parts_out = [base_label]
    if qualifiers:
        parts_out.extend(qualifiers)
    if unit_suffix:
        parts_out.append(unit_suffix)
    rendered = " ".join(p for p in parts_out if p).strip()
    return rendered if unit_suffix else _attach_hdf5_unit(rendered)


_BARE_MATH_OP_HEADS: frozenset[str] = frozenset({"sum", "prod"})
_OP_INDEX_STOPWORDS: frozenset[str] = frozenset(
    {
        "in", "at", "of", "to", "by", "on", "or", "is", "as", "no", "vs", "up", "id",
        "if", "it", "do", "go", "so", "an", "be", "we", "he", "me", "my", "us", "ok",
    }
)


def _humanize_snake_token(match: re.Match[str]) -> str:
    tok = match.group(0)
    if tok.lower() in _EXACT_PHYSICS_SYMBOLS:
        return tok
    parts = tok.split("_")
    if len(parts) == 2 and _format_greek_subscript(parts[0], parts[1]) is not None:
        return tok
    if (
        len(parts) == 2
        and parts[0] in _BARE_MATH_OP_HEADS
        and re.fullmatch(r"[A-Za-z]{1,2}\d*", parts[1])
        and parts[1].lower() not in _OP_INDEX_STOPWORDS
    ):
        return tok
    alpha_parts = [p for p in parts if any(c.isalpha() for c in p)]
    has_lower_word = any(p.islower() and p.isalpha() and len(p) >= 2 for p in parts)
    if len(alpha_parts) < 2 or not has_lower_word:
        return tok
    return " ".join(_PI_WORD_RE.sub(r"\1π", p) for p in parts)


def format_regime_value(val: Any) -> str:
    """Format a regime scalar/range/enum value into readable text while preserving LaTeX and file paths."""
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return _format_number(val)
    if isinstance(val, list):
        if len(val) == 2:
            return f"{format_regime_value(val[0])}–{format_regime_value(val[1])}"
        return ", ".join(format_regime_value(v) for v in val[:6])
    if isinstance(val, dict):
        if set(val.keys()) <= {"min", "max"} and val:
            if "min" in val and "max" in val:
                return f"{format_regime_value(val['min'])}–{format_regime_value(val['max'])}"
            if "min" in val:
                return f"≥ {format_regime_value(val['min'])}"
            return f"≤ {format_regime_value(val['max'])}"
        return ", ".join(
            f"{format_physics_key(str(k))} = {format_regime_value(v)}" for k, v in list(val.items())[:4]
        )

    text = str(val).strip()
    if not text:
        return "—"

    spans, _ = _scan_math_spans(text)
    if not spans:
        segments: list[tuple[str, bool]] = [(text, False)]
    else:
        segments = []
        cursor = 0
        for s_start, s_end, _ in spans:
            if s_start > cursor:
                segments.append((text[cursor:s_start], False))
            segments.append((text[s_start:s_end], True))
            cursor = s_end
        if cursor < len(text):
            segments.append((text[cursor:], False))

    rendered: list[str] = []
    for seg, is_math in segments:
        if is_math or "\\" in seg:
            rendered.append(seg)
            continue
        chunks = re.split(r"(\s+)", seg)
        out_chunks: list[str] = []
        for chunk in chunks:
            if not chunk or chunk.isspace():
                out_chunks.append(chunk)
                continue
            stripped_chunk = chunk.strip("()[]{}.,;:'\"")
            base_chunk = stripped_chunk.split("#", 1)[0]
            if "/" in base_chunk or "://" in base_chunk or _FILE_EXT_RE.search(base_chunk):
                out_chunks.append(chunk)
                continue
            out_chunks.append(_SNAKE_VALUE_TOKEN_RE.sub(_humanize_snake_token, chunk))
        rendered.append("".join(out_chunks))
    return "".join(rendered)


def rank_observable_key(obs_key: str, primary_observable: str | None = None) -> tuple[int, str]:
    """Rank physics observables so physically primary quantities beat auxiliary matrix elements."""
    if primary_observable and obs_key == primary_observable:
        return (0, obs_key.lower())
    low = obs_key.lower()

    # Auxiliary diagnostics & matrix elements ranked last
    if any(
        tok in low
        for tok in ("norm", "residual", "hermiticity", "unitarity", "runtime", "elapsed", "iter")
    ) or low.endswith(("_err", "_error")):
        return (9, low)
    if any(
        tok in low
        for tok in ("abs_n", "abs_phi", "abs_varphi", "matrix_elem", "overlap", "charge_matrix", "flux_matrix")
    ):
        return (8, low)

    # Primary transition frequencies & energy gaps
    if re.match(r"^(?:f_?01|omega_?01|w01|gap|transition_freq|qubit_freq|freq_01)(?:_|$)", low):
        return (1, low)
    # Secondary transition frequencies, dispersive shifts, anharmonicity, couplings
    if any(
        tok in low
        for tok in ("chi", "dispersive", "anharmonicity", "alpha", "f02", "f_02", "f12", "f_12", "g_qr", "detuning", "delta")
    ):
        return (2, low)
    # Fidelity, coherence, decay, readout
    if any(
        tok in low
        for tok in ("fidelity", "t1", "t_1", "t2", "t_2", "tphi", "coherence", "purcell", "snr", "kappa", "gamma")
    ):
        return (3, low)
    # General energies & frequencies
    if any(tok in low for tok in ("energy", "freq", "omega", "eigen", "e0", "e1", "e_0", "e_1")):
        return (4, low)
    return (5, low)


def _downscale_image_bytes(
    src: Path,
    *,
    max_width: int = THUMBNAIL_MAX_WIDTH,
    target_max_bytes: int = THUMBNAIL_TARGET_MAX_BYTES,
) -> tuple[bytes, str] | None:
    try:
        orig_bytes = src.read_bytes()
    except OSError:
        return None
    orig_size = len(orig_bytes)
    if orig_size <= 0:
        return None
    orig_mime = mimetypes.guess_type(str(src))[0] or "image/png"

    def _cap_to_original(cand_bytes: bytes, cand_mime: str) -> tuple[bytes, str]:
        if len(cand_bytes) >= orig_size:
            return orig_bytes, orig_mime
        return cand_bytes, cand_mime

    try:
        from PIL import Image

        with Image.open(io.BytesIO(orig_bytes)) as opened:
            img = opened.copy()

        def _encode_jpeg(pil_img: Any, *, quality: int = 82) -> bytes:
            rgb = Image.new("RGB", pil_img.size, (255, 255, 255))
            if pil_img.mode in {"RGBA", "LA"}:
                rgb.paste(pil_img, mask=pil_img.split()[-1])
            elif pil_img.mode == "P" and "transparency" in pil_img.info:
                rgba = pil_img.convert("RGBA")
                rgb.paste(rgba, mask=rgba.split()[-1])
            else:
                rgb.paste(pil_img.convert("RGB"))
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True)
            return buf.getvalue()

        def _encode_quant_png(pil_img: Any, *, quantize_colors: int = 256) -> bytes:
            buf = io.BytesIO()
            work_img = pil_img
            if work_img.mode not in {"RGB", "RGBA"}:
                work_img = work_img.convert("RGBA")
            if work_img.mode == "RGBA":
                work_img = work_img.quantize(
                    colors=quantize_colors, method=Image.Quantize.FASTOCTREE
                )
            else:
                work_img = work_img.convert("RGB").quantize(colors=quantize_colors)
            work_img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()

        if img.width > max_width:
            new_h = max(1, round(img.height * (max_width / img.width)))
            img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

        jpeg_bytes = _encode_jpeg(img, quality=82)
        png_bytes = _encode_quant_png(img, quantize_colors=256)

        if len(png_bytes) < len(jpeg_bytes):
            best_bytes, best_mime = png_bytes, "image/png"
        else:
            best_bytes, best_mime = jpeg_bytes, "image/jpeg"

        if len(best_bytes) > target_max_bytes:
            jpeg_lo = _encode_jpeg(img, quality=70)
            if len(jpeg_lo) < len(best_bytes):
                best_bytes, best_mime = jpeg_lo, "image/jpeg"
            if len(best_bytes) > target_max_bytes and img.width > 360:
                small_h = max(1, round(img.height * (360 / img.width)))
                small_img = img.resize((360, small_h), Image.Resampling.LANCZOS)
                jpeg_sm = _encode_jpeg(small_img, quality=72)
                if len(jpeg_sm) < len(best_bytes):
                    best_bytes, best_mime = jpeg_sm, "image/jpeg"

        return _cap_to_original(best_bytes, best_mime)
    except Exception:
        pass

    if shutil.which("sips"):
        fd, tmp_out = tempfile.mkstemp(prefix="phys-thumb-", suffix=".jpg")
        os.close(fd)
        try:
            proc = subprocess.run(
                [
                    "sips",
                    "-Z",
                    str(max_width),
                    "-s",
                    "format",
                    "jpeg",
                    "-s",
                    "formatOptions",
                    "82",
                    str(src),
                    "--out",
                    tmp_out,
                ],
                capture_output=True,
                timeout=15,
                check=False,
            )
            out_path = Path(tmp_out)
            if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
                return _cap_to_original(out_path.read_bytes(), "image/jpeg")
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp_out)

    if orig_size > target_max_bytes:
        return None
    return orig_bytes, orig_mime


def encode_image_data_uri(
    path: Path,
    *,
    workspace: Path | None = None,
    max_width: int = THUMBNAIL_MAX_WIDTH,
    cache_dir: Path | None = None,
) -> str | None:
    """Encode a workspace-confined local plot image as a data URI, downscaling high-DPI PNGs instead of dropping."""
    try:
        resolved = path.expanduser().resolve()
        if workspace is not None and not resolved.is_relative_to(workspace.expanduser().resolve()):
            return None
        if not resolved.is_file() or resolved.suffix.lower() not in IMAGE_EXTENSIONS:
            return None
        st = resolved.stat()
        if st.st_size <= 0:
            return None
    except OSError:
        return None

    ext = resolved.suffix.lower()
    if ext == ".svg":
        if st.st_size > SVG_MAX_INLINE_BYTES:
            return None
        try:
            raw = resolved.read_bytes()
        except OSError:
            return None
        return f"data:image/svg+xml;base64,{base64.b64encode(raw).decode('ascii')}"

    cache_key = hashlib.sha256(
        f"v2|{resolved}|{st.st_mtime_ns}|{st.st_size}|{max_width}".encode()
    ).hexdigest()[:32]

    if cache_dir is not None:
        for cand_ext, cand_mime in ((".jpg", "image/jpeg"), (".png", "image/png")):
            cached_path = cache_dir / f"{cache_key}{cand_ext}"
            if cached_path.is_file():
                try:
                    raw = cached_path.read_bytes()
                    if raw:
                        return f"data:{cand_mime};base64,{base64.b64encode(raw).decode('ascii')}"
                except OSError:
                    pass

    downscaled = _downscale_image_bytes(resolved, max_width=max_width)
    if downscaled is None:
        return None
    thumb_bytes, mime = downscaled

    if cache_dir is not None:
        out_ext = ".jpg" if mime == "image/jpeg" else ".png"
        target_cache = cache_dir / f"{cache_key}{out_ext}"
        with contextlib.suppress(OSError):
            cache_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=f".{cache_key}.", suffix=".tmp", dir=str(cache_dir))
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(thumb_bytes)
                    fh.flush()
                os.replace(tmp_name, target_cache)
            except OSError:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)

    return f"data:{mime};base64,{base64.b64encode(thumb_bytes).decode('ascii')}"


def _format_number(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return str(val)
        if abs(val) >= 1e4 or (0 < abs(val) < 1e-3):
            return f"{val:.3e}"
        return f"{val:.4g}"
    return str(val)


def _infer_uniform_decimals(nums: list[float], max_decimals: int = 4) -> int:
    """Infer uniform decimal precision across a numeric series (-1 signals scientific notation)."""
    finite = [n for n in nums if math.isfinite(n)]
    if not finite:
        return 0
    max_abs = max(abs(n) for n in finite)
    nonzero = [abs(n) for n in finite if n != 0]
    min_nz = min(nonzero) if nonzero else 0.0
    if all(abs(n - round(n)) < 1e-9 for n in finite) and max_abs < 1e5:
        return 0
    if max_abs >= 1e4 or (0 < min_nz < 1e-3):
        return -1
    best = 0
    for n in finite:
        sig = f"{n:.4g}"
        if "." in sig and "e" not in sig and "E" not in sig:
            best = max(best, len(sig.split(".", 1)[1]))
    return min(max_decimals, best)


def _format_headline_number(val: float, decimals: int) -> str:
    if decimals < 0:
        raw = "0.00e+0" if val == 0 else f"{val:.2e}"
    else:
        raw = f"{val:.{decimals}f}"
        if re.fullmatch(r"-(?:0\.0+|0)", raw):
            raw = raw[1:]
    return raw.replace("-", "\u2212", 1) if raw.startswith("-") else raw


def _format_headline_range(label: str, nums: list[float]) -> str:
    lo, hi = min(nums), max(nums)
    decimals = _infer_uniform_decimals(nums, max_decimals=4)
    lo_s = _format_headline_number(lo, decimals)
    if math.isclose(lo, hi, rel_tol=1e-9, abs_tol=1e-12):
        return f"{label}: {lo_s}"
    hi_s = _format_headline_number(hi, decimals)
    if lo < 0 or hi < 0:
        return f"{label}: {lo_s} to {hi_s}"
    return f"{label}: {lo_s} – {hi_s}"


def _is_numeric(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


_PROPOSAL_FIELD_LABELS: dict[str, str] = {
    "status": "Status",
    "priority": "Priority",
    "priority_rationale": "Priority rationale",
    "spine_order": "Spine order",
    "card_template": "Card template",
    "title": "Title",
    "summary": "Summary",
    "statement": "Statement",
    "kind": "Kind",
    "cluster": "Topic",
    "topic": "Topic",
    "regime": "Parameter regime",
    "tags": "Tags",
    "artifacts": "Artifacts",
    "conventions_sha256": "Conventions lock",
}

_HEALTH_SEVERITY: dict[str, int] = {
    "pass": 0,
    "unverified": 1,
    "warn": 2,
    "fail": 3,
}

_SNAKE_TOKEN_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_BACKTICK_KV_RE = re.compile(r"`([A-Za-z0-9_.\-]+)\s*:\s*([^`]+)`")
_DIFF_FILE_RE = re.compile(r"^(?:---|\+\+\+)\s+[ab]/(?:lemmata/claims/)?(.+?)(?:\.md)?\s*$")
_YAML_KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.\-]*)\s*:\s*(.*)$")


def _humanize_proposal_field(raw_field: str, conv_labels: dict[str, str] | None = None) -> str:
    cleaned = _strip_matched_outer_quotes(raw_field)
    if not cleaned:
        return "Detail"
    low = cleaned.lower()
    if low in _PROPOSAL_FIELD_LABELS:
        return _PROPOSAL_FIELD_LABELS[low]
    if "_" in cleaned or _PROSE_KEY_HINT_RE.search(cleaned):
        return format_physics_key(cleaned, convention_labels=conv_labels)
    return cleaned.capitalize()


def _humanize_proposal_value(raw_val: Any, conv_labels: dict[str, str] | None = None) -> str:
    if raw_val is None:
        return "—"
    if isinstance(raw_val, bool):
        return "yes" if raw_val else "no"
    if isinstance(raw_val, (int, float)):
        return _format_number(raw_val)
    if isinstance(raw_val, list):
        return ", ".join(_humanize_proposal_value(v, conv_labels) for v in raw_val[:6])
    if isinstance(raw_val, dict):
        parts = [
            f"{format_physics_key(str(k), convention_labels=conv_labels)} = {_humanize_proposal_value(v, conv_labels)}"
            for k, v in list(raw_val.items())[:5]
        ]
        return ", ".join(parts)
    text = str(raw_val).strip().strip('"').strip("'")
    if not text:
        return "—"
    if text.lower() in {
        "accepted",
        "draft",
        "working",
        "verified",
        "stale",
        "proposed",
        "refuted",
        "superseded",
        "quarantined",
    }:
        return {"verified": "Accepted", "working": "Draft", "proposed": "Draft"}.get(
            text.lower(), text.capitalize()
        )
    return format_regime_value(text)


def _clean_proposal_text(
    text: str,
    title_by_id: dict[str, str],
    conv_labels: dict[str, str] | None = None,
) -> str:
    """Clean proposal rationale prose: remove backticked YAML keys, snake_case tokens, and raw claim IDs."""
    if not text:
        return ""

    # Replace backticked `key: value` pairs outside math spans
    def _replace_backtick_kv(match: re.Match[str]) -> str:
        k_lbl = _humanize_proposal_field(match.group(1), conv_labels)
        v_lbl = _humanize_proposal_value(match.group(2), conv_labels)
        return f"{k_lbl}: {v_lbl}"

    out = _BACKTICK_KV_RE.sub(_replace_backtick_kv, text)
    # Remove any remaining backticks wrapping plain identifiers
    out = re.sub(r"`([^`$]+)`", lambda m: _humanize_proposal_value(m.group(1), conv_labels), out)

    # Split on math spans so we never alter anything inside `$...$` or `$$...$$`
    parts = re.split(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)", out)
    cleaned_parts: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            cleaned_parts.append(part)
            continue
        seg = _SNAKE_TOKEN_RE.sub(lambda m: m.group(0).replace("_", " "), part)
        # Replace known claim IDs with concise quoted titles so primary views stay ID-free
        for cid, ctitle in title_by_id.items():
            if cid and cid in seg:
                short = truncate_word_boundary(ctitle, max_chars=44)
                quoted_repl = f"“{short}”".replace("\\", "\\\\")
                seg = re.sub(rf"\b{re.escape(cid)}\b", quoted_repl, seg)
        cleaned_parts.append(seg)
    return re.sub(r"\s{2,}", " ", "".join(cleaned_parts)).strip()


def _summarize_proposal_changes(
    data: dict[str, Any],
    title_by_id: dict[str, str],
    conv_labels: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Build structured, human-readable, math-aware change rows from proposal ops or unified diff."""
    summaries: list[dict[str, str]] = []

    def _target_label(cid: str) -> str:
        if cid in title_by_id:
            return title_by_id[cid]
        cleaned = Path(cid).stem.replace("_", " ").replace("-", " ").strip()
        return cleaned or "Claim"

    ops = data.get("operations")
    if isinstance(ops, list) and ops:
        for op_spec in ops:
            if not isinstance(op_spec, dict):
                continue
            op = str(op_spec.get("op") or "").strip().lower()
            if op == "update_node":
                target = _target_label(str(op_spec.get("node_id") or ""))
                fields = op_spec.get("fields")
                if isinstance(fields, dict) and fields:
                    for fk, fv in fields.items():
                        summaries.append(
                            {
                                "op": "Update",
                                "target": target,
                                "field": _humanize_proposal_field(str(fk), conv_labels),
                                "summary": _humanize_proposal_value(fv, conv_labels),
                            }
                        )
                else:
                    summaries.append({"op": "Update", "target": target, "field": "Claim", "summary": "Refresh claim"})
            elif op == "delete_node":
                nid = str(op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id") or "")
                target = _target_label(nid)
                summaries.append(
                    {
                        "op": "Delete",
                        "target": target,
                        "field": "Claim",
                        "summary": "Remove claim and incident links",
                    }
                )
            elif op == "add_edge":
                src = _target_label(str(op_spec.get("source") or ""))
                tgt = _target_label(str(op_spec.get("target") or ""))
                kind = str(op_spec.get("kind") or "relates_to").replace("_", " ")
                summaries.append({"op": "Link", "target": src, "field": kind.capitalize(), "summary": tgt})
            elif op == "remove_edge":
                src = _target_label(str(op_spec.get("source") or ""))
                tgt = _target_label(str(op_spec.get("target") or ""))
                kind = str(op_spec.get("kind") or "relates_to").replace("_", " ")
                summaries.append({"op": "Unlink", "target": src, "field": kind.capitalize(), "summary": tgt})
            elif op == "recluster":
                nids = op_spec.get("node_ids") or []
                cluster = str(op_spec.get("cluster") or "General")
                for nid in nids[:5]:
                    summaries.append(
                        {"op": "Topic", "target": _target_label(str(nid)), "field": "Topic", "summary": cluster}
                    )
            elif op == "merge":
                target = _target_label(str(op_spec.get("target_id") or ""))
                srcs = op_spec.get("source_ids") or []
                summaries.append(
                    {
                        "op": "Merge",
                        "target": target,
                        "field": "Claims",
                        "summary": f"Combine {_pluralize(len(srcs), 'source claim')}",
                    }
                )
            elif op == "split":
                src = _target_label(str(op_spec.get("source_id") or ""))
                new_nodes = op_spec.get("new_nodes") or []
                summaries.append(
                    {
                        "op": "Split",
                        "target": src,
                        "field": "Claims",
                        "summary": f"Split into {_pluralize(len(new_nodes), 'claim')}",
                    }
                )
            elif op == "supersede":
                old_lbl = _target_label(str(op_spec.get("old_id") or ""))
                new_node = op_spec.get("new_node")
                new_lbl = (
                    str(new_node.get("title"))
                    if isinstance(new_node, dict) and new_node.get("title")
                    else _target_label(str(op_spec.get("new_id") or ""))
                )
                summaries.append({"op": "Supersede", "target": old_lbl, "field": "Replaced by", "summary": new_lbl})
        if summaries:
            return summaries

    # Fallback: parse unified_diff into structured math-aware change rows without raw diff syntax
    unified_diff = str(data.get("unified_diff") or "")
    if not unified_diff.strip():
        return summaries

    current_target = "Claim"
    removed_kv: dict[str, str] = {}
    added_kv: dict[str, str] = {}
    removed_prose: list[str] = []
    added_prose: list[str] = []

    def _flush_file() -> None:
        seen_keys: set[str] = set()
        for k, new_v in added_kv.items():
            seen_keys.add(k)
            field_lbl = _humanize_proposal_field(k, conv_labels)
            new_h = _humanize_proposal_value(new_v, conv_labels)
            if k in removed_kv:
                old_h = _humanize_proposal_value(removed_kv[k], conv_labels)
                summaries.append(
                    {
                        "op": "Update",
                        "target": current_target,
                        "field": field_lbl,
                        "summary": f"{old_h} → {new_h}",
                    }
                )
            else:
                summaries.append({"op": "Add", "target": current_target, "field": field_lbl, "summary": new_h})
        for k, old_v in removed_kv.items():
            if k in seen_keys:
                continue
            summaries.append(
                {
                    "op": "Remove",
                    "target": current_target,
                    "field": _humanize_proposal_field(k, conv_labels),
                    "summary": _humanize_proposal_value(old_v, conv_labels),
                }
            )
        if added_prose:
            summaries.append(
                {
                    "op": "Update" if removed_prose else "Add",
                    "target": current_target,
                    "field": "Statement",
                    "summary": truncate_word_boundary(" ".join(added_prose), max_chars=140),
                }
            )
        elif removed_prose:
            summaries.append(
                {
                    "op": "Remove",
                    "target": current_target,
                    "field": "Statement",
                    "summary": truncate_word_boundary(" ".join(removed_prose), max_chars=140),
                }
            )
        removed_kv.clear()
        added_kv.clear()
        removed_prose.clear()
        added_prose.clear()

    for line in unified_diff.splitlines():
        m_file = _DIFF_FILE_RE.match(line)
        if m_file:
            if line.startswith("---"):
                _flush_file()
            raw_cid = Path(m_file.group(1).strip()).name
            current_target = _target_label(raw_cid)
            continue
        if line.startswith("@@") or not line:
            continue
        if line.startswith("-") and not line.startswith("---"):
            body = line[1:].strip()
            if not body or body == "---":
                continue
            m_kv = _YAML_KV_RE.match(body)
            if m_kv and m_kv.group(1) not in {"id", "updated_at", "created_at"}:
                removed_kv[m_kv.group(1)] = m_kv.group(2)
            elif not m_kv:
                removed_prose.append(body)
        elif line.startswith("+") and not line.startswith("+++"):
            body = line[1:].strip()
            if not body or body == "---":
                continue
            m_kv = _YAML_KV_RE.match(body)
            if m_kv and m_kv.group(1) not in {"id", "updated_at", "created_at"}:
                added_kv[m_kv.group(1)] = m_kv.group(2)
            elif not m_kv:
                added_prose.append(body)

    _flush_file()
    return summaries


def _vscode_file_uri(root: Path, rel_or_abs: str, line: int | None = None) -> str:
    p = Path(rel_or_abs)
    full = p.expanduser().resolve() if p.is_absolute() else (root / p).resolve()
    quoted = urllib.parse.quote(str(full), safe="/:")
    prefix = "vscode://file" if quoted.startswith("/") else "vscode://file/"
    suffix = f":{line}" if line and line > 0 else ""
    return f"{prefix}{quoted}{suffix}"


def _read_json_safe(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json_safe(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
            fh.flush()
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


# ---------------------------------------------------------------------------
# Cluster detection & auto-gating
# ---------------------------------------------------------------------------


def detect_configured_clusters(
    workspace: Path | None = None,
    *,
    global_srunx_config: Path | None = None,
) -> list[dict[str, Any]]:
    """Detect whether any real Slurm cluster (e.g., Quest) is configured locally or per-project."""
    clusters: dict[str, dict[str, Any]] = {}

    # 1. Global `~/.config/srunx/config.toml`
    srunx_global = (global_srunx_config or (Path.home() / ".config" / "srunx" / "config.toml")).expanduser()
    if srunx_global.is_file():
        try:
            import tomllib

            data = tomllib.loads(srunx_global.read_text(encoding="utf-8"))
            raw_clusters = data.get("clusters") or data.get("cluster") or {}
            if isinstance(raw_clusters, dict):
                if "hostname" in raw_clusters or "ssh_alias" in raw_clusters:
                    cname = str(raw_clusters.get("name") or raw_clusters.get("ssh_alias") or "quest")
                    clusters[cname] = {
                        "name": cname,
                        "source": str(srunx_global),
                        "hostname": str(raw_clusters.get("hostname") or ""),
                        "scheduler": "slurm",
                    }
                else:
                    for cname, cfg in raw_clusters.items():
                        if isinstance(cfg, dict):
                            clusters[str(cname)] = {
                                "name": str(cname),
                                "source": str(srunx_global),
                                "hostname": str(cfg.get("hostname") or cfg.get("host") or ""),
                                "scheduler": "slurm",
                            }
        except Exception:
            pass

    # 2. Project-local `srunx.toml` (ignore unexpanded placeholder-only files unless hostname set)
    if workspace is not None:
        proj_srunx = workspace / "srunx.toml"
        if proj_srunx.is_file():
            try:
                import tomllib

                data = tomllib.loads(proj_srunx.read_text(encoding="utf-8"))
                raw_csec = data.get("cluster")
                csec: dict[str, Any] = raw_csec if isinstance(raw_csec, dict) else {}
                alias = str(csec.get("ssh_alias") or csec.get("name") or "").strip()
                acct = str(csec.get("account") or "").strip()
                if alias and "${" not in acct:
                    clusters.setdefault(
                        alias,
                        {
                            "name": alias,
                            "source": str(proj_srunx),
                            "hostname": alias,
                            "scheduler": "slurm",
                        },
                    )
            except Exception:
                pass

        # 3. Project `lemmata/config.yaml` configured Slurm hosts (non-placeholder)
        harness_path = workspace / "lemmata" / "config.yaml"
        if harness_path.is_file():
            try:
                cfg = load_lemmata_config(harness_path)
                for hname, hprof in cfg.hosts.items():
                    if hprof.scheduler == "slurm" and hprof.default_account and "${" not in hprof.default_account:
                        clusters.setdefault(
                            hname,
                            {
                                "name": hname,
                                "source": str(harness_path),
                                "hostname": hprof.ssh_alias or hname,
                                "scheduler": "slurm",
                            },
                        )
            except Exception:
                pass

    return list(clusters.values())




def _normalize_slurm_state(raw: str) -> str:
    code = raw.strip().upper()
    mapping = {
        "R": "running",
        "RUNNING": "running",
        "PD": "pending",
        "PENDING": "pending",
        "QUEUED": "pending",
        "CG": "completing",
        "COMPLETING": "completing",
        "CD": "completed",
        "COMPLETED": "completed",
        "F": "failed",
        "FAILED": "failed",
        "CA": "cancelled",
        "CANCELLED": "cancelled",
        "TO": "timeout",
        "TIMEOUT": "timeout",
        "OOM": "out_of_memory",
        "OUT_OF_MEMORY": "out_of_memory",
    }
    return mapping.get(code, code.lower())


def _slurm_to_ui_state(state: str) -> str:
    low = state.strip().lower()
    if low in {"running", "completing"}:
        return "working"
    if low == "completed":
        return "done"
    if low in {"failed", "timeout", "out_of_memory"}:
        return "error"
    return "waiting"

