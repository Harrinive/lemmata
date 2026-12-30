"""Unit tests for the local UI VS Code Acpira bridge companion packaging, installer, doctor, and CI."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
import yaml
from lemmata_cli.doctor import run_doctor
from lemmata_cli.lifecycle import install_lemmata_vscode_extension

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_fake_wheel_root(tmp_path: Path) -> Path:
    root = tmp_path / "site-packages" / "lemmata_cli" / "_bundled"
    root.mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "stack.yaml", root / "stack.yaml")
    return root


def _make_fake_repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy2(REPO_ROOT / "stack.yaml", root / "stack.yaml")
    (root / "pyproject.toml").write_text('[project]\nname = "lemmata"\nversion = "0.6.1"\n', encoding="utf-8")
    (root / ".venv").mkdir()
    return root


def _load_release_readiness_module():
    spec = importlib.util.spec_from_file_location(
        "check_release_readiness_bridge_test",
        REPO_ROOT / "scripts" / "check_release_readiness.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.unit
def test_bridge_manifest_invariants_and_release_readiness() -> None:
    stack = yaml.safe_load((REPO_ROOT / "stack.yaml").read_text(encoding="utf-8"))
    expected_version = str(stack["lemmata_version"])
    main_pkg = json.loads((REPO_ROOT / "vscode-extension" / "package.json").read_text(encoding="utf-8"))
    bridge_pkg = json.loads(
        (REPO_ROOT / "vscode-extension" / "bridge" / "package.json").read_text(encoding="utf-8")
    )

    assert bridge_pkg["name"] == "lemmata-bridge"
    assert bridge_pkg["publisher"] == "lemmata"
    assert bridge_pkg["version"] == expected_version == main_pkg["version"]
    assert bridge_pkg["license"] == "MIT"
    assert bridge_pkg["extensionKind"] == ["ui"]
    assert bridge_pkg["capabilities"]["untrustedWorkspaces"]["supported"] is False
    assert set(bridge_pkg["activationEvents"]) == {
        "onCommand:_lemmata.acpiraBridge.request",
        "onCommand:_lemmata.acpiraBridge.ping",
    }
    assert "commands" not in bridge_pkg.get("contributes", {})
    assert not bridge_pkg.get("dependencies")
    assert bridge_pkg["main"] == "./dist/extension.js"

    release_mod = _load_release_readiness_module()
    assert release_mod.check_licensing() == []
    assert release_mod.check_versions_and_pyproject() == []


@pytest.mark.unit
def test_install_vscode_extension_installs_bridge_first_from_local_and_explicit_vsix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = tmp_path / "home"
    wheel_root = _make_fake_wheel_root(tmp_path)
    calls: list[list[str]] = []

    def _ok_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="Extension installed", stderr="")

    # 1. Explicit --vsix with sibling lemmata-bridge-<ver>.vsix installs bridge first, then main.
    drop_dir = tmp_path / "drop"
    drop_dir.mkdir()
    main_vsix = drop_dir / "lemmata-0.6.1.vsix"
    bridge_vsix = drop_dir / "lemmata-bridge-0.6.1.vsix"
    main_vsix.write_bytes(b"PK\x03\x04main")
    bridge_vsix.write_bytes(b"PK\x03\x04bridge")

    res = install_lemmata_vscode_extension(
        version="0.6.1",
        vsix_path=main_vsix,
        home_dir=home,
        force=True,
        lemmata_root=wheel_root,
        os_name="linux",
        which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
        runner=_ok_runner,
    )
    assert res.ok is True
    assert res.source == "explicit-vsix"
    assert res.bridge_installed is True
    assert res.bridge_target == str(bridge_vsix.resolve())
    assert "lemmata.lemmata-bridge" in res.detail

    install_calls = [c for c in calls if "--install-extension" in c]
    assert install_calls == [
        ["/usr/bin/code", "--install-extension", str(bridge_vsix.resolve()), "--force"],
        ["/usr/bin/code", "--install-extension", str(main_vsix.resolve()), "--force"],
    ]

    # 2. Local repo prebuilt VSIXs under vscode-extension/ and vscode-extension/bridge/.
    calls.clear()
    ext_dir = wheel_root / "vscode-extension"
    bridge_dir = ext_dir / "bridge"
    bridge_dir.mkdir(parents=True)
    local_main = ext_dir / "lemmata-0.6.1.vsix"
    local_bridge = bridge_dir / "lemmata-bridge-0.6.1.vsix"
    local_main.write_bytes(b"PK\x03\x04local-main")
    local_bridge.write_bytes(b"PK\x03\x04local-bridge")

    res_local = install_lemmata_vscode_extension(
        version="0.6.1",
        home_dir=home,
        lemmata_root=wheel_root,
        os_name="linux",
        which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
        runner=_ok_runner,
    )
    assert res_local.ok is True
    assert res_local.source == "local-vsix"
    assert res_local.bridge_installed is True
    install_calls = [c for c in calls if "--install-extension" in c]
    assert install_calls == [
        ["/usr/bin/code", "--install-extension", str(local_bridge)],
        ["/usr/bin/code", "--install-extension", str(local_main)],
    ]


@pytest.mark.unit
def test_install_vscode_extension_github_release_verifies_both_sha256_and_orders_bridge_first(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    wheel_root = _make_fake_wheel_root(tmp_path)
    main_bytes = b"PK\x03\x04main-release-payload"
    bridge_bytes = b"PK\x03\x04bridge-release-payload"
    main_sha = hashlib.sha256(main_bytes).hexdigest()
    bridge_sha = hashlib.sha256(bridge_bytes).hexdigest()

    calls: list[list[str]] = []

    def _ok_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("lemmata-0.6.1.vsix"):
            return httpx.Response(200, content=main_bytes)
        if req.url.path.endswith("lemmata-bridge-0.6.1.vsix"):
            return httpx.Response(200, content=bridge_bytes)
        if req.url.path.endswith("SHA256SUMS"):
            return httpx.Response(
                200,
                text=f"{main_sha}  lemmata-0.6.1.vsix\n{bridge_sha}  lemmata-bridge-0.6.1.vsix\n",
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        res = install_lemmata_vscode_extension(
            version="0.6.1",
            home_dir=home,
            lemmata_root=wheel_root,
            os_name="linux",
            which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
            runner=_ok_runner,
            http_client=client,
        )

    assert res.ok is True
    assert res.source == "github-release"
    assert res.bridge_installed is True
    install_calls = [c for c in calls if "--install-extension" in c]
    assert len(install_calls) == 2
    assert install_calls[0][2].endswith("lemmata-bridge-0.6.1.vsix")
    assert install_calls[1][2].endswith("lemmata-0.6.1.vsix")

    # Tampered bridge SHA256 must fail closed before running any `code --install-extension`.
    calls.clear()

    def _tampered_bridge_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("lemmata-0.6.1.vsix"):
            return httpx.Response(200, content=main_bytes)
        if req.url.path.endswith("lemmata-bridge-0.6.1.vsix"):
            return httpx.Response(200, content=bridge_bytes)
        if req.url.path.endswith("SHA256SUMS"):
            return httpx.Response(
                200,
                text=f"{main_sha}  lemmata-0.6.1.vsix\n{'f' * 64}  lemmata-bridge-0.6.1.vsix\n",
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(_tampered_bridge_handler)) as client:
        bad = install_lemmata_vscode_extension(
            version="0.6.1",
            home_dir=home,
            lemmata_root=wheel_root,
            os_name="linux",
            which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
            runner=_ok_runner,
            http_client=client,
        )

    assert bad.ok is False
    assert "sha256 mismatch" in bad.detail.lower()
    assert "lemmata-bridge-0.6.1.vsix" in bad.detail
    assert not calls


@pytest.mark.unit
@pytest.mark.parametrize("bridge_rc", [0, 1])
def test_install_vscode_extension_tolerates_remote_ssh_ui_skip(
    tmp_path: Path,
    bridge_rc: int,
) -> None:
    home = tmp_path / "home"
    wheel_root = _make_fake_wheel_root(tmp_path)
    drop = tmp_path / "drop"
    drop.mkdir()
    main_vsix = drop / "lemmata-0.6.1.vsix"
    bridge_vsix = drop / "lemmata-bridge-0.6.1.vsix"
    main_vsix.write_bytes(b"PK\x03\x04main")
    bridge_vsix.write_bytes(b"PK\x03\x04bridge")

    seen: list[list[str]] = []

    def _remote_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        if "--install-extension" in cmd and "lemmata-bridge" in cmd[2]:
            return subprocess.CompletedProcess(
                cmd,
                bridge_rc,
                stdout="",
                stderr=(
                    "Cannot install the 'lemmata.lemmata-bridge' extension because "
                    "it is declared to not run in this setup."
                ),
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="Installed lemmata.lemmata", stderr="")

    res = install_lemmata_vscode_extension(
        version="0.6.1",
        vsix_path=main_vsix,
        home_dir=home,
        lemmata_root=wheel_root,
        os_name="linux",
        which_fn=lambda name: "/usr/bin/code" if name == "code" else None,
        runner=_remote_runner,
    )
    assert res.ok is True
    assert res.bridge_installed is False
    assert "remote-ssh" in res.bridge_detail.lower()
    assert (home / ".local/share/lemmata/vscode-python").is_file()
    install_calls = [c for c in seen if "--install-extension" in c]
    assert len(install_calls) == 2


@pytest.mark.unit
def test_install_vscode_extension_local_build_packages_both_extensions(tmp_path: Path) -> None:
    home = tmp_path / "home"
    repo_root = _make_fake_repo_root(tmp_path)
    ext_dir = repo_root / "vscode-extension"
    bridge_dir = ext_dir / "bridge"
    bridge_dir.mkdir(parents=True)
    (ext_dir / "package.json").write_text('{"name":"lemmata","version":"0.6.1"}\n', encoding="utf-8")
    (bridge_dir / "package.json").write_text(
        '{"name":"lemmata-bridge","version":"0.6.1"}\n', encoding="utf-8"
    )

    seen_cmds: list[tuple[list[str], Path | None]] = []

    def _build_runner(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess[str]:
        seen_cmds.append((cmd, cwd))
        if cmd == ["npm", "run", "package"] and cwd == ext_dir:
            (ext_dir / "lemmata-0.6.1.vsix").write_bytes(b"PK\x03\x04built-main")
        elif cmd == ["npm", "run", "package"] and cwd == bridge_dir:
            (bridge_dir / "lemmata-bridge-0.6.1.vsix").write_bytes(b"PK\x03\x04built-bridge")
        elif cmd[:2] == ["/usr/bin/uv", "venv"]:
            venv_bin = Path(cmd[-1]) / "bin"
            venv_bin.mkdir(parents=True, exist_ok=True)
            (venv_bin / "python").symlink_to(sys.executable)
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404, request=r))) as client:
        res = install_lemmata_vscode_extension(
            version="0.6.1",
            home_dir=home,
            lemmata_root=repo_root,
            os_name="linux",
            which_fn=lambda name: f"/usr/bin/{name}" if name in {"code", "npm", "uv"} else None,
            runner=_build_runner,
            http_client=client,
        )

    assert res.ok is True
    assert res.source == "local-build"
    assert res.bridge_installed is True
    assert (["npm", "run", "build"], bridge_dir) in seen_cmds
    assert (["npm", "run", "package"], bridge_dir) in seen_cmds
    install_calls = [cmd for cmd, _ in seen_cmds if "--install-extension" in cmd]
    assert install_calls[0][2].endswith("lemmata-bridge-0.6.1.vsix")
    assert install_calls[1][2].endswith("lemmata-0.6.1.vsix")


@pytest.mark.unit
def test_doctor_checks_lemmata_vscode_bridge_companion(tmp_path: Path) -> None:
    def _run_with_ext_dirs(ext_dirs: tuple[str, ...], role: str = "laptop") -> dict[str, object]:
        vdir = tmp_path / f"vscode_{'_'.join(ext_dirs) or 'empty'}_{role}"
        vdir.mkdir(parents=True, exist_ok=True)
        for name in ext_dirs:
            (vdir / name).mkdir(exist_ok=True)
        checks = run_doctor(
            role=role,  # type: ignore[arg-type]
            os_name="linux",
            acpira_home=tmp_path / ".acpira",
            ssh_config_path=tmp_path / "no-ssh",
            zotero_db_path=tmp_path / "no-zot",
            vscode_extensions_dir=vdir,
            which_fn=lambda _name: None,
        )
        return {c.name: c for c in checks}

    # 1. Main installed locally without bridge -> warn with actionable install hint.
    missing_bridge = _run_with_ext_dirs(("lemmata.lemmata-0.6.1",))
    chk = missing_bridge["VS Code Acpira bridge"]
    assert chk.status == "warn"  # type: ignore[attr-defined]
    assert "lemmata.lemmata-bridge" in chk.detail  # type: ignore[attr-defined]
    assert "lemmata install-vscode-extension" in chk.detail  # type: ignore[attr-defined]
    assert "Remote-SSH" in chk.detail  # type: ignore[attr-defined]

    # 2. Both main and bridge installed -> ok.
    both = _run_with_ext_dirs(("lemmata.lemmata-0.6.1", "lemmata.lemmata-bridge-0.6.1"))
    assert both["VS Code Acpira bridge"].status == "ok"  # type: ignore[attr-defined]

    # 3. Only bridge installed (no prefix confusion with `lemmata.lemmata-`!) -> ok.
    bridge_only = _run_with_ext_dirs(("lemmata.lemmata-bridge-0.6.1",))
    assert bridge_only["VS Code Acpira bridge"].status == "ok"  # type: ignore[attr-defined]

    # 4. Neither Lemmata extension installed -> check omitted.
    neither = _run_with_ext_dirs(("hotic.acpira-2.2.4",))
    assert "VS Code Acpira bridge" not in neither

    # 5. Server role -> check omitted.
    server = _run_with_ext_dirs(("lemmata.lemmata-0.6.1",), role="server")
    assert "VS Code Acpira bridge" not in server


@pytest.mark.unit
def test_ci_and_release_workflows_cover_bridge_companion() -> None:
    ci_raw = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    ci_yaml = yaml.safe_load(ci_raw)
    vs_steps = ci_yaml["jobs"]["vscode-extension"]["steps"]
    assert any(
        s.get("working-directory") == "vscode-extension" and "npm test" in str(s.get("run", ""))
        for s in vs_steps
    )
    bridge_ci_steps = [
        s for s in vs_steps if s.get("working-directory") == "vscode-extension/bridge"
    ]
    assert len(bridge_ci_steps) == 1
    bridge_run = bridge_ci_steps[0]["run"]
    assert "npm run typecheck" in bridge_run
    assert "npm run build" in bridge_run
    assert "npm test" in bridge_run

    rel_raw = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    rel_yaml = yaml.safe_load(rel_raw)
    build_steps = rel_yaml["jobs"]["build-and-verify"]["steps"]
    assert any(s.get("working-directory") == "vscode-extension/bridge" for s in build_steps)

    # Release workflow publishes lemmata-bridge BEFORE lemmata on both Marketplace and Open VSX.
    publish_steps = rel_yaml["jobs"]["publish-vscode"]["steps"]
    for step_name in ("Publish to VS Code Marketplace", "Publish to Open VSX"):
        step = next(s for s in publish_steps if s.get("name") == step_name)
        script = step["run"]
        bridge_pos = script.index("lemmata-bridge-")
        main_pos = script.index("dist/vscode/lemmata-${{")
        assert bridge_pos < main_pos, f"{step_name} must publish bridge before main extension"
