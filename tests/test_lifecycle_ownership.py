"""Wheel update ownership and process handoff using disposable installer stand-ins."""
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

import pytest
from lemmata_cli import lifecycle


def owned_install(tmp_path, monkeypatch):
    assert tmp_path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    prefix = tmp_path / 'tools/lemmata'
    venv.EnvBuilder(with_pip=False).create(prefix)
    package = next((prefix / 'lib').glob('python*/site-packages')) / 'lemmata_cli'
    bundled = package / '_bundled'
    bundled.mkdir(parents=True)
    (package / '__init__.py').write_text('')
    (package / 'lifecycle.py').write_text("raise RuntimeError('old implementation')\n")
    (bundled / 'stack.yaml').write_text('lemmata_version: 0.4.0\n')
    (prefix / 'uv-receipt.toml').write_text('[tool]\nrequirements = [{name = "lemmata"}]\nentrypoints = [{name="lemmata", install-path="fixture"}]\n')
    monkeypatch.setattr(sys, 'prefix', str(prefix))
    monkeypatch.setattr(lifecycle, '__file__', str(package / 'lifecycle.py'))
    return prefix, bundled


@pytest.mark.parametrize('ownership', ['absent', 'malformed', 'other-tool', 'other-env'])
def test_unknown_owner_refuses_all_update_actions(tmp_path, monkeypatch, ownership):
    prefix, bundled = owned_install(tmp_path, monkeypatch)
    receipt = prefix / 'uv-receipt.toml'
    if ownership == 'absent':
        receipt.unlink()
    elif ownership == 'malformed':
        receipt.write_text('[broken')
    elif ownership == 'other-tool':
        receipt.write_text('[tool]\nrequirements=[{name="other"}]\n')
    calls = []
    def run(cmd, cwd):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, str(tmp_path / ('elsewhere' if ownership == 'other-env' else 'tools')), '')
    plan = lifecycle.run_lifecycle(mode='update', profile='vscode', apply=True,
        lemmata_root=bundled, home_dir=tmp_path / 'home', runner=run, which_fn=lambda _: 'uv')
    assert not any(cmd[1:3] == ['tool', 'upgrade'] for cmd in calls)
    assert len(plan.actions) == 1 and not plan.actions[0].ok
    assert 'ownership' in plan.actions[0].output.lower()
    assert all(cmd[1:] == ['tool', 'dir'] for cmd in calls)


@pytest.mark.parametrize('handoff', ['success', 'nonzero', 'invalid-json'])
def test_upgrade_runs_new_implementation_in_owned_interpreter(tmp_path, monkeypatch, handoff):
    prefix, bundled = owned_install(tmp_path, monkeypatch)
    calls = []
    fresh_plan = lifecycle.LifecyclePlan(mode='update', role='laptop', profile='vscode', os_name='linux',
        install_source='wheel', applied=True, actions=[lifecycle.PlannedAction(step='new implementation',
        category='vscode', command=['fixture', '0.4.1'], executed=True)])
    fresh_code = (
        'import os\nfrom pathlib import Path\n'
        'class Plan:\n'
        f' def model_dump_json(self): return {fresh_plan.model_dump_json()!r}\n'
        'def run_lifecycle(**kwargs):\n'
        f' assert os.getpid() != {__import__("os").getpid()}\n'
        ' assert kwargs["_workspace_updated"] is True\n'
        ' assert (kwargs["role"], kwargs["profile"], kwargs["client"], kwargs["client_scope"], kwargs["include_optional"]) == ("auto", "vscode", "codex", "project", True)\n'
        f' assert kwargs["project_dir"] == Path({str(tmp_path / "project")!r})\n'
        f' assert kwargs["home_dir"] == Path({str(tmp_path / "home")!r})\n'
        f' assert kwargs["acpira_home"] == Path({str(tmp_path / "acpira")!r})\n'
        f' assert kwargs["local_bin"] == Path({str(tmp_path / "bin")!r})\n'
        f' assert kwargs["lemmata_root"] == Path({str(bundled)!r})\n'
        f' Path({str(tmp_path / "new-code-ran")!r}).write_text("0.4.1")\n'
        ' return Plan()\n'
    )
    def run(cmd, cwd):
        calls.append(cmd)
        if cmd[1:] == ['tool', 'dir']:
            return subprocess.CompletedProcess(cmd, 0, str(prefix.parent), '')
        if cmd[1:] == ['tool', 'upgrade', 'lemmata']:
            (bundled / 'stack.yaml').write_text('lemmata_version: 0.4.1\n')
            (bundled.parent / 'lifecycle.py').write_text(fresh_code)
            return subprocess.CompletedProcess(cmd, 0, '', '')
        assert Path(cmd[0]).parent == prefix / 'bin'
        assert cwd == bundled
        if handoff == 'nonzero':
            return subprocess.CompletedProcess(cmd, 1, '', 'new code failed')
        if handoff == 'invalid-json':
            return subprocess.CompletedProcess(cmd, 0, 'invalid', '')
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    monkeypatch.setattr(lifecycle, 'install_lemmata_vscode_extension', lambda **kw: pytest.fail('old integration code ran'))
    plan = lifecycle.run_lifecycle(mode='update', profile='vscode', apply=True, os_name='linux',
        role='auto', client='codex', client_scope='project', project_dir=tmp_path / 'project',
        acpira_home=tmp_path / 'acpira', local_bin=tmp_path / 'bin', include_optional=True,
        lemmata_root=bundled, home_dir=tmp_path / 'home', runner=run, which_fn=lambda _: 'uv')
    assert sum(cmd[1:] == ['tool', 'upgrade', 'lemmata'] for cmd in calls) == 1
    if handoff == 'success':
        assert (tmp_path / 'new-code-ran').read_text() == '0.4.1'
        assert all(a.ok for a in plan.actions)
        assert any('0.4.1' in a.command for a in plan.actions)
    else:
        assert not (tmp_path / 'new-code-ran').exists()
        assert not plan.actions[-1].ok
        assert plan.actions[-1].category == 'integration_handoff'
