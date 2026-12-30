"""Offline environment & project health diagnostics for `lemmata doctor`."""

from __future__ import annotations

import glob
import importlib.util
import json
import os
import platform
import shutil
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from lemmata_core.config import CONFIG_REL, CONVENTIONS_REL, DEFAULT_EVENTS_REL
from lemmata_kg.markdown_store import MarkdownClaimStore
from pydantic import BaseModel

from lemmata_cli.logs import read_acpira_plugin_status
from lemmata_cli.paths import find_lemmata_root, find_venv_bin
from lemmata_cli.plugins_installer import WORKSPACE_MCP_COMMANDS, find_symlinks

EXPECTED_SSH_ALIASES: tuple[str, ...] = ()
EXPECTED_PLUGINS = ("lemmata",)
EXPECTED_VSCODE_EXTENSIONS = (
    "hotic.acpira",
    "h5web.vscode-h5web",
    "marimo-team.vscode-marimo",
    "james-yu.latex-workshop",
    "mblode.zotero",
)
LEMMATA_VSCODE_EXTENSION_ID = "lemmata.lemmata"
LEMMATA_VSCODE_BRIDGE_EXTENSION_ID = "lemmata.lemmata-bridge"


class DoctorCheck(BaseModel):
    """One diagnostic check row for `lemmata doctor`."""

    category: str
    name: str
    status: Literal["ok", "warn", "missing"]
    detail: str


def parse_ssh_config_aliases(ssh_config_path: Path) -> set[str]:
    """Parse explicit `Host` aliases from `~/.ssh/config` without any network calls."""
    aliases: set[str] = set()
    visited: set[Path] = set()

    def _read_file(path: Path) -> None:
        resolved = path.expanduser()
        if resolved in visited or not resolved.is_file():
            return
        visited.add(resolved)
        try:
            text = resolved.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        for raw_line in text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            directive = parts[0].lower()
            if directive == "host":
                for tok in parts[1:]:
                    if not any(ch in tok for ch in ("*", "?", "!")):
                        aliases.add(tok)
            elif directive == "include":
                for pattern in parts[1:]:
                    pat_path = Path(pattern).expanduser()
                    if not pat_path.is_absolute():
                        pat_path = resolved.parent / pat_path
                    for match in sorted(glob.glob(str(pat_path))):
                        _read_file(Path(match))

    _read_file(ssh_config_path)
    return aliases


def check_zotero_db(zotero_db_path: Path) -> DoctorCheck:
    """Verify read-only Zotero SQLite accessibility without locking live Zotero."""
    path = zotero_db_path.expanduser()
    if not path.is_file():
        return DoctorCheck(
            category="literature",
            name="Zotero SQLite",
            status="warn",
            detail=f"Optional: not found at {path} (set LEMMATA_ZOTERO_DB if stored elsewhere)",
        )
    try:
        conn = sqlite3.connect(
            f"file:{path}?mode=ro&immutable=1", uri=True, timeout=2.0
        )
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' LIMIT 5"
                ).fetchall()
            ]
        finally:
            conn.close()
        return DoctorCheck(
            category="literature",
            name="Zotero SQLite",
            status="ok",
            detail=f"Readable (ro+immutable) at {path} ({len(tables)}+ tables)",
        )
    except sqlite3.Error as exc:
        return DoctorCheck(
            category="literature",
            name="Zotero SQLite",
            status="warn",
            detail=f"Present at {path} but unreadable: {exc}",
        )


def _check_cli_or_module(
    *,
    category: str,
    name: str,
    commands: tuple[str, ...],
    modules: tuple[str, ...] = (),
    app_paths: tuple[Path, ...] = (),
    which_fn: Callable[[str], str | None] = shutil.which,
    optional: bool = True,
) -> DoctorCheck:
    for cmd in commands:
        found = which_fn(cmd)
        if found:
            return DoctorCheck(
                category=category,
                name=name,
                status="ok",
                detail=f"CLI: {found}",
            )
    for app_path in app_paths:
        if app_path.exists():
            return DoctorCheck(
                category=category,
                name=name,
                status="ok",
                detail=f"App: {app_path}",
            )
    for mod in modules:
        if importlib.util.find_spec(mod) is not None:
            return DoctorCheck(
                category=category,
                name=name,
                status="ok",
                detail=f"Python module: {mod}",
            )
    return DoctorCheck(
        category=category,
        name=name,
        status="warn" if optional else "missing",
        detail="Not installed on PATH",
    )


