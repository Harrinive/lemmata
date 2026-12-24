import tempfile
from pathlib import Path

from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine


def test_proposal_preview_discloses_existing_raw_metadata_changes(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    graph = KnowledgeGraphEngine(tmp_path)
    graph.upsert_node(ClaimNode(id="A", title="A", statement="Original"))
    path = graph.store.claim_path('A')
    path.write_text(path.read_text().replace('title: A', 'title: A\nhuman_note: keep unless reviewed\n# Human context'))
    proposal = graph.propose_refactor('Update', 'Reviewed update', [
        {'op': 'update_node', 'id': 'A', 'fields': {'statement': 'Approved'}}])
    assert '-human_note: keep unless reviewed' in proposal.unified_diff
    assert '-# Human context' in proposal.unified_diff
    graph.apply_proposal(proposal.proposal_id)
    assert graph.get_node('A').statement == 'Approved'
    assert 'human_note:' not in path.read_text()
