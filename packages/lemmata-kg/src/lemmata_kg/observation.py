"""Local semantic observation and verified-baseline store; Markdown stays source of truth.

Caller holds the workspace mutation lock for writes. This module NEVER rewrites
any `lemmata/claims/*.md` file during observation or reconciliation: staleness
is derived purely from `.lemmata/claim_observations.json` (version 2) plus live
Markdown graph state.
"""

from __future__ import annotations

import copy
import json
from collections import deque
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from lemmata_core.config import LOCAL_STATE_DIR
from lemmata_core.models import (
    ClaimNode,
    DriftCause,
    EpistemicStatus,
    KnowledgeEdge,
    parse_claim_status,
)

from .markdown_store import _atomic_write_text, parse_claim_file
from .staleness import (
    INVALIDATING_STATUS_VALUES,
    claim_causal_pairs,
    claim_content_sha256,
    compute_effective_upstream_boundary,
    compute_propagation_buckets,
    evaluate_graph_staleness,
    is_active_verified,
    is_claim_staleness_eligible,
    own_drift_signature,
    resolve_effective_rev,
)

if TYPE_CHECKING:
    from .engine import KnowledgeGraphEngine

OBSERVATION_VERSION = 2


def _state_path(project_root: Path) -> Path:
    return Path(project_root) / LOCAL_STATE_DIR / "claim_observations.json"


def _path(engine: KnowledgeGraphEngine) -> Path:
    return _state_path(engine.project_root)


def _empty_state() -> dict[str, Any]:
    return {
        "version": OBSERVATION_VERSION,
        "claims": {},
        "verified_baselines": {},
        "own_drifts": {},
    }


def _normalize_status_str(raw: Any, *, default: str = EpistemicStatus.WORKING.value) -> str:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return default
    try:
        return parse_claim_status(raw).value
    except ValueError:
        return str(raw).strip().lower()


def _normalize_v2_state(raw: Mapping[str, Any]) -> dict[str, Any]:
    raw_claims = raw.get("claims")
    claims = copy.deepcopy(dict(raw_claims)) if isinstance(raw_claims, Mapping) else {}
    for rec in claims.values():
        if isinstance(rec, dict) and "status" in rec:
            rec["status"] = _normalize_status_str(rec.get("status"))

    raw_baselines = raw.get("verified_baselines")
    baselines = (
        copy.deepcopy(dict(raw_baselines)) if isinstance(raw_baselines, Mapping) else {}
    )
    for bl in baselines.values():
        if isinstance(bl, dict) and isinstance(bl.get("upstream_revs"), dict):
            for snap in bl["upstream_revs"].values():
                if isinstance(snap, dict) and "status" in snap:
                    snap["status"] = _normalize_status_str(snap.get("status"), default="")

    own_drifts = raw.get("own_drifts")
    return {
        "version": OBSERVATION_VERSION,
        "claims": claims,
        "verified_baselines": baselines,
        "own_drifts": (
            copy.deepcopy(dict(own_drifts)) if isinstance(own_drifts, Mapping) else {}
        ),
    }


def _is_v1_incoming_hard_pair(claim_id: str, upstream: str, downstream: str) -> bool:
    return downstream == claim_id and upstream != claim_id


