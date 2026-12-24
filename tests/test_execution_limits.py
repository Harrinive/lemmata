"""Frozen AG02/05/07 behavior, exclusively disposable local workspaces/processes."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from lemmata_cli.main import app
from lemmata_core import AgentInvocationResult, ArtifactRef, ClaimKind, ClaimNode, LoopConfig
from lemmata_kg import KnowledgeGraphEngine, run_research_loop, run_single_cycle
from typer.testing import CliRunner


@pytest.fixture
def workspace(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    (tmp_path / 'proof.txt').write_text('A local analytical derivation.')
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(ClaimNode(id='Q', kind=ClaimKind.QUESTION, title='Question', statement='Why?', curated_by='agent'))
    eng.upsert_node(ClaimNode(id='A', kind=ClaimKind.ANALYTIC, title='Claim', statement='Result',
                             artifacts=[ArtifactRef(file='proof.txt')]))
    from lemmata_kg.engine import update_curator_watermarks
    update_curator_watermarks(tmp_path, updates={'Q': eng.get_node('Q').semantic_sha256()}, create_if_missing=True)
    return tmp_path


def budget(**kwargs):
    return LoopConfig(**dict(max_wall_seconds=20, cycle_timeout_seconds=10, max_cluster_jobs=0) | kwargs)


def ok(*args):
    return AgentInvocationResult(0, 'Completed local probe.', '', 0)


@pytest.mark.parametrize('field', ['max_wall_seconds', 'cycle_timeout_seconds'])
def test_execution_requires_task_budget(workspace, field):
    options = dict(max_wall_seconds=20, cycle_timeout_seconds=10, max_cluster_jobs=0, target_id='Q')
    options.pop(field)
    called = []
    with pytest.raises(ValueError, match=field):
        run_single_cycle(workspace, LoopConfig(**options), runner=lambda *a: called.append(a))
    assert not called


@pytest.mark.parametrize('duration', [0.2, 604800.0])
def test_task_budget_duration_range(workspace, duration):
    result = run_single_cycle(workspace, budget(target_id='Q', cycle_timeout_seconds=duration,
                                               max_wall_seconds=duration), runner=ok)
    assert result.stop_reason is None


def test_no_budget_dry_run(workspace):
    assert run_single_cycle(workspace, LoopConfig(target_id='Q', dry_run=True)).stop_reason == 'dry_run'


@pytest.mark.parametrize('intent', ['auto', 'explore_question'])
@pytest.mark.parametrize('stdout,stderr', [('', ''), ('', 'diagnostic'), ('Partial findings', 'bad')])
def test_failed_probe_is_counted_and_preserves_exit(workspace, intent, stdout, stderr):
    calls = []
    def failed(*args):
        calls.append(args)
        return AgentInvocationResult(7, stdout, stderr, 0)
    results = run_research_loop(workspace, budget(mode='supervised', intent=intent, target_id='Q',
                max_cycles=5, max_probe_steps=1, max_consecutive_failures=4), runner=failed)
    assert len(calls) == 1
    assert results[0].worker_exit_code == 7
    assert results[0].failure_reason == 'worker_failed'
    assert results[0].brief_path is None
    assert results[-1].stop_reason == 'max_probe_steps'
    activities = json.loads((workspace / '.research/activity.json').read_text())
    assert 'failed' in json.dumps(activities)
    assert 'Finished (brief_only)' not in json.dumps(activities)


def test_last_failure_limit_retains_original_failure(workspace):
    outcomes = run_research_loop(workspace, budget(mode='supervised', target_id='Q', max_cycles=3,
                            max_consecutive_failures=1), runner=lambda *a: AgentInvocationResult(9, '', 'bad', 0))
    assert outcomes[-1].stop_reason == 'max_consecutive_failures'
    assert outcomes[-1].failure_reason == 'worker_failed'
    assert outcomes[-1].worker_exit_code == 9


def test_retry_then_success_is_distinct(workspace):
    results = iter([AgentInvocationResult(3, '', 'retry', 0), ok()])
    outcomes = run_research_loop(workspace, budget(mode='supervised', target_id='Q', max_cycles=2,
                                                max_probe_steps=2), runner=lambda *a: next(results))
    assert outcomes[0].failure_reason == 'worker_failed'
    assert outcomes[1].failure_reason is None
    assert outcomes[1].brief_path


@pytest.mark.parametrize('command', ['step', 'run'])
def test_cli_failure_is_nonzero_and_json_preserved(workspace, monkeypatch, command):
    import lemmata_kg.loop as loop
    monkeypatch.setattr(loop, 'run_agent_subprocess', lambda *a: AgentInvocationResult(7, '', 'bad', 0))
    result = CliRunner().invoke(app, [command, '--workspace', str(workspace), '--target', 'Q', '--json',
        '--max-wall-seconds', '20', '--cycle-timeout-seconds', '10', '--max-cluster-jobs', '0'])
    assert result.exit_code == 1, result.output
    payload = json.loads(result.stdout)
    assert (payload[0] if isinstance(payload, list) else payload)['worker_exit_code'] == 7


def test_remaining_run_deadline_reaches_worker_and_last_cycle(workspace):
    ticks = [0.0]
    def worker(argv, cwd, env, timeout):
        assert 0 < timeout <= 1
        ticks[0] += 2
        return ok()
    outcomes = run_research_loop(workspace, budget(target_id='Q', max_wall_seconds=1),
                                runner=worker, clock=lambda: ticks[0])
    assert outcomes[-1].stop_reason == 'max_wall_seconds'
    assert outcomes[-1].failure_reason == 'max_wall_seconds'


def test_worker_and_verifier_share_cycle_deadline(workspace):
    ticks = [0.0]
    timeouts = []
    def worker(argv, cwd, env, timeout):
        timeouts.append(timeout)
        ticks[0] += 7
        return ok()
    def reviewer(argv, cwd, env, timeout):
        timeouts.append(timeout)
        ticks[0] += 4
        return AgentInvocationResult(0, json.dumps(dict(verdict='verified', rationale='supported', missing_checks=[])), '', 0)
    results = run_research_loop(workspace, budget(target_id='A'), runner=worker,
                               verifier_runner=reviewer, clock=lambda: ticks[0])
    assert timeouts == [10, 3]
    assert results[-1].stop_reason == 'cycle_timeout'
    assert results[-1].verifier_verdict != 'verified'
    assert KnowledgeGraphEngine(workspace).get_node('A').status.value == 'proposed'


