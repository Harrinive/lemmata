"""Offline unit tests for starter templates (`templates/`) and unified CLI (`lemmata-cli`)."""

from __future__ import annotations

import json
import sqlite3
import tomllib
from pathlib import Path

import pytest
import yaml
from lemmata_cli import (
    app,
    build_h5serve_command,
    find_symlinks,
    install_acpira_plugins,
    parse_ssh_config_aliases,
    run_doctor,
)
from lemmata_core import ConventionLock, LemmataConfig, load_backtracks
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = CliRunner()


@pytest.mark.unit
def test_templates_are_valid_and_free_of_secrets() -> None:
    templates = REPO_ROOT / "templates"

    # 1. config.yaml (schema_version 2)
    harness_raw = (templates / "config.yaml").read_text(encoding="utf-8")
    harness_cfg = LemmataConfig.model_validate(yaml.safe_load(harness_raw))
    assert harness_cfg.schema_version == 2
    assert "local" in harness_cfg.hosts
    assert harness_cfg.domain == "general-physics"
    assert ".edu" not in harness_raw.lower()
    assert "/Users/" not in harness_raw
    assert not (templates / "lemmata.yaml").exists()
    assert not (templates / "AGENTS.md").exists()

    # 2. conventions.yaml
    conv_cfg = ConventionLock.model_validate(
        yaml.safe_load((templates / "conventions.yaml").read_text(encoding="utf-8"))
    )
    assert conv_cfg.hbar == "1"
    assert conv_cfg.energy_unit == "eV"
    assert conv_cfg.time_unit == "s"
    assert conv_cfg.chi_convention is None

    # 3. calkit.yaml
    calkit_data = yaml.safe_load((templates / "calkit.yaml").read_text(encoding="utf-8"))
    assert calkit_data["pipeline"]["stages"]["build-paper"]["target_path"] == "paper/main.tex"
    assert calkit_data["pipeline"]["stages"]["build-paper"]["environment"] == "_system"

    # 4. BACKTRACKS.md (example is commented out so fresh repo has 0 active backtracks)
    assert load_backtracks(templates / "BACKTRACKS.md") == []
    assert "BT-001" in (templates / "BACKTRACKS.md").read_text(encoding="utf-8")

    # 5. notebook_starter.py compiles as valid Python
    nb_src = (templates / "notebook_starter.py").read_text(encoding="utf-8")
    compile(nb_src, "notebook_starter.py", "exec")
    assert "marimo" in nb_src

    # 6. paper_main.tex has SyncTeX + calkit placeholders
    tex_src = (templates / "paper_main.tex").read_text(encoding="utf-8")
    assert "-synctex=1" in tex_src
    assert "\\ckfigure" in tex_src
    assert "\\ckvalue" in tex_src

    srunx_cfg = tomllib.loads((templates / "srunx_cluster.toml").read_text(encoding="utf-8"))
    assert srunx_cfg["cluster"]["ssh_alias"] == "my-cluster"
    assert srunx_cfg["cluster"]["account"] == "${SLURM_ACCOUNT}"
    assert srunx_cfg["sync"]["delete"] is False
    assert srunx_cfg["sync"]["max_delete"] == 0


