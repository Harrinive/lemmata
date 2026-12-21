"""Unified lean high-level intent MCP server (`lemmata-mcp`).

Exposes 13 crisp, workflow-oriented physics tools locally (+ 1 auto-gated
`cluster_jobs` tool when a Slurm cluster such as Quest is configured).

Lazily initializes all stores on first tool call so startup from Acpira's
read-only (`0o555`) frozen plugin snapshot never touches disk.
"""

from __future__ import annotations

import ast
import json
import os
import re
import time
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from lemmata_core import (
    ArtifactManifest,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClusterJobSpec,
    EdgeKind,
    EpistemicStatus,
    Hdf5SliceRequest,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RunCard,
    RunStatus,
    VerificationContract,
    VerificationReceipt,
    check_convention_drift,
    create_mcp_server,
    load_backtracks,
    load_conventions,
    parse_convention_assertions,
)
from lemmata_gc import ReferenceAwareSweeper, is_scientific_binary
from lemmata_hpc import (
    ClusterAuthError,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SrunxHpcAdapter,
    validate_sbatch_script,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    analyze_knowledge_graph,
    scan_research_corpus,
    validate_claim_id,
)
from lemmata_kg.curator import (
    DEFAULT_STATE_REL,
    CuratorState,
    _is_claim_protected,
    load_curator_state,
)
from lemmata_kg.organizer import check_edge_semantics, find_antiparallel_edge_pairs
from lemmata_runs import LemmataRunStore, LocalHdf5Adapter, hash_python_files
from lemmata_verify import (
    PhysicsVerificationGate,
    ZoteroArxivAdapter,
    check_latex_hardcoded_numbers,
    verify_receipt_integrity,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from lemmata_cli.workbench_service import (
    WorkbenchService,
    detect_configured_clusters,
    rank_observable_key,
)

_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
_SAVEFIG_RE = re.compile(r"""savefig\s*\(\s*["']([^"']+\.(?:png|svg|pdf))["']""", re.IGNORECASE)
_EXCLUDED_CLEANUP_DIRS = frozenset({".git", ".research", ".venv"})
_BOUNDARY_ERRORS = (ValueError, KeyError, TypeError, ValidationError, FileNotFoundError)
_ANALYTICAL_GROUNDED_VERIFIED_KINDS = frozenset(
    {
        ClaimKind.ASSUMPTION,
        ClaimKind.LEMMA,
        ClaimKind.DERIVATION,
        ClaimKind.NEGATIVE_RESULT,
        ClaimKind.REGIME,
    }
)

ClaimKindLiteral = Literal[
    "question",
    "claim",
    "lemma",
    "derivation",
    "evidence",
    "assumption",
    "regime",
    "negative_result",
    "source",
    "figure",
]
EpistemicStatusLiteral = Literal[
    "proposed",
    "verified",
    "stale",
    "refuted",
    "superseded",
    "quarantined",
]
ClaimPriorityLiteral = Literal["core", "supporting", "exploratory", "archived"]
EdgeKindLiteral = Literal[
    "supports",
    "refutes",
    "depends_on",
    "assumes",
    "derived_from",
    "supersedes",
    "valid_in",
    "visualizes",
    "cites",
]
ArtifactRoleLiteral = Literal[
    "canonical",
    "draft_history",
    "audit_log",
    "dropped_note",
    "figure",
    "script",
    "data",
]


class ArtifactInput(BaseModel):
    """Grounded artifact pointer linking a claim to an existing workspace file, run, HDF5 dataset, or citation."""

    model_config = ConfigDict(extra="allow")

    file: str | None = Field(
        default=None,
        description="Workspace-relative path to an existing file on disk (non-existent or traversal paths are stripped).",
    )
    line_start: int | None = Field(default=None, description="1-based starting line number.")
    line_end: int | None = Field(default=None, description="1-based ending line number.")
    hdf5_path: str | None = Field(default=None, description="Dataset path inside an HDF5 archive.")
    run_id: str | None = Field(default=None, description="Associated logged RunCard ID.")
    logic_hash: str | None = Field(
        default=None, description="AST logic_hash of the backing simulation/verification script."
    )
    zotero_key: str | None = Field(default=None, description="Verified local Zotero item key.")
    arxiv_id: str | None = Field(default=None, description="Verified arXiv identifier.")
    sha256: str | None = Field(default=None, description="Optional content SHA-256 digest.")
    role: ArtifactRoleLiteral | str | None = Field(
        default=None,
        description="Artifact role: canonical, draft_history, audit_log, dropped_note, figure, script, or data.",
    )


class InlineEdgeInput(BaseModel):
    """Outgoing typed edge from the claim being recorded."""

    target: str = Field(description="Target claim ID.")
    kind: EdgeKindLiteral = Field(
        default="depends_on",
        description=(
            "Edge kind: supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites. "
            "Directionality: source --depends_on/assumes/derived_from/valid_in--> target (staleness target->source); "
            "source --supports--> target (staleness source->target); new_claim --supersedes--> old_claim."
        ),
    )
    valence: float = Field(
        default=1.0,
        description="Edge valence: +1.0 for supporting/neutral, -1.0 for refuting.",
    )
    note: str = Field(default="", description="Brief physics note explaining the relationship.")


class BatchEdgeInput(BaseModel):
    """Explicit directed edge between two claim IDs in `record_claims_batch`."""

    source: str = Field(description="Source claim ID.")
    target: str = Field(description="Target claim ID.")
    kind: EdgeKindLiteral = Field(
        default="depends_on",
        description=(
            "Edge kind: supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites. "
            "Directionality: source --depends_on/assumes/derived_from/valid_in--> target (staleness target->source); "
            "source --supports--> target (staleness source->target); new_claim --supersedes--> old_claim."
        ),
    )
    valence: float = Field(
        default=1.0,
        description="Edge valence: +1.0 for supporting/neutral, -1.0 for refuting.",
    )
    note: str = Field(default="", description="Brief physics note explaining the relationship.")


class BatchClaimInput(BaseModel):
    """One claim entry passed to `record_claims_batch`."""

    model_config = ConfigDict(extra="allow")

    id: str | None = Field(
        default=None,
        description="Optional filename-safe claim ID ([A-Za-z0-9][A-Za-z0-9._-]*). Auto-generated if omitted.",
    )
    title: str = Field(min_length=1, description="Concise non-empty physics title.")
    statement: str = Field(description="Atomic physical statement with clean LaTeX ($...$).")

    @field_validator("title")
    @classmethod
    def _validate_non_empty_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim title must be a non-empty string.")
        return cleaned
    kind: ClaimKindLiteral = Field(
        default="claim",
        description="Node kind: question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure.",
    )
    status: EpistemicStatusLiteral = Field(
        default="proposed",
        description=(
            "Epistemic status: proposed|verified|stale|refuted|superseded|quarantined "
            "('verified' requires a passing VerificationReceipt for claim/evidence, or at least one "
            "grounded workspace artifact for assumption/lemma/derivation/negative_result/regime)."
        ),
    )
    priority: ClaimPriorityLiteral = Field(
        default="supporting",
        description="Narrative priority orthogonal to status: core (3-7 spine pillars), supporting (lemmas/proofs/audits), exploratory (open branches), archived (dropped/superseded).",
    )
    priority_rationale: str = Field(
        default="",
        description="Concise justification for priority (required for 'core' and 'archived' claims).",
    )
    spine_order: int | None = Field(
        default=None,
        description="Optional 1..K narrative ordering along the core spine.",
    )
    regime: dict[str, Any] = Field(
        default_factory=dict,
        description="Physical parameter regime dictionary (e.g. {'E_J_GHz': 4.0}).",
    )
    artifacts: list[ArtifactInput] = Field(
        default_factory=list,
        description="Grounding pointers to existing workspace files, runs, HDF5 datasets, or verified citations.",
    )
    edges: list[InlineEdgeInput] = Field(
        default_factory=list,
        description="Optional outgoing edges from this claim (may reference other claims in the same batch).",
    )
    tags: list[str] = Field(default_factory=list, description="Topic/method tags.")
    cluster: str | None = Field(default=None, description="Semantic topic cluster label.")
    receipt_id: str | None = Field(
        default=None, description="Passing VerificationReceipt ID unlocking status='verified'."
    )
    run_id: str | None = Field(
        default=None, description="Associated RunCard ID (attached as artifact and checked for receipt)."
    )


class UpdateNodeFieldsInput(BaseModel):
    """Complete set of allowed `fields` for `propose_knowledge_refactor` `update_node` operations."""

    title: str | None = Field(default=None, description="Replacement claim title.")
    statement: str | None = Field(default=None, description="Replacement full statement text.")

    @field_validator("title")
    @classmethod
    def _validate_optional_title(cls, value: str | None) -> str | None:
        if value is not None:
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Replacement claim title must be a non-empty string.")
            return cleaned
        return None
    append_statement: str | None = Field(
        default=None,
        description="Non-destructive paragraph appended to the existing statement without overwriting human notes.",
    )
    status: EpistemicStatusLiteral | None = Field(
        default=None,
        description="Epistemic status: proposed|verified|stale|refuted|superseded|quarantined.",
    )
    priority: ClaimPriorityLiteral | None = Field(
        default=None,
        description="Narrative priority: core|supporting|exploratory|archived.",
    )
    priority_rationale: str | None = Field(
        default=None, description="Justification for priority tier."
    )
    spine_order: int | None = Field(
        default=None, description="1..K narrative spine order (or null to clear)."
    )
    kind: ClaimKindLiteral | None = Field(
        default=None,
        description="Node kind: question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure.",
    )
    regime: dict[str, Any] | None = Field(default=None, description="Replacement regime dict.")
    add_regime: dict[str, Any] | None = Field(
        default=None, description="Non-destructive regime keys merged into existing regime."
    )
    merge_regime: dict[str, Any] | None = Field(
        default=None, description="Alias for add_regime."
    )
    artifacts: list[ArtifactInput] | None = Field(
        default=None, description="Replacement artifact list."
    )
    add_artifacts: list[ArtifactInput] | None = Field(
        default=None,
        description="Non-destructive artifacts merged with existing artifacts (deduplicated).",
    )
    tags: list[str] | None = Field(default=None, description="Replacement tags list.")
    add_tags: list[str] | None = Field(
        default=None, description="Non-destructive tags appended to existing tags."
    )
    cluster: str | None = Field(default=None, description="Semantic topic cluster label.")
    color: str | None = Field(default=None, description="Visual accent hex color.")
    user_locked: bool | None = Field(default=None, description="Explicit human-lock flag.")
    conventions_sha256: str | None = Field(
        default=None, description="Pinned conventions.yaml SHA-256 hash."
    )


class RefactorOperationInput(BaseModel):
    """One Knowledge PR refactor operation passed to `propose_knowledge_refactor`."""

    model_config = ConfigDict(extra="allow")

    op: Literal[
        "update_node",
        "add_edge",
        "remove_edge",
        "merge",
        "split",
        "supersede",
        "recluster",
    ] = Field(description="Operation type.")
    node_id: str | None = Field(default=None, description="Target claim ID for update_node.")
    fields: UpdateNodeFieldsInput | None = Field(
        default=None,
        description="Field updates for update_node (prefer append_statement/add_artifacts/add_tags/add_regime).",
    )
    source: str | None = Field(
        default=None,
        description="Source claim ID for add_edge/remove_edge (new_claim for supersedes).",
    )
    target: str | None = Field(
        default=None,
        description="Target claim ID for add_edge/remove_edge (old_claim for supersedes).",
    )
    kind: EdgeKindLiteral | ClaimKindLiteral | None = Field(
        default=None,
        description=(
            "For add_edge/remove_edge: EdgeKind (supports|refutes|depends_on|assumes|derived_from|"
            "supersedes|valid_in|visualizes|cites). For merge: optional ClaimKind."
        ),
    )
    valence: float | None = Field(default=None, description="Edge valence for add_edge (+1.0 / -1.0).")
    note: str | None = Field(default=None, description="Edge or supersede note.")
    source_ids: list[str] | None = Field(default=None, description="Claim IDs merged by merge.")
    target_id: str | None = Field(default=None, description="Merged target claim ID for merge.")
    source_id: str | None = Field(default=None, description="Claim ID split by split.")
    new_nodes: list[dict[str, Any]] | None = Field(
        default=None, description="Replacement node dicts for split (each requires 'id' and 'title')."
    )
    old_id: str | None = Field(default=None, description="Replaced claim ID for supersede.")
    new_id: str | None = Field(default=None, description="Replacement claim ID for supersede.")
    new_node: dict[str, Any] | None = Field(
        default=None, description="Optional new claim payload for supersede when new_id does not exist."
    )
    node_ids: list[str] | None = Field(default=None, description="Claim IDs updated by recluster.")
    cluster: str | None = Field(default=None, description="Cluster label for recluster/merge.")
    color: str | None = Field(default=None, description="Optional visual color for recluster/merge.")


_PROPOSE_REFACTOR_HINT = (
    "Pass title (str), rationale (str), and operations (list of dicts). Supported ops: "
    "{'op': 'update_node', 'node_id': 'C-01', 'fields': {'title'|'statement'|'append_statement'|"
    "'status'|'priority'|'priority_rationale'|'spine_order'|'kind'|'regime'|'add_regime'|'merge_regime'|"
    "'artifacts'|'add_artifacts'|'tags'|'add_tags'|'cluster'|'color'|'user_locked'|'conventions_sha256'}}, "
    "{'op': 'add_edge', 'source': 'C-01', 'target': 'A-01', 'kind': 'depends_on'|'assumes'|'derived_from'|"
    "'valid_in'|'supports'|'refutes'|'supersedes'|'visualizes'|'cites'}, "
    "{'op': 'remove_edge', 'source': '...', 'target': '...', 'kind': '...'}, "
    "{'op': 'merge', 'source_ids': ['C-01', 'C-02'], 'target_id': 'C-03'}, "
    "{'op': 'split', 'source_id': 'C-01', 'new_nodes': [{'id': 'C-01a', 'title': '...'}]}, "
    "{'op': 'supersede', 'old_id': 'C-01', 'new_id': 'C-02', 'new_node': {...}}, "
    "{'op': 'recluster', 'node_ids': ['C-01'], 'cluster': 'spectrum'}. "
    "Edge staleness: source --depends_on/assumes/derived_from/valid_in--> target flows target->source; "
    "source --supports--> target flows source->target; new_claim --supersedes--> old_claim."
)


def _boundary_error(exc: Exception, *, tool: str, hint: str) -> dict[str, Any]:
    """Format a tool boundary exception into an actionable JSON error response."""
    return {
        "error": f"{tool}: {exc}",
        "error_type": type(exc).__name__,
        "hint": hint,
    }


def _resolve_workspace(workspace: str | None, default_root: Path) -> Path:
    if workspace and workspace.strip():
        return Path(workspace).expanduser().resolve()
    return default_root


def _rel_workspace_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _validate_workspace_artifact_file(root: Path, raw_path: str) -> str | None:
    """Return workspace-relative POSIX path iff `raw_path` exists strictly inside `root`."""
    cleaned = raw_path.strip()
    if not cleaned:
        return None
    root_resolved = root.resolve()
    candidate = Path(cleaned)
    if not candidate.is_absolute() and ".." in candidate.parts:
        return None
    try:
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (root_resolved / candidate).resolve()
        )
    except OSError:
        return None
    if not resolved.is_relative_to(root_resolved) or not resolved.exists():
        return None
    return resolved.relative_to(root_resolved).as_posix()


