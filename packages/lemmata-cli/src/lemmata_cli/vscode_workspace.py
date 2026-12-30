"""Resolve matching VS Code multi-folder workspaces and hand off pending workbench views."""

from __future__ import annotations

import contextlib
import json
import os
import posixpath
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from lemmata_core import load_lemmata_config

VSCodeTargetKind = Literal["workspace_file", "folder"]
VSCodeTargetSource = Literal["config", "vscode_storage", "local_scan", "folder_fallback"]
VSCodeViewKind = Literal["workspace", "compute", "knowledge"]
PendingViewKind = Literal["knowledge", "compute"]
WindowPlacement = Literal["main", "new_window"]

PENDING_VSCODE_VIEW_RELPATH = Path(".lemmata") / ".pending_vscode_view.json"


def normalize_vscode_view(raw: str | None) -> VSCodeViewKind:
    """Normalize a VS Code view string into `'workspace'`, `'compute'`, or `'knowledge'`."""
    cleaned = (raw or "").strip().lower()
    if cleaned in {"workspace", "vscode", "code", "folder"}:
        return "workspace"
    if cleaned in {"compute", "studies", "matrix", "sweep"}:
        return "compute"
    return "knowledge"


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
        cfg_file = ws_resolved / "lemmata" / "config.yaml"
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
    """Atomically write `<workspace>/.lemmata/.pending_vscode_view.json` for VS Code pickup."""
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


def _normalize_remote_posix_path(raw_path: str) -> str:
    collapsed = "/" + raw_path.lstrip("/") if raw_path else "/"
    return posixpath.normpath(collapsed)


def _is_ascii_digits(value: str) -> bool:
    return bool(value) and value.isascii() and value.isdigit()


