"""Unified declarative stack packaging and lifecycle (`lemmata setup`, `lemmata status`, `lemmata update`).

Reads `stack.yaml` as the single source of truth across desktop laptops and remote Linux
agent servers, combining local environment health with live/cached Upstream Repo Radar
alerts and swap playbooks.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml
from lemmata_upstream.registry import load_registry, resolve_registry_path, resolve_status_path
from pydantic import BaseModel, Field

from lemmata_cli.client_config import (
    ClientSelector,
    ConfigScope,
    _atomic_write_text,
    parse_client_selector,
    register_mcp_clients,
)
from lemmata_cli.doctor import DoctorCheck, run_doctor
from lemmata_cli.paths import find_lemmata_root, find_venv_bin
from lemmata_cli.plugins_installer import install_acpira_plugins

CommandRunner = Callable[[list[str], Path | None], subprocess.CompletedProcess[str]]
SetupProfile = Literal["core", "vscode", "acpira", "full"]
LEMMATA_GITHUB_REPO = "Harrinive/lemmata"
LEMMATA_VSCODE_EXTENSION_ID = "lemmata.lemmata"
LEMMATA_VSCODE_BRIDGE_EXTENSION_ID = "lemmata.lemmata-bridge"


class ShellSpec(BaseModel):
    name: str = "acpira"
    repo: str = "hotic/acpira"
    pinned_version: str = "v2.2.4"
    license: str = "MIT"
    tracked_issues: list[str] = Field(default_factory=list)


class VsCodeExtensionSpec(BaseModel):
    id: str
    purpose: str = ""


def _default_roles() -> list[Literal["laptop", "server"]]:
    return ["laptop", "server"]


class AcpAdapterSpec(BaseModel):
    package: str
    cli: str
    roles: list[Literal["laptop", "server"]] = Field(default_factory=_default_roles)


class UvToolSpec(BaseModel):
    name: str
    spec: str
    repo: str | None = None
    optional: bool = False
    roles: list[Literal["laptop", "server"]] = Field(default_factory=_default_roles)
    purpose: str = ""


class AcpiraPluginsSpec(BaseModel):
    active: list[str] = Field(default_factory=lambda: ["lemmata"])
    prune_legacy: list[str] = Field(default_factory=list)


class StackManifest(BaseModel):
    schema_version: int = 1
    lemmata_version: str = "0.7.0"
    shell: ShellSpec = Field(default_factory=ShellSpec)
    vscode_extensions: list[VsCodeExtensionSpec] = Field(default_factory=list)
    acp_adapters: list[AcpAdapterSpec] = Field(default_factory=list)
    uv_tools: list[UvToolSpec] = Field(default_factory=list)
    workspace_executables: list[str] = Field(default_factory=list)
    acpira_plugins: AcpiraPluginsSpec = Field(default_factory=AcpiraPluginsSpec)


class UpstreamAlert(BaseModel):
    repo: str
    capability: str
    role: str
    health: str
    detail: str
    swap_playbook: str | None = None


class TrackedIssueSummary(BaseModel):
    repo: str
    number: int
    title: str
    url: str
    status: str
    shim_flags: list[str] = Field(default_factory=list)


class UnifiedStatusReport(BaseModel):
    lemmata_version: str
    os_name: str
    checks: list[DoctorCheck] = Field(default_factory=list)
    ok_count: int = 0
    warn_count: int = 0
    missing_count: int = 0
    upstream_generated_at: str | None = None
    upstream_offline: bool | None = None
    upstream_summary: dict[str, int] = Field(default_factory=dict)
    upstream_alerts: list[UpstreamAlert] = Field(default_factory=list)
    tracked_issues: list[TrackedIssueSummary] = Field(default_factory=list)


class PlannedAction(BaseModel):
    step: str
    category: str
    command: list[str] = Field(default_factory=list)
    detail: str = ""
    optional: bool = False
    executed: bool = False
    ok: bool = True
    output: str = ""


class LifecyclePlan(BaseModel):
    mode: Literal["setup", "update"]
    role: Literal["laptop", "server"]
    profile: SetupProfile = "full"
    os_name: str
    install_source: Literal["repo", "wheel"] = "repo"
    applied: bool = False
    actions: list[PlannedAction] = Field(default_factory=list)
    upstream_alerts: list[UpstreamAlert] = Field(default_factory=list)
    human_next_steps: list[str] = Field(default_factory=list)


class VsixInstallResult(BaseModel):
    ok: bool
    source: str
    target: str = ""
    detail: str = ""
    code_cli: str = ""
    bridge_installed: bool = False
    bridge_target: str = ""
    bridge_detail: str = ""


def load_stack_manifest(path: Path | None = None) -> StackManifest:
    """Load and validate `stack.yaml` from the harness root."""
    manifest_path = path or (find_lemmata_root() / "stack.yaml")
    if not manifest_path.is_file():
        return StackManifest()
    raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
    return StackManifest.model_validate(raw)


def _default_runner(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def resolve_machine_role(
    role: str,
    *,
    os_name: str | None = None,
) -> Literal["laptop", "server"]:
    """Validate and resolve a `--role` CLI option (`auto`, `laptop`, or `server`)."""
    norm = role.strip().lower()
    if norm in {"laptop", "server"}:
        return norm  # type: ignore[return-value]
    if norm == "auto":
        resolved_os = (os_name or platform.system()).lower()
        if resolved_os in {"darwin", "windows"} or bool(
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
        ):
            return "laptop"
        return "server"
    raise ValueError(f"Invalid role '{role}'. Expected 'auto', 'laptop', or 'server'.")


def is_bundled_wheel_install(lemmata_root: Path) -> bool:
    """Return True when running from an installed wheel's `_bundled` directory (not a repo checkout)."""
    if lemmata_root.name == "_bundled":
        return True
    return not (lemmata_root / "pyproject.toml").is_file() and not (lemmata_root / ".venv").is_dir()


