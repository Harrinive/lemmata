"""Deterministic AST & artifact plot linter for publication-grade figures (ADR 0009 W1/W4)."""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from lemmata_core.paths import resolve_workspace_file
from pydantic import BaseModel

PlotLintCode = Literal[
    "mixed_twin_axis",
    "raw_code_label",
    "shared_figure_mosaic",
    "missing_caption",
]

_TWIN_AXIS_METHODS = frozenset({"twinx", "twiny", "secondary_yaxis"})
_LABEL_CALL_NAMES = frozenset(
    {"set_xlabel", "set_ylabel", "set_title", "xlabel", "ylabel", "title", "suptitle"}
)
_PLOTTING_IMPORTS = frozenset(
    {"matplotlib", "pylab", "seaborn", "plotly", "bokeh", "altair", "plotnine", "holoviews"}
)
_UNCONDITIONAL_PLOTTING_ATTRS = frozenset(
    {
        "savefig",
        "subplots",
        "set_xlabel",
        "set_ylabel",
        "set_title",
        "suptitle",
        "twinx",
        "twiny",
        "secondary_yaxis",
        "imshow",
        "pcolormesh",
        "contourf",
        "errorbar",
        "matshow",
        "update_layout",
        "write_image",
    }
)
_RECEIVER_PLOTTING_ATTRS = frozenset(
    {
        "plot",
        "scatter",
        "hist",
        "bar",
        "barh",
        "contour",
        "semilogy",
        "semilogx",
        "loglog",
        "fill_between",
        "axhline",
        "axvline",
        "boxplot",
        "violinplot",
        "xlabel",
        "ylabel",
        "title",
        "figure",
        "legend",
    }
)
_PLOT_RECEIVER_RE = re.compile(
    r"^(?:plt|sns|go|px|(?:fig|figure|ax|axes|axs)(?:_[A-Za-z0-9_]+|\d*))$"
)


def _extract_receiver_name(expr: ast.AST) -> str | None:
    """Unwrap subscript/attribute chains (`axes[0]`, `self.ax`) to the innermost receiver name."""
    cur = expr
    while True:
        if isinstance(cur, ast.Subscript):
            cur = cur.value
        elif isinstance(cur, ast.Attribute):
            return cur.attr
        elif isinstance(cur, ast.Name):
            return cur.id
        else:
            return None


