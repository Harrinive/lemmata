"""Resolve matching VS Code multi-folder workspaces and hand off pending workbench views."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from lemmata_core import load_lemmata_config

VSCodeTargetKind = Literal["workspace_file", "folder"]
VSCodeTargetSource = Literal["config", "vscode_storage", "local_scan", "folder_fallback"]
PendingViewKind = Literal["knowledge", "compute"]
WindowPlacement = Literal["main", "new_window"]

PENDING_VSCODE_VIEW_RELPATH = Path(".research") / ".pending_vscode_view.json"


def normalize_window_placement(raw: str | None) -> WindowPlacement:
    """Normalize a window placement string into `'main'` or `'new_window'` (default `'main'`)."""
    cleaned = (raw or "").strip().lower()
    if cleaned in {"new_window", "new", "detach", "standalone"}:
        return "new_window"
    if cleaned in {"main", "dock", "inline"}:
        return "main"
    return "main"


@dataclass(frozen=True)
class VSCodeWorkspaceTarget:
    path: Path
    kind: VSCodeTargetKind
    source: VSCodeTargetSource


@dataclass(frozen=True)
class PendingVSCodeView:
    view: PendingViewKind
    workspace: str
    created_at: float
    expires_at: float
    token: str
    window: WindowPlacement = "main"


def pending_vscode_view_path(workspace: Path) -> Path:
    return workspace.expanduser().resolve() / PENDING_VSCODE_VIEW_RELPATH


def _strip_jsonc_comments(raw: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw)
    in_string = False
    while i < n:
        ch = raw[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "/":
            i += 2
            while i < n and raw[i] not in ("\n", "\r"):
                i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                if raw[i] in ("\n", "\r"):
                    out.append(raw[i])
                i += 1
            i = i + 2 if i + 1 < n else n
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_jsonc_trailing_commas(raw: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw)
    in_string = False
    while i < n:
        ch = raw[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and raw[j] in (" ", "\t", "\n", "\r"):
                j += 1
            if j < n and raw[j] in ("}", "]"):
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _loads_jsonc(raw: str) -> Any:
    cleaned = _strip_jsonc_trailing_commas(_strip_jsonc_comments(raw))
    return json.loads(cleaned)


def _file_uri_to_path(raw_uri: str) -> Path | None:
    parsed = urllib.parse.urlparse(raw_uri.strip())
    if parsed.scheme.lower() != "file":
        return None
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        return None
    decoded = urllib.parse.unquote(parsed.path)
    if not decoded:
        return None
    if (
        sys.platform == "win32"
        and len(decoded) >= 3
        and decoded[0] == "/"
        and decoded[1].isalpha()
        and decoded[2] == ":"
    ):
        decoded = decoded[1:]
    return Path(decoded)


def parse_code_workspace_folders(workspace_file: Path) -> list[Path]:
    """Parse local folder paths from a JSONC `.code-workspace` file."""
    try:
        raw = workspace_file.read_text(encoding="utf-8")
        data = _loads_jsonc(raw)
    except (OSError, json.JSONDecodeError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    folders = data.get("folders")
    if not isinstance(folders, list):
        return []

    base_dir = workspace_file.expanduser().resolve().parent
    resolved_folders: list[Path] = []
    for entry in folders:
        if not isinstance(entry, dict):
            continue
        raw_path = entry.get("path")
        if isinstance(raw_path, str) and raw_path.strip():
            try:
                p = Path(raw_path.strip()).expanduser()
                resolved = p.resolve() if p.is_absolute() else (base_dir / p).resolve()
                resolved_folders.append(resolved)
            except OSError:
                continue
            continue
        raw_uri = entry.get("uri")
        if isinstance(raw_uri, str) and raw_uri.strip():
            uri_path = _file_uri_to_path(raw_uri)
            if uri_path is not None:
                try:
                    resolved_folders.append(uri_path.expanduser().resolve())
                except OSError:
                    continue
    return resolved_folders


def _default_vscode_storage_json_path() -> Path:
    env_override = os.environ.get("LEMMATA_VSCODE_STORAGE_JSON", "").strip()
    if env_override:
        return Path(env_override).expanduser()
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "Code"
            / "User"
            / "globalStorage"
            / "storage.json"
        )
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "Code" / "User" / "globalStorage" / "storage.json"
    xdg_config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg_config) / "Code" / "User" / "globalStorage" / "storage.json"


def _extract_workspace_file_path(raw_value: Any) -> Path | None:
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    stripped = raw_value.strip()
    if stripped.lower().startswith("file://"):
        p = _file_uri_to_path(stripped)
        if p is None or p.suffix.lower() != ".code-workspace":
            return None
        return p
    return None


def _collect_storage_candidates(storage_path: Path) -> tuple[set[Path], set[Path]]:
    """Return `(active_window_paths, profile_association_paths)` from VS Code `storage.json`."""
    active_paths: set[Path] = set()
    profile_paths: set[Path] = set()
    if not storage_path.is_file():
        return active_paths, profile_paths
    try:
        data = json.loads(storage_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return active_paths, profile_paths
    if not isinstance(data, dict):
        return active_paths, profile_paths

    windows_state = data.get("windowsState")
    if isinstance(windows_state, dict):
        window_entries: list[Any] = []
        last_active = windows_state.get("lastActiveWindow")
        if isinstance(last_active, dict):
            window_entries.append(last_active)
        opened = windows_state.get("openedWindows")
        if isinstance(opened, list):
            window_entries.extend(w for w in opened if isinstance(w, dict))
        for win in window_entries:
            ws_ident = win.get("workspaceIdentifier")
            if not isinstance(ws_ident, dict):
                continue
            cand = _extract_workspace_file_path(ws_ident.get("configURIPath"))
            if cand is not None:
                try:
                    active_paths.add(cand.expanduser().resolve())
                except OSError:
                    continue

    profile_assoc = data.get("profileAssociations")
    if isinstance(profile_assoc, dict):
        ws_map = profile_assoc.get("workspaces")
        if isinstance(ws_map, dict):
            for key in ws_map:
                cand = _extract_workspace_file_path(key)
                if cand is not None:
                    try:
                        profile_paths.add(cand.expanduser().resolve())
                    except OSError:
                        continue

    return active_paths, profile_paths


def _collect_local_candidates(workspace: Path) -> set[Path]:
    found: set[Path] = set()
    scan_dirs = [workspace]
    sibling_workspaces = workspace.parent / "workspaces"
    if sibling_workspaces != workspace:
        scan_dirs.append(sibling_workspaces)
    for directory in scan_dirs:
        try:
            if not directory.is_dir():
                continue
            for item in directory.glob("*.code-workspace"):
                try:
                    found.add(item.resolve())
                except OSError:
                    continue
        except OSError:
            continue
    return found


def resolve_vscode_workspace_target(
    workspace: Path,
    *,
    storage_json_path: Path | None = None,
    config_override: str | None = None,
) -> VSCodeWorkspaceTarget:
    """Resolve the best `.code-workspace` file (or folder fallback) for `workspace`."""
    ws_resolved = workspace.expanduser().resolve()

    raw_override = config_override.strip() if isinstance(config_override, str) else ""
    if not raw_override:
        cfg_file = ws_resolved / "lemmata.yaml"
        if cfg_file.is_file():
            try:
                cfg_ws = load_lemmata_config(cfg_file).vscode_workspace
                if isinstance(cfg_ws, str):
                    raw_override = cfg_ws.strip()
            except Exception:
                raw_override = ""

    if raw_override:
        with contextlib.suppress(OSError):
            override_p = Path(raw_override).expanduser()
            resolved_override = (
                override_p.resolve() if override_p.is_absolute() else (ws_resolved / override_p).resolve()
            )
            if resolved_override.is_file():
                return VSCodeWorkspaceTarget(
                    path=resolved_override,
                    kind="workspace_file",
                    source="config",
                )
            if resolved_override.is_dir():
                return VSCodeWorkspaceTarget(
                    path=resolved_override,
                    kind="folder",
                    source="config",
                )

    storage_path = (
        storage_json_path.expanduser()
        if storage_json_path is not None
        else _default_vscode_storage_json_path()
    )
    active_storage, profile_storage = _collect_storage_candidates(storage_path)
    local_scan = _collect_local_candidates(ws_resolved)

    all_candidates = active_storage | profile_storage | local_scan
    ranked: list[tuple[tuple[int, int, int, int, str], Path, VSCodeTargetSource]] = []
    ws_name_lower = ws_resolved.name.lower()

    for cand in all_candidates:
        if not cand.is_file():
            continue
        folders = parse_code_workspace_folders(cand)
        if ws_resolved not in folders:
            continue
        folder_index = folders.index(ws_resolved)
        if cand in active_storage:
            storage_rank = 0
            source: VSCodeTargetSource = "vscode_storage"
        elif cand in profile_storage:
            storage_rank = 1
            source = "vscode_storage"
        else:
            storage_rank = 2
            source = "local_scan"

        sort_key = (
            0 if folder_index == 0 else 1,
            storage_rank,
            0 if cand.stem.lower() == ws_name_lower else 1,
            0 if cand.parent == ws_resolved else 1,
            str(cand),
        )
        ranked.append((sort_key, cand, source))

    if ranked:
        ranked.sort(key=lambda item: item[0])
        _, best_path, best_source = ranked[0]
        return VSCodeWorkspaceTarget(
            path=best_path,
            kind="workspace_file",
            source=best_source,
        )

    return VSCodeWorkspaceTarget(
        path=ws_resolved,
        kind="folder",
        source="folder_fallback",
    )


def write_pending_vscode_view(
    workspace: Path,
    view: PendingViewKind,
    *,
    window: WindowPlacement = "main",
    ttl_seconds: float = 20.0,
    now: float | None = None,
) -> PendingVSCodeView:
    """Atomically write `<workspace>/.research/.pending_vscode_view.json` for VS Code pickup."""
    if view not in ("knowledge", "compute"):
        raise ValueError(f"Unsupported pending VS Code view: {view!r}")
    window_norm = normalize_window_placement(window)
    ws_resolved = workspace.expanduser().resolve()
    created_at = float(time.time() if now is None else now)
    expires_at = created_at + max(0.0, float(ttl_seconds))
    pending = PendingVSCodeView(
        view=view,
        workspace=str(ws_resolved),
        created_at=created_at,
        expires_at=expires_at,
        token=secrets.token_hex(16),
        window=window_norm,
    )

    dest = pending_vscode_view_path(ws_resolved)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            prefix=".pending_vscode_view.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(asdict(pending), handle, indent=2)
            handle.write("\n")
            handle.flush()
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                tmp_path.unlink(missing_ok=True)
        raise
    return pending


def find_vscode_cli() -> str | None:
    """Locate the `code` CLI executable on PATH or standard macOS install locations."""
    found = shutil.which("code")
    if found:
        return found
    if sys.platform == "darwin":
        candidates = (
            Path("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"),
            Path.home()
            / "Applications"
            / "Visual Studio Code.app"
            / "Contents"
            / "Resources"
            / "app"
            / "bin"
            / "code",
        )
        for cand in candidates:
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
    return None


def launch_vscode_target(target: VSCodeWorkspaceTarget) -> bool:
    """Open a `.code-workspace` file or folder in VS Code without blocking."""
    cli = find_vscode_cli()
    if cli:
        try:
            subprocess.Popen(
                [cli, str(target.path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            return False

    if sys.platform == "darwin":
        open_bin = shutil.which("open")
        if open_bin:
            try:
                subprocess.Popen(
                    [open_bin, "-a", "Visual Studio Code", str(target.path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except OSError:
                return False
    return False