def _owned_uv_tool_python(root: Path, uv: str, runner: CommandRunner) -> Path | None:
    prefix = Path(sys.prefix).resolve()
    if root != Path(__file__).resolve().parent / "_bundled" or not root.is_relative_to(prefix):
        return None
    try:
        receipt = tomllib.loads((prefix / "uv-receipt.toml").read_text())
        requirements = receipt["tool"]["requirements"]
        if not requirements or requirements[0].get("name") != "lemmata":
            return None
        result = runner([uv, "tool", "dir"], None)
        tool_dir = Path(result.stdout.strip())
        if result.returncode or not tool_dir.is_absolute() or (tool_dir / "lemmata").resolve() != prefix:
            return None
        python = prefix / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        return python if python.is_file() else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        return None


def resolve_setup_profile(profile: str) -> SetupProfile:
    """Validate and normalize a `--profile` CLI option (`core`, `vscode`, `acpira`, or `full`)."""
    norm = profile.strip().lower()
    if norm in {"core", "vscode", "acpira", "full"}:
        return norm  # type: ignore[return-value]
    raise ValueError(
        f"Invalid profile '{profile}'. Expected 'core', 'vscode', 'acpira', or 'full'."
    )


def _detect_vscode_cli(
    which_fn: Callable[[str], str | None] = shutil.which,
    *,
    os_name: str | None = None,
) -> str | None:
    on_path = which_fn("code")
    if on_path:
        return on_path
    resolved_os = (os_name or platform.system()).lower()
    if resolved_os == "darwin":
        mac_code = Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")
        if mac_code.is_file():
            return str(mac_code)
    if resolved_os == "windows":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            win_code = Path(local_app_data) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd"
            if win_code.is_file():
                return str(win_code)
    return None


def _parse_sha256sums_for_file(text: str, filename: str) -> str | None:
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        digest, name = parts[0].lower(), parts[-1].lstrip("*")
        if Path(name).name == filename and len(digest) == 64:
            return digest
    return None


def _prepare_vscode_python(
    root: Path,
    home: Path,
    uv: str | None,
    run: CommandRunner,
) -> Path:
    python = Path(sys.executable).absolute()
    if not is_bundled_wheel_install(root):
        if not uv:
            raise OSError("Install uv to prepare the shared Lemmata environment from a checkout.")
        venv = home / ".local/share/lemmata/vscode-venv"
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        commands = [
            [uv, "venv", "--no-project", "--allow-existing", "--python", sys.executable, str(venv)],
            [
                uv,
                "pip",
                "install",
                "--python",
                str(python),
                "--reinstall-package",
                "lemmata",
                str(root),
            ],
        ]
        for command in commands:
            result = run(command, root)
            if result.returncode:
                raise OSError((result.stderr or result.stdout or "uv failed").strip()[-400:])

    probe = "from lemmata_cli.view_server import dispatch_canvas_rpc, sanitize_json_payload"
    result = run([str(python), "-I", "-c", probe], None)
    if result.returncode:
        raise OSError(f"{python} cannot load Lemmata. {(result.stderr or '').strip()[-300:]}")
    return python


def _is_remote_ui_extension_skip(proc: subprocess.CompletedProcess[str]) -> bool:
    """Return True when VS Code skipped installing a `ui`-only VSIX inside a Remote-SSH terminal."""
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).lower()
    markers = (
        "not run in this setup",
        "cannot be installed in remote",
        "can only be installed locally",
        "only runs locally",
        "extensionkind",
        "ui extension",
        "skipping extension",
    )
    if any(marker in combined for marker in markers):
        return True
    in_remote_ssh = bool(
        os.environ.get("SSH_CONNECTION")
        and (os.environ.get("VSCODE_IPC_HOOK_CLI") or os.environ.get("REMOTE_CONTAINERS"))
    )
    return in_remote_ssh and "cannot install" in combined


def _find_sibling_bridge_vsix(main_vsix: Path, target_version: str) -> Path | None:
    """Locate a companion `lemmata-bridge-*.vsix` adjacent to a main `lemmata-*.vsix`."""
    if main_vsix.name.startswith("lemmata-bridge"):
        return None
    names: list[str] = [f"lemmata-bridge-{target_version}.vsix"]
    if main_vsix.name.startswith("lemmata-") and main_vsix.name.endswith(".vsix"):
        inferred_ver = main_vsix.name.removeprefix("lemmata-").removesuffix(".vsix")
        inferred_name = f"lemmata-bridge-{inferred_ver}.vsix"
        if inferred_ver and inferred_name not in names:
            names.append(inferred_name)
    for directory in (main_vsix.parent, main_vsix.parent / "bridge"):
        for name in names:
            candidate = directory / name
            if candidate.is_file() and candidate.resolve() != main_vsix.resolve():
                return candidate
    return None


