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
