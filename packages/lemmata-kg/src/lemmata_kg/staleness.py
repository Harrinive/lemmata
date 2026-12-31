"""Pure domain logic for derived claim staleness, 1-hop early cutoff, and severity tiers.

This module has zero disk, SQLite, or lock I/O. Every function operates strictly
on in-memory graph snapshots (`nodes`, `all_edges`) and the parsed observation
state (`obs_state`).
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Literal, NamedTuple

from lemmata_core.models import (
    VISUAL_LAYOUT_FIELDS,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    DriftCause,
    DriftCauseKind,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    StalenessSeverity,
    parse_claim_status,
)

TARGET_TO_SOURCE_HARD_EDGES: frozenset[EdgeKind] = frozenset(
    {
        EdgeKind.DEPENDS_ON,
        EdgeKind.ASSUMES,
        EdgeKind.DERIVED_FROM,
        EdgeKind.VALID_IN,
    }
)


class PropagationPair(NamedTuple):
    upstream: str
    downstream: str

TERMINAL_INVALIDATING_STATUSES: frozenset[EpistemicStatus] = frozenset(
    {
        EpistemicStatus.REFUTED,
        EpistemicStatus.SUPERSEDED,
        EpistemicStatus.QUARANTINED,
    }
)

TERMINAL_INVALIDATING_STATUS_VALUES: frozenset[str] = frozenset(
    s.value for s in TERMINAL_INVALIDATING_STATUSES
)

INVALIDATING_STATUSES: frozenset[EpistemicStatus] = TERMINAL_INVALIDATING_STATUSES | {
    EpistemicStatus.STALE,
}

INVALIDATING_STATUS_VALUES: frozenset[str] = frozenset(s.value for s in INVALIDATING_STATUSES)

_STATUS_TO_UPSTREAM_CAUSE: dict[str, tuple[DriftCauseKind, str]] = {
    EpistemicStatus.REFUTED.value: ("upstream_refuted", "was refuted"),
    EpistemicStatus.SUPERSEDED.value: ("upstream_superseded", "was superseded"),
    EpistemicStatus.QUARANTINED.value: ("upstream_quarantined", "was quarantined"),
    EpistemicStatus.STALE.value: ("upstream_stale", "was marked stale"),
}

_PROPAGATED_OWN_DRIFT_KINDS: frozenset[str] = frozenset(
    {"conventions_drift", "logic_hash_drift", "receipt_drift"}
)


def claim_content_sha256(node: ClaimNode) -> str:
    data = node.model_dump(
        mode="json",
        exclude={
            *VISUAL_LAYOUT_FIELDS,
            "summary",
            "tags",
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
    if isinstance(data.get("artifacts"), list):
        data["artifacts"] = [
            art
            for art in data["artifacts"]
            if not (isinstance(art, dict) and art.get("role") == "citation")
        ]
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_claim_staleness_eligible(node: ClaimNode) -> bool:
    """Return True if a claim is an active accepted/stale checkpoint eligible for staleness.

    Excludes archived/retired claims, unaccepted `WORKING` drafts, and `QUESTION` nodes;
    causal traversal still walks through ineligible bridges.
    """
    return (
        node.priority != ClaimPriority.ARCHIVED
        and node.kind != ClaimKind.QUESTION
        and node.status
        not in {
            EpistemicStatus.WORKING,
            EpistemicStatus.REFUTED,
            EpistemicStatus.SUPERSEDED,
            EpistemicStatus.QUARANTINED,
        }
    )


def is_active_verified(node: ClaimNode) -> bool:
    return node.status == EpistemicStatus.ACCEPTED and is_claim_staleness_eligible(node)


def is_active_working(node: ClaimNode) -> bool:
    """Return True if a claim is an active non-question WORKING draft."""
    return (
        node.status == EpistemicStatus.WORKING
        and node.priority != ClaimPriority.ARCHIVED
        and node.kind != ClaimKind.QUESTION
    )


def _normalize_status_str(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        return ""
    try:
        return parse_claim_status(raw).value
    except ValueError:
        return raw.strip().lower()


def propagation_edge_pair(
    edge: KnowledgeEdge,
    *,
    include_supports: bool = False,
) -> PropagationPair | None:
    if edge.kind in TARGET_TO_SOURCE_HARD_EDGES or edge.kind == EdgeKind.VISUALIZES:
        return PropagationPair(upstream=edge.target, downstream=edge.source)
    if include_supports and edge.kind == EdgeKind.SUPPORTS:
        return PropagationPair(upstream=edge.source, downstream=edge.target)
    return None


def claim_causal_pairs(
    edges: Iterable[KnowledgeEdge],
    *,
    include_supports: bool = False,
) -> list[list[str]]:
    pairs = {
        pair
        for edge in edges
        if (pair := propagation_edge_pair(edge, include_supports=include_supports)) is not None
    }
    return sorted([list(p) for p in pairs])


def resolve_effective_rev(
    content_sha: str,
    claim_rec: Mapping[str, Any] | None,
) -> str:
    if not isinstance(claim_rec, Mapping):
        return content_sha
    aliases = claim_rec.get("editorial_aliases")
    if isinstance(aliases, Mapping):
        mapped = aliases.get(content_sha)
        if isinstance(mapped, str) and mapped:
            return mapped
    return content_sha


def parse_drift_causes(raw: Any) -> list[DriftCause]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    parsed: list[DriftCause] = []
    for item in raw:
        if isinstance(item, DriftCause):
            parsed.append(item)
        elif isinstance(item, Mapping):
            try:
                parsed.append(DriftCause.model_validate(item))
            except Exception:
                continue
    return parsed


def own_drift_signature(causes: Sequence[DriftCause | Mapping[str, Any]]) -> str:
    parsed = parse_drift_causes(causes)
    tokens = sorted(
        {
            f"{c.kind}:{c.severity}:{c.source_id or ''}:{c.detail}"
            for c in parsed
            if c.kind in _PROPAGATED_OWN_DRIFT_KINDS
        }
    )
    return "|".join(tokens)


def compute_effective_upstream_boundary(
    claim_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
) -> tuple[set[str], list[list[str]]]:
    """Walk backwards along hard edges from `claim_id` to its effective upstream boundary.

    Stops at any active eligible checkpoint (`is_claim_staleness_eligible(u)`).
    Traverses THROUGH ineligible bridges (`proposed`, `question`, `archived`,
    `refuted`, `superseded`, `quarantined`, or missing) while also recording those
    bridge IDs in `upstream_ids` so bridge own-drifts and status transitions are captured.
    """
    incoming: dict[str, set[str]] = {}
    own_edges: list[KnowledgeEdge] = []
    for edge in all_edges:
        if edge.source == claim_id:
            own_edges.append(edge)
        pair = propagation_edge_pair(edge, include_supports=False)
        if pair is None:
            continue
        upstream, downstream = pair
        incoming.setdefault(downstream, set()).add(upstream)

    own_causal = claim_causal_pairs(own_edges, include_supports=False)
    visited: set[str] = {claim_id}
    upstream_ids: set[str] = set()
    queue: deque[str] = deque([claim_id])

    while queue:
        curr = queue.popleft()
        for u in sorted(incoming.get(curr, ())):
            if u in visited:
                continue
            visited.add(u)
            upstream_ids.add(u)
            u_node = nodes.get(u)
            if u_node is not None and is_claim_staleness_eligible(u_node):
                continue
            queue.append(u)

    return upstream_ids, own_causal


def compute_propagation_buckets(
    trigger_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    *,
    exclude_ids: Iterable[str] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Classify hard downstream dependents into `(direct_checkpoints, indirect_descendants, all_transitive)`.

    - Walks hard downstream edges (`include_supports=False`), cycle-safe.
    - Traverses THROUGH ineligible bridges and `exclude_ids` to locate first eligible
      checkpoints (`direct_checkpoints`).
    - Any eligible node reached strictly behind a `direct_checkpoint` is in `indirect_descendants`.
    - `all_transitive` is the full hard downstream closure excluding `trigger_id` and `exclude_ids`.
    """
    excluded = {str(cid) for cid in (exclude_ids or ())}
    adj: dict[str, set[str]] = {cid: set() for cid in nodes}
    for edge in all_edges:
        pair = propagation_edge_pair(edge, include_supports=False)
        if pair is None:
            continue
        upstream, downstream = pair
        if downstream in nodes:
            adj.setdefault(upstream, set()).add(downstream)

    all_visited: set[str] = {trigger_id}
    all_queue: deque[str] = deque([trigger_id])
    all_transitive_set: set[str] = set()
    while all_queue:
        curr = all_queue.popleft()
        for nxt in sorted(adj.get(curr, ())):
            if nxt in all_visited:
                continue
            all_visited.add(nxt)
            if nxt not in excluded:
                all_transitive_set.add(nxt)
            all_queue.append(nxt)

    unblocked_visited: set[str] = {trigger_id}
    unblocked_queue: deque[str] = deque([trigger_id])
    direct_set: set[str] = set()
    while unblocked_queue:
        curr = unblocked_queue.popleft()
        for nxt in sorted(adj.get(curr, ())):
            if nxt in unblocked_visited:
                continue
            unblocked_visited.add(nxt)
            node = nodes.get(nxt)
            if nxt not in excluded and node is not None and is_claim_staleness_eligible(node):
                direct_set.add(nxt)
                continue
            unblocked_queue.append(nxt)

    indirect_set = {
        cid
        for cid in all_transitive_set
        if cid not in direct_set
        and cid in nodes
        and is_claim_staleness_eligible(nodes[cid])
    }
    return sorted(direct_set), sorted(indirect_set), sorted(all_transitive_set)


