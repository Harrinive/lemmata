"""Typed Pydantic MCP tool input schemas and shared boundary helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal

from lemmata_core import (
    ANALYTICAL_GROUNDED_VERIFIED_KINDS,
    CrosscheckOutcome,
    parse_claim_status,
)
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
_SAVEFIG_RE = re.compile(r"""savefig\s*\(\s*["']([^"']+\.(?:png|svg|pdf))["']""", re.IGNORECASE)
_EXCLUDED_CLEANUP_DIRS = frozenset({".git", ".lemmata", ".venv"})
_BOUNDARY_ERRORS = (ValueError, KeyError, TypeError, ValidationError, FileNotFoundError)
_ANALYTICAL_GROUNDED_VERIFIED_KINDS = ANALYTICAL_GROUNDED_VERIFIED_KINDS

_ARXIV_DATACITE_DOI_RE = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?10\.48550/arxiv\.(.+)$",
    re.IGNORECASE,
)
_ARXIV_VERSION_SUFFIX_RE = re.compile(r"v\d+$", re.IGNORECASE)
_ARXIV_PREFIX_RE = re.compile(r"^(?:arxiv:\s*)", re.IGNORECASE)
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)

_CITATION_CACHE: dict[tuple[str, str], dict[str, str]] = {}

ClaimKindLiteral = Literal[
    "assumption",
    "analytic",
    "numeric",
    "question",
]
EpistemicStatusLiteral = Literal[
    "draft",
    "accepted",
    "stale",
    "refuted",
    "superseded",
    "quarantined",
]


def _normalize_status_literal(value: Any, *, allow_none: bool = False) -> Any:
    if value is None and allow_none:
        return None
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in {
            "draft",
            "working",
            "proposed",
            "verified",
            "accepted",
            "stale",
            "refuted",
            "superseded",
            "quarantined",
        }:
            return parse_claim_status(cleaned).value
    return value
ClaimPriorityLiteral = Literal["core", "supporting", "archived"]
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


def _normalize_arxiv_id(raw: str) -> str:
    cleaned = _ARXIV_PREFIX_RE.sub("", raw.strip())
    return _ARXIV_VERSION_SUFFIX_RE.sub("", cleaned).lower()


def _normalize_doi(raw: str) -> str:
    return _DOI_PREFIX_RE.sub("", raw.strip()).lower()


def _author_surname(author: str) -> str:
    cleaned = author.strip()
    if not cleaned:
        return ""
    if "," in cleaned:
        return cleaned.split(",", 1)[0].strip()
    parts = cleaned.split()
    return parts[-1].strip() if parts else cleaned


def format_citation_label(
    authors: list[str] | None,
    year: int | None,
    title: str = "",
) -> str | None:
    """Build a concise academic citation label such as 'Dumas et al. (2024)'."""
    surnames = [_author_surname(a) for a in (authors or []) if _author_surname(a)]
    year_suffix = f" ({year})" if year else ""
    if len(surnames) == 1:
        return f"{surnames[0]}{year_suffix}"
    if len(surnames) == 2:
        return f"{surnames[0]} & {surnames[1]}{year_suffix}"
    if len(surnames) >= 3:
        return f"{surnames[0]} et al.{year_suffix}"
    clean_title = re.sub(r"\s+", " ", (title or "").strip())
    if clean_title:
        short = clean_title[:57].rstrip() + "..." if len(clean_title) > 60 else clean_title
        return f"{short}{year_suffix}"
    return None


def cache_citation_record(rec: Any) -> None:
    """Cache grounded citation metadata in-process so `record_claims` can auto-fill labels."""
    label = format_citation_label(
        getattr(rec, "authors", None),
        getattr(rec, "year", None),
        getattr(rec, "title", "") or "",
    )
    entry: dict[str, str] = {}
    if label:
        entry["label"] = label
    arxiv_id = getattr(rec, "arxiv_id", None)
    doi = getattr(rec, "doi", None)
    zotero_key = getattr(rec, "zotero_key", None)
    if isinstance(arxiv_id, str) and arxiv_id.strip():
        entry["arxiv_id"] = arxiv_id.strip()
    if isinstance(doi, str) and doi.strip():
        entry["doi"] = doi.strip()
    if isinstance(zotero_key, str) and zotero_key.strip():
        entry["zotero_key"] = zotero_key.strip()
    if not entry:
        return
    if "arxiv_id" in entry:
        _CITATION_CACHE[("arxiv", _normalize_arxiv_id(entry["arxiv_id"]))] = entry
    if "doi" in entry:
        _CITATION_CACHE[("doi", _normalize_doi(entry["doi"]))] = entry
    if "zotero_key" in entry:
        _CITATION_CACHE[("zotero", entry["zotero_key"].lower())] = entry


def lookup_cached_citation(
    *,
    arxiv_id: str | None = None,
    doi: str | None = None,
    zotero_key: str | None = None,
) -> dict[str, str] | None:
    """Look up cached citation metadata by arXiv ID, DOI, or Zotero key."""
    if isinstance(arxiv_id, str) and arxiv_id.strip():
        hit = _CITATION_CACHE.get(("arxiv", _normalize_arxiv_id(arxiv_id)))
        if hit is not None:
            return dict(hit)
    if isinstance(doi, str) and doi.strip():
        hit = _CITATION_CACHE.get(("doi", _normalize_doi(doi)))
        if hit is not None:
            return dict(hit)
    if isinstance(zotero_key, str) and zotero_key.strip():
        hit = _CITATION_CACHE.get(("zotero", zotero_key.strip().lower()))
        if hit is not None:
            return dict(hit)
    return None


_LinkId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ArtifactInput(BaseModel):
    """Pointer (anchor over lines; .png/.svg/standalone .tex figs with caption label; role auto)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _ignore_legacy_hashes(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k not in {"sha256", "logic_hash"}}
        return value

    file: str | None = Field(None, validation_alias=AliasChoices("file", "path"))
    anchor: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    run_id: _LinkId | None = None
    hdf5_path: str | None = Field(None, validation_alias=AliasChoices("hdf5_path", "dataset"))
    arxiv_id: str | None = None
    doi: str | None = None
    zotero_key: str | None = None
    label: str | None = None
    role: str | None = None


class InlineEdgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: _LinkId = Field(validation_alias=AliasChoices("target", "to"))
    kind: EdgeKindLiteral = Field("depends_on", validation_alias=AliasChoices("kind", "edge_kind"))
    note: str = Field(
        "",
        description="<=10 words if needed.",
    )
    remove: bool = False


class EdgeInput(InlineEdgeInput):
    source: _LinkId = Field(validation_alias=AliasChoices("source", "from"))


class CrosscheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: CrosscheckOutcome
    note: str = ""


class ClaimInput(BaseModel):
    """Omit kind on updates unless promoting a question."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _check_link_fields(cls, value: Any) -> Any:
        if isinstance(value, dict):
            if "supersedes" in value:
                raise ValueError(
                    "Unsupported claim field 'supersedes'. Use "
                    "edges=[{'kind': 'supersedes', 'target': 'OLD'}] on the new claim."
                )
            if "receipt" in value:
                raise ValueError("Unsupported claim field 'receipt'. Use receipt_id.")
        return value

    id: _LinkId | None = Field(
        None,
        validation_alias=AliasChoices("id", "claim_id"),
        description="<=16 chars (MODEL-01, SPEC-02); omit: auto-gen.",
    )
    kind: ClaimKindLiteral = "numeric"
    title: str | None = Field(
        None,
        description="Sentence-case result/role (<=68 chars); omit if crosscheck-only.",
    )
    statement: str | None = None
    summary: str = ""

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_claim_status(cls, value: Any) -> Any:
        return _normalize_status_literal(value, allow_none=False)

    @model_validator(mode="after")
    def _validate_title_and_statement(self) -> ClaimInput:
        allow_omit = self.crosscheck is not None and bool(self.id)
        if self.title is not None:
            cleaned = self.title.strip()
            if not cleaned:
                raise ValueError("Claim title must be a non-empty string.")
            self.title = cleaned
        elif not allow_omit:
            raise ValueError("Claim title must be a non-empty string.")
        if self.statement is None and not allow_omit:
            raise ValueError(
                "Claim statement is required unless recording a crosscheck on an existing id."
            )
        return self

    status: EpistemicStatusLiteral = "draft"
    priority: ClaimPriorityLiteral = "supporting"
    archive_reason: str = Field(
        "", validation_alias=AliasChoices("archive_reason", "priority_rationale")
    )
    cluster: str | None = None
    regime: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ArtifactInput] = Field(default_factory=list)
    edges: list[InlineEdgeInput] = Field(default_factory=list)
    receipt_id: _LinkId | None = None
    run_id: _LinkId | None = None
    crosscheck: CrosscheckInput | None = Field(
        None,
        description="Independent check on existing claim.",
    )
    editorial: bool = Field(
        False,
        description="Wording edit; skips staleness.",
    )
    expected_event_seq: int | None = None
    expected_semantic_sha256: str | None = None


class UpdateNodeFieldsInput(BaseModel):
    title: str | None = None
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

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_update_status(cls, value: Any) -> Any:
        return _normalize_status_literal(value, allow_none=True)

    @field_validator("artifacts", "add_artifacts", mode="before")
    @classmethod
    def _coerce_artifact_models(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [
                item.model_dump(mode="python", exclude_none=True)
                if isinstance(item, BaseModel)
                else item
                for item in value
            ]
        return value

    append_statement: str | None = None
    status: EpistemicStatusLiteral | None = None
    priority: ClaimPriorityLiteral | None = None
    archive_reason: str | None = None
    cluster: str | None = None
    regime: dict[str, Any] | None = None
    artifacts: list[dict[str, Any]] | None = None
    add_artifacts: list[dict[str, Any]] | None = None
    receipt_id: str | None = None
    editorial: bool = False


class RefactorOperationInput(BaseModel):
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
    editorial: bool = False
    source: str | None = None
    target: str | None = None
    kind: EdgeKindLiteral | None = None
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


# Compatibility aliases for Python callers.
BatchClaimInput = ClaimInput
BatchEdgeInput = EdgeInput

_PROPOSE_REFACTOR_HINT = (
    "Pass title, rationale, and operations (each with 'op'): "
    "update_node(node_id, fields={title|statement|append_statement|status|priority|"
    "archive_reason|cluster|regime|artifacts|add_artifacts|receipt_id}), "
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
    from lemmata_core.config import load_lemmata_config, workspace_config_path

    root = Path(workspace).expanduser().resolve() if workspace and workspace.strip() else default_root
    load_lemmata_config(workspace_config_path(root))
    return root


def _rel_workspace_path(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)
