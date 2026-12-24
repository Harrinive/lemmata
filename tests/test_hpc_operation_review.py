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
