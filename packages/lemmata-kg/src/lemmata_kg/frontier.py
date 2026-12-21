"""Deterministic research frontier and provenance-preserving context packet builder (`lemmata-kg`)."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from lemmata_core.backtracks import load_backtracks
from lemmata_core.models import (
    ClaimKind,
    ClaimNode,
    ClaimPriority,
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
from lemmata_kg.organizer import LensSpec, _find_cycle_nodes, load_lenses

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
_EXPLORE_REASON_RANK = {
    "unexplained_negative_result": 0,
    "competing_pictures": 1,
    "open_question": 2,
    "untested_bottleneck": 3,
}


def _extract_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS}


def _regime_value_matches(target: Any, rule: Any) -> bool:
    if isinstance(rule, Mapping) and ("min" in rule or "max" in rule):
        try:
            val = float(target)
        except (TypeError, ValueError):
            return False
        if "min" in rule and val < float(rule["min"]):
            return False
        return not ("max" in rule and val > float(rule["max"]))
    if isinstance(rule, list):
        return target in rule or str(target) in [str(x) for x in rule]
    if isinstance(target, (int, float)) and isinstance(rule, (int, float)):
        return abs(float(target) - float(rule)) <= 1e-12 * max(1.0, abs(float(rule)))
    return str(target).lower() == str(rule).lower()


def _select_active_lens(
    workspace_root: Path,
    lens_id: str | None,
    nodes_by_id: dict[str, ClaimNode],
) -> LensSpec:
    lenses = load_lenses(workspace_root, include_auto=False)
    auto_spine = sorted(
        [cid for cid, n in nodes_by_id.items() if n.priority == ClaimPriority.CORE],
        key=lambda c: (
            nodes_by_id[c].spine_order if nodes_by_id[c].spine_order is not None else 10**6,
            c,
        ),
    )
    auto_lens = LensSpec(id="auto", title="All Core Claims", spine=auto_spine, appendix=[])
    if lens_id:
        if lens_id == "auto":
            return auto_lens
        for spec in lenses:
            if spec.id == lens_id:
                return spec
        raise KeyError(f"Lens '{lens_id}' not found under knowledge/lenses/")
    explicit = [spec for spec in lenses if spec.id != "auto" and spec.spine]
    if explicit:
        return explicit[0]
    return auto_lens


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


def _compute_parallel_groups(
    candidate_ids: list[str],
    upstream_of: dict[str, set[str]],
    nodes_by_id: dict[str, ClaimNode],
) -> list[list[str]]:
    """Partition ready obligations into groups whose mutable upstream cones do not intersect."""
    cones: dict[str, set[str]] = {}
    for cid in candidate_ids:
        raw_cone = _upstream_cone_ids(cid, upstream_of)
        cones[cid] = {
            nid
            for nid in raw_cone
            if nid in nodes_by_id and nodes_by_id[nid].status != EpistemicStatus.VERIFIED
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
    event_seq = eng.latest_event_seq()

    lens = _select_active_lens(root, lens_id, nodes_by_id)
    upstream_of, downstream_of = _build_dependency_maps(nodes_by_id, all_edges)

    spine_ids = [cid for cid in lens.spine if cid in nodes_by_id]
    if not spine_ids:
        spine_ids = sorted(
            [cid for cid, n in nodes_by_id.items() if n.priority == ClaimPriority.CORE],
            key=lambda c: (
                nodes_by_id[c].spine_order if nodes_by_id[c].spine_order is not None else 10**6,
                c,
            ),
        )
    spine_set = set(spine_ids)

    lens_cone_ids: set[str] = set()
    for cid in spine_ids:
        lens_cone_ids.update(_upstream_cone_ids(cid, upstream_of))
    for cid in lens.appendix:
        if cid in nodes_by_id:
            lens_cone_ids.update(_upstream_cone_ids(cid, upstream_of))

    blast_by_id = {cid: _transitive_count(cid, downstream_of) for cid in nodes_by_id}

    # --- 1. Verify queue (stale roots first, then ready proposed leaves in lens cone) ---
    verify_items: list[FrontierItem] = []
    seen_verify: set[str] = set()

    stale_candidates = [
        cid
        for cid, node in nodes_by_id.items()
        if node.status == EpistemicStatus.STALE and node.priority != ClaimPriority.ARCHIVED
    ]
    stale_roots = [
        cid
        for cid in stale_candidates
        if not any(
            nodes_by_id[p].status == EpistemicStatus.STALE
            for p in upstream_of.get(cid, ())
            if p in nodes_by_id
        )
    ]
    stale_roots.sort(key=lambda c: (0 if c in lens_cone_ids else 1, -blast_by_id[c], c))
    for cid in stale_roots:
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
                reason="stale_root",
                blast_radius=blast_by_id[cid],
                dependencies_verified=all(
                    nodes_by_id[p].status == EpistemicStatus.VERIFIED
                    for p in upstream_of.get(cid, ())
                    if p in nodes_by_id and nodes_by_id[p].status not in _RETIRED_STATUSES
                ),
                suggested_action=f"Re-verify stale root '{cid}' after upstream drift before re-checking downstream claims.",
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
        if node.status != EpistemicStatus.PROPOSED:
            continue
        if node.kind in {ClaimKind.QUESTION, ClaimKind.NEGATIVE_RESULT}:
            continue
        active_prereqs = [
            p
            for p in upstream_of.get(cid, ())
            if p in nodes_by_id and nodes_by_id[p].status not in _RETIRED_STATUSES
        ]
        if all(nodes_by_id[p].status == EpistemicStatus.VERIFIED for p in active_prereqs):
            ready_leaves.append(cid)

    ready_leaves.sort(
        key=lambda c: (
            0 if c not in spine_set else 1,
            -blast_by_id[c],
            c,
        )
    )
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
                suggested_action=f"Verify ready prerequisite '{cid}' (all upstream dependencies are verified).",
            )
        )

    # --- 2. Explore queue (capped concrete signals, never an unbounded chore list) ---
    explore_candidates: list[FrontierItem] = []
    seen_explore: set[str] = set()

    incident_edges: dict[str, list[KnowledgeEdge]] = {cid: [] for cid in nodes_by_id}
    for edge in all_edges:
        if edge.source in incident_edges:
            incident_edges[edge.source].append(edge)
        if edge.target in incident_edges and edge.target != edge.source:
            incident_edges[edge.target].append(edge)

    # 2a. Unexplained negative results (active physical obstructions lacking a follow-up question or derivation)
    for cid, node in sorted(nodes_by_id.items()):
        if node.kind != ClaimKind.NEGATIVE_RESULT:
            continue
        if node.priority == ClaimPriority.ARCHIVED or node.status in _RETIRED_STATUSES:
            continue
        has_explanation_link = False
        for edge in incident_edges.get(cid, ()):
            other_id = edge.target if edge.source == cid else edge.source
            other = nodes_by_id.get(other_id)
            if other is None:
                continue
            if other.kind == ClaimKind.QUESTION:
                has_explanation_link = True
                break
            if edge.kind != EdgeKind.REFUTES and other.kind in {
                ClaimKind.DERIVATION,
                ClaimKind.CLAIM,
                ClaimKind.LEMMA,
            } and other.status == EpistemicStatus.VERIFIED:
                has_explanation_link = True
                break
        if not has_explanation_link:
            seen_explore.add(cid)
            explore_candidates.append(
                FrontierItem(
                    claim_id=cid,
                    title=node.title,
                    kind=node.kind,
                    status=node.status,
                    priority=node.priority,
                    queue="explore",
                    reason="unexplained_negative_result",
                    blast_radius=blast_by_id[cid],
                    dependencies_verified=True,
                    suggested_action=(
                        f"Formulate a sharp question or minimal toy model explaining the physical obstruction in '{cid}'."
                    ),
                )
            )

    # 2b & 2c. Active questions: competing proposed pictures first, then open questions
    for cid, node in sorted(nodes_by_id.items()):
        if node.kind != ClaimKind.QUESTION or cid in seen_explore:
            continue
        if node.priority == ClaimPriority.ARCHIVED or node.status in {
            EpistemicStatus.VERIFIED,
            EpistemicStatus.SUPERSEDED,
            EpistemicStatus.REFUTED,
        }:
            continue
        linked_proposed: set[str] = set()
        linked_verified: set[str] = set()
        for edge in incident_edges.get(cid, ()):
            other_id = edge.target if edge.source == cid else edge.source
            other = nodes_by_id.get(other_id)
            if other is None or other.kind == ClaimKind.QUESTION:
                continue
            if other.status == EpistemicStatus.PROPOSED and other.kind in {
                ClaimKind.CLAIM,
                ClaimKind.DERIVATION,
                ClaimKind.ASSUMPTION,
                ClaimKind.LEMMA,
            }:
                linked_proposed.add(other_id)
            elif other.status == EpistemicStatus.VERIFIED:
                linked_verified.add(other_id)

        if len(linked_proposed) >= 2:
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
                    blast_radius=blast_by_id[cid] + len(linked_proposed),
                    dependencies_verified=True,
                    suggested_action=(
                        f"Run the cheapest discriminating toy model or extreme limit separating "
                        f"{len(linked_proposed)} competing proposed pictures for '{cid}'."
                    ),
                )
            )
        elif not linked_verified:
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

    # 2d. Untested high-blast-radius bottleneck assumptions
    bottleneck_candidates = sorted(
        (
            (blast_by_id[cid], cid, node)
            for cid, node in nodes_by_id.items()
            if node.kind == ClaimKind.ASSUMPTION
            and node.priority != ClaimPriority.ARCHIVED
            and node.status not in _RETIRED_STATUSES
            and blast_by_id[cid] > 0
        ),
        key=lambda t: (-t[0], t[1]),
    )[:10]
    for downstream_count, cid, node in bottleneck_candidates:
        if cid in seen_explore:
            continue
        has_boundary_probe = any(
            nodes_by_id.get(e.source if e.target == cid else e.target) is not None
            and nodes_by_id[e.source if e.target == cid else e.target].kind
            in {ClaimKind.EVIDENCE, ClaimKind.NEGATIVE_RESULT}
            for e in incident_edges.get(cid, ())
        )
        if node.status == EpistemicStatus.PROPOSED or not has_boundary_probe:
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
    explore_items = explore_candidates[: max(0, int(max_explore))]

    # --- 3. Lens readiness & blocking reasons ---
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
        cid for cid in lens_cone_ids if nodes_by_id[cid].status == EpistemicStatus.STALE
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

    proposed_in_lens = sorted(
        cid
        for cid in lens_cone_ids
        if nodes_by_id[cid].status == EpistemicStatus.PROPOSED
        and nodes_by_id[cid].kind not in {ClaimKind.QUESTION, ClaimKind.NEGATIVE_RESULT}
    )
    if proposed_in_lens:
        blocking_reasons.append(
            f"Unverified proposed claims in lens cone ({len(proposed_in_lens)}): {', '.join(proposed_in_lens[:5])}."
        )

    lens_ready = bool(spine_ids) and not blocking_reasons
    parallel_groups = _compute_parallel_groups(
        [item.claim_id for item in verify_items],
        upstream_of,
        nodes_by_id,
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
) -> list[dict[str, Any]]:
    """Return top matching `verified`, `stale`, or `refuted` claims for preflight and context packets."""
    if nodes is None:
        root = Path(workspace_root).expanduser().resolve()
        eng = engine or KnowledgeGraphEngine(root)
        nodes = eng.list_nodes()
    if not nodes:
        return []

    query_tokens = _extract_tokens(text)
    excluded = exclude_ids or set()
    query_lower = text.lower()
    scored: list[tuple[int, int, str, ClaimNode]] = []
    status_weight = {
        EpistemicStatus.REFUTED: 3,
        EpistemicStatus.STALE: 2,
        EpistemicStatus.VERIFIED: 1,
        EpistemicStatus.PROPOSED: 0,
    }

    for node in nodes:
        if node.id in excluded:
            continue
        if node.status == EpistemicStatus.SUPERSEDED:
            continue
        score = 0
        if node.id.lower() in query_lower and len(node.id) >= 3:
            score += 5
        hay_tokens = _extract_tokens(
            f"{node.title} {node.statement[:500]} {' '.join(node.tags)} {node.cluster or ''}"
        )
        overlap = len(query_tokens & hay_tokens)
        score += overlap * 2

        if regime and node.regime:
            for k, val in regime.items():
                if k in node.regime and _regime_value_matches(val, node.regime[k]):
                    score += 3

        if score >= 2 or (not query_tokens and not regime and node.status in {EpistemicStatus.STALE, EpistemicStatus.REFUTED}):
            scored.append((score, status_weight.get(node.status, 0), node.id, node))

    scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
    return [
        {
            "id": node.id,
            "kind": node.kind.value,
            "title": node.title,
            "status": node.status.value,
            "priority": node.priority.value,
            "regime": node.regime,
            "artifacts": [a.model_dump(mode="json", exclude_none=True) for a in node.artifacts],
            "statement_excerpt": node.statement[:300],
        }
        for _, _, _, node in scored[:limit]
    ]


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
    nodes_by_id, _, _ = snapshot
    event_seq = eng.latest_event_seq()
    curator_state, _ = load_curator_state(root / DEFAULT_STATE_REL)

    lens = _select_active_lens(root, lens_id, nodes_by_id)
    spine_ids = [cid for cid in lens.spine if cid in nodes_by_id]
    if not spine_ids:
        spine_ids = sorted(
            [cid for cid, n in nodes_by_id.items() if n.priority == ClaimPriority.CORE],
            key=lambda c: (
                nodes_by_id[c].spine_order if nodes_by_id[c].spine_order is not None else 10**6,
                c,
            ),
        )
    core_spine = [
        {
            "id": nodes_by_id[cid].id,
            "title": nodes_by_id[cid].title,
            "kind": nodes_by_id[cid].kind.value,
            "status": nodes_by_id[cid].status.value,
            "priority": nodes_by_id[cid].priority.value,
            "spine_order": nodes_by_id[cid].spine_order,
            "cluster": nodes_by_id[cid].cluster,
        }
        for cid in spine_ids
    ]

    cone_nodes_out: list[dict[str, Any]] = []
    cone_edges_out: list[dict[str, Any]] = []
    cone_ids: set[str] = set()
    node_hashes: dict[str, str] = {}
    search_text_parts: list[str] = []
    target_regime: dict[str, Any] = {}

    if query:
        search_text_parts.append(query)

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
                    "statement": node.statement,
                    "status": node.status.value,
                    "priority": node.priority.value,
                    "regime": node.regime,
                    "artifacts": [a.model_dump(mode="json", exclude_none=True) for a in node.artifacts],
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
    )
    for item in matching_claims:
        cid = item["id"]
        if cid in nodes_by_id:
            node_hashes.setdefault(cid, nodes_by_id[cid].semantic_sha256())

    # Match relevant backtracks
    matching_backtracks: list[dict[str, Any]] = []
    bt_path = root / "knowledge" / "BACKTRACKS.md"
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
                        if k in entry.regime and _regime_value_matches(val, entry.regime[k]):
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

    return ContextPacket(
        target_id=target_id,
        event_seq=event_seq,
        node_hashes=node_hashes,
        core_spine=core_spine,
        matching_backtracks=matching_backtracks,
        matching_claims=matching_claims,
        cone_nodes=cone_nodes_out,
        cone_edges=cone_edges_out,
        read_policy="soft_fence",
        write_fence=WriteFence(
            readonly_paths=["contracts/"],
            protected_claim_ids=protected_ids,
            require_receipt_for_verified=True,
        ),
    )
