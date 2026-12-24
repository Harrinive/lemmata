"""Typed Pydantic MCP tool input schemas and shared boundary helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from lemmata_core import ANALYTICAL_GROUNDED_VERIFIED_KINDS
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
_CARD_TEMPLATE_DESCRIPTION = "Semantic card layout by backing evidence."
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
    """Grounded file, run, HDF5, or citation pointer."""

    model_config = ConfigDict(extra="allow")

    file: str | None = Field(default=None, description="Workspace-relative existing file.")
    line_start: int | None = None
    line_end: int | None = None
    hdf5_path: str | None = None
    run_id: str | None = None
    logic_hash: str | None = None
    zotero_key: str | None = None
    arxiv_id: str | None = None
    sha256: str | None = None
    role: ArtifactRoleLiteral | str | None = None
    label: str | None = None
    anchor: str | None = Field(default=None, description="Symbol or heading anchor.")


class InlineEdgeInput(BaseModel):
    """Outgoing typed edge."""

    target: str
    kind: EdgeKindLiteral = Field(default="depends_on", description="new --supersedes--> old")
    valence: float = 1.0
    note: str = ""


class BatchEdgeInput(BaseModel):
    """Directed edge between two claim IDs."""

    source: str
    target: str
    kind: EdgeKindLiteral = Field(default="depends_on", description="new --supersedes--> old")
    valence: float = 1.0
    note: str = ""


class BatchClaimInput(BaseModel):
    """Claim entry for `record_claims_batch`."""

    model_config = ConfigDict(extra="allow")

    expected_event_seq: int | None = None
    expected_semantic_sha256: str | None = None

    id: str | None = None
    title: str = Field(min_length=1)
    summary: str = Field(default="", description="1-2 sentence result summary (<=180 chars).")
    statement: str

    @field_validator("title")
    @classmethod
    def _validate_non_empty_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Claim title must be a non-empty string.")
        return cleaned

    kind: ClaimKindLiteral = "numeric"
    status: EpistemicStatusLiteral = "proposed"
    priority: ClaimPriorityLiteral = "supporting"
    priority_rationale: str = ""
    spine_order: int | None = None
    regime: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ArtifactInput] = Field(default_factory=list)
    edges: list[InlineEdgeInput] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    cluster: str | None = None
    card_template: CardTemplateLiteral | None = Field(
        default=None,
        description=_CARD_TEMPLATE_DESCRIPTION,
    )
    receipt_id: str | None = None
    run_id: str | None = None


class UpdateNodeFieldsInput(BaseModel):
    """Allowed `fields` for `update_node`."""

    title: str | None = None
    summary: str | None = None
    statement: str | None = None

    @field_validator("title")
    @classmethod
    def _validate_optional_title(cls, value: str | None) -> str | None:
        if value is not None:
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Replacement claim title must be a non-empty string.")
            return cleaned
        return None

    append_statement: str | None = Field(default=None, description="Non-destructive append.")
    status: EpistemicStatusLiteral | None = None
    priority: ClaimPriorityLiteral | None = None
    priority_rationale: str | None = None
    spine_order: int | None = None
    kind: ClaimKindLiteral | None = None
    regime: dict[str, Any] | None = None
    add_regime: dict[str, Any] | None = None
    merge_regime: dict[str, Any] | None = None
    artifacts: list[ArtifactInput] | None = None
    add_artifacts: list[ArtifactInput] | None = None
    tags: list[str] | None = None
    add_tags: list[str] | None = None
    cluster: str | None = None
    color: str | None = None
    card_template: CardTemplateLiteral | None = Field(
        default=None,
        description=_CARD_TEMPLATE_DESCRIPTION,
    )
    user_locked: bool | None = None
    conventions_sha256: str | None = None


class RefactorOperationInput(BaseModel):
    """One Knowledge PR refactor operation."""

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
    ]
    node_id: str | None = None
    fields: UpdateNodeFieldsInput | None = None
    source: str | None = None
    target: str | None = None
    kind: EdgeKindLiteral | ClaimKindLiteral | None = None
    valence: float | None = None
    note: str | None = None
    source_ids: list[str] | None = None
    target_id: str | None = None
    source_id: str | None = None
    new_nodes: list[dict[str, Any]] | None = None
    old_id: str | None = None
    new_id: str | None = None
    new_node: dict[str, Any] | None = None
    node_ids: list[str] | None = None
    cluster: str | None = None
    color: str | None = None


_PROPOSE_REFACTOR_HINT = (
    "Pass title, rationale, and operations (each with 'op'): "
    "update_node(node_id, fields={title|summary|statement|append_statement|status|priority|"
    "priority_rationale|spine_order|kind|regime|add_regime|merge_regime|artifacts|add_artifacts|"
    "tags|add_tags|cluster|color|card_template|user_locked|conventions_sha256}), "
    "delete_node(node_id), add_edge/remove_edge(source, target, kind), "
    "merge(source_ids, target_id), split(source_id, new_nodes), "
    "supersede(old_id, new_id, new_node?), recluster(node_ids, cluster). "
    "Staleness: depends_on/assumes/derived_from/valid_in target->source; supports source->target; "
    "new_claim --supersedes--> old_claim."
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
