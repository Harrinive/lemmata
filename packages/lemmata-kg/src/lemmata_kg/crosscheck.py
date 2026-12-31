from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core.config import LOCAL_STATE_DIR
from lemmata_core.models import (
    VISUAL_LAYOUT_FIELDS,
    ClaimCrosscheck,
    ClaimKind,
    ClaimNode,
    CrosscheckOutcome,
    EpistemicStatus,
    KnowledgeEdge,
)
from lemmata_core.paths import file_lock
from lemmata_core.text_sanitize import normalize_prose_escapes
from pydantic import ValidationError

from .markdown_store import MarkdownClaimStore, _atomic_write_text, validate_claim_id
from .observation import load_state as load_observation_state
from .review_findings import review_findings
from .staleness import (
    claim_content_sha256,
    compute_effective_upstream_boundary,
    evaluate_graph_staleness,
    own_drift_signature,
    resolve_effective_rev,
)

if TYPE_CHECKING:
    from .engine import KnowledgeGraphEngine

CROSSCHECK_VERSION = 1
CROSSCHECKS_FILENAME = "crosschecks.json"

_NON_CROSSCHECKABLE_STATUSES: frozenset[EpistemicStatus] = frozenset(
    {
        EpistemicStatus.REFUTED,
        EpistemicStatus.SUPERSEDED,
        EpistemicStatus.QUARANTINED,
    }
)
_VALID_OUTCOMES: frozenset[str] = frozenset({"clean", "discrepancy"})


def _crosschecks_path(project_root: Path | str) -> Path:
    return Path(project_root) / LOCAL_STATE_DIR / CROSSCHECKS_FILENAME


def is_crosscheckable_node(node: ClaimNode) -> bool:
    return node.kind != ClaimKind.QUESTION and node.status not in _NON_CROSSCHECKABLE_STATUSES


def crosscheck_context_sha256(
    claim_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    obs_state: Mapping[str, Any] | None,
) -> str:
    """Compute the revision-pinned context digest for a claim's cross-check.

    Excludes the claim's own `status` so researcher acceptance preserves a valid
    cross-check, while substantive edits to the claim, substantive edits or status
    changes to its effective upstream boundary, or own propagated drift expire it.
    """
    node = nodes[claim_id]
    state: Mapping[str, Any] = obs_state if isinstance(obs_state, Mapping) else {}
    raw_claims = state.get("claims")
    claims_rec: Mapping[str, Any] = raw_claims if isinstance(raw_claims, Mapping) else {}
    raw_own_drifts = state.get("own_drifts")
    own_drifts: Mapping[str, Any] = raw_own_drifts if isinstance(raw_own_drifts, Mapping) else {}

    upstream_ids, _ = compute_effective_upstream_boundary(claim_id, nodes, all_edges)
    upstream_entries: list[list[str]] = []
    for uid in sorted(upstream_ids):
        u_node = nodes.get(uid)
        if u_node is None:
            upstream_entries.append([uid, "", "missing"])
            continue
        u_sha = claim_content_sha256(u_node)
        u_eff = resolve_effective_rev(u_sha, claims_rec.get(uid))
        upstream_entries.append([uid, u_eff, u_node.status.value])

    payload = {
        "content_sha256": claim_content_sha256(node),
        "upstream": upstream_entries,
        "own_drift_sig": own_drift_signature(own_drifts.get(claim_id, [])),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _read_crosscheck_store_raw(path: Path) -> dict[str, dict[str, Any]]:
    if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, Mapping):
        return {}
    raw_claims = raw.get("claims")
    if not isinstance(raw_claims, Mapping):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for cid, entry in raw_claims.items():
        if isinstance(cid, str) and isinstance(entry, Mapping):
            out[cid] = dict(entry)
    return out


