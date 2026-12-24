"""Temporary-home regressions for audit A1–A6; never invoke live installers."""
import tomllib
from pathlib import Path

import pytest

from lemmata_cli.client_config import _merge_codex_toml, register_mcp_client


def test_imports_are_local():
    import lemmata_cli.client_config as module
    assert Path(module.__file__).resolve().is_relative_to(Path(__file__).resolve().parents[1])


@pytest.mark.parametrize('suffix', [
    '\n[[skills.config]]\npath="keep"\nenabled=false\n',
    '\n["mcp_servers"."other"]\ncommand="keep"\n',
    '\n[preferences.display]\ntext="""hello\n[mcp_servers.lemmata]\nworld"""\n',
])
@pytest.mark.parametrize('header', ['[mcp_servers.lemmata]', '["mcp_servers"."lemmata"]'])
def test_codex_preserves_document(tmp_path, suffix, header):
    path = tmp_path / 'config.toml'
    original = '# keep comment\n' + header + '\ncommand="old"\n' + suffix
    path.write_text(original)
    before = tomllib.loads(original)
    _merge_codex_toml(path, command='new', project_dir=None, dry_run=True)
    assert path.read_text() == original
    _merge_codex_toml(path, command='new', project_dir=None, dry_run=False)
    after = tomllib.loads(path.read_text())
    before['mcp_servers']['lemmata'] = {'command': 'new', 'args': []}
    assert after == before
    assert '# keep comment' in path.read_text()
    written = path.read_bytes()
    assert _merge_codex_toml(path, command='new', project_dir=None, dry_run=False)[0] is False
    assert path.read_bytes() == written


def test_codex_malformed_no_write(tmp_path):
    path = tmp_path / 'config.toml'
    path.write_text('[broken')
    with pytest.raises(ValueError):
        _merge_codex_toml(path, command='new', project_dir=None, dry_run=False)
    assert path.read_text() == '[broken'


@pytest.mark.parametrize('client', ['antigravity', 'acpira'])
def test_unsupported_project_scope_no_write(tmp_path, client):
    home = tmp_path / 'home'
    result = register_mcp_client(client, scope='project', home_dir=home,
        project_dir=tmp_path / 'project', lemmata_root=tmp_path, which_fn=lambda _: None)
    assert result.status == 'error'
    assert 'scope' in result.detail.lower()
    assert not home.exists()


def test_explicit_global_binding(tmp_path):
    result = register_mcp_client('antigravity', scope='user', home_dir=tmp_path / 'home',
        project_dir=tmp_path / 'project', lemmata_root=tmp_path, which_fn=lambda _: None,
        antigravity_config_env='')
    assert result.status == 'configured'
    assert 'global' in result.detail.lower()


@pytest.mark.parametrize('field', ['conventions_file', 'knowledge_dir', 'claims_dir', 'events_log', 'backtracks_file', 'runs_dir', 'research_state_dir', 'trash_dir'])
@pytest.mark.parametrize('consumer', ['config', 'engine', 'browser', 'mcp', 'curator'])
def test_unsupported_runtime_layout_fails_before_writes(tmp_path, field, consumer):
    from lemmata_core.config import load_lemmata_config
    from lemmata_kg import KnowledgeGraphEngine
    from lemmata_kg.curator import run_stage_a
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_cli.mcp_schemas import _resolve_workspace
    path = tmp_path / 'lemmata.yaml'
    original = f'paths:\n  {field}: alternate\n'
    path.write_text(original)
    calls = {'config': lambda: load_lemmata_config(path),
        'engine': lambda: KnowledgeGraphEngine(tmp_path),
        'browser': lambda: WorkbenchService(tmp_path),
        'mcp': lambda: _resolve_workspace(None, tmp_path),
        'curator': lambda: run_stage_a(tmp_path)}
    with pytest.raises(ValueError, match=field):
        calls[consumer]()
    assert path.read_text() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ['lemmata.yaml']


def test_publication_layout_metadata_remains_supported(tmp_path):
    from lemmata_core.config import load_lemmata_config
    path = tmp_path / 'lemmata.yaml'
    path.write_text('paths:\n  paper_dir: manuscript\n  notebooks_dir: analysis\n  contracts_dir: checks\n')
    cfg = load_lemmata_config(path)
    assert cfg.paths.paper_dir == 'manuscript'
    from lemmata_cli.workbench_service import WorkbenchService
    WorkbenchService(tmp_path)