def install_lemmata_vscode_extension(
    *,
    version: str | None = None,
    vsix_path: Path | None = None,
    home_dir: Path | None = None,
    force: bool = False,
    lemmata_root: Path | None = None,
    os_name: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner | None = None,
    http_client: httpx.Client | None = None,
    release_repo: str = LEMMATA_GITHUB_REPO,
) -> VsixInstallResult:
    """Install the Lemmata VS Code extension (and local UI Acpira bridge companion when present).

    Resolution order:
    1. Explicit `vsix_path` (plus sibling `lemmata-bridge-<ver>.vsix` if present)
    2. Local repo build `<lemmata_root>/vscode-extension/lemmata-<version>.vsix` (and bridge VSIX)
    3. Prebuilt GitHub Release assets `lemmata-bridge-<version>.vsix` + `lemmata-<version>.vsix`
       (verified against `SHA256SUMS` when present)
    4. Local `npm` build when running inside a source checkout with `npm` on PATH
    Missing pinned assets return an error; no unversioned Marketplace fallback.
    """
    root = (lemmata_root or find_lemmata_root()).resolve()
    manifest = load_stack_manifest(root / "stack.yaml")
    target_version = (version or manifest.lemmata_version).lstrip("v")
    vsix_filename = f"lemmata-{target_version}.vsix"
    bridge_vsix_filename = f"lemmata-bridge-{target_version}.vsix"

    code_cli = _detect_vscode_cli(which_fn, os_name=os_name)
    if not code_cli:
        return VsixInstallResult(
            ok=False,
            source="missing-vscode",
            detail="VS Code `code` CLI not found on PATH. Install VS Code and enable the `code` shell command.",
        )

    exec_cmd = runner or _default_runner

    def _run_code_install(
        target: str,
        source_label: str,
        *,
        bridge_target: str | None = None,
        bridge_note: str = "",
    ) -> VsixInstallResult:
        home = (home_dir or Path.home()).expanduser().absolute()
        try:
            python = _prepare_vscode_python(root, home, which_fn("uv"), exec_cmd)
        except (OSError, subprocess.SubprocessError) as exc:
            return VsixInstallResult(
                ok=False,
                source=source_label,
                target=target,
                code_cli=code_cli,
                bridge_target=bridge_target or "",
                detail=f"Failed to prepare shared Lemmata Python: {exc}",
            )

        bridge_installed = False
        bridge_detail = bridge_note
        if bridge_target:
            bridge_cmd = [code_cli, "--install-extension", bridge_target]
            if force:
                bridge_cmd.append("--force")
            try:
                bridge_proc = exec_cmd(bridge_cmd, None)
            except (OSError, subprocess.SubprocessError) as exc:
                return VsixInstallResult(
                    ok=False,
                    source=source_label,
                    target=target,
                    code_cli=code_cli,
                    bridge_installed=False,
                    bridge_target=bridge_target,
                    bridge_detail=str(exc),
                    detail=f"Failed to install bridge companion extension: {exc}",
                )
            if bridge_proc.returncode == 0:
                if _is_remote_ui_extension_skip(bridge_proc):
                    bridge_installed = False
                    bridge_detail = (
                        "Skipped UI-only bridge companion in Remote-SSH host "
                        "(install locally on your laptop for Remote-SSH Acpira relay)"
                    )
                else:
                    bridge_installed = True
                    bridge_detail = f"Installed {LEMMATA_VSCODE_BRIDGE_EXTENSION_ID}"
            elif _is_remote_ui_extension_skip(bridge_proc):
                bridge_installed = False
                bridge_detail = (
                    "Skipped UI-only bridge companion in Remote-SSH host "
                    "(install locally on your laptop for Remote-SSH Acpira relay)"
                )
            else:
                bridge_err = (
                    bridge_proc.stderr or bridge_proc.stdout or "Bridge extension installation failed"
                ).strip()[:280]
                return VsixInstallResult(
                    ok=False,
                    source=source_label,
                    target=target,
                    code_cli=code_cli,
                    bridge_installed=False,
                    bridge_target=bridge_target,
                    bridge_detail=bridge_err,
                    detail=f"Failed to install bridge companion extension: {bridge_err}",
                )

        cmd = [code_cli, "--install-extension", target]
        if force:
            cmd.append("--force")
        try:
            proc = exec_cmd(cmd, None)
            if proc.returncode == 0:
                _atomic_write_text(home / ".local/share/lemmata/vscode-python", f"{python}\n")
        except (OSError, subprocess.SubprocessError) as exc:
            return VsixInstallResult(
                ok=False,
                source=source_label,
                target=target,
                code_cli=code_cli,
                bridge_installed=bridge_installed,
                bridge_target=bridge_target or "",
                bridge_detail=bridge_detail,
                detail=str(exc),
            )
        if proc.returncode == 0:
            detail = f"Installed from {source_label}. Shared Lemmata Python: {python}"
            if bridge_installed:
                detail += f". Bridge companion: {LEMMATA_VSCODE_BRIDGE_EXTENSION_ID}"
            elif bridge_detail:
                detail += f". {bridge_detail}"
        else:
            detail = (proc.stderr or proc.stdout or "VS Code installation failed").strip()[:280]
        return VsixInstallResult(
            ok=proc.returncode == 0,
            source=source_label,
            target=target,
            code_cli=code_cli,
            detail=detail,
            bridge_installed=bridge_installed,
            bridge_target=bridge_target or "",
            bridge_detail=bridge_detail,
        )

    # 1. Explicit local .vsix
    if vsix_path is not None:
        resolved_vsix = vsix_path.expanduser().resolve()
        if not resolved_vsix.is_file():
            return VsixInstallResult(
                ok=False,
                source="explicit-vsix",
                target=str(resolved_vsix),
                code_cli=code_cli,
                detail=f"VSIX file not found: {resolved_vsix}",
            )
        sibling_bridge = _find_sibling_bridge_vsix(resolved_vsix, target_version)
        return _run_code_install(
            str(resolved_vsix),
            "explicit-vsix",
            bridge_target=str(sibling_bridge) if sibling_bridge is not None else None,
        )

    # 2. Local prebuilt .vsix inside repo checkout
    local_vsix = root / "vscode-extension" / vsix_filename
    if local_vsix.is_file():
        local_bridge: Path | None = None
        for cand in (
            root / "vscode-extension" / "bridge" / bridge_vsix_filename,
            root / "vscode-extension" / bridge_vsix_filename,
        ):
            if cand.is_file():
                local_bridge = cand
                break
        return _run_code_install(
            str(local_vsix),
            "local-vsix",
            bridge_target=str(local_bridge) if local_bridge is not None else None,
        )

    # 3. GitHub Release prebuilt .vsix (with optional SHA256SUMS verification)
    release_base = f"https://github.com/{release_repo}/releases/download/v{target_version}"
    vsix_url = f"{release_base}/{vsix_filename}"
    bridge_vsix_url = f"{release_base}/{bridge_vsix_filename}"
    sums_url = f"{release_base}/SHA256SUMS"
    release_error = ""

    own_client = http_client is None
    client = http_client or httpx.Client(follow_redirects=True, timeout=30.0)
    try:
        resp = client.get(vsix_url)
        if resp.status_code == 200 and resp.content:
            sums_text: str | None = None
            try:
                sums_resp = client.get(sums_url)
                if sums_resp.status_code == 200:
                    sums_text = sums_resp.text
            except httpx.HTTPError:
                sums_text = None

            expected_sha = (
                _parse_sha256sums_for_file(sums_text, vsix_filename) if sums_text else None
            )
            actual_sha = hashlib.sha256(resp.content).hexdigest()
            if expected_sha is not None and actual_sha != expected_sha:
                return VsixInstallResult(
                    ok=False,
                    source="github-release",
                    target=vsix_url,
                    code_cli=code_cli,
                    detail=(
                        f"SHA256 mismatch for {vsix_filename}: "
                        f"expected {expected_sha[:12]}..., got {actual_sha[:12]}..."
                    ),
                )

            bridge_bytes: bytes | None = None
            bridge_note = ""
            try:
                bridge_resp = client.get(bridge_vsix_url)
                if bridge_resp.status_code == 200 and bridge_resp.content:
                    expected_bridge_sha = (
                        _parse_sha256sums_for_file(sums_text, bridge_vsix_filename)
                        if sums_text
                        else None
                    )
                    actual_bridge_sha = hashlib.sha256(bridge_resp.content).hexdigest()
                    if expected_bridge_sha is not None and actual_bridge_sha != expected_bridge_sha:
                        return VsixInstallResult(
                            ok=False,
                            source="github-release",
                            target=bridge_vsix_url,
                            code_cli=code_cli,
                            bridge_target=bridge_vsix_url,
                            detail=(
                                f"SHA256 mismatch for {bridge_vsix_filename}: "
                                f"expected {expected_bridge_sha[:12]}..., got {actual_bridge_sha[:12]}..."
                            ),
                        )
                    bridge_bytes = bridge_resp.content
                else:
                    bridge_note = (
                        f"Bridge companion {bridge_vsix_filename} not found in release "
                        f"(HTTP {bridge_resp.status_code})"
                    )
            except httpx.HTTPError as exc:
                bridge_note = f"Bridge companion download skipped: {exc}"

            with tempfile.TemporaryDirectory(prefix="lemmata_vsix_") as tmp_dir:
                tmp_path = Path(tmp_dir)
                tmp_vsix = tmp_path / vsix_filename
                tmp_vsix.write_bytes(resp.content)
                tmp_bridge_str: str | None = None
                if bridge_bytes is not None:
                    tmp_bridge = tmp_path / bridge_vsix_filename
                    tmp_bridge.write_bytes(bridge_bytes)
                    tmp_bridge_str = str(tmp_bridge)
                return _run_code_install(
                    str(tmp_vsix),
                    "github-release",
                    bridge_target=tmp_bridge_str,
                    bridge_note=bridge_note,
                )
        release_error = f"HTTP {resp.status_code} at {vsix_url}"
    except httpx.HTTPError as exc:
        release_error = str(exc)
    finally:
        if own_client:
            client.close()

    # 4. Local repo checkout npm build fallback
    ext_dir = root / "vscode-extension"
    bridge_dir = ext_dir / "bridge"
    if (ext_dir / "package.json").is_file() and which_fn("npm"):
        build_cmds = (
            ["npm", "ci"],
            ["npm", "run", "build"],
            ["npm", "run", "package"],
        )
        built_ok = True
        build_err = ""
        for cmd in build_cmds:
            proc = exec_cmd(cmd, ext_dir)
            if proc.returncode != 0:
                built_ok = False
                build_err = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[:240]
                break
        if built_ok and local_vsix.is_file():
            local_bridge_built: Path | None = None
            bridge_build_note = ""
            if (bridge_dir / "package.json").is_file():
                bridge_built_ok = True
                for bcmd in (["npm", "run", "build"], ["npm", "run", "package"]):
                    bproc = exec_cmd(bcmd, bridge_dir)
                    if bproc.returncode != 0:
                        bridge_built_ok = False
                        bridge_build_note = (
                            "Bridge companion build failed: "
                            + ((bproc.stdout or "") + "\n" + (bproc.stderr or "")).strip()[:160]
                        )
                        break
                candidate_bridge = bridge_dir / bridge_vsix_filename
                if bridge_built_ok and candidate_bridge.is_file():
                    local_bridge_built = candidate_bridge
            return _run_code_install(
                str(local_vsix),
                "local-build",
                bridge_target=str(local_bridge_built) if local_bridge_built is not None else None,
                bridge_note=bridge_build_note,
            )
        if build_err:
            release_error = f"{release_error}; local build failed: {build_err}"

    return VsixInstallResult(
        ok=False, source="unavailable", target=vsix_filename, code_cli=code_cli,
        detail=f"Could not install pinned {vsix_filename}: {release_error}. Build locally or pass --vsix.",
    )