def _migrate_v1_state(
    raw_v1: Mapping[str, Any],
    *,
    nodes: Mapping[str, ClaimNode] | None = None,
) -> dict[str, Any]:
    raw_claims = raw_v1.get("claims")
    v1_claims = dict(raw_claims) if isinstance(raw_claims, Mapping) else {}

    v2_claims: dict[str, dict[str, Any]] = {}
    incoming_hard: dict[str, set[str]] = {}
    hard_causal_by_id: dict[str, list[list[str]]] = {}

    for cid, entry in v1_claims.items():
        if not isinstance(entry, Mapping):
            continue
        content = str(entry.get("content", ""))
        status = _normalize_status_str(entry.get("status", EpistemicStatus.WORKING.value))
        raw_causal = entry.get("causal", [])
        hard_pairs: list[list[str]] = []
        if isinstance(raw_causal, Sequence) and not isinstance(raw_causal, (str, bytes)):
            seen_pairs: set[tuple[str, str]] = set()
            for pair in raw_causal:
                if (
                    isinstance(pair, Sequence)
                    and not isinstance(pair, (str, bytes))
                    and len(pair) == 2
                ):
                    upstream, downstream = str(pair[0]), str(pair[1])
                    if (
                        _is_v1_incoming_hard_pair(cid, upstream, downstream)
                        and (upstream, downstream) not in seen_pairs
                    ):
                        seen_pairs.add((upstream, downstream))
                        hard_pairs.append([upstream, downstream])
                        incoming_hard.setdefault(cid, set()).add(upstream)
            hard_pairs.sort()
        hard_causal_by_id[cid] = hard_pairs
        v2_claims[cid] = {
            "content": content,
            "substantive_rev": content,
            "status": status,
            "causal": hard_pairs,
            "change_severity": "soft",
            "change_reason": "",
            "editorial_aliases": {},
        }

    def _v1_is_eligible(cid: str) -> bool:
        rec = v2_claims.get(cid)
        if rec is None:
            return False
        if rec["status"] not in {EpistemicStatus.ACCEPTED.value, EpistemicStatus.STALE.value}:
            return False
        if nodes is not None and cid in nodes:
            return nodes[cid].priority.value != "archived" and nodes[cid].kind.value != "question"
        return True

    verified_baselines: dict[str, dict[str, Any]] = {}
    for cid, rec in v2_claims.items():
        if rec["status"] != EpistemicStatus.ACCEPTED.value or not _v1_is_eligible(cid):
            continue
        visited: set[str] = {cid}
        upstream_ids: set[str] = set()
        queue: deque[str] = deque([cid])
        while queue:
            curr = queue.popleft()
            for u in sorted(incoming_hard.get(curr, ())):
                if u in visited:
                    continue
                visited.add(u)
                upstream_ids.add(u)
                if _v1_is_eligible(u):
                    continue
                queue.append(u)

        upstream_revs: dict[str, dict[str, str]] = {}
        for uid in sorted(upstream_ids):
            u_rec = v2_claims.get(uid)
            if u_rec is None:
                continue
            upstream_revs[uid] = {
                "substantive_rev": u_rec["substantive_rev"],
                "status": u_rec["status"],
                "own_drift_sig": "",
            }
        verified_baselines[cid] = {
            "upstream_revs": upstream_revs,
            "causal": hard_causal_by_id.get(cid, []),
        }

    return {
        "version": OBSERVATION_VERSION,
        "claims": v2_claims,
        "verified_baselines": verified_baselines,
        "own_drifts": {},
    }


def _read_state_file(
    path: Path,
    *,
    nodes: Mapping[str, ClaimNode] | None = None,
) -> tuple[dict[str, Any] | None, bool]:
    if not path.exists():
        return None, False
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError("Unsupported claim observation format")
    version = raw.get("version")
    if version == OBSERVATION_VERSION:
        return _normalize_v2_state(raw), False
    if version == 1:
        return _migrate_v1_state(raw, nodes=nodes), True
    raise ValueError("Unsupported claim observation version")


def load_state(project_root: Path) -> dict[str, Any] | None:
    """Read-only loader returning the v2 observation state (migrating v1 in memory)."""
    state, _ = _read_state_file(_state_path(project_root))
    return state


def _load(engine: KnowledgeGraphEngine) -> dict[str, Any] | None:
    state, _ = _read_state_file(_path(engine))
    return state["claims"] if state is not None else None


def _save(engine: KnowledgeGraphEngine, state: Mapping[str, Any]) -> None:
    payload = _normalize_v2_state(state)
    _atomic_write_text(_path(engine), json.dumps(payload, sort_keys=True) + "\n")


