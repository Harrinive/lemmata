"""Deterministic research frontier and provenance-preserving context packet builder (`lemmata-kg`)."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from lemmata_core.backtracks import load_backtracks, regime_value_matches
from lemmata_core.config import BACKTRACKS_REL, CONTRACTS_REL, LENSES_REL
from lemmata_core.context_limits import compact_value
from lemmata_core.models import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    ClaimStaleness,
    ContextPacket,
    EdgeKind,
    EpistemicStatus,
    FrontierItem,
    KnowledgeEdge,
    ResearchFrontier,
    WriteFence,
)

from lemmata_kg.curator import DEFAULT_STATE_REL, load_curator_state
from lemmata_kg.engine import (
    KnowledgeGraphEngine,
    _downstream_targets_for_edge,
    is_claim_protected,
)
from lemmata_kg.observation import load_state
from lemmata_kg.organizer import LensSpec, _find_cycle_nodes, derive_core_order, load_lenses
from lemmata_kg.staleness import effective_claim_status, evaluate_graph_staleness

_TOKEN_RE = re.compile(r"[a-z0-9_]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "over",
        "when",
        "where",
        "what",
        "which",
        "about",
        "using",
        "check",
        "run",
        "test",
        "show",
        "plot",
        "model",
        "claim",
        "result",
        "regime",
        "value",
    }
)
_RETIRED_STATUSES = frozenset({EpistemicStatus.SUPERSEDED, EpistemicStatus.REFUTED})
_QUESTION_RESOLVING_EDGE_KINDS = frozenset(
    {EdgeKind.SUPPORTS, EdgeKind.REFUTES, EdgeKind.SUPERSEDES}
)
_HARD_DEPENDENCY_EDGE_KINDS = frozenset(
    {EdgeKind.DEPENDS_ON, EdgeKind.DERIVED_FROM, EdgeKind.ASSUMES, EdgeKind.VALID_IN}
)
_EXPLORE_REASON_RANK = {
    "competing_pictures": 0,
    "open_question": 1,
    "untested_bottleneck": 2,
}


def _extract_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS}


def _sorted_core_spine_ids(
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge] | None = None,
) -> list[str]:
    if all_edges is not None:
        return derive_core_order(list(nodes_by_id.values()), all_edges)
    return sorted(
        [cid for cid, n in nodes_by_id.items() if n.priority == ClaimPriority.CORE],
    )


def _select_active_lens(
    workspace_root: Path,
    lens_id: str | None,
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge] | None = None,
) -> LensSpec:
    lenses = load_lenses(workspace_root, include_auto=False)
    auto_lens = LensSpec(
        id="auto",
        title="All Core Claims",
        spine=_sorted_core_spine_ids(nodes_by_id, all_edges),
        appendix=[],
    )
    if lens_id:
        if lens_id == "auto":
            return auto_lens
        for spec in lenses:
            if spec.id == lens_id:
                return spec
        raise KeyError(f"Lens '{lens_id}' not found under {LENSES_REL}/")
    explicit = [spec for spec in lenses if spec.id != "auto" and spec.spine]
    return explicit[0] if explicit else auto_lens


def _resolve_spine_ids(
    lens: LensSpec,
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge] | None = None,
) -> list[str]:
    spine_ids = [cid for cid in lens.spine if cid in nodes_by_id]
    return spine_ids if spine_ids else _sorted_core_spine_ids(nodes_by_id, all_edges)


def _build_dependency_maps(
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge],
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    upstream_of: dict[str, set[str]] = {cid: set() for cid in nodes_by_id}
    downstream_of: dict[str, set[str]] = {cid: set() for cid in nodes_by_id}
    for edge in all_edges:
        pair = _downstream_targets_for_edge(edge, nodes_by_id)
        if pair is None:
            continue
        up, down = pair
        if up in nodes_by_id and down in nodes_by_id and up != down:
            downstream_of[up].add(down)
            upstream_of[down].add(up)
    return upstream_of, downstream_of


def _transitive_count(start_id: str, adj: dict[str, set[str]]) -> int:
    visited: set[str] = {start_id}
    queue: deque[str] = deque([start_id])
    while queue:
        curr = queue.popleft()
        for nxt in adj.get(curr, ()):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return len(visited) - 1


def _upstream_cone_ids(start_id: str, upstream_of: dict[str, set[str]]) -> set[str]:
    visited: set[str] = {start_id}
    queue: deque[str] = deque([start_id])
    while queue:
        curr = queue.popleft()
        for prev in upstream_of.get(curr, ()):
            if prev not in visited:
                visited.add(prev)
                queue.append(prev)
    return visited


def _is_direct_stale(
    cid: str,
    node: ClaimNode,
    staleness_map: Mapping[str, ClaimStaleness] | None,
) -> bool:
    if node.status == EpistemicStatus.STALE:
        return True
    st = staleness_map.get(cid) if staleness_map is not None else None
    return st is not None and st.level == "direct"


def _compute_parallel_groups(
    candidate_ids: list[str],
    upstream_of: dict[str, set[str]],
    nodes_by_id: dict[str, ClaimNode],
    staleness_map: Mapping[str, ClaimStaleness] | None = None,
) -> list[list[str]]:
    """Partition ready obligations into groups whose mutable upstream cones do not intersect."""
    cones: dict[str, set[str]] = {}
    for cid in candidate_ids:
        raw_cone = _upstream_cone_ids(cid, upstream_of)
        cones[cid] = {
            nid
            for nid in raw_cone
            if nid in nodes_by_id
            and effective_claim_status(
                nodes_by_id[nid],
                staleness_map.get(nid) if staleness_map is not None else None,
            )
            != EpistemicStatus.ACCEPTED
        } | {cid}

    groups: list[list[str]] = []
    group_footprints: list[set[str]] = []
    for cid in candidate_ids:
        cset = cones[cid]
        placed = False
        for idx, footprint in enumerate(group_footprints):
            if footprint.isdisjoint(cset):
                groups[idx].append(cid)
                footprint.update(cset)
                placed = True
                break
        if not placed:
            groups.append([cid])
            group_footprints.append(set(cset))
    return groups


def _build_verify_queue(
    nodes_by_id: dict[str, ClaimNode],
    upstream_of: dict[str, set[str]],
    blast_by_id: dict[str, int],
    spine_set: set[str],
    lens_cone_ids: set[str],
    staleness_map: Mapping[str, ClaimStaleness] | None = None,
) -> list[FrontierItem]:
    verify_items: list[FrontierItem] = []
    seen_verify: set[str] = set()
    smap = staleness_map or {}

    stale_candidates = [
        cid
        for cid, node in nodes_by_id.items()
        if _is_direct_stale(cid, node, smap) and node.priority != ClaimPriority.ARCHIVED
    ]
    stale_roots = [
        cid
        for cid in stale_candidates
        if not any(
            _is_direct_stale(p, nodes_by_id[p], smap)
            for p in upstream_of.get(cid, ())
            if p in nodes_by_id
        )
    ]

    def _stale_sev_rank(cid: str) -> int:
        st = smap.get(cid)
        sev = st.severity if st is not None else ("hard" if nodes_by_id[cid].status == EpistemicStatus.STALE else "none")
        return 0 if sev == "hard" else 1

    stale_roots.sort(
        key=lambda c: (0 if c in lens_cone_ids else 1, _stale_sev_rank(c), -blast_by_id[c], c)
    )
    for cid in stale_roots:
        node = nodes_by_id[cid]
        st = smap.get(cid)
        seen_verify.add(cid)
        verify_items.append(
            FrontierItem(
                claim_id=cid,
                title=node.title,
                kind=node.kind,
                status=effective_claim_status(node, st),
                priority=node.priority,
                queue="verify",
                reason="stale_root",
                blast_radius=blast_by_id[cid],
                dependencies_verified=all(
                    effective_claim_status(nodes_by_id[p], smap.get(p))
                    == EpistemicStatus.ACCEPTED
                    for p in upstream_of.get(cid, ())
                    if p in nodes_by_id and nodes_by_id[p].status not in _RETIRED_STATUSES
                ),
                suggested_action=(
                    f"Re-verify stale root '{cid}' after upstream drift before re-checking downstream claims."
                ),
                staleness_severity=(
                    st.severity
                    if st is not None
                    else ("hard" if node.status == EpistemicStatus.STALE else "none")
                ),
                drift_causes=list(st.causes) if st is not None else [],
            )
        )

    ready_pool = lens_cone_ids if lens_cone_ids else {
        cid
        for cid, n in nodes_by_id.items()
        if n.priority in {ClaimPriority.CORE, ClaimPriority.SUPPORTING}
    }
    ready_leaves: list[str] = []
    for cid in sorted(ready_pool):
        if cid in seen_verify:
            continue
        node = nodes_by_id[cid]
        if node.status != EpistemicStatus.WORKING:
            continue
        if node.kind == ClaimKind.QUESTION:
            continue
        active_prereqs = [
            p
            for p in upstream_of.get(cid, ())
            if p in nodes_by_id and nodes_by_id[p].status not in _RETIRED_STATUSES
        ]
        if all(
            effective_claim_status(nodes_by_id[p], smap.get(p)) == EpistemicStatus.ACCEPTED
            for p in active_prereqs
        ):
            ready_leaves.append(cid)

    ready_leaves.sort(key=lambda c: (0 if c not in spine_set else 1, -blast_by_id[c], c))
    for cid in ready_leaves:
        node = nodes_by_id[cid]
        seen_verify.add(cid)
        verify_items.append(
            FrontierItem(
                claim_id=cid,
                title=node.title,
                kind=node.kind,
                status=node.status,
                priority=node.priority,
                queue="verify",
                reason="ready_core_leaf",
                blast_radius=blast_by_id[cid],
                dependencies_verified=True,
                suggested_action=(
                    f"Verify ready prerequisite '{cid}' (all upstream dependencies are verified)."
                ),
            )
        )
    return verify_items


def _question_hypotheses(
    question_id: str, nodes: dict[str, ClaimNode], edges: list[KnowledgeEdge],
) -> list[KnowledgeEdge]:
    return sorted((edge for edge in edges
                   if edge.target == question_id
                   and edge.kind in {EdgeKind.SUPPORTS, EdgeKind.REFUTES}
                   and edge.source in nodes
                   and nodes[edge.source].kind != ClaimKind.QUESTION
                   and nodes[edge.source].status == EpistemicStatus.WORKING
                   and nodes[edge.source].priority != ClaimPriority.ARCHIVED),
                  key=lambda edge: (edge.source, edge.kind.value))


def _independent_hypotheses(
    hypothesis_ids: set[str],
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge],
) -> list[str]:
    """Return maximal independent hypotheses not subsumed by a downstream dependent in the same set."""
    if len(hypothesis_ids) < 2:
        return sorted(hypothesis_ids)
    dep_upstream: dict[str, set[str]] = {cid: set() for cid in nodes_by_id}
    for edge in all_edges:
        if (
            edge.kind in _HARD_DEPENDENCY_EDGE_KINDS
            and edge.source in nodes_by_id
            and edge.target in nodes_by_id
            and edge.source != edge.target
        ):
            dep_upstream[edge.source].add(edge.target)
    ancestors: dict[str, set[str]] = {
        hid: _upstream_cone_ids(hid, dep_upstream) for hid in hypothesis_ids
    }
    return [
        hid
        for hid in sorted(hypothesis_ids)
        if not any(hid in ancestors[other] for other in hypothesis_ids if other != hid)
    ]


def _build_explore_queue(
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge],
    blast_by_id: dict[str, int],
    max_explore: int,
) -> list[FrontierItem]:
    explore_candidates: list[FrontierItem] = []
    seen_explore: set[str] = set()
    incident_edges: dict[str, list[KnowledgeEdge]] = {cid: [] for cid in nodes_by_id}
    for edge in all_edges:
        if edge.source in incident_edges:
            incident_edges[edge.source].append(edge)
        if edge.target in incident_edges and edge.target != edge.source:
            incident_edges[edge.target].append(edge)

    for cid, node in sorted(nodes_by_id.items()):
        if node.kind != ClaimKind.QUESTION or cid in seen_explore:
            continue
        if node.priority == ClaimPriority.ARCHIVED or node.status in {
            EpistemicStatus.SUPERSEDED,
            EpistemicStatus.REFUTED,
        }:
            continue
        linked_proposed = {edge.source for edge in _question_hypotheses(cid, nodes_by_id, all_edges)}
        competing_independent = _independent_hypotheses(linked_proposed, nodes_by_id, all_edges)
        resolved_by_verified = False
        for edge in incident_edges.get(cid, ()):
            other_id = edge.target if edge.source == cid else edge.source
            other = nodes_by_id.get(other_id)
            if other is None or other.kind == ClaimKind.QUESTION:
                continue
            if (
                other.status == EpistemicStatus.ACCEPTED
                and edge.source == other_id
                and edge.target == cid
                and edge.kind in _QUESTION_RESOLVING_EDGE_KINDS
            ):
                resolved_by_verified = True

        if len(competing_independent) >= 2:
            seen_explore.add(cid)
            explore_candidates.append(
                FrontierItem(
                    claim_id=cid,
                    title=node.title,
                    kind=node.kind,
                    status=node.status,
                    priority=node.priority,
                    queue="explore",
                    reason="competing_pictures",
                    blast_radius=blast_by_id[cid] + len(competing_independent),
                    dependencies_verified=True,
                    suggested_action=(
                        f"Run the cheapest discriminating toy model or extreme limit separating "
                        f"{len(competing_independent)} competing proposed pictures for '{cid}'."
                    ),
                )
            )
        elif not resolved_by_verified:
            seen_explore.add(cid)
            explore_candidates.append(
                FrontierItem(
                    claim_id=cid,
                    title=node.title,
                    kind=node.kind,
                    status=node.status,
                    priority=node.priority,
                    queue="explore",
                    reason="open_question",
                    blast_radius=blast_by_id[cid],
                    dependencies_verified=True,
                    suggested_action=(
                        f"Propose a minimal toy model or limiting-case check for open question '{cid}'."
                    ),
                )
            )

    bottleneck_candidates = sorted(
        (
            (blast_by_id[cid], cid, node)
            for cid, node in nodes_by_id.items()
            if node.kind == ClaimKind.ASSUMPTION
            and node.priority != ClaimPriority.ARCHIVED
            and node.status == EpistemicStatus.WORKING
            and blast_by_id[cid] > 0
        ),
        key=lambda t: (-t[0], t[1]),
    )[:10]
    for downstream_count, cid, node in bottleneck_candidates:
        if cid in seen_explore:
            continue
        seen_explore.add(cid)
        explore_candidates.append(
            FrontierItem(
                claim_id=cid,
                title=node.title,
                kind=node.kind,
                status=node.status,
                priority=node.priority,
                queue="explore",
                reason="untested_bottleneck",
                blast_radius=downstream_count,
                dependencies_verified=True,
                suggested_action=(
                    f"Stress-test bottleneck assumption '{cid}' (supports {downstream_count} downstream claims) at its regime boundary."
                ),
            )
        )

    explore_candidates.sort(
        key=lambda item: (_EXPLORE_REASON_RANK[item.reason], -item.blast_radius, item.claim_id)
    )
    return explore_candidates[: max(0, int(max_explore))]


def _evaluate_lens_readiness(
    spine_ids: list[str],
    lens_cone_ids: set[str],
    nodes_by_id: dict[str, ClaimNode],
    all_edges: list[KnowledgeEdge],
    staleness_map: Mapping[str, ClaimStaleness] | None = None,
) -> tuple[bool, list[str]]:
    blocking_reasons: list[str] = []
    if not spine_ids:
        blocking_reasons.append("No core spine claims defined in active lens or graph.")
    cycle_nodes = _find_cycle_nodes(
        {cid for cid in lens_cone_ids if cid in nodes_by_id},
        [e for e in all_edges if e.source in lens_cone_ids and e.target in lens_cone_ids],
    )
    if cycle_nodes:
        blocking_reasons.append(f"Dependency cycle inside lens cone: {', '.join(cycle_nodes)}.")

    stale_in_lens = sorted(
        cid for cid in lens_cone_ids if _is_direct_stale(cid, nodes_by_id[cid], staleness_map)
    )
    if stale_in_lens:
        blocking_reasons.append(f"Stale claims in lens cone: {', '.join(stale_in_lens[:5])}.")

    broken_in_lens = sorted(
        cid
        for cid in lens_cone_ids
        if nodes_by_id[cid].status in {EpistemicStatus.REFUTED, EpistemicStatus.QUARANTINED}
    )
    if broken_in_lens:
        blocking_reasons.append(
            f"Refuted or quarantined claims in lens cone: {', '.join(broken_in_lens[:5])}."
        )

    working_in_lens = sorted(
        cid
        for cid in lens_cone_ids
        if nodes_by_id[cid].status == EpistemicStatus.WORKING
        and nodes_by_id[cid].kind != ClaimKind.QUESTION
    )
    if working_in_lens:
        blocking_reasons.append(
            f"Unaccepted working claims in lens cone ({len(working_in_lens)}): {', '.join(working_in_lens[:5])}."
        )

    return bool(spine_ids) and not blocking_reasons, blocking_reasons


def compute_research_frontier(
    workspace_root: Path | str,
    *,
    lens_id: str | None = None,
    max_explore: int = 5,
    engine: KnowledgeGraphEngine | None = None,
) -> ResearchFrontier:
    """Compute a deterministic two-queue research frontier directly from canonical knowledge files."""
    root = Path(workspace_root).expanduser().resolve()
    eng = engine or KnowledgeGraphEngine(root)
    nodes_by_id, _, all_edges = eng._load_graph_snapshot()
    staleness_map = evaluate_graph_staleness(nodes_by_id, all_edges, load_state(root))
    event_seq = eng.latest_event_seq()

    lens = _select_active_lens(root, lens_id, nodes_by_id, all_edges)
    upstream_of, downstream_of = _build_dependency_maps(nodes_by_id, all_edges)
    spine_ids = _resolve_spine_ids(lens, nodes_by_id, all_edges)

    lens_cone_ids: set[str] = set()
    for cid in spine_ids:
        lens_cone_ids.update(_upstream_cone_ids(cid, upstream_of))
    for cid in lens.appendix:
        if cid in nodes_by_id:
            lens_cone_ids.update(_upstream_cone_ids(cid, upstream_of))

    blast_by_id = {cid: _transitive_count(cid, downstream_of) for cid in nodes_by_id}
    verify_items = _build_verify_queue(
        nodes_by_id, upstream_of, blast_by_id, set(spine_ids), lens_cone_ids, staleness_map
    )
    explore_items = _build_explore_queue(nodes_by_id, all_edges, blast_by_id, max_explore)
    lens_ready, blocking_reasons = _evaluate_lens_readiness(
        spine_ids, lens_cone_ids, nodes_by_id, all_edges, staleness_map
    )
    parallel_groups = _compute_parallel_groups(
        [item.claim_id for item in verify_items],
        upstream_of,
        nodes_by_id,
        staleness_map,
    )

    return ResearchFrontier(
        lens_id=lens.id,
        event_seq=event_seq,
        verify_queue=verify_items,
        explore_queue=explore_items,
        parallel_groups=parallel_groups,
        lens_ready=lens_ready,
        blocking_reasons=blocking_reasons,
    )


def match_relevant_claims(
    workspace_root: Path | str,
    text: str,
    *,
    regime: Mapping[str, Any] | None = None,
    exclude_ids: set[str] | None = None,
    limit: int = 5,
    engine: KnowledgeGraphEngine | None = None,
    nodes: list[ClaimNode] | None = None,
    staleness_map: Mapping[str, ClaimStaleness] | None = None,
) -> list[dict[str, Any]]:
    """Return top matching `verified`, `stale`, or `refuted` claims for preflight and context packets."""
    root = Path(workspace_root).expanduser().resolve()
    eng = engine
    if nodes is None:
        eng = eng or KnowledgeGraphEngine(root)
        nodes_by_id, _, all_edges = eng._load_graph_snapshot()
        nodes = list(nodes_by_id.values())
        if staleness_map is None:
            staleness_map = evaluate_graph_staleness(nodes_by_id, all_edges, load_state(root))
    elif staleness_map is None and eng is not None:
        staleness_map = eng.get_staleness_map()
    if not nodes:
        return []

    smap = staleness_map or {}
    query_tokens = _extract_tokens(text)
    excluded = exclude_ids or set()
    query_lower = text.lower()
    scored: list[tuple[int, int, str, ClaimNode, EpistemicStatus]] = []
    status_weight = {
        EpistemicStatus.REFUTED: 3,
        EpistemicStatus.STALE: 2,
        EpistemicStatus.ACCEPTED: 1,
        EpistemicStatus.WORKING: 0,
    }

    for node in nodes:
        if node.id in excluded or node.status == EpistemicStatus.SUPERSEDED:
            continue
        eff_status = effective_claim_status(node, smap.get(node.id))
        score = 5 if (node.id.lower() in query_lower and len(node.id) >= 3) else 0
        hay_tokens = _extract_tokens(
            f"{node.title} {node.summary} {node.statement[:500]} {' '.join(node.tags)} {node.cluster or ''}"
        )
        score += len(query_tokens & hay_tokens) * 2
        if regime and node.regime:
            for k, val in regime.items():
                if k in node.regime and regime_value_matches(val, node.regime[k]):
                    score += 3
        if score >= 2 or (
            not query_tokens
            and not regime
            and eff_status in {EpistemicStatus.STALE, EpistemicStatus.REFUTED}
        ):
            scored.append((score, status_weight.get(eff_status, 0), node.id, node, eff_status))

    scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
    return [
        {
            "id": node.id,
            "kind": node.kind.value,
            "title": node.title,
            "summary": node.summary,
            "status": eff_status.value,
            "priority": node.priority.value,
            "regime": node.regime,
            "artifacts": [a.model_dump(mode="json", exclude_none=True) for a in node.artifacts],
            "statement_excerpt": node.statement[:300],
        }
        for _, _, _, node, eff_status in scored[:limit]
    ]


def _bounded_packet(packet: ContextPacket, max_bytes: int = 32768) -> ContextPacket:
    if len(packet.model_dump_json().encode()) <= max_bytes:
        return packet
    data = packet.model_dump(mode="json")
    list_fields = ("cone_nodes", "selection_witnesses", "cone_edges", "matching_backtracks",
                   "core_spine", "matching_claims")
    selected = {row["claim_id"] for row in packet.selection_witnesses}
    nodes = sorted(packet.cone_nodes, key=lambda row: (row["id"] != packet.target_id,
                                                     row["id"] not in selected, row["id"]))
    result = packet.model_copy(deep=True)
    for field in list_fields:
        setattr(result, field, [])
    result.node_hashes = {}
    result.write_fence.protected_claim_ids = []
    result.context_omissions = {field: len(data[field]) for field in list_fields}
    result.context_omissions["protected_claim_ids"] = len(packet.write_fence.protected_claim_ids)
    result.context_omissions["excerpted_fields_or_items"] = 0

    def add(field: str, row: dict[str, Any]) -> bool:
        compact, count = compact_value(row)
        rows = getattr(result, field)
        rows.append(compact)
        cid = row.get("id")
        prior_hash = result.node_hashes.get(cid) if cid else None
        if cid and cid in packet.node_hashes:
            result.node_hashes[cid] = packet.node_hashes[cid]
        result.context_omissions[field] -= 1
        result.context_omissions["excerpted_fields_or_items"] += count
        if len(result.model_dump_json().encode()) > max_bytes:
            rows.pop()
            if cid:
                if prior_hash is None:
                    result.node_hashes.pop(cid, None)
                else:
                    result.node_hashes[cid] = prior_hash
            result.context_omissions[field] += 1
            result.context_omissions["excerpted_fields_or_items"] -= count
            return False
        return True

    for row in nodes:
        if row["id"] == packet.target_id:
            if not add("cone_nodes", row):
                raise ValueError("Context target cannot fit with exact artifact pointers; narrow the task.")
        elif row["id"] in selected:
            before = result.model_copy(deep=True)
            witnesses = [w for w in packet.selection_witnesses if w["claim_id"] == row["id"]]
            if not add("cone_nodes", row) or not all(add("selection_witnesses", w) for w in witnesses):
                result = before
    for row in nodes:
        if row["id"] != packet.target_id and row["id"] not in selected:
            add("cone_nodes", row)
    included = {row["id"] for row in result.cone_nodes}
    for edge in packet.cone_edges:
        if edge["source"] in included and edge["target"] in included:
            add("cone_edges", edge)
    for field in ("matching_backtracks", "core_spine", "matching_claims"):
        for row in data[field]:
            add(field, row)
    for cid in packet.write_fence.protected_claim_ids:
        result.write_fence.protected_claim_ids.append(cid)
        result.context_omissions["protected_claim_ids"] -= 1
        if len(result.model_dump_json().encode()) > max_bytes:
            result.write_fence.protected_claim_ids.pop()
            result.context_omissions["protected_claim_ids"] += 1
            break
    return result


def build_context_packet(
    workspace_root: Path | str,
    *,
    target_id: str | None = None,
    query: str | None = None,
    lens_id: str | None = None,
    max_depth: int | None = None,
    engine: KnowledgeGraphEngine | None = None,
) -> ContextPacket:
    """Build a bounded, provenance-preserving context packet with global spine, cone, and fences."""
    root = Path(workspace_root).expanduser().resolve()
    eng = engine or KnowledgeGraphEngine(root)
    snapshot = eng._load_graph_snapshot()
    nodes_by_id, _, all_edges = snapshot
    staleness_map = evaluate_graph_staleness(nodes_by_id, all_edges, load_state(root))
    event_seq = eng.latest_event_seq()
    curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)

    lens = _select_active_lens(root, lens_id, nodes_by_id, all_edges)
    spine_ids = _resolve_spine_ids(lens, nodes_by_id, all_edges)
    core_spine = [
        {
            "id": nodes_by_id[cid].id,
            "title": nodes_by_id[cid].title,
            "kind": nodes_by_id[cid].kind.value,
            "status": effective_claim_status(nodes_by_id[cid], staleness_map.get(cid)).value,
            "priority": nodes_by_id[cid].priority.value,
            "core_order": idx + 1,
            "cluster": nodes_by_id[cid].cluster,
        }
        for idx, cid in enumerate(spine_ids)
    ]

    cone_nodes_out: list[dict[str, Any]] = []
    cone_edges_out: list[dict[str, Any]] = []
    cone_ids: set[str] = set()
    node_hashes: dict[str, str] = {}
    search_text_parts: list[str] = [query] if query else []
    target_regime: dict[str, Any] = {}

    if target_id:
        if target_id not in nodes_by_id:
            raise KeyError(f"Target claim '{target_id}' does not exist")
        cone = eng.slice_cone(
            target_id,
            include_evidence=True,
            max_depth=max_depth,
            include_bottlenecks=False,
            snapshot=snapshot,
        )
        for node in cone.nodes:
            cone_ids.add(node.id)
            sem_sha = node.semantic_sha256()
            node_hashes[node.id] = sem_sha
            cone_nodes_out.append(
                {
                    "id": node.id,
                    "kind": node.kind.value,
                    "title": node.title,
                    "summary": node.summary,
                    "statement": node.statement,
                    "status": effective_claim_status(node, staleness_map.get(node.id)).value,
                    "priority": node.priority.value,
                    "regime": node.regime,
                    "artifacts": [
                        a.model_dump(mode="json", exclude_none=True) for a in node.artifacts
                    ],
                    "conventions_sha256": node.conventions_sha256,
                    "semantic_sha256": sem_sha,
                    "tags": list(node.tags),
                    "cluster": node.cluster,
                }
            )
        for edge in cone.edges:
            cone_edges_out.append(edge.model_dump(mode="json"))
        tgt = nodes_by_id[target_id]
        search_text_parts.extend([tgt.title, tgt.statement[:400], " ".join(tgt.tags)])
        target_regime = dict(tgt.regime)

    combined_query = " ".join(p for p in search_text_parts if p).strip()
    matching_claims = match_relevant_claims(
        root,
        combined_query,
        regime=target_regime or None,
        exclude_ids=cone_ids,
        limit=5,
        engine=eng,
        nodes=list(nodes_by_id.values()),
        staleness_map=staleness_map,
    )
    for item in matching_claims:
        cid = item["id"]
        if cid in nodes_by_id:
            node_hashes.setdefault(cid, nodes_by_id[cid].semantic_sha256())

    matching_backtracks: list[dict[str, Any]] = []
    bt_path = root / BACKTRACKS_REL
    if bt_path.is_file():
        entries = load_backtracks(bt_path)
        q_tokens = _extract_tokens(combined_query)
        for entry in entries:
            hit = False
            if not combined_query:
                hit = True
            else:
                hay = f"{entry.id} {entry.title} {entry.hypothesis} {entry.reason_ruled_out} {entry.regime}"
                if len(q_tokens & _extract_tokens(hay)) >= 1:
                    hit = True
                elif target_regime and entry.regime:
                    for k, val in target_regime.items():
                        if k in entry.regime and regime_value_matches(val, entry.regime[k]):
                            hit = True
                            break
            if hit:
                matching_backtracks.append(entry.model_dump(mode="json"))
                if len(matching_backtracks) >= 5:
                    break

    protected_ids = sorted(
        cid
        for cid, node in nodes_by_id.items()
        if is_claim_protected(node, curator_state.curator_last_semantic_sha256)[0]
    )

    return _bounded_packet(ContextPacket(
        target_id=target_id,
        event_seq=event_seq,
        node_hashes=node_hashes,
        core_spine=core_spine,
        matching_backtracks=matching_backtracks,
        matching_claims=matching_claims,
        selection_witnesses=[{"claim_id": edge.source, "edge": edge.model_dump(mode="json")}
                             for edge in _question_hypotheses(target_id, nodes_by_id, all_edges)]
                             if target_id and nodes_by_id[target_id].kind == ClaimKind.QUESTION else [],
        cone_nodes=cone_nodes_out,
        cone_edges=cone_edges_out,
        read_policy="soft_fence",
        write_fence=WriteFence(
            readonly_paths=[f"{CONTRACTS_REL}/"],
            protected_claim_ids=protected_ids,
            require_receipt_for_verified=True,
        ),
    ))