def _npm_install_global_cmd(
    npm_pkgs: list[str],
    which_fn: Callable[[str], str | None],
) -> list[str]:
    npm_path = which_fn("npm")
    if npm_path and not os.environ.get("NPM_CONFIG_PREFIX"):
        try:
            npm_bin = Path(npm_path)
            if npm_bin.exists():
                prefix = npm_bin.resolve().parent.parent
                global_nm = prefix / "lib" / "node_modules"
                check_dir = global_nm if global_nm.exists() else prefix
                if check_dir.exists() and not os.access(check_dir, os.W_OK):
                    return [
                        "npm",
                        "install",
                        "-g",
                        "--prefix",
                        str(Path.home() / ".local"),
                        *npm_pkgs,
                    ]
        except OSError:
            pass
    return ["npm", "install", "-g", *npm_pkgs]


def _load_upstream_alerts_and_issues(
    *,
    lemmata_root: Path,
    status_path: Path | None = None,
    registry_path: Path | None = None,
) -> tuple[str | None, dict[str, int], list[UpstreamAlert], list[TrackedIssueSummary]]:
    resolved_status = status_path or (lemmata_root / "upstream" / "status.json")
    if status_path is None and not resolved_status.is_file():
        resolved_status = resolve_status_path()
    resolved_registry = registry_path or (lemmata_root / "upstream" / "registry.yaml")
    if registry_path is None and not resolved_registry.is_file():
        resolved_registry = resolve_registry_path()

    playbooks_by_repo: dict[str, str | None] = {}
    tracked: list[TrackedIssueSummary] = []
    if resolved_registry.is_file():
        try:
            reg = load_registry(resolved_registry)
            for entry in reg.entries:
                playbooks_by_repo[entry.repo.lower()] = entry.swap_playbook
                for issue in entry.tracked_issues:
                    tracked.append(
                        TrackedIssueSummary(
                            repo=entry.repo,
                            number=issue.number,
                            title=issue.title,
                            url=issue.url,
                            status=issue.status,
                            shim_flags=list(issue.shim_flags),
                        )
                    )
        except Exception:
            pass

    generated_at: str | None = None
    summary: dict[str, int] = {}
    alerts: list[UpstreamAlert] = []
    if resolved_status.is_file():
        try:
            raw = json.loads(resolved_status.read_text(encoding="utf-8"))
            generated_at = str(raw.get("generated_at") or "") or None
            if isinstance(raw.get("summary"), dict):
                summary = {str(k): int(v) for k, v in raw["summary"].items()}
            for item in raw.get("results") or []:
                if not isinstance(item, dict):
                    continue
                health = str(item.get("health") or "healthy")
                if health == "healthy":
                    continue
                repo = str(item.get("repo") or "")
                item_alerts = item.get("alerts") or []
                detail = "; ".join(str(a) for a in item_alerts[:2]) if item_alerts else health
                if not detail and item.get("latest_release"):
                    detail = f"Latest release: {item['latest_release']}"
                alerts.append(
                    UpstreamAlert(
                        repo=repo,
                        capability=str(item.get("capability") or ""),
                        role=str(item.get("role") or ""),
                        health=health,
                        detail=detail,
                        swap_playbook=playbooks_by_repo.get(repo.lower()),
                    )
                )
        except Exception:
            pass

    return generated_at, summary, alerts, tracked