def _revision(
    node: ClaimNode,
    edges: Sequence[KnowledgeEdge],
    *,
    prev_rec: Mapping[str, Any] | None = None,
    editorial: bool = False,
    change_severity: str | None = None,
    change_reason: str = "",
    clear_alias: bool = False,
) -> dict[str, Any]:
    sha = claim_content_sha256(node)
    aliases: dict[str, str] = {}
    if isinstance(prev_rec, Mapping) and isinstance(prev_rec.get("editorial_aliases"), Mapping):
        aliases = {
            str(k): str(v)
            for k, v in prev_rec["editorial_aliases"].items()
            if isinstance(k, str) and isinstance(v, str)
        }

    if editorial and isinstance(prev_rec, Mapping):
        prev_content = str(prev_rec.get("content", ""))
        prev_eff = str(
            prev_rec.get("substantive_rev")
            or resolve_effective_rev(prev_content, prev_rec)
            or sha
        )
        if sha != prev_eff:
            aliases[sha] = prev_eff
        else:
            aliases.pop(sha, None)
        substantive_rev = prev_eff
        sev = str(prev_rec.get("change_severity") or "soft")
        reason = str(prev_rec.get("change_reason") or "")
    elif clear_alias:
        aliases.pop(sha, None)
        substantive_rev = sha
        sev = change_severity or (
            str(prev_rec.get("change_severity") or "soft")
            if isinstance(prev_rec, Mapping)
            else "soft"
        )
        reason = change_reason
    else:
        substantive_rev = resolve_effective_rev(sha, {"editorial_aliases": aliases})
        if change_severity is not None:
            sev = change_severity
            reason = change_reason
        elif isinstance(prev_rec, Mapping):
            sev = str(prev_rec.get("change_severity") or "soft")
            reason = str(prev_rec.get("change_reason") or "")
        else:
            sev = "soft"
            reason = ""

    return {
        "content": sha,
        "substantive_rev": substantive_rev,
        "status": node.status.value,
        "causal": claim_causal_pairs(edges, include_supports=False),
        "change_severity": sev,
        "change_reason": reason,
        "editorial_aliases": aliases,
    }


def _read_disk_graph(
    engine: KnowledgeGraphEngine,
    *,
    override_id: str | None = None,
    override_node: ClaimNode | None = None,
    override_edges: Sequence[KnowledgeEdge] | None = None,
) -> tuple[dict[str, ClaimNode], dict[str, list[KnowledgeEdge]], list[KnowledgeEdge]]:
    nodes: dict[str, ClaimNode] = {}
    edges_by_id: dict[str, list[KnowledgeEdge]] = {}
    all_edges: list[KnowledgeEdge] = []
    if engine.store.claims_dir.is_dir():
        for path in sorted(engine.store.claims_dir.glob("*.md")):
            cid = path.stem
            if override_id is not None and cid == override_id:
                continue
            node, edges = parse_claim_file(path, default_id=cid)
            nodes[node.id] = node
            edges_by_id[node.id] = list(edges)
            all_edges.extend(edges)
    if override_id is not None and override_node is not None:
        o_edges = list(override_edges or [])
        nodes[override_id] = override_node
        edges_by_id[override_id] = o_edges
        all_edges.extend(o_edges)
    return nodes, edges_by_id, all_edges


def _upstream_snapshot(
    uid: str,
    nodes: Mapping[str, ClaimNode],
    state: Mapping[str, Any],
) -> dict[str, str]:
    u_node = nodes[uid]
    u_sha = claim_content_sha256(u_node)
    u_eff = resolve_effective_rev(u_sha, state.get("claims", {}).get(uid))
    u_sig = own_drift_signature(state.get("own_drifts", {}).get(uid, []))
    return {
        "substantive_rev": u_eff,
        "status": u_node.status.value,
        "own_drift_sig": u_sig,
    }


def _build_verified_baseline(
    claim_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    state: Mapping[str, Any],
) -> dict[str, Any]:
    upstream_ids, own_causal = compute_effective_upstream_boundary(claim_id, nodes, all_edges)
    upstream_revs: dict[str, dict[str, str]] = {}
    for uid in sorted(upstream_ids):
        if uid not in nodes:
            continue
        upstream_revs[uid] = _upstream_snapshot(uid, nodes, state)
    return {
        "upstream_revs": upstream_revs,
        "causal": own_causal,
    }


