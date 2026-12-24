"""Offline scheduler lifecycle regressions; every state file lives in tmp_path."""
import json
import subprocess
from pathlib import Path

import pytest
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_hpc import SrunxHpcAdapter


@pytest.fixture(autouse=True)
def isolated_profiles(monkeypatch):
    monkeypatch.setattr("lemmata_cli.service_cluster.detect_configured_clusters", lambda root: [])


def ledger(root, jobs):
    path = root / '.research' / 'cluster_jobs.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'jobs': jobs}))


def job(cluster, state='running', manifest=True):
    row = {'cluster': cluster, 'job_id': '21', 'state': state, 'claim_ids': ['C-1']}
    if manifest:
        row['artifact_manifest'] = {'job_id': '21', 'remote_dir': f'/scratch/{cluster}/21', 'local_target_dir': f'outputs/{cluster}'}
    return row


@pytest.mark.parametrize('terminal', ['', 'FAILED', 'CANCELLED', 'COMPLETED'])
def test_missing_queue_retained_until_accounting(tmp_path, monkeypatch, terminal):
    ledger(tmp_path, [job('alpha'), job('beta')])
    def remote(argv, **kwargs):
        cmd = argv[-1]
        cluster = argv[-2]
        out = '21|x|RUNNING|short|0:01\n' if 'squeue' in cmd and cluster == 'alpha' else ''
        if 'sacct' in cmd and cluster == 'beta' and terminal:
            out = f'21|x|{terminal}|short|0:01||0:0\n'
        return subprocess.CompletedProcess(argv, 0, out, '')
    monkeypatch.setattr(subprocess, 'run', remote)
    rows = WorkbenchService(tmp_path).poll_cluster_live()['jobs']
    by_cluster = {r['cluster']: r for r in rows}
    assert set(by_cluster) == {'alpha', 'beta'}
    assert by_cluster['alpha']['state'] == 'running'
    assert by_cluster['beta']['state'] == (terminal.lower() or 'unknown')
    assert by_cluster['beta']['artifact_manifest']['remote_dir'] == '/scratch/beta/21'


def test_completed_pull_retry_is_durable_and_job_specific(tmp_path, monkeypatch):
    ledger(tmp_path, [job('alpha'), job('beta', 'completed'), job('gamma', 'failed'), job('delta', 'cancelled')])
    calls = []
    def pull(self, manifest, *, cluster, transfer_id):
        assert self.workspace_root.resolve() == tmp_path.resolve()
        calls.append((cluster, manifest.job_id, manifest.remote_dir))
        return {'ok': len(calls) > 1, 'pulled_files': ['summary.json']}
    monkeypatch.setattr(SrunxHpcAdapter, 'execute_selective_pull', pull)
    WorkbenchService(tmp_path).pull_completed_cluster_jobs()
    WorkbenchService(tmp_path).pull_completed_cluster_jobs()
    WorkbenchService(tmp_path).pull_completed_cluster_jobs()
    assert calls == [('beta', '21', '/scratch/beta/21')] * 2
    rows = json.loads((tmp_path / '.research/cluster_jobs.json').read_text())['jobs']
    assert next(r for r in rows if r['cluster'] == 'beta')['pull_state'] == 'completed'


def test_queue_control_preserves_metadata(tmp_path, monkeypatch):
    ledger(tmp_path, [job('alpha')])
    monkeypatch.setattr(subprocess, 'run', lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, '21|x|RUNNING|p|0:01\n', ''))
    result = WorkbenchService(tmp_path).poll_cluster_live()
    assert result['jobs'][0]['state'] == 'running'
    assert result['jobs'][0]['claim_ids'] == ['C-1']


def test_malformed_manifest_does_not_block_valid_sibling(tmp_path, monkeypatch):
    malformed = job('broken', 'completed')
    malformed['artifact_manifest'].pop('remote_dir')
    ledger(tmp_path, [malformed, job('valid', 'completed')])
    calls = []
    def pull(self, manifest, *, cluster, **kwargs):
        calls.append(cluster)
        return {'ok': True}
    monkeypatch.setattr(SrunxHpcAdapter, 'execute_selective_pull', pull)
    WorkbenchService(tmp_path).pull_completed_cluster_jobs()
    assert calls == ['valid']
    rows = json.loads((tmp_path / '.research/cluster_jobs.json').read_text())['jobs']
    assert rows[0]['pull_state'] == 'pending' and rows[0]['pull_result']['error']


def test_actual_scheduler_callback_uses_cwd_and_never_repeats_accepted_pull(tmp_path, monkeypatch):
    import tempfile

    from test_workbench_phase1 import _load_runtime_module
    runtime = _load_runtime_module()
    ledger(tmp_path, [job('alpha', 'completed')])
    monkeypatch.setattr(runtime.plugin.rows, 'set', lambda *a, **k: None)
    monkeypatch.setattr(runtime.plugin, 'ui_post', lambda *a, **k: None)
    def poll(self, **kw):
        assert self.workspace.resolve() == tmp_path.resolve()
        return self.get_cluster_status()
    monkeypatch.setattr(WorkbenchService, 'poll_cluster_live', poll)
    calls = []
    def pull(self, manifest, *, cluster, transfer_id):
        assert self.workspace_root.resolve() == tmp_path.resolve()
        calls.append((cluster, manifest.job_id))
        return {'ok': True}
    monkeypatch.setattr(SrunxHpcAdapter, 'execute_selective_pull', pull)
    for _ in range(2):
        params = {'cwd': str(tmp_path)}
        assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        assert runtime._resolve_workspace(params).resolve() == tmp_path.resolve()
        runtime.on_slurm_poll(params)
    assert calls == [('alpha', '21')]
