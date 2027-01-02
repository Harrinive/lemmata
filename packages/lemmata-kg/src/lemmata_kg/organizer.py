"""Deterministic Knowledge Graph organization tools (`lemmata-kg`).

Pure-Python, zero-LLM-call utilities (< 1 s on 500+ file workspaces) for:
1. **Token-Equalized Corpus Cartography (`scan_research_corpus`)**: collapses draft version
   series (`v1..v5`, skeletons, supplementary folders) into workstream families with equalized
   excerpt budgets and size-normalized structural centrality so lean foundational theorems beat
   bloated self-contained leaf folders.
2. **Big-Picture Structural & Epistemic Audit (`analyze_knowledge_graph`)**: checks priority
   inflation, core spine ordering & connectivity, dependency cycles, epistemic tension inside
   core cones, artifact grounding, and corpus workstream coverage.
3. **Lightweight Narrative Lenses (`LensSpec`, `load_lenses`, `save_lens`, `project_lens`)**:
   plain-text YAML views under `lemmata/lenses/<id>.yaml` plus an automatic zero-config
   `"auto"` lens that project the graph without mutating `lemmata/claims/*.md`.
"""

from __future__ import annotations

import ast
import contextlib
import heapq
import json
import math
import os
import re
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

import yaml
from lemmata_core.backtracks import load_backtracks
from lemmata_core.config import (
    BACKTRACKS_REL,
    CONVENTIONS_REL,
    LEMMATA_DIR,
    LENSES_REL,
    LOCAL_STATE_DIR,
)
from lemmata_core.conventions import load_conventions
from lemmata_core.models import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    is_receipt_artifact_path,
    select_claim_receipt,
)
from lemmata_core.paths import (
    PYTHON_ENV_DIR_NAMES,
    is_standalone_tex_figure,
    is_third_party_python_dir,
    resolve_workspace_file,
)
from lemmata_core.text_sanitize import clean_figure_caption
from pydantic import BaseModel, Field

from lemmata_kg.engine import KnowledgeGraphEngine
from lemmata_kg.markdown_store import _atomic_write_text, validate_claim_id

LineageHint = Literal[
    "active_note",
    "archive_source",
    "superseded_draft",
    "exploration_study",
    "obsolete_draft",
    "verification_script",
    "figure_bundle",
]

_LINEAGE_TIER: dict[LineageHint, int] = {
    "active_note": 0,
    "verification_script": 1,
    "archive_source": 2,
    "exploration_study": 3,
    "superseded_draft": 4,
    "obsolete_draft": 5,
    "figure_bundle": 6,
}

_SKIP_DIRS = frozenset(
    {
        ".git",
        *PYTHON_ENV_DIR_NAMES,
        ".latex-out",
        LEMMATA_DIR,
        LOCAL_STATE_DIR,
        ".sillon",
        "node_modules",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "dist",
        "build",
        ".physics-edit",
        ".vscode",
        ".claude",
        ".ipynb_checkpoints",
        ".tox",
    }
)

_PROSE_SUFFIXES = frozenset({".tex", ".md", ".txt"})
_SCRIPT_SUFFIXES = frozenset({".py", ".ipynb"})
_RENDERABLE_IMAGE_SUFFIXES = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp"})
_FIGURE_SUFFIXES = _RENDERABLE_IMAGE_SUFFIXES | {".pdf"}
_SCANNED_SUFFIXES = _PROSE_SUFFIXES | _SCRIPT_SUFFIXES | _FIGURE_SUFFIXES
_FIGURE_BUILD_DIRS = frozenset({".latex-out"})
_FIGURE_OUTPUT_DIRS = frozenset(
    {".latex-out", "output", "outputs", "manuscript_panels", "final", "figures", "figs", "plots"}
)
_IMAGE_EXT_PREFERENCE: dict[str, int] = {
    ".png": 0,
    ".svg": 1,
    ".webp": 2,
    ".jpg": 3,
    ".jpeg": 4,
    ".tex": 5,
}
_FIGURE_DRAFT_RE = re.compile(
    r"(?:^|[/_\-\s])(drafts?|placeholder|scratch|tmp|temp|old|bak|backup|archive|wip)(?:$|[/_\-\s\.])",
    re.IGNORECASE,
)

_EXPLORATION_DIRS = frozenset(
    {"exploration", "explorations", "experiments", "studies", "side_projects", "side-projects"}
)
_OBSOLETE_DIRS = frozenset(
    {"obsolete", "deprecated", "dropped", "abandoned", "old", "retired", "dead_ends", "dead-ends"}
)
_ARCHIVE_DIRS = frozenset(
    {"archive", "archives", "archived", "history", "previous", "prior", "old_drafts", "old-drafts"}
)
_NOTEBOOK_DIRS = frozenset({"jupyter notebooks", "notebooks", "jupyter_notebooks", "jupyter-notebooks"})
_SCRIPT_DIRS = frozenset({"scripts", "code", "tools"})
_LINEAGE_DIR_RULES: tuple[tuple[frozenset[str], str, str, LineageHint], ...] = (
    (_EXPLORATION_DIRS, "exploration", "Exploration", "exploration_study"),
    (_OBSOLETE_DIRS, "obsolete", "Obsolete", "obsolete_draft"),
    (_ARCHIVE_DIRS, "archive", "Archive", "archive_source"),
)
_SCRIPT_DIR_RULES: tuple[tuple[frozenset[str], str, str], ...] = (
    (_NOTEBOOK_DIRS, "notebooks", "Notebooks"),
    (_SCRIPT_DIRS, "scripts", "Scripts"),
)
_FIGURE_DIRS = frozenset({"figs", "figures", "plots", "images", "img", "diagrams", "graphics"})
_NOTE_CONTAINER_DIRS = frozenset({"notes", "docs", "documents", "drafts"})

_SUPP_PREFIX_RE = re.compile(
    r"^(?:supplementary(?:\s+materials?)?|supplement|supp|si|appendix)[\s:_\-]+(.+)$",
    re.IGNORECASE,
)
_SUPP_SUFFIX_RE = re.compile(
    r"^(.+?)[\s:_\-]+(?:supplementary(?:\s+materials?)?|supplement|supp|si)$",
    re.IGNORECASE,
)
_VERSION_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-.(])(?:v(?:er(?:sion)?)?|draft|rev(?:ision)?|iter(?:ation)?|round)[\s._-]*(\d+(?:\.\d+)*)(?=$|[\s_\-.)])",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"(?:^|[\s_\-.(])(20\d{2}[-_.]\d{2}[-_.]\d{2})(?=$|[\s_\-.)])")
_PAREN_TAG_RE = re.compile(
    r"\s*\((?:old|copy|final|draft|backup|bak|wip|rev\s*\d*|v\d+(?:\.\d+)*)\)\s*",
    re.IGNORECASE,
)
_AUDIT_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-/\.])(audit|audits|validation|validate|verify|verification|test|tests|check|checks|benchmark)(?:$|[\s_\-/\.])",
    re.IGNORECASE,
)
_OBSOLETE_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-/\.])(obsolete|deprecated|dropped|abandoned|retired)(?:$|[\s_\-/\.])",
    re.IGNORECASE,
)
_SUPERSEDED_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-/\.])(superseded|old|backup|bak)(?:$|[\s_\-/\.])",
    re.IGNORECASE,
)
_PLAN_TOKEN_RE = re.compile(
    r"(?:^|[\s_\-/\.])(skeleton|plan|outline|todo|roadmap|notes)(?:$|[\s_\-/\.])",
    re.IGNORECASE,
)

_TRAILING_QUALIFIERS = frozenset(
    {
        "skeleton",
        "plan",
        "outline",
        "draft",
        "final",
        "clean",
        "revised",
        "updated",
        "copy",
        "backup",
        "bak",
        "wip",
        "working",
        "audit",
        "audits",
        "validation",
        "validate",
        "verify",
        "verification",
        "summary",
        "review",
        "notes",
        "note",
        "todo",
        "roadmap",
        "old",
    }
)

_SCRIPT_VERIFY_TOKENS = frozenset(
    {"verify", "verification", "validate", "validation", "audit", "test", "tests", "check", "benchmark", "certify"}
)
_SCRIPT_PLOT_TOKENS = frozenset(
    {"plot", "plots", "fig", "figs", "figure", "figures", "draw", "render", "viz", "chart", "diagram", "graph"}
)
_SCRIPT_SIM_TOKENS = frozenset(
    {"sim", "simulate", "simulation", "solve", "solver", "sweep", "scan", "run", "compute", "calc", "numerics", "numeric", "opt", "optimize", "fit", "analyze", "analysis", "eval", "experiment"}
)

_GENERIC_STEMS = frozenset(
    {
        "main",
        "note",
        "notes",
        "draft",
        "plan",
        "audit",
        "readme",
        "index",
        "summary",
        "paper",
        "intro",
        "introduction",
        "appendix",
        "supp",
        "supplement",
        "test",
        "tests",
        "verify",
        "verification",
        "validation",
        "check",
        "plot",
        "plots",
        "fig",
        "figs",
        "figure",
        "figures",
        "script",
        "scripts",
        "model",
        "solver",
        "analysis",
        "results",
        "result",
        "output",
        "outputs",
        "report",
        "table",
        "theory",
        "method",
        "methods",
        "utils",
        "util",
        "helper",
        "helpers",
        "common",
        "config",
        "setup",
        "data",
        "code",
        "study",
        "review",
        "obsolete",
        "archive",
        "exploration",
        "general",
        "bundle",
        "root",
        "simulation",
        "plotting",
        "notebooks",
        "skeleton",
        "outline",
    }
)

# LaTeX / Markdown structural extraction patterns
_TEX_TITLE_RE = re.compile(r"\\title(?:\[[^\]]*\])?\{([^{}]{1,200})\}")
_TEX_SECTION_RE = re.compile(
    r"\\(?:sub)?section\*?(?:\[[^\]]*\])?\{([^{}]{1,160})\}"
)
_TEX_ENV_RE = re.compile(
    r"\\begin\{(theorem|lemma|proposition|corollary|conjecture|claim|abstract)\}(?:\[([^\]]{1,80})\])?(.*?)\\end\{\1\}",
    re.DOTALL | re.IGNORECASE,
)
_TEX_LABEL_RE = re.compile(r"\\label\{([^{}\s]{2,120})\}")
_TEX_REF_RE = re.compile(r"\\(?:eq|c|C|auto|page)?ref\{([^{}\s]{2,120})\}")
_TEX_INPUT_RE = re.compile(r"\\(?:input|include|includegraphics(?:\[[^\]]*\])?)\{([^{}\n]{1,200})\}")
_MD_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)
_MD_LINK_RE = re.compile(r"\]\(([^)\s#]{2,200})(?:#[^)]*)?\)")
_FILE_MENTION_RE = re.compile(
    r"([\w./-]+\.(?:tex|md|txt|py|ipynb|pdf|png|svg))\b",
    re.IGNORECASE,
)
_PY_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_][A-Za-z0-9_.]*)", re.MULTILINE)
_VERDICT_LINE_RE = re.compile(
    r"\b(?:verdict|status|result|conclusion|takeaway|pass(?:ed)?|fail(?:ed)?|confirmed|refuted|obstruction|no-go|theorem|main claim)\b",
    re.IGNORECASE,
)

_MAX_EXCERPT_READ_BYTES = 65536
_MAX_SCAN_BYTES = 131072
_MAX_IPYNB_BYTES = 524288

_DEPENDENCY_CYCLE_EDGE_KINDS = frozenset(
    {EdgeKind.DEPENDS_ON, EdgeKind.DERIVED_FROM, EdgeKind.ASSUMES}
)
_FORWARD_CAUSAL_EDGE_KINDS = frozenset(
    {EdgeKind.SUPPORTS, EdgeKind.REFUTES}
)
_CAUSAL_BACKWARD_EDGE_KINDS = _DEPENDENCY_CYCLE_EDGE_KINDS | {EdgeKind.SUPERSEDES}
# Section arrows follow the Knowledge Map's prerequisite-to-dependent orientation.
_SECTION_BACKWARD_EDGE_KINDS = _DEPENDENCY_CYCLE_EDGE_KINDS | {
    EdgeKind.VALID_IN,
    EdgeKind.SUPERSEDES,
}
_SEVERE_TENSION_STATUSES = frozenset(
    {
        EpistemicStatus.STALE,
        EpistemicStatus.REFUTED,
        EpistemicStatus.QUARANTINED,
    }
)
_PROPOSED_TENSION_KINDS = frozenset(
    {
        ClaimKind.ANALYTIC,
        ClaimKind.NUMERIC,
        ClaimKind.QUESTION,
    }
)
_BLOCKING_LENS_STATUSES = frozenset(
    {
        EpistemicStatus.STALE,
        EpistemicStatus.REFUTED,
        EpistemicStatus.QUARANTINED,
    }
)
_MISPRIORITIZED_CORE_STATUSES = frozenset(
    {
        EpistemicStatus.SUPERSEDED,
        EpistemicStatus.REFUTED,
        EpistemicStatus.QUARANTINED,
    }
)
_RETIRED_EPISTEMIC_STATUSES = frozenset(
    {
        EpistemicStatus.SUPERSEDED,
        EpistemicStatus.REFUTED,
    }
)
_CAVEAT_KINDS = frozenset({ClaimKind.QUESTION})
_PRIORITY_INVERSION_OUT_KINDS = frozenset(
    {EdgeKind.SUPPORTS, EdgeKind.DEPENDS_ON, EdgeKind.VISUALIZES, EdgeKind.CITES}
)
_RAW_KEBAB_CLUSTER_RE = re.compile(r"[a-z0-9]+-[a-z0-9-]+")
_STYLE_FILE_SUFFIXES = frozenset({".mplstyle", ".sty", ".cls"})
_MIN_NON_STUB_BYTES = 180
_MAX_CORE_TITLE_CHARS = 74
_MAX_SUPPORTING_TITLE_CHARS = 74
_COMPOUND_TITLE_MIN_CHARS = 42
_MAX_EDGE_NOTE_CHARS = 100
_MAX_EDGE_NOTE_WORDS = 16
_TITLE_MINOR_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "nor",
        "but",
        "for",
        "of",
        "in",
        "on",
        "to",
        "by",
        "with",
        "from",
        "at",
        "as",
        "per",
        "via",
        "vs",
        "vs.",
        "into",
        "over",
        "under",
        "near",
        "off",
        "out",
        "up",
        "if",
        "iff",
    }
)
_COMPOUND_AND_RE = re.compile(r"(?:\band\b|&)", re.IGNORECASE)
_META_VERB_TITLE_RE = re.compile(
    r"^(?:Prove|Show|Obtain|Compare|Establish|Present|Seek|Analyze|Discuss|"
    r"Investigate|Examine|Summarize|Explore|Describe|Demonstrate|Verify|"
    r"Compute|Calculate|Document|Motivate|Define|Derive|Certify|Formulate|"
    r"Construct|Classify|Evaluate|Identify|Propose|Confirm|Extend)\b"
)
_MULTI_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bFig)(?<!\bEq)(?<!\bSec)(?<!\bRef)(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\bapprox)[.?!]\s+[A-Z0-9$]"
)
_TEX_WRAPPER_CMD_RE = re.compile(
    r"\\(?:mathrm|text|textrm|textbf|textit|mathcal|mathbf|mathit|mathsf|mathtt|"
    r"operatorname|tilde|widetilde|hat|widehat|bar|overline|underline|vec|bm|boldsymbol)\b"
)
_TEX_SYMBOL_CMD_RE = re.compile(r"\\[A-Za-z]+")


_SCAFFOLD_ROOT_FILES = frozenset(
    {
        "agents.md",
        "claude.md",
        "readme.md",
        "contributing.md",
        "license",
        "license.md",
        "license.txt",
        "changelog.md",
        "task.md",
        "task.txt",
        "instruction.md",
        "instructions.md",
        "instruction.txt",
        "instructions.txt",
        "prompt.md",
        "prompt.txt",
    }
)
_SCAFFOLD_STARTER_FILES = frozenset({"notebooks/inspect_sweep.py"})


def _is_scaffold_boilerplate_file(rel_posix: str) -> bool:
    norm = rel_posix.replace("\\", "/").lstrip("./")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False
    low = norm.lower()
    if len(parts) == 1 and parts[0].lower() in _SCAFFOLD_ROOT_FILES:
        return True
    if parts[0].lower() == "hooks":
        return True
    return low in _SCAFFOLD_STARTER_FILES


def _is_scaffold_boilerplate_family(fam: CorpusFamily) -> bool:
    """Return True when every file in `fam` is workspace scaffold/harness boilerplate."""
    all_files = (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files)
    if not all_files:
        return False
    return all(_is_scaffold_boilerplate_file(f) for f in all_files)


def _family_matches_excluded_prefixes(
    fam: CorpusFamily,
    excluded_prefixes: tuple[str, ...],
) -> bool:
    if not excluded_prefixes:
        return False
    all_files = (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files)
    if not all_files:
        return False
    for raw_f in all_files:
        norm = re.sub(r"^(?:\./)+", "", raw_f.replace("\\", "/")).lower()
        if not any(norm == p.rstrip("/") or norm.startswith(p) for p in excluded_prefixes):
            return False
    return True


def _canonical_file_cap(lineage_hint: LineageHint) -> int:
    """Return canonical file listing cap: 10 for active/archive note families, 5 otherwise."""
    return 10 if lineage_hint in {"active_note", "archive_source"} else 5


# ---------------------------------------------------------------------------
# Public Pydantic Contracts
# ---------------------------------------------------------------------------


class CorpusFamily(BaseModel):
    """A version-collapsed research workstream family with token-equalized excerpt and centrality."""

    family_id: str
    label: str
    lineage_hint: LineageHint
    directory: str = ""
    canonical_files: list[str] = Field(default_factory=list)
    supporting_files: list[str] = Field(default_factory=list)
    superseded_files: list[str] = Field(default_factory=list)
    superseded_version_count: int = 0
    total_files: int = 0
    total_kb: float = 0.0
    figure_count: int = 0
    figure_files: list[str] = Field(default_factory=list)
    script_count: int = 0
    has_audit_or_validation: bool = False
    cross_family_in_degree: int = 0
    referenced_by_families: list[str] = Field(default_factory=list)
    size_normalized_centrality: float = 0.0
    excerpt: str = ""


class CorpusInventory(BaseModel):
    """Deterministic, token-equalized cartographic inventory of a physics research workspace."""

    workspace_root: str
    total_scanned_files: int = 0
    total_families: int = 0
    truncated_families: int = 0
    truncated_figure_files: list[str] = Field(default_factory=list)
    skipped_dirs: list[str] = Field(default_factory=list)
    lineage_counts: dict[str, int] = Field(default_factory=dict)
    families: list[CorpusFamily] = Field(default_factory=list)


