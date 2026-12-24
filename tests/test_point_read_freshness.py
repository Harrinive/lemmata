import tempfile
from pathlib import Path

import pytest
from lemmata_core import ClaimNode, KnowledgeEdge
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.parametrize('change', ['layout', 'status', 'citation', 'delete', 'content'])
def test_point_reads_refresh_canonical_changes_without_semantic_drift(tmp_path, change):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='A', title='A', statement='Original', card_template='figure_focus'))
    engine.upsert_node(ClaimNode(id='B', title='B'))
    original = engine.get_node('A')
    assert original is not None
    node, edges = engine.store.read_claim('A')
    if change == 'delete':
        engine.store.delete_claim('A')
    else:
        if change == 'layout':
            node = node.model_copy(update={'card_template': None})
        elif change == 'status':
            from lemmata_core import EpistemicStatus
            node = node.model_copy(update={'status': EpistemicStatus.VERIFIED})
        elif change == 'citation':
            edges = [KnowledgeEdge(source='A', target='B', kind='cites')]
        else:
            node = node.model_copy(update={'statement': 'Revised'})
        engine.store.write_claim(node, edges)
    # Neither an explicit list/rebuild nor semantic invalidation is required.
    current = engine.get_node('A')
    if change == 'delete':
        assert current is None and engine.get_claim('A') is None
    else:
        assert current == node
        claim, current_edges = engine.get_claim('A')
        assert claim == node and current_edges == edges
