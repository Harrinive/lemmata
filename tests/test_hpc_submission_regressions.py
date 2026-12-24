"""Offline submission intent/admission behavior; all external runners are stubs."""
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from lemmata_core.models import ClusterJobSpec
from lemmata_hpc import (
    CommandResult,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SlurmMcpFallbackAdapter,
    SrunxHpcAdapter,
)


def spec(identity='trial-1', **kw):
    return ClusterJobSpec(name='test', script_path='remote.sbatch', work_dir='/scratch/test', submission_id=identity, **kw)


def accepted(argv, timeout, **kw):
    cmd = ' '.join(argv)
    token = re.search(r'__LEMMATA_SBATCH_BEGIN_(\w+)__', cmd).group(1)
    return CommandResult(returncode=0, stdout=f'__LEMMATA_SBATCH_BEGIN_{token}__\n21\n__LEMMATA_SBATCH_END_{token}__:0\n')


def test_successful_replay_and_explicit_repeat(tmp_path):
    calls = []
    def run(*args, **kw):
        calls.append(args)
        return accepted(*args, **kw)
    adapter = SrunxHpcAdapter(tmp_path, runner=run)
    assert adapter.submit(spec()).job_id == '21'
    assert SrunxHpcAdapter(tmp_path, runner=run).submit(spec()).job_id == '21'
    assert len(calls) == 1
    adapter.submit(spec('trial-2'))
    assert len(calls) == 2


@pytest.mark.parametrize('timeout', [False, True])
def test_ambiguous_submission_durable_before_request_and_no_repeat(tmp_path, timeout):
    calls = []
    def run(argv, timeout_s, **kw):
        calls.append(argv)
        data = json.loads((tmp_path / '.research/cluster_submissions.json').read_text())
        assert data['intents']['trial-1']['state'] == 'submitting'
        if timeout:
            raise subprocess.TimeoutExpired(argv, timeout_s)
        return CommandResult(returncode=255, stderr='connection lost')
    for _ in range(2):
        with pytest.raises(SbatchIndeterminateError, match='trial-1'):
            SrunxHpcAdapter(tmp_path, runner=run).submit(spec())
    assert len(calls) == 1


def test_changed_spec_rejected_before_io(tmp_path):
    adapter = SrunxHpcAdapter(tmp_path, runner=accepted)
    adapter.submit(spec())
    with pytest.raises(ValueError, match='different'):
        adapter.submit(spec(time_limit='7-00:00:00'))


def test_reconcile_from_accounting_after_restart(tmp_path):
    first = SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: CommandResult(returncode=255))
    with pytest.raises(SbatchIndeterminateError):
        first.submit(spec())
    seen = []
    def lookup(argv, timeout):
        seen.append(argv[-1])
        out = '21|COMPLETED|lemmata:trial-1\n' if 'sacct' in argv[-1] else ''
        return CommandResult(returncode=0, stdout=out)
    result = SrunxHpcAdapter(tmp_path, runner=lookup).reconcile_submission('trial-1')
    assert result.job_id == '21' and result.state.value == 'completed'
    assert any('sacct' in cmd for cmd in seen)


@pytest.mark.parametrize('limit', [None, 0])
def test_managed_missing_or_zero_budget_rejects(tmp_path, monkeypatch, limit):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', limit)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    calls = []
    with pytest.raises(ValueError, match='estimate|limit'):
        SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: calls.append(a)).submit(spec())
    assert not calls


def test_atomic_reservation_and_rejection_release(tmp_path, monkeypatch):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', 1)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    def run(argv, timeout, **kw):
        return CommandResult(returncode=255, stderr='lost reply')
    def submit(i):
        try:
            SrunxHpcAdapter(tmp_path, runner=run).submit(spec(f'trial-{i}'))
        except (ValueError, SbatchIndeterminateError) as exc:
            return type(exc).__name__
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert sorted(results) == ['SbatchIndeterminateError', 'ValueError']


def test_fallback_same_identity_never_invokes_twice(tmp_path):
    calls = []
    def invoke(tool, payload):
        calls.append(payload)
        return {'job_id': '21'}
    adapter = SlurmMcpFallbackAdapter(tmp_path, runner=lambda *a: CommandResult(returncode=0), mcp_invoker=invoke)
    adapter.submit(spec())
    adapter.submit(spec())
    assert len(calls) == 1
    assert calls[0]['comment'] == 'lemmata:trial-1'


def test_rejection_control(tmp_path):
    adapter = SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: CommandResult(returncode=1, stderr='sbatch: error: invalid partition'))
    with pytest.raises(SbatchRejectedError):
        adapter.submit(spec())


def test_known_rejection_releases_reservation_but_old_identity_stays_failed(tmp_path, monkeypatch):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', 1)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    reject = SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: CommandResult(returncode=1, stderr='sbatch: error: bad partition'))
    with pytest.raises(SbatchRejectedError):
        reject.submit(spec())
    good = SrunxHpcAdapter(tmp_path, runner=accepted)
    with pytest.raises(SbatchRejectedError):
        good.submit(spec())
    assert good.submit(spec('new-attempt', time_limit='7-00:00:00')).job_id == '21'


