"""Unit tests for VS Code multi-folder workspace resolution and pending view handoff."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.vscode_workspace import (
    RemoteSSHWorkspace,
    VSCodeWorkspaceTarget,
    build_vscode_remote_uri,
    format_vscode_ssh_remote_authority,
    launch_vscode_remote_target,
    launch_vscode_target,
    normalize_window_placement,
    open_remote_vscode,
    parse_code_workspace_folders,
    parse_remote_ssh_workspace,
    pending_vscode_view_path,
    resolve_vscode_workspace_target,
    write_pending_vscode_view,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import LemmataConfig, load_lemmata_config


def _write_code_workspace(path: Path, folders: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"folders": folders}, indent=2) + "\n", encoding="utf-8")
    return path


def _write_storage_json(
    path: Path,
    *,
    last_active: Path | None = None,
    opened: list[Path] | None = None,
    profile_workspaces: list[Path] | None = None,
) -> Path:
    windows_state: dict[str, Any] = {}
    if last_active is not None:
        windows_state["lastActiveWindow"] = {
            "workspaceIdentifier": {"configURIPath": last_active.resolve().as_uri()}
        }
    if opened:
        windows_state["openedWindows"] = [
            {"workspaceIdentifier": {"configURIPath": p.resolve().as_uri()}} for p in opened
        ]
    ws_map: dict[str, str] = {}
    for p in profile_workspaces or []:
        ws_map[p.resolve().as_uri()] = "__default__profile__"

    payload = {
        "windowsState": windows_state,
        "profileAssociations": {"workspaces": ws_map},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


@pytest.mark.unit
def test_parse_code_workspace_folders_handles_jsonc_and_remote_uris(tmp_path: Path) -> None:
    proj_a = (tmp_path / "Auto Research").resolve()
    proj_b = (tmp_path / "sibling-lib").resolve()
    proj_a.mkdir()
    proj_b.mkdir()

    ws_file = tmp_path / "workspaces" / "multi.code-workspace"
    ws_file.parent.mkdir(parents=True)
    ws_file.write_text(
        """
        {
          // Leading line comment
          "folders": [
            {
              "name": "Primary // not a comment /* still string */",
              "path": "../Auto Research", // trailing comma after comment
            },
            {
              /* Multi-line
                 block comment */
              "uri": "vscode-remote://ssh-remote+quest/home/researcher/sim",
            },
            {
              "name": "Quoted \\"escaped\\" path",
              "path": "../sibling-lib",
            },
          ],
          "settings": {
            "editor.fontSize": 13,
          },
        }
        """,
        encoding="utf-8",
    )

    parsed = parse_code_workspace_folders(ws_file)
    assert parsed == [proj_a, proj_b]


@pytest.mark.unit
def test_workspace_target_ranking_and_config_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = (tmp_path / "fluxonium").resolve()
    other = (tmp_path / "notes").resolve()
    ws.mkdir()
    other.mkdir()

    empty_storage = _write_storage_json(tmp_path / "storage.json")
    monkeypatch.setenv("LEMMATA_VSCODE_STORAGE_JSON", str(empty_storage))

    # 1. Folder fallback when no `.code-workspace` matches.
    fallback = resolve_vscode_workspace_target(ws)
    assert fallback == VSCodeWorkspaceTarget(
        path=ws,
        kind="folder",
        source="folder_fallback",
    )

    # 2. Local scan: workspace-local file beats sibling workspaces/ file, and stem match beats non-match.
    sibling_ws_other_name = _write_code_workspace(
        tmp_path / "workspaces" / "alpha.code-workspace",
        [{"path": "../fluxonium"}, {"path": "../notes"}],
    )
    sibling_ws_same_name = _write_code_workspace(
        tmp_path / "workspaces" / "Fluxonium.code-workspace",
        [{"path": "../fluxonium"}, {"path": "../notes"}],
    )
    local_ws_other_name = _write_code_workspace(
        ws / "zzz.code-workspace",
        [{"path": "."}, {"path": "../notes"}],
    )
    local_ws_same_name = _write_code_workspace(
        ws / "fluxonium.code-workspace",
        [{"path": "."}, {"path": "../notes"}],
    )

    # Stem match (tier 3) beats non-matching stem even across sibling vs local;
    # when both match stem, local inside workspace (tier 4) wins over sibling workspaces/.
    resolved_local = resolve_vscode_workspace_target(ws, storage_json_path=empty_storage)
    assert resolved_local == VSCodeWorkspaceTarget(
        path=local_ws_same_name.resolve(),
        kind="workspace_file",
        source="local_scan",
    )

    local_ws_same_name.unlink()
    resolved_sibling_stem = resolve_vscode_workspace_target(ws, storage_json_path=empty_storage)
    assert resolved_sibling_stem == VSCodeWorkspaceTarget(
        path=sibling_ws_same_name.resolve(),
        kind="workspace_file",
        source="local_scan",
    )

    # Without stem match, local inside workspace beats sibling workspaces/.
    sibling_ws_same_name.unlink()
    resolved_local_dir = resolve_vscode_workspace_target(ws, storage_json_path=empty_storage)
    assert resolved_local_dir == VSCodeWorkspaceTarget(
        path=local_ws_other_name.resolve(),
        kind="workspace_file",
        source="local_scan",
    )

    # 3. Storage ranking: openedWindows > profileAssociations > local_scan,
    #    and primary folder (index 0) beats secondary folder (index > 0) even if secondary is opened.
    external_profile = _write_code_workspace(
        tmp_path / "external" / "profile_primary.code-workspace",
        [{"path": "../fluxonium"}, {"path": "../notes"}],
    )
    external_opened_secondary = _write_code_workspace(
        tmp_path / "external" / "opened_secondary.code-workspace",
        [{"path": "../notes"}, {"path": "../fluxonium"}],
    )
    external_opened_primary = _write_code_workspace(
        tmp_path / "external" / "opened_primary.code-workspace",
        [{"path": "../fluxonium"}, {"path": "../notes"}],
    )

    storage_profile_vs_secondary = _write_storage_json(
        tmp_path / "storage_rank1.json",
        opened=[external_opened_secondary],
        profile_workspaces=[external_profile],
    )
    res_primary_over_secondary = resolve_vscode_workspace_target(
        ws, storage_json_path=storage_profile_vs_secondary
    )
    assert res_primary_over_secondary == VSCodeWorkspaceTarget(
        path=external_profile.resolve(),
        kind="workspace_file",
        source="vscode_storage",
    )

    storage_opened_vs_profile = _write_storage_json(
        tmp_path / "storage_rank2.json",
        last_active=external_opened_primary,
        profile_workspaces=[external_profile],
    )
    res_opened = resolve_vscode_workspace_target(ws, storage_json_path=storage_opened_vs_profile)
    assert res_opened == VSCodeWorkspaceTarget(
        path=external_opened_primary.resolve(),
        kind="workspace_file",
        source="vscode_storage",
    )

    # 4. Explicit config override (via lemmata/config.yaml or arg) beats everything.
    (ws / "lemmata").mkdir(parents=True, exist_ok=True)
    (ws / "lemmata" / "config.yaml").write_text(
        "schema_version: 2\nvscode_workspace: ../workspaces/alpha.code-workspace\n",
        encoding="utf-8",
    )
    cfg = load_lemmata_config(ws / "lemmata" / "config.yaml")
    assert cfg.vscode_workspace == "../workspaces/alpha.code-workspace"
    assert LemmataConfig().vscode_workspace is None

    res_yaml_override = resolve_vscode_workspace_target(
        ws, storage_json_path=storage_opened_vs_profile
    )
    assert res_yaml_override == VSCodeWorkspaceTarget(
        path=sibling_ws_other_name.resolve(),
        kind="workspace_file",
        source="config",
    )

    res_arg_override = resolve_vscode_workspace_target(
        ws,
        storage_json_path=storage_opened_vs_profile,
        config_override=str(local_ws_other_name),
    )
    assert res_arg_override == VSCodeWorkspaceTarget(
        path=local_ws_other_name.resolve(),
        kind="workspace_file",
        source="config",
    )


@pytest.mark.unit
def test_open_vscode_workspace_knowledge_compute_and_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = (tmp_path / "Auto Research Proj").resolve()
    ws.mkdir()
    ws_file = _write_code_workspace(
        tmp_path / "workspaces" / "Auto Research Proj.code-workspace",
        [{"path": "../Auto Research Proj"}],
    )
    storage = _write_storage_json(tmp_path / "storage.json", last_active=ws_file)
    monkeypatch.setenv("LEMMATA_VSCODE_STORAGE_JSON", str(storage))
    monkeypatch.delenv("LEMMATA_NO_LAUNCH_VSCODE", raising=False)

    launched_targets: list[VSCodeWorkspaceTarget] = []
    launched_uris: list[str] = []

    def _fake_launch(target: VSCodeWorkspaceTarget) -> bool:
        launched_targets.append(target)
        return True

    def _fake_launch_uri(uri: str) -> bool:
        launched_uris.append(uri)
        return True

    monkeypatch.setattr("lemmata_cli.service_cluster.launch_vscode_target", _fake_launch)
    monkeypatch.setattr("lemmata_cli.service_cluster.launch_vscode_uri", _fake_launch_uri)

    svc = WorkbenchService(ws)
    pending_file = pending_vscode_view_path(ws)

    # 1. Dry-run (launch=False): no pending file written, no launch.
    dry = svc.open_vscode(view="knowledge", launch=False)
    assert dry["ok"] is True
    assert dry["view"] == "knowledge"
    assert dry["window"] == "main"
    assert dry["launched"] is False
    assert dry["target"] == str(ws_file.resolve())
    assert dry["target_kind"] == "workspace_file"
    assert dry["target_source"] == "vscode_storage"
    assert dry["uri"].startswith("vscode://lemmata.lemmata/open?")
    assert "window=main" in dry["uri"]
    assert "pending_view_path" not in dry
    assert not pending_file.exists()
    assert launched_targets == []

    # 2. view="workspace" with launch=True: launches `.code-workspace`, does NOT write pending file.
    open_ws = svc.open_vscode(view="workspace", launch=True)
    assert open_ws["ok"] is True
    assert open_ws["view"] == "workspace"
    assert open_ws["window"] == "main"
    assert open_ws["launched"] is True
    assert open_ws["uri"] == ws_file.resolve().as_uri()
    assert open_ws["target"] == str(ws_file.resolve())
    assert "pending_view_path" not in open_ws
    assert not pending_file.exists()
    assert len(launched_targets) == 1
    assert launched_targets[0].path == ws_file.resolve()

    # 3. view="knowledge" with launch=True: writes pending file (default window="main") + launches target and URI with shared token.
    open_kg = svc.open_vscode(view="knowledge", launch=True)
    assert open_kg["ok"] is True
    assert open_kg["view"] == "knowledge"
    assert open_kg["window"] == "main"
    assert open_kg["launched"] is True
    assert open_kg["pending_view_path"] == str(pending_file)
    assert "window=main" in open_kg["uri"]
    assert pending_file.is_file()
    kg_payload = json.loads(pending_file.read_text(encoding="utf-8"))
    assert kg_payload["view"] == "knowledge"
    assert kg_payload["window"] == "main"
    assert kg_payload["workspace"] == str(ws)
    assert isinstance(kg_payload["token"], str) and len(kg_payload["token"]) >= 16
    assert open_kg["token"] == kg_payload["token"]
    assert f"token={kg_payload['token']}" in open_kg["uri"]
    assert kg_payload["expires_at"] > kg_payload["created_at"]
    assert len(launched_targets) == 2
    assert launched_uris == [open_kg["uri"]]

    # 4. view="compute" (via alias "sweep") with window="new_window": overwrites pending file with fresh token.
    open_comp = svc.open_vscode(view="sweep", window="new_window", launch=True)
    assert open_comp["view"] == "compute"
    assert open_comp["window"] == "new_window"
    assert open_comp["launched"] is True
    assert "window=new_window" in open_comp["uri"]
    comp_payload = json.loads(pending_file.read_text(encoding="utf-8"))
    assert comp_payload["view"] == "compute"
    assert comp_payload["window"] == "new_window"
    assert comp_payload["token"] != kg_payload["token"]
    assert open_comp["token"] == comp_payload["token"]
    assert f"token={comp_payload['token']}" in open_comp["uri"]
    assert len(launched_targets) == 3
    assert launched_uris == [open_kg["uri"], open_comp["uri"]]

    # 5. Alias normalization ("detach" -> "new_window", "dock" -> "main").
    open_alias = svc.open_vscode(view="knowledge", window="detach", launch=False)
    assert open_alias["window"] == "new_window"
    assert "window=new_window" in open_alias["uri"]
    open_dock = svc.open_vscode(view="knowledge", window="dock", launch=False)
    assert open_dock["window"] == "main"
    assert "window=main" in open_dock["uri"]

    # 6. LEMMATA_NO_LAUNCH_VSCODE=1 still writes pending file on launch=True without spawning VS Code.
    monkeypatch.setenv("LEMMATA_NO_LAUNCH_VSCODE", "1")
    open_no_launch = svc.open_vscode(view="knowledge", window="standalone", launch=True)
    assert open_no_launch["launched"] is False
    assert open_no_launch["window"] == "new_window"
    assert open_no_launch["pending_view_path"] == str(pending_file)
    no_launch_payload = json.loads(pending_file.read_text(encoding="utf-8"))
    assert no_launch_payload["view"] == "knowledge"
    assert no_launch_payload["window"] == "new_window"
    assert len(launched_targets) == 3


@pytest.mark.unit
def test_normalize_window_placement_and_pending_view_serialization(tmp_path: Path) -> None:
    for raw in (None, "", "  ", "main", "MAIN", "dock", "inline", "unknown"):
        assert normalize_window_placement(raw) == "main"
    for raw in ("new_window", "NEW_WINDOW", "new", "detach", "standalone", " detach "):
        assert normalize_window_placement(raw) == "new_window"

    ws = tmp_path / "proj"
    ws.mkdir()

    pending_default = write_pending_vscode_view(ws, "knowledge", ttl_seconds=10.0, now=500.0)
    assert pending_default.window == "main"
    raw_default = json.loads(pending_vscode_view_path(ws).read_text(encoding="utf-8"))
    assert raw_default["window"] == "main"

    pending_detached = write_pending_vscode_view(
        ws, "compute", window="new_window", ttl_seconds=10.0, now=510.0
    )
    assert pending_detached.window == "new_window"
    raw_detached = json.loads(pending_vscode_view_path(ws).read_text(encoding="utf-8"))
    assert raw_detached["view"] == "compute"
    assert raw_detached["window"] == "new_window"


@pytest.mark.unit
def test_write_pending_view_and_launch_vscode_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "proj"
    ws.mkdir()

    pending = write_pending_vscode_view(ws, "compute", ttl_seconds=15.0, now=1000.0)
    assert pending.view == "compute"
    assert pending.window == "main"
    assert pending.workspace == str(ws.resolve())
    assert pending.created_at == 1000.0
    assert pending.expires_at == 1015.0
    assert pending_vscode_view_path(ws).is_file()

    spawned: list[list[str]] = []

    def _fake_popen(cmd: list[str], **_kwargs: Any) -> Any:
        spawned.append(cmd)
        return object()

    monkeypatch.setattr("lemmata_cli.vscode_workspace.find_vscode_cli", lambda: "/usr/local/bin/code")
    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    target = VSCodeWorkspaceTarget(path=ws.resolve(), kind="folder", source="folder_fallback")
    assert launch_vscode_target(target) is True
    assert spawned == [["/usr/local/bin/code", str(ws.resolve())]]

    def _failing_popen(_cmd: list[str], **_kwargs: Any) -> Any:
        raise OSError("boom")

    monkeypatch.setattr(subprocess, "Popen", _failing_popen)
    assert launch_vscode_target(target) is False


@pytest.mark.unit
def test_parse_remote_ssh_workspace_and_authority_encoding() -> None:
    lab_host = parse_remote_ssh_workspace("ssh://LabHost/srv/projects/oscillator-study")
    assert lab_host == RemoteSSHWorkspace(
        host="LabHost",
        remote_path="/srv/projects/oscillator-study",
    )
    assert (
        format_vscode_ssh_remote_authority(lab_host)
        == "ssh-remote+7b22686f73744e616d65223a224c6162486f7374227d"
    )
    assert (
        build_vscode_remote_uri(lab_host)
        == "vscode-remote://ssh-remote+7b22686f73744e616d65223a224c6162486f7374227d/srv/projects/oscillator-study"
    )

    lower = parse_remote_ssh_workspace("ssh://lab-box/srv/workspaces/My%20Project/")
    assert lower == RemoteSSHWorkspace(
        host="lab-box",
        remote_path="/srv/workspaces/My Project",
    )
    assert format_vscode_ssh_remote_authority(lower) == "ssh-remote+lab-box"
    assert (
        build_vscode_remote_uri(lower)
        == "vscode-remote://ssh-remote+lab-box/srv/workspaces/My%20Project"
    )
    assert (
        build_vscode_remote_uri(
            lower,
            remote_path="/srv/workspaces/My Project/sim.py",
            line=42,
            for_url_handler=True,
        )
        == "vscode://vscode-remote/ssh-remote+lab-box/srv/workspaces/My%20Project/sim.py:42"
    )

    with_user_port = parse_remote_ssh_workspace("SSH://researcher@cluster:2222/srv/runs")
    assert with_user_port == RemoteSSHWorkspace(
        host="cluster",
        remote_path="/srv/runs",
        user="researcher",
        port=2222,
    )
    assert (
        format_vscode_ssh_remote_authority(with_user_port)
        == "ssh-remote+7b22686f73744e616d65223a22636c7573746572222c2275736572223a2272657365617263686572222c22706f7274223a323232327d"
    )

    ipv6 = parse_remote_ssh_workspace("ssh://[::1]:2222/srv/work")
    assert ipv6 == RemoteSSHWorkspace(host="::1", remote_path="/srv/work", port=2222)

    ipv6_no_port = parse_remote_ssh_workspace("ssh://[::1]/srv/work")
    assert ipv6_no_port == RemoteSSHWorkspace(host="::1", remote_path="/srv/work")
    assert (
        format_vscode_ssh_remote_authority(ipv6_no_port)
        == "ssh-remote+7b22686f73744e616d65223a223a3a31227d"
    )
    assert (
        build_vscode_remote_uri(ipv6_no_port)
        == "vscode-remote://ssh-remote+7b22686f73744e616d65223a223a3a31227d/srv/work"
    )

    for non_remote in (
        None,
        "",
        "/tmp/local-workspace/my-project",
        "file:///tmp/local-workspace/proj",
        "ssh://",
        "ssh:///srv/only",
        "ssh://-oProxyCommand=evil/srv/work",
        "ssh://host:99999/srv/work",
        "ssh://host:notaport/srv/work",
        "ssh://host:\u00b2/srv/work",
        "ssh://[::1]:\u00b2/srv/work",
    ):
        assert parse_remote_ssh_workspace(non_remote) is None


@pytest.mark.unit
def test_launch_and_open_remote_vscode(monkeypatch: pytest.MonkeyPatch) -> None:
    remote = RemoteSSHWorkspace(
        host="LabHost",
        remote_path="/srv/projects/oscillator-study",
    )
    authority = format_vscode_ssh_remote_authority(remote)
    expected_folder_uri = f"vscode-remote://{authority}/srv/projects/oscillator-study"

    spawned: list[list[str]] = []

    def _fake_popen(cmd: list[str], **_kwargs: Any) -> Any:
        spawned.append(cmd)
        return object()

    monkeypatch.delenv("LEMMATA_NO_LAUNCH_VSCODE", raising=False)
    monkeypatch.setattr("lemmata_cli.vscode_workspace.find_vscode_cli", lambda: "/usr/local/bin/code")
    monkeypatch.setattr(subprocess, "Popen", _fake_popen)

    ws_res = open_remote_vscode(remote, view="workspace", launch=True)
    assert ws_res["ok"] is True
    assert ws_res["launched"] is True
    assert ws_res["uri"] == expected_folder_uri
    assert ws_res["target"] == expected_folder_uri
    assert ws_res["target_kind"] == "remote_folder"
    assert ws_res["target_source"] == "ssh_remote"
    assert ws_res["remote_host"] == "LabHost"
    assert ws_res["remote_path"] == "/srv/projects/oscillator-study"
    assert ws_res["remote_authority"] == authority
    assert spawned[-1] == ["/usr/local/bin/code", "--folder-uri", expected_folder_uri]

    file_res = open_remote_vscode(remote, path="src/sim.py", view="knowledge", launch=True)
    assert file_res["ok"] is True
    assert file_res["launched"] is True
    assert file_res["path"] == "src/sim.py"
    assert file_res["uri"] == f"vscode-remote://{authority}/srv/projects/oscillator-study/src/sim.py"
    assert spawned[-1] == [
        "/usr/local/bin/code",
        "--file-uri",
        f"vscode-remote://{authority}/srv/projects/oscillator-study/src/sim.py",
    ]

    line_res = open_remote_vscode(remote, path="src/sim.py", line=42, launch=True)
    assert line_res["launched"] is True
    assert spawned[-1] == [
        "/usr/local/bin/code",
        "--remote",
        authority,
        "--goto",
        "/srv/projects/oscillator-study/src/sim.py:42",
    ]

    assert (
        launch_vscode_remote_target(
            remote,
            remote_path="srv/projects/oscillator-study/./src/sim.py",
            is_file=True,
            line=7,
        )
        is True
    )
    assert spawned[-1] == [
        "/usr/local/bin/code",
        "--remote",
        authority,
        "--goto",
        "/srv/projects/oscillator-study/src/sim.py:7",
    ]

    with pytest.raises(ValueError, match="outside workspace"):
        open_remote_vscode(remote, path="../secret.txt", launch=False)
    with pytest.raises(ValueError, match="outside workspace"):
        open_remote_vscode(remote, path="/etc/passwd", launch=False)

    monkeypatch.setenv("LEMMATA_NO_LAUNCH_VSCODE", "1")
    suppressed = open_remote_vscode(remote, view="workspace", launch=True)
    assert suppressed["launched"] is False
    assert len(spawned) == 4

    monkeypatch.setattr("lemmata_cli.vscode_workspace.find_vscode_cli", lambda: None)
    monkeypatch.setattr("lemmata_cli.vscode_workspace.sys.platform", "darwin")
    monkeypatch.setattr(
        "lemmata_cli.vscode_workspace.shutil.which",
        lambda name: "/usr/bin/open" if name == "open" else None,
    )
    assert launch_vscode_remote_target(remote) is True
    assert spawned[-1] == [
        "/usr/bin/open",
        f"vscode://vscode-remote/{authority}/srv/projects/oscillator-study",
    ]
