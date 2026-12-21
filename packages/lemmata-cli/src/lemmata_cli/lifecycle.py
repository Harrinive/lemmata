"""Unified declarative stack packaging and lifecycle (`lemmata setup`, `lemmata status`, `lemmata update`).

Reads `stack.yaml` as the single source of truth across desktop laptops and remote Linux
agent servers, combining local environment health with live/cached Upstream Repo Radar
alerts and swap playbooks.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import yaml
from lemmata_upstream.registry import load_registry, resolve_registry_path, resolve_status_path
from pydantic import BaseModel, Field

from lemmata_cli.doctor import DoctorCheck, run_doctor
from lemmata_cli.paths import find_lemmata_root, find_venv_bin
from lemmata_cli.plugins_installer import install_acpira_plugins

CommandRunner = Callable[[list[str], Path | None], subprocess.CompletedProcess[str]]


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
    lemmata_version: str = "0.4.0"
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
    os_name: str
    applied: bool = False
    actions: list[PlannedAction] = Field(default_factory=list)
    upstream_alerts: list[UpstreamAlert] = Field(default_factory=list)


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


def _detect_vscode_cli(
    which_fn: Callable[[str], str | None] = shutil.which,
    *,
    os_name: str | None = None,
) -> str | None:
    on_path = which_fn("code")
    if on_path:
        return on_path
    if (os_name or platform.system()).lower() == "darwin":
        mac_code = Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")
        if mac_code.is_file():
            return str(mac_code)
    return None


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
    apply: bool = False,
    include_optional: bool = False,
    os_name: str | None = None,
    lemmata_root: Path | None = None,
    acpira_home: Path | None = None,
    local_bin: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    runner: CommandRunner | None = None,
    upstream_status_path: Path | None = None,
    upstream_registry_path: Path | None = None,
) -> LifecyclePlan:
    """Plan (and optionally apply) portable `lemmata setup` or `lemmata update` across macOS & Ubuntu Linux."""
    root = (lemmata_root or find_lemmata_root()).resolve()
    manifest = load_stack_manifest(root / "stack.yaml")
    resolved_os = (os_name or platform.system()).lower()
    resolved_role = resolve_machine_role(role, os_name=resolved_os)
    resolved_acpira = (acpira_home or (Path.home() / ".acpira")).expanduser()
    exec_cmd = runner or _default_runner

    _, _, up_alerts, _ = _load_upstream_alerts_and_issues(
        lemmata_root=root,
        status_path=upstream_status_path,
        registry_path=upstream_registry_path,
    )

    actions: list[PlannedAction] = []

    # 1. Sync workspace packages + macOS iCloud sitecustomize + ~/.local/bin symlinks
    actions.append(
        PlannedAction(
            step="Sync workspace Python packages",
            category="workspace",
            command=["uv", "sync", "--group", "dev"],
            detail=f"In {root}",
        )
    )

    # 2. Managed uv tools filtered by role & optionality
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

    # 4. VS Code extensions (laptop role only — skipped on headless Ubuntu servers)
    if resolved_role == "laptop":
        code_cli = _detect_vscode_cli(which_fn, os_name=resolved_os) or "code"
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

    # 5. Unified Acpira plugin install (--prune removes obsolete v1 5-plugin folders)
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

    plan = LifecyclePlan(
        mode=mode,
        role=resolved_role,
        os_name=resolved_os,
        applied=apply,
        actions=actions,
        upstream_alerts=up_alerts,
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

        cwd = root if act.category == "workspace" else None
        try:
            proc = exec_cmd(act.command, cwd)
            act.executed = True
            act.ok = proc.returncode == 0
            act.output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[:280]
            if act.category == "workspace" and act.ok:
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

    return plan
