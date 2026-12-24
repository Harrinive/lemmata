from pathlib import Path

import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine


@pytest.mark.parametrize('bad', ['dict', 'name', 'syntax', 'directory', 'none'])
@pytest.mark.parametrize('stale', [False, True])
def test_proposal_listing_isolates_bad_cache(tmp_path: Path, bad: str, stale: bool):
    assert tmp_path.resolve() != Path.cwd().resolve()
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-A', title='A', statement='Original.'))
    proposal = engine.propose_refactor('Update', 'Review', [
        {'op': 'update_node', 'id': 'C-A', 'fields': {'statement': 'Approved.'}},
    ])
    if stale:
        path = engine.store.claim_path('C-A')
        path.write_text(path.read_text().replace('Original.', 'Human.'))
    if bad == 'dict':
        (engine.proposals_dir / 'broken.json').write_text('{}')
    elif bad == 'name':
        (engine.proposals_dir / 'bad name.json').write_text('{}')
    elif bad == 'syntax':
        (engine.proposals_dir / 'broken.json').write_text('{')
    elif bad == 'directory':
        (engine.proposals_dir / 'subdir.json').mkdir()
    service = WorkbenchService(tmp_path)
    listed = service.list_knowledge_proposals()
    valid = next(p for p in listed if p.get('proposal_id') == proposal.proposal_id)
    assert valid['concurrency_conflict'] is stale
    assert service.get_knowledge_graph()['nodes']
    if stale:
        with pytest.raises(ValueError, match='stale'):
            engine.apply_proposal(proposal.proposal_id)
    else:
        engine.apply_proposal(proposal.proposal_id)
        assert engine.get_node('C-A').statement == 'Approved.'