def _is_plotting_script(tree: ast.AST) -> bool:
    """Return True when the AST imports a plotting library or invokes plotting APIs."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in _PLOTTING_IMPORTS:
                    return True
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in _PLOTTING_IMPORTS:
                return True
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute):
                if func.attr in _UNCONDITIONAL_PLOTTING_ATTRS:
                    return True
                if func.attr in _RECEIVER_PLOTTING_ATTRS:
                    recv = _extract_receiver_name(func.value)
                    if recv is not None and _PLOT_RECEIVER_RE.match(recv):
                        return True
    return False


_MATH_SPAN_RE = re.compile(r"\$\$[^$]*\$\$|\$[^$\n]+\$|\\\([^)]*\\\)|\\\[[^\]]*\\\]")
_SNAKE_CODE_KEY_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b")
_DOTTED_CODE_KEY_RE = re.compile(r"\b(?:num|phys|cfg|params|sim)\.[A-Za-z_][A-Za-z0-9_]*\b")
_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp", ".pdf"})


class PlotLintFinding(BaseModel):
    """One deterministic figure-craft warning from AST or claim-attachment inspection."""

    code: PlotLintCode
    severity: Literal["warning", "error"] = "warning"
    file: str
    line: int | None = None
    message: str
    symbol: str | None = None


def _find_raw_code_keys_in_label(text: str) -> list[str]:
    """Return raw snake_case or dotted code keys outside LaTeX math spans."""
    cleaned = _MATH_SPAN_RE.sub(" ", text)
    hits: list[str] = []
    for regex in (_SNAKE_CODE_KEY_RE, _DOTTED_CODE_KEY_RE):
        for match in regex.finditer(cleaned):
            tok = match.group(0)
            if tok not in hits:
                hits.append(tok)
    return hits


def _extract_const_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        literal_parts = [
            part.value
            for part in node.values
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
        ]
        return " ".join(literal_parts) if literal_parts else None
    return None


def _call_name(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def lint_plotting_script(
    script_path: Path | str,
    *,
    workspace_root: Path | str | None = None,
) -> list[PlotLintFinding]:
    """AST-inspect a Python plotting script for mixed/twin axes and raw code labels."""
    raw_path = Path(script_path)
    if workspace_root is not None:
        root = Path(workspace_root).expanduser().resolve()
        rel = resolve_workspace_file(root, str(script_path))
        if rel is None:
            return []
        abs_path = root / rel
        display_path = rel
    else:
        abs_path = raw_path.expanduser().resolve()
        if not abs_path.is_file():
            return []
        display_path = str(script_path)

    if abs_path.suffix.lower() != ".py":
        return []
    try:
        source = abs_path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=display_path)
    except (OSError, SyntaxError, ValueError):
        return []

    if not _is_plotting_script(tree):
        return []

    findings: list[PlotLintFinding] = []
    seen: set[tuple[str, int | None, str | None]] = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        line = getattr(node, "lineno", None)

        if name in _TWIN_AXIS_METHODS:
            key = ("mixed_twin_axis", line, name)
            if key not in seen:
                seen.add(key)
                findings.append(
                    PlotLintFinding(
                        code="mixed_twin_axis",
                        severity="warning",
                        file=display_path,
                        line=line,
                        symbol=name,
                        message=(
                            f"Avoid `{name}()` mixed y-axes; stack coupled subplots with a shared "
                            "x-axis so each y-axis shows one quantity and unit."
                        ),
                    )
                )
            continue

        # Check explicit axis/title label strings
        candidate_strings: list[str] = []
        if name in _LABEL_CALL_NAMES and node.args:
            s = _extract_const_str(node.args[0])
            if s:
                candidate_strings.append(s)
        for kw in node.keywords:
            if kw.arg in {"label", "xlabel", "ylabel", "title"}:
                s = _extract_const_str(kw.value)
                if s:
                    candidate_strings.append(s)

        for label_text in candidate_strings:
            for raw_key in _find_raw_code_keys_in_label(label_text):
                key = ("raw_code_label", line, raw_key)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(
                    PlotLintFinding(
                        code="raw_code_label",
                        severity="warning",
                        file=display_path,
                        line=line,
                        symbol=raw_key,
                        message=(
                            f"Plot label uses raw code identifier `{raw_key}`; replace with a "
                            "plain physics name or LaTeX symbol and units."
                        ),
                    )
                )

    return findings


def lint_workspace_figures(
    workspace_root: Path | str,
    *,
    source_files: Sequence[str] | None = None,
    claim_figure_map: Mapping[str, Sequence[str]] | None = None,
    uncaptioned_figures: Sequence[str] | None = None,
) -> list[PlotLintFinding]:
    """Run deterministic plot lints across scripts, claim-figure sharing, and captions."""
    root = Path(workspace_root).expanduser().resolve()
    findings: list[PlotLintFinding] = []

    seen_scripts: set[str] = set()
    for src in source_files or ():
        if not src or src in seen_scripts:
            continue
        seen_scripts.add(src)
        findings.extend(lint_plotting_script(src, workspace_root=root))

    if claim_figure_map:
        fig_to_claims: dict[str, list[str]] = {}
        for claim_id, figs in claim_figure_map.items():
            for raw_fig in figs:
                norm = str(raw_fig).strip().replace("\\", "/").lstrip("./")
                if not norm or Path(norm).suffix.lower() not in _FIGURE_SUFFIXES:
                    continue
                bucket = fig_to_claims.setdefault(norm, [])
                if claim_id not in bucket:
                    bucket.append(claim_id)
        for fig_rel, claim_ids in sorted(fig_to_claims.items()):
            if len(claim_ids) >= 2:
                joined = ", ".join(sorted(claim_ids)[:5])
                findings.append(
                    PlotLintFinding(
                        code="shared_figure_mosaic",
                        severity="warning",
                        file=fig_rel,
                        message=(
                            f"Figure `{fig_rel}` is shared across {len(claim_ids)} active claims "
                            f"({joined}); split into dedicated per-claim figure(s) via `--plot-only`."
                        ),
                    )
                )

    for fig_rel in sorted({str(f).strip() for f in (uncaptioned_figures or ()) if str(f).strip()}):
        findings.append(
            PlotLintFinding(
                code="missing_caption",
                severity="warning",
                file=fig_rel,
                message=(
                    f"Figure `{fig_rel}` lacks a reading-key caption (`figure_captions` or artifact "
                    "`label`) stating axes (units/denominators), series/controls, and fixed setup."
                ),
            )
        )

    return findings
