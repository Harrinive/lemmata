"""Living Logical Knowledge Graph engine (`lemmata-kg`).

Architecture:
- Canonical Git-tracked truth: `knowledge/claims/*.md`.
- Local append-only hash-chained event log: `.research/events.jsonl` (gitignored).
- Disposable local cache: `.research/kg.sqlite` (SQLite WAL), strictly rebuilt from Markdown.
- Visual-edit isolation (`forest` pattern): layout/cluster/color/pin edits never alter
  `semantic_sha256()` and trigger zero staleness.
- Incremental staleness & refutation blast radius (`seshat` + `claimgraph` pattern):
  cycle-safe BFS over downstream dependency/support/visualization edges, surfacing
  affected manuscript files and bottleneck assumptions.
- Clutter slicing (`lean-atlas` pattern): `slice_cone()` extracts the minimal dependency
  cone for a single claim or paper figure without graph hairballs.
- Reviewable Knowledge PRs: `propose_refactor()` renders a unified diff previewing
  merge/split/supersede/recluster refactors without mutating canonical files until
  `apply_proposal()` is explicitly invoked.
"""

from __future__ import annotations

import contextlib
import copy
import difflib
import hashlib
import json
import os
import re
import sqlite3
import threading
import uuid
from collections import deque
from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from lemmata_core.config import DEFAULT_CURATOR_STATE_REL, DEFAULT_EVENTS_REL
from lemmata_core.models import (
    VISUAL_LAYOUT_FIELDS,
    ArtifactRef,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    GraphChangeEntry,
    KnowledgeEdge,
    KnowledgePRProposal,
    StalenessReport,
    parse_card_template,
)
from lemmata_core.paths import file_lock
from pydantic import BaseModel, Field, ValidationError

from lemmata_kg.markdown_store import (
    ChainVerificationResult,
    MarkdownClaimStore,
    _atomic_write_text,
    parse_claim_markdown,
    render_claim_markdown,
    validate_claim_id,
)

_UNSET: Any = object()

_MAX_CHANGE_HISTORY_ENTRIES = 100
_RESEARCHER_ACTORS: frozenset[str] = frozenset({"researcher", "human", "user"})
_RESEARCHER_DELTA_ACTIONS: frozenset[str] = frozenset(
    {
        "delete_claim",
        "remove_edge",
        "mark_stale",
        "set_role",
        "move_section",
        "rename_section",
        "apply_proposal",
        "revert_change",
        "create_claim",
        "update_claim",
        "add_edge",
    }
)


def _classify_actor_kind(actor: str) -> Literal["agent", "researcher"]:
    return "researcher" if actor.strip().lower() in _RESEARCHER_ACTORS else "agent"


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

_MANUSCRIPT_SUFFIXES = frozenset({".tex", ".ltx", ".bib", ".sty", ".cls"})
_MANUSCRIPT_DIRS = ("paper/", "manuscript/", "manuscripts/", "figs/", "figures/")

# Edges where `source` relies on `target`, so staleness flows `target -> source`.
_REVERSE_PROPAGATION_EDGES = frozenset(
    {
        EdgeKind.DEPENDS_ON,
        EdgeKind.ASSUMES,
        EdgeKind.DERIVED_FROM,
        EdgeKind.VALID_IN,
    }
)


class BottleneckAssumption(BaseModel):
    """An assumption or foundational claim ranked by transitive downstream blast radius."""

    claim_id: str
    title: str
    kind: ClaimKind
    status: EpistemicStatus
    downstream_count: int
    downstream_ids: list[str] = Field(default_factory=list)


class RefutationReport(StalenessReport):
    """Blast-radius report extending `StalenessReport` with bottleneck assumption ranking."""

    refuted_id: str
    bottleneck_assumptions: list[BottleneckAssumption] = Field(default_factory=list)


class ConeSlice(BaseModel):
    """Minimal clutter-sliced dependency subgraph for a single target claim or figure."""

    target_id: str
    include_evidence: bool = True
    nodes: list[ClaimNode] = Field(default_factory=list)
    edges: list[KnowledgeEdge] = Field(default_factory=list)
    bottleneck_assumptions: list[BottleneckAssumption] = Field(default_factory=list)


def _coerce_artifact_ref(raw: Any) -> ArtifactRef:
    """Coerce an `ArtifactRef`, string path, or alias dict (`path` -> `file`) into `ArtifactRef`."""
    if isinstance(raw, ArtifactRef):
        return raw
    if isinstance(raw, str):
        return ArtifactRef(file=raw.strip())
    if isinstance(raw, Mapping):
        data = dict(raw)
        if "path" in data and "file" not in data:
            data["file"] = data.pop("path")
        if "dataset" in data and "hdf5_path" not in data:
            data["hdf5_path"] = data.pop("dataset")
        return ArtifactRef.model_validate(data)
    raise ValueError(
        f"Invalid artifact entry {raw!r}: expected dict with 'file'/'run_id' or path string."
    )


def _merge_artifact_refs(
    existing: list[ArtifactRef],
    incoming: list[ArtifactRef],
) -> list[ArtifactRef]:
    """Merge `ArtifactRef` lists without dropping existing refs or duplicating entries."""
    merged: list[ArtifactRef] = []
    seen: set[str] = set()
    for art in (*existing, *incoming):
        key = json.dumps(art.model_dump(mode="json", exclude_none=True), sort_keys=True)
        if key not in seen:
            seen.add(key)
            merged.append(art)
    return merged