def _dedupe_causes(causes: Sequence[DriftCause]) -> list[DriftCause]:
    seen: set[tuple[str, str, str | None, str]] = set()
    out: list[DriftCause] = []
    for cause in causes:
        key = (cause.kind, cause.severity, cause.source_id, cause.detail)
        if key not in seen:
            seen.add(key)
            out.append(cause)
    return out


def _direct_terminal_upstream_causes(
    cid: str,
    node: ClaimNode,
    edges_by_source: Mapping[str, Sequence[KnowledgeEdge]],
    nodes: Mapping[str, ClaimNode],
    working_baseline: Mapping[str, Any] | None,
) -> list[DriftCause]:
    """Return 1-hop hard causes for an active non-question WORKING claim whose premise died.

    Fires ONLY when an immediate hard dependency (`depends_on`, `assumes`, `derived_from`,
    `valid_in`, `visualizes`) recorded in `working_premise_baselines` later transitioned to a
    terminally invalidated status (`superseded`, `refuted`, `quarantined`). Soft edits, `stale`
    flags, and solver/convention edits keep `working` drafts fresh, and these causes never
    cascade to deeper claims.
    """
    if not is_active_working(node) or not isinstance(working_baseline, Mapping):
        return []
    direct_upstreams: set[str] = set()
    for edge in edges_by_source.get(cid, ()):
        pair = propagation_edge_pair(edge, include_supports=False)
        if pair is None or pair.downstream != cid or pair.upstream == cid:
            continue
        direct_upstreams.add(pair.upstream)
    causes: list[DriftCause] = []
    for uid in sorted(direct_upstreams):
        if uid not in working_baseline:
            continue
        u_node = nodes.get(uid)
        if u_node is None:
            continue
        exp_status = _normalize_status_str(working_baseline.get(uid, ""))
        cur_status = u_node.status.value
        if cur_status != exp_status and cur_status in TERMINAL_INVALIDATING_STATUS_VALUES:
            kind_str, verb = _STATUS_TO_UPSTREAM_CAUSE[cur_status]
            causes.append(
                DriftCause(
                    kind=kind_str,
                    severity="hard",
                    source_id=uid,
                    detail=f"Upstream claim '{uid}' {verb}",
                )
            )
    return _dedupe_causes(causes)


