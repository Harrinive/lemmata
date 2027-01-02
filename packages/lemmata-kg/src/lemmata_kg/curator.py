from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, TypeVar

from lemmata_core.agent_runner import build_structured_json_command
from lemmata_core.backtracks import load_backtracks
from lemmata_core.codehash import compute_python_logic_hash
from lemmata_core.config import (
    DEFAULT_CURATOR_STATE_REL,
    LEMMATA_DIR,
    LOCAL_STATE_DIR,
    RUNS_DB_REL,
    RUNS_JSONL_REL,
    CuratorConfig,
    load_lemmata_config,
    workspace_config_path,
)
from lemmata_core.conventions import load_conventions
from lemmata_core.models import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    DriftCause,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    VerificationReceipt,
    is_receipt_artifact_path,
    load_workspace_receipts,
    parse_claim_priority,
    parse_claim_status,
    promote_receipt_to_tracked,
    select_claim_receipt,
    select_verification_receipt,
)
from lemmata_core.paths import (
    PYTHON_ENV_DIR_NAMES,
    file_lock,
    is_third_party_python_dir,
    resolve_workspace_file,
)
from lemmata_core.runs import RunCard, RunStatus
from lemmata_core.text_sanitize import (
    normalize_double_escaped_latex,
    normalize_prose_escapes,
    normalize_regime_values,
)
from pydantic import (
    AliasChoices,
    BaseModel,
    Field,
    PrivateAttr,
    ValidationError,
    field_validator,
    model_validator,
)

from lemmata_kg.engine import (
    KnowledgeGraphEngine,
    is_claim_protected,
    is_claim_staleness_eligible,
    update_curator_watermarks,
)
from lemmata_kg.markdown_store import _atomic_write_text, validate_claim_id
from lemmata_kg.notes import (
    LabNoteSummary,
    detect_changed_lab_notes,
    detect_split_brain_notes,
    discover_lab_notes,
    discover_split_brain_note_summaries,
    is_lab_note_path,
)
from lemmata_kg.observation import load_state as load_observation_state
from lemmata_kg.observation import record_own_drift
from lemmata_kg.organizer import section_slug_for_node

AcpiraGenerateFn = Callable[[str, str, str | None], str]
CommandRunner = Callable[..., subprocess.CompletedProcess[str]]

JACCARD_DEDUP_THRESHOLD = 0.72
MIN_SUBSTANTIVE_TURN_CHARS = 120
DEFAULT_STATE_REL = DEFAULT_CURATOR_STATE_REL

_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
_IGNORED_SCAN_DIRS = frozenset(
    {
        ".git",
        *PYTHON_ENV_DIR_NAMES,
        LEMMATA_DIR,
        LOCAL_STATE_DIR,
        "node_modules",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".sillon",
        ".tox",
        "dist",
        "build",
        "out",
    }
)
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_DELTA_KEYS = frozenset(
    {"new_claims", "update_claims", "new_edges", "staleness_notes", "skip_reason"}
)

