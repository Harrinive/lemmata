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