def _check_vscode_extensions(extensions_dir: Path) -> DoctorCheck:
    """Offline check of installed VS Code extensions inside `~/.vscode/extensions`."""
    resolved = extensions_dir.expanduser()
    if not resolved.is_dir():
        return DoctorCheck(
            category="agents",
            name="VS Code extensions",
            status="warn",
            detail=f"Extensions folder not found at {resolved}",
        )
    installed_names = {p.name.lower() for p in resolved.iterdir() if p.is_dir()}
    missing: list[str] = []
    for ext in EXPECTED_VSCODE_EXTENSIONS:
        prefix = f"{ext.lower()}-"
        if not any(name.startswith(prefix) or name == ext.lower() for name in installed_names):
            missing.append(ext)
    if not missing:
        return DoctorCheck(
            category="agents",
            name="VS Code extensions",
            status="ok",
            detail=f"All {len(EXPECTED_VSCODE_EXTENSIONS)} core extensions installed",
        )
    return DoctorCheck(
        category="agents",
        name="VS Code extensions",
        status="warn",
        detail=f"Missing: {', '.join(missing)}",
    )


def _check_lemmata_vscode_bridge(extensions_dir: Path) -> DoctorCheck | None:
    """Warn if `lemmata.lemmata` is installed locally without `lemmata.lemmata-bridge`."""
    resolved = extensions_dir.expanduser()
    if not resolved.is_dir():
        return None
    installed_names = {p.name.lower() for p in resolved.iterdir() if p.is_dir()}
    bridge_id = LEMMATA_VSCODE_BRIDGE_EXTENSION_ID.lower()
    main_id = LEMMATA_VSCODE_EXTENSION_ID.lower()
    has_bridge = any(
        name == bridge_id or name.startswith(f"{bridge_id}-") for name in installed_names
    )
    has_main = any(
        name == main_id
        or (name.startswith(f"{main_id}-") and not name.startswith(bridge_id))
        for name in installed_names
    )
    if has_main and not has_bridge:
        return DoctorCheck(
            category="agents",
            name="VS Code Acpira bridge",
            status="warn",
            detail=(
                f"{LEMMATA_VSCODE_EXTENSION_ID} is installed without "
                f"{LEMMATA_VSCODE_BRIDGE_EXTENSION_ID}; run `lemmata install-vscode-extension` "
                "to enable Remote-SSH quoting into Acpira Desktop"
            ),
        )
    if has_bridge:
        return DoctorCheck(
            category="agents",
            name="VS Code Acpira bridge",
            status="ok",
            detail=(
                f"{LEMMATA_VSCODE_BRIDGE_EXTENSION_ID} installed "
                "(Remote-SSH quoting into Acpira Desktop ready)"
            ),
        )
    return None


