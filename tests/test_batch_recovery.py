from pathlib import Path

import pytest
from lemmata_cli import mcp_knowledge
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import ClaimNode, ConventionLock, VerificationContract, save_conventions
from lemmata_kg import KnowledgeGraphEngine, batch_recovery
from lemmata_kg.markdown_store import MarkdownClaimStore
from lemmata_verify import PhysicsVerificationGate


def reviewed_batch_fixture(root, engine, ids):
    import tempfile

    assert root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz"), root / "lemmata/conventions.yaml"
    )
    receipt = PhysicsVerificationGate(root).verify_contract(
        VerificationContract(contract_id="batch", title="Finite observable"),
        metrics={"observable": 0.5},
    )
    assert receipt.has_non_vacuous_pass() and receipt.is_current(root)
    cycle_id = engine.begin_review_cycle()
    claims = [{'id': cid, 'title': cid, 'statement': 'Batch content.',
               'kind': 'numeric', 'status': 'verified', 'receipt_id': receipt.receipt_id}
              for cid in ids]
    return cycle_id, claims


def domain_snapshot(root):
    files = [
        *root.glob('lemmata/claims/*.md'),
        *root.glob('lemmata/receipts/*.json'),
        *root.glob('.lemmata/proposals/*.json'),
    ]
    files += [root / '.lemmata' / name for name in ('events.jsonl', 'change_history.json', 'kg_curator_state.json')]
    return {str(p.relative_to(root)): p.read_text() for p in files if p.is_file()}


