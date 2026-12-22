"""Spoiler-Free Knowledge Graph Organization Benchmark Lever (`evals/kg_org_benchmark.py`).

Implements the benchmark protocol defined in `docs/canons/KG_ORG_CANON.md`:
1. **Spoiler-Free Corpus Isolation (`prepare_spoiler_free_workspace`):**
   Copies strictly raw research folders from `fluxonium_tree` or `ancilla_opt`
   (read-only on source repos), strips build/VCS caches, skips >10 MB binary blobs,
   sanitizes accidental manuscript/ruling pointer lines while preserving Python/LaTeX
   syntax validity, and verifies `spoiler_hits == 0` across the entire destination.
2. **Three Competing Synthesis Modes:**
   - `baseline`: pre-upgrade monolithic Sonnet agent with upgraded MCP organizer
     tools disallowed and without upgraded organizer system context.
   - `contender_x`: single Chief Editor Sonnet agent with full `lemmata-mcp`
     and upgraded `physics_context.md` + `SKILL.md`.
   - `contender_y`: reusable 4-stage Hierarchical Editorial Board pipeline from
     `lemmata_kg.synthesizer.run_editorial_board_synthesis`.
3. **Deterministic Structural Hard Gates, Real-Graph Playwright Audit & Review Bundle:**
   Evaluates all canon hard gates, renders 6 live dark-theme screenshots of the
   generated graph via `evals.ui_hillclimb` helpers, and writes `kg_org_metrics.json`
   and an anonymized, spoiler-free `review_bundle.md`.

CLI:
    python -m evals.kg_org_benchmark --project fluxonium_tree|ancilla_opt \\
        --mode baseline|contender_x|contender_y --out evals/runs/<dir> [--dry-run] [--skip-ui]
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypedDict

from lemmata_cli.view_server import create_view_server
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    ClaimPriority,
    ConventionLock,
    LemmataConfig,
    save_conventions,
    save_lemmata_config,
)
from lemmata_kg import (
    CorpusInventory,
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    scan_research_corpus,
)
from lemmata_kg.organizer import _canonical_file_cap
from lemmata_kg.synthesizer import (
    AgentBackend,
    ClaudeRunner,
    _default_claude_runner,
    build_agent_command,
    build_workbench_mcp_config,
    count_invalid_claim_files,
    count_mcp_tool_errors,
    count_plugin_source_dives,
    ensure_main_paper_lens,
    load_workbench_system_context,
    parse_claude_stream_json,
    run_cold_referee_polish,
    run_editorial_board_synthesis,
)
from playwright.sync_api import sync_playwright

from evals.ui_hillclimb import (
    CHROME_BINARY,
    DOM_AUDIT_JS,
    _attach_page_monitors,
    _click_first_matching,
    _find_raw_latex_leaks,
    _measure_map_tier_metrics,
    bundle_acpira_panel_js,
    resolve_acpira_panel_tsx,
    start_acpira_panel_server,
)

ProjectName = Literal["fluxonium_tree", "ancilla_opt"]
SynthesisMode = Literal["baseline", "contender_x", "contender_y"]

DEFAULT_MAX_BINARY_BYTES = 10 * 1024 * 1024

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".latex-out",
        ".venv",
        "__pycache__",
        "node_modules",
        ".physics-edit",
        ".ipynb_checkpoints",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".research",
        ".claude",
        ".vscode",
        ".sillon",
        ".scheduled-tasks",
    }
)

_ALWAYS_KEEP_TEXT_SUFFIXES = frozenset(
    {".tex", ".md", ".py", ".ipynb", ".txt", ".yaml", ".yml", ".json", ".png", ".svg"}
)

_BINARY_SKIP_SCAN_SUFFIXES = frozenset(
    {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".bmp",
        ".tif",
        ".tiff",
        ".npy",
        ".npz",
        ".h5",
        ".hdf5",
        ".pkl",
        ".pickle",
        ".dat",
        ".mat",
        ".bin",
        ".zip",
        ".tar",
        ".gz",
        ".xz",
        ".bz2",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".sqlite",
        ".db",
    }
)

_HASH_COMMENT_SUFFIXES = frozenset({".yaml", ".yml", ".sh", ".toml", ".cfg", ".ini", ""})

BASELINE_DISALLOWED_TOOLS: tuple[str, ...] = (
    "mcp__lemmata__survey_research_corpus",
    "mcp__lemmata__record_claims_batch",
    "mcp__lemmata__audit_knowledge_structure",
)

_ABS_HOST_PATH_RE = re.compile(r"/(?:Users|home|private/var/folders)/[^\s\"'`)>\]]+")


@dataclass(frozen=True)
class ProjectIsolationSpec:
    """Declarative spoiler-free isolation spec for one real-world research corpus."""

    project: ProjectName
    default_source_dir: Path
    include_dirs: tuple[str, ...]
    skip_dirs: frozenset[str]
    skip_rel_files: frozenset[str]
    skip_onenote_pdfs: bool
    max_file_bytes: int
    skip_any_oversized: bool
    spoiler_regex: re.Pattern[str]
    strip_ancilla_intro_remark: bool = False


PROJECTS: dict[ProjectName, ProjectIsolationSpec] = {
    "fluxonium_tree": ProjectIsolationSpec(
        project="fluxonium_tree",
        default_source_dir=Path(
            os.environ.get("LEMMATA_BENCH_FLUXONIUM_DIR", "evals/corpora/corpus_a")
        ),
        include_dirs=(
            "Notes",
            "Exploration",
            "Obsolete",
            "Jupyter Notebooks",
            "Figures",
        ),
        skip_dirs=_SKIP_DIRS,
        skip_rel_files=frozenset(),
        skip_onenote_pdfs=False,
        max_file_bytes=DEFAULT_MAX_BINARY_BYTES,
        skip_any_oversized=False,
        spoiler_regex=re.compile(
            r"(?i)\b(?:RULINGS\.md|AGENTS\.md|flux-jumps\.canvas|project-vocabulary\.json|"
            r"research-log/|(?<![A-Za-z0-9_])(?:Sections|Appendices)/[A-Za-z0-9_.-]+)"
        ),
        strip_ancilla_intro_remark=False,
    ),
    "ancilla_opt": ProjectIsolationSpec(
        project="ancilla_opt",
        default_source_dir=Path(
            os.environ.get("LEMMATA_BENCH_ANCILLA_DIR", "evals/corpora/corpus_b")
        ),
        include_dirs=(
            "Content",
            "Archive/old-notes",
            "Code-and-Data",
            "figs",
        ),
        skip_dirs=_SKIP_DIRS,
        skip_rel_files=frozenset(
            {"Content/Supplementary materials/internal-authoring-record.tex"}
        ),
        skip_onenote_pdfs=True,
        max_file_bytes=DEFAULT_MAX_BINARY_BYTES,
        skip_any_oversized=True,
        spoiler_regex=re.compile(
            r"(?i)(?:Manuscript/|Archive/old-manuscript|RULINGS\.md|AGENTS\.md|"
            r"PROGRESS\.md|WRITING_GUIDE\.md|Review Notes|project-vocabulary\.json)"
        ),
        strip_ancilla_intro_remark=True,
    ),
}


class PreparedWorkspace(TypedDict):
    """Summary returned by `prepare_spoiler_free_workspace`."""

    project: str
    source_root: str
    workspace_root: str
    files_copied: int
    files_skipped: int
    bytes_copied: int
    redacted_files: int
    redacted_lines: int
    spoiler_hits: int
    spoiler_hit_locations: list[str]
    included_dirs: list[str]


# ---------------------------------------------------------------------------
# A. Spoiler-Free Corpus Isolation & Sanitization
# ---------------------------------------------------------------------------


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _anonymize_host_paths(text: str) -> str:
    return _ABS_HOST_PATH_RE.sub("<WORKSPACE_PATH>", text)


def _is_binary_file(path: Path) -> bool:
    if path.suffix.lower() in _BINARY_SKIP_SCAN_SUFFIXES:
        return True
    try:
        with path.open("rb") as fh:
            chunk = fh.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def _strip_ancilla_draft_intro_remark(text: str) -> tuple[str, int]:
    """Remove the draft-introduction editorial meta-comment block in `Content/Content.tex`."""
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    removed = 0
    idx = 0
    n = len(lines)
    while idx < n:
        line = lines[idx]
        if re.match(r"^\s*\\paragraph\{Remark:\s*status of this section\.?\}\s*$", line, re.IGNORECASE):
            block_end = idx + 1
            while block_end < n:
                nxt = lines[block_end]
                if not nxt.strip():
                    break
                if re.match(r"^\s*\\(?:paragraph|subparagraph|section|subsection|subsubsection)\b", nxt):
                    break
                block_end += 1
            block_text = "".join(lines[idx:block_end])
            if re.search(r"old-manuscript|manuscript", block_text, re.IGNORECASE):
                removed += block_end - idx
                idx = block_end
                # Also drop one trailing blank separator line cleanly
                if idx < n and not lines[idx].strip():
                    idx += 1
                continue
        out.append(line)
        idx += 1
    return "".join(out), removed


def _sanitize_python_text(text: str, spoiler_re: re.Pattern[str]) -> tuple[str, int]:
    """Redact spoiler lines in `.py` files while guaranteeing valid Python syntax via `ast.parse`."""
    lines = text.splitlines(keepends=True)
    redacted_count = 0
    comment_lines: list[str] = []
    matched_indices: set[int] = set()

    for idx, line in enumerate(lines):
        if spoiler_re.search(line):
            matched_indices.add(idx)
            redacted_count += 1
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
            indent_len = len(line) - len(line.lstrip(" \t"))
            indent = line[:indent_len]
            comment_lines.append(f"{indent}# [redacted-pointer]{eol}")
        else:
            comment_lines.append(line)

    if redacted_count == 0:
        return text, 0

    candidate = "".join(comment_lines)
    try:
        ast.parse(candidate)
        return candidate, redacted_count
    except SyntaxError:
        # Fallback: preserve Python structure (e.g. closing triple quotes) via inline redaction
        inline_lines: list[str] = []
        for idx, line in enumerate(lines):
            if idx in matched_indices:
                inline_lines.append(spoiler_re.sub("[redacted-pointer]", line))
            else:
                inline_lines.append(line)
        fallback = "".join(inline_lines)
        return fallback, redacted_count


def _sanitize_json_obj(obj: Any, spoiler_re: re.Pattern[str]) -> tuple[Any, int]:
    redacted = 0
    if isinstance(obj, dict):
        cleaned_dict: dict[str, Any] = {}
        for k, v in obj.items():
            k_str = str(k)
            if spoiler_re.search(k_str) or k_str == "main.tex":
                redacted += 1
                continue
            new_v, sub_r = _sanitize_json_obj(v, spoiler_re)
            redacted += sub_r
            cleaned_dict[k_str] = new_v
        return cleaned_dict, redacted
    if isinstance(obj, list):
        cleaned_list = []
        for item in obj:
            new_item, sub_r = _sanitize_json_obj(item, spoiler_re)
            redacted += sub_r
            cleaned_list.append(new_item)
        return cleaned_list, redacted
    if isinstance(obj, str):
        if spoiler_re.search(obj):
            return spoiler_re.sub("[redacted-pointer]", obj), 1
        return obj, 0
    return obj, 0


def _sanitize_ipynb_text(text: str, spoiler_re: re.Pattern[str]) -> tuple[str, int]:
    try:
        nb = json.loads(text)
    except json.JSONDecodeError:
        if not spoiler_re.search(text):
            return text, 0
        lines = text.splitlines(keepends=True)
        redacted = sum(1 for ln in lines if spoiler_re.search(ln))
        return spoiler_re.sub("[redacted-pointer]", text), redacted

    if not isinstance(nb, dict) or not isinstance(nb.get("cells"), list):
        cleaned_obj, redacted = _sanitize_json_obj(nb, spoiler_re)
        if redacted == 0:
            return text, 0
        return json.dumps(cleaned_obj, indent=1, ensure_ascii=False) + "\n", redacted

    redacted = 0
    for cell in nb["cells"]:
        if not isinstance(cell, dict):
            continue
        ctype = cell.get("cell_type")
        src = cell.get("source")
        if isinstance(src, list):
            new_src: list[str] = []
            for ln in src:
                s = str(ln)
                if spoiler_re.search(s):
                    redacted += 1
                    if ctype == "code":
                        eol = "\n" if s.endswith("\n") else ""
                        new_src.append(f"# [redacted-pointer]{eol}")
                    # Markdown/raw cell: omit the spoiler line
                else:
                    new_src.append(s)
            cell["source"] = new_src
        elif isinstance(src, str) and spoiler_re.search(src):
            out_lines: list[str] = []
            for s in src.splitlines(keepends=True):
                if spoiler_re.search(s):
                    redacted += 1
                    if ctype == "code":
                        eol = "\n" if s.endswith("\n") else ""
                        out_lines.append(f"# [redacted-pointer]{eol}")
                else:
                    out_lines.append(s)
            cell["source"] = "".join(out_lines)

    # Also catch any residual spoiler strings in notebook metadata/outputs
    nb_clean, extra_redacted = _sanitize_json_obj(nb, spoiler_re)
    redacted += extra_redacted
    if redacted == 0:
        return text, 0
    return json.dumps(nb_clean, indent=1, ensure_ascii=False) + "\n", redacted


def _sanitize_copied_file(
    file_path: Path,
    rel_posix: str,
    spec: ProjectIsolationSpec,
) -> int:
    """Sanitize a single copied file in-place and return the count of redacted lines/entries."""
    if _is_binary_file(file_path):
        return 0
    try:
        original = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0

    suffix = file_path.suffix.lower()
    spoiler_re = spec.spoiler_regex
    redacted = 0
    working = original

    if spec.strip_ancilla_intro_remark and rel_posix == "Content/Content.tex":
        working, extra = _strip_ancilla_draft_intro_remark(working)
        redacted += extra

    if suffix == ".py":
        cleaned, sub_r = _sanitize_python_text(working, spoiler_re)
        redacted += sub_r
        if redacted > 0:
            file_path.write_text(cleaned, encoding="utf-8")
        return redacted

    if suffix == ".ipynb":
        cleaned, sub_r = _sanitize_ipynb_text(working, spoiler_re)
        redacted += sub_r
        if redacted > 0:
            file_path.write_text(cleaned, encoding="utf-8")
        return redacted

    if suffix == ".json":
        if not spoiler_re.search(working):
            return redacted
        try:
            parsed = json.loads(working)
            cleaned_obj, sub_r = _sanitize_json_obj(parsed, spoiler_re)
            redacted += sub_r
            file_path.write_text(
                json.dumps(cleaned_obj, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            return redacted
        except json.JSONDecodeError:
            lines = working.splitlines(keepends=True)
            sub_r = sum(1 for ln in lines if spoiler_re.search(ln))
            redacted += sub_r
            file_path.write_text(spoiler_re.sub("[redacted-pointer]", working), encoding="utf-8")
            return redacted

    if suffix in {".tex", ".bib"}:
        out_lines: list[str] = []
        for line in working.splitlines(keepends=True):
            if spoiler_re.search(line):
                redacted += 1
                eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                out_lines.append(f"% [redacted-pointer]{eol}")
            else:
                out_lines.append(line)
        if redacted > 0:
            file_path.write_text("".join(out_lines), encoding="utf-8")
        return redacted

    if suffix in {".md", ".txt"}:
        out_lines = []
        for line in working.splitlines(keepends=True):
            if spoiler_re.search(line):
                redacted += 1
                continue
            out_lines.append(line)
        if redacted > 0:
            file_path.write_text("".join(out_lines), encoding="utf-8")
        return redacted

    # Other text files (e.g. .yaml, .sh, .toml, .latexmkrc, .csv, .log)
    if not spoiler_re.search(working):
        return redacted
    out_lines = []
    use_hash_comment = suffix in _HASH_COMMENT_SUFFIXES or file_path.name.startswith(".")
    for line in working.splitlines(keepends=True):
        if spoiler_re.search(line):
            redacted += 1
            if use_hash_comment:
                eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
                out_lines.append(f"# [redacted-pointer]{eol}")
            else:
                out_lines.append(spoiler_re.sub("[redacted-pointer]", line))
        else:
            out_lines.append(line)
    if redacted > 0:
        file_path.write_text("".join(out_lines), encoding="utf-8")
    return redacted


def scan_directory_for_spoilers(
    root: Path,
    spoiler_regex: re.Pattern[str],
) -> tuple[int, list[str]]:
    """Scan every non-binary file under `root` for residual spoiler regex matches."""
    resolved = root.expanduser().resolve()
    total_hits = 0
    locations: list[str] = []

    for dirpath, dirnames, filenames in os.walk(resolved):
        dirnames.sort()
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if _is_binary_file(fpath):
                continue
            try:
                text = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = fpath.relative_to(resolved).as_posix()
            for lineno, line in enumerate(text.splitlines(), 1):
                matches = spoiler_regex.findall(line)
                if matches:
                    total_hits += len(matches)
                    if len(locations) < 50:
                        locations.append(f"{rel}:{lineno}: {matches[:3]}")
    return total_hits, locations


def _get_project_spec(project: str) -> ProjectIsolationSpec:
    spec = next((v for k, v in PROJECTS.items() if k == project), None)
    if spec is None:
        raise ValueError(f"Unknown project {project!r}; expected one of {sorted(PROJECTS)}")
    return spec


def prepare_spoiler_free_workspace(
    project: str,
    dest: Path | str,
    *,
    source_root: Path | str | None = None,
) -> PreparedWorkspace:
    """Create an isolated, sanitized, spoiler-free benchmark workspace (read-only on source)."""
    spec = _get_project_spec(project)

    src_root = (
        Path(source_root).expanduser().resolve()
        if source_root is not None
        else spec.default_source_dir.expanduser().resolve()
    )
    if not src_root.is_dir():
        raise FileNotFoundError(f"Source repository for {project!r} not found: {src_root}")

    dest_root = Path(dest).expanduser().resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    files_copied = 0
    files_skipped = 0
    bytes_copied = 0
    redacted_files = 0
    redacted_lines = 0
    included_dirs_copied: list[str] = []

    for rel_dir in spec.include_dirs:
        src_sub = src_root / rel_dir
        if not src_sub.is_dir():
            continue
        included_dirs_copied.append(rel_dir)

        for dirpath, dirnames, filenames in os.walk(src_sub, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in spec.skip_dirs)
            cur_dir = Path(dirpath)
            for fname in sorted(filenames):
                if fname == ".DS_Store":
                    files_skipped += 1
                    continue
                src_file = cur_dir / fname
                if src_file.is_symlink():
                    try:
                        target_resolved = src_file.resolve(strict=True)
                    except OSError:
                        files_skipped += 1
                        continue
                    if not target_resolved.is_relative_to(src_root) or not target_resolved.is_file():
                        files_skipped += 1
                        continue

                rel_posix = src_file.relative_to(src_root).as_posix()
                if rel_posix in spec.skip_rel_files:
                    files_skipped += 1
                    continue
                if spec.skip_onenote_pdfs and fname.startswith("[Onenote]") and fname.lower().endswith(".pdf"):
                    files_skipped += 1
                    continue

                try:
                    fsize = src_file.stat().st_size
                except OSError:
                    files_skipped += 1
                    continue

                ext = src_file.suffix.lower()
                if fsize > spec.max_file_bytes and (
                    spec.skip_any_oversized or ext not in _ALWAYS_KEEP_TEXT_SUFFIXES
                ):
                    files_skipped += 1
                    continue

                dst_file = dest_root / rel_posix
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
                files_copied += 1
                bytes_copied += fsize

                r_lines = _sanitize_copied_file(dst_file, rel_posix, spec)
                if r_lines > 0:
                    redacted_files += 1
                    redacted_lines += r_lines

    # Initialize neutral workspace config and empty claims directory (zero paper title leakage)
    save_conventions(ConventionLock(), dest_root / "conventions.yaml")
    save_lemmata_config(
        LemmataConfig(project_name="research-corpus", domain="superconducting-qubits"),
        dest_root / "lemmata.yaml",
    )
    (dest_root / "knowledge" / "claims").mkdir(parents=True, exist_ok=True)

    # Full destination spoiler audit
    spoiler_hits, hit_locations = scan_directory_for_spoilers(dest_root, spec.spoiler_regex)
    if spoiler_hits > 0:
        raise RuntimeError(
            f"Spoiler isolation failed for {project!r}: {spoiler_hits} match(es) remain "
            f"(first hits: {hit_locations[:5]})"
        )

    return PreparedWorkspace(
        project=spec.project,
        source_root=str(src_root),
        workspace_root=str(dest_root),
        files_copied=files_copied,
        files_skipped=files_skipped,
        bytes_copied=bytes_copied,
        redacted_files=redacted_files,
        redacted_lines=redacted_lines,
        spoiler_hits=spoiler_hits,
        spoiler_hit_locations=hit_locations,
        included_dirs=included_dirs_copied,
    )


# ---------------------------------------------------------------------------
# B. Competing Synthesis Modes (`baseline`, `contender_x`, `contender_y`)
# ---------------------------------------------------------------------------


def _build_baseline_prompt() -> str:
    return (
        "Please organize all research work in this workspace into a Living Knowledge Graph under "
        "`knowledge/claims/` using the available physics workbench tools.\n\n"
        "Survey the notes, derivations, notebooks, scripts, explorations, and older/obsolete "
        "drafts in this directory. Record the physical findings, theorems, derivations, supporting "
        "numerical/analytical evidence, and any dropped or superseded approaches as atomic claims "
        "under `knowledge/claims/`, linked with typed edges (`depends_on`, `supports`, `assumes`, "
        "`supersedes`, `refutes`) and grounded to existing workspace-relative file paths. Record "
        "ruled-out physical regimes in `knowledge/BACKTRACKS.md` where appropriate."
    )


def _build_contender_x_prompt() -> str:
    return (
        "Organize this entire physics research workspace into a prioritized Living Knowledge Graph "
        "under `knowledge/claims/`.\n\n"
        "Workflow (Incremental Write-Early Rhythm — NEVER hold all claims until the final turn!):\n"
        "1. Start with `survey_research_corpus` to see every active, exploratory, script, archive, "
        "and obsolete workstream at equalized token weight. Combine related file inspections into compact "
        "reads instead of 20+ serial one-file shell calls.\n"
        "2. **Commit incrementally in 3–4 focused `record_claims_batch` calls (~15–20 claims each):**\n"
        "   - **Batch 1 (within your first 8–10 tool calls):** After reading the primary canonical notes, "
        "immediately commit the `core` spine (3–7 claims) plus foundational `supporting` definitions, "
        "lemmas, and derivations.\n"
        "   - **Batch 2:** Inspect remaining active, verification/audit, and exploratory/application "
        "workstreams and commit their `supporting` and `exploratory` claims.\n"
        "   - **Batch 3:** Inspect obsolete and superseded draft history, commit `archived`/`refuted` "
        "claims with atomic counterexample `refutes` and `newer --supersedes--> older` links, write "
        "`knowledge/BACKTRACKS.md`, and run `audit_knowledge_structure` once to verify and patch any issues.\n"
        "3. Preserve everything learned across the corpus — never discard exploratory, side-application, "
        "or obsolete/superseded work. Assign big-picture `priority` orthogonal to epistemic `status`:\n"
        "   - `core`: 3–7 foundational claims with sequential `spine_order` (`1..K`) answering the "
        "project's central research question (`core_share <= 0.35`), focused on primary thesis results "
        "without over-bundling auxiliary/ruled-out appendix constructions. Keep each `core` title concise "
        "(`<= 68` chars, ~6–10 words so cards never truncate) and connect `core` claims directly by "
        "core-to-core edges so the `core`-only subgraph is a single connected spine.\n"
        "   - `supporting`: formal proofs, lemmas, methods, numerical verification, and caveat/audit studies "
        "backing `core` or other `supporting` claims (do not mark exploratory helpers as `supporting`).\n"
        "   - `exploratory`: side applications, downstream extensions, and unfinished investigations.\n"
        "   - `archived`: obsolete drafts, abandoned schemes, and superseded/falsified framings "
        "(`status='superseded'` or `'refuted'`, never `'stale'`), each linked by an explicit incoming "
        "`newer --supersedes--> older` or `analytic/numeric --refutes--> archived(status='refuted')` edge "
        "(never merely `cites`).\n"
        "4. Enforce strict edge, DAG, and cluster hygiene:\n"
        "   - `supersedes` ALWAYS points newer/active -> older/retired (never reversed, never paired with reverse `cites`/`depends_on`).\n"
        "   - Forbid redundant antiparallel loops (`A --depends_on/derived_from/assumes--> B` with `B --supports--> A`); "
        "never hardcode mutable `'Core N'` indices in edge notes (use concepts/titles instead); point "
        "`synthesis --assumes/depends_on--> evaluation_criteria` (not criteria citing synthesis).\n"
        "   - Every target of `refutes` MUST have `status='refuted'`; never target a `question` with `depends_on`/`derived_from`/`assumes`; "
        "`question` nodes must never emit `supports` (use `refutes`, `assumes`, or `cites`).\n"
        "   - Build layered `assumption -> analytic -> numeric/core` chains where warranted instead of flat stars.\n"
        "   - Group into 3–7 concise Title-Case conceptual clusters (zero singletons, zero raw kebab-case slugs).\n"
        "   - Attach real `.png`/`.svg` workspace plots via `ArtifactRef(file=..., role='figure')` on the claims they "
        "illustrate instead of empty diagram-inventory nodes; fold tiny stubs (< 180 B) or pure style files into parent claims.\n"
        "5. Write card-ready, self-contained, dimensionally consistent statements across all tiers:\n"
        "   - Write a crisp 1-2 sentence `summary` (target `<= 180` chars) stating the actual claim/result on every node, "
        "open every statement with the physical punchline, and break "
        "long statements into short readable paragraphs (no walls of text).\n"
        "   - On every `core` and `analytic` claim, state the governing equation or bound, define every "
        "symbol inline, state explicit conditions, reconcile cross-file convention conflicts, and verify dimensional "
        "homogeneity and asymptotic scaling exponents from first principles (e.g., $\\omega \\sim \\sqrt{K/M}$, "
        "bulk vs average scaling, parallel energy/coupling terms).\n"
        "   - Use proper `$...$` LaTeX consistently across ALL claims including `archived` (never raw ASCII-TeX "
        "outside `$...$`), avoid literal Markdown backticks around filenames in statements, and populate concise "
        "human-readable or valid `$...$` `regime` dicts on `core` and key `supporting` claims (no `snake_case` slugs "
        "or bare `{}` outside `$...$`).\n"
        "6. Calibrate `status` uniformly across derivation cones: apply ONE verification rubric across theorems, "
        "lemmas, and audits (never mark constituent lemmas `verified` while marking the theorem built from them "
        "`proposed` for the same review caveat, nor an exploratory ansatz `verified` while its parent numerical "
        "study is `proposed`). Use `verified` for genuinely verified grounded definitions, conventions, closed-form "
        "analytical identities (`kind='analytic'`), and grounded definitions/regimes (`kind='assumption'`); "
        "strictly require a passing verification receipt for `kind='numeric'`, never verify `kind='question'`, "
        "and reserve `proposed` for genuinely unverified, conditional, "
        "by-inspection, or unaudited numerical claims; reserve `stale` strictly for *active* claims needing "
        "re-verification (never `archived` claims); mark falsified targets `refuted` and retired/remediated archived "
        "items `superseded` or `refuted`. Record ruled-out directions in `knowledge/BACKTRACKS.md`.\n"
        "7. Provide concise `priority_rationale` on every `core` and `archived` claim, ground every claim to existing "
        "workspace-relative file paths via `record_claims_batch`, then run `audit_knowledge_structure` and resolve EVERY "
        "reported issue before finishing."
    )


def _run_single_agent_mode(
    workspace_root: Path,
    *,
    mode: Literal["baseline", "contender_x"],
    backend: AgentBackend = "claude",
    model: str = "sonnet",
    transcript_dir: Path | None = None,
    timeout_s: int = 480,
    runner: ClaudeRunner | None = None,
    write_lens: bool = True,
    include_invalid_claims: bool = True,
) -> dict[str, Any]:
    root = workspace_root.expanduser().resolve()
    invoke = runner or _default_claude_runner
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(root)

    with tempfile.TemporaryDirectory(prefix=f"lemmata-kg-{mode}-mcp-") as tmp_mcp:
        mcp_cfg = build_workbench_mcp_config(root, Path(tmp_mcp) / "mcp_config.json")
        prompt = _build_baseline_prompt() if mode == "baseline" else _build_contender_x_prompt()
        sys_ctx = "" if mode == "baseline" else load_workbench_system_context()
        argv = build_agent_command(
            backend,
            prompt,
            workspace_root=root,
            model=model,
            system_context=sys_ctx,
            mcp_config_path=mcp_cfg,
            with_mcp=True,
            disallowed_tools=BASELINE_DISALLOWED_TOOLS if mode == "baseline" else (),
        )

        res = invoke(argv, root, env, timeout_s)

    reply, tool_calls = parse_claude_stream_json(res.stdout)
    dives = count_plugin_source_dives(tool_calls)
    mcp_errors = count_mcp_tool_errors(tool_calls)
    invalid_claim_count = count_invalid_claim_files(root)[0] if include_invalid_claims else 0
    error_count = (1 if res.exit_code != 0 else 0) + mcp_errors + invalid_claim_count

    if mode == "contender_x" and write_lens:
        ensure_main_paper_lens(root)

    transcript_paths: dict[str, str] = {}
    if transcript_dir is not None:
        transcript_dir.mkdir(parents=True, exist_ok=True)
        jsonl_path = transcript_dir / f"{mode}.jsonl"
        jsonl_path.write_text(res.stdout, encoding="utf-8")
        if res.stderr:
            (transcript_dir / f"{mode}.stderr.log").write_text(res.stderr, encoding="utf-8")
        (transcript_dir / f"{mode}.reply.md").write_text(reply + "\n", encoding="utf-8")
        (transcript_dir / f"{mode}.tool_calls.json").write_text(
            json.dumps(tool_calls, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        transcript_paths[mode] = str(jsonl_path)

    return {
        "wall_seconds": round(res.wall_seconds, 3),
        "exit_code": res.exit_code,
        "tool_calls": tool_calls,
        "tool_calls_count": len(tool_calls),
        "error_count": error_count,
        "plugin_source_dive_count": dives,
        "transcript_paths": transcript_paths,
        "stage_wall_seconds": {mode: round(res.wall_seconds, 3)},
    }


# ---------------------------------------------------------------------------
# C. Real-Graph Playwright Renderer (`render_generated_kg_screenshots`)
# ---------------------------------------------------------------------------


def _pick_inspector_claim_info(workspace_root: Path) -> tuple[str | None, int]:
    eng = KnowledgeGraphEngine(workspace_root)
    eng.rebuild_index()
    nodes = eng.list_nodes()
    if not nodes:
        return None, 0
    core_nodes = [n for n in nodes if n.priority == ClaimPriority.CORE]
    if core_nodes:
        core_nodes.sort(key=lambda n: (n.spine_order if n.spine_order is not None else 9999, n.id))
        return str(core_nodes[0].id), len(nodes)
    nodes.sort(key=lambda n: n.id)
    return str(nodes[0].id), len(nodes)


def _is_inspector_open(page: Any) -> bool:
    """Return True iff the Side Inspector drawer (`.wb-inspector`) is visible with non-empty text."""
    insp = page.locator(".wb-inspector").first
    try:
        if not insp.is_visible(timeout=1000):
            return False
        text = insp.inner_text(timeout=1000) or ""
        return bool(text.strip())
    except Exception:
        return False


def render_generated_kg_screenshots(
    workspace_root: Path | str,
    screenshots_dir: Path | str,
) -> dict[str, Any]:
    """Render 6 dark-theme screenshots of the REAL generated KG and audit UI invariants."""
    ws = Path(workspace_root).expanduser().resolve()
    shots_dir = Path(screenshots_dir).expanduser().resolve()
    shots_dir.mkdir(parents=True, exist_ok=True)

    target_claim_id, total_claims = _pick_inspector_claim_info(ws)

    knowledge_tsx = resolve_acpira_panel_tsx("knowledge")
    acpira_bundles = {"knowledge": bundle_acpira_panel_js(knowledge_tsx)}
    acpira_srv, acpira_url = start_acpira_panel_server(ws, acpira_bundles)

    view_srv = create_view_server(ws, host="127.0.0.1", port=0)
    view_port = view_srv.server_address[1]
    view_url = f"http://127.0.0.1:{view_port}"
    view_thread = threading.Thread(target=view_srv.serve_forever, daemon=True)
    view_thread.start()

    raw_latex_leaks: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    katex_ellipsis_clips: list[dict[str, Any]] = []
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []
    csp_violations: list[Any] = []
    broken_images = 0
    inspector_opened = False
    tier_metrics: dict[str, Any] = {}
    screenshots: list[str] = []

    def _audit_dom(surface: str, audit: dict[str, Any]) -> None:
        nonlocal broken_images
        leaks = _find_raw_latex_leaks(audit.get("visibleTexts", []))
        for leak in leaks:
            raw_latex_leaks.append({"surface": surface, "leak": leak})
        for img in audit.get("images", []):
            if not (img.get("complete") and int(img.get("naturalWidth", 0)) > 0):
                broken_images += 1
        for vio in audit.get("cspViolations", []):
            csp_violations.append({"surface": surface, "violation": vio})

    def _record_tier(surface: str, metrics: dict[str, Any]) -> None:
        tier_metrics[surface] = metrics
        for ov in metrics.get("overlaps", []):
            overlaps.append({"surface": surface, **ov})
        for clip in metrics.get("katexEllipsisClips", []):
            katex_ellipsis_clips.append({"surface": surface, **clip})

    try:
        launch_kwargs: dict[str, Any] = {"headless": True}
        if CHROME_BINARY.is_file():
            launch_kwargs["executable_path"] = str(CHROME_BINARY)

        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            try:
                ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                page = ctx.new_page()
                c_errs, p_errs, f_reqs = _attach_page_monitors(page)
                page.add_init_script("localStorage.setItem('lemmata-view-theme', 'dark');")
                page.goto(f"{view_url}/?tab=knowledge&theme=dark", wait_until="networkidle")
                page.wait_for_timeout(1000)

                meso_shot = shots_dir / "workbench_knowledge_meso_dark.png"
                page.screenshot(path=str(meso_shot))
                screenshots.append(str(meso_shot))
                _record_tier("meso", _measure_map_tier_metrics(page))
                _audit_dom("workbench_knowledge_meso", page.evaluate(DOM_AUDIT_JS))

                _click_first_matching(
                    page,
                    ["button.wb-dock-btn:has-text('Macro')", "button:has-text('Macro')"],
                    timeout_ms=1500,
                )
                page.wait_for_timeout(550)
                macro_shot = shots_dir / "workbench_knowledge_macro_dark.png"
                page.screenshot(path=str(macro_shot))
                screenshots.append(str(macro_shot))
                _record_tier("macro", _measure_map_tier_metrics(page))
                _audit_dom("workbench_knowledge_macro", page.evaluate(DOM_AUDIT_JS))

                _click_first_matching(
                    page,
                    ["button.wb-dock-btn:has-text('Micro')", "button:has-text('Micro')"],
                    timeout_ms=1500,
                )
                page.wait_for_timeout(550)
                micro_shot = shots_dir / "workbench_knowledge_micro_dark.png"
                page.screenshot(path=str(micro_shot))
                screenshots.append(str(micro_shot))
                _record_tier("micro", _measure_map_tier_metrics(page))
                _audit_dom("workbench_knowledge_micro", page.evaluate(DOM_AUDIT_JS))

                _click_first_matching(
                    page,
                    ["button.wb-dock-btn:has-text('Meso')", "button:has-text('Meso')"],
                    timeout_ms=1500,
                )
                page.wait_for_timeout(500)
                main_clicked = _click_first_matching(
                    page,
                    [
                        "button.wb-scope-btn:has-text('Core + Supporting')",
                        "button:has-text('Core + Supporting')",
                    ],
                    timeout_ms=1500,
                )
                page.wait_for_timeout(500)
                main_shot = shots_dir / "workbench_knowledge_main_scope_dark.png"
                page.screenshot(path=str(main_shot))
                screenshots.append(str(main_shot))
                main_metrics = _measure_map_tier_metrics(page)
                _record_tier("main_scope", main_metrics)
                _audit_dom("workbench_knowledge_main_scope", page.evaluate(DOM_AUDIT_JS))

                inspector_selectors: list[str] = []
                if target_claim_id:
                    inspector_selectors.extend(
                        [
                            f"[data-claim-id='{target_claim_id}']",
                            f"[data-id='{target_claim_id}']",
                        ]
                    )
                inspector_selectors.extend([".wb-claim-card", ".react-flow__node-claimCard"])
                selected_claim_id: str | None = None
                if total_claims > 0:
                    has_main_cards = int(main_metrics.get("cardCount") or 0) > 0
                    attempts: list[tuple[str | None, str | None]] = []
                    if has_main_cards:
                        attempts.extend([(None, None), (None, "Micro")])
                    if main_clicked:
                        attempts.extend([("All", "Micro"), ("All", "Meso")])
                    else:
                        attempts.extend([(None, "Micro"), (None, "Meso")])

                    for scope_btn, tier_btn in attempts:
                        if scope_btn is not None:
                            _click_first_matching(
                                page,
                                [f"button.wb-scope-btn:has-text('{scope_btn}')"],
                                timeout_ms=1500,
                            )
                            page.wait_for_timeout(450)
                        if tier_btn is not None:
                            _click_first_matching(
                                page,
                                [f"button.wb-dock-btn:has-text('{tier_btn}')"],
                                timeout_ms=1500,
                            )
                            page.wait_for_timeout(550)
                        _click_first_matching(page, inspector_selectors, timeout_ms=1800)
                        page.wait_for_timeout(450)
                        inspector_opened = _is_inspector_open(page)
                        if inspector_opened:
                            selected_claim_id = page.evaluate(
                                "() => document.querySelector('.wb-claim-card.is-selected')?.getAttribute('data-claim-id') || null"
                            )
                            break

                insp_shot = shots_dir / "workbench_knowledge_inspector_dark.png"
                page.screenshot(path=str(insp_shot))
                screenshots.append(str(insp_shot))
                _audit_dom("workbench_knowledge_inspector", page.evaluate(DOM_AUDIT_JS))

                console_errors.extend(c_errs)
                page_errors.extend(p_errs)
                failed_requests.extend(f_reqs)
                ctx.close()

                actx = browser.new_context(viewport={"width": 320, "height": 820})
                apage = actx.new_page()
                ac_errs, ap_errs, af_reqs = _attach_page_monitors(apage)
                apage.goto(f"{acpira_url}/host?panel=knowledge&theme=dark", wait_until="networkidle")
                apage.wait_for_timeout(800)

                iframe_el = apage.locator("#acpira-panel").element_handle()
                if iframe_el is not None:
                    frame = iframe_el.content_frame()
                    if frame is not None:
                        frame.wait_for_timeout(500)
                        acp_audit = frame.evaluate(DOM_AUDIT_JS)
                        host_csp = apage.evaluate("() => window.__hostCspViolations || []")
                        if host_csp:
                            acp_audit["cspViolations"] = list(acp_audit.get("cspViolations", [])) + list(host_csp)
                        _audit_dom("acpira_knowledge", acp_audit)

                acp_shot = shots_dir / "acpira_knowledge_dark.png"
                apage.screenshot(path=str(acp_shot), full_page=False)
                screenshots.append(str(acp_shot))

                console_errors.extend(ac_errs)
                page_errors.extend(ap_errs)
                failed_requests.extend(af_reqs)
                actx.close()
            finally:
                browser.close()
    finally:
        acpira_srv.shutdown()
        acpira_srv.server_close()
        view_srv.shutdown()
        view_srv.server_close()

    passed = (
        len(raw_latex_leaks) == 0
        and len(overlaps) == 0
        and len(katex_ellipsis_clips) == 0
        and len(console_errors) == 0
        and len(page_errors) == 0
        and len(csp_violations) == 0
        and broken_images == 0
        and (inspector_opened or total_claims == 0)
    )

    return {
        "passed": passed,
        "inspector_opened": inspector_opened,
        "raw_latex_leaks": raw_latex_leaks,
        "raw_latex_leak_count": len(raw_latex_leaks),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "katex_ellipsis_clips": len(katex_ellipsis_clips),
        "katex_ellipsis_clip_details": katex_ellipsis_clips,
        "broken_images": broken_images,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
        "csp_violations": csp_violations,
        "tier_metrics": tier_metrics,
        "selected_inspector_claim": selected_claim_id or (target_claim_id if inspector_opened else None),
        "screenshots": screenshots,
    }


# ---------------------------------------------------------------------------
# D. Deterministic Hard Gates & Review Bundle Export
# ---------------------------------------------------------------------------


def evaluate_kg_org_hard_gates(
    metrics: Mapping[str, Any],
    *,
    require_ui: bool = False,
) -> tuple[bool, list[str]]:
    """Evaluate all deterministic structural & UI hard gates from `docs/canons/KG_ORG_CANON.md`."""
    failures: list[str] = []

    error_count = int(metrics.get("error_count", 0))
    if error_count != 0:
        failures.append(f"error_count == {error_count} (expected 0)")

    dive_count = int(metrics.get("plugin_source_dive_count", 0))
    if dive_count != 0:
        failures.append(f"plugin_source_dive_count == {dive_count} (expected 0)")

    total_claims = int(metrics.get("total_claims", 0))
    if total_claims <= 0:
        failures.append("total_claims == 0 (expected > 0)")

    grounding_rate = float(metrics.get("grounding_rate", 0.0))
    if grounding_rate < 0.95:
        failures.append(f"grounding_rate == {grounding_rate:.4f} (expected >= 0.95)")

    priority_counts = metrics.get("priority_counts") or {}
    core_count = int(priority_counts.get("core", 0)) if isinstance(priority_counts, Mapping) else 0
    core_share = float(metrics.get("core_share", 0.0))
    priority_inflation = bool(metrics.get("priority_inflation", False))
    if priority_inflation or core_share > 0.35 or core_count < 3 or core_count > 8:
        failures.append(
            f"priority_inflation (core_count={core_count}, core_share={core_share:.4f}, "
            f"flag={priority_inflation}; expected core in [3, 8] and core_share <= 0.35)"
        )

    if bool(metrics.get("missing_core_spine", True)):
        failures.append("missing_core_spine == True")

    if not bool(metrics.get("core_spine_connected", False)):
        failures.append("core_spine_connected == False")

    if not bool(metrics.get("core_subgraph_connected", False)):
        failures.append("core_subgraph_connected == False")

    if bool(metrics.get("has_dependency_cycle", False)):
        failures.append("has_dependency_cycle == True")

    reversed_supersedes = int(metrics.get("reversed_supersedes_count", 0))
    if reversed_supersedes != 0:
        failures.append(f"reversed_supersedes_count == {reversed_supersedes} (expected 0)")

    unmarked_refuted = int(metrics.get("unmarked_refuted_count", 0))
    if unmarked_refuted != 0:
        failures.append(f"unmarked_refuted_count == {unmarked_refuted} (expected 0)")

    question_prereqs = int(metrics.get("question_as_prerequisite_count", 0))
    if question_prereqs != 0:
        failures.append(f"question_as_prerequisite_count == {question_prereqs} (expected 0)")

    caveat_supports = int(metrics.get("caveat_as_supports_count", 0))
    if caveat_supports != 0:
        failures.append(f"caveat_as_supports_count == {caveat_supports} (expected 0)")

    antiparallel_edges = int(metrics.get("antiparallel_edge_count", 0))
    if antiparallel_edges != 0:
        failures.append(f"antiparallel_edge_count == {antiparallel_edges} (expected 0)")

    misprioritized = int(metrics.get("misprioritized_archived_count", 0))
    if misprioritized != 0:
        failures.append(f"misprioritized_archived_count == {misprioritized} (expected 0)")

    archived_stale = int(metrics.get("archived_stale_count", 0))
    if archived_stale != 0:
        failures.append(f"archived_stale_count == {archived_stale} (expected 0)")

    missing_rationale = int(metrics.get("missing_rationale_count", 0))
    if missing_rationale != 0:
        failures.append(f"missing_rationale_count == {missing_rationale} (expected 0)")

    cov_rate = metrics.get("family_coverage_rate")
    if cov_rate is not None and float(cov_rate) < 0.85:
        failures.append(f"family_coverage_rate == {float(cov_rate):.4f} (expected >= 0.85)")

    ui_passed = metrics.get("rendered_ui_passed")
    if ui_passed is False or (require_ui and ui_passed is not True):
        failures.append(f"rendered_ui_passed == {ui_passed!r} (expected True)")

    return len(failures) == 0, failures


def collect_kg_org_metrics(
    workspace_root: Path | str,
    *,
    project: str,
    mode: str,
    wall_seconds: float,
    tool_calls_count: int,
    error_count: int,
    plugin_source_dive_count: int,
    ui_check: Mapping[str, Any] | None = None,
    require_ui: bool = False,
    stage_wall_seconds: Mapping[str, float] | None = None,
    prepared_workspace: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the complete `kg_org_metrics.json` dictionary from disk + execution telemetry."""
    ws = Path(workspace_root).expanduser().resolve()
    audit = analyze_knowledge_graph(ws, include_corpus_coverage=True)
    invalid_count, invalid_files = count_invalid_claim_files(ws)
    total_error_count = int(error_count) + invalid_count

    rendered_ui_passed: bool | None = (
        bool(ui_check.get("passed")) if ui_check is not None else None
    )

    metrics: dict[str, Any] = {
        "schema_version": 1,
        "timestamp": _utc_now(),
        "project": project,
        "mode": mode,
        "error_count": total_error_count,
        "plugin_source_dive_count": int(plugin_source_dive_count),
        "total_claims": audit.total_claims,
        "total_edges": audit.total_edges,
        "priority_counts": dict(audit.priority_counts),
        "status_counts": dict(audit.status_counts),
        "cluster_counts": dict(audit.cluster_counts),
        "core_share": audit.core_share,
        "priority_inflation": audit.priority_inflation,
        "missing_core_spine": audit.missing_core_spine,
        "core_spine_ids": list(audit.core_spine_ids),
        "core_spine_connected": audit.core_spine_connected,
        "disconnected_core_ids": list(audit.disconnected_core_ids),
        "core_subgraph_connected": audit.core_subgraph_connected,
        "core_subgraph_disconnected_ids": list(audit.core_subgraph_disconnected_ids),
        "has_dependency_cycle": audit.has_dependency_cycle,
        "cycle_nodes": list(audit.cycle_nodes),
        "reversed_supersedes_count": len(audit.reversed_supersedes_edges),
        "reversed_supersedes_edges": list(audit.reversed_supersedes_edges),
        "unmarked_refuted_count": len(audit.unmarked_refuted_ids),
        "unmarked_refuted_ids": list(audit.unmarked_refuted_ids),
        "question_as_prerequisite_count": len(audit.question_as_prerequisite_edges),
        "question_as_prerequisite_edges": list(audit.question_as_prerequisite_edges),
        "caveat_as_supports_count": len(audit.caveat_as_supports_edges),
        "caveat_as_supports_edges": list(audit.caveat_as_supports_edges),
        "priority_inversion_count": len(audit.priority_inversion_edges),
        "priority_inversion_edges": list(audit.priority_inversion_edges),
        "antiparallel_edge_count": len(audit.antiparallel_edge_pairs),
        "antiparallel_edge_pairs": list(audit.antiparallel_edge_pairs),
        "cluster_hygiene_issue_count": len(audit.cluster_hygiene_issues),
        "cluster_hygiene_issues": list(audit.cluster_hygiene_issues),
        "stub_or_boilerplate_count": len(audit.stub_or_boilerplate_ids),
        "stub_or_boilerplate_ids": list(audit.stub_or_boilerplate_ids),
        "long_core_title_count": len(audit.long_core_title_ids),
        "long_core_title_ids": list(audit.long_core_title_ids),
        "epistemic_tension_count": len(audit.epistemic_tension_ids),
        "epistemic_tension_ids": list(audit.epistemic_tension_ids),
        "misprioritized_archived_count": len(audit.misprioritized_archived_ids),
        "misprioritized_archived_ids": list(audit.misprioritized_archived_ids),
        "archived_stale_count": len(audit.archived_stale_ids),
        "archived_stale_ids": list(audit.archived_stale_ids),
        "archived_without_lineage_count": len(audit.archived_without_lineage_ids),
        "archived_without_lineage_ids": list(audit.archived_without_lineage_ids),
        "missing_rationale_count": len(audit.missing_rationale_ids),
        "missing_rationale_ids": list(audit.missing_rationale_ids),
        "ungrounded_claim_ids": list(audit.ungrounded_claim_ids),
        "orphan_claim_ids": list(audit.orphan_claim_ids),
        "grounding_rate": audit.grounding_rate,
        "family_coverage_rate": audit.family_coverage_rate,
        "covered_families": list(audit.covered_families),
        "uncovered_families": list(audit.uncovered_families),
        "audit_issues": list(audit.issues),
        "invalid_claim_files": invalid_files,
        "rendered_ui_passed": rendered_ui_passed,
        "wall_seconds": round(float(wall_seconds), 3),
        "tool_calls_count": int(tool_calls_count),
        "stage_wall_seconds": dict(stage_wall_seconds or {}),
    }
    if ui_check is not None:
        metrics["ui_check"] = dict(ui_check)
    if prepared_workspace is not None:
        metrics["prepared_workspace"] = {
            k: v
            for k, v in prepared_workspace.items()
            if k not in {"source_root", "workspace_root"}
        }

    gates_ok, gate_failures = evaluate_kg_org_hard_gates(metrics, require_ui=require_ui)
    metrics["hard_gates_passed"] = gates_ok
    metrics["hard_gate_failures"] = gate_failures
    return metrics