def _init_state_from_graph(
    nodes: Mapping[str, ClaimNode],
    edges_by_id: Mapping[str, Sequence[KnowledgeEdge]],
    all_edges: Sequence[KnowledgeEdge],
) -> dict[str, Any]:
    state = _empty_state()
    for cid, node in sorted(nodes.items()):
        state["claims"][cid] = _revision(node, edges_by_id.get(cid, ()))
    for cid, node in sorted(nodes.items()):
        if is_active_verified(node):
            state["verified_baselines"][cid] = _build_verified_baseline(
                cid, nodes, all_edges, state
            )
    return state


def _direct_and_indirect_from_previous(previous: Mapping[str, Any]) -> tuple[set[str], set[str]]:
    prev_claims = previous.get("claims", {})
    prev_baselines = previous.get("verified_baselines", {})
    prev_own_drifts = previous.get("own_drifts", {})
    direct: set[str] = set()
    downstream_adj: dict[str, set[str]] = {}
    for cid, rec in prev_claims.items():
        if not isinstance(rec, Mapping):
            continue
        raw_causal = rec.get("causal", [])
        if isinstance(raw_causal, Sequence) and not isinstance(raw_causal, (str, bytes)):
            for pair in raw_causal:
                if (
                    isinstance(pair, Sequence)
                    and not isinstance(pair, (str, bytes))
                    and len(pair) == 2
                ):
                    u, d = str(pair[0]), str(pair[1])
                    if u != d:
                        downstream_adj.setdefault(u, set()).add(d)
        if rec.get("status") == EpistemicStatus.STALE.value:
            direct.add(cid)
            continue
        if cid not in prev_baselines:
            continue
        if prev_own_drifts.get(cid):
            direct.add(cid)
            continue
        bl = prev_baselines[cid]
        if not isinstance(bl, Mapping):
            continue
        if bl.get("causal", []) != rec.get("causal", []):
            direct.add(cid)
            continue
        up_revs = bl.get("upstream_revs", {})
        if isinstance(up_revs, Mapping):
            for uid, exp in up_revs.items():
                if not isinstance(exp, Mapping):
                    continue
                u_rec = prev_claims.get(uid)
                if not isinstance(u_rec, Mapping):
                    direct.add(cid)
                    break
                cur_rev = str(u_rec.get("substantive_rev", u_rec.get("content", "")))
                cur_status = str(u_rec.get("status", ""))
                cur_sig = own_drift_signature(prev_own_drifts.get(uid, []))
                exp_status = str(exp.get("status", ""))
                if cur_rev != str(exp.get("substantive_rev", "")):
                    direct.add(cid)
                    break
                if cur_status != exp_status and cur_status in INVALIDATING_STATUS_VALUES:
                    direct.add(cid)
                    break
                if cur_sig != str(exp.get("own_drift_sig", "")) and cur_sig:
                    direct.add(cid)
                    break

    indirect: set[str] = set()
    if direct:
        visited: set[str] = set(direct)
        queue: deque[str] = deque(sorted(direct))
        while queue:
            curr = queue.popleft()
            for nxt in sorted(downstream_adj.get(curr, ())):
                if nxt in visited:
                    continue
                visited.add(nxt)
                if nxt in prev_baselines and nxt not in direct:
                    indirect.add(nxt)
                queue.append(nxt)
    return direct, indirect


