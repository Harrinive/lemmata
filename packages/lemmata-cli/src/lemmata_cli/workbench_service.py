"""Unified backend service powering `lemmata` (Acpira runtime, MCP server, VS Code extension, and `lemmata view`).

Consolidates:
- Study/sweep grouping by solver `logic_hash` + 2D heatmaps, changed-only diffs, cached high-DPI thumbnails,
  humanized physics labels, priority headline observable ranking, and per-file deduplicated H5Web links
- Living Knowledge Graph feed + topological DAG layout via real `MarkdownClaimStore` (`PyYAML`, never hand-rolled)
- Cluster / Quest status auto-gating + native Acpira `rows/set` sidebar groups (`Quest` + `waiting`/`working`/`error`)
- Silent gitignored scientific binary deletion guard + `BACKTRACKS.md` prompt hook
- 1-click VS Code Visual Workbench & file URI launcher (`open_vscode`)
"""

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
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    RunCard,
    RunStatus,
    StudyGroup,
    load_backtracks,
    load_conventions,
    load_lemmata_config,
)
from lemmata_gc import (
    ReachabilityCollector,
    check_worktree_safety,
    is_scientific_binary,
    scan_gitignored_binaries,
)
from lemmata_hpc import AuthCircuitBreaker, is_auth_or_mfa_error, validate_ssh_target
from lemmata_kg import KnowledgeGraphEngine, parse_claim_markdown
from lemmata_runs import LemmataRunStore, LocalHdf5Adapter, hash_python_files
from lemmata_verify import (
    PhysicsVerificationGate,
    ZoteroArxivAdapter,
    check_convergence_ladder,
    check_latex_hardcoded_numbers,
)

THUMBNAIL_MAX_WIDTH = 640
THUMBNAIL_TARGET_MAX_BYTES = 120 * 1024
SVG_MAX_INLINE_BYTES = 2 * 1024 * 1024
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"})
_RECURSIVE_RM_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:(?:\S*/)?rm\s+[^\n]*(?:-[^\s]*[rR]|--recursive)|git\s+worktree\s+remove\b|git\s+clean\s+[^\n]*-[^\s]*[fdxX]|find\b[^\n]*\s-delete\b)",
    re.IGNORECASE,
)
_DIRECT_RM_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?(?:rm|unlink)\b",
    re.IGNORECASE,
)
_GUARD_WRAPPERS = frozenset({"env", "command", "sudo", "nice", "nohup", "xargs"})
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
    "exploratory": 2,
    "archived": 3,
}
_STATUS_SORT_ORDER: dict[str, int] = {
    "stale": 0,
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


def format_physics_key(
    key: str,
    explicit_labels: dict[str, str] | None = None,
    convention_labels: dict[str, str] | None = None,
) -> str:
    """Humanize a physics parameter/observable identifier into crisp LaTeX/prose with zero raw snake_case."""
    raw = key.strip()
    if not raw:
        return ""
    stripped = raw[4:] if raw.startswith("num.") else raw

    if explicit_labels:
        if raw in explicit_labels and explicit_labels[raw].strip():
            return explicit_labels[raw].strip()
        if stripped in explicit_labels and explicit_labels[stripped].strip():
            return explicit_labels[stripped].strip()
    if convention_labels:
        if raw in convention_labels and convention_labels[raw].strip():
            return convention_labels[raw].strip()
        if stripped in convention_labels and convention_labels[stripped].strip():
            return convention_labels[stripped].strip()

    if "$" in stripped:
        return stripped

    work = stripped
    unit_suffix = ""
    for suf, display_unit in _UNIT_SUFFIXES:
        if work.endswith(suf) and len(work) > len(suf):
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

    if base_label is None and "_" in work:
        parts = work.split("_")
        if len(parts) == 2:
            base_label = _format_greek_subscript(parts[0], parts[1])

    if base_label is None:
        tokens = [t for t in re.split(r"[_.]+", work) if t]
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
                elif tok.isupper() and 2 <= len(tok) <= 5:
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
    return " ".join(p for p in parts_out if p).strip()


def _humanize_snake_token(match: re.Match[str]) -> str:
    tok = match.group(0)
    if tok.lower() in _EXACT_PHYSICS_SYMBOLS:
        return tok
    parts = tok.split("_")
    if len(parts) == 2 and _format_greek_subscript(parts[0], parts[1]) is not None:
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
    """Downscale a raster image to a crisp thumbnail (`< target_max_bytes`) via Pillow or macOS `sips`."""
    try:
        from PIL import Image

        resampling = getattr(Image, "Resampling", Image)
        lanczos = getattr(resampling, "LANCZOS", 1)

        with Image.open(src) as opened:
            img = opened.copy()

        def _encode_png(pil_img: Any, *, quantize_colors: int | None = None) -> bytes:
            buf = io.BytesIO()
            work_img = pil_img
            if quantize_colors is not None:
                if work_img.mode not in {"RGB", "RGBA"}:
                    work_img = work_img.convert("RGBA")
                quant_method = getattr(getattr(Image, "Quantize", None), "FASTOCTREE", None)
                if work_img.mode == "RGBA" and quant_method is not None:
                    work_img = work_img.quantize(colors=quantize_colors, method=quant_method)
                else:
                    work_img = work_img.convert("RGB").quantize(colors=quantize_colors)
            work_img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()

        if img.width > max_width:
            new_h = max(1, round(img.height * (max_width / img.width)))
            img = img.resize((max_width, new_h), lanczos)

        png_bytes = _encode_png(img)
        if len(png_bytes) <= target_max_bytes:
            return png_bytes, "image/png"

        png_quant = _encode_png(img, quantize_colors=256)
        if len(png_quant) <= target_max_bytes:
            return png_quant, "image/png"

        # Slightly narrower crisp quantized PNG before falling back to JPEG
        if img.width > 480:
            small_h = max(1, round(img.height * (480 / img.width)))
            small_img = img.resize((480, small_h), lanczos)
            png_small = _encode_png(small_img, quantize_colors=128)
            if len(png_small) <= target_max_bytes:
                return png_small, "image/png"
            img = small_img

        # Final high-contrast white-backed JPEG fallback so thumbnails are never dropped
        rgb = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode in {"RGBA", "LA"}:
            rgb.paste(img, mask=img.split()[-1])
        else:
            rgb.paste(img.convert("RGB"))
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=82, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except ImportError:
        pass
    except Exception:
        pass

    # macOS `sips` fallback when Pillow is not available
    if shutil.which("sips"):
        fd, tmp_out = tempfile.mkstemp(prefix="phys-thumb-", suffix=".png")
        os.close(fd)
        try:
            proc = subprocess.run(
                ["sips", "-Z", str(max_width), "-s", "format", "png", str(src), "--out", tmp_out],
                capture_output=True,
                timeout=15,
                check=False,
            )
            out_path = Path(tmp_out)
            if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
                return out_path.read_bytes(), "image/png"
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            with contextlib.suppress(OSError):
                os.unlink(tmp_out)

    # Last-resort raw read if image is modest rather than silently dropping it
    try:
        raw = src.read_bytes()
        mime, _ = mimetypes.guess_type(str(src))
        return raw, mime or "image/png"
    except OSError:
        return None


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
        f"{resolved}|{st.st_mtime_ns}|{st.st_size}|{max_width}".encode()
    ).hexdigest()[:32]

    if cache_dir is not None:
        for cand_ext, cand_mime in ((".png", "image/png"), (".jpg", "image/jpeg")):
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


def _first_sentences(text: str, *, max_chars: int = 180) -> str:
    """Extract a clean 1–2 sentence physics takeaway without splitting LaTeX `$...$`/`$$...$$`."""
    cleaned = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^[#>*\-\s]+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    return truncate_word_boundary(cleaned, max_chars=max_chars)


_PROPOSAL_FIELD_LABELS: dict[str, str] = {
    "status": "Status",
    "priority": "Priority",
    "priority_rationale": "Priority rationale",
    "spine_order": "Spine order",
    "title": "Title",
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
_DIFF_FILE_RE = re.compile(r"^(?:---|\+\+\+)\s+[ab]/(?:knowledge/claims/)?(.+?)(?:\.md)?\s*$")
_YAML_KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.\-]*)\s*:\s*(.*)$")