@pytest.mark.unit
def test_lemmata_init_scaffolding_and_no_overwrite_without_force(tmp_path: Path) -> None:
    target = tmp_path / "fluxonium-study"
    res = RUNNER.invoke(
        app,
        ["init", str(target), "--name", "fluxonium-2026", "--domain", "fluxonium"],
    )
    assert res.exit_code == 0, res.output

    # Verify exploratory directory & template scaffolding (single uv env, zero calkit clutter)
    assert (target / "pyproject.toml").is_file()
    pyproject_data = tomllib.loads((target / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject_data["project"]["name"] == "fluxonium-2026"
    deps_joined = " ".join(pyproject_data["project"]["dependencies"])
    for pkg in ("numpy", "scipy", "h5py", "matplotlib", "marimo", "sillon"):
        assert pkg in deps_joined

    assert not (target / "AGENTS.md").exists()
    assert not (target / ".agents").exists()
    assert not (target / "hooks").exists()
    assert (target / "lemmata" / "config.yaml").is_file()
    assert (target / "lemmata" / "conventions.yaml").is_file()
    assert not (target / "calkit.yaml").exists()
    assert not (target / "paper" / "main.tex").exists()
    assert not (target / "srunx.toml").exists()
    assert (target / "lemmata" / "BACKTRACKS.md").is_file()
    assert (target / "lemmata" / "claims").is_dir()
    assert (target / "lemmata" / "lenses").is_dir()
    assert (target / "lemmata" / "receipts").is_dir()
    assert (target / "lemmata" / "views").is_dir()
    assert (target / "lemmata" / "contracts").is_dir()
    assert (target / ".lemmata" / "events.jsonl").is_file()
    assert not (target / "knowledge").exists()
    assert not (target / ".research").exists()
    assert (target / ".lemmata" / "trash").is_dir()
    assert (target / "notebooks" / "inspect_sweep.py").is_file()
    assert (target / ".gitignore").is_file()
    gitignore_text = (target / ".gitignore").read_text(encoding="utf-8")
    assert ".venv/" in gitignore_text
    assert ".lemmata/" in gitignore_text
    assert ".research/" not in gitignore_text
    assert (target / ".git").is_dir()

    cfg = LemmataConfig.model_validate(
        yaml.safe_load((target / "lemmata" / "config.yaml").read_text(encoding="utf-8"))
    )
    assert cfg.schema_version == 2
    assert cfg.project_name == "fluxonium-2026"
    assert cfg.domain == "fluxonium"

    # Opt-in `lemmata publish init` adds Calkit + LaTeX manuscript binding cleanly
    res_pub = RUNNER.invoke(app, ["publish", "init", str(target)])
    assert res_pub.exit_code == 0, res_pub.output
    assert (target / "calkit.yaml").is_file()
    assert (target / "paper" / "main.tex").is_file()
    assert (target / "paper" / "figs").is_dir()
    ck = yaml.safe_load((target / "calkit.yaml").read_text(encoding="utf-8"))
    assert ck["name"] == "fluxonium-2026"
    assert ck["environments"]["main"]["path"] == "pyproject.toml"

    # Customize a file and re-run `lemmata init` WITHOUT `--force`: must preserve edits!
    custom_marker = "# CUSTOM USER EDIT\n"
    (target / "lemmata" / "conventions.yaml").write_text(custom_marker, encoding="utf-8")
    res2 = RUNNER.invoke(app, ["init", str(target)])
    assert res2.exit_code == 0, res2.output
    assert (target / "lemmata" / "conventions.yaml").read_text(encoding="utf-8") == custom_marker

    # Re-run WITH `--force` and `--with-hpc`: restores template and adds srunx.toml
    res3 = RUNNER.invoke(app, ["init", str(target), "--force", "--with-hpc"])
    assert res3.exit_code == 0, res3.output
    assert "hbar" in (target / "lemmata" / "conventions.yaml").read_text(encoding="utf-8")
    assert (target / "srunx.toml").is_file()


@pytest.mark.unit
def test_lemmata_install_plugins_zero_symlinks_and_resolved_mcp_paths(tmp_path: Path) -> None:
    acpira_home = tmp_path / ".acpira"
    fake_venv_bin = tmp_path / "venv" / "bin"
    fake_venv_bin.mkdir(parents=True)
    for exe in ("lemmata-mcp",):
        p = fake_venv_bin / exe
        p.write_text("#!/bin/sh\n", encoding="utf-8")
    # Symlink fake_venv_bin/python to an external base interpreter to prove
    # install_acpira_plugins preserves the venv symlink path (never dereferencing it).
    external_py = tmp_path / "base_python"
    external_py.write_text("#!/bin/sh\n", encoding="utf-8")
    (fake_venv_bin / "python").symlink_to(external_py)

    # Seed an obsolete legacy plugin to verify `--prune` cleans it up
    (acpira_home / "plugins" / "phys-guard").mkdir(parents=True)
    (acpira_home / "plugins" / "phys-guard" / "old.txt").write_text("legacy", encoding="utf-8")

    res = RUNNER.invoke(
        app,
        [
            "install-plugins",
            "--acpira-home",
            str(acpira_home),
            "--venv-bin",
            str(fake_venv_bin),
            "--prune",
        ],
    )
    assert res.exit_code == 0, res.output

    plugins_dest = acpira_home / "plugins"
    expected_ids = {"lemmata"}
    installed_ids = {p.name for p in plugins_dest.iterdir() if p.is_dir()}
    assert expected_ids == installed_ids

    # Zero symlinks allowed anywhere in destination
    assert find_symlinks(plugins_dest) == []

    # Verify `plugin.json` keeps bare `"command": "python3"` + `run_mcp.py` (no spaces in command)
    # and `workspace_bin.json` stores resolved absolute path in `fake_venv_bin`!
    wb_manifest = json.loads(
        (plugins_dest / "lemmata" / "plugin.json").read_text(encoding="utf-8")
    )
    wb_ws_bin = json.loads(
        (plugins_dest / "lemmata" / "workspace_bin.json").read_text(encoding="utf-8")
    )
    assert wb_ws_bin["venv_bin"] == str(fake_venv_bin.resolve())
    assert wb_ws_bin["venv_python"] == str(fake_venv_bin.resolve() / "python")
    server_cfg = wb_manifest["contributes"]["mcp"]["lemmata"]
    assert server_cfg["command"] == "python3"
    assert server_cfg["args"] == ["${ACPIRA_PLUGIN_DIR}/run_mcp.py", "lemmata-mcp"]
    resolved_exe = wb_ws_bin["executables"]["lemmata-mcp"]
    assert Path(resolved_exe).is_absolute()
    assert resolved_exe == str((fake_venv_bin / "lemmata-mcp").resolve())

    # Verify installer refuses a source plugin containing a symlink
    bad_plugins_src = tmp_path / "bad_plugins"
    bad_plugin = bad_plugins_src / "bad-link"
    bad_plugin.mkdir(parents=True)
    (bad_plugin / "plugin.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "id": "bad-link",
                "version": "0.1.0",
                "name": "Bad",
                "description": "Contains symlink",
            }
        ),
        encoding="utf-8",
    )
    target_file = tmp_path / "real.txt"
    target_file.write_text("hi", encoding="utf-8")
    (bad_plugin / "sneaky_link.txt").symlink_to(target_file)

    with pytest.raises(ValueError, match="symlink"):
        install_acpira_plugins(acpira_home, plugins_dir=bad_plugins_src)


