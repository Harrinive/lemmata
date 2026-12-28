import json
import tempfile
from pathlib import Path

import lemmata_kg.batch_recovery as br
import lemmata_kg.engine as em
import pytest
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimNode,
    ConventionLock,
    LoopConfig,
    VerificationContract,
    save_conventions,
)
from lemmata_kg import KnowledgeGraphEngine, run_single_cycle
from lemmata_verify import PhysicsVerificationGate


@pytest.mark.parametrize('interrupted',[False,True])
def test_worker_batch_remains_recoverable_after_cycle_finalizer(tmp_path,monkeypatch,interrupted):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    monkeypatch.setenv('LEMMATA_LOG_DIR','off')
    root=tmp_path
    save_conventions(ConventionLock(hbar='1',frequency_unit='GHz'),root/'lemmata/conventions.yaml')
    (root/'proof.md').write_text('Temporary local premise.\n')
    r=PhysicsVerificationGate(root).verify_contract(VerificationContract(contract_id='c',title='Temporary numerical check'),metrics={'x':0.5},run_id='r')
    assert r.passed and r.has_non_vacuous_pass()
    kg=KnowledgeGraphEngine(root)
    kg.upsert_node(ClaimNode(id='A',title='Target',kind='analytic',status='proposed',statement='Temporary premise',artifacts=[ArtifactRef(file='proof.md')]))
    batch=build_workbench_mcp_server(root)._tool_manager._tools['record_claims'].fn
    original=br.apply
    fired=False
    def fault(engine,effect,**kw):
        nonlocal fired
        original(engine,effect,**kw)
        if effect['kind']=='claim' and not fired:
            fired=True
            raise OSError('controlled post-claim interruption')
    def worker(*args):
        if interrupted:
            with monkeypatch.context() as mp:
                mp.setattr(br,'apply',fault)
                with pytest.raises(OSError,match='controlled post-claim'):
                    batch(claims=[{'id':'N','title':'Numeric result','statement':'x=0.5','kind':'numeric','status':'verified','run_id':'r','receipt_id':r.receipt_id}],workspace=str(root))
        else:
            result=batch(claims=[{'id':'N','title':'Numeric result','statement':'x=0.5','kind':'numeric','status':'verified','run_id':'r','receipt_id':r.receipt_id}],workspace=str(root))
            assert result['created']==['N']
        return AgentInvocationResult(1,'Controlled worker failure after batch attempt','',0)
    outcome=run_single_cycle(root,LoopConfig(max_wall_seconds=30,cycle_timeout_seconds=15,max_cluster_jobs=0,target_id='A'),runner=worker,system_context='')
    assert outcome.failure_reason=='worker_failed'
    fresh=KnowledgeGraphEngine(root)
    # The worker's ordinary failure/finalizer must not make prepared recovery impossible.
    recovered=fresh.recover_pending_batch()
    assert recovered.get('created')==['N'] if interrupted else recovered['status']=='no_pending_batch'
    assert fresh.get_node('N').status.value=='proposed'
    assert not fresh._pending_batch_path.exists()
    assert fresh.recover_pending_batch()=={'status':'no_pending_batch'}


def interrupted_batch(root, monkeypatch):
    kg = KnowledgeGraphEngine(root)
    save_conventions(ConventionLock(hbar='1', frequency_unit='GHz'), root / 'lemmata/conventions.yaml')
    r = PhysicsVerificationGate(root).verify_contract(VerificationContract(contract_id='c', title='Check'), metrics={'x': 0.5}, run_id='r')
    assert r.has_non_vacuous_pass()
    cycle = kg.begin_review_cycle()
    tool = build_workbench_mcp_server(root)._tool_manager._tools['record_claims'].fn
    original = br.apply
    def fault(engine, effect, **kw):
        original(engine, effect, **kw)
        if effect['kind'] == 'claim':
            raise OSError('post-write fault')
    with monkeypatch.context() as mp:
        mp.setattr(br, 'apply', fault)
        with pytest.raises(OSError, match='post-write fault'):
            tool(claims=[{'id': cid, 'title': cid, 'statement': 'x=0.5', 'kind': 'numeric', 'status': 'verified', 'run_id': 'r', 'receipt_id': r.receipt_id} for cid in ('N', 'M')])
    return kg, cycle