class CorpusFamilyCoverage(BaseModel):
    """Mapping of one discovered corpus workstream family to Knowledge Graph claims referencing it."""

    family_id: str
    label: str
    lineage_hint: LineageHint
    claim_ids: list[str] = Field(default_factory=list)
    covered: bool = False


class GraphStructureAudit(BaseModel):
    """Big-picture priority balance, epistemic tension, connectivity, grounding, and coverage audit."""

    workspace_root: str
    total_claims: int = 0
    total_edges: int = 0
    priority_counts: dict[str, int] = Field(default_factory=dict)
    status_counts: dict[str, int] = Field(default_factory=dict)
    cluster_counts: dict[str, int] = Field(default_factory=dict)
    core_share: float = 0.0
    priority_inflation: bool = False
    missing_core_spine: bool = True
    core_spine_ids: list[str] = Field(default_factory=list)
    core_spine_connected: bool = False
    disconnected_core_ids: list[str] = Field(default_factory=list)
    core_subgraph_connected: bool = False
    core_subgraph_disconnected_ids: list[str] = Field(default_factory=list)
    has_dependency_cycle: bool = False
    cycle_nodes: list[str] = Field(default_factory=list)
    causal_cycle_ids: list[str] = Field(default_factory=list)
    section_cycle_labels: list[str] = Field(default_factory=list)
    spine_order_issues: list[str] = Field(default_factory=list)
    reversed_supersedes_edges: list[str] = Field(default_factory=list)
    unmarked_refuted_ids: list[str] = Field(default_factory=list)
    question_as_prerequisite_edges: list[str] = Field(default_factory=list)
    caveat_as_supports_edges: list[str] = Field(default_factory=list)
    priority_inversion_edges: list[str] = Field(default_factory=list)
    antiparallel_edge_pairs: list[str] = Field(default_factory=list)
    cluster_hygiene_issues: list[str] = Field(default_factory=list)
    stub_or_boilerplate_ids: list[str] = Field(default_factory=list)
    long_core_title_ids: list[str] = Field(default_factory=list)
    long_supporting_title_ids: list[str] = Field(default_factory=list)
    compound_title_ids: list[str] = Field(default_factory=list)
    meta_verb_title_ids: list[str] = Field(default_factory=list)
    verbose_edge_notes: list[str] = Field(default_factory=list)
    figure_source_without_image_ids: list[str] = Field(default_factory=list)
    figure_source_suggestions: dict[str, str] = Field(default_factory=dict)
    uncaptioned_figure_claim_ids: list[str] = Field(default_factory=list)
    duplicate_caption_claim_ids: list[str] = Field(default_factory=list)
    dense_numeric_statement_ids: list[str] = Field(default_factory=list)
    undefined_shorthand_claim_ids: list[str] = Field(default_factory=list)
    plot_lint_warnings: list[dict[str, Any]] = Field(default_factory=list)
    attached_figure_claim_count: int = 0
    unillustrated_workspace_figures: bool = False
    epistemic_tension_ids: list[str] = Field(default_factory=list)
    misprioritized_archived_ids: list[str] = Field(default_factory=list)
    archived_stale_ids: list[str] = Field(default_factory=list)
    archived_without_lineage_ids: list[str] = Field(default_factory=list)
    missing_rationale_ids: list[str] = Field(default_factory=list)
    ungrounded_claim_ids: list[str] = Field(default_factory=list)
    orphan_claim_ids: list[str] = Field(default_factory=list)
    grounding_rate: float = 0.0
    family_coverage_rate: float | None = None
    covered_families: list[str] = Field(default_factory=list)
    uncovered_families: list[str] = Field(default_factory=list)
    corpus_family_coverage: list[CorpusFamilyCoverage] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class LensSpec(BaseModel):
    """Plain-text YAML narrative lens stored at `lemmata/lenses/<id>.yaml`."""

    id: str
    title: str
    spine: list[str] = Field(default_factory=list)
    appendix: list[str] = Field(default_factory=list)
    deferred_clusters: list[dict[str, str]] = Field(default_factory=list)


class LensProjection(BaseModel):
    """Non-mutating classification of every claim in the graph under a chosen narrative lens."""

    lens_id: str
    title: str
    core: list[str] = Field(default_factory=list)
    supporting: list[str] = Field(default_factory=list)
    audit_blocked: list[str] = Field(default_factory=list)
    exploratory: list[str] = Field(default_factory=list)
    archived: list[str] = Field(default_factory=list)
    out_of_lens: list[str] = Field(default_factory=list)
    missing_ids: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Internal Structures for Corpus Scanning
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _SeriesMeta:
    base_slug: str
    display_label: str
    version: tuple[int, ...] | None
    is_supplementary: bool
    is_audit: bool
    is_obsolete_name: bool
    is_superseded_name: bool
    is_plan_or_skeleton: bool


@dataclass
class _ScannedFile:
    rel_posix: str
    abs_path: Path
    parts: tuple[str, ...]
    ext: str
    size_bytes: int
    series: _SeriesMeta
    is_compiled_pdf: bool
    is_figure: bool
    is_script: bool
    is_prose: bool


@dataclass
class _FamilyBucket:
    family_id: str
    label: str
    lineage_hint: LineageHint
    directory: str
    files: list[_ScannedFile] = field(default_factory=list)
    force_supplementary_only: bool = False


def _mark_supplementary(sf: _ScannedFile, *, extra_audit: bool = False) -> _ScannedFile:
    return replace(
        sf,
        series=replace(
            sf.series,
            is_supplementary=True,
            is_audit=sf.series.is_audit or extra_audit,
        ),
    )


# ---------------------------------------------------------------------------
# Pure Normalization & Excerpt Helpers
# ---------------------------------------------------------------------------


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "untitled"