@pytest.mark.unit
def test_lemmata_doctor_offline_checks(tmp_path: Path) -> None:
    project_dir = tmp_path / "proj"
    RUNNER.invoke(app, ["init", str(project_dir), "--no-git", "--with-hpc"])

    ssh_cfg = tmp_path / "ssh_config"
    ssh_cfg.write_text(
        "Host my-cluster\n  HostName example.invalid\n\nHost lab-a lab-b\n  HostName lab.invalid\n",
        encoding="utf-8",
    )
    assert {"my-cluster", "lab-a", "lab-b"}.issubset(parse_ssh_config_aliases(ssh_cfg))

    # Create readable fake Zotero SQLite DB
    zot_db = tmp_path / "zotero.sqlite"
    conn = sqlite3.connect(str(zot_db))
    conn.execute("CREATE TABLE items (itemID INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    # Install plugins into temp acpira home
    acpira_home = tmp_path / ".acpira"
    install_acpira_plugins(acpira_home)

    # Create fake VS Code extensions dir
    vscode_ext = tmp_path / "vscode_ext"
    vscode_ext.mkdir()
    for ext in (
        "hotic.acpira-2.2.4",
        "h5web.vscode-h5web-0.5.0",
        "marimo-team.vscode-marimo-0.7.0",
        "james-yu.latex-workshop-10.0.0",
        "mblode.zotero-1.0.0",
    ):
        (vscode_ext / ext).mkdir()

    checks = run_doctor(
        project_dir=project_dir,
        role="laptop",
        acpira_home=acpira_home,
        ssh_config_path=ssh_cfg,
        zotero_db_path=zot_db,
        vscode_extensions_dir=vscode_ext,
    )
    by_name = {c.name: c for c in checks}
    assert by_name["Python"].status == "ok"
    assert "VS Code" in by_name
    assert "Cursor" not in by_name
    assert by_name["VS Code extensions"].status == "ok"
    assert by_name["h5grove"].status == "ok"
    assert by_name["Zotero SQLite"].status == "ok"
    assert by_name["ssh:my-cluster"].status == "ok"
    assert by_name["lemmata"].status == "warn"
    assert "Installed cleanly" in by_name["lemmata"].detail
    assert "activation absent" in by_name["lemmata"].detail
    assert by_name["lemmata-mcp"].status == "ok"
    assert by_name["lemmata/config.yaml"].status == "ok"
    assert by_name["lemmata/conventions.yaml"].status == "ok"
    assert by_name["pyproject.toml"].status == "ok"
    assert "AGENTS.md" not in by_name
    assert by_name[".lemmata/events.jsonl"].status == "ok"

    # Verify server role omits desktop GUI checks (VS Code, Zotero)
    server_checks = run_doctor(
        role="server",
        os_name="linux",
        acpira_home=acpira_home,
        ssh_config_path=ssh_cfg,
    )
    server_names = {c.name for c in server_checks}
    assert "VS Code" not in server_names
    assert "VS Code extensions" not in server_names
    assert "Zotero SQLite" not in server_names

    # Verify doctor catches broken workspace_bin.json pointing venv_python outside venv_bin
    ws_bin_file = acpira_home / "plugins" / "lemmata" / "workspace_bin.json"
    ws_data = json.loads(ws_bin_file.read_text(encoding="utf-8"))
    ws_data["venv_python"] = "/usr/bin/python3"
    ws_bin_file.write_text(json.dumps(ws_data), encoding="utf-8")
    broken_checks = {
        c.name: c
        for c in run_doctor(
            role="server",
            os_name="linux",
            acpira_home=acpira_home,
            ssh_config_path=ssh_cfg,
        )
    }
    assert broken_checks["lemmata"].status == "warn"
    assert "venv_python" in broken_checks["lemmata"].detail

    # Also test CLI `--json` and Rich table output offline
    res_json = RUNNER.invoke(
        app,
        [
            "doctor",
            "--project",
            str(project_dir),
            "--acpira-home",
            str(acpira_home),
            "--ssh-config",
            str(ssh_cfg),
            "--zotero-db",
            str(zot_db),
            "--json",
        ],
    )
    assert res_json.exit_code == 0, res_json.output
    parsed = json.loads(res_json.output)
    assert isinstance(parsed, list)
    assert any(item["name"] == "ssh:my-cluster" and item["status"] == "ok" for item in parsed)

    res_table = RUNNER.invoke(
        app,
        [
            "doctor",
            "--project",
            str(project_dir),
            "--acpira-home",
            str(acpira_home),
            "--ssh-config",
            str(ssh_cfg),
            "--zotero-db",
            str(zot_db),
        ],
    )
    assert res_table.exit_code == 0, res_table.output
    assert "lemmata Doctor" in res_table.output


@pytest.mark.unit
def test_h5serve_loopback_default_and_upstream_delegation(tmp_path: Path) -> None:
    cmd = build_h5serve_command(tmp_path)
    assert "127.0.0.1" in cmd
    assert "8888" in cmd
    assert str(tmp_path) in cmd

    res_dry = RUNNER.invoke(app, ["h5serve", str(tmp_path), "--dry-run"])
    assert res_dry.exit_code == 0, res_dry.output
    assert "127.0.0.1" in res_dry.output

    res_up = RUNNER.invoke(app, ["upstream", "--help"])
    assert res_up.exit_code == 0, res_up.output
    assert "check" in res_up.output


@pytest.mark.unit
def test_lemmata_view_standalone_http_canvas_server(tmp_path: Path) -> None:
    import threading
    import urllib.error
    import urllib.request

    from lemmata_cli.view_server import create_view_server
    from lemmata_core import ParameterSplit, RunCard, RunStatus
    from lemmata_runs import LemmataRunStore

    RUNNER.invoke(app, ["init", str(tmp_path), "--name", "canvas-demo", "--no-git"])
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="r-nan",
            name="nan_run",
            status=RunStatus.SUCCESS,
            scientific_intent="Non-finite float serialization check",
            parameters=ParameterSplit(physical={"E_J": 4.0}),
            observables={"f01_GHz": float("nan")},
        )
    )
    server = create_view_server(tmp_path, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
            assert resp.status == 200
            assert json.loads(resp.read())["ok"] is True

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            assert "research_canvas.js" in html

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/workbench.overview",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read())
            assert payload["result"]["project_name"] == "canvas-demo"

        # NaN observables serialize cleanly as strict JSON null (not bare NaN)
        req_studies = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/studies.list",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_studies, timeout=5) as resp:
            raw_studies = resp.read().decode("utf-8")
            assert "NaN" not in raw_studies
            sid = json.loads(raw_studies)["result"]["studies"][0]["study_id"]

        req_det = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/studies.detail",
            data=json.dumps({"study_id": sid}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_det, timeout=5) as resp:
            raw_det = resp.read().decode("utf-8")
            assert "NaN" not in raw_det
            det = json.loads(raw_det)["result"]
            assert det["runs"][0]["observables"]["f01_GHz"] is None

        # Cross-origin browser request must be rejected with 403
        bad_origin = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/workbench.overview",
            data=b"{}",
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_origin:
            urllib.request.urlopen(bad_origin, timeout=5)
        assert exc_origin.value.code == 403

        # Non-JSON Content-Type must be rejected with 415
        bad_ct = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/workbench.overview",
            data=b"{}",
            headers={"Content-Type": "text/plain"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_ct:
            urllib.request.urlopen(bad_ct, timeout=5)
        assert exc_ct.value.code == 415

        # Unknown RPC method returns 404
        unknown_rpc = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/rpc/does.not.exist",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_unknown:
            urllib.request.urlopen(unknown_rpc, timeout=5)
        assert exc_unknown.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_h5grove_cors_regex_and_lemmata_init_sync_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import re
    import shutil

    script_src = (REPO_ROOT / "scripts" / "h5grove_server.py").read_text(encoding="utf-8")
    m = re.search(r'allow_origin_regex=r"([^"]+)"', script_src)
    assert m is not None
    pat = re.compile(m.group(1))
    assert pat.match("http://127.0.0.1:8765")
    assert pat.match("http://localhost:8888")
    assert pat.match("vscode-webview://1a2b3c4d")
    assert not pat.match("https://evil.example")

    # `lemmata init --sync` must exit non-zero when `uv` is unavailable
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    res = RUNNER.invoke(app, ["init", str(tmp_path / "no-uv-proj"), "--no-git", "--sync"])
    assert res.exit_code == 1
    assert "uv sync failed" in res.output

    # Starter Marimo notebook handles complex128, float64 NaN, and UTF-8 string HDF5 datasets
    h5py = pytest.importorskip("h5py")
    np = pytest.importorskip("numpy")
    nb_proj = tmp_path / "nb-proj"
    (nb_proj / "runs").mkdir(parents=True)
    (nb_proj / "notebooks").mkdir(parents=True)
    h5_file = nb_proj / "runs" / "mixed.hdf5"
    with h5py.File(h5_file, "w") as fh:
        fh.create_dataset("psi", data=np.array([1.0 + 2.0j, 0.5 - 0.5j], dtype=np.complex128))
        fh.create_dataset("energies", data=np.array([0.4, np.nan, 1.2], dtype=np.float64))
        fh.create_dataset("meta/label", data="fluxonium_sweep")
    nb_src = (REPO_ROOT / "templates" / "notebook_starter.py").read_text(encoding="utf-8")
    assert "uv run marimo edit notebooks/inspect_sweep.py" in nb_src
    assert "*.hdf5" in nb_src
    assert 'dtype_kind in "biufc"' in nb_src


@pytest.mark.unit
def test_cli_version_note_and_backtrack_commands(tmp_path: Path) -> None:
    from lemmata_cli.scaffolder import init_physics_project
    from lemmata_core import load_backtracks

    runner = CliRunner()
    v_long = runner.invoke(app, ["--version"])
    v_short = runner.invoke(app, ["-V"])
    assert v_long.exit_code == 0 and v_long.stdout.strip().startswith("lemmata ")
    assert v_short.exit_code == 0 and v_short.stdout.strip() == v_long.stdout.strip()

    ws = tmp_path / "ws"
    init_physics_project(ws)

    note_res = runner.invoke(
        app,
        [
            "note",
            "stage1-check",
            "--title",
            "Stage 1 Check",
            "--body",
            "Verified baseline energy convergence.",
            "--workspace",
            str(ws),
            "--no-curate",
            "--json",
        ],
    )
    assert note_res.exit_code == 0, note_res.output
    note_payload = json.loads(note_res.stdout)
    assert note_payload["path"] == "lemmata/notes/stage1-check.md"
    assert (ws / "lemmata" / "notes" / "stage1-check.md").is_file()

    bt1 = runner.invoke(
        app,
        [
            "backtrack",
            "--title",
            "Unrelaxed cap ranking fails",
            "--reason",
            "Strips hcp caps before relaxation.",
            "--regime",
            '{"k": 2}',
            "--evidence",
            "run-001",
            "--workspace",
            str(ws),
            "--no-curate",
            "--json",
        ],
    )
    assert bt1.exit_code == 0, bt1.output
    bt1_payload = json.loads(bt1.stdout)
    assert bt1_payload["id"] == "BT-001"

    bt2 = runner.invoke(
        app,
        [
            "backtrack",
            "--title",
            "Second dead end",
            "--reason",
            "Diverges at coarse cutoff.",
            "--workspace",
            str(ws),
            "--no-curate",
        ],
    )
    assert bt2.exit_code == 0, bt2.output
    assert "BT-002" in bt2.stdout

    entries = load_backtracks(ws / "lemmata" / "BACKTRACKS.md")
    assert [e.id for e in entries] == ["BT-001", "BT-002"]
    assert entries[0].regime == {"k": 2}
    assert entries[0].evidence_refs == ["run-001"]

    # Validation & hardening checks for `lemmata note` and `lemmata backtrack`
    trav_res = runner.invoke(
        app,
        ["note", "../../etc/passwd", "--title", "Bad", "--body", "x", "-w", str(ws), "--no-curate"],
    )
    assert trav_res.exit_code == 1
    assert "path separators" in trav_res.output

    missing_bf = runner.invoke(
        app,
        ["note", "s2", "--title", "Missing", "--body-file", str(ws / "nope.md"), "-w", str(ws), "--no-curate"],
    )
    assert missing_bf.exit_code == 1

    no_body = runner.invoke(app, ["note", "s3", "--title", "NoBody", "-w", str(ws), "--no-curate"])
    assert no_body.exit_code != 0

    dup_bt = runner.invoke(
        app,
        ["backtrack", "--id", "BT-001", "--title", "Dup", "--reason", "Dup", "-w", str(ws), "--no-curate"],
    )
    assert dup_bt.exit_code == 1

    # Missing trailing newline and triple-backtick content round-trip cleanly
    bt_file = ws / "lemmata" / "BACKTRACKS.md"
    bt_file.write_text(bt_file.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
    bt3 = runner.invoke(
        app,
        [
            "backtrack",
            "--title",
            "Code block pitfall",
            "--reason",
            "Avoid ```\nraw snippet\n``` failure.",
            "-w",
            str(ws),
            "--no-curate",
            "--json",
        ],
    )
    assert bt3.exit_code == 0, bt3.output
    assert json.loads(bt3.stdout)["id"] == "BT-003"
    assert [e.id for e in load_backtracks(bt_file)] == ["BT-001", "BT-002", "BT-003"]

    # Malformed prior YAML block does not reset auto-ID back to BT-001
    bt_file.write_text(
        bt_file.read_text(encoding="utf-8") + "\n```yaml backtrack\n: invalid: [yaml\n```\n",
        encoding="utf-8",
    )
    bt4 = runner.invoke(
        app,
        ["backtrack", "--title", "After bad yaml", "--reason", "Still increments.", "-w", str(ws), "--no-curate", "--json"],
    )
    assert bt4.exit_code == 0, bt4.output
    assert json.loads(bt4.stdout)["id"] == "BT-004"


@pytest.mark.unit
def test_backtrack_cli_accepts_reconsider_alias_and_flexible_regime(tmp_path: Path) -> None:
    from lemmata_core import load_backtracks

    ws = tmp_path / "bt_flex"
    runner = CliRunner()
    init_res = runner.invoke(app, ["init", str(ws)])
    assert init_res.exit_code == 0, init_res.output

    cases = [
        (
            "Explicit integrator diverges",
            "Step size exceeds stability bound.",
            "unrelaxed coarse grid",
            "When cutoff > 100",
            {"description": "unrelaxed coarse grid"},
        ),
        (
            "Coarse frequency sweep misses resonance",
            "Grid spacing exceeds linewidth.",
            'N=64, dt=0.05; adaptive=true, method="rk4", huge=1e999',
            "",
            {"N": 64, "dt": 0.05, "adaptive": True, "method": "rk4", "huge": "1e999"},
        ),
        (
            "Low cutoff under-resolves tail",
            "Truncation error exceeds tolerance.",
            "cutoff <= 100",
            "",
            {"description": "cutoff <= 100"},
        ),
        (
            "Equality and prose with equals stay descriptions",
            "Non-assignment expressions must not split into bogus keys.",
            "coarse grid with N=64",
            "",
            {"description": "coarse grid with N=64"},
        ),
        (
            "Double equals stays description",
            "Comparison operator must not split.",
            "a == 1",
            "",
            {"description": "a == 1"},
        ),
        (
            "JSON array falls back to description",
            "Non-object JSON wraps as description.",
            "[1, 2]",
            "",
            {"description": "[1, 2]"},
        ),
    ]

    for title, reason, regime_arg, reconsider_arg, _ in cases:
        args = [
            "backtrack",
            "--title",
            title,
            "--reason",
            reason,
            "--regime",
            regime_arg,
            "-w",
            str(ws),
            "--no-curate",
            "--json",
        ]
        if reconsider_arg:
            args.extend(["--reconsider-when", reconsider_arg])
        res = runner.invoke(app, args)
        assert res.exit_code == 0, res.output

    entries = load_backtracks(ws / "lemmata" / "BACKTRACKS.md")
    assert len(entries) == len(cases)
    assert entries[0].reconsider_when == "When cutoff > 100"
    for entry, (_, _, _, _, expected_regime) in zip(entries, cases, strict=True):
        assert entry.regime == expected_regime
