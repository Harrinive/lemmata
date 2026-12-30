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
    assert valid['outdated'] is stale
    assert valid['concurrency_conflict'] is stale
    assert service.get_knowledge_graph()['nodes']
    if stale:
        with pytest.raises(ValueError, match='outdated'):
            engine.apply_proposal(proposal.proposal_id)
    else:
        engine.apply_proposal(proposal.proposal_id)
        assert engine.get_node('C-A').statement == 'Approved.'


@pytest.mark.parametrize('invalid', [{'id': 'bad id'}, {'kind': 'bad'}, {'status': 'bad'}, {'priority': 'bad'}])
def test_batch_preflights_late_member(tmp_path, invalid):
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    tools['record_claims'].fn(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'Original.'}], workspace=str(tmp_path))
    engine = KnowledgeGraphEngine(tmp_path)
    before = engine.store.read_raw_markdown('C-A')
    history = engine.history_path.read_text()
    seq = engine.latest_event_seq()
    result = tools['record_claims'].fn(claims=[
        {'id': 'C-A', 'title': 'A', 'statement': 'Replacement.'},
        {'id': 'C-B', 'title': 'B', 'statement': 'B.', **invalid},
    ], workspace=str(tmp_path))
    assert result.get('error_type')
    assert engine.store.read_raw_markdown('C-A') == before
    assert engine.history_path.read_text() == history
    assert engine.latest_event_seq() == seq


@pytest.mark.parametrize('stale', [False, True])
def test_batch_respects_expected_revision(tmp_path, stale):
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    tools['record_claims'].fn(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'Original.'}], workspace=str(tmp_path))
    engine = KnowledgeGraphEngine(tmp_path)
    expected = engine.get_node('C-A').semantic_sha256()
    if stale:
        tools['record_claims'].fn(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'New.'}], workspace=str(tmp_path))
    result = tools['record_claims'].fn(claims=[{
        'id': 'C-A', 'title': 'A', 'statement': 'Replacement.',
        'expected_semantic_sha256': expected,
    }], workspace=str(tmp_path))
    if stale:
        assert engine.store.read_claim('C-A')[0].statement == 'New.'
        assert result['routed_to_proposals']
    else:
        assert engine.store.read_claim('C-A')[0].statement == 'Replacement.'
        assert result['updated'] == ['C-A']


def test_editor_save_after_mcp_checks_survives(tmp_path, monkeypatch):
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    tools['record_claims'].fn(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'Original.'}], workspace=str(tmp_path))
    engine = KnowledgeGraphEngine(tmp_path)
    check = KnowledgeGraphEngine.check_claim_concurrency

    def interleave(self, claim_id, **kwargs):
        result = check(self, claim_id, **kwargs)
        path = self.store.claim_path(claim_id)
        path.write_text(path.read_text().replace('Original.', 'Human.').replace(
            'curated_by: agent', 'curated_by: agent\nuser_locked: true'))
        return result

    monkeypatch.setattr(KnowledgeGraphEngine, 'check_claim_concurrency', interleave)
    result = tools['record_claims'].fn(claims=[{
        'id': 'C-A',
        'title': 'A',
        'statement': 'Replacement.',
        'expected_semantic_sha256': engine.get_node('C-A').semantic_sha256(),
    }], workspace=str(tmp_path))
    live = engine.store.read_claim('C-A')[0]
    assert live.statement == 'Human.' and live.user_locked
    assert result.get('routed_to_proposals')
    assert not result.get('updated')


def test_mutation_lock_nests_across_engine_instances(tmp_path):
    first = KnowledgeGraphEngine(tmp_path)
    second = KnowledgeGraphEngine(tmp_path)
    with first.mutation_lock(), second.mutation_lock():
        second.upsert_node(ClaimNode(id='C-A', title='A', statement='Draft.'))
    assert first.store.read_claim('C-A')[0].statement == 'Draft.'


def test_mutation_lock_serializes_cooperating_engines(tmp_path):
    import threading
    first = KnowledgeGraphEngine(tmp_path)
    second = KnowledgeGraphEngine(tmp_path)
    started = threading.Event()
    finished = threading.Event()
    failures = []

    def writer():
        started.set()
        try:
            second.upsert_node(ClaimNode(id='C-A', title='A', statement='Draft.'))
        except Exception as exc:
            failures.append(exc)
        finally:
            finished.set()

    with first.mutation_lock():
        thread = threading.Thread(target=writer, daemon=True)
        thread.start()
        assert started.wait(5)
        assert not finished.wait(0.1)
        assert first.store.read_claim('C-A') is None
    assert finished.wait(5)
    thread.join()
    assert not failures
    assert first.store.read_claim('C-A')[0].statement == 'Draft.'


@pytest.mark.parametrize('edge', [
    {'source': 'C-A', 'target': 'C-B', 'kind': 'invalid'},
    {'source': 'bad id', 'target': 'C-B', 'kind': 'cites'},
    {'source': 'C-A', 'target': 'bad id', 'kind': 'depends_on'},
])
def test_batch_preflights_top_level_edges(tmp_path, edge):
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    result = tools['record_claims'].fn(claims=[
        {'id': 'C-A', 'title': 'A', 'statement': 'A.'},
        {'id': 'C-B', 'title': 'B', 'statement': 'B.'},
    ], edges=[edge], workspace=str(tmp_path))
    assert result.get('error_type')
    assert not KnowledgeGraphEngine(tmp_path).store.list_claims()