def _upstream_offline(root: Path, status_path: Path | None) -> bool | None:
    path = status_path or root / "upstream" / "status.json"
    if status_path is None and not path.is_file():
        path = resolve_status_path()
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("offline")
        return value if isinstance(value, bool) else None
    except (OSError, ValueError, AttributeError):
        return None


def build_status_report(
    *,
    project_dir: Path | None = None,
    role: Literal["auto", "laptop", "server"] = "auto",
    os_name: str | None = None,
    acpira_home: Path | None = None,
    ssh_config_path: Path | None = None,
    zotero_db_path: Path | None = None,
    vscode_extensions_dir: Path | None = None,
    lemmata_root: Path | None = None,
    upstream_status_path: Path | None = None,
    upstream_registry_path: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> UnifiedStatusReport:
    """Build one unified status report combining local health and Upstream Repo Radar."""
    root = (lemmata_root or find_lemmata_root()).resolve()
    manifest = load_stack_manifest(root / "stack.yaml")
    checks = run_doctor(
        project_dir=project_dir,
        role=role,
        os_name=os_name,
        acpira_home=acpira_home,
        ssh_config_path=ssh_config_path,
        zotero_db_path=zotero_db_path,
        vscode_extensions_dir=vscode_extensions_dir,
        which_fn=which_fn,
        venv_bin=find_venv_bin(root),
    )
    gen_at, up_summary, up_alerts, tracked = _load_upstream_alerts_and_issues(
        lemmata_root=root,
        status_path=upstream_status_path,
        registry_path=upstream_registry_path,
    )
    return UnifiedStatusReport(
        lemmata_version=manifest.lemmata_version,
        os_name=platform.system().lower(),
        checks=checks,
        ok_count=sum(1 for c in checks if c.status == "ok"),
        warn_count=sum(1 for c in checks if c.status == "warn"),
        missing_count=sum(1 for c in checks if c.status == "missing"),
        upstream_generated_at=gen_at,
        upstream_offline=_upstream_offline(root, upstream_status_path),
        upstream_summary=up_summary,
        upstream_alerts=up_alerts,
        tracked_issues=tracked,
    )


def ensure_venv_sitecustomize(lemmata_root: Path) -> Path | None:
    """Write macOS iCloud UF_HIDDEN-resilient `sitecustomize.py` into all `.venv` site-packages."""
    venv_lib = lemmata_root / ".venv" / "lib"
    if not venv_lib.is_dir():
        return None
    candidates = sorted(venv_lib.glob("python*/site-packages"))
    if not candidates:
        return None
    content = (
        '"""Ensure editable workspace packages load on macOS even if iCloud sets UF_HIDDEN on .pth files."""\n'
        "import sys\n"
        "from pathlib import Path\n\n"
        "_repo_root = Path(__file__).resolve().parents[4]\n"
        '_packages_dir = _repo_root / "packages"\n'
        "if _packages_dir.is_dir():\n"
        '    for _src in sorted(_packages_dir.glob("*/src")):\n'
        "        _s = str(_src)\n"
        "        if _s not in sys.path:\n"
        "            sys.path.insert(0, _s)\n"
    )
    written: list[Path] = []
    for site_pkgs in candidates:
        target = site_pkgs / "sitecustomize.py"
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written[0] if written else None


def link_workspace_executables(
    manifest: StackManifest,
    *,
    lemmata_root: Path,
    local_bin: Path | None = None,
    os_name: str | None = None,
) -> list[str]:
    """Symlink workspace CLI/MCP executables from `.venv/bin` (and macOS Acpira engine) into `~/.local/bin`."""
    bin_dir = (local_bin or (Path.home() / ".local" / "bin")).expanduser()
    bin_dir.mkdir(parents=True, exist_ok=True)
    venv_bin = find_venv_bin(lemmata_root)
    linked: list[str] = []
    for exe in manifest.workspace_executables:
        src = venv_bin / exe
        if src.is_file():
            dest = bin_dir / exe
            if dest.is_symlink() or dest.exists():
                dest.unlink()
            os.symlink(src, dest)
            linked.append(exe)
    if (os_name or platform.system()).lower() == "darwin":
        acpira_engine = Path("/Applications/Acpira.app/Contents/MacOS/acpira-engine")
        if acpira_engine.is_file():
            dest = bin_dir / "acpira"
            if dest.is_symlink() or dest.exists():
                dest.unlink()
            os.symlink(acpira_engine, dest)
            linked.append("acpira")
    return linked


def run_lifecycle(
    *,
    mode: Literal["setup", "update"],
    role: Literal["auto", "laptop", "server"] = "laptop",
    profile: SetupProfile = "full",
    client: ClientSelector | None = None,
    client_scope: ConfigScope = "user",
    project_dir: Path | None = None,
    apply: bool = False,
    include_optional: bool = False,
    os_name: str | None = None,
    lemmata_root: Path | None = None,
    acpira_home: Path | None = None,
    home_dir: Path | None = None,
    local_bin: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner | None = None,
    upstream_status_path: Path | None = None,
    upstream_registry_path: Path | None = None,
    _workspace_updated: bool = False,
) -> LifecyclePlan:
    """Plan (and optionally apply) portable `lemmata setup` or `lemmata update` across repo and wheel installs."""
    root = (lemmata_root or find_lemmata_root()).resolve()
    manifest = load_stack_manifest(root / "stack.yaml")
    resolved_os = (os_name or platform.system()).lower()
    resolved_role = resolve_machine_role(role, os_name=resolved_os)
    resolved_profile = resolve_setup_profile(profile)
    resolved_client = parse_client_selector(client) if client is not None else None
    resolved_home = (home_dir or Path.home()).expanduser()
    resolved_acpira = (acpira_home or (resolved_home / ".acpira")).expanduser()
    bundled_wheel = is_bundled_wheel_install(root)
    exec_cmd = runner or _default_runner

    _, _, up_alerts, _ = _load_upstream_alerts_and_issues(
        lemmata_root=root,
        status_path=upstream_status_path,
        registry_path=upstream_registry_path,
    )

    actions: list[PlannedAction] = []
    human_next_steps: list[str] = []

    def _add_next_step(msg: str) -> None:
        if msg and msg not in human_next_steps:
            human_next_steps.append(msg)

    owned_python = None
    uv = which_fn("uv")
    if bundled_wheel and mode == "update" and not _workspace_updated:
        owned_python = _owned_uv_tool_python(root, uv, exec_cmd) if uv else None
        if owned_python is None:
            return LifecyclePlan(
                mode=mode, role=resolved_role, profile=resolved_profile, os_name=resolved_os,
                install_source="wheel", applied=apply,
                actions=[PlannedAction(
                    step="Verify active installation ownership", category="workspace",
                    executed=apply, ok=False,
                    output="Cannot establish uv tool ownership of the active Lemmata installation. "
                           "Update it with its original installer, then rerun setup for integrations.",
                )],
                upstream_alerts=up_alerts,
            )

    # 1. Workspace sync (source checkout only) or tool upgrade (wheel install on `update`)
    if not bundled_wheel and not _workspace_updated:
        actions.append(
            PlannedAction(
                step="Sync workspace Python packages",
                category="workspace",
                command=["uv", "sync", "--group", "dev"],
                detail=f"In {root}",
            )
        )
    elif mode == "update" and uv and not _workspace_updated:
        actions.append(
            PlannedAction(
                step="Upgrade installed lemmata CLI tool",
                category="workspace",
                command=[uv, "tool", "upgrade", "lemmata"],
                detail="Active interpreter and bundled code match the registered uv tool environment",
            )
        )

    include_uv_tools = resolved_profile in {"acpira", "full"}
    include_acp_adapters = resolved_profile in {"acpira", "full"}
    include_vscode = resolved_role == "laptop" and resolved_profile in {"vscode", "full"}
    include_acpira_plugin = resolved_profile in {"acpira", "full"}

    # 2. Managed uv tools filtered by role & optionality
    if include_uv_tools:
        for tool in manifest.uv_tools:
            if resolved_role not in tool.roles:
                continue
            if tool.optional and not include_optional and not which_fn(tool.name):
                continue
            actions.append(
                PlannedAction(
                    step=f"{'Upgrade' if mode == 'update' else 'Install'} {tool.name}",
                    category="uv_tool",
                    command=["uv", "tool", "install", "--upgrade", tool.spec],
                    detail=tool.purpose,
                    optional=tool.optional,
                )
            )

    # 3. Official ACP adapters via npm
    if include_acp_adapters:
        npm_pkgs = [a.package for a in manifest.acp_adapters if resolved_role in a.roles]
        if npm_pkgs:
            npm_cmd = _npm_install_global_cmd(npm_pkgs, which_fn)
            if which_fn("npm"):
                actions.append(
                    PlannedAction(
                        step=f"{'Update' if mode == 'update' else 'Install'} ACP adapters",
                        category="acp_adapters",
                        command=npm_cmd,
                        detail=", ".join(npm_pkgs),
                    )
                )
            elif not apply:
                actions.append(
                    PlannedAction(
                        step=f"{'Update' if mode == 'update' else 'Install'} ACP adapters (requires npm)",
                        category="acp_adapters",
                        command=npm_cmd,
                        detail=f"{', '.join(npm_pkgs)} (npm not currently on PATH)",
                    )
                )
            else:
                actions.append(
                    PlannedAction(
                        step=f"{'Update' if mode == 'update' else 'Install'} ACP adapters",
                        category="acp_adapters",
                        command=npm_cmd,
                        detail=", ".join(npm_pkgs),
                        executed=True,
                        ok=False,
                        output="npm not found on PATH; install Node.js/npm to install ACP adapters",
                    )
                )

    # 4. VS Code extensions (laptop role only — skipped on headless Linux servers)
    if include_vscode:
        code_cli = _detect_vscode_cli(which_fn, os_name=resolved_os) or "code"
        vsix_cmd = [
            "lemmata",
            "install-vscode-extension",
            "--version",
            manifest.lemmata_version,
        ]
        if mode == "update":
            vsix_cmd.append("--force")
        actions.append(
            PlannedAction(
                step=f"Install Lemmata VS Code extension (v{manifest.lemmata_version}) and shared Python",
                category="vscode",
                command=vsix_cmd,
                detail="Knowledge Map, Compute Matrix, and local Acpira Remote-SSH bridge inside VS Code",
            )
        )
        for ext in manifest.vscode_extensions:
            cmd = [code_cli, "--install-extension", ext.id]
            if mode == "update":
                cmd.append("--force")
            actions.append(
                PlannedAction(
                    step=f"Ensure VS Code extension {ext.id}",
                    category="vscode",
                    command=cmd,
                    detail=ext.purpose,
                )
            )
        _add_next_step("Open your physics project in VS Code and click 'Yes, I trust the authors' when prompted.")

    # 5. Unified Acpira plugin install (--prune removes obsolete v1 5-plugin folders)
    if include_acpira_plugin:
        actions.append(
            PlannedAction(
                step="Install unified lemmata plugin (prune legacy v1 plugins)",
                category="plugin",
                command=["lemmata", "install-plugins", "--prune"],
                detail=f"Target: {resolved_acpira / 'plugins'}",
            )
        )

        if which_fn("acpira"):
            for pid in manifest.acpira_plugins.active:
                actions.append(
                    PlannedAction(
                        step=f"Propose updated {pid} plugin in Acpira",
                        category="plugin",
                        command=["acpira", "plugin", "propose", pid],
                        detail="Freezes and statically verifies the plugin snapshot for confirmation",
                    )
                )
        _add_next_step("Confirm activation of the Lemmata plugin on the Acpira confirmation card.")

    # 6. Optional MCP client auto-registration
    if resolved_client is not None:
        mcp_cmd_preview = ["lemmata", "mcp-install", "--client", resolved_client, "--scope", client_scope]
        if project_dir is not None:
            mcp_cmd_preview.extend(["--project", str(project_dir)])
        actions.append(
            PlannedAction(
                step=f"Register lemmata-mcp for client '{resolved_client}'",
                category="mcp_client",
                command=mcp_cmd_preview,
                detail=f"Scope: {client_scope}",
            )
        )

    plan = LifecyclePlan(
        mode=mode,
        role=resolved_role,
        profile=resolved_profile,
        os_name=resolved_os,
        install_source="wheel" if bundled_wheel else "repo",
        applied=apply,
        actions=actions,
        upstream_alerts=up_alerts,
        human_next_steps=human_next_steps,
    )

    if not apply:
        return plan

    # Execute actions cleanly
    for act in plan.actions:
        if act.executed:
            continue
        if act.category == "plugin" and act.command[:2] == ["lemmata", "install-plugins"]:
            try:
                recs = install_acpira_plugins(
                    resolved_acpira,
                    plugins_dir=root / "plugins",
                    venv_bin=find_venv_bin(root),
                    prune=True,
                    legacy_plugin_ids=manifest.acpira_plugins.prune_legacy,
                )
                act.executed = True
                act.ok = True
                act.output = f"Installed {', '.join(r.plugin_id for r in recs)}"
            except Exception as exc:
                act.executed = True
                act.ok = False
                act.output = str(exc)
            continue

        if (
            act.category == "vscode"
            and act.command[:2] == ["lemmata", "install-vscode-extension"]
            and runner is None
        ):
            res = install_lemmata_vscode_extension(
                version=manifest.lemmata_version,
                force=mode == "update",
                home_dir=resolved_home,
                lemmata_root=root,
                os_name=resolved_os,
                which_fn=which_fn,
            )
            act.executed = True
            act.ok = res.ok
            act.output = res.detail
            continue

        if act.category == "mcp_client" and act.command[:2] == ["lemmata", "mcp-install"]:
            assert resolved_client is not None
            results = register_mcp_clients(
                resolved_client,
                scope=client_scope,
                project_dir=project_dir,
                home_dir=resolved_home,
                acpira_home=resolved_acpira,
                lemmata_root=root,
                venv_bin=find_venv_bin(root),
                which_fn=which_fn,
                dry_run=False,
            )
            act.executed = True
            act.ok = all(r.status != "error" for r in results)
            act.output = "; ".join(f"{r.client}: {r.status} ({r.detail})" for r in results)[:280]
            for r in results:
                if r.human_next_step and r.human_next_step not in plan.human_next_steps:
                    plan.human_next_steps.append(r.human_next_step)
            continue

        cwd = root if act.category == "workspace" and not bundled_wheel else None
        try:
            proc = exec_cmd(act.command, cwd)
            act.executed = True
            act.ok = proc.returncode == 0
            act.output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[:280]
            if act.category == "workspace" and bundled_wheel:
                if not act.ok:
                    plan.actions = [act]
                    return plan
                assert owned_python is not None
                arguments: dict[str, Any] = dict(
                    mode=mode, role=role, profile=profile, client=client,
                    client_scope=client_scope, project_dir=project_dir, apply=True,
                    include_optional=include_optional, os_name=os_name,
                    lemmata_root=root, acpira_home=resolved_acpira, home_dir=resolved_home,
                    local_bin=local_bin, upstream_status_path=upstream_status_path,
                    upstream_registry_path=upstream_registry_path, _workspace_updated=True,
                )
                path_fields = ["project_dir", "lemmata_root", "acpira_home", "home_dir",
                               "local_bin", "upstream_status_path", "upstream_registry_path"]
                for field in path_fields:
                    if arguments[field] is not None:
                        arguments[field] = str(Path(arguments[field]).expanduser().absolute())
                code = (
                    "import json,sys; from pathlib import Path; "
                    "from lemmata_cli.lifecycle import run_lifecycle; "
                    "args=json.loads(sys.argv[1]); "
                    f"args.update({{k:Path(args[k]) for k in {path_fields!r} if args[k] is not None}}); "
                    "print(run_lifecycle(**args).model_dump_json())"
                )
                handoff = PlannedAction(
                    step="Apply integrations with upgraded implementation", category="integration_handoff",
                    command=[str(owned_python), "-I", "-c", code, json.dumps(arguments)],
                    executed=True,
                )
                try:
                    result = exec_cmd(handoff.command, root)
                    if result.returncode:
                        raise ValueError((result.stderr or result.stdout or "Integration process failed").strip())
                    fresh = LifecyclePlan.model_validate_json(result.stdout)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    handoff.ok = False
                    handoff.output = str(exc)[:280]
                    plan.actions = [act, handoff]
                    return plan
                fresh.actions.insert(0, act)
                return fresh
            if act.category == "workspace" and act.ok and not bundled_wheel:
                ensure_venv_sitecustomize(root)
                link_workspace_executables(
                    manifest,
                    lemmata_root=root,
                    local_bin=local_bin,
                    os_name=resolved_os,
                )
        except OSError as exc:
            act.executed = True
            act.ok = False
            act.output = str(exc)
            if act.category == "workspace" and bundled_wheel:
                plan.actions = [act]
                return plan

    return plan
