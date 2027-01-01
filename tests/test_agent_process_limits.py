from __future__ import annotations

import json
import os
import signal
import subprocess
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
    child = "import time,pathlib; time.sleep(1.2); pathlib.Path('orphan').write_text('alive')"
    script = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print('started',flush=True); time.sleep(5)"
    result = run_agent_subprocess([sys.executable, '-c', script], workspace, timeout_s=0.6)
    assert result.exit_code == 124
    assert 'started' in result.stdout
    time.sleep(0.9)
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


ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('interrupt', [signal.SIGINT, signal.SIGTERM])
def test_supervisor_signal_reaps_owned_descendants(workspace, interrupt):
    descendant = "import time,pathlib; time.sleep(.4); pathlib.Path('orphan').write_text('alive'); time.sleep(10)"
    child = f"import os,sys,json,subprocess,time,pathlib; subprocess.Popen([sys.executable,'-c',{descendant!r}], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); pathlib.Path('group.json').write_text(json.dumps(dict(pid=os.getpid(),pgid=os.getpgrp()))); time.sleep(10)"
    supervisor = f"from pathlib import Path; import lemmata_core.agent_runner as m; assert Path(m.__file__).resolve().is_relative_to(Path({str(ROOT)!r})); m.run_agent_subprocess([{sys.executable!r},'-c',{child!r}],Path.cwd(),timeout_s=20)"
    proc = subprocess.Popen([sys.executable, '-c', supervisor], cwd=workspace,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    group = None
    try:
        deadline = time.monotonic() + 10
        while not (workspace/'group.json').exists() and time.monotonic() < deadline:
            time.sleep(.01)
        group = json.loads((workspace/'group.json').read_text())
        assert group['pid'] == group['pgid'] != os.getpgrp()
        assert os.getpgid(group['pid']) == group['pgid']
        proc.send_signal(interrupt)
        proc.wait(timeout=3)
        time.sleep(.6)
        assert not (workspace/'orphan').exists(), f'supervisor exited {proc.returncode}; owned group {group} continued work'
    finally:
        if group:
            try:
                assert os.getpgid(group['pid']) == group['pgid']
                os.killpg(group['pgid'], signal.SIGKILL)
            except ProcessLookupError:
                pass
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=3)


@pytest.mark.parametrize('timeout', [0.05, 5])
def test_supervisor_restores_existing_sigterm_handler(workspace, timeout):
    previous = signal.getsignal(signal.SIGTERM)
    def handler(signum, frame):
        raise AssertionError('Unexpected SIGTERM')
    signal.signal(signal.SIGTERM, handler)
    try:
        result = run_agent_subprocess([sys.executable, '-c', 'import time; time.sleep(.1)'],
                                      workspace, timeout_s=timeout)
        assert result.exit_code == (124 if timeout < .1 else 0)
        assert signal.getsignal(signal.SIGTERM) is handler
    finally:
        signal.signal(signal.SIGTERM, previous)


def test_timeout_leaves_independent_session_alive(workspace):
    child = "import time,pathlib; time.sleep(0.9); pathlib.Path('independent').write_text('done'); time.sleep(10)"
    script = f"import subprocess,sys,pathlib,time; p=subprocess.Popen([sys.executable,'-c',{child!r}], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); pathlib.Path('independent.pid').write_text(str(p.pid)); time.sleep(10)"
    independent = None
    try:
        result = run_agent_subprocess([sys.executable, '-c', script], workspace, timeout_s=0.6)
        independent = int((workspace / 'independent.pid').read_text())
        assert independent == os.getpgid(independent) != os.getpgrp()
        assert result.exit_code == 124
        deadline = time.monotonic() + 3.0
        while not (workspace / 'independent').exists() and time.monotonic() < deadline:
            time.sleep(.05)
        assert (workspace / 'independent').read_text() == 'done'
    finally:
        if independent is not None:
            with __import__('contextlib').suppress(ProcessLookupError):
                assert os.getpgid(independent) == independent
                os.killpg(independent, signal.SIGKILL)


@pytest.mark.skipif(os.name != 'posix', reason='POSIX process-group ownership')
def test_raising_sigterm_handler_propagates_after_reaping_group(workspace):
    descendant = "import time,pathlib; time.sleep(.4); pathlib.Path('orphan').write_text('alive'); time.sleep(10)"
    child = (
        f"import os,sys,json,subprocess,time,pathlib; "
        f"subprocess.Popen([sys.executable,'-c',{descendant!r}], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        f"pathlib.Path('group.json').write_text(json.dumps(dict(pid=os.getpid(),pgid=os.getpgrp()))); "
        f"time.sleep(10)"
    )
    supervisor = "\n".join([
        "import signal",
        "from pathlib import Path",
        "import lemmata_core.agent_runner as m",
        f"assert Path(m.__file__).resolve().is_relative_to(Path({str(ROOT)!r}))",
        "def _prev(s, f):",
        "    Path('chained.txt').write_text(str(s))",
        "    raise SystemExit(42)",
        "signal.signal(signal.SIGTERM, _prev)",
        f"m.run_agent_subprocess([{sys.executable!r}, '-c', {child!r}], Path.cwd(), timeout_s=20)",
    ])
    proc = subprocess.Popen(
        [sys.executable, '-c', supervisor],
        cwd=workspace,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    group = None
    try:
        deadline = time.monotonic() + 10
        while not (workspace / 'group.json').exists() and time.monotonic() < deadline:
            time.sleep(.01)
        group = json.loads((workspace / 'group.json').read_text())
        assert group['pid'] == group['pgid'] != os.getpgrp()
        proc.send_signal(signal.SIGTERM)
        _, stderr = proc.communicate(timeout=5)
        time.sleep(.5)
        assert (workspace / 'chained.txt').read_text() == str(signal.SIGTERM.value)
        assert proc.returncode == 42, f'expected chained SystemExit(42), got {proc.returncode}; stderr={stderr!r}'
        assert not (workspace / 'orphan').exists()
    finally:
        if group:
            with __import__('contextlib').suppress(ProcessLookupError, PermissionError):
                assert os.getpgid(group['pid']) == group['pgid']
                os.killpg(group['pgid'], signal.SIGKILL)
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=3)


@pytest.mark.skipif(os.name != 'posix', reason='POSIX process-group ownership')
def test_zombie_child_unwind_preserves_caller_exception(workspace, monkeypatch):
    import selectors

    real_selector = selectors.DefaultSelector

    class _ExplodingSelector:
        def __init__(self):
            self._inner = real_selector()

        def __enter__(self):
            self._inner.__enter__()
            return self

        def __exit__(self, *exc):
            return self._inner.__exit__(*exc)

        def register(self, fileobj, events, data=None):
            return self._inner.register(fileobj, events, data)

        def unregister(self, fileobj):
            return self._inner.unregister(fileobj)

        def get_map(self):
            return self._inner.get_map()

        def select(self, timeout=None):
            time.sleep(.15)
            raise RuntimeError('caller-selector-boom')

    monkeypatch.setattr(selectors, 'DefaultSelector', _ExplodingSelector)
    with pytest.raises(RuntimeError, match='caller-selector-boom'):
        run_agent_subprocess([sys.executable, '-c', 'pass'], workspace, timeout_s=5)
