"""Physics verification, conventions, literature grounding, and safe cleanup MCP tools."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal

from lemmata_core import (
    CitationRecord,
    VerificationContract,
    check_convention_drift,
    load_backtracks,
    load_conventions,
    parse_convention_assertions,
)
from lemmata_gc import ReferenceAwareSweeper, is_scientific_binary
from lemmata_kg import KnowledgeGraphEngine, match_relevant_claims
from lemmata_verify import (
    PhysicsVerificationGate,
    ZoteroArxivAdapter,
    check_latex_hardcoded_numbers,
    deduplicate_citations,
    parse_literature_source,
)
from pydantic import Field

from lemmata_cli.mcp_compute import _is_numeric_key_str
from lemmata_cli.mcp_schemas import (
    _BOUNDARY_ERRORS,
    _EXCLUDED_CLEANUP_DIRS,
    _boundary_error,
    _resolve_workspace,
)


def _expand_cleanup_targets(root: Path, target_paths: list[str]) -> list[Path]:
    """Expand in-workspace directories recursively into descendant files for fine-grained partitioning."""
    root_resolved = root.resolve()
    candidates: list[Path] = []
    for raw in target_paths:
        p = Path(raw)
        abs_p = p if p.is_absolute() else (root / p)
        if abs_p.is_symlink() or not abs_p.is_dir():
            candidates.append(abs_p)
            continue
        try:
            resolved = abs_p.resolve()
        except OSError:
            candidates.append(abs_p)
            continue
        if resolved == root_resolved or not resolved.is_relative_to(root_resolved):
            candidates.append(abs_p)
            continue
        rel_parts = resolved.relative_to(root_resolved).parts
        if any(part in _EXCLUDED_CLEANUP_DIRS for part in rel_parts):
            candidates.append(abs_p)
            continue
        if is_scientific_binary(resolved):
            candidates.append(resolved)
            continue

        expanded: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(resolved, followlinks=False):
            kept_dirs: list[str] = []
            for d in sorted(dirnames):
                if d in _EXCLUDED_CLEANUP_DIRS:
                    continue
                d_path = Path(dirpath) / d
                if d_path.is_symlink() or is_scientific_binary(d_path):
                    expanded.append(d_path)
                else:
                    kept_dirs.append(d)
            dirnames[:] = kept_dirs
            for fname in sorted(filenames):
                expanded.append(Path(dirpath) / fname)

        if expanded:
            candidates.extend(expanded)
        else:
            candidates.append(resolved)
    return candidates




def register_verify_tools(mcp: Any, default_root: Path) -> None:
    """Register conventions/backtracks, physics verification, citation, and safe cleanup tools."""
    @mcp.tool()
    def check_conventions_and_backtracks(
        workspace: str | None = None,
        topic: str = "",
        file_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        """Load project physics conventions, check `ASSERT_CONVENTION` drift, and surface matching BACKTRACKS."""
        try:
            root = _resolve_workspace(workspace, default_root)
            conv_path = root / "conventions.yaml"
            conv = load_conventions(conv_path) if conv_path.is_file() else None

            drifts: list[dict[str, Any]] = []
            if conv is not None and file_paths:
                for rel in file_paths:
                    fp = Path(rel)
                    abs_fp = fp if fp.is_absolute() else root / fp
                    if abs_fp.is_file():
                        text = abs_fp.read_text(encoding="utf-8", errors="ignore")
                        assertions = parse_convention_assertions(text, file=str(rel))
                        for d in check_convention_drift(conv, assertions):
                            drifts.append(d.model_dump(mode="json"))

            backtracks: list[dict[str, Any]] = []
            bt_path = root / "knowledge" / "BACKTRACKS.md"
            if bt_path.is_file():
                entries = load_backtracks(bt_path)
                if topic.strip():
                    t_low = topic.lower()
                    entries = [
                        e
                        for e in entries
                        if t_low in f"{e.title} {e.hypothesis} {e.reason_ruled_out} {e.reconsider_when} {e.regime}".lower()
                    ]
                backtracks = [e.model_dump(mode="json") for e in entries[:10]]

            matching_claims: list[dict[str, Any]] = []
            event_seq = 0
            stale_count = 0
            if (root / "knowledge" / "claims").is_dir():
                eng = KnowledgeGraphEngine(root)
                eng.rebuild_index()
                event_seq = eng.latest_event_seq()
                stale_count = sum(
                    1 for n in eng.list_nodes() if n.status.value == "stale"
                )
                matching_claims = match_relevant_claims(
                    root, topic, limit=5, engine=eng
                )

            return {
                "conventions": conv.model_dump(mode="json") if conv else None,
                "convention_drifts": drifts,
                "backtracks": backtracks,
                "matching_claims": matching_claims,
                "stale_count": stale_count,
                "event_seq": event_seq,
            }
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="check_conventions_and_backtracks",
                hint="Pass optional workspace (path), topic (search string), and file_paths (list[str]).",
            )

    @mcp.tool()
    def verify_physics(
        workspace: str | None = None,
        contract_id: str = "default-physics-check",
        metrics: dict[str, Any] | None = None,
        convergence_values: Annotated[
            list[float]
            | list[list[float]]
            | dict[str, float | list[float] | dict[str, float | list[float]]]
            | None,
            Field(
                description=(
                    "Convergence ladder as a list of scalars `[v1, v2, ...]`, list of vectors "
                    "`[[e0, e1], ...]`, cutoff mapping `{'60': 0.487, '80': 0.48701}` (scalar or "
                    "vector values), or per-axis mapping `{'N_cut': {'60': 0.487, '80': 0.48701}}`."
                )
            ),
        ] = None,
        convergence_cutoffs: Annotated[
            list[int | float] | None,
            Field(
                description="Optional cutoff/grid values pairing 1-to-1 with list `convergence_values` (e.g. `[60, 80, 100]`)."
            ),
        ] = None,
        convergence_tol: float = 1e-4,
        source_files: list[str] | None = None,
        check_latex_dir: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Run physics invariants (NaN/Inf, conventions, convergence ladder, LaTeX number audit) with one signed receipt."""
        try:
            root = _resolve_workspace(workspace, default_root)
            gate = PhysicsVerificationGate(root)
            req_invariants = ["no_nan_inf", "conventions_match"]
            tolerances: dict[str, float] = {}
            run_metrics: dict[str, Any] = dict(metrics or {})

            if convergence_values is not None:
                req_invariants.append("convergence")
                tolerances["convergence"] = float(convergence_tol)
                if isinstance(convergence_values, Mapping):
                    conv_map: dict[str, Any] = {}
                    for k, v in convergence_values.items():
                        if (
                            convergence_cutoffs is not None
                            and not _is_numeric_key_str(k)
                            and isinstance(v, list)
                            and len(v) == len(convergence_cutoffs)
                        ):
                            conv_map[str(k)] = [
                                (cutoff, val)
                                for cutoff, val in zip(convergence_cutoffs, v, strict=True)
                            ]
                        else:
                            conv_map[str(k)] = v
                    run_metrics["convergence"] = conv_map
                elif isinstance(convergence_values, list):
                    if convergence_cutoffs is not None:
                        if len(convergence_cutoffs) != len(convergence_values):
                            raise ValueError(
                                f"convergence_cutoffs length ({len(convergence_cutoffs)}) must match "
                                f"convergence_values length ({len(convergence_values)})."
                            )
                        run_metrics["convergence"] = [
                            (cutoff, val)
                            for cutoff, val in zip(
                                convergence_cutoffs, convergence_values, strict=True
                            )
                        ]
                    else:
                        run_metrics["convergence"] = [
                            (idx, val) for idx, val in enumerate(convergence_values)
                        ]
                else:
                    raise TypeError(
                        "convergence_values must be a list of numbers/vectors or a dict mapping cutoffs/axes to values."
                    )

            src_paths = [
                Path(p) if Path(p).is_absolute() else (root / p)
                for p in (source_files or [])
            ]
            latex_findings: list[dict[str, Any]] = []
            if check_latex_dir:
                tex_root = Path(check_latex_dir)
                abs_tex = (tex_root if tex_root.is_absolute() else root / tex_root).resolve()
                if abs_tex.is_dir():
                    req_invariants.append("latex_provenance")
                    for tf in sorted(abs_tex.rglob("*.tex")):
                        src_paths.append(tf)
                        label = (
                            str(tf.relative_to(root))
                            if tf.resolve().is_relative_to(root)
                            else str(tf)
                        )
                        for f in check_latex_hardcoded_numbers(
                            tf.read_text(encoding="utf-8", errors="ignore")
                        ):
                            latex_findings.append({"file": label, **f.model_dump(mode="json")})

            contract = VerificationContract(
                contract_id=contract_id,
                title=f"Verification: {contract_id}",
                required_invariants=req_invariants,
                tolerances=tolerances,
            )
            receipt = gate.verify_contract(
                contract,
                metrics=run_metrics,
                source_files=src_paths or None,
                run_id=run_id,
            )
            out: dict[str, Any] = {"receipt": receipt.model_dump(mode="json")}
            conv_results = [r for r in receipt.results if r.name.startswith("convergence")]
            if len(conv_results) == 1:
                out["convergence"] = conv_results[0].model_dump(mode="json")
            elif len(conv_results) > 1:
                out["convergence"] = {
                    "passed": all(r.passed for r in conv_results),
                    "ladders": [r.model_dump(mode="json") for r in conv_results],
                }
            if check_latex_dir:
                out["latex_findings"] = latex_findings
            if receipt.passed and not receipt.has_non_vacuous_pass():
                out["warning"] = (
                    "No numeric metrics, convergence ladder, or convention assertions were checked; "
                    "this vacuous receipt will not satisfy verified claim gating."
                )
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="verify_physics",
                hint=(
                    "Pass metrics (dict) and/or convergence_values as list[float] (with optional "
                    "convergence_cutoffs: list[int|float]), list[list[float]], or "
                    "dict[str, float|list[float]], plus optional source_files (list[str]) and convergence_tol."
                ),
            )


    @mcp.tool()
    def ground_citation(
        query: Annotated[
            str,
            Field(
                description=(
                    "Keyword, author, title, or topic query (e.g. 'measurement-induced transmon ionization' "
                    "or 'Shillito 2022'). Searches online arXiv/CrossRef even without a local Zotero database."
                )
            ),
        ] = "",
        arxiv_id: Annotated[
            str | None,
            Field(
                description="Exact modern ('2402.06615') or legacy ('quant-ph/0703002') arXiv ID to resolve online."
            ),
        ] = None,
        doi: Annotated[
            str | None,
            Field(
                description="Exact DOI (e.g. '10.1103/PhysRevX.14.041023') to resolve online via CrossRef."
            ),
        ] = None,
        zotero_db_path: Annotated[
            str | None,
            Field(
                description="Optional path to a local Zotero SQLite database (read-only; never required)."
            ),
        ] = None,
        source: Annotated[
            Literal["auto", "all", "zotero", "arxiv", "crossref"],
            Field(
                description=(
                    "Search backend for `query`: 'auto' (default: local Zotero if present, then online arXiv, "
                    "then CrossRef if still empty), 'all' (Zotero + arXiv + CrossRef deduplicated), "
                    "'zotero' (local only), 'arxiv' (online arXiv only), or 'crossref' (online CrossRef only)."
                )
            ),
        ] = "auto",
        limit: Annotated[
            int,
            Field(
                ge=1,
                le=100,
                description="Maximum number of search citations to return (default 8).",
            ),
        ] = 8,
    ) -> dict[str, Any]:
        """Search and verify physics literature online (arXiv, CrossRef) and in optional local Zotero SQLite.

        `query` works with no local Zotero database installed: in default `source='auto'` mode it checks
        local Zotero when present, searches online arXiv when Zotero is absent or returns fewer than `limit`
        hits, falls back to CrossRef if still empty, and deduplicates results by arXiv ID, DOI, and title.
        """
        try:
            normalized_source = parse_literature_source(source)
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 100:
                raise ValueError("limit must be an integer between 1 and 100.")

            adapter = ZoteroArxivAdapter(
                zotero_db_path=Path(zotero_db_path).expanduser() if zotero_db_path else None
            )
            exact_records: list[CitationRecord] = []
            if arxiv_id:
                rec = adapter.lookup_arxiv(arxiv_id)
                if rec:
                    exact_records.append(rec)
            if doi:
                rec = adapter.lookup_doi(doi)
                if rec:
                    exact_records.append(rec)

            records: list[CitationRecord] = list(exact_records)
            if query.strip():
                records.extend(
                    adapter.search(query, source=normalized_source, limit=limit)
                )
                deduped = deduplicate_citations(
                    records, limit=max(limit, len(exact_records))
                )
            else:
                deduped = deduplicate_citations(records)

            results = [rec.model_dump(mode="json") for rec in deduped]
            return {"count": len(results), "citations": results}
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="ground_citation",
                hint=(
                    "Pass query (str, searches online arXiv/CrossRef even without Zotero), "
                    "arxiv_id (e.g. '2402.06615'), or doi (e.g. '10.1103/...'), with optional "
                    "source ('auto'|'all'|'zotero'|'arxiv'|'crossref') and limit (1..100)."
                ),
            )

    @mcp.tool()
    def plan_safe_cleanup(
        target_paths: list[str],
        workspace: str | None = None,
        protect_gitignored_binaries: bool = True,
    ) -> dict[str, Any]:
        """Run the 5-root reachability oracle and return a SHA-256 confirmed soft-trash cleanup plan.

        Directory targets (e.g. `["outputs"]`) are expanded recursively into descendant files
        (excluding `.git`, `.research`, `.venv`) so protected binaries appear in `blocked` while
        unreferenced clutter in the same directory appears in `eligible`.
        """
        try:
            if not target_paths:
                raise ValueError("target_paths must contain at least one workspace-relative path.")
            root = _resolve_workspace(workspace, default_root)
            sweeper = ReferenceAwareSweeper(root)
            candidates = _expand_cleanup_targets(root, target_paths)
            plan = sweeper.plan_cleanup(
                candidates, protect_gitignored_binaries=protect_gitignored_binaries
            )
            plan_file = root / ".research" / "cleanup_plans" / f"{plan.plan_token}.json"
            plan_file.parent.mkdir(parents=True, exist_ok=True)
            plan_file.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
            return dict(plan.model_dump(mode="json"))
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="plan_safe_cleanup",
                hint=(
                    "Pass target_paths as a non-empty list of workspace-relative file or directory "
                    "paths (e.g. ['outputs'] or ['runs/tmp.log'])."
                ),
            )

    @mcp.tool()
    def execute_safe_cleanup(
        plan_token: str | None = None,
        restore_trash_id: str | None = None,
        workspace: str | None = None,
    ) -> dict[str, Any]:
        """Move an approved cleanup plan to 14-day `.research/trash/` quarantine, or restore by trash_id."""
        from lemmata_core import CleanupPlan

        try:
            root = _resolve_workspace(workspace, default_root)
            sweeper = ReferenceAwareSweeper(root)
            if restore_trash_id:
                restored = sweeper.restore_trash(restore_trash_id)
                return {"restored": str(restored)}
            if not plan_token:
                return {"trash": [t.model_dump(mode="json") for t in sweeper.list_trash()]}
            if not re.fullmatch(r"[0-9a-f]{64}", plan_token):
                return {
                    "error": "Invalid cleanup plan token format (expected 64-char hex SHA-256)",
                    "hint": "Call plan_safe_cleanup first and pass its exact 64-character `plan_token`.",
                }
            plan_file = root / ".research" / "cleanup_plans" / f"{plan_token}.json"
            if not plan_file.is_file():
                return {
                    "error": f"Unknown cleanup plan token '{plan_token}'",
                    "hint": "Generate a fresh token with plan_safe_cleanup (tokens are single-use).",
                }
            plan = CleanupPlan.model_validate_json(plan_file.read_text(encoding="utf-8"))
            records = sweeper.execute_cleanup(plan, plan_token)
            plan_file.unlink(missing_ok=True)
            return {"trashed": [r.model_dump(mode="json") for r in records]}
        except (*_BOUNDARY_ERRORS, FileExistsError) as exc:
            return _boundary_error(
                exc,
                tool="execute_safe_cleanup",
                hint=(
                    "Pass plan_token (exact 64-char hex SHA-256 from plan_safe_cleanup) to "
                    "soft-trash eligible files, restore_trash_id to restore, or omit both to list trash."
                ),
            )
