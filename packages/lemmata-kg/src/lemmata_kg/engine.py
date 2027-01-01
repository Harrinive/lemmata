"""Living Logical Knowledge Graph engine (`lemmata-kg`).

Architecture:
- Canonical Git-tracked truth: `lemmata/claims/*.md`.
- Local append-only hash-chained event log: `.lemmata/events.jsonl` (gitignored).
- Disposable local cache: `.lemmata/kg.sqlite` (SQLite WAL), strictly rebuilt from Markdown.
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
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from lemmata_core.config import (
    CLAIMS_REL,
    DEFAULT_CURATOR_STATE_REL,
    DEFAULT_EVENTS_REL,
    KG_DB_REL,
    LOCAL_RECEIPTS_REL,
    LOCAL_STATE_DIR,
    TRACKED_RECEIPTS_REL,
    load_lemmata_config,
    workspace_config_path,
)
from lemmata_core.models import (
    VISUAL_LAYOUT_FIELDS,
    ArtifactRef,
    CardTemplate,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    DriftCause,
    DriftCauseKind,
    EdgeKind,
    EpistemicStatus,
    GraphChangeEntry,
    KnowledgeEdge,
    KnowledgePRProposal,
    StalenessReport,
    StalenessSeverity,
    is_receipt_artifact_path,
    parse_card_template,
    parse_claim_priority,
    parse_claim_status,
    promote_receipt_to_tracked,
    select_claim_receipt,
)
from lemmata_core.paths import file_lock
from lemmata_core.text_sanitize import normalize_prose_escapes, normalize_regime_values
from pydantic import BaseModel, Field, ValidationError

from lemmata_kg.batch_recovery import PreparedBatch
from lemmata_kg.markdown_store import (
    ChainVerificationResult,
    MarkdownClaimStore,
    _atomic_write_text,
    parse_claim_markdown,
    render_claim_markdown,
    validate_claim_id,
)
from lemmata_kg.staleness import (
    INVALIDATING_STATUSES,
    claim_content_sha256,
    compute_propagation_buckets,
    evaluate_graph_staleness,
    is_active_draft,
    is_active_verified,
    is_claim_staleness_eligible,
    propagation_edge_pair,
)

_UNSET: Any = object()

_MAX_CHANGE_HISTORY_ENTRIES = 100
_RESEARCHER_ACTORS: frozenset[str] = frozenset({"researcher", "human", "user"})
_RESEARCHER_DELTA_ACTIONS: frozenset[str] = frozenset(
    {
        "delete_claim",
        "remove_edge",
        "mark_stale",
        "accept_claim",
        "set_role",
        "move_section",
        "rename_section",
        "apply_proposal",
        "dismiss_proposal",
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
    "archive_reason",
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
    "editorial",
)


_content_sha256 = claim_content_sha256


def _extract_editorial_only_update_ids(operations: Iterable[Mapping[str, Any]]) -> set[str]:
    editorial_ids: set[str] = set()
    non_editorial_ids: set[str] = set()
    for op_spec in operations:
        if not isinstance(op_spec, Mapping):
            continue
        op = str(op_spec.get("op", "")).strip().lower()
        if op == "update_node":
            raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
            if not raw_nid:
                continue
            nid = str(raw_nid)
            is_ed = bool(op_spec.get("editorial", False))
            if not is_ed:
                for alias in ("fields", "updates", "changes", "patch"):
                    sub = op_spec.get(alias)
                    if isinstance(sub, Mapping) and sub.get("editorial"):
                        is_ed = True
                        break
            if is_ed:
                editorial_ids.add(nid)
            else:
                non_editorial_ids.add(nid)
        elif op in {"add_edge", "remove_edge"}:
            raw_src = op_spec.get("source") or op_spec.get("from")
            if raw_src:
                non_editorial_ids.add(str(raw_src))
        elif op == "delete_node":
            raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
            if raw_nid:
                non_editorial_ids.add(str(raw_nid))
        elif op == "supersede":
            for k in ("old_id", "new_id"):
                if op_spec.get(k):
                    non_editorial_ids.add(str(op_spec[k]))
        elif op == "split":
            raw_src = op_spec.get("source_id") or op_spec.get("node_id")
            if raw_src:
                non_editorial_ids.add(str(raw_src))
            for spec in op_spec.get("new_nodes", []) or []:
                if isinstance(spec, Mapping) and spec.get("id"):
                    non_editorial_ids.add(str(spec["id"]))
        elif op == "merge":
            for sid in op_spec.get("source_ids", []) or []:
                non_editorial_ids.add(str(sid))
            if op_spec.get("target_id"):
                non_editorial_ids.add(str(op_spec["target_id"]))
    return editorial_ids - non_editorial_ids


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
    *,
    include_supports: bool = True,
) -> tuple[str, str] | None:
    """Return `(upstream, downstream)` propagation pair for an edge, or None if non-propagating."""
    return propagation_edge_pair(edge, include_supports=include_supports)


AUTOMATED_CURATORS: frozenset[str] = frozenset({"curator", "agent"})


def update_curator_watermarks(
    project_root: Path,
    *,
    updates: Mapping[str, str] | None = None,
    removals: Iterable[str] | None = None,
    create_if_missing: bool = False,
    state_path: Path | None = None,
) -> None:
    """Atomically update or remove claim watermarks in `.lemmata/kg_curator_state.json`."""
    update_map = dict(updates or {})
    remove_ids = tuple(removals or ())
    if not update_map and not remove_ids:
        return
    resolved_state_path = state_path or (Path(project_root) / DEFAULT_CURATOR_STATE_REL)
    if not create_if_missing and not resolved_state_path.is_file():
        return
    with file_lock(resolved_state_path):
        if resolved_state_path.is_file():
            try:
                raw_state = json.loads(resolved_state_path.read_text(encoding="utf-8"))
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
            resolved_state_path,
            json.dumps(raw_state, indent=2, ensure_ascii=False) + "\n",
        )


def _raw_md_sha256(raw: str | None) -> str | None:
    if raw is None:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _semantic_sha256_with_status_literal(node: ClaimNode, raw_status: str) -> str:
    semantic = node.model_dump(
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
    semantic["status"] = raw_status
    payload = json.dumps(semantic, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


_WATERMARK_STATUS_ALIASES: dict[EpistemicStatus, tuple[str, ...]] = {
    EpistemicStatus.DRAFT: ("working", "proposed"),
    EpistemicStatus.STALE: ("draft", "working", "accepted", "proposed", "verified"),
}


def _matches_watermark_with_status_aliases(existing: ClaimNode, recorded_sha: str) -> bool:
    return any(
        _semantic_sha256_with_status_literal(existing, status_literal) == recorded_sha
        for status_literal in _WATERMARK_STATUS_ALIASES.get(existing.status, ())
    )


def is_claim_protected(
    existing: ClaimNode,
    curator_watermarks: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """Return `(protected, reason)` enforcing the accepted and human-edit trust boundary."""
    if existing.status == EpistemicStatus.ACCEPTED:
        return True, "claim is accepted"
    if existing.user_locked:
        return True, "claim is user_locked"
    if existing.curated_by not in AUTOMATED_CURATORS:
        return (
            True,
            f"claim is not owned by an automated curator/agent (curated_by={existing.curated_by!r})",
        )
    recorded_sha = (curator_watermarks or {}).get(existing.id)
    if recorded_sha is None:
        return True, "human edit detected (semantic_sha256 drifted from curator watermark)"
    if existing.semantic_sha256() == recorded_sha or _matches_watermark_with_status_aliases(
        existing, recorded_sha
    ):
        return False, ""
    return True, "human edit detected (semantic_sha256 drifted from curator watermark)"


_mutation_locks = threading.local()
_review_cycle_locks = threading.local()


class ReviewCycleState(BaseModel):
    cycle_id: str
    pid: int = Field(gt=0)
    state: Literal["active", "closing"] = "active"
    pending: dict[str, str] = Field(default_factory=dict)


class ClaimWriteConflict(ValueError):
    """The canonical preimage changed before a guarded write."""


class KnowledgeGraphEngine:
    """Living Logical Knowledge Graph engine implementing `KnowledgeGraphAdapter`."""

    adapter_id: str = "lemmata-kg"

    def __init__(
        self,
        project_root: Path,
        *,
        claims_rel: str = CLAIMS_REL,
        events_rel: str = DEFAULT_EVENTS_REL,
        db_rel: str = KG_DB_REL,
        proposals_rel: str = f"{LOCAL_STATE_DIR}/proposals",
    ) -> None:
        self.project_root = Path(project_root)
        self.evidence_root = self.project_root
        load_lemmata_config(workspace_config_path(self.project_root))
        self.store = MarkdownClaimStore(
            self.project_root, claims_rel=claims_rel, events_rel=events_rel
        )
        self.db_path = self.project_root / db_rel
        self.proposals_dir = self.project_root / proposals_rel
        self.history_path = self.project_root / LOCAL_STATE_DIR / "change_history.json"
        self._active_before_files: dict[str, str | None] | None = None
        self._active_before_watermarks: dict[str, str] = {}
        self._defer_staleness_depth: int = 0
        self._deferred_staleness_triggers: list[tuple[str, str, str, StalenessSeverity]] = []
        self._batch_written_ids: set[str] = set()
        self._last_change_id: str | None = None
        self._ensure_schema()

    @property
    def last_change_id(self) -> str | None:
        """Return the most recent change-history ID recorded by this engine instance."""
        return self._last_change_id

    def _obs_json_snapshot(self) -> dict[str, Any]:
        obs_path = self.project_root / LOCAL_STATE_DIR / "claim_observations.json"
        if not obs_path.is_file():
            return {}
        try:
            raw = json.loads(obs_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _build_obs_batch_effect(self, before_obs: dict[str, Any]) -> list[dict[str, Any]]:
        from .batch_recovery import json_delta

        after_obs = self._obs_json_snapshot()
        changes = json_delta(before_obs, after_obs)
        if not changes:
            return []
        return [
            {
                "kind": "json",
                "path": f"{LOCAL_STATE_DIR}/claim_observations.json",
                "changes": changes,
            }
        ]

    def get_staleness_map(self) -> dict[str, ClaimStaleness]:
        """Derive per-claim staleness across the graph from live Markdown and observation baselines."""
        from .observation import load_state

        with self.mutation_lock():
            nodes_by_id, _, all_edges = self._load_graph_snapshot()
            obs_state = load_state(self.project_root)
            return evaluate_graph_staleness(nodes_by_id, all_edges, obs_state)

    def get_claim_staleness(self, claim_id: str) -> ClaimStaleness:
        """Return the derived `ClaimStaleness` for a single claim ID."""
        validate_claim_id(claim_id)
        return self.get_staleness_map().get(claim_id, ClaimStaleness(claim_id=claim_id))

    def reconcile_claims(self) -> dict[str, Any]:
        """Observe external semantic revisions before curation or a new mutation."""
        from .observation import reconcile
        with self.mutation_lock():
            self._check_pending_revert()
            result = reconcile(self)
            if result["changed_claim_ids"] or result["stale_claim_ids"]:
                self.rebuild_index()
            return result

    def _read_claim_for_mutation(self, claim_id: str) -> tuple[ClaimNode, list[KnowledgeEdge]] | None:
        with self.mutation_lock():
            if self._active_before_files is None:
                self.auto_recover_pending_batch()
                self.reconcile_claims()
            return self.store.read_claim(claim_id)

    def _check_claim_preimage(self, claim_id: str, expected: str | None) -> None:
        if expected is not None and (self._current_disk_hashes([claim_id])[claim_id] or "absent") != expected:
            raise ClaimWriteConflict(f"Claim '{claim_id}' changed before write; read current state and retry.")

    def _write_claim(
        self,
        node: ClaimNode,
        edges: list[KnowledgeEdge],
        *,
        editorial: bool = False,
        change_severity: str | None = None,
        change_reason: str = "",
        refresh_baseline: bool = False,
        nodes: Mapping[str, ClaimNode] | None = None,
        all_edges: Sequence[KnowledgeEdge] | None = None,
    ) -> Path:
        from .observation import record_intended

        path = self.store.write_claim(node, edges)
        record_intended(
            self,
            node.id,
            node,
            edges,
            editorial=editorial,
            change_severity=change_severity,
            change_reason=change_reason,
            refresh_baseline=refresh_baseline,
            nodes=nodes,
            all_edges=all_edges,
        )
        return path

    def _delete_claim(self, claim_id: str) -> bool:
        from .observation import record_intended
        deleted = self.store.delete_claim(claim_id)
        record_intended(self, claim_id, None)
        return deleted

    def prepare_batch(self) -> contextlib.AbstractContextManager[PreparedBatch]:
        """Stage domain effects while evidence remains in the actual workspace."""
        from .batch_recovery import prepare
        return prepare(self)

    def recover_pending_batch(self) -> dict[str, Any]:
        """Finish a durably prepared batch without replanning earlier members."""
        from .batch_recovery import recover
        return recover(self)

    def auto_recover_pending_batch(self) -> dict[str, Any]:
        """Fail-closed auto-recovery for clean interrupted batches before new writes."""
        from .batch_recovery import auto_recover
        return auto_recover(self)

    def pending_batch_status(self) -> dict[str, Any]:
        """Report exact completed, remaining and conflicting prepared effects."""
        from .batch_recovery import status
        return status(self)

    @property
    def _pending_batch_path(self) -> Path:
        return self.project_root / LOCAL_STATE_DIR / "pending_batch.json"

    def _check_pending_batch(self) -> None:
        if self._pending_batch_path.exists():
            plan = json.loads(self._pending_batch_path.read_text(encoding="utf-8"))
            raise ValueError(
                f"Interrupted batch {plan['operation_id']} pending; "
                "run 'lemmata kg recover' or call recover_pending_batch() before graph reads or mutations"
            )

    @contextlib.contextmanager
    def mutation_lock(self) -> Iterator[None]:
        """Serialize cooperating writers; reentrant across instances on the same thread.

        Acquire this before review-cycle or history locks. External editors do not
        participate; guarded writes must additionally compare their raw preimage.
        """
        key = str(self.project_root.resolve())
        held = getattr(_mutation_locks, "held", None)
        if held is None:
            held = _mutation_locks.held = set()
        if key in held:
            yield
            return
        with file_lock(self.project_root / LOCAL_STATE_DIR / "claim_mutations"):
            held.add(key)
            try:
                yield
            finally:
                held.remove(key)

    @contextlib.contextmanager
    def review_cycle_lock(self) -> Iterator[None]:
        """Serialize review-cycle mutations; reentrant across instances on the same thread."""
        key = str(self.project_root.resolve())
        held = getattr(_review_cycle_locks, "held", None)
        if held is None:
            held = _review_cycle_locks.held = set()
        if key in held:
            yield
            return
        with file_lock(self.project_root / LOCAL_STATE_DIR / "review_cycle.json"):
            held.add(key)
            try:
                yield
            finally:
                held.remove(key)

    @contextlib.contextmanager
    def _change_scope(self) -> Iterator[tuple[dict[str, str | None], bool]]:
        """Capture pre-mutation markdown files once across nested mutations for clean undo."""
        with self.mutation_lock():
            if self._active_before_files is not None:
                yield self._active_before_files, False
                return
            self.auto_recover_pending_batch()
            self._check_pending_revert()
            self.reconcile_claims()
            captured: dict[str, str | None] = {}
            self._active_before_files = captured
            self._active_before_watermarks = self._read_ownership_watermarks()
            try:
                yield captured, True
            finally:
                self._active_before_files = None
                self._active_before_watermarks = {}

    @contextlib.contextmanager
    def change_batch(
        self,
        *,
        actor: str = "lemmata",
        action: str = "batch_record",
        summary: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Group multiple mutations into a single reversible change-history entry.

        Defers staleness propagation until all node writes in the batch finish, and
        excludes nodes written/updated in the same batch from being re-staled by
        peers updated in that batch.
        """
        ctx: dict[str, Any] = {"summary": summary}
        with self._change_scope() as (before_files, is_outer):
            self._defer_staleness_depth += 1
            succeeded = False
            try:
                yield ctx
                succeeded = True
            finally:
                self._defer_staleness_depth -= 1
                if self._defer_staleness_depth == 0:
                    pending_triggers = list(self._deferred_staleness_triggers)
                    written_in_batch = set(self._batch_written_ids)
                    self._deferred_staleness_triggers.clear()
                    self._batch_written_ids.clear()
                else:
                    pending_triggers = []
                    written_in_batch = set()
            if succeeded and written_in_batch:
                from .observation import (
                    refresh_verified_baseline,
                    refresh_working_premise_baseline,
                )

                nodes_now, _, edges_now = self._load_graph_snapshot_unlocked()
                for cid in sorted(written_in_batch):
                    node_now = nodes_now.get(cid)
                    if node_now is None:
                        continue
                    if is_active_verified(node_now):
                        refresh_verified_baseline(self, cid, nodes=nodes_now, all_edges=edges_now)
                    elif is_active_draft(node_now):
                        refresh_working_premise_baseline(
                            self, cid, nodes=nodes_now, all_edges=edges_now
                        )
            if succeeded and pending_triggers:
                dedup: dict[str, tuple[str, str, StalenessSeverity]] = {}
                for trig_id, trig_reason, trig_actor, trig_sev in pending_triggers:
                    prev = dedup.get(trig_id)
                    eff_sev: StalenessSeverity = (
                        "hard"
                        if (prev is not None and prev[2] == "hard") or trig_sev == "hard"
                        else trig_sev
                    )
                    dedup[trig_id] = (trig_reason, trig_actor, eff_sev)
                for trig_id, (trig_reason, trig_actor, trig_sev) in dedup.items():
                    if self.store.read_claim(trig_id) is not None:
                        self.propagate_staleness(
                            trig_id,
                            reason=trig_reason,
                            actor=trig_actor,
                            exclude_ids=written_in_batch,
                            severity=trig_sev,
                        )
            extra_effects = list(ctx.get("batch_effects") or [])
            if is_outer and (before_files or extra_effects):
                affected = sorted(before_files.keys())
                if not affected and isinstance(ctx.get("affected_nodes"), list):
                    affected = list(dict.fromkeys(str(c) for c in ctx["affected_nodes"] if c))
                node_actions: dict[str, Literal["added", "updated", "removed", "linked"]] = {}
                affected_titles: list[str] = []
                for cid in affected:
                    prev_raw = before_files.get(cid)
                    live = self.store.read_claim(cid)
                    if cid in before_files and prev_raw is None:
                        node_actions[cid] = "added"
                    elif live is None:
                        node_actions[cid] = "removed"
                    else:
                        node_actions[cid] = "updated"
                    if live is not None:
                        affected_titles.append(live[0].title)
                    elif prev_raw is not None:
                        try:
                            prev_node, _ = parse_claim_markdown(prev_raw, default_id=cid)
                            affected_titles.append(prev_node.title)
                        except Exception:
                            affected_titles.append(cid)
                    else:
                        affected_titles.append(cid)
                self._record_change(
                    actor=actor,
                    action=action,
                    summary=str(ctx.get("summary") or f"Updated {len(affected)} claims"),
                    affected_nodes=affected,
                    affected_titles=affected_titles,
                    node_actions=node_actions,
                    before_files=before_files,
                    batch_effects=extra_effects,
                )

    def _read_ownership_watermarks(self) -> dict[str, str]:
        path = self.project_root / DEFAULT_CURATOR_STATE_REL
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        marks = raw.get("curator_last_semantic_sha256", {}) if isinstance(raw, dict) else {}
        return dict(marks) if isinstance(marks, dict) else {}

    def _preserve_curator_watermarks_for_status_flips(
        self,
        flipped_nodes: Mapping[str, tuple[str, ClaimNode]],
    ) -> None:
        """Advance curator watermarks strictly for claims already matching pre-flip hashes.

        Automated staleness transitions mutate `status` (included in `semantic_sha256()`).
        Advancing watermarks only when the pre-flip hash already matched preserves human-edit
        protection while preventing automated staleness from fabricating human edits.
        """
        if not flipped_nodes:
            return
        watermarks = self._read_ownership_watermarks()
        if not watermarks:
            return
        updates: dict[str, str] = {}
        for cid, (pre_flip_sha, post_flip_node) in flipped_nodes.items():
            if watermarks.get(cid) == pre_flip_sha:
                updates[cid] = post_flip_node.semantic_sha256()
        if updates:
            update_curator_watermarks(
                self.project_root,
                updates=updates,
                create_if_missing=False,
            )

    def _current_disk_hashes(self, claim_ids: Iterable[str]) -> dict[str, str | None]:
        hashes: dict[str, str | None] = {}
        for cid in claim_ids:
            path = self.store.claim_path(cid)
            raw = path.read_text(encoding="utf-8") if path.is_file() else None
            hashes[cid] = _raw_md_sha256(raw)
        return hashes

    def _snapshot_claim_before_write(self, claim_id: str) -> None:
        if self._active_before_files is None or claim_id in self._active_before_files:
            return
        path = self.store.claim_path(claim_id)
        self._active_before_files[claim_id] = (
            path.read_text(encoding="utf-8") if path.is_file() else None
        )

    def _load_history_state(self) -> dict[str, Any]:
        default_state: dict[str, Any] = {
            "schema_version": 1,
            "seen_change_seq": 0,
            "next_seq": 1,
            "entries": [],
        }
        if not self.history_path.is_file():
            return default_state
        try:
            raw = json.loads(self.history_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default_state
        if not isinstance(raw, dict):
            return default_state
        entries = raw.get("entries")
        if not isinstance(entries, list):
            entries = []
        clean_entries = [dict(e) for e in entries if isinstance(e, dict)]
        max_seq = max((_safe_int(e.get("seq"), 0) for e in clean_entries), default=0)
        next_seq = max(_safe_int(raw.get("next_seq"), 1), max_seq + 1)
        seen_seq = max(0, _safe_int(raw.get("seen_change_seq"), 0))
        return {
            "schema_version": 1,
            "seen_change_seq": seen_seq,
            "next_seq": next_seq,
            "entries": clean_entries,
        }

    def _save_history_state(self, state: dict[str, Any]) -> None:
        entries = list(state.get("entries") or [])[-_MAX_CHANGE_HISTORY_ENTRIES:]
        payload = {
            "schema_version": 1,
            "seen_change_seq": _safe_int(state.get("seen_change_seq"), 0),
            "next_seq": _safe_int(state.get("next_seq"), 1),
            "entries": entries,
        }
        _atomic_write_text(
            self.history_path,
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        )

    def _record_change(
        self,
        *,
        actor: str,
        action: str,
        summary: str,
        affected_nodes: list[str],
        affected_titles: list[str],
        node_actions: dict[str, Literal["added", "updated", "removed", "linked"]],
        before_files: Mapping[str, str | None],
        reversible: bool = True,
        batch_effects: list[dict[str, Any]] | None = None,
    ) -> GraphChangeEntry:
        effects = list(batch_effects or [])
        with file_lock(self.history_path):
            state = self._load_history_state()
            seq = _safe_int(state.get("next_seq"), 1)
            state["next_seq"] = seq + 1
            actor_kind = _classify_actor_kind(actor)
            entry = GraphChangeEntry(
                change_id=f"chg-{seq:04d}-{uuid.uuid4().hex[:6]}",
                seq=seq,
                timestamp=datetime.now(UTC).isoformat(timespec="seconds"),
                actor=actor,
                actor_kind=actor_kind,
                action=action,
                summary=summary,
                affected_nodes=list(dict.fromkeys(affected_nodes)),
                affected_titles=list(affected_titles),
                node_actions=dict(node_actions),
                reversible=reversible and bool(before_files or effects),
                reverted=False,
                seen=(actor_kind == "researcher"),
            )
            stored = entry.model_dump(mode="json")
            stored["batch_effects"] = effects
            stored["before_watermarks"] = {cid: self._active_before_watermarks.get(cid) for cid in before_files}
            stored["before_files"] = dict(before_files)
            stored["after_hashes"] = self._current_disk_hashes(before_files.keys())
            state["entries"].append(stored)
            self._save_history_state(state)
            self._last_change_id = entry.change_id
            return entry

    def _title_for_claim(self, claim_id: str) -> str:
        pair = self.store.read_claim(claim_id)
        if pair is not None:
            return pair[0].title
        return claim_id

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            existing_node_cols = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(nodes)").fetchall()
            }
            existing_edge_cols = {
                str(row["name"])
                for row in conn.execute("PRAGMA table_info(edges)").fetchall()
            }
            if (
                existing_node_cols != _EXPECTED_NODE_COLS
                or existing_edge_cols != _EXPECTED_EDGE_COLS
            ):
                conn.execute("DROP TABLE IF EXISTS edges")
                conn.execute("DROP TABLE IF EXISTS nodes")
                conn.execute("DELETE FROM meta WHERE key = 'claims_fingerprint'")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    statement TEXT NOT NULL,
                    status TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'supporting',
                    priority_rationale TEXT NOT NULL DEFAULT '',
                    spine_order INTEGER,
                    regime_json TEXT NOT NULL,
                    artifacts_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    conventions_sha256 TEXT,
                    curated_by TEXT,
                    user_locked INTEGER NOT NULL DEFAULT 0,
                    semantic_sha256 TEXT NOT NULL,
                    layout_x REAL,
                    layout_y REAL,
                    cluster TEXT,
                    color TEXT,
                    pinned_layout INTEGER NOT NULL DEFAULT 0,
                    card_template TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edges (
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    valence REAL NOT NULL DEFAULT 1.0,
                    note TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (source, target, kind)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_status ON nodes(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_cluster ON nodes(cluster)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_priority ON nodes(priority)")

    def _index_claim(
        self,
        conn: sqlite3.Connection,
        node: ClaimNode,
        edges: list[KnowledgeEdge],
    ) -> None:
        conn.execute(
            """
            INSERT INTO nodes (
                id, kind, title, summary, statement, status, priority, priority_rationale, spine_order,
                regime_json, artifacts_json,
                tags_json, conventions_sha256, curated_by, user_locked,
                semantic_sha256, layout_x, layout_y,
                cluster, color, pinned_layout, card_template, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                kind=excluded.kind,
                title=excluded.title,
                summary=excluded.summary,
                statement=excluded.statement,
                status=excluded.status,
                priority=excluded.priority,
                priority_rationale=excluded.priority_rationale,
                spine_order=excluded.spine_order,
                regime_json=excluded.regime_json,
                artifacts_json=excluded.artifacts_json,
                tags_json=excluded.tags_json,
                conventions_sha256=excluded.conventions_sha256,
                curated_by=excluded.curated_by,
                user_locked=excluded.user_locked,
                semantic_sha256=excluded.semantic_sha256,
                layout_x=excluded.layout_x,
                layout_y=excluded.layout_y,
                cluster=excluded.cluster,
                color=excluded.color,
                pinned_layout=excluded.pinned_layout,
                card_template=excluded.card_template,
                created_at=excluded.created_at,
                updated_at=excluded.updated_at
            """,
            (
                node.id,
                node.kind.value,
                node.title,
                node.summary,
                node.statement,
                node.status.value,
                node.priority.value,
                node.priority_rationale,
                node.spine_order,
                json.dumps(node.regime, sort_keys=True),
                json.dumps([a.model_dump(mode="json") for a in node.artifacts]),
                json.dumps(list(node.tags)),
                node.conventions_sha256,
                node.curated_by,
                int(node.user_locked),
                node.semantic_sha256(),
                node.layout_x,
                node.layout_y,
                node.cluster,
                node.color,
                int(node.pinned_layout),
                node.card_template.value if node.card_template is not None else None,
                node.created_at,
                node.updated_at,
            ),
        )
        conn.execute("DELETE FROM edges WHERE source = ?", (node.id,))
        for edge in edges:
            if edge.source != node.id:
                continue
            conn.execute(
                """
                INSERT OR REPLACE INTO edges (source, target, kind, valence, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    edge.source,
                    edge.target,
                    edge.kind.value,
                    float(edge.valence),
                    edge.note,
                ),
            )

    def _row_to_node(self, row: sqlite3.Row) -> ClaimNode:
        artifacts = [
            ArtifactRef.model_validate(a) for a in json.loads(row["artifacts_json"])
        ]
        return ClaimNode(
            id=row["id"],
            kind=ClaimKind(row["kind"]),
            title=row["title"],
            summary=str(row["summary"] or ""),
            statement=row["statement"],
            status=parse_claim_status(row["status"]),
            priority=parse_claim_priority(row["priority"]),
            priority_rationale=str(row["priority_rationale"] or ""),
            spine_order=row["spine_order"],
            regime=json.loads(row["regime_json"]),
            artifacts=artifacts,
            tags=json.loads(row["tags_json"]),
            conventions_sha256=row["conventions_sha256"],
            curated_by=row["curated_by"],
            user_locked=bool(row["user_locked"]),
            layout_x=row["layout_x"],
            layout_y=row["layout_y"],
            cluster=row["cluster"],
            color=row["color"],
            pinned_layout=bool(row["pinned_layout"]),
            card_template=parse_card_template(row["card_template"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _claims_dir_fingerprint(self) -> str:
        """Compute a fast stat fingerprint of canonical `lemmata/claims/*.md` files."""
        claims_dir = self.store.claims_dir
        if not claims_dir.is_dir():
            return "0:0:0"
        count = 0
        max_mtime_ns = 0
        total_size = 0
        name_hasher = hashlib.blake2b(digest_size=8)
        entries: list[tuple[str, int, int]] = []
        with os.scandir(claims_dir) as it:
            for entry in it:
                if entry.name.endswith(".md") and entry.is_file():
                    st = entry.stat()
                    entries.append((entry.name, st.st_mtime_ns, st.st_size))
        entries.sort()
        for name, mtime_ns, size in entries:
            count += 1
            if mtime_ns > max_mtime_ns:
                max_mtime_ns = mtime_ns
            total_size += size
            name_hasher.update(f"{name}:{mtime_ns}:{size};".encode())
        return f"{count}:{max_mtime_ns}:{total_size}:{name_hasher.hexdigest()}"

    def rebuild_index(self) -> int:
        """Rebuild the disposable `.lemmata/kg.sqlite` cache strictly from `lemmata/claims/*.md`."""
        self._check_pending_batch()
        self._ensure_schema()
        claims = self.store.list_claims()
        fingerprint = self._claims_dir_fingerprint()
        with self._connect() as conn:
            conn.execute("DELETE FROM edges")
            conn.execute("DELETE FROM nodes")
            for node, edges in claims:
                self._index_claim(conn, node, edges)
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('rebuilt_at', ?)",
                (datetime.now(UTC).isoformat(timespec="seconds"),),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('claims_fingerprint', ?)",
                (fingerprint,),
            )
        return len(claims)

    def _load_graph_snapshot(self) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]:
        with self.mutation_lock():
            self._check_pending_revert()
            if self._active_before_files is None:
                self.reconcile_claims()
            return self._load_graph_snapshot_unlocked()

    def _load_graph_snapshot_unlocked(
        self,
    ) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]:
        """Load nodes and edges from SQLite, auto-rebuilding whenever Markdown claims changed on disk."""
        self._ensure_schema()
        current_fp = self._claims_dir_fingerprint()
        with self._connect() as conn:
            row_fp = conn.execute(
                "SELECT value FROM meta WHERE key = 'claims_fingerprint'"
            ).fetchone()
            cached_fp = str(row_fp["value"]) if row_fp is not None else None
            needs_rebuild = cached_fp != current_fp
            if not needs_rebuild:
                node_rows = conn.execute("SELECT * FROM nodes ORDER BY id").fetchall()
                edge_rows = conn.execute(
                    "SELECT source, target, kind, valence, note FROM edges ORDER BY source, target, kind"
                ).fetchall()
            else:
                node_rows = []
                edge_rows = []

        if needs_rebuild:
            self.rebuild_index()
            with self._connect() as conn:
                node_rows = conn.execute("SELECT * FROM nodes ORDER BY id").fetchall()
                edge_rows = conn.execute(
                    "SELECT source, target, kind, valence, note FROM edges ORDER BY source, target, kind"
                ).fetchall()

        nodes_by_id = {row["id"]: self._row_to_node(row) for row in node_rows}
        edges_by_source: dict[str, list[KnowledgeEdge]] = {
            cid: [] for cid in nodes_by_id
        }
        all_edges: list[KnowledgeEdge] = []
        for er in edge_rows:
            edge = KnowledgeEdge(
                source=er["source"],
                target=er["target"],
                kind=EdgeKind(er["kind"]),
                valence=float(er["valence"]),
                note=er["note"],
            )
            all_edges.append(edge)
            edges_by_source.setdefault(edge.source, []).append(edge)
        return nodes_by_id, edges_by_source, all_edges

    def get_node(self, claim_id: str) -> ClaimNode | None:
        with self.mutation_lock():
            self._check_pending_revert()
            if self._active_before_files is None:
                self.reconcile_claims()
            return self._get_node_unlocked(claim_id)

    def _get_node_unlocked(self, claim_id: str) -> ClaimNode | None:
        """Fetch a single `ClaimNode` by ID."""
        validate_claim_id(claim_id)
        nodes, _, _ = self._load_graph_snapshot_unlocked()
        return nodes.get(claim_id)

    def get_claim(self, claim_id: str) -> tuple[ClaimNode, list[KnowledgeEdge]] | None:
        with self.mutation_lock():
            self._check_pending_revert()
            if self._active_before_files is None:
                self.reconcile_claims()
            return self._get_claim_unlocked(claim_id)

    def _get_claim_unlocked(self, claim_id: str) -> tuple[ClaimNode, list[KnowledgeEdge]] | None:
        """Fetch a `ClaimNode` together with its outgoing edges."""
        validate_claim_id(claim_id)
        nodes, edges, _ = self._load_graph_snapshot_unlocked()
        node = nodes.get(claim_id)
        return (node, edges.get(claim_id, [])) if node is not None else None

    def list_nodes(
        self,
        *,
        kind: ClaimKind | None = None,
        status: EpistemicStatus | None = None,
        cluster: str | None = None,
        tag: str | None = None,
    ) -> list[ClaimNode]:
        """List indexed claim nodes with optional filters."""
        nodes_by_id, _, _ = self._load_graph_snapshot()
        result: list[ClaimNode] = []
        for node in nodes_by_id.values():
            if kind is not None and node.kind != kind:
                continue
            if status is not None and node.status != status:
                continue
            if cluster is not None and node.cluster != cluster:
                continue
            if tag is not None and tag not in node.tags:
                continue
            result.append(node)
        return result

    def list_edges(self, *, node_id: str | None = None) -> list[KnowledgeEdge]:
        """List all graph edges, optionally filtered to edges incident to `node_id`."""
        _, _, all_edges = self._load_graph_snapshot()
        if node_id is None:
            return all_edges
        return [e for e in all_edges if e.source == node_id or e.target == node_id]

    def begin_review_cycle(self) -> str:
        """Serialize cooperating automated promotions until this process finishes review."""
        import os
        import uuid
        path = self.project_root / LOCAL_STATE_DIR / "review_cycle.json"
        with self.mutation_lock(), self.review_cycle_lock():
            # Replacement must never erase a prepared predecessor's ownership.
            self._check_pending_revert()
            if path.exists():
                prior = ReviewCycleState.model_validate_json(path.read_text())
                if prior.state == "active":
                    try:
                        os.kill(prior.pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        raise RuntimeError("An independent review cycle is already active in this workspace.")
            cycle_id = uuid.uuid4().hex
            _atomic_write_text(path, ReviewCycleState(cycle_id=cycle_id, pid=os.getpid()).model_dump_json())
            return cycle_id

    def pending_review_claims(self, cycle_id: str) -> dict[str, str]:
        path = self.project_root / LOCAL_STATE_DIR / "review_cycle.json"
        with self.review_cycle_lock():
            data = ReviewCycleState.model_validate_json(path.read_text())
            if data.cycle_id != cycle_id:
                raise RuntimeError("Independent review cycle changed.")
            if data.state != "active":
                raise RuntimeError("Independent review cycle is closing; recover the interrupted batch first.")
            return dict(data.pending)

    def finish_review_cycle(self, cycle_id: str) -> None:
        """Close review, retaining its identity until prepared effects are recovered."""
        path = self.project_root / LOCAL_STATE_DIR / "review_cycle.json"
        with self.mutation_lock(), self.review_cycle_lock():
            if not path.exists():
                return
            data = ReviewCycleState.model_validate_json(path.read_text())
            if data.cycle_id != cycle_id:
                return
            if self._pending_batch_path.exists():
                # Do not apply or discard journal effects in a failure finalizer.
                data.state = "closing"
                _atomic_write_text(path, data.model_dump_json())
            else:
                path.unlink()

    def review_evidence_snapshot(self, node: ClaimNode) -> dict[str, str]:
        root = self.evidence_root
        paths = {root / a.file for a in node.artifacts if a.file}
        receipt = select_claim_receipt(root, node.artifacts)
        if receipt:
            paths.update(root / name for name in receipt.source_sha256)
            paths.add(root / receipt.conventions_file)
        else:
            paths.add(root / load_lemmata_config(workspace_config_path(root)).paths.conventions_file)
        for receipts_rel in (TRACKED_RECEIPTS_REL, LOCAL_RECEIPTS_REL):
            paths.update((root / receipts_rel).glob("*.json"))
        return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                if path.is_file() else "absent" for path in paths}

    def publish_reviewed_claim(self, claim_id: str, expected_hash: str, cycle_id: str, *, rationale: str = "", status: EpistemicStatus = EpistemicStatus.ACCEPTED, evidence: dict[str, str] | None = None, expected_markdown_sha256: str | None = None) -> bool:
        path = self.project_root / LOCAL_STATE_DIR / "review_cycle.json"
        with self.mutation_lock(), self.review_cycle_lock():
            if not path.exists():
                return False
            data = ReviewCycleState.model_validate_json(path.read_text())
            if data.state != "active":
                return False
            current = self.get_node(claim_id)
            if data.cycle_id != cycle_id or current is None or current.semantic_sha256() != expected_hash:
                return False
            if current.kind == ClaimKind.QUESTION:
                return False
            if status == EpistemicStatus.ACCEPTED and evidence is not None and self.review_evidence_snapshot(current) != evidence:
                return False
            if status == EpistemicStatus.ACCEPTED and not rationale.strip():
                return False
            try:
                saved = self._upsert_node(current.model_copy(update={"status": status}),
                                  actor="lemmata-verifier", auto_propagate=False,
                                  expected_markdown_sha256=expected_markdown_sha256)
            except ClaimWriteConflict:
                return False
            if status == EpistemicStatus.ACCEPTED:
                from .observation import clear_own_drift, refresh_verified_baseline

                clear_own_drift(self, claim_id)
                refresh_verified_baseline(self, claim_id)
            if status in {EpistemicStatus.ACCEPTED, EpistemicStatus.DRAFT, EpistemicStatus.REFUTED}:
                from .crosscheck import record_crosscheck

                cc_outcome: Literal["clean", "discrepancy"] = (
                    "clean" if status == EpistemicStatus.ACCEPTED else "discrepancy"
                )
                cc_note = rationale.strip() or (
                    "" if cc_outcome == "clean" else "Recheck the evidence."
                )
                record_crosscheck(
                    self.project_root,
                    claim_id,
                    outcome=cc_outcome,
                    note=cc_note,
                    actor="lemmata-verifier",
                    engine=self,
                    allow_retired=True,
                )
            self.store.append_event(action="independent_review", actor="lemmata-verifier",
                payload={"claim_id": claim_id, "reviewed_sha256": expected_hash,
                         "published_sha256": saved.semantic_sha256(), "cycle_id": cycle_id,
                         "verdict": status.value, "rationale": rationale, "evidence_sha256": evidence})
            return True

    def upsert_node(self, node: ClaimNode, *, actor: str = "agent",
                    edges: list[KnowledgeEdge] | None = None, auto_propagate: bool = True,
                    preserve_visual_layout: bool = True, clear_card_template: bool = False,
                    expected_markdown_sha256: str | None = None,
                    editorial: bool = False) -> ClaimNode:
        """Keep interactive non-researcher writes `draft` across all claim kinds.

        The lock coordinates engine writers, including subprocess MCP servers. Raw Markdown
        edits remain human-owned input, not a sandboxed write interface.
        """
        path = self.project_root / LOCAL_STATE_DIR / "review_cycle.json"
        with self.mutation_lock(), self.review_cycle_lock():
            pending = (path.exists() and node.status == EpistemicStatus.ACCEPTED
                       and actor not in _RESEARCHER_ACTORS)
            if node.kind == ClaimKind.QUESTION and node.status == EpistemicStatus.ACCEPTED:
                node = node.model_copy(update={"status": EpistemicStatus.DRAFT})
            if node.kind == ClaimKind.NUMERIC:
                receipt = select_claim_receipt(self.evidence_root, node.artifacts)
                if receipt is not None and (
                    actor not in _RESEARCHER_ACTORS
                    or any(
                        a.role == "verification_receipt"
                        or (a.file and is_receipt_artifact_path(a.file))
                        for a in node.artifacts
                    )
                ):
                    promoted_rel = promote_receipt_to_tracked(self.project_root, receipt)
                    artifacts = [
                        a
                        for a in node.artifacts
                        if a.role != "verification_receipt"
                        and not (
                            a.file
                            and is_receipt_artifact_path(a.file)
                            and Path(a.file).stem == receipt.receipt_id
                        )
                    ]
                    artifacts.append(
                        ArtifactRef(
                            file=promoted_rel,
                            run_id=receipt.run_id,
                            role="verification_receipt",
                        )
                    )
                    node = node.model_copy(
                        update={
                            "artifacts": artifacts,
                            "conventions_sha256": receipt.conventions_sha256,
                        }
                    )
            if node.status == EpistemicStatus.ACCEPTED and actor not in _RESEARCHER_ACTORS:
                current = self.get_node(node.id)
                if pending or current is None or current.semantic_sha256() != node.semantic_sha256():
                    node = node.model_copy(update={"status": EpistemicStatus.DRAFT})
            saved = self._upsert_node(node, actor=actor, edges=edges, auto_propagate=auto_propagate,
                                      preserve_visual_layout=preserve_visual_layout,
                                      clear_card_template=clear_card_template,
                                      expected_markdown_sha256=expected_markdown_sha256,
                                      editorial=editorial)
            if pending:
                data = ReviewCycleState.model_validate_json(path.read_text())
                data.pending[saved.id] = saved.semantic_sha256()
                _atomic_write_text(path, data.model_dump_json())
            return saved

    def _upsert_node(
        self,
        node: ClaimNode,
        *,
        actor: str = "agent",
        edges: list[KnowledgeEdge] | None = None,
        auto_propagate: bool = True,
        preserve_visual_layout: bool = True,
        clear_card_template: bool = False,
        expected_markdown_sha256: str | None = None,
        editorial: bool = False,
    ) -> ClaimNode:
        validate_claim_id(node.id)
        now = datetime.now(UTC).isoformat(timespec="seconds")

        with self._change_scope() as (before_files, is_outer):
            self._check_claim_preimage(node.id, expected_markdown_sha256)
            existing = self._read_claim_for_mutation(node.id)
            if existing is not None:
                old_node, old_edges = existing
                final_edges = old_edges if edges is None else list(edges)
                updates: dict[str, Any] = {
                    "created_at": old_node.created_at,
                    "updated_at": now,
                }
                if preserve_visual_layout:
                    if node.layout_x is None and old_node.layout_x is not None:
                        updates["layout_x"] = old_node.layout_x
                    if node.layout_y is None and old_node.layout_y is not None:
                        updates["layout_y"] = old_node.layout_y
                    if node.cluster is None and old_node.cluster is not None:
                        updates["cluster"] = old_node.cluster
                    if node.color is None and old_node.color is not None:
                        updates["color"] = old_node.color
                    if not node.pinned_layout and old_node.pinned_layout:
                        updates["pinned_layout"] = True
                    if (
                        not clear_card_template
                        and node.card_template is None
                        and old_node.card_template is not None
                    ):
                        updates["card_template"] = old_node.card_template
                saved_node = node.model_copy(update=updates)
                old_sem = old_node.semantic_sha256()
                new_sem = saved_node.semantic_sha256()
                visual_only = old_sem == new_sem

                before_md = render_claim_markdown(old_node, old_edges)
                comparable_after_md = render_claim_markdown(
                    saved_node.model_copy(update={"updated_at": old_node.updated_at}),
                    final_edges,
                )
                if before_md == comparable_after_md:
                    if self._defer_staleness_depth > 0:
                        self._batch_written_ids.add(old_node.id)
                    return old_node

                before_obs = self._obs_json_snapshot() if is_outer else {}
                self._snapshot_claim_before_write(saved_node.id)

                content_changed = _content_sha256(old_node) != _content_sha256(saved_node)
                invalidating_status = saved_node.status in INVALIDATING_STATUSES
                effective_editorial = bool(editorial and not invalidating_status)
                if invalidating_status:
                    chg_sev: str | None = "hard"
                    chg_reason = f"status_changed:{saved_node.status.value}"
                elif content_changed and not effective_editorial:
                    chg_sev = "soft"
                    chg_reason = f"semantic_change:{saved_node.id}"
                else:
                    chg_sev = None
                    chg_reason = ""

                became_verified = (
                    saved_node.status == EpistemicStatus.ACCEPTED
                    and old_node.status != EpistemicStatus.ACCEPTED
                )
                refresh_working_baseline = (
                    is_active_draft(saved_node)
                    and content_changed
                    and not effective_editorial
                )
                refresh_own_baseline = (
                    is_active_verified(saved_node)
                    and (became_verified or (content_changed and not effective_editorial))
                ) or refresh_working_baseline

                self._check_claim_preimage(node.id, expected_markdown_sha256)
                if became_verified or (content_changed and not effective_editorial and is_active_verified(saved_node)):
                    from .observation import clear_own_drift

                    clear_own_drift(self, saved_node.id)
                self._write_claim(
                    saved_node,
                    final_edges,
                    editorial=effective_editorial,
                    change_severity=chg_sev,
                    change_reason=chg_reason,
                    refresh_baseline=refresh_own_baseline,
                )
                if self._defer_staleness_depth > 0:
                    self._batch_written_ids.add(saved_node.id)
                with self._connect() as conn:
                    self._index_claim(conn, saved_node, final_edges)

                if visual_only:
                    self.store.append_event(
                        action="update_visual_layout",
                        actor=actor,
                        payload={
                            "claim_id": saved_node.id,
                            "semantic_sha256": new_sem,
                            "layout_x": saved_node.layout_x,
                            "layout_y": saved_node.layout_y,
                            "cluster": saved_node.cluster,
                            "color": saved_node.color,
                            "pinned_layout": saved_node.pinned_layout,
                            "card_template": (
                                saved_node.card_template.value
                                if saved_node.card_template is not None
                                else None
                            ),
                        },
                    )
                    if is_outer and before_files:
                        self._record_change(
                            actor=actor,
                            action="update_claim",
                            summary=f"Updated '{saved_node.title}'",
                            affected_nodes=[saved_node.id],
                            affected_titles=[saved_node.title],
                            node_actions={saved_node.id: "updated"},
                            before_files=before_files,
                        )
                    return saved_node

                self.store.append_event(
                    action="upsert_node",
                    actor=actor,
                    payload={
                        "claim_id": saved_node.id,
                        "created": False,
                        "prev_semantic_sha256": old_sem,
                        "semantic_sha256": new_sem,
                        "status": saved_node.status.value,
                        "editorial": effective_editorial,
                    },
                )

                should_propagate = auto_propagate and (
                    (content_changed and not effective_editorial) or invalidating_status
                )
                if should_propagate:
                    prop_sev: StalenessSeverity = "hard" if invalidating_status else "soft"
                    reason = (
                        f"status_changed:{saved_node.status.value}"
                        if invalidating_status
                        else f"semantic_change:{saved_node.id}"
                    )
                    if self._defer_staleness_depth > 0:
                        self._deferred_staleness_triggers.append(
                            (saved_node.id, reason, actor, prop_sev)
                        )
                    else:
                        self.propagate_staleness(
                            saved_node.id, reason=reason, actor=actor, severity=prop_sev
                        )

                if is_outer and before_files:
                    obs_effects = (
                        self._build_obs_batch_effect(before_obs)
                        if effective_editorial or became_verified or refresh_working_baseline
                        else []
                    )
                    affected = [saved_node.id] + [
                        cid for cid in before_files if cid != saved_node.id
                    ]
                    titles = [
                        saved_node.title if cid == saved_node.id else self._title_for_claim(cid)
                        for cid in affected
                    ]
                    node_actions: dict[str, Literal["added", "updated", "removed", "linked"]] = {
                        cid: "updated" for cid in affected
                    }
                    self._record_change(
                        actor=actor,
                        action="update_claim",
                        summary=f"Updated '{saved_node.title}'",
                        affected_nodes=affected,
                        affected_titles=titles,
                        node_actions=node_actions,
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
                return saved_node

            final_edges = list(edges) if edges is not None else []
            saved_node = node.model_copy(update={"updated_at": now})
            self._snapshot_claim_before_write(saved_node.id)
            self._check_claim_preimage(node.id, expected_markdown_sha256)
            self._write_claim(
                saved_node,
                final_edges,
                refresh_baseline=is_active_verified(saved_node) or is_active_draft(saved_node),
            )
            if self._defer_staleness_depth > 0:
                self._batch_written_ids.add(saved_node.id)
            with self._connect() as conn:
                self._index_claim(conn, saved_node, final_edges)
            self.store.append_event(
                action="upsert_node",
                actor=actor,
                payload={
                    "claim_id": saved_node.id,
                    "created": True,
                    "semantic_sha256": saved_node.semantic_sha256(),
                    "status": saved_node.status.value,
                },
            )
            if is_outer and before_files:
                self._record_change(
                    actor=actor,
                    action="create_claim",
                    summary=f"Created '{saved_node.title}'",
                    affected_nodes=[saved_node.id],
                    affected_titles=[saved_node.title],
                    node_actions={saved_node.id: "added"},
                    before_files=before_files,
                )
            return saved_node

    def update_visual_layout(
        self,
        claim_id: str,
        *,
        layout_x: float | None = _UNSET,
        layout_y: float | None = _UNSET,
        cluster: str | None = _UNSET,
        color: str | None = _UNSET,
        pinned_layout: bool | None = _UNSET,
        card_template: CardTemplate | str | None = _UNSET,
        actor: str = "ui",
    ) -> ClaimNode:
        """Modify ONLY visual fields (`forest` isolation): guarantees unchanged semantic hash & zero staleness."""
        with self.mutation_lock():
            existing = self._read_claim_for_mutation(claim_id)
            if existing is None:
                raise KeyError(f"Claim '{claim_id}' does not exist")
            node, _ = existing
            old_cluster = node.cluster
            updates: dict[str, Any] = {}
            if layout_x is not _UNSET:
                updates["layout_x"] = layout_x
            if layout_y is not _UNSET:
                updates["layout_y"] = layout_y
            if cluster is not _UNSET:
                updates["cluster"] = cluster
            if color is not _UNSET:
                updates["color"] = color
            if pinned_layout is not _UNSET:
                updates["pinned_layout"] = bool(pinned_layout)
            if card_template is not _UNSET:
                updates["card_template"] = parse_card_template(card_template)
            updated = node.model_copy(update=updates)
            with self._change_scope() as (before_files, is_outer):
                saved = self.upsert_node(
                    updated,
                    actor=actor,
                    auto_propagate=True,
                    preserve_visual_layout=False,
                )
                if is_outer and before_files:
                    if cluster is not _UNSET and saved.cluster != old_cluster:
                        target_section = saved.cluster or "General"
                        action = "move_section"
                        summary = f"Moved '{saved.title}' to section '{target_section}'"
                    else:
                        action = "update_claim"
                        summary = f"Updated layout for '{saved.title}'"
                    self._record_change(
                        actor=actor,
                        action=action,
                        summary=summary,
                        affected_nodes=[saved.id],
                        affected_titles=[saved.title],
                        node_actions={saved.id: "updated"},
                        before_files=before_files,
                    )
                return saved

    def move_claims_cluster(
        self,
        claim_ids: Sequence[str],
        cluster: str | None,
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Move multiple claims to one visual section in a single reversible `change_batch`."""
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = validate_claim_id(str(raw_cid).strip())
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        cluster_val = cluster.strip() if isinstance(cluster, str) and cluster.strip() else None
        if not ordered_ids:
            return {"updated_ids": [], "cluster": cluster_val, "change_id": None}

        with self.mutation_lock():
            for cid in ordered_ids:
                if self._read_claim_for_mutation(cid) is None:
                    raise KeyError(f"Claim '{cid}' does not exist")

            updated_ids: list[str] = []
            target_label = cluster_val or "General"
            with self.change_batch(actor=actor, action="move_section") as batch:
                for cid in ordered_ids:
                    existing = self._read_claim_for_mutation(cid)
                    if existing is None:
                        continue
                    if existing[0].cluster != cluster_val:
                        self.update_visual_layout(cid, cluster=cluster_val, actor=actor)
                        updated_ids.append(cid)
                noun = "claim" if len(updated_ids) == 1 else "claims"
                batch["summary"] = f"Moved {len(updated_ids)} {noun} to section '{target_label}'"
                batch["affected_nodes"] = list(updated_ids)

            return {
                "updated_ids": updated_ids,
                "cluster": cluster_val,
                "change_id": self.last_change_id if updated_ids else None,
            }

    def mark_claim_stale(
        self,
        claim_id: str,
        *,
        reason: str = "Marked stale by researcher",
        actor: str = "human",
    ) -> StalenessReport:
        """Mark an active claim `STALE` and propagate staleness to all downstream dependents."""
        with self.mutation_lock():
            validate_claim_id(claim_id)
            existing = self._read_claim_for_mutation(claim_id)
            if existing is None:
                raise KeyError(f"Claim '{claim_id}' does not exist")
            node, edges = existing
            if node.priority == ClaimPriority.ARCHIVED:
                raise ValueError(f"Cannot mark archived claim '{claim_id}' stale")
            if node.status in {
                EpistemicStatus.REFUTED,
                EpistemicStatus.SUPERSEDED,
                EpistemicStatus.QUARANTINED,
            }:
                raise ValueError(f"Cannot mark {node.status.value} claim '{claim_id}' stale")

            previous_status = node.status
            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                if node.status != EpistemicStatus.STALE:
                    self._snapshot_claim_before_write(claim_id)
                    pre_flip_sha = node.semantic_sha256()
                    now = datetime.now(UTC).isoformat(timespec="seconds")
                    stale_node = node.model_copy(
                        update={"status": EpistemicStatus.STALE, "updated_at": now}
                    )
                    self._write_claim(
                        stale_node,
                        edges,
                        change_severity="hard",
                        change_reason=reason,
                        refresh_baseline=False,
                    )
                    with self._connect() as conn:
                        self._index_claim(conn, stale_node, edges)
                    self._preserve_curator_watermarks_for_status_flips(
                        {claim_id: (pre_flip_sha, stale_node)}
                    )

                from .observation import record_own_drift

                record_own_drift(
                    self,
                    claim_id,
                    DriftCause(
                        kind="explicit_stale",
                        severity="hard",
                        source_id=claim_id,
                        detail=reason,
                    ),
                )

                self.store.append_event(
                    action="mark_claim_stale",
                    actor=actor,
                    payload={
                        "claim_id": claim_id,
                        "previous_status": previous_status.value,
                        "reason": reason,
                    },
                )
                report = self.propagate_staleness(
                    claim_id, reason=reason, actor=actor, severity="hard"
                )
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and (before_files or obs_effects):
                    affected = (
                        [claim_id] if claim_id in before_files or obs_effects else []
                    ) + sorted(cid for cid in before_files if cid != claim_id)
                    titles = [
                        node.title if cid == claim_id else self._title_for_claim(cid)
                        for cid in affected
                    ]
                    downstream_n = len(set(report.directly_affected) | set(report.indirectly_affected))
                    if claim_id in before_files:
                        suffix = f" ({downstream_n} downstream flagged)" if downstream_n > 0 else ""
                        summary = f"Marked '{node.title}' stale{suffix}"
                    else:
                        noun = "claim" if downstream_n == 1 else "claims"
                        summary = (
                            f"Propagated staleness from '{node.title}' ({downstream_n} downstream {noun})"
                        )
                    self._record_change(
                        actor=actor,
                        action="mark_stale",
                        summary=summary,
                        affected_nodes=affected,
                        affected_titles=titles,
                        node_actions={cid: "updated" for cid in affected},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
                return report

    def mark_claims_stale(
        self,
        claim_ids: Sequence[str],
        *,
        reason: str = "Marked stale by researcher",
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Mark multiple eligible claims stale in one reversible `change_batch`."""
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = validate_claim_id(str(raw_cid).strip())
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        if not ordered_ids:
            return {
                "marked_ids": [],
                "skipped_ids": [],
                "directly_affected": [],
                "indirectly_affected": [],
                "change_id": None,
            }

        with self.mutation_lock():
            eligible_ids: list[str] = []
            skipped_ids: list[str] = []
            for cid in ordered_ids:
                existing = self._read_claim_for_mutation(cid)
                if existing is None:
                    raise KeyError(f"Claim '{cid}' does not exist")
                node, _ = existing
                if node.priority == ClaimPriority.ARCHIVED or node.status in {
                    EpistemicStatus.REFUTED,
                    EpistemicStatus.SUPERSEDED,
                    EpistemicStatus.QUARANTINED,
                }:
                    skipped_ids.append(cid)
                else:
                    eligible_ids.append(cid)

            if not eligible_ids:
                return {
                    "marked_ids": [],
                    "skipped_ids": skipped_ids,
                    "directly_affected": [],
                    "indirectly_affected": [],
                    "change_id": None,
                }

            direct_all: set[str] = set()
            indirect_all: set[str] = set()
            with self.change_batch(actor=actor, action="mark_stale") as batch:
                before_obs = self._obs_json_snapshot()
                for cid in eligible_ids:
                    rep = self.mark_claim_stale(cid, reason=reason, actor=actor)
                    direct_all.update(rep.directly_affected)
                    indirect_all.update(rep.indirectly_affected)
                obs_effects = self._build_obs_batch_effect(before_obs)
                noun = "claim" if len(eligible_ids) == 1 else "claims"
                downstream = (direct_all | indirect_all) - set(eligible_ids)
                suffix = f" ({len(downstream)} downstream flagged)" if downstream else ""
                batch["summary"] = f"Marked {len(eligible_ids)} {noun} stale{suffix}"
                batch["affected_nodes"] = list(dict.fromkeys([*eligible_ids, *sorted(downstream)]))
                batch["batch_effects"] = obs_effects

            return {
                "marked_ids": eligible_ids,
                "skipped_ids": skipped_ids,
                "directly_affected": sorted(direct_all),
                "indirectly_affected": sorted(indirect_all - direct_all),
                "change_id": self.last_change_id,
            }

    def accept_claim(
        self,
        claim_id: str,
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Accept a reviewed non-question claim as `ACCEPTED`, or confirm a derived-stale claim without rewriting Markdown."""
        with self.mutation_lock():
            validate_claim_id(claim_id)
            with self._change_scope() as (before_files, is_outer):
                existing = self.store.read_claim(claim_id)
                if existing is None:
                    raise ValueError(f"Claim '{claim_id}' does not exist")
                node, edges = existing
                if node.kind == ClaimKind.QUESTION:
                    raise ValueError("Question claims cannot be accepted")

                from .crosscheck import (
                    crosscheck_context_sha256,
                    repin_clean_crosscheck_if_matching,
                )
                from .observation import clear_own_drift, load_state, refresh_verified_baseline

                nodes_before, _, edges_before = self._load_graph_snapshot_unlocked()
                obs_before = load_state(self.project_root)
                before_map = evaluate_graph_staleness(nodes_before, edges_before, obs_before)
                before_st = before_map.get(claim_id, ClaimStaleness(claim_id=claim_id))
                pre_ctx_sha = crosscheck_context_sha256(
                    claim_id, nodes_before, edges_before, obs_before
                )

                if node.status == EpistemicStatus.ACCEPTED and before_st.level != "direct":
                    return {
                        "claim_id": node.id,
                        "status": node.status.value,
                        "confirmed_staleness": False,
                        "cleared_indirect": [],
                        "change_id": self.last_change_id,
                    }

                before_obs = self._obs_json_snapshot() if is_outer else {}

                if node.status == EpistemicStatus.ACCEPTED and before_st.level == "direct":
                    clear_own_drift(self, claim_id)
                    refresh_verified_baseline(
                        self, claim_id, nodes=nodes_before, all_edges=edges_before
                    )
                    obs_after = load_state(self.project_root)
                    post_ctx_sha = crosscheck_context_sha256(
                        claim_id, nodes_before, edges_before, obs_after
                    )
                    repin_clean_crosscheck_if_matching(
                        self.project_root,
                        claim_id,
                        old_revision=pre_ctx_sha,
                        new_revision=post_ctx_sha,
                    )
                    after_map = evaluate_graph_staleness(nodes_before, edges_before, obs_after)
                    cleared_indirect = sorted(
                        cid
                        for cid, st in before_map.items()
                        if st.level == "indirect"
                        and after_map.get(cid, ClaimStaleness(claim_id=cid)).level == "fresh"
                    )
                    self.store.append_event(
                        action="accept_claim",
                        actor=actor,
                        payload={
                            "claim_id": claim_id,
                            "previous_status": node.status.value,
                            "status": EpistemicStatus.ACCEPTED.value,
                            "confirmed_staleness": True,
                            "cleared_indirect": cleared_indirect,
                        },
                    )
                    obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                    if is_outer and obs_effects:
                        self._record_change(
                            actor=actor,
                            action="accept_claim",
                            summary=f"Confirmed '{node.title}'",
                            affected_nodes=[claim_id],
                            affected_titles=[node.title],
                            node_actions={claim_id: "updated"},
                            before_files={},
                            batch_effects=obs_effects,
                        )
                    return {
                        "claim_id": node.id,
                        "status": node.status.value,
                        "confirmed_staleness": True,
                        "cleared_indirect": cleared_indirect,
                        "change_id": self.last_change_id,
                    }

                previous_status = node.status
                self._snapshot_claim_before_write(claim_id)
                now = datetime.now(UTC).isoformat(timespec="seconds")
                updated = node.model_copy(
                    update={"status": EpistemicStatus.ACCEPTED, "updated_at": now}
                )
                nodes_after = {**nodes_before, claim_id: updated}
                edges_after = edges_before
                self._write_claim(
                    updated,
                    edges,
                    refresh_baseline=False,
                    nodes=nodes_after,
                    all_edges=edges_after,
                )
                with self._connect() as conn:
                    self._index_claim(conn, updated, edges)
                    conn.execute(
                        "INSERT OR REPLACE INTO meta (key, value) VALUES ('claims_fingerprint', ?)",
                        (self._claims_dir_fingerprint(),),
                    )
                clear_own_drift(self, claim_id)
                refresh_verified_baseline(
                    self, claim_id, nodes=nodes_after, all_edges=edges_after
                )
                obs_after = load_state(self.project_root)
                post_ctx_sha = crosscheck_context_sha256(
                    claim_id, nodes_after, edges_after, obs_after
                )
                repin_clean_crosscheck_if_matching(
                    self.project_root,
                    claim_id,
                    old_revision=pre_ctx_sha,
                    new_revision=post_ctx_sha,
                )
                after_map = evaluate_graph_staleness(nodes_after, edges_after, obs_after)
                cleared_indirect = sorted(
                    cid
                    for cid, st in before_map.items()
                    if st.level == "indirect"
                    and after_map.get(cid, ClaimStaleness(claim_id=cid)).level == "fresh"
                )
                confirmed = bool(previous_status == EpistemicStatus.STALE)
                self.store.append_event(
                    action="accept_claim",
                    actor=actor,
                    payload={
                        "claim_id": claim_id,
                        "previous_status": previous_status.value,
                        "status": updated.status.value,
                        "confirmed_staleness": confirmed,
                        "cleared_indirect": cleared_indirect,
                    },
                )
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and (before_files or obs_effects):
                    self._record_change(
                        actor=actor,
                        action="accept_claim",
                        summary=f"Accepted '{updated.title}'",
                        affected_nodes=[claim_id],
                        affected_titles=[updated.title],
                        node_actions={claim_id: "updated"},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
                return {
                    "claim_id": updated.id,
                    "status": updated.status.value,
                    "confirmed_staleness": confirmed,
                    "cleared_indirect": cleared_indirect,
                    "change_id": self.last_change_id,
                }

    def accept_claims(
        self,
        claim_ids: Sequence[str],
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Batch-accept multiple non-question claims in one reversible `change_batch` entry."""
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = validate_claim_id(str(raw_cid).strip())
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        if not ordered_ids:
            return {
                "accepted_ids": [],
                "skipped_ids": [],
                "cleared_indirect": [],
                "change_id": None,
            }

        with self.mutation_lock():
            initial_claims: dict[str, tuple[ClaimNode, list[KnowledgeEdge]]] = {}
            for cid in ordered_ids:
                existing = self.store.read_claim(cid)
                if existing is None:
                    raise ValueError(f"Claim '{cid}' does not exist")
                if existing[0].kind == ClaimKind.QUESTION:
                    raise ValueError(f"Question claim '{cid}' cannot be accepted")
                initial_claims[cid] = existing

            accepted_ids: list[str] = []
            skipped_ids: list[str] = []
            cleared_indirect: set[str] = set()

            with self.change_batch(actor=actor, action="accept_claim") as batch:
                before_obs = self._obs_json_snapshot()
                for cid in ordered_ids:
                    before_status = initial_claims[cid][0].status
                    res = self.accept_claim(cid, actor=actor)
                    did_change = (
                        before_status != EpistemicStatus.ACCEPTED
                        or bool(res.get("confirmed_staleness"))
                    )
                    if did_change:
                        accepted_ids.append(cid)
                        cleared_indirect.update(res.get("cleared_indirect") or [])
                    else:
                        skipped_ids.append(cid)
                obs_effects = self._build_obs_batch_effect(before_obs)
                noun = "claim" if len(accepted_ids) == 1 else "claims"
                batch["summary"] = f"Accepted {len(accepted_ids)} {noun}"
                batch["affected_nodes"] = list(accepted_ids)
                batch["batch_effects"] = obs_effects

            return {
                "accepted_ids": accepted_ids,
                "skipped_ids": skipped_ids,
                "cleared_indirect": sorted(cleared_indirect),
                "change_id": self.last_change_id if accepted_ids else None,
            }

    def set_claim_priority(
        self,
        claim_id: str,
        priority: ClaimPriority | str,
        *,
        actor: str = "human",
    ) -> ClaimNode:
        """Update a claim's narrative priority without triggering staleness."""
        with self.mutation_lock():
            validate_claim_id(claim_id)
            parsed_priority = parse_claim_priority(priority)
            existing = self._read_claim_for_mutation(claim_id)
            if existing is None:
                raise KeyError(f"Claim '{claim_id}' does not exist")
            node, edges = existing

            new_spine_order: int | None = None if parsed_priority != ClaimPriority.CORE else node.spine_order
            changed = node.priority != parsed_priority or node.spine_order != new_spine_order
            if not changed:
                return node
            with self._change_scope() as (before_files, is_outer):
                self._snapshot_claim_before_write(claim_id)
                now = datetime.now(UTC).isoformat(timespec="seconds")
                updated = node.model_copy(
                    update={
                        "priority": parsed_priority,
                        "spine_order": new_spine_order,
                        "curated_by": actor,
                        "updated_at": now,
                    }
                )
                self._write_claim(updated, edges)
                with self._connect() as conn:
                    self._index_claim(conn, updated, edges)
                self.store.append_event(
                    action="set_claim_priority",
                    actor=actor,
                    payload={
                        "claim_id": claim_id,
                        "previous_priority": node.priority.value,
                        "priority": parsed_priority.value,
                        "spine_order": new_spine_order,
                    },
                )
                if is_outer and before_files:
                    self._record_change(
                        actor=actor,
                        action="set_role",
                        summary=f"Set '{updated.title}' role to {parsed_priority.value}",
                        affected_nodes=[claim_id],
                        affected_titles=[updated.title],
                        node_actions={claim_id: "updated"},
                        before_files=before_files,
                    )
                return updated

    def set_claims_priority(
        self,
        claim_ids: Sequence[str],
        priority: ClaimPriority | str,
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Set narrative priority for multiple claims in one reversible `change_batch`."""
        parsed_priority = parse_claim_priority(priority)
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = validate_claim_id(str(raw_cid).strip())
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        if not ordered_ids:
            return {"updated_ids": [], "priority": parsed_priority.value, "change_id": None}

        with self.mutation_lock():
            for cid in ordered_ids:
                if self._read_claim_for_mutation(cid) is None:
                    raise KeyError(f"Claim '{cid}' does not exist")

            updated_ids: list[str] = []
            with self.change_batch(actor=actor, action="set_role") as batch:
                for cid in ordered_ids:
                    before = self._read_claim_for_mutation(cid)
                    if before is None:
                        continue
                    prev_prio = before[0].priority
                    prev_spine = before[0].spine_order
                    saved = self.set_claim_priority(cid, parsed_priority, actor=actor)
                    if saved.priority != prev_prio or saved.spine_order != prev_spine:
                        updated_ids.append(cid)
                noun = "claim" if len(updated_ids) == 1 else "claims"
                batch["summary"] = f"Set {len(updated_ids)} {noun} role to {parsed_priority.value}"
                batch["affected_nodes"] = list(updated_ids)

            return {
                "updated_ids": updated_ids,
                "priority": parsed_priority.value,
                "change_id": self.last_change_id if updated_ids else None,
            }

    def rename_cluster(
        self,
        old_cluster: str,
        new_cluster: str,
        *,
        actor: str = "human",
    ) -> list[str]:
        """Rename a visual cluster label across all matching claims with zero semantic staleness."""
        with self.mutation_lock():
            old_name = old_cluster.strip()
            new_name = new_cluster.strip()
            if not old_name or not new_name:
                raise ValueError("Both old_cluster and new_cluster must be non-empty strings")
            if old_name == new_name:
                return []

            old_key = _normalize_section_key(old_name)
            old_slug = _section_slug(old_name)
            all_nodes = self.list_nodes()
            title_by_id = {n.id: n.title for n in all_nodes}
            matching = sorted(
                n.id
                for n in all_nodes
                if (
                    _normalize_section_key(_effective_section_label(n)) == old_key
                    or (bool(old_slug) and _section_slug(_effective_section_label(n)) == old_slug)
                )
            )
            with self._change_scope() as (before_files, is_outer):
                for cid in matching:
                    self.update_visual_layout(cid, cluster=new_name, actor=actor)
                if matching:
                    self.store.append_event(
                        action="rename_cluster",
                        actor=actor,
                        payload={
                            "old_cluster": old_name,
                            "new_cluster": new_name,
                            "claim_ids": matching,
                        },
                    )
                if is_outer and before_files:
                    affected = [cid for cid in matching if cid in before_files]
                    noun = "claim" if len(affected) == 1 else "claims"
                    self._record_change(
                        actor=actor,
                        action="rename_section",
                        summary=f"Renamed section '{old_name}' to '{new_name}' ({len(affected)} {noun})",
                        affected_nodes=affected,
                        affected_titles=[title_by_id.get(cid, cid) for cid in affected],
                        node_actions={cid: "updated" for cid in affected},
                        before_files=before_files,
                    )
            return matching

    def merge_clusters(
        self,
        source_clusters: Sequence[str],
        target_cluster: str,
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Merge claims from one or more visual sections into `target_cluster` in one `change_batch`."""
        new_name = target_cluster.strip()
        if not new_name:
            raise ValueError("target_cluster must be a non-empty string")
        cleaned_sources = [str(s).strip() for s in source_clusters if isinstance(s, str) and str(s).strip()]
        if not cleaned_sources:
            return {"updated_ids": [], "updated_count": 0, "target_cluster": new_name, "change_id": None}

        source_keys = {_normalize_section_key(s) for s in cleaned_sources}
        source_slugs = {slug for s in cleaned_sources if (slug := _section_slug(s))}

        with self.mutation_lock():
            all_nodes = self.list_nodes()
            matching = sorted(
                n.id
                for n in all_nodes
                if (
                    _normalize_section_key(_effective_section_label(n)) in source_keys
                    or (_section_slug(_effective_section_label(n)) in source_slugs)
                )
            )
            updated_ids: list[str] = []
            with self.change_batch(actor=actor, action="merge_sections") as batch:
                for cid in matching:
                    existing = self._read_claim_for_mutation(cid)
                    if existing is None:
                        continue
                    if existing[0].cluster != new_name:
                        self.update_visual_layout(cid, cluster=new_name, actor=actor)
                        updated_ids.append(cid)
                if updated_ids:
                    self.store.append_event(
                        action="merge_clusters",
                        actor=actor,
                        payload={
                            "source_clusters": cleaned_sources,
                            "target_cluster": new_name,
                            "claim_ids": updated_ids,
                        },
                    )
                sec_noun = "section" if len(cleaned_sources) == 1 else "sections"
                noun = "claim" if len(updated_ids) == 1 else "claims"
                batch["summary"] = (
                    f"Merged {len(cleaned_sources)} {sec_noun} into '{new_name}' "
                    f"({len(updated_ids)} {noun})"
                )
                batch["affected_nodes"] = list(updated_ids)

            return {
                "updated_ids": updated_ids,
                "updated_count": len(updated_ids),
                "target_cluster": new_name,
                "change_id": self.last_change_id if updated_ids else None,
            }

    def add_edge(self, edge: KnowledgeEdge, *, actor: str = "agent", expected_markdown_sha256: str | None = None) -> KnowledgeEdge:
        """Add or update a directed typed edge on `edge.source`'s canonical Markdown file."""
        with self.mutation_lock():
            validate_claim_id(edge.source)
            validate_claim_id(edge.target)
            self._check_claim_preimage(edge.source, expected_markdown_sha256)
            existing = self._read_claim_for_mutation(edge.source)
            if existing is None:
                raise KeyError(f"Source claim '{edge.source}' does not exist")
            node, edges = existing
            already_identical = any(
                e.source == edge.source
                and e.target == edge.target
                and e.kind == edge.kind
                and float(e.valence) == float(edge.valence)
                and e.note == edge.note
                for e in edges
            )
            if already_identical:
                return edge

            filtered = [
                e
                for e in edges
                if not (
                    e.source == edge.source
                    and e.target == edge.target
                    and e.kind == edge.kind
                )
            ]
            filtered.append(edge)
            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                self._snapshot_claim_before_write(edge.source)
                self._check_claim_preimage(edge.source, expected_markdown_sha256)
                from .observation import record_edge_addition

                self.store.write_claim(node, filtered)
                record_edge_addition(self, node.id, node, filtered)
                with self._connect() as conn:
                    self._index_claim(conn, node, filtered)
                self.store.append_event(
                    action="add_edge",
                    actor=actor,
                    payload=edge.model_dump(mode="json"),
                )
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and before_files:
                    tgt_title = self._title_for_claim(edge.target)
                    self._record_change(
                        actor=actor,
                        action="add_edge",
                        summary=f"Linked '{node.title}' ({edge.kind.value.replace('_', ' ')}) '{tgt_title}'",
                        affected_nodes=[edge.source, edge.target],
                        affected_titles=[node.title, tgt_title],
                        node_actions={edge.source: "linked", edge.target: "linked"},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
            return edge

    def remove_edge(
        self,
        source: str,
        target: str,
        kind: EdgeKind | str,
        *,
        actor: str = "researcher",
        expected_markdown_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Directly remove a directed edge from `source`'s Markdown file and record undo history."""
        with self.mutation_lock():
            validate_claim_id(source)
            validate_claim_id(target)
            self._check_claim_preimage(source, expected_markdown_sha256)
            ekind = kind if isinstance(kind, EdgeKind) else EdgeKind(str(kind).strip())
            existing = self._read_claim_for_mutation(source)
            if existing is None:
                raise KeyError(f"Source claim '{source}' does not exist")
            node, edges = existing
            remaining = [
                e
                for e in edges
                if not (e.source == source and e.target == target and e.kind == ekind)
            ]
            if len(remaining) == len(edges):
                raise KeyError(f"Edge {source} -[{ekind.value}]-> {target} does not exist")

            change_id = ""
            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                self._snapshot_claim_before_write(source)
                self._check_claim_preimage(source, expected_markdown_sha256)
                from .observation import record_edge_removal

                self.store.write_claim(node, remaining)
                record_edge_removal(self, node.id, node, remaining)
                self.store.append_event(
                    action="remove_edge",
                    actor=actor,
                    payload={"source": source, "target": target, "kind": ekind.value},
                )
                self.rebuild_index()
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and before_files:
                    tgt_title = self._title_for_claim(target)
                    entry = self._record_change(
                        actor=actor,
                        action="remove_edge",
                        summary=(
                            f"Removed {ekind.value.replace('_', ' ')} link from "
                            f"'{node.title}' to '{tgt_title}'"
                        ),
                        affected_nodes=[source, target],
                        affected_titles=[node.title, tgt_title],
                        node_actions={source: "updated", target: "linked"},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
                    change_id = entry.change_id
            return {
                "removed": True,
                "source": source,
                "target": target,
                "kind": ekind.value,
                "change_id": change_id,
            }

    def remove_edges(
        self,
        edges: Sequence[tuple[str, str, EdgeKind | str]],
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Remove multiple directed edges in one reversible `change_batch`."""
        normalized: list[tuple[str, str, EdgeKind]] = []
        seen: set[tuple[str, str, str]] = set()
        for src_raw, tgt_raw, kind_raw in edges:
            src = validate_claim_id(str(src_raw).strip())
            tgt = validate_claim_id(str(tgt_raw).strip())
            ekind = kind_raw if isinstance(kind_raw, EdgeKind) else EdgeKind(str(kind_raw).strip())
            key = (src, tgt, ekind.value)
            if key not in seen:
                seen.add(key)
                normalized.append((src, tgt, ekind))
        if not normalized:
            return {"removed_count": 0, "edges": [], "change_id": None}

        with self.mutation_lock():
            removed_list: list[dict[str, str]] = []
            affected_nodes: list[str] = []
            with self.change_batch(actor=actor, action="remove_edge") as batch:
                before_obs = self._obs_json_snapshot()
                for src, tgt, ekind in normalized:
                    self.remove_edge(src, tgt, ekind, actor=actor)
                    removed_list.append({"source": src, "target": tgt, "kind": ekind.value})
                    affected_nodes.extend([src, tgt])
                obs_effects = self._build_obs_batch_effect(before_obs)
                noun = "link" if len(removed_list) == 1 else "links"
                batch["summary"] = f"Removed {len(removed_list)} {noun}"
                batch["affected_nodes"] = list(dict.fromkeys(affected_nodes))
                batch["batch_effects"] = obs_effects

            return {
                "removed_count": len(removed_list),
                "edges": removed_list,
                "change_id": self.last_change_id if removed_list else None,
            }

    def delete_claim(
        self,
        claim_id: str,
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Directly delete a claim and strip all incoming edges pointing to it with full undo snapshot."""
        with self.mutation_lock():
            validate_claim_id(claim_id)
            nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
            if claim_id not in nodes_by_id:
                raise KeyError(f"Claim '{claim_id}' does not exist")

            target_node = nodes_by_id[claim_id]
            removed_incoming = 0
            modified_neighbors: list[str] = []

            with self._change_scope() as (before_files, is_outer):
                self._snapshot_claim_before_write(claim_id)
                for other_id, other_edges in sorted(edges_by_source.items()):
                    if other_id == claim_id:
                        continue
                    remaining = [e for e in other_edges if e.target != claim_id]
                    if len(remaining) != len(other_edges):
                        removed_incoming += len(other_edges) - len(remaining)
                        self._snapshot_claim_before_write(other_id)
                        self._write_claim(nodes_by_id[other_id], remaining)
                        modified_neighbors.append(other_id)

                removed_outgoing = len(edges_by_source.get(claim_id, []))
                removed_edges = removed_incoming + removed_outgoing
                self._delete_claim(claim_id)
                self.store.append_event(
                    action="delete_claim",
                    actor=actor,
                    payload={
                        "claim_id": claim_id,
                        "title": target_node.title,
                        "removed_edges": removed_edges,
                        "removed_incoming_edges": removed_incoming,
                        "modified_neighbors": modified_neighbors,
                    },
                )
                self.rebuild_index()

                change_id = ""
                if is_outer and before_files:
                    link_suffix = (
                        f" and {removed_edges} link{'s' if removed_edges != 1 else ''}"
                        if removed_edges > 0
                        else ""
                    )
                    entry = self._record_change(
                        actor=actor,
                        action="delete_claim",
                        summary=f"Deleted '{target_node.title}'{link_suffix}",
                        affected_nodes=[claim_id],
                        affected_titles=[target_node.title],
                        node_actions={claim_id: "removed"},
                        before_files=before_files,
                    )
                    change_id = entry.change_id

            return {
                "deleted_id": claim_id,
                "removed_edges": removed_edges,
                "change_id": change_id,
            }

    def delete_claims(
        self,
        claim_ids: Sequence[str],
        *,
        actor: str = "researcher",
    ) -> dict[str, Any]:
        """Delete multiple claims and their incident edges in one reversible `change_batch`."""
        ordered_ids: list[str] = []
        seen: set[str] = set()
        for raw_cid in claim_ids:
            cid = validate_claim_id(str(raw_cid).strip())
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)
        if not ordered_ids:
            return {"deleted_ids": [], "removed_edges": 0, "change_id": None}

        with self.mutation_lock():
            nodes_by_id, _, _ = self._load_graph_snapshot()
            for cid in ordered_ids:
                if cid not in nodes_by_id:
                    raise KeyError(f"Claim '{cid}' does not exist")

            total_removed_edges = 0
            deleted_ids: list[str] = []
            with self.change_batch(actor=actor, action="delete_claim") as batch:
                for cid in ordered_ids:
                    res = self.delete_claim(cid, actor=actor)
                    deleted_ids.append(cid)
                    total_removed_edges += int(res.get("removed_edges") or 0)
                noun = "claim" if len(deleted_ids) == 1 else "claims"
                link_suffix = (
                    f" and {total_removed_edges} link{'s' if total_removed_edges != 1 else ''}"
                    if total_removed_edges > 0
                    else ""
                )
                batch["summary"] = f"Deleted {len(deleted_ids)} {noun}{link_suffix}"
                batch["affected_nodes"] = list(deleted_ids)

            return {
                "deleted_ids": deleted_ids,
                "removed_edges": total_removed_edges,
                "change_id": self.last_change_id if deleted_ids else None,
            }

    def list_change_history(self, *, limit: int = 40) -> dict[str, Any]:
        """Return recent reversible graph changes (newest first) and unseen agent count."""
        self._check_pending_batch()
        state = self._load_history_state()
        seen_seq = _safe_int(state.get("seen_change_seq"), 0)
        entries = list(state["entries"])
        capped = max(1, int(limit))
        unseen_agent = 0
        public_changes: list[dict[str, Any]] = []
        for raw in reversed(entries):
            clean = {k: v for k, v in raw.items() if k not in {"before_files", "after_hashes"}}
            try:
                seq = int(clean.get("seq", 0))
                clean["seen"] = (seq <= seen_seq) or (clean.get("actor_kind") == "researcher")
                entry = GraphChangeEntry.model_validate(clean)
            except (ValidationError, ValueError, TypeError):
                continue
            if entry.actor_kind == "agent" and entry.seq > seen_seq:
                unseen_agent += 1
            if len(public_changes) < capped:
                public_changes.append(entry.model_dump(mode="json"))
        return {
            "changes": public_changes,
            "seen_change_seq": seen_seq,
            "unseen_agent_changes": unseen_agent,
        }

    def mark_changes_seen(self, up_to_seq: int | None = None) -> dict[str, Any]:
        """Advance the seen-change watermark monotonically without ever decreasing it."""
        with file_lock(self.history_path):
            state = self._load_history_state()
            entries = list(state["entries"])
            max_seq = max((_safe_int(e.get("seq"), 0) for e in entries), default=0)
            target_seq = max_seq if up_to_seq is None else int(up_to_seq)
            prev_seen = _safe_int(state.get("seen_change_seq"), 0)
            new_seen = max(prev_seen, target_seq)
            if new_seen != prev_seen or self.history_path.is_file():
                state["seen_change_seq"] = new_seen
                self._save_history_state(state)
            unseen_agent = sum(
                1
                for raw in entries
                if raw.get("actor_kind") == "agent" and _safe_int(raw.get("seq"), 0) > new_seen
            )
            return {
                "seen_change_seq": new_seen,
                "unseen_agent_changes": unseen_agent,
            }

    def _sync_curator_state_after_revert(
        self,
        *,
        restored_nodes: list[str],
        deleted_nodes: list[str],
        parsed_before: Mapping[str, tuple[ClaimNode, list[KnowledgeEdge]] | None],
        is_delete_revert: bool,
        deleted_by_target: set[str],
        before_watermarks: Mapping[str, str | None],
    ) -> None:
        updates: dict[str, str] = {}
        removals: list[str] = list(deleted_nodes)
        for cid in restored_nodes:
            if cid not in parsed_before or (is_delete_revert and cid not in deleted_by_target):
                continue
            previous = before_watermarks.get(cid)
            if previous is not None:
                updates[cid] = previous
            else:
                removals.append(cid)
        update_curator_watermarks(
            self.project_root,
            updates=updates,
            removals=removals,
            create_if_missing=False,
        )

    @property
    def _pending_revert_path(self) -> Path:
        return self.project_root / LOCAL_STATE_DIR / "pending_revert.json"

    def _check_pending_revert(self) -> None:
        self._check_pending_batch()
        if self._pending_revert_path.exists():
            plan = json.loads(self._pending_revert_path.read_text(encoding="utf-8"))
            change = plan["result"]["reverted_change_id"]
            raise ValueError(f"Interrupted undo pending; retry revert_change('{change}')")

    def _finish_prepared_revert(self, plan: dict[str, Any]) -> dict[str, Any]:
        from .batch_recovery import apply, validate

        validate(self, {"effects": plan.get("batch_effects", [])})
        before, after = plan["before_files"], plan["after_files"]
        current = {}
        for cid in after:
            path = self.store.claim_path(cid)
            current[cid] = path.read_text(encoding="utf-8") if path.exists() else None
        conflicts = [cid for cid in after if current[cid] not in (before[cid], after[cid])]
        if conflicts:
            raise ValueError(f"Interrupted undo conflict: modified claims {', '.join(conflicts)}")
        has_obs_effect = any(
            e.get("kind") == "json" and str(e.get("path", "")).endswith("claim_observations.json")
            for e in plan.get("batch_effects", [])
        )
        try:
            for cid, raw in after.items():
                if current[cid] == raw:
                    continue
                path = self.store.claim_path(cid)
                live = path.read_text(encoding="utf-8") if path.exists() else None
                if live != current[cid]:
                    raise ValueError(f"Interrupted undo conflict: modified claim {cid}")
                if raw is None:
                    self.store.delete_claim(cid)
                else:
                    node, edges = parse_claim_markdown(raw, default_id=cid)
                    self.store.write_claim(node, edges)
            for effect in plan.get("batch_effects", []):
                apply(self, effect, review_locked=True)
            self._sync_curator_state_after_revert(
                restored_nodes=plan["result"]["restored_nodes"],
                deleted_nodes=plan["result"]["deleted_nodes"],
                parsed_before={cid: None for cid in plan["ownership_ids"]},
                is_delete_revert=plan["is_delete_revert"],
                deleted_by_target=set(plan["deleted_by_target"]),
                before_watermarks=plan["before_watermarks"],
            )
            state = self._load_history_state()
            for entry in state["entries"]:
                if entry["change_id"] == plan["result"]["reverted_change_id"]:
                    entry["reverted"] = True
            if not any(e["change_id"] == plan["entry"]["change_id"] for e in state["entries"]):
                state["entries"].append(plan["entry"])
            state["next_seq"] = max(state["next_seq"], plan["entry"]["seq"] + 1)
            self._save_history_state(state)
            if not any(e.payload.get("operation_id") == plan["operation_id"] for e in self.store.read_events()):
                self.store.append_event(
                    action="revert_change", actor=plan["actor"],
                    payload={**plan["result"], "operation_id": plan["operation_id"]},
                )
            self.rebuild_index()
            if not has_obs_effect:
                from .observation import clear_own_drift, record_intended

                for cid, raw in after.items():
                    if raw is None:
                        record_intended(self, cid, None)
                    else:
                        intended_node, intended_edges = parse_claim_markdown(raw, default_id=cid)
                        if intended_node.status != EpistemicStatus.STALE:
                            clear_own_drift(self, cid)
                        record_intended(
                            self,
                            cid,
                            intended_node,
                            intended_edges,
                            refresh_baseline=False,
                        )
            self._pending_revert_path.unlink()
            result: dict[str, Any] = plan["result"]
            return result
        except BaseException:
            with contextlib.suppress(Exception):
                self.rebuild_index()
            raise

    def revert_change(
        self,
        change_id: str,
        *,
        actor: str = "researcher",
        force: bool = False,
    ) -> dict[str, Any]:
        """Restore a validated undo plan, retaining durable recovery state on interruption."""
        cid_clean = change_id.strip()
        if not cid_clean:
            raise ValueError("Missing change_id")

        with self.mutation_lock(), self.review_cycle_lock(), file_lock(self.history_path):
            self._check_pending_batch()
            if self._pending_revert_path.exists():
                plan = json.loads(self._pending_revert_path.read_text(encoding="utf-8"))
                if plan["result"]["reverted_change_id"] != cid_clean:
                    raise ValueError("Another interrupted undo is pending; retry that change first")
                return self._finish_prepared_revert(plan)
            state = self._load_history_state()
            entries = list(state["entries"])
            target_idx: int | None = None
            for idx, raw in enumerate(entries):
                if raw.get("change_id") == cid_clean:
                    target_idx = idx
                    break
            if target_idx is None:
                raise KeyError(f"Change '{cid_clean}' not found")

            target = entries[target_idx]
            if not target.get("reversible", True):
                raise ValueError(f"Change '{cid_clean}' is not reversible")
            if target.get("reverted", False):
                raise ValueError(f"Change '{cid_clean}' has already been reverted")

            from .batch_recovery import reverse_effects

            batch_effects = reverse_effects(self, target.get("batch_effects", []), force=force)
            before_files = target.get("before_files")
            if not isinstance(before_files, dict) or (not before_files and not batch_effects):
                raise ValueError(f"Change '{cid_clean}' has no restorable snapshot")

            parsed_before: dict[str, tuple[ClaimNode, list[KnowledgeEdge]] | None] = {}
            for raw_cid, prev_md in before_files.items():
                if not isinstance(raw_cid, str):
                    raise ValueError(f"Invalid claim id in snapshot: {raw_cid!r}")
                claim_id = validate_claim_id(raw_cid)
                if prev_md is None:
                    parsed_before[claim_id] = None
                    continue
                if not isinstance(prev_md, str):
                    raise ValueError(
                        f"Corrupted snapshot for '{claim_id}': expected markdown string"
                    )
                try:
                    restored_node, restored_edges = parse_claim_markdown(
                        prev_md, default_id=claim_id
                    )
                except (ValueError, ValidationError, TypeError, yaml.YAMLError) as exc:
                    raise ValueError(f"Corrupted snapshot for '{claim_id}': {exc}") from exc
                if restored_node.id != claim_id:
                    raise ValueError(
                        f"Snapshot claim id mismatch for '{claim_id}': got '{restored_node.id}'"
                    )
                parsed_before[claim_id] = (restored_node, restored_edges)

            current_raw_by_id: dict[str, str | None] = {}
            pre_titles: dict[str, str] = {}
            for claim_id in parsed_before:
                path = self.store.claim_path(claim_id)
                if path.is_file():
                    raw_text = path.read_text(encoding="utf-8")
                    current_raw_by_id[claim_id] = raw_text
                    try:
                        cur_node, _ = parse_claim_markdown(raw_text, default_id=claim_id)
                        pre_titles[claim_id] = cur_node.title
                    except Exception:
                        pre_titles[claim_id] = claim_id
                else:
                    current_raw_by_id[claim_id] = None
                    pre_titles[claim_id] = claim_id

            is_delete_revert = target.get("action") == "delete_claim"
            deleted_by_target: set[str] = set()
            if is_delete_revert:
                raw_actions = target.get("node_actions")
                if isinstance(raw_actions, dict):
                    deleted_by_target = {
                        str(k) for k, v in raw_actions.items() if v == "removed"
                    }
                if not deleted_by_target:
                    raw_affected = target.get("affected_nodes")
                    if isinstance(raw_affected, list):
                        deleted_by_target = {str(k) for k in raw_affected}

            to_delete: set[str] = {
                cid for cid, parsed in parsed_before.items() if parsed is None
            }

            planned_writes: dict[str, tuple[ClaimNode, list[KnowledgeEdge]]] = {}
            planned_deletes: list[str] = []

            for claim_id, parsed in parsed_before.items():
                if parsed is None:
                    if current_raw_by_id[claim_id] is not None:
                        planned_deletes.append(claim_id)
                    continue

                snap_node, snap_edges = parsed
                if is_delete_revert and claim_id not in deleted_by_target:
                    cur_raw = current_raw_by_id[claim_id]
                    if cur_raw is None:
                        continue
                    try:
                        cur_node, cur_edges = parse_claim_markdown(cur_raw, default_id=claim_id)
                    except (ValueError, ValidationError, TypeError, yaml.YAMLError) as exc:
                        raise ValueError(
                            f"Cannot restore edges onto corrupted claim '{claim_id}': {exc}"
                        ) from exc
                    existing_keys = {(e.source, e.target, e.kind) for e in cur_edges}
                    restored_incoming = [
                        e
                        for e in snap_edges
                        if e.target in deleted_by_target
                        and (e.source, e.target, e.kind) not in existing_keys
                    ]
                    if restored_incoming:
                        planned_writes[claim_id] = (cur_node, [*cur_edges, *restored_incoming])
                    continue

                filtered_edges = [e for e in snap_edges if e.target not in to_delete]
                target_md = render_claim_markdown(snap_node, filtered_edges)
                if current_raw_by_id[claim_id] != target_md:
                    planned_writes[claim_id] = (snap_node, filtered_edges)

            if to_delete and self.store.claims_dir.is_dir():
                for md_path in sorted(self.store.claims_dir.glob("*.md")):
                    other_id = md_path.stem
                    if other_id in to_delete or other_id in planned_writes:
                        continue
                    raw_other = md_path.read_text(encoding="utf-8")
                    try:
                        other_node, other_edges = parse_claim_markdown(
                            raw_other, default_id=other_id
                        )
                    except Exception:
                        continue
                    remaining = [e for e in other_edges if e.target not in to_delete]
                    if len(remaining) != len(other_edges):
                        current_raw_by_id[other_id] = raw_other
                        pre_titles[other_id] = other_node.title
                        planned_writes[other_id] = (other_node, remaining)

            after_hashes = target.get("after_hashes")
            if not force and isinstance(after_hashes, dict):
                conflicting: list[str] = []
                for cid in sorted(set(planned_deletes) | set(planned_writes.keys())):
                    if is_delete_revert and cid not in deleted_by_target:
                        continue
                    if cid in after_hashes and _raw_md_sha256(current_raw_by_id.get(cid)) != after_hashes[cid]:
                        conflicting.append(cid)
                if conflicting:
                    raise ValueError(
                        f"Cannot revert '{cid_clean}': claim(s) {', '.join(conflicting)} "
                        "were modified after this change. Revert newer changes first or pass force=True."
                    )

            current_watermarks = self._read_ownership_watermarks()
            restored_nodes: list[str] = []
            deleted_nodes: list[str] = []
            actual_revert_before_files: dict[str, str | None] = {}
            node_actions: dict[str, Literal["added", "updated", "removed", "linked"]] = {}
            title_by_id: dict[str, str] = {}

            after_files: dict[str, str | None] = {}
            for claim_id in sorted(planned_deletes):
                after_files[claim_id] = None
                deleted_nodes.append(claim_id)
                actual_revert_before_files[claim_id] = current_raw_by_id[claim_id]
                node_actions[claim_id] = "removed"
                title_by_id[claim_id] = pre_titles.get(claim_id, claim_id)

            for claim_id in sorted(planned_writes):
                target_node, target_edges = planned_writes[claim_id]
                prev_disk = current_raw_by_id.get(claim_id)
                after_files[claim_id] = render_claim_markdown(target_node, target_edges)
                restored_nodes.append(claim_id)
                actual_revert_before_files[claim_id] = prev_disk
                node_actions[claim_id] = "added" if prev_disk is None else "updated"
                title_by_id[claim_id] = target_node.title

            entries[target_idx] = {**target, "reverted": True}
            affected_nodes = sorted(set(restored_nodes) | set(deleted_nodes))

            if affected_nodes or batch_effects:
                seq = _safe_int(state.get("next_seq"), 1)
                state["next_seq"] = seq + 1
                actor_kind = _classify_actor_kind(actor)
                revert_entry = GraphChangeEntry(
                    change_id=f"chg-{seq:04d}-{uuid.uuid4().hex[:6]}",
                    seq=seq,
                    timestamp=datetime.now(UTC).isoformat(timespec="seconds"),
                    actor=actor,
                    actor_kind=actor_kind,
                    action="revert_change",
                    summary=f"Reverted: {target.get('summary', cid_clean)}",
                    affected_nodes=affected_nodes,
                    affected_titles=[title_by_id.get(nid, nid) for nid in affected_nodes],
                    node_actions=node_actions,
                    reversible=bool(actual_revert_before_files or batch_effects),
                    reverted=False,
                    seen=(actor_kind == "researcher"),
                )
                stored_revert = revert_entry.model_dump(mode="json")
                stored_revert["batch_effects"] = batch_effects
                stored_revert["before_watermarks"] = {cid: current_watermarks.get(cid) for cid in actual_revert_before_files}
                stored_revert["before_files"] = actual_revert_before_files
                stored_revert["after_hashes"] = {
                    cid: _raw_md_sha256(raw) for cid, raw in after_files.items()
                }
                plan = {
                    "operation_id": uuid.uuid4().hex,
                    "actor": actor,
                    "before_files": actual_revert_before_files,
                    "batch_effects": batch_effects,
                    "after_files": after_files,
                    "entry": stored_revert,
                    "ownership_ids": list(parsed_before),
                    "is_delete_revert": is_delete_revert,
                    "deleted_by_target": sorted(deleted_by_target),
                    "before_watermarks": target.get("before_watermarks", {}),
                    "result": {
                        "reverted_change_id": cid_clean,
                        "restored_nodes": restored_nodes,
                        "deleted_nodes": deleted_nodes,
                    },
                }
                _atomic_write_text(self._pending_revert_path, json.dumps(plan, indent=2) + "\n")
                return self._finish_prepared_revert(plan)
            else:
                state["entries"] = entries
                self._save_history_state(state)

            return {
                "reverted_change_id": cid_clean,
                "restored_nodes": restored_nodes,
                "deleted_nodes": deleted_nodes,
            }

    def list_researcher_changes_since(
        self,
        since_seq: int,
        *,
        min_timestamp_iso: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return non-reverted researcher graph edits after `since_seq` and the latest seq."""
        state = self._load_history_state()
        entries = list(state["entries"])
        latest_seq = max(
            (_safe_int(e.get("seq"), 0) for e in entries),
            default=max(0, _safe_int(state.get("next_seq"), 1) - 1),
        )
        min_dt = _parse_iso_utc(min_timestamp_iso) if min_timestamp_iso else None
        matched: list[dict[str, Any]] = []
        for raw in entries:
            if raw.get("reverted", False):
                continue
            if raw.get("actor_kind") != "researcher":
                continue
            if str(raw.get("action") or "") not in _RESEARCHER_DELTA_ACTIONS:
                continue
            seq = _safe_int(raw.get("seq"), 0)
            if seq <= since_seq:
                continue
            if min_dt is not None:
                entry_dt = _parse_iso_utc(raw.get("timestamp"))
                if entry_dt is None or entry_dt < min_dt:
                    continue
            matched.append(
                {
                    k: v
                    for k, v in raw.items()
                    if k not in {"before_files", "after_hashes", "batch_effects", "before_watermarks"}
                }
            )
        return matched, latest_seq

    def _build_downstream_adjacency(
        self,
        nodes_by_id: dict[str, ClaimNode],
        all_edges: list[KnowledgeEdge],
        *,
        include_supports: bool = True,
    ) -> dict[str, set[str]]:
        adj: dict[str, set[str]] = {cid: set() for cid in nodes_by_id}
        for edge in all_edges:
            pair = _downstream_targets_for_edge(
                edge, nodes_by_id, include_supports=include_supports
            )
            if pair is None:
                continue
            upstream, downstream = pair
            if downstream in nodes_by_id:
                adj.setdefault(upstream, set()).add(downstream)
        return adj

    def _collect_downstream_bfs(
        self,
        trigger_id: str,
        adj: dict[str, set[str]],
    ) -> tuple[list[str], list[str]]:
        """Cycle-safe BFS returning `(directly_affected, transitively_affected)` sorted."""
        visited: set[str] = {trigger_id}
        direct: set[str] = set()
        all_affected: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(trigger_id, 0)])

        while queue:
            curr, depth = queue.popleft()
            for nxt in sorted(adj.get(curr, ())):
                if nxt in visited:
                    continue
                visited.add(nxt)
                all_affected.add(nxt)
                if depth == 0:
                    direct.add(nxt)
                queue.append((nxt, depth + 1))

        return sorted(direct), sorted(all_affected)

    def _refresh_peer_baselines(
        self,
        peer_ids: Iterable[str],
        nodes_by_id: Mapping[str, ClaimNode],
        all_edges: Sequence[KnowledgeEdge],
    ) -> None:
        from .observation import refresh_verified_baseline, refresh_working_premise_baseline

        for cid in sorted(peer_ids):
            peer_node = nodes_by_id.get(cid)
            if peer_node is None:
                continue
            if is_active_verified(peer_node):
                refresh_verified_baseline(self, cid, nodes=nodes_by_id, all_edges=all_edges)
            elif is_active_draft(peer_node):
                refresh_working_premise_baseline(self, cid, nodes=nodes_by_id, all_edges=all_edges)

    def _record_explicit_upstream_drift(
        self,
        trigger_id: str,
        reason: str,
        severity: StalenessSeverity,
        direct_checkpoints: Sequence[str],
        nodes_by_id: Mapping[str, ClaimNode],
        all_edges: Sequence[KnowledgeEdge],
    ) -> None:
        from .observation import load_state, record_own_drift

        if not direct_checkpoints:
            return
        cur_staleness = evaluate_graph_staleness(
            nodes_by_id, all_edges, load_state(self.project_root)
        )
        cause_sev: Literal["soft", "hard"] = "hard" if severity == "hard" else "soft"
        for cid in direct_checkpoints:
            st = cur_staleness.get(cid)
            if st is None or st.level != "direct":
                record_own_drift(
                    self,
                    cid,
                    DriftCause(
                        kind="upstream_edited",
                        severity=cause_sev,
                        source_id=trigger_id,
                        detail=reason,
                    ),
                )

    def propagate_staleness(
        self,
        trigger_id: str,
        reason: str,
        *,
        actor: str = "agent",
        exclude_ids: Iterable[str] | None = None,
        severity: StalenessSeverity | None = None,
    ) -> StalenessReport:
        """Compute 1-hop early-cutoff staleness blast radius WITHOUT rewriting downstream Markdown.

        Only hard dependency/visualization edges propagate (`include_supports=False`).
        First eligible verified checkpoints (traversing through ineligible bridges and
        `exclude_ids`) become `directly_affected`; eligible descendants strictly behind
        those checkpoints become `indirectly_affected`; `transitively_affected` records
        the full hard downstream closure for manuscript impact and concurrency checks.
        """
        with self.mutation_lock():
            nodes_by_id, _, all_edges = self._load_graph_snapshot()
            if trigger_id not in nodes_by_id:
                raise KeyError(f"Trigger claim '{trigger_id}' does not exist")

            trigger_node = nodes_by_id[trigger_id]
            excluded = {str(cid) for cid in (exclude_ids or ())}

            if severity is not None:
                eff_severity: StalenessSeverity = severity
            elif trigger_node.status in INVALIDATING_STATUSES or reason.startswith(
                (
                    "refuted:",
                    "conventions_",
                    "logic_hash_",
                    "verification_receipt",
                    "status_changed:",
                    "Marked stale",
                )
            ):
                eff_severity = "hard"
            else:
                eff_severity = "soft"

            self._refresh_peer_baselines(excluded, nodes_by_id, all_edges)

            direct_checkpoints, indirect_descendants, all_transitive = compute_propagation_buckets(
                trigger_id,
                nodes_by_id,
                all_edges,
                exclude_ids=excluded,
            )

            self._record_explicit_upstream_drift(
                trigger_id,
                reason,
                eff_severity,
                direct_checkpoints,
                nodes_by_id,
                all_edges,
            )

            manuscript_files: set[str] = set()
            for cid in [trigger_id, *all_transitive]:
                affected_node = nodes_by_id.get(cid)
                if affected_node is None:
                    continue
                for art in affected_node.artifacts:
                    if art.file and _is_manuscript_path(art.file):
                        manuscript_files.add(art.file)

            report = StalenessReport(
                trigger_id=trigger_id,
                reason=reason,
                severity=eff_severity,
                directly_affected=direct_checkpoints,
                indirectly_affected=indirect_descendants,
                transitively_affected=all_transitive,
                affected_manuscript_files=sorted(manuscript_files),
            )
            if direct_checkpoints or all_transitive:
                self.store.append_event(
                    action="propagate_staleness",
                    actor=actor,
                    payload=report.model_dump(mode="json"),
                )
            return report

    def bottleneck_assumptions(
        self, *, subset_ids: set[str] | None = None, top_k: int = 10
    ) -> list[BottleneckAssumption]:
        """Rank assumptions and foundational premises by transitive downstream blast radius."""
        nodes_by_id, _, all_edges = self._load_graph_snapshot()
        adj = self._build_downstream_adjacency(nodes_by_id, all_edges)

        assumption_targets = {
            e.target for e in all_edges if e.kind in {EdgeKind.ASSUMES, EdgeKind.DEPENDS_ON}
        }
        candidates = [
            node
            for cid, node in nodes_by_id.items()
            if node.kind == ClaimKind.ASSUMPTION or cid in assumption_targets
        ]

        ranked: list[BottleneckAssumption] = []
        for node in candidates:
            _, downstream = self._collect_downstream_bfs(node.id, adj)
            if subset_ids is not None:
                downstream = [d for d in downstream if d in subset_ids]
            if not downstream:
                continue
            ranked.append(
                BottleneckAssumption(
                    claim_id=node.id,
                    title=node.title,
                    kind=node.kind,
                    status=node.status,
                    downstream_count=len(downstream),
                    downstream_ids=downstream,
                )
            )
        ranked.sort(key=lambda b: (-b.downstream_count, b.claim_id))
        return ranked[:top_k]

    def refute_claim(
        self,
        claim_id: str,
        reason: str,
        *,
        evidence_id: str | None = None,
        actor: str = "agent",
    ) -> RefutationReport:
        """Mark a claim/assumption `REFUTED`, link optional refuting evidence, and compute blast radius."""
        with self.mutation_lock():
            existing = self._read_claim_for_mutation(claim_id)
            if existing is None:
                raise KeyError(f"Claim '{claim_id}' does not exist")
            node, edges = existing
            now = datetime.now(UTC).isoformat(timespec="seconds")
            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                self._snapshot_claim_before_write(claim_id)
                refuted_node = node.model_copy(
                    update={"status": EpistemicStatus.REFUTED, "updated_at": now}
                )
                from .observation import clear_own_drift

                clear_own_drift(self, claim_id)
                self._write_claim(
                    refuted_node,
                    edges,
                    change_severity="hard",
                    change_reason=f"refuted: {reason}",
                    refresh_baseline=False,
                )
                with self._connect() as conn:
                    self._index_claim(conn, refuted_node, edges)

                if evidence_id is not None and self.get_node(evidence_id) is not None:
                    self.add_edge(
                        KnowledgeEdge(
                            source=evidence_id,
                            target=claim_id,
                            kind=EdgeKind.REFUTES,
                            valence=-1.0,
                            note=reason,
                        ),
                        actor=actor,
                    )

                staleness = self.propagate_staleness(
                    claim_id, reason=f"refuted: {reason}", actor=actor, severity="hard"
                )
                affected_scope = set(staleness.transitively_affected) | {claim_id}
                bottlenecks = self.bottleneck_assumptions(subset_ids=affected_scope)

                self.store.append_event(
                    action="refute_claim",
                    actor=actor,
                    payload={
                        "claim_id": claim_id,
                        "reason": reason,
                        "evidence_id": evidence_id,
                        "directly_affected": staleness.directly_affected,
                        "indirectly_affected": staleness.indirectly_affected,
                        "transitively_affected": staleness.transitively_affected,
                        "affected_manuscript_files": staleness.affected_manuscript_files,
                    },
                )
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and (before_files or obs_effects):
                    affected = [claim_id] + [cid for cid in before_files if cid != claim_id]
                    self._record_change(
                        actor=actor,
                        action="update_claim",
                        summary=f"Refuted '{node.title}': {reason}",
                        affected_nodes=affected,
                        affected_titles=[
                            node.title if cid == claim_id else self._title_for_claim(cid)
                            for cid in affected
                        ],
                        node_actions={cid: "updated" for cid in affected},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
            return RefutationReport(
                refuted_id=claim_id,
                trigger_id=staleness.trigger_id,
                reason=staleness.reason,
                severity=staleness.severity,
                directly_affected=staleness.directly_affected,
                indirectly_affected=staleness.indirectly_affected,
                transitively_affected=staleness.transitively_affected,
                affected_manuscript_files=staleness.affected_manuscript_files,
                bottleneck_assumptions=bottlenecks,
            )

    def _apply_intrinsic_drift_flags(
        self,
        *,
        predicate: Callable[[ClaimNode], bool],
        drift_kind: DriftCauseKind,
        detail: str,
        change_reason_label: str,
        actor: str,
    ) -> list[StalenessReport]:
        from .observation import record_own_drift

        with self.mutation_lock():
            nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
            now = datetime.now(UTC).isoformat(timespec="seconds")
            triggers: list[str] = []
            flipped_nodes: dict[str, tuple[str, ClaimNode]] = {}
            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                with self._connect() as conn:
                    for cid, node in nodes_by_id.items():
                        if not predicate(node):
                            continue
                        if is_claim_staleness_eligible(node) and node.status != EpistemicStatus.STALE:
                            self._snapshot_claim_before_write(cid)
                            pre_flip_sha = node.semantic_sha256()
                            updated = node.model_copy(
                                update={"status": EpistemicStatus.STALE, "updated_at": now}
                            )
                            nodes_by_id[cid] = updated
                            self._write_claim(
                                updated,
                                edges_by_source.get(cid, []),
                                change_severity="hard",
                                change_reason=detail,
                                refresh_baseline=False,
                            )
                            self._index_claim(conn, updated, edges_by_source.get(cid, []))
                            flipped_nodes[cid] = (pre_flip_sha, updated)
                        record_own_drift(
                            self,
                            cid,
                            DriftCause(
                                kind=drift_kind,
                                severity="hard",
                                source_id=cid,
                                detail=detail,
                            ),
                        )
                        triggers.append(cid)

                self._preserve_curator_watermarks_for_status_flips(flipped_nodes)

                reports = [
                    self.propagate_staleness(
                        cid,
                        reason=detail,
                        actor=actor,
                        severity="hard",
                    )
                    for cid in triggers
                ]
                obs_effects = self._build_obs_batch_effect(before_obs) if is_outer else []
                if is_outer and (before_files or obs_effects):
                    affected = sorted(set(before_files.keys()) | set(triggers))
                    noun = "claim" if len(affected) == 1 else "claims"
                    self._record_change(
                        actor=actor,
                        action="mark_stale",
                        summary=f"Flagged {len(affected)} {noun} stale after {change_reason_label}",
                        affected_nodes=affected,
                        affected_titles=[
                            nodes_by_id[cid].title if cid in nodes_by_id else self._title_for_claim(cid)
                            for cid in affected
                        ],
                        node_actions={cid: "updated" for cid in affected},
                        before_files=before_files,
                        batch_effects=obs_effects,
                    )
                return reports

    def flag_conventions_change(
        self, new_conventions_sha256: str, *, actor: str = "agent"
    ) -> list[StalenessReport]:
        """Flag claims pinned to an outdated `conventions_sha256` without rewriting downstream Markdown."""
        return self._apply_intrinsic_drift_flags(
            predicate=lambda node: bool(
                node.conventions_sha256
                and not any(a.role == "verification_receipt" and a.file for a in node.artifacts)
                and node.conventions_sha256 != new_conventions_sha256
            ),
            drift_kind="conventions_drift",
            detail=f"conventions_sha256_changed:{new_conventions_sha256[:12]}",
            change_reason_label="conventions change",
            actor=actor,
        )

    def flag_logic_hash_change(
        self, old_logic_hash: str, new_logic_hash: str, *, actor: str = "agent"
    ) -> list[StalenessReport]:
        """Flag claims grounded in code whose AST `logic_hash` changed without rewriting downstream Markdown."""
        return self._apply_intrinsic_drift_flags(
            predicate=lambda node: any(art.logic_hash == old_logic_hash for art in node.artifacts),
            drift_kind="logic_hash_drift",
            detail=f"logic_hash_changed:{old_logic_hash[:12]}->{new_logic_hash[:12]}",
            change_reason_label="code logic change",
            actor=actor,
        )

    def slice_cone(
        self,
        target_claim_id: str,
        *,
        include_evidence: bool = True,
        max_depth: int | None = None,
        include_bottlenecks: bool = True,
        snapshot: tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]
        | None = None,
    ) -> ConeSlice:
        """Extract the minimal focused dependency subgraph for one claim or figure (`lean-atlas`)."""
        nodes_by_id, edges_by_source, all_edges = (
            snapshot if snapshot is not None else self._load_graph_snapshot()
        )
        if target_claim_id not in nodes_by_id:
            raise KeyError(f"Target claim '{target_claim_id}' does not exist")

        incoming_by_target: dict[str, list[KnowledgeEdge]] = {}
        for edge in all_edges:
            incoming_by_target.setdefault(edge.target, []).append(edge)

        cone_ids: set[str] = {target_claim_id}
        queue: deque[tuple[str, int]] = deque([(target_claim_id, 0)])

        upstream_outgoing_kinds = {
            EdgeKind.DEPENDS_ON,
            EdgeKind.ASSUMES,
            EdgeKind.DERIVED_FROM,
            EdgeKind.VALID_IN,
            EdgeKind.VISUALIZES,
        }
        if include_evidence:
            upstream_outgoing_kinds.add(EdgeKind.CITES)

        while queue:
            curr, depth = queue.popleft()
            if max_depth is not None and depth >= max_depth:
                continue

            next_ids: set[str] = set()
            for edge in edges_by_source.get(curr, []):
                if edge.kind in upstream_outgoing_kinds and edge.target in nodes_by_id:
                    next_ids.add(edge.target)

            if include_evidence:
                for edge in incoming_by_target.get(curr, []):
                    if (
                        edge.kind in {EdgeKind.SUPPORTS, EdgeKind.REFUTES}
                        and edge.source in nodes_by_id
                    ):
                        next_ids.add(edge.source)

            for nxt in sorted(next_ids):
                if nxt not in cone_ids:
                    cone_ids.add(nxt)
                    queue.append((nxt, depth + 1))

        cone_nodes = [nodes_by_id[cid] for cid in sorted(cone_ids)]
        cone_edges = [
            e for e in all_edges if e.source in cone_ids and e.target in cone_ids
        ]
        bottlenecks = (
            self.bottleneck_assumptions(subset_ids=cone_ids) if include_bottlenecks else []
        )
        return ConeSlice(
            target_id=target_claim_id,
            include_evidence=include_evidence,
            nodes=cone_nodes,
            edges=cone_edges,
            bottleneck_assumptions=bottlenecks,
        )

    def _simulate_operations(
        self,
        nodes: dict[str, ClaimNode],
        edges_by_source: dict[str, list[KnowledgeEdge]],
        operations: list[dict[str, Any]],
    ) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], set[str], set[str]]:
        """Apply refactor operations to an in-memory copy of the graph without touching disk.

        Returns `(new_nodes, new_edges_by_source, touched_ids, deleted_ids)`.
        """
        sim_nodes = {cid: node.model_copy(deep=True) for cid, node in nodes.items()}
        sim_edges: dict[str, list[KnowledgeEdge]] = {
            cid: [e.model_copy(deep=True) for e in elist]
            for cid, elist in edges_by_source.items()
        }
        touched: set[str] = set()
        deleted: set[str] = set()

        def _add_sim_edge(edge: KnowledgeEdge) -> None:
            elist = sim_edges.setdefault(edge.source, [])
            elist[:] = [
                e
                for e in elist
                if not (
                    e.source == edge.source
                    and e.target == edge.target
                    and e.kind == edge.kind
                )
            ]
            elist.append(edge)
            touched.add(edge.source)

        for op_spec in operations:
            if not isinstance(op_spec, Mapping):
                raise ValueError(
                    f"Each Knowledge PR operation must be a dict with an 'op' key, got {type(op_spec).__name__}."
                )
            op = str(op_spec.get("op", "")).strip().lower()
            if op == "merge":
                if "source_ids" not in op_spec or "target_id" not in op_spec:
                    raise ValueError(
                        "merge operation requires 'source_ids' (list[str]) and 'target_id' (str)."
                    )
                source_ids = [str(s) for s in op_spec["source_ids"]]
                if not source_ids:
                    raise ValueError("merge operation requires a non-empty 'source_ids' list.")
                target_id = validate_claim_id(str(op_spec["target_id"]))
                missing = [s for s in source_ids if s not in sim_nodes]
                if missing:
                    raise KeyError(f"Cannot merge missing claims: {missing}")

                merged_artifacts: list[ArtifactRef] = []
                seen_art: set[str] = set()
                merged_tags: list[str] = []
                merged_regime: dict[str, Any] = {}
                statements: list[str] = []

                for sid in source_ids:
                    snode = sim_nodes[sid]
                    if snode.statement:
                        statements.append(snode.statement)
                    merged_regime.update(snode.regime)
                    for tag in snode.tags:
                        if tag not in merged_tags:
                            merged_tags.append(tag)
                    for art in snode.artifacts:
                        key = json.dumps(art.model_dump(mode="json"), sort_keys=True)
                        if key not in seen_art:
                            seen_art.add(key)
                            merged_artifacts.append(art)

                first = sim_nodes[source_ids[0]]
                target_node = ClaimNode(
                    id=target_id,
                    kind=ClaimKind(str(op_spec.get("kind", first.kind.value))),
                    title=normalize_prose_escapes(str(op_spec.get("title", first.title)), single_line=True),
                    summary=normalize_prose_escapes(str(op_spec.get("summary", first.summary)), single_line=True),
                    statement=normalize_prose_escapes(
                        str(op_spec.get("statement", "\n\n".join(statements)))
                    ),
                    status=parse_claim_status(
                        op_spec.get("status", EpistemicStatus.DRAFT.value)
                    ),
                    priority=parse_claim_priority(
                        op_spec.get("priority", first.priority.value)
                    ),
                    priority_rationale=normalize_prose_escapes(
                        str(op_spec.get("priority_rationale", first.priority_rationale)),
                        single_line=True,
                    ),
                    spine_order=op_spec.get("spine_order", first.spine_order),
                    regime=normalize_regime_values(dict(op_spec.get("regime", merged_regime))),
                    artifacts=merged_artifacts,
                    tags=list(op_spec.get("tags", merged_tags)),
                    conventions_sha256=first.conventions_sha256,
                    cluster=op_spec.get("cluster", first.cluster),
                    color=op_spec.get("color", first.color),
                    card_template=(
                        parse_card_template(op_spec["card_template"])
                        if "card_template" in op_spec
                        else first.card_template
                    ),
                )
                sim_nodes[target_id] = target_node
                sim_edges.setdefault(target_id, [])
                touched.add(target_id)

                # Redirect outgoing edges of merged sources onto target_id & mark sources superseded
                for sid in source_ids:
                    for edge in list(sim_edges.get(sid, [])):
                        if edge.target not in source_ids and edge.target != target_id:
                            _add_sim_edge(
                                KnowledgeEdge(
                                    source=target_id,
                                    target=edge.target,
                                    kind=edge.kind,
                                    valence=edge.valence,
                                    note=edge.note,
                                )
                            )
                    _add_sim_edge(
                        KnowledgeEdge(
                            source=target_id,
                            target=sid,
                            kind=EdgeKind.SUPERSEDES,
                            valence=1.0,
                            note="merged",
                        )
                    )
                    # Redirect incoming edges from other nodes onto target_id
                    for other_id, other_edges in sim_edges.items():
                        if other_id == target_id or other_id in source_ids:
                            continue
                        changed_other = False
                        new_other: list[KnowledgeEdge] = []
                        for e in other_edges:
                            if e.target == sid:
                                new_other.append(
                                    e.model_copy(update={"target": target_id})
                                )
                                changed_other = True
                            else:
                                new_other.append(e)
                        if changed_other:
                            sim_edges[other_id] = new_other
                            touched.add(other_id)

                    if op_spec.get("delete_sources"):
                        sim_nodes.pop(sid, None)
                        sim_edges.pop(sid, None)
                        deleted.add(sid)
                        touched.add(sid)
                    else:
                        sim_nodes[sid] = sim_nodes[sid].model_copy(
                            update={"status": EpistemicStatus.SUPERSEDED}
                        )
                        touched.add(sid)

            elif op == "split":
                raw_source = op_spec.get("source_id") or op_spec.get("node_id")
                if not raw_source or "new_nodes" not in op_spec:
                    raise ValueError(
                        "split operation requires 'source_id' (str) and 'new_nodes' (list[dict])."
                    )
                source_id = str(raw_source)
                if source_id not in sim_nodes:
                    raise KeyError(f"Cannot split missing claim '{source_id}'")
                src_node = sim_nodes[source_id]
                new_specs = op_spec["new_nodes"]
                preserve_edges = bool(op_spec.get("preserve_edges", True))

                for spec in new_specs:
                    nid = validate_claim_id(str(spec["id"]))
                    raw_arts = spec.get(
                        "artifacts",
                        [a.model_dump(mode="json") for a in src_node.artifacts],
                    )
                    new_node = ClaimNode(
                        id=nid,
                        kind=ClaimKind(str(spec.get("kind", src_node.kind.value))),
                        title=normalize_prose_escapes(str(spec.get("title", nid)), single_line=True),
                        summary=normalize_prose_escapes(str(spec.get("summary", "")), single_line=True),
                        statement=normalize_prose_escapes(str(spec.get("statement", ""))),
                        status=parse_claim_status(
                            spec.get("status", EpistemicStatus.DRAFT.value)
                        ),
                        priority=parse_claim_priority(
                            spec.get("priority", src_node.priority.value)
                        ),
                        priority_rationale=normalize_prose_escapes(
                            str(spec.get("priority_rationale", src_node.priority_rationale)),
                            single_line=True,
                        ),
                        spine_order=spec.get("spine_order", src_node.spine_order),
                        regime=normalize_regime_values(dict(spec.get("regime", src_node.regime))),
                        artifacts=[_coerce_artifact_ref(a) for a in raw_arts],
                        tags=list(spec.get("tags", src_node.tags)),
                        conventions_sha256=src_node.conventions_sha256,
                        cluster=spec.get("cluster", src_node.cluster),
                        color=spec.get("color", src_node.color),
                        card_template=(
                            parse_card_template(spec["card_template"])
                            if "card_template" in spec
                            else src_node.card_template
                        ),
                    )
                    sim_nodes[nid] = new_node
                    sim_edges.setdefault(nid, [])
                    touched.add(nid)
                    _add_sim_edge(
                        KnowledgeEdge(
                            source=nid,
                            target=source_id,
                            kind=EdgeKind.SUPERSEDES,
                            valence=1.0,
                            note="split",
                        )
                    )
                    if preserve_edges:
                        for edge in sim_edges.get(source_id, []):
                            _add_sim_edge(
                                KnowledgeEdge(
                                    source=nid,
                                    target=edge.target,
                                    kind=edge.kind,
                                    valence=edge.valence,
                                    note=edge.note,
                                )
                            )

                sim_nodes[source_id] = src_node.model_copy(
                    update={"status": EpistemicStatus.SUPERSEDED}
                )
                touched.add(source_id)

            elif op == "supersede":
                if "old_id" not in op_spec or "new_id" not in op_spec:
                    raise ValueError(
                        "supersede operation requires 'old_id' (str) and 'new_id' (str)."
                    )
                old_id = str(op_spec["old_id"])
                new_id = validate_claim_id(str(op_spec["new_id"]))
                if old_id not in sim_nodes:
                    raise KeyError(f"Cannot supersede missing claim '{old_id}'")
                if new_id not in sim_nodes:
                    if "new_node" in op_spec and isinstance(op_spec["new_node"], dict):
                        payload = dict(op_spec["new_node"])
                        payload["id"] = new_id
                        if "artifacts" in payload and isinstance(payload["artifacts"], list):
                            payload["artifacts"] = [
                                _coerce_artifact_ref(a).model_dump(mode="python")
                                for a in payload["artifacts"]
                            ]
                        if "card_template" in payload:
                            payload["card_template"] = parse_card_template(
                                payload["card_template"]
                            )
                        sim_nodes[new_id] = ClaimNode.model_validate(payload)
                        sim_edges.setdefault(new_id, [])
                        touched.add(new_id)
                    else:
                        raise KeyError(
                            f"Replacement claim '{new_id}' does not exist and 'new_node' was not provided"
                        )
                sim_nodes[old_id] = sim_nodes[old_id].model_copy(
                    update={"status": EpistemicStatus.SUPERSEDED}
                )
                touched.add(old_id)
                _add_sim_edge(
                    KnowledgeEdge(
                        source=new_id,
                        target=old_id,
                        kind=EdgeKind.SUPERSEDES,
                        valence=1.0,
                        note=str(op_spec.get("note", "")),
                    )
                )

            elif op == "recluster":
                raw_ids = op_spec.get("node_ids") or op_spec.get("claim_ids") or op_spec.get("ids")
                if not raw_ids:
                    raise ValueError(
                        "recluster operation requires 'node_ids' (list[str]) and 'cluster'."
                    )
                node_ids = [str(n) for n in raw_ids]
                cluster = op_spec.get("cluster")
                color = op_spec.get("color", _UNSET)
                for nid in node_ids:
                    if nid not in sim_nodes:
                        raise KeyError(f"Cannot recluster missing claim '{nid}'")
                    updates: dict[str, Any] = {"cluster": cluster}
                    if color is not _UNSET:
                        updates["color"] = color
                    sim_nodes[nid] = sim_nodes[nid].model_copy(update=updates)
                    touched.add(nid)

            elif op == "update_node":
                raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
                if not raw_nid:
                    raise ValueError(
                        "update_node requires 'node_id' (e.g. "
                        "{'op': 'update_node', 'node_id': 'SPEC-01', 'fields': {'append_statement': '...'}})."
                    )
                nid = str(raw_nid)
                if nid not in sim_nodes:
                    raise KeyError(f"Cannot update missing claim '{nid}'")

                raw_fields: Any = None
                for alias in ("fields", "updates", "changes", "patch"):
                    if alias in op_spec and op_spec[alias] is not None:
                        raw_fields = op_spec[alias]
                        break
                if raw_fields is not None and not isinstance(raw_fields, Mapping):
                    raise ValueError(
                        f"update_node 'fields' must be a mapping, got {type(raw_fields).__name__}."
                    )
                fields: dict[str, Any] = dict(raw_fields) if isinstance(raw_fields, Mapping) else {}
                for top_k in _UPDATE_NODE_FIELD_KEYS:
                    if top_k in op_spec and top_k not in fields:
                        fields[top_k] = op_spec[top_k]

                curr_node = sim_nodes[nid]
                merged_payload = curr_node.model_dump(mode="python")

                # Non-destructive statement appending (preserves all existing human notes)
                if "statement" in fields and fields["statement"] is not None:
                    fields["statement"] = normalize_prose_escapes(str(fields["statement"]))
                append_stmt_raw = fields.pop("append_statement", None)
                if append_stmt_raw is not None:
                    addition = normalize_prose_escapes(str(append_stmt_raw))
                    base_stmt = normalize_prose_escapes(
                        str(fields.get("statement", curr_node.statement))
                    ).rstrip()
                    if addition:
                        if addition not in base_stmt:
                            fields["statement"] = (
                                f"{base_stmt}\n\n{addition}" if base_stmt else addition
                            )
                        else:
                            fields["statement"] = base_stmt

                # Artifact coercion (`path` -> `file`) and non-destructive `add_artifacts` merging
                if "artifacts" in fields and fields["artifacts"] is not None:
                    if not isinstance(fields["artifacts"], list):
                        raise ValueError("update_node 'artifacts' must be a list of artifact dicts.")
                    coerced_base = [_coerce_artifact_ref(a) for a in fields["artifacts"]]
                    fields["artifacts"] = coerced_base
                else:
                    coerced_base = list(curr_node.artifacts)

                add_arts_raw = fields.pop("add_artifacts", None)
                if add_arts_raw is not None:
                    if not isinstance(add_arts_raw, list):
                        raise ValueError(
                            "update_node 'add_artifacts' must be a list of artifact dicts."
                        )
                    incoming_arts = [_coerce_artifact_ref(a) for a in add_arts_raw]
                    fields["artifacts"] = _merge_artifact_refs(coerced_base, incoming_arts)

                # Non-destructive `add_tags` merging
                add_tags_raw = fields.pop("add_tags", None)
                if add_tags_raw is not None:
                    base_tags = list(fields.get("tags", curr_node.tags))
                    for t in add_tags_raw:
                        t_str = str(t)
                        if t_str not in base_tags:
                            base_tags.append(t_str)
                    fields["tags"] = base_tags

                # Non-destructive `add_regime` / `merge_regime` merging
                for rkey in ("add_regime", "merge_regime"):
                    extra_regime = fields.pop(rkey, None)
                    if isinstance(extra_regime, Mapping):
                        base_regime = dict(fields.get("regime", curr_node.regime))
                        base_regime.update(extra_regime)
                        fields["regime"] = base_regime

                if "card_template" in fields:
                    fields["card_template"] = parse_card_template(fields["card_template"])
                archive_reason_raw = fields.pop("archive_reason", None)
                if archive_reason_raw is not None and "priority_rationale" not in fields:
                    fields["priority_rationale"] = archive_reason_raw
                if "title" in fields and fields["title"] is not None:
                    fields["title"] = normalize_prose_escapes(str(fields["title"]), single_line=True)
                if "summary" in fields and fields["summary"] is not None:
                    fields["summary"] = normalize_prose_escapes(str(fields["summary"]), single_line=True)
                if "priority_rationale" in fields and fields["priority_rationale"] is not None:
                    fields["priority_rationale"] = normalize_prose_escapes(
                        str(fields["priority_rationale"]), single_line=True
                    )
                if "regime" in fields and isinstance(fields["regime"], Mapping):
                    fields["regime"] = normalize_regime_values(dict(fields["regime"]))
                fields.pop("editorial", None)

                merged_payload.update(fields)
                merged_payload["id"] = nid
                sim_nodes[nid] = ClaimNode.model_validate(merged_payload)
                touched.add(nid)

            elif op == "delete_node":
                raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
                if not raw_nid:
                    raise ValueError(
                        "delete_node requires 'node_id' (e.g. {'op': 'delete_node', 'node_id': 'SPEC-01'})."
                    )
                nid = str(raw_nid)
                if nid not in sim_nodes:
                    raise KeyError(f"Cannot delete missing claim '{nid}'")
                sim_nodes.pop(nid, None)
                sim_edges.pop(nid, None)
                deleted.add(nid)
                touched.add(nid)
                for other_id, other_edges in list(sim_edges.items()):
                    remaining = [
                        e for e in other_edges if e.source != nid and e.target != nid
                    ]
                    if len(remaining) != len(other_edges):
                        sim_edges[other_id] = remaining
                        touched.add(other_id)

            elif op == "add_edge":
                raw_src = op_spec.get("source") or op_spec.get("from")
                raw_tgt = op_spec.get("target") or op_spec.get("to")
                raw_kind = op_spec.get("kind") or op_spec.get("edge_kind")
                if not raw_src or not raw_tgt or not raw_kind:
                    raise ValueError(
                        "add_edge requires 'source', 'target', and 'kind' "
                        "(e.g. {'op': 'add_edge', 'source': 'SPEC-01', 'target': 'MODEL-01', 'kind': 'depends_on'})."
                    )
                edge = KnowledgeEdge(
                    source=str(raw_src),
                    target=str(raw_tgt),
                    kind=EdgeKind(str(raw_kind)),
                    valence=float(op_spec.get("valence", 1.0)),
                    note=normalize_prose_escapes(str(op_spec.get("note", "")), single_line=True),
                )
                if edge.source not in sim_nodes:
                    raise KeyError(f"Edge source '{edge.source}' does not exist")
                _add_sim_edge(edge)

            elif op == "remove_edge":
                raw_src = op_spec.get("source") or op_spec.get("from")
                raw_tgt = op_spec.get("target") or op_spec.get("to")
                raw_kind = op_spec.get("kind") or op_spec.get("edge_kind")
                if not raw_src or not raw_tgt or not raw_kind:
                    raise ValueError("remove_edge requires 'source', 'target', and 'kind'.")
                src = str(raw_src)
                tgt = str(raw_tgt)
                kind = EdgeKind(str(raw_kind))
                if src in sim_edges:
                    before_edges = sim_edges[src]
                    after_edges = [
                        e
                        for e in before_edges
                        if not (e.source == src and e.target == tgt and e.kind == kind)
                    ]
                    if len(after_edges) != len(before_edges):
                        sim_edges[src] = after_edges
                        touched.add(src)
            else:
                supported = ", ".join(_SUPPORTED_PR_OPS)
                raise ValueError(
                    f"Unsupported Knowledge PR operation: {op!r}. Supported ops: {supported}."
                )

        return sim_nodes, sim_edges, touched, deleted

    def _build_proposal_diff(
        self,
        nodes_by_id: Mapping[str, ClaimNode],
        sim_nodes: Mapping[str, ClaimNode],
        sim_edges: Mapping[str, list[KnowledgeEdge]],
        touched: set[str],
        deleted: set[str],
    ) -> tuple[str, list[str]]:
        """Render unified diff and sorted affected node IDs for simulated proposal state."""
        diff_chunks: list[str] = []
        affected_nodes: list[str] = []
        for cid in sorted(touched):
            before_text = (
                self.store.read_raw_markdown(cid)
                if cid in nodes_by_id
                else ""
            )
            after_text = (
                ""
                if cid in deleted or cid not in sim_nodes
                else render_claim_markdown(sim_nodes[cid], sim_edges.get(cid, []))
            )
            if before_text == after_text:
                continue
            affected_nodes.append(cid)
            chunk = "".join(
                difflib.unified_diff(
                    before_text.splitlines(keepends=True),
                    after_text.splitlines(keepends=True),
                    fromfile=f"a/{CLAIMS_REL}/{cid}.md",
                    tofile=(
                        "/dev/null"
                        if cid in deleted or cid not in sim_nodes
                        else f"b/{CLAIMS_REL}/{cid}.md"
                    ),
                )
            )
            if chunk:
                diff_chunks.append(chunk)
        return "\n".join(diff_chunks), affected_nodes

    def propose_refactor(
        self,
        title: str,
        rationale: str,
        operations: list[dict[str, Any]],
        *,
        concurrency_conflict: bool = False,
    ) -> KnowledgePRProposal:
        """Preview a graph refactor as a unified diff WITHOUT mutating canonical files."""
        with self.mutation_lock():
            preview_hashes = self._proposal_hashes(operations)
            nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
            sim_nodes, sim_edges, touched, deleted = self._simulate_operations(
                nodes_by_id, edges_by_source, copy.deepcopy(operations)
            )

            unified_diff, affected_nodes = self._build_proposal_diff(
                nodes_by_id, sim_nodes, sim_edges, touched, deleted
            )
            if self._proposal_hashes(operations) != preview_hashes:
                raise ClaimWriteConflict("Proposal conflict: graph changed during preview; retry.")
            digest_src = json.dumps(
                {
                    "title": title,
                    "rationale": rationale,
                    "operations": operations,
                    "affected_nodes": affected_nodes,
                    "preview_hashes": preview_hashes,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            proposal_id = f"kpr-{hashlib.sha256(digest_src).hexdigest()[:12]}"

            proposal = KnowledgePRProposal(
                proposal_id=proposal_id,
                title=title,
                rationale=rationale,
                operations=operations,
                affected_nodes=affected_nodes,
                unified_diff=unified_diff,
                concurrency_conflict=concurrency_conflict,
                preview_hashes=preview_hashes,
            )
            self.proposals_dir.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(
                self.proposals_dir / f"{proposal_id}.json", proposal.model_dump_json(indent=2)
            )
            return proposal

    def load_proposal(self, proposal_id: str) -> KnowledgePRProposal | None:
        """Load a previously cached Knowledge PR proposal by ID."""
        validate_claim_id(proposal_id)
        path = self.proposals_dir / f"{proposal_id}.json"
        if not path.exists():
            return None
        proposal = KnowledgePRProposal.model_validate_json(path.read_text(encoding="utf-8"))
        proposal.concurrency_conflict = proposal.concurrency_conflict or self.proposal_is_outdated(proposal)
        return proposal

    def _proposal_dependency_ids(self, operations: list[dict[str, Any]]) -> set[str]:
        """Compute the minimal claim-ID dependency scope per operation type."""
        explicit_ids: set[str] = set()
        incoming_edge_targets: set[str] = set()
        fallback_whole_graph = False

        for op_spec in operations:
            if not isinstance(op_spec, Mapping):
                fallback_whole_graph = True
                break
            op = str(op_spec.get("op", "")).strip().lower()
            if op == "update_node":
                raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
                if raw_nid:
                    explicit_ids.add(str(raw_nid))
            elif op in {"add_edge", "remove_edge"}:
                raw_src = op_spec.get("source") or op_spec.get("from")
                if raw_src:
                    explicit_ids.add(str(raw_src))
            elif op == "recluster":
                raw_ids = op_spec.get("node_ids") or op_spec.get("claim_ids") or op_spec.get("ids")
                if isinstance(raw_ids, (list, tuple, set)):
                    for nid in raw_ids:
                        if nid:
                            explicit_ids.add(str(nid))
            elif op == "supersede":
                for key in ("old_id", "new_id"):
                    raw_id = op_spec.get(key)
                    if raw_id:
                        explicit_ids.add(str(raw_id))
            elif op == "split":
                raw_src = op_spec.get("source_id") or op_spec.get("node_id")
                if raw_src:
                    explicit_ids.add(str(raw_src))
                new_nodes = op_spec.get("new_nodes")
                if isinstance(new_nodes, list):
                    for spec in new_nodes:
                        if isinstance(spec, Mapping) and spec.get("id"):
                            explicit_ids.add(str(spec["id"]))
            elif op == "delete_node":
                raw_nid = op_spec.get("node_id") or op_spec.get("claim_id") or op_spec.get("id")
                if raw_nid:
                    nid = str(raw_nid)
                    explicit_ids.add(nid)
                    incoming_edge_targets.add(nid)
            elif op == "merge":
                raw_sources = op_spec.get("source_ids")
                if isinstance(raw_sources, (list, tuple, set)):
                    for sid in raw_sources:
                        if sid:
                            sid_str = str(sid)
                            explicit_ids.add(sid_str)
                            incoming_edge_targets.add(sid_str)
                raw_tgt = op_spec.get("target_id")
                if raw_tgt:
                    explicit_ids.add(str(raw_tgt))
            else:
                fallback_whole_graph = True
                break

        if fallback_whole_graph:
            return (
                {path.stem for path in self.store.claims_dir.glob("*.md")}
                if self.store.claims_dir.is_dir()
                else set()
            )

        if incoming_edge_targets and self.store.claims_dir.is_dir():
            for md_path in sorted(self.store.claims_dir.glob("*.md")):
                cid = md_path.stem
                if cid in explicit_ids:
                    continue
                try:
                    raw_text = md_path.read_text(encoding="utf-8")
                    _, edges = parse_claim_markdown(raw_text, default_id=cid)
                except Exception:
                    continue
                if any(edge.target in incoming_edge_targets for edge in edges):
                    explicit_ids.add(cid)

        return explicit_ids

    def _proposal_hashes(self, operations: list[dict[str, Any]]) -> dict[str, str]:
        ids = self._proposal_dependency_ids(operations)
        return {cid: digest or "absent" for cid, digest in self._current_disk_hashes(ids).items()}

    def inspect_proposal_staleness(
        self, proposal: KnowledgePRProposal
    ) -> tuple[bool, list[str], str]:
        """Return `(is_stale, stale_claims, stale_reason)` naming exact drifted claim IDs."""
        if proposal.preview_hashes is None:
            return (
                True,
                [],
                "Proposal has no preview snapshot; refresh preview before approving.",
            )
        live_hashes = self._proposal_hashes(proposal.operations)
        preview_hashes = proposal.preview_hashes
        if live_hashes == preview_hashes:
            return False, [], ""

        changed: list[str] = []
        added: list[str] = []
        deleted: list[str] = []
        for cid in sorted(set(live_hashes.keys()) | set(preview_hashes.keys())):
            prev_digest = preview_hashes.get(cid)
            live_digest = live_hashes.get(cid)
            if prev_digest == live_digest:
                continue
            if prev_digest is None or prev_digest == "absent":
                added.append(cid)
            elif live_digest == "absent":
                deleted.append(cid)
            elif live_digest is None:
                if self.store.claim_path(cid).is_file():
                    changed.append(cid)
                else:
                    deleted.append(cid)
            else:
                changed.append(cid)

        stale_claims = sorted(set(changed) | set(added) | set(deleted))
        parts: list[str] = []
        if changed:
            parts.append(f"changed: {', '.join(changed)}")
        if added:
            parts.append(f"added: {', '.join(added)}")
        if deleted:
            parts.append(f"deleted: {', '.join(deleted)}")
        detail = "; ".join(parts)
        reason = (
            f"Stale since preview ({detail}). Refresh preview before approving."
            if detail
            else "Graph changed since preview. Refresh preview before approving."
        )
        return True, stale_claims, reason

    def proposal_is_outdated(self, proposal: KnowledgePRProposal) -> bool:
        return self.inspect_proposal_staleness(proposal)[0]

    proposal_is_stale = proposal_is_outdated

    def refresh_proposal(self, proposal_id: str) -> dict[str, Any]:
        """Re-simulate a pending proposal against the live graph and refresh its preview in place."""
        validate_claim_id(proposal_id)
        with self.mutation_lock():
            prop_file = self.proposals_dir / f"{proposal_id}.json"
            if not prop_file.is_file():
                raise KeyError(f"Knowledge PR proposal '{proposal_id}' not found")
            proposal = KnowledgePRProposal.model_validate_json(
                prop_file.read_text(encoding="utf-8")
            )
            preview_hashes = self._proposal_hashes(proposal.operations)
            nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
            try:
                sim_nodes, sim_edges, touched, deleted = self._simulate_operations(
                    nodes_by_id, edges_by_source, copy.deepcopy(proposal.operations)
                )
            except (KeyError, ValueError, ValidationError) as exc:
                return {
                    "status": "unapplicable",
                    "proposal_id": proposal_id,
                    "reason": str(exc),
                }

            unified_diff, affected_nodes = self._build_proposal_diff(
                nodes_by_id, sim_nodes, sim_edges, touched, deleted
            )
            if self._proposal_hashes(proposal.operations) != preview_hashes:
                raise ClaimWriteConflict(
                    "Proposal conflict: graph changed during preview refresh; retry."
                )

            if not unified_diff or not affected_nodes:
                return {
                    "status": "already_applied",
                    "proposal_id": proposal_id,
                    "reason": "All changes in this proposal are already present in the current graph.",
                    "proposal": proposal.model_dump(mode="json"),
                }

            refreshed = proposal.model_copy(
                update={
                    "affected_nodes": affected_nodes,
                    "unified_diff": unified_diff,
                    "preview_hashes": preview_hashes,
                    "concurrency_conflict": False,
                }
            )
            _atomic_write_text(prop_file, refreshed.model_dump_json(indent=2))
            return {
                "status": "refreshed",
                "proposal_id": proposal_id,
                "proposal": refreshed.model_dump(mode="json"),
            }

    def apply_proposal(
        self,
        proposal: KnowledgePRProposal | str,
        *,
        actor: str = "human",
        propagate_staleness: bool = True,
    ) -> list[str]:
        """Explicitly apply a reviewed Knowledge PR proposal to canonical Markdown + SQLite."""
        self._last_change_id = None
        with self.mutation_lock():
            if isinstance(proposal, str):
                loaded = self.load_proposal(proposal)
                if loaded is None:
                    raise KeyError(f"Knowledge PR proposal '{proposal}' not found")
                proposal_obj = loaded
            else:
                proposal_obj = proposal

            if self.proposal_is_outdated(proposal_obj):
                raise ValueError("Proposal is outdated: graph changed since preview. Generate a new proposal for review.")

            nodes_by_id, edges_by_source, _ = self._load_graph_snapshot()
            sim_nodes, sim_edges, touched, deleted = self._simulate_operations(
                nodes_by_id, edges_by_source, copy.deepcopy(proposal_obj.operations)
            )

            now = datetime.now(UTC).isoformat(timespec="seconds")
            semantically_changed: list[tuple[str, StalenessSeverity]] = []
            applied: list[str] = []
            editorial_ids = _extract_editorial_only_update_ids(proposal_obj.operations)
            editorial_applied_ids: set[str] = set()
            prop_file = self.proposals_dir / f"{proposal_obj.proposal_id}.json"

            with self._change_scope() as (before_files, is_outer):
                before_obs = self._obs_json_snapshot() if is_outer else {}
                if self.proposal_is_outdated(proposal_obj):
                    raise ValueError("Proposal is outdated: graph changed before apply. Generate a new proposal for review.")
                raw_proposal = prop_file.read_text(encoding="utf-8") if prop_file.is_file() else None
                expected_hashes = dict(proposal_obj.preview_hashes or {})
                for cid in sorted(touched):
                    self._snapshot_claim_before_write(cid)
                for cid in sorted(touched):
                    live_hashes = self._proposal_hashes(proposal_obj.operations)
                    if any(expected_hashes.get(k) != digest for k, digest in live_hashes.items()):
                        raise ClaimWriteConflict("Proposal conflict: graph changed before write; generate a new preview.")
                    tracked_disk = self._current_disk_hashes(expected_hashes.keys())
                    if any((tracked_disk[k] or "absent") != digest for k, digest in expected_hashes.items()):
                        raise ClaimWriteConflict("Proposal conflict: graph changed before write; generate a new preview.")
                    if cid in deleted or cid not in sim_nodes:
                        self._delete_claim(cid)
                        expected_hashes[cid] = "absent"
                        applied.append(cid)
                        continue

                    old_node = nodes_by_id.get(cid)
                    new_node = sim_nodes[cid].model_copy(update={"updated_at": now})
                    if any(
                        a.role == "verification_receipt"
                        or (a.file and is_receipt_artifact_path(a.file))
                        for a in new_node.artifacts
                    ):
                        receipt = select_claim_receipt(self.evidence_root, new_node.artifacts)
                        if receipt is not None:
                            promoted_rel = promote_receipt_to_tracked(self.project_root, receipt)
                            norm_arts = [
                                a
                                for a in new_node.artifacts
                                if a.role != "verification_receipt"
                                and not (
                                    a.file
                                    and is_receipt_artifact_path(a.file)
                                    and Path(a.file).stem == receipt.receipt_id
                                )
                            ]
                            norm_arts.append(
                                ArtifactRef(
                                    file=promoted_rel,
                                    run_id=receipt.run_id,
                                    role="verification_receipt",
                                )
                            )
                            new_node = new_node.model_copy(update={"artifacts": norm_arts})
                    new_edges = sim_edges.get(cid, [])

                    is_editorial_write = False
                    chg_sev: str | None = None
                    chg_reason = ""
                    if old_node is not None:
                        content_changed = _content_sha256(old_node) != _content_sha256(new_node)
                        invalidating_status = (
                            new_node.status != old_node.status
                            and new_node.status in INVALIDATING_STATUSES
                        )
                        if invalidating_status:
                            chg_sev = "hard"
                            chg_reason = f"knowledge_pr:{proposal_obj.proposal_id}"
                            semantically_changed.append((cid, "hard"))
                        elif content_changed:
                            if not propagate_staleness or cid in editorial_ids:
                                is_editorial_write = True
                                editorial_applied_ids.add(cid)
                            else:
                                chg_sev = "soft"
                                chg_reason = f"knowledge_pr:{proposal_obj.proposal_id}"
                                semantically_changed.append((cid, "soft"))
                        elif cid in editorial_ids:
                            editorial_applied_ids.add(cid)

                    self._write_claim(
                        new_node,
                        new_edges,
                        editorial=is_editorial_write,
                        change_severity=chg_sev,
                        change_reason=chg_reason,
                        refresh_baseline=False,
                    )
                    expected_hashes[cid] = hashlib.sha256(render_claim_markdown(new_node, new_edges).encode()).hexdigest()
                    applied.append(cid)

                self.store.append_event(
                    action="apply_knowledge_pr",
                    actor=actor,
                    payload={
                        "proposal_id": proposal_obj.proposal_id,
                        "title": proposal_obj.title,
                        "applied_nodes": applied,
                        "deleted_nodes": sorted(deleted),
                    },
                )

                self.rebuild_index()

                from .observation import (
                    clear_own_drift,
                    refresh_verified_baseline,
                    refresh_working_premise_baseline,
                )

                nodes_after, _, edges_after = self._load_graph_snapshot_unlocked()
                for cid in sorted(touched):
                    if cid in deleted or cid not in nodes_after or cid in editorial_applied_ids:
                        continue
                    node_after = nodes_after[cid]
                    if is_active_verified(node_after):
                        clear_own_drift(self, cid)
                        refresh_verified_baseline(
                            self, cid, nodes=nodes_after, all_edges=edges_after
                        )
                    elif is_active_draft(node_after):
                        refresh_working_premise_baseline(
                            self, cid, nodes=nodes_after, all_edges=edges_after
                        )

                if propagate_staleness:
                    for cid, sev in semantically_changed:
                        if cid not in deleted and cid in sim_nodes:
                            self.propagate_staleness(
                                cid,
                                reason=f"knowledge_pr:{proposal_obj.proposal_id}",
                                actor=actor,
                                exclude_ids=touched,
                                severity=sev,
                            )

                proposal_batch_effects: list[dict[str, Any]] = []
                if raw_proposal is not None and prop_file.is_file():
                    prop_file.unlink()
                    prop_rel = str(prop_file.relative_to(self.project_root)).replace("\\", "/")
                    proposal_batch_effects.append(
                        {
                            "kind": "file",
                            "path": prop_rel,
                            "before": raw_proposal,
                            "after": None,
                        }
                    )
                if is_outer:
                    proposal_batch_effects.extend(self._build_obs_batch_effect(before_obs))

                if is_outer and (before_files or proposal_batch_effects):
                    affected = sorted(before_files.keys())
                    node_actions: dict[str, Literal["added", "updated", "removed", "linked"]] = {}
                    affected_titles: list[str] = []
                    for cid in affected:
                        if cid in deleted or cid not in sim_nodes:
                            node_actions[cid] = "removed"
                            old_n = nodes_by_id.get(cid)
                            affected_titles.append(old_n.title if old_n is not None else cid)
                        elif cid not in nodes_by_id:
                            node_actions[cid] = "added"
                            affected_titles.append(sim_nodes[cid].title)
                        else:
                            node_actions[cid] = "updated"
                            affected_titles.append(sim_nodes[cid].title)
                    self._record_change(
                        actor=actor,
                        action="apply_proposal",
                        summary=f"Applied proposal: {proposal_obj.title}",
                        affected_nodes=affected,
                        affected_titles=affected_titles,
                        node_actions=node_actions,
                        before_files=before_files,
                        batch_effects=proposal_batch_effects,
                    )

            return applied

    def dismiss_proposal(self, proposal_id: str, *, actor: str = "human") -> bool:
        """Dismiss a pending knowledge proposal reversibly without mutating canonical claim files."""
        self._last_change_id = None
        validate_claim_id(proposal_id)
        with self.mutation_lock():
            self._check_pending_revert()
            prop_file = self.proposals_dir / f"{proposal_id}.json"
            if not prop_file.is_file():
                raise KeyError(f"Knowledge PR proposal '{proposal_id}' not found")

            raw_proposal = prop_file.read_text(encoding="utf-8")
            title = ""
            affected_nodes: list[str] = []
            try:
                parsed = json.loads(raw_proposal)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                if isinstance(parsed.get("title"), str):
                    title = parsed["title"]
                raw_affected = parsed.get("affected_nodes")
                if isinstance(raw_affected, list):
                    affected_nodes = [str(cid) for cid in raw_affected if cid]

            prop_file.unlink()
            self.store.append_event(
                action="dismiss_knowledge_pr",
                actor=actor,
                payload={
                    "proposal_id": proposal_id,
                    "title": title,
                },
            )
            prop_rel = str(prop_file.relative_to(self.project_root)).replace("\\", "/")
            display_title = title or proposal_id
            affected_titles = [self._title_for_claim(cid) for cid in affected_nodes]
            self._record_change(
                actor=actor,
                action="dismiss_proposal",
                summary=f"Dismissed proposal: {display_title}",
                affected_nodes=affected_nodes,
                affected_titles=affected_titles,
                node_actions={cid: "updated" for cid in affected_nodes},
                before_files={},
                batch_effects=[
                    {
                        "kind": "file",
                        "path": prop_rel,
                        "before": raw_proposal,
                        "after": None,
                    }
                ],
            )
            return True

    def reopen_proposal(self, proposal_id: str, *, actor: str = "human") -> dict[str, Any]:
        """Restore a previously dismissed proposal by reverting its latest active dismissal."""
        validate_claim_id(proposal_id)
        with self.mutation_lock():
            prop_rel = str(
                (self.proposals_dir / f"{proposal_id}.json").relative_to(self.project_root)
            ).replace("\\", "/")
            state = self._load_history_state()
            target_change_id: str | None = None
            for raw in reversed(state["entries"]):
                if raw.get("action") != "dismiss_proposal" or raw.get("reverted", False):
                    continue
                effects = raw.get("batch_effects")
                if isinstance(effects, list) and any(
                    isinstance(eff, Mapping) and eff.get("path") == prop_rel for eff in effects
                ):
                    cid = raw.get("change_id")
                    if isinstance(cid, str) and cid:
                        target_change_id = cid
                        break
            if target_change_id is None:
                raise KeyError(f"No reversible dismissal found for proposal '{proposal_id}'")
            return self.revert_change(target_change_id, actor=actor)

    def verify_event_log(self) -> ChainVerificationResult:
        """Verify the SHA-256 hash chain of `.lemmata/events.jsonl`."""
        return self.store.verify_chain()

    def latest_event_seq(self) -> int:
        """Return the latest monotonic event sequence number from `.lemmata/events.jsonl`."""
        return self.store.latest_event_seq()

    def check_claim_concurrency(
        self,
        claim_id: str,
        *,
        expected_event_seq: int | None = None,
        expected_semantic_sha256: str | None = None,
    ) -> tuple[bool, str]:
        """Return `(has_conflict, reason)` if `claim_id` changed after a caller's context snapshot."""
        existing_pair = self.store.read_claim(claim_id)
        if expected_semantic_sha256 and existing_pair is not None:
            actual_sha = existing_pair[0].semantic_sha256()
            if actual_sha != expected_semantic_sha256:
                return (
                    True,
                    f"Claim '{claim_id}' semantic hash changed since snapshot "
                    f"({expected_semantic_sha256[:12]} != {actual_sha[:12]}).",
                )
        if expected_event_seq is not None:
            latest_seq = self.latest_event_seq()
            if latest_seq > expected_event_seq:
                for ev in self.store.read_events():
                    if ev.seq <= expected_event_seq or ev.action == "update_visual_layout":
                        continue
                    payload = ev.payload or {}
                    touched_scalars = {
                        payload.get("claim_id"),
                        payload.get("node_id"),
                        payload.get("source"),
                        payload.get("target"),
                        payload.get("trigger_id"),
                        payload.get("root_claim_id"),
                    }
                    touched_lists = (
                        payload.get("applied_nodes"),
                        payload.get("directly_affected"),
                        payload.get("transitively_affected"),
                        payload.get("stale_ids"),
                        payload.get("affected_ids"),
                        payload.get("restored_nodes"),
                        payload.get("deleted_nodes"),
                        payload.get("modified_neighbors"),
                        payload.get("claim_ids"),
                    )
                    in_list = any(
                        isinstance(seq_val, list) and claim_id in seq_val
                        for seq_val in touched_lists
                    )
                    if claim_id in touched_scalars or in_list:
                        return (
                            True,
                            f"Claim '{claim_id}' was modified in event #{ev.seq} ({ev.action}) "
                            f"after snapshot event_seq={expected_event_seq} (latest={latest_seq}).",
                        )
        return False, ""

    @staticmethod
    def is_claim_protected(
        existing: ClaimNode,
        curator_watermarks: Mapping[str, str] | None = None,
    ) -> tuple[bool, str]:
        """Return `(protected, reason)` for an existing claim node."""
        return is_claim_protected(existing, curator_watermarks)
