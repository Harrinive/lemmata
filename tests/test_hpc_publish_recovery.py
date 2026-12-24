"""Actual process-death publication probes, using only synthetic temporary text files."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from lemmata_core.runs import ArtifactManifest
from lemmata_hpc import CommandResult, SrunxHpcAdapter

CHILD = r'''
import os, sys
from pathlib import Path
from lemmata_core.runs import ArtifactManifest
from lemmata_hpc import CommandResult, SrunxHpcAdapter
root = Path(sys.argv[1]).resolve()
assert root.name.startswith('test_') and 'pytest-' in str(root)
target = root / 'output'
def receive(argv, timeout):
    stage = Path(argv[-1])
    (stage/'a.json').write_text('new a')
    (stage/'b.json').write_text('new b')
    return CommandResult(returncode=0)
original = os.replace
def replace(src, dst):
    original(src, dst)
    if Path(dst) == target/'a.json':
        os._exit(73)
os.replace = replace
SrunxHpcAdapter(root, runner=receive).execute_selective_pull(ArtifactManifest(job_id='21', remote_dir='/scratch/21', local_target_dir=str(target)), cluster='alpha')
'''


def interrupted(tmp_path):
    target = tmp_path / 'output'
    target.mkdir()
    (target / 'a.json').write_text('old a')
    (target / 'b.json').write_text('old b')
    result = subprocess.run([sys.executable, '-c', CHILD, str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 73, result.stderr
    assert (target / 'a.json').read_text() == 'new a'
    assert (target / 'b.json').read_text() == 'old b'
    return target


def test_abrupt_publish_recovers_original_batch(tmp_path):
    target = interrupted(tmp_path)
    adapter = SrunxHpcAdapter(tmp_path, runner=lambda *a: pytest.fail('recovery must not transfer'))
    adapter.recover_selective_pull(target)
    assert [(target / name).read_text() for name in ['a.json', 'b.json']] == ['old a', 'old b']
    adapter.recover_selective_pull(target)


def test_human_edit_blocks_entire_recovery_before_any_restore(tmp_path):
    target = interrupted(tmp_path)
    (target / 'b.json').write_text('researcher edit')
    adapter = SrunxHpcAdapter(tmp_path, runner=lambda *a: pytest.fail('recovery must not transfer'))
    with pytest.raises(ValueError, match='changed|conflict'):
        adapter.recover_selective_pull(target)
    assert (target / 'a.json').read_text() == 'new a'
    assert (target / 'b.json').read_text() == 'researcher edit'


def test_successful_publication_control(tmp_path):
    def receive(argv, timeout):
        (Path(argv[-1]) / 'a.json').write_text('new a')
        return CommandResult(returncode=0)
    target = tmp_path / 'output'
    result = SrunxHpcAdapter(tmp_path, runner=receive).execute_selective_pull(ArtifactManifest(job_id='21', remote_dir='/scratch/21', local_target_dir=str(target)), cluster='alpha')
    assert result['ok'] and (target / 'a.json').read_text() == 'new a'


def test_accepted_pull_survives_death_before_scheduler_ack(tmp_path):
    from unittest.mock import patch

    from lemmata_cli.workbench_service import WorkbenchService
    target = tmp_path / 'output'
    research = tmp_path / '.research'
    research.mkdir()
    (research / 'cluster_jobs.json').write_text(json.dumps({'jobs': [{'cluster': 'alpha', 'job_id': '21', 'state': 'completed', 'artifact_manifest': {'job_id': '21', 'remote_dir': '/scratch/21', 'local_target_dir': str(target)}}]}))
    child = r'''
import os,sys
from pathlib import Path
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_hpc import CommandResult
import lemmata_hpc.adapter as adapter
import lemmata_cli.service_cluster as service
root=Path(sys.argv[1]).resolve()
assert root.name.startswith('test_') and 'pytest-' in str(root)
def receive(argv,timeout):
    (Path(argv[-1])/'a.json').write_text('accepted result')
    return CommandResult(returncode=0)
adapter.default_subprocess_runner=receive
def die(*args,**kwargs):
    os._exit(74)
service._write_json_safe=die
WorkbenchService(root).pull_completed_cluster_jobs()
'''
    result = subprocess.run([sys.executable, '-c', child, str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 74, result.stderr
    (target / 'a.json').write_text('human correction after interruption')
    with patch('lemmata_hpc.adapter.default_subprocess_runner', side_effect=AssertionError('accepted transfer must not repeat')):
        results = WorkbenchService(tmp_path).pull_completed_cluster_jobs()
    assert results['results'][0]['ok']
    assert (target / 'a.json').read_text() == 'human correction after interruption'