def _humanize_proposal_field(raw_field: str, conv_labels: dict[str, str] | None = None) -> str:
    cleaned = raw_field.strip()
    if not cleaned:
        return "Detail"
    low = cleaned.lower()
    if low in _PROPOSAL_FIELD_LABELS:
        return _PROPOSAL_FIELD_LABELS[low]
    if "_" in cleaned:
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
    if text.lower() in {"verified", "stale", "proposed", "refuted", "superseded", "quarantined"}:
        return text.capitalize()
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

        # 3. Project `lemmata.yaml` configured Slurm hosts (non-placeholder)
        harness_path = workspace / "lemmata.yaml"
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


class WorkbenchService:
    """Single canonical physics workbench service for Acpira runtime, MCP, VS Code, and `lemmata view`."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.expanduser().resolve()

    # --- Helpers ---

    @property
    def _study_state_path(self) -> Path:
        return self.workspace / ".research" / "study_state.json"

    @property
    def _thumbs_dir(self) -> Path:
        return self.workspace / ".research" / "thumbs"

    def _load_study_state(self) -> dict[str, Any]:
        raw = _read_json_safe(self._study_state_path, {})
        return raw if isinstance(raw, dict) else {}

    def _save_study_state(self, data: dict[str, Any]) -> None:
        _write_json_safe(self._study_state_path, data)

    def _load_convention_labels(self) -> dict[str, str]:
        conv_path = self.workspace / "conventions.yaml"
        if not conv_path.is_file():
            return {}
        try:
            conv = load_conventions(conv_path)
            return dict(conv.labels)
        except Exception:
            return {}

    def _normalize_rel_path(self, rel_or_abs: str | Path) -> str | None:
        """Return a clean POSIX workspace-relative path (never leaking host `/Users/...` prefixes)."""
        try:
            p = Path(rel_or_abs)
            full = p.expanduser().resolve() if p.is_absolute() else (self.workspace / p).resolve()
            if not full.is_relative_to(self.workspace):
                return None
            return full.relative_to(self.workspace).as_posix()
        except OSError:
            return None

    @staticmethod
    def _api_file_url(rel_path: str) -> str:
        return f"/api/file?path={urllib.parse.quote(rel_path, safe='/')}"

    def _cached_thumbnail_data_uri(
        self, rel_or_abs: str | Path, *, max_width: int = THUMBNAIL_MAX_WIDTH
    ) -> str | None:
        """Return a cached downscaled thumbnail data URI (never silently dropping >180 KiB PNGs)."""
        p = Path(rel_or_abs)
        abs_p = p if p.is_absolute() else (self.workspace / p)
        return encode_image_data_uri(
            abs_p,
            workspace=self.workspace,
            max_width=max_width,
            cache_dir=self._thumbs_dir,
        )

    def _load_run_cards(self) -> list[RunCard]:
        """Read RunCards safely without failing on read-only or uninitialized workspaces."""
        sqlite_path = self.workspace / ".research" / "runs.sqlite"
        jsonl_path = self.workspace / "runs" / "runs.jsonl"
        if sqlite_path.is_file():
            try:
                store = LemmataRunStore(self.workspace)
                cards = list(store.list_runs(limit=2500))
                if cards or not jsonl_path.is_file():
                    return cards
            except Exception:
                pass
        if jsonl_path.is_file():
            cards_by_id: dict[str, RunCard] = {}
            for line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    card = RunCard.model_validate_json(line)
                    cards_by_id[card.run_id] = card
                except Exception:
                    continue
            return list(cards_by_id.values())
        return []

    # -----------------------------------------------------------------------
    # 1. Studies & Sweep Explorer (3-zoom aggregation scaling to 200-2000 runs)
    # -----------------------------------------------------------------------

    @staticmethod
    def _study_key_for_run(run: RunCard) -> tuple[str, str]:
        """Determine stable `(study_id, default_title)` grouping related sweep runs."""
        for tag in run.tags:
            if tag.startswith("study:"):
                label = tag.split(":", 1)[1].strip()
                if label:
                    sid = f"study-{hashlib.sha256(label.encode()).hexdigest()[:10]}"
                    return sid, truncate_word_boundary(label, max_chars=72)
        if run.logic_hash:
            sid = f"study-{run.logic_hash[:10]}"
            base_title = run.scientific_intent.strip() or re.sub(
                r"[_-]?(?:pt|point|run|step|idx|sweep)?[_-]?\d+$", "", run.name
            ).replace("_", " ").replace("-", " ").strip()
            return sid, truncate_word_boundary(base_title or run.name.replace("_", " "), max_chars=72)
        # Fallback: strip trailing point/index suffix
        stem = re.sub(r"[_-]?(?:pt|point|run|step|idx|n)?[_-]?\d+$", "", run.name).strip("_- ")
        label = (stem or run.name).replace("_", " ")
        sid = f"study-{hashlib.sha256(label.lower().encode()).hexdigest()[:10]}"
        return sid, truncate_word_boundary(label, max_chars=72)

    def _build_study_record(
        self,
        study_id: str,
        default_title: str,
        runs: list[RunCard],
        state_entry: dict[str, Any],
        *,
        include_runs: bool = False,
        include_thumbnails: bool = True,
    ) -> dict[str, Any]:
        runs_sorted = sorted(runs, key=lambda r: (r.started_at or "", r.run_id))
        run_count = len(runs_sorted)
        converged = sum(
            1
            for r in runs_sorted
            if r.status == RunStatus.SUCCESS and r.overall_health in {HealthStatus.PASS, HealthStatus.UNVERIFIED}
        )
        failed = sum(
            1
            for r in runs_sorted
            if r.status in {RunStatus.FAILED, RunStatus.CRASHED} or r.overall_health == HealthStatus.FAIL
        )
        warned = sum(1 for r in runs_sorted if r.overall_health == HealthStatus.WARN)

        if failed > 0:
            health = HealthStatus.FAIL if failed == run_count else HealthStatus.WARN
        elif warned > 0:
            health = HealthStatus.WARN
        elif any(r.overall_health == HealthStatus.PASS for r in runs_sorted):
            health = HealthStatus.PASS
        else:
            health = HealthStatus.UNVERIFIED

        # Partition physical + numerical params into constant vs varying & merge explicit display metadata
        all_phys: dict[str, list[Any]] = defaultdict(list)
        all_num: dict[str, list[Any]] = defaultdict(list)
        all_obs: dict[str, list[Any]] = defaultdict(list)
        explicit_obs_labels: dict[str, str] = {}
        explicit_param_labels: dict[str, str] = {}
        primary_obs: str | None = None
        source_files: list[str] = []

        for r in runs_sorted:
            for k, v in r.parameters.physical.items():
                all_phys[k].append(v)
            for k, v in r.parameters.numerical.items():
                all_num[k].append(v)
            for k, v in r.observables.items():
                all_obs[k].append(v)
            for k, lbl in r.observable_labels.items():
                if lbl and lbl.strip():
                    explicit_obs_labels[k] = lbl.strip()
            for k, lbl in r.parameter_labels.items():
                if lbl and lbl.strip():
                    explicit_param_labels[k] = lbl.strip()
            if r.primary_observable and r.primary_observable.strip():
                primary_obs = r.primary_observable.strip()
            for sf in r.source_files:
                norm_sf = self._normalize_rel_path(sf) or sf
                if norm_sf and norm_sf not in source_files:
                    source_files.append(norm_sf)

        conv_labels = self._load_convention_labels()

        constant_params: dict[str, Any] = {}
        varying_params: dict[str, list[Any]] = {}

        def _partition(bucket: dict[str, list[Any]], prefix: str = "") -> None:
            for key, vals in sorted(bucket.items()):
                uniq: list[Any] = []
                for v in vals:
                    if v not in uniq:
                        uniq.append(v)
                full_key = f"{prefix}{key}"
                if len(uniq) == 1 and len(vals) == run_count:
                    constant_params[full_key] = uniq[0]
                elif len(uniq) > 1:
                    if all(_is_numeric(x) for x in uniq):
                        uniq = sorted(uniq, key=lambda x: float(x))
                    varying_params[full_key] = uniq

        _partition(all_phys)
        _partition(all_num, prefix="num.")

        # Humanized labels for every observable & parameter (never expose raw snake_case!)
        observable_labels: dict[str, str] = {
            k: format_physics_key(k, explicit_obs_labels, conv_labels)
            for k in sorted(all_obs)
        }
        parameter_labels: dict[str, str] = {}
        for full_k in sorted(set(constant_params) | set(varying_params)):
            lbl = format_physics_key(full_k, explicit_param_labels, conv_labels)
            parameter_labels[full_k] = lbl
            if full_k.startswith("num."):
                parameter_labels.setdefault(full_k[4:], lbl)

        # Headline observable selected by physics priority (primary_observable > f01/gap > chi > T1 > ... > abs_n)
        headline_obs: str | None = None
        headline_obs_label: str | None = None
        headline_range: str | None = None
        ranked_obs = sorted(all_obs.items(), key=lambda kv: rank_observable_key(kv[0], primary_obs))
        for obs_key, vals in ranked_obs:
            nums = [float(v) for v in vals if _is_numeric(v)]
            if nums:
                headline_obs = obs_key
                headline_obs_label = observable_labels[obs_key]
                headline_range = _format_headline_range(headline_obs_label, nums)
                break

        # Collect figures, datasets, claim links
        figures: list[str] = []
        figure_run_counts: dict[str, int] = defaultdict(int)
        hdf5_datasets: list[str] = []
        claim_ids: list[str] = []
        for r in runs_sorted:
            for fig in r.figures:
                rel_fig = self._normalize_rel_path(fig) or fig
                figure_run_counts[rel_fig] += 1
                if rel_fig not in figures:
                    figures.append(rel_fig)
            for ds in r.hdf5_datasets:
                if ds not in hdf5_datasets:
                    hdf5_datasets.append(ds)
            for cid in r.claim_ids:
                if cid not in claim_ids:
                    claim_ids.append(cid)

        # Cached downscaled thumbnails + full-DPI `/api/file` URLs (never drop >180 KiB PNGs!)
        figure_items: list[dict[str, Any]] = []
        for idx, fig in enumerate(figures[:24]):
            rel_fig = self._normalize_rel_path(fig) or fig
            need_thumb = include_thumbnails and (include_runs or idx == 0)
            data_uri = self._cached_thumbnail_data_uri(fig) if need_thumb else None
            figure_items.append(
                {
                    "path": rel_fig,
                    "name": Path(rel_fig).name,
                    "run_count": figure_run_counts[fig],
                    "data_uri": data_uri,
                    "full_url": self._api_file_url(rel_fig),
                    "vscode_uri": _vscode_file_uri(self.workspace, rel_fig),
                }
            )

        rep_fig = figures[0] if figures else None
        thumb_uri = figure_items[0]["data_uri"] if figure_items else None

        # Deduplicated per-file HDF5 entries (strictly 1 H5Web entry per unique `.h5` file)
        h5_by_file: dict[str, list[str]] = {}
        for ds in hdf5_datasets:
            file_part, _, dset_part = ds.partition("#")
            file_part = file_part.strip()
            if not file_part:
                continue
            norm_file = self._normalize_rel_path(file_part) or file_part
            bucket = h5_by_file.setdefault(norm_file, [])
            dset_clean = dset_part.strip() or "/"
            if dset_clean not in bucket:
                bucket.append(dset_clean)

        hdf5_files: list[dict[str, Any]] = [
            {
                "path": fpath,
                "name": Path(fpath).name,
                "datasets": dsets,
                "vscode_uri": _vscode_file_uri(self.workspace, fpath),
            }
            for fpath, dsets in h5_by_file.items()
        ]

        logic_hashes = sorted({r.logic_hash for r in runs_sorted if r.logic_hash})
        intents = [r.scientific_intent.strip() for r in runs_sorted if r.scientific_intent.strip()]
        intent = intents[0] if intents else ""
        updated_at = max((r.started_at or "" for r in runs_sorted), default="") or None

        pinned = bool(state_entry.get("pinned", any(r.pinned for r in runs_sorted)))
        archived = bool(state_entry.get("archived", False))
        title = truncate_word_boundary(str(state_entry.get("title") or default_title), max_chars=72)

        group = StudyGroup(
            study_id=study_id,
            title=title,
            logic_hash=logic_hashes[0] if logic_hashes else None,
            scientific_intent=intent,
            run_ids=[r.run_id for r in runs_sorted],
            run_count=run_count,
            converged_count=converged,
            failed_count=failed,
            overall_health=health,
            pinned=pinned,
            archived=archived,
            constant_params=constant_params,
            varying_params=varying_params,
            headline_observable=headline_obs,
            headline_observable_label=headline_obs_label,
            headline_range=headline_range,
            observable_labels=observable_labels,
            parameter_labels=parameter_labels,
            source_files=source_files,
            representative_figure=rep_fig,
            figures=figures,
            hdf5_datasets=hdf5_datasets,
            claim_ids=claim_ids,
            updated_at=updated_at,
        )

        record: dict[str, Any] = dict(group.model_dump(mode="json"))
        record["coverage_pct"] = round(100.0 * converged / run_count, 1) if run_count else 0.0
        record["thumbnail_data_uri"] = thumb_uri
        record["figure_items"] = figure_items
        record["hdf5_files"] = hdf5_files
        record["varying_summary"] = [
            f"{parameter_labels.get(k, k)} ({len(vals)} pts: {_format_number(vals[0])}–{_format_number(vals[-1])})"
            if len(vals) > 1 and _is_numeric(vals[0]) and _is_numeric(vals[-1])
            else f"{parameter_labels.get(k, k)} ({_pluralize(len(vals), 'val')})"
            for k, vals in list(varying_params.items())[:3]
        ]

        if include_runs:
            # Changed-only columns
            varying_phys_keys = [k for k in varying_params if not k.startswith("num.")]
            varying_num_keys = [k[4:] for k in varying_params if k.startswith("num.")]
            varying_obs_keys = [
                k
                for k, vals in ranked_obs
                if len({str(v) for v in vals}) > 0
            ]

            table_rows: list[dict[str, Any]] = []
            for r in runs_sorted:
                row: dict[str, Any] = {
                    "run_id": r.run_id,
                    "name": r.name,
                    "status": r.status.value,
                    "health": r.overall_health.value,
                    "pinned": r.pinned,
                    "figures": r.figures,
                    "hdf5_datasets": r.hdf5_datasets,
                    "params": {k: r.parameters.physical.get(k) for k in varying_phys_keys},
                    "numerical": {k: r.parameters.numerical.get(k) for k in varying_num_keys},
                    "observables": {k: r.observables.get(k) for k in varying_obs_keys},
                }
                table_rows.append(row)

            # 2D regime heatmaps (pair top 2 numeric varying physical params, or 1 phys + 1 num)
            numeric_axes: list[tuple[str, str, str, list[float]]] = []
            for k, vals in varying_params.items():
                if len(vals) >= 2 and all(_is_numeric(v) for v in vals):
                    source = "numerical" if k.startswith("num.") else "params"
                    clean_k = k[4:] if k.startswith("num.") else k
                    axis_lbl = parameter_labels.get(k) or format_physics_key(k, explicit_param_labels, conv_labels)
                    numeric_axes.append((clean_k, source, axis_lbl, [float(v) for v in vals]))

            heatmaps: list[dict[str, Any]] = []
            if len(numeric_axes) >= 2:
                (x_name, x_src, x_disp, x_vals), (y_name, y_src, y_disp, y_vals) = (
                    numeric_axes[0],
                    numeric_axes[1],
                )
                for obs_key in varying_obs_keys:
                    grid: list[list[float | None]] = [
                        [None for _ in x_vals] for _ in y_vals
                    ]
                    health_grid: list[list[str | None]] = [
                        [None for _ in x_vals] for _ in y_vals
                    ]
                    valid_vals: list[float] = []
                    for r in runs_sorted:
                        xv = (r.parameters.numerical if x_src == "numerical" else r.parameters.physical).get(x_name)
                        yv = (r.parameters.numerical if y_src == "numerical" else r.parameters.physical).get(y_name)
                        zv = r.observables.get(obs_key)
                        if _is_numeric(xv) and _is_numeric(yv) and _is_numeric(zv):
                            assert xv is not None and yv is not None and zv is not None
                            xi = x_vals.index(float(xv))
                            yi = y_vals.index(float(yv))
                            z_float = float(zv)
                            grid[yi][xi] = z_float
                            r_health = r.overall_health.value
                            prev_h = health_grid[yi][xi]
                            if prev_h is None or _HEALTH_SEVERITY.get(r_health, 0) > _HEALTH_SEVERITY.get(prev_h, 0):
                                health_grid[yi][xi] = r_health
                            valid_vals.append(z_float)
                    if valid_vals:
                        heatmaps.append(
                            {
                                "metric": obs_key,
                                "metric_label": observable_labels.get(obs_key, obs_key),
                                "x_label": x_name,
                                "x_display_label": x_disp,
                                "y_label": y_name,
                                "y_display_label": y_disp,
                                "x_values": x_vals,
                                "y_values": y_vals,
                                "grid": grid,
                                "health_grid": health_grid,
                                "z_min": min(valid_vals),
                                "z_max": max(valid_vals),
                            }
                        )

            # 1D stepper axes (for parameter stepping)
            stepper_axes: list[dict[str, Any]] = []
            for axis_name, axis_src, axis_disp, axis_vals in numeric_axes:
                steps: list[dict[str, Any]] = []
                for v in axis_vals:
                    matching: list[RunCard] = []
                    for m in runs_sorted:
                        raw_v = (
                            m.parameters.numerical if axis_src == "numerical" else m.parameters.physical
                        ).get(axis_name)
                        if _is_numeric(raw_v) and raw_v is not None and float(raw_v) == v:
                            matching.append(m)
                    first_fig = next((f for m in matching for f in m.figures), None)
                    rel_first = self._normalize_rel_path(first_fig) if first_fig else None
                    fig_uri = self._cached_thumbnail_data_uri(first_fig) if first_fig else None
                    obs_summary = {}
                    for ok in varying_obs_keys[:4]:
                        nums = [float(m.observables[ok]) for m in matching if _is_numeric(m.observables.get(ok))]
                        if nums:
                            obs_summary[ok] = round(sum(nums) / len(nums), 6)
                    steps.append(
                        {
                            "value": v,
                            "label": _format_number(v),
                            "run_count": len(matching),
                            "run_ids": [m.run_id for m in matching],
                            "figure": rel_first or first_fig,
                            "figure_data_uri": fig_uri,
                            "figure_full_url": self._api_file_url(rel_first) if rel_first else None,
                            "observables": obs_summary,
                        }
                    )
                stepper_axes.append({"axis": axis_name, "axis_label": axis_disp, "steps": steps})

            # Deduplicated HDF5 targets for 1-click VS Code `vscode-h5web` jump (1 per unique `.h5` file)
            h5_targets: list[dict[str, Any]] = [
                {
                    "spec": f"{entry['path']}#{entry['datasets'][0]}" if entry["datasets"] else entry["path"],
                    "file": entry["path"],
                    "path": entry["path"],
                    "dataset": entry["datasets"][0] if entry["datasets"] else "/",
                    "datasets": entry["datasets"],
                    "name": entry["name"],
                    "vscode_uri": entry["vscode_uri"],
                }
                for entry in hdf5_files
            ]

            record["changed_columns"] = {
                "physical": varying_phys_keys,
                "numerical": varying_num_keys,
                "observables": varying_obs_keys,
            }
            record["runs"] = table_rows
            record["heatmaps"] = heatmaps
            record["stepper_axes"] = stepper_axes
            record["gallery"] = figure_items
            record["h5web_targets"] = h5_targets

        return record

    def list_studies(self, *, filter_mode: str = "active") -> dict[str, Any]:
        """Group all runs into scalable Study cards filtered by `active | pinned | archived | all`."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()

        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        for r in runs:
            sid, default_title = self._study_key_for_run(r)
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)

        studies: list[dict[str, Any]] = []
        for sid, (title, group_runs) in grouped.items():
            rec = self._build_study_record(
                sid, title, group_runs, study_state.get(sid, {}), include_runs=False
            )
            studies.append(rec)

        studies.sort(key=lambda s: (not s["pinned"], s["archived"], -(s["run_count"]), s["title"].lower()))

        counts = {
            "active": sum(1 for s in studies if not s["archived"]),
            "pinned": sum(1 for s in studies if s["pinned"] and not s["archived"]),
            "archived": sum(1 for s in studies if s["archived"]),
            "all": len(studies),
            "total_runs": len(runs),
        }

        mode = filter_mode.lower()
        if mode == "pinned":
            filtered = [s for s in studies if s["pinned"] and not s["archived"]]
        elif mode == "archived":
            filtered = [s for s in studies if s["archived"]]
        elif mode == "all":
            filtered = studies
        else:
            filtered = [s for s in studies if not s["archived"]]

        return {
            "studies": filtered,
            "counts": counts,
            "filter": mode,
        }

    def get_study_detail(self, study_id: str) -> dict[str, Any] | None:
        """Return full Study detail (heatmaps, changed-only diff table, gallery, stepper, H5Web links)."""
        runs = self._load_run_cards()
        study_state = self._load_study_state()
        grouped: dict[str, tuple[str, list[RunCard]]] = {}
        for r in runs:
            sid, default_title = self._study_key_for_run(r)
            if sid not in grouped:
                grouped[sid] = (default_title, [])
            grouped[sid][1].append(r)
        if study_id not in grouped:
            return None
        title, group_runs = grouped[study_id]
        return self._build_study_record(
            study_id, title, group_runs, study_state.get(study_id, {}), include_runs=True
        )

    def toggle_study_pin(self, study_id: str) -> dict[str, Any]:
        if not study_id or not study_id.strip():
            raise ValueError("Missing study_id")
        state = self._load_study_state()
        entry = dict(state.get(study_id, {}))
        if "pinned" in entry:
            current_pinned = bool(entry["pinned"])
        else:
            current_pinned = any(
                r.pinned
                for r in self._load_run_cards()
                if self._study_key_for_run(r)[0] == study_id
            )
        entry["pinned"] = not current_pinned
        state[study_id] = entry
        self._save_study_state(state)
        return {"study_id": study_id, "pinned": entry["pinned"]}

    def toggle_study_archive(self, study_id: str) -> dict[str, Any]:
        if not study_id or not study_id.strip():
            raise ValueError("Missing study_id")
        state = self._load_study_state()
        entry = dict(state.get(study_id, {}))
        entry["archived"] = not bool(entry.get("archived", False))
        state[study_id] = entry
        self._save_study_state(state)
        return {"study_id": study_id, "archived": entry["archived"]}

    # -----------------------------------------------------------------------
    # 2. Living Knowledge Graph (Real PyYAML MarkdownClaimStore + DAG Layout)
    # -----------------------------------------------------------------------

    def _load_kg_nodes_and_edges(self) -> tuple[list[ClaimNode], list[KnowledgeEdge]]:
        nodes, edges, _ = self._load_kg_with_errors()
        return nodes, edges

    def _load_kg_with_errors(
        self,
    ) -> tuple[list[ClaimNode], list[KnowledgeEdge], list[dict[str, str]]]:
        claims_dir = self.workspace / "knowledge" / "claims"
        if not claims_dir.is_dir():
            return [], [], []
        nodes: list[ClaimNode] = []
        edges: list[KnowledgeEdge] = []
        parse_errors: list[dict[str, str]] = []
        for md_path in sorted(claims_dir.glob("*.md")):
            try:
                text = md_path.read_text(encoding="utf-8")
                node, node_edges = parse_claim_markdown(text, default_id=md_path.stem)
                nodes.append(node)
                edges.extend(node_edges)
            except (ValueError, yaml.YAMLError, OSError) as exc:
                parse_errors.append({"file": md_path.name, "error": str(exc)})
        return nodes, edges, parse_errors

    def _format_artifact_chip(self, art: ArtifactRef) -> dict[str, Any]:
        if art.file:
            rel_path = self._normalize_rel_path(art.file) or art.file
            p = Path(rel_path)
            is_img = p.suffix.lower() in IMAGE_EXTENSIONS
            label = p.name + (f":{art.line_start}" if art.line_start else "")
            return {
                "kind": "plot" if is_img else "file",
                "label": label,
                "path": rel_path,
                "target": rel_path,
                "line_start": art.line_start,
                "full_url": self._api_file_url(rel_path),
                "vscode_uri": _vscode_file_uri(self.workspace, rel_path, art.line_start),
                "thumbnail_data_uri": (
                    self._cached_thumbnail_data_uri(art.file) if is_img else None
                ),
            }
        if art.hdf5_path:
            file_part, _, dset = art.hdf5_path.partition("#")
            rel_file = self._normalize_rel_path(file_part) or file_part
            return {
                "kind": "hdf5",
                "label": f"{Path(rel_file).name}#{dset}" if dset else Path(rel_file).name,
                "path": rel_file,
                "target": f"{rel_file}#{dset}" if dset else rel_file,
                "full_url": self._api_file_url(rel_file),
                "vscode_uri": _vscode_file_uri(self.workspace, rel_file),
                "thumbnail_data_uri": None,
            }
        if art.arxiv_id:
            return {
                "kind": "paper",
                "label": f"arXiv:{art.arxiv_id}",
                "path": None,
                "target": f"https://arxiv.org/abs/{art.arxiv_id}",
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
            }
        if art.zotero_key:
            return {
                "kind": "paper",
                "label": f"Zotero:{art.zotero_key}",
                "path": None,
                "target": art.zotero_key,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
            }
        if art.run_id:
            run_label = "Linked run" if _UUID_RE.match(art.run_id) else art.run_id
            return {
                "kind": "run",
                "label": run_label,
                "path": None,
                "target": art.run_id,
                "full_url": None,
                "vscode_uri": None,
                "thumbnail_data_uri": None,
            }
        return {
            "kind": "ref",
            "label": "artifact",
            "path": None,
            "target": "",
            "full_url": None,
            "vscode_uri": None,
            "thumbnail_data_uri": None,
        }

    def _build_figure_previews(self, artifacts: list[ArtifactRef]) -> list[dict[str, Any]]:
        """Extract deduplicated plot previews (`path`, `data_uri`, `full_url`) from claim artifacts."""
        previews: list[dict[str, Any]] = []
        seen: set[str] = set()
        for art in artifacts:
            if not art.file:
                continue
            rel_path = self._normalize_rel_path(art.file)
            if not rel_path or rel_path in seen:
                continue
            if Path(rel_path).suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            seen.add(rel_path)
            previews.append(
                {
                    "path": rel_path,
                    "name": Path(rel_path).name,
                    "data_uri": self._cached_thumbnail_data_uri(rel_path),
                    "full_url": self._api_file_url(rel_path),
                }
            )
        return previews

    @staticmethod
    def _format_regime_chips(
        regime: dict[str, Any], *, convention_labels: dict[str, str] | None = None
    ) -> list[str]:
        chips: list[str] = []
        for k, v in regime.items():
            label = format_physics_key(k, convention_labels=convention_labels)
            if isinstance(v, list) and len(v) == 2:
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
                chips.append(f"{label} = {format_regime_value(v)}")
        return chips

    def _compute_dag_positions(
        self, nodes: list[ClaimNode], edges: list[KnowledgeEdge]
    ) -> dict[str, tuple[float, float]]:
        """Compute clean left-to-right topological DAG coordinates preserving user-pinned positions."""
        node_ids = [n.id for n in nodes]
        id_set = set(node_ids)
        indeg: dict[str, int] = {nid: 0 for nid in node_ids}
        adj: dict[str, list[str]] = {nid: [] for nid in node_ids}

        backward_dep_kinds = {
            EdgeKind.DEPENDS_ON,
            EdgeKind.ASSUMES,
            EdgeKind.DERIVED_FROM,
            EdgeKind.VALID_IN,
            EdgeKind.CITES,
            EdgeKind.SUPERSEDES,
        }
        for e in edges:
            if e.source in id_set and e.target in id_set and e.source != e.target:
                flow_src, flow_tgt = (e.target, e.source) if e.kind in backward_dep_kinds else (e.source, e.target)
                adj[flow_src].append(flow_tgt)
                indeg[flow_tgt] += 1

        # Longest-path layering (cycle-safe)
        layer: dict[str, int] = {nid: 0 for nid in node_ids}
        q = deque(sorted(nid for nid, deg in indeg.items() if deg == 0))
        visited: set[str] = set()
        while q:
            u = q.popleft()
            visited.add(u)
            for v in adj[u]:
                layer[v] = max(layer[v], layer[u] + 1)
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

        max_layer = max(layer.values(), default=0)
        for nid in node_ids:
            if nid not in visited:
                layer[nid] = max_layer + 1

        columns: dict[int, list[ClaimNode]] = defaultdict(list)
        for n in nodes:
            columns[layer[n.id]].append(n)

        positions: dict[str, tuple[float, float]] = {}
        col_gap = 290.0
        row_gap = 128.0
        for col_idx in sorted(columns):
            col_nodes = sorted(
                columns[col_idx],
                key=lambda n: (
                    n.cluster or "",
                    _PRIORITY_SORT_ORDER.get(n.priority.value, 1),
                    n.spine_order if n.spine_order is not None else 10**9,
                    n.kind.value,
                    n.title.lower(),
                ),
            )
            for row_idx, n in enumerate(col_nodes):
                if n.pinned_layout and n.layout_x is not None and n.layout_y is not None:
                    positions[n.id] = (float(n.layout_x), float(n.layout_y))
                else:
                    positions[n.id] = (60.0 + col_idx * col_gap, 56.0 + row_idx * row_gap)
        return positions

    @staticmethod
    def _claim_sort_key(node: ClaimNode) -> tuple[int, int, int, str, str]:
        return (
            _PRIORITY_SORT_ORDER.get(node.priority.value, 1),
            node.spine_order if node.spine_order is not None else 10**9,
            _STATUS_SORT_ORDER.get(node.status.value, 9),
            node.title.lower(),
            node.id,
        )

    @staticmethod
    def _knowledge_counts(
        nodes: list[ClaimNode], edges: list[KnowledgeEdge], pending_proposals: int
    ) -> dict[str, Any]:
        return {
            "total": len(nodes),
            "verified": sum(1 for n in nodes if n.status == EpistemicStatus.VERIFIED),
            "stale": sum(1 for n in nodes if n.status == EpistemicStatus.STALE),
            "proposed": sum(1 for n in nodes if n.status == EpistemicStatus.PROPOSED),
            "refuted": sum(1 for n in nodes if n.status == EpistemicStatus.REFUTED),
            "superseded": sum(1 for n in nodes if n.status == EpistemicStatus.SUPERSEDED),
            "quarantined": sum(1 for n in nodes if n.status == EpistemicStatus.QUARANTINED),
            "priority_counts": {
                "core": sum(1 for n in nodes if n.priority == ClaimPriority.CORE),
                "supporting": sum(1 for n in nodes if n.priority == ClaimPriority.SUPPORTING),
                "exploratory": sum(1 for n in nodes if n.priority == ClaimPriority.EXPLORATORY),
                "archived": sum(1 for n in nodes if n.priority == ClaimPriority.ARCHIVED),
            },
            "edges": len(edges),
            "pending_proposals": pending_proposals,
        }

    def get_knowledge_feed(
        self,
        *,
        status_filter: str | None = None,
        priority_filter: str | None = None,
        group_by: str = "topic",
        query: str | None = None,
    ) -> dict[str, Any]:
        """Return scannable physics-first Knowledge Feed for the slim 320 px Acpira Knowledge tab."""
        nodes, edges = self._load_kg_nodes_and_edges()
        conv_labels = self._load_convention_labels()
        outgoing_map: dict[str, list[KnowledgeEdge]] = defaultdict(list)
        incoming_map: dict[str, list[KnowledgeEdge]] = defaultdict(list)
        for e in edges:
            outgoing_map[e.source].append(e)
            incoming_map[e.target].append(e)

        q_lower = (query or "").strip().lower()
        p_filter = (priority_filter or "").strip().lower()
        items: list[dict[str, Any]] = []
        for n in sorted(nodes, key=self._claim_sort_key):
            if status_filter and status_filter != "all" and n.status.value != status_filter:
                continue
            if p_filter and p_filter != "all":
                if p_filter == "main":
                    if n.priority not in {ClaimPriority.CORE, ClaimPriority.SUPPORTING}:
                        continue
                elif n.priority.value != p_filter:
                    continue
            if q_lower:
                hay = f"{n.title} {n.statement} {' '.join(n.tags)} {n.cluster or ''} {n.priority_rationale}".lower()
                if q_lower not in hay:
                    continue
            chips = [self._format_artifact_chip(a) for a in n.artifacts]
            figure_previews = self._build_figure_previews(n.artifacts)
            plot_thumb = (
                figure_previews[0]["data_uri"]
                if figure_previews
                else next((c["thumbnail_data_uri"] for c in chips if c.get("thumbnail_data_uri")), None)
            )
            items.append(
                {
                    "id": n.id,
                    "title": n.title,
                    "kind": n.kind.value,
                    "status": n.status.value,
                    "priority": n.priority.value,
                    "priority_rationale": n.priority_rationale,
                    "spine_order": n.spine_order,
                    "is_stale": n.status == EpistemicStatus.STALE,
                    "is_refuted": n.status == EpistemicStatus.REFUTED,
                    "cluster": n.cluster,
                    "topic": n.cluster or (n.tags[0] if n.tags else "General"),
                    "curated_by": n.curated_by,
                    "user_locked": n.user_locked,
                    "file": f"knowledge/claims/{n.id}.md",
                    "takeaway": _first_sentences(n.statement, max_chars=180),
                    "statement": n.statement,
                    "regime_chips": self._format_regime_chips(n.regime, convention_labels=conv_labels),
                    "artifacts": chips,
                    "figure_previews": figure_previews,
                    "plot_thumbnail": plot_thumb,
                    "tags": n.tags,
                    "incoming_count": len(incoming_map[n.id]),
                    "outgoing_count": len(outgoing_map[n.id]),
                    "updated_at": n.updated_at,
                }
            )

        def _item_sort_key(item: dict[str, Any]) -> tuple[int, int, int, str, str]:
            spine = item.get("spine_order")
            return (
                _PRIORITY_SORT_ORDER.get(str(item.get("priority") or "supporting"), 1),
                int(spine) if isinstance(spine, int) else 10**9,
                _STATUS_SORT_ORDER.get(str(item.get("status") or "proposed"), 9),
                str(item.get("title") or "").lower(),
                str(item.get("id") or ""),
            )

        items.sort(key=_item_sort_key)
        groups_dict: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            gkey = item["status"].capitalize() if group_by == "status" else str(item["topic"])
            groups_dict[gkey].append(item)

        def _group_sort_key(kv: tuple[str, list[dict[str, Any]]]) -> tuple[int, int, int, int, str]:
            gname, gitems = kv
            if group_by == "status":
                return (0, 0, 0, _STATUS_SORT_ORDER.get(gname.lower(), 10), gname.lower())
            core_spines = [
                int(x["spine_order"])
                for x in gitems
                if x.get("priority") == "core" and isinstance(x.get("spine_order"), int)
            ]
            has_core = any(x.get("priority") == "core" for x in gitems)
            min_spine = min(core_spines) if core_spines else 10**9
            spine_tier = 0 if core_spines else (1 if has_core else 2)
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

        counts = self._knowledge_counts(nodes, edges, len(self.list_knowledge_proposals()))
        return {
            "groups": groups,
            "items": items,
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
        conv_labels = self._load_convention_labels()
        positions = self._compute_dag_positions(nodes, edges)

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
            key=self._claim_sort_key,
        )
        filtered_id_set = {n.id for n in filtered_nodes}
        filtered_edges = [e for e in edges if e.source in filtered_id_set and e.target in filtered_id_set]

        graph_nodes: list[dict[str, Any]] = []
        for n in filtered_nodes:
            x, y = positions.get(n.id, (60.0, 60.0))
            chips = [self._format_artifact_chip(a) for a in n.artifacts]
            figure_previews = self._build_figure_previews(n.artifacts)
            plot_thumb = (
                figure_previews[0]["data_uri"]
                if figure_previews
                else next((c["thumbnail_data_uri"] for c in chips if c.get("thumbnail_data_uri")), None)
            )
            graph_nodes.append(
                {
                    "id": n.id,
                    "title": n.title,
                    "kind": n.kind.value,
                    "status": n.status.value,
                    "priority": n.priority.value,
                    "priority_rationale": n.priority_rationale,
                    "spine_order": n.spine_order,
                    "cluster": n.cluster,
                    "topic": n.cluster or (n.tags[0] if n.tags else "General"),
                    "curated_by": n.curated_by,
                    "user_locked": n.user_locked,
                    "pinned_layout": n.pinned_layout,
                    "file": f"knowledge/claims/{n.id}.md",
                    "takeaway": _first_sentences(n.statement, max_chars=180),
                    "statement": n.statement,
                    "regime": n.regime,
                    "regime_labels": {
                        k: format_physics_key(k, convention_labels=conv_labels)
                        for k in n.regime
                    },
                    "regime_chips": self._format_regime_chips(n.regime, convention_labels=conv_labels),
                    "artifacts": chips,
                    "figure_previews": figure_previews,
                    "plot_thumbnail": plot_thumb,
                    "tags": n.tags,
                    "x": round(x, 1),
                    "y": round(y, 1),
                    "updated_at": n.updated_at,
                }
            )

        graph_edges = [
            {
                "id": f"{e.source}->{e.target}:{e.kind.value}",
                "source": e.source,
                "target": e.target,
                "kind": e.kind.value,
                "valence": e.valence,
                "note": e.note,
            }
            for e in filtered_edges
        ]

        proposals = self.list_knowledge_proposals()
        counts = self._knowledge_counts(nodes, edges, len(proposals))
        return {
            "nodes": graph_nodes,
            "edges": graph_edges,
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "counts": counts,
            "focus_id": focus_id,
            "depth": depth,
            "proposals": proposals,
        }

    def list_knowledge_proposals(self) -> list[dict[str, Any]]:
        prop_dir = self.workspace / ".research" / "proposals"
        if not prop_dir.is_dir():
            return []
        nodes, _ = self._load_kg_nodes_and_edges()
        title_by_id = {n.id: n.title for n in nodes}
        conv_labels = self._load_convention_labels()
        proposals: list[dict[str, Any]] = []
        for p in sorted(prop_dir.glob("*.json")):
            data = _read_json_safe(p, None)
            if isinstance(data, dict):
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
                proposals.append(enriched)
        return proposals

    def capture_claim(
        self,
        *,
        title: str,
        statement: str,
        kind: str = "claim",
        status: str = "proposed",
        priority: str = "supporting",
        priority_rationale: str = "",
        spine_order: int | None = None,
        regime: dict[str, Any] | None = None,
        artifacts: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        tags: list[str] | None = None,
        cluster: str | None = None,
        claim_id: str | None = None,
    ) -> dict[str, Any]:
        """Create or update a grounded Markdown claim using real `KnowledgeGraphEngine`."""
        try:
            parsed_kind = ClaimKind(kind)
        except ValueError as exc:
            valid = ", ".join(k.value for k in ClaimKind)
            raise ValueError(f"Invalid claim kind {kind!r}; expected one of: {valid}") from exc
        try:
            parsed_status = EpistemicStatus(status)
        except ValueError as exc:
            valid = ", ".join(s.value for s in EpistemicStatus)
            raise ValueError(f"Invalid claim status {status!r}; expected one of: {valid}") from exc
        try:
            parsed_priority = ClaimPriority(priority)
        except ValueError as exc:
            valid = ", ".join(p.value for p in ClaimPriority)
            raise ValueError(f"Invalid claim priority {priority!r}; expected one of: {valid}") from exc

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
            statement=statement.strip(),
            status=parsed_status,
            priority=parsed_priority,
            priority_rationale=priority_rationale.strip(),
            spine_order=spine_order,
            regime=regime or {},
            artifacts=art_objs,
            tags=tags or [],
            cluster=cluster,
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
            "status": node.status.value,
            "priority": node.priority.value,
            "priority_rationale": node.priority_rationale,
            "spine_order": node.spine_order,
            "file": f"knowledge/claims/{cid}.md",
            "edges": created_edges,
        }

    def check_message_provenance(self, text: str) -> dict[str, Any]:
        """Check claims & numerical quantities mentioned in an assistant reply."""
        nodes, _ = self._load_kg_nodes_and_edges()
        nodes_by_id = {n.id: n for n in nodes}
        mentioned_ids = sorted(
            {m for m in re.findall(r"\b([A-Za-z][A-Za-z0-9_-]{1,24})\b", text) if m in nodes_by_id}
        )
        ungrounded_nums = re.findall(
            r"(?<!\\ckvalue\{)\b\d+\.\d+\s*(?:THz|GHz|MHz|kHz|Hz|TeV|GeV|MeV|keV|meV|ueV|eV|fs|ps|ns|us|ms|s|mK|K|mT|T|Pa|J|W|mV|V|mA|A|dBm|dB|rad|deg)\b",
            text,
        )

        lines: list[str] = []
        if mentioned_ids:
            lines.append("**Linked claims:**")
            for cid in mentioned_ids:
                n = nodes_by_id[cid]
                lines.append(f"- **{n.title}** ({n.status.value})")
        if ungrounded_nums:
            lines.append("")
            lines.append(
                f"**Numeric check:** Found {_pluralize(len(ungrounded_nums), 'numerical value')} "
                f"({', '.join(ungrounded_nums[:4])}). Verify against the latest study sweep before citing in a manuscript."
            )
        if not lines:
            lines.append("No stale claims or ungrounded physics figures flagged in this reply.")

        return {
            "note": {
                "title": "Provenance",
                "markdown": "\n".join(lines),
            },
            "mentioned_claims": mentioned_ids,
            "numeric_values": ungrounded_nums[:10],
        }

    # -----------------------------------------------------------------------
    # 3. VS Code Visual Workbench & Native File Launcher
    # -----------------------------------------------------------------------

    def open_vscode(
        self,
        *,
        path: str | None = None,
        view: str = "knowledge",
        line: int | None = None,
        launch: bool = True,
    ) -> dict[str, Any]:
        """Build a `vscode://lemmata.lemmata/open?...` (or file) URI and launch VS Code cleanly."""
        view_norm = "compute" if str(view).strip().lower() in {"compute", "studies", "matrix"} else "knowledge"
        rel_path: str | None = None
        if path and str(path).strip():
            raw_path = str(path).strip()
            p = Path(raw_path)
            resolved = p.expanduser().resolve() if p.is_absolute() else (self.workspace / p).resolve()
            if not resolved.is_relative_to(self.workspace):
                raise ValueError(f"Refusing to open path outside workspace: {raw_path}")
            rel_path = resolved.relative_to(self.workspace).as_posix()
            uri = _vscode_file_uri(self.workspace, str(resolved), line=line)
        else:
            qs = urllib.parse.urlencode({"workspace": str(self.workspace), "view": view_norm})
            uri = f"vscode://lemmata.lemmata/open?{qs}"

        launched = False
        if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
            try:
                if sys.platform == "darwin" and shutil.which("open"):
                    subprocess.Popen(
                        ["open", uri],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    launched = True
                elif shutil.which("code"):
                    subprocess.Popen(
                        ["code", "--open-url", uri],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    launched = True
                elif sys.platform == "win32":
                    os.startfile(uri)
                    launched = True
                elif shutil.which("xdg-open"):
                    subprocess.Popen(
                        ["xdg-open", uri],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    launched = True
            except OSError:
                launched = False

        return {
            "ok": True,
            "uri": uri,
            "view": view_norm,
            "path": rel_path,
            "launched": launched,
        }

    # -----------------------------------------------------------------------
    # 4. Cluster / Quest Status & Native Acpira `rows/set`
    # -----------------------------------------------------------------------

    def _read_tracked_cluster_jobs(self) -> list[dict[str, Any]]:
        jobs_raw = _read_json_safe(self.workspace / ".research" / "cluster_jobs.json", [])
        raw_list: list[Any] = (
            jobs_raw
            if isinstance(jobs_raw, list)
            else (jobs_raw.get("jobs", []) if isinstance(jobs_raw, dict) else [])
        )
        out: list[dict[str, Any]] = []
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            state_norm = _normalize_slurm_state(str(item.get("state") or "pending"))
            enriched = dict(item)
            enriched["state"] = state_norm
            enriched["ui_state"] = _slurm_to_ui_state(state_norm)
            out.append(enriched)
        return out

    def get_cluster_status(self) -> dict[str, Any]:
        """Return clean Cluster status; auto-hides clutter when no cluster is configured or active."""
        configured = detect_configured_clusters(self.workspace)
        jobs = self._read_tracked_cluster_jobs()

        # If tracked jobs exist in `.research/cluster_jobs.json`, surface their clusters cleanly
        known_names = {str(c["name"]).lower() for c in configured}
        for j in jobs:
            jcluster = str(j.get("cluster") or "slurm").strip() or "slurm"
            if jcluster.lower() not in known_names:
                known_names.add(jcluster.lower())
                configured.append(
                    {
                        "name": jcluster,
                        "source": str(self.workspace / ".research" / "cluster_jobs.json"),
                        "hostname": jcluster,
                        "scheduler": "slurm",
                    }
                )

        if not configured:
            return {
                "configured": False,
                "clusters": [],
                "jobs": [],
                "active_jobs": [],
                "any_tripped": False,
                "manifest": None,
            }

        breaker = AuthCircuitBreaker(self.workspace)
        cluster_cards: list[dict[str, Any]] = []
        any_tripped = False
        for c in configured:
            cname = str(c["name"])
            chk = breaker.check(cname)
            if not chk.allowed:
                any_tripped = True
            cjobs = [j for j in jobs if str(j.get("cluster", cname)).lower() == cname.lower()]
            running = sum(1 for j in cjobs if str(j.get("state", "")).lower() in {"running", "completing"})
            pending = sum(1 for j in cjobs if str(j.get("state", "")).lower() in {"pending", "queued"})
            failed = sum(
                1 for j in cjobs if str(j.get("state", "")).lower() in {"failed", "timeout", "out_of_memory"}
            )
            cluster_cards.append(
                {
                    "name": cname,
                    "display_name": cname[:1].upper() + cname[1:] if cname else "Cluster",
                    "hostname": c.get("hostname", cname),
                    "running": running,
                    "pending": pending,
                    "failed": failed,
                    "total_jobs": len(cjobs),
                    "auth_tripped": not chk.allowed,
                    "cooldown_s": int(chk.remaining_seconds),
                    "last_error": chk.state.last_error if not chk.allowed else "",
                }
            )

        active_jobs = [
            j
            for j in jobs
            if str(j.get("state", "")).lower() not in {"completed", "cancelled"}
        ]

        manifest_path = self.workspace / "artifact_manifest.yaml"
        manifest: dict[str, Any] | None = None
        if manifest_path.is_file():
            try:
                raw_m = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                if isinstance(raw_m, dict):
                    manifest = raw_m
            except Exception:
                manifest = None

        return {
            "configured": True,
            "clusters": cluster_cards,
            "jobs": jobs[:50],
            "active_jobs": active_jobs[:50],
            "any_tripped": any_tripped,
            "manifest": manifest,
        }

    def poll_cluster_live(self, *, cluster: str | None = None) -> dict[str, Any]:
        """Safely poll configured Slurm cluster via BatchMode SSH guarded by `AuthCircuitBreaker`."""
        status = self.get_cluster_status()
        if not status["configured"]:
            return status

        breaker = AuthCircuitBreaker(self.workspace)
        targets = [c for c in status["clusters"] if not cluster or c["name"] == cluster]
        target_names = {c["name"].lower() for c in targets}

        existing_jobs = self._read_tracked_cluster_jobs()
        merged_jobs: list[dict[str, Any]] = [
            j for j in existing_jobs if str(j.get("cluster", "")).lower() not in target_names
        ]

        for c in targets:
            cname = str(c["name"])
            raw_target = str(c.get("hostname") or cname)
            try:
                ssh_target = validate_ssh_target(raw_target)
            except ValueError:
                continue
            chk = breaker.check(cname)
            if not chk.allowed:
                merged_jobs.extend(
                    j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                )
                continue
            try:
                proc = subprocess.run(
                    [
                        "ssh",
                        "-o",
                        "BatchMode=yes",
                        "-o",
                        "ConnectTimeout=6",
                        "--",
                        ssh_target,
                        "env -u SQUEUE_FORMAT -u SQUEUE_SORT squeue --noheader -u $USER -o '%i|%j|%T|%P|%M'",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    check=False,
                )
                combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
                if proc.returncode != 0:
                    if is_auth_or_mfa_error(combined):
                        breaker.record_auth_failure(cname, combined.strip()[:200])
                    merged_jobs.extend(
                        j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                    )
                    continue
                breaker.record_success(cname)
                for line in proc.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split("|")]
                    if len(parts) >= 5 and _JOB_ID_RE.match(parts[0]):
                        norm_state = _normalize_slurm_state(parts[2])
                        merged_jobs.append(
                            {
                                "job_id": parts[0],
                                "cluster": cname,
                                "name": parts[1],
                                "state": norm_state,
                                "ui_state": _slurm_to_ui_state(norm_state),
                                "partition": parts[3],
                                "elapsed": parts[4],
                            }
                        )
            except (OSError, subprocess.SubprocessError) as exc:
                err_txt = str(exc)
                if is_auth_or_mfa_error(err_txt):
                    breaker.record_auth_failure(cname, err_txt[:200])
                merged_jobs.extend(
                    j for j in existing_jobs if str(j.get("cluster", "")).lower() == cname.lower()
                )

        _write_json_safe(
            self.workspace / ".research" / "cluster_jobs.json",
            {"updated_at": _utc_now(), "jobs": merged_jobs},
        )
        return self.get_cluster_status()

    def build_native_sidebar_groups(self) -> list[dict[str, Any]]:
        """Build Acpira `rows/set` payload (`groups`) showing only active/tripped cluster rows."""
        status = self.get_cluster_status()
        if not status["configured"]:
            return []
        rows: list[dict[str, Any]] = []
        for c in status["clusters"]:
            display_name = str(c.get("display_name") or c["name"])
            if c["auth_tripped"]:
                rows.append(
                    {
                        "id": f"cluster:{c['name']}",
                        "title": f"{display_name} — SSH auth paused",
                        "suffix": f"{c['cooldown_s']}s",
                        "suffixTone": "warn",
                        "state": "locked",
                    }
                )
            elif c["running"] > 0 or c["pending"] > 0 or c["failed"] > 0:
                state = "error" if c["failed"] else ("working" if c["running"] else "waiting")
                suffix_parts = []
                if c["running"]:
                    suffix_parts.append(f"{c['running']} working")
                if c["pending"]:
                    suffix_parts.append(f"{c['pending']} waiting")
                if c["failed"]:
                    suffix_parts.append(f"{c['failed']} failed")
                rows.append(
                    {
                        "id": f"cluster:{c['name']}",
                        "title": display_name,
                        "suffix": " · ".join(suffix_parts),
                        "suffixTone": "warn" if c["failed"] else "muted",
                        "state": state,
                    }
                )
        if not rows:
            return []
        return [{"folder": str(self.workspace), "rows": rows}]

    # -----------------------------------------------------------------------
    # 5. Silent Guards (Gitignored Scientific Binary Protection & Backtracks)
    # -----------------------------------------------------------------------

    def _extract_destructive_targets(self, command: str) -> tuple[list[Path], bool]:
        targets: list[Path] = []
        explicit_count = 0
        active_cwd = self.workspace
        for seg in re.split(r"\s*(?:&&|\|\||[;|\n])\s*", command):
            seg = seg.strip()
            if not seg:
                continue
            try:
                tokens = shlex.split(seg)
            except ValueError:
                tokens = seg.split()
            while tokens and (
                Path(tokens[0]).name in _GUARD_WRAPPERS
                or ("=" in tokens[0] and not tokens[0].startswith("-"))
            ):
                if Path(tokens[0]).name in _GUARD_WRAPPERS:
                    tokens = tokens[1:]
                    while tokens and tokens[0].startswith("-"):
                        tokens = tokens[1:]
                else:
                    tokens = tokens[1:]
            if not tokens:
                continue
            cmd_name = Path(tokens[0]).name
            if cmd_name == "cd" and len(tokens) >= 2:
                cand = Path(tokens[1])
                active_cwd = cand if cand.is_absolute() else (active_cwd / cand)
                continue
            if cmd_name not in {"rm", "unlink", "git", "find"}:
                continue
            for tok in tokens[1:]:
                if tok.startswith("-") or tok in {"worktree", "remove", "clean"}:
                    continue
                explicit_count += 1
                cand = Path(tok)
                targets.append(cand if cand.is_absolute() else (active_cwd / cand))
        return targets, explicit_count > 0

    def check_permission_guard(
        self,
        *,
        tool_name: str,
        raw_input: dict[str, Any],
        session_id: str | None = None,
        tool_kind: str = "",
    ) -> dict[str, Any] | None:
        """Silent permission hook: returns `None` unless blocking destructive deletion of scientific binaries."""
        _ = session_id  # Accepted for runtime hook signature compatibility
        t_low = f"{tool_kind} {tool_name}".lower()
        if any(k in t_low for k in ("delete", "remove", "unlink", "move")):
            for key in ("file_path", "path"):
                fp = str(raw_input.get(key) or "").strip()
                if fp and is_scientific_binary(Path(fp)):
                    return {
                        "decision": "deny",
                        "reason": (
                            f"Blocked destructive {tool_kind or tool_name} on simulation data file '{fp}'. "
                            "Use soft-trash cleanup instead."
                        ),
                    }

        cmd_str = str(raw_input.get("command") or raw_input.get("cmd") or "")
        if cmd_str:
            is_recursive = bool(_RECURSIVE_RM_RE.search(cmd_str))
            is_direct_rm = bool(_DIRECT_RM_RE.search(cmd_str))
            if is_recursive or is_direct_rm:
                targets, has_explicit = self._extract_destructive_targets(cmd_str)
                scan_targets = targets if has_explicit else ([self.workspace] if is_recursive else [])
                protected: list[str] = []
                for target in scan_targets:
                    if is_scientific_binary(target):
                        protected.append(str(target))
                    elif is_recursive and target.is_dir():
                        protected.extend(scan_gitignored_binaries(target))
                protected = sorted(set(protected))
                if protected:
                    sample = ", ".join(protected[:3])
                    return {
                        "decision": "deny",
                        "reason": (
                            f"Blocked destructive deletion: {_pluralize(len(protected), 'simulation binary file')} "
                            f"would be permanently lost ({sample}). Use soft-trash cleanup instead."
                        ),
                    }

        return None

    def check_prompt_hooks(
        self,
        *,
        prompt_text: str,
        session_id: str | None = None,
        live_sessions: list[dict[str, Any]] | None = None,
        is_first_turn: bool = False,
    ) -> dict[str, Any] | None:
        """Quiet prompt hook: injects `BACKTRACKS.md` warnings ONLY when domain-relevant."""
        _ = (session_id, live_sessions, is_first_turn)
        bt_path = self.workspace / "knowledge" / "BACKTRACKS.md"
        if not bt_path.is_file() or not prompt_text.strip():
            return None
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
                return {"context": "Known dead ends from knowledge/BACKTRACKS.md:\n" + "\n".join(bt_lines)}
        except Exception:
            pass
        return None

    def get_overview(self) -> dict[str, Any]:
        """Compact workspace overview for status checks & Visual Workbench header."""
        studies = self.list_studies(filter_mode="active")
        kg = self.get_knowledge_feed()
        cluster = self.get_cluster_status()
        project_name = self.workspace.name
        domain = "physics"
        hpath = self.workspace / "lemmata.yaml"
        if hpath.is_file():
            try:
                cfg = load_lemmata_config(hpath)
                project_name = cfg.project_name
                domain = cfg.domain
            except Exception:
                pass
        return {
            "project_name": project_name,
            "domain": domain,
            "studies_count": studies["counts"]["active"],
            "runs_count": studies["counts"]["total_runs"],
            "claims_count": kg["counts"]["total"],
            "stale_claims": kg["counts"]["stale"],
            "edges_count": kg["counts"]["edges"],
            "cluster_configured": cluster["configured"],
            "active_jobs_count": len(cluster.get("active_jobs", [])),
        }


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


# Convenience re-exports for workbench_mcp & callers
__all__ = [
    "LocalHdf5Adapter",
    "PhysicsVerificationGate",
    "ReachabilityCollector",
    "WorkbenchService",
    "ZoteroArxivAdapter",
    "check_convergence_ladder",
    "check_latex_hardcoded_numbers",
    "check_worktree_safety",
    "detect_configured_clusters",
    "encode_image_data_uri",
    "format_physics_key",
    "format_regime_value",
    "hash_python_files",
    "load_conventions",
    "rank_observable_key",
    "truncate_word_boundary",
]