def test_closing_owner_blocks_new_cycle_and_recovery_is_repeatable(tmp_path, monkeypatch):
    kg, cycle = interrupted_batch(tmp_path, monkeypatch)
    marker = tmp_path / '.lemmata/review_cycle.json'
    before = json.loads(marker.read_text())
    kg.finish_review_cycle(cycle)
    state = em.ReviewCycleState.model_validate_json(marker.read_text())
    assert state.cycle_id == cycle and state.pid == before['pid']
    assert state.state == 'closing'
    with pytest.raises(RuntimeError, match='closed|closing'):
        kg.pending_review_claims(cycle)
    # A closed owner cannot publish even a rejecting review.
    assert not kg.publish_reviewed_claim('N', 'unused', cycle, rationale='No review')
    with pytest.raises(ValueError, match='Interrupted batch'):
        kg.begin_review_cycle()
    original = br.apply
    def repeat_failure(engine, effect, **kw):
        original(engine, effect, **kw)
        if effect['kind'] == 'claim':
            raise OSError('repeat fault')
    with monkeypatch.context() as mp:
        mp.setattr(br, 'apply', repeat_failure)
        for _ in range(2):
            with pytest.raises(OSError, match='repeat fault'):
                KnowledgeGraphEngine(tmp_path).recover_pending_batch()
            assert marker.exists() and kg._pending_batch_path.exists()
    fresh = KnowledgeGraphEngine(tmp_path)
    assert fresh.recover_pending_batch()['created'] == ['N', 'M']
    assert not marker.exists()
    assert fresh.recover_pending_batch() == {'status': 'no_pending_batch'}
    assert all(fresh.get_node(cid).status.value == 'proposed' for cid in ('N', 'M'))
    assert not any(e.action.startswith('independent_review') for e in fresh.store.read_events())
    assert len([e for e in fresh.list_change_history()['changes'] if e['action'] == 'batch_record']) == 1
    new = fresh.begin_review_cycle()
    assert new != cycle
    fresh.finish_review_cycle(cycle)
    assert fresh.pending_review_claims(new) == {}
    fresh.finish_review_cycle(new)


@pytest.mark.parametrize('conflict', ['human_claim', 'review_member', 'other_cycle'])
def test_closed_batch_retains_exact_conflicts(tmp_path, monkeypatch, conflict):
    kg, cycle = interrupted_batch(tmp_path, monkeypatch)
    kg.finish_review_cycle(cycle)
    marker = tmp_path / '.lemmata/review_cycle.json'
    if conflict == 'human_claim':
        path = kg.store.claim_path('M')  # first canonical write (sorted path order)
        path.write_text(path.read_text() + '\nHuman correction\n')
    else:
        path = marker
        data = json.loads(path.read_text())
        if conflict == 'other_cycle':
            data['cycle_id'] = 'intervening-owner'
        else:
            data['pending']['N'] = 'human revision'
        path.write_text(json.dumps(data))
    before = path.read_bytes()
    for _ in range(2):
        assert kg.pending_batch_status()['conflicts']
        with pytest.raises(ValueError, match='conflict'):
            kg.recover_pending_batch()
        with pytest.raises(ValueError, match='Interrupted batch'):
            kg.begin_review_cycle()
        assert path.read_bytes() == before and kg._pending_batch_path.exists()


def test_numeric_batch_process_exit_retains_predecessor_until_recovery(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    monkeypatch.setenv('LEMMATA_LOG_DIR', 'off')
    script = '''
import os, sys
from pathlib import Path
from lemmata_core import ClaimNode, ArtifactRef, ConventionLock, save_conventions, VerificationContract, LoopConfig
from lemmata_kg import KnowledgeGraphEngine, run_single_cycle
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_verify import PhysicsVerificationGate
from lemmata_kg import batch_recovery as br
root = Path(sys.argv[1])
save_conventions(ConventionLock(hbar='1', frequency_unit='GHz'), root / 'lemmata/conventions.yaml')
(root / 'proof.md').write_text('Local premise')
r = PhysicsVerificationGate(root).verify_contract(VerificationContract(contract_id='c', title='Check'), metrics={'x': 0.5}, run_id='r')
assert r.has_non_vacuous_pass()
kg = KnowledgeGraphEngine(root)
kg.upsert_node(ClaimNode(id='A', title='Target', kind='analytic', artifacts=[ArtifactRef(file='proof.md')]))
tool = build_workbench_mcp_server(root)._tool_manager._tools['record_claims'].fn
original = br.apply
def crash(engine, effect, **kw):
    original(engine, effect, **kw)
    if effect['kind'] == 'claim':
        os._exit(29)
def worker(*args):
    br.apply = crash
    tool(claims=[{'id': cid, 'title': cid, 'statement': 'x=0.5', 'kind': 'numeric', 'status': 'verified', 'run_id': 'r', 'receipt_id': r.receipt_id} for cid in ('N', 'M')])
run_single_cycle(root, LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id='A'), runner=worker, system_context='')
'''
    result = subprocess.run([sys.executable, '-c', script, str(tmp_path)], env=os.environ.copy(), capture_output=True, text=True)
    assert result.returncode == 29, result.stderr
    fresh = KnowledgeGraphEngine(tmp_path)
    marker = tmp_path / '.lemmata/review_cycle.json'
    old = json.loads(marker.read_text())
    with pytest.raises(ValueError, match='Interrupted batch'):
        fresh.begin_review_cycle()
    assert fresh.recover_pending_batch()['created'] == ['N', 'M']
    assert fresh.recover_pending_batch() == {'status': 'no_pending_batch'}
    assert all(fresh.get_node(cid).status.value == 'proposed' for cid in ('N', 'M'))
    assert not any(e.action.startswith('independent_review') for e in fresh.store.read_events())
    new = fresh.begin_review_cycle()
    assert new != old['cycle_id']
    fresh.finish_review_cycle(new)
