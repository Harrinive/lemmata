"""Visual-Polish Mode (`Figure Presenter`) with mechanical data-immutability guard (ADR 0009)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

from lemmata_core import (
    CLAIMS_REL,
    CONTRACTS_REL,
    FIGURES_JSONL_REL,
    AgentBackend,
    AgentRunner,
    build_agent_command,
    clean_figure_caption,
    default_agy_model,
    load_lemmata_config,
    parse_agent_stream_json,
    resolve_workspace_file,
    run_agent_subprocess,
    workspace_config_path,
)
from lemmata_core.paths import (
    PYTHON_ENV_DIR_NAMES,
    is_in_third_party_python_tree,
    is_third_party_python_dir,
)
from lemmata_verify.plot_lint import PlotLintFinding, lint_workspace_figures
from pydantic import BaseModel, Field

from lemmata_kg.curator import DEFAULT_STATE_REL, load_curator_state
from lemmata_kg.engine import KnowledgeGraphEngine, is_claim_protected, update_curator_watermarks
from lemmata_kg.notes import discover_lab_notes
from lemmata_kg.organizer import _load_registry_figure_captions

FigurePolishMode = Literal["off", "on_lint", "always"]

_IMMUTABLE_DATA_SUFFIXES = frozenset(
    {".h5", ".hdf5", ".npz", ".npy", ".csv", ".tsv", ".ckpt", ".jld2"}
)
_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp", ".pdf"})
_UNATTACHED_DISK_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp"})
_IGNORED_DIRS = frozenset(
    {
        ".git",
        *PYTHON_ENV_DIR_NAMES,
        ".lemmata",
        "node_modules",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
    }
)
_UNATTACHED_SKIP_DIRS = _IGNORED_DIRS | frozenset(
    {".agents", "lemmata", "build", "dist", "out", "docs", "paper", "manuscript", "literature", "references"}
)
_PLOTTING_SIGNALS = ("savefig", "matplotlib", "plt.", "plotly", "altair", "bokeh")
_DEFAULT_SKILL_REL = Path("plugins/lemmata/skills/lemmata/figure-polish.md")


class FigurePolishResult(BaseModel):
    """Structured result of one Visual-Polish Mode (`Figure Presenter`) pass."""

    ran: bool = False
    mode: FigurePolishMode = "always"
    skip_reason: str = ""
    target_figures: list[str] = Field(default_factory=list)
    target_scripts: list[str] = Field(default_factory=list)
    findings_before: list[PlotLintFinding] = Field(default_factory=list)
    findings_after: list[PlotLintFinding] = Field(default_factory=list)
    immutability_ok: bool = True
    violations: list[str] = Field(default_factory=list)
    exit_code: int | None = None
    summary: str = ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_figure_polish_skill() -> str:
    repo_candidate = Path(__file__).resolve().parents[4] / _DEFAULT_SKILL_REL
    if repo_candidate.is_file():
        return repo_candidate.read_text(encoding="utf-8").strip()
    try:
        import lemmata_cli

        bundled = Path(lemmata_cli.__file__).resolve().parent / "_bundled" / _DEFAULT_SKILL_REL
        if bundled.is_file():
            return bundled.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return (
        "Polish figures strictly via `--plot-only` against immutable saved datasets: "
        "1 quantity/unit per y-axis (stack coupled subplots; no twin axes), dedicated figure(s) "
        "per claim, plain physics labels/units (no raw code keys), and concise reading-key captions."
    )


def snapshot_protected_science_files(
    workspace_root: Path | str,
    *,
    allowed_plotting_scripts: Sequence[str] = (),
) -> dict[str, str]:
    """Snapshot SHA-256 digests of immutable data files, contracts, claims, figure registry, and non-plotting solver scripts."""
    root = Path(workspace_root).expanduser().resolve()
    allowed = {
        str(s).strip().replace("\\", "/").lstrip("./")
        for s in allowed_plotting_scripts
        if str(s).strip()
    }
    digests: dict[str, str] = {}

    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames if d not in _IGNORED_DIRS and not is_third_party_python_dir(base / d)
        )
        for fname in sorted(filenames):
            path = Path(dirpath) / fname
            if path.is_symlink() or not path.is_file():
                continue
            try:
                rel = path.relative_to(root).as_posix()
            except (OSError, ValueError):
                continue
            suffix = path.suffix.lower()
            is_contract = rel.startswith(f"{CONTRACTS_REL}/")
            is_claim_file = rel.startswith(f"{CLAIMS_REL}/") and suffix == ".md"
            is_figures_registry = rel == FIGURES_JSONL_REL
            is_data = suffix in _IMMUTABLE_DATA_SUFFIXES
            is_protected_solver = suffix == ".py" and rel not in allowed
            if (
                is_contract
                or is_claim_file
                or is_figures_registry
                or is_data
                or is_protected_solver
            ):
                try:
                    digests[rel] = _sha256_file(path)
                except OSError:
                    continue
    return digests


def verify_no_protected_mutations(
    workspace_root: Path | str,
    before_digests: Mapping[str, str],
    *,
    allowed_plotting_scripts: Sequence[str] = (),
) -> list[str]:
    """Return violation messages if any immutable data file, contract, or solver script changed."""
    after_digests = snapshot_protected_science_files(
        workspace_root, allowed_plotting_scripts=allowed_plotting_scripts
    )
    violations: list[str] = []
    for rel, old_sha in sorted(before_digests.items()):
        new_sha = after_digests.get(rel)
        if new_sha is None:
            violations.append(f"Protected file deleted during visual polish: {rel}")
        elif new_sha != old_sha:
            violations.append(f"Protected file modified during visual polish: {rel}")
    for rel in sorted(set(after_digests) - set(before_digests)):
        violations.append(f"Unexpected protected data/contract/solver file created: {rel}")
    return violations


def collect_figure_polish_targets(
    workspace_root: Path | str,
    *,
    study_id: str | None = None,
    claim_id: str | None = None,
) -> tuple[list[str], list[str], dict[str, list[str]], list[str]]:
    """Collect `(target_figures, target_scripts, claim_figure_map, uncaptioned_figures)`."""
    root = Path(workspace_root).expanduser().resolve()
    eng = KnowledgeGraphEngine(root)
    all_nodes = eng.list_nodes()
    nodes = [
        n
        for n in all_nodes
        if n.status.value not in {"superseded", "refuted", "quarantined"}
        and n.priority.value != "archived"
    ]
    retired_figs: set[str] = set()
    for n in all_nodes:
        if n.status.value in {"superseded", "refuted", "quarantined"} or n.priority.value == "archived":
            for art in n.artifacts:
                if art.file:
                    rel_ret = resolve_workspace_file(root, art.file)
                    if rel_ret is not None and Path(rel_ret).suffix.lower() in _FIGURE_SUFFIXES:
                        retired_figs.add(rel_ret)
    if claim_id:
        nodes = [n for n in nodes if n.id == claim_id]

    registry_captions = _load_registry_figure_captions(root)
    claim_figure_map: dict[str, list[str]] = {}
    figures: list[str] = []
    scripts: list[str] = []
    uncaptioned: list[str] = []
    active_captioned_figs: set[str] = set()

    def _add_unique(bucket: list[str], item: str) -> None:
        if item and item not in bucket:
            bucket.append(item)

    for node in nodes:
        node_figs: list[str] = []
        for art in node.artifacts:
            if not art.file:
                continue
            rel = resolve_workspace_file(root, art.file)
            if rel is None:
                continue
            suffix = Path(rel).suffix.lower()
            if suffix in _FIGURE_SUFFIXES:
                _add_unique(node_figs, rel)
                _add_unique(figures, rel)
                has_cap = bool(clean_figure_caption(art.label, rel)) or bool(registry_captions.get(rel))
                if has_cap:
                    active_captioned_figs.add(rel)
                else:
                    _add_unique(uncaptioned, rel)
            elif suffix == ".py":
                _add_unique(scripts, rel)
        if node_figs:
            claim_figure_map[node.id] = node_figs

    active_claim_figs = set(figures)
    # Also include scripts/figures from runs matching optional `study_id`
    try:
        from lemmata_runs import LemmataRunStore

        store = LemmataRunStore(root)
        for run in store.list_runs(limit=200):
            if study_id:
                want = study_id.strip().lower()
                run_studies = [
                    t.split(":", 1)[1].strip().lower()
                    for t in run.tags
                    if t.startswith("study:")
                ]
                if want not in run_studies and run.run_id.lower() != want and run.name.lower() != want:
                    continue
            added_run_fig = False
            for fig in run.figures:
                rel = resolve_workspace_file(root, fig)
                if rel is None or Path(rel).suffix.lower() not in _FIGURE_SUFFIXES:
                    continue
                if is_in_third_party_python_tree(root, rel):
                    continue
                if study_id is None and rel in retired_figs and rel not in active_claim_figs:
                    continue
                _add_unique(figures, rel)
                added_run_fig = True
                if not registry_captions.get(rel) and rel not in active_captioned_figs:
                    _add_unique(uncaptioned, rel)
            if added_run_fig:
                for src in run.source_files:
                    rel = resolve_workspace_file(root, src)
                    if rel is not None and Path(rel).suffix.lower() == ".py":
                        _add_unique(scripts, rel)
    except Exception:
        pass

    # When unscoped, also discover unattached workspace plots on disk so `post_polish`
    # aligns with workspace-wide `plot_lint` findings (e.g., figures saved under `scratch/`),
    # while skipping retired figures and non-plot PDFs.
    if study_id is None and claim_id is None:
        active_fig_set = set(figures)
        for dirpath, dirnames, filenames in os.walk(root):
            base = Path(dirpath)
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in _UNATTACHED_SKIP_DIRS
                and not d.startswith(".")
                and not is_third_party_python_dir(base / d)
            )
            for fname in sorted(filenames):
                if Path(fname).suffix.lower() not in _UNATTACHED_DISK_FIGURE_SUFFIXES:
                    continue
                fpath = Path(dirpath) / fname
                if fpath.is_symlink() or not fpath.is_file():
                    continue
                try:
                    rel = fpath.relative_to(root).as_posix()
                except (OSError, ValueError):
                    continue
                if rel in retired_figs and rel not in active_fig_set:
                    continue
                _add_unique(figures, rel)
                if not registry_captions.get(rel) and rel not in active_captioned_figs:
                    _add_unique(uncaptioned, rel)

    # Also include workspace plotting scripts that explicitly plot any target figure
    # (or `plot*.py` scripts using matplotlib `savefig`) so standalone plotting modules
    # aren't misclassified as immutable solver files without exposing pure solvers.
    fig_basenames = {Path(f).name for f in figures}
    if figures:
        for dirpath, dirnames, filenames in os.walk(root):
            base = Path(dirpath)
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in _IGNORED_DIRS
                and d != "lemmata"
                and not d.startswith(".")
                and not is_third_party_python_dir(base / d)
            )
            for fname in sorted(filenames):
                if not fname.endswith(".py"):
                    continue
                py_path = Path(dirpath) / fname
                if py_path.is_symlink() or not py_path.is_file():
                    continue
                try:
                    rel = py_path.relative_to(root).as_posix()
                except (OSError, ValueError):
                    continue
                if rel in scripts:
                    continue
                try:
                    src = py_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                has_plot_signal = any(sig in src for sig in _PLOTTING_SIGNALS)
                if (has_plot_signal and any(bn in src for bn in fig_basenames)) or (
                    "plot" in py_path.stem.lower() and "savefig" in src
                ):
                    _add_unique(scripts, rel)

    return figures, scripts, claim_figure_map, uncaptioned


def evaluate_figure_polish_need(
    workspace_root: Path | str,
    *,
    mode: FigurePolishMode | None = None,
    study_id: str | None = None,
    claim_id: str | None = None,
) -> tuple[bool, FigurePolishMode, list[PlotLintFinding], list[str], list[str]]:
    """Determine whether Visual-Polish Mode should run under `off | on_lint | always`."""
    root = Path(workspace_root).expanduser().resolve()
    eff_mode: FigurePolishMode = (
        mode
        if mode is not None
        else load_lemmata_config(workspace_config_path(root)).curator.figure_polish_mode
    )
    figures, scripts, claim_figure_map, uncaptioned = collect_figure_polish_targets(
        root, study_id=study_id, claim_id=claim_id
    )
    findings = lint_workspace_figures(
        root,
        source_files=scripts,
        claim_figure_map=claim_figure_map,
        uncaptioned_figures=uncaptioned,
    )
    if eff_mode == "off":
        return False, eff_mode, findings, figures, scripts
    if eff_mode == "always":
        return bool(figures), eff_mode, findings, figures, scripts
    return bool(findings), eff_mode, findings, figures, scripts


def _build_presenter_prompt(
    root: Path,
    *,
    figures: Sequence[str],
    scripts: Sequence[str],
    findings: Sequence[PlotLintFinding],
    study_id: str | None,
    claim_id: str | None,
) -> str:
    notes = discover_lab_notes(root, max_excerpt_chars=1500, max_notes=6)
    fig_set = set(figures)
    claim_context: list[dict[str, Any]] = []
    try:
        eng = KnowledgeGraphEngine(root)
        for node in eng.list_nodes():
            if claim_id:
                if node.id != claim_id:
                    continue
            elif (
                node.status.value in {"superseded", "refuted", "quarantined"}
                or node.priority.value == "archived"
            ):
                continue
            attached = list(
                dict.fromkeys(
                    rel
                    for a in node.artifacts
                    if a.file
                    and (rel := resolve_workspace_file(root, a.file)) is not None
                    and rel in fig_set
                )
            )
            if attached:
                claim_context.append(
                    {
                        "id": node.id,
                        "title": node.title,
                        "summary": node.summary,
                        "figures": attached,
                    }
                )
    except Exception:
        pass
    payload: dict[str, Any] = {
        "scope": {"study_id": study_id, "claim_id": claim_id},
        "target_figures": list(figures),
        "allowed_plotting_scripts": list(scripts),
        "plot_lint_findings": [f.model_dump(mode="json") for f in findings],
        "attached_claims": claim_context,
        "lab_notes": [{"path": n.path, "title": n.title, "headings": n.headings} for n in notes],
    }
    return (
        "You are running Lemmata Visual-Polish Mode (Figure Presenter).\n"
        "Inspect the target figures visually, fix every plot-lint issue and visual legibility flaw "
        "strictly by editing plotting code in `allowed_plotting_scripts` and running `--plot-only` "
        "(using `.venv/bin/python` if present in the workspace, else `python3`) against existing saved datasets.\n"
        "NEVER modify solver physics modules, `lemmata/contracts/`, `lemmata/claims/*.md`, "
        "`lemmata/figures.jsonl`, or saved `.h5`/`.npz`/`.npy`/`.csv` files.\n"
        "Do NOT call any MCP tools; inspect figures, edit plotting scripts in `allowed_plotting_scripts`, "
        "and run `--plot-only` using standard file and terminal tools only.\n"
        "In your final response, emit one `FIGURE_CAPTIONS_JSON: {\"path/to/fig.png\": \"figure-first complementary caption\"}` "
        "line for updated figures (stating physical quantities/axes/models, explaining non-obvious printed symbols, "
        "using physics subjects rather than 'the blue curve', and complementing rather than copying attached claim "
        "`summary` text verbatim) so Lemmata persists captions safely into the figure registry and unprotected claims.\n\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )


_FIGURE_CAPTIONS_LINE_RE = re.compile(r"^\s*FIGURE_CAPTIONS_JSON:\s*(\{.*\})\s*$", re.MULTILINE)


def _extract_presenter_captions(summary_text: str) -> dict[str, str]:
    captions: dict[str, str] = {}
    for match in _FIGURE_CAPTIONS_LINE_RE.finditer(summary_text):
        try:
            raw = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(raw, dict):
            for k, v in raw.items():
                if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip():
                    captions[k.strip()] = v.strip()
    return captions


def _apply_presenter_captions(root: Path, captions: Mapping[str, str]) -> None:
    if not captions:
        return
    resolved_captions: dict[str, str] = {}
    for raw_fig, raw_cap in captions.items():
        rel = resolve_workspace_file(root, raw_fig)
        if rel is None or Path(rel).suffix.lower() not in _FIGURE_SUFFIXES:
            continue
        cleaned = clean_figure_caption(raw_cap, rel)
        if cleaned:
            resolved_captions[rel] = cleaned
    if not resolved_captions:
        return

    try:
        from lemmata_runs import LemmataRunStore

        store = LemmataRunStore(root)
        runs = store.list_runs(limit=200)
        fig_to_run_ids: dict[str, list[str]] = {}
        for run in runs:
            for rf in run.figures:
                rel_rf = resolve_workspace_file(root, rf)
                if rel_rf is not None:
                    fig_to_run_ids.setdefault(rel_rf, []).append(run.run_id)
        for rel, cap in resolved_captions.items():
            store.register_figure(root / rel, run_ids=fig_to_run_ids.get(rel, []), caption=cap)
    except Exception:
        pass

    try:
        kg = KnowledgeGraphEngine(root)
        with kg.mutation_lock():
            state, _ = load_curator_state(root / DEFAULT_STATE_REL)
            watermarks = dict(state.curator_last_semantic_sha256)
            updated_watermarks: dict[str, str] = {}
            for node in kg.list_nodes():
                if node.status.value in {"superseded", "refuted", "quarantined"} or (
                    node.priority.value == "archived"
                ):
                    continue
                is_prot, _ = is_claim_protected(node, watermarks)
                if is_prot:
                    continue
                changed = False
                new_arts = []
                for art in node.artifacts:
                    rel_art = resolve_workspace_file(root, art.file) if art.file else None
                    if rel_art is not None and rel_art in resolved_captions:
                        new_cap = resolved_captions[rel_art]
                        if art.label != new_cap:
                            art = art.model_copy(update={"label": new_cap})
                            changed = True
                    new_arts.append(art)
                if changed:
                    updated_node = node.model_copy(update={"artifacts": new_arts})
                    saved = kg.upsert_node(updated_node, actor="curator", editorial=True)
                    updated_watermarks[saved.id] = saved.semantic_sha256()
            if updated_watermarks:
                update_curator_watermarks(root, updates=updated_watermarks, create_if_missing=True)
    except Exception:
        pass


def _looks_like_agent_jsonl(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("{"):
            return False
        try:
            obj = json.loads(stripped)
        except ValueError:
            return False
        return isinstance(obj, dict) and ("event" in obj or "type" in obj)
    return False


def run_figure_presenter(
    workspace_root: Path | str,
    *,
    mode: FigurePolishMode | None = None,
    study_id: str | None = None,
    claim_id: str | None = None,
    backend: AgentBackend = "claude",
    model: str | None = None,
    timeout_seconds: float = 240.0,
    runner: AgentRunner | None = None,
    dry_run: bool = False,
) -> FigurePolishResult:
    """Execute Visual-Polish Mode (`Figure Presenter`) guarded by mechanical data immutability."""
    root = Path(workspace_root).expanduser().resolve()
    should_run, eff_mode, findings_before, figures, scripts = evaluate_figure_polish_need(
        root, mode=mode, study_id=study_id, claim_id=claim_id
    )
    if not should_run:
        reason = (
            "figure_polish_off"
            if eff_mode == "off"
            else ("no_target_figures" if not figures else "no_plot_lint_issues")
        )
        return FigurePolishResult(
            ran=False,
            mode=eff_mode,
            skip_reason=reason,
            target_figures=figures,
            target_scripts=scripts,
            findings_before=findings_before,
            findings_after=findings_before,
        )

    if dry_run:
        return FigurePolishResult(
            ran=False,
            mode=eff_mode,
            skip_reason="dry_run",
            target_figures=figures,
            target_scripts=scripts,
            findings_before=findings_before,
            findings_after=findings_before,
            summary=f"Would polish {len(figures)} figure(s) across {len(scripts)} script(s).",
        )

    before_digests = snapshot_protected_science_files(root, allowed_plotting_scripts=scripts)
    system_ctx = _load_figure_polish_skill()
    prompt = _build_presenter_prompt(
        root,
        figures=figures,
        scripts=scripts,
        findings=findings_before,
        study_id=study_id,
        claim_id=claim_id,
    )
    cfg = load_lemmata_config(workspace_config_path(root)).curator
    backend_matches_cfg = cfg.backend in {"auto", f"{backend}_cli"}
    inherited_model = cfg.model if backend_matches_cfg else None
    eff_model = (
        model
        or inherited_model
        or (
            "sonnet"
            if backend == "claude"
            else (default_agy_model() if backend == "agy" else "")
        )
    )
    argv = build_agent_command(
        backend,
        prompt,
        workspace_root=root,
        model=eff_model,
        system_context=system_ctx,
        with_mcp=False,
        reasoning_effort=cfg.reasoning_effort,
        sandbox="workspace-write",
        allow_unsafe_bypass=False,
    )
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(root)
    env["LEMMATA_PRESENTER_ACTIVE"] = "1"
    mpl_dir = root / ".lemmata" / "mplconfig"
    cache_dir = root / ".lemmata" / "cache"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    env.setdefault("MPLCONFIGDIR", str(mpl_dir))
    env.setdefault("XDG_CACHE_HOME", str(cache_dir))
    invoke = runner or run_agent_subprocess
    res = invoke(argv, root, env, timeout_seconds)

    violations = verify_no_protected_mutations(
        root, before_digests, allowed_plotting_scripts=scripts
    )
    parsed_text, tool_calls = parse_agent_stream_json(res.stdout or "")
    stdout_str = (res.stdout or "").strip()
    stderr_str = (res.stderr or "").strip()
    if parsed_text:
        raw_summary = parsed_text
    elif stdout_str and _looks_like_agent_jsonl(stdout_str):
        raw_summary = stderr_str or (
            f"Figure presenter exited with code {res.exit_code} (no text summary emitted)."
        )
    else:
        raw_summary = stdout_str or stderr_str

    diag_parts: list[str] = []
    if stderr_str:
        diag_parts.append(stderr_str)
    if not parsed_text and stdout_str and not _looks_like_agent_jsonl(stdout_str):
        diag_parts.append(stdout_str)
    if not parsed_text and tool_calls:
        for tc in tool_calls:
            if tc.get("is_error") or str(tc.get("status") or "").lower() in {
                "error",
                "failed",
                "denied",
            }:
                for key in ("error", "output", "result"):
                    val = tc.get(key)
                    if isinstance(val, str) and val.strip():
                        diag_parts.append(val)
    diag_low = "\n".join(diag_parts).lower()
    is_perm_denied = (
        ("auto-denied" in diag_low and "permission" in diag_low)
        or ("a tool required the" in diag_low and "permission" in diag_low)
        or ("no output produced" in diag_low and "permission" in diag_low)
        or ("headless mode cannot prompt" in diag_low)
    )
    if not violations and not is_perm_denied:
        extracted_captions = _extract_presenter_captions(raw_summary)
        if extracted_captions:
            _apply_presenter_captions(root, extracted_captions)
    _, _, findings_after, figures_after, scripts_after = evaluate_figure_polish_need(
        root, mode="always", study_id=study_id, claim_id=claim_id
    )
    if is_perm_denied:
        denial_summary = stderr_str or ("\n".join(diag_parts).strip()) or raw_summary
        return FigurePolishResult(
            ran=False,
            mode=eff_mode,
            skip_reason="permission_denied",
            target_figures=figures_after,
            target_scripts=scripts_after,
            findings_before=findings_before,
            findings_after=findings_after,
            immutability_ok=len(violations) == 0,
            violations=violations,
            exit_code=res.exit_code or 1,
            summary=denial_summary[:1000],
        )
    return FigurePolishResult(
        ran=True,
        mode=eff_mode,
        target_figures=figures_after,
        target_scripts=scripts_after,
        findings_before=findings_before,
        findings_after=findings_after,
        immutability_ok=len(violations) == 0,
        violations=violations,
        exit_code=res.exit_code,
        summary=raw_summary[:1000],
    )
