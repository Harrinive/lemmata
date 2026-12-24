from pathlib import Path

import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_kg import KnowledgeGraphEngine


def record(root, statement):
    server = build_workbench_mcp_server(root)
    return server._tool_manager._tools['record_claim'].fn(
        claim_id='C-A', title='Draft', statement=statement, workspace=str(root)
    )


@pytest.mark.parametrize('human_edit', [False, True])
def test_delete_undo_preserves_prior_ownership(tmp_path: Path, human_edit: bool):
    record(tmp_path, 'Original draft.')
    engine = KnowledgeGraphEngine(tmp_path)
    if human_edit:
        path = engine.store.claim_path('C-A')
        path.write_text(path.read_text().replace('Original draft.', 'Human correction.'))
    engine.delete_claim('C-A', actor='researcher')
    change = engine.list_change_history(limit=1)['changes'][0]['change_id']
    engine.revert_change(change)
    result = record(tmp_path, 'Agent replacement.')
    assert bool(result.get('routed_to_proposal')) is human_edit
    assert engine.store.read_claim('C-A')[0].statement == (
        'Human correction.' if human_edit else 'Agent replacement.'
    )


@pytest.mark.parametrize('change', ['none', 'text', 'edge', 'new_neighbor'])
def test_proposal_approval_is_bound_to_preview(tmp_path: Path, change: str):
    from lemmata_core import ClaimNode, KnowledgeEdge
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-A', title='A', statement='Original.'))
    proposal = engine.propose_refactor('Remove', 'Review removal', [{'op': 'delete_node', 'id': 'C-A'}])
    if change == 'text':
        path = engine.store.claim_path('C-A')
        path.write_text(path.read_text().replace('Original.', 'Correction.'))
    elif change in {'edge', 'new_neighbor'}:
        engine.upsert_node(ClaimNode(id='C-B', title='B', statement='Neighbor.'))
        engine.add_edge(KnowledgeEdge(source='C-B' if change == 'new_neighbor' else 'C-A', target='C-A' if change == 'new_neighbor' else 'C-B', kind='depends_on'))
    if change == 'none':
        engine.apply_proposal(proposal.proposal_id)
        assert engine.store.read_claim('C-A') is None
    else:
        from lemmata_cli.workbench_service import WorkbenchService
        assert WorkbenchService(tmp_path).list_knowledge_proposals()[0]['concurrency_conflict']
        with pytest.raises(ValueError, match='changed|stale|conflict'):
            engine.apply_proposal(proposal.proposal_id)
        assert engine.store.read_claim('C-A') is not None
        assert engine.load_proposal(proposal.proposal_id) is not None


def test_unrelated_edit_does_not_invalidate_node_preview(tmp_path):
    from lemmata_core import ClaimNode
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-A', title='A', statement='Original.'))
    proposal = engine.propose_refactor('Update', 'Review', [{'op': 'update_node', 'id': 'C-A', 'fields': {'statement': 'Approved.'}}])
    engine.upsert_node(ClaimNode(id='C-B', title='Unrelated', statement='Independent.'))
    engine.apply_proposal(proposal.proposal_id)
    assert engine.get_node('C-A').statement == 'Approved.'


@pytest.mark.parametrize('curator_change', ['none', 'same', 'disjoint'])
def test_stale_curator_save_preserves_newer_ownership(tmp_path: Path, curator_change: str):
    from lemmata_kg.curator import DEFAULT_STATE_REL, load_curator_state, save_curator_state
    record(tmp_path, 'Original draft.')
    state_path = tmp_path / DEFAULT_STATE_REL
    stale, _ = load_curator_state(state_path)
    record(tmp_path, 'New draft.')
    if curator_change == 'same':
        stale.curator_last_semantic_sha256['C-A'] = 'stale attempted replacement'
    elif curator_change == 'disjoint':
        stale.curator_last_semantic_sha256['C-B'] = 'independent ownership'
    save_curator_state(stale, state_path)
    result = record(tmp_path, 'Final draft.')
    assert not result.get('routed_to_proposal')
    if curator_change == 'disjoint':
        current, _ = load_curator_state(state_path)
        assert current.curator_last_semantic_sha256['C-B'] == 'independent ownership'


@pytest.mark.parametrize('legacy', [False, True])
def test_undo_of_undo_and_legacy_ownership(tmp_path, legacy):
    import json
    record(tmp_path, 'Original draft.')
    record(tmp_path, 'Updated draft.')
    engine = KnowledgeGraphEngine(tmp_path)
    change = engine.list_change_history(limit=1)['changes'][0]['change_id']
    if legacy:
        history = json.loads(engine.history_path.read_text())
        for entry in history['entries']:
            entry.pop('before_watermarks', None)
        engine.history_path.write_text(json.dumps(history))
    engine.revert_change(change)
    if not legacy:
        undo = engine.list_change_history(limit=1)['changes'][0]['change_id']
        engine.revert_change(undo)
        assert engine.get_node('C-A').statement == 'Updated draft.'
    result = record(tmp_path, 'Final draft.')
    assert bool(result.get('routed_to_proposal')) is legacy


@pytest.mark.parametrize('absence', ['delete', 'undo_create', 'new'])
def test_expected_revision_cannot_recreate_missing_claim(tmp_path, absence):
    server = build_workbench_mcp_server(tmp_path)
    engine = KnowledgeGraphEngine(tmp_path)
    kwargs = {}
    if absence != 'new':
        record(tmp_path, 'Original draft.')
        kwargs = {'expected_event_seq': engine.latest_event_seq(), 'expected_semantic_sha256': engine.get_node('C-A').semantic_sha256()}
        if absence == 'delete':
            engine.delete_claim('C-A')
        else:
            engine.revert_change(engine.list_change_history(limit=1)['changes'][0]['change_id'])
    result = server._tool_manager._tools['record_claim'].fn(claim_id='C-A', title='Draft', statement='Replacement.', workspace=str(tmp_path), **kwargs)
    assert bool(result.get('concurrency_conflict')) is (absence != 'new')
    assert (engine.store.read_claim('C-A') is None) is (absence != 'new')