def record_intended(
    engine: KnowledgeGraphEngine,
    claim_id: str,
    node: ClaimNode | None,
    edges: Sequence[KnowledgeEdge] | None = None,
    *,
    editorial: bool = False,
    change_severity: str | None = None,
    change_reason: str = "",
    refresh_baseline: bool = False,
    nodes: Mapping[str, ClaimNode] | None = None,
    all_edges: Sequence[KnowledgeEdge] | None = None,
) -> None:
    """Acknowledge supplied postimage only, never the potentially newer disk contents."""
    state, _ = _read_state_file(_path(engine))
    if state is None:
        return
    if node is None:
        state["claims"].pop(claim_id, None)
        state["verified_baselines"].pop(claim_id, None)
        state["own_drifts"].pop(claim_id, None)
        _save(engine, state)
        return

    node_edges = list(edges or [])
    prev_rec = state["claims"].get(claim_id)
    prev_content = str(prev_rec.get("content", "")) if isinstance(prev_rec, Mapping) else ""
    new_sha = claim_content_sha256(node)
    clear_alias = bool(
        not editorial and change_severity is not None and new_sha != prev_content
    )
    state["claims"][claim_id] = _revision(
        node,
        node_edges,
        prev_rec=prev_rec,
        editorial=editorial,
        change_severity=change_severity,
        change_reason=change_reason,
        clear_alias=clear_alias,
    )
    if not is_active_verified(node):
        state["verified_baselines"].pop(claim_id, None)
    elif refresh_baseline or claim_id not in state["verified_baselines"]:
        if nodes is not None and all_edges is not None:
            eff_nodes = dict(nodes)
            eff_nodes[claim_id] = node
            eff_edges = list(all_edges)
        else:
            eff_nodes, _, eff_edges = _read_disk_graph(
                engine,
                override_id=claim_id,
                override_node=node,
                override_edges=node_edges,
            )
        state["verified_baselines"][claim_id] = _build_verified_baseline(
            claim_id, eff_nodes, eff_edges, state
        )
    _save(engine, state)


def _extend_verified_baseline(
    target_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    state: dict[str, Any],
    *,
    update_causal: bool,
) -> None:
    target_node = nodes.get(target_id)
    if target_node is None or not is_active_verified(target_node):
        return
    upstream_ids, own_causal = compute_effective_upstream_boundary(target_id, nodes, all_edges)
    existing_bl = state["verified_baselines"].get(target_id)
    if not isinstance(existing_bl, dict):
        state["verified_baselines"][target_id] = _build_verified_baseline(
            target_id, nodes, all_edges, state
        )
        return
    if update_causal:
        existing_bl["causal"] = own_causal
    up_revs = existing_bl.setdefault("upstream_revs", {})
    for uid in sorted(upstream_ids):
        if uid not in up_revs and uid in nodes:
            up_revs[uid] = _upstream_snapshot(uid, nodes, state)


def _extend_downstream_checkpoint_baselines_through_bridge(
    bridge_id: str,
    nodes: Mapping[str, ClaimNode],
    all_edges: Sequence[KnowledgeEdge],
    state: dict[str, Any],
) -> None:
    direct_downstream, _, _ = compute_propagation_buckets(bridge_id, nodes, all_edges)
    for down_cid in direct_downstream:
        _extend_verified_baseline(down_cid, nodes, all_edges, state, update_causal=False)


def record_edge_addition(
    engine: KnowledgeGraphEngine,
    claim_id: str,
    node: ClaimNode,
    edges: Sequence[KnowledgeEdge],
) -> None:
    state, _ = _read_state_file(_path(engine))
    if state is None:
        return
    node_edges = list(edges)
    prev_rec = state["claims"].get(claim_id)
    state["claims"][claim_id] = _revision(node, node_edges, prev_rec=prev_rec)

    nodes, _, all_edges = _read_disk_graph(
        engine,
        override_id=claim_id,
        override_node=node,
        override_edges=node_edges,
    )

    _extend_verified_baseline(claim_id, nodes, all_edges, state, update_causal=True)
    if not is_claim_staleness_eligible(node):
        _extend_downstream_checkpoint_baselines_through_bridge(claim_id, nodes, all_edges, state)

    _save(engine, state)


def record_edge_removal(
    engine: KnowledgeGraphEngine,
    claim_id: str,
    node: ClaimNode,
    edges: Sequence[KnowledgeEdge],
) -> None:
    state, _ = _read_state_file(_path(engine))
    if state is None:
        return
    node_edges = list(edges)
    prev_rec = state["claims"].get(claim_id)
    state["claims"][claim_id] = _revision(node, node_edges, prev_rec=prev_rec)

    if is_active_verified(node):
        existing_bl = state["verified_baselines"].get(claim_id)
        if isinstance(existing_bl, dict):
            nodes, _, all_edges = _read_disk_graph(
                engine,
                override_id=claim_id,
                override_node=node,
                override_edges=node_edges,
            )
            upstream_ids, own_causal = compute_effective_upstream_boundary(
                claim_id, nodes, all_edges
            )
            existing_bl["causal"] = own_causal
            up_revs = existing_bl.get("upstream_revs")
            if isinstance(up_revs, dict):
                for uid in list(up_revs.keys()):
                    if uid not in upstream_ids:
                        up_revs.pop(uid, None)
    _save(engine, state)


