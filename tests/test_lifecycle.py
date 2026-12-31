"""Offline unit tests for Milestone 4 unified packaging & lifecycle (`stack.yaml`, `lemmata setup`/`status`/`update`)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import httpx
import pytest
import yaml
from lemmata_cli import (
    app,
    build_status_report,
    detect_installed_clients,
    install_lemmata_vscode_extension,
    is_bundled_wheel_install,
    load_stack_manifest,
    register_mcp_client,
    register_mcp_clients,
    run_lifecycle,
)
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = CliRunner()


@pytest.mark.unit
def test_stack_yaml_is_valid_vscode_only_and_secret_free() -> None:
    stack_path = REPO_ROOT / "stack.yaml"
    raw = stack_path.read_text(encoding="utf-8")
    assert "/Users/" not in raw
    assert ".edu" not in raw.lower()
    assert "scientific-data-viewer" not in raw.lower()

    manifest = load_stack_manifest(stack_path)
    assert manifest.schema_version == 1
    assert manifest.shell.repo == "hotic/acpira"
    assert "hotic/acpira#19" in manifest.shell.tracked_issues

    ext_ids = {e.id for e in manifest.vscode_extensions}
    assert {
        "hotic.acpira",
        "h5web.vscode-h5web",
        "marimo-team.vscode-marimo",
        "james-yu.latex-workshop",
        "mblode.zotero",
    } == ext_ids

    tool_map = {t.name: t for t in manifest.uv_tools}
    assert tool_map["srunx"].optional is False
    assert tool_map["sillon"].optional is False
    assert tool_map["marimo"].optional is False
    assert tool_map["calkit"].optional is True
    assert manifest.acpira_plugins.active == ["lemmata"]
    assert "lemmata-mcp" in manifest.workspace_executables


@pytest.mark.unit
def test_lemmata_status_combines_local_health_upstream_alerts_and_tracked_issues(tmp_path: Path) -> None:
    fake_status = tmp_path / "status.json"
    fake_status.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-19T12:00:00Z",
                "summary": {"healthy": 30, "update_available": 1, "stale": 1},
                "results": [
                    {
                        "repo": "hotic/acpira",
                        "capability": "shell",
                        "role": "backbone",
                        "health": "update_available",
                        "alerts": ["New release v2.2.3 available (pinned v2.2.2)"],
                    },
                    {
                        "repo": "balerat/sillon",
                        "capability": "sim_store",
                        "role": "primary",
                        "health": "healthy",
                        "alerts": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    report = build_status_report(
        acpira_home=tmp_path / ".acpira",
        ssh_config_path=tmp_path / "ssh_config",
        zotero_db_path=tmp_path / "missing.sqlite",
        vscode_extensions_dir=tmp_path / "vscode_ext",
        upstream_status_path=fake_status,
    )
    assert report.lemmata_version == "0.7.1"
    assert len(report.upstream_alerts) == 1
    assert report.upstream_alerts[0].repo == "hotic/acpira"
    assert report.upstream_alerts[0].swap_playbook == "upstream/swap-playbooks/shell-acpira-to-deepseek-harness.md"
    assert any(i.repo == "hotic/acpira" and i.number == 19 for i in report.tracked_issues)

    # CLI smoke test (`lemmata status --json`)
    cli_res = RUNNER.invoke(app, ["status", "--json"])
    assert cli_res.exit_code == 0, cli_res.output
    parsed = json.loads(cli_res.output)
    assert parsed["lemmata_version"] == "0.7.1"


def _make_isolated_lemmata_root(tmp_path: Path) -> Path:
    root = tmp_path / "harness"
    root.mkdir()
    shutil.copy2(REPO_ROOT / "stack.yaml", root / "stack.yaml")
    shutil.copytree(REPO_ROOT / "plugins", root / "plugins")
    venv_bin = root / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    for exe in ("python", "python3", "lemmata", "lemmata-mcp"):
        p = venv_bin / exe
        p.write_text("#!/bin/sh\n", encoding="utf-8")
        p.chmod(0o755)
    (root / ".venv" / "lib" / "python3.12" / "site-packages").mkdir(parents=True)
    return root


@pytest.mark.unit
def test_lemmata_update_dry_run_default_and_apply_with_mock_runner(tmp_path: Path) -> None:
    lemmata_root = _make_isolated_lemmata_root(tmp_path)
    calls: list[list[str]] = []

    def _fake_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    # 1. Dry-run preview executes NOTHING
    preview = run_lifecycle(
        mode="update",
        role="laptop",
        os_name="linux",
        apply=False,
        lemmata_root=lemmata_root,
        acpira_home=tmp_path / ".acpira",
        local_bin=tmp_path / "bin",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv", "npm", "acpira", "code"} else None,
        runner=_fake_runner,
    )
    assert preview.applied is False
    assert calls == []
    assert any(a.category == "vscode" and "--force" in a.command for a in preview.actions)
    assert any(a.category == "plugin" and "--prune" in a.command for a in preview.actions)
    # Optional calkit skipped by default when not installed
    assert not any("calkit-python" in " ".join(a.command) for a in preview.actions)

    # 2. Apply executes cleanly in isolated lemmata_root (never mutating live repo .venv!)
    (tmp_path / ".acpira" / "plugins" / "phys-kg").mkdir(parents=True)
    applied = run_lifecycle(
        mode="update",
        role="laptop",
        os_name="linux",
        apply=True,
        lemmata_root=lemmata_root,
        acpira_home=tmp_path / ".acpira",
        local_bin=tmp_path / "bin",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv", "npm", "acpira", "code"} else None,
        runner=_fake_runner,
    )
    assert applied.applied is True
    assert all(a.executed and a.ok for a in applied.actions)
    assert not (tmp_path / ".acpira" / "plugins" / "phys-kg").exists()
    assert (tmp_path / ".acpira" / "plugins" / "lemmata" / "plugin.json").is_file()
    assert (lemmata_root / ".venv" / "lib" / "python3.12" / "site-packages" / "sitecustomize.py").is_file()
    assert (tmp_path / "bin" / "lemmata").is_symlink()
    assert (tmp_path / "bin" / "lemmata-mcp").is_symlink()

    # 3. Missing npm on apply=True must surface a visible failure rather than silently skipping
    missing_npm = run_lifecycle(
        mode="setup",
        role="server",
        os_name="linux",
        apply=True,
        lemmata_root=lemmata_root,
        acpira_home=tmp_path / ".acpira2",
        local_bin=tmp_path / "bin2",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv"} else None,
        runner=_fake_runner,
    )
    npm_actions = [a for a in missing_npm.actions if a.category == "acp_adapters"]
    assert len(npm_actions) == 1
    assert npm_actions[0].ok is False
    assert "npm" in npm_actions[0].output.lower()


@pytest.mark.unit
def test_lemmata_setup_server_role_skips_vscode_and_gui_apps(tmp_path: Path) -> None:
    plan = run_lifecycle(
        mode="setup",
        role="server",
        os_name="linux",
        apply=False,
        acpira_home=tmp_path / ".acpira",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv", "npm"} else None,
    )
    assert plan.role == "server"
    assert plan.os_name == "linux"
    assert not any(a.category == "vscode" for a in plan.actions)
    assert any(a.category == "workspace" for a in plan.actions)
    assert any(a.category == "uv_tool" and "srunx[mcp]" in a.command for a in plan.actions)
    assert any(a.category == "acp_adapters" for a in plan.actions)
    assert any(a.category == "plugin" for a in plan.actions)

    # CLI dry-run smoke tests
    res_up = RUNNER.invoke(app, ["update"])
    assert res_up.exit_code == 0, res_up.output
    assert "DRY-RUN PREVIEW" in res_up.output

    res_setup = RUNNER.invoke(app, ["setup", "--role", "server", "--dry-run"])
    assert res_setup.exit_code == 0, res_setup.output
    assert "role=server" in res_setup.output

    # Invalid --role typos fail fast instead of silently defaulting to laptop
    bad_role = RUNNER.invoke(app, ["setup", "--role", "servr", "--dry-run"])
    assert bad_role.exit_code != 0


@pytest.mark.unit
def test_lemmata_update_apply_exits_nonzero_on_failed_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_cli import main as cli_main
    from lemmata_cli.lifecycle import LifecyclePlan, PlannedAction

    def _failing_plan(**_kwargs: object) -> LifecyclePlan:
        return LifecyclePlan(
            mode="update",
            role="laptop",
            os_name="darwin",
            applied=True,
            actions=[
                PlannedAction(
                    step="Install ACP adapters",
                    category="acp_adapters",
                    command=["npm", "install", "-g", "pkg"],
                    executed=True,
                    ok=False,
                    output="[red]EACCES[/red] permission denied",
                )
            ],
        )

    monkeypatch.setattr(cli_main, "run_lifecycle", _failing_plan)
    res = RUNNER.invoke(app, ["update", "--apply"])
    assert res.exit_code == 1
    assert "FAILED" in res.output


def _make_fake_bundled_wheel_root(tmp_path: Path) -> Path:
    root = tmp_path / "site-packages" / "lemmata_cli" / "_bundled"
    root.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "stack.yaml", root / "stack.yaml")
    shutil.copytree(REPO_ROOT / "plugins", root / "plugins")
    return root


@pytest.mark.unit
def test_wheel_install_setup_skips_repo_uv_sync_and_supports_profiles(tmp_path: Path) -> None:
    wheel_root = _make_fake_bundled_wheel_root(tmp_path)
    assert is_bundled_wheel_install(wheel_root) is True

    # Core profile on a wheel install plans zero repo-local uv sync / npm / vscode / plugin steps
    core_plan = run_lifecycle(
        mode="setup",
        role="laptop",
        profile="core",
        os_name="darwin",
        apply=False,
        lemmata_root=wheel_root,
        home_dir=tmp_path / "home",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv"} else None,
    )
    assert core_plan.install_source == "wheel"
    assert core_plan.profile == "core"
    assert core_plan.actions == []

    # A wheel layout alone does not establish update ownership.
    upd_plan = run_lifecycle(
        mode="update",
        role="laptop",
        profile="core",
        os_name="darwin",
        apply=False,
        lemmata_root=wheel_root,
        home_dir=tmp_path / "home",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv"} else None,
    )
    assert len(upd_plan.actions) == 1
    assert not upd_plan.actions[0].ok
    assert not upd_plan.actions[0].command
    assert "ownership" in upd_plan.actions[0].output

    # VS Code profile includes Lemmata VSIX + companion extensions and excludes npm/plugins
    vscode_plan = run_lifecycle(
        mode="setup",
        role="laptop",
        profile="vscode",
        os_name="linux",
        apply=False,
        lemmata_root=wheel_root,
        home_dir=tmp_path / "home",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"code"} else None,
    )
    assert all(a.category == "vscode" for a in vscode_plan.actions)
    assert any(a.command[:2] == ["lemmata", "install-vscode-extension"] for a in vscode_plan.actions)
    assert any("trust" in s.lower() for s in vscode_plan.human_next_steps)

    # Acpira profile excludes VS Code extensions and includes plugin confirmation next step
    acpira_plan = run_lifecycle(
        mode="setup",
        role="laptop",
        profile="acpira",
        os_name="linux",
        apply=False,
        lemmata_root=wheel_root,
        home_dir=tmp_path / "home",
        which_fn=lambda name: f"/usr/bin/{name}" if name in {"uv", "npm", "acpira"} else None,
    )
    assert not any(a.category == "vscode" for a in acpira_plan.actions)
    assert any(a.category == "plugin" for a in acpira_plan.actions)
    assert any("acpira" in s.lower() for s in acpira_plan.human_next_steps)

    # Invalid profile fails cleanly in CLI
    bad_prof = RUNNER.invoke(app, ["setup", "--profile", "invalid", "--dry-run"])
    assert bad_prof.exit_code != 0


@pytest.mark.unit
def test_install_lemmata_vscode_extension_resolution_and_sha256_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    wheel_root = _make_fake_bundled_wheel_root(tmp_path)
    tool_python = tmp_path / "uv tools/lemmata/bin/python"
    tool_python.parent.mkdir(parents=True)
    tool_python.symlink_to(sys.executable)
    monkeypatch.setattr(sys, "executable", str(tool_python))
    marker = tmp_path / "home/.local/share/lemmata/vscode-python"
    calls: list[list[str]] = []

    def _ok_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="Extension installed", stderr="")

    # 1. Missing VS Code CLI returns clean error
    missing = install_lemmata_vscode_extension(
        lemmata_root=wheel_root,
        os_name="linux",
        which_fn=lambda _name: None,
        runner=_ok_runner,
    )
    assert missing.ok is False
    assert missing.source == "missing-vscode"
    assert not marker.exists()

    # 2. Explicit local .vsix file
    vsix_file = tmp_path / "lemmata-0.4.0.vsix"
    vsix_file.write_bytes(b"PK\x03\x04fake-vsix-bytes")
    explicit = install_lemmata_vscode_extension(
        vsix_path=vsix_file,
        lemmata_root=wheel_root,
        os_name="linux",
        which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
        runner=_ok_runner,
    )
    assert explicit.ok is True
    assert explicit.source == "explicit-vsix"
    assert marker.read_text().strip() == str(tool_python)
    assert not (marker.parent / "vscode-venv").exists()
    assert calls[-1] == ["/usr/bin/code", "--install-extension", str(vsix_file.resolve())]

    # 3. GitHub Release download with matching SHA256SUMS
    payload = b"PK\x03\x04release-vsix-payload"
    good_sha = hashlib.sha256(payload).hexdigest()

    def _release_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("lemmata-0.4.0.vsix"):
            return httpx.Response(200, content=payload)
        if req.url.path.endswith("SHA256SUMS"):
            return httpx.Response(200, text=f"{good_sha}  lemmata-0.4.0.vsix\n")
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(_release_handler)) as client:
        rel_ok = install_lemmata_vscode_extension(
            version="0.4.0",
            lemmata_root=wheel_root,
            os_name="linux",
            which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
            runner=_ok_runner,
            http_client=client,
        )
    assert rel_ok.ok is True
    assert rel_ok.source == "github-release"

    # 4. GitHub Release download with mismatched SHA256SUMS fails closed
    def _tampered_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("lemmata-0.4.0.vsix"):
            return httpx.Response(200, content=payload)
        if req.url.path.endswith("SHA256SUMS"):
            return httpx.Response(200, text=f"{'0' * 64}  lemmata-0.4.0.vsix\n")
        return httpx.Response(404)

    calls_before = len(calls)
    with httpx.Client(transport=httpx.MockTransport(_tampered_handler)) as client:
        rel_bad = install_lemmata_vscode_extension(
            version="0.4.0",
            lemmata_root=wheel_root,
            os_name="linux",
            which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
            runner=_ok_runner,
            http_client=client,
        )
    assert rel_bad.ok is False
    assert "sha256 mismatch" in rel_bad.detail.lower()
    assert len(calls) == calls_before


@pytest.mark.unit
def test_mcp_client_auto_registration_preserves_existing_configs(tmp_path: Path) -> None:
    home = tmp_path / "home"
    proj = tmp_path / "physics_proj"
    proj.mkdir(parents=True)
    fake_bin = tmp_path / "venv" / "bin"
    fake_bin.mkdir(parents=True)
    mcp_exe = fake_bin / "lemmata-mcp"
    mcp_exe.write_text("#!/bin/sh\n", encoding="utf-8")
    mcp_exe.chmod(0o755)

    # Seed pre-existing configs to verify non-destructive merging
    (home / ".gemini" / "config").mkdir(parents=True)
    (home / ".gemini" / "config" / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"other": {"command": "other-mcp", "args": []}}}),
        encoding="utf-8",
    )
    (home / ".cursor").mkdir(parents=True)
    (home / ".cursor" / "mcp.json").write_text(
        json.dumps({"mcpServers": {"existing": {"command": "foo"}}}),
        encoding="utf-8",
    )
    (home / ".claude.json").write_text(
        json.dumps({"theme": "dark", "mcpServers": {"zotero": {"command": "zot"}}}),
        encoding="utf-8",
    )
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "config.toml").write_text(
        '# Keep my comment\nmodel = "o3"\n\n[mcp_servers.other]\ncommand = "other"\n',
        encoding="utf-8",
    )
    (home / ".config" / "opencode").mkdir(parents=True)
    (home / ".acpira").mkdir(parents=True)

    detected = detect_installed_clients(home_dir=home, which_fn=lambda _n: None, antigravity_config_env="")
    assert set(detected) == {"claude", "cursor", "antigravity", "codex", "opencode", "acpira"}

    wheel_root = _make_fake_bundled_wheel_root(tmp_path)
    results = register_mcp_clients(
        "auto",
        scope="user",
        home_dir=home,
        acpira_home=home / ".acpira",
        lemmata_root=wheel_root,
        venv_bin=fake_bin,
        which_fn=lambda _n: None,
        antigravity_config_env="",
        dry_run=False,
    )
    assert len(results) == 6
    assert all(r.status == "configured" for r in results)

    # Antigravity preserved `other` and added `lemmata`
    ag_cfg = json.loads((home / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert "other" in ag_cfg["mcpServers"]
    assert ag_cfg["mcpServers"]["lemmata"]["command"] == str(mcp_exe)

    # Claude preserved top-level keys and existing servers
    cl_cfg = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    assert cl_cfg["theme"] == "dark"
    assert "zotero" in cl_cfg["mcpServers"]
    assert cl_cfg["mcpServers"]["lemmata"]["command"] == str(mcp_exe)

    # Project-scoped Claude writes `.mcp.json` with LEMMATA_PROJECT_ROOT
    proj_cl = register_mcp_client(
        "claude",
        scope="project",
        project_dir=proj,
        home_dir=home,
        venv_bin=fake_bin,
        which_fn=lambda _n: None,
    )
    assert proj_cl.status == "configured"
    proj_mcp = json.loads((proj / ".mcp.json").read_text(encoding="utf-8"))
    assert proj_mcp["mcpServers"]["lemmata"]["env"]["LEMMATA_PROJECT_ROOT"] == str(proj.resolve())

    # Codex config.toml remained valid TOML, preserved comment & other table, and is idempotent
    codex_raw = (home / ".codex" / "config.toml").read_text(encoding="utf-8")
    assert "# Keep my comment" in codex_raw
    codex_parsed = tomllib.loads(codex_raw)
    assert codex_parsed["model"] == "o3"
    assert codex_parsed["mcp_servers"]["other"]["command"] == "other"
    assert codex_parsed["mcp_servers"]["lemmata"]["command"] == str(mcp_exe)

    second_codex = register_mcp_client(
        "codex",
        scope="user",
        home_dir=home,
        venv_bin=fake_bin,
        which_fn=lambda _n: None,
    )
    assert second_codex.detail == "Already up to date"

    # OpenCode wrote `mcp.lemmata`
    oc_cfg = json.loads((home / ".config" / "opencode" / "opencode.json").read_text(encoding="utf-8"))
    assert oc_cfg["mcp"]["lemmata"]["type"] == "local"
    assert oc_cfg["mcp"]["lemmata"]["command"] == [str(mcp_exe)]

    # Acpira plugin installed with zero symlinks
    assert (home / ".acpira" / "plugins" / "lemmata" / "plugin.json").is_file()

    # End-to-end `run_lifecycle(profile="core", client="antigravity", apply=True)` wires MCP cleanly
    plan = run_lifecycle(
        mode="setup",
        role="laptop",
        profile="core",
        client="antigravity",
        project_dir=proj,
        apply=True,
        lemmata_root=wheel_root,
        home_dir=home,
        which_fn=lambda _n: None,
    )
    assert len(plan.actions) == 1
    assert plan.actions[0].ok is True
    assert any("antigravity" in s.lower() for s in plan.human_next_steps)

    # CLI JSON dry-run smoke test
    cli_res = RUNNER.invoke(
        app, ["setup", "--profile", "core", "--client", "antigravity", "--dry-run", "--json"]
    )
    assert cli_res.exit_code == 0, cli_res.output
    parsed_plan = json.loads(cli_res.output)
    assert parsed_plan["profile"] == "core"
    assert any(a["category"] == "mcp_client" for a in parsed_plan["actions"])


@pytest.mark.unit
def test_release_workflow_and_agent_install_doc_exist_and_validate() -> None:
    rel_wf = REPO_ROOT / ".github" / "workflows" / "release.yml"
    assert rel_wf.is_file()
    parsed = yaml.safe_load(rel_wf.read_text(encoding="utf-8"))
    jobs = parsed["jobs"]
    assert {"build-and-verify", "github-release", "publish-pypi", "publish-vscode"} <= set(jobs)
    raw = rel_wf.read_text(encoding="utf-8")
    assert "scripts/check_release_readiness.py --verify-wheels" in raw
    assert "pypa/gh-action-pypi-publish" in raw

    agent_doc = REPO_ROOT / "docs" / "install-agent.md"
    assert agent_doc.is_file()
    doc_text = agent_doc.read_text(encoding="utf-8")
    assert "lemmata mcp-install --client auto" in doc_text
    assert "lemmata install-vscode-extension" in doc_text
    assert "lemmata doctor --json" in doc_text


@pytest.mark.unit
@pytest.mark.parametrize("failure", ["probe", "code"])
def test_failed_extension_install_preserves_previous_python(tmp_path: Path, failure: str) -> None:
    marker = tmp_path / "home/.local/share/lemmata/vscode-python"
    marker.parent.mkdir(parents=True)
    marker.write_text("/previous/python\n")
    vsix = tmp_path / "lemmata.vsix"
    vsix.touch()

    def run(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        installing = "--install-extension" in cmd
        if failure == "probe":
            assert not installing
        return subprocess.CompletedProcess(cmd, int(installing or failure == "probe"), "", "failed")

    result = install_lemmata_vscode_extension(
        lemmata_root=_make_fake_bundled_wheel_root(tmp_path),
        vsix_path=vsix,
        home_dir=tmp_path / "home",
        runner=run,
        which_fn=lambda name: name,
    )
    assert not result.ok
    assert marker.read_text() == "/previous/python\n"