def _validate_installed_workspace_bin(pdir: Path) -> str | None:
    """Validate installed `workspace_bin.json` so `runtime.py` boots reliably under system Python."""
    ws_bin_path = pdir / "workspace_bin.json"
    if not ws_bin_path.is_file():
        return None
    try:
        data = json.loads(ws_bin_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"Unreadable workspace_bin.json ({exc}); re-run `lemmata install-plugins`"
    if not isinstance(data, dict):
        return "Malformed workspace_bin.json; re-run `lemmata install-plugins`"
    venv_py = data.get("venv_python")
    venv_bin = data.get("venv_bin")
    if not isinstance(venv_py, str) or not venv_py:
        return "workspace_bin.json missing venv_python; re-run `lemmata install-plugins`"
    if not os.path.exists(venv_py):
        return f"workspace_bin.json venv_python does not exist ({venv_py}); re-run `lemmata install-plugins`"
    if (
        isinstance(venv_bin, str)
        and venv_bin
        and Path(os.path.abspath(venv_py)).parent != Path(os.path.abspath(venv_bin))
    ):
        return (
            f"workspace_bin.json venv_python ({venv_py}) points outside venv_bin ({venv_bin}); "
            "re-run `lemmata install-plugins`"
        )
    return None


def run_doctor(
    *,
    project_dir: Path | None = None,
    role: Literal["auto", "laptop", "server"] = "auto",
    os_name: str | None = None,
    acpira_home: Path | None = None,
    ssh_config_path: Path | None = None,
    ssh_aliases: tuple[str, ...] | list[str] | None = None,
    zotero_db_path: Path | None = None,
    vscode_extensions_dir: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    venv_bin: Path | None = None,
) -> list[DoctorCheck]:
    """Run all offline local environment, plugin, SSH config, Zotero, and project checks."""
    checks: list[DoctorCheck] = []
    resolved_os = (os_name or platform.system()).lower()
    if role == "auto":
        effective_role: Literal["laptop", "server"] = (
            "laptop"
            if resolved_os in {"darwin", "windows"}
            or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
            else "server"
        )
    else:
        effective_role = role

    # 1. Core runtime & developer toolchain
    py_ok = sys.version_info >= (3, 11)
    checks.append(
        DoctorCheck(
            category="core",
            name="Python",
            status="ok" if py_ok else "warn",
            detail=f"{platform.python_version()} ({sys.executable})",
        )
    )
    for tool in ("uv", "git", "gh"):
        checks.append(
            _check_cli_or_module(
                category="core",
                name=tool,
                commands=(tool,),
                which_fn=which_fn,
                optional=(tool == "gh"),
            )
        )

    # 2. Multi-CLI shells & agent harnesses
    checks.append(
        _check_cli_or_module(
            category="agents",
            name="Acpira",
            commands=("acpira",),
            app_paths=(Path("/Applications/Acpira.app"),) if resolved_os == "darwin" else (),
            which_fn=which_fn,
            optional=True,
        )
    )
    if effective_role == "laptop":
        checks.append(
            _check_cli_or_module(
                category="agents",
                name="VS Code",
                commands=("code",),
                app_paths=(
                    (
                        Path("/Applications/Visual Studio Code.app"),
                        Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"),
                    )
                    if resolved_os == "darwin"
                    else ()
                ),
                which_fn=which_fn,
                optional=True,
            )
        )
        ext_dir = vscode_extensions_dir or (Path.home() / ".vscode" / "extensions")
        checks.append(_check_vscode_extensions(ext_dir))
        bridge_check = _check_lemmata_vscode_bridge(ext_dir)
        if bridge_check is not None:
            checks.append(bridge_check)
    for cli_name in ("claude", "codex", "opencode"):
        checks.append(
            _check_cli_or_module(
                category="agents",
                name=cli_name,
                commands=(cli_name,),
                which_fn=which_fn,
                optional=True,
            )
        )

    # 3. Scientific & HPC tools
    lemmata_root = find_lemmata_root()
    sci_tools: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
        ("srunx", ("srunx",), ("srunx",)),
        ("sillon", ("sillon",), ("sillonlab", "silloncore", "sillon")),
        ("h5grove", ("h5grove_server", "h5grove"), ("h5grove",)),
        ("calkit", ("calkit",), ("calkit",)),
        ("marimo", ("marimo",), ("marimo",)),
    ]
    for label, cmds, mods in sci_tools:
        if label == "h5grove":
            h5_all_mods = all(
                importlib.util.find_spec(m) is not None for m in ("h5grove", "fastapi", "uvicorn")
            )
            chk = _check_cli_or_module(
                category="scientific",
                name=label,
                commands=cmds,
                modules=("h5grove",) if h5_all_mods else (),
                which_fn=which_fn,
                optional=True,
            )
        else:
            chk = _check_cli_or_module(
                category="scientific",
                name=label,
                commands=cmds,
                modules=mods,
                which_fn=which_fn,
                optional=True,
            )
        if label == "h5grove" and chk.status != "ok":
            h5_script = lemmata_root / "scripts" / "h5grove_server.py"
            uv_bin = which_fn("uv")
            if h5_script.is_file() and uv_bin:
                chk = DoctorCheck(
                    category="scientific",
                    name="h5grove",
                    status="ok",
                    detail=f"Ready via `lemmata h5serve` (uv + {h5_script.name})",
                )
        checks.append(chk)

    # 4. Workspace MCP executables
    resolved_venv_bin = venv_bin or find_venv_bin(lemmata_root)
    for exe in sorted(WORKSPACE_MCP_COMMANDS):
        exe_path = resolved_venv_bin / exe
        if not exe_path.is_file():
            win_exe = resolved_venv_bin / f"{exe}.exe"
            if win_exe.is_file():
                exe_path = win_exe
        if exe_path.is_file():
            checks.append(
                DoctorCheck(
                    category="mcp",
                    name=exe,
                    status="ok",
                    detail=str(exe_path),
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    category="mcp",
                    name=exe,
                    status="missing",
                    detail=f"Not found in {resolved_venv_bin}",
                )
            )

    if effective_role == "laptop":
        env_zot = os.environ.get("LEMMATA_ZOTERO_DB")
        zot_path = (
            zotero_db_path
            or (Path(env_zot) if env_zot else (Path.home() / "Zotero" / "zotero.sqlite"))
        )
        checks.append(check_zotero_db(zot_path))

    # 6. Installed Acpira plugins check (including zero-symlink and workspace_bin.json checks)
    resolved_acpira = (acpira_home or (Path.home() / ".acpira")).expanduser()
    plugins_root = resolved_acpira / "plugins"
    for pid in EXPECTED_PLUGINS:
        pdir = plugins_root / pid
        if not pdir.exists():
            checks.append(
                DoctorCheck(
                    category="plugins",
                    name=pid,
                    status="warn",
                    detail=f"Not installed in {plugins_root} (run `lemmata install-plugins`)",
                )
            )
        elif find_symlinks(pdir):
            checks.append(
                DoctorCheck(
                    category="plugins",
                    name=pid,
                    status="warn",
                    detail=f"Contains symlinks (Acpira freeze will refuse): {pdir}",
                )
            )
        else:
            ws_err = _validate_installed_workspace_bin(pdir)
            if ws_err:
                checks.append(
                    DoctorCheck(
                        category="plugins",
                        name=pid,
                        status="warn",
                        detail=ws_err,
                    )
                )
            else:
                state_path = resolved_acpira / "plugins" / "state.json"
                plugin_state = read_acpira_plugin_status(resolved_acpira, plugin_id=pid)
                activation = plugin_state["activation_status"]
                if activation in {"absent", "invalid", "unreadable"}:
                    checks.append(DoctorCheck(category="plugins", name=pid, status="warn",
                        detail=f"Installed cleanly at {pdir}; activation {activation} at {state_path}"))
                elif not plugin_state["enabled"]:
                    enabled_list = ", ".join(plugin_state["enabled_plugins"]) or "none"
                    if plugin_state["proposed"]:
                        detail_msg = (
                            f"Installed at {pdir}, but pending approval in {state_path} proposals "
                            f"(currently enabled: {enabled_list}); approve/enable '{pid}' in Acpira"
                        )
                    else:
                        detail_msg = (
                            f"Installed at {pdir}, but not enabled in {state_path} "
                            f"(currently enabled: {enabled_list}); enable '{pid}' in Acpira"
                        )
                    checks.append(
                        DoctorCheck(
                            category="plugins",
                            name=pid,
                            status="warn",
                            detail=detail_msg,
                        )
                    )
                else:
                    checks.append(
                        DoctorCheck(
                            category="plugins",
                            name=pid,
                            status="ok",
                            detail=f"Installed cleanly (zero symlinks) at {pdir}",
                        )
                    )

    configured_aliases: list[str] = []
    if ssh_aliases is not None:
        configured_aliases.extend(a.strip() for a in ssh_aliases if a and a.strip())
    elif project_dir is not None:
        proj_root = project_dir.resolve()
        harness_file = proj_root / CONFIG_REL
        if harness_file.is_file():
            try:
                import yaml

                raw_h = yaml.safe_load(harness_file.read_text(encoding="utf-8")) or {}
                hosts = raw_h.get("hosts") if isinstance(raw_h, dict) else None
                if isinstance(hosts, dict):
                    for prof in hosts.values():
                        if isinstance(prof, dict):
                            alias = prof.get("ssh_alias")
                            if isinstance(alias, str) and alias.strip() and alias.strip() not in configured_aliases:
                                configured_aliases.append(alias.strip())
            except Exception:
                pass
        srunx_file = proj_root / "srunx.toml"
        if srunx_file.is_file():
            try:
                import tomllib

                raw_s = tomllib.loads(srunx_file.read_text(encoding="utf-8"))
                csec = raw_s.get("cluster")
                if isinstance(csec, dict):
                    alias = csec.get("ssh_alias")
                    if isinstance(alias, str) and alias.strip() and alias.strip() not in configured_aliases:
                        configured_aliases.append(alias.strip())
            except Exception:
                pass
    else:
        configured_aliases.extend(EXPECTED_SSH_ALIASES)

    if configured_aliases:
        ssh_cfg = ssh_config_path or (Path.home() / ".ssh" / "config")
        aliases = parse_ssh_config_aliases(ssh_cfg)
        for alias in configured_aliases:
            if alias in aliases:
                checks.append(
                    DoctorCheck(
                        category="ssh",
                        name=f"ssh:{alias}",
                        status="ok",
                        detail=f"Alias configured in {ssh_cfg}",
                    )
                )
            else:
                checks.append(
                    DoctorCheck(
                        category="ssh",
                        name=f"ssh:{alias}",
                        status="warn",
                        detail=f"Alias '{alias}' not found in {ssh_cfg}",
                    )
                )

    # 8. Project-level checks (if `--project` has Lemmata files)
    if project_dir is not None:
        proj = project_dir.resolve()
        for rel in (CONFIG_REL, CONVENTIONS_REL, "pyproject.toml"):
            fpath = proj / rel
            checks.append(
                DoctorCheck(
                    category="project",
                    name=rel,
                    status="ok" if fpath.is_file() else "warn",
                    detail=str(fpath) if fpath.is_file() else f"Missing in {proj}",
                )
            )
        events_path = proj / DEFAULT_EVENTS_REL
        if events_path.is_file():
            chain = MarkdownClaimStore(proj, events_rel=DEFAULT_EVENTS_REL).verify_chain()
            checks.append(
                DoctorCheck(
                    category="project",
                    name=DEFAULT_EVENTS_REL,
                    status="ok" if chain.valid else "missing",
                    detail=(
                        f"Valid SHA-256 chain ({chain.event_count} events)"
                        if chain.valid
                        else f"Chain errors: {'; '.join(chain.errors[:2])}"
                    ),
                )
            )

    return checks