def refresh_verified_baseline(
    engine: KnowledgeGraphEngine,
    claim_id: str,
    nodes: Mapping[str, ClaimNode] | None = None,
    all_edges: Sequence[KnowledgeEdge] | None = None,
) -> None:
    if nodes is None or all_edges is None:
        disk_nodes, disk_edges_by_id, disk_edges = _read_disk_graph(engine)
    else:
        disk_nodes = dict(nodes)
        disk_edges = list(all_edges)
        disk_edges_by_id = {cid: [] for cid in disk_nodes}
        for edge in disk_edges:
            if edge.source in disk_edges_by_id:
                disk_edges_by_id[edge.source].append(edge)

    state, _ = _read_state_file(_path(engine), nodes=disk_nodes)
    if state is None:
        state = _init_state_from_graph(disk_nodes, disk_edges_by_id, disk_edges)

    node = disk_nodes.get(claim_id)
    if node is None or not is_active_verified(node):
        state["verified_baselines"].pop(claim_id, None)
    else:
        if claim_id not in state["claims"]:
            state["claims"][claim_id] = _revision(node, disk_edges_by_id.get(claim_id, ()))
        state["verified_baselines"][claim_id] = _build_verified_baseline(
            claim_id, disk_nodes, disk_edges, state
        )
    _save(engine, state)


def record_own_drift(
    engine: KnowledgeGraphEngine,
    claim_id: str,
    cause: DriftCause,
) -> bool:
    state, _ = _read_state_file(_path(engine))
    if state is None:
        disk_nodes, disk_edges_by_id, disk_edges = _read_disk_graph(engine)
        state = _init_state_from_graph(disk_nodes, disk_edges_by_id, disk_edges)

    dumped = cause.model_dump(mode="json")
    existing = state["own_drifts"].get(claim_id)
    if not isinstance(existing, list):
        existing = []
    if dumped in existing:
        return False
    existing.append(dumped)
    state["own_drifts"][claim_id] = existing
    _save(engine, state)
    return True


def clear_own_drift(engine: KnowledgeGraphEngine, claim_id: str) -> bool:
    state, _ = _read_state_file(_path(engine))
    if state is None:
        return False
    if claim_id not in state["own_drifts"]:
        return False
    state["own_drifts"].pop(claim_id, None)
    _save(engine, state)
    return True


def _preserve_concurrent_drift_in_baseline(
    claim_id: str,
    fresh_baseline: dict[str, Any],
    previous_baseline: Mapping[str, Any] | None,
    *,
    causal_edited_ids: set[str],
    changed_ids: set[str],
    live_nodes: Mapping[str, ClaimNode],
) -> None:
    if not isinstance(previous_baseline, Mapping):
        return
    if claim_id in causal_edited_ids and "causal" in previous_baseline:
        fresh_baseline["causal"] = copy.deepcopy(previous_baseline["causal"])
    old_up_revs = previous_baseline.get("upstream_revs")
    if isinstance(old_up_revs, Mapping):
        for uid, old_snap in old_up_revs.items():
            if uid in changed_ids or uid not in live_nodes:
                fresh_baseline["upstream_revs"][uid] = copy.deepcopy(old_snap)


