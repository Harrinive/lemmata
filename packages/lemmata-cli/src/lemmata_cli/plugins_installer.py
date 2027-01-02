from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from lemmata_cli.paths import find_lemmata_root, find_venv_bin

PLUGIN_ID_RE = re.compile(r"^[a-z0-9-]+$")
PLUGIN_METHOD_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,47}$")
WORKSPACE_MCP_COMMANDS = frozenset({"lemmata-mcp"})
def _load_legacy_plugin_ids(lemmata_root: Path) -> frozenset[str]:
    stack_path = lemmata_root / "stack.yaml"
    if not stack_path.is_file():
        return frozenset()
    raw = yaml.safe_load(stack_path.read_text(encoding="utf-8")) or {}
    plugins_cfg = raw.get("acpira_plugins") or {}
    prune_legacy = plugins_cfg.get("prune_legacy") or []
    return frozenset(str(pid) for pid in prune_legacy if str(pid).strip())


class InstalledPluginRecord(BaseModel):
    plugin_id: str
    version: str
    dest_dir: str
    files_copied: int
    resolved_mcp_commands: dict[str, str] = Field(default_factory=dict)


def find_symlinks(root: Path) -> list[Path]:
    symlinks: list[Path] = []
    if root.is_symlink():
        symlinks.append(root)
        return symlinks
    if not root.exists():
        return symlinks
    for p in root.rglob("*"):
        if p.is_symlink():
            symlinks.append(p)
    return symlinks


