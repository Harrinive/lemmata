"""Exploration selection witnesses use semantic links, not incidental citations."""
import tempfile
from pathlib import Path

import pytest
from lemmata_core import ArtifactRef, ClaimKind, ClaimNode, EdgeKind, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine, build_context_packet, compute_research_frontier


@pytest.mark.parametrize('relation,reason', [(EdgeKind.CITES, 'open_question'),
                                             (EdgeKind.SUPPORTS, 'competing_pictures'),
                                             (EdgeKind.REFUTES, 'competing_pictures')])
def test_selection_and_packet_share_semantic_witnesses(tmp_path: Path, relation, reason):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(ClaimNode(id='Q', kind=ClaimKind.QUESTION, title='Question', statement='Why?'))
    for cid, statement in [('P1', 'Rotational spectral splitting.'), ('P2', 'Excitonic transport instability.')]:
        (tmp_path / f'{cid}.txt').write_text(statement)
        eng.upsert_node(ClaimNode(id=cid, kind=ClaimKind.ANALYTIC, title=cid, statement=statement,
                                 artifacts=[ArtifactRef(file=f'{cid}.txt')]),
                        edges=[KnowledgeEdge(source=cid, target='Q', kind=relation)])
    frontier = compute_research_frontier(tmp_path)
    assert next(item for item in frontier.explore_queue if item.claim_id == 'Q').reason == reason
    packet = build_context_packet(tmp_path, target_id='Q')
    if relation == EdgeKind.CITES:
        assert packet.selection_witnesses == []
    else:
        assert {row['claim_id'] for row in packet.selection_witnesses} == {'P1', 'P2'}
        for row in packet.selection_witnesses:
            assert row['edge']['kind'] == relation.value
            node = next(n for n in packet.cone_nodes if n['id'] == row['claim_id'])
            assert node['artifacts'][0]['file'] == f"{row['claim_id']}.txt"
            assert node['statement']
