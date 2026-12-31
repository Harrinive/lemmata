"""Verification, knowledge graph, GC, HPC, and upstream radar contracts."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from lemmata_core.config import (
    CONTRACTS_REL,
    CONVENTIONS_REL,
    LOCAL_RECEIPTS_REL,
    RUNS_DB_REL,
    RUNS_JSONL_REL,
    TRACKED_RECEIPTS_REL,
)
from lemmata_core.runs import HealthStatus, RunCard, RunStatus
from lemmata_core.telemetry import _parse_iso_utc

# --- Verification contracts ---


class VerificationContract(BaseModel):
    """Caller-owned read-only physics verification contract (never edited by optimizer agent)."""

    contract_id: str
    title: str
    conventions_file: str = CONVENTIONS_REL
    required_invariants: list[str] = Field(
        default_factory=lambda: ["no_nan_inf", "conventions_match"]
    )
    tolerances: dict[str, float] = Field(default_factory=dict)
    convergence_axes: list[str] = Field(default_factory=list)
    reference_paths: list[str] = Field(default_factory=list)
    forbidden_proxies: list[str] = Field(default_factory=list)

    def contract_sha256(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class InvariantResult(BaseModel):
    name: str
    passed: bool
    status: HealthStatus
    measured: float | None = None
    tolerance: float | None = None
    message: str = ""
    observations: int = Field(default=0, ge=0)


class VerificationReceipt(BaseModel):
    """Tamper-evident verification receipt binding contract hash, code hash, and outcomes."""

    receipt_id: str
    contract_id: str
    contract_sha256: str
    conventions_sha256: str | None = None
    run_id: str | None = None
    passed: bool
    results: list[InvariantResult] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="microseconds")
    )
    receipt_sha256: str = ""
    source_sha256: dict[str, str] = Field(default_factory=dict)
    conventions_file: str = CONVENTIONS_REL
    metrics_sha256: str | None = None

    def compute_digest(self) -> str:
        data = self.model_dump(mode="json", exclude={"receipt_sha256"})
        payload = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def is_integrity_valid(self) -> bool:
        return bool(self.receipt_sha256) and hmac.compare_digest(
            self.receipt_sha256, self.compute_digest()
        )

    def has_non_vacuous_pass(self) -> bool:
        """Return True iff the receipt passed with valid integrity and at least one real check."""
        if not self.passed or not self.is_integrity_valid() or not self.results:
            return False
        if not all(r.passed for r in self.results):
            return False
        return any(r.observations > 0 for r in self.results)

    def conventions_are_current(self, workspace_root: Path) -> bool:
        """Compare the receipt against the effective workspace conventions."""
        from yaml import YAMLError

        from lemmata_core.conventions import load_conventions

        if not self.conventions_sha256:
            return True
        root = workspace_root.resolve()
        default_conv = (root / CONVENTIONS_REL).resolve()
        raw_conv = Path(self.conventions_file)
        if raw_conv.is_absolute():
            resolved = raw_conv.resolve()
            if resolved.is_relative_to(root) and resolved.is_file():
                path = resolved
            elif raw_conv.name == "conventions.yaml":
                path = default_conv
            else:
                return False
        else:
            path = (root / raw_conv).resolve()
            if not path.is_relative_to(root):
                return False
        try:
            if path != default_conv and not path.is_file():
                return False
            return load_conventions(path).canonical_sha256() == self.conventions_sha256
        except (OSError, ValueError, YAMLError):
            return False

    def matches_attempt(self, card: RunCard) -> bool:
        """A reused tracked ID cannot transfer verification to a later attempt."""
        started = _parse_iso_utc(card.started_at)
        created = _parse_iso_utc(self.created_at)
        return (
            self.run_id == card.run_id and card.status == RunStatus.SUCCESS
            and started is not None and created is not None and created >= started
        )

    def is_current(self, workspace_root: Path) -> bool:
        if not self.conventions_are_current(workspace_root):
            return False
        for filename, digest in self.source_sha256.items():
            path = (workspace_root / filename).resolve()
            if not path.is_relative_to(workspace_root.resolve()) or not path.is_file():
                return False
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                return False
        return True



def is_tracked_receipt_path(file_path: str | Path) -> bool:
    """Return True iff `file_path` sits directly under tracked `lemmata/receipts/`."""
    return Path(file_path).parent == Path(TRACKED_RECEIPTS_REL)


def is_receipt_artifact_path(file_path: str | Path) -> bool:
    """Return True iff `file_path` sits under tracked `lemmata/receipts/` or local `.lemmata/receipts/`."""
    return Path(file_path).parent in {Path(TRACKED_RECEIPTS_REL), Path(LOCAL_RECEIPTS_REL)}


def promote_receipt_to_tracked(
    workspace_root: Path | str,
    receipt: VerificationReceipt,
) -> str:
    """Promote a passing, tamper-valid receipt into tracked `lemmata/receipts/<id>.json`."""
    if not receipt.has_non_vacuous_pass():
        raise ValueError(
            f"Cannot promote receipt {receipt.receipt_id!r} to {TRACKED_RECEIPTS_REL}/: "
            "receipt is not a valid non-vacuous pass."
        )
    root = Path(workspace_root).expanduser().resolve()
    dest_dir = root / TRACKED_RECEIPTS_REL
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{receipt.receipt_id}.json"
    rel = f"{TRACKED_RECEIPTS_REL}/{receipt.receipt_id}.json"
    serialized = receipt.model_dump_json(indent=2)
    if dest.is_file():
        with contextlib.suppress(OSError):
            if dest.read_text(encoding="utf-8") == serialized:
                return rel
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", dir=dest_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, dest)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return rel


def load_workspace_receipts(workspace_root: Path | str) -> list[VerificationReceipt]:
    """Load all tamper-verified receipts from tracked `lemmata/receipts/` and local `.lemmata/receipts/`."""
    root = Path(workspace_root).expanduser().resolve()
    by_id: dict[str, VerificationReceipt] = {}
    conflicting: set[str] = set()
    for rel_dir in (TRACKED_RECEIPTS_REL, LOCAL_RECEIPTS_REL):
        receipts_dir = root / rel_dir
        if not receipts_dir.is_dir():
            continue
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
            if not rcpt.is_integrity_valid():
                continue
            existing = by_id.get(rcpt.receipt_id)
            if existing is None:
                by_id[rcpt.receipt_id] = rcpt
            elif existing.receipt_sha256 != rcpt.receipt_sha256:
                conflicting.add(rcpt.receipt_id)
    for bad_id in conflicting:
        by_id.pop(bad_id, None)
    return list(by_id.values())


def _receipt_attempt_is_current(root: Path, receipt: VerificationReceipt) -> bool:
    if not receipt.run_id:
        return True
    db = root / RUNS_DB_REL
    mirror = root / RUNS_JSONL_REL
    try:
        card = None
        if db.is_file():
            if not db.resolve().is_relative_to(root.resolve()):
                return False
            with contextlib.closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
                row = conn.execute("SELECT card_json FROM runs WHERE run_id=?", (receipt.run_id,)).fetchone()
                if row:
                    card = RunCard.model_validate_json(row[0])
        if card is None and mirror.is_file():
            if not mirror.resolve().is_relative_to(root.resolve()):
                return False
            with mirror.open(encoding="utf-8") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    item = json.loads(line)
                    if isinstance(item, dict) and item.get("run_id") == receipt.run_id:
                        card = RunCard.model_validate(item)
        return card is None or "track_run_wrapper" not in card.tags or receipt.matches_attempt(card)
    except (ValueError, OSError, sqlite3.Error):
        return False


def select_verification_receipt(
    root: Path, *, receipt_id: str | None = None, run_ids: set[str] | None = None,
) -> VerificationReceipt | None:
    """Select explicit current evidence; unresolved failures in its run and contract block it."""
    runs = run_ids or set()
    receipts = load_workspace_receipts(root)
    candidates = [r for r in receipts if (r.receipt_id == receipt_id if receipt_id else bool(runs) and r.run_id in runs)]
    dated_candidates = [(stamp, r) for r in candidates if (stamp := _parse_iso_utc(r.created_at)) is not None]
    for receipt_time, receipt in sorted(dated_candidates, key=lambda pair: (pair[0], pair[1].receipt_id), reverse=True):
        if runs and (receipt.run_id not in runs or len(runs) != 1):
            continue
        if not any(r.observations > 0 and (r.name == "no_nan_inf" or r.name.startswith(("convergence", "hermiticity", "unitarity", "density_matrix", "branch_overlap", "tolerance:"))) for r in receipt.results):
            continue
        if not receipt.has_non_vacuous_pass() or not receipt.is_current(root) or not _receipt_attempt_is_current(root, receipt):
            continue
        if any(not other.passed and other.run_id == receipt.run_id
               and other.contract_id == receipt.contract_id
               and ((other_time := _parse_iso_utc(other.created_at)) is None or other_time >= receipt_time) for other in receipts):
            continue
        return receipt
    return None


def select_claim_receipt(root: Path, artifacts: list[ArtifactRef], *,
                         receipt_id: str | None = None) -> VerificationReceipt | None:
    ids = {Path(a.file).stem for a in artifacts if a.file and
           (a.role == "verification_receipt" or is_receipt_artifact_path(a.file))}
    if receipt_id:
        ids.add(receipt_id)
    if len(ids) > 1:
        return None
    return select_verification_receipt(root, receipt_id=next(iter(ids), None),
                                      run_ids={a.run_id for a in artifacts if a.run_id})


class CitationRecord(BaseModel):
    """Grounded citation verified against local Zotero or live arXiv/CrossRef (never LLM memory)."""

    key: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    zotero_key: str | None = None
    source: Literal["zotero", "arxiv", "crossref", "local_bib"]
    verified: bool = True
    excerpt: str | None = None


# --- Knowledge Graph contracts ---


class ClaimKind(StrEnum):
    ASSUMPTION = "assumption"
    ANALYTIC = "analytic"
    NUMERIC = "numeric"
    QUESTION = "question"


ANALYTICAL_GROUNDED_VERIFIED_KINDS: frozenset[ClaimKind] = frozenset(
    {
        ClaimKind.ASSUMPTION,
        ClaimKind.ANALYTIC,
    }
)


class EdgeKind(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    DEPENDS_ON = "depends_on"
    ASSUMES = "assumes"
    DERIVED_FROM = "derived_from"
    SUPERSEDES = "supersedes"
    VALID_IN = "valid_in"
    VISUALIZES = "visualizes"
    CITES = "cites"


class EpistemicStatus(StrEnum):
    DRAFT = "draft"
    ACCEPTED = "accepted"
    STALE = "stale"
    REFUTED = "refuted"
    SUPERSEDED = "superseded"
    QUARANTINED = "quarantined"


_LEGACY_STATUS_MAP: dict[str, EpistemicStatus] = {
    "working": EpistemicStatus.DRAFT,
    "proposed": EpistemicStatus.DRAFT,
    "verified": EpistemicStatus.ACCEPTED,
}


def parse_claim_status(value: Any, *, field_name: str = "status") -> EpistemicStatus:
    """Parse an `EpistemicStatus`, silently mapping legacy `'working'`/`'proposed'`/`'verified'`."""
    if value is None:
        return EpistemicStatus.DRAFT
    if isinstance(value, EpistemicStatus):
        return value
    if not isinstance(value, str):
        valid = ", ".join(s.value for s in EpistemicStatus)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}")
    cleaned = value.strip().lower()
    if not cleaned:
        return EpistemicStatus.DRAFT
    if cleaned in _LEGACY_STATUS_MAP:
        return _LEGACY_STATUS_MAP[cleaned]
    try:
        return EpistemicStatus(cleaned)
    except ValueError as exc:
        valid = ", ".join(s.value for s in EpistemicStatus)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}") from exc


CrosscheckOutcome = Literal["clean", "discrepancy"]


class ClaimCrosscheck(BaseModel):
    """Revision-pinned agent cross-check record orthogonal to claim epistemic status."""

    outcome: CrosscheckOutcome
    note: str = ""
    revision: str = ""
    actor: str = "acpira"
    session_id: str | None = None
    updated_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


StalenessLevel = Literal["fresh", "direct", "indirect"]
StalenessSeverity = Literal["none", "soft", "hard"]
DriftCauseKind = Literal[
    "explicit_stale",
    "conventions_drift",
    "logic_hash_drift",
    "receipt_drift",
    "upstream_edited",
    "upstream_refuted",
    "upstream_superseded",
    "upstream_quarantined",
    "upstream_stale",
    "upstream_deleted",
    "causal_edge_changed",
]


class DriftCause(BaseModel):
    """Specific cause explaining why a claim drifted or was flagged stale."""

    kind: DriftCauseKind
    severity: Literal["soft", "hard"]
    source_id: str | None = None
    detail: str = ""


class ClaimStaleness(BaseModel):
    """Derived staleness state for a claim, evaluated from verified upstream baselines."""

    claim_id: str
    level: StalenessLevel = "fresh"
    severity: StalenessSeverity = "none"
    causes: list[DriftCause] = Field(default_factory=list)
    waiting_on: list[str] = Field(default_factory=list)
    direct_root_ids: list[str] = Field(default_factory=list)

    @property
    def is_direct(self) -> bool:
        return self.level == "direct"

    @property
    def is_indirect(self) -> bool:
        return self.level == "indirect"

    @property
    def is_stale(self) -> bool:
        return self.level == "direct"


class ClaimPriority(StrEnum):
    """Big-picture narrative priority orthogonal to epistemic truth status."""

    CORE = "core"
    SUPPORTING = "supporting"
    ARCHIVED = "archived"


def parse_claim_priority(value: Any, *, field_name: str = "priority") -> ClaimPriority:
    """Parse a `ClaimPriority`, silently normalizing legacy `'exploratory'` to `'supporting'`."""
    if value is None:
        return ClaimPriority.SUPPORTING
    if isinstance(value, ClaimPriority):
        return value
    if not isinstance(value, str):
        valid = ", ".join(p.value for p in ClaimPriority)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}")
    cleaned = value.strip().lower()
    if not cleaned or cleaned == "exploratory":
        return ClaimPriority.SUPPORTING
    try:
        return ClaimPriority(cleaned)
    except ValueError as exc:
        valid = ", ".join(p.value for p in ClaimPriority)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}") from exc


class CardTemplate(StrEnum):
    """Closed set of semantic claim card templates selected by evidence shape."""

    STATEMENT_ONLY = "statement_only"
    REGIME_SUMMARY = "regime_summary"
    FIGURE_SPLIT = "figure_split"
    FIGURE_WIDE = "figure_wide"
    FIGURE_FOCUS = "figure_focus"


CARD_TEMPLATE_GUIDANCE: dict[CardTemplate, str] = {
    CardTemplate.STATEMENT_ONLY: (
        "Text-led claim backed by prose, equations, proofs, definitions, assumptions, "
        "or qualitative obstructions with no central figure or parameter table."
    ),
    CardTemplate.REGIME_SUMMARY: (
        "Claim anchored by quantitative regime conditions, parameter bounds, "
        "convergence tolerances, or benchmark numbers alongside text, with no central figure."
    ),
    CardTemplate.FIGURE_SPLIT: (
        "Balanced claim supported equally by text and a compact, square, or vertical figure "
        "that should be read alongside the statement."
    ),
    CardTemplate.FIGURE_WIDE: (
        "Claim backed by a wide, panoramic, or multi-panel horizontal figure "
        "(such as side-by-side subplots or sweep comparisons) paired with a concise takeaway."
    ),
    CardTemplate.FIGURE_FOCUS: (
        "Figure-driven claim where a dense plot, phase diagram, or schematic carries the "
        "main evidence and needs primary focus with only a short headline."
    ),
}


def format_card_template_guidance() -> str:
    """Return the canonical semantic usage description for every closed `CardTemplate` value."""
    entries = " ".join(
        f"{tmpl.value}: {desc}" for tmpl, desc in CARD_TEMPLATE_GUIDANCE.items()
    )
    return (
        "Optional semantic card template chosen from the closed set based on evidence shape. "
        f"{entries}"
    )


VISUAL_LAYOUT_FIELDS: frozenset[str] = frozenset(
    {"layout_x", "layout_y", "cluster", "color", "pinned_layout", "card_template"}
)


def parse_card_template(value: Any, *, field_name: str = "card_template") -> CardTemplate | None:
    """Parse and strictly validate an optional `CardTemplate` value at a system boundary."""
    if value is None:
        return None
    if isinstance(value, CardTemplate):
        return value
    if not isinstance(value, str):
        valid = ", ".join(t.value for t in CardTemplate)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}")
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    try:
        return CardTemplate(cleaned)
    except ValueError as exc:
        valid = ", ".join(t.value for t in CardTemplate)
        raise ValueError(f"Invalid {field_name}={value!r}. Valid options: {valid}") from exc


class ArtifactRef(BaseModel):
    """Direct grounding pointer from a logical claim to real files, runs, HDF5, or Zotero."""

    file: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    hdf5_path: str | None = None
    run_id: str | None = None
    logic_hash: str | None = None
    zotero_key: str | None = None
    arxiv_id: str | None = None
    doi: str | None = None
    sha256: str | None = None
    role: str | None = None
    label: str | None = None
    anchor: str | None = None


class ClaimNode(BaseModel):
    """Plain-text Git-tracked logical research node (visual layout isolated from semantic hash)."""

    id: str
    kind: ClaimKind = ClaimKind.NUMERIC
    title: str
    summary: str = ""
    statement: str = ""
    status: EpistemicStatus = EpistemicStatus.DRAFT
    priority: ClaimPriority = ClaimPriority.SUPPORTING
    priority_rationale: str = ""
    spine_order: int | None = None
    regime: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    conventions_sha256: str | None = None
    curated_by: str | None = None
    user_locked: bool = False
    # Visual-only fields (editing these NEVER triggers semantic staleness)
    layout_x: float | None = None
    layout_y: float | None = None
    cluster: str | None = None
    color: str | None = None
    pinned_layout: bool = False
    card_template: CardTemplate | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    updated_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, value: Any) -> EpistemicStatus:
        return parse_claim_status(value)

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, value: Any) -> ClaimPriority:
        return parse_claim_priority(value)

    def semantic_sha256(self) -> str:
        """Hash ONLY scientific content (excludes layout, stripped legacy metadata, ownership, and timestamps)."""
        semantic = self.model_dump(
            mode="json",
            exclude={
                *VISUAL_LAYOUT_FIELDS,
                "summary",
                "spine_order",
                "tags",
                "curated_by",
                "user_locked",
                "created_at",
                "updated_at",
            },
        )
        payload = json.dumps(semantic, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class KnowledgeEdge(BaseModel):
    source: str
    target: str
    kind: EdgeKind
    valence: float = Field(default=1.0, ge=-1.0, le=1.0)
    note: str = ""


class KnowledgeEvent(BaseModel):
    """Append-only SHA-256 hash-chained knowledge event (`.lemmata/events.jsonl`)."""

    seq: int
    timestamp: str
    action: str
    actor: str
    payload: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str
    event_hash: str = ""


class StalenessReport(BaseModel):
    trigger_id: str
    reason: str
    severity: StalenessSeverity = "soft"
    directly_affected: list[str] = Field(default_factory=list)
    indirectly_affected: list[str] = Field(default_factory=list)
    transitively_affected: list[str] = Field(default_factory=list)
    affected_manuscript_files: list[str] = Field(default_factory=list)


class KnowledgePRProposal(BaseModel):
    """Reviewable Git-diffable structural graph refactor proposal."""

    proposal_id: str
    title: str
    rationale: str
    operations: list[dict[str, Any]] = Field(default_factory=list)
    affected_nodes: list[str] = Field(default_factory=list)
    unified_diff: str = ""
    concurrency_conflict: bool = False
    preview_hashes: dict[str, str] | None = None


class WorkActivity(BaseModel):
    """Live or recently completed agent or compute activity linked to claims."""

    id: str
    kind: Literal["agent", "compute"]
    role: Literal["verify", "explore", "discuss", "curate", "sweep"] = "discuss"
    state: Literal["queued", "running", "waiting_input", "done", "failed"] = "running"
    claim_ids: list[str] = Field(default_factory=list)
    title: str = ""
    summary: str = ""
    source: Literal["acpira", "loop", "slurm", "local_run"] = "acpira"
    session_id: str | None = None
    study_id: str | None = None
    job_id: str | None = None
    cluster: str | None = None
    pid: int | None = None
    started_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    updated_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class GraphChangeEntry(BaseModel):
    """Reversible change-history entry recorded for knowledge map mutations."""

    change_id: str
    seq: int
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    actor: str
    actor_kind: Literal["agent", "researcher"]
    action: str
    summary: str
    affected_nodes: list[str] = Field(default_factory=list)
    affected_titles: list[str] = Field(default_factory=list)
    node_actions: dict[str, Literal["added", "updated", "removed", "linked"]] = Field(
        default_factory=dict
    )
    reversible: bool = True
    reverted: bool = False
    seen: bool = False


class FrontierItem(BaseModel):
    """One ranked verification obligation or exploratory physics signal from the knowledge graph."""

    claim_id: str
    title: str
    kind: ClaimKind
    status: EpistemicStatus
    priority: ClaimPriority
    queue: Literal["verify", "explore"]
    reason: Literal[
        "stale_root",
        "ready_core_leaf",
        "competing_pictures",
        "open_question",
        "untested_bottleneck",
    ]
    blast_radius: int = 0
    dependencies_verified: bool = True
    suggested_action: str = ""
    staleness_severity: StalenessSeverity = "none"
    drift_causes: list[DriftCause] = Field(default_factory=list)

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, value: Any) -> EpistemicStatus:
        return parse_claim_status(value)

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, value: Any) -> ClaimPriority:
        return parse_claim_priority(value)


class ResearchFrontier(BaseModel):
    """Deterministic two-queue research frontier derived from canonical knowledge files."""

    lens_id: str
    event_seq: int = 0
    verify_queue: list[FrontierItem] = Field(default_factory=list)
    explore_queue: list[FrontierItem] = Field(default_factory=list)
    parallel_groups: list[list[str]] = Field(default_factory=list)
    lens_ready: bool = False
    blocking_reasons: list[str] = Field(default_factory=list)


class WriteFence(BaseModel):
    """Write rules enforced by managed mutation routes or configured host guards.

    Terminal prompt metadata alone does not intercept arbitrary filesystem writes.
    """

    readonly_paths: list[str] = Field(default_factory=lambda: [f"{CONTRACTS_REL}/"])
    protected_claim_ids: list[str] = Field(default_factory=list)
    require_receipt_for_verified: bool = True


class ContextPacket(BaseModel):
    """Bounded, provenance-preserving task context with global spine, cone, and event watermark."""

    target_id: str | None = None
    event_seq: int = 0
    node_hashes: dict[str, str] = Field(default_factory=dict)
    core_spine: list[dict[str, Any]] = Field(default_factory=list)
    matching_backtracks: list[dict[str, Any]] = Field(default_factory=list)
    matching_claims: list[dict[str, Any]] = Field(default_factory=list)
    selection_witnesses: list[dict[str, Any]] = Field(default_factory=list)
    context_omissions: dict[str, int] = Field(default_factory=dict)
    cone_nodes: list[dict[str, Any]] = Field(default_factory=list)
    cone_edges: list[dict[str, Any]] = Field(default_factory=list)
    read_policy: Literal["soft_fence"] = "soft_fence"
    write_fence: WriteFence = Field(default_factory=WriteFence)


class LoopConfig(BaseModel):
    """Configuration and external termination budgets for the unified research loop."""

    mode: Literal["step", "supervised", "autonomous"] = "step"
    intent: Literal["auto", "verify_lens", "explore_question"] = "auto"
    target_lens: str | None = None
    target_id: str | None = None
    backend: Literal["claude", "codex"] = "claude"
    model: str = "sonnet"
    verifier_model: str | None = None
    max_cycles: int = Field(default=1, ge=1)
    max_probe_steps: int = Field(default=3, ge=1)
    max_wall_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    max_consecutive_failures: int = Field(default=2, ge=1)
    max_cluster_jobs: int | None = Field(default=None, ge=0)
    max_worker_turns: int = Field(default=20, ge=1)
    cycle_timeout_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    dry_run: bool = False


class CycleOutcome(BaseModel):
    """Structured outcome recorded after one idempotent research loop cycle."""

    cycle_index: int
    target_id: str | None = None
    queue: Literal["verify", "explore"]
    read_event_seq: int
    worker_summary: str
    verifier_verdict: Literal[
        "verified", "accepted", "proposed", "working", "draft", "refuted", "needs_revision", "brief_only"
    ]
    commit_action: Literal["direct", "knowledge_pr", "conflict_deferred", "no_op"]
    brief_path: str | None = None
    proposal_id: str | None = None
    stop_reason: str | None = None
    wall_seconds: float = 0.0
    worker_admitted: bool = False
    worker_exit_code: int | None = None
    failure_reason: str | None = None
    output_truncated: bool = False
    selected_budgets: dict[str, float | int | None] = Field(default_factory=dict)


# --- Safe Cleanup (GC) contracts ---


class ProtectedRootKind(StrEnum):
    MANUSCRIPT = "manuscript"
    KNOWLEDGE_GRAPH = "knowledge_graph"
    PINNED_RUN = "pinned_run"
    ACTIVE_CLUSTER_JOB = "active_cluster_job"
    USER_PIN = "user_pin"


class ProtectedReference(BaseModel):
    path: str
    root_kind: ProtectedRootKind
    referrer: str


class CleanupCandidate(BaseModel):
    file_identity: str | None = None
    path: str
    size_bytes: int
    reason: str
    is_gitignored_binary: bool = False
    protected_by: list[ProtectedReference] = Field(default_factory=list)


class CleanupPlan(BaseModel):
    """Two-phase confirmed cleanup plan (must pass exact `plan_token` to execute)."""

    plan_token: str
    workspace_root: str
    protect_gitignored_binaries: bool = True
    binary_globs: list[str] = Field(default_factory=list)
    eligible: list[CleanupCandidate] = Field(default_factory=list)
    blocked: list[CleanupCandidate] = Field(default_factory=list)
    total_reclaim_bytes: int = 0
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class TrashRecord(BaseModel):
    trash_id: str
    original_path: str
    trash_path: str
    sha256: str | None = None
    size_bytes: int
    deleted_at: str
    expires_at: str
    reason: str = ""


# --- HPC contracts ---


class JobState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETING = "completing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    OUT_OF_MEMORY = "out_of_memory"
    UNKNOWN = "unknown"


class ClusterJobSpec(BaseModel):
    submission_id: str | None = None
    cluster: str = "slurm"
    name: str
    script_path: str
    work_dir: str
    account: str | None = None
    partition: str | None = None
    nodes: int = 1
    ntasks: int = 1
    cpus_per_task: int = 1
    mem: str = "4G"
    time_limit: str = "01:00:00"
    gpus: str | None = None
    container_image: str | None = None
    container_mounts: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    stage_files: list[str] = Field(default_factory=list)
    remote_output_dir: str | None = None
    artifact_manifest_path: str | None = None
    claim_ids: list[str] = Field(default_factory=list)


class ClusterJobStatus(BaseModel):
    submission_id: str | None = None
    job_id: str
    cluster: str
    name: str = ""
    state: JobState = JobState.UNKNOWN
    partition: str = ""
    elapsed: str = ""
    max_rss_mb: float | None = None
    exit_code: str | None = None
    stdout_path: str | None = None
    stderr_path: str | None = None
    claim_ids: list[str] = Field(default_factory=list)


# --- Upstream Repo Radar contracts ---


class RepoRole(StrEnum):
    BACKBONE = "backbone"
    PRIMARY = "primary"
    FALLBACK = "fallback"
    BORROWED = "borrowed"
    WATCHLIST = "watchlist"


class HealthLevel(StrEnum):
    HEALTHY = "healthy"
    UPDATE_AVAILABLE = "update_available"
    STALE = "stale"
    ARCHIVED = "archived"
    LICENSE_CHANGED = "license_changed"
    UNREACHABLE = "unreachable"


class TrackedIssue(BaseModel):
    """Upstream issue or PR tracked so local zero-fork shims can be retired when merged."""

    number: int
    title: str
    url: str
    status: Literal["open", "closed", "merged"] = "open"
    shim_flags: list[str] = Field(default_factory=list)


class UpstreamEntry(BaseModel):
    """Canonical tracking entry in `upstream/registry.yaml`."""

    repo: str  # "owner/name"
    capability: str
    role: RepoRole
    expected_license: str
    audited_commit: str | None = None
    pinned_version: str | None = None
    audit_doc: str | None = None
    stale_after_days: int = 180
    replacement_candidates: list[str] = Field(default_factory=list)
    swap_playbook: str | None = None
    swap_playbook_target: str | None = None  # Exact owner/repository covered by the playbook.
    tracked_issues: list[TrackedIssue] = Field(default_factory=list)
    notes: str = ""


class UpstreamCheckResult(BaseModel):
    repo: str
    capability: str
    role: RepoRole
    health: HealthLevel
    archived: bool = False
    default_branch: str | None = None
    latest_commit: str | None = None
    latest_commit_date: str | None = None
    days_since_commit: int | None = None
    latest_release: str | None = None
    latest_release_date: str | None = None
    live_license: str | None = None
    expected_license: str
    stars: int | None = None
    open_issues: int | None = None
    alerts: list[str] = Field(default_factory=list)
    suggested_swaps: list[str] = Field(default_factory=list)
    checked_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
