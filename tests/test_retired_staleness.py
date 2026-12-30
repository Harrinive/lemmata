"""Retirement blocks writes, never traversal to active dependents."""
import pytest
from lemmata_core import ArtifactRef, ClaimNode, KnowledgeEdge, parse_claim_status
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.parametrize('priority,status', [('archived', 'verified'), ('archived', 'proposed'),
    ('supporting', 'quarantined'), ('supporting', 'refuted'), ('supporting', 'superseded'),
    ('supporting', 'verified')])
@pytest.mark.parametrize('route', ['observation', 'propagation', 'conventions', 'logic'])
def test_retired_bridge_preserves_bytes_and_reaches_active_child(tmp_path, priority, status, route):
    kg = KnowledgeGraphEngine(tmp_path)
    kg.upsert_node(ClaimNode(id='A', title='Premise', statement='Original'), actor='human')
    kg.upsert_node(ClaimNode(id='B', title='Bridge', priority=priority, status=status,
        conventions_sha256='old', artifacts=[ArtifactRef(file='solver.py', logic_hash='old')]),
        actor='human', edges=[KnowledgeEdge(source='B', target='A', kind='depends_on')])
    kg.upsert_node(ClaimNode(id='C', title='Active child', status='verified'), actor='human',
        edges=[KnowledgeEdge(source='C', target='B', kind='depends_on')])
    b_path = kg.store.claim_path('B')
    b_path.write_text(b_path.read_text().replace('title: Bridge', 'title: Bridge\n# human metadata\nextra: untouched'))
    kg.reconcile_claims()
    b_before = b_path.read_bytes()
    c_before = kg.store.claim_path('C').read_bytes()
    if route == 'observation':
        premise = kg.store.claim_path('A')
        premise.write_text(premise.read_text().replace('Original', 'Revised'))
        kg.reconcile_claims()
    elif route == 'propagation':
        kg.propagate_staleness('A', 'changed premise')
    elif route == 'conventions':
        kg.flag_conventions_change('new')
    else:
        kg.flag_logic_hash_change('old', 'new')

    retired = priority == 'archived' or status in {'quarantined', 'refuted', 'superseded'}
    smap = kg.get_staleness_map()

    canonical_status = parse_claim_status(status).value
    # Downstream C.md is NEVER rewritten on disk in any route.
    assert kg.store.claim_path('C').read_bytes() == c_before
    assert kg.store.read_claim('C')[0].status.value == 'accepted'

    if route in {'conventions', 'logic'}:
        # B is the trigger of conventions/logic drift.
        if retired:
            assert b_path.read_bytes() == b_before
            assert kg.store.read_claim('B')[0].status.value == canonical_status
            assert smap['B'].level == 'fresh'
        else:
            assert kg.store.read_claim('B')[0].status.value == 'stale'
            assert smap['B'].level == 'direct'
            assert smap['B'].severity == 'hard'
        assert smap['C'].level == 'direct'
        assert smap['C'].severity == 'hard'
    else:
        # A is the trigger; B is NEVER rewritten on disk (active or retired).
        assert b_path.read_bytes() == b_before
        assert kg.store.read_claim('B')[0].status.value == canonical_status
        if retired:
            assert smap['B'].level == 'fresh'
            assert smap['C'].level == 'direct'
        else:
            # 1-hop early cutoff: active verified B is direct; C behind B is indirect.
            assert smap['B'].level == 'direct'
            assert smap['C'].level == 'indirect'
            assert smap['C'].waiting_on == ['B']
