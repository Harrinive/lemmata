"""Local semantic observation basis; Markdown remains the source of truth.

Caller holds the workspace mutation lock. This module never acquires history
locks or uses SQLite as revision evidence. Missing state establishes an explicit
first observation, not a claim to have detected unobserved historical changes.
"""
from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

import yaml
from lemmata_core import ClaimNode, KnowledgeEdge

from .markdown_store import _atomic_write_text, parse_claim_markdown

if TYPE_CHECKING:
    from .engine import KnowledgeGraphEngine


def _path(engine):
    return engine.project_root / '.research' / 'claim_observations.json'


def _load(engine):
    path = _path(engine)
    if not path.exists():
        return None
    state = json.loads(path.read_text(encoding='utf-8'))
    if state.get('version') != 1:
        raise ValueError('Unsupported claim observation version')
    return state['claims']


def _save(engine, claims):
    _atomic_write_text(_path(engine), json.dumps({'version': 1, 'claims': claims}, sort_keys=True) + '\n')


def _revision(node, edges):
    from .engine import _content_sha256, _downstream_targets_for_edge
    pairs = {_downstream_targets_for_edge(edge, {}) for edge in edges}
    return {'content': _content_sha256(node), 'status': node.status.value, 'causal': sorted([list(p) for p in pairs if p is not None])}


def record_intended(engine: KnowledgeGraphEngine, claim_id: str,
                    node: ClaimNode | None, edges: list[KnowledgeEdge] | None = None):
    """Acknowledge supplied postimage only, never the potentially newer disk contents."""
    claims = _load(engine)
    if claims is None:
        # Legacy undo may be the first operation. Do not manufacture a partial
        # baseline that would misclassify unobserved edges on the next pass.
        return
    if node is None:
        claims.pop(claim_id, None)
    else:
        claims[claim_id] = _revision(node, edges or [])
    _save(engine, claims)


def reconcile(engine: KnowledgeGraphEngine) -> dict:
    from .engine import _downstream_targets_for_edge, is_claim_staleness_eligible
    previous = _load(engine)
    nodes, raws, current, all_edges = {}, {}, {}, []
    for path in sorted(engine.store.claims_dir.glob('*.md')):
        raw = path.read_text(encoding='utf-8')
        node, edges = parse_claim_markdown(raw, default_id=path.stem)
        nodes[node.id], raws[node.id] = node, raw
        current[node.id] = _revision(node, edges)
        all_edges.extend(edges)
    result: dict[str, Any] = {'baseline_only': previous is None, 'changed_claim_ids': [], 'stale_claim_ids': []}
    if previous is None:
        _save(engine, current)
        return result
    changed = {cid for cid, old in previous.items()
               if cid not in current or old['content'] != current[cid]['content']
               or (old.get('status') != current[cid]['status']
                   and current[cid]['status'] in {'refuted', 'stale', 'superseded', 'quarantined'})}
    # Union old/current causality retains removed prerequisites and old dependents.
    adj = engine._build_downstream_adjacency(nodes, all_edges)
    old_pairs = {tuple(pair) for rev in previous.values() for pair in rev['causal']}
    new_pairs = {pair for edge in all_edges if (pair := _downstream_targets_for_edge(edge, nodes))}
    for upstream, downstream in old_pairs:
        adj.setdefault(upstream, set()).add(downstream)
    affected = {downstream for _, downstream in old_pairs ^ new_pairs}
    for trigger in changed | affected.copy():
        affected.update(engine._collect_downstream_bfs(trigger, adj)[1])
    for cid in sorted(affected):
        affected_node = nodes.get(cid)
        if affected_node is None or not is_claim_staleness_eligible(affected_node) or affected_node.status.value == 'stale':
            continue
        path = engine.store.claim_path(cid)
        raw = raws[cid]
        if path.read_text(encoding='utf-8') != raw:
            raise ValueError(f'Claim changed during observation: {cid}; retry reconciliation')
        # Patch just the frontmatter field, preserving comments, unknown metadata,
        # formatting, and prose. Do not render the parsed model over human text.
        closing = re.search(r'(?m)^---(?:\n|$)', raw[4:])
        assert closing is not None  # Already validated by the Markdown parser.
        end = 4 + closing.start()
        front = raw[4:end]
        mapping = yaml.compose(front)
        status_values = [(key, value) for key, value in mapping.value if key.value == 'status']
        if status_values:
            # Parser marks support quoted keys/scalars and flow mappings without
            # rewriting unrelated metadata. Alias marks can point at another key;
            # refuse that ambiguous patch instead of changing its anchor target.
            for key, value in reversed(status_values):
                if value.start_mark.index < key.end_mark.index:
                    raise ValueError(f'Cannot patch aliased status in {cid}; expand the alias first')
                quote = value.style if value.style in {"'", '"'} else ''
                replacement = quote + 'stale' + quote
                front = front[:value.start_mark.index] + replacement + front[value.end_mark.index:]
        elif mapping.flow_style:
            end_mapping = mapping.end_mark.index - 1
            separator = ', ' if mapping.value else ''
            front = front[:end_mapping] + separator + 'status: stale' + front[end_mapping:]
        else:
            front += 'status: stale\n'
        _atomic_write_text(path, raw[:4] + front + raw[end:])
        current[cid]['status'] = 'stale'
        result['stale_claim_ids'].append(cid)
    result['changed_claim_ids'] = sorted(changed)
    # Persist the exact sampled revisions; a concurrent editor save remains a
    # difference on the next pass. Status is excluded from the semantic digest.
    _save(engine, current)
    return result