def _human_label(text: str) -> str:
    cleaned = re.sub(r"[_-]+", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :-")
    return cleaned or "Untitled"


def _parse_version_tuple(raw: str) -> tuple[int, ...] | None:
    best: tuple[int, ...] | None = None
    for match in _VERSION_TOKEN_RE.finditer(raw):
        nums = tuple(int(p) for p in match.group(1).split("."))
        if best is None or nums > best:
            best = nums
    return best


def _normalize_series_name(raw: str) -> _SeriesMeta:
    """Strip supplementary prefixes, version suffixes, and draft qualifiers into a canonical series key."""
    original = raw.strip()
    work = original
    is_supp = False

    m_pre = _SUPP_PREFIX_RE.match(work)
    if m_pre:
        is_supp = True
        work = m_pre.group(1).strip()

    m_suf = _SUPP_SUFFIX_RE.match(work)
    if m_suf:
        is_supp = True
        work = m_suf.group(1).strip()

    is_audit = bool(_AUDIT_TOKEN_RE.search(original))
    is_obsolete = bool(_OBSOLETE_TOKEN_RE.search(original))
    is_superseded = bool(_SUPERSEDED_TOKEN_RE.search(original))
    is_plan = bool(_PLAN_TOKEN_RE.search(original))
    version = _parse_version_tuple(original)

    # Strip parenthetical tags, ISO dates, and explicit version markers
    stripped = _PAREN_TAG_RE.sub(" ", work)
    stripped = _ISO_DATE_RE.sub(" ", stripped)
    stripped = _VERSION_TOKEN_RE.sub(" ", stripped)

    raw_tokens = [t for t in re.split(r"[\s_:()\[\]\-]+", stripped) if t]
    # Peel trailing draft/plan/audit qualifiers ONLY while leaving at least one base token
    peeled = list(raw_tokens)
    while len(peeled) > 1 and peeled[-1].lower() in _TRAILING_QUALIFIERS:
        peeled.pop()

    # Also remove embedded standalone draft-plan words right before a stripped version (e.g. `foo skeleton v5 plan`)
    if len(peeled) > 1:
        non_qual = [t for t in peeled if t.lower() not in {"skeleton", "draft", "plan", "outline"}]
        if non_qual:
            peeled = non_qual

    base_text = " ".join(peeled).strip() if peeled else original
    return _SeriesMeta(
        base_slug=_slugify(base_text),
        display_label=_human_label(base_text),
        version=version,
        is_supplementary=is_supp,
        is_audit=is_audit,
        is_obsolete_name=is_obsolete,
        is_superseded_name=is_superseded,
        is_plan_or_skeleton=is_plan,
    )


def _classify_script_role(stem: str) -> str:
    tokens = {t.lower() for t in re.split(r"[^A-Za-z0-9]+", stem) if t}
    if tokens & _SCRIPT_VERIFY_TOKENS:
        return "verification"
    if tokens & _SCRIPT_PLOT_TOKENS:
        return "plotting"
    if tokens & _SCRIPT_SIM_TOKENS:
        return "simulation"
    return "general"


def _truncate_clean(text: str, max_chars: int) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 1:
        return cleaned[:max_chars]
    cut = max_chars - 1
    candidate = cleaned[:cut]
    if cut < len(cleaned) and not cleaned[cut].isspace() and " " in candidate:
        head, _ = candidate.rsplit(" ", 1)
        if head.strip():
            candidate = head
    return candidate.rstrip(" ,;:-") + "…"


def _clean_latex_snippet(raw: str) -> str:
    text = re.sub(r"(?<!\\)%[^\n]*", " ", raw)
    text = re.sub(r"\\label\{[^{}]*\}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _read_bounded_text(path: Path, max_bytes: int) -> str:
    try:
        with path.open("rb") as fh:
            raw = fh.read(max_bytes)
        return raw.decode("utf-8", errors="ignore")
    except OSError:
        return ""


def _extract_file_signals(path: Path, ext: str) -> list[str]:
    """Extract high-signal headings, theorem/lemma statements, docstrings, and audit verdicts."""
    snippets: list[str] = []

    if ext == ".tex":
        text = _read_bounded_text(path, _MAX_EXCERPT_READ_BYTES)
        if not text:
            return []
        m_title = _TEX_TITLE_RE.search(text)
        if m_title:
            snippets.append(f"Title: {_clean_latex_snippet(m_title.group(1))}")
        sections = [_clean_latex_snippet(m.group(1)) for m in _TEX_SECTION_RE.finditer(text)]
        if sections:
            snippets.append("Sections: " + "; ".join(sections[:5]))
        for m_env in _TEX_ENV_RE.finditer(text):
            env_name = m_env.group(1).capitalize()
            opt_title = f" ({_clean_latex_snippet(m_env.group(2))})" if m_env.group(2) else ""
            body = _clean_latex_snippet(m_env.group(3))
            if body:
                snippets.append(f"{env_name}{opt_title}: {_truncate_clean(body, 180)}")
            if len(snippets) >= 6:
                break
        for line in text.splitlines():
            clean_ln = _clean_latex_snippet(line)
            if len(clean_ln) >= 20 and _VERDICT_LINE_RE.search(clean_ln):
                snippets.append(_truncate_clean(clean_ln, 160))
                if len(snippets) >= 8:
                    break
        return snippets

    if ext in {".md", ".txt"}:
        text = _read_bounded_text(path, _MAX_EXCERPT_READ_BYTES)
        if not text:
            return []
        headings = [m.group(2).strip() for m in _MD_HEADING_RE.finditer(text)]
        if headings:
            snippets.append("Headings: " + "; ".join(headings[:6]))
        for line in text.splitlines():
            stripped = re.sub(r"^[#>*\-\s]+", "", line).strip()
            if len(stripped) >= 16 and _VERDICT_LINE_RE.search(stripped):
                snippets.append(_truncate_clean(stripped, 170))
                if len(snippets) >= 6:
                    break
        if len(snippets) < 2:
            for line in text.splitlines():
                stripped = re.sub(r"^[#>*\-\s]+", "", line).strip()
                if len(stripped) >= 25 and not stripped.startswith("---"):
                    snippets.append(_truncate_clean(stripped, 180))
                    if len(snippets) >= 3:
                        break
        return snippets

    if ext == ".py":
        text = _read_bounded_text(path, _MAX_EXCERPT_READ_BYTES)
        if not text:
            return []
        try:
            tree = ast.parse(text)
            mod_doc = ast.get_docstring(tree)
            if mod_doc:
                snippets.append(_truncate_clean(mod_doc.splitlines()[0], 180))
            defs: list[str] = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if node.name.startswith("_"):
                        continue
                    doc = ast.get_docstring(node)
                    if doc:
                        defs.append(f"{node.name}: {_truncate_clean(doc.splitlines()[0], 80)}")
                    else:
                        defs.append(node.name)
                    if len(defs) >= 5:
                        break
            if defs:
                snippets.append("Defs: " + "; ".join(defs))
        except SyntaxError:
            for line in text.splitlines()[:10]:
                stripped = line.lstrip("# ").strip()
                if len(stripped) >= 15:
                    snippets.append(_truncate_clean(stripped, 160))
                    break
        return snippets

    if ext == ".ipynb":
        text = _read_bounded_text(path, _MAX_IPYNB_BYTES)
        if not text:
            return []
        try:
            nb = json.loads(text)
        except json.JSONDecodeError:
            return []
        cells = nb.get("cells") if isinstance(nb, dict) else None
        if not isinstance(cells, list):
            return []
        for cell in cells:
            if not isinstance(cell, dict):
                continue
            ctype = cell.get("cell_type")
            src = cell.get("source")
            joined = "".join(src) if isinstance(src, list) else (str(src) if src else "")
            if ctype == "markdown" and joined.strip():
                for line in joined.splitlines():
                    stripped = re.sub(r"^[#>*\-\s]+", "", line).strip()
                    if len(stripped) >= 10:
                        snippets.append(_truncate_clean(stripped, 150))
                        break
            if len(snippets) >= 5:
                break
        return snippets

    return snippets


def _build_equalized_excerpt(
    canonical_files: list[_ScannedFile],
    supporting_files: list[_ScannedFile],
    *,
    max_chars: int,
    lineage_hint: LineageHint = "active_note",
) -> str:
    """Build a strictly bounded (`<= max_chars`) high-signal excerpt for one corpus family."""
    ordered_targets: list[_ScannedFile] = []
    seen_paths: set[str] = set()
    canon_cap = _canonical_file_cap(lineage_hint)

    for sf in canonical_files[:canon_cap]:
        if sf.rel_posix not in seen_paths and (sf.is_prose or sf.is_script):
            seen_paths.add(sf.rel_posix)
            ordered_targets.append(sf)

    # Always pull up to 3 audit/validation supporting files so verdicts surface clearly
    audit_added = 0
    for sf in supporting_files:
        if sf.series.is_audit and sf.rel_posix not in seen_paths and (sf.is_prose or sf.is_script):
            seen_paths.add(sf.rel_posix)
            ordered_targets.append(sf)
            audit_added += 1
            if audit_added >= 3:
                break

    if not ordered_targets:
        for sf in supporting_files[:2]:
            if sf.rel_posix not in seen_paths and (sf.is_prose or sf.is_script):
                seen_paths.add(sf.rel_posix)
                ordered_targets.append(sf)

    per_file_snippets: list[list[str]] = [
        _extract_file_signals(sf.abs_path, sf.ext) for sf in ordered_targets
    ]
    snippets: list[str] = []
    seen_norm: set[str] = set()
    max_depth = max((len(s) for s in per_file_snippets), default=0)
    for depth in range(max_depth):
        for file_snips in per_file_snippets:
            if depth >= len(file_snips):
                continue
            snip = file_snips[depth]
            norm = snip.lower()
            if norm not in seen_norm:
                seen_norm.add(norm)
                snippets.append(snip)

    if not snippets:
        names = [Path(sf.rel_posix).name for sf in (*canonical_files, *supporting_files)[:6]]
        return _truncate_clean("Files: " + ", ".join(names), max_chars) if names else ""

    joined = " | ".join(snippets)
    return _truncate_clean(joined, max_chars)


def _select_canonical_and_superseded(
    files: list[_ScannedFile],
    lineage_hint: LineageHint,
) -> tuple[list[_ScannedFile], list[_ScannedFile], list[_ScannedFile]]:
    """Partition a family's files into `(canonical, supporting, superseded)`."""
    cap = _canonical_file_cap(lineage_hint)

    if lineage_hint == "figure_bundle":
        ordered = sorted(files, key=lambda f: f.rel_posix)
        return ordered[:cap], ordered[cap:], []

    if lineage_hint == "verification_script":
        scripts = sorted((f for f in files if f.is_script), key=lambda f: f.rel_posix)
        others = sorted((f for f in files if not f.is_script), key=lambda f: f.rel_posix)
        # Collapse versioned scripts by series slug
        by_series: dict[str, list[_ScannedFile]] = defaultdict(list)
        for sf in scripts:
            by_series[sf.series.base_slug].append(sf)
        canon: list[_ScannedFile] = []
        script_superseded: list[_ScannedFile] = []
        for group in by_series.values():
            has_version = any(f.series.version is not None for f in group)
            if len(group) > 1 and has_version:
                ranked = sorted(
                    group,
                    key=lambda f: (f.series.version or (0,), f.rel_posix),
                    reverse=True,
                )
                canon.append(ranked[0])
                script_superseded.extend(ranked[1:])
            else:
                canon.extend(group)
        sorted_canon = sorted(canon, key=lambda f: f.rel_posix)
        return (
            sorted_canon[:cap],
            sorted([*others, *sorted_canon[cap:]], key=lambda f: f.rel_posix),
            sorted(script_superseded, key=lambda f: f.rel_posix),
        )

    prose_main: list[_ScannedFile] = []
    prose_audit: list[_ScannedFile] = []
    supporting: list[_ScannedFile] = []

    for sf in files:
        if sf.is_figure or sf.is_compiled_pdf or sf.is_script or sf.series.is_supplementary:
            supporting.append(sf)
        elif sf.is_prose:
            if sf.series.is_audit:
                prose_audit.append(sf)
            else:
                prose_main.append(sf)
        else:
            supporting.append(sf)

    # If a family only has audit prose notes (no non-audit prose), promote audit notes to primary
    if not prose_main and prose_audit:
        prose_main = prose_audit
        prose_audit = []

    canonical: list[_ScannedFile] = []
    superseded: list[_ScannedFile] = []

    # Group primary prose notes by normalized base_slug so distinct notes in one folder coexist
    # while versioned drafts of the same series collapse cleanly.
    by_slug: dict[str, list[_ScannedFile]] = defaultdict(list)
    for sf in prose_main:
        by_slug[sf.series.base_slug].append(sf)

    for group in by_slug.values():
        has_version = any(f.series.version is not None for f in group)
        if len(group) == 1 or not has_version:
            canonical.extend(group)
            continue

        # Rank newest version first; tie-break `.tex` ahead of `.md`/`.txt`, then path.
        def _rank_key(sf: _ScannedFile) -> tuple[tuple[int, ...], int, int, str]:
            ver = sf.series.version or (0,)
            ext_rank = 2 if sf.ext == ".tex" else (1 if sf.ext == ".md" else 0)
            non_plan_rank = 0 if sf.series.is_plan_or_skeleton else 1
            return (ver, ext_rank, non_plan_rank, sf.rel_posix)

        ranked = sorted(group, key=_rank_key, reverse=True)
        top = ranked[0]
        kept: list[_ScannedFile] = [top]

        # If highest-versioned file is a `.md` plan/skeleton while an earlier `.tex` note exists,
        # keep the highest-versioned `.tex` alongside the plan so the main LaTeX draft stays visible.
        if top.ext != ".tex":
            tex_candidates = [f for f in ranked[1:] if f.ext == ".tex"]
            if tex_candidates:
                kept.append(tex_candidates[0])

        kept_paths = {f.rel_posix for f in kept}
        canonical.extend(kept)
        superseded.extend(f for f in ranked if f.rel_posix not in kept_paths)

    # Collapse versioned audit notes in `prose_audit` so latest goes to supporting, older to superseded
    if prose_audit:
        audit_by_slug: dict[str, list[_ScannedFile]] = defaultdict(list)
        for sf in prose_audit:
            audit_by_slug[sf.series.base_slug].append(sf)
        for group in audit_by_slug.values():
            if len(group) > 1 and any(f.series.version is not None for f in group):
                ranked = sorted(
                    group,
                    key=lambda f: (f.series.version or (0,), f.rel_posix),
                    reverse=True,
                )
                supporting.append(ranked[0])
                superseded.extend(ranked[1:])
            else:
                supporting.extend(group)

    # If there were no prose notes at all (e.g., folder with only scripts/supp), promote top supporting
    if not canonical and supporting:
        supporting.sort(key=lambda f: f.rel_posix)
        canonical = supporting[:2]
        supporting = supporting[2:]

    sorted_canonical = sorted(
        canonical,
        key=lambda f: (
            f.rel_posix.count("/"),
            1 if f.series.is_plan_or_skeleton else 0,
            1 if f.series.version is not None else 0,
            f.rel_posix,
        ),
    )
    if len(sorted_canonical) > cap:
        supporting.extend(sorted_canonical[cap:])
        sorted_canonical = sorted_canonical[:cap]

    return (
        sorted_canonical,
        sorted(supporting, key=lambda f: f.rel_posix),
        sorted(superseded, key=lambda f: f.rel_posix),
    )


# ---------------------------------------------------------------------------
# 1. Token-Equalized Corpus Cartographer
# ---------------------------------------------------------------------------


def _select_renderable_figure_files(files: Sequence[_ScannedFile]) -> list[str]:
    """Return deduplicated, priority-sorted renderable figure paths (images + standalone TeX/TikZ)."""
    best_by_key: dict[tuple[str, str], _ScannedFile] = {}
    for sf in files:
        is_renderable = sf.ext in _RENDERABLE_IMAGE_SUFFIXES or (
            sf.ext == ".tex" and is_standalone_tex_figure(sf.abs_path)
        )
        if not is_renderable:
            continue
        p = Path(sf.rel_posix)
        parent_parts = tuple(part.lower() for part in p.parts[:-1] if part not in _FIGURE_BUILD_DIRS)
        key = ("/".join(parent_parts), p.stem.lower())
        prev = best_by_key.get(key)
        if prev is None or _IMAGE_EXT_PREFERENCE.get(sf.ext, 9) < _IMAGE_EXT_PREFERENCE.get(prev.ext, 9):
            best_by_key[key] = sf

    ordered = sorted(
        best_by_key.values(),
        key=lambda sf: (
            1 if _FIGURE_DRAFT_RE.search(sf.rel_posix) else 0,
            0 if any(part.lower() in _FIGURE_OUTPUT_DIRS for part in sf.parts[:-1]) else 1,
            sf.rel_posix.count("/"),
            sf.rel_posix,
        ),
    )
    return [sf.rel_posix for sf in ordered]


def _scan_latex_build_figure_images(
    build_dir: Path,
    root: Path,
    *,
    in_figure_subtree: bool,
    sibling_tex_stems: set[str],
) -> list[tuple[Path, str, int]]:
    """Collect compiled renderable image outputs (`.png`/`.svg`/etc.) 1 level inside `.latex-out/`."""
    found: list[tuple[Path, str, int]] = []
    try:
        entries = sorted(build_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return found
    for entry in entries:
        if entry.name.startswith(".") or entry.is_symlink() or not entry.is_file():
            continue
        ext = entry.suffix.lower()
        if ext not in _RENDERABLE_IMAGE_SUFFIXES:
            continue
        if not in_figure_subtree and entry.stem.lower() not in sibling_tex_stems:
            continue
        try:
            size_bytes = entry.stat().st_size
        except OSError:
            continue
        found.append((entry, entry.relative_to(root).as_posix(), size_bytes))
    return found


def scan_research_corpus(
    workspace_root: Path | str,
    *,
    max_families: int = 40,
    excerpt_chars_per_family: int = 600,
) -> CorpusInventory:
    """Scan a research workspace into version-collapsed, token-equalized workstream families."""
    if max_families < 1:
        raise ValueError(f"max_families must be >= 1, got {max_families}")
    if excerpt_chars_per_family < 40:
        raise ValueError(
            f"excerpt_chars_per_family must be >= 40, got {excerpt_chars_per_family}"
        )

    root = Path(workspace_root).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Workspace directory does not exist: {root}")

    skipped_dirs_seen: set[str] = set()
    raw_paths: list[tuple[Path, str, int]] = []
    tex_stems_by_dir: dict[str, set[str]] = defaultdict(set)

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        curr_dir = Path(dirpath)
        rel_dir = curr_dir.relative_to(root)
        rel_dir_parts = rel_dir.parts
        in_figure_subtree = any(part.lower() in _FIGURE_DIRS for part in rel_dir_parts)
        curr_tex_stems = {
            Path(fn).stem.lower()
            for fn in filenames
            if not fn.startswith(".") and Path(fn).suffix.lower() == ".tex"
        }

        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            # Skip hidden/build/Lemmata-state directories; still harvest compiled figure images
            # (`.png`/`.svg`, never `.tex`/`.pdf`/build clutter) from direct `.latex-out/` dirs.
            if d in _SKIP_DIRS or d.startswith(".") or is_third_party_python_dir(curr_dir / d):
                skipped_dirs_seen.add(d)
                if d in _FIGURE_BUILD_DIRS and (in_figure_subtree or curr_tex_stems):
                    raw_paths.extend(
                        _scan_latex_build_figure_images(
                            curr_dir / d,
                            root,
                            in_figure_subtree=in_figure_subtree,
                            sibling_tex_stems=curr_tex_stems,
                        )
                    )
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            if fname.startswith("."):
                continue
            ext = Path(fname).suffix.lower()
            if ext not in _SCANNED_SUFFIXES:
                continue
            full_path = curr_dir / fname
            if full_path.is_symlink():
                continue
            try:
                size_bytes = full_path.stat().st_size
            except OSError:
                continue
            rel_posix = full_path.relative_to(root).as_posix()
            raw_paths.append((full_path, rel_posix, size_bytes))
            if ext == ".tex":
                dir_key = rel_dir.as_posix() if rel_dir_parts else ""
                tex_stems_by_dir[dir_key].add(Path(fname).stem.lower())

    # Build `_ScannedFile` records
    scanned_files: list[_ScannedFile] = []
    for full_path, rel_posix, size_bytes in raw_paths:
        rel_obj = Path(rel_posix)
        parts = rel_obj.parts
        ext = rel_obj.suffix.lower()
        dir_key = rel_obj.parent.as_posix() if len(parts) > 1 else ""
        is_compiled_pdf = (
            ext == ".pdf" and rel_obj.stem.lower() in tex_stems_by_dir.get(dir_key, set())
        )
        is_figure = ext in _FIGURE_SUFFIXES and not is_compiled_pdf
        is_script = ext in _SCRIPT_SUFFIXES
        is_prose = ext in _PROSE_SUFFIXES
        series = _normalize_series_name(rel_obj.stem)
        scanned_files.append(
            _ScannedFile(
                rel_posix=rel_posix,
                abs_path=full_path,
                parts=parts,
                ext=ext,
                size_bytes=size_bytes,
                series=series,
                is_compiled_pdf=is_compiled_pdf,
                is_figure=is_figure,
                is_script=is_script,
                is_prose=is_prose,
            )
        )

    # Group files into workstream family buckets
    buckets: dict[str, _FamilyBucket] = {}

    def _add_to_bucket(
        fid: str,
        *,
        label: str,
        lineage: LineageHint,
        directory: str,
        sf: _ScannedFile,
    ) -> None:
        bucket = buckets.get(fid)
        if bucket is None:
            bucket = _FamilyBucket(
                family_id=fid,
                label=label,
                lineage_hint=lineage,
                directory=directory,
            )
            buckets[fid] = bucket
        bucket.files.append(sf)

    loose_root_figures: list[_ScannedFile] = []

    for sf in scanned_files:
        parts = tuple(p for p in sf.parts if p not in _FIGURE_BUILD_DIRS) or sf.parts
        if len(parts) == 1:
            if sf.is_script:
                role = _classify_script_role(Path(sf.rel_posix).stem)
                _add_to_bucket(
                    f"scripts/{role}",
                    label=f"Scripts ({role})",
                    lineage="verification_script",
                    directory="",
                    sf=sf,
                )
            elif sf.is_figure:
                loose_root_figures.append(sf)
            else:
                fid = sf.series.base_slug
                lineage: LineageHint = "active_note"
                if sf.series.is_obsolete_name:
                    lineage = "obsolete_draft"
                elif sf.series.is_superseded_name:
                    lineage = "superseded_draft"
                _add_to_bucket(
                    fid,
                    label=sf.series.display_label,
                    lineage=lineage,
                    directory="",
                    sf=sf,
                )
            continue

        top_raw = parts[0]
        top_low = top_raw.lower()

        routed = False
        for dir_set, prefix, title_prefix, dir_lineage in _LINEAGE_DIR_RULES:
            if top_low not in dir_set:
                continue
            if len(parts) >= 3:
                sub_meta = _normalize_series_name(parts[1])
                _add_to_bucket(
                    f"{prefix}/{sub_meta.base_slug}",
                    label=f"{title_prefix}: {sub_meta.display_label}",
                    lineage=dir_lineage,
                    directory=f"{top_raw}/{parts[1]}",
                    sf=sf,
                )
            else:
                _add_to_bucket(
                    f"{prefix}/{sf.series.base_slug}",
                    label=f"{title_prefix}: {sf.series.display_label}",
                    lineage=dir_lineage,
                    directory=top_raw,
                    sf=sf,
                )
            routed = True
            break
        if routed:
            continue

        for dir_set, prefix, title_prefix in _SCRIPT_DIR_RULES:
            if top_low not in dir_set:
                continue
            if len(parts) >= 3:
                sub_meta = _normalize_series_name(parts[1])
                fid = f"{prefix}/{sub_meta.base_slug}"
                label = f"{title_prefix}: {sub_meta.display_label}"
                directory = f"{top_raw}/{parts[1]}"
            else:
                role = _classify_script_role(Path(sf.rel_posix).stem)
                fid = f"{prefix}/{role}"
                label = f"{title_prefix} ({role})"
                directory = top_raw
            _add_to_bucket(
                fid,
                label=label,
                lineage="verification_script",
                directory=directory,
                sf=sf,
            )
            routed = True
            break
        if routed:
            continue

        if top_low in _FIGURE_DIRS:
            if len(parts) >= 3:
                sub_meta = _normalize_series_name(parts[1])
                fid = f"figures/{sub_meta.base_slug}"
                label = f"Figures: {sub_meta.display_label}"
                directory = f"{top_raw}/{parts[1]}"
            else:
                fid = f"figures/{_slugify(top_raw)}"
                label = f"Figures: {_human_label(top_raw)}"
                directory = top_raw
            _add_to_bucket(
                fid,
                label=label,
                lineage="figure_bundle",
                directory=directory,
                sf=sf,
            )
            continue

        if top_low in _NOTE_CONTAINER_DIRS:
            if len(parts) >= 3:
                sub_meta = _normalize_series_name(parts[1])
                fid = f"{_slugify(top_raw)}/{sub_meta.base_slug}"
                dir_str = f"{top_raw}/{parts[1]}"
                label = sub_meta.display_label
                is_container_supp = sub_meta.is_supplementary
            else:
                fid = f"{_slugify(top_raw)}/{sf.series.base_slug}"
                dir_str = top_raw
                label = sf.series.display_label
                is_container_supp = sf.series.is_supplementary
            if is_container_supp:
                sf = _mark_supplementary(sf)
            _add_to_bucket(
                fid,
                label=label,
                lineage="active_note",
                directory=dir_str,
                sf=sf,
            )
            continue

        # General top-level directory (including `Supplementary materials: foo v3/`!)
        dir_meta = _normalize_series_name(top_raw)
        fid = dir_meta.base_slug
        lineage = "active_note"
        if dir_meta.is_obsolete_name:
            lineage = "obsolete_draft"
        elif dir_meta.is_superseded_name:
            lineage = "superseded_draft"

        if dir_meta.is_supplementary:
            sf = _mark_supplementary(sf, extra_audit=dir_meta.is_audit)

        _add_to_bucket(
            fid,
            label=dir_meta.display_label,
            lineage=lineage,
            directory="" if dir_meta.is_supplementary and fid in buckets else top_raw,
            sf=sf,
        )

    # Attach loose root figures to matching note family if stem shares prefix, else `figures/root`
    for fig in loose_root_figures:
        matched_fid: str | None = None
        if fig.series.base_slug in buckets:
            matched_fid = fig.series.base_slug
        else:
            for fid in sorted(buckets.keys()):
                if "/" not in fid and (
                    fig.series.base_slug.startswith(fid + "-")
                    or fig.series.base_slug == fid
                ):
                    matched_fid = fid
                    break
        if matched_fid is not None:
            buckets[matched_fid].files.append(fig)
        else:
            _add_to_bucket(
                "figures/root",
                label="Root Figures",
                lineage="figure_bundle",
                directory="",
                sf=fig,
            )

    # Refine lineage_hint for buckets containing exclusively scripts or exclusively figures
    for bucket in buckets.values():
        has_prose = any(f.is_prose for f in bucket.files)
        has_script = any(f.is_script for f in bucket.files)
        has_fig = any(f.is_figure for f in bucket.files)
        if not has_prose and not has_script and has_fig:
            bucket.lineage_hint = "figure_bundle"
        elif not has_prose and has_script and bucket.lineage_hint == "active_note":
            bucket.lineage_hint = "verification_script"

    # Merge standalone `supp-*` buckets into the unique parent family that `\input`s or links them
    supp_only_fids = [
        fid
        for fid, b in buckets.items()
        if b.files and all(f.series.is_supplementary for f in b.files)
    ]
    if supp_only_fids:
        supp_file_to_fid: dict[str, str] = {}
        for sfid in supp_only_fids:
            for sf in buckets[sfid].files:
                supp_file_to_fid[sf.rel_posix.lower()] = sfid
                supp_file_to_fid[Path(sf.rel_posix).name.lower()] = sfid
                supp_file_to_fid[Path(sf.rel_posix).stem.lower()] = sfid

        supp_referrers: dict[str, set[str]] = defaultdict(set)
        for fid, bucket in buckets.items():
            if fid in supp_only_fids:
                continue
            for sf in bucket.files:
                if not sf.is_prose:
                    continue
                txt = _read_bounded_text(sf.abs_path, _MAX_SCAN_BYTES)
                if not txt:
                    continue
                for inc in (*_TEX_INPUT_RE.findall(txt), *_MD_LINK_RE.findall(txt)):
                    inc_norm = inc.strip().replace("\\", "/").lstrip("./").lower()
                    for cand in (inc_norm, Path(inc_norm).name, Path(inc_norm).stem):
                        owner_sfid = supp_file_to_fid.get(cand)
                        if owner_sfid is not None:
                            supp_referrers[owner_sfid].add(fid)

        for sfid in supp_only_fids:
            refs = supp_referrers.get(sfid, set())
            if len(refs) == 1:
                parent_fid = next(iter(refs))
                buckets[parent_fid].files.extend(buckets[sfid].files)
                del buckets[sfid]

    # Cross-family reference graph (labels, filenames, \input, markdown links, distinctive stems)
    label_owners: dict[str, set[str]] = defaultdict(set)
    file_owners: dict[str, set[str]] = defaultdict(set)
    stem_owners: dict[str, set[str]] = defaultdict(set)
    family_texts: dict[str, str] = {}

    for fid, bucket in buckets.items():
        canon_tmp, supp_tmp, _ = _select_canonical_and_superseded(bucket.files, bucket.lineage_hint)
        text_chunks: list[str] = []

        # Register filenames and candidate distinctive stems owned by this family
        for sf in bucket.files:
            rel_low = sf.rel_posix.lower()
            name_low = Path(sf.rel_posix).name.lower()
            file_owners[rel_low].add(fid)
            file_owners[name_low].add(fid)
            raw_stem = Path(sf.rel_posix).stem.lower()
            for cand_stem in (raw_stem, sf.series.base_slug):
                if (
                    cand_stem
                    and cand_stem not in _GENERIC_STEMS
                    and (len(cand_stem) >= 5 or (len(cand_stem) >= 4 and ("_" in cand_stem or "-" in cand_stem)))
                ):
                    stem_owners[cand_stem].add(fid)

        fid_tail = fid.split("/")[-1]
        if fid_tail and fid_tail not in _GENERIC_STEMS and len(fid_tail) >= 5:
            stem_owners[fid_tail].add(fid)

        # Scan canonical + supporting text/script files (cap per family so 500+ files stay < 1 s)
        scan_files = [f for f in (*canon_tmp, *supp_tmp) if f.is_prose or f.is_script][:16]
        for sf in scan_files:
            txt = _read_bounded_text(sf.abs_path, _MAX_SCAN_BYTES)
            if not txt:
                continue
            text_chunks.append(txt)
            if sf.ext == ".tex":
                for lbl in _TEX_LABEL_RE.findall(txt):
                    label_owners[lbl].add(fid)

        family_texts[fid] = "\n".join(text_chunks)

    # Keep only unique distinctive stems to avoid ambiguous false positives
    unique_stems: dict[str, str] = {
        stem: next(iter(owners))
        for stem, owners in stem_owners.items()
        if len(owners) == 1
    }
    stem_pattern: re.Pattern[str] | None = None
    if unique_stems:
        # Match hyphen/underscore interchangeable stems cleanly
        sorted_stems = sorted(unique_stems.keys(), key=len, reverse=True)
        escaped = [re.escape(s).replace(r"\-", r"[-_\s]").replace(r"\_", r"[-_\s]") for s in sorted_stems]
        # Map normalized lookup key -> owner
        norm_stem_to_owner = {re.sub(r"[-_\s]+", "-", s): owner for s, owner in unique_stems.items()}
        stem_pattern = re.compile(
            r"(?<![A-Za-z0-9])(?:" + "|".join(escaped) + r")(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
    else:
        norm_stem_to_owner = {}

    referenced_by: dict[str, set[str]] = defaultdict(set)
    for src_fid, text in family_texts.items():
        if not text:
            continue
        targets: set[str] = set()

        for ref_key in _TEX_REF_RE.findall(text):
            targets.update(label_owners.get(ref_key, ()))

        for inc in _TEX_INPUT_RE.findall(text):
            inc_norm = inc.strip().replace("\\", "/").lstrip("./").lower()
            inc_name = Path(inc_norm).name
            targets.update(file_owners.get(inc_norm, ()))
            targets.update(file_owners.get(inc_name, ()))
            if "." not in inc_name:
                targets.update(file_owners.get(f"{inc_norm}.tex", ()))
                targets.update(file_owners.get(f"{inc_name}.tex", ()))

        for link in _MD_LINK_RE.findall(text):
            lk_norm = link.strip().replace("\\", "/").lstrip("./").lower()
            targets.update(file_owners.get(lk_norm, ()))
            targets.update(file_owners.get(Path(lk_norm).name, ()))

        for fmention in _FILE_MENTION_RE.findall(text):
            fm_norm = fmention.strip().replace("\\", "/").lstrip("./").lower()
            targets.update(file_owners.get(fm_norm, ()))
            targets.update(file_owners.get(Path(fm_norm).name, ()))

        for imp in _PY_IMPORT_RE.findall(text):
            mod_leaf = imp.split(".")[-1].lower()
            targets.update(file_owners.get(f"{mod_leaf}.py", ()))

        if stem_pattern is not None:
            for match in stem_pattern.findall(text):
                norm_m = re.sub(r"[-_\s]+", "-", match.lower())
                owner = norm_stem_to_owner.get(norm_m)
                if owner is not None:
                    targets.add(owner)

        targets.discard(src_fid)
        for tgt_fid in targets:
            referenced_by[tgt_fid].add(src_fid)

    # Assemble final `CorpusFamily` entries
    all_families: list[CorpusFamily] = []
    for fid, bucket in buckets.items():
        canon_files, supp_files, sup_files = _select_canonical_and_superseded(
            bucket.files, bucket.lineage_hint
        )
        total_bytes = sum(f.size_bytes for f in bucket.files)
        total_kb = round(total_bytes / 1024.0, 2)
        figure_count = sum(1 for f in bucket.files if f.is_figure)
        figure_files = _select_renderable_figure_files(bucket.files)
        script_count = sum(1 for f in bucket.files if f.is_script)
        has_audit = any(
            f.series.is_audit or bool(_AUDIT_TOKEN_RE.search(f.rel_posix))
            for f in bucket.files
        )
        ref_by = sorted(referenced_by.get(fid, ()))
        in_degree = len(ref_by)
        centrality = round(
            (
                1.0
                + in_degree
                + (1.5 if has_audit else 0.0)
                + min(2.0, 0.5 * script_count)
            )
            / max(1.0, math.log2(max(2.0, total_kb))),
            3,
        )
        excerpt = _build_equalized_excerpt(
            canon_files,
            supp_files,
            max_chars=excerpt_chars_per_family,
            lineage_hint=bucket.lineage_hint,
        )
        all_families.append(
            CorpusFamily(
                family_id=fid,
                label=bucket.label,
                lineage_hint=bucket.lineage_hint,
                directory=bucket.directory,
                canonical_files=[f.rel_posix for f in canon_files],
                supporting_files=[f.rel_posix for f in supp_files],
                superseded_files=[f.rel_posix for f in sup_files],
                superseded_version_count=len(sup_files),
                total_files=len(bucket.files),
                total_kb=total_kb,
                figure_count=figure_count,
                figure_files=figure_files,
                script_count=script_count,
                has_audit_or_validation=has_audit,
                cross_family_in_degree=in_degree,
                referenced_by_families=ref_by,
                size_normalized_centrality=centrality,
                excerpt=excerpt,
            )
        )

    all_families.sort(
        key=lambda f: (
            _LINEAGE_TIER.get(f.lineage_hint, 99),
            -f.size_normalized_centrality,
            f.family_id,
        )
    )

    lineage_counts: dict[str, int] = {}
    for fam in all_families:
        lineage_counts[fam.lineage_hint] = lineage_counts.get(fam.lineage_hint, 0) + 1

    shown = all_families[:max_families]
    truncated = max(0, len(all_families) - len(shown))
    truncated_figure_files: list[str] = []
    if truncated > 0:
        seen_trunc_figs: set[str] = set()
        for fam in all_families[max_families:]:
            for fpath in fam.figure_files:
                if fpath not in seen_trunc_figs:
                    seen_trunc_figs.add(fpath)
                    truncated_figure_files.append(fpath)
                    if len(truncated_figure_files) >= 24:
                        break
            if len(truncated_figure_files) >= 24:
                break

    return CorpusInventory(
        workspace_root=str(root),
        total_scanned_files=len(scanned_files),
        total_families=len(all_families),
        truncated_families=truncated,
        truncated_figure_files=truncated_figure_files,
        skipped_dirs=sorted(skipped_dirs_seen),
        lineage_counts=lineage_counts,
        families=shown,
    )


# ---------------------------------------------------------------------------
# 2. Big-Picture Priority, Epistemic Tension & Structural Audit
# ---------------------------------------------------------------------------


def _tarjan_cycle_nodes(
    node_ids: set[str],
    adj: dict[str, list[str]],
    self_loops: set[str],
) -> list[str]:
    """Return sorted node IDs participating in any directed cycle or self-loop (Tarjan SCC)."""
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycle_members: set[str] = set(self_loops)

    def _strongconnect(v: str) -> None:
        nonlocal index
        indices[v] = index
        lowlink[v] = index
        index += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, ()):
            if w not in indices:
                _strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])

        if lowlink[v] == indices[v]:
            scc: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                scc.append(w)
                if w == v:
                    break
            if len(scc) >= 2:
                cycle_members.update(scc)

    for nid in sorted(node_ids):
        if nid not in indices:
            _strongconnect(nid)

    return sorted(cycle_members)


def _find_cycle_nodes(
    node_ids: set[str],
    edges: list[KnowledgeEdge],
) -> list[str]:
    """Return sorted IDs participating in any directed dependency cycle (Tarjan SCC)."""
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    self_loops: set[str] = set()
    for edge in edges:
        if edge.kind not in _DEPENDENCY_CYCLE_EDGE_KINDS:
            continue
        if edge.source in node_ids and edge.target in node_ids:
            if edge.source == edge.target:
                self_loops.add(edge.source)
            else:
                adj[edge.source].append(edge.target)
    return _tarjan_cycle_nodes(node_ids, adj, self_loops)


def _find_causal_cycle_nodes(
    node_ids: set[str],
    edges: list[KnowledgeEdge],
) -> list[str]:
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    self_loops: set[str] = set()
    for edge in edges:
        if edge.source not in node_ids or edge.target not in node_ids:
            continue
        if edge.kind in _CAUSAL_BACKWARD_EDGE_KINDS:
            u, v = edge.target, edge.source
        elif edge.kind in _FORWARD_CAUSAL_EDGE_KINDS:
            u, v = edge.source, edge.target
        else:
            continue
        if u == v:
            self_loops.add(u)
        else:
            adj[u].append(v)
    return _tarjan_cycle_nodes(node_ids, adj, self_loops)


def section_slug_for_node(node: ClaimNode) -> tuple[str, str] | None:
    """Return `(section_slug, display_label)` for an active non-question claim, else `None`."""
    if node.priority == ClaimPriority.ARCHIVED or node.kind == ClaimKind.QUESTION:
        return None
    topic = node.cluster or (node.tags[0] if node.tags else "")
    label = topic.strip() or "General"
    section = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "general"
    return section, label


def _find_section_cycle_labels(
    nodes: list[ClaimNode],
    edges: list[KnowledgeEdge],
) -> list[str]:
    """Find inter-section causal cycles across active non-question claims."""
    sections_by_claim: dict[str, str] = {}
    labels_by_section: dict[str, str] = {}
    for node in nodes:
        sec_info = section_slug_for_node(node)
        if sec_info is None:
            continue
        section, label = sec_info
        sections_by_claim[node.id] = section
        labels_by_section.setdefault(section, label)

    adj: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        source = sections_by_claim.get(edge.source)
        target = sections_by_claim.get(edge.target)
        if source is None or target is None or source == target:
            continue
        if edge.kind in _SECTION_BACKWARD_EDGE_KINDS:
            adj[target].append(source)
        elif edge.kind in _FORWARD_CAUSAL_EDGE_KINDS:
            adj[source].append(target)

    cycles = _tarjan_cycle_nodes(set(labels_by_section), adj, set())
    return [labels_by_section[section] for section in cycles]


def _section_cycle_warning(labels: list[str]) -> str:
    return (
        f"Inter-section causal cycle among: {', '.join(labels)}. "
        "Revisit claim placement or cross-section causal links."
    )


_CORE_KIND_ORDER: dict[ClaimKind, int] = {
    ClaimKind.ASSUMPTION: 0,
    ClaimKind.ANALYTIC: 1,
    ClaimKind.NUMERIC: 2,
    ClaimKind.QUESTION: 3,
}


def derive_core_order(
    nodes: Sequence[ClaimNode],
    edges: Sequence[KnowledgeEdge],
) -> list[str]:
    """Deterministically order `priority == core` claims by topological sort along causal edges.

    Causal flow directs prerequisite and supersession edges (`depends_on`, `derived_from`,
    `assumes`, `valid_in`, `supersedes`) from prerequisite/old to dependent/new
    (`target -> source`) and forward evidence edges (`supports`, `refutes`) from
    `source -> target`. Paths through non-core, non-question nodes induce precedence between
    core claims, and any cycles among core nodes are broken deterministically by
    `(in_degree, kind_rank, id)`.
    """
    nodes_by_id = {n.id: n for n in nodes}
    core_ids = [n.id for n in nodes if n.priority == ClaimPriority.CORE]
    if len(core_ids) <= 1:
        return core_ids
    core_set = set(core_ids)

    causal_adj: dict[str, set[str]] = defaultdict(set)
    causal_prereq_kinds = _DEPENDENCY_CYCLE_EDGE_KINDS | {EdgeKind.VALID_IN, EdgeKind.SUPERSEDES}
    for edge in edges:
        if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
            continue
        if edge.source == edge.target:
            continue
        if edge.kind in causal_prereq_kinds:
            causal_adj[edge.target].add(edge.source)
        elif edge.kind in _FORWARD_CAUSAL_EDGE_KINDS:
            causal_adj[edge.source].add(edge.target)

    # Induce directed precedence between core claims (direct or via non-core, non-question bridges).
    raw_prec: dict[str, set[str]] = {cid: set() for cid in core_ids}
    for src in core_ids:
        visited: set[str] = {src}
        queue: deque[str] = deque([src])
        while queue:
            curr = queue.popleft()
            for nxt in causal_adj.get(curr, ()):
                if nxt in visited:
                    continue
                visited.add(nxt)
                if nxt in core_set:
                    raw_prec[src].add(nxt)
                    continue
                if nodes_by_id[nxt].kind == ClaimKind.QUESTION:
                    continue
                queue.append(nxt)

    # Drop mutual 2-cycles so only strict asymmetric precedence constrains the topological order.
    prec: dict[str, set[str]] = {cid: set() for cid in core_ids}
    indeg: dict[str, int] = {cid: 0 for cid in core_ids}
    for u in core_ids:
        for v in raw_prec[u]:
            if u not in raw_prec[v]:
                prec[u].add(v)
                indeg[v] += 1

    def _tie_key(cid: str) -> tuple[int, str]:
        return (_CORE_KIND_ORDER.get(nodes_by_id[cid].kind, 9), cid)

    heap: list[tuple[int, str]] = [
        _tie_key(cid) for cid in core_ids if indeg[cid] == 0
    ]
    heapq.heapify(heap)
    ordered: list[str] = []
    emitted: set[str] = set()

    while len(ordered) < len(core_ids):
        if heap:
            _, u = heapq.heappop(heap)
            if u in emitted:
                continue
        else:
            remaining = [cid for cid in core_ids if cid not in emitted]
            u = min(remaining, key=lambda c: (indeg[c], *_tie_key(c)))
        emitted.add(u)
        ordered.append(u)
        for v in sorted(prec[u]):
            if v in emitted:
                continue
            indeg[v] = max(0, indeg[v] - 1)
            if indeg[v] == 0:
                heapq.heappush(heap, _tie_key(v))

    return ordered


def derive_core_order_map(
    nodes: Sequence[ClaimNode],
    edges: Sequence[KnowledgeEdge],
) -> dict[str, int]:
    """Return 1-indexed deterministic DAG core order `{claim_id: 1..K}` for `core` claims."""
    return {cid: idx + 1 for idx, cid in enumerate(derive_core_order(nodes, edges))}


def _check_core_spine_connectivity(
    core_spine_ids: list[str],
    nodes_by_id: dict[str, ClaimNode],
    edges: list[KnowledgeEdge],
) -> tuple[bool, list[str]]:
    """Check undirected connectivity among `core` claims within <= 2 hops via core/supporting nodes."""
    if not core_spine_ids:
        return False, []
    if len(core_spine_ids) == 1:
        return True, []

    core_set = set(core_spine_ids)
    bridge_allowed = {
        cid
        for cid, node in nodes_by_id.items()
        if node.priority in {ClaimPriority.CORE, ClaimPriority.SUPPORTING}
    }

    undirected: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if edge.source in nodes_by_id and edge.target in nodes_by_id:
            undirected[edge.source].add(edge.target)
            undirected[edge.target].add(edge.source)

    # Build proximity graph between core nodes: edge (u, v) iff dist <= 2 through core/supporting
    core_adj: dict[str, set[str]] = {cid: set() for cid in core_spine_ids}
    for u in core_spine_ids:
        for nbr1 in undirected.get(u, ()):
            if nbr1 in core_set and nbr1 != u:
                core_adj[u].add(nbr1)
                core_adj[nbr1].add(u)
            if nbr1 in bridge_allowed:
                for nbr2 in undirected.get(nbr1, ()):
                    if nbr2 in core_set and nbr2 != u:
                        core_adj[u].add(nbr2)
                        core_adj[nbr2].add(u)

    spine_rank = {cid: idx for idx, cid in enumerate(core_spine_ids)}
    visited: set[str] = set()
    components: list[list[str]] = []
    for cid in core_spine_ids:
        if cid in visited:
            continue
        comp: list[str] = []
        q: deque[str] = deque([cid])
        visited.add(cid)
        while q:
            curr = q.popleft()
            comp.append(curr)
            for nxt in sorted(core_adj.get(curr, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        comp.sort(key=lambda c: spine_rank[c])
        components.append(comp)

    if len(components) == 1:
        return True, []

    # Largest component (tie-break by earliest spine rank) forms the main spine
    components.sort(key=lambda comp: (-len(comp), spine_rank[comp[0]]))
    main_comp = set(components[0])
    disconnected = [cid for cid in core_spine_ids if cid not in main_comp]
    return False, disconnected


def _is_claim_grounded(root: Path, node: ClaimNode) -> bool:
    if not node.artifacts:
        return False
    has_any_valid_anchor = False
    for art in node.artifacts:
        if art.file is not None:
            checked = resolve_workspace_file(root, art.file)
            if checked is None:
                return False
            has_any_valid_anchor = True
        elif any(
            getattr(art, fld) is not None
            for fld in ("run_id", "zotero_key", "arxiv_id", "doi", "sha256")
        ):
            has_any_valid_anchor = True
    return has_any_valid_anchor


def _check_core_subgraph_connectivity(
    core_spine_ids: list[str],
    edges: list[KnowledgeEdge],
) -> tuple[bool, list[str]]:
    """Check undirected connectivity of the `core`-only subgraph using direct core-to-core edges."""
    if not core_spine_ids:
        return False, []
    if len(core_spine_ids) == 1:
        return True, []

    core_set = set(core_spine_ids)
    core_adj: dict[str, set[str]] = {cid: set() for cid in core_spine_ids}
    for edge in edges:
        if (
            edge.source in core_set
            and edge.target in core_set
            and edge.source != edge.target
        ):
            core_adj[edge.source].add(edge.target)
            core_adj[edge.target].add(edge.source)

    spine_rank = {cid: idx for idx, cid in enumerate(core_spine_ids)}
    visited: set[str] = set()
    components: list[list[str]] = []
    for cid in core_spine_ids:
        if cid in visited:
            continue
        comp: list[str] = []
        q: deque[str] = deque([cid])
        visited.add(cid)
        while q:
            curr = q.popleft()
            comp.append(curr)
            for nxt in sorted(core_adj.get(curr, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        comp.sort(key=lambda c: spine_rank[c])
        components.append(comp)

    if len(components) == 1:
        return True, []

    components.sort(key=lambda comp: (-len(comp), spine_rank[comp[0]]))
    main_comp = set(components[0])
    disconnected = [cid for cid in core_spine_ids if cid not in main_comp]
    return False, disconnected


def _is_retired_node(node: ClaimNode) -> bool:
    return (
        node.priority == ClaimPriority.ARCHIVED
        or node.status in _RETIRED_EPISTEMIC_STATUSES
    )


def check_edge_semantics(
    edges_to_check: Sequence[KnowledgeEdge],
    nodes_by_id: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Inspect edges for reversed/cyclic supersedes, question prerequisites, and caveat supports."""
    reference_edges = list(edges_to_check) if all_edges is None else list(all_edges)

    reverse_links: dict[tuple[str, str], set[EdgeKind]] = defaultdict(set)
    supersedes_pairs: set[tuple[str, str]] = set()
    for edge in reference_edges:
        if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
            continue
        if edge.kind in {EdgeKind.CITES, EdgeKind.DEPENDS_ON}:
            reverse_links[(edge.source, edge.target)].add(edge.kind)
        elif edge.kind == EdgeKind.SUPERSEDES:
            supersedes_pairs.add((edge.source, edge.target))

    reversed_supersedes: set[str] = set()
    question_prereqs: set[str] = set()
    caveat_supports: set[str] = set()

    for edge in edges_to_check:
        if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
            continue
        src = nodes_by_id[edge.source]
        dst = nodes_by_id[edge.target]

        if edge.kind == EdgeKind.SUPERSEDES:
            if _is_retired_node(src) and not _is_retired_node(dst):
                reversed_supersedes.add(f"{edge.source} --supersedes--> {edge.target}")
            for rk in sorted(
                reverse_links.get((edge.target, edge.source), ()),
                key=lambda k: k.value,
            ):
                reversed_supersedes.add(
                    f"{edge.source} --supersedes--> {edge.target} <-> "
                    f"{edge.target} --{rk.value}--> {edge.source}"
                )
        elif (
            edge.kind in {EdgeKind.CITES, EdgeKind.DEPENDS_ON}
            and (edge.target, edge.source) in supersedes_pairs
        ):
            reversed_supersedes.add(
                f"{edge.target} --supersedes--> {edge.source} <-> "
                f"{edge.source} --{edge.kind.value}--> {edge.target}"
            )

        if (
            edge.kind in _DEPENDENCY_CYCLE_EDGE_KINDS
            and dst.kind == ClaimKind.QUESTION
            and src.kind != ClaimKind.QUESTION
        ):
            question_prereqs.add(
                f"{edge.source} --{edge.kind.value}--> {edge.target}"
            )

        if edge.kind == EdgeKind.SUPPORTS and src.kind in _CAVEAT_KINDS:
            caveat_supports.add(f"{edge.source} --supports--> {edge.target}")

    return (
        sorted(reversed_supersedes),
        sorted(question_prereqs),
        sorted(caveat_supports),
    )


def find_antiparallel_edge_pairs(
    edges_to_check: Sequence[KnowledgeEdge],
    nodes_by_id: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge] | None = None,
) -> list[str]:
    """Detect redundant bidirectional `(A --dep--> B, B --supports--> A)` edge pairs."""
    reference_edges = list(edges_to_check) if all_edges is None else list(all_edges)

    dep_kinds_by_pair: dict[tuple[str, str], set[EdgeKind]] = defaultdict(set)
    supports_pairs: set[tuple[str, str]] = set()
    for edge in reference_edges:
        if (
            edge.source not in nodes_by_id
            or edge.target not in nodes_by_id
            or edge.source == edge.target
        ):
            continue
        if edge.kind in _DEPENDENCY_CYCLE_EDGE_KINDS:
            dep_kinds_by_pair[(edge.source, edge.target)].add(edge.kind)
        elif edge.kind == EdgeKind.SUPPORTS:
            supports_pairs.add((edge.source, edge.target))

    antiparallel: set[str] = set()
    for edge in edges_to_check:
        if (
            edge.source not in nodes_by_id
            or edge.target not in nodes_by_id
            or edge.source == edge.target
        ):
            continue
        if (
            edge.kind in _DEPENDENCY_CYCLE_EDGE_KINDS
            and (edge.target, edge.source) in supports_pairs
        ):
            antiparallel.add(
                f"{edge.source} --{edge.kind.value}--> {edge.target} <-> "
                f"{edge.target} --supports--> {edge.source}"
            )
        elif edge.kind == EdgeKind.SUPPORTS:
            for dk in sorted(
                dep_kinds_by_pair.get((edge.target, edge.source), ()),
                key=lambda k: k.value,
            ):
                antiparallel.add(
                    f"{edge.target} --{dk.value}--> {edge.source} <-> "
                    f"{edge.source} --supports--> {edge.target}"
                )

    return sorted(antiparallel)


def _plain_title_text(title: str) -> str:
    """Return plain-text title with inline LaTeX markup reduced to approximate visible width."""

    def _strip_math(match: re.Match[str]) -> str:
        inner = _TEX_WRAPPER_CMD_RE.sub("", match.group(1))
        inner = _TEX_SYMBOL_CMD_RE.sub("x", inner)
        return inner.replace("{", "").replace("}", "")

    text = re.sub(r"\$\$(.+?)\$\$", _strip_math, title)
    text = re.sub(r"\$(.+?)\$", _strip_math, text)
    return re.sub(r"\s+", " ", text).strip()


def _is_title_case_compound_bundle(title: str) -> bool:
    """Detect long Title-Case 'X and Y' noun-stack titles that bundle two topics or method+result."""
    plain = _plain_title_text(title)
    if len(plain) < _COMPOUND_TITLE_MIN_CHARS or not _COMPOUND_AND_RE.search(plain):
        return False
    tokens = plain.split()
    if len(tokens) < 4:
        return False
    content_words: list[str] = []
    cap_words = 0
    for raw_tok in tokens[1:]:
        cleaned = raw_tok.strip("()[]{}.,;:'\"`—–-")
        if not cleaned or not any(ch.isalpha() for ch in cleaned):
            continue
        if cleaned.lower() in _TITLE_MINOR_WORDS:
            continue
        letters = [ch for ch in cleaned if ch.isalpha()]
        if len(letters) >= 2 and all(ch.isupper() for ch in letters):
            continue
        content_words.append(cleaned)
        if cleaned[0].isupper():
            cap_words += 1
    if not content_words:
        return False
    return cap_words >= 3 and (cap_words / len(content_words)) >= 0.7


def _starts_with_meta_verb(title: str) -> bool:
    """Detect imperative narration openings like 'Prove ...', 'Show ...', 'Define ...'."""
    plain = _plain_title_text(title)
    if not plain or len(plain.split()) < 3:
        return False
    return bool(_META_VERB_TITLE_RE.match(plain))


def _is_verbose_edge_note(note: str) -> bool:
    """Detect long or multi-sentence edge notes that summarize endpoints instead of short handoffs."""
    cleaned = note.strip()
    if not cleaned:
        return False
    plain = _plain_title_text(cleaned)
    if not plain:
        return False
    if len(plain) > _MAX_EDGE_NOTE_CHARS or len(plain.split()) > _MAX_EDGE_NOTE_WORDS:
        return True
    return bool(_MULTI_SENTENCE_SPLIT_RE.search(plain))


def _load_registry_figure_captions(root: Path) -> dict[str, str]:
    fig_log = root / LEMMATA_DIR / "figures.jsonl"
    if not fig_log.is_file():
        return {}
    captions: dict[str, str] = {}
    try:
        lines = fig_log.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, Mapping):
            continue
        raw_path = str(row.get("fig_path") or row.get("path") or "").strip().replace("\\", "/")
        if not raw_path:
            continue
        norm_path = resolve_workspace_file(root, raw_path) or raw_path
        cleaned_cap = clean_figure_caption(row.get("caption"), norm_path, raw_path)
        if not cleaned_cap:
            continue
        captions[norm_path] = cleaned_cap
    return captions


def _claim_has_uncaptioned_figure(
    root: Path,
    node: ClaimNode,
    registry_captions: Mapping[str, str],
) -> bool:
    for art in node.artifacts:
        if not art.file:
            continue
        checked = resolve_workspace_file(root, art.file)
        if checked is None:
            continue
        target = root / checked
        ext = target.suffix.lower()
        is_renderable = ext in _RENDERABLE_IMAGE_SUFFIXES or (
            ext == ".tex" and is_standalone_tex_figure(target)
        )
        if not is_renderable:
            continue
        if clean_figure_caption(art.label, checked):
            continue
        reg_cap = registry_captions.get(checked)
        if clean_figure_caption(reg_cap, checked):
            continue
        return True
    return False


def _has_renderable_image_artifact(root: Path, node: ClaimNode) -> bool:
    """Return True iff the claim attaches a valid on-disk figure image or standalone TeX/TikZ figure."""
    for art in node.artifacts:
        if not art.file:
            continue
        checked = resolve_workspace_file(root, art.file)
        if checked is None:
            continue
        target = root / checked
        ext = target.suffix.lower()
        if ext in _RENDERABLE_IMAGE_SUFFIXES:
            return True
        if ext == ".tex" and is_standalone_tex_figure(target):
            return True
    return False


def _find_sibling_renderable_image(root: Path, art_file: str) -> str | None:
    """When `art_file` points to a non-standalone figure note/dir/PDF, return a nearby renderable figure."""
    cleaned = art_file.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ".." in Path(cleaned).parts:
        return None
    try:
        target = (root / cleaned).resolve()
        rel_path = target.relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    if not target.exists():
        return None
    if target.is_file() and (
        target.suffix.lower() in _RENDERABLE_IMAGE_SUFFIXES or is_standalone_tex_figure(target)
    ):
        return None

    parts_lower = [p.lower() for p in rel_path.parts]
    is_fig_dir = (
        any(p in _FIGURE_DIRS for p in parts_lower[:-1])
        or (target.is_dir() and any(p in _FIGURE_DIRS for p in parts_lower))
    )
    is_pdf = target.is_file() and target.suffix.lower() == ".pdf"
    if not (is_fig_dir or is_pdf):
        return None

    base_dir = target if target.is_dir() else target.parent
    candidate_dirs: list[Path] = [base_dir]
    for sub_name in sorted(_FIGURE_OUTPUT_DIRS):
        sub_dir = base_dir / sub_name
        if sub_dir.is_dir() and not sub_dir.is_symlink():
            candidate_dirs.append(sub_dir)

    target_stem = target.stem.lower() if target.is_file() else ""
    dir_stem = base_dir.name.lower()
    candidates: list[tuple[int, int, int, str]] = []
    seen_rel: set[str] = set()
    for cdir in candidate_dirs:
        try:
            entries = sorted(cdir.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.is_symlink() or not entry.is_file():
                continue
            ext = entry.suffix.lower()
            is_renderable = ext in _RENDERABLE_IMAGE_SUFFIXES or (
                ext == ".tex" and is_standalone_tex_figure(entry)
            )
            if not is_renderable:
                continue
            estem = entry.stem.lower()
            if is_pdf and not is_fig_dir and estem != target_stem:
                continue
            try:
                rel_posix = entry.resolve().relative_to(root.resolve()).as_posix()
            except (OSError, ValueError):
                continue
            if rel_posix in seen_rel:
                continue
            seen_rel.add(rel_posix)
            if (target_stem and estem == target_stem) or estem == dir_stem:
                match_rank = 0
            elif (target_stem and estem.startswith(target_stem)) or estem.startswith(dir_stem):
                match_rank = 1
            else:
                match_rank = 2
            draft_rank = 1 if _FIGURE_DRAFT_RE.search(rel_posix) else 0
            ext_rank = _IMAGE_EXT_PREFERENCE.get(ext, 9)
            candidates.append((match_rank, draft_rank, ext_rank, rel_posix))

    if not candidates:
        return None
    candidates.sort()
    return candidates[0][3]


def _workspace_has_renderable_figures(root: Path, *, max_entries: int = 500) -> bool:
    """Fast bounded check for whether the workspace contains any renderable figure images."""
    visited = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        curr_dir = Path(dirpath)
        rel_parts = curr_dir.relative_to(root).parts
        in_fig_subtree = any(part.lower() in _FIGURE_DIRS for part in rel_parts)
        curr_tex_stems = {
            Path(fn).stem.lower()
            for fn in filenames
            if not fn.startswith(".") and Path(fn).suffix.lower() == ".tex"
        }

        kept: list[str] = []
        for d in sorted(dirnames):
            if d in _SKIP_DIRS or d.startswith(".") or is_third_party_python_dir(curr_dir / d):
                if (
                    d in _FIGURE_BUILD_DIRS
                    and (in_fig_subtree or curr_tex_stems)
                    and _scan_latex_build_figure_images(
                        curr_dir / d,
                        root,
                        in_figure_subtree=in_fig_subtree,
                        sibling_tex_stems=curr_tex_stems,
                    )
                ):
                    return True
                continue
            kept.append(d)
        dirnames[:] = kept

        for fn in filenames:
            visited += 1
            if fn.startswith("."):
                continue
            ext = Path(fn).suffix.lower()
            if ext in _RENDERABLE_IMAGE_SUFFIXES:
                return True
            if ext == ".tex" and in_fig_subtree and is_standalone_tex_figure(curr_dir / fn):
                return True
            if visited >= max_entries:
                return False
    return False


def _is_stub_or_style_file(path: Path) -> bool:
    if not path.is_file():
        return False
    suffix = path.suffix.lower()
    stem = path.stem.lower()
    if suffix in _STYLE_FILE_SUFFIXES or "style" in stem:
        return True
    try:
        return path.stat().st_size < _MIN_NON_STUB_BYTES
    except OSError:
        return False


def _is_stub_or_boilerplate_claim(root: Path, node: ClaimNode) -> bool:
    """Return True iff the claim's only grounding is local tiny stub or style/formatting files."""
    if not node.artifacts:
        return False
    if any(art.hdf5_path or art.run_id for art in node.artifacts):
        return False
    local_paths: list[Path] = []
    for art in node.artifacts:
        if art.file is not None:
            checked = resolve_workspace_file(root, art.file)
            if checked is not None:
                local_paths.append(root / checked)
        elif any(getattr(art, fld) is not None for fld in ("zotero_key", "arxiv_id", "doi")):
            return False
    if not local_paths:
        return False
    return all(_is_stub_or_style_file(p) for p in local_paths)


def _has_passing_verification_receipt(root: Path, node: ClaimNode) -> bool:
    """Return True iff the claim carries an explicit, current passing verification receipt."""
    has_receipt_ref = any(
        art.file
        and (
            art.role == "verification_receipt"
            or is_receipt_artifact_path(art.file)
        )
        for art in node.artifacts
    )
    if not has_receipt_ref:
        return False
    return select_claim_receipt(root, node.artifacts) is not None


def _has_epistemic_tension(
    node: ClaimNode,
    *,
    root: Path | None = None,
    staleness: ClaimStaleness | None = None,
) -> bool:
    if node.status in _SEVERE_TENSION_STATUSES:
        return True
    if staleness is not None and staleness.level == "direct":
        return True
    if node.status != EpistemicStatus.DRAFT or node.kind not in _PROPOSED_TENSION_KINDS:
        return False
    return not (
        node.kind == ClaimKind.NUMERIC
        and root is not None
        and _has_passing_verification_receipt(root, node)
    )


_FENCED_CODE_RE = re.compile(
    r"(?m)^[ ]{0,3}(`{3,}|~{3,})[^\n]*\n.*?\n[ ]{0,3}\1[ \t]*$",
    re.DOTALL,
)
_DISPLAY_MATH_RE = re.compile(
    r"\$\$.*?\$\$|\\\[.*?\\\]|\\begin\{(?:equation|align|gather|multline)\*?\}.*?\\end\{(?:equation|align|gather|multline)\*?\}",
    re.DOTALL,
)
_INLINE_MATH_RE = re.compile(r"\$[^$\n]+\$|\\\([^)\n]+\\\)")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_PANDOC_OR_LATEX_REF_RE = re.compile(
    r"\[[^\[\]\n]*@[A-Za-z0-9_.:+-]+[^\[\]\n]*\]"
    r"|\\(?:no|foot|auto|paren|text|full|super|smart)?(?:cite|ref|eqref|label)[a-zA-Z*]*(?:\s*\[[^\]]*\])*\s*\{[^}]*\}"
)
_LATEX_SUBSCRIPT_RE = re.compile(r"_(?:\{[^{}\n]+\}|[A-Za-z0-9])")
_URL_RE = re.compile(r"https?://\S+")
_FILE_OR_EXT_RE = re.compile(
    r"(?:[\w./-]+/[\w./-]+|[\w.-]+\.(?:py|md|png|svg|pdf|h5|hdf5|json|yaml|yml|csv|tsv|npz|tex|cpp|c|h|txt|sh|bib|sbatch|ipynb|pt|toml|jpg|jpeg|dat|pkl|log|out))(?:#[\w./-]+)?\b",
    re.IGNORECASE,
)
_CLAIM_OR_RUN_ID_RE = re.compile(
    r"\b(?:[A-Z]{1,8}-\d{1,5}|run-[A-Za-z0-9_-]+|arXiv\s*:\s*\d{4}\.\d{4,5}(?:v\d+)?)\b",
    re.IGNORECASE,
)
_YEAR_TOKEN_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_LONG_DECIMAL_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+\.\d{5,}\b")
_MEDIUM_DECIMAL_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+\.\d{4,}\b")
_NUMERIC_LITERAL_RE = re.compile(r"(?<![A-Za-z0-9_])-?(?:\d+\.\d+|\d{2,})(?:[eE][+-]?\d+)?\b")
_RAW_SNAKE_CODE_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_ALLCAPS_ACRONYM_RE = re.compile(r"\b[A-Z]{3,6}\b")

_STANDARD_SCIENCE_ACRONYMS: frozenset[str] = frozenset(
    {
        "III", "VII", "VIII", "XII",
        "QEC", "DFT", "MILP", "SDP", "NMR", "FCC", "HCP", "BCC",
        "ODE", "PDE", "SDE", "SVD", "FFT", "IFFT", "GPU", "CPU", "RAM", "HPC",
        "JSON", "HDF", "YAML", "TOML", "CSV", "NPZ", "PNG", "SVG", "PDF",
        "API", "CLI", "SSH", "URL", "DOI", "DAG", "UUID", "UTF", "ASCII", "IEEE", "ISO",
        "QED", "QCD", "BCS", "MCMC", "DMRG", "MPS", "MPO", "VQE", "QAOA", "CNOT", "SWAP",
        "ISWAP", "CSS", "LDPC", "NISQ", "WKB", "RWA", "SNR", "TLS", "SQUID", "CPW",
        "PRL", "PRA", "PRB", "PRC", "PRD", "PRE", "PRX", "RMP", "REV", "AIP", "APS", "IOP",
        "TDVP", "TEBD", "PEPS", "MERA", "CCSD", "QMC", "DQMC", "PIMC", "VMC", "DMC",
        "BFGS", "LBFGS", "ADMM", "KKT", "FEM", "FDM", "FVM", "PINN", "EFT", "CFT", "SUSY",
        "BSM", "QFT", "BKT", "BEC", "DOS", "LDOS", "FGR", "GKSL", "CPTP", "POVM", "LOCC",
        "QKD", "GHZ", "EPR", "CHSH", "BELL", "SAT", "MAXSAT", "TSP", "QMA", "BQP",
        "DNA", "RNA", "MRI", "LED", "PSD", "VNA", "AWG", "CPMG", "SPAM", "XXZ", "TFIM",
        "GKP", "MWPM", "OTOC", "CQED", "SFF", "RMT", "GOE", "GUE", "AKLT", "SWT", "QST",
        "IRB", "QPU", "IID", "CDF", "ADC", "DAC", "PLL", "PID", "UHV", "MBE", "THZ",
        "MAX", "MIN", "ALL", "NOT", "AND", "FOR", "THE", "NOTE", "TODO", "PASS", "FAIL",
        "WARN", "ERR", "MUST", "ONLY", "ZERO", "BOTH", "EACH", "NEVER", "WHEN", "WITH",
        "FROM", "INTO", "THAT", "THIS", "HAVE", "WILL",
        "SIMD", "OMP", "MPI", "BLAS", "LAPACK", "ARPACK", "JAX", "CUDA",
        "LLVM", "GCC", "GNU", "BSD", "MIT", "FIG", "SEC", "APP", "REF", "RUN", "IDS",
        "KEY", "KEYS", "STD", "RMS", "MSE", "MAE", "RMSE", "FWHM", "LTI", "MIMO", "SISO",
        "FPGA", "ASIC", "MEMS", "STM", "AFM", "SEM", "TEM", "XRD", "XPS", "ARPES", "INS",
        "EELS", "SANS", "SAXS", "ESR", "TES", "MKID", "SNSPD", "CMOS", "HEMT", "TWPA",
        "JPA", "SNAIL", "SFQ", "RSFQ", "CJJ", "RFQ", "QND", "QPT", "GST", "XEB", "DRAG",
        "SQRT", "EXP", "LOG", "SIN", "COS", "TAN", "DET", "INF", "SUP", "NAN", "NULL",
        "TRUE", "FALSE", "NONE", "OPEN", "CORE", "DRAFT", "MHZ", "KHZ", "MEV",
        "KEV", "GEV", "TEV", "KIB", "MIB", "GIB", "OHM", "ATM", "MOL", "WLOG", "IFF",
        "LHS", "RHS", "DOF", "DOFS", "PBC", "OBC", "FCI", "SCI", "SCF", "RHF", "UHF",
        "RPA", "BSE", "DMFT", "CPA", "VCA", "MBL", "ETH", "SYK",
        "KZM", "KPZ", "NLSE", "GPE", "TDSE", "TISE", "LLG", "BVP", "IVP",
        "GMRES", "BICG", "SOR", "ADI", "CFL", "WENO", "ENO", "SPH", "PIC", "DNS",
        "LES", "RANS", "VOF", "LBM", "DEM", "NEMD", "AIMD", "NVE", "NVT", "NPT", "GCMC",
        "RDF", "MSD", "VACF", "HMC", "NUTS", "ELBO", "JSD", "MLE", "MAP",
        "AIC", "BIC", "PCA", "ICA", "CCA", "SVM", "KNN", "CNN", "RNN", "LSTM", "GRU",
        "MLP", "GNN", "LLM", "LLMS", "SLM", "RAG", "RLHF", "PPO", "SGD", "ADAM",
        "NASA", "CERN", "NIST", "NSF", "DOE", "DARPA", "SIAM", "ACM", "AMS",
    }
)


def _normalize_prose_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower()).rstrip(".!?;:")


def _claim_has_duplicate_caption(
    root: Path,
    node: ClaimNode,
    registry_figure_captions: Mapping[str, str],
) -> bool:
    norm_summary = _normalize_prose_for_match(node.summary)
    if len(norm_summary) < 25:
        return False
    for art in node.artifacts:
        if not art.file:
            continue
        rel = resolve_workspace_file(root, art.file)
        if rel is None or Path(rel).suffix.lower() not in _RENDERABLE_IMAGE_SUFFIXES:
            continue
        cap = clean_figure_caption(art.label, rel) or registry_figure_captions.get(rel, "")
        if cap and _normalize_prose_for_match(cap) == norm_summary:
            return True
    return False


def _strip_numeric_noise(text: str) -> str:
    cleaned = _URL_RE.sub(" ", text)
    cleaned = _FILE_OR_EXT_RE.sub(" ", cleaned)
    cleaned = _CLAIM_OR_RUN_ID_RE.sub(" ", cleaned)
    cleaned = _LATEX_SUBSCRIPT_RE.sub(" ", cleaned)
    return _YEAR_TOKEN_RE.sub(" ", cleaned)


def _claim_has_dense_numeric_prose(node: ClaimNode) -> bool:
    raw_stmt = _FENCED_CODE_RE.sub("\n\n", node.statement or "")
    raw_stmt = _DISPLAY_MATH_RE.sub("\n\n", raw_stmt)
    non_table_lines = [
        ln
        for ln in raw_stmt.splitlines()
        if not ln.lstrip().startswith("|") and not ln.lstrip().startswith("#")
    ]
    for para in re.split(r"\n\s*\n", "\n".join(non_table_lines)):
        stripped = para.strip()
        if not stripped:
            continue
        cleaned = _strip_numeric_noise(stripped)
        long_decimals = _LONG_DECIMAL_RE.findall(cleaned)
        if len(long_decimals) >= 6:
            return True
        med_decimals = _MEDIUM_DECIMAL_RE.findall(cleaned)
        if len(med_decimals) >= 8:
            return True
        distinct_nums = set(_NUMERIC_LITERAL_RE.findall(cleaned))
        if len(distinct_nums) >= 12:
            return True
    if node.summary:
        cleaned_sum = _strip_numeric_noise(node.summary)
        if len(_LONG_DECIMAL_RE.findall(cleaned_sum)) >= 4:
            return True
        if len(set(_NUMERIC_LITERAL_RE.findall(cleaned_sum))) >= 6:
            return True
    return False


def _load_conventions_vocab_text(root: Path) -> str:
    conv_path = root / CONVENTIONS_REL
    if not conv_path.is_file():
        return ""
    try:
        conv = load_conventions(conv_path)
    except Exception:
        return ""
    parts: list[str] = []
    for k, v in conv.flat_map().items():
        parts.append(f"{k} {v}")
    for k, v in conv.labels.items():
        parts.append(f"{k} {v}")
    return "\n".join(parts)


def _collect_claim_id_tokens(nodes: Sequence[ClaimNode]) -> set[str]:
    tokens: set[str] = set()
    for n in nodes:
        cid = n.id.strip().upper()
        if cid:
            tokens.add(cid)
            for seg in re.split(r"[-_]", cid):
                if seg:
                    tokens.add(seg)
    return tokens


def _build_upstream_prereq_map(
    nodes_by_id: Mapping[str, ClaimNode],
    edges: Sequence[KnowledgeEdge],
) -> dict[str, set[str]]:
    direct_upstream: dict[str, set[str]] = defaultdict(set)
    prereq_kinds = _DEPENDENCY_CYCLE_EDGE_KINDS | {EdgeKind.VALID_IN}
    for edge in edges:
        if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
            continue
        if edge.source == edge.target:
            continue
        if edge.kind in prereq_kinds:
            direct_upstream[edge.source].add(edge.target)
        elif edge.kind == EdgeKind.SUPPORTS:
            direct_upstream[edge.target].add(edge.source)

    upstream_map: dict[str, set[str]] = {}
    for cid in nodes_by_id:
        visited: set[str] = set()
        queue = deque(direct_upstream.get(cid, ()))
        while queue:
            curr = queue.popleft()
            if curr == cid or curr in visited:
                continue
            visited.add(curr)
            for nxt in direct_upstream.get(curr, ()):
                if nxt not in visited:
                    queue.append(nxt)
        upstream_map[cid] = visited
    return upstream_map


def _is_acronym_defined_locally(acronym: str, full_text: str) -> bool:
    esc = re.escape(acronym)
    patterns = (
        rf"\([^)\n]*\b{esc}\b[^)\n]*\)",
        rf"\b{esc}\s*\([^)\n]{{3,}}\)",
        rf"\b{esc}\s*(?:(?:is|denotes|stands\s+for|refers\s+to|means)\b|:|=|—|--)",
        rf"(?:[Cc]alled|[Tt]ermed|[Dd]enoted|[Aa]bbreviated|[Nn]amed)\s+[\"']?{esc}[\"']?",
        rf"[\"']{esc}[\"']",
    )
    return any(re.search(pat, full_text) for pat in patterns)


def _find_undefined_shorthand_tokens(
    node: ClaimNode,
    *,
    upstream_nodes: Sequence[ClaimNode],
    conventions_text: str,
    claim_id_tokens: set[str],
) -> list[str]:
    raw_full = "\n".join(p for p in (node.title, node.summary, node.statement) if p)
    if not raw_full.strip():
        return []
    prose = _FENCED_CODE_RE.sub(" ", raw_full)
    prose = _INLINE_CODE_RE.sub(" ", prose)
    prose = _DISPLAY_MATH_RE.sub(" ", prose)
    prose = _INLINE_MATH_RE.sub(" ", prose)
    prose = _PANDOC_OR_LATEX_REF_RE.sub(" ", prose)
    prose = _URL_RE.sub(" ", prose)
    prose = _FILE_OR_EXT_RE.sub(" ", prose)
    prose = _CLAIM_OR_RUN_ID_RE.sub(" ", prose)

    known_upstream_text = "\n".join(
        [
            conventions_text,
            *(f"{u.title}\n{u.summary}\n{u.statement}" for u in upstream_nodes),
        ]
    )

    flagged: list[str] = []
    seen: set[str] = set()

    for tok in _RAW_SNAKE_CODE_RE.findall(prose):
        if tok in seen:
            continue
        if conventions_text and re.search(rf"\b{re.escape(tok)}\b", conventions_text):
            continue
        seen.add(tok)
        flagged.append(tok)

    for acr in _ALLCAPS_ACRONYM_RE.findall(prose):
        if acr in seen or acr in _STANDARD_SCIENCE_ACRONYMS or acr in claim_id_tokens:
            continue
        if known_upstream_text and re.search(rf"\b{re.escape(acr)}\b", known_upstream_text):
            continue
        if _is_acronym_defined_locally(acr, raw_full):
            continue
        seen.add(acr)
        flagged.append(acr)

    return flagged


def analyze_knowledge_graph(
    workspace_root: Path | str,
    *,
    include_corpus_coverage: bool = True,
    corpus: CorpusInventory | None = None,
    staleness_by_id: Mapping[str, ClaimStaleness] | None = None,
    excluded_family_prefixes: Sequence[str] | None = None,
) -> GraphStructureAudit:
    """Audit Knowledge Graph priority balance, spine connectivity, epistemic tension, grounding, and coverage."""
    root = Path(workspace_root).expanduser().resolve()
    engine = KnowledgeGraphEngine(root)
    engine.rebuild_index()

    nodes = engine.list_nodes()
    edges = engine.list_edges()
    staleness_map = staleness_by_id if staleness_by_id is not None else engine.get_staleness_map()
    nodes_by_id = {n.id: n for n in nodes}
    total_claims = len(nodes)
    total_edges = len(edges)

    priority_counts: dict[str, int] = {p.value: 0 for p in ClaimPriority}
    status_counts: dict[str, int] = {s.value: 0 for s in EpistemicStatus}
    cluster_counts_raw: dict[str, int] = defaultdict(int)

    for node in nodes:
        priority_counts[node.priority.value] = priority_counts.get(node.priority.value, 0) + 1
        status_counts[node.status.value] = status_counts.get(node.status.value, 0) + 1
        cluster_counts_raw[node.cluster or "unclustered"] += 1

    cluster_counts = dict(sorted(cluster_counts_raw.items()))

    core_spine_ids = derive_core_order(nodes, edges)
    core_nodes = [nodes_by_id[cid] for cid in core_spine_ids]
    core_count = len(core_spine_ids)
    core_share = round(core_count / total_claims, 4) if total_claims > 0 else 0.0
    priority_inflation = total_claims >= 6 and (
        core_count > 8 or (core_count > 3 and core_share > 0.35)
    )
    missing_core_spine = core_count == 0

    core_spine_connected, disconnected_core_ids = _check_core_spine_connectivity(
        core_spine_ids, nodes_by_id, edges
    )
    core_subgraph_connected, core_subgraph_disconnected_ids = (
        _check_core_subgraph_connectivity(core_spine_ids, edges)
    )

    cycle_nodes = _find_cycle_nodes(set(nodes_by_id.keys()), edges)
    causal_cycle_ids = _find_causal_cycle_nodes(set(nodes_by_id.keys()), edges)
    section_cycle_labels = _find_section_cycle_labels(nodes, edges)
    has_dependency_cycle = bool(cycle_nodes or causal_cycle_ids)
    spine_order_issues: list[str] = []

    (
        reversed_supersedes_edges,
        question_as_prerequisite_edges,
        caveat_as_supports_edges,
    ) = check_edge_semantics(edges, nodes_by_id, edges)
    antiparallel_edge_pairs = find_antiparallel_edge_pairs(edges, nodes_by_id, edges)

    unmarked_refuted_ids = sorted(
        {
            edge.target
            for edge in edges
            if edge.kind == EdgeKind.REFUTES
            and edge.source in nodes_by_id
            and edge.target in nodes_by_id
            and nodes_by_id[edge.target].status != EpistemicStatus.REFUTED
        }
    )

    outgoing_by_src: dict[str, list[KnowledgeEdge]] = defaultdict(list)
    for edge in edges:
        if edge.source in nodes_by_id and edge.target in nodes_by_id:
            outgoing_by_src[edge.source].append(edge)

    priority_inversions: set[str] = set()
    for node in nodes:
        if node.priority == ClaimPriority.SUPPORTING:
            rel_edges = [
                e
                for e in outgoing_by_src.get(node.id, ())
                if e.kind in _PRIORITY_INVERSION_OUT_KINDS
            ]
            if rel_edges and all(
                nodes_by_id[e.target].priority == ClaimPriority.ARCHIVED
                for e in rel_edges
            ):
                targets_desc = ", ".join(
                    f"{e.kind.value}:{e.target}({nodes_by_id[e.target].priority.value})"
                    for e in sorted(rel_edges, key=lambda x: (x.target, x.kind.value))
                )
                priority_inversions.add(f"{node.id} (supporting) -> [{targets_desc}]")
    priority_inversion_edges = sorted(priority_inversions)

    cluster_hygiene_issues: list[str] = []
    if total_claims >= 6 and len(cluster_counts) == 1:
        only_cluster = next(iter(cluster_counts))
        cluster_hygiene_issues.append(
            f"Monolithic single-cluster collapse: all {total_claims} claims share one cluster "
            f"'{only_cluster}'; partition into 2-6 conceptual themes."
        )
    if total_claims >= 10:
        if len(cluster_counts) > 8:
            cluster_hygiene_issues.append(
                f"Too many clusters ({len(cluster_counts)} > 8); consolidate into 3-7 conceptual themes."
            )
        for cname, count in sorted(cluster_counts.items()):
            if count == 1:
                cluster_hygiene_issues.append(
                    f"Singleton cluster '{cname}' (1 claim); merge into a broader theme."
                )
            if _RAW_KEBAB_CLUSTER_RE.fullmatch(cname):
                cluster_hygiene_issues.append(
                    f"Raw kebab-case cluster slug '{cname}'; rename to concise Title Case."
                )

    stub_or_boilerplate_ids = sorted(
        n.id for n in nodes if _is_stub_or_boilerplate_claim(root, n)
    )
    long_core_title_ids = sorted(
        n.id
        for n in core_nodes
        if len(_plain_title_text(n.title)) > _MAX_CORE_TITLE_CHARS
    )
    active_nodes = [n for n in nodes if n.priority != ClaimPriority.ARCHIVED]
    long_supporting_title_ids = sorted(
        n.id
        for n in active_nodes
        if n.priority != ClaimPriority.CORE
        and len(_plain_title_text(n.title)) > _MAX_SUPPORTING_TITLE_CHARS
    )
    compound_title_ids = sorted(
        n.id for n in active_nodes if _is_title_case_compound_bundle(n.title)
    )
    meta_verb_title_ids = sorted(
        n.id
        for n in active_nodes
        if n.kind != ClaimKind.QUESTION and _starts_with_meta_verb(n.title)
    )
    verbose_edge_notes = sorted(
        f"{edge.source} --{edge.kind.value}--> {edge.target}"
        for edge in edges
        if edge.source in nodes_by_id
        and edge.target in nodes_by_id
        and _is_verbose_edge_note(edge.note)
    )
    attached_figure_claim_count = 0
    figure_source_suggestions: dict[str, str] = {}
    registry_figure_captions = _load_registry_figure_captions(root)
    uncaptioned_figure_claim_ids: list[str] = []
    for node in active_nodes:
        if _has_renderable_image_artifact(root, node):
            attached_figure_claim_count += 1
            if _claim_has_uncaptioned_figure(root, node, registry_figure_captions):
                uncaptioned_figure_claim_ids.append(node.id)
            continue
        for art in node.artifacts:
            if not art.file:
                continue
            suggested = _find_sibling_renderable_image(root, art.file)
            if suggested is not None:
                figure_source_suggestions[node.id] = suggested
                break
    figure_source_without_image_ids = sorted(figure_source_suggestions)
    uncaptioned_figure_claim_ids.sort()
    duplicate_caption_claim_ids = sorted(
        n.id
        for n in active_nodes
        if _claim_has_duplicate_caption(root, n, registry_figure_captions)
    )
    dense_numeric_statement_ids = sorted(
        n.id for n in active_nodes if _claim_has_dense_numeric_prose(n)
    )
    conventions_text = _load_conventions_vocab_text(root)
    all_claim_id_tokens = _collect_claim_id_tokens(nodes)
    upstream_prereq_map = _build_upstream_prereq_map(nodes_by_id, edges)
    undefined_shorthand_claim_ids = sorted(
        n.id
        for n in active_nodes
        if _find_undefined_shorthand_tokens(
            n,
            upstream_nodes=[nodes_by_id[uid] for uid in upstream_prereq_map.get(n.id, ()) if uid in nodes_by_id],
            conventions_text=conventions_text,
            claim_id_tokens=all_claim_id_tokens,
        )
    )

    # Deterministic plot linting across active claim figures and referenced plotting scripts
    plot_lint_warnings: list[dict[str, Any]] = []
    try:
        from lemmata_verify.plot_lint import lint_workspace_figures

        claim_fig_map: dict[str, list[str]] = {}
        claim_scripts: list[str] = []
        for node in active_nodes:
            n_figs: list[str] = []
            for art in node.artifacts:
                if not art.file:
                    continue
                rel = resolve_workspace_file(root, art.file)
                if rel is None:
                    continue
                suf = Path(rel).suffix.lower()
                if suf in {".png", ".svg", ".jpg", ".jpeg", ".webp", ".pdf"}:
                    if rel not in n_figs:
                        n_figs.append(rel)
                elif suf == ".py" and rel not in claim_scripts:
                    claim_scripts.append(rel)
            if n_figs:
                claim_fig_map[node.id] = n_figs
        if claim_fig_map or claim_scripts:
            plot_lint_warnings = [
                hit.model_dump(mode="json")
                for hit in lint_workspace_figures(
                    root,
                    source_files=claim_scripts,
                    claim_figure_map=claim_fig_map,
                )
            ]
    except Exception:
        plot_lint_warnings = []

    # Epistemic tension: stale/refuted/quarantined nodes or proposed claim-like nodes inside core cones
    core_cone_ids: set[str] = set()
    for cid in core_spine_ids:
        cone = engine.slice_cone(cid, include_evidence=True)
        for cn in cone.nodes:
            core_cone_ids.add(cn.id)
    epistemic_tension_ids = sorted(
        cid
        for cid in core_cone_ids
        if _has_epistemic_tension(
            nodes_by_id[cid], root=root, staleness=staleness_map.get(cid)
        )
    )

    misprioritized_archived_ids = sorted(
        n.id
        for n in nodes
        if n.priority == ClaimPriority.CORE and n.status in _MISPRIORITIZED_CORE_STATUSES
    )
    archived_stale_ids = sorted(
        n.id
        for n in nodes
        if n.priority == ClaimPriority.ARCHIVED
        and n.status == EpistemicStatus.STALE
    )
    archived_with_lineage = {
        edge.target
        for edge in edges
        if edge.kind in {EdgeKind.SUPERSEDES, EdgeKind.REFUTES}
        and edge.source in nodes_by_id
        and edge.target in nodes_by_id
        and edge.source != edge.target
    }
    hard_prereq_kinds = _DEPENDENCY_CYCLE_EDGE_KINDS | {EdgeKind.VALID_IN, EdgeKind.VISUALIZES}
    retired_dependents_of: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if (
            edge.kind in hard_prereq_kinds
            and edge.source in nodes_by_id
            and edge.target in nodes_by_id
            and edge.source != edge.target
            and _is_retired_node(nodes_by_id[edge.source])
        ):
            retired_dependents_of[edge.target].add(edge.source)
    lineage_queue = deque(
        cid for cid in archived_with_lineage if _is_retired_node(nodes_by_id[cid])
    )
    while lineage_queue:
        curr = lineage_queue.popleft()
        for dep in retired_dependents_of.get(curr, ()):
            if dep not in archived_with_lineage:
                archived_with_lineage.add(dep)
                lineage_queue.append(dep)
    archived_without_lineage_ids = sorted(
        n.id
        for n in nodes
        if n.priority == ClaimPriority.ARCHIVED
        and n.id not in archived_with_lineage
    )
    missing_rationale_ids: list[str] = []
    ungrounded_claim_ids = sorted(n.id for n in nodes if not _is_claim_grounded(root, n))
    grounded_claims = total_claims - len(ungrounded_claim_ids)
    grounding_rate = round(grounded_claims / max(1, total_claims), 4)

    orphan_claim_ids: list[str] = []
    if total_claims >= 3:
        degree: dict[str, int] = {cid: 0 for cid in nodes_by_id}
        for edge in edges:
            if edge.source in degree and edge.target in degree:
                degree[edge.source] += 1
                degree[edge.target] += 1
        orphan_claim_ids = sorted(cid for cid, deg in degree.items() if deg == 0)

    # Corpus family coverage
    family_coverage_rate: float | None = None
    covered_families: list[str] = []
    uncovered_families: list[str] = []
    coverage_rows: list[CorpusFamilyCoverage] = []
    inventory: CorpusInventory | None = None

    if include_corpus_coverage:
        inventory = corpus if corpus is not None else scan_research_corpus(root, max_families=500)
        norm_excluded = tuple(
            re.sub(r"^(?:\./)+", "", p.replace("\\", "/")).strip().rstrip("/").lower() + "/"
            for p in (excluded_family_prefixes or ())
            if p and p.strip().strip("/")
        )
        eligible = [
            fam
            for fam in inventory.families
            if not (fam.lineage_hint == "figure_bundle" and fam.total_files <= 3)
            and not _is_scaffold_boilerplate_family(fam)
            and not _family_matches_excluded_prefixes(fam, norm_excluded)
        ]

        all_scanned_files: set[str] = set()
        all_family_dirs: list[str] = []
        for fam in inventory.families:
            for fpath in (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files):
                all_scanned_files.add(fpath)
            if fam.directory:
                all_family_dirs.append(fam.directory.rstrip("/"))

        file_to_families: dict[str, set[str]] = defaultdict(set)
        dir_to_families: dict[str, set[str]] = defaultdict(set)
        for fam in eligible:
            for fpath in (*fam.canonical_files, *fam.supporting_files, *fam.superseded_files):
                file_to_families[fpath].add(fam.family_id)
            if fam.directory:
                dkey = fam.directory.rstrip("/")
                dir_to_families[dkey].add(fam.family_id)

        subtree_family_counts: dict[str, int] = {
            dkey: sum(1 for d in all_family_dirs if d == dkey or d.startswith(dkey + "/"))
            for dkey in dir_to_families
        }

        fam_claims: dict[str, set[str]] = {fam.family_id: set() for fam in eligible}
        for node in nodes:
            for art in node.artifacts:
                if not art.file:
                    continue
                checked = resolve_workspace_file(root, art.file)
                if checked is None:
                    continue
                direct_fids = file_to_families.get(checked, set())
                for fid in direct_fids:
                    fam_claims[fid].add(node.id)
                is_dir_art = (root / checked).is_dir()
                if is_dir_art:
                    checked_dir = checked.rstrip("/")
                    if not checked_dir or checked_dir == ".":
                        continue
                    dir_prefix = checked_dir + "/"
                    matched_inside = False
                    for dprefix, fids in dir_to_families.items():
                        if dprefix == checked_dir or dprefix.startswith(dir_prefix):
                            matched_inside = True
                            for fid in fids:
                                fam_claims[fid].add(node.id)
                    for fpath, fids in file_to_families.items():
                        if fpath.startswith(dir_prefix):
                            matched_inside = True
                            for fid in fids:
                                fam_claims[fid].add(node.id)
                    if not matched_inside and not any(
                        fpath.startswith(dir_prefix) for fpath in all_scanned_files
                    ):
                        enclosing = [
                            dprefix
                            for dprefix in dir_to_families
                            if checked_dir.startswith(dprefix + "/")
                        ]
                        if enclosing:
                            most_specific = max(enclosing, key=len)
                            if subtree_family_counts.get(most_specific, 0) == 1:
                                for fid in dir_to_families[most_specific]:
                                    fam_claims[fid].add(node.id)
                elif not direct_fids and checked not in all_scanned_files:
                    enclosing = [
                        dprefix
                        for dprefix in dir_to_families
                        if checked.startswith(dprefix + "/")
                    ]
                    if enclosing:
                        most_specific = max(enclosing, key=len)
                        if subtree_family_counts.get(most_specific, 0) == 1:
                            for fid in dir_to_families[most_specific]:
                                fam_claims[fid].add(node.id)

        for fam in eligible:
            cids = sorted(fam_claims.get(fam.family_id, ()))
            is_cov = bool(cids)
            coverage_rows.append(
                CorpusFamilyCoverage(
                    family_id=fam.family_id,
                    label=fam.label,
                    lineage_hint=fam.lineage_hint,
                    claim_ids=cids,
                    covered=is_cov,
                )
            )
            if is_cov:
                covered_families.append(fam.family_id)
            else:
                uncovered_families.append(fam.family_id)

        family_coverage_rate = (
            round(len(covered_families) / len(eligible), 4) if eligible else 1.0
        )

    unillustrated_workspace_figures = False
    if (
        len(active_nodes) >= 6
        and attached_figure_claim_count == 0
        and not figure_source_without_image_ids
    ):
        if inventory is not None:
            unillustrated_workspace_figures = bool(
                inventory.truncated_figure_files
                or any(fam.figure_files for fam in inventory.families)
            )
        else:
            unillustrated_workspace_figures = _workspace_has_renderable_figures(root)

    issues: list[str] = []
    if missing_core_spine:
        issues.append(
            "No core spine claims designated (priority='core'). Select 3-7 foundational claims answering the central question."
        )
    if priority_inflation:
        issues.append(
            f"Priority inflation: {core_count}/{total_claims} claims ({core_share:.0%}) are marked 'core' "
            "(target <= 8 and <= 35%). Demote supporting lemmas and side branches to 'supporting'."
        )
    if core_count >= 2 and not core_spine_connected:
        issues.append(
            f"Disconnected core spine: {', '.join(disconnected_core_ids)} not connected to the main core component within 2 hops."
        )
    if core_count >= 2 and not core_subgraph_connected:
        issues.append(
            f"Disconnected core-only subgraph: {', '.join(core_subgraph_disconnected_ids)} lack direct core-to-core edges to the main core component."
        )
    if cycle_nodes:
        issues.append(f"Dependency cycle detected among: {', '.join(cycle_nodes)}.")
    if causal_cycle_ids and (set(causal_cycle_ids) - set(cycle_nodes)):
        issues.append(
            "Mixed causal cycle detected across dependency/support/refutation/supersession flow among: "
            f"{', '.join(causal_cycle_ids)}."
        )
    if section_cycle_labels:
        issues.append(_section_cycle_warning(section_cycle_labels))
    if reversed_supersedes_edges:
        issues.append(
            f"Reversed or cyclic supersedes edges ({len(reversed_supersedes_edges)}): "
            f"{'; '.join(reversed_supersedes_edges)}. Point supersedes from newer active claim to older retired claim."
        )
    if unmarked_refuted_ids:
        issues.append(
            f"Nodes targeted by refutes without status='refuted': {', '.join(unmarked_refuted_ids)}."
        )
    if question_as_prerequisite_edges:
        issues.append(
            f"Question nodes used as logical prerequisites ({len(question_as_prerequisite_edges)}): "
            f"{'; '.join(question_as_prerequisite_edges)}. Replace with cites or invert to question -> claim."
        )
    if caveat_as_supports_edges:
        issues.append(
            f"Question nodes emitting supports edges ({len(caveat_as_supports_edges)}): "
            f"{'; '.join(caveat_as_supports_edges)}. Use refutes, assumes, or cites instead."
        )
    if priority_inversion_edges:
        issues.append(
            f"Priority inversion edges ({len(priority_inversion_edges)}): "
            f"{'; '.join(priority_inversion_edges)}. Align claim priority with the tier it backs."
        )
    if antiparallel_edge_pairs:
        issues.append(
            f"Antiparallel dependency/support edge pairs ({len(antiparallel_edge_pairs)}): "
            f"{'; '.join(antiparallel_edge_pairs)}. Keep one direction (depends_on/derived_from/assumes "
            "or supports) instead of a redundant bidirectional loop."
        )
    if cluster_hygiene_issues:
        issues.append(
            f"Cluster hygiene issues ({len(cluster_hygiene_issues)}): {'; '.join(cluster_hygiene_issues)}"
        )
    if stub_or_boilerplate_ids:
        issues.append(
            f"Stub or style-only claims ({len(stub_or_boilerplate_ids)}): "
            f"{', '.join(stub_or_boilerplate_ids)}. Fold into a parent claim or attach substantive artifacts."
        )
    if long_core_title_ids:
        issues.append(
            f"Core claim titles exceeding {_MAX_CORE_TITLE_CHARS} plain-text chars ({len(long_core_title_ids)}): "
            f"{', '.join(long_core_title_ids)}. Tighten core titles to <= 68 chars (~6-10 words) so cards never truncate."
        )
    if long_supporting_title_ids:
        issues.append(
            f"Supporting claim titles exceeding {_MAX_SUPPORTING_TITLE_CHARS} plain-text chars ({len(long_supporting_title_ids)}): "
            f"{', '.join(long_supporting_title_ids)}. Tighten to <= 68 chars in plain sentence case."
        )
    if compound_title_ids:
        issues.append(
            f"Title-Case 'and' bundle titles ({len(compound_title_ids)}): "
            f"{', '.join(compound_title_ids)}. Rewrite as plain sentence-case statements (Subject + verb) stating the result or logical role (or split if two independent claims)."
        )
    if meta_verb_title_ids:
        issues.append(
            f"Titles starting with imperative meta-verbs ({len(meta_verb_title_ids)}): "
            f"{', '.join(meta_verb_title_ids)}. Rewrite as plain declarative statements ('X causes Y', not 'Prove/Show/Define X')."
        )
    if verbose_edge_notes:
        issues.append(
            f"Verbose edge notes exceeding {_MAX_EDGE_NOTE_CHARS} chars or 1 sentence ({len(verbose_edge_notes)}): "
            f"{'; '.join(verbose_edge_notes)}. Leave blank when obvious from titles, or state what passes across the arrow in <= 10 plain words."
        )
    if figure_source_without_image_ids:
        pairs = [
            f"{cid} -> {figure_source_suggestions[cid]}"
            for cid in figure_source_without_image_ids[:6]
        ]
        suffix = (
            f" (+{len(figure_source_without_image_ids) - 6} more)"
            if len(figure_source_without_image_ids) > 6
            else ""
        )
        issues.append(
            f"Claims citing figure captions/scripts/folders without renderable figures ({len(figure_source_without_image_ids)}): "
            f"{'; '.join(pairs)}{suffix}. Attach the .png/.svg image or standalone TikZ .tex figure so it previews on the Knowledge Map."
        )
    elif unillustrated_workspace_figures:
        issues.append(
            "Zero claims attach renderable figures (.png/.svg or standalone TikZ .tex) even though figures exist "
            "in the workspace. Attach key plots/schematics directly to the claims they illustrate."
        )
    if uncaptioned_figure_claim_ids:
        preview = ", ".join(uncaptioned_figure_claim_ids[:6])
        extra = (
            f" (+{len(uncaptioned_figure_claim_ids) - 6} more)"
            if len(uncaptioned_figure_claim_ids) > 6
            else ""
        )
        issues.append(
            f"Active claims with uncaptioned figures ({len(uncaptioned_figure_claim_ids)}): "
            f"{preview}{extra}. Add a figure artifact label or log_study_run figure_captions explaining "
            "axes (units/denominators), plotted series/controls, and fixed setup."
        )
    if duplicate_caption_claim_ids:
        preview = ", ".join(duplicate_caption_claim_ids[:6])
        extra = (
            f" (+{len(duplicate_caption_claim_ids) - 6} more)"
            if len(duplicate_caption_claim_ids) > 6
            else ""
        )
        issues.append(
            f"Active claims whose figure caption duplicates summary verbatim ({len(duplicate_caption_claim_ids)}): "
            f"{preview}{extra}. Keep figure captions complementary (what is plotted, symbols/keys, and a short takeaway)."
        )
    if dense_numeric_statement_ids:
        preview = ", ".join(dense_numeric_statement_ids[:6])
        extra = (
            f" (+{len(dense_numeric_statement_ids) - 6} more)"
            if len(dense_numeric_statement_ids) > 6
            else ""
        )
        issues.append(
            f"Active claims with dense inline numeric walls in prose ({len(dense_numeric_statement_ids)}): "
            f"{preview}{extra}. Keep convergence ladders and multi-instance sweeps in figures or linked Lab Notes, "
            "and focus claim prose on the physical mechanism and headline numbers."
        )
    if undefined_shorthand_claim_ids:
        preview = ", ".join(undefined_shorthand_claim_ids[:6])
        extra = (
            f" (+{len(undefined_shorthand_claim_ids) - 6} more)"
            if len(undefined_shorthand_claim_ids) > 6
            else ""
        )
        issues.append(
            f"Active claims with unexplained local shorthand or raw code identifiers ({len(undefined_shorthand_claim_ids)}): "
            f"{preview}{extra}. Define every non-standard acronym or symbol in conventions.yaml, an upstream prerequisite "
            "claim, or locally before use, and replace raw code identifiers with plain physics terms."
        )
    if epistemic_tension_ids:
        severe_tension_ids = [
            cid
            for cid in epistemic_tension_ids
            if nodes_by_id[cid].status in _SEVERE_TENSION_STATUSES
            or (
                staleness_map.get(cid) is not None
                and staleness_map[cid].level == "direct"
            )
        ]
        if severe_tension_ids:
            pending_draft_ids = [
                cid for cid in epistemic_tension_ids if cid not in severe_tension_ids
            ]
            if pending_draft_ids:
                issues.append(
                    f"Epistemic tension in core support cone ({len(epistemic_tension_ids)} unresolved/flagged claims: "
                    f"stale/refuted/quarantined={', '.join(severe_tension_ids)}; "
                    f"unverified draft={', '.join(pending_draft_ids)})."
                )
            else:
                issues.append(
                    f"Epistemic tension in core support cone ({len(epistemic_tension_ids)} unresolved/flagged claims): "
                    f"{', '.join(epistemic_tension_ids)}."
                )
        else:
            has_questions = any(
                nodes_by_id[cid].kind == ClaimKind.QUESTION for cid in epistemic_tension_ids
            )
            label = (
                "Unverified draft/question items" if has_questions else "Unverified draft claims"
            )
            issues.append(
                f"{label} in core support cone ({len(epistemic_tension_ids)} awaiting verification or review): "
                f"{', '.join(epistemic_tension_ids)}."
            )
    if misprioritized_archived_ids:
        issues.append(
            f"Superseded/refuted/quarantined claims left at 'core' priority: {', '.join(misprioritized_archived_ids)}."
        )
    if archived_stale_ids:
        issues.append(
            f"Archived claims marked status='stale' ({len(archived_stale_ids)}): "
            f"{', '.join(archived_stale_ids)}. Set remediated archived claims to status='superseded' or 'refuted' "
            "(reserve 'stale' for active claims needing re-verification)."
        )
    if archived_without_lineage_ids:
        issues.append(
            f"Archived claims lacking incoming supersedes/refutes lineage ({len(archived_without_lineage_ids)}): "
            f"{', '.join(archived_without_lineage_ids)}. Link each archived node via newer --supersedes--> archived, "
            "falsifying evidence --refutes--> archived, or a hard dependency (assumes/depends_on) on a superseded/refuted premise."
        )
    if ungrounded_claim_ids:
        issues.append(
            f"Ungrounded claims (no valid ArtifactRef or broken file paths): {', '.join(ungrounded_claim_ids)}."
        )
    if orphan_claim_ids:
        issues.append(f"Orphan claims with zero edges: {', '.join(orphan_claim_ids)}.")
    if uncovered_families:
        preview = ", ".join(uncovered_families[:10])
        suffix = f" (+{len(uncovered_families) - 10} more)" if len(uncovered_families) > 10 else ""
        issues.append(f"Uncovered corpus families ({len(uncovered_families)}): {preview}{suffix}.")

    return GraphStructureAudit(
        workspace_root=str(root),
        total_claims=total_claims,
        total_edges=total_edges,
        priority_counts=priority_counts,
        status_counts=status_counts,
        cluster_counts=cluster_counts,
        core_share=core_share,
        priority_inflation=priority_inflation,
        missing_core_spine=missing_core_spine,
        core_spine_ids=core_spine_ids,
        core_spine_connected=core_spine_connected,
        disconnected_core_ids=disconnected_core_ids,
        core_subgraph_connected=core_subgraph_connected,
        core_subgraph_disconnected_ids=core_subgraph_disconnected_ids,
        has_dependency_cycle=has_dependency_cycle,
        cycle_nodes=cycle_nodes,
        causal_cycle_ids=causal_cycle_ids,
        section_cycle_labels=section_cycle_labels,
        spine_order_issues=spine_order_issues,
        reversed_supersedes_edges=reversed_supersedes_edges,
        unmarked_refuted_ids=unmarked_refuted_ids,
        question_as_prerequisite_edges=question_as_prerequisite_edges,
        caveat_as_supports_edges=caveat_as_supports_edges,
        priority_inversion_edges=priority_inversion_edges,
        antiparallel_edge_pairs=antiparallel_edge_pairs,
        cluster_hygiene_issues=cluster_hygiene_issues,
        stub_or_boilerplate_ids=stub_or_boilerplate_ids,
        long_core_title_ids=long_core_title_ids,
        long_supporting_title_ids=long_supporting_title_ids,
        compound_title_ids=compound_title_ids,
        meta_verb_title_ids=meta_verb_title_ids,
        verbose_edge_notes=verbose_edge_notes,
        figure_source_without_image_ids=figure_source_without_image_ids,
        figure_source_suggestions=figure_source_suggestions,
        uncaptioned_figure_claim_ids=uncaptioned_figure_claim_ids,
        duplicate_caption_claim_ids=duplicate_caption_claim_ids,
        dense_numeric_statement_ids=dense_numeric_statement_ids,
        undefined_shorthand_claim_ids=undefined_shorthand_claim_ids,
        plot_lint_warnings=plot_lint_warnings,
        attached_figure_claim_count=attached_figure_claim_count,
        unillustrated_workspace_figures=unillustrated_workspace_figures,
        epistemic_tension_ids=epistemic_tension_ids,
        misprioritized_archived_ids=misprioritized_archived_ids,
        archived_stale_ids=archived_stale_ids,
        archived_without_lineage_ids=archived_without_lineage_ids,
        missing_rationale_ids=missing_rationale_ids,
        ungrounded_claim_ids=ungrounded_claim_ids,
        orphan_claim_ids=orphan_claim_ids,
        grounding_rate=grounding_rate,
        family_coverage_rate=family_coverage_rate,
        covered_families=covered_families,
        uncovered_families=uncovered_families,
        corpus_family_coverage=coverage_rows,
        issues=issues,
    )


_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_BACKTRACK_HEADING_RE = re.compile(r"^##\s+\S", re.MULTILINE)


def _count_real_backtrack_entries(backtracks_path: Path) -> int:
    """Count real (non-HTML-comment) backtrack entries in `lemmata/BACKTRACKS.md`."""
    if not backtracks_path.is_file():
        return 0
    try:
        raw_text = backtracks_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0
    stripped = _HTML_COMMENT_RE.sub("", raw_text)
    structured_count = 0
    try:
        structured_count = len(load_backtracks(backtracks_path))
    except Exception:
        structured_count = 0
    heading_count = len(_BACKTRACK_HEADING_RE.findall(stripped))
    return max(structured_count, heading_count)


def compact_structure_warnings(
    audit: GraphStructureAudit,
    *,
    max_warnings: int = 8,
) -> list[str]:
    """Extract concise, high-signal structural warnings suitable for inline `record_claims` replies."""
    warnings: list[str] = []
    if audit.cycle_nodes:
        warnings.append(f"Dependency cycle among: {', '.join(audit.cycle_nodes)}.")
    if audit.causal_cycle_ids and (set(audit.causal_cycle_ids) - set(audit.cycle_nodes)):
        warnings.append(
            f"Mixed causal cycle among: {', '.join(audit.causal_cycle_ids)}."
        )
    if audit.section_cycle_labels:
        warnings.append(_section_cycle_warning(audit.section_cycle_labels))
    for hygiene in audit.cluster_hygiene_issues:
        warnings.append(hygiene)
    if audit.priority_inflation:
        core_count = audit.priority_counts.get(ClaimPriority.CORE.value, 0)
        warnings.append(
            f"Priority inflation: {core_count}/{audit.total_claims} claims ({audit.core_share:.0%}) "
            "are 'core' (target <= 8 and <= 35%)."
        )
    if audit.misprioritized_archived_ids:
        warnings.append(
            f"Superseded/refuted/quarantined claims left at 'core': "
            f"{', '.join(audit.misprioritized_archived_ids)}."
        )
    if audit.archived_stale_ids:
        warnings.append(
            f"Archived claims with status='stale' (use 'superseded'/'refuted'): "
            f"{', '.join(audit.archived_stale_ids)}."
        )
    if audit.ungrounded_claim_ids:
        warnings.append(
            f"Ungrounded claims (missing valid artifact): {', '.join(audit.ungrounded_claim_ids)}."
        )
    if audit.reversed_supersedes_edges:
        warnings.append(
            f"Reversed supersedes edges: {'; '.join(audit.reversed_supersedes_edges)}."
        )
    if audit.unmarked_refuted_ids:
        warnings.append(
            f"Refuted targets without status='refuted': {', '.join(audit.unmarked_refuted_ids)}."
        )
    if audit.question_as_prerequisite_edges:
        warnings.append(
            f"Question nodes used as prerequisites: {'; '.join(audit.question_as_prerequisite_edges)}."
        )
    if audit.caveat_as_supports_edges:
        warnings.append(
            f"Question nodes emitting 'supports': {'; '.join(audit.caveat_as_supports_edges)}."
        )
    if audit.antiparallel_edge_pairs:
        warnings.append(
            f"Antiparallel dependency/support pairs: {'; '.join(audit.antiparallel_edge_pairs)}."
        )
    if len(audit.core_spine_ids) >= 2 and not audit.core_spine_connected:
        warnings.append(
            f"Disconnected core spine: {', '.join(audit.disconnected_core_ids)}."
        )
    if (
        len(audit.core_spine_ids) >= 2
        and not audit.core_subgraph_connected
        and audit.core_subgraph_disconnected_ids
    ):
        warnings.append(
            f"Disconnected core-only subgraph (no direct core-to-core edges): "
            f"{', '.join(audit.core_subgraph_disconnected_ids)}."
        )
    if audit.long_core_title_ids:
        warnings.append(
            f"Core claim titles exceeding {_MAX_CORE_TITLE_CHARS} plain-text chars "
            f"(tighten to <= 68 chars): {', '.join(audit.long_core_title_ids)}."
        )
    if audit.long_supporting_title_ids:
        warnings.append(
            f"Supporting claim titles exceeding {_MAX_SUPPORTING_TITLE_CHARS} plain-text chars "
            f"(tighten to <= 68 chars): {', '.join(audit.long_supporting_title_ids)}."
        )
    if audit.compound_title_ids:
        warnings.append(
            f"Title-Case 'and' bundle titles (rewrite as plain declarative statements, or split): "
            f"{', '.join(audit.compound_title_ids)}."
        )
    if audit.meta_verb_title_ids:
        preview = ", ".join(audit.meta_verb_title_ids[:6])
        extra = f" (+{len(audit.meta_verb_title_ids) - 6} more)" if len(audit.meta_verb_title_ids) > 6 else ""
        warnings.append(
            f"Imperative meta-verb titles (state 'X does Y', not 'Prove/Show/Define X'): {preview}{extra}."
        )
    if audit.verbose_edge_notes:
        preview = "; ".join(audit.verbose_edge_notes[:5])
        extra = f" (+{len(audit.verbose_edge_notes) - 5} more)" if len(audit.verbose_edge_notes) > 5 else ""
        warnings.append(
            f"Verbose edge notes (omit when obvious or trim to <= 10 plain words): {preview}{extra}."
        )
    if audit.figure_source_without_image_ids:
        pairs = [
            f"{cid} -> {audit.figure_source_suggestions[cid]}"
            for cid in audit.figure_source_without_image_ids[:5]
            if cid in audit.figure_source_suggestions
        ]
        extra = (
            f" (+{len(audit.figure_source_without_image_ids) - 5} more)"
            if len(audit.figure_source_without_image_ids) > 5
            else ""
        )
        warnings.append(
            f"Figure notes/folders attached without renderable figures (attach .png/.svg or standalone .tex): "
            f"{'; '.join(pairs)}{extra}."
        )
    elif audit.unillustrated_workspace_figures:
        warnings.append(
            "No claims attach renderable figures (.png/.svg or standalone .tex) despite figures on disk; "
            "attach key plots/schematics from figure_files directly to the claims they illustrate."
        )
    if audit.uncaptioned_figure_claim_ids:
        preview = ", ".join(audit.uncaptioned_figure_claim_ids[:6])
        extra = (
            f" (+{len(audit.uncaptioned_figure_claim_ids) - 6} more)"
            if len(audit.uncaptioned_figure_claim_ids) > 6
            else ""
        )
        warnings.append(
            f"Uncaptioned figures on active claims (add figure artifact label or log_study_run figure_captions "
            f"for axes, units/denominators, controls, and setup): {preview}{extra}."
        )
    if audit.duplicate_caption_claim_ids:
        preview = ", ".join(audit.duplicate_caption_claim_ids[:6])
        extra = (
            f" (+{len(audit.duplicate_caption_claim_ids) - 6} more)"
            if len(audit.duplicate_caption_claim_ids) > 6
            else ""
        )
        warnings.append(
            f"Figure caption duplicates summary verbatim (make caption complementary, not identical): {preview}{extra}."
        )
    if audit.dense_numeric_statement_ids:
        preview = ", ".join(audit.dense_numeric_statement_ids[:6])
        extra = (
            f" (+{len(audit.dense_numeric_statement_ids) - 6} more)"
            if len(audit.dense_numeric_statement_ids) > 6
            else ""
        )
        warnings.append(
            f"Dense inline numeric prose (keep full ladders/sweeps in figures or linked Lab Notes; tell the physics story): {preview}{extra}."
        )
    if audit.undefined_shorthand_claim_ids:
        preview = ", ".join(audit.undefined_shorthand_claim_ids[:6])
        extra = (
            f" (+{len(audit.undefined_shorthand_claim_ids) - 6} more)"
            if len(audit.undefined_shorthand_claim_ids) > 6
            else ""
        )
        warnings.append(
            f"Unexplained local shorthand or code identifiers (define in conventions.yaml, an upstream claim, or locally before use): {preview}{extra}."
        )
    if audit.orphan_claim_ids:
        warnings.append(f"Orphan claims with zero edges: {', '.join(audit.orphan_claim_ids)}.")
    if audit.missing_core_spine and audit.total_claims >= 3:
        warnings.append(
            "No 'core' claims designated yet; mark 3-7 central thesis claims as priority='core'."
        )
    if audit.total_claims >= 5 and audit.workspace_root:
        bt_path = Path(audit.workspace_root) / BACKTRACKS_REL
        if bt_path.is_file() and _count_real_backtrack_entries(bt_path) == 0:
            warnings.append(
                f"{BACKTRACKS_REL} has 0 entries; log ruled-out regimes/models there."
            )
    return warnings[: max(0, int(max_warnings))]


def audit_graph_compact(
    workspace_root: Path | str,
    *,
    max_warnings: int = 8,
    include_corpus_coverage: bool = False,
) -> dict[str, object]:
    """Run deterministic structure audit and return a compact inline summary for `record_claims`."""
    audit = analyze_knowledge_graph(
        workspace_root,
        include_corpus_coverage=include_corpus_coverage,
    )
    return {
        "total_claims": audit.total_claims,
        "total_edges": audit.total_edges,
        "priority_counts": dict(audit.priority_counts),
        "cluster_count": len(audit.cluster_counts),
        "core_spine_ids": list(audit.core_spine_ids),
        "core_subgraph_connected": audit.core_subgraph_connected,
        "core_subgraph_disconnected_ids": list(audit.core_subgraph_disconnected_ids),
        "long_core_title_ids": list(audit.long_core_title_ids),
        "long_supporting_title_ids": list(audit.long_supporting_title_ids),
        "compound_title_ids": list(audit.compound_title_ids),
        "meta_verb_title_ids": list(audit.meta_verb_title_ids),
        "verbose_edge_notes": list(audit.verbose_edge_notes),
        "figure_source_without_image_ids": list(audit.figure_source_without_image_ids),
        "uncaptioned_figure_claim_ids": list(audit.uncaptioned_figure_claim_ids),
        "attached_figure_claim_count": audit.attached_figure_claim_count,
        "unillustrated_workspace_figures": audit.unillustrated_workspace_figures,
        "has_cycles": audit.has_dependency_cycle,
        "section_cycle_labels": list(audit.section_cycle_labels),
        "warnings": compact_structure_warnings(audit, max_warnings=max_warnings),
    }


# ---------------------------------------------------------------------------
# 3. Lightweight Narrative Lenses
# ---------------------------------------------------------------------------


def _build_auto_lens(engine: KnowledgeGraphEngine) -> LensSpec:
    """Derive a zero-config `'auto'` lens from `priority == core` claims + `slice_cone()`."""
    nodes = engine.list_nodes()
    edges = engine.list_edges()
    spine_ids = derive_core_order(nodes, edges)
    spine_set = set(spine_ids)

    cone_ids: set[str] = set()
    for cid in spine_ids:
        cone = engine.slice_cone(cid, include_evidence=True)
        for cn in cone.nodes:
            cone_ids.add(cn.id)

    nodes_by_id = {n.id: n for n in nodes}
    appendix_ids = sorted(
        cid
        for cid in cone_ids
        if cid not in spine_set
        and nodes_by_id[cid].priority == ClaimPriority.SUPPORTING
    )
    in_auto = spine_set | set(appendix_ids)

    deferred_map: dict[str, str] = {}
    for node in nodes:
        if node.id in in_auto or not node.cluster:
            continue
        if node.priority == ClaimPriority.ARCHIVED:
            deferred_map.setdefault(
                node.cluster,
                f"Contains {node.priority.value} work outside auto core spine",
            )

    return LensSpec(
        id="auto",
        title="Auto Core Spine",
        spine=spine_ids,
        appendix=appendix_ids,
        deferred_clusters=[
            {"cluster": cluster, "reason": reason}
            for cluster, reason in sorted(deferred_map.items())
        ],
    )


def save_lens(workspace_root: Path | str, lens: LensSpec) -> Path:
    """Persist a `LensSpec` atomically as plain-text YAML at `lemmata/lenses/<id>.yaml`."""
    safe_id = validate_claim_id(lens.id)
    root = Path(workspace_root).expanduser().resolve()
    target = root / LENSES_REL / f"{safe_id}.yaml"
    payload = lens.model_copy(update={"id": safe_id}).model_dump(mode="json")
    rendered = yaml.safe_dump(
        payload,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )
    _atomic_write_text(target, rendered)
    return target


def load_lenses(
    workspace_root: Path | str,
    *,
    include_auto: bool = True,
) -> list[LensSpec]:
    """Load YAML lenses from `lemmata/lenses/*.yaml` plus an automatic zero-config `'auto'` lens."""
    root = Path(workspace_root).expanduser().resolve()
    lenses_dir = root / LENSES_REL
    loaded: list[LensSpec] = []
    seen_ids: set[str] = set()

    if lenses_dir.is_dir():
        yaml_files = sorted(
            [*lenses_dir.glob("*.yaml"), *lenses_dir.glob("*.yml")],
            key=lambda p: p.name,
        )
        for path in yaml_files:
            try:
                raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError):
                continue
            if not isinstance(raw, Mapping):
                continue
            data = dict(raw)
            data.setdefault("id", path.stem)
            data.setdefault("title", _human_label(str(data["id"])))
            with contextlib.suppress(ValueError):
                validate_claim_id(str(data["id"]))
                spec = LensSpec.model_validate(data)
                if spec.id not in seen_ids:
                    seen_ids.add(spec.id)
                    loaded.append(spec)

    if include_auto and "auto" not in seen_ids:
        engine = KnowledgeGraphEngine(root)
        engine.rebuild_index()
        loaded.insert(0, _build_auto_lens(engine))

    return loaded


def project_lens(
    engine: KnowledgeGraphEngine,
    lens: LensSpec,
    *,
    staleness_by_id: Mapping[str, ClaimStaleness] | None = None,
) -> LensProjection:
    """Project all claims into `{core, supporting, audit_blocked, exploratory, archived, out_of_lens}` without mutating disk."""
    nodes = engine.list_nodes()
    edges = engine.list_edges()
    nodes_by_id = {n.id: n for n in nodes}
    staleness_map = staleness_by_id if staleness_by_id is not None else engine.get_staleness_map()

    spine_ordered: list[str] = []
    missing_ids: list[str] = []
    for cid in lens.spine:
        if cid in nodes_by_id:
            if cid not in spine_ordered:
                spine_ordered.append(cid)
        elif cid not in missing_ids:
            missing_ids.append(cid)

    appendix_set: set[str] = set()
    for cid in lens.appendix:
        if cid in nodes_by_id:
            appendix_set.add(cid)
        elif cid not in missing_ids:
            missing_ids.append(cid)

    spine_set = set(spine_ordered)
    cone_ids: set[str] = set()
    for cid in spine_ordered:
        cone = engine.slice_cone(cid, include_evidence=True)
        for cn in cone.nodes:
            cone_ids.add(cn.id)

    # Identify claims targeted by an active `refutes` edge
    actively_refuted: set[str] = set()
    for edge in edges:
        if edge.kind == EdgeKind.REFUTES and edge.target in nodes_by_id:
            src_node = nodes_by_id.get(edge.source)
            if src_node is None or src_node.status not in {
                EpistemicStatus.REFUTED,
                EpistemicStatus.SUPERSEDED,
            }:
                actively_refuted.add(edge.target)

    deferred_clusters = {
        str(entry.get("cluster", "")).strip()
        for entry in lens.deferred_clusters
        if isinstance(entry, Mapping) and str(entry.get("cluster", "")).strip()
    }

    in_lens_support = cone_ids | appendix_set

    core_out: list[str] = []
    supporting_out: list[str] = []
    audit_blocked_out: list[str] = []
    exploratory_out: list[str] = []
    archived_out: list[str] = []
    out_of_lens_out: list[str] = []

    spine_rank = {cid: idx for idx, cid in enumerate(spine_ordered)}

    for cid, node in sorted(nodes_by_id.items()):
        is_archived = (
            node.priority == ClaimPriority.ARCHIVED
            or node.status == EpistemicStatus.SUPERSEDED
        )
        st = staleness_map.get(cid)
        is_blocked = (
            node.status in _BLOCKING_LENS_STATUSES
            or (st is not None and st.level == "direct")
            or cid in actively_refuted
        )

        if cid in spine_set:
            if is_blocked or is_archived:
                audit_blocked_out.append(cid)
            else:
                core_out.append(cid)
        elif cid in in_lens_support:
            if is_blocked:
                audit_blocked_out.append(cid)
            elif is_archived:
                archived_out.append(cid)
            else:
                supporting_out.append(cid)
        elif is_archived:
            archived_out.append(cid)
        elif node.cluster and node.cluster in deferred_clusters:
            out_of_lens_out.append(cid)
        else:
            out_of_lens_out.append(cid)

    core_out.sort(key=lambda c: spine_rank[c])

    return LensProjection(
        lens_id=lens.id,
        title=lens.title,
        core=core_out,
        supporting=sorted(supporting_out),
        audit_blocked=sorted(audit_blocked_out),
        exploratory=sorted(exploratory_out),
        archived=sorted(archived_out),
        out_of_lens=sorted(out_of_lens_out),
        missing_ids=sorted(missing_ids),
    )