# Substantive turn detectors for Stage-A zero-token pre-gate
_MATH_RE = re.compile(
    r"(?:\$[^$\n]+\$|\\\(|\\\[|\\[A-Za-z]{2,}|[≈≠≤≥±×÷∞∂∇∫∑∏√ΦφψωχħΔλμσπ])"
)
_EQUATION_RE = re.compile(
    r"[A-Za-z0-9_)\]}]\s*[=≈<>≤≥]\s*[-+]?[A-Za-z0-9_(\[{.$\\]"
)
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b")
_FILE_REF_RE = re.compile(
    r"[\w./-]+\.(?:py|h5|hdf5|png|svg|pdf|tex|bib|yaml|yml|json|csv|npz|md|sbatch|ipynb)\b",
    re.IGNORECASE,
)
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n(.*?)\n\s*```\s*$", re.DOTALL)
_PRESENTATION_CRAFT_PATH = Path(__file__).resolve().parent / "prompts" / "presentation_craft.md"


def load_presentation_craft() -> str:
    """Load the canonical standalone Physics Presentation & Language Craft playbook (ADR 0010)."""
    if _PRESENTATION_CRAFT_PATH.is_file():
        return _PRESENTATION_CRAFT_PATH.read_text(encoding="utf-8").strip()
    return (
        "## Physics Presentation & Language Craft\n"
        "Write a clean, coherent physical story (`summary` = slide takeaway, `statement` = Speaker Notes). "
        "Keep data ladders and sweeps in figures and linked Lab Notes, put exact relations in display math, "
        "synergize text with attached figures without repeating captions, and define every non-standard term "
        "or symbol in `conventions`, an upstream claim, or locally before use."
    )


_CURATOR_BASE_PROMPT = r"""You are Lemmata's Knowledge Map Curator (Graph & Prose Mode) for computational and
theoretical physics. Given an incremental EvidenceBundle (tracked Lab Notes under
`lemmata/notes/`, recent turns, newly logged simulation RunCards, passing
VerificationReceipts, modified figures, existing claims with `edges`, project `conventions`,
active `graph_warnings`, and ruled-out backtracks), extract ONLY atomic, scientifically
grounded updates as strict JSON matching the CurationDelta schema.

## Grounding & Provenance
- ONLY cite file paths, Lab Notes, figure paths, run_ids, and receipt_ids that appear
  verbatim in the EvidenceBundle. NEVER invent paths, numbers, equations, or mechanisms
  absent from the researcher's evidence.
- Link curated claims back to their backing `lemmata/notes/*.md` Lab Note(s) (with
  `role="lab_note"` and section `anchor` when clear), AND ground numeric/analytic claims
  with matching `run_id`, `source_files`, and `data_files` from `new_runs` alongside
  receipts (never Lab Note alone when run provenance exists). One Lab Note often maps to
  multiple atomic claims (many-to-many).
- NEVER infer parameter tuples or physical meanings from compact observable key suffixes
  (e.g., numeric digits in a metric key) unless explicitly defined in notes or docstrings.
- NEVER conflate metrics measured at different discretizations, instance subsets, or
  separate runs into one claim sentence, and explicitly mark values from cancelled or
  unexported in-flight runs as provisional.

## Node Kinds, Status & Premise Revisions
- Choose `kind` strictly from: `assumption` (premises, definitions, models, regimes),
  `analytic` (derivations, theorems, exact mathematical equivalences, analytical no-gos),
  `numeric` (simulations, sweeps, numerical audits), or `question` (open research questions).
- Keep all automated claims `draft` (the human researcher accepts claims after reviewing
  evidence and cross-checks; `question` can never be accepted). Record falsified claims
  with `status="refuted"`.
- On model, initial-condition, or premise changes: supersede the old `assumption` with
  `new --supersedes--> old`; do NOT mark true diagnostics of the old setup `refuted`.
  Emit explicit `EdgeProposalDelta(kind="supersedes")` whenever a newer result supersedes
  an earlier checkpoint claim (never prose-only supersession in `priority_rationale`).
  Instead tag their old `regime`, drop stale `--supports-->` or `--assumes-->` links to
  the new premise using `EdgeProposalDelta(remove=True)`, or archive them under the
  superseded premise.

## Granularity, Priority & Graph Topology
- Keep each claim atomic at 1 slide/step per claim (one primary optimum, mechanism, or regime
  per claim; when one run measures multiple distinct physical channels, either split into
  per-channel claims or explain the physical relationship cleanly while keeping full tables
  in the linked Lab Note; verify algebraic consistency of stated scalings and identities;
  multiple claims may share a `run_id` and `receipt_id`).
- Reuse exact `regime` key names from `existing_claims_digest` and `conventions` (never
  duplicate equivalent parameter keys under different spellings or abbreviations). Check
  `existing_claims_digest` before emitting `new_claims` to avoid duplicates; emit
  `update_claims` or `new_edges` instead. Resolve any active `graph_warnings` when updating
  affected unprotected claims.
- When answering an existing `question` (including the seed question such as `Q-01`):
  promote it in place (`numeric`/`analytic`) only for a single-step finding; for a
  multi-step chain or parallel mechanisms, split into linked atomic claims instead of
  bundling into one node, and close the `question` either by promoting it as the capstone
  claim (`depends_on` them) or superseding it (`new --supersedes--> question`); keep
  still-unresolved umbrella `question` nodes open and explicitly linked (`supports`,
  `refutes`, or `depends_on`) so existing questions are never left as orphans.
- For protected claims (`protected: true`), prefer `append_statement` to add new evidence
  without dropping human-authored notes.
- Assign `priority` orthogonally to epistemic status (default `"supporting"`): reserve
  `"core"` for the 3-7 headline spine claims answering the central research question
  (at least 3 once >= 5 active claims exist, and <= 35% of active claims once above 3 core claims);
  connect consecutive `"core"` claims directly to one another
  (`depends_on` / `supports`) so the core-only subgraph forms a single connected spine
  rather than relying solely on indirect supporting bridges; use `"supporting"` for
  lemmas, derivations, checks, and open questions; use `"archived"` for dropped, obsolete,
  or superseded claims with an explicit `archive_reason`.
- Organize claims into 3-7 clean Title-Case clusters (avoid singletons or kebab-case),
  keep upstream verification/audit claims in a foundational or verification cluster
  separate from downstream findings, and keep cluster-to-cluster causal edges acyclic
  (never create an inter-section cycle where Cluster A depends on Cluster B while
  Cluster B also depends on Cluster A).

## Output Format
- Put all new or removed edges in top-level `new_edges` (never nest an `edges` list inside
  `new_claims` or `update_claims`).
- Output ONLY valid JSON conforming to the CurationDelta schema (no surrounding prose).
"""

_CURATOR_SYSTEM_PROMPT = f"{_CURATOR_BASE_PROMPT.strip()}\n\n{load_presentation_craft()}\n"


# ---------------------------------------------------------------------------
# Data Contracts
# ---------------------------------------------------------------------------


class CuratorState(BaseModel):
    """Persistent curator watermarks stored at `.lemmata/kg_curator_state.json`."""

    _loaded_watermarks: dict[str, str] = PrivateAttr(default_factory=dict)
    last_session_turn_counts: dict[str, int] = Field(default_factory=dict)
    last_run_ids: list[str] = Field(default_factory=list)
    last_receipt_ids: list[str] = Field(default_factory=list)
    last_conventions_sha256: str | None = None
    last_curated_at: str | None = None
    curator_last_semantic_sha256: dict[str, str] = Field(default_factory=dict)
    last_figure_mtimes: dict[str, float] = Field(default_factory=dict)
    last_logic_hashes: dict[str, str] = Field(default_factory=dict)
    last_note_sha256: dict[str, str] = Field(default_factory=dict)
    last_backtracks_sha256: str | None = None


class EvidenceBundle(BaseModel):
    """Incremental physics evidence collected by Stage A for Stage-B extraction."""

    lab_notes: list[LabNoteSummary] = Field(default_factory=list)
    turn_excerpts: list[str] = Field(default_factory=list)
    new_runs: list[RunCard] = Field(default_factory=list)
    new_receipts: list[VerificationReceipt] = Field(default_factory=list)
    modified_figures: list[str] = Field(default_factory=list)
    existing_claims_digest: list[dict[str, Any]] = Field(default_factory=list)
    backtracks_digest: list[dict[str, Any]] = Field(default_factory=list)
    conventions: dict[str, Any] = Field(default_factory=dict)
    graph_warnings: list[str] = Field(default_factory=list)
    conventions_sha256: str | None = None


class ClaimProposalDelta(BaseModel):
    """One proposed new claim or update to an existing claim from Stage-B extraction."""

    id: str
    kind: ClaimKind = ClaimKind.NUMERIC
    title: str = ""
    summary: str = ""
    statement: str = ""
    append_statement: str = ""
    status: EpistemicStatus = EpistemicStatus.DRAFT
    priority: ClaimPriority = ClaimPriority.SUPPORTING
    priority_rationale: str = Field(
        "", validation_alias=AliasChoices("priority_rationale", "archive_reason")
    )
    spine_order: int | None = None
    regime: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    cluster: str | None = None
    receipt_id: str | None = None
    rationale: str = ""

    @model_validator(mode="before")
    @classmethod
    def _drop_blank_optional_enums(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for key in ("kind", "status", "priority"):
            if key in out and (
                out[key] is None or (isinstance(out[key], str) and not out[key].strip())
            ):
                out.pop(key)
        return out

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, value: Any) -> EpistemicStatus:
        return parse_claim_status(value)

    @field_validator("priority", mode="before")
    @classmethod
    def _normalize_priority(cls, value: Any) -> ClaimPriority:
        return parse_claim_priority(value)

    @field_validator("regime", mode="before")
    @classmethod
    def _normalize_regime(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return dict(value)
        if isinstance(value, list):
            out: dict[str, Any] = {}
            for item in value:
                if isinstance(item, dict) and "key" in item:
                    k = str(item.get("key") or "").strip()
                    if k:
                        out[k] = item.get("value", "")
            return out
        return {}


_EDGE_KIND_SYNONYMS: dict[str, str] = {
    "contradicts": "refutes",
    "disproves": "refutes",
    "falsifies": "refutes",
    "replaces": "supersedes",
    "obsoletes": "supersedes",
    "requires": "depends_on",
    "uses": "depends_on",
    "needs": "depends_on",
    "relies_on": "depends_on",
    "derives_from": "derived_from",
    "follows_from": "derived_from",
    "backs": "supports",
    "confirms": "supports",
    "validates": "supports",
    "corroborates": "supports",
    "visualizes_claim": "visualizes",
    "illustrates": "visualizes",
}
_PASSIVE_REFUTES_SYNONYMS: frozenset[str] = frozenset({"contradicted_by", "refuted_by"})
_EDGE_SOURCE_KEYS: tuple[str, ...] = ("source", "src", "from", "from_id")
_EDGE_TARGET_KEYS: tuple[str, ...] = ("target", "dst", "to", "to_id")


class EdgeProposalDelta(BaseModel):
    """One proposed directed typed edge mutation (add or remove) between two claims."""

    source: str = Field(validation_alias=AliasChoices("source", "src", "from", "from_id"))
    target: str = Field(validation_alias=AliasChoices("target", "dst", "to", "to_id"))
    kind: EdgeKind
    valence: float = 1.0
    note: str = ""
    remove: bool = False

    @model_validator(mode="before")
    @classmethod
    def _normalize_passive_edge_direction(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_kind = data.get("kind")
        if not isinstance(raw_kind, str):
            return data
        norm_kind = re.sub(r"[\s-]+", "_", raw_kind.strip().lower())
        if norm_kind not in _PASSIVE_REFUTES_SYNONYMS:
            return data
        src_val = next((data[k] for k in _EDGE_SOURCE_KEYS if k in data), None)
        tgt_val = next((data[k] for k in _EDGE_TARGET_KEYS if k in data), None)
        if src_val is None or tgt_val is None:
            return data
        normalized = {
            k: v for k, v in data.items() if k not in (*_EDGE_SOURCE_KEYS, *_EDGE_TARGET_KEYS)
        }
        normalized["source"] = tgt_val
        normalized["target"] = src_val
        normalized["kind"] = "refutes"
        return normalized

    @field_validator("source", "target")
    @classmethod
    def _validate_nonempty_endpoint(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Edge endpoint ID must be non-empty")
        return cleaned

    @field_validator("kind", mode="before")
    @classmethod
    def _normalize_edge_kind(cls, value: Any) -> Any:
        if isinstance(value, str):
            norm = re.sub(r"[\s-]+", "_", value.strip().lower())
            return _EDGE_KIND_SYNONYMS.get(norm, norm)
        return value


class CurationDelta(BaseModel):
    """Strict structured LLM output schema for Stage-B knowledge curation."""

    new_claims: list[ClaimProposalDelta] = Field(default_factory=list)
    update_claims: list[ClaimProposalDelta] = Field(default_factory=list)
    new_edges: list[EdgeProposalDelta] = Field(default_factory=list)
    staleness_notes: list[str] = Field(default_factory=list)
    skip_reason: str = ""


class CurationReport(BaseModel):
    """Structured outcome returned by `BackgroundKnowledgeCurator.curate()`."""

    skipped: bool = False
    skip_reason: str = ""
    backend_used: str | None = None
    stale_flagged: list[str] = Field(default_factory=list)
    created_claims: list[str] = Field(default_factory=list)
    updated_claims: list[str] = Field(default_factory=list)
    created_edges: int = 0
    removed_edges: int = 0
    proposals_created: list[str] = Field(default_factory=list)
    stripped_artifacts: int = 0
    warnings: list[str] = Field(default_factory=list)


class StageAResult(BaseModel):
    """Output of Stage-A deterministic pre-gate, staleness sweep, and evidence collection."""

    should_run_stage_b: bool
    skip_reason: str = ""
    evidence: EvidenceBundle = Field(default_factory=EvidenceBundle)
    stale_flagged: list[str] = Field(default_factory=list)
    state: CuratorState = Field(default_factory=CuratorState)
    observed_figure_mtimes: dict[str, float] = Field(default_factory=dict)
    observed_logic_hashes: dict[str, str] = Field(default_factory=dict)
    observed_note_sha256: dict[str, str] = Field(default_factory=dict)
    observed_backtracks_sha256: str | None = None
    observed_run_ids: list[str] = Field(default_factory=list)
    observed_receipt_ids: list[str] = Field(default_factory=list)
    session_turn_counts: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Pure Deterministic Helpers
# ---------------------------------------------------------------------------


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def jaccard_similarity(text_a: str, text_b: str) -> float:
    """Compute token-level Jaccard overlap between two strings."""
    toks_a = _tokenize(text_a)
    toks_b = _tokenize(text_b)
    if not toks_a or not toks_b:
        return 0.0
    return len(toks_a & toks_b) / len(toks_a | toks_b)


def _is_substantive_turn(text: str) -> bool:
    """Return True if a turn carries substantive physics content rather than brief chitchat."""
    cleaned = text.strip()
    if not cleaned:
        return False
    if len(cleaned) >= MIN_SUBSTANTIVE_TURN_CHARS and bool(_TOKEN_RE.search(cleaned)):
        return True
    if _MATH_RE.search(cleaned):
        return True
    if _EQUATION_RE.search(cleaned):
        return True
    if _NUMBER_RE.search(cleaned):
        return True
    return bool(_FILE_REF_RE.search(cleaned))


def _extract_turn_text(turn: str | dict[str, Any]) -> str:
    """Normalize a plain string turn or Acpira `blocks[]` turn dict into text."""
    if isinstance(turn, str):
        return turn.strip()
    if not isinstance(turn, dict):
        return ""
    blocks = turn.get("blocks")
    if isinstance(blocks, list):
        parts: list[str] = []
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") in {None, "text", "markdown"}:
                txt = str(blk.get("markdown") or blk.get("text") or "").strip()
                if txt:
                    parts.append(txt)
        if parts:
            return "\n".join(parts)
    return str(
        turn.get("markdown") or turn.get("text") or turn.get("content") or ""
    ).strip()


def _aggregate_single_file_logic_hash(rel_posix: str, single_hash: str) -> str:
    """Match `lemmata_runs.hash_python_files([file], root=project_root).logic_hash`."""
    agg = hashlib.sha256()
    agg.update(rel_posix.encode("utf-8") + b"\0" + single_hash.encode("ascii") + b"\n")
    return agg.hexdigest()


def _sanitize_claim_id(raw_id: str, fallback_seed: str) -> str:
    """Ensure a proposed claim ID is filename-safe for `MarkdownClaimStore`."""
    try:
        return validate_claim_id(raw_id)
    except ValueError:
        pass
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_id.strip())
    cleaned = re.sub(r"\.\.+", "_", cleaned).lstrip("._-")
    if cleaned and len(cleaned) <= 128:
        with contextlib.suppress(ValueError):
            return validate_claim_id(cleaned)
    digest = hashlib.sha256(f"{raw_id}:{fallback_seed}".encode()).hexdigest()[:10]
    return f"C_{digest}"


def _dedupe_ordered(items: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _artifact_key(art: ArtifactRef) -> str:
    return json.dumps(
        art.model_dump(mode="json", exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
    )


def _merge_artifacts(
    existing: Sequence[ArtifactRef], incoming: Sequence[ArtifactRef]
) -> list[ArtifactRef]:
    merged: list[ArtifactRef] = []
    seen: set[str] = set()
    for art in (*existing, *incoming):
        key = _artifact_key(art)
        if key not in seen:
            seen.add(key)
            merged.append(art)
    return merged


# ---------------------------------------------------------------------------
# Workspace Discovery Helpers (Runs, Receipts, Figures, State)
# ---------------------------------------------------------------------------


def load_curator_state(state_path: Path) -> tuple[CuratorState, list[str]]:
    """Load `.lemmata/kg_curator_state.json`, returning defaults on missing/corrupt file."""
    if not state_path.is_file():
        return CuratorState(), []
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        state = CuratorState.model_validate(data)
        state._loaded_watermarks = dict(state.curator_last_semantic_sha256)
        return state, []
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        return CuratorState(), [f"Reset corrupted curator state ({exc})"]


def save_curator_state(state: CuratorState, state_path: Path) -> Path:
    """Atomically persist `CuratorState` to `.lemmata/kg_curator_state.json`."""
    with file_lock(state_path):
        current, _ = load_curator_state(state_path)
        merged = dict(current.curator_last_semantic_sha256)
        desired = state.curator_last_semantic_sha256
        baseline = state._loaded_watermarks
        for cid in baseline.keys() | desired.keys():
            if baseline.get(cid) == desired.get(cid):
                continue
            if merged.get(cid) != baseline.get(cid):
                continue
            if cid in desired:
                merged[cid] = desired[cid]
            else:
                merged.pop(cid, None)
        state.curator_last_semantic_sha256 = merged
        payload = state.model_dump_json(indent=2) + "\n"
        _atomic_write_text(state_path, payload)
        state._loaded_watermarks = dict(merged)
    return state_path


def _discover_workspace_runs(project_root: Path) -> list[RunCard]:
    """Load all `RunCard`s from `lemmata/runs.jsonl`, `.lemmata/runs/`, `runs/*.json`, and SQLite."""
    by_id: dict[str, RunCard] = {}

    def _add_card(raw: Any) -> None:
        if not isinstance(raw, dict):
            return
        try:
            card = RunCard.model_validate(raw)
        except ValidationError:
            return
        by_id[card.run_id] = card

    # 1. Plain-text JSONL mirrors
    for jsonl_rel in (RUNS_JSONL_REL, f"{LOCAL_STATE_DIR}/runs/runs.jsonl"):
        jsonl_path = project_root / jsonl_rel
        if not jsonl_path.is_file():
            continue
        try:
            for line in jsonl_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                with contextlib.suppress(json.JSONDecodeError):
                    _add_card(json.loads(stripped))
        except OSError:
            continue

    # 2. Individual JSON RunCard files in `.lemmata/runs/` or `runs/`
    for runs_rel in (f"{LOCAL_STATE_DIR}/runs", "runs"):
        runs_dir = project_root / runs_rel
        if not runs_dir.is_dir():
            continue
        for json_file in sorted(runs_dir.glob("*.json")):
            try:
                parsed = json.loads(json_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(parsed, dict):
                _add_card(parsed)
            elif isinstance(parsed, list):
                for item in parsed:
                    _add_card(item)

    # 3. WAL SQLite run store (`.lemmata/runs.sqlite`)
    sqlite_path = project_root / RUNS_DB_REL
    if sqlite_path.is_file():
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(f"{sqlite_path.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
            rows = conn.execute(
                "SELECT card_json FROM runs ORDER BY created_at ASC, run_id ASC"
            ).fetchall()
            for row in rows:
                with contextlib.suppress(json.JSONDecodeError):
                    _add_card(json.loads(str(row[0])))
        except sqlite3.Error:
            pass
        finally:
            if conn is not None:
                conn.close()

    return list(by_id.values())


def _discover_passing_receipts(project_root: Path) -> list[VerificationReceipt]:
    """Load current, non-vacuous passing `VerificationReceipt`s from workspace receipt stores."""
    return [
        receipt
        for receipt in load_workspace_receipts(project_root)
        if receipt.has_non_vacuous_pass() and receipt.is_current(project_root)
    ]


def _discover_workspace_figures(project_root: Path) -> dict[str, float]:
    """Return `{relative_posix_path: mtime}` for `.png`/`.svg`/`.pdf` figures in workspace."""
    root_resolved = project_root.resolve()
    found: dict[str, float] = {}
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        base = Path(dirpath)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in _IGNORED_SCAN_DIRS
            and not d.startswith(".")
            and not is_third_party_python_dir(base / d)
        )
        for fname in sorted(filenames):
            suffix = Path(fname).suffix.lower()
            if suffix not in _FIGURE_SUFFIXES:
                continue
            full = Path(dirpath) / fname
            try:
                stat = full.stat()
                rel = full.relative_to(root_resolved).as_posix()
            except (OSError, ValueError):
                continue
            found[rel] = float(stat.st_mtime)
    return found


def _build_existing_claims_digest(
    nodes: Sequence[ClaimNode],
    state: CuratorState,
    edges: Sequence[KnowledgeEdge] = (),
) -> list[dict[str, Any]]:
    edges_by_source: dict[str, list[dict[str, str]]] = {}
    for edge in edges:
        item: dict[str, str] = {"kind": edge.kind.value, "target": edge.target}
        if edge.note:
            item["note"] = edge.note
        edges_by_source.setdefault(edge.source, []).append(item)

    digest: list[dict[str, Any]] = []
    for node in nodes:
        protected, _ = is_claim_protected(node, state.curator_last_semantic_sha256)
        digest.append(
            {
                "id": node.id,
                "kind": node.kind.value,
                "title": node.title,
                "summary": node.summary,
                "status": node.status.value,
                "priority": node.priority.value,
                "priority_rationale": node.priority_rationale,
                "spine_order": node.spine_order,
                "statement_excerpt": node.statement[:1200],
                "statement_truncated": len(node.statement) > 1200,
                "regime": dict(node.regime),
                "tags": list(node.tags),
                "cluster": node.cluster,
                "edges": edges_by_source.get(node.id, []),
                "artifacts": [
                    a.model_dump(mode="json", exclude_none=True) for a in node.artifacts
                ],
                "protected": protected,
            }
        )
    return digest


# ---------------------------------------------------------------------------
# Stage A — Zero-Token Deterministic Pre-Gate + Staleness Sweep
# ---------------------------------------------------------------------------


def run_stage_a(
    project_root: Path | str,
    *,
    engine: KnowledgeGraphEngine | None = None,
    state_path: Path | None = None,
    session_turns: Sequence[str | dict[str, Any]] | None = None,
    session_id: str | None = None,
    conventions_rel: str | None = None,
    backtracks_rel: str | None = None,
) -> StageAResult:
    """Run Stage A: sync Markdown, sweep conventions/logic staleness, and gate Stage B."""
    root = Path(project_root)
    kg = engine or KnowledgeGraphEngine(root)
    with kg.mutation_lock():
        resolved_state_path = state_path or (root / DEFAULT_STATE_REL)

        harness_cfg = load_lemmata_config(workspace_config_path(root))
        conv_file = root / (conventions_rel or harness_cfg.paths.conventions_file)
        bt_file = root / (backtracks_rel or harness_cfg.paths.backtracks_file)

        # Always refresh SQLite cache from canonical Markdown so direct VS Code edits are visible.
        with contextlib.suppress(Exception):
            from lemmata_runs.track_run import reconcile_stale_running_runs

            reconcile_stale_running_runs(root)
        observation = kg.reconcile_claims()
        kg.rebuild_index()

        state, warnings = load_curator_state(resolved_state_path)
        stale_flagged: list[str] = list(observation["stale_claim_ids"])

        def _has_own_drift(
            obs: dict[str, Any] | None,
            cid: str,
            kind: str,
            detail: str | None = None,
        ) -> bool:
            if not isinstance(obs, dict):
                return False
            entries = obs.get("own_drifts", {}).get(cid, [])
            if not isinstance(entries, list):
                return False
            for item in entries:
                if not isinstance(item, dict) or item.get("kind") != kind:
                    continue
                if detail is None or item.get("detail") == detail:
                    return True
            return False

        # 1. Conventions staleness sweep
        current_conv_sha: str | None = None
        conventions_digest: dict[str, Any] = {}
        if conv_file.is_file():
            try:
                loaded_conv = load_conventions(conv_file)
                current_conv_sha = loaded_conv.canonical_sha256()
                flat = loaded_conv.flat_map()
                if flat:
                    conventions_digest["conventions"] = flat
                if loaded_conv.labels:
                    conventions_digest["labels"] = dict(loaded_conv.labels)
            except Exception as exc:
                warnings.append(f"Failed to parse conventions file {conv_file.name}: {exc}")

        existing_nodes = kg.list_nodes()
        if current_conv_sha is not None:
            conv_detail = f"conventions_sha256_changed:{current_conv_sha[:12]}"
            obs_state = load_observation_state(root)
            has_drifted_unflagged = any(
                n.conventions_sha256
                and not any(a.role == "verification_receipt" and a.file for a in n.artifacts)
                and n.conventions_sha256 != current_conv_sha
                and not _has_own_drift(obs_state, n.id, "conventions_drift", conv_detail)
                for n in existing_nodes
            )
            conv_hash_changed = (
                state.last_conventions_sha256 is not None
                and state.last_conventions_sha256 != current_conv_sha
            )
            if has_drifted_unflagged or (conv_hash_changed and existing_nodes):
                before_direct = {
                    cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                }
                conv_reports = kg.flag_conventions_change(current_conv_sha, actor="curator")
                after_direct = {
                    cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                }
                newly_direct = after_direct - before_direct
                for rep in conv_reports:
                    if rep.trigger_id in newly_direct:
                        stale_flagged.append(rep.trigger_id)
                    for cid in rep.directly_affected:
                        if cid in newly_direct:
                            stale_flagged.append(cid)
                existing_nodes = kg.list_nodes()

        obs_state = load_observation_state(root)
        for node in existing_nodes:
            if node.status != EpistemicStatus.ACCEPTED:
                continue
            if _has_own_drift(obs_state, node.id, "receipt_drift"):
                continue
            receipt_files = [
                a.file
                for a in node.artifacts
                if a.file and (a.role == "verification_receipt" or is_receipt_artifact_path(a.file))
            ]
            if receipt_files and any(select_verification_receipt(root, receipt_id=Path(receipt_file).stem,
                                run_ids={b.run_id for b in node.artifacts if b.run_id}) is None for receipt_file in receipt_files):
                before_direct = {
                    cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                }
                if is_claim_staleness_eligible(node):
                    kg.upsert_node(node.model_copy(update={"status": EpistemicStatus.STALE}), actor="curator", auto_propagate=False)
                record_own_drift(
                    kg,
                    node.id,
                    DriftCause(
                        kind="receipt_drift",
                        severity="hard",
                        source_id=node.id,
                        detail="verification_receipt_changed",
                    ),
                )
                report = kg.propagate_staleness(
                    node.id, reason="verification_receipt_changed", actor="curator", severity="hard"
                )
                after_direct = {
                    cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                }
                newly_direct = after_direct - before_direct
                if node.id in newly_direct:
                    stale_flagged.append(node.id)
                for cid in report.directly_affected:
                    if cid in newly_direct:
                        stale_flagged.append(cid)
                obs_state = load_observation_state(root)

        # 2. Discover runs, receipts, figures, and tracked Lab Notes
        all_runs = _discover_workspace_runs(root)
        curatable_runs = [r for r in all_runs if _is_curatable_run(r)]
        seen_run_ids = set(state.last_run_ids)
        new_runs = [r for r in curatable_runs if _run_watermark_key(r) not in seen_run_ids]

        passing_receipts = _discover_passing_receipts(root)
        seen_receipt_ids = set(state.last_receipt_ids)
        new_receipts = [r for r in passing_receipts if r.receipt_id not in seen_receipt_ids]

        observed_figures = _discover_workspace_figures(root)
        modified_figures = [
            rel
            for rel, mtime in observed_figures.items()
            if rel not in state.last_figure_mtimes
            or mtime > state.last_figure_mtimes[rel] + 1e-6
        ]

        changed_notes, observed_note_sha256 = detect_changed_lab_notes(
            root, state.last_note_sha256
        )

        # 3. Solver `logic_hash` staleness sweep (disk AST drift + RunCard logic_hash drift)
        observed_logic_hashes: dict[str, str] = dict(state.last_logic_hashes)
        flagged_logic_pairs: set[tuple[str, str]] = set()
        obs_state = load_observation_state(root)

        # 3a. Compare claim-referenced `.py` artifacts against live AST logic_hash on disk
        for node in existing_nodes:
            if node.status == EpistemicStatus.STALE:
                continue
            for art in node.artifacts:
                if not art.file or not art.file.lower().endswith(".py"):
                    continue
                valid_rel = resolve_workspace_file(root, art.file)
                if valid_rel is None:
                    continue
                live_hash = compute_python_logic_hash(root / valid_rel)
                if live_hash is None:
                    continue
                agg_hash = _aggregate_single_file_logic_hash(valid_rel, live_hash)
                prev_tracked = state.last_logic_hashes.get(valid_rel)
                observed_logic_hashes[valid_rel] = live_hash

                if not art.logic_hash:
                    continue
                drifted = (
                    bool(_SHA256_HEX_RE.match(art.logic_hash))
                    and art.logic_hash not in {live_hash, agg_hash}
                ) or (
                    prev_tracked is not None
                    and prev_tracked != live_hash
                    and art.logic_hash == prev_tracked
                )

                logic_detail = f"logic_hash_changed:{art.logic_hash[:12]}->{live_hash[:12]}"
                if (
                    drifted
                    and (art.logic_hash, live_hash) not in flagged_logic_pairs
                    and not _has_own_drift(obs_state, node.id, "logic_hash_drift", logic_detail)
                ):
                    flagged_logic_pairs.add((art.logic_hash, live_hash))
                    before_direct = {
                        cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                    }
                    logic_reports = kg.flag_logic_hash_change(
                        art.logic_hash, live_hash, actor="curator"
                    )
                    after_direct = {
                        cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                    }
                    newly_direct = after_direct - before_direct
                    for rep in logic_reports:
                        if rep.trigger_id in newly_direct:
                            stale_flagged.append(rep.trigger_id)
                        for cid in rep.directly_affected:
                            if cid in newly_direct:
                                stale_flagged.append(cid)
                    obs_state = load_observation_state(root)

        # 3b. Compare newly logged RunCards' `(source_files, logic_hash)` against existing claims
        run_file_to_hash: dict[str, str] = {}
        for run in new_runs:
            if not run.logic_hash:
                continue
            for src in run.source_files:
                norm_src = src.replace("\\", "/").lstrip("./")
                run_file_to_hash[norm_src] = run.logic_hash

        if run_file_to_hash:
            existing_nodes = kg.list_nodes()
            obs_state = load_observation_state(root)
            for node in existing_nodes:
                if node.status == EpistemicStatus.STALE:
                    continue
                for art in node.artifacts:
                    if not art.file or not art.logic_hash:
                        continue
                    norm_art = art.file.replace("\\", "/").lstrip("./")
                    new_lh = run_file_to_hash.get(norm_art)
                    logic_detail = (
                        f"logic_hash_changed:{art.logic_hash[:12]}->{new_lh[:12]}"
                        if new_lh
                        else ""
                    )
                    if (
                        new_lh
                        and art.logic_hash != new_lh
                        and (art.logic_hash, new_lh) not in flagged_logic_pairs
                        and not _has_own_drift(obs_state, node.id, "logic_hash_drift", logic_detail)
                    ):
                        flagged_logic_pairs.add((art.logic_hash, new_lh))
                        before_direct = {
                            cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                        }
                        logic_reports = kg.flag_logic_hash_change(
                            art.logic_hash, new_lh, actor="curator"
                        )
                        after_direct = {
                            cid for cid, st in kg.get_staleness_map().items() if st.level == "direct"
                        }
                        newly_direct = after_direct - before_direct
                        for rep in logic_reports:
                            if rep.trigger_id in newly_direct:
                                stale_flagged.append(rep.trigger_id)
                            for cid in rep.directly_affected:
                                if cid in newly_direct:
                                    stale_flagged.append(cid)
                        obs_state = load_observation_state(root)

        if stale_flagged:
            stale_flagged = _dedupe_ordered(stale_flagged)
            existing_nodes = kg.list_nodes()

        # 4. Slice incremental session turns & filter out chitchat
        session_turn_counts = dict(state.last_session_turn_counts)
        raw_new_turns: list[str] = []
        if session_turns is not None:
            normalized_turns = [_extract_turn_text(t) for t in session_turns]
            if session_id:
                prev_count = state.last_session_turn_counts.get(session_id, 0)
                if len(normalized_turns) == prev_count:
                    raw_new_turns = []
                elif len(normalized_turns) > prev_count:
                    raw_new_turns = normalized_turns[prev_count:]
                else:
                    # Caller supplied a pre-sliced window shorter than stored watermark.
                    raw_new_turns = normalized_turns
                session_turn_counts[session_id] = max(prev_count, len(normalized_turns))
            else:
                raw_new_turns = normalized_turns

        substantive_turns = [t for t in raw_new_turns if _is_substantive_turn(t)]

        # 5. Collect digests for Stage B
        backtracks_digest: list[dict[str, Any]] = []
        observed_backtracks_sha256: str | None = state.last_backtracks_sha256
        if bt_file.is_file():
            try:
                bt_rel_str = (
                    bt_file.resolve().relative_to(root.resolve()).as_posix()
                    if bt_file.resolve().is_relative_to(root.resolve())
                    else bt_file.name
                )
                for entry in load_backtracks(bt_file):
                    item: dict[str, Any] = {
                        "id": entry.id,
                        "title": entry.title,
                        "regime": entry.regime,
                        "reason_ruled_out": entry.reason_ruled_out,
                        "source_file": bt_rel_str,
                    }
                    if entry.hypothesis:
                        item["hypothesis"] = entry.hypothesis
                    if entry.evidence_refs:
                        item["evidence_refs"] = list(entry.evidence_refs)
                    if entry.reconsider_when:
                        item["reconsider_when"] = entry.reconsider_when
                    backtracks_digest.append(item)
                if backtracks_digest:
                    observed_backtracks_sha256 = hashlib.sha256(bt_file.read_bytes()).hexdigest()
            except Exception as exc:
                warnings.append(f"Failed to parse backtracks file {bt_file.name}: {exc}")

        backtracks_changed = bool(
            backtracks_digest
            and observed_backtracks_sha256 is not None
            and observed_backtracks_sha256 != state.last_backtracks_sha256
        )
        split_brain_notes = detect_split_brain_notes(root)
        if split_brain_notes:
            warnings.append(
                f"Detected root note/backtrack files outside lemmata/: {', '.join(split_brain_notes)}; "
                "write new incremental Lab Notes in lemmata/notes/ or ruled-out regimes in lemmata/BACKTRACKS.md."
            )
            root_note_candidates = [
                rel for rel in split_brain_notes if Path(rel).name.lower() != "backtracks.md"
            ]
            if not observed_note_sha256 and root_note_candidates:
                root_summaries = discover_split_brain_note_summaries(root)
                if root_summaries:
                    observed_note_sha256 = {s.path: s.sha256 for s in root_summaries}
                    changed_notes = [
                        s for s in root_summaries if state.last_note_sha256.get(s.path) != s.sha256
                    ]
                    if changed_notes:
                        warnings.append(
                            "Ingested root note(s) outside lemmata/notes/ as read-only fallback; "
                            "write new Lab Notes in lemmata/notes/."
                        )

        has_substantive_evidence = bool(
            changed_notes
            or backtracks_changed
            or substantive_turns
            or new_runs
            or new_receipts
            or modified_figures
        )
        skip_reason = "" if has_substantive_evidence else "no_substantive_evidence"

        graph_warnings: list[str] = []
        if existing_nodes and has_substantive_evidence:
            with contextlib.suppress(Exception):
                from lemmata_kg.organizer import audit_graph_compact

                compact = audit_graph_compact(root, max_warnings=6, include_corpus_coverage=False)
                raw_warns = compact.get("warnings")
                if isinstance(raw_warns, list):
                    graph_warnings = [str(w) for w in raw_warns if str(w).strip()]

        existing_edges = kg.list_edges()
        evidence = EvidenceBundle(
            lab_notes=changed_notes,
            turn_excerpts=substantive_turns,
            new_runs=new_runs,
            new_receipts=new_receipts,
            modified_figures=modified_figures,
            existing_claims_digest=_build_existing_claims_digest(
                existing_nodes, state, existing_edges
            ),
            backtracks_digest=backtracks_digest,
            conventions=conventions_digest,
            graph_warnings=graph_warnings,
            conventions_sha256=current_conv_sha,
        )

        return StageAResult(
            should_run_stage_b=has_substantive_evidence,
            skip_reason=skip_reason,
            evidence=evidence,
            stale_flagged=stale_flagged,
            state=state,
            observed_figure_mtimes=observed_figures,
            observed_logic_hashes=observed_logic_hashes,
            observed_note_sha256=observed_note_sha256,
            observed_backtracks_sha256=observed_backtracks_sha256,
            observed_run_ids=[_run_watermark_key(r) for r in curatable_runs],
            observed_receipt_ids=[r.receipt_id for r in passing_receipts],
            session_turn_counts=session_turn_counts,
            warnings=warnings,
        )


# ---------------------------------------------------------------------------
# Stage B — Multi-Backend Structured Extractor
# ---------------------------------------------------------------------------


def _extract_balanced_json_object(text: str) -> str | None:
    """Locate the first balanced top-level `{...}` JSON object inside free text."""
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escaped = False
        for idx in range(start, len(text)):
            ch = text[idx]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return text[start : idx + 1]
        start = text.find("{", start + 1)
    return None


_ModelT = TypeVar("_ModelT", bound=BaseModel)


def _salvage_delta_items(
    raw_list: Any,
    field_name: str,
    model_cls: type[_ModelT],
    warnings: list[str],
) -> tuple[list[_ModelT], int, int]:
    if raw_list is None:
        return [], 0, 0
    if not isinstance(raw_list, list):
        warnings.append(
            f"Dropped malformed {field_name} during CurationDelta salvage: expected list, got {type(raw_list).__name__}"
        )
        return [], 1, 1
    valid: list[_ModelT] = []
    attempted = 0
    dropped = 0
    for idx, item in enumerate(raw_list):
        attempted += 1
        try:
            valid.append(model_cls.model_validate(item))
        except ValidationError as item_exc:
            dropped += 1
            first_err = item_exc.errors()[0]["msg"] if item_exc.errors() else str(item_exc)
            warnings.append(
                f"Dropped malformed {field_name}[{idx}] during CurationDelta salvage: {first_err}"
            )
    return valid, attempted, dropped


def _hoist_inline_claim_edges(obj: dict[str, Any]) -> dict[str, Any]:
    raw_new_edges = obj.get("new_edges")
    can_merge_new_edges = raw_new_edges is None or isinstance(raw_new_edges, list)
    hoisted: list[Any] = list(raw_new_edges) if isinstance(raw_new_edges, list) else []
    hoisted_any = False
    out = dict(obj)
    for field_name in ("new_claims", "update_claims"):
        raw_claims = obj.get(field_name)
        if not isinstance(raw_claims, list):
            continue
        cleaned_claims: list[Any] = []
        field_changed = False
        for item in raw_claims:
            if isinstance(item, dict) and isinstance(item.get("edges"), list):
                claim_copy = dict(item)
                inline_edges = claim_copy.pop("edges")
                cid = str(claim_copy.get("id") or "").strip()
                if cid and can_merge_new_edges:
                    for edge in inline_edges:
                        if isinstance(edge, dict):
                            edge_copy = dict(edge)
                            has_explicit_source = any(
                                isinstance(edge_copy.get(k), str) and edge_copy[k].strip()
                                for k in _EDGE_SOURCE_KEYS
                            )
                            if not has_explicit_source:
                                for k in _EDGE_SOURCE_KEYS:
                                    edge_copy.pop(k, None)
                                edge_copy["source"] = cid
                            hoisted.append(edge_copy)
                            hoisted_any = True
                        else:
                            hoisted.append(edge)
                            hoisted_any = True
                cleaned_claims.append(claim_copy)
                field_changed = True
            else:
                cleaned_claims.append(item)
        if field_changed:
            out[field_name] = cleaned_claims
    if hoisted_any and can_merge_new_edges:
        out["new_edges"] = hoisted
    return out


def _validate_curation_delta_salvaging(obj: dict[str, Any]) -> tuple[CurationDelta, list[str]]:
    normalized = _hoist_inline_claim_edges(obj)
    try:
        return CurationDelta.model_validate(normalized), []
    except ValidationError as orig_exc:
        salvage_warnings: list[str] = []
        valid_new_claims, att_new, drop_new = _salvage_delta_items(
            normalized.get("new_claims"), "new_claims", ClaimProposalDelta, salvage_warnings
        )
        valid_update_claims, att_upd, drop_upd = _salvage_delta_items(
            normalized.get("update_claims"), "update_claims", ClaimProposalDelta, salvage_warnings
        )
        valid_new_edges, att_edge, drop_edge = _salvage_delta_items(
            normalized.get("new_edges"), "new_edges", EdgeProposalDelta, salvage_warnings
        )
        attempted = att_new + att_upd + att_edge
        dropped = drop_new + drop_upd + drop_edge

        valid_staleness: list[str] = []
        raw_stale = normalized.get("staleness_notes")
        if isinstance(raw_stale, list):
            for item in raw_stale:
                if isinstance(item, str) and item.strip():
                    valid_staleness.append(item)

        raw_skip = normalized.get("skip_reason")
        skip_reason = raw_skip if isinstance(raw_skip, str) else ""

        has_salvaged = bool(
            valid_new_claims
            or valid_update_claims
            or valid_new_edges
            or valid_staleness
            or skip_reason.strip()
        )
        if not has_salvaged or (attempted > 0 and dropped == attempted):
            raise orig_exc

        return (
            CurationDelta(
                new_claims=valid_new_claims,
                update_claims=valid_update_claims,
                new_edges=valid_new_edges,
                staleness_notes=valid_staleness,
                skip_reason=skip_reason,
            ),
            salvage_warnings,
        )


def _unwrap_candidate_delta(
    obj: Any, *, depth: int = 0
) -> tuple[CurationDelta, list[str]] | None:
    """Recursively unwrap direct JSON, Claude envelopes, or Codex JSONL events into `CurationDelta`."""
    if depth > 6:
        return None

    if isinstance(obj, CurationDelta):
        return obj, []

    if isinstance(obj, str):
        stripped = obj.strip()
        if not stripped:
            return None
        fence = _CODE_FENCE_RE.match(stripped)
        if fence:
            stripped = fence.group(1).strip()
        try:
            parsed = json.loads(stripped)
            res = _unwrap_candidate_delta(parsed, depth=depth + 1)
            if res is not None:
                return res
        except json.JSONDecodeError:
            pass
        balanced = _extract_balanced_json_object(stripped)
        if balanced and balanced != stripped:
            with contextlib.suppress(json.JSONDecodeError):
                res = _unwrap_candidate_delta(json.loads(balanced), depth=depth + 1)
                if res is not None:
                    return res
        return None

    if isinstance(obj, dict):
        if obj.get("is_error") is True or str(obj.get("status") or "").upper() == "ERROR":
            raise ValueError(
                f"Backend returned error envelope: {obj.get('result') or obj.get('error') or obj}"
            )

        # Direct CurationDelta payload (require at least one recognized CurationDelta key)
        if _DELTA_KEYS.intersection(obj.keys()):
            return _validate_curation_delta_salvaging(obj)

        # Claude / Antigravity CLI `--output-format json --json-schema` envelopes (`structured_output` first!)
        for key in ("structured_output", "result", "response", "delta", "output", "output_text"):
            if key in obj and obj[key] is not None:
                res = _unwrap_candidate_delta(obj[key], depth=depth + 1)
                if res is not None:
                    return res

        # Codex CLI `--json` event envelopes (`item.text`, `message.content`, `content`)
        item = obj.get("item")
        if isinstance(item, dict):
            for key in ("text", "content", "output"):
                if key in item and item[key] is not None:
                    res = _unwrap_candidate_delta(item[key], depth=depth + 1)
                    if res is not None:
                        return res

        message = obj.get("message")
        if isinstance(message, dict):
            for key in ("content", "text"):
                if key in message and message[key] is not None:
                    res = _unwrap_candidate_delta(message[key], depth=depth + 1)
                    if res is not None:
                        return res

        for key in ("content", "text"):
            if key in obj and obj[key] is not None:
                res = _unwrap_candidate_delta(obj[key], depth=depth + 1)
                if res is not None:
                    return res

    if isinstance(obj, list):
        for elem in reversed(obj):
            res = _unwrap_candidate_delta(elem, depth=depth + 1)
            if res is not None:
                return res

    return None


def parse_curation_delta_with_warnings(
    raw_output: str | dict[str, Any],
) -> tuple[CurationDelta, list[str]]:
    """Parse Stage-B backend output into `(CurationDelta, salvage_warnings)`."""
    if isinstance(raw_output, dict):
        unwrapped = _unwrap_candidate_delta(raw_output)
        if unwrapped is not None:
            return unwrapped
        raise ValueError("JSON object did not contain a valid CurationDelta payload")

    text = str(raw_output or "").strip()
    if not text:
        raise ValueError("Empty Stage-B output")

    # 1. Try parsing whole text (direct JSON, fenced JSON, or Claude JSON envelope)
    unwrapped = _unwrap_candidate_delta(text)
    if unwrapped is not None:
        return unwrapped

    # 2. Try newline-delimited JSONL stream (e.g., `codex exec --json`), scanning newest-first
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        for line in reversed(lines):
            if not line.startswith("{"):
                continue
            try:
                parsed_line = json.loads(line)
            except json.JSONDecodeError:
                continue
            unwrapped = _unwrap_candidate_delta(parsed_line)
            if unwrapped is not None:
                return unwrapped

    raise ValueError(f"Could not parse a valid CurationDelta from backend output: {text[:200]!r}")


def parse_curation_delta(raw_output: str | dict[str, Any]) -> CurationDelta:
    """Strictly parse and validate Stage-B backend output into a `CurationDelta`."""
    delta, _ = parse_curation_delta_with_warnings(raw_output)
    return delta


def _build_user_prompt(evidence: EvidenceBundle, *, max_turn_chars: int = 16000) -> str:
    payload = evidence.model_dump(mode="json")
    # Preserve full Lab Note excerpts while bounding raw chat turns.
    trimmed_turns: list[str] = []
    remaining = max_turn_chars
    for excerpt in payload.get("turn_excerpts", []):
        if remaining <= 0:
            break
        text = str(excerpt)
        if len(text) > remaining:
            trimmed_turns.append(text[:remaining] + "…")
            remaining = 0
        else:
            trimmed_turns.append(text)
            remaining -= len(text)
    payload["turn_excerpts"] = trimmed_turns
    return (
        "Extract incremental physics Knowledge Graph updates (CurationDelta JSON) "
        "from the following EvidenceBundle:\n\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )


_MAX_AGY_PROMPT_BYTES = 96_000
_AGY_READONLY_GUARD_SCRIPT = (
    "import json, sys\n"
    "try:\n"
    "    payload = json.loads(sys.stdin.read() or '{}')\n"
    "except Exception:\n"
    "    payload = {}\n"
    "tool_call = payload.get('toolCall') if isinstance(payload, dict) else None\n"
    "name = str(tool_call.get('name') or '') if isinstance(tool_call, dict) else ''\n"
    "if name == 'finish':\n"
    "    print(json.dumps({'decision': 'allow'}))\n"
    "else:\n"
    "    print(json.dumps({\n"
    "        'decision': 'deny',\n"
    "        'reason': 'Curator extraction is read-only; return JSON directly via finish without calling other tools.',\n"
    "    }))\n"
)


def _build_agy_readonly_hooks_json(guard_script_path: Path) -> str:
    """Build PreToolUse hook config allowing only `agy --json-schema`'s `finish` tool."""
    python_bin = sys.executable or "python3"
    if os.name == "nt":
        cmd = subprocess.list2cmdline([python_bin, str(guard_script_path)])
    else:
        cmd = f"{shlex.quote(python_bin)} {shlex.quote(str(guard_script_path))}"
    return json.dumps(
        {
            "lemmata-curator-readonly": {
                "PreToolUse": [
                    {
                        "matcher": "*",
                        "hooks": [
                            {
                                "type": "command",
                                "command": cmd,
                                "timeout": 5,
                            }
                        ],
                    }
                ]
            }
        },
        indent=2,
    )


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    suffix = "\n\n[Truncated for CLI argument size limit.]"
    budget = max(0, max_bytes - len(suffix.encode("utf-8")))
    return encoded[:budget].decode("utf-8", errors="ignore") + suffix


def _default_command_runner(
    cmd: Sequence[str],
    *,
    input: str | None = None,
    cwd: Path | None = None,
    timeout: float = 45.0,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["LEMMATA_CURATOR_ACTIVE"] = "1"
    proc = subprocess.Popen(
        list(cmd),
        stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(input=input, timeout=timeout)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            proc.communicate(timeout=2.0)
        raise
    return subprocess.CompletedProcess(list(cmd), proc.returncode, stdout=stdout, stderr=stderr)


class _BackendUnavailableError(FileNotFoundError):
    pass


def _run_claude_cli_backend(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None,
    effort: str = "medium",
    project_root: Path | None,
    command_runner: CommandRunner | None,
    timeout_seconds: float,
) -> tuple[CurationDelta, list[str]]:
    if command_runner is None and shutil.which("claude") is None:
        raise _BackendUnavailableError("claude CLI not found on PATH")
    runner = command_runner or _default_command_runner
    schema_json = json.dumps(
        CurationDelta.model_json_schema(), separators=(",", ":"), ensure_ascii=False
    )
    cmd = build_structured_json_command(
        "claude",
        schema_json=schema_json,
        model=model or "sonnet",
        effort=effort,
    )
    combined = f"{system_prompt}\n\n{user_prompt}"
    proc = runner(cmd, input=combined, cwd=project_root, timeout=timeout_seconds)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:300]
        raise RuntimeError(f"claude CLI exited with code {proc.returncode}: {err}")
    return parse_curation_delta_with_warnings(proc.stdout)


def _to_openai_strict_schema(node: Any) -> Any:
    """Convert a Pydantic JSON schema into OpenAI strict-mode JSON Schema (`codex --output-schema`)."""
    if isinstance(node, list):
        return [_to_openai_strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node

    # OpenAI strict mode disallows sibling keys alongside `$ref`.
    if "$ref" in node:
        return {"$ref": node["$ref"]}

    out: dict[str, Any] = {}
    for k, v in node.items():
        if k in {"default", "title"}:
            continue
        if k == "$defs" and isinstance(v, dict):
            out[k] = {dk: _to_openai_strict_schema(dv) for dk, dv in v.items()}
        elif k in {"anyOf", "oneOf", "allOf"} and isinstance(v, list):
            out[k] = [_to_openai_strict_schema(item) for item in v]
        elif k == "items":
            out[k] = _to_openai_strict_schema(v)
        elif k == "properties" and isinstance(v, dict):
            out[k] = {pk: _to_openai_strict_schema(pv) for pk, pv in v.items()}
        else:
            out[k] = v

    if out.get("type") == "object":
        props = out.get("properties")
        if isinstance(props, dict) and props:
            out["required"] = list(props.keys())
            out["additionalProperties"] = False
        else:
            # Free-form dicts (e.g. `regime: dict[str, Any]`) are disallowed in OpenAI strict mode;
            # encode them as a list of `{key, value}` pairs which `_normalize_regime` decodes cleanly.
            return {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "key": {"type": "string"},
                        "value": {"type": "string"},
                    },
                    "required": ["key", "value"],
                    "additionalProperties": False,
                },
            }
    return out


def _run_codex_cli_backend(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None,
    effort: str = "medium",
    project_root: Path | None,
    command_runner: CommandRunner | None,
    timeout_seconds: float,
) -> tuple[CurationDelta, list[str]]:
    if command_runner is None and shutil.which("codex") is None:
        raise _BackendUnavailableError("codex CLI not found on PATH")
    runner = command_runner or _default_command_runner
    strict_schema = _to_openai_strict_schema(CurationDelta.model_json_schema())
    schema_json = json.dumps(strict_schema, indent=2, ensure_ascii=False)
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        prefix="lemmata-curator-schema-",
        delete=False,
        encoding="utf-8",
    ) as tmp_file:
        schema_path = Path(tmp_file.name)
        tmp_file.write(schema_json)
        tmp_file.flush()
    try:
        cmd = build_structured_json_command(
            "codex",
            schema_path=schema_path,
            model=model,
            effort=effort,
        )
        combined = f"{system_prompt}\n\n{user_prompt}"
        proc = runner(cmd, input=combined, cwd=project_root, timeout=timeout_seconds)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()[:300]
            raise RuntimeError(f"codex CLI exited with code {proc.returncode}: {err}")
        return parse_curation_delta_with_warnings(proc.stdout)
    finally:
        with contextlib.suppress(OSError):
            schema_path.unlink(missing_ok=True)


def _run_agy_cli_backend(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None,
    effort: str = "medium",
    project_root: Path | None,
    command_runner: CommandRunner | None,
    timeout_seconds: float,
) -> tuple[CurationDelta, list[str]]:
    if command_runner is None and shutil.which("agy") is None:
        raise _BackendUnavailableError("agy CLI not found on PATH")
    runner = command_runner or _default_command_runner
    schema_json = json.dumps(
        CurationDelta.model_json_schema(), separators=(",", ":"), ensure_ascii=False
    )
    with tempfile.TemporaryDirectory(prefix="lemmata_curator_agy_") as tmp_dir_str:
        isolated_dir = Path(tmp_dir_str)
        (isolated_dir / ".git").mkdir()
        agents_dir = isolated_dir / ".agents"
        agents_dir.mkdir()
        guard_path = agents_dir / "readonly_guard.py"
        guard_path.write_text(_AGY_READONLY_GUARD_SCRIPT, encoding="utf-8")
        (agents_dir / "hooks.json").write_text(
            _build_agy_readonly_hooks_json(guard_path) + "\n", encoding="utf-8"
        )
        schema_path = isolated_dir / "schema.json"
        schema_path.write_text(schema_json, encoding="utf-8")

        combined = _truncate_utf8_bytes(
            f"{system_prompt}\n\n"
            "Do NOT call any tools or edit any files. Return ONLY the CurationDelta JSON object.\n\n"
            f"{user_prompt}",
            _MAX_AGY_PROMPT_BYTES,
        )
        inner_timeout = (
            max(10.0, timeout_seconds - 5.0)
            if timeout_seconds > 15.0
            else max(5.0, timeout_seconds * 0.8)
        )
        cmd = build_structured_json_command(
            "agy",
            prompt=combined,
            schema_path=schema_path,
            model=model,
            effort=effort,
            timeout_s=inner_timeout,
        )
        proc = runner(cmd, input=None, cwd=isolated_dir, timeout=timeout_seconds)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()[:300]
            raise RuntimeError(f"agy CLI exited with code {proc.returncode}: {err}")
        return parse_curation_delta_with_warnings(proc.stdout)


def _classify_backend_failure(exc: Exception) -> str | None:
    if isinstance(exc, _BackendUnavailableError):
        return None
    if isinstance(exc, subprocess.TimeoutExpired):
        return "backend_timeout"
    msg = str(exc).lower()
    if any(
        tok in msg
        for tok in (
            "deadline_exceeded",
            "timed out",
            "timeout expired",
            "request timeout",
            "read timeout",
        )
    ):
        return "backend_timeout"
    if isinstance(exc, ValidationError) or any(
        tok in msg for tok in ("could not parse", "validation error", "did not contain a valid curationdelta")
    ):
        return "backend_validation_error"
    return "backend_error"


def extract_curation_delta(
    evidence: EvidenceBundle,
    *,
    config: CuratorConfig | None = None,
    project_root: Path | None = None,
    acpira_generate: AcpiraGenerateFn | None = None,
    command_runner: CommandRunner | None = None,
    backend_override: str | None = None,
    model_override: str | None = None,
    timeout_seconds: float = 240.0,
) -> tuple[CurationDelta, str | None, list[str]]:
    """Run Stage B structured `CurationDelta` extraction using configured backend order."""
    cfg = config or CuratorConfig()
    mode = backend_override or cfg.backend
    chosen_model = model_override if model_override is not None else cfg.model
    chosen_effort = cfg.reasoning_effort
    warnings: list[str] = []

    if mode == "off":
        return CurationDelta(skip_reason="curator_backend_off"), None, warnings

    if mode == "auto":
        order = ["acpira", "claude_cli", "codex_cli", "agy_cli"]
    elif mode in {"acpira", "agy_cli", "claude_cli", "codex_cli"}:
        order = [mode]
    else:
        warnings.append(f"Unknown curator backend mode: {mode!r}")
        return CurationDelta(skip_reason=f"unknown_backend:{mode}"), None, warnings

    user_prompt = _build_user_prompt(evidence)
    deadline = time.monotonic() + max(5.0, float(timeout_seconds))
    attempted_failure_reason: str | None = None

    for backend in order:
        remaining_timeout = max(5.0, deadline - time.monotonic())
        if mode == "auto" and time.monotonic() >= deadline:
            warnings.append("Curator auto-backend budget exhausted before trying remaining backends")
            break
        if backend == "acpira":
            if acpira_generate is None:
                if mode == "acpira":
                    warnings.append("acpira backend requested but no acpira_generate callback was provided")
                continue
            try:
                raw = acpira_generate(_CURATOR_SYSTEM_PROMPT, user_prompt, chosen_model)
                delta, salvage_warns = parse_curation_delta_with_warnings(raw)
                warnings.extend(salvage_warns)
                return delta, "acpira", warnings
            except Exception as exc:
                warnings.append(f"acpira backend failed: {exc}")
                classified = _classify_backend_failure(exc)
                if classified is not None:
                    attempted_failure_reason = classified
                continue

        if backend == "claude_cli":
            try:
                delta, salvage_warns = _run_claude_cli_backend(
                    _CURATOR_SYSTEM_PROMPT,
                    user_prompt,
                    model=chosen_model,
                    effort=chosen_effort,
                    project_root=project_root,
                    command_runner=command_runner,
                    timeout_seconds=remaining_timeout,
                )
                warnings.extend(salvage_warns)
                return delta, "claude_cli", warnings
            except Exception as exc:
                warnings.append(f"claude_cli backend failed: {exc}")
                classified = _classify_backend_failure(exc)
                if classified is not None:
                    attempted_failure_reason = classified
                continue

        if backend == "codex_cli":
            try:
                delta, salvage_warns = _run_codex_cli_backend(
                    _CURATOR_SYSTEM_PROMPT,
                    user_prompt,
                    model=chosen_model,
                    effort=chosen_effort,
                    project_root=project_root,
                    command_runner=command_runner,
                    timeout_seconds=remaining_timeout,
                )
                warnings.extend(salvage_warns)
                return delta, "codex_cli", warnings
            except Exception as exc:
                warnings.append(f"codex_cli backend failed: {exc}")
                classified = _classify_backend_failure(exc)
                if classified is not None:
                    attempted_failure_reason = classified
                continue

        if backend == "agy_cli":
            try:
                delta, salvage_warns = _run_agy_cli_backend(
                    _CURATOR_SYSTEM_PROMPT,
                    user_prompt,
                    model=chosen_model,
                    effort=chosen_effort,
                    project_root=project_root,
                    command_runner=command_runner,
                    timeout_seconds=remaining_timeout,
                )
                warnings.extend(salvage_warns)
                return delta, "agy_cli", warnings
            except Exception as exc:
                warnings.append(f"agy_cli backend failed: {exc}")
                classified = _classify_backend_failure(exc)
                if classified is not None:
                    attempted_failure_reason = classified
                continue

    return (
        CurationDelta(skip_reason=attempted_failure_reason or "no_available_backend"),
        None,
        warnings,
    )


# ---------------------------------------------------------------------------
# Stage C — Deterministic Validator & Safe Applier
# ---------------------------------------------------------------------------


def _validate_artifacts_for_claim(
    project_root: Path,
    claim_id: str,
    artifacts: Sequence[ArtifactRef],
    known_run_ids: set[str],
    warnings: list[str],
) -> tuple[list[ArtifactRef], int]:
    """Validate artifact files against `project_root` and `run_id`s against known runs."""
    valid: list[ArtifactRef] = []
    stripped_count = 0

    for art in artifacts:
        art_stripped = False
        new_file = art.file
        new_line_start = art.line_start
        new_line_end = art.line_end
        new_hdf5_path = art.hdf5_path
        new_run_id = art.run_id
        new_anchor = art.anchor

        if new_file is not None:
            checked_rel = resolve_workspace_file(project_root, new_file, line_start=art.line_start, line_end=art.line_end)
            if checked_rel is None:
                warnings.append(
                    f"Stripped ungrounded artifact file '{new_file}' from claim '{claim_id}'"
                )
                new_file = None
                new_line_start = None
                new_line_end = None
                new_hdf5_path = None
                new_anchor = None
                art_stripped = True
            else:
                new_file = checked_rel

        if new_run_id is not None and new_run_id not in known_run_ids:
            warnings.append(
                f"Stripped unknown artifact run_id '{new_run_id}' from claim '{claim_id}'"
            )
            new_run_id = None
            art_stripped = True

        if art_stripped:
            stripped_count += 1

        new_role = art.role
        if not new_role and new_file is not None and is_lab_note_path(new_file):
            new_role = "lab_note"

        cleaned = art.model_copy(
            update={
                "file": new_file,
                "line_start": new_line_start,
                "line_end": new_line_end,
                "hdf5_path": new_hdf5_path,
                "run_id": new_run_id,
                "anchor": new_anchor,
                "role": new_role,
            }
        )
        # Drop completely empty ArtifactRefs after stripping hallucinated fields
        has_grounding = any(
            getattr(cleaned, fld) is not None
            for fld in ("file", "run_id", "zotero_key", "arxiv_id", "doi", "sha256")
        )
        if has_grounding:
            valid.append(cleaned)

    return _merge_artifacts([], valid), stripped_count


def _has_passing_receipt_grounding(
    proposal: ClaimProposalDelta,
    validated_artifacts: Sequence[ArtifactRef],
    *,
    root: Path,
    existing_artifacts: Sequence[ArtifactRef] = (),
) -> bool:
    artifacts = [*validated_artifacts, *existing_artifacts]
    return select_claim_receipt(root, artifacts, receipt_id=proposal.receipt_id) is not None


_STRICT_NUMERIC_STR_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


def _canonical_regime_key(key: str) -> str:
    return re.sub(r"[\s_-]+", "_", key.strip().lower())


def _parse_regime_number(val: Any) -> Decimal | float | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return Decimal(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return val
        return Decimal(str(val))
    if isinstance(val, str):
        stripped = val.strip()
        if _STRICT_NUMERIC_STR_RE.fullmatch(stripped):
            try:
                return Decimal(stripped)
            except InvalidOperation:
                return None
    return None


def _regime_values_equal(va: Any, vb: Any) -> bool:
    if isinstance(va, Mapping) and isinstance(vb, Mapping):
        ca = {_canonical_regime_key(str(k)): v for k, v in va.items()}
        cb = {_canonical_regime_key(str(k)): v for k, v in vb.items()}
        return ca.keys() == cb.keys() and all(_regime_values_equal(ca[k], cb[k]) for k in ca)
    if isinstance(va, (list, tuple)) and isinstance(vb, (list, tuple)):
        return len(va) == len(vb) and all(_regime_values_equal(x, y) for x, y in zip(va, vb, strict=True))
    if isinstance(va, bool) or isinstance(vb, bool):
        if isinstance(va, bool) and isinstance(vb, bool):
            return va is vb
        other = vb if isinstance(va, bool) else va
        flag = va if isinstance(va, bool) else vb
        return isinstance(other, str) and other.strip().lower() == str(flag).lower()
    num_a = _parse_regime_number(va)
    num_b = _parse_regime_number(vb)
    if num_a is not None or num_b is not None:
        if num_a is None or num_b is None:
            return False
        if isinstance(num_a, float) or isinstance(num_b, float):
            if isinstance(num_a, float) and isinstance(num_b, float) and math.isnan(num_a) and math.isnan(num_b):
                return True
            return bool(num_a == num_b)
        return num_a == num_b
    if va is None or vb is None:
        return va is None and vb is None
    return re.sub(r"\s+", " ", str(va).strip()).lower() == re.sub(r"\s+", " ", str(vb).strip()).lower()


def _regimes_conflict(
    regime_a: Mapping[str, Any],
    regime_b: Mapping[str, Any],
) -> bool:
    norm_a = normalize_regime_values(dict(regime_a))
    norm_b = normalize_regime_values(dict(regime_b))
    by_canon_a: dict[str, list[Any]] = {}
    for k, v in norm_a.items():
        by_canon_a.setdefault(_canonical_regime_key(k), []).append(v)
    by_canon_b: dict[str, list[Any]] = {}
    for k, v in norm_b.items():
        by_canon_b.setdefault(_canonical_regime_key(k), []).append(v)
    for canon_key in set(by_canon_a) & set(by_canon_b):
        for va in by_canon_a[canon_key]:
            for vb in by_canon_b[canon_key]:
                if not _regime_values_equal(va, vb):
                    return True
    return False


def _find_jaccard_duplicate(
    proposal: ClaimProposalDelta,
    existing_nodes: Sequence[ClaimNode],
    *,
    threshold: float = JACCARD_DEDUP_THRESHOLD,
) -> ClaimNode | None:
    prop_title = proposal.title.strip()
    prop_stmt = proposal.statement.strip()
    prop_combined = f"{prop_title} {prop_stmt}".strip()
    prop_title_tokens = _tokenize(prop_title)

    for node in existing_nodes:
        if node.status == EpistemicStatus.SUPERSEDED:
            continue
        if _regimes_conflict(proposal.regime, node.regime):
            continue
        node_title = node.title.strip()
        node_stmt = node.statement.strip()
        node_combined = f"{node_title} {node_stmt}".strip()

        title_sim = jaccard_similarity(prop_title, node_title)
        combined_sim = jaccard_similarity(prop_combined, node_combined)
        stmt_sim = (
            jaccard_similarity(prop_stmt, node_stmt)
            if (prop_stmt and node_stmt)
            else 0.0
        )

        # Guard very short titles (<3 tokens) when both statements exist and differ
        if len(prop_title_tokens) < 3 and prop_stmt and node_stmt:
            effective_sim = max(combined_sim, stmt_sim)
        else:
            effective_sim = max(title_sim, combined_sim, stmt_sim)

        if effective_sim >= threshold:
            return node
    return None


def _merge_protected_statement(
    existing_stmt: str,
    proposal: ClaimProposalDelta,
) -> tuple[str, str | None]:
    """Preserve trailing human notes/paragraphs when constructing protected-claim PR updates.

    Returns `(merged_statement, append_statement_or_none)`. When `append_statement` is
    non-None, the Knowledge PR emits `fields['append_statement']` directly so every line
    of the existing claim stays verbatim.
    """
    explicit_append = proposal.append_statement.strip()
    if explicit_append:
        return existing_stmt, explicit_append

    exist_clean = existing_stmt.strip()
    prop_clean = proposal.statement.strip()
    if not prop_clean or prop_clean == exist_clean:
        return exist_clean, None
    if not exist_clean:
        return prop_clean, None
    if exist_clean in prop_clean:
        return prop_clean, None

    # Preserve trailing paragraphs, lines, or sentences beyond char 240 that the proposal omitted.
    preserved_blocks: list[str] = []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", exist_clean) if p.strip()]
    if len(paragraphs) >= 2:
        for para in paragraphs[1:]:
            if para not in prop_clean and jaccard_similarity(para, prop_clean) < 0.65:
                preserved_blocks.append(para)
    else:
        lines = [ln.strip() for ln in exist_clean.splitlines() if ln.strip()]
        if len(lines) >= 2:
            for ln in lines[1:]:
                if ln not in prop_clean and jaccard_similarity(ln, prop_clean) < 0.65:
                    preserved_blocks.append(ln)
        elif len(exist_clean) > 240:
            offset = 0
            for sent in re.split(r"(?<=[.!?])\s+", exist_clean):
                s_clean = sent.strip()
                if (
                    offset >= 200
                    and s_clean
                    and s_clean not in prop_clean
                    and jaccard_similarity(s_clean, prop_clean) < 0.65
                ):
                    preserved_blocks.append(s_clean)
                offset += len(sent) + 1

    if preserved_blocks:
        return prop_clean + "\n\n" + "\n\n".join(preserved_blocks), None
    return prop_clean, None


def _proposal_has_new_evidence(
    existing: ClaimNode,
    proposal: ClaimProposalDelta,
    validated_artifacts: Sequence[ArtifactRef],
    effective_status: EpistemicStatus,
) -> bool:
    """Return True when a Jaccard-deduplicated proposal brings genuinely new artifacts or content."""
    existing_art_keys = {_artifact_key(a) for a in existing.artifacts}
    if any(_artifact_key(a) not in existing_art_keys for a in validated_artifacts):
        return True
    if effective_status == EpistemicStatus.ACCEPTED and existing.status != EpistemicStatus.ACCEPTED:
        return True
    if "priority" in proposal.model_fields_set and proposal.priority != existing.priority:
        return True
    if (
        proposal.priority_rationale.strip()
        and proposal.priority_rationale.strip() != existing.priority_rationale.strip()
    ):
        return True
    if "spine_order" in proposal.model_fields_set and proposal.spine_order != existing.spine_order:
        return True
    if _merge_regime_canonical(existing.regime, proposal.regime) != existing.regime:
        return True
    if any(t not in existing.tags for t in proposal.tags):
        return True
    if proposal.summary.strip() and proposal.summary.strip() != existing.summary.strip():
        return True
    if proposal.append_statement.strip() and proposal.append_statement.strip() not in existing.statement:
        return True
    prop_stmt = proposal.statement.strip()
    if prop_stmt:
        if not existing.statement.strip():
            return True
        existing_nums = set(_NUMBER_RE.findall(existing.statement))
        prop_nums = set(_NUMBER_RE.findall(prop_stmt))
        if prop_nums - existing_nums:
            return True
        if len(_tokenize(prop_stmt) - _tokenize(existing.statement)) >= 3:
            return True
    return False


def _merge_regime_canonical(
    existing_regime: Mapping[str, Any], incoming_regime: Mapping[str, Any]
) -> dict[str, Any]:
    """Merge regime dicts while reusing existing key spelling on case/separator matches."""
    merged = dict(existing_regime)
    canonical_map = {_canonical_regime_key(k): k for k in existing_regime}
    for k, v in incoming_regime.items():
        norm = _canonical_regime_key(k)
        target_key = canonical_map.get(norm, k)
        merged[target_key] = v
        canonical_map.setdefault(norm, target_key)
    return merged


def _is_curatable_run(run: RunCard) -> bool:
    """Return True for finished runs or cancelled runs that saved concrete partial evidence."""
    if run.status in {RunStatus.PLANNED, RunStatus.RUNNING}:
        return False
    if run.status == RunStatus.CANCELLED:
        return bool(run.observables or run.data_files or run.figures)
    return True


def _run_watermark_key(run: RunCard) -> str:
    """Status-qualified watermark key so a curated cancelled run does not suppress a retried SUCCESS."""
    return f"{run.run_id}:cancelled" if run.status == RunStatus.CANCELLED else run.run_id


def _norm_workspace_rel_path(root: Path, raw_path: str) -> str:
    resolved = resolve_workspace_file(root, raw_path)
    if resolved is not None:
        return resolved
    return re.sub(r"^(?:\./)+", "", raw_path.strip().replace("\\", "/"))


def _is_eligible_backfill_run(run: RunCard, claim_status: EpistemicStatus) -> bool:
    if not run.run_id:
        return False
    if claim_status == EpistemicStatus.REFUTED:
        return True
    if run.status == RunStatus.SUCCESS:
        return True
    return run.status == RunStatus.CANCELLED and bool(
        run.observables or run.data_files or run.figures
    )


def _mentions_file_token(haystack_lower: str, token_lower: str) -> bool:
    if not token_lower:
        return False
    return (
        re.search(
            rf"(?<![A-Za-z0-9_./-])(?:\./)?{re.escape(token_lower)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9_])",
            haystack_lower,
        )
        is not None
    )


def _mentions_run_id(haystack: str, run_id: str) -> bool:
    if not run_id:
        return False
    return (
        re.search(
            rf"(?<![A-Za-z0-9_.-]){re.escape(run_id)}(?![A-Za-z0-9_-]|\.[A-Za-z0-9_])",
            haystack,
        )
        is not None
    )


def _backfill_numeric_run_id(
    root: Path,
    proposal: ClaimProposalDelta,
    validated_arts: list[ArtifactRef],
    eff_evidence: EvidenceBundle | None,
    *,
    claim_kind: ClaimKind | None = None,
    claim_status: EpistemicStatus | None = None,
) -> list[ArtifactRef]:
    """Attach a unique matching run_id onto numeric claims when Stage B omitted run provenance."""
    effective_kind = claim_kind if claim_kind is not None else proposal.kind
    effective_status = claim_status if claim_status is not None else proposal.status
    if (
        effective_kind != ClaimKind.NUMERIC
        or eff_evidence is None
        or not eff_evidence.new_runs
        or any(a.run_id for a in validated_arts)
    ):
        return validated_arts
    art_files = {_norm_workspace_rel_path(root, a.file) for a in validated_arts if a.file}
    if not art_files:
        return validated_arts

    if effective_status == EpistemicStatus.REFUTED:
        candidate_pools: tuple[list[RunCard], ...] = (
            [mr for mr in eff_evidence.new_runs if mr.run_id],
        )
    else:
        success_runs = [
            mr for mr in eff_evidence.new_runs if mr.run_id and mr.status == RunStatus.SUCCESS
        ]
        cancelled_ev_runs = [
            mr
            for mr in eff_evidence.new_runs
            if mr.run_id
            and mr.status == RunStatus.CANCELLED
            and (mr.observables or mr.data_files or mr.figures)
        ]
        candidate_pools = (success_runs, cancelled_ev_runs)

    for pool in candidate_pools:
        if not pool:
            continue
        data_matches = [
            mr
            for mr in pool
            if art_files & {_norm_workspace_rel_path(root, f) for f in mr.data_files if f}
        ]
        if len(data_matches) == 1:
            return _merge_artifacts(
                validated_arts,
                [ArtifactRef(run_id=data_matches[0].run_id, role="run_provenance")],
            )
        if len(data_matches) > 1:
            return validated_arts

        src_matches = [
            mr
            for mr in pool
            if art_files & {_norm_workspace_rel_path(root, f) for f in mr.source_files if f}
        ]
        if len(src_matches) == 1:
            return _merge_artifacts(
                validated_arts,
                [ArtifactRef(run_id=src_matches[0].run_id, role="run_provenance")],
            )
        if len(src_matches) > 1:
            return validated_arts
    return validated_arts


def _backfill_missing_provenance(
    root: Path,
    proposal: ClaimProposalDelta,
    validated_arts: list[ArtifactRef],
    eff_evidence: EvidenceBundle | None,
    workspace_runs: Sequence[RunCard],
    *,
    existing_artifacts: Sequence[ArtifactRef] = (),
    claim_kind: ClaimKind | None = None,
    claim_status: EpistemicStatus | None = None,
) -> list[ArtifactRef]:
    out = list(validated_arts)
    effective_kind = claim_kind if claim_kind is not None else proposal.kind
    effective_status = claim_status if claim_status is not None else proposal.status
    existing_files = {
        (resolve_workspace_file(root, a.file) or a.file)
        for a in existing_artifacts
        if a.file
    }
    attached_files = set(existing_files) | {
        (resolve_workspace_file(root, a.file) or a.file) for a in out if a.file
    }
    existing_run_ids = {a.run_id for a in existing_artifacts if a.run_id}
    haystack = "\n".join(
        p
        for p in (
            proposal.title,
            proposal.summary,
            proposal.statement,
            proposal.append_statement,
            proposal.rationale,
        )
        if p
    )
    haystack_lower = haystack.lower()

    if not out and eff_evidence is not None:
        if len(eff_evidence.lab_notes) == 1:
            sole_note_rel = resolve_workspace_file(root, eff_evidence.lab_notes[0].path)
            if sole_note_rel is not None and sole_note_rel not in existing_files:
                note_role = "lab_note" if is_lab_note_path(sole_note_rel) else "note"
                out = _merge_artifacts(out, [ArtifactRef(file=sole_note_rel, role=note_role)])
                attached_files.add(sole_note_rel)
        elif len(eff_evidence.lab_notes) > 1 and haystack_lower:
            note_refs: list[ArtifactRef] = []
            for note in eff_evidence.lab_notes:
                note_rel = resolve_workspace_file(root, note.path)
                if note_rel is None or note_rel in existing_files:
                    continue
                note_name = Path(note.path).name.lower()
                if _mentions_file_token(haystack_lower, note_rel.lower()) or _mentions_file_token(
                    haystack_lower, note_name
                ):
                    note_role = "lab_note" if is_lab_note_path(note_rel) else "note"
                    note_refs.append(ArtifactRef(file=note_rel, role=note_role))
                    attached_files.add(note_rel)
            if note_refs:
                out = _merge_artifacts(out, note_refs)

    if not any(a.run_id for a in out) and haystack:
        pooled_runs: list[RunCard] = []
        if eff_evidence is not None:
            pooled_runs.extend(eff_evidence.new_runs)
        pooled_runs.extend(workspace_runs)
        seen_rids = set(existing_run_ids)
        run_refs: list[ArtifactRef] = []
        for run in pooled_runs:
            if not run.run_id or run.run_id in seen_rids:
                continue
            if _mentions_run_id(haystack, run.run_id):
                seen_rids.add(run.run_id)
                run_refs.append(ArtifactRef(run_id=run.run_id, role="run_provenance"))
                for src in run.source_files:
                    rel_src = resolve_workspace_file(root, src)
                    if rel_src is not None and rel_src not in attached_files:
                        run_refs.append(
                            ArtifactRef(file=rel_src, run_id=run.run_id, role="script")
                        )
                        attached_files.add(rel_src)
                        break
        if run_refs:
            out = _merge_artifacts(out, run_refs)

    if (
        not out
        and not existing_artifacts
        and effective_kind == ClaimKind.NUMERIC
        and eff_evidence is not None
        and not eff_evidence.lab_notes
        and len(eff_evidence.new_runs) == 1
    ):
        sole_run = eff_evidence.new_runs[0]
        if _is_eligible_backfill_run(sole_run, effective_status):
            fallback_refs = [ArtifactRef(run_id=sole_run.run_id, role="run_provenance")]
            for src in sole_run.source_files:
                rel_src = resolve_workspace_file(root, src)
                if rel_src is not None:
                    fallback_refs.append(
                        ArtifactRef(file=rel_src, run_id=sole_run.run_id, role="script")
                    )
                    break
            out = _merge_artifacts(out, fallback_refs)

    return out


def _apply_update_to_existing(
    kg: KnowledgeGraphEngine,
    existing: ClaimNode,
    proposal: ClaimProposalDelta,
    validated_artifacts: list[ArtifactRef],
    *,
    effective_status: EpistemicStatus,
    state: CuratorState,
    conventions_sha256: str | None,
    report: CurationReport,
    expected_hashes: dict[str, str | None],
) -> None:
    merged_kind = proposal.kind if "kind" in proposal.model_fields_set else existing.kind
    merged_status = (
        effective_status
        if "status" in proposal.model_fields_set
        else existing.status
    )
    if (
        existing.status == EpistemicStatus.ACCEPTED
        and merged_status == EpistemicStatus.DRAFT
    ):
        merged_status = EpistemicStatus.ACCEPTED

    merged_title = proposal.title.strip() or existing.title
    merged_summary = proposal.summary.strip() or existing.summary
    merged_priority = (
        proposal.priority if "priority" in proposal.model_fields_set else existing.priority
    )
    merged_priority_rationale = (
        proposal.priority_rationale.strip()
        if proposal.priority_rationale.strip()
        else existing.priority_rationale
    )
    merged_spine_order = (
        proposal.spine_order
        if "spine_order" in proposal.model_fields_set
        else existing.spine_order
    )
    merged_regime = _merge_regime_canonical(existing.regime, proposal.regime)
    merged_tags = _dedupe_ordered([*existing.tags, *proposal.tags])
    merged_artifacts = _merge_artifacts(existing.artifacts, validated_artifacts)
    merged_cluster = existing.cluster if existing.cluster is not None else proposal.cluster
    merged_conv = conventions_sha256 or existing.conventions_sha256

    protected, reason = is_claim_protected(existing, state.curator_last_semantic_sha256)
    kg._check_claim_preimage(existing.id, expected_hashes.get(existing.id) or "absent")
    if protected:
        merged_statement, append_stmt = _merge_protected_statement(existing.statement, proposal)
        fields: dict[str, Any] = {}
        if merged_title != existing.title:
            fields["title"] = merged_title
        if merged_summary != existing.summary:
            fields["summary"] = merged_summary
        if append_stmt is not None:
            if append_stmt not in existing.statement:
                fields["append_statement"] = append_stmt
        elif merged_statement != existing.statement:
            fields["statement"] = merged_statement
        if merged_kind != existing.kind:
            fields["kind"] = merged_kind.value
        if merged_status != existing.status:
            fields["status"] = merged_status.value
        if merged_priority != existing.priority:
            fields["priority"] = merged_priority.value
        if merged_priority_rationale != existing.priority_rationale:
            fields["priority_rationale"] = merged_priority_rationale
        if merged_spine_order != existing.spine_order:
            fields["spine_order"] = merged_spine_order
        if merged_regime != existing.regime:
            fields["regime"] = merged_regime
        if merged_tags != existing.tags:
            fields["tags"] = merged_tags
        if [_artifact_key(a) for a in merged_artifacts] != [
            _artifact_key(a) for a in existing.artifacts
        ]:
            fields["artifacts"] = [
                a.model_dump(mode="json", exclude_none=True) for a in merged_artifacts
            ]
        if merged_cluster != existing.cluster:
            fields["cluster"] = merged_cluster
        if merged_conv != existing.conventions_sha256:
            fields["conventions_sha256"] = merged_conv

        if not fields:
            return

        pr_rationale = (
            proposal.rationale.strip()
            or f"Background curator proposed update to protected claim '{existing.id}' ({reason})."
        )
        pr = kg.propose_refactor(
            title=f"Curator update for {existing.id}: {merged_title[:64]}",
            rationale=pr_rationale,
            operations=[
                {
                    "op": "update_node",
                    "node_id": existing.id,
                    "fields": fields,
                }
            ],
        )
        report.proposals_created.append(pr.proposal_id)
        return

    # Curator-owned, unmodified PROPOSED claim: safe in-place update preserving visual layout.
    if proposal.append_statement.strip():
        addition = proposal.append_statement.strip()
        base_stmt = existing.statement.rstrip()
        if addition not in base_stmt:
            merged_statement = f"{base_stmt}\n\n{addition}" if base_stmt else addition
        else:
            merged_statement = base_stmt
    else:
        merged_statement = proposal.statement.strip() or existing.statement

    updated_node = existing.model_copy(
        update={
            "kind": merged_kind,
            "title": merged_title,
            "summary": merged_summary,
            "statement": merged_statement,
            "status": merged_status,
            "priority": merged_priority,
            "priority_rationale": merged_priority_rationale,
            "spine_order": merged_spine_order,
            "regime": merged_regime,
            "artifacts": merged_artifacts,
            "tags": merged_tags,
            "conventions_sha256": merged_conv,
            "curated_by": "curator",
            "user_locked": False,
            # Explicitly preserve all visual layout fields
            "layout_x": existing.layout_x,
            "layout_y": existing.layout_y,
            "cluster": merged_cluster,
            "color": existing.color,
            "pinned_layout": existing.pinned_layout,
        }
    )
    if updated_node.semantic_sha256() == existing.semantic_sha256() and (
        updated_node.cluster == existing.cluster
    ):
        return

    saved = kg.upsert_node(updated_node, actor="curator", expected_markdown_sha256=expected_hashes.get(existing.id) or "absent")
    expected_hashes.update(kg._current_disk_hashes([saved.id]))
    state.curator_last_semantic_sha256[saved.id] = saved.semantic_sha256()
    report.updated_claims.append(saved.id)


def _sanitize_proposal_latex(proposal: ClaimProposalDelta) -> ClaimProposalDelta:
    """Normalize double-escaped LaTeX and stray prose escapes on a proposed claim delta."""
    sanitized_artifacts = [
        art.model_copy(
            update={
                "label": normalize_double_escaped_latex(
                    normalize_prose_escapes(art.label, single_line=True)
                )
            }
        )
        if art.label
        else art
        for art in proposal.artifacts
    ]
    return proposal.model_copy(
        update={
            "title": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.title, single_line=True)
            ),
            "summary": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.summary, single_line=True)
            ),
            "statement": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.statement)
            ),
            "append_statement": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.append_statement)
            ),
            "priority_rationale": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.priority_rationale, single_line=True)
            ),
            "rationale": normalize_double_escaped_latex(
                normalize_prose_escapes(proposal.rationale, single_line=True)
            ),
            "artifacts": sanitized_artifacts,
            "regime": {
                k: normalize_double_escaped_latex(v) if isinstance(v, str) else v
                for k, v in normalize_regime_values(proposal.regime).items()
            },
        }
    )


def _next_sibling_claim_id(base_id: str, taken_ids: set[str]) -> str:
    """Allocate a collision-free filename-safe sibling claim ID (<= 16 chars)."""
    taken_lower = {t.lower() for t in taken_ids}
    m = re.match(r"^(.*?)(\d+)$", base_id)
    if m:
        prefix, digits = m.group(1), m.group(2)
        num = int(digits) + 1
        width = len(digits)
        while True:
            num_str = f"{num:0{width}d}"
            if len(num_str) > 16:
                break
            trimmed_prefix = prefix[: max(0, 16 - len(num_str))]
            cand = f"{trimmed_prefix}{num_str}"
            if cand.lower() not in taken_lower:
                return cand
            num += 1
    for suffix in "bcdefghijklmnopqrstuvwxyz":
        cand = f"{base_id[:15]}{suffix}"
        if cand.lower() not in taken_lower:
            return cand
    counter = 2
    while True:
        suffix = f"_{counter}"
        cand = f"{base_id[: max(1, 16 - len(suffix))]}{suffix}"
        if cand.lower() not in taken_lower:
            return cand
        counter += 1


def apply_curation_delta(
    project_root: Path | str,
    delta: CurationDelta,
    *,
    engine: KnowledgeGraphEngine | None = None,
    evidence: EvidenceBundle | None = None,
    state: CuratorState | None = None,
    state_path: Path | None = None,
    backend_used: str | None = None,
    stale_flagged: list[str] | None = None,
    warnings: list[str] | None = None,
    stage_a: StageAResult | None = None,
) -> CurationReport:
    """Validate and safely apply a `CurationDelta` while enforcing all trust boundaries."""
    root = Path(project_root)
    kg = engine or KnowledgeGraphEngine(root)
    with kg.mutation_lock():
        resolved_state_path = state_path or (root / DEFAULT_STATE_REL)

        # Refresh SQLite from canonical Markdown so human edits in VS Code are always detected.
        kg.rebuild_index()

        all_warnings: list[str] = list(warnings or [])
        if state is not None:
            cur_state = state.model_copy(deep=True)
        elif stage_a is not None:
            cur_state = stage_a.state.model_copy(deep=True)
        else:
            cur_state, load_warns = load_curator_state(resolved_state_path)
            all_warnings.extend(load_warns)

        latest_state, _ = load_curator_state(resolved_state_path)
        cur_state.curator_last_semantic_sha256 = dict(latest_state.curator_last_semantic_sha256)
        cur_state._loaded_watermarks = dict(latest_state.curator_last_semantic_sha256)

        eff_evidence = evidence or (stage_a.evidence if stage_a is not None else None)
        eff_stale = list(
            stale_flagged
            if stale_flagged is not None
            else (stage_a.stale_flagged if stage_a is not None else [])
        )

        for note in delta.staleness_notes:
            if note.strip():
                all_warnings.append(f"staleness_note: {note.strip()}")

        # Gather known runs and valid passing receipts from disk + evidence bundle
        workspace_runs = _discover_workspace_runs(root)
        known_run_ids: set[str] = {r.run_id for r in workspace_runs}
        if eff_evidence is not None:
            known_run_ids.update(r.run_id for r in eff_evidence.new_runs)

        passing_receipts = _discover_passing_receipts(root)
        seen_passing_ids = {r.receipt_id for r in passing_receipts}
        if eff_evidence is not None:
            for rcpt in eff_evidence.new_receipts:
                if (
                    rcpt.receipt_id not in seen_passing_ids
                    and rcpt.has_non_vacuous_pass()
                    and rcpt.is_current(root)
                ):
                    passing_receipts.append(rcpt)
                    seen_passing_ids.add(rcpt.receipt_id)

        passing_run_ids = {r.run_id for r in passing_receipts if r.run_id}
        known_run_ids.update(passing_run_ids)

        report = CurationReport(
            skipped=False,
            skip_reason="",
            backend_used=backend_used,
            stale_flagged=eff_stale,
            warnings=all_warnings,
        )

        if (
            delta.skip_reason
            and not delta.new_claims
            and not delta.update_claims
            and not delta.new_edges
        ):
            report.skipped = True
            report.skip_reason = delta.skip_reason
            _update_and_save_state(
                cur_state,
                resolved_state_path,
                root=root,
                evidence=eff_evidence,
                stage_a=stage_a,
                workspace_runs=workspace_runs,
                passing_receipts=passing_receipts,
            )
            return report

        kg.reconcile_claims()
        expected_hashes = kg._current_disk_hashes(path.stem for path in kg.store.claims_dir.glob("*.md"))
        nodes_by_id, _, _ = kg._load_graph_snapshot()
        remapped_ids: dict[str, str] = {}
        created_in_this_pass: set[str] = set()
        colliding_raw_ids: set[str] = set()
        conv_sha = eff_evidence.conventions_sha256 if eff_evidence is not None else None

        try:
            # 1. Process new_claims
            for raw_proposal in delta.new_claims:
                proposal = _sanitize_proposal_latex(raw_proposal)
                safe_id = _sanitize_claim_id(proposal.id, proposal.title or proposal.statement)
                reassigned_collision = False
                if safe_id in created_in_this_pass and safe_id in nodes_by_id:
                    existing_same = nodes_by_id[safe_id]
                    if _find_jaccard_duplicate(proposal, [existing_same]) is None:
                        new_id = _next_sibling_claim_id(safe_id, set(nodes_by_id.keys()))
                        report.warnings.append(
                            f"Reassigned colliding in-pass claim ID '{safe_id}' -> '{new_id}' "
                            "to preserve distinct finding"
                        )
                        colliding_raw_ids.add(proposal.id)
                        safe_id = new_id
                        reassigned_collision = True
                if not reassigned_collision:
                    remapped_ids.setdefault(proposal.id, safe_id)

                validated_arts, stripped = _validate_artifacts_for_claim(
                    root, safe_id, proposal.artifacts, known_run_ids, report.warnings
                )
                report.stripped_artifacts += stripped

                effective_status = proposal.status
                if effective_status == EpistemicStatus.ACCEPTED:
                    effective_status = EpistemicStatus.DRAFT
                    if proposal.kind == ClaimKind.QUESTION:
                        report.warnings.append(
                            f"Downgraded question '{safe_id}' from accepted to draft: questions cannot be accepted"
                        )
                    else:
                        report.warnings.append(
                            f"Downgraded claim '{safe_id}' from accepted to draft: only the researcher accepts claims"
                        )

                existing_for_new = nodes_by_id.get(safe_id)
                resolved_new_kind = (
                    proposal.kind
                    if ("kind" in proposal.model_fields_set or existing_for_new is None)
                    else existing_for_new.kind
                )
                resolved_new_status = (
                    effective_status
                    if ("status" in proposal.model_fields_set or existing_for_new is None)
                    else existing_for_new.status
                )
                validated_arts = _backfill_missing_provenance(
                    root,
                    proposal,
                    validated_arts,
                    eff_evidence,
                    workspace_runs,
                    existing_artifacts=existing_for_new.artifacts if existing_for_new is not None else (),
                    claim_kind=resolved_new_kind,
                    claim_status=resolved_new_status,
                )
                selected = select_claim_receipt(root, validated_arts, receipt_id=proposal.receipt_id)
                if selected is not None:
                    promoted_rel = promote_receipt_to_tracked(root, selected)
                    validated_arts = [
                        a
                        for a in validated_arts
                        if not (
                            a.file
                            and is_receipt_artifact_path(a.file)
                            and Path(a.file).stem == selected.receipt_id
                        )
                    ]
                    validated_arts = _merge_artifacts(
                        validated_arts,
                        [
                            ArtifactRef(
                                file=promoted_rel,
                                run_id=selected.run_id,
                                role="verification_receipt",
                            )
                        ],
                    )
                validated_arts = _backfill_numeric_run_id(
                    root,
                    proposal,
                    validated_arts,
                    eff_evidence,
                    claim_kind=resolved_new_kind,
                    claim_status=resolved_new_status,
                )

                if safe_id in nodes_by_id:
                    _apply_update_to_existing(
                        kg,
                        nodes_by_id[safe_id],
                        proposal,
                        validated_arts,
                        effective_status=effective_status,
                        state=cur_state,
                        conventions_sha256=conv_sha,
                        report=report,
                        expected_hashes=expected_hashes,
                    )
                    refreshed = kg.get_node(safe_id)
                    if refreshed is not None:
                        nodes_by_id[safe_id] = refreshed
                    continue

                # Jaccard deduplication against existing + newly created claims
                dup = _find_jaccard_duplicate(proposal, list(nodes_by_id.values()))
                if dup is not None:
                    if proposal.id not in colliding_raw_ids:
                        remapped_ids[proposal.id] = dup.id
                    remapped_ids[safe_id] = dup.id
                    dup_effective_status = effective_status

                    if _proposal_has_new_evidence(dup, proposal, validated_arts, dup_effective_status):
                        _apply_update_to_existing(
                            kg,
                            dup,
                            proposal,
                            validated_arts,
                            effective_status=dup_effective_status,
                            state=cur_state,
                            conventions_sha256=conv_sha,
                            report=report,
                            expected_hashes=expected_hashes,
                        )
                        refreshed = kg.get_node(dup.id)
                        if refreshed is not None:
                            nodes_by_id[dup.id] = refreshed
                        report.warnings.append(
                            f"Deduplicated new claim '{safe_id}' into '{dup.id}' "
                            f"(Jaccard >= {JACCARD_DEDUP_THRESHOLD:.2f}) and routed new evidence through update path"
                        )
                    else:
                        report.warnings.append(
                            f"Deduplicated new claim '{safe_id}' (Jaccard >= {JACCARD_DEDUP_THRESHOLD:.2f} with '{dup.id}')"
                        )
                    continue

                title = proposal.title.strip() or (
                    proposal.statement.strip().splitlines()[0][:80]
                    if proposal.statement.strip()
                    else safe_id
                )
                new_node = ClaimNode(
                    id=safe_id,
                    kind=proposal.kind,
                    title=title,
                    summary=proposal.summary.strip(),
                    statement=proposal.statement.strip(),
                    status=effective_status,
                    priority=proposal.priority,
                    priority_rationale=proposal.priority_rationale.strip(),
                    spine_order=proposal.spine_order,
                    regime=dict(proposal.regime),
                    artifacts=validated_arts,
                    tags=_dedupe_ordered(proposal.tags),
                    conventions_sha256=conv_sha,
                    curated_by="curator",
                    user_locked=False,
                    cluster=proposal.cluster,
                )
                saved = kg.upsert_node(new_node, actor="curator", expected_markdown_sha256="absent")
                expected_hashes.update(kg._current_disk_hashes([saved.id]))
                cur_state.curator_last_semantic_sha256[saved.id] = saved.semantic_sha256()
                nodes_by_id[saved.id] = saved
                created_in_this_pass.add(saved.id)
                report.created_claims.append(saved.id)

            # 2. Process update_claims (enforcing Sacred Human-Edit & Trust Boundary!)
            for raw_proposal in delta.update_claims:
                proposal = _sanitize_proposal_latex(raw_proposal)
                if proposal.id in colliding_raw_ids:
                    report.warnings.append(
                        f"Ambiguous update_claims reference to colliding in-pass ID '{proposal.id}'; "
                        f"resolved to '{remapped_ids.get(proposal.id, proposal.id)}'"
                    )
                target_id = remapped_ids.get(proposal.id, proposal.id)
                existing = nodes_by_id.get(target_id)
                if existing is None:
                    report.warnings.append(
                        f"Skipped update_claims entry for unknown claim '{proposal.id}'"
                    )
                    continue

                validated_arts, stripped = _validate_artifacts_for_claim(
                    root, existing.id, proposal.artifacts, known_run_ids, report.warnings
                )
                report.stripped_artifacts += stripped
                effective_status = proposal.status
                if effective_status == EpistemicStatus.ACCEPTED:
                    effective_status = EpistemicStatus.DRAFT
                    if (
                        proposal.kind if "kind" in proposal.model_fields_set else existing.kind
                    ) == ClaimKind.QUESTION:
                        report.warnings.append(
                            f"Downgraded update to question '{existing.id}' from accepted to draft: questions cannot be accepted"
                        )
                    else:
                        report.warnings.append(
                            f"Downgraded update to claim '{existing.id}' from accepted to draft: only the researcher accepts claims"
                        )

                resolved_upd_kind = (
                    proposal.kind if "kind" in proposal.model_fields_set else existing.kind
                )
                resolved_upd_status = (
                    effective_status
                    if "status" in proposal.model_fields_set
                    else existing.status
                )
                is_substantive_content_edit = bool(
                    proposal.append_statement.strip()
                    or (
                        proposal.statement.strip()
                        and proposal.statement.strip() != existing.statement.strip()
                    )
                    or (
                        proposal.summary.strip()
                        and proposal.summary.strip() != existing.summary.strip()
                    )
                )
                is_retirement_edit = (
                    proposal.priority == ClaimPriority.ARCHIVED
                    or resolved_upd_status
                    in {
                        EpistemicStatus.SUPERSEDED,
                        EpistemicStatus.REFUTED,
                        EpistemicStatus.QUARANTINED,
                    }
                )
                if is_substantive_content_edit and not is_retirement_edit:
                    validated_arts = _backfill_missing_provenance(
                        root,
                        proposal,
                        validated_arts,
                        eff_evidence,
                        workspace_runs,
                        existing_artifacts=existing.artifacts,
                        claim_kind=resolved_upd_kind,
                        claim_status=resolved_upd_status,
                    )
                selected = select_claim_receipt(root, validated_arts, receipt_id=proposal.receipt_id)
                if selected is not None:
                    promoted_rel = promote_receipt_to_tracked(root, selected)
                    validated_arts = [
                        a
                        for a in validated_arts
                        if not (
                            a.file
                            and is_receipt_artifact_path(a.file)
                            and Path(a.file).stem == selected.receipt_id
                        )
                    ]
                    validated_arts = _merge_artifacts(
                        validated_arts,
                        [
                            ArtifactRef(
                                file=promoted_rel,
                                run_id=selected.run_id,
                                role="verification_receipt",
                            )
                        ],
                    )
                validated_arts = _backfill_numeric_run_id(
                    root,
                    proposal,
                    validated_arts,
                    eff_evidence,
                    claim_kind=resolved_upd_kind,
                    claim_status=resolved_upd_status,
                )

                _apply_update_to_existing(
                    kg,
                    existing,
                    proposal,
                    validated_arts,
                    effective_status=effective_status,
                    state=cur_state,
                    conventions_sha256=conv_sha,
                    report=report,
                    expected_hashes=expected_hashes,
                )
                refreshed = kg.get_node(existing.id)
                if refreshed is not None:
                    nodes_by_id[existing.id] = refreshed

            _backward_cluster_kinds = frozenset(
                {
                    EdgeKind.DEPENDS_ON,
                    EdgeKind.DERIVED_FROM,
                    EdgeKind.ASSUMES,
                    EdgeKind.VALID_IN,
                    EdgeKind.SUPERSEDES,
                }
            )
            _forward_cluster_kinds = frozenset({EdgeKind.SUPPORTS, EdgeKind.REFUTES})

            def _cluster_edge_endpoints(src_id: str, tgt_id: str, kind: EdgeKind) -> tuple[str, str] | None:
                n_src = nodes_by_id.get(src_id)
                n_tgt = nodes_by_id.get(tgt_id)
                sec_src = section_slug_for_node(n_src) if n_src is not None else None
                sec_tgt = section_slug_for_node(n_tgt) if n_tgt is not None else None
                if sec_src is None or sec_tgt is None or sec_src[0] == sec_tgt[0]:
                    return None
                if kind in _backward_cluster_kinds:
                    return (sec_tgt[0], sec_src[0])
                if kind in _forward_cluster_kinds:
                    return (sec_src[0], sec_tgt[0])
                return None

            def _cluster_reachable(start: str, goal: str, adj: Mapping[str, set[str]]) -> bool:
                stack = [start]
                visited: set[str] = set()
                while stack:
                    cur = stack.pop()
                    if cur == goal:
                        return True
                    if cur in visited:
                        continue
                    visited.add(cur)
                    stack.extend(adj.get(cur, ()))
                return False

            def _rebuild_cluster_adj(keys: set[tuple[str, str, EdgeKind]]) -> dict[str, set[str]]:
                adj: dict[str, set[str]] = {}
                for esrc, etgt, ekind in keys:
                    pair = _cluster_edge_endpoints(esrc, etgt, ekind)
                    if pair is not None:
                        adj.setdefault(pair[0], set()).add(pair[1])
                return adj

            existing_edge_keys: set[tuple[str, str, EdgeKind]] = {
                (e.source, e.target, e.kind) for e in kg.list_edges()
            }
            live_edge_keys: set[tuple[str, str, EdgeKind]] = set(existing_edge_keys)
            pending_protected_removals: set[tuple[str, str, EdgeKind]] = set()
            cluster_adj = _rebuild_cluster_adj(live_edge_keys)
            created_or_updated = set(report.created_claims) | set(report.updated_claims)
            protected_edge_ops: dict[str, list[dict[str, Any]]] = {}
            superseded_targets: set[str] = set()
            ordered_edges = [
                *(ep for ep in delta.new_edges if ep.remove),
                *(ep for ep in delta.new_edges if not ep.remove),
            ]
            for edge_prop in ordered_edges:
                if edge_prop.source in colliding_raw_ids or edge_prop.target in colliding_raw_ids:
                    report.warnings.append(
                        f"Ambiguous edge reference involving colliding in-pass ID "
                        f"({edge_prop.source} -[{edge_prop.kind.value}]-> {edge_prop.target}); "
                        f"resolved to {remapped_ids.get(edge_prop.source, edge_prop.source)} -> "
                        f"{remapped_ids.get(edge_prop.target, edge_prop.target)}"
                    )
                src = remapped_ids.get(edge_prop.source, edge_prop.source)
                tgt = remapped_ids.get(edge_prop.target, edge_prop.target)
                if src == tgt:
                    report.warnings.append(f"Skipped self-loop edge on claim '{src}'")
                    continue
                if src not in nodes_by_id or tgt not in nodes_by_id:
                    report.warnings.append(
                        f"Skipped edge {src} -[{edge_prop.kind.value}]-> {tgt}: missing endpoint"
                    )
                    continue
                edge_key = (src, tgt, edge_prop.kind)
                if edge_prop.remove:
                    if edge_key not in existing_edge_keys or edge_key in pending_protected_removals:
                        continue
                    if src not in created_or_updated:
                        is_prot, _ = is_claim_protected(
                            nodes_by_id[src], cur_state.curator_last_semantic_sha256
                        )
                        if is_prot:
                            protected_edge_ops.setdefault(src, []).append(
                                {
                                    "op": "remove_edge",
                                    "source": src,
                                    "target": tgt,
                                    "kind": edge_prop.kind.value,
                                }
                            )
                            pending_protected_removals.add(edge_key)
                            continue
                    try:
                        kg.remove_edge(
                            src,
                            tgt,
                            edge_prop.kind,
                            actor="curator",
                            expected_markdown_sha256=expected_hashes.get(src) or "absent",
                        )
                    except KeyError as exc:
                        report.warnings.append(
                            f"Skipped remove_edge {src} -[{edge_prop.kind.value}]-> {tgt}: {exc}"
                        )
                        continue
                    expected_hashes.update(kg._current_disk_hashes([src]))
                    existing_edge_keys.discard(edge_key)
                    live_edge_keys.discard(edge_key)
                    cluster_adj = _rebuild_cluster_adj(live_edge_keys)
                    report.removed_edges += 1
                    continue

                if edge_key in existing_edge_keys and edge_key not in pending_protected_removals:
                    continue
                c_pair = _cluster_edge_endpoints(src, tgt, edge_prop.kind)
                if c_pair is not None and _cluster_reachable(c_pair[1], c_pair[0], cluster_adj):
                    report.warnings.append(
                        f"Skipped edge {src} -[{edge_prop.kind.value}]-> {tgt}: "
                        f"would create inter-section cycle between clusters '{c_pair[0]}' and '{c_pair[1]}'"
                    )
                    continue
                clean_edge_note = normalize_double_escaped_latex(
                    normalize_prose_escapes(edge_prop.note, single_line=True)
                )
                if src not in created_or_updated:
                    is_prot, _ = is_claim_protected(
                        nodes_by_id[src], cur_state.curator_last_semantic_sha256
                    )
                    if is_prot:
                        protected_edge_ops.setdefault(src, []).append(
                            {
                                "op": "add_edge",
                                "source": src,
                                "target": tgt,
                                "kind": edge_prop.kind.value,
                                "valence": float(edge_prop.valence),
                                "note": clean_edge_note,
                            }
                        )
                        existing_edge_keys.add(edge_key)
                        live_edge_keys.add(edge_key)
                        if c_pair is not None:
                            cluster_adj.setdefault(c_pair[0], set()).add(c_pair[1])
                        continue
                edge = KnowledgeEdge(
                    source=src,
                    target=tgt,
                    kind=edge_prop.kind,
                    valence=float(edge_prop.valence),
                    note=clean_edge_note,
                )
                try:
                    kg.add_edge(
                        edge,
                        actor="curator",
                        expected_markdown_sha256=expected_hashes.get(src) or "absent",
                    )
                except KeyError as exc:
                    report.warnings.append(
                        f"Skipped add_edge {src} -[{edge_prop.kind.value}]-> {tgt}: {exc}"
                    )
                    continue
                expected_hashes.update(kg._current_disk_hashes([src]))
                existing_edge_keys.add(edge_key)
                live_edge_keys.add(edge_key)
                if c_pair is not None:
                    cluster_adj.setdefault(c_pair[0], set()).add(c_pair[1])
                report.created_edges += 1
                if edge_prop.kind == EdgeKind.SUPERSEDES:
                    superseded_targets.add(tgt)

            # Auto-retire unprotected targets superseded by a newly added `supersedes` edge
            for tgt_id in sorted(superseded_targets):
                tgt_node = nodes_by_id.get(tgt_id)
                if tgt_node is None or tgt_node.status in {
                    EpistemicStatus.SUPERSEDED,
                    EpistemicStatus.REFUTED,
                    EpistemicStatus.QUARANTINED,
                }:
                    continue
                is_prot, _ = is_claim_protected(tgt_node, cur_state.curator_last_semantic_sha256)
                if is_prot:
                    protected_edge_ops.setdefault(tgt_id, []).append(
                        {
                            "op": "update_node",
                            "node_id": tgt_id,
                            "fields": {
                                "status": EpistemicStatus.SUPERSEDED.value,
                                "priority": ClaimPriority.ARCHIVED.value,
                            },
                        }
                    )
                    continue
                retired = tgt_node.model_copy(
                    update={
                        "status": EpistemicStatus.SUPERSEDED,
                        "priority": ClaimPriority.ARCHIVED,
                        "curated_by": "curator",
                    }
                )
                saved_retired = kg.upsert_node(
                    retired,
                    actor="curator",
                    expected_markdown_sha256=expected_hashes.get(tgt_id) or "absent",
                )
                expected_hashes.update(kg._current_disk_hashes([tgt_id]))
                cur_state.curator_last_semantic_sha256[tgt_id] = saved_retired.semantic_sha256()
                nodes_by_id[tgt_id] = saved_retired
                if tgt_id not in report.updated_claims:
                    report.updated_claims.append(tgt_id)

            for prot_src, ops in protected_edge_ops.items():
                pr = kg.propose_refactor(
                    title=f"Curator proposed graph update for protected claim {prot_src}",
                    rationale=(
                        f"Background curator proposed edge or status updates touching protected claim '{prot_src}'."
                    ),
                    operations=ops,
                )
                report.proposals_created.append(pr.proposal_id)
        except Exception:
            written_ids = set(report.created_claims) | set(report.updated_claims)
            written_watermarks = {
                cid: cur_state.curator_last_semantic_sha256[cid]
                for cid in written_ids
                if cid in cur_state.curator_last_semantic_sha256
            }
            if written_watermarks:
                with contextlib.suppress(Exception):
                    update_curator_watermarks(
                        root,
                        updates=written_watermarks,
                        create_if_missing=True,
                        state_path=resolved_state_path,
                    )
            raise

        # 4. Persist updated CuratorState atomically
        _update_and_save_state(
            cur_state,
            resolved_state_path,
            root=root,
            evidence=eff_evidence,
            stage_a=stage_a,
            workspace_runs=workspace_runs,
            passing_receipts=passing_receipts,
        )
        return report


def _update_and_save_state(
    state: CuratorState,
    state_path: Path,
    *,
    root: Path,
    evidence: EvidenceBundle | None,
    stage_a: StageAResult | None,
    workspace_runs: Sequence[RunCard],
    passing_receipts: Sequence[VerificationReceipt],
) -> None:
    if stage_a is not None:
        state.last_session_turn_counts.update(stage_a.session_turn_counts)
        state.last_figure_mtimes.update(stage_a.observed_figure_mtimes)
        state.last_logic_hashes.update(stage_a.observed_logic_hashes)
        state.last_note_sha256 = dict(stage_a.observed_note_sha256)
        if stage_a.observed_backtracks_sha256 is not None:
            state.last_backtracks_sha256 = stage_a.observed_backtracks_sha256
        state.last_run_ids = _dedupe_ordered([*state.last_run_ids, *stage_a.observed_run_ids])
        state.last_receipt_ids = _dedupe_ordered(
            [*state.last_receipt_ids, *stage_a.observed_receipt_ids]
        )
    else:
        curatable_runs = [r for r in workspace_runs if _is_curatable_run(r)]
        state.last_run_ids = _dedupe_ordered(
            [*state.last_run_ids, *(_run_watermark_key(r) for r in curatable_runs)]
        )
        state.last_receipt_ids = _dedupe_ordered(
            [*state.last_receipt_ids, *(r.receipt_id for r in passing_receipts)]
        )
        state.last_figure_mtimes.update(_discover_workspace_figures(root))
        state.last_note_sha256 = {n.path: n.sha256 for n in discover_lab_notes(root)}
        bt_path = root / load_lemmata_config(workspace_config_path(root)).paths.backtracks_file
        if bt_path.is_file():
            with contextlib.suppress(Exception):
                if load_backtracks(bt_path):
                    state.last_backtracks_sha256 = hashlib.sha256(bt_path.read_bytes()).hexdigest()

    if evidence is not None and evidence.conventions_sha256 is not None:
        state.last_conventions_sha256 = evidence.conventions_sha256
    state.last_curated_at = _utc_now_iso()
    save_curator_state(state, state_path)


# ---------------------------------------------------------------------------
# High-Level Orchestrator Class
# ---------------------------------------------------------------------------


class BackgroundKnowledgeCurator:
    """Automatic Background Knowledge Curator combining Stage A, Stage B, and Stage C."""

    def __init__(
        self,
        project_root: Path | str,
        *,
        config: CuratorConfig | None = None,
        engine: KnowledgeGraphEngine | None = None,
        acpira_generate: AcpiraGenerateFn | None = None,
        command_runner: CommandRunner | None = None,
        state_rel: str = DEFAULT_STATE_REL,
        timeout_seconds: float = 240.0,
    ) -> None:
        self.project_root = Path(project_root)
        self.config = (
            config
            if config is not None
            else load_lemmata_config(workspace_config_path(self.project_root)).curator
        )
        self.engine = engine or KnowledgeGraphEngine(self.project_root)
        self.acpira_generate = acpira_generate
        self.command_runner = command_runner
        self.state_path = self.project_root / state_rel
        self.timeout_seconds = timeout_seconds

    def load_state(self) -> CuratorState:
        state, _ = load_curator_state(self.state_path)
        return state

    def save_state(self, state: CuratorState) -> Path:
        return save_curator_state(state, self.state_path)

    def run_stage_a(
        self,
        *,
        session_turns: Sequence[str | dict[str, Any]] | None = None,
        session_id: str | None = None,
    ) -> StageAResult:
        return run_stage_a(
            self.project_root,
            engine=self.engine,
            state_path=self.state_path,
            session_turns=session_turns,
            session_id=session_id,
        )

    def extract_curation_delta(
        self,
        evidence: EvidenceBundle,
        *,
        backend: str | None = None,
        model: str | None = None,
    ) -> tuple[CurationDelta, str | None, list[str]]:
        return extract_curation_delta(
            evidence,
            config=self.config,
            project_root=self.project_root,
            acpira_generate=self.acpira_generate,
            command_runner=self.command_runner,
            backend_override=backend,
            model_override=model,
            timeout_seconds=self.timeout_seconds,
        )

    def apply_curation_delta(
        self,
        delta: CurationDelta,
        *,
        evidence: EvidenceBundle | None = None,
        state: CuratorState | None = None,
        backend_used: str | None = None,
        stale_flagged: list[str] | None = None,
        warnings: list[str] | None = None,
        stage_a: StageAResult | None = None,
    ) -> CurationReport:
        return apply_curation_delta(
            self.project_root,
            delta,
            engine=self.engine,
            evidence=evidence,
            state=state,
            state_path=self.state_path,
            backend_used=backend_used,
            stale_flagged=stale_flagged,
            warnings=warnings,
            stage_a=stage_a,
        )

    def curate(
        self,
        *,
        session_turns: Sequence[str | dict[str, Any]] | None = None,
        session_id: str | None = None,
        force: bool = False,
    ) -> CurationReport:
        """Execute full two-stage curation: zero-token Stage A -> Stage B -> safe Stage C."""
        stage_a = self.run_stage_a(session_turns=session_turns, session_id=session_id)

        if not stage_a.should_run_stage_b and not force:
            # Persist updated watermarks (e.g. conventions hash & session turn count) with 0 LLM calls.
            next_state = stage_a.state.model_copy(deep=True)
            next_state.last_session_turn_counts.update(stage_a.session_turn_counts)
            next_state.last_figure_mtimes.update(stage_a.observed_figure_mtimes)
            next_state.last_logic_hashes.update(stage_a.observed_logic_hashes)
            next_state.last_note_sha256 = dict(stage_a.observed_note_sha256)
            if stage_a.observed_backtracks_sha256 is not None:
                next_state.last_backtracks_sha256 = stage_a.observed_backtracks_sha256
            if stage_a.evidence.conventions_sha256 is not None:
                next_state.last_conventions_sha256 = stage_a.evidence.conventions_sha256
            save_curator_state(next_state, self.state_path)
            return CurationReport(
                skipped=True,
                skip_reason=stage_a.skip_reason or "no_substantive_evidence",
                backend_used=None,
                stale_flagged=stage_a.stale_flagged,
                warnings=stage_a.warnings,
            )

        if self.config.backend == "off":
            next_state = stage_a.state.model_copy(deep=True)
            next_state.last_session_turn_counts.update(stage_a.session_turn_counts)
            if stage_a.evidence.conventions_sha256 is not None:
                next_state.last_conventions_sha256 = stage_a.evidence.conventions_sha256
            save_curator_state(next_state, self.state_path)
            return CurationReport(
                skipped=True,
                skip_reason="curator_backend_off",
                backend_used=None,
                stale_flagged=stage_a.stale_flagged,
                warnings=stage_a.warnings,
            )

        delta, backend_used, stage_b_warnings = self.extract_curation_delta(
            stage_a.evidence
        )
        combined_warnings = [*stage_a.warnings, *stage_b_warnings]

        if backend_used is None:
            # Do NOT advance run/receipt/figure watermarks when Stage B failed to reach a backend,
            # so a subsequent retry can still curate the pending evidence!
            next_state = stage_a.state.model_copy(deep=True)
            if stage_a.evidence.conventions_sha256 is not None:
                next_state.last_conventions_sha256 = stage_a.evidence.conventions_sha256
            save_curator_state(next_state, self.state_path)
            return CurationReport(
                skipped=True,
                skip_reason=delta.skip_reason or "no_available_backend",
                backend_used=None,
                stale_flagged=stage_a.stale_flagged,
                warnings=combined_warnings,
            )

        return self.apply_curation_delta(
            delta,
            evidence=stage_a.evidence,
            state=stage_a.state,
            backend_used=backend_used,
            stale_flagged=stage_a.stale_flagged,
            warnings=combined_warnings,
            stage_a=stage_a,
        )
