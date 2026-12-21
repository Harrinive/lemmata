"""Offline unit tests for Milestone 4 unified packaging & lifecycle (`stack.yaml`, `lemmata setup`/`status`/`update`)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from lemmata_cli import (
    app,
    build_status_report,
    load_stack_manifest,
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
    assert report.lemmata_version == "0.4.0"
    assert len(report.upstream_alerts) == 1
    assert report.upstream_alerts[0].repo == "hotic/acpira"
    assert report.upstream_alerts[0].swap_playbook == "upstream/swap-playbooks/shell-acpira-to-deepseek-harness.md"
    assert any(i.repo == "hotic/acpira" and i.number == 19 for i in report.tracked_issues)

    # CLI smoke test (`lemmata status --json`)
    cli_res = RUNNER.invoke(app, ["status", "--json"])
    assert cli_res.exit_code == 0, cli_res.output
    parsed = json.loads(cli_res.output)
    assert parsed["lemmata_version"] == "0.4.0"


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