def _validate_claim_artifacts(
    root: Path,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate claim artifacts against workspace disk, stripping non-existent or traversal files."""
    validated: list[dict[str, Any]] = []
    stripped: list[str] = []
    seen_keys: set[str] = set()

    for raw in artifacts or []:
        if isinstance(raw, BaseModel):
            raw_dict: dict[str, Any] = raw.model_dump(mode="python", exclude_none=True)
        elif isinstance(raw, str):
            raw_dict = {"file": raw}
        elif isinstance(raw, Mapping):
            raw_dict = dict(raw)
        else:
            raise ValueError(
                f"Invalid artifact entry {raw!r}: expected dict with 'file'/'run_id' or path string."
            )
        if "path" in raw_dict and "file" not in raw_dict:
            raw_dict["file"] = raw_dict.pop("path")
        if "dataset" in raw_dict and "hdf5_path" not in raw_dict:
            raw_dict["hdf5_path"] = raw_dict.pop("dataset")

        art = ArtifactRef.model_validate(raw_dict)
        new_file = art.file
        new_line_start = art.line_start
        new_line_end = art.line_end
        new_hdf5_path = art.hdf5_path

        if new_file is not None:
            checked = _validate_workspace_artifact_file(root, new_file)
            if checked is None:
                stripped.append(new_file)
                new_file = None
                new_line_start = None
                new_line_end = None
                new_hdf5_path = None
            else:
                new_file = checked

        cleaned = art.model_copy(
            update={
                "file": new_file,
                "line_start": new_line_start,
                "line_end": new_line_end,
                "hdf5_path": new_hdf5_path,
            }
        )
        has_grounding = any(
            getattr(cleaned, fld) is not None
            for fld in ("file", "run_id", "zotero_key", "arxiv_id", "sha256")
        )
        if has_grounding:
            dumped = cleaned.model_dump(mode="json", exclude_none=True)
            key = json.dumps(dumped, sort_keys=True, separators=(",", ":"))
            if key not in seen_keys:
                seen_keys.add(key)
                validated.append(dumped)

    return validated, stripped


def _receipt_has_real_checks(receipt: VerificationReceipt) -> bool:
    """Return True iff `receipt` passed with integrity and at least one non-vacuous invariant."""
    if not receipt.passed or not verify_receipt_integrity(receipt) or not receipt.results:
        return False
    if not all(r.passed for r in receipt.results):
        return False
    for r in receipt.results:
        if r.name == "contract_integrity":
            continue
        if r.name == "no_nan_inf" and "All 0 numeric" in r.message:
            continue
        if r.name == "conventions_match" and "All 0 ASSERT_CONVENTION" in r.message:
            continue
        return True
    return False


def _load_workspace_receipts(root: Path) -> list[VerificationReceipt]:
    """Load all tamper-verified `VerificationReceipt`s from `.research/receipts/`."""
    receipts: list[VerificationReceipt] = []
    receipts_dir = root / ".research" / "receipts"
    if not receipts_dir.is_dir():
        return receipts
    for path in sorted(receipts_dir.rglob("*.json")):
        if not path.is_file():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict) or "receipt_id" not in raw or "passed" not in raw:
            continue
        try:
            rcpt = VerificationReceipt.model_validate(raw)
        except ValidationError:
            continue
        if verify_receipt_integrity(rcpt):
            receipts.append(rcpt)
    return receipts


def _check_verified_claim_gate(
    root: Path,
    *,
    claim_kind: ClaimKind = ClaimKind.CLAIM,
    receipt_id: str | None,
    run_id: str | None,
    validated_artifacts: list[dict[str, Any]],
) -> tuple[bool, str | None]:
    """Gate `status='verified'` on a passing receipt for claim/evidence or grounded artifacts for analytical kinds."""
    receipts = _load_workspace_receipts(root)
    passing = [r for r in receipts if _receipt_has_real_checks(r)]

    if receipt_id:
        if any(r.receipt_id == receipt_id for r in passing):
            return True, None
        return (
            False,
            f"No valid passing VerificationReceipt with real checks found for receipt_id={receipt_id!r}.",
        )

    if run_id:
        if any(r.run_id == run_id for r in passing):
            return True, None
        return (
            False,
            f"No valid passing VerificationReceipt with real checks found for run_id={run_id!r}.",
        )

    art_run_ids = {str(a["run_id"]) for a in validated_artifacts if a.get("run_id")}
    for art_rid in sorted(art_run_ids):
        has_failed = any(r.run_id == art_rid and not r.passed for r in receipts)
        has_pass = any(r.run_id == art_rid for r in passing)
        if has_failed and not has_pass:
            return (
                False,
                f"Referenced run_id={art_rid!r} has a failed VerificationReceipt and no passing receipt.",
            )

    if claim_kind in _ANALYTICAL_GROUNDED_VERIFIED_KINDS and len(validated_artifacts) >= 1:
        return True, None

    if passing:
        return True, None
    if claim_kind in _ANALYTICAL_GROUNDED_VERIFIED_KINDS:
        return (
            False,
            f"Analytical/definitional kind={claim_kind.value!r} requires at least one grounded artifact "
            "(existing workspace file, citation, or passing VerificationReceipt) for status='verified'.",
        )
    return (
        False,
        "No valid passing VerificationReceipt with real checks found in .research/receipts/; "
        "run verify_physics with metrics, convergence_values, or source_files first.",
    )


def _resolve_primary_observable(
    primary_observable: str | None,
    observables: dict[str, Any],
) -> tuple[str | None, list[str]]:
    """Ensure `primary_observable` never points at a non-existent key in `observables`."""
    if not primary_observable or not primary_observable.strip():
        return None, []
    req = primary_observable.strip()
    if not observables:
        return None, [f"primary_observable {req!r} ignored because observables is empty."]
    if req in observables:
        return req, []

    ci_matches = [k for k in observables if k.lower() == req.lower()]
    if len(ci_matches) == 1:
        matched = ci_matches[0]
        return matched, [f"primary_observable {req!r} matched {matched!r} (case-insensitive)."]

    prefix_matches = [k for k in observables if k.lower().startswith(req.lower())]
    if len(prefix_matches) == 1:
        matched = prefix_matches[0]
        return matched, [f"primary_observable {req!r} matched unique prefix key {matched!r}."]

    fallback = min(observables.keys(), key=lambda k: rank_observable_key(k))
    return fallback, [
        f"primary_observable {req!r} not found in observables {sorted(observables.keys())}; "
        f"fell back to {fallback!r}."
    ]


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


def _is_numeric_key_str(key: Any) -> bool:
    if isinstance(key, bool):
        return False
    if isinstance(key, (int, float)):
        return True
    if isinstance(key, str):
        try:
            float(key.strip())
            return True
        except ValueError:
            return False
    return False


def _discover_run_figures(
    root: Path,
    source_files: list[str] | None,
    *,
    recent_window_seconds: float = 180.0,
) -> list[str]:
    """Auto-discover figures from `savefig(...)` calls in `source_files` and recent output plots."""
    discovered: list[str] = []
    seen: set[str] = set()
    root_resolved = root.resolve()

    def _add_if_exists(candidate: Path) -> None:
        try:
            resolved = candidate.resolve()
            if not resolved.is_file() or resolved.suffix.lower() not in _FIGURE_SUFFIXES:
                return
            if not resolved.is_relative_to(root_resolved):
                return
            rel = str(resolved.relative_to(root_resolved))
            if rel not in seen:
                seen.add(rel)
                discovered.append(rel)
        except OSError:
            return

    # 1. Inspect source files via AST + regex for `savefig("...")` string literals
    for src in source_files or []:
        src_path = Path(src)
        abs_src = src_path if src_path.is_absolute() else (root / src_path)
        if not abs_src.is_file():
            continue
        text = abs_src.read_text(encoding="utf-8", errors="ignore")
        for match in _SAVEFIG_RE.findall(text):
            _add_if_exists(root / match)
            _add_if_exists(abs_src.parent / match)
        try:
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    func_name = (
                        func.attr
                        if isinstance(func, ast.Attribute)
                        else (func.id if isinstance(func, ast.Name) else "")
                    )
                    if func_name == "savefig" and node.args:
                        first_arg = node.args[0]
                        if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                            _add_if_exists(root / first_arg.value)
                            _add_if_exists(abs_src.parent / first_arg.value)
        except SyntaxError:
            pass

    # 2. Scan standard output directories for recently written figures (last 3 minutes)
    if not discovered:
        now = time.time()
        candidates: list[tuple[float, Path]] = []
        for subdir in ("runs", "figs", "paper/figs", "outputs"):
            base = root / subdir
            if not base.is_dir():
                continue
            for p in base.rglob("*"):
                if p.is_file() and p.suffix.lower() in _FIGURE_SUFFIXES:
                    try:
                        mtime = p.stat().st_mtime
                    except OSError:
                        continue
                    if (now - mtime) <= recent_window_seconds:
                        candidates.append((mtime, p))
        for _, p in sorted(candidates, key=lambda item: item[0], reverse=True)[:6]:
            _add_if_exists(p)

    return discovered


def _parse_claim_enums(
    kind: str,
    status: str,
    priority: str,
) -> tuple[ClaimKind, EpistemicStatus, ClaimPriority]:
    """Validate claim enum strings at the MCP tool boundary."""
    try:
        parsed_kind = ClaimKind(str(kind).strip())
    except ValueError as exc:
        valid = ", ".join(k.value for k in ClaimKind)
        raise ValueError(f"Invalid claim kind {kind!r}; expected one of: {valid}") from exc
    try:
        parsed_status = EpistemicStatus(str(status).strip().lower())
    except ValueError as exc:
        valid = ", ".join(s.value for s in EpistemicStatus)
        raise ValueError(f"Invalid claim status {status!r}; expected one of: {valid}") from exc
    try:
        parsed_priority = ClaimPriority(str(priority).strip().lower())
    except ValueError as exc:
        valid = ", ".join(p.value for p in ClaimPriority)
        raise ValueError(
            f"Invalid claim priority {priority!r}; expected one of: {valid}"
        ) from exc
    return parsed_kind, parsed_status, parsed_priority


def _parse_edge_specs(
    source_id: str,
    raw_edges: list[InlineEdgeInput | BatchEdgeInput | dict[str, Any]] | None,
) -> list[KnowledgeEdge]:
    """Validate edge dicts or typed edge models into `KnowledgeEdge` instances."""
    parsed: list[KnowledgeEdge] = []
    for raw_edge in raw_edges or []:
        if isinstance(raw_edge, BaseModel):
            edge_map: Mapping[str, Any] = raw_edge.model_dump(mode="python", exclude_none=True)
        elif isinstance(raw_edge, Mapping):
            edge_map = raw_edge
        else:
            raise ValueError(
                f"Each edge must be a dict with 'target' and 'kind', got {type(raw_edge).__name__}."
            )
        src = str(edge_map.get("source") or edge_map.get("from") or source_id).strip()
        tgt = str(edge_map.get("target") or edge_map.get("to") or "").strip()
        ekind_str = str(edge_map.get("kind") or edge_map.get("edge_kind") or "depends_on").strip()
        if not src or not tgt:
            continue
        try:
            ekind = EdgeKind(ekind_str)
        except ValueError as exc:
            valid = ", ".join(e.value for e in EdgeKind)
            raise ValueError(f"Invalid edge kind {ekind_str!r}; expected one of: {valid}") from exc
        parsed.append(
            KnowledgeEdge(
                source=src,
                target=tgt,
                kind=ekind,
                valence=float(edge_map.get("valence", 1.0)),
                note=str(edge_map.get("note", "")),
            )
        )
    return parsed


def _record_or_propose_claim(
    *,
    root: Path,
    eng: KnowledgeGraphEngine,
    curator_state: CuratorState,
    title: str,
    statement: str,
    kind: str = "claim",
    status: str = "proposed",
    priority: str = "supporting",
    priority_rationale: str = "",
    spine_order: int | None = None,
    explicit_priority: bool = True,
    explicit_spine_order: bool = False,
    regime: dict[str, Any] | None = None,
    artifacts: list[ArtifactInput | dict[str, Any] | str] | None = None,
    edges: list[InlineEdgeInput | BatchEdgeInput | dict[str, Any]] | None = None,
    tags: list[str] | None = None,
    cluster: str | None = None,
    claim_id: str | None = None,
    receipt_id: str | None = None,
    run_id: str | None = None,
    write_inline_edges: bool = True,
) -> dict[str, Any]:
    """Single validated write path shared by `record_claim` and `record_claims_batch`."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Claim title must be a non-empty string.")
    clean_title = title.strip()
    parsed_kind, parsed_status, parsed_priority = _parse_claim_enums(kind, status, priority)
    cid = validate_claim_id(claim_id.strip()) if claim_id and claim_id.strip() else f"C-{uuid.uuid4().hex[:8].upper()}"
    parsed_edges = _parse_edge_specs(cid, edges)

    validated_arts, stripped_artifacts = _validate_claim_artifacts(root, artifacts)
    if run_id and not any(a.get("run_id") == run_id for a in validated_arts):
        validated_arts.append({"run_id": run_id})

    effective_status = parsed_status
    downgrade_reason: str | None = None
    if effective_status == EpistemicStatus.VERIFIED:
        ok_verified, reason = _check_verified_claim_gate(
            root,
            claim_kind=parsed_kind,
            receipt_id=receipt_id,
            run_id=run_id,
            validated_artifacts=validated_arts,
        )
        if not ok_verified:
            effective_status = EpistemicStatus.PROPOSED
            downgrade_reason = reason

    clean_stmt = statement.strip()
    clean_rationale = priority_rationale.strip()

    existing_pair = eng.store.read_claim(cid)
    if existing_pair is not None:
        existing_node, existing_edges = existing_pair
        protected, protect_reason = _is_claim_protected(existing_node, curator_state)

        target_status = effective_status
        if (
            existing_node.status == EpistemicStatus.VERIFIED
            and target_status == EpistemicStatus.PROPOSED
        ):
            target_status = EpistemicStatus.VERIFIED

        target_priority = parsed_priority if explicit_priority else existing_node.priority
        target_rationale = clean_rationale if clean_rationale else existing_node.priority_rationale
        target_spine = spine_order if explicit_spine_order else existing_node.spine_order

        if protected:
            fields: dict[str, Any] = {}
            if clean_title and clean_title != existing_node.title:
                fields["title"] = clean_title
            if clean_stmt and clean_stmt != existing_node.statement.strip():
                if existing_node.statement.strip() and existing_node.statement.strip() in clean_stmt:
                    fields["statement"] = clean_stmt
                else:
                    fields["append_statement"] = clean_stmt
            if parsed_kind != existing_node.kind:
                fields["kind"] = parsed_kind.value
            if target_status != existing_node.status:
                fields["status"] = target_status.value
            if target_priority != existing_node.priority:
                fields["priority"] = target_priority.value
            if target_rationale != existing_node.priority_rationale:
                fields["priority_rationale"] = target_rationale
            if target_spine != existing_node.spine_order:
                fields["spine_order"] = target_spine
            if regime:
                merged_regime = {**existing_node.regime, **regime}
                if merged_regime != existing_node.regime:
                    fields["regime"] = merged_regime
            if validated_arts:
                existing_art_keys = {
                    json.dumps(
                        a.model_dump(mode="json", exclude_none=True),
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    for a in existing_node.artifacts
                }
                new_arts = [
                    a
                    for a in validated_arts
                    if json.dumps(a, sort_keys=True, separators=(",", ":"))
                    not in existing_art_keys
                ]
                if new_arts:
                    fields["add_artifacts"] = new_arts
            if tags:
                new_tags = [t for t in tags if t not in existing_node.tags]
                if new_tags:
                    fields["add_tags"] = new_tags
            if cluster is not None and existing_node.cluster is None:
                fields["cluster"] = cluster

            ops: list[dict[str, Any]] = []
            if fields:
                ops.append({"op": "update_node", "node_id": cid, "fields": fields})
            existing_edge_keys = {(e.source, e.target, e.kind.value) for e in existing_edges}
            for edge in parsed_edges:
                if edge.target and (cid, edge.target, edge.kind.value) not in existing_edge_keys:
                    ops.append(
                        {
                            "op": "add_edge",
                            "source": cid,
                            "target": edge.target,
                            "kind": edge.kind.value,
                            "valence": edge.valence,
                            "note": edge.note,
                        }
                    )

            out_pr: dict[str, Any] = {
                "action": "routed_to_proposal",
                "routed_to_proposal": True,
                "claim_id": cid,
                "reason": protect_reason,
                "stripped_artifacts": stripped_artifacts,
            }
            if ops:
                proposal = eng.propose_refactor(
                    title=f"Proposed update to {cid}: {(clean_title or existing_node.title)[:64]}",
                    rationale=(
                        f"Existing claim '{cid}' is protected ({protect_reason}); "
                        "routed update to a reviewable Knowledge PR without overwriting."
                    ),
                    operations=ops,
                )
                out_pr["proposal"] = proposal.model_dump(mode="json")
            else:
                out_pr["proposal"] = None
                out_pr["no_changes"] = True
            if downgrade_reason:
                out_pr["status_downgraded"] = True
                out_pr["downgrade_reason"] = downgrade_reason
            return out_pr

        # Unprotected existing claim: update in-place while preserving visual layout
        existing_art_keys = {
            json.dumps(
                a.model_dump(mode="json", exclude_none=True),
                sort_keys=True,
                separators=(",", ":"),
            )
            for a in existing_node.artifacts
        }
        merged_arts = list(existing_node.artifacts)
        for raw_a in validated_arts:
            key = json.dumps(raw_a, sort_keys=True, separators=(",", ":"))
            if key not in existing_art_keys:
                existing_art_keys.add(key)
                merged_arts.append(ArtifactRef.model_validate(raw_a))

        merged_tags = list(dict.fromkeys([*existing_node.tags, *(tags or [])]))
        updated_node = existing_node.model_copy(
            update={
                "kind": parsed_kind,
                "title": clean_title or existing_node.title,
                "statement": clean_stmt or existing_node.statement,
                "status": target_status,
                "priority": target_priority,
                "priority_rationale": target_rationale,
                "spine_order": target_spine,
                "regime": {**existing_node.regime, **(regime or {})},
                "artifacts": merged_arts,
                "tags": merged_tags,
                "cluster": cluster if cluster is not None else existing_node.cluster,
            }
        )
        eng.upsert_node(updated_node, actor="lemmata")
        created_edges_out: list[dict[str, Any]] = []
        if write_inline_edges:
            for edge in parsed_edges:
                eng.add_edge(edge, actor="lemmata")
                created_edges_out.append(edge.model_dump(mode="json"))
        res_upd: dict[str, Any] = {
            "action": "updated",
            "id": cid,
            "title": updated_node.title,
            "status": updated_node.status.value,
            "priority": updated_node.priority.value,
            "spine_order": updated_node.spine_order,
            "file": f"knowledge/claims/{cid}.md",
            "edges": created_edges_out,
            "stripped_artifacts": stripped_artifacts,
        }
        if downgrade_reason:
            res_upd["status_downgraded"] = True
            res_upd["downgrade_reason"] = downgrade_reason
        return res_upd

    # Brand new claim
    art_objs = [ArtifactRef.model_validate(a) for a in validated_arts]
    node = ClaimNode(
        id=cid,
        kind=parsed_kind,
        title=clean_title,
        statement=clean_stmt,
        status=effective_status,
        priority=parsed_priority,
        priority_rationale=clean_rationale,
        spine_order=spine_order,
        regime=dict(regime or {}),
        artifacts=art_objs,
        tags=list(tags or []),
        cluster=cluster,
    )
    eng.upsert_node(node, actor="lemmata")
    created_edges_new: list[dict[str, Any]] = []
    if write_inline_edges:
        for edge in parsed_edges:
            eng.add_edge(edge, actor="lemmata")
            created_edges_new.append(edge.model_dump(mode="json"))

    res_new: dict[str, Any] = {
        "action": "created",
        "id": cid,
        "title": node.title,
        "status": node.status.value,
        "priority": node.priority.value,
        "spine_order": node.spine_order,
        "file": f"knowledge/claims/{cid}.md",
        "edges": created_edges_new,
        "stripped_artifacts": stripped_artifacts,
    }
    if downgrade_reason:
        res_new["status_downgraded"] = True
        res_new["downgrade_reason"] = downgrade_reason
    return res_new


def build_workbench_mcp_server(
    project_root: Path | str | None = None,
    *,
    include_cluster_tool: bool | None = None,
) -> Any:
    """Build the unified lean `lemmata` MCP server (13 tools local, 14 with cluster)."""
    default_root = Path(
        project_root
        or os.environ.get("LEMMATA_PROJECT_ROOT")
        or os.environ.get("ACPIRA_WORKSPACE")
        or "."
    ).resolve()

    mcp = create_mcp_server(
        "lemmata",
        instructions=(
            "High-level physics research workbench tools. Treat these tools as a self-contained "
            "black box: rely on their typed tool schemas and never inspect plugin internals or "
            "workbench source code unless explicitly asked to debug the workbench. Run silently "
            "under the hood and reply in pure physics prose and plots.\n"
            "KG enums — kind: question|claim|lemma|derivation|evidence|assumption|regime|"
            "negative_result|source|figure; status: proposed|verified|stale|refuted|superseded|"
            "quarantined (verified requires a passing VerificationReceipt for claim/evidence, or "
            "grounded workspace artifacts for assumption/lemma/derivation/negative_result/regime); "
            "priority: core|supporting|exploratory|archived; edge kind: supports|refutes|depends_on|"
            "assumes|derived_from|supersedes|valid_in|visualizes|cites.\n"
            "Edge directionality — source --depends_on/assumes/derived_from/valid_in--> target "
            "(staleness flows target->source); source --supports--> target (staleness source->target); "
            "figure --visualizes--> claim (staleness claim->figure); new_claim --supersedes--> old_claim."
        ),
    )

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

            return {
                "conventions": conv.model_dump(mode="json") if conv else None,
                "convention_drifts": drifts,
                "backtracks": backtracks,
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
            if receipt.passed and not _receipt_has_real_checks(receipt):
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
    def log_study_run(
        name: str,
        scientific_intent: str,
        physical_params: dict[str, Any] | None = None,
        numerical_params: dict[str, Any] | None = None,
        observables: dict[str, Any] | None = None,
        primary_observable: str | None = None,
        observable_labels: dict[str, str] | None = None,
        parameter_labels: dict[str, str] | None = None,
        figures: list[str] | None = None,
        hdf5_datasets: list[str] | None = None,
        source_files: list[str] | None = None,
        claim_ids: list[str] | None = None,
        tags: list[str] | None = None,
        status: Literal["running", "success", "failed", "crashed", "cancelled"] = "success",
        health: Literal["pass", "warn", "fail", "unverified"] = "pass",
        workspace: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Record a simulation run with 3-tier AST logic hash, physics labels, and auto-discovered figures."""
        try:
            root = _resolve_workspace(workspace, default_root)
            store = LemmataRunStore(root)
            logic_hash = ast_hash = source_hash = None
            if source_files:
                resolved_src = [Path(p) if Path(p).is_absolute() else root / p for p in source_files]
                existing = [p for p in resolved_src if p.is_file()]
                if existing:
                    cv = hash_python_files(existing)
                    logic_hash, ast_hash, source_hash = cv.logic_hash, cv.ast_hash, cv.source_hash

            resolved_figures = list(figures or [])
            if not resolved_figures:
                resolved_figures = _discover_run_figures(root, source_files)

            obs_dict = dict(observables or {})
            resolved_primary, warnings = _resolve_primary_observable(primary_observable, obs_dict)

            card = RunCard(
                run_id=run_id or f"run-{uuid.uuid4().hex[:8]}",
                name=name,
                status=RunStatus(status),
                scientific_intent=scientific_intent,
                claim_ids=claim_ids or [],
                logic_hash=logic_hash,
                ast_hash=ast_hash,
                source_hash=source_hash,
                parameters=ParameterSplit(
                    physical=physical_params or {},
                    numerical=numerical_params or {},
                ),
                observables=obs_dict,
                primary_observable=resolved_primary,
                observable_labels=observable_labels or {},
                parameter_labels=parameter_labels or {},
                source_files=[
                    _rel_workspace_path(Path(p) if Path(p).is_absolute() else root / p, root)
                    for p in (source_files or [])
                ],
                overall_health=HealthStatus(health),
                figures=resolved_figures,
                hdf5_datasets=hdf5_datasets or [],
                tags=tags or [],
            )
            saved = store.log_run(card)
            for fig in resolved_figures:
                fpath = Path(fig)
                abs_fig = fpath if fpath.is_absolute() else root / fpath
                if abs_fig.is_file():
                    store.register_figure(abs_fig, [saved.run_id], used_datasets=hdf5_datasets or [])
            out = dict(saved.model_dump(mode="json"))
            if warnings:
                out["warnings"] = warnings
            return out
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="log_study_run",
                hint=(
                    "Pass name (str), scientific_intent (str), physical_params/numerical_params/observables "
                    "(dicts), primary_observable matching a key in observables, status in "
                    "{'running','success','failed','crashed','cancelled'}, and health in "
                    "{'pass','warn','fail','unverified'}."
                ),
            )

    @mcp.tool()
    def inspect_studies(
        workspace: str | None = None,
        study_id: str | None = None,
        filter_mode: Literal["active", "pinned", "archived", "all"] = "active",
        hdf5_path: str | None = None,
        dataset: str | None = None,
        selection: str = ":",
        complex_mode: Literal["magnitude", "phase", "real", "imag", "both"] = "magnitude",
    ) -> dict[str, Any]:
        """List grouped Studies, inspect one Study (heatmaps & diffs), or slice a bounded complex HDF5 dataset."""
        try:
            root = _resolve_workspace(workspace, default_root)
            if hdf5_path:
                adapter = LocalHdf5Adapter()
                h5_abs = Path(hdf5_path)
                h5_resolved = str(h5_abs if h5_abs.is_absolute() else (root / h5_abs))
                if dataset:
                    req = Hdf5SliceRequest(
                        file_path=h5_resolved,
                        dataset_path=dataset,
                        selection=selection,
                        complex_mode=complex_mode,
                    )
                    return dict(adapter.read_slice(req).model_dump(mode="json"))
                return {
                    "datasets": [
                        d.model_dump(mode="json") for d in adapter.list_datasets(h5_resolved)
                    ]
                }

            svc = WorkbenchService(root)
            if study_id:
                detail = svc.get_study_detail(study_id)
                if detail is None:
                    return {
                        "error": f"Study '{study_id}' not found",
                        "hint": "Call inspect_studies(filter_mode='all') to list available study_ids.",
                    }
                # Strip large base64 thumbnails from LLM tool output to keep token budget lean
                detail.pop("thumbnail_data_uri", None)
                for g in detail.get("gallery", []):
                    g.pop("data_uri", None)
                for fi in detail.get("figure_items", []):
                    fi.pop("data_uri", None)
                for ax in detail.get("stepper_axes", []):
                    for st in ax.get("steps", []):
                        st.pop("figure_data_uri", None)
                return detail

            res = svc.list_studies(filter_mode=filter_mode)
            for s in res["studies"]:
                s.pop("thumbnail_data_uri", None)
                for fi in s.get("figure_items", []):
                    fi.pop("data_uri", None)
            return res
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="inspect_studies",
                hint=(
                    "Pass optional study_id, filter_mode in {'active','pinned','archived','all'}, "
                    "or hdf5_path with optional dataset/selection."
                ),
            )

    @mcp.tool()
    def record_claim(
        title: Annotated[str, Field(min_length=1, description="Concise non-empty physics title for the claim.")],
        statement: Annotated[str, Field(description="Atomic physical statement using clean LaTeX ($...$).")],
        kind: Annotated[
            ClaimKindLiteral,
            Field(
                description="Node kind: question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure."
            ),
        ] = "claim",
        status: Annotated[
            EpistemicStatusLiteral,
            Field(
                description=(
                    "Epistemic status: proposed|verified|stale|refuted|superseded|quarantined "
                    "(default 'proposed'; 'verified' requires a passing non-vacuous VerificationReceipt "
                    "for claim/evidence, or at least one grounded artifact for "
                    "assumption/lemma/derivation/negative_result/regime)."
                )
            ),
        ] = "proposed",
        priority: Annotated[
            ClaimPriorityLiteral,
            Field(
                description="Big-picture narrative priority orthogonal to status: core (3-7 spine pillars), supporting (proofs/methods/audits), exploratory (open branches), archived (dropped/superseded)."
            ),
        ] = "supporting",
        priority_rationale: Annotated[
            str,
            Field(description="Concise justification for priority tier (required for 'core' and 'archived' claims)."),
        ] = "",
        spine_order: Annotated[
            int | None,
            Field(description="Optional 1..K narrative order along the core spine."),
        ] = None,
        regime: Annotated[
            dict[str, Any] | None,
            Field(description="Physical parameter regime dictionary."),
        ] = None,
        artifacts: Annotated[
            list[ArtifactInput] | None,
            Field(
                description="Grounding pointers (file, line_start, line_end, hdf5_path, run_id, logic_hash, zotero_key, arxiv_id, sha256, role)."
            ),
        ] = None,
        edges: Annotated[
            list[InlineEdgeInput] | None,
            Field(
                description=(
                    "Outgoing typed edges ({target, kind, valence, note}). Directionality: "
                    "source --depends_on/assumes/derived_from/valid_in--> target (staleness target->source); "
                    "source --supports--> target (staleness source->target); new_claim --supersedes--> old_claim."
                )
            ),
        ] = None,
        tags: Annotated[list[str] | None, Field(description="Topic/method tags.")] = None,
        cluster: Annotated[str | None, Field(description="Semantic topic cluster label.")] = None,
        claim_id: Annotated[
            str | None,
            Field(description="Optional stable filename-safe claim ID ([A-Za-z0-9][A-Za-z0-9._-]*)."),
        ] = None,
        receipt_id: Annotated[
            str | None,
            Field(description="Passing VerificationReceipt ID unlocking status='verified'."),
        ] = None,
        run_id: Annotated[
            str | None,
            Field(description="Associated RunCard ID (linked as artifact and checked for receipt)."),
        ] = None,
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Create a grounded claim under `knowledge/claims/` (default `proposed`, `supporting`).

        Epistemic `verified` contract: `claim` and `evidence` strictly require a passing non-vacuous
        `VerificationReceipt` in `.research/receipts/`; analytical/definitional kinds
        (`assumption`, `lemma`, `derivation`, `negative_result`, `regime`) may be recorded as
        `verified` when grounded in at least one valid workspace artifact (still keep `proposed`
        when a proof has open caveats or awaits human review).

        Validates every artifact file against disk, downgrades unauthorized `status="verified"` to
        `status="proposed"`, records big-picture `priority`/`priority_rationale`/`spine_order`,
        and automatically routes updates to existing protected/human-edited claims through a
        reviewable Knowledge PR instead of overwriting.
        """
        try:
            root = _resolve_workspace(workspace, default_root)
            eng = KnowledgeGraphEngine(root)
            if claim_id:
                eng.rebuild_index()
            curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)
            explicit_priority = (
                priority != "supporting"
                or bool(priority_rationale.strip())
                or spine_order is not None
            )
            result = _record_or_propose_claim(
                root=root,
                eng=eng,
                curator_state=curator_state,
                title=title,
                statement=statement,
                kind=kind,
                status=status,
                priority=priority,
                priority_rationale=priority_rationale,
                spine_order=spine_order,
                explicit_priority=explicit_priority,
                explicit_spine_order=spine_order is not None,
                regime=regime,
                artifacts=list(artifacts) if artifacts is not None else None,
                edges=list(edges) if edges is not None else None,
                tags=tags,
                cluster=cluster,
                claim_id=claim_id,
                receipt_id=receipt_id,
                run_id=run_id,
                write_inline_edges=True,
            )
            result.pop("action", None)
            return result
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="record_claim",
                hint=(
                    "Pass title, statement, optional kind (question|claim|lemma|derivation|evidence|"
                    "assumption|regime|negative_result|source|figure), status (proposed|verified|"
                    "stale|refuted|superseded|quarantined; 'verified' requires a passing receipt), "
                    "priority (core|supporting|exploratory|archived), priority_rationale, spine_order, "
                    "artifacts ([{'file', 'line_start', 'line_end', 'hdf5_path', 'run_id', 'logic_hash', "
                    "'zotero_key', 'arxiv_id', 'sha256', 'role'}]), edges ([{'target', 'kind', 'valence', "
                    "'note'}]), and optional claim_id/receipt_id/run_id."
                ),
            )

    @mcp.tool()
    def record_claims_batch(
        claims: Annotated[
            list[BatchClaimInput],
            Field(
                description=(
                    "List of prioritized claim entries (id, title, statement, kind, status, priority, "
                    "priority_rationale, spine_order, regime, artifacts, edges, tags, cluster, receipt_id, run_id)."
                )
            ),
        ],
        edges: Annotated[
            list[BatchEdgeInput] | None,
            Field(
                description=(
                    "Optional cross-claim directed edges ({source, target, kind, valence, note}). "
                    "Directionality: source --depends_on/assumes/derived_from/valid_in--> target "
                    "(staleness target->source); source --supports--> target (staleness source->target); "
                    "new_claim --supersedes--> old_claim."
                )
            ),
        ] = None,
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Batch-record prioritized grounded claims and typed edges while protecting existing/human-edited claims.

        Validates every artifact file against disk, enforces calibrated `verified` gating (strict
        passing `VerificationReceipt` for `claim`/`evidence`; grounded workspace artifacts for
        `assumption`/`lemma`/`derivation`/`negative_result`/`regime`), routes updates to protected
        claims (`verified`, `user_locked`, or human-edited) through reviewable Knowledge PRs
        instead of overwriting, upserts new/unprotected claims with `priority`/`priority_rationale`/
        `spine_order`, wires validated edges across the batch, and reports immediate edge-semantics
        warnings (`reversed_supersedes`, `question_as_prerequisite`, `caveat_as_supports`,
        `antiparallel_edge_pair`).
        """
        try:
            if not isinstance(claims, list):
                raise TypeError("claims must be a list of claim dicts.")
            root = _resolve_workspace(workspace, default_root)
            eng = KnowledgeGraphEngine(root)
            eng.rebuild_index()
            curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)

            created: list[str] = []
            updated: list[str] = []
            routed_to_proposals: list[dict[str, Any]] = []
            stripped_artifacts: list[str] = []
            warnings: list[str] = []
            pending_edges: list[KnowledgeEdge] = []

            normalized_claims: list[dict[str, Any]] = []
            for idx, item in enumerate(claims):
                if isinstance(item, BaseModel):
                    raw_item = item.model_dump(mode="python", exclude_unset=True)
                elif isinstance(item, Mapping):
                    raw_item = dict(item)
                else:
                    raise ValueError(
                        f"claims[{idx}] must be a dict with 'title' and 'statement', got {type(item).__name__}."
                    )
                raw_title = raw_item.get("title")
                if not isinstance(raw_title, str) or not raw_title.strip():
                    raise ValueError(f"claims[{idx}] requires a non-empty string 'title'.")
                normalized_claims.append(raw_item)

            normalized_top_edges: list[dict[str, Any]] = []
            for raw_e in edges or []:
                if isinstance(raw_e, BaseModel):
                    normalized_top_edges.append(raw_e.model_dump(mode="python", exclude_none=True))
                elif isinstance(raw_e, Mapping):
                    normalized_top_edges.append(dict(raw_e))
                else:
                    warnings.append(f"Skipped invalid edge entry {raw_e!r}: expected dict.")

            # Attach top-level edges whose source is an existing protected claim inside this batch
            # so each protected claim emits a single consolidated Knowledge PR.
            batch_claim_ids: set[str] = set()
            for raw in normalized_claims:
                raw_cid = str(raw.get("claim_id") or raw.get("id") or "").strip()
                if raw_cid:
                    batch_claim_ids.add(raw_cid)

            top_edges_by_protected_source: dict[str, list[dict[str, Any]]] = {}
            remaining_top_edges: list[dict[str, Any]] = []
            for edge_dict in normalized_top_edges:
                src = str(edge_dict.get("source") or edge_dict.get("from") or "").strip()
                if src and src in batch_claim_ids:
                    existing_src = eng.store.read_claim(src)
                    if existing_src is not None and _is_claim_protected(existing_src[0], curator_state)[0]:
                        top_edges_by_protected_source.setdefault(src, []).append(edge_dict)
                        continue
                remaining_top_edges.append(edge_dict)

            for raw_claim in normalized_claims:
                claim_id_val = raw_claim.get("claim_id") or raw_claim.get("id")
                cid_str = str(claim_id_val).strip() if claim_id_val is not None else None
                inline_raw_edges = list(raw_claim.get("edges") or [])
                if cid_str and cid_str in top_edges_by_protected_source:
                    inline_raw_edges.extend(top_edges_by_protected_source[cid_str])

                res = _record_or_propose_claim(
                    root=root,
                    eng=eng,
                    curator_state=curator_state,
                    title=str(raw_claim.get("title") or ""),
                    statement=str(raw_claim.get("statement") or ""),
                    kind=str(raw_claim.get("kind") or "claim"),
                    status=str(raw_claim.get("status") or "proposed"),
                    priority=str(raw_claim.get("priority") or "supporting"),
                    priority_rationale=str(raw_claim.get("priority_rationale") or ""),
                    spine_order=(
                        int(raw_claim["spine_order"])
                        if raw_claim.get("spine_order") is not None
                        else None
                    ),
                    explicit_priority="priority" in raw_claim,
                    explicit_spine_order="spine_order" in raw_claim,
                    regime=raw_claim.get("regime"),
                    artifacts=raw_claim.get("artifacts"),
                    edges=inline_raw_edges,
                    tags=raw_claim.get("tags"),
                    cluster=raw_claim.get("cluster"),
                    claim_id=cid_str,
                    receipt_id=raw_claim.get("receipt_id"),
                    run_id=raw_claim.get("run_id"),
                    write_inline_edges=False,
                )

                eff_id = str(res.get("id") or res.get("claim_id") or "")
                for stripped_path in res.get("stripped_artifacts", []):
                    if stripped_path not in stripped_artifacts:
                        stripped_artifacts.append(stripped_path)
                    warnings.append(
                        f"Claim '{eff_id}': stripped ungrounded artifact '{stripped_path}'."
                    )
                if res.get("status_downgraded"):
                    warnings.append(
                        f"Claim '{eff_id}': downgraded verified -> proposed ({res.get('downgrade_reason', '')})."
                    )

                action = res.get("action")
                if action == "created":
                    created.append(eff_id)
                    pending_edges.extend(_parse_edge_specs(eff_id, inline_raw_edges))
                elif action == "updated":
                    updated.append(eff_id)
                    pending_edges.extend(_parse_edge_specs(eff_id, inline_raw_edges))
                elif action == "routed_to_proposal":
                    prop = res.get("proposal")
                    routed_to_proposals.append(
                        {
                            "claim_id": eff_id,
                            "proposal_id": prop["proposal_id"] if isinstance(prop, dict) else None,
                            "reason": res.get("reason", ""),
                        }
                    )

            for edge_dict in remaining_top_edges:
                src = str(edge_dict.get("source") or edge_dict.get("from") or "").strip()
                tgt = str(edge_dict.get("target") or edge_dict.get("to") or "").strip()
                if not src or not tgt:
                    warnings.append(f"Skipped edge missing source/target: {edge_dict!r}")
                    continue
                pending_edges.extend(_parse_edge_specs(src, [edge_dict]))

            # Pass 2: Validate and apply edges after all batch claims exist
            nodes_by_id = {n.id: n for n in eng.list_nodes()}
            existing_edge_keys = {(e.source, e.target, e.kind.value) for e in eng.list_edges()}
            created_set = set(created)
            updated_set = set(updated)
            edges_added = 0
            added_edges: list[KnowledgeEdge] = []
            protected_edge_ops: dict[str, list[dict[str, Any]]] = {}

            for edge in pending_edges:
                if edge.source == edge.target:
                    warnings.append(f"Skipped self-loop edge on claim '{edge.source}'.")
                    continue
                if edge.source not in nodes_by_id or edge.target not in nodes_by_id:
                    warnings.append(
                        f"Skipped edge {edge.source} -[{edge.kind.value}]-> {edge.target}: missing endpoint."
                    )
                    continue
                ekey = (edge.source, edge.target, edge.kind.value)
                if ekey in existing_edge_keys:
                    continue

                if edge.source not in created_set and edge.source not in updated_set:
                    src_node = nodes_by_id[edge.source]
                    is_prot, _ = _is_claim_protected(src_node, curator_state)
                    if is_prot:
                        protected_edge_ops.setdefault(edge.source, []).append(
                            {
                                "op": "add_edge",
                                "source": edge.source,
                                "target": edge.target,
                                "kind": edge.kind.value,
                                "valence": edge.valence,
                                "note": edge.note,
                            }
                        )
                        existing_edge_keys.add(ekey)
                        continue

                eng.add_edge(edge, actor="lemmata")
                existing_edge_keys.add(ekey)
                added_edges.append(edge)
                edges_added += 1

            if added_edges:
                all_edges_now = eng.list_edges()
                rev_sup, q_prereq, cav_supp = check_edge_semantics(
                    added_edges,
                    nodes_by_id,
                    all_edges=all_edges_now,
                )
                antiparallel_pairs = find_antiparallel_edge_pairs(
                    added_edges,
                    nodes_by_id,
                    all_edges=all_edges_now,
                )
                for diag in rev_sup:
                    warnings.append(
                        f"reversed_supersedes ({diag}): supersedes must point new_claim -> old_claim "
                        "(never archived -> active or paired with reverse cites/depends_on)."
                    )
                for diag in q_prereq:
                    warnings.append(
                        f"question_as_prerequisite ({diag}): depends_on/derived_from/assumes targets "
                        "must not be question nodes."
                    )
                for diag in cav_supp:
                    warnings.append(
                        f"caveat_as_supports ({diag}): negative_result and question nodes should use "
                        "refutes, assumes, or cites instead of supports."
                    )
                for diag in antiparallel_pairs:
                    warnings.append(
                        f"antiparallel_edge_pair ({diag}): keep one direction "
                        "(depends_on/derived_from/assumes or supports) instead of a redundant bidirectional loop."
                    )

            for prot_src, ops in protected_edge_ops.items():
                pr = eng.propose_refactor(
                    title=f"Proposed edges from protected claim {prot_src}",
                    rationale=(
                        f"Existing claim '{prot_src}' is protected; routed new edges to a reviewable Knowledge PR."
                    ),
                    operations=ops,
                )
                routed_to_proposals.append(
                    {
                        "claim_id": prot_src,
                        "proposal_id": pr.proposal_id,
                        "reason": "edge source claim is protected",
                    }
                )

            return {
                "created": created,
                "updated": updated,
                "routed_to_proposals": routed_to_proposals,
                "edges_added": edges_added,
                "stripped_artifacts": stripped_artifacts,
                "warnings": warnings,
            }
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="record_claims_batch",
                hint=(
                    "Pass claims (list of dicts with title, statement, optional id/claim_id, kind, "
                    "status, priority, priority_rationale, spine_order, artifacts, tags, cluster, edges) "
                    "and optional top-level edges ([{'source': 'C1', 'target': 'C2', 'kind': 'depends_on'}])."
                ),
            )

    @mcp.tool()
    def survey_research_corpus(
        workspace: str | None = None,
        max_families: int = 40,
    ) -> dict[str, Any]:
        """Survey a multi-file physics research repo into compact token-equalized workstream families with structural centrality."""
        try:
            root = _resolve_workspace(workspace, default_root)
            inventory = scan_research_corpus(root, max_families=max_families)
            raw = dict(inventory.model_dump(mode="json"))
            compact_families: list[dict[str, Any]] = []
            for fam in raw.get("families") or []:
                if not isinstance(fam, dict):
                    continue
                supp = list(fam.get("supporting_files") or [])
                sup_old = list(fam.get("superseded_files") or [])
                supp_sorted = sorted(
                    supp,
                    key=lambda p: (
                        0
                        if any(
                            tok in p.lower()
                            for tok in ("audit", "valid", "readme", "summary", "overall", "check")
                        )
                        else 1,
                        p.count("/"),
                        p,
                    ),
                )
                entry = dict(fam)
                entry["supporting_file_count"] = len(supp)
                entry["supporting_files"] = supp_sorted[:8]
                entry["superseded_file_count"] = len(sup_old)
                entry["superseded_files"] = sup_old[:4]
                compact_families.append(entry)
            raw["families"] = compact_families
            return raw
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="survey_research_corpus",
                hint="Pass optional workspace (path) and max_families (positive int, default 40).",
            )

    @mcp.tool()
    def audit_knowledge_structure(
        workspace: str | None = None,
        include_corpus_coverage: bool = True,
    ) -> dict[str, Any]:
        """Audit Knowledge Graph big-picture priority balance, core spine connectivity, epistemic tension, grounding, and coverage."""
        try:
            root = _resolve_workspace(workspace, default_root)
            audit = analyze_knowledge_graph(
                root, include_corpus_coverage=include_corpus_coverage
            )
            return dict(audit.model_dump(mode="json"))
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="audit_knowledge_structure",
                hint="Pass optional workspace (path) and include_corpus_coverage (bool, default True).",
            )

    @mcp.tool()
    def query_knowledge(
        workspace: str | None = None,
        query: str | None = None,
        focus_claim_id: str | None = None,
        depth: int = 2,
        refute_claim_id: str | None = None,
        refute_reason: str = "",
    ) -> dict[str, Any]:
        """Search knowledge claims, inspect a dependency focus-cone, or trace refutation blast radius."""
        try:
            root = _resolve_workspace(workspace, default_root)
            if refute_claim_id:
                eng = KnowledgeGraphEngine(root)
                eng.rebuild_index()
                rep = eng.refute_claim(
                    refute_claim_id,
                    refute_reason or "Refuted by new verification evidence",
                    actor="agent",
                )
                return dict(rep.model_dump(mode="json"))
            svc = WorkbenchService(root)
            if focus_claim_id:
                graph = svc.get_knowledge_graph(focus_id=focus_claim_id, depth=depth)
                for n in graph["nodes"]:
                    n.pop("plot_thumbnail", None)
                    for fp in n.get("figure_previews", []):
                        fp.pop("data_uri", None)
                    for a in n.get("artifacts", []):
                        a.pop("thumbnail_data_uri", None)
                return graph
            feed = svc.get_knowledge_feed(query=query)
            for item in feed["items"]:
                item.pop("plot_thumbnail", None)
                for fp in item.get("figure_previews", []):
                    fp.pop("data_uri", None)
                for a in item.get("artifacts", []):
                    a.pop("thumbnail_data_uri", None)
            return {"counts": feed["counts"], "items": feed["items"]}
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="query_knowledge",
                hint=(
                    "Pass query (str) to search, focus_claim_id (str) + depth (int) for dependency "
                    "cone, or refute_claim_id (existing claim ID) + refute_reason."
                ),
            )

    @mcp.tool()
    def propose_knowledge_refactor(
        title: Annotated[str, Field(min_length=1, description="Short non-empty PR title summarizing the graph refactor.")],
        rationale: Annotated[str, Field(description="Physics rationale explaining the refactor.")],
        operations: Annotated[
            list[RefactorOperationInput],
            Field(
                description=(
                    "List of graph refactor operations (each requires `op`). "
                    "`update_node`: {'op': 'update_node', 'node_id': 'C-01', 'fields': {...}} with allowed fields "
                    "[title, statement, append_statement, status (proposed|verified|stale|refuted|superseded|quarantined), "
                    "priority (core|supporting|exploratory|archived), priority_rationale, spine_order, "
                    "kind (question|claim|lemma|derivation|evidence|assumption|regime|negative_result|source|figure), "
                    "regime, add_regime, merge_regime, artifacts, add_artifacts, tags, add_tags, cluster, color, "
                    "user_locked, conventions_sha256]; "
                    "`add_edge`/`remove_edge`: {'op': 'add_edge', 'source': 'C-01', 'target': 'A-01', 'kind': "
                    "supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites, "
                    "'valence': 1.0, 'note': '...'} (staleness flows target->source for depends_on/assumes/"
                    "derived_from/valid_in, source->target for supports; new_claim --supersedes--> old_claim); "
                    "`merge`: {'op': 'merge', 'source_ids': [...], 'target_id': '...'}; "
                    "`split`: {'op': 'split', 'source_id': '...', 'new_nodes': [{'id': '...', 'title': '...'}]}; "
                    "`supersede`: {'op': 'supersede', 'old_id': '...', 'new_id': '...', 'new_node': {...}}; "
                    "`recluster`: {'op': 'recluster', 'node_ids': [...], 'cluster': '...'}."
                )
            ),
        ],
        workspace: Annotated[str | None, Field(description="Optional workspace root path.")] = None,
    ) -> dict[str, Any]:
        """Generate a reviewable Knowledge PR unified diff without mutating canonical claim files.

        Supported `operations` entries (each requires `"op"`):
        - `update_node`: `node_id` + `fields` from `{title, statement, append_statement, status, priority, priority_rationale, spine_order, kind, regime, add_regime, merge_regime, artifacts, add_artifacts, tags, add_tags, cluster, color, user_locked, conventions_sha256}`. Prefer `append_statement`, `add_artifacts`, `add_tags`, and `add_regime` to preserve existing human notes.
          Valid statuses: `proposed`, `verified`, `stale`, `refuted`, `superseded`, `quarantined`.
          Valid priorities: `core`, `supporting`, `exploratory`, `archived`.
        - `add_edge` / `remove_edge`: `source`, `target`, `kind` (`supports|refutes|depends_on|assumes|derived_from|supersedes|valid_in|visualizes|cites`), optional `valence`, `note`.
          Edge staleness directionality: `source --depends_on/assumes/derived_from/valid_in--> target` propagates staleness `target -> source`; `source --supports--> target` propagates `source -> target`; `figure --visualizes--> claim` propagates `claim -> figure`; `new_claim --supersedes--> old_claim`.
        - `merge`: `source_ids`, `target_id`, optional `title`, `statement`, `kind`, `priority`, `cluster`.
        - `split`: `source_id`, `new_nodes` (`[{"id": "...", "title": "...", "statement": "..."}]`).
        - `supersede`: `old_id`, `new_id`, optional `new_node`, `note`.
        - `recluster`: `node_ids`, `cluster`, optional `color`.
        """
        try:
            root = _resolve_workspace(workspace, default_root)
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Proposal title must be a non-empty string.")
            if not operations:
                raise ValueError("operations must be a non-empty list of operation dicts.")
            normalized_ops: list[dict[str, Any]] = []
            for idx, item in enumerate(operations):
                if isinstance(item, BaseModel):
                    op_dict = item.model_dump(mode="python", exclude_unset=True)
                elif isinstance(item, Mapping):
                    op_dict = dict(item)
                else:
                    raise ValueError(
                        f"Each Knowledge PR operation must be a dict with an 'op' key, got {type(item).__name__}."
                    )
                if op_dict.get("op") == "update_node" and isinstance(op_dict.get("fields"), Mapping):
                    fields_map = op_dict["fields"]
                    if (
                        "title" in fields_map
                        and fields_map["title"] is not None
                        and (not isinstance(fields_map["title"], str) or not fields_map["title"].strip())
                    ):
                        raise ValueError(
                            f"operations[{idx}].fields.title must be a non-empty string."
                        )
                normalized_ops.append(op_dict)
            eng = KnowledgeGraphEngine(root)
            proposal = eng.propose_refactor(
                title=title.strip(), rationale=rationale, operations=normalized_ops
            )
            return dict(proposal.model_dump(mode="json"))
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="propose_knowledge_refactor",
                hint=_PROPOSE_REFACTOR_HINT,
            )

    @mcp.tool()
    def ground_citation(
        query: str = "",
        arxiv_id: str | None = None,
        doi: str | None = None,
        zotero_db_path: str | None = None,
    ) -> dict[str, Any]:
        """Verify literature references against local read-only Zotero SQLite, arXiv, or CrossRef."""
        try:
            adapter = ZoteroArxivAdapter(
                zotero_db_path=Path(zotero_db_path).expanduser() if zotero_db_path else None
            )
            results: list[dict[str, Any]] = []
            if arxiv_id:
                rec = adapter.lookup_arxiv(arxiv_id)
                if rec:
                    results.append(rec.model_dump(mode="json"))
            if doi:
                rec = adapter.lookup_doi(doi)
                if rec:
                    results.append(rec.model_dump(mode="json"))
            if query.strip():
                for rec in adapter.search_zotero(query, limit=8):
                    results.append(rec.model_dump(mode="json"))
            return {"count": len(results), "citations": results}
        except _BOUNDARY_ERRORS as exc:
            return _boundary_error(
                exc,
                tool="ground_citation",
                hint="Pass query (str), arxiv_id (e.g. '2401.12345'), or doi (e.g. '10.1103/...').",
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

    # Auto-gate HPC / Slurm tool: only register when a cluster is actually configured
    has_cluster = (
        include_cluster_tool
        if include_cluster_tool is not None
        else bool(detect_configured_clusters(default_root))
    )
    if has_cluster:

        @mcp.tool()
        def cluster_jobs(
            action: Literal["status", "lint_sbatch", "submit", "plan_pull", "pull"],
            cluster: str = "",
            script_path: str | None = None,
            job_name: str = "lemmata-job",
            remote_dir: str = "",
            remote_work_dir: str | None = None,
            local_target_dir: str = "runs/cluster_outputs",
            stage_files: list[str] | None = None,
            account: str | None = None,
            partition: str | None = None,
            nodes: int | None = None,
            cpus_per_task: int | None = None,
            mem: str | None = None,
            time_limit: str | None = None,
            gpus: str | None = None,
            workspace: str | None = None,
        ) -> dict[str, Any]:
            """Inspect Slurm queue, lint sbatch scripts, fast-submit via SSH stdin, or selectively pull plots & summaries."""
            try:
                root = _resolve_workspace(workspace, default_root)
                svc = WorkbenchService(root)
                if action == "status":
                    return svc.get_cluster_status()
                if action == "lint_sbatch" and script_path:
                    fp = Path(script_path)
                    abs_fp = fp if fp.is_absolute() else root / fp
                    if not abs_fp.is_file():
                        return {
                            "error": f"Script file not found: {abs_fp}",
                            "hint": "Pass a valid workspace-relative path to an existing .sbatch script.",
                        }
                    text = abs_fp.read_text(encoding="utf-8")
                    return dict(validate_sbatch_script(text).model_dump(mode="json"))

                adapter = SrunxHpcAdapter(root)
                resolved_cluster = cluster.strip()
                if not resolved_cluster:
                    detected = detect_configured_clusters(root)
                    resolved_cluster = str(detected[0]["name"]) if detected else "slurm"
                profile = adapter.get_profile(resolved_cluster)

                if action == "submit" and script_path:
                    fp = Path(script_path)
                    abs_fp = fp if fp.is_absolute() else root / fp
                    if not abs_fp.is_file():
                        return {
                            "error": f"Script file not found: {abs_fp}",
                            "hint": "Pass a valid workspace-relative path to an existing .sbatch script.",
                        }
                    work_dir = remote_work_dir or profile.work_root or "$HOME/projects"
                    spec_kwargs: dict[str, Any] = {
                        "cluster": resolved_cluster,
                        "name": job_name,
                        "script_path": str(abs_fp),
                        "work_dir": work_dir,
                    }
                    if stage_files:
                        spec_kwargs["stage_files"] = list(stage_files)
                    if account is not None:
                        spec_kwargs["account"] = account
                    if partition is not None:
                        spec_kwargs["partition"] = partition
                    if nodes is not None:
                        spec_kwargs["nodes"] = nodes
                    if cpus_per_task is not None:
                        spec_kwargs["cpus_per_task"] = cpus_per_task
                    if mem is not None:
                        spec_kwargs["mem"] = mem
                    if time_limit is not None:
                        spec_kwargs["time_limit"] = time_limit
                    if gpus is not None:
                        spec_kwargs["gpus"] = gpus
                    spec = ClusterJobSpec(**spec_kwargs)
                    try:
                        return dict(adapter.submit(spec).model_dump(mode="json"))
                    except (
                        SbatchRejectedError,
                        SbatchIndeterminateError,
                        ClusterAuthError,
                        ValueError,
                    ) as exc:
                        return {
                            "error": str(exc),
                            "error_type": type(exc).__name__,
                            "hint": "Check #SBATCH directives, remote_work_dir allowlisted variables ($HOME/$USER/$SCRATCH), and SSH auth status.",
                        }

                if action in ("plan_pull", "pull"):
                    default_remote = (
                        f"{profile.scratch_root.rstrip('/')}/outputs"
                        if profile.scratch_root
                        else "$SCRATCH/outputs"
                    )
                    manifest_path = root / "artifact_manifest.yaml"
                    if manifest_path.is_file():
                        raw_m = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
                        if isinstance(raw_m, dict):
                            if remote_dir:
                                raw_m["remote_dir"] = remote_dir
                            manifest = ArtifactManifest.model_validate(raw_m)
                        else:
                            manifest = ArtifactManifest(
                                remote_dir=remote_dir or default_remote,
                                local_target_dir=local_target_dir,
                            )
                    else:
                        manifest = ArtifactManifest(
                            remote_dir=remote_dir or default_remote,
                            local_target_dir=local_target_dir,
                        )
                    if action == "pull":
                        try:
                            return dict(adapter.execute_selective_pull(manifest, cluster=cluster))
                        except Exception as exc:
                            return {
                                "ok": False,
                                "error": str(exc),
                                "error_type": type(exc).__name__,
                                "hint": "Ensure local_target_dir is outside synced mounts and SSH auth circuit breaker is not tripped.",
                            }
                    return dict(adapter.plan_selective_pull(manifest, cluster=cluster, dry_run=True))

                return {
                    "error": f"Missing required arguments for cluster_jobs action={action}",
                    "hint": "Pass script_path when action is 'lint_sbatch' or 'submit'.",
                }
            except _BOUNDARY_ERRORS as exc:
                return _boundary_error(
                    exc,
                    tool="cluster_jobs",
                    hint=(
                        "Pass action in {'status', 'lint_sbatch', 'submit', 'plan_pull', 'pull'}; "
                        "'lint_sbatch' and 'submit' require script_path pointing to an existing .sbatch file."
                    ),
                )

    return mcp


def main() -> None:
    """Entry point for `lemmata-mcp` stdio MCP server."""
    server = build_workbench_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