def reconcile(engine: KnowledgeGraphEngine) -> dict[str, Any]:
    nodes, edges_by_id, all_edges = _read_disk_graph(engine)
    previous, migrated_v1 = _read_state_file(_path(engine), nodes=nodes)

    result: dict[str, Any] = {
        "baseline_only": previous is None,
        "changed_claim_ids": [],
        "stale_claim_ids": [],
        "indirect_claim_ids": [],
    }
    if previous is None:
        initial = _init_state_from_graph(nodes, edges_by_id, all_edges)
        _save(engine, initial)
        return result

    before_direct, before_indirect = _direct_and_indirect_from_previous(previous)
    prev_claims = previous["claims"]
    next_state = copy.deepcopy(previous)

    changed: set[str] = set()
    content_edited_ids: set[str] = set()
    causal_edited_ids: set[str] = set()
    newly_verified_ids: set[str] = set()
    any_record_change = migrated_v1

    deleted_ids = {cid for cid in prev_claims if cid not in nodes}
    for cid in deleted_ids:
        changed.add(cid)
        any_record_change = True
        next_state["claims"].pop(cid, None)
        next_state["verified_baselines"].pop(cid, None)
        next_state["own_drifts"].pop(cid, None)

    for cid, node in sorted(nodes.items()):
        old_rec = prev_claims.get(cid)
        sha = claim_content_sha256(node)
        cur_causal = claim_causal_pairs(edges_by_id[cid], include_supports=False)
        cur_status = node.status.value

        if old_rec is None:
            any_record_change = True
            next_state["claims"][cid] = _revision(node, edges_by_id[cid])
            if is_active_verified(node):
                newly_verified_ids.add(cid)
            continue

        old_content = str(old_rec.get("content", ""))
        old_eff = str(old_rec.get("substantive_rev", old_content))
        old_status = str(old_rec.get("status", ""))
        old_causal = old_rec.get("causal", [])

        eff_rev = resolve_effective_rev(sha, old_rec)
        content_changed = eff_rev != old_eff
        raw_changed = sha != old_content
        status_changed = cur_status != old_status
        invalidating_flip = status_changed and cur_status in INVALIDATING_STATUS_VALUES
        causal_changed = cur_causal != old_causal

        if content_changed or invalidating_flip or causal_changed:
            changed.add(cid)
        if content_changed:
            content_edited_ids.add(cid)
        if causal_changed:
            causal_edited_ids.add(cid)

        if raw_changed or content_changed or status_changed or causal_changed:
            any_record_change = True
            if invalidating_flip:
                chg_sev: str | None = "hard"
                chg_reason = f"external_status_changed:{cur_status}"
            elif content_changed:
                chg_sev = "soft"
                chg_reason = f"external_edit:{cid}"
            else:
                chg_sev = None
                chg_reason = ""
            next_state["claims"][cid] = _revision(
                node,
                edges_by_id[cid],
                prev_rec=old_rec,
                editorial=False,
                change_severity=chg_sev,
                change_reason=chg_reason,
                clear_alias=False,
            )

        if not is_active_verified(node):
            if cid in next_state["verified_baselines"]:
                next_state["verified_baselines"].pop(cid, None)
                any_record_change = True
        else:
            if cid not in next_state["verified_baselines"]:
                newly_verified_ids.add(cid)
                any_record_change = True
            elif status_changed and old_status != EpistemicStatus.ACCEPTED.value:
                newly_verified_ids.add(cid)
                next_state["own_drifts"].pop(cid, None)
                any_record_change = True

    prev_baselines = previous.get("verified_baselines", {})
    for cid in sorted(newly_verified_ids | content_edited_ids):
        target_node = nodes.get(cid)
        if target_node is None or not is_active_verified(target_node):
            continue
        next_state["own_drifts"].pop(cid, None)
        fresh_bl = _build_verified_baseline(cid, nodes, all_edges, next_state)
        if cid in content_edited_ids and cid not in newly_verified_ids:
            _preserve_concurrent_drift_in_baseline(
                cid,
                fresh_bl,
                prev_baselines.get(cid),
                causal_edited_ids=causal_edited_ids,
                changed_ids=changed,
                live_nodes=nodes,
            )
        next_state["verified_baselines"][cid] = fresh_bl

    if not any_record_change:
        return result

    after_staleness = evaluate_graph_staleness(nodes, all_edges, next_state)
    after_direct = {cid for cid, st in after_staleness.items() if st.level == "direct"}
    after_indirect = {cid for cid, st in after_staleness.items() if st.level == "indirect"}

    _save(engine, next_state)

    result["changed_claim_ids"] = sorted(changed)
    result["stale_claim_ids"] = sorted(after_direct - before_direct)
    result["indirect_claim_ids"] = sorted(after_indirect - before_indirect)
    return result
