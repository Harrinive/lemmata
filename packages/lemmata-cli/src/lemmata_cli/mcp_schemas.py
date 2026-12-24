"""Typed Pydantic MCP tool input schemas and shared boundary helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from lemmata_core import ANALYTICAL_GROUNDED_VERIFIED_KINDS, format_card_template_guidance
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
_SAVEFIG_RE = re.compile(r"""savefig\s*\(\s*["']([^"']+\.(?:png|svg|pdf))["']""", re.IGNORECASE)
_EXCLUDED_CLEANUP_DIRS = frozenset({".git", ".research", ".venv"})
_BOUNDARY_ERRORS = (ValueError, KeyError, TypeError, ValidationError, FileNotFoundError)
_ANALYTICAL_GROUNDED_VERIFIED_KINDS = ANALYTICAL_GROUNDED_VERIFIED_KINDS

ClaimKindLiteral = Literal[
    "assumption",
    "analytic",
    "numeric",
    "question",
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
CardTemplateLiteral = Literal[
    "statement_only",
    "regime_summary",
    "figure_split",
    "figure_wide",
    "figure_focus",
]
_CARD_TEMPLATE_DESCRIPTION = format_card_template_guidance()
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
    label: str | None = Field(
        default=None,
        description="Concise human description of this pointer (e.g. 'Proof of Proposition 2', 'Soft-mode curvature script').",
    )
    anchor: str | None = Field(
        default=None,
        description="Optional drift-resistant anchor in the file (e.g. '\\\\label{prop:gap}', section heading, or 'def compute_gap').",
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

    expected_event_seq: int | None = Field(default=None, description="Expected context-packet event sequence.")
    expected_semantic_sha256: str | None = Field(default=None, description="Expected context-packet semantic revision.")

    id: str | None = Field(
        default=None,
        description="Optional filename-safe claim ID ([A-Za-z0-9][A-Za-z0-9._-]*). Auto-generated if omitted.",
    )
    title: str = Field(min_length=1, description="Concise non-empty physics title.")
    summary: str = Field(
        default="",
        description="1-2 short complete sentences stating the actual claim/result (target <= 180 chars), rendered verbatim in Micro view.",
    )
    statement: str = Field(description="Atomic physical statement with clean LaTeX ($...$).")

    @field_validator("title")
    @classmethod
    def _validate_non_empty_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim title must be a non-empty string.")
        return cleaned
    kind: ClaimKindLiteral = Field(
        default="numeric",
        description="Node kind: assumption|analytic|numeric|question.",
    )
    status: EpistemicStatusLiteral = Field(
        default="proposed",
        description=(
            "Epistemic status: proposed|verified|stale|refuted|superseded|quarantined "
            "(numeric checks retain proposed status and selected evidence until independent review "
            "of the exact statement, observable, regime, and current evidence; "
            "verified requires a grounded workspace artifact for assumption/analytic; question can never be verified)."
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
    card_template: CardTemplateLiteral | None = Field(
        default=None,
        description=_CARD_TEMPLATE_DESCRIPTION,
    )
    receipt_id: str | None = Field(
        default=None, description="Passing VerificationReceipt ID unlocking status='verified'."
    )
    run_id: str | None = Field(
        default=None, description="Associated RunCard ID (attached as artifact and checked for receipt)."
    )


class UpdateNodeFieldsInput(BaseModel):
    """Complete set of allowed `fields` for `propose_knowledge_refactor` `update_node` operations."""

    title: str | None = Field(default=None, description="Replacement claim title.")
    summary: str | None = Field(
        default=None,
        description="Replacement 1-2 sentence summary (target <= 180 chars) rendered verbatim in Micro view.",
    )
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
        description="Node kind: assumption|analytic|numeric|question.",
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
    card_template: CardTemplateLiteral | None = Field(
        default=None,
        description=f"{_CARD_TEMPLATE_DESCRIPTION} Pass null to clear.",
    )
    user_locked: bool | None = Field(default=None, description="Explicit human-lock flag.")
    conventions_sha256: str | None = Field(
        default=None, description="Pinned conventions.yaml SHA-256 hash."
    )


class RefactorOperationInput(BaseModel):
    """One Knowledge PR refactor operation passed to `propose_knowledge_refactor`."""

    model_config = ConfigDict(extra="allow")

    op: Literal[
        "update_node",
        "delete_node",
        "add_edge",
        "remove_edge",
        "merge",
        "split",
        "supersede",
        "recluster",
    ] = Field(description="Operation type.")
    node_id: str | None = Field(
        default=None, description="Target claim ID for update_node or delete_node."
    )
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
    "{'op': 'update_node', 'node_id': 'C-01', 'fields': {'title'|'summary'|'statement'|'append_statement'|"
    "'status'|'priority'|'priority_rationale'|'spine_order'|'kind'|'regime'|'add_regime'|'merge_regime'|"
    "'artifacts'|'add_artifacts'|'tags'|'add_tags'|'cluster'|'color'|'card_template'|'user_locked'|'conventions_sha256'}}, "
    "{'op': 'delete_node', 'node_id': 'C-01'}, "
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
    from lemmata_core.config import load_lemmata_config

    root = Path(workspace).expanduser().resolve() if workspace and workspace.strip() else default_root
    load_lemmata_config(root / "lemmata.yaml")
    return root


def _rel_workspace_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