@pytest.mark.parametrize('boundary', ['claim', 'proposal', 'event', 'history', 'watermark', 'none'])
def test_batch_fault_is_recoverable_or_leaves_no_effect(tmp_path, monkeypatch, boundary):
    assert tmp_path.resolve() != Path.cwd().resolve()
    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims'].fn
    request = dict(claims=[{'id': cid, 'title': cid, 'statement': 'Batch content.'} for cid in ('C-A','C-B','C-P')], workspace=str(tmp_path))
    before = domain_snapshot(tmp_path)
    injected = False
    with monkeypatch.context() as patch:
        if boundary != 'none':
            owner, name = {
                'claim': (MarkdownClaimStore, 'write_claim'),
                'proposal': (batch_recovery, '_atomic_write_text'),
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
            assert (tmp_path / '.lemmata/pending_batch.json').is_file()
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

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    cycle_id, claims = reviewed_batch_fixture(tmp_path, engine, ('C-A', 'C-B', 'C-P'))
    cycle = tmp_path / '.lemmata/review_cycle.json'
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims'].fn
    from lemmata_kg import observation
    owner, name = {'claim': (MarkdownClaimStore, 'write_claim'),
                   'proposal': (batch_recovery, '_atomic_write_text'),
                   'event': (MarkdownClaimStore, 'append_event'),
                   'history': (KnowledgeGraphEngine, '_save_history_state'),
                   'watermark': (batch_recovery, '_atomic_write_text'),
                   'review': (batch_recovery, '_atomic_write_text'),
                   'observation': (observation, '_atomic_write_text')}[boundary]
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
            tool(claims=claims)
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
    saved_a, saved_b = restarted.get_node('C-A'), restarted.get_node('C-B')
    assert saved_a.status.value == saved_b.status.value == 'proposed'
    assert any(a.role == 'verification_receipt' for a in saved_a.artifacts)
    assert restarted.pending_review_claims(cycle_id) == {
        'C-A': saved_a.semantic_sha256(), 'C-B': saved_b.semantic_sha256(), 'C-human': 'human'}
    from lemmata_kg.observation import _load, _revision
    assert _load(restarted)['C-A'] == _revision(*restarted.store.read_claim('C-A'))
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
build_workbench_mcp_server(root)._tool_manager._tools['record_claims'].fn(claims=[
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
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims'].fn
    result = tool(claims=[{'id': 'C-A', 'title': 'A', 'statement': 'A', 'artifacts': [{'file': 'scientific.bin'}]}])
    assert result['created'] == ['C-A'] and seen == [tmp_path]
    assert binary.read_bytes() == b'actual scientific artifact'
    assert KnowledgeGraphEngine(tmp_path).get_node('C-A').artifacts


@pytest.mark.parametrize('only_proposals', [False, True])
def test_batch_undo_includes_proposals_and_review_pending(tmp_path, monkeypatch, only_proposals):
    import json

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    ids = ['C-P'] if only_proposals else ['C-A', 'C-P']
    cycle_id, claims = reviewed_batch_fixture(tmp_path, engine, ids)
    marker = tmp_path / '.lemmata/review_cycle.json'
    engine.upsert_node(ClaimNode(id='C-human', title='Human', status='verified'))
    original_pending = engine.pending_review_claims(cycle_id)
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims'].fn
    tool(claims=claims)
    batch_pending = engine.pending_review_claims(cycle_id)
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
    assert json.loads(marker.read_text())['pending'] == {**original_pending, 'C-later': 'later'}
    undo = engine.list_change_history()['changes'][0]
    engine.revert_change(undo['change_id'])
    assert proposals[0].read_text() == original_proposal
    if not only_proposals:
        assert engine.get_node('C-A').statement == 'Batch content.'
        assert json.loads(marker.read_text())['pending']['C-A'] == batch_pending['C-A']


@pytest.mark.parametrize('when', ['before', 'after'])
def test_batch_side_effect_undo_interruption(tmp_path, monkeypatch, when):
    from lemmata_kg import batch_recovery

    engine = KnowledgeGraphEngine(tmp_path)
    engine.upsert_node(ClaimNode(id='C-P', title='Protected', statement='Human premise.', curated_by='human'))
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['record_claims'].fn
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
    import json

    from lemmata_cli.main import app
    from typer.testing import CliRunner

    runner = CliRunner()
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
    assert 'recover_pending_batch' not in tools
    result = tools['record_claims'].fn(claims=[{'id': 'C-new', 'title': 'New', 'statement': 'New'}])
    assert 'Interrupted undo' in result['error']
    assert not engine.store.claim_path('C-new').exists()
    with pytest.raises(ValueError, match='Interrupted undo'):
        engine.auto_recover_pending_batch()

    insp_cli = runner.invoke(app, ['kg', 'recover', '--workspace', str(tmp_path), '--inspect', '--json'])
    assert insp_cli.exit_code == 0, insp_cli.output
    assert json.loads(insp_cli.stdout) == {'status': 'no_pending_batch'}

    rec_cli = runner.invoke(app, ['kg', 'recover', '--workspace', str(tmp_path), '--json'])
    assert rec_cli.exit_code != 0
    assert 'undo pending' in json.loads(rec_cli.stdout)['error']


def test_auto_recover_clean_batch_vs_fail_closed_human_conflict_and_cli(tmp_path, monkeypatch):
    import json

    from lemmata_cli.main import app
    from typer.testing import CliRunner

    runner = CliRunner()
    tools = build_workbench_mcp_server(tmp_path)._tool_manager._tools
    original = MarkdownClaimStore.write_claim

    # 1. Clean interrupted batch auto-recovers transparently on the next `record_claims` call
    fired = False

    def fail_after_first(self, node, edges=None):
        nonlocal fired
        res = original(self, node, edges)
        if self.project_root == tmp_path and node.id == 'C-A' and not fired:
            fired = True
            raise OSError('injected clean interruption')
        return res

    with monkeypatch.context() as patch:
        patch.setattr(MarkdownClaimStore, 'write_claim', fail_after_first)
        with pytest.raises(OSError, match='injected clean interruption'):
            tools['record_claims'].fn(
                claims=[
                    {'id': 'C-A', 'title': 'A', 'statement': 'Clean A.'},
                    {'id': 'C-B', 'title': 'B', 'statement': 'Clean B.'},
                ],
                workspace=str(tmp_path),
            )
    assert (tmp_path / '.lemmata' / 'pending_batch.json').is_file()

    follow_up = tools['record_claims'].fn(
        claims=[{'id': 'C-C', 'title': 'C', 'statement': 'Follow-up C.'}],
        workspace=str(tmp_path),
    )
    assert 'error' not in follow_up
    assert follow_up.get('auto_recovered_batch') is True
    assert follow_up['created'] == ['C-C']
    eng = KnowledgeGraphEngine(tmp_path)
    assert not eng._pending_batch_path.exists()
    assert eng.get_node('C-A').statement == 'Clean A.'
    assert eng.get_node('C-B').statement == 'Clean B.'
    assert eng.get_node('C-C').statement == 'Follow-up C.'

    # 2. Interrupted batch with conflicting human edit FAILS CLOSED and points to `lemmata kg recover`
    fired2 = False

    def fail_second_batch(self, node, edges=None):
        nonlocal fired2
        res = original(self, node, edges)
        if self.project_root == tmp_path and node.id == 'C-D' and not fired2:
            fired2 = True
            raise OSError('injected second interruption')
        return res

    with monkeypatch.context() as patch:
        patch.setattr(MarkdownClaimStore, 'write_claim', fail_second_batch)
        with pytest.raises(OSError, match='injected second interruption'):
            tools['record_claims'].fn(
                claims=[
                    {'id': 'C-D', 'title': 'D', 'statement': 'Batch D.'},
                    {'id': 'C-E', 'title': 'E', 'statement': 'Batch E.'},
                ],
                workspace=str(tmp_path),
            )
    human_path = eng.store.claim_path('C-D')
    original_md = human_path.read_text(encoding='utf-8')
    human_path.write_text(original_md.replace('Batch D.', 'Human edited D.'), encoding='utf-8')

    blocked = tools['record_claims'].fn(
        claims=[{'id': 'C-F', 'title': 'F', 'statement': 'Should block.'}],
        workspace=str(tmp_path),
    )
    assert 'error' in blocked
    assert 'lemmata kg recover' in blocked['error']
    assert 'Human edited D.' in human_path.read_text(encoding='utf-8')
    assert not eng.store.claim_path('C-F').exists()

    cli_inspect = runner.invoke(app, ['kg', 'recover', '--workspace', str(tmp_path), '--inspect', '--json'])
    assert cli_inspect.exit_code == 0, cli_inspect.output
    assert json.loads(cli_inspect.stdout)['conflicts']

    cli_blocked = runner.invoke(app, ['kg', 'recover', '--workspace', str(tmp_path), '--json'])
    assert cli_blocked.exit_code != 0

    # Once human resolves conflict, `lemmata kg recover --json` finishes cleanly
    human_path.write_text(original_md, encoding='utf-8')
    cli_ok = runner.invoke(app, ['kg', 'recover', '--workspace', str(tmp_path), '--json'])
    assert cli_ok.exit_code == 0, cli_ok.output
    assert json.loads(cli_ok.stdout)['created'] == ['C-D', 'C-E']
    assert eng.get_node('C-E').statement == 'Batch E.'
