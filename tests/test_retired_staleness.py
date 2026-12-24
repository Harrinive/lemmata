"""Retirement blocks writes, never traversal to active dependents."""
import pytest
from lemmata_core import ArtifactRef, ClaimNode, KnowledgeEdge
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
    path = kg.store.claim_path('B')
    path.write_text(path.read_text().replace('title: Bridge', 'title: Bridge\n# human metadata\nextra: untouched'))
    kg.reconcile_claims()
    before = path.read_bytes()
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
    assert kg.store.read_claim('B')[0].status.value == (status if retired else 'stale')
    if retired:
        assert path.read_bytes() == before
    assert kg.store.read_claim('C')[0].status.value == 'stale'
