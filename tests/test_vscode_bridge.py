from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BRIDGE_SOURCE = REPO_ROOT / "vscode-extension" / "src" / "pythonBridge.ts"
ESBUILD_BIN = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"
REPO_VENV = REPO_ROOT / ".venv"
STRIPPED_MACOS_GUI_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"

NODE_RUNNER_SCRIPT = """
const { PythonWorkbenchBridge } = require(process.argv[2]);

async function main() {
  const workspaceRoot = process.argv[3];
  const extensionPath = process.argv[4];
  const method = process.argv[5];
  const params = JSON.parse(process.argv[6]);
  const explicitPythonPath = process.argv[7] || undefined;

  const bridge = new PythonWorkbenchBridge(
    workspaceRoot,
    extensionPath,
    explicitPythonPath,
  );
  try {
    const result = await bridge.call(method, params);
    process.stdout.write(JSON.stringify({ ok: true, result }) + '\\n');
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    process.stdout.write(JSON.stringify({ ok: false, error: message }) + '\\n');
  } finally {
    bridge.dispose();
  }
}

main().catch((err) => {
  process.stderr.write((err && err.stack) || String(err));
  process.exit(2);
});
""".lstrip()


@dataclass(frozen=True)
class BridgeBundle:
    node_bin: str
    bundle_js: Path
    runner_js: Path


@dataclass(frozen=True)
class BridgeCallOutcome:
    result: dict[str, Any] | None
    error: str | None


@dataclass(frozen=True)
class SimulatedInstall:
    workspace_root: Path
    extension_path: Path
    fake_home: Path
    acpira_home: Path


def _repo_venv_python() -> str:
    candidate = REPO_VENV / "bin" / "python"
    if not (candidate.exists() or candidate.is_symlink()):
        pytest.skip(f"Repo virtualenv python not found at {candidate}")
    return os.path.abspath(candidate)


def _package_source_paths() -> list[str]:
    return [
        str(p.resolve())
        for p in sorted((REPO_ROOT / "packages").glob("*/src"))
        if p.is_dir()
    ]