_SUPPORTED_PR_OPS = (
    "update_node",
    "delete_node",
    "add_edge",
    "remove_edge",
    "merge",
    "split",
    "supersede",
    "recluster",
)

_UPDATE_NODE_FIELD_KEYS = (
    "title",
    "summary",
    "statement",
    "append_statement",
    "status",
    "priority",
    "priority_rationale",
    "spine_order",
    "kind",
    "regime",
    "add_regime",
    "merge_regime",
    "artifacts",
    "add_artifacts",
    "tags",
    "add_tags",
    "cluster",
    "color",
    "card_template",
    "user_locked",
    "conventions_sha256",
)


def _content_sha256(node: ClaimNode) -> str:
    """Hash scientific content excluding visual layout, narrative priority, ownership, timestamps, and status."""
    data = node.model_dump(
        mode="json",
        exclude={
            *VISUAL_LAYOUT_FIELDS,
            "status",
            "priority",
            "priority_rationale",
            "spine_order",
            "curated_by",
            "user_locked",
            "created_at",
            "updated_at",
        },
    )
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_EXPECTED_NODE_COLS = frozenset(
    {
        "id",
        "kind",
        "title",
        "summary",
        "statement",
        "status",
        "priority",
        "priority_rationale",
        "spine_order",
        "regime_json",
        "artifacts_json",
        "tags_json",
        "conventions_sha256",
        "curated_by",
        "user_locked",
        "semantic_sha256",
        "layout_x",
        "layout_y",
        "cluster",
        "color",
        "pinned_layout",
        "card_template",
        "created_at",
        "updated_at",
    }
)
_EXPECTED_EDGE_COLS = frozenset({"source", "target", "kind", "valence", "note"})


def _effective_section_label(node: ClaimNode) -> str:
    cluster = str(node.cluster).strip() if node.cluster else ""
    if cluster:
        return cluster
    if node.tags:
        first_tag = str(node.tags[0]).strip()
        if first_tag:
            return first_tag
    return "General"


def _normalize_section_key(label: str) -> str:
    return " ".join(label.strip().split()).lower()


def _section_slug(label: str) -> str:
    raw = label.strip().lower()
    if raw.startswith("cluster:"):
        raw = raw[len("cluster:") :]
    return re.sub(r"[^a-z0-9]+", "-", raw).strip("-")


def _is_manuscript_path(path_str: str) -> bool:
    normalized = path_str.replace("\\", "/").lstrip("./")
    lower = normalized.lower()
    if any(lower.endswith(sfx) for sfx in _MANUSCRIPT_SUFFIXES):
        return True
    return any(lower.startswith(prefix) for prefix in _MANUSCRIPT_DIRS)


def _downstream_targets_for_edge(
    edge: KnowledgeEdge,
    nodes_by_id: dict[str, ClaimNode],
) -> tuple[str, str] | None:
    """Return `(upstream, downstream)` propagation pair for an edge, or None if non-propagating."""
    if edge.kind in _REVERSE_PROPAGATION_EDGES:
        return (edge.target, edge.source)
    if edge.kind == EdgeKind.SUPPORTS:
        return (edge.source, edge.target)
    if edge.kind == EdgeKind.VISUALIZES:
        return (edge.target, edge.source)
    return None


AUTOMATED_CURATORS: frozenset[str] = frozenset({"curator", "agent"})


def update_curator_watermarks(
    project_root: Path,
    *,
    updates: Mapping[str, str] | None = None,
    removals: Iterable[str] | None = None,
    create_if_missing: bool = False,
) -> None:
    """Atomically update or remove claim watermarks in `.research/kg_curator_state.json`."""
    update_map = dict(updates or {})
    remove_ids = tuple(removals or ())
    if not update_map and not remove_ids:
        return
    state_path = Path(project_root) / DEFAULT_CURATOR_STATE_REL
    if not create_if_missing and not state_path.is_file():
        return
    with file_lock(state_path):
        if state_path.is_file():
            try:
                raw_state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                if not create_if_missing:
                    return
                raw_state = {}
            if not isinstance(raw_state, dict):
                if not create_if_missing:
                    return
                raw_state = {}
        else:
            if not create_if_missing:
                return
            raw_state = {}
        watermarks = raw_state.get("curator_last_semantic_sha256")
        if not isinstance(watermarks, dict):
            watermarks = {}
            raw_state["curator_last_semantic_sha256"] = watermarks
        watermarks.update(update_map)
        for cid in remove_ids:
            watermarks.pop(cid, None)
        _atomic_write_text(
            state_path,
            json.dumps(raw_state, indent=2, ensure_ascii=False) + "\n",
        )


def _raw_md_sha256(raw: str | None) -> str | None:
    if raw is None:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_claim_protected(
    existing: ClaimNode,
    curator_watermarks: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """Return `(protected, reason)` enforcing the verified and human-edit trust boundary."""
    if existing.status == EpistemicStatus.VERIFIED:
        return True, "claim is verified"
    if existing.user_locked:
        return True, "claim is user_locked"
    if existing.curated_by not in AUTOMATED_CURATORS:
        return (
            True,
            f"claim is not owned by an automated curator/agent (curated_by={existing.curated_by!r})",
        )
    recorded_sha = (curator_watermarks or {}).get(existing.id)
    if recorded_sha is None or existing.semantic_sha256() != recorded_sha:
        return True, "human edit detected (semantic_sha256 drifted from curator watermark)"
    return False, ""


_mutation_locks = threading.local()


class ReviewCycleState(BaseModel):
    cycle_id: str
    pid: int = Field(gt=0)
    pending: dict[str, str] = Field(default_factory=dict)


