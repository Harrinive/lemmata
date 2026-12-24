from pathlib import Path

import pytest
from lemmata_cli import mcp_knowledge
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimNode
from lemmata_kg import KnowledgeGraphEngine
from lemmata_kg import engine as engine_module
from lemmata_kg.markdown_store import MarkdownClaimStore


def domain_snapshot(root):
    files = [*root.glob('knowledge/claims/*.md'), *root.glob('.research/proposals/*.json')]
    files += [root / '.research' / name for name in ('events.jsonl', 'change_history.json', 'kg_curator_state.json')]
    return {str(p.relative_to(root)): p.read_text() for p in files if p.is_file()}


@pytest.mark.parametrize('boundary', ['claim', 'proposal', 'event', 'history', 'watermark', 'none'])
def test_batch_fault_is_recoverable_or_leaves_no_effect(tmp_path, monkeypatch, boundary):
    assert tmp_path.resolve() != Path.cwd().resolve()
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims_batch'].fn
    request = dict(claims=[{'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ('C-A','C-B','C-P')], workspace=str(tmp_path))
    before = domain_snapshot(tmp_path)
    injected = False
    with monkeypatch.context() as patch:
        if boundary != 'none':
            owner, name = {
                'claim': (MarkdownClaimStore, 'write_claim'),
                'proposal': (engine_module, '_atomic_write_text'),
                'event': (MarkdownClaimStore, 'append_event'),
                'history': (KnowledgeGraphEngine, '_save_history_state'),
                'watermark': (mcp_knowledge, 'update_curator_watermarks'),
            }[boundary]
            original = getattr(owner, name)
            def failed(*args, **kwargs):
                nonlocal injected
                result = original(*args, **kwargs)
                selected = boundary != 'proposal' or Path(args[0]).parent.name == 'proposals'
                if selected and not injected:
                    injected = True
                    raise OSError('injected after domain write')
                return result
            patch.setattr(owner, name, failed)
        try:
            result = tool(**request)
        except OSError:
            result = None
    if boundary != 'none':
        assert injected
        if domain_snapshot(tmp_path) == before:
            result = tool(**request)
        else:
            restarted = KnowledgeGraphEngine(tmp_path)
            # Freeze recovery behavior: partial effects require durable explicit recovery.
            assert (tmp_path / '.research/pending_batch.json').is_file()
            result = restarted.recover_pending_batch()
    assert result is not None
    restarted = KnowledgeGraphEngine(tmp_path)
    assert restarted.get_node('C-A').statement == 'Batch content.'
    assert restarted.get_node('C-B').statement == 'Batch content.'
    assert restarted.get_node('C-P').statement == 'Human premise.'
    batches = [e for e in restarted.list_change_history()['changes'] if e['action'] == 'batch_record']
    assert len(batches) == 1
    assert len(list(restarted.proposals_dir.glob('*.json'))) == 1
    restarted.revert_change(batches[0]['change_id'])
    assert restarted.get_node('C-A') is None and restarted.get_node('C-B') is None


@pytest.mark.parametrize('boundary', ['claim', 'proposal', 'event', 'history', 'watermark', 'review', 'observation'])
@pytest.mark.parametrize('when', ['before', 'after'])
def test_live_producers_recover_exact_scope(tmp_path, monkeypatch, boundary, when):
    import json

    from lemmata_kg import batch_recovery

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    cycle = tmp_path / '.research/review_cycle.json'
    cycle.write_text(json.dumps({'cycle_id': 'cycle-one', 'pid': 123, 'pending': {}}))
    observations = tmp_path / '.research/claim_observations.json'
    observations.write_text(json.dumps({'version': 1, 'claims': {}}))
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims_batch'].fn
    original_commit = batch_recovery.PreparedBatch.commit
    def with_sidecars(self, result):
        # Exercise the same domain producers used by review/observation modules;
        # separate integration gates cover their policy decisions.
        for name, data in [('review_cycle.json', {'cycle_id': 'cycle-one', 'pid': 123, 'pending': {'C-A': 'semantic'}}),
                           ('claim_observations.json', {'version': 1, 'claims': {'C-A': {'content': 'semantic'}}})]:
            batch_recovery._atomic_write_text(self.engine.project_root / '.research' / name, json.dumps(data))
        return original_commit(self, result)
    monkeypatch.setattr(batch_recovery.PreparedBatch, 'commit', with_sidecars)
    owner, name = {'claim': (MarkdownClaimStore, 'write_claim'),
                   'proposal': (engine_module, '_atomic_write_text'),
                   'event': (MarkdownClaimStore, 'append_event'),
                   'history': (KnowledgeGraphEngine, '_save_history_state'),
                   'watermark': (batch_recovery, '_atomic_write_text'),
                   'review': (batch_recovery, '_atomic_write_text'),
                   'observation': (batch_recovery, '_atomic_write_text')}[boundary]
    original = getattr(owner, name)
    fired = False
    def failure(*args, **kwargs):
        nonlocal fired
        path = (args[0].project_root if boundary in ('claim', 'event', 'history') else Path(args[0]))
        live = path == tmp_path if boundary in ('claim', 'event', 'history') else path.is_relative_to(tmp_path)
        suffix = {'proposal': 'proposals', 'watermark': 'kg_curator_state.json',
                  'review': 'review_cycle.json', 'observation': 'claim_observations.json'}.get(boundary)
        selected = live and (suffix is None or suffix in path.parts)
        if selected and not fired and when == 'before':
            fired = True
            raise OSError('live producer before')
        result = original(*args, **kwargs)
        if selected and not fired and when == 'after':
            fired = True
            raise OSError('live producer after')
        return result
    with monkeypatch.context() as patch:
        patch.setattr(owner, name, failure)
        with pytest.raises(OSError):
            tool(claims=[{'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ('C-A', 'C-B', 'C-P')])
    assert fired
    restarted = KnowledgeGraphEngine(tmp_path)
    status = restarted.pending_batch_status()
    pending = json.loads(restarted._pending_batch_path.read_text())
    assert not status['conflicts']
    assert len(status['completed']) + len(status['remaining']) == len(pending['effects'])
    assert len([e for e in pending['effects'] if e['kind'] == 'claim']) == 2
    for reader in (restarted.list_nodes, restarted.rebuild_index, restarted.list_change_history):
        with pytest.raises(ValueError, match='Interrupted batch'):
            reader()
    # Independent sidecar/event/history work is merged, never truncated.
    restarted.store.append_event('human_note', 'human', {'note': 'preserve'})
    cycle_data = json.loads(cycle.read_text())
    cycle_data['pending']['C-human'] = 'human'
    cycle.write_text(json.dumps(cycle_data))
    state = restarted._load_history_state()
    state['seen_change_seq'] = 91
    restarted._save_history_state(state)
    result = restarted.recover_pending_batch()
    assert result['created'] == ['C-A', 'C-B']
    assert restarted.recover_pending_batch() == {'status': 'no_pending_batch'}
    assert json.loads(cycle.read_text())['pending'] == {'C-A': 'semantic', 'C-human': 'human'}
    assert restarted._load_history_state()['seen_change_seq'] == 91
    events = restarted.store.read_events()
    assert len([e for e in events if e.action == 'human_note']) == 1
    batch_ids = [e.payload['batch_effect_id'] for e in events if 'batch_effect_id' in e.payload]
    assert len(batch_ids) == len(set(batch_ids)) == 2
    assert restarted.store.verify_chain().valid
    changes = [e for e in restarted.list_change_history()['changes'] if e['action'] == 'batch_record']
    assert len(changes) == 1
    restarted.revert_change(changes[0]['change_id'])
    assert restarted.get_node('C-A') is None and restarted.get_node('C-B') is None
    assert restarted.get_node('C-P').statement == 'Human premise.'


def test_batch_process_exit_repeated_failure_and_human_edit(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    script = '''
import os, sys
from pathlib import Path
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_kg.markdown_store import MarkdownClaimStore
root = Path(sys.argv[1])
original = MarkdownClaimStore.write_claim
def crash(self, node, edges=None):
    result = original(self, node, edges)
    if self.project_root == root and node.id == 'C-A':
        os._exit(29)
    return result
MarkdownClaimStore.write_claim = crash
build_workbench_mcp_server(root)._tool_manager._tools['record_claims_batch'].fn(claims=[
    {'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ('C-A','C-B')])
'''
    result = subprocess.run([sys.executable, '-c', script, str(tmp_path)], env=os.environ.copy())
    assert result.returncode == 29
    engine = KnowledgeGraphEngine(tmp_path)
    status = engine.pending_batch_status()
    assert len([e for e in status['completed'] if e['kind'] == 'claim']) == 1
    assert len([e for e in status['remaining'] if e['kind'] == 'claim']) == 1
    def fail(node, edges=None):
        raise OSError('repeated recovery failure')
    with monkeypatch.context() as patch:
        patch.setattr(engine.store, 'write_claim', fail)
        for _ in range(2):
            with pytest.raises(OSError):
                engine.recover_pending_batch()
    human = engine.store.claim_path('C-A')
    old = human.read_text()
    human.write_text(old.replace('Batch content.', 'Human correction.'))
    with pytest.raises(ValueError, match='conflict'):
        engine.recover_pending_batch()
    assert 'Human correction.' in human.read_text()
    assert not engine.store.claim_path('C-B').exists()
    assert engine._pending_batch_path.exists()
    # Explicitly resolving the conflict restores the prepared postimage.
    human.write_text(old)
    engine.recover_pending_batch()
    assert engine.get_node('C-B').statement == 'Batch content.'


def test_staging_uses_actual_artifact_evidence_without_copying(tmp_path, monkeypatch):
    binary = tmp_path / 'scientific.bin'
    binary.write_bytes(b'actual scientific artifact')
    seen = []
    original = mcp_knowledge._validate_claim_artifacts
    def check(root, artifacts):
        assert root == tmp_path
        seen.append(root)
        return original(root, artifacts)
    monkeypatch.setattr(mcp_knowledge, '_validate_claim_artifacts', check)
    from lemmata_kg import batch_recovery
    original_commit = batch_recovery.PreparedBatch.commit
    def inspect(self, result):
        assert self.engine.evidence_root == tmp_path
        assert not (self.engine.project_root / binary.name).exists()
        return original_commit(self, result)
    monkeypatch.setattr(batch_recovery.PreparedBatch, 'commit', inspect)
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims_batch'].fn
    result = tool(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'A', 'artifacts': [{'file': 'scientific.bin'}]}])
    assert result['created'] == ['C-A'] and seen == [tmp_path]
    assert binary.read_bytes() == b'actual scientific artifact'
    assert KnowledgeGraphEngine(tmp_path).get_node('C-A').artifacts


@pytest.mark.parametrize('only_proposals', [False, True])
def test_batch_undo_includes_proposals_and_review_pending(tmp_path, monkeypatch, only_proposals):
    import json

    from lemmata_kg import batch_recovery

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    marker = tmp_path / '.research/review_cycle.json'
    marker.write_text(json.dumps({'cycle_id': 'cycle', 'pid': 123, 'pending': {'C-human': 'original'}}))
    original_commit = batch_recovery.PreparedBatch.commit
    def with_marker(self, result):
        if not only_proposals:
            path = self.engine.project_root / '.research/review_cycle.json'
            state = json.loads(path.read_text())
            state['pending']['C-A'] = 'batch'
            path.write_text(json.dumps(state))
        return original_commit(self, result)
    monkeypatch.setattr(batch_recovery.PreparedBatch, 'commit', with_marker)
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims_batch'].fn
    ids = ['C-P'] if only_proposals else ['C-A', 'C-P']
    tool(claims=[{'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ids])
    proposals = list(engine.proposals_dir.glob('*.json'))
    assert len(proposals) == 1
    original_proposal = proposals[0].read_text()
    batches = [e for e in engine.list_change_history()['changes'] if e['action'] == 'batch_record']
    assert len(batches) == 1
    state = json.loads(marker.read_text())
    state['pending']['C-later'] = 'later'
    marker.write_text(json.dumps(state))
    proposals[0].write_text(original_proposal + ' ')
    with pytest.raises(ValueError, match='conflict'):
        engine.revert_change(batches[0]['change_id'])
    assert proposals[0].read_text() == original_proposal + ' '
    if not only_proposals:
        assert engine.store.claim_path('C-A').exists()
    proposals[0].write_text(original_proposal)
    engine.revert_change(batches[0]['change_id'])
    assert not proposals[0].exists()
    assert json.loads(marker.read_text())['pending'] == {'C-human': 'original', 'C-later': 'later'}
    undo = engine.list_change_history()['changes'][0]
    engine.revert_change(undo['change_id'])
    assert proposals[0].read_text() == original_proposal
    if not only_proposals:
        assert engine.get_node('C-A').statement == 'Batch content.'
        assert json.loads(marker.read_text())['pending']['C-A'] == 'batch'


@pytest.mark.parametrize('when', ['before', 'after'])
def test_batch_side_effect_undo_interruption(tmp_path, monkeypatch, when):
    from lemmata_kg import batch_recovery

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims_batch'].fn
    tool(claims=[{'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ('C-A', 'C-P')])
    change = engine.list_change_history()['changes'][0]['change_id']
    original = batch_recovery.apply
    def fail(engine, effect, **kwargs):
        if effect['kind'] == 'file' and when == 'before':
            raise OSError('undo side effect before')
        result = original(engine, effect, **kwargs)
        if effect['kind'] == 'file' and when == 'after':
            raise OSError('undo side effect after')
        return result
    with monkeypatch.context() as patch:
        patch.setattr(batch_recovery, 'apply', fail)
        with pytest.raises(OSError):
            engine.revert_change(change)
    assert engine._pending_revert_path.exists()
    with pytest.raises(ValueError, match='undo pending'):
        engine.recover_pending_batch()
    restarted = KnowledgeGraphEngine(tmp_path)
    restarted.revert_change(change)
    assert restarted.get_node('C-A') is None
    assert not list(restarted.proposals_dir.glob('*.json'))
    assert len([e for e in restarted.store.read_events() if e.action == 'revert_change']) == 1


def test_recovery_tool_and_pending_revert_guard(tmp_path, monkeypatch):
    engine = KnowledgeGraphEngine(tmp_path)
    with engine.change_batch():
        engine.upsert_node(ClaimNode(id='C-A', title='A'))
        engine.upsert_node(ClaimNode(id='C-B', title='B'))
    change = engine.list_change_history()['changes'][0]['change_id']
    with monkeypatch.context() as patch:
        patch.setattr(engine.store, 'delete_claim', lambda cid: (_ for _ in ()).throw(OSError('injected')))
        with pytest.raises(OSError):
            engine.revert_change(change)
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    result = tools['record_claims_batch'].fn(claims=[{'id': 'C-new', 'title': 'New', 'statement': 'New'}])
    assert 'Interrupted undo' in result['error']
    assert not engine.store.claim_path('C-new').exists()
    assert tools['recover_pending_batch'].fn(inspect_only=True) == {'status': 'no_pending_batch'}
    assert 'undo pending' in tools['recover_pending_batch'].fn()['error']