def test_fallback_timeout_is_durable_and_unsupported_limits_fail_before_io(tmp_path):
    calls = []
    def invoke(tool, payload):
        calls.append(payload)
        raise subprocess.TimeoutExpired(tool, 30)
    adapter = SlurmMcpFallbackAdapter(tmp_path, runner=lambda *a: CommandResult(returncode=0), mcp_invoker=invoke)
    for _ in range(2):
        with pytest.raises(SbatchIndeterminateError):
            adapter.submit(spec())
    assert len(calls) == 1
    with pytest.raises(ValueError, match='supports'):
        adapter.submit(spec('unsupported', nodes=2))
    assert len(calls) == 1


def test_changed_script_bytes_reject_same_identity(tmp_path):
    script = tmp_path / 'remote.sbatch'
    script.write_text('#!/bin/bash\n#SBATCH --job-name=test\n#SBATCH --mem=1G\n#SBATCH --time=1:00\necho one\n')
    adapter = SrunxHpcAdapter(tmp_path, runner=accepted)
    adapter.submit(spec())
    script.write_text(script.read_text().replace('one', 'two'))
    with pytest.raises(ValueError, match='different'):
        adapter.submit(spec())


def test_job_manifest_attached_at_submission(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({'remote_dir': '/scratch/21', 'local_target_dir': 'outputs'}))
    adapter = SrunxHpcAdapter(tmp_path, runner=accepted)
    adapter.submit(spec(artifact_manifest_path='manifest.json'))
    row = json.loads((tmp_path / '.research/cluster_jobs.json').read_text())['jobs'][0]
    assert row['artifact_manifest']['job_id'] == '21'


def test_unknown_accounting_does_not_release_or_resubmit(tmp_path, monkeypatch):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', 1)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    adapter = SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: CommandResult(returncode=255))
    with pytest.raises(SbatchIndeterminateError):
        adapter.submit(spec())
    adapter.runner = lambda *a, **k: CommandResult(returncode=0)
    assert adapter.reconcile_submission('trial-1') is None
    with pytest.raises(ValueError, match='limit'):
        adapter.submit(spec('new-attempt'))


def test_srunx_cli_transport_nonzero_is_unknown(tmp_path):
    adapter = SrunxHpcAdapter(tmp_path, prefer_srunx_cli=True, runner=lambda *a, **k: CommandResult(returncode=255, stderr='connection reset'))
    with pytest.raises(SbatchIndeterminateError):
        adapter.submit(spec())
    assert json.loads((tmp_path / '.research/cluster_submissions.json').read_text())['intents']['trial-1']['state'] == 'unknown'


def test_registered_mcp_timeout_replay_and_local_status_expose_intent(tmp_path, monkeypatch):
    import tempfile

    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    (tmp_path / 'srunx.toml').write_text('[cluster]\nname="alpha"\nssh_alias="alpha"\n')
    (tmp_path / 'run.sbatch').write_text('#!/bin/bash\n#SBATCH --job-name=test\n#SBATCH --mem=1G\n#SBATCH --time=1:00\necho test\n')
    calls = []
    def run(argv, timeout, **kw):
        calls.append(argv)
        raise subprocess.TimeoutExpired(argv, timeout)
    monkeypatch.setattr('lemmata_hpc.adapter.default_subprocess_runner', run)
    tool = build_workbench_mcp_server(tmp_path)._tool_manager._tools['cluster_jobs'].fn
    for _ in range(2):
        result = tool(action='submit', cluster='alpha', script_path='run.sbatch', remote_work_dir='/scratch/test', submission_id='mcp-trial', workspace=str(tmp_path))
        assert result['error_type'] == 'SbatchIndeterminateError'
        assert 'mcp-trial' in result['error']
    assert len(calls) == 1
    result = tool(action='status', workspace=str(tmp_path))
    assert result['submissions']['mcp-trial']['state'] == 'unknown'


def test_legacy_tracked_job_occupies_admission_capacity(tmp_path, monkeypatch):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', 1)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    (tmp_path / '.research/cluster_jobs.json').write_text(json.dumps({'jobs': [{'cluster': 'alpha', 'job_id': '9', 'state': 'unknown'}]}))
    calls = []
    with pytest.raises(ValueError, match='limit'):
        SrunxHpcAdapter(tmp_path, runner=lambda *a, **k: calls.append(a)).submit(spec())
    assert not calls


def test_matching_intent_and_job_projection_count_once(tmp_path, monkeypatch):
    from lemmata_core.admission import configure_admission
    configure_admission(tmp_path, 'managed', 2)
    monkeypatch.setenv('LEMMATA_MANAGED_ADMISSION_SCOPE', 'managed')
    adapter = SrunxHpcAdapter(tmp_path, runner=accepted)
    adapter.submit(spec())
    assert adapter.submit(spec('second-trial')).job_id == '21'