def _open_os_url(url: str) -> bool:
    try:
        if sys.platform == "darwin":
            open_bin = shutil.which("open")
            if open_bin:
                subprocess.Popen(
                    [open_bin, url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
        elif sys.platform == "win32":
            startfile = getattr(os, "startfile", None)
            if callable(startfile):
                startfile(url)
                return True
        elif shutil.which("xdg-open"):
            subprocess.Popen(
                ["xdg-open", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
    except OSError:
        return False
    return False


@dataclass(frozen=True)
class RemoteSSHWorkspace:
    host: str
    remote_path: str
    user: str | None = None
    port: int | None = None


_HEX_STRING_RE = re.compile(r"^[0-9a-fA-F]+$")
_PERCENT_TOKEN_RE = re.compile(r"%([0-9a-fA-F]{2})?")
_UNENCODED_URI_PATH_CHARS = frozenset(' \t\r\n<>"\\^`{|}')


def _validate_ssh_host_user_port(
    host: str, user: str | None, port: int | None
) -> tuple[str, str | None, int | None] | None:
    if not host or host.startswith("-"):
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in host):
        return None
    if user is not None and any(ch.isspace() or ord(ch) < 32 for ch in user):
        return None
    if port is not None and not (1 <= port <= 65535):
        return None
    return host, user, port


def _parse_ssh_netloc(netloc: str) -> tuple[str, str | None, int | None] | None:
    if not netloc:
        return None
    if "@" in netloc:
        raw_user, hostport = netloc.rsplit("@", 1)
        user_part = raw_user.split(":", 1)[0]
        user_clean = urllib.parse.unquote(user_part).strip()
        user: str | None = user_clean or None
    else:
        user = None
        hostport = netloc

    port: int | None = None
    if hostport.startswith("["):
        end_bracket = hostport.find("]")
        if end_bracket <= 1:
            return None
        raw_host = hostport[1:end_bracket]
        remainder = hostport[end_bracket + 1 :]
        if remainder:
            if not remainder.startswith(":") or not _is_ascii_digits(remainder[1:]):
                return None
            port = int(remainder[1:])
    elif ":" in hostport:
        left, right = hostport.rsplit(":", 1)
        if ":" in left or not _is_ascii_digits(right):
            return None
        raw_host = left
        port = int(right)
    else:
        raw_host = hostport

    host = urllib.parse.unquote(raw_host).strip()
    return _validate_ssh_host_user_port(host, user, port)


def _decode_ssh_uri_path(raw_path: str, *, unquote_path: bool | None = None) -> str:
    """Decode a remote SSH URI path without corrupting literal `%XX` in unencoded Acpira paths.

    Acpira stores remote `ssh://` paths unencoded (literal spaces and literal `%XX` preserved).
    When `unquote_path` is `None` (default), only strictly percent-encoded `%20` spaces (with no
    unencoded whitespace, non-ASCII, bare `%`, or other `%XX` sequences) are decoded so legacy
    percent-encoded URIs like `ssh://host/My%20Project` still work without corrupting unencoded
    Acpira paths containing literal `%25`, `%AB`, `%2F`, or mixed spaces + `%20`.
    """
    if not raw_path or "%" not in raw_path or unquote_path is False:
        return raw_path
    if unquote_path is True:
        try:
            return urllib.parse.unquote(raw_path, errors="strict")
        except UnicodeDecodeError:
            return raw_path

    if any(ord(ch) > 127 or ch in _UNENCODED_URI_PATH_CHARS for ch in raw_path):
        return raw_path

    tokens = list(_PERCENT_TOKEN_RE.finditer(raw_path))
    if not tokens:
        return raw_path
    if any(m.group(1) is None for m in tokens):
        return raw_path
    if all(m.group(1) == "20" for m in tokens):
        return raw_path.replace("%20", " ")
    return raw_path


def parse_remote_ssh_workspace(
    raw: str | None, *, unquote_path: bool | None = None
) -> RemoteSSHWorkspace | None:
    """Parse an Acpira SSH workspace URI (`ssh://[user@]host[:port]/path`) preserving host case."""
    if not raw:
        return None
    text = raw.strip()
    if not text:
        return None
    parsed = urllib.parse.urlsplit(text)
    if parsed.scheme.lower() != "ssh" or not parsed.netloc:
        return None

    # Parse `parsed.netloc` directly because `parsed.hostname` lowercases SSH host aliases.
    netloc_parts = _parse_ssh_netloc(parsed.netloc)
    if netloc_parts is None:
        return None
    host, user, port = netloc_parts

    decoded_path = _decode_ssh_uri_path(parsed.path, unquote_path=unquote_path)
    if any(ch in ("\x00", "\r", "\n") for ch in decoded_path):
        return None
    remote_path = _normalize_remote_posix_path(decoded_path)

    return RemoteSSHWorkspace(host=host, remote_path=remote_path, user=user, port=port)


def format_remote_ssh_uri(remote: RemoteSSHWorkspace) -> str:
    """Format an Acpira canonical `ssh://[user@]<host>[:port]<norm_posix_path>` URI.

    Preserves exact host alias case and literal spaces (no percent-encoding), and strips
    trailing slashes except for `/`.
    """
    norm_path = _normalize_remote_posix_path(remote.remote_path)
    host = remote.host.strip()
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        host_part = f"[{host}]"
    else:
        host_part = host
    user_prefix = f"{remote.user}@" if remote.user else ""
    port_suffix = f":{remote.port}" if remote.port is not None else ""
    return f"ssh://{user_prefix}{host_part}{port_suffix}{norm_path}"


def normalize_workspace_key(raw: Path | str | None) -> str | None:
    """Return canonical `ssh://...` for SSH URIs or resolved local path string for local paths."""
    if raw is None:
        return None
    if isinstance(raw, Path):
        with contextlib.suppress(OSError):
            return str(raw.expanduser().resolve())
        return str(raw)
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    remote = parse_remote_ssh_workspace(cleaned)
    if remote is not None:
        return format_remote_ssh_uri(remote)
    if cleaned.lower().startswith("ssh://"):
        return cleaned
    with contextlib.suppress(OSError):
        return str(Path(cleaned).expanduser().resolve())
    return cleaned


def parse_vscode_ssh_remote_authority(
    authority: str,
) -> tuple[str, str | None, int | None] | None:
    """Exact inverse of `format_vscode_ssh_remote_authority`.

    Accepts `ssh-remote+<host>`, `ssh-remote+[user@]host[:port]` (including IPv6 `[...]`),
    or `ssh-remote+<hex-encoded JSON {hostName, user?, port?}>` and returns `(host, user, port)`.
    """
    if not isinstance(authority, str):
        return None
    text = authority.strip()
    prefix = "ssh-remote+"
    if not text.lower().startswith(prefix):
        return None
    raw_auth = text[len(prefix) :].strip()
    if not raw_auth:
        return None

    if len(raw_auth) % 2 == 0 and _HEX_STRING_RE.match(raw_auth):
        decoded_json: Any = None
        is_json_dict = False
        try:
            decoded_text = bytes.fromhex(raw_auth).decode("utf-8")
            decoded_json = json.loads(decoded_text)
            is_json_dict = isinstance(decoded_json, dict)
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            is_json_dict = False
        if is_json_dict:
            raw_host = decoded_json.get("hostName")
            if not isinstance(raw_host, str):
                return None
            host = raw_host.strip()
            raw_user = decoded_json.get("user")
            user: str | None = None
            if raw_user is not None:
                if not isinstance(raw_user, str):
                    return None
                user = raw_user.strip() or None
            raw_port = decoded_json.get("port")
            port: int | None = None
            if raw_port is not None:
                if isinstance(raw_port, bool):
                    return None
                if isinstance(raw_port, int):
                    port = raw_port
                elif isinstance(raw_port, str) and _is_ascii_digits(raw_port.strip()):
                    port = int(raw_port.strip())
                else:
                    return None
            return _validate_ssh_host_user_port(host, user, port)

    candidate = urllib.parse.unquote(raw_auth) if "%" in raw_auth else raw_auth
    return _parse_ssh_netloc(candidate)


def format_vscode_ssh_remote_authority(remote: RemoteSSHWorkspace) -> str:
    """Format a VS Code Remote-SSH authority matching `HostInfo.toAuthorityString`.

    VS Code hex-encodes a compact JSON descriptor whenever the host contains
    uppercase letters, special characters (`/`, `\\`, `+`, `:`), a user, or a
    port so URI parsers cannot lowercase or break SSH host aliases or IPv6 hosts.
    """
    needs_hex = bool(
        remote.user
        or remote.port is not None
        or remote.host.lower() != remote.host
        or any(ch in remote.host for ch in ("/", "\\", "+", ":"))
    )
    if needs_hex:
        payload: dict[str, Any] = {"hostName": remote.host}
        if remote.user:
            payload["user"] = remote.user
        if remote.port is not None:
            payload["port"] = remote.port
        encoded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8").hex()
        return f"ssh-remote+{encoded}"
    return f"ssh-remote+{remote.host}"


def build_vscode_remote_uri(
    remote: RemoteSSHWorkspace,
    *,
    remote_path: str | None = None,
    line: int | None = None,
    for_url_handler: bool = False,
) -> str:
    """Build a `vscode-remote://` CLI URI or `vscode://vscode-remote/` OS URL for an SSH target."""
    authority = format_vscode_ssh_remote_authority(remote)
    raw_target = remote.remote_path if remote_path is None else remote_path
    norm_path = _normalize_remote_posix_path(raw_target)
    quoted_path = urllib.parse.quote(norm_path, safe="/:")
    suffix = f":{line}" if line and line > 0 else ""
    if for_url_handler:
        return f"vscode://vscode-remote/{authority}{quoted_path}{suffix}"
    return f"vscode-remote://{authority}{quoted_path}"


def launch_vscode_remote_target(
    remote: RemoteSSHWorkspace,
    *,
    remote_path: str | None = None,
    is_file: bool = False,
    line: int | None = None,
) -> bool:
    """Open a remote SSH folder or file in VS Code without blocking."""
    authority = format_vscode_ssh_remote_authority(remote)
    raw_target = remote.remote_path if remote_path is None else remote_path
    target_path = _normalize_remote_posix_path(raw_target)
    cli = find_vscode_cli()
    if cli:
        if is_file:
            if line is not None and line > 0:
                cmd = [cli, "--remote", authority, "--goto", f"{target_path}:{line}"]
            else:
                cmd = [cli, "--file-uri", build_vscode_remote_uri(remote, remote_path=target_path)]
        else:
            cmd = [cli, "--folder-uri", build_vscode_remote_uri(remote, remote_path=target_path)]
        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            return False

    url = build_vscode_remote_uri(
        remote,
        remote_path=target_path,
        line=line if is_file else None,
        for_url_handler=True,
    )
    return _open_os_url(url)


def open_remote_vscode(
    remote: RemoteSSHWorkspace,
    *,
    path: str | None = None,
    view: str = "knowledge",
    line: int | None = None,
    launch: bool = True,
    window: str | None = None,
) -> dict[str, Any]:
    """Open a remote SSH workspace folder (or confined remote file) in a VS Code Remote-SSH window."""
    view_norm = normalize_vscode_view(view)
    window_norm = normalize_window_placement(window)
    authority = format_vscode_ssh_remote_authority(remote)

    if path and str(path).strip():
        raw_path = str(path).strip()
        if any(ch in ("\x00", "\r", "\n") for ch in raw_path):
            raise ValueError(f"Refusing to open invalid remote path: {raw_path}")
        if raw_path.startswith("/"):
            candidate = _normalize_remote_posix_path(raw_path)
        else:
            candidate = _normalize_remote_posix_path(posixpath.join(remote.remote_path, raw_path))
        root_posix = PurePosixPath(remote.remote_path)
        cand_posix = PurePosixPath(candidate)
        if not cand_posix.is_relative_to(root_posix):
            raise ValueError(f"Refusing to open path outside workspace: {raw_path}")
        rel_path = cand_posix.relative_to(root_posix).as_posix()
        uri = build_vscode_remote_uri(remote, remote_path=candidate)
        launched = False
        if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
            launched = launch_vscode_remote_target(
                remote,
                remote_path=candidate,
                is_file=True,
                line=line,
            )
        return {
            "ok": True,
            "uri": uri,
            "view": view_norm,
            "path": rel_path,
            "launched": launched,
            "remote_host": remote.host,
            "remote_path": candidate,
            "remote_authority": authority,
        }

    folder_uri = build_vscode_remote_uri(remote)
    launched = False
    if launch and os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") != "1":
        launched = launch_vscode_remote_target(remote, is_file=False)

    return {
        "ok": True,
        "uri": folder_uri,
        "view": view_norm,
        "window": "main" if view_norm == "workspace" else window_norm,
        "path": None,
        "launched": launched,
        "target": folder_uri,
        "target_kind": "remote_folder",
        "target_source": "ssh_remote",
        "remote_host": remote.host,
        "remote_path": remote.remote_path,
        "remote_authority": authority,
    }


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


def launch_vscode_uri(uri: str) -> bool:
    """Dispatch a `vscode://` URI directly to VS Code without blocking."""
    cleaned = uri.strip()
    if not cleaned or os.environ.get("LEMMATA_NO_LAUNCH_VSCODE") == "1":
        return False
    try:
        if sys.platform == "darwin":
            open_bin = shutil.which("open")
            if open_bin:
                subprocess.Popen(
                    [open_bin, cleaned],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
        cli = find_vscode_cli()
        if cli:
            subprocess.Popen(
                [cli, "--open-url", cleaned],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        if sys.platform == "win32":
            startfile = getattr(os, "startfile", None)
            if callable(startfile):
                startfile(cleaned)
                return True
        elif shutil.which("xdg-open"):
            subprocess.Popen(
                ["xdg-open", cleaned],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
    except OSError:
        return False
    return False