@pytest.fixture(scope="module")
def compiled_bridge(tmp_path_factory: pytest.TempPathFactory) -> BridgeBundle:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node executable is required to run PythonWorkbenchBridge integration tests")
    if not ESBUILD_BIN.is_file():
        pytest.skip(f"esbuild binary not found at {ESBUILD_BIN}")

    build_dir = tmp_path_factory.mktemp("vscode_bridge_bundle")
    bundle_js = build_dir / "pythonBridge.cjs"
    runner_js = build_dir / "runBridge.cjs"

    proc = subprocess.run(
        [
            str(ESBUILD_BIN),
            str(BRIDGE_SOURCE),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--target=node18",
            f"--outfile={bundle_js}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"esbuild failed bundling {BRIDGE_SOURCE} (rc={proc.returncode}):\n{proc.stderr}"
        )

    runner_js.write_text(NODE_RUNNER_SCRIPT, encoding="utf-8")
    return BridgeBundle(node_bin=node_bin, bundle_js=bundle_js, runner_js=runner_js)


def _create_simulated_install(tmp_path: Path) -> SimulatedInstall:
    workspace_root = tmp_path / "physics-paper"
    workspace_venv_bin = workspace_root / ".venv" / "bin"
    workspace_venv_bin.mkdir(parents=True)

    stub_python = workspace_venv_bin / "python"
    stub_python.write_text(
        "#!/bin/sh\n"
        'echo "Traceback (most recent call last):" >&2\n'
        'echo "  File \\"<string>\\", line 1, in <module>" >&2\n'
        'echo "ModuleNotFoundError: No module named \'lemmata_cli\'" >&2\n'
        "exit 1\n",
        encoding="utf-8",
    )
    stub_python.chmod(0o755)

    extension_path = tmp_path / "vscode-ext" / "lemmata.lemmata-0.3.0"
    extension_path.mkdir(parents=True)

    fake_home = tmp_path / "home"
    fake_home.mkdir()

    acpira_home = tmp_path / "acpira-home"
    acpira_home.mkdir()

    return SimulatedInstall(
        workspace_root=workspace_root,
        extension_path=extension_path,
        fake_home=fake_home,
        acpira_home=acpira_home,
    )


def _clean_env(path_value: str, *, home: Path, acpira_home: Path) -> dict[str, str]:
    env: dict[str, str] = {
        "PATH": path_value,
        "HOME": str(home),
        "ACPIRA_HOME": str(acpira_home),
    }
    for key in ("LANG", "LC_ALL", "TMPDIR", "USER"):
        val = os.environ.get(key)
        if val:
            env[key] = val
    return env


def _invoke_bridge(
    bundle: BridgeBundle,
    *,
    workspace_root: Path,
    extension_path: Path,
    env: dict[str, str],
    method: str = "studies.list",
    params: dict[str, Any] | None = None,
    explicit_python_path: str = "",
) -> BridgeCallOutcome:
    proc = subprocess.run(
        [
            bundle.node_bin,
            str(bundle.runner_js),
            str(bundle.bundle_js),
            str(workspace_root),
            str(extension_path),
            method,
            json.dumps(params or {}),
            explicit_python_path,
        ],
        cwd=workspace_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Node bridge runner exited with code {proc.returncode}.\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )

    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise AssertionError(
            f"Expected single JSON envelope line from node runner, got:\n{proc.stdout}\n"
            f"stderr:\n{proc.stderr}"
        )

    payload = json.loads(lines[0])
    if payload.get("ok") is True:
        result = payload.get("result")
        if not isinstance(result, dict):
            raise AssertionError(f"Expected dict result from bridge.call, got {type(result)!r}: {result!r}")
        return BridgeCallOutcome(result=result, error=None)

    error = payload.get("error")
    if not isinstance(error, str):
        raise AssertionError(f"Expected error string from rejected bridge.call, got {payload!r}")
    return BridgeCallOutcome(result=None, error=error)


@pytest.mark.integration
def test_bridge_discovers_lemmata_cli_from_acpira_workspace_bin_json(
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
) -> None:
    install = _create_simulated_install(tmp_path)
    repo_venv_python = _repo_venv_python()

    ws_bin_path = install.acpira_home / "plugins" / "lemmata" / "workspace_bin.json"
    ws_bin_path.parent.mkdir(parents=True, exist_ok=True)
    ws_bin_path.write_text(
        json.dumps(
            {
                "venv_bin": os.path.abspath(REPO_VENV / "bin"),
                "venv_python": repo_venv_python,
                "executables": {},
                "pythonpath": _package_source_paths(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    outcome = _invoke_bridge(
        compiled_bridge,
        workspace_root=install.workspace_root,
        extension_path=install.extension_path,
        env=_clean_env(
            STRIPPED_MACOS_GUI_PATH,
            home=install.fake_home,
            acpira_home=install.acpira_home,
        ),
    )

    assert outcome.error is None, outcome.error
    assert outcome.result is not None
    assert "studies" in outcome.result


@pytest.mark.integration
def test_bridge_discovers_lemmata_cli_from_uv_multiline_exec_wrapper_in_user_local_bin(
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
) -> None:
    install = _create_simulated_install(tmp_path)
    repo_venv_python = _repo_venv_python()

    lemmata_wrapper = install.fake_home / ".local" / "bin" / "lemmata"
    lemmata_wrapper.parent.mkdir(parents=True, exist_ok=True)
    lemmata_wrapper.write_text(
        f"#!/bin/sh\n'''exec' '{repo_venv_python}' \"$0\" \"$@\"\n' '''\n",
        encoding="utf-8",
    )
    lemmata_wrapper.chmod(0o755)

    outcome = _invoke_bridge(
        compiled_bridge,
        workspace_root=install.workspace_root,
        extension_path=install.extension_path,
        env=_clean_env(
            STRIPPED_MACOS_GUI_PATH,
            home=install.fake_home,
            acpira_home=install.acpira_home,
        ),
    )

    assert outcome.error is None, outcome.error
    assert outcome.result is not None
    assert "studies" in outcome.result


@pytest.mark.integration
def test_bridge_discovers_lemmata_cli_from_symlinked_lemmata_cli_on_path(
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
) -> None:
    install = _create_simulated_install(tmp_path)
    repo_venv_python = _repo_venv_python()

    tool_venv = tmp_path / "lemmata-tool-venv"
    tool_bin = tool_venv / "bin"
    tool_bin.mkdir(parents=True)
    for venv_entry in ("pyvenv.cfg", "lib", "lib64"):
        src = REPO_VENV / venv_entry
        if src.exists():
            (tool_venv / venv_entry).symlink_to(src)

    target_lemmata = tool_bin / "lemmata"
    target_lemmata.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    target_lemmata.chmod(0o755)
    (tool_bin / "python").symlink_to(repo_venv_python)

    path_bin = tmp_path / "path-bin"
    path_bin.mkdir()
    (path_bin / "lemmata").symlink_to(target_lemmata)

    outcome = _invoke_bridge(
        compiled_bridge,
        workspace_root=install.workspace_root,
        extension_path=install.extension_path,
        env=_clean_env(
            f"{path_bin}{os.pathsep}{STRIPPED_MACOS_GUI_PATH}",
            home=install.fake_home,
            acpira_home=install.acpira_home,
        ),
    )

    assert outcome.error is None, outcome.error
    assert outcome.result is not None
    assert "studies" in outcome.result


@pytest.mark.integration
def test_bridge_reports_clear_error_when_lemmata_cli_unavailable(
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
) -> None:
    install = _create_simulated_install(tmp_path)

    outcome = _invoke_bridge(
        compiled_bridge,
        workspace_root=install.workspace_root,
        extension_path=install.extension_path,
        env=_clean_env(
            STRIPPED_MACOS_GUI_PATH,
            home=install.fake_home,
            acpira_home=install.acpira_home,
        ),
    )

    assert outcome.result is None
    assert outcome.error is not None
    assert "lemmata.pythonPath" in outcome.error


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["direct", "setup", "update"])
def test_checkout_installs_shared_python_independent_of_source(
    mode: str,
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_cli.lifecycle import (
        install_lemmata_vscode_extension,
        load_stack_manifest,
        run_lifecycle,
    )

    if not shutil.which("uv"):
        pytest.skip("uv is required to install a checkout")
    install = _create_simulated_install(tmp_path)
    home = install.fake_home
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.setenv("UV_CACHE_DIR", str(home / "cache"))
    monkeypatch.delenv("UV_PROJECT_ENVIRONMENT", raising=False)
    code = tmp_path / "code"
    code.write_text("#!/bin/sh\nexit 0\n")
    code.chmod(0o755)

    def which(name: str) -> str | None:
        return str(code) if name == "code" else shutil.which(name)

    root = tmp_path / "cloud checkout"
    package = root / "src/lemmata_cli"
    package.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["uv_build>=0.8"]\nbuild-backend = "uv_build"\n'
        '[project]\nname = "lemmata"\nversion = "0.4.0"\n'
        '[tool.uv.build-backend]\nmodule-name = "lemmata_cli"\n'
        "[dependency-groups]\ndev = []\n"
    )
    (package / "__init__.py").touch()
    (package / "view_server.py").write_text(
        "def dispatch_canvas_rpc(ws, method, params): return {'source': 'shared'}\n"
        "def sanitize_json_payload(data): return data\n"
    )
    target_version = load_stack_manifest().lemmata_version
    vsix = root / f"vscode-extension/lemmata-{target_version}.vsix"
    vsix.parent.mkdir()
    vsix.touch()
    if mode == "update":
        service = package / "view_server.py"
        current = service.read_text()
        service.write_text(current.replace("shared", "old"))
        initial = install_lemmata_vscode_extension(
            lemmata_root=root, vsix_path=vsix, which_fn=which
        )
        assert initial.ok, initial.detail
        service.write_text(current)

    if mode == "direct":
        result = install_lemmata_vscode_extension(lemmata_root=root, vsix_path=vsix, which_fn=which)
        assert result.ok, result.detail
    else:
        options = dict(
            mode=mode,
            profile="vscode",
            lemmata_root=root,
            home_dir=home,
            local_bin=home / "bin",
            which_fn=which,
        )
        marker = home / ".local/share/lemmata/vscode-python"
        previous = marker.stat() if mode == "update" else None
        preview = run_lifecycle(**options, apply=False)
        assert any("shared Python" in action.step for action in preview.actions)
        assert (marker.stat() if marker.exists() else None) == previous
        plan = run_lifecycle(**options, apply=True)
        assert all(action.ok for action in plan.actions), plan

    root.rename(tmp_path / "unavailable")
    project = install.workspace_root
    if mode == "direct":
        shutil.rmtree(project / ".venv")
    else:
        (project / ".venv/bin/python").write_text("#!/bin/sh\ntouch attempted\nexit 1\n")
    (project / "lemmata_cli.py").write_text("raise ImportError('workspace shadow')\n")
    outcome = _invoke_bridge(
        compiled_bridge,
        workspace_root=project,
        extension_path=install.extension_path,
        env=_clean_env(STRIPPED_MACOS_GUI_PATH, home=home, acpira_home=install.acpira_home),
    )
    assert outcome.result == {"source": "shared"}, outcome.error
    assert not (project / "attempted").exists()
    assert (project / ".venv").exists() == (mode != "direct")


@pytest.mark.integration
def test_bridge_explicit_shared_workspace_order_and_stale_fallback(
    compiled_bridge: BridgeBundle,
    tmp_path: Path,
) -> None:
    install = _create_simulated_install(tmp_path)
    marker = install.fake_home / ".local/share/lemmata/vscode-python"
    marker.parent.mkdir(parents=True)
    explicit = tmp_path / "explicit"
    shared = tmp_path / "shared"
    project = install.workspace_root / ".venv/bin/python"
    for python, source in ((explicit, "explicit"), (shared, "shared"), (project, "project")):
        python.write_text(
            "#!/bin/sh\necho '{\"ready\":true}'\nread line\n"
            f"""echo '{{"id":1,"result":{{"source":"{source}"}}}}'\nread line\n"""
        )
        python.chmod(0o755)
    marker.write_text(f"{shared}\n")
    options = dict(
        workspace_root=install.workspace_root,
        extension_path=install.extension_path,
        env=_clean_env(
            STRIPPED_MACOS_GUI_PATH, home=install.fake_home, acpira_home=install.acpira_home
        ),
    )
    assert _invoke_bridge(
        compiled_bridge, **options, explicit_python_path=str(explicit)
    ).result == {"source": "explicit"}
    assert _invoke_bridge(compiled_bridge, **options).result == {"source": "shared"}
    marker.write_text(f"{tmp_path / 'missing'}\n")
    assert _invoke_bridge(compiled_bridge, **options).result == {"source": "project"}
    marker.write_text(f"{shared}\n")
    shared.write_text("#!/bin/sh\nexit 1\n")
    assert _invoke_bridge(compiled_bridge, **options).result == {"source": "project"}
    tool = install.fake_home / ".local/share/uv/tools/lemmata/bin/python"
    tool.parent.mkdir(parents=True)
    tool.symlink_to(explicit)
    marker.unlink()
    assert _invoke_bridge(compiled_bridge, **options).result == {"source": "explicit"}
    tool.unlink()
    (install.workspace_root / "untrusted").symlink_to(explicit)
    marker.write_text("untrusted\n")
    assert _invoke_bridge(compiled_bridge, **options).result == {"source": "project"}