def export_review_bundle(
    workspace_root: Path | str,
    metrics: Mapping[str, Any],
    inventory: CorpusInventory,
    out_dir: Path | str,
) -> tuple[Path, Path]:
    """Write `kg_org_metrics.json` and anonymized, spoiler-free `review_bundle.md`."""
    ws = Path(workspace_root).expanduser().resolve()
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    metrics_path = out / "kg_org_metrics.json"
    metrics_path.write_text(
        json.dumps(dict(metrics), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    eng = KnowledgeGraphEngine(ws)
    eng.rebuild_index()
    nodes = eng.list_nodes()
    edges = eng.list_edges()
    edges_by_src: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        note_sfx = f" ({edge.note})" if edge.note else ""
        edges_by_src[edge.source].append(f"`{edge.kind.value}` -> `{edge.target}`{note_sfx}")

    priority_rank = {
        ClaimPriority.CORE: 0,
        ClaimPriority.SUPPORTING: 1,
        ClaimPriority.EXPLORATORY: 2,
        ClaimPriority.ARCHIVED: 3,
    }
    nodes.sort(
        key=lambda n: (
            priority_rank.get(n.priority, 9),
            n.spine_order if n.spine_order is not None else 9999,
            n.id,
        )
    )

    lines: list[str] = [
        "# Knowledge Graph Organization — Anonymized Cold-Reader Review Bundle",
        "",
        "## 1. Deterministic Metrics & Hard Gates",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| `hard_gates_passed` | `{metrics.get('hard_gates_passed')}` |",
        f"| `error_count` | `{metrics.get('error_count')}` |",
        f"| `plugin_source_dive_count` | `{metrics.get('plugin_source_dive_count')}` |",
        f"| `total_claims` / `total_edges` | `{metrics.get('total_claims')}` / `{metrics.get('total_edges')}` |",
        f"| `priority_counts` | `{json.dumps(metrics.get('priority_counts', {}))}` |",
        f"| `status_counts` | `{json.dumps(metrics.get('status_counts', {}))}` |",
        f"| `core_share` / `priority_inflation` | `{metrics.get('core_share')}` / `{metrics.get('priority_inflation')}` |",
        f"| `missing_core_spine` / `core_spine_connected` | `{metrics.get('missing_core_spine')}` / `{metrics.get('core_spine_connected')}` |",
        f"| `core_subgraph_connected` | `{metrics.get('core_subgraph_connected')}` |",
        f"| `has_dependency_cycle` | `{metrics.get('has_dependency_cycle')}` |",
        f"| `reversed_supersedes_count` / `unmarked_refuted_count` | `{metrics.get('reversed_supersedes_count', 0)}` / `{metrics.get('unmarked_refuted_count', 0)}` |",
        f"| `question_as_prerequisite_count` / `caveat_as_supports_count` | `{metrics.get('question_as_prerequisite_count', 0)}` / `{metrics.get('caveat_as_supports_count', 0)}` |",
        f"| `priority_inversion_count` / `cluster_hygiene_issue_count` / `stub_or_boilerplate_count` | `{metrics.get('priority_inversion_count', 0)}` / `{metrics.get('cluster_hygiene_issue_count', 0)}` / `{metrics.get('stub_or_boilerplate_count', 0)}` |",
        f"| `antiparallel_edge_count` / `long_core_title_count` | `{metrics.get('antiparallel_edge_count', 0)}` / `{metrics.get('long_core_title_count', 0)}` |",
        f"| `archived_stale_count` / `archived_without_lineage_count` | `{metrics.get('archived_stale_count', 0)}` / `{metrics.get('archived_without_lineage_count', 0)}` |",
        f"| `epistemic_tension_count` | `{metrics.get('epistemic_tension_count')}` |",
        f"| `misprioritized_archived_count` | `{metrics.get('misprioritized_archived_count')}` |",
        f"| `missing_rationale_count` | `{metrics.get('missing_rationale_count')}` |",
        f"| `grounding_rate` | `{metrics.get('grounding_rate')}` |",
        f"| `family_coverage_rate` | `{metrics.get('family_coverage_rate')}` |",
        f"| `rendered_ui_passed` | `{metrics.get('rendered_ui_passed')}` |",
        f"| `wall_seconds` / `tool_calls_count` | `{metrics.get('wall_seconds')}` s / `{metrics.get('tool_calls_count')}` |",
        "",
    ]

    gate_failures = list(metrics.get("hard_gate_failures") or [])
    if gate_failures:
        lines.append("### Hard Gate Failures")
        lines.append("")
        for gf in gate_failures:
            lines.append(f"- {gf}")
        lines.append("")

    # Raw Corpus Inventory Table
    lines.extend(
        [
            "## 2. Raw Corpus Inventory",
            "",
            f"Total scanned files: **{inventory.total_scanned_files}** | "
            f"Total families: **{inventory.total_families}** | "
            f"Lineages: `{json.dumps(inventory.lineage_counts)}`",
            "",
            "| family_id | lineage | files | KB | canonical_files | excerpt |",
            "| --- | --- | ---: | ---: | --- | --- |",
        ]
    )
    for fam in inventory.families:
        cap = _canonical_file_cap(fam.lineage_hint)
        canon_str = ", ".join(fam.canonical_files[:cap])
        if len(fam.canonical_files) > cap:
            canon_str += f" (+{len(fam.canonical_files) - cap})"
        safe_canon = canon_str.replace("|", "\\|")
        safe_excerpt = _anonymize_host_paths(fam.excerpt).replace("|", "\\|").replace("\n", " ")[:180]
        lines.append(
            f"| `{fam.family_id}` | `{fam.lineage_hint}` | {fam.total_files} | {fam.total_kb:.1f} | "
            f"{safe_canon} | {safe_excerpt} |"
        )
    lines.append("")

    # Generated Claim Cards
    lines.extend(["## 3. Generated Knowledge Graph Claims", ""])
    if not nodes:
        lines.append("_No claims were generated._")
        lines.append("")
    else:
        for node in nodes:
            spine_tag = f" | spine_order: `{node.spine_order}`" if node.spine_order is not None else ""
            cluster_tag = f" | cluster: `{node.cluster}`" if node.cluster else ""
            lines.append(f"### `{node.id}` — {_anonymize_host_paths(node.title)}")
            lines.append("")
            lines.append(
                f"- **Metadata:** kind=`{node.kind.value}` | priority=`{node.priority.value}`"
                f"{spine_tag} | status=`{node.status.value}`{cluster_tag}"
            )
            if node.priority_rationale.strip():
                lines.append(
                    f"- **Priority rationale:** {_anonymize_host_paths(node.priority_rationale.strip())}"
                )
            lines.append(f"- **Statement:** {_anonymize_host_paths(node.statement.strip())}")
            if node.artifacts:
                art_strs = []
                for art in node.artifacts:
                    parts = []
                    if art.file:
                        parts.append(f"`{_anonymize_host_paths(art.file)}`")
                    if art.role:
                        parts.append(f"({art.role})")
                    if art.run_id:
                        parts.append(f"run={art.run_id}")
                    if art.hdf5_path:
                        parts.append(f"hdf5={art.hdf5_path}")
                    if parts:
                        art_strs.append(" ".join(parts))
                lines.append("- **Artifacts:** " + (", ".join(art_strs) if art_strs else "_none_"))
            else:
                lines.append("- **Artifacts:** _none_")
            node_edges = edges_by_src.get(node.id, [])
            lines.append(
                "- **Outgoing edges:** " + ("; ".join(node_edges) if node_edges else "_none_")
            )
            lines.append("")

    # Backtracks
    lines.extend(["## 4. Ruled-Out Directions (`knowledge/BACKTRACKS.md`)", ""])
    backtracks_path = ws / "knowledge" / "BACKTRACKS.md"
    if backtracks_path.is_file() and backtracks_path.read_text(encoding="utf-8").strip():
        lines.append(_anonymize_host_paths(backtracks_path.read_text(encoding="utf-8").strip()))
    else:
        lines.append("_No backtracks recorded._")
    lines.append("")

    # Screenshots
    lines.extend(["## 5. Rendered Knowledge Map Screenshots", ""])
    ui_check = metrics.get("ui_check") if isinstance(metrics.get("ui_check"), Mapping) else None
    shots = list(ui_check.get("screenshots", [])) if ui_check else []
    if shots:
        for sp in shots:
            shot_path = Path(str(sp))
            try:
                rel_shot = shot_path.resolve().relative_to(out).as_posix()
            except ValueError:
                rel_shot = f"screenshots/{shot_path.name}"
            lines.append(f"- `{rel_shot}`")
    else:
        lines.append("_Screenshots not rendered (UI check skipped or dry run)._")
    lines.append("")

    bundle_text = "\n".join(lines)
    project_name = str(metrics.get("project") or "")
    if project_name in PROJECTS:
        spec = _get_project_spec(project_name)
        bundle_text = spec.spoiler_regex.sub("[redacted-pointer]", bundle_text)

    bundle_path = out / "review_bundle.md"
    bundle_path.write_text(bundle_text, encoding="utf-8")
    return metrics_path, bundle_path


# ---------------------------------------------------------------------------
# End-to-End Benchmark Runner & CLI
# ---------------------------------------------------------------------------


def run_kg_org_benchmark(
    *,
    project: ProjectName,
    mode: SynthesisMode,
    out_dir: Path | str,
    backend: AgentBackend = "claude",
    dry_run: bool = False,
    skip_ui: bool = False,
    source_root: Path | str | None = None,
    timeout_s: int = 480,
    referee_timeout_s: int = 360,
    map_model: str = "haiku",
    editor_model: str = "sonnet",
    pruner_model: str = "sonnet",
    enable_referee: bool = True,
    max_workers: int = 4,
    max_families_per_batch: int = 4,
    runner: ClaudeRunner | None = None,
) -> dict[str, Any]:
    """Execute the full spoiler-free KG organization benchmark run."""
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    ws_dir = out / "workspace"
    if ws_dir.exists():
        shutil.rmtree(ws_dir)

    prepared = prepare_spoiler_free_workspace(project, ws_dir, source_root=source_root)
    inventory = scan_research_corpus(ws_dir, max_families=500)

    if dry_run:
        dry_summary: dict[str, Any] = {
            "dry_run": True,
            "project": project,
            "mode": mode,
            "prepared_workspace": dict(prepared),
            "corpus_inventory": {
                "total_scanned_files": inventory.total_scanned_files,
                "total_families": inventory.total_families,
                "lineage_counts": dict(inventory.lineage_counts),
                "top_families": [
                    {
                        "family_id": fam.family_id,
                        "lineage_hint": fam.lineage_hint,
                        "total_files": fam.total_files,
                        "total_kb": fam.total_kb,
                        "superseded_version_count": fam.superseded_version_count,
                        "size_normalized_centrality": fam.size_normalized_centrality,
                    }
                    for fam in inventory.families[:15]
                ],
            },
        }
        (out / "dry_run_inventory.json").write_text(
            json.dumps(dry_summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return dry_summary

    tx_dir = out / "transcripts"
    if mode == "baseline":
        run_info = _run_single_agent_mode(
            ws_dir,
            mode="baseline",
            backend=backend,
            model=editor_model,
            transcript_dir=tx_dir,
            timeout_s=timeout_s,
            runner=runner,
        )
        wall_s = float(run_info["wall_seconds"])
        tool_calls_count = int(run_info["tool_calls_count"])
        error_count = int(run_info["error_count"])
        dive_count = int(run_info["plugin_source_dive_count"])
        stage_walls = dict(run_info["stage_wall_seconds"])
    elif mode == "contender_x":
        run_info = _run_single_agent_mode(
            ws_dir,
            mode="contender_x",
            backend=backend,
            model=editor_model,
            transcript_dir=tx_dir,
            timeout_s=timeout_s,
            runner=runner,
            write_lens=not enable_referee,
            include_invalid_claims=not enable_referee,
        )
        wall_s = float(run_info["wall_seconds"])
        tool_calls_count = int(run_info["tool_calls_count"])
        error_count = int(run_info["error_count"])
        dive_count = int(run_info["plugin_source_dive_count"])
        stage_walls = dict(run_info["stage_wall_seconds"])
        if enable_referee:
            ref_res = run_cold_referee_polish(
                ws_dir,
                backend=backend,
                model=pruner_model,
                transcript_dir=tx_dir,
                timeout_s=min(timeout_s, referee_timeout_s),
                runner=runner,
            )
            stage2_exec_errors = (1 if ref_res.exit_code != 0 else 0) + count_mcp_tool_errors(
                ref_res.tool_calls
            )
            wall_s = round(wall_s + ref_res.wall_seconds, 3)
            tool_calls_count += ref_res.tool_calls_count
            error_count += stage2_exec_errors
            dive_count += ref_res.plugin_source_dive_count
            stage_walls["cold_referee_polish"] = round(ref_res.wall_seconds, 3)
    elif mode == "contender_y":
        synth = run_editorial_board_synthesis(
            ws_dir,
            map_model=map_model,
            editor_model=editor_model,
            pruner_model=pruner_model,
            max_workers=max_workers,
            max_families_per_batch=max_families_per_batch,
            transcript_dir=tx_dir,
            timeout_s=timeout_s,
            runner=runner,
        )
        wall_s = synth.total_wall_seconds
        tool_calls_count = synth.tool_calls_count
        error_count = synth.error_count
        dive_count = synth.plugin_source_dive_count
        stage_walls = dict(synth.stage_wall_seconds)
    else:
        raise ValueError(f"Unknown mode: {mode!r}")

    ui_check: dict[str, Any] | None = None
    if not skip_ui:
        t_ui = time.perf_counter()
        ui_check = render_generated_kg_screenshots(ws_dir, out / "screenshots")
        stage_walls["ui_render_audit"] = round(time.perf_counter() - t_ui, 3)

    metrics = collect_kg_org_metrics(
        ws_dir,
        project=project,
        mode=mode,
        wall_seconds=wall_s,
        tool_calls_count=tool_calls_count,
        error_count=error_count,
        plugin_source_dive_count=dive_count,
        ui_check=ui_check,
        require_ui=not skip_ui,
        stage_wall_seconds=stage_walls,
        prepared_workspace=prepared,
    )
    export_review_bundle(ws_dir, metrics, inventory, out)
    return metrics


def invoke_logged_mcp_tool(
    out_dir: Path | str,
    tool_name: str,
    arguments: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Invoke one `lemmata-mcp` tool against `<out_dir>/workspace` and log telemetry."""
    out = Path(out_dir).expanduser().resolve()
    ws_dir = out / "workspace"
    if not ws_dir.is_dir():
        raise FileNotFoundError(f"Prepared workspace missing at {ws_dir}")

    srv = build_workbench_mcp_server(ws_dir)
    tools_map = getattr(getattr(srv, "_tool_manager", None), "_tools", {})
    if tool_name not in tools_map:
        raise ValueError(f"Unknown lemmata-mcp tool: {tool_name!r} (available: {sorted(tools_map)})")

    args_dict = dict(arguments or {})
    t0 = time.perf_counter()
    res = tools_map[tool_name].fn(**args_dict)
    dur = round(time.perf_counter() - t0, 3)

    is_err = isinstance(res, Mapping) and bool(res.get("error"))
    tx_dir = out / "transcripts"
    tx_dir.mkdir(parents=True, exist_ok=True)
    log_path = tx_dir / "agy_tool_calls.jsonl"
    record = {
        "ts": _utc_now(),
        "id": f"agy-{int(time.time() * 1000)}",
        "name": f"mcp__lemmata__{tool_name}",
        "input": args_dict,
        "duration_s": dur,
        "is_error": is_err,
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return dict(res) if isinstance(res, Mapping) else {"result": res}


def evaluate_existing_workspace(
    *,
    project: ProjectName,
    mode: SynthesisMode,
    out_dir: Path | str,
    skip_ui: bool = False,
    wall_seconds: float | None = None,
) -> dict[str, Any]:
    """Evaluate an already-populated `<out_dir>/workspace` (e.g., from Antigravity subagents)."""
    out = Path(out_dir).expanduser().resolve()
    ws_dir = out / "workspace"
    if not ws_dir.is_dir():
        raise FileNotFoundError(f"Prepared workspace missing at {ws_dir}")

    ensure_main_paper_lens(ws_dir)
    inventory = scan_research_corpus(ws_dir, max_families=500)

    tx_log = out / "transcripts" / "agy_tool_calls.jsonl"
    tool_calls: list[dict[str, Any]] = []
    if tx_log.is_file():
        for line in tx_log.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("{"):
                try:
                    tool_calls.append(json.loads(s))
                except json.JSONDecodeError:
                    continue

    dives = count_plugin_source_dives(tool_calls)
    mcp_errors = count_mcp_tool_errors(tool_calls)
    invalid_claim_count, _ = count_invalid_claim_files(ws_dir)
    error_count = mcp_errors + invalid_claim_count

    stage_walls: dict[str, float] = {}
    if wall_seconds is not None:
        total_wall = round(float(wall_seconds), 3)
        stage_walls["antigravity_synthesis"] = total_wall
    else:
        total_wall = round(sum(float(tc.get("duration_s") or 0.0) for tc in tool_calls), 3)
        stage_walls["mcp_tool_sum"] = total_wall

    prepared: dict[str, Any] | None = None
    dry_meta = out / "dry_run_inventory.json"
    if dry_meta.is_file():
        try:
            prepared = json.loads(dry_meta.read_text(encoding="utf-8")).get("prepared_workspace")
        except Exception:
            prepared = None

    ui_check: dict[str, Any] | None = None
    if not skip_ui:
        t_ui = time.perf_counter()
        ui_check = render_generated_kg_screenshots(ws_dir, out / "screenshots")
        stage_walls["ui_render_audit"] = round(time.perf_counter() - t_ui, 3)

    metrics = collect_kg_org_metrics(
        ws_dir,
        project=project,
        mode=mode,
        wall_seconds=total_wall,
        tool_calls_count=len(tool_calls),
        error_count=error_count,
        plugin_source_dive_count=dives,
        ui_check=ui_check,
        require_ui=not skip_ui,
        stage_wall_seconds=stage_walls,
        prepared_workspace=prepared,
    )
    export_review_bundle(ws_dir, metrics, inventory, out)
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the spoiler-free Knowledge Graph organization benchmark."
    )
    parser.add_argument(
        "--project",
        choices=("fluxonium_tree", "ancilla_opt"),
        required=True,
        help="Target research repository to isolate without manuscript spoilers.",
    )
    parser.add_argument(
        "--mode",
        choices=("baseline", "contender_x", "contender_y"),
        required=True,
        help="Synthesis strategy: baseline | contender_x | contender_y.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output directory for isolated workspace, metrics, screenshots, and review_bundle.md.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Prepare spoiler-free workspace, run scan_research_corpus, verify spoiler_hits == 0, and exit.",
    )
    parser.add_argument(
        "--evaluate-existing",
        action="store_true",
        help="Evaluate an already-populated <out>/workspace, render screenshots, and export metrics + review_bundle.md.",
    )
    parser.add_argument(
        "--wall-seconds",
        type=float,
        default=None,
        help="Optional measured wall time (seconds) to record with --evaluate-existing.",
    )
    parser.add_argument(
        "--mcp-tool",
        default=None,
        help="Invoke one logged lemmata-mcp tool against <out>/workspace and exit.",
    )
    parser.add_argument(
        "--args-json",
        default=None,
        help="JSON object of arguments for --mcp-tool.",
    )
    parser.add_argument(
        "--args-file",
        type=Path,
        default=None,
        help="Path to JSON file of arguments for --mcp-tool.",
    )
    parser.add_argument(
        "--skip-ui",
        action="store_true",
        help="Skip Playwright Knowledge Map rendering & screenshot verification.",
    )
    parser.add_argument(
        "--backend",
        choices=("claude", "codex"),
        default="claude",
        help="Headless subscription CLI backend (claude or codex).",
    )
    parser.add_argument("--timeout", type=int, default=480, help="Per-invocation wall timeout in seconds.")
    parser.add_argument("--map-model", default="haiku", help="Stage-2 parallel map worker model (contender_y).")
    parser.add_argument("--editor-model", default="sonnet", help="Chief Editor / single-agent model.")
    parser.add_argument("--pruner-model", default="sonnet", help="Cold Referee / Stage-4 Pruner model.")
    parser.add_argument(
        "--no-referee",
        action="store_true",
        help="Disable Stage-2 Cold Referee polish pass for contender_x ablations.",
    )
    parser.add_argument("--max-workers", type=int, default=4, help="Parallel Stage-2 map workers (contender_y).")
    parser.add_argument(
        "--max-families-per-batch",
        type=int,
        default=4,
        help="Maximum corpus families per Stage-2 map batch (contender_y).",
    )
    args = parser.parse_args(argv)

    if args.mcp_tool:
        tool_args: dict[str, Any] = {}
        if args.args_file is not None:
            tool_args = json.loads(args.args_file.read_text(encoding="utf-8"))
        elif args.args_json:
            tool_args = json.loads(args.args_json)
        res = invoke_logged_mcp_tool(args.out, args.mcp_tool, tool_args)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.evaluate_existing:
        eval_res = evaluate_existing_workspace(
            project=args.project,
            mode=args.mode,
            out_dir=args.out,
            skip_ui=args.skip_ui,
            wall_seconds=args.wall_seconds,
        )
        print(json.dumps(eval_res, indent=2, ensure_ascii=False))
        return 0

    result = run_kg_org_benchmark(
        project=args.project,
        mode=args.mode,
        out_dir=args.out,
        backend=args.backend,
        dry_run=args.dry_run,
        skip_ui=args.skip_ui,
        timeout_s=max(30, int(args.timeout)),
        map_model=args.map_model,
        editor_model=args.editor_model,
        pruner_model=args.pruner_model,
        enable_referee=not args.no_referee,
        max_workers=max(1, int(args.max_workers)),
        max_families_per_batch=max(1, int(args.max_families_per_batch)),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


__all__ = [
    "BASELINE_DISALLOWED_TOOLS",
    "PROJECTS",
    "PreparedWorkspace",
    "ProjectIsolationSpec",
    "collect_kg_org_metrics",
    "count_plugin_source_dives",
    "evaluate_kg_org_hard_gates",
    "export_review_bundle",
    "main",
    "prepare_spoiler_free_workspace",
    "render_generated_kg_screenshots",
    "run_kg_org_benchmark",
    "scan_directory_for_spoilers",
]


if __name__ == "__main__":
    raise SystemExit(main())
