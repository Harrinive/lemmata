"""Supervisor-to-worker admission scope; no real agents, SSH or scheduler calls."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from lemmata_core import LoopConfig
from lemmata_hpc import SrunxHpcAdapter
from lemmata_kg import run_research_loop, run_single_cycle
from test_execution_limits import budget, ok
from test_hpc_submission_regressions import accepted, spec

pytest_plugins = ["test_execution_limits"]

@pytest.mark.parametrize('backend', ['claude', 'codex'])
def test_supervisor_scope_reaches_worker_and_explicit_mcp_env(workspace, backend):
    captured = []
    def worker(argv, cwd, env, timeout):
        assert cwd == workspace
        scope = env['LEMMATA_MANAGED_ADMISSION_SCOPE']
        policy = json.loads((workspace / '.research/cluster_admission.json').read_text())
        assert policy['scopes'][scope]['max_cluster_jobs'] == 9
        if backend == 'claude':
            data = json.loads(Path(argv[argv.index('--mcp-config') + 1]).read_text())
            assert data['mcpServers']['lemmata']['env']['LEMMATA_MANAGED_ADMISSION_SCOPE'] == scope
        else:
            assert any('LEMMATA_MANAGED_ADMISSION_SCOPE' in arg and scope in arg for arg in argv)
        captured.append(scope)
        return ok()
    run_research_loop(workspace, budget(backend=backend, target_id='Q', mode='supervised', max_cycles=2, max_cluster_jobs=9), runner=worker)
    assert len(captured) == 2 and len(set(captured)) == 1


def test_local_only_no_job_estimate_still_runs_but_submit_is_blocked(workspace):
    def worker(argv, cwd, env, timeout):
        with patch.dict('os.environ', env, clear=True), pytest.raises(ValueError, match='estimate'):
            SrunxHpcAdapter(workspace, runner=accepted).submit(spec())
        return ok()
    outcome = run_single_cycle(workspace, budget(target_id='Q', max_cluster_jobs=None), runner=worker)
    assert outcome.worker_admitted and outcome.stop_reason is None


def test_supervisor_exit_keeps_remote_reservation(workspace):
    def worker(argv, cwd, env, timeout):
        with patch.dict('os.environ', env, clear=True):
            SrunxHpcAdapter(workspace, runner=accepted).submit(spec(time_limit='7-00:00:00'))
        return ok()
    run_single_cycle(workspace, budget(target_id='Q', max_cluster_jobs=1), runner=worker)
    intent = json.loads((workspace / '.research/cluster_submissions.json').read_text())['intents']['trial-1']
    assert intent['state'] == 'pending' and intent['scope']


def test_dry_run_creates_no_admission_policy(workspace):
    run_single_cycle(workspace, LoopConfig(target_id='Q', dry_run=True))
    assert not (workspace / '.research/cluster_admission.json').exists()