def evaluate_graph_staleness(
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    obs_state: Mapping[str, Any] | None,
) -> dict[str, ClaimStaleness]:
    """Derive per-claim `ClaimStaleness` across the entire graph without any I/O."""
    state: Mapping[str, Any] = obs_state if isinstance(obs_state, Mapping) else {}
    raw_claims = state.get("claims")
    claims_rec: Mapping[str, Any] = raw_claims if isinstance(raw_claims, Mapping) else {}
    raw_baselines = state.get("verified_baselines")
    baselines: Mapping[str, Any] = raw_baselines if isinstance(raw_baselines, Mapping) else {}
    raw_working_baselines = state.get("working_premise_baselines")
    working_baselines: Mapping[str, Any] = (
        raw_working_baselines if isinstance(raw_working_baselines, Mapping) else {}
    )
    raw_own_drifts = state.get("own_drifts")
    own_drifts_raw: Mapping[str, Any] = (
        raw_own_drifts if isinstance(raw_own_drifts, Mapping) else {}
    )

    own_drifts_by_id: dict[str, list[DriftCause]] = {
        str(cid): parse_drift_causes(raw) for cid, raw in own_drifts_raw.items()
    }
    own_drift_sig_by_id: dict[str, str] = {
        cid: own_drift_signature(causes) for cid, causes in own_drifts_by_id.items()
    }

    eff_rev_by_id: dict[str, str] = {}
    for cid, node in nodes.items():
        sha = claim_content_sha256(node)
        eff_rev_by_id[cid] = resolve_effective_rev(sha, claims_rec.get(cid))

    edges_by_source: dict[str, list[KnowledgeEdge]] = {cid: [] for cid in nodes}
    downstream_adj: dict[str, set[str]] = {cid: set() for cid in nodes}
    for edge in all_edges:
        if edge.source in edges_by_source:
            edges_by_source[edge.source].append(edge)
        pair = propagation_edge_pair(edge, include_supports=False)
        if pair is None:
            continue
        up, down = pair
        if up in nodes and down in nodes and up != down:
            downstream_adj[up].add(down)

    current_causal_by_id: dict[str, list[list[str]]] = {
        cid: claim_causal_pairs(elist, include_supports=False)
        for cid, elist in edges_by_source.items()
    }

    result: dict[str, ClaimStaleness] = {}
    for cid, node in nodes.items():
        if node.status == EpistemicStatus.STALE:
            node_causes = list(own_drifts_by_id.get(cid, []))
            if not node_causes:
                node_causes = [
                    DriftCause(
                        kind="explicit_stale",
                        severity="hard",
                        source_id=cid,
                        detail="Claim is explicitly marked stale",
                    )
                ]
            node_causes = _dedupe_causes(node_causes)
            direct_roots = sorted({c.source_id or cid for c in node_causes})
            result[cid] = ClaimStaleness(
                claim_id=cid,
                level="direct",
                severity="hard",
                causes=node_causes,
                waiting_on=[],
                direct_root_ids=direct_roots,
            )
            continue

        if not is_claim_staleness_eligible(node):
            working_causes = _direct_terminal_upstream_causes(
                cid, node, edges_by_source, nodes, working_baselines.get(cid)
            )
            if working_causes:
                direct_roots = sorted({c.source_id or cid for c in working_causes})
                result[cid] = ClaimStaleness(
                    claim_id=cid,
                    level="direct",
                    severity="hard",
                    causes=working_causes,
                    waiting_on=[],
                    direct_root_ids=direct_roots,
                )
            else:
                result[cid] = ClaimStaleness(claim_id=cid, level="fresh", severity="none")
            continue

        causes: list[DriftCause] = list(own_drifts_by_id.get(cid, []))
        baseline = baselines.get(cid)
        if isinstance(baseline, Mapping):
            expected_causal = baseline.get("causal", [])
            actual_causal = current_causal_by_id.get(cid, [])
            if expected_causal != actual_causal:
                causes.append(
                    DriftCause(
                        kind="causal_edge_changed",
                        severity="hard",
                        source_id=cid,
                        detail="Hard dependency edges changed since verification",
                    )
                )

            upstream_revs = baseline.get("upstream_revs")
            if isinstance(upstream_revs, Mapping):
                for uid, expected_snap in sorted(upstream_revs.items()):
                    if not isinstance(expected_snap, Mapping):
                        continue
                    if uid not in nodes:
                        causes.append(
                            DriftCause(
                                kind="upstream_deleted",
                                severity="hard",
                                source_id=uid,
                                detail=f"Upstream claim '{uid}' was deleted",
                            )
                        )
                        continue
                    u_node = nodes[uid]
                    exp_rev = str(expected_snap.get("substantive_rev", ""))
                    exp_status = _normalize_status_str(expected_snap.get("status", ""))
                    exp_drift_sig = str(expected_snap.get("own_drift_sig", ""))

                    cur_rev = eff_rev_by_id[uid]
                    cur_status = u_node.status.value
                    cur_drift_sig = own_drift_sig_by_id.get(uid, "")

                    if cur_status != exp_status and cur_status in _STATUS_TO_UPSTREAM_CAUSE:
                        kind_str, verb = _STATUS_TO_UPSTREAM_CAUSE[cur_status]
                        causes.append(
                            DriftCause(
                                kind=kind_str,
                                severity="hard",
                                source_id=uid,
                                detail=f"Upstream claim '{uid}' {verb}",
                            )
                        )

                    if cur_drift_sig != exp_drift_sig and cur_drift_sig:
                        for u_cause in own_drifts_by_id.get(uid, []):
                            if u_cause.kind in _PROPAGATED_OWN_DRIFT_KINDS:
                                causes.append(
                                    DriftCause(
                                        kind=u_cause.kind,
                                        severity="hard",
                                        source_id=uid,
                                        detail=u_cause.detail
                                        or f"Upstream claim '{uid}' drifted ({u_cause.kind})",
                                    )
                                )

                    if cur_rev != exp_rev:
                        u_rec = claims_rec.get(uid)
                        rec_sev = (
                            u_rec.get("change_severity")
                            if isinstance(u_rec, Mapping)
                            else None
                        )
                        rec_reason = (
                            str(u_rec.get("change_reason") or "")
                            if isinstance(u_rec, Mapping)
                            else ""
                        )
                        edit_sev: Literal["soft", "hard"] = "hard" if rec_sev == "hard" else "soft"
                        causes.append(
                            DriftCause(
                                kind="upstream_edited",
                                severity=edit_sev,
                                source_id=uid,
                                detail=rec_reason
                                or f"Upstream claim '{uid}' content changed",
                            )
                        )

        causes = _dedupe_causes(causes)
        if causes:
            sev: StalenessSeverity = (
                "hard" if any(c.severity == "hard" for c in causes) else "soft"
            )
            direct_roots = sorted({c.source_id or cid for c in causes})
            result[cid] = ClaimStaleness(
                claim_id=cid,
                level="direct",
                severity=sev,
                causes=causes,
                waiting_on=[],
                direct_root_ids=direct_roots,
            )
        else:
            result[cid] = ClaimStaleness(claim_id=cid, level="fresh", severity="none")

    propagating_direct_ids = {
        cid
        for cid, st in result.items()
        if st.level == "direct" and is_claim_staleness_eligible(nodes[cid])
    }
    if not propagating_direct_ids:
        return result

    intrinsic_direct_ids: set[str] = set()
    for cid in propagating_direct_ids:
        if nodes[cid].status == EpistemicStatus.STALE:
            intrinsic_direct_ids.add(cid)
        elif own_drift_sig_by_id.get(cid):
            own_keys = {
                (c.kind, c.severity, c.source_id, c.detail)
                for c in own_drifts_by_id.get(cid, [])
                if c.kind in _PROPAGATED_OWN_DRIFT_KINDS
            }
            res_keys = {
                (c.kind, c.severity, c.source_id, c.detail)
                for c in result[cid].causes
            }
            if res_keys and res_keys <= own_keys:
                intrinsic_direct_ids.add(cid)

    def _baseline_acknowledges(child_id: str, ancestor_id: str) -> bool:
        if not is_active_verified(nodes[child_id]):
            return False
        bl = baselines.get(child_id)
        if not isinstance(bl, Mapping):
            return False
        up_revs = bl.get("upstream_revs")
        if not isinstance(up_revs, Mapping):
            return False
        snap = up_revs.get(ancestor_id)
        if not isinstance(snap, Mapping):
            return False
        return (
            str(snap.get("substantive_rev", "")) == eff_rev_by_id[ancestor_id]
            and _normalize_status_str(snap.get("status", "")) == nodes[ancestor_id].status.value
            and str(snap.get("own_drift_sig", "")) == own_drift_sig_by_id.get(ancestor_id, "")
        )

    waiting_on_by_id: dict[str, set[str]] = {}
    for direct_id in sorted(propagating_direct_ids):
        is_intrinsic = direct_id in intrinsic_direct_ids
        visited: set[str] = {direct_id}
        queue: deque[str] = deque([direct_id])
        while queue:
            curr = queue.popleft()
            for nxt in sorted(downstream_adj.get(curr, ())):
                if nxt in visited or nxt in propagating_direct_ids:
                    continue
                visited.add(nxt)
                if is_intrinsic and _baseline_acknowledges(nxt, direct_id):
                    continue
                if is_active_verified(nodes[nxt]):
                    waiting_on_by_id.setdefault(nxt, set()).add(direct_id)
                queue.append(nxt)

    for cid in sorted(waiting_on_by_id):
        waiting_on = sorted(waiting_on_by_id[cid])
        ind_sev: StalenessSeverity = (
            "hard" if any(result[w].severity == "hard" for w in waiting_on) else "soft"
        )
        root_ids: set[str] = set()
        for w in waiting_on:
            w_roots = result[w].direct_root_ids
            if w_roots:
                root_ids.update(w_roots)
            else:
                root_ids.add(w)

        result[cid] = ClaimStaleness(
            claim_id=cid,
            level="indirect",
            severity=ind_sev,
            causes=[],
            waiting_on=waiting_on,
            direct_root_ids=sorted(root_ids),
        )

    return result


def effective_claim_status(
    node: ClaimNode,
    staleness: ClaimStaleness | None,
) -> EpistemicStatus:
    """Return `STALE` when a claim is explicitly or directly derived stale, else `node.status`."""
    if node.status == EpistemicStatus.STALE:
        return EpistemicStatus.STALE
    if staleness is not None and staleness.level == "direct":
        return EpistemicStatus.STALE
    return node.status
