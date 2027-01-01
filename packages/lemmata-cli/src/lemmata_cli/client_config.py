"""MCP client auto-registration for `lemmata-mcp` across popular agent apps.

Supports Claude Code, Cursor, Antigravity, Codex, OpenCode, and Acpira with
non-destructive config merging and atomic writes.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import tomlkit
from pydantic import BaseModel

from lemmata_cli.paths import find_lemmata_root, find_venv_bin
from lemmata_cli.plugins_installer import install_acpira_plugins, install_antigravity_plugin

ClientName = Literal["claude", "cursor", "antigravity", "codex", "opencode", "acpira"]
ClientSelector = Literal["auto", "claude", "cursor", "antigravity", "codex", "opencode", "acpira"]
ConfigScope = Literal["user", "project"]

SUPPORTED_CLIENTS: tuple[ClientName, ...] = (
    "claude",
    "cursor",
    "antigravity",
    "codex",
    "opencode",
    "acpira",
)

SUPPORTED_SCOPES = {
    name: (("user",) if name in {"antigravity", "acpira"} else ("user", "project"))
    for name in SUPPORTED_CLIENTS
}


class ClientRegistrationResult(BaseModel):
    """Outcome of registering `lemmata-mcp` for one agent client."""

    client: str
    status: Literal["configured", "planned", "skipped", "error"]
    config_path: str | None = None
    detail: str = ""
    human_next_step: str = ""


def parse_client_selector(raw: str) -> ClientSelector:
    """Validate a `--client` selector."""
    norm = raw.strip().lower()
    if norm == "auto" or norm in SUPPORTED_CLIENTS:
        return norm  # type: ignore[return-value]
    valid = ", ".join(("auto", *SUPPORTED_CLIENTS))
    raise ValueError(f"Invalid client '{raw}'. Expected one of: {valid}.")


def parse_config_scope(raw: str) -> ConfigScope:
    """Validate a `--scope` selector."""
    norm = raw.strip().lower()
    if norm in {"user", "project"}:
        return norm  # type: ignore[return-value]
    raise ValueError(f"Invalid scope '{raw}'. Expected 'user' or 'project'.")


def resolve_lemmata_mcp_command(
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
    venv_bin: Path | None = None,
) -> str:
    """Resolve the best executable path for `lemmata-mcp`."""
    candidates = ("lemmata-mcp.exe", "lemmata-mcp") if os.name == "nt" else ("lemmata-mcp",)
    if venv_bin is not None:
        for name in candidates:
            cand = venv_bin / name
            if cand.is_file():
                return str(Path(os.path.abspath(cand)))
    for name in candidates:
        found = which_fn(name)
        if found:
            return found
    return "lemmata-mcp"


def detect_installed_clients(
    *,
    home_dir: Path | None = None,
    acpira_home: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    antigravity_config_env: str | None = None,
) -> list[ClientName]:
    """Detect installed agent clients on the local machine without mutating anything."""
    home = (home_dir or Path.home()).expanduser()
    resolved_acpira = (acpira_home or (home / ".acpira")).expanduser()
    ag_env = (
        antigravity_config_env
        if antigravity_config_env is not None
        else os.environ.get("ANTIGRAVITY_MCP_CONFIG", "")
    ).strip()

    detected: list[ClientName] = []
    if which_fn("claude") or (home / ".claude.json").exists() or (home / ".claude").is_dir():
        detected.append("claude")
    if which_fn("cursor") or (home / ".cursor").is_dir():
        detected.append("cursor")
    if (
        ag_env
        or which_fn("agy")
        or (home / ".gemini" / "config").is_dir()
        or (home / ".gemini" / "antigravity").is_dir()
    ):
        detected.append("antigravity")
    if which_fn("codex") or (home / ".codex").is_dir():
        detected.append("codex")
    if which_fn("opencode") or (home / ".config" / "opencode").is_dir():
        detected.append("opencode")
    if which_fn("acpira") or resolved_acpira.is_dir():
        detected.append("acpira")
    return detected


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
    except Exception:
        with _suppress_oserror():
            tmp_path.unlink()
        raise


class _suppress_oserror:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: Any) -> bool:
        return exc_type is not None and issubclass(exc_type, OSError)


def _merge_json_mcp_config(
    config_path: Path,
    *,
    top_key: str,
    server_name: str,
    server_entry: dict[str, Any],
    dry_run: bool,
) -> tuple[bool, str]:
    """Non-destructively merge one MCP server entry into a JSON config file."""
    data: dict[str, Any] = {}
    if config_path.is_file():
        raw = config_path.read_text(encoding="utf-8").strip()
        if raw:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected JSON object in {config_path}")
            data = parsed

    servers = data.get(top_key)
    if servers is None:
        servers = {}
        data[top_key] = servers
    elif not isinstance(servers, dict):
        raise ValueError(f"Expected JSON object for '{top_key}' in {config_path}")

    existing = servers.get(server_name)
    if existing == server_entry:
        return False, "Already up to date"

    servers[server_name] = server_entry
    if not dry_run:
        _atomic_write_text(config_path, json.dumps(data, indent=2) + "\n")
    return True, f"Registered '{server_name}' under '{top_key}'"


def _toml_quote(value: str) -> str:
    return json.dumps(value)


def _format_codex_toml_block(command: str, project_dir: Path | None) -> str:
    lines = [
        "[mcp_servers.lemmata]",
        f"command = {_toml_quote(command)}",
        "args = []",
    ]
    if project_dir is not None:
        lines.extend(
            [
                "",
                "[mcp_servers.lemmata.env]",
                f"LEMMATA_PROJECT_ROOT = {_toml_quote(str(project_dir.resolve()))}",
            ]
        )
    return "\n".join(lines) + "\n"


def _merge_codex_toml(
    config_path: Path,
    *,
    command: str,
    project_dir: Path | None,
    dry_run: bool,
) -> tuple[bool, str]:
    """Replace or append `[mcp_servers.lemmata]` in Codex `config.toml` while preserving other tables."""
    existing_text = ""
    if config_path.is_file():
        existing_text = config_path.read_text(encoding="utf-8")
        if existing_text.strip():
            # Fail closed on malformed TOML instead of corrupting the user's file.
            tomllib.loads(existing_text)

    document = tomlkit.parse(existing_text)
    servers = document.setdefault("mcp_servers", tomlkit.table())
    if not isinstance(servers, dict):
        raise ValueError("Expected a table for mcp_servers")
    entry: dict[str, Any] = {"command": command, "args": []}
    if project_dir is not None:
        entry["env"] = {"LEMMATA_PROJECT_ROOT": str(project_dir.resolve())}
    if servers.get("lemmata") == entry:
        return False, "Already up to date"
    servers["lemmata"] = entry
    new_text = tomlkit.dumps(document)
    before = tomllib.loads(existing_text)
    before.setdefault("mcp_servers", {})["lemmata"] = entry
    if tomllib.loads(new_text) != before:
        raise ValueError("TOML edit changed unrelated configuration")

    # Validate generated TOML before writing.
    tomllib.loads(new_text)
    if existing_text == new_text:
        return False, "Already up to date"
    if not dry_run:
        _atomic_write_text(config_path, new_text)
    return True, "Registered [mcp_servers.lemmata]"


def _resolve_antigravity_config_path(home: Path, antigravity_config_env: str | None = None) -> Path:
    env_override = (
        antigravity_config_env
        if antigravity_config_env is not None
        else os.environ.get("ANTIGRAVITY_MCP_CONFIG", "")
    ).strip()
    if env_override:
        return Path(env_override).expanduser()
    modern = home / ".gemini" / "config" / "mcp_config.json"
    if modern.parent.is_dir() or modern.is_file():
        return modern
    return home / ".gemini" / "antigravity" / "mcp_config.json"


def register_mcp_client(
    client: ClientName,
    *,
    scope: ConfigScope = "user",
    project_dir: Path | None = None,
    home_dir: Path | None = None,
    acpira_home: Path | None = None,
    lemmata_root: Path | None = None,
    venv_bin: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    antigravity_config_env: str | None = None,
    dry_run: bool = False,
) -> ClientRegistrationResult:
    """Register `lemmata-mcp` for a single agent client."""
    if scope not in SUPPORTED_SCOPES.get(client, ()):
        return ClientRegistrationResult(client=client, status="error",
            detail=f"Unsupported scope {scope!r} for {client}; supported scopes: {SUPPORTED_SCOPES.get(client, ())}")
    if client == "acpira" and project_dir is not None:
        return ClientRegistrationResult(client=client, status="error",
            detail="Acpira does not support an installer workspace binding; select the workspace in Acpira")
    home = (home_dir or Path.home()).expanduser()
    resolved_project = project_dir.expanduser().resolve() if project_dir is not None else None
    if scope == "project" and resolved_project is None:
        resolved_project = Path.cwd().resolve()

    root = (lemmata_root or find_lemmata_root()).resolve()
    resolved_venv_bin = venv_bin or find_venv_bin(root)
    mcp_cmd = resolve_lemmata_mcp_command(which_fn=which_fn, venv_bin=resolved_venv_bin)

    env_block: dict[str, str] = {}
    if resolved_project is not None:
        env_block["LEMMATA_PROJECT_ROOT"] = str(resolved_project)

    try:
        if client == "acpira":
            resolved_acpira = (acpira_home or (home / ".acpira")).expanduser()
            dest = resolved_acpira / "plugins" / "lemmata" / "plugin.json"
            if dry_run:
                return ClientRegistrationResult(
                    client="acpira",
                    status="planned",
                    config_path=str(dest),
                    detail="Would copy Acpira schema-1 plugin with lemmata-mcp wiring",
                    human_next_step="Confirm activation of the Lemmata plugin on the Acpira card.",
                )
            recs = install_acpira_plugins(
                resolved_acpira,
                plugins_dir=root / "plugins",
                venv_bin=resolved_venv_bin,
                prune=True,
            )
            names = ", ".join(r.plugin_id for r in recs) or "lemmata"
            return ClientRegistrationResult(
                client="acpira",
                status="configured",
                config_path=str(dest),
                detail=f"Installed Acpira plugin ({names}) with lemmata-mcp",
                human_next_step="Confirm activation of the Lemmata plugin on the Acpira card.",
            )

        if client == "claude":
            cfg_path = (
                resolved_project / ".mcp.json"
                if scope == "project" and resolved_project is not None
                else home / ".claude.json"
            )
            entry: dict[str, Any] = {"type": "stdio", "command": mcp_cmd, "args": []}
            if env_block:
                entry["env"] = env_block
            _, detail = _merge_json_mcp_config(
                cfg_path,
                top_key="mcpServers",
                server_name="lemmata",
                server_entry=entry,
                dry_run=dry_run,
            )
            return ClientRegistrationResult(
                client="claude",
                status="planned" if dry_run else "configured",
                config_path=str(cfg_path),
                detail=detail + (f"; global workspace binding: {resolved_project}" if scope == "user" and resolved_project is not None else ""),
                human_next_step="Start a new Claude Code session so the lemmata MCP server loads.",
            )

        if client == "cursor":
            cfg_path = (
                resolved_project / ".cursor" / "mcp.json"
                if scope == "project" and resolved_project is not None
                else home / ".cursor" / "mcp.json"
            )
            entry = {"command": mcp_cmd, "args": []}
            if env_block:
                entry["env"] = env_block
            _, detail = _merge_json_mcp_config(
                cfg_path,
                top_key="mcpServers",
                server_name="lemmata",
                server_entry=entry,
                dry_run=dry_run,
            )
            return ClientRegistrationResult(
                client="cursor",
                status="planned" if dry_run else "configured",
                config_path=str(cfg_path),
                detail=detail + (f"; global workspace binding: {resolved_project}" if scope == "user" and resolved_project is not None else ""),
                human_next_step="Reload the Cursor window to activate the lemmata MCP server.",
            )

        if client == "antigravity":
            cfg_path = _resolve_antigravity_config_path(home, antigravity_config_env)
            entry = {"command": mcp_cmd, "args": []}
            if env_block:
                entry["env"] = env_block
            _, detail = _merge_json_mcp_config(
                cfg_path,
                top_key="mcpServers",
                server_name="lemmata",
                server_entry=entry,
                dry_run=dry_run,
            )
            plugin_note = ""
            if not dry_run and (root / "plugins" / "lemmata").is_dir():
                install_antigravity_plugin(
                    home / ".gemini" / "config" / "plugins",
                    plugins_dir=root / "plugins",
                    venv_bin=resolved_venv_bin,
                    include_mcp_config=False,
                )
                plugin_note = "; installed Antigravity plugin (rules, skills, lifecycle hooks)"
            return ClientRegistrationResult(
                client="antigravity",
                status="planned" if dry_run else "configured",
                config_path=str(cfg_path),
                detail=detail
                + plugin_note
                + (
                    f"; global workspace binding: {resolved_project}"
                    if scope == "user" and resolved_project is not None
                    else ""
                ),
                human_next_step="Start a new Antigravity session so the lemmata MCP server and plugin load.",
            )

        if client == "codex":
            cfg_path = (
                resolved_project / ".codex" / "config.toml"
                if scope == "project" and resolved_project is not None
                else home / ".codex" / "config.toml"
            )
            _, detail = _merge_codex_toml(
                cfg_path,
                command=mcp_cmd,
                project_dir=resolved_project,
                dry_run=dry_run,
            )
            return ClientRegistrationResult(
                client="codex",
                status="planned" if dry_run else "configured",
                config_path=str(cfg_path),
                detail=detail + (f"; global workspace binding: {resolved_project}" if scope == "user" and resolved_project is not None else ""),
                human_next_step="Start a new Codex session so the lemmata MCP server loads.",
            )

        if client == "opencode":
            cfg_path = (
                resolved_project / "opencode.json"
                if scope == "project" and resolved_project is not None
                else home / ".config" / "opencode" / "opencode.json"
            )
            entry = {"type": "local", "command": [mcp_cmd], "enabled": True}
            if env_block:
                entry["environment"] = env_block
            _, detail = _merge_json_mcp_config(
                cfg_path,
                top_key="mcp",
                server_name="lemmata",
                server_entry=entry,
                dry_run=dry_run,
            )
            return ClientRegistrationResult(
                client="opencode",
                status="planned" if dry_run else "configured",
                config_path=str(cfg_path),
                detail=detail + (f"; global workspace binding: {resolved_project}" if scope == "user" and resolved_project is not None else ""),
                human_next_step="Restart OpenCode so the lemmata MCP server loads.",
            )

        return ClientRegistrationResult(
            client=client,
            status="error",
            detail=f"Unsupported client: {client}",
        )
    except Exception as exc:
        return ClientRegistrationResult(
            client=client,
            status="error",
            detail=str(exc),
        )


def register_mcp_clients(
    selector: ClientSelector = "auto",
    *,
    scope: ConfigScope = "user",
    project_dir: Path | None = None,
    home_dir: Path | None = None,
    acpira_home: Path | None = None,
    lemmata_root: Path | None = None,
    venv_bin: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    antigravity_config_env: str | None = None,
    dry_run: bool = False,
) -> list[ClientRegistrationResult]:
    """Register `lemmata-mcp` for one named client or all auto-detected clients."""
    if selector == "auto":
        targets = detect_installed_clients(
            home_dir=home_dir,
            acpira_home=acpira_home,
            which_fn=which_fn,
            antigravity_config_env=antigravity_config_env,
        )
        if not targets:
            return [
                ClientRegistrationResult(
                    client="auto",
                    status="skipped",
                    detail="No supported MCP clients detected (pass --client claude|cursor|antigravity|codex|opencode|acpira explicitly).",
                )
            ]
    else:
        targets = [selector]

    return [
        register_mcp_client(
            target,
            scope=scope,
            project_dir=project_dir,
            home_dir=home_dir,
            acpira_home=acpira_home,
            lemmata_root=lemmata_root,
            venv_bin=venv_bin,
            which_fn=which_fn,
            antigravity_config_env=antigravity_config_env,
            dry_run=dry_run,
        )
        for target in targets
    ]