def _write_crosscheck_store_raw(path: Path, claims: Mapping[str, dict[str, Any]]) -> None:
    payload = {
        "version": CROSSCHECK_VERSION,
        "claims": dict(sorted(claims.items())),
    }
    _atomic_write_text(path, json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def _semantic_sha256_for_status_literal(node: ClaimNode, raw_status: str) -> str:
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


def _matches_node_semantic_hash(node: ClaimNode, recorded_sha: Any) -> bool:
    if not isinstance(recorded_sha, str) or not recorded_sha:
        return False
    if recorded_sha == node.semantic_sha256():
        return True
    legacy_statuses = {
        EpistemicStatus.DRAFT: ("working", "proposed"),
        EpistemicStatus.ACCEPTED: ("verified",),
    }.get(node.status, ())
    return any(
        recorded_sha == _semantic_sha256_for_status_literal(node, legacy)
        for legacy in legacy_statuses
    )


def _save_crosscheck_entry(
    target_root: Path,
    claim_id: str,
    entry: ClaimCrosscheck,
    *,
    store: MarkdownClaimStore,
) -> ClaimCrosscheck:
    path = _crosschecks_path(target_root)
    with file_lock(path):
        claims = _read_crosscheck_store_raw(path)
        claims[claim_id] = entry.model_dump(mode="json")
        _write_crosscheck_store_raw(path, claims)
    store.append_event(
        action="record_crosscheck",
        actor=entry.actor,
        payload={
            "claim_id": claim_id,
            "outcome": entry.outcome,
            "note": entry.note,
            "revision": entry.revision,
            "session_id": entry.session_id,
        },
    )
    return entry


def repin_clean_crosscheck_if_matching(
    project_root: Path | str,
    claim_id: str,
    *,
    old_revision: str,
    new_revision: str,
) -> bool:
    if not old_revision or not new_revision or old_revision == new_revision:
        return False
    path = _crosschecks_path(project_root)
    if not path.is_file() or path.is_symlink():
        return False
    with file_lock(path):
        claims = _read_crosscheck_store_raw(path)
        raw_entry = claims.get(claim_id)
        if not isinstance(raw_entry, Mapping):
            return False
        if raw_entry.get("outcome") != "clean" or raw_entry.get("revision") != old_revision:
            return False
        updated = dict(raw_entry)
        updated["revision"] = new_revision
        claims[claim_id] = updated
        _write_crosscheck_store_raw(path, claims)
        return True


def record_crosscheck(
    root: Path | str,
    claim_id: str,
    *,
    outcome: CrosscheckOutcome,
    note: str = "",
    actor: str = "acpira",
    session_id: str | None = None,
    engine: KnowledgeGraphEngine | None = None,
    allow_retired: bool = False,
) -> ClaimCrosscheck:
    """Record a revision-pinned cross-check for a non-question claim."""
    cid = validate_claim_id(claim_id.strip())
    if outcome not in _VALID_OUTCOMES:
        raise ValueError(f"Invalid crosscheck outcome {outcome!r}. Valid options: clean, discrepancy")

    if engine is not None:
        eng = engine
        target_root = eng.project_root
    else:
        from .engine import KnowledgeGraphEngine

        target_root = Path(root)
        eng = KnowledgeGraphEngine(target_root)

    with eng.mutation_lock():
        nodes, _, all_edges = eng._load_graph_snapshot_unlocked()
        node = nodes.get(cid)
        if node is None:
            raise ValueError(f"Claim '{cid}' does not exist")
        if node.kind == ClaimKind.QUESTION:
            raise ValueError(f"Question claim '{cid}' cannot be crosschecked")
        if not allow_retired and node.status in _NON_CROSSCHECKABLE_STATUSES:
            raise ValueError(f"Cannot crosscheck {node.status.value} claim '{cid}'")

        obs_state = load_observation_state(target_root)
        revision = crosscheck_context_sha256(cid, nodes, all_edges, obs_state)
        clean_note = normalize_prose_escapes(note.strip()) if note and note.strip() else ""
        clean_actor = actor.strip() if isinstance(actor, str) and actor.strip() else "acpira"
        clean_sid = (
            session_id.strip() if isinstance(session_id, str) and session_id.strip() else None
        )
        entry = ClaimCrosscheck(
            outcome=outcome,
            note=clean_note,
            revision=revision,
            actor=clean_actor,
            session_id=clean_sid,
            updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        return _save_crosscheck_entry(target_root, cid, entry, store=eng.store)


def _load_stored_crosschecks(
    target_root: Path,
    active_nodes: Mapping[str, ClaimNode],
    ctx_sha_for: Callable[[str], str],
) -> dict[str, ClaimCrosscheck]:
    result: dict[str, ClaimCrosscheck] = {}
    raw_stored = _read_crosscheck_store_raw(_crosschecks_path(target_root))
    for cid, raw_entry in raw_stored.items():
        if cid not in active_nodes:
            continue
        try:
            parsed = ClaimCrosscheck.model_validate(raw_entry)
        except ValidationError:
            continue
        if parsed.revision == ctx_sha_for(cid):
            result[cid] = parsed
    return result


def _merge_legacy_review_findings(
    target_root: Path,
    active_nodes: Mapping[str, ClaimNode],
    result: dict[str, ClaimCrosscheck],
    ctx_sha_for: Callable[[str], str],
) -> None:
    legacy_findings = review_findings(target_root, active_nodes.values())
    for cid, finding in legacy_findings.items():
        if cid in result or cid not in active_nodes:
            continue
        if finding.get("outcome") in ("error", "unresolved"):
            result[cid] = ClaimCrosscheck(
                outcome="discrepancy",
                note=str(finding.get("evidence") or ""),
                revision=ctx_sha_for(cid),
                actor="lemmata-verifier",
            )


def _merge_legacy_independent_reviews(
    target_root: Path,
    nodes: Mapping[str, ClaimNode],
    active_nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    obs_state: Mapping[str, Any] | None,
    result: dict[str, ClaimCrosscheck],
    ctx_sha_for: Callable[[str], str],
) -> None:
    events_path = MarkdownClaimStore(target_root).events_path
    if not events_path.is_file() or events_path.is_symlink():
        return
    latest_passing: dict[str, tuple[str, str]] = {}
    try:
        with events_path.open("rb") as stream:
            for line in stream:
                if b'"independent_review"' not in line:
                    continue
                event = json.loads(line)
                if (
                    not isinstance(event, dict)
                    or event.get("action") != "independent_review"
                    or event.get("actor") != "lemmata-verifier"
                ):
                    continue
                payload = event.get("payload")
                if not isinstance(payload, dict):
                    continue
                cid = str(payload.get("claim_id") or "")
                if cid in result or cid not in active_nodes:
                    continue
                node = active_nodes[cid]
                if not _matches_node_semantic_hash(node, payload.get("published_sha256")):
                    continue
                verdict = str(payload.get("verdict") or "").strip().lower()
                if verdict in ("accepted", "verified"):
                    latest_passing[cid] = (
                        str(payload.get("rationale") or ""),
                        str(event.get("timestamp") or datetime.now(UTC).isoformat(timespec="seconds")),
                    )
                elif verdict in ("draft", "working", "proposed", "refuted"):
                    latest_passing.pop(cid, None)
    except (OSError, ValueError, RecursionError):
        return

    if not latest_passing:
        return
    staleness_map = evaluate_graph_staleness(nodes, all_edges, obs_state)
    for cid, (rationale, ts) in latest_passing.items():
        st = staleness_map.get(cid)
        if st is not None and st.level == "direct":
            continue
        result[cid] = ClaimCrosscheck(
            outcome="clean",
            note=rationale[:1200],
            revision=ctx_sha_for(cid),
            actor="lemmata-verifier",
            updated_at=ts,
        )


def load_crosschecks(
    root: Path | str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    obs_state: Mapping[str, Any] | None,
) -> dict[str, ClaimCrosscheck]:
    """Load current, revision-matched cross-checks plus legacy review findings/events."""
    target_root = Path(root)
    active_nodes = {cid: node for cid, node in nodes.items() if is_crosscheckable_node(node)}
    if not active_nodes:
        return {}

    ctx_sha_by_id: dict[str, str] = {}

    def _ctx_sha(cid: str) -> str:
        cached = ctx_sha_by_id.get(cid)
        if cached is None:
            cached = crosscheck_context_sha256(cid, nodes, all_edges, obs_state)
            ctx_sha_by_id[cid] = cached
        return cached

    result = _load_stored_crosschecks(target_root, active_nodes, _ctx_sha)
    _merge_legacy_review_findings(target_root, active_nodes, result, _ctx_sha)
    _merge_legacy_independent_reviews(
        target_root, nodes, active_nodes, all_edges, obs_state, result, _ctx_sha
    )
    return result
