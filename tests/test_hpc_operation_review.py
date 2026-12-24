"""Operational submission regressions with isolated manifests and scheduler stand-ins."""
import json
import tempfile
from pathlib import Path

import pytest
from lemmata_core.models import ClusterJobSpec
from lemmata_hpc import (
    CommandResult,
    SbatchIndeterminateError,
    SlurmMcpFallbackAdapter,
    SrunxHpcAdapter,
)
from test_hpc_submission_regressions import accepted


@pytest.fixture
def workspace(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    return tmp_path


def job_spec(**kwargs):
    return ClusterJobSpec(name='test', script_path='remote.sbatch', work_dir='/scratch/test',
                          artifact_manifest_path='manifest.json', **kwargs)


@pytest.mark.parametrize('backend', ['ssh', 'srunx', 'fallback'])
def test_manifest_invalid_then_corrected_accepts_once(workspace, backend):
    path = workspace / 'manifest.json'
    path.write_text('{}')
    calls = []
    preflights = []
    def run(argv, timeout, **kwargs):
        if backend == 'fallback':
            preflights.append(argv)
            return CommandResult(returncode=0)
        calls.append(argv)
        return CommandResult(returncode=0, stdout='21') if backend == 'srunx' else accepted(argv, timeout, **kwargs)
    def invoke(tool, payload):
        calls.append(payload)
        return {'job_id': '21'}
    cls = SlurmMcpFallbackAdapter if backend == 'fallback' else SrunxHpcAdapter
    options = {'mcp_invoker': invoke} if backend == 'fallback' else {'prefer_srunx_cli': backend == 'srunx'}
    adapter = cls(workspace, runner=run, profiles={}, **options)
    with pytest.raises(ValueError):
        adapter.submit(job_spec())
    assert not calls and not preflights
    path.write_text(json.dumps({'remote_dir': '/scratch/test', 'local_target_dir': 'outputs'}))
    assert adapter.submit(job_spec()).job_id == '21'
    assert adapter.submit(job_spec()).job_id == '21'
    assert len(calls) == 1


@pytest.mark.parametrize('outcome', ['accepted', 'lost-reply'])
def test_association_persisted_before_dispatch_survives_deleted_manifest(workspace, outcome):
    path = workspace / 'manifest.json'
    path.write_text(json.dumps({'remote_dir': '/scratch/test', 'local_target_dir': 'outputs'}))
    association_seen = []
    calls = []
    def run(argv, timeout, **kwargs):
        calls.append(argv)
        row = json.loads((workspace / '.research/cluster_submissions.json').read_text())['intents']['trial']
        association_seen.append(row.get('artifact_manifest'))
        path.unlink()
        return accepted(argv, timeout, **kwargs) if outcome == 'accepted' else CommandResult(returncode=255)
    adapter = SrunxHpcAdapter(workspace, runner=run, profiles={})
    if outcome == 'accepted':
        assert adapter.submit(job_spec(submission_id='trial')).job_id == '21'
    else:
        with pytest.raises(SbatchIndeterminateError):
            adapter.submit(job_spec(submission_id='trial'))
        adapter.runner = lambda argv, timeout, **kw: CommandResult(returncode=0, stdout='21|RUNNING|lemmata:trial\n')
        assert adapter.reconcile_submission('trial').job_id == '21'
    assert adapter.submit(job_spec(submission_id='trial')).job_id == '21'
    path.write_text('{}')
    assert adapter.submit(job_spec(submission_id='trial')).job_id == '21'
    assert len(calls) == 1
    assert association_seen[0]['remote_dir'] == '/scratch/test'
    row = json.loads((workspace / '.research/cluster_jobs.json').read_text())['jobs'][0]
    assert row['artifact_manifest']['remote_dir'] == '/scratch/test'
    assert row['artifact_manifest']['job_id'] == '21'


def test_implicit_replay_uses_snapshot_and_explicit_new_trial_can_change_it(workspace):
    path = workspace / 'manifest.json'
    path.write_text(json.dumps({'remote_dir': '/scratch/first', 'local_target_dir': 'outputs'}))
    calls = []
    def run(*args, **kwargs):
        calls.append(args)
        path.unlink()
        return accepted(*args, **kwargs)
    adapter = SrunxHpcAdapter(workspace, runner=run, profiles={})
    first = adapter.submit(job_spec())
    assert adapter.submit(job_spec()).submission_id == first.submission_id
    path.write_text(json.dumps({'remote_dir': '/scratch/second', 'local_target_dir': 'outputs'}))
    assert adapter.submit(job_spec()).submission_id == first.submission_id
    assert len(calls) == 1
    assert adapter.submit(job_spec(submission_id='deliberate-repeat')).submission_id == 'deliberate-repeat'
    assert len(calls) == 2


def test_legacy_manifest_intent_cannot_silently_duplicate(workspace):
    path = workspace / 'manifest.json'
    path.write_text(json.dumps({'remote_dir': '/scratch/test', 'local_target_dir': 'outputs'}))
    state_path = workspace / '.research/cluster_submissions.json'
    state_path.parent.mkdir()
    state_path.write_text(json.dumps({'intents': {'auto-legacy': {
        'fingerprint': 'legacy-manifest-bound-digest', 'spec': job_spec().model_dump(mode='json'),
        'state': 'running', 'job_id': '21', 'scope': None,
    }}}))
    calls = []
    def run(*args, **kwargs):
        calls.append(args)
        return accepted(*args, **kwargs)
    adapter = SrunxHpcAdapter(workspace, runner=run, profiles={})
    with pytest.raises(ValueError, match='auto-legacy.*21'):
        adapter.submit(job_spec())
    assert not calls


@pytest.mark.parametrize('observation', ['same-job', 'different-jobs', 'accounting-only'])
def test_queue_precedence_controls_capacity_leases_and_scheduled_pull(workspace, monkeypatch, observation):
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_core.admission import configure_admission
    from test_workbench_phase1 import _load_runtime_module
    (workspace / 'manifest.json').write_text(json.dumps({'remote_dir': '/scratch/test', 'local_target_dir': 'outputs'}))
    configure_admission(workspace, 'managed', 1)
    adapter = SrunxHpcAdapter(workspace, profiles={}, managed_scope='managed',
        runner=lambda *a, **kw: CommandResult(returncode=255))
    with pytest.raises(SbatchIndeterminateError):
        adapter.submit(job_spec(submission_id='trial'))
    def query(argv, timeout, **kw):
        if 'squeue' in argv[-1]:
            output = '' if observation == 'accounting-only' else '21|RUNNING|lemmata:trial\n'
        else:
            job_id = '22' if observation == 'different-jobs' else '21'
            output = f'{job_id}|COMPLETED|lemmata:trial\n'
        return CommandResult(returncode=0, stdout=output)
    adapter.runner = query
    if observation == 'different-jobs':
        with pytest.raises(SbatchIndeterminateError, match='multiple'):
            adapter.reconcile_submission('trial')
        assert not (workspace / '.research/cluster_jobs.json').exists()
    else:
        status = adapter.reconcile_submission('trial')
        expected = 'completed' if observation == 'accounting-only' else 'running'
        assert status.state.value == expected
        intent = adapter._submissions.load()['intents']['trial']
        assert intent['state'] == expected
        assert adapter._leases._load()[0]['active'] == (expected == 'running')
    calls = []
    monkeypatch.setattr('lemmata_cli.service_cluster.detect_configured_clusters', lambda root: [])
    runtime = _load_runtime_module()
    monkeypatch.setattr(runtime.plugin.rows, 'set', lambda *a, **kw: None)
    monkeypatch.setattr(runtime.plugin, 'ui_post', lambda *a, **kw: None)
    def poll(self, **kwargs):
        assert self.workspace.resolve() == workspace.resolve()
        return self.get_cluster_status()
    def pull(self, manifest, *, cluster, transfer_id):
        assert self.workspace_root.resolve() == workspace.resolve()
        calls.append((cluster, manifest.job_id))
        return {'ok': True}
    monkeypatch.setattr(WorkbenchService, 'poll_cluster_live', poll)
    monkeypatch.setattr(SrunxHpcAdapter, 'execute_selective_pull', pull)
    for _ in range(2):
        params = {'cwd': str(workspace)}
        assert workspace.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        assert runtime._resolve_workspace(params).resolve() == workspace.resolve()
        runtime.on_slurm_poll(params)
    assert calls == ([('slurm', '21')] if observation == 'accounting-only' else [])
    submissions = []
    def submit(*args, **kwargs):
        submissions.append(args)
        return accepted(*args, **kwargs)
    adapter.runner = submit
    if observation == 'accounting-only':
        assert adapter.submit(job_spec(submission_id='next')).job_id == '21'
        assert len(submissions) == 1
    else:
        with pytest.raises(ValueError, match='limit'):
            adapter.submit(job_spec(submission_id='next'))
        assert not submissions
