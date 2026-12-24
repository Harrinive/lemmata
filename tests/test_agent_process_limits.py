"""Frozen AG02/05/07 behavior, exclusively disposable local workspaces/processes."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest
from lemmata_core.agent_runner import run_agent_subprocess


@pytest.fixture
def workspace(tmp_path):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    return tmp_path


@pytest.mark.skipif(os.name != 'posix', reason='POSIX process-group ownership')
def test_timeout_kills_ordinary_descendant(workspace):
    child = "import time,pathlib; time.sleep(.6); pathlib.Path('orphan').write_text('alive')"
    script = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print('started',flush=True); time.sleep(3)"
    result = run_agent_subprocess([sys.executable, '-c', script], workspace, timeout_s=.15)
    assert result.exit_code == 124
    assert 'started' in result.stdout
    time.sleep(.7)
    assert not (workspace / 'orphan').exists()


def test_capture_bounded_tails_preserve_final_verdict(workspace):
    verdict = json.dumps(dict(verdict='verified', rationale='supported', missing_checks=[]))
    script = f"import sys; print('x'*2_000_000); print({verdict!r}); sys.stderr.write('y'*2_000_000)"
    result = run_agent_subprocess([sys.executable, '-c', script], workspace, timeout_s=10)
    assert result.exit_code == 0
    assert len(result.stdout.encode()) <= 262144
    assert len(result.stderr.encode()) <= 262144
    assert result.stdout_truncated and result.stderr_truncated
    assert verdict in result.stdout


def test_successful_process_control(workspace):
    result = run_agent_subprocess([sys.executable, '-c', "print('normal')"], workspace, timeout_s=10)
    assert result.exit_code == 0
    assert result.stdout == 'normal\n'