@pytest.mark.parametrize('contents,expected', [('{"plugins":', 'invalid'), ('[]', 'invalid'), ('{"plugins":{},"proposals":{}}', 'disabled'), ('{"proposals":{"lemmata":{}}}', 'pending'), ('{"plugins":{"lemmata":{"enabled":true}}}', 'active'), (None, 'absent')])
def test_activation_state_is_explicit(tmp_path, contents, expected):
    from lemmata_cli.logs import read_acpira_plugin_status
    if contents is not None:
        (tmp_path / 'plugins').mkdir()
        (tmp_path / 'plugins/state.json').write_text(contents)
    status = read_acpira_plugin_status(tmp_path)
    assert status['activation_status'] == expected
    assert status['state_present'] == (contents is not None)


@pytest.mark.parametrize('pid', ['live', None])
def test_expired_activity_is_not_completed(tmp_path, pid):
    import os
    from datetime import UTC, datetime, timedelta
    from lemmata_core import WorkActivity
    from lemmata_kg import record_activity, list_active_work
    now = datetime.now(UTC)
    record_activity(tmp_path, WorkActivity(id='test', kind='agent', source='loop', claim_ids=['example'],
        pid=os.getpid() if pid else None, state='running', started_at=now.isoformat(), updated_at=now.isoformat()))
    items = list_active_work(tmp_path, now=now + timedelta(days=7), reconcile_acpira=False)
    assert len(items) == 1
    assert items[0].state != 'done'
    if pid is None:
        assert 'unknown' in items[0].summary.lower()


def test_doctor_invalid_activation_warns(tmp_path, monkeypatch):
    from lemmata_cli import doctor
    (tmp_path / 'plugins/lemmata').mkdir(parents=True)
    (tmp_path / 'plugins/state.json').write_text('{')
    monkeypatch.setattr(doctor, '_validate_installed_workspace_bin', lambda _: None)
    checks = doctor.run_doctor(role='server', acpira_home=tmp_path,
        ssh_config_path=tmp_path / 'no-ssh', which_fn=lambda _: None)
    check = next(c for c in checks if c.category == 'plugins' and c.name == 'lemmata')
    assert check.status == 'warn'
    assert 'activation invalid' in check.detail


def test_explicit_activity_completion_remains_done(tmp_path):
    from datetime import UTC, datetime, timedelta
    from lemmata_core import WorkActivity
    from lemmata_kg import record_activity, list_active_work
    now = datetime.now(UTC)
    record_activity(tmp_path, WorkActivity(id='done', kind='agent', source='loop', state='done'))
    assert list_active_work(tmp_path, now=now + timedelta(days=7), reconcile_acpira=False) == []
    assert list_active_work(tmp_path, include_inactive=True, reconcile_acpira=False)[0].state == 'done'


def test_missing_pinned_extension_never_installs_unversioned(tmp_path):
    import httpx
    import subprocess
    from lemmata_cli.lifecycle import install_lemmata_vscode_extension
    root = Path(__file__).resolve().parents[1]
    (tmp_path / 'stack.yaml').write_text((root / 'stack.yaml').read_text())
    calls = []
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404, request=r))) as client:
        result = install_lemmata_vscode_extension(version='9.8.7', lemmata_root=tmp_path,
            which_fn=lambda name: '/fixture/code' if name == 'code' else None,
            runner=lambda cmd, cwd: (calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, '', '')), http_client=client)
    assert not result.ok
    assert not calls


def test_upgrade_reloads_manifest_before_integrations(tmp_path, monkeypatch):
    import json
    import shutil
    import subprocess
    from lemmata_cli import lifecycle
    root = Path(__file__).resolve().parents[1]
    bundled = tmp_path / '_bundled'
    shutil.copytree(root / 'plugins', bundled / 'plugins')
    manifest_path = bundled / 'stack.yaml'
    initial = (root / 'stack.yaml').read_text()
    manifest_path.write_text(initial)
    seen = []
    def run(cmd, cwd):
        if cmd == ['uv', 'tool', 'upgrade', 'lemmata']:
            manifest_path.write_text(initial.replace('0.4.0', '0.4.1'))
            plugin = bundled / 'plugins/lemmata/plugin.json'
            data = json.loads(plugin.read_text()); data['version'] = '0.4.1'
            plugin.write_text(json.dumps(data))
        return subprocess.CompletedProcess(cmd, 0, '', '')
    monkeypatch.setattr(lifecycle, '_default_runner', run)
    def install(**kwargs):
        seen.append(kwargs['version'])
        return lifecycle.VsixInstallResult(ok=True, source='fixture')
    monkeypatch.setattr(lifecycle, 'install_lemmata_vscode_extension', install)
    plan = lifecycle.run_lifecycle(mode='update', role='laptop', profile='full', apply=True,
        lemmata_root=bundled, home_dir=tmp_path / 'home', os_name='linux',
        which_fn=lambda name: '/fixture/' + name)
    assert all(a.ok for a in plan.actions)
    assert seen == ['0.4.1']
    assert any('0.4.1' in a.command for a in plan.actions if a.category == 'vscode')