def validate_plugin_manifest(plugin_dir: Path) -> dict[str, Any]:
    """Validate a plugin directory against Acpira schema-1 and zero-symlink rules."""
    if not plugin_dir.is_dir():
        raise ValueError(f"Plugin path is not a directory: {plugin_dir}")

    symlinks = find_symlinks(plugin_dir)
    if symlinks:
        raise ValueError(
            f"Acpira freeze forbids symlinks inside plugin '{plugin_dir.name}': "
            + ", ".join(str(s) for s in symlinks)
        )

    manifest_path = plugin_dir / "plugin.json"
    if not manifest_path.is_file():
        raise ValueError(f"Missing plugin.json in {plugin_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"plugin.json in {plugin_dir} must be a JSON object")

    if manifest.get("schema") != 1:
        raise ValueError(
            f"Plugin '{plugin_dir.name}' must declare schema == 1, got {manifest.get('schema')!r}"
        )

    plugin_id = manifest.get("id")
    if not isinstance(plugin_id, str) or not PLUGIN_ID_RE.match(plugin_id):
        raise ValueError(
            f"Plugin id {plugin_id!r} must match lowercase [a-z0-9-]+ with no underscores"
        )
    if plugin_id != plugin_dir.name:
        raise ValueError(
            f"Plugin folder '{plugin_dir.name}' must match manifest id '{plugin_id}'"
        )

    for required_key in ("version", "name", "description"):
        val = manifest.get(required_key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(
                f"Plugin '{plugin_id}' missing required non-empty string field '{required_key}'"
            )

    contributes = manifest.get("contributes") or {}
    if not isinstance(contributes, dict):
        raise ValueError(f"Plugin '{plugin_id}' contributes must be a JSON object")

    runtime = contributes.get("runtime")
    if isinstance(runtime, dict):
        for method_name in runtime.get("methods") or []:
            if not isinstance(method_name, str) or not PLUGIN_METHOD_RE.match(method_name):
                raise ValueError(
                    f"Plugin '{plugin_id}' runtime method {method_name!r} must match "
                    f"{PLUGIN_METHOD_RE.pattern} (lowercase only, no camelCase)"
                )

    for ui_entry in contributes.get("ui") or []:
        if not isinstance(ui_entry, dict):
            continue
        method_name = ui_entry.get("method")
        if method_name is not None and (
            not isinstance(method_name, str) or not PLUGIN_METHOD_RE.match(method_name)
        ):
            raise ValueError(
                f"Plugin '{plugin_id}' UI method {method_name!r} must match "
                f"{PLUGIN_METHOD_RE.pattern}"
            )

    style_rel = contributes.get("style")
    if style_rel is not None:
        if not isinstance(style_rel, str) or not style_rel.strip():
            raise ValueError(f"Plugin '{plugin_id}' contributes.style must be a non-empty relative path")
        style_path_rel = Path(style_rel)
        if style_path_rel.is_absolute() or ".." in style_path_rel.parts:
            raise ValueError(
                f"Plugin '{plugin_id}' contributes.style {style_rel!r} must stay inside the plugin directory"
            )
        if not (plugin_dir / style_path_rel).is_file():
            raise ValueError(
                f"Plugin '{plugin_id}' contributes.style {style_rel!r} not found in {plugin_dir}"
            )

    hooks = contributes.get("hooks")
    if hooks is not None:
        if not isinstance(hooks, dict):
            raise ValueError(f"Plugin '{plugin_id}' contributes.hooks must be an object")
        for hook_name, hook_spec in hooks.items():
            if hook_name == "context" and isinstance(hook_spec, list):
                if not all(isinstance(p, str) and p.strip() for p in hook_spec):
                    raise ValueError(
                        f"Plugin '{plugin_id}' hook 'context' list entries must be non-empty strings"
                    )
            elif isinstance(hook_spec, str):
                if not hook_spec.strip():
                    raise ValueError(f"Plugin '{plugin_id}' hook '{hook_name}' command is empty")
            elif isinstance(hook_spec, dict):
                run_val = hook_spec.get("run")
                if not isinstance(run_val, str) or not run_val.strip():
                    raise ValueError(
                        f"Plugin '{plugin_id}' hook '{hook_name}' must declare non-empty string 'run'"
                    )
            else:
                raise ValueError(
                    f"Plugin '{plugin_id}' hook '{hook_name}' must be a string or {{'run': ...}} object (got {type(hook_spec).__name__})"
                )

    mcp_section = contributes.get("mcp")
    if isinstance(mcp_section, dict):
        for server_name, server_cfg in mcp_section.items():
            if not isinstance(server_cfg, dict):
                continue
            cmd = server_cfg.get("command")
            if not isinstance(cmd, str) or not cmd.strip() or " " in cmd:
                raise ValueError(
                    f"Plugin '{plugin_id}' MCP server '{server_name}' command {cmd!r} "
                    "must be a bare executable name or plugin-relative file without spaces"
                )

    return manifest


def _collect_mcp_executables(
    manifest: dict[str, Any], venv_bin: Path
) -> dict[str, str]:
    """Resolve workspace MCP executables referenced by `contributes.mcp` into absolute `.venv/bin` paths."""
    resolved_map: dict[str, str] = {}
    contributes = manifest.get("contributes")
    if not isinstance(contributes, dict):
        return resolved_map

    mcp_section = contributes.get("mcp")
    if not isinstance(mcp_section, dict):
        return resolved_map

    for server_name, server_cfg in mcp_section.items():
        if not isinstance(server_cfg, dict):
            continue
        cmd = str(server_cfg.get("command") or "")
        args = server_cfg.get("args") or []

        exe_name: str | None = None
        if isinstance(args, list):
            for arg in args:
                arg_str = str(arg)
                if arg_str in WORKSPACE_MCP_COMMANDS or (venv_bin / arg_str).is_file():
                    exe_name = arg_str
                    break
        if exe_name is None and cmd in WORKSPACE_MCP_COMMANDS:
            exe_name = cmd

        if exe_name is not None:
            resolved_map[exe_name] = str((venv_bin / exe_name).resolve())
        elif cmd:
            resolved_map[server_name] = cmd

    return resolved_map


def install_acpira_plugins(
    acpira_home: Path,
    *,
    plugins_dir: Path | None = None,
    venv_bin: Path | None = None,
    force: bool = True,
    prune: bool = False,
    legacy_plugin_ids: Iterable[str] | None = None,
) -> list[InstalledPluginRecord]:
    """Copy (never symlink) every plugin in `plugins/` into `<acpira_home>/plugins/<id>/`.

    For plugins contributing MCP servers via `run_mcp.py`, writes `workspace_bin.json`
    inside the installed plugin folder with resolved `.venv/bin` paths so `plugin.json`
    stays compliant with Acpira's strict static checker (no absolute paths with spaces).
    """
    lemmata_root = find_lemmata_root()
    src_root = (plugins_dir or (lemmata_root / "plugins")).resolve()
    resolved_venv_bin = (venv_bin or find_venv_bin(lemmata_root)).resolve()

    if not src_root.is_dir():
        raise FileNotFoundError(f"Plugins source directory not found: {src_root}")

    dest_plugins_root = acpira_home.expanduser().resolve() / "plugins"
    dest_plugins_root.mkdir(parents=True, exist_ok=True)

    pkg_srcs = [
        str(p.resolve())
        for p in sorted((lemmata_root / "packages").glob("*/src"))
        if p.is_dir()
    ]

    installed: list[InstalledPluginRecord] = []
    for plugin_dir in sorted(p for p in src_root.iterdir() if p.is_dir()):
        if plugin_dir.name.startswith(".") or plugin_dir.name == "__pycache__":
            continue

        manifest = validate_plugin_manifest(plugin_dir)
        plugin_id = str(manifest["id"])
        dest_dir = dest_plugins_root / plugin_id

        if dest_dir.is_symlink():
            dest_dir.unlink()
        elif dest_dir.exists():
            if not force:
                continue
            shutil.rmtree(dest_dir)

        dest_dir.mkdir(parents=True, exist_ok=True)
        files_copied = 0
        resolved_mcps = _collect_mcp_executables(manifest, resolved_venv_bin)

        for item in sorted(plugin_dir.rglob("*")):
            if "__pycache__" in item.parts or item.suffix == ".pyc":
                continue
            if item.is_symlink():
                raise ValueError(f"Refusing to install symlink: {item}")
            rel = item.relative_to(plugin_dir)
            target = dest_dir / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target, follow_symlinks=False)
            files_copied += 1

        # Write `workspace_bin.json` next to `run_mcp.py` / `runtime.py` so MCP servers and
        # the resident runtime resolve the workspace `.venv` Python cleanly even from GUI .app.
        # Keep the `.venv/bin/python` symlink path UNRESOLVED so Python reads `.venv/pyvenv.cfg`.
        if (dest_dir / "run_mcp.py").is_file() or (dest_dir / "runtime.py").is_file() or resolved_mcps:
            venv_python = resolved_venv_bin / "python"
            if not (venv_python.exists() or venv_python.is_symlink()):
                venv_python = resolved_venv_bin / "python3"
            venv_python_str = (
                str(Path(os.path.abspath(venv_python)))
                if (venv_python.exists() or venv_python.is_symlink())
                else ""
            )
            ws_bin_payload = {
                "venv_bin": str(Path(os.path.abspath(resolved_venv_bin))),
                "venv_python": venv_python_str,
                "executables": resolved_mcps,
                "pythonpath": pkg_srcs,
            }
            (dest_dir / "workspace_bin.json").write_text(
                json.dumps(ws_bin_payload, indent=2) + "\n", encoding="utf-8"
            )
            files_copied += 1

        dest_symlinks = find_symlinks(dest_dir)
        if dest_symlinks:
            raise RuntimeError(
                f"Installed plugin '{plugin_id}' unexpectedly contains symlinks: {dest_symlinks}"
            )

        installed.append(
            InstalledPluginRecord(
                plugin_id=plugin_id,
                version=str(manifest["version"]),
                dest_dir=str(dest_dir),
                files_copied=files_copied,
                resolved_mcp_commands=resolved_mcps,
            )
        )

    if prune:
        active_ids = {rec.plugin_id for rec in installed}
        prune_ids = (
            frozenset(legacy_plugin_ids)
            if legacy_plugin_ids is not None
            else _load_legacy_plugin_ids(lemmata_root)
        )
        for legacy_id in sorted(prune_ids - active_ids):
            legacy_dir = dest_plugins_root / legacy_id
            if legacy_dir.is_symlink():
                legacy_dir.unlink()
            elif legacy_dir.is_dir():
                shutil.rmtree(legacy_dir)

    return installed


def install_antigravity_plugin(
    plugins_root: Path,
    *,
    plugins_dir: Path | None = None,
    venv_bin: Path | None = None,
    mcp_command: str | None = None,
    mcp_args: Sequence[str] = (),
    mcp_env: Mapping[str, str] | None = None,
    include_mcp_config: bool = True,
) -> Path:
    """Install a native Antigravity `lemmata` plugin with rules, skills, and lifecycle hooks."""
    src_plugins = (plugins_dir or (find_lemmata_root() / "plugins")).resolve()
    src_lemmata = src_plugins / "lemmata"
    if not src_lemmata.is_dir():
        raise FileNotFoundError(f"Lemmata plugin source directory not found: {src_lemmata}")

    plugin_root = plugins_root.expanduser().resolve() / "lemmata"
    rules_dir = plugin_root / "rules"
    skills_dst = plugin_root / "skills" / "lemmata"
    rules_dir.mkdir(parents=True, exist_ok=True)

    plugin_meta: dict[str, Any] = {"name": "lemmata"}
    src_manifest = src_lemmata / "plugin.json"
    if src_manifest.is_file():
        try:
            parsed_src = json.loads(src_manifest.read_text(encoding="utf-8"))
            if isinstance(parsed_src, dict) and isinstance(parsed_src.get("version"), str):
                plugin_meta["version"] = parsed_src["version"]
        except (OSError, json.JSONDecodeError):
            pass

    (plugin_root / "plugin.json").write_text(
        json.dumps(plugin_meta, indent=2) + "\n",
        encoding="utf-8",
    )

    if include_mcp_config and mcp_command:
        mcp_config = {
            "mcpServers": {
                "lemmata": {
                    "command": mcp_command,
                    "args": list(mcp_args),
                    "env": dict(mcp_env or {}),
                }
            }
        }
        (plugin_root / "mcp_config.json").write_text(
            json.dumps(mcp_config, indent=2) + "\n",
            encoding="utf-8",
        )

    if venv_bin is not None:
        ws_bin_payload = {
            "venv_bin": str(Path(os.path.abspath(venv_bin))),
        }
        (plugin_root / "workspace_bin.json").write_text(
            json.dumps(ws_bin_payload, indent=2) + "\n",
            encoding="utf-8",
        )

    src_context = src_lemmata / "prompts" / "physics_context.md"
    if src_context.is_file():
        shutil.copy2(src_context, rules_dir / "AGENTS.md")

    src_skills = src_lemmata / "skills" / "lemmata"
    if src_skills.is_dir():
        if skills_dst.exists():
            shutil.rmtree(skills_dst)
        shutil.copytree(src_skills, skills_dst)

    src_agy_hooks = src_lemmata / "agy_hooks.py"
    if src_agy_hooks.is_file():
        shutil.copy2(src_agy_hooks, plugin_root / "agy_hooks.py")
        hooks_cfg = {
            "lemmata-lifecycle": {
                "PreToolUse": [
                    {
                        "matcher": "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content|run_command|bash|Bash",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 ./agy_hooks.py pre-tool",
                                "timeout": 10,
                            }
                        ],
                    }
                ],
                "PostToolUse": [
                    {
                        "matcher": "write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 ./agy_hooks.py post-tool",
                                "timeout": 10,
                            }
                        ],
                    }
                ],
                "PreInvocation": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 ./agy_hooks.py pre-invocation",
                                "timeout": 10,
                            }
                        ],
                    }
                ],
            }
        }
        (plugin_root / "hooks.json").write_text(
            json.dumps(hooks_cfg, indent=2) + "\n",
            encoding="utf-8",
        )

    return plugin_root
