"""Unified Acpira v2.2.4 resident runtime for `lemmata` (v0.8.1).

Re-execs into the workspace `.venv/bin/python` via `workspace_bin.json` WITHOUT
dereferencing the interpreter symlink so `.venv/pyvenv.cfg` and `.venv` site-packages
load cleanly on both macOS and Ubuntu Linux.

Key responsibilities:
- Slim 320 px Research Manager RPCs (`Compute`, `Knowledge`, `Open in VS Code`).
- Dedicated single-worker debounced `CuratorScheduler` for automatic background
  Knowledge Graph curation on `turn.ended` (isolated from the 6-worker RPC pool,
  returning in `< 50 ms`, never calling `session/start`).
- Native left-sidebar `Quest` live pulse (`rows/set` with valid `"waiting"`/`"working"`
  states) + silent post-completion selective pull on `slurm-poll`.
- Silent binary-loss permission guard (`check_permission_guard`) and `BACKTRACKS.md`
  prompt hook.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath
from typing import Any, Literal


def _bootstrap_workspace_python() -> None:
    """Ensure sibling SDK and workspace `.venv` Python (with PyYAML/pydantic/typer) are active."""
    plugin_dir = Path(__file__).resolve().parent
    plugin_dir_str = str(plugin_dir)
    if plugin_dir_str not in sys.path:
        sys.path.insert(0, plugin_dir_str)

    cfg_path = plugin_dir / "workspace_bin.json"
    if not cfg_path.is_file():
        return
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(cfg, dict):
        return

    pypath = cfg.get("pythonpath")
    if isinstance(pypath, list):
        for p in reversed(pypath):
            if isinstance(p, str) and p and p not in sys.path:
                sys.path.insert(0, p)

    # Prefer the unresolved `.venv/bin/python` symlink inside `venv_bin` so Python loads pyvenv.cfg
    venv_bin_raw = cfg.get("venv_bin")
    venv_python_raw = cfg.get("venv_python")
    target_py: Path | None = None
    if isinstance(venv_bin_raw, str) and venv_bin_raw.strip():
        vbin = Path(os.path.abspath(venv_bin_raw.strip()))
        for cand_name in ("python", "python3"):
            cand = vbin / cand_name
            if cand.exists() or cand.is_symlink():
                target_py = cand
                break
    if target_py is None and isinstance(venv_python_raw, str) and venv_python_raw.strip():
        cand = Path(os.path.abspath(venv_python_raw.strip()))
        if cand.exists() or cand.is_symlink():
            target_py = cand

    if target_py is not None and os.environ.get("LEMMATA_RUNTIME_REEXEC") != "1":
        # Only re-exec when executed directly as `__main__`, never during test imports.
        if __name__ != "__main__":
            return
        target_venv_root = target_py.parent.parent
        in_target_venv = False
        try:
            in_target_venv = Path(sys.prefix).resolve() == target_venv_root.resolve()
        except OSError:
            in_target_venv = os.path.abspath(sys.executable) == str(target_py)

        if not in_target_venv:
            env = dict(os.environ)
            env["LEMMATA_RUNTIME_REEXEC"] = "1"
            if isinstance(pypath, list) and pypath:
                existing = env.get("PYTHONPATH", "")
                env["PYTHONPATH"] = os.pathsep.join(
                    [str(p) for p in pypath if isinstance(p, str)]
                    + ([existing] if existing else [])
                )
            os.execve(
                str(target_py),
                [str(target_py), str(Path(__file__).resolve()), *sys.argv[1:]],
                env,
            )


_bootstrap_workspace_python()

from acpira_plugin import Plugin, _lookup_session_cwd_in_db  # noqa: E402
from lemmata_cli.acpira_bridge import (  # noqa: E402
    AcpiraLocalBridge,
    bridge_state_path,
    validate_quote_drafts,
)
from lemmata_cli.view_server import dispatch_canvas_rpc  # noqa: E402
from lemmata_cli.vscode_workspace import (  # noqa: E402
    RemoteSSHWorkspace,
    format_remote_ssh_uri,
    open_remote_vscode,
    parse_remote_ssh_workspace,
)
from lemmata_cli.workbench_service import WorkbenchService  # noqa: E402
from lemmata_core import (  # noqa: E402
    RUNS_DB_REL,
    RUNS_JSONL_REL,
    WorkActivity,
    is_initialized_workspace,
)
from lemmata_kg import (  # noqa: E402
    ACTIVE_STATES,
    AcpiraSessionStatus,
    clear_active_session,
    lookup_acpira_session_statuses,
    mark_active_session,
    parse_claim_markdown,
    reconcile_archived_acpira_activities,
    record_activity,
    remove_activity,
    update_activity_state,
)
from lemmata_kg.activity import default_acpira_sessions_db_path, has_active_local_runs  # noqa: E402

plugin = Plugin("lemmata", version="0.8.1")
_bridge_lock = threading.Lock()
_acpira_bridge: AcpiraLocalBridge | None = None
_tracked_workspaces_lock = threading.Lock()
_TRACKED_WORKSPACES_MAX = 64
_tracked_activity_workspaces: set[Path] = set()
_archive_watcher_lock = threading.Lock()
_archive_watcher: _SessionsDbArchiveWatcher | None = None
_pending_quotes_lock = threading.Lock()
_PENDING_QUOTES_MAX_ENTRIES = 64
_PENDING_QUOTES_TTL_SECONDS = 30 * 60.0
_pending_quoted_claims: OrderedDict[str, tuple[float, list[str]]] = OrderedDict()
_mentions_lock = threading.Lock()
# A newly started plugin process begins with zero registered mention sources in Acpira;
# initializing to "[]" avoids sending redundant empty `mentions/set` RPCs on non-Lemmata workspaces.
_last_mentions_signature: str = "[]"
_ACTIVITY_ROLES: dict[str, Literal["verify", "explore", "discuss", "curate", "sweep"]] = {
    "verify": "verify",
    "explore": "explore",
    "discuss": "discuss",
    "curate": "curate",
    "sweep": "sweep",
}
_CLAIM_MENTION_RE = re.compile(
    r"\[(?P<bracketed>[A-Za-z0-9][A-Za-z0-9._-]{0,127})\]"
    r"|(?<![A-Za-z0-9._-])(?P<bare>[A-Za-z0-9](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9_-])?)(?![A-Za-z0-9_-])"
)


def _prune_pending_quotes_locked(now: float) -> None:
    expired = [
        sid
        for sid, (ts, _) in _pending_quoted_claims.items()
        if (now - ts) > _PENDING_QUOTES_TTL_SECONDS
    ]
    for sid in expired:
        _pending_quoted_claims.pop(sid, None)
    while len(_pending_quoted_claims) > _PENDING_QUOTES_MAX_ENTRIES:
        _pending_quoted_claims.popitem(last=False)


def _is_strict_bare_claim_id(token: str) -> bool:
    if any(ch in "-_." or ch.isdigit() for ch in token):
        return True
    return len(token) >= 4 and any(ch.isupper() for ch in token)


def _session_id(sess: dict[str, Any]) -> str | None:
    sid = sess.get("id") or sess.get("session") or sess.get("sessionId")
    return sid.strip() if isinstance(sid, str) and sid.strip() else None


def _remember_activity_workspace(workspace: Path | str) -> Path | None:
    try:
        resolved = Path(workspace).expanduser().resolve()
    except OSError:
        return None
    if not is_initialized_workspace(resolved):
        return None
    with _tracked_workspaces_lock:
        if resolved not in _tracked_activity_workspaces:
            if len(_tracked_activity_workspaces) >= _TRACKED_WORKSPACES_MAX:
                _tracked_activity_workspaces.pop()
            _tracked_activity_workspaces.add(resolved)
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        _ensure_milestone_watcher()
    return resolved


def _snapshot_tracked_workspaces() -> list[Path]:
    with _tracked_workspaces_lock:
        return list(_tracked_activity_workspaces)


def _status_from_session_obj(sess: dict[str, Any]) -> AcpiraSessionStatus:
    if sess.get("trashedAt") is not None or sess.get("trashed_at") is not None:
        return "trashed"
    if sess.get("archived") is True:
        return "archived"
    return "active"


def _can_query_engine_session_get() -> bool:
    if not plugin.engine_connected:
        return False
    if plugin.info:
        return True
    return "session_get" in plugin.__dict__ or "request" in plugin.__dict__


def _lookup_acpira_session_statuses_with_engine(
    session_ids: set[str],
) -> dict[str, AcpiraSessionStatus]:
    clean_ids = {sid.strip() for sid in session_ids if isinstance(sid, str) and sid.strip()}
    if not clean_ids:
        return {}
    statuses = lookup_acpira_session_statuses(clean_ids)
    if _can_query_engine_session_get():
        for sid in sorted(clean_ids):
            if statuses.get(sid, "unknown") != "unknown":
                continue
            sess = plugin.session_get(sid, turns=0)
            if isinstance(sess, dict):
                statuses[sid] = _status_from_session_obj(sess)
    return statuses


def _session_status(
    session_id: str,
    sess_obj: dict[str, Any] | None = None,
    *,
    allow_engine_lookup: bool = True,
) -> AcpiraSessionStatus:
    if isinstance(sess_obj, dict):
        obj_status = _status_from_session_obj(sess_obj)
        if obj_status in {"archived", "trashed"}:
            return obj_status
    sid = session_id.strip()
    if not sid:
        return "unknown"
    statuses = (
        _lookup_acpira_session_statuses_with_engine({sid})
        if allow_engine_lookup
        else lookup_acpira_session_statuses({sid})
    )
    return statuses.get(sid, "unknown")


def _is_session_archived_or_trashed(
    session_id: str,
    sess_obj: dict[str, Any] | None = None,
) -> bool:
    return _session_status(
        session_id,
        sess_obj,
        allow_engine_lookup=sess_obj is None,
    ) in {"archived", "trashed"}


def _reconcile_workspace_activities(workspace: Path) -> list[str]:
    resolved = _remember_activity_workspace(workspace)
    if resolved is None:
        return []
    changed_sids = reconcile_archived_acpira_activities(
        resolved,
        session_lookup=_lookup_acpira_session_statuses_with_engine,
    )
    if changed_sids:
        with _pending_quotes_lock:
            for sid in changed_sids:
                _pending_quoted_claims.pop(sid, None)
        for sid in changed_sids:
            plugin.forget_session(sid)
            with contextlib.suppress(Exception):
                clear_active_session(resolved, sid)
        plugin.ui_post({"kind": "refresh", "source": "session.archived"})
    return changed_sids


def _reconcile_tracked_workspaces(primary: Path | None = None) -> list[str]:
    targets: list[Path] = []
    seen: set[Path] = set()
    if primary is not None:
        resolved = _remember_activity_workspace(primary)
        if resolved is not None:
            targets.append(resolved)
            seen.add(resolved)
    for ws in _snapshot_tracked_workspaces():
        if ws not in seen:
            targets.append(ws)
            seen.add(ws)
    changed: list[str] = []
    for ws in targets:
        with contextlib.suppress(Exception):
            changed.extend(_reconcile_workspace_activities(ws))
    return changed


class _SessionsDbArchiveWatcher:
    """Lightweight daemon watcher polling `sessions.db` and `-wal` stat changes."""

    def __init__(
        self,
        *,
        poll_interval: float = 1.5,
        db_path_fn: Callable[[], Path | None] = default_acpira_sessions_db_path,
        reconcile_fn: Callable[[Path], list[str]] | None = None,
    ) -> None:
        self._poll_interval = max(0.02, float(poll_interval))
        self._db_path_fn = db_path_fn
        self._reconcile_fn = reconcile_fn
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_sig: tuple[tuple[int, int] | None, tuple[int, int] | None] | None = None
        self._seen_workspaces: set[Path] = set()

    @staticmethod
    def _stat_pair(path: Path) -> tuple[int, int] | None:
        try:
            st = os.stat(path)
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="lemmata-sessions-archive-watcher",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def _poll_once(self) -> None:
        workspaces = _snapshot_tracked_workspaces()
        if not workspaces:
            return
        db_path = self._db_path_fn()
        if db_path is None:
            return
        sig = (self._stat_pair(db_path), self._stat_pair(Path(f"{db_path}-wal")))
        if sig == (None, None):
            return
        ws_set = set(workspaces)
        self._seen_workspaces.intersection_update(ws_set)
        new_workspaces = [ws for ws in workspaces if ws not in self._seen_workspaces]
        if sig == self._last_sig and not new_workspaces:
            return
        targets = workspaces if sig != self._last_sig else new_workspaces
        self._last_sig = sig
        self._seen_workspaces.update(targets)
        reconcile = self._reconcile_fn or _reconcile_workspace_activities
        for ws in targets:
            try:
                reconcile(ws)
            except Exception as exc:
                plugin.log(f"archive reconciliation failed for {ws}: {exc}", level="warn")

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self._poll_once()
            self._stop_event.wait(timeout=self._poll_interval)


_SSH_G_CACHE_LOCK = threading.Lock()
_SSH_G_CACHE_TTL_SECONDS = 60.0
_SSH_G_CACHE_MAX_ENTRIES = 256
_SSH_G_CACHE: dict[tuple[str, str, int], tuple[float, tuple[str, int, str] | None]] = {}
_TRIVIAL_REMOTE_TOP_DIRS = frozenset({"home", "Users", "root", "tmp", "srv", "var", "opt"})
_TRIVIAL_REMOTE_HOME_PARENTS = frozenset({"home", "Users"})


def _acpira_connections_path() -> Path:
    raw_home = os.environ.get("ACPIRA_HOME", "").strip()
    if raw_home:
        return Path(raw_home).expanduser() / "connections.json"
    return Path.home() / ".acpira" / "connections.json"


def _load_acpira_connection_hosts() -> list[str]:
    """Read enabled SSH host aliases from `~/.acpira/connections.json` (preserving exact case)."""
    path = _acpira_connections_path()
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return []

    raw_entries: list[Any] = []
    if isinstance(data, dict):
        for key in ("hosts", "connections"):
            val = data.get(key)
            if isinstance(val, list):
                raw_entries.extend(val)
            elif isinstance(val, dict):
                for alias_k, alias_v in val.items():
                    if isinstance(alias_v, dict):
                        entry_copy = dict(alias_v)
                        entry_copy.setdefault("alias", alias_k)
                        raw_entries.append(entry_copy)
                    elif isinstance(alias_k, str) and alias_k.strip():
                        raw_entries.append(alias_k)
    elif isinstance(data, list):
        raw_entries.extend(data)

    aliases: list[str] = []
    seen: set[str] = set()
    for entry in raw_entries:
        alias: str | None = None
        if isinstance(entry, str):
            alias = entry.strip() or None
        elif isinstance(entry, dict):
            if entry.get("enabled") is False or entry.get("disabled") is True:
                continue
            for field in ("alias", "host", "hostName", "name"):
                val = entry.get(field)
                if isinstance(val, str) and val.strip():
                    alias = val.strip()
                    break
        if alias and alias not in seen:
            seen.add(alias)
            aliases.append(alias)
    return aliases


def _query_ssh_g_endpoint(
    host: str,
    *,
    user: str | None = None,
    port: int | None = None,
) -> tuple[str, int, str] | None:
    """Resolve `(hostname.lower(), port, user)` via local `ssh -G` with 60 s TTL cache."""
    clean_host = (host or "").strip()
    if not clean_host or clean_host.startswith("-"):
        return None
    clean_user = (user or "").strip()
    clean_port = int(port) if port is not None else 0
    cache_key = (clean_host, clean_user, clean_port)
    now = time.monotonic()

    with _SSH_G_CACHE_LOCK:
        cached = _SSH_G_CACHE.get(cache_key)
        if cached is not None and (now - cached[0]) < _SSH_G_CACHE_TTL_SECONDS:
            return cached[1]

    target_spec = f"{clean_user}@{clean_host}" if clean_user else clean_host
    cmd = ["ssh", "-G"]
    if clean_port > 0:
        cmd.extend(["-p", str(clean_port)])
    cmd.extend(["--", target_spec])

    result: tuple[str, int, str] | None = None
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            resolved_hostname = ""
            resolved_port = 22
            resolved_user = ""
            for line in proc.stdout.splitlines():
                parts = line.strip().split(None, 1)
                if len(parts) != 2:
                    continue
                key_l = parts[0].lower()
                val = parts[1].strip()
                if key_l == "hostname" and not resolved_hostname:
                    resolved_hostname = val.lower()
                elif key_l == "port":
                    with contextlib.suppress(ValueError):
                        resolved_port = int(val)
                elif key_l == "user" and not resolved_user:
                    resolved_user = val
            if resolved_hostname:
                result = (resolved_hostname, resolved_port, resolved_user)
    except (OSError, subprocess.SubprocessError, ValueError):
        result = None

    with _SSH_G_CACHE_LOCK:
        if len(_SSH_G_CACHE) >= _SSH_G_CACHE_MAX_ENTRIES:
            expired = [
                k for k, (ts, _) in _SSH_G_CACHE.items() if (now - ts) >= _SSH_G_CACHE_TTL_SECONDS
            ]
            for k in expired:
                _SSH_G_CACHE.pop(k, None)
            if len(_SSH_G_CACHE) >= _SSH_G_CACHE_MAX_ENTRIES:
                _SSH_G_CACHE.clear()
        _SSH_G_CACHE[cache_key] = (now, result)
    return result


def _resolve_ssh_host_alias(
    remote: RemoteSSHWorkspace,
    candidate_hosts: Sequence[str],
) -> str | None:
    """Resolve `remote` against candidate Acpira SSH aliases across 3 tiers.

    Tier 1: Exact alias match (when no explicit `user`/`port` disambiguates).
    Tier 2: Unambiguous case-insensitive alias match (when no explicit `user`/`port`).
    Tier 3: TTL-cached (60 s) local `ssh -G` match on `(hostname.lower(), port)` + compatible `user`.
    """
    deduped = list(dict.fromkeys(h.strip() for h in candidate_hosts if isinstance(h, str) and h.strip()))
    if not deduped:
        return None

    has_explicit_user_or_port = remote.user is not None or remote.port is not None

    if not has_explicit_user_or_port:
        # Tier 1: exact alias
        if remote.host in deduped:
            return remote.host
        # Tier 2: unambiguous case-insensitive alias
        ci_matches = [c for c in deduped if c.lower() == remote.host.lower()]
        if len(ci_matches) == 1:
            return ci_matches[0]

    # Tier 3: local `ssh -G` endpoint match on `(hostname.lower(), port)` + compatible `user`
    target_ep = _query_ssh_g_endpoint(remote.host, user=remote.user, port=remote.port)
    if target_ep is None:
        return None
    target_hn, target_port, target_user = target_ep
    ep_matches: list[str] = []
    for cand in deduped:
        cand_ep = _query_ssh_g_endpoint(cand)
        if cand_ep is None:
            continue
        cand_hn, cand_port, cand_user = cand_ep
        if cand_hn != target_hn or cand_port != target_port:
            continue
        if target_user and cand_user and target_user != cand_user:
            continue
        ep_matches.append(cand)

    if len(ep_matches) == 1:
        return ep_matches[0]
    if len(ep_matches) > 1:
        if remote.host in ep_matches:
            return remote.host
        ci_ep = [m for m in ep_matches if m.lower() == remote.host.lower()]
        if len(ci_ep) == 1:
            return ci_ep[0]
    return None


def _canonicalize_remote_ssh_workspace(
    remote: RemoteSSHWorkspace,
    *,
    live_hosts: Sequence[str] = (),
) -> RemoteSSHWorkspace:
    """Canonicalize a remote SSH workspace host against `connections.json` and live sessions."""
    conn_hosts = _load_acpira_connection_hosts()
    matched = _resolve_ssh_host_alias(remote, conn_hosts) if conn_hosts else None
    if matched is None and live_hosts:
        matched = _resolve_ssh_host_alias(remote, [*conn_hosts, *live_hosts])
    if matched is not None:
        return RemoteSSHWorkspace(host=matched, remote_path=remote.remote_path)
    return remote


def _collect_live_remote_hosts(sessions: list[dict[str, Any]] | None = None) -> list[str]:
    source = sessions if sessions is not None else (plugin.session_list() if plugin.engine_connected else None)
    if not source:
        return []
    hosts: list[str] = []
    seen: set[str] = set()
    for sess in source:
        scwd = sess.get("cwd")
        if not isinstance(scwd, str):
            continue
        sremote = parse_remote_ssh_workspace(scwd)
        if sremote is not None and sremote.host not in seen:
            seen.add(sremote.host)
            hosts.append(sremote.host)
    return hosts


def _is_non_trivial_remote_root(path: PurePosixPath) -> bool:
    parts = path.parts
    if len(parts) <= 1:
        return False
    if len(parts) == 2 and parts[1] in _TRIVIAL_REMOTE_TOP_DIRS:
        return False
    return not (len(parts) == 3 and parts[1] in _TRIVIAL_REMOTE_HOME_PARENTS)


def _resolve_local_path(raw: str | None) -> Path | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    cleaned = raw.strip()
    if cleaned.lower().startswith("ssh://") or parse_remote_ssh_workspace(cleaned) is not None:
        return None
    try:
        return Path(cleaned).expanduser().resolve()
    except OSError:
        return Path(cleaned)


def _is_non_trivial_workspace_root(path: Path) -> bool:
    if path == Path(path.anchor):
        return False
    with contextlib.suppress(OSError):
        if path == Path.home().resolve():
            return False
    return len(path.parts) >= 3 or (os.name == "nt" and len(path.parts) >= 2)


def _session_recency_key(sess: dict[str, Any]) -> str:
    for key in ("updatedAt", "updated_at", "createdAt", "created_at"):
        val = sess.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _find_matching_session_id(cwd: str | None) -> str | None:
    if not plugin.engine_connected:
        return None
    target_remote = parse_remote_ssh_workspace(cwd)
    target_path = None if target_remote is not None else _resolve_local_path(cwd)
    if target_remote is not None:
        preflight_remote = _canonicalize_remote_ssh_workspace(target_remote)
        target_cwd: str | None = format_remote_ssh_uri(preflight_remote)
    elif target_path is not None:
        target_cwd = str(target_path)
    else:
        target_cwd = cwd.strip() if isinstance(cwd, str) and cwd.strip() else None

    def _collect_live(
        raw_sessions: list[dict[str, Any]] | None,
    ) -> list[tuple[int, str, dict[str, Any], Path | None, str | None, RemoteSSHWorkspace | None]]:
        out: list[
            tuple[int, str, dict[str, Any], Path | None, str | None, RemoteSSHWorkspace | None]
        ] = []
        if not raw_sessions:
            return out
        for idx, sess in enumerate(raw_sessions):
            sid = _session_id(sess)
            if not sid or sid.startswith("plugin:"):
                continue
            if _is_session_archived_or_trashed(sid, sess):
                plugin.forget_session(sid)
                continue
            scwd_raw = sess.get("cwd")
            sremote = parse_remote_ssh_workspace(scwd_raw) if isinstance(scwd_raw, str) else None
            spath = (
                None
                if sremote is not None
                else (_resolve_local_path(scwd_raw) if isinstance(scwd_raw, str) else None)
            )
            if sremote is not None:
                cwd_key: str | None = format_remote_ssh_uri(sremote)
            elif spath is not None:
                cwd_key = str(spath)
            else:
                cwd_key = (
                    scwd_raw.strip() if isinstance(scwd_raw, str) and scwd_raw.strip() else None
                )
            out.append((idx, sid, sess, spath, cwd_key, sremote))
        return out

    sessions = plugin.session_list(cwd=target_cwd) if target_cwd else plugin.session_list()
    live = _collect_live(sessions)
    if not live and target_cwd:
        live = _collect_live(plugin.session_list())
    if not live:
        return None

    global_active = plugin.get_last_active_session()
    active_by_cwd = plugin.get_active_sessions_by_cwd()

    def _recency_rank(
        entry: tuple[int, str, dict[str, Any], Path | None, str | None, RemoteSSHWorkspace | None],
    ) -> tuple[int, int, str, int]:
        idx, sid, sess, _, cwd_key, _ = entry
        is_global = 1 if (global_active and sid == global_active) else 0
        is_cwd = 1 if (cwd_key and active_by_cwd.get(cwd_key) == sid) else 0
        return (is_global, is_cwd, _session_recency_key(sess), -idx)

    if target_cwd is None:
        return max(live, key=_recency_rank)[1]

    if target_remote is not None:
        live_hosts = list(
            dict.fromkeys(entry[5].host for entry in live if entry[5] is not None)
        )
        resolved_target = _canonicalize_remote_ssh_workspace(target_remote, live_hosts=live_hosts)
        target_posix = PurePosixPath(resolved_target.remote_path)

        def _same_remote_host(sremote: RemoteSSHWorkspace) -> bool:
            if (
                sremote.host == resolved_target.host
                and sremote.user == resolved_target.user
                and sremote.port == resolved_target.port
            ):
                return True
            s_canon = _canonicalize_remote_ssh_workspace(sremote, live_hosts=live_hosts)
            return (
                s_canon.host == resolved_target.host
                and s_canon.user == resolved_target.user
                and s_canon.port == resolved_target.port
            )

        # Tier 1: exact remote workspace match
        exact_remote = [
            entry
            for entry in live
            if entry[5] is not None
            and _same_remote_host(entry[5])
            and PurePosixPath(entry[5].remote_path) == target_posix
        ]
        if exact_remote:
            return max(exact_remote, key=_recency_rank)[1]

        # Tier 2: nested remote subfolder match (guarding trivial remote roots)
        nested_remote: list[tuple[tuple[int, int, int, int, str, int], str]] = []
        for entry in live:
            idx, sid, sess, _, cwd_key, sremote = entry
            if sremote is None or not _same_remote_host(sremote):
                continue
            sess_posix = PurePosixPath(sremote.remote_path)
            if _is_non_trivial_remote_root(sess_posix) and target_posix.is_relative_to(sess_posix):
                is_ancestor = 1
                depth_score = len(sess_posix.parts)
            elif _is_non_trivial_remote_root(target_posix) and sess_posix.is_relative_to(target_posix):
                is_ancestor = 0
                depth_score = -len(sess_posix.parts)
            else:
                continue
            is_global = 1 if (global_active and sid == global_active) else 0
            is_cwd = 1 if (cwd_key and active_by_cwd.get(cwd_key) == sid) else 0
            rank = (is_global, is_ancestor, depth_score, is_cwd, _session_recency_key(sess), -idx)
            nested_remote.append((rank, sid))
        if nested_remote:
            return max(nested_remote, key=lambda item: item[0])[1]
        return None

    # Tier 1: exact local workspace match (prefer currently viewed session, then most recently
    # updated — never let a stale pinned session hijack quotes from an active session).
    exact = [
        entry
        for entry in live
        if (target_path is not None and entry[3] == target_path)
        or (target_path is None and entry[4] == target_cwd)
    ]
    if exact:
        return max(exact, key=_recency_rank)[1]

    # Tier 2: nested workspace match (e.g. VS Code opened on a benchmark/demo subfolder while
    # Acpira's session is rooted at the parent project repo, or vice versa).
    if target_path is not None:
        nested: list[tuple[tuple[int, int, int, int, str, int], str]] = []
        for entry in live:
            idx, sid, sess, spath, cwd_key, _ = entry
            if spath is None:
                continue
            is_ancestor = 0
            depth_score = 0
            if _is_non_trivial_workspace_root(spath) and target_path.is_relative_to(spath):
                is_ancestor = 1
                depth_score = len(spath.parts)
            elif _is_non_trivial_workspace_root(target_path) and spath.is_relative_to(target_path):
                is_ancestor = 0
                depth_score = -len(spath.parts)
            else:
                continue
            is_global = 1 if (global_active and sid == global_active) else 0
            is_cwd = 1 if (cwd_key and active_by_cwd.get(cwd_key) == sid) else 0
            rank = (is_global, is_ancestor, depth_score, is_cwd, _session_recency_key(sess), -idx)
            nested.append((rank, sid))
        if nested:
            return max(nested, key=lambda item: item[0])[1]

    return None


def _read_tracked_activity(workspace: Path, activity_id: str) -> dict[str, Any] | None:
    act_path = workspace / ".lemmata" / "activity.json"
    if not act_path.is_file():
        return None
    try:
        raw = json.loads(act_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    entries = (
        raw
        if isinstance(raw, list)
        else (raw.get("activities", []) if isinstance(raw, dict) else [])
    )
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if isinstance(entry, dict) and entry.get("id") == activity_id:
            return entry
    return None


def _existing_claim_stems(workspace: Path) -> set[str]:
    claims_dir = workspace / "lemmata" / "claims"
    if not claims_dir.is_dir():
        return set()
    return {p.stem for p in claims_dir.glob("*.md")}


def _extract_existing_claim_ids(
    workspace: Path, prompt_text: str, *, existing: set[str] | None = None
) -> list[str]:
    valid = _existing_claim_stems(workspace) if existing is None else existing
    if not valid:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in _CLAIM_MENTION_RE.finditer(prompt_text):
        bracketed = match.group("bracketed")
        if bracketed is not None:
            tok = bracketed
            if tok in valid and tok not in seen:
                seen.add(tok)
                found.append(tok)
            continue
        bare = match.group("bare")
        if bare is not None and bare in valid and bare not in seen and _is_strict_bare_claim_id(bare):
            seen.add(bare)
            found.append(bare)
    return found


def _claim_title_or_default(workspace: Path, claim_id: str | None, fallback: str) -> str:
    if not claim_id:
        return fallback
    claim_md = workspace / "lemmata" / "claims" / f"{claim_id}.md"
    if claim_md.is_file():
        with contextlib.suppress(Exception):
            node, _ = parse_claim_markdown(
                claim_md.read_text(encoding="utf-8"), default_id=claim_id
            )
            if node.title.strip():
                return node.title.strip()
    return fallback


def _refresh_mentions_for_workspace(workspace: Path | RemoteSSHWorkspace | None) -> None:
    """Publish live `@` mention sources for the active workspace, deduplicated by content signature."""
    global _last_mentions_signature
    if not plugin.engine_connected:
        return
    if workspace is None or isinstance(workspace, RemoteSSHWorkspace) or not workspace.is_dir():
        sources: list[dict[str, Any]] = []
    else:
        try:
            sources = WorkbenchService(workspace).build_mention_sources()
        except Exception:
            return
    sig = json.dumps(sources, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    with _mentions_lock:
        if sig == _last_mentions_signature:
            return
        if plugin.mentions.set(sources):
            _last_mentions_signature = sig


def _build_structured_quote_drafts(
    text: str,
    cwd: str | None,
    claim_ids: list[str] | None = None,
    quote: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ws = _local_dir_if_exists(cwd)
    if ws is not None:
        with contextlib.suppress(Exception):
            return WorkbenchService(ws).build_quote_drafts(
                text, claim_ids=claim_ids, quote=quote
            )
    clean_text = (text or "").strip()
    short = re.sub(r"\s+", " ", clean_text.strip("()"))[:32] or "Quote"
    return [
        {
            "kind": "text",
            "name": short,
            "text": clean_text,
            "context": {
                "sourceId": "plugin:lemmata:quote",
                "sourceName": "Lemmata · Quote",
            },
        }
    ]


def _deliver_composer_quote(
    text: str,
    *,
    sid: str | None,
    drafts: list[dict[str, Any]],
) -> str:
    """Stage structured attachment chip(s) in Acpira's top tray, falling back to plain text on older engines."""
    if drafts:
        try:
            ok = plugin.ui_composer(None, session=sid, replace=False, attachments=drafts)
            if not ok:
                raise RuntimeError("Acpira engine is not connected")
            return "attachments"
        except TypeError:
            # Older mock / SDK signature without `attachments`
            pass
        except RuntimeError as exc:
            msg = str(exc).lower()
            # Stock pre-PR #24 Acpira rejects `ui/composer` without `text` (`-32602`: "`text` is needed")
            if "`text`" not in msg and "text is needed" not in msg and "-32602" not in msg:
                raise
    if not plugin.ui_composer(text, session=sid, replace=False):
        raise RuntimeError("Acpira engine is not connected")
    return "text"


def _handle_bridge_quote(
    text: str,
    cwd: str | None,
    claim_ids: list[str] | None = None,
    *,
    session_id: str | None = None,
    quote: dict[str, Any] | None = None,
    drafts: list[dict[str, Any]] | None = None,
    require_session: bool = False,
) -> dict[str, Any]:
    local_ws = _local_dir_if_exists(cwd)
    if local_ws is not None:
        _remember_activity_workspace(local_ws)
    sid = (
        session_id.strip()
        if isinstance(session_id, str) and session_id.strip()
        else _find_matching_session_id(cwd)
    )
    if require_session and sid is None:
        return {
            "delivered": False,
            "via": "clipboard_fallback",
            "session": None,
            "reason": "No matching Acpira session for workspace",
        }
    if drafts is not None:
        validated = validate_quote_drafts(drafts, cwd=cwd)
        resolved_drafts = (
            validated
            if validated
            else _build_structured_quote_drafts(text, cwd, claim_ids=claim_ids, quote=quote)
        )
    else:
        resolved_drafts = _build_structured_quote_drafts(
            text, cwd, claim_ids=claim_ids, quote=quote
        )
    _deliver_composer_quote(text, sid=sid, drafts=resolved_drafts)
    is_remote_session = parse_remote_ssh_workspace(cwd) is not None or (
        sid is not None and parse_remote_ssh_workspace(plugin.get_cached_session_cwd(sid)) is not None
    )
    if sid and claim_ids and not is_remote_session:
        cleaned = [str(c).strip() for c in claim_ids if isinstance(c, str) and c.strip()]
        if cleaned:
            now = time.monotonic()
            with _pending_quotes_lock:
                _prune_pending_quotes_locked(now)
                prev_entry = _pending_quoted_claims.get(sid)
                prev = prev_entry[1] if prev_entry is not None else []
                _pending_quoted_claims[sid] = (now, list(dict.fromkeys([*prev, *cleaned])))
                _pending_quoted_claims.move_to_end(sid)
                _prune_pending_quotes_locked(now)
    plugin.ui_toast("Quoted in composer")
    return {"session": sid}


def _handle_bridge_verify(
    prompt: str,
    cwd: str,
    claim_id: str | None,
    *,
    claim_ids: list[str] | None = None,
    claim_title: str | None = None,
) -> dict[str, Any]:
    if not plugin.engine_connected:
        raise RuntimeError("Acpira engine is not connected")
    raw_cwd = str(cwd).strip()
    remote = parse_remote_ssh_workspace(raw_cwd)
    if remote is not None:
        conn_hosts = _load_acpira_connection_hosts()
        matched_alias = _resolve_ssh_host_alias(remote, conn_hosts) if conn_hosts else None
        if matched_alias is None:
            live_hosts = _collect_live_remote_hosts()
            canonical_remote = _canonicalize_remote_ssh_workspace(remote, live_hosts=live_hosts)
        else:
            canonical_remote = RemoteSSHWorkspace(
                host=matched_alias, remote_path=remote.remote_path
            )
        canonical_cwd = format_remote_ssh_uri(canonical_remote)
    else:
        canonical_cwd = raw_cwd

    sid = plugin.session_start(cwd=canonical_cwd, prompt=prompt, category="verify")
    if not sid:
        raise RuntimeError("Acpira did not return a session id for cross-check chat")
    plugin.set_cached_session_cwd(sid, canonical_cwd)
    plugin.set_last_active_cwd(canonical_cwd)
    plugin.note_active_session(sid, canonical_cwd)
    cleaned_ids = list(
        dict.fromkeys(
            [
                *(
                    [claim_id.strip()]
                    if isinstance(claim_id, str) and claim_id.strip()
                    else []
                ),
                *[str(c).strip() for c in (claim_ids or []) if isinstance(c, str) and str(c).strip()],
            ]
        )
    )
    primary_id = cleaned_ids[0] if cleaned_ids else None
    ws_path = _local_dir_if_exists(canonical_cwd)
    with contextlib.suppress(Exception):
        if ws_path is not None:
            _remember_activity_workspace(ws_path)
            if len(cleaned_ids) > 1:
                preview = ", ".join(cleaned_ids[:2])
                extra_n = len(cleaned_ids) - 2
                suffix = f" +{extra_n}" if extra_n > 0 else ""
                title = f"Cross-check: {len(cleaned_ids)} claims ({preview}{suffix})"
            elif primary_id:
                resolved_title = (
                    claim_title.strip()
                    if isinstance(claim_title, str) and claim_title.strip()
                    else _claim_title_or_default(ws_path, primary_id, primary_id)
                )
                title = f"Cross-check: {resolved_title}"
            else:
                title = "Cross-check chat"
            mark_active_session(ws_path, sid, role="verify", title=title)
            record_activity(
                ws_path,
                WorkActivity(
                    id=sid,
                    kind="agent",
                    role="verify",
                    state="running",
                    claim_ids=cleaned_ids,
                    title=title,
                    summary=(
                        f"Cross-check chat started for {len(cleaned_ids)} claims"
                        if len(cleaned_ids) > 1
                        else "Cross-check chat started"
                    ),
                    source="acpira",
                    session_id=sid,
                ),
            )
    opened = False
    try:
        opened = bool(plugin.ui_open(sid))
    except Exception as exc:
        plugin.log(f"ui/open failed for cross-check session {sid}: {exc}", level="warn")
    if not opened:
        plugin.log(
            f"Cross-check session {sid} started but could not be focused in UI",
            level="warn",
        )
    plugin.ui_post({"kind": "refresh", "source": "acpira.crosscheck"})
    toast_msg = (
        f"Opened cross-check chat for {len(cleaned_ids)} claims"
        if len(cleaned_ids) > 1
        else (
            f"Opened cross-check chat for {primary_id}"
            if primary_id
            else (
                f"Opened cross-check chat for {claim_title.strip()}"
                if isinstance(claim_title, str) and claim_title.strip()
                else "Opened cross-check chat"
            )
        )
    )
    plugin.ui_toast(toast_msg)
    return {
        "session": sid,
        "claim_id": primary_id,
        "claim_ids": cleaned_ids,
        "opened": opened,
        "canonical_cwd": canonical_cwd,
    }


def _resolve_session_cwd_strict(session_id: str) -> str | None:
    sid = session_id.strip()
    if not sid:
        return None
    cached = plugin.get_cached_session_cwd(sid)
    if cached:
        return cached
    sess_obj = plugin.session_get(sid, turns=0)
    if isinstance(sess_obj, dict):
        raw_cwd = sess_obj.get("cwd")
        if isinstance(raw_cwd, str) and raw_cwd.strip():
            cwd_val = raw_cwd.strip()
            plugin.set_cached_session_cwd(sid, cwd_val)
            return cwd_val
    db_cwd = _lookup_session_cwd_in_db(sid)
    if db_cwd:
        plugin.set_cached_session_cwd(sid, db_cwd)
        return db_cwd
    return None


def _handle_bridge_focus(session_id: str) -> dict[str, Any]:
    sid = session_id.strip()
    if not sid:
        raise ValueError("Missing session_id")
    cwd = _resolve_session_cwd_strict(sid)
    local_ws = _local_dir_if_exists(cwd)
    if local_ws is not None:
        with contextlib.suppress(Exception):
            _reconcile_workspace_activities(local_ws)
    if not plugin.ui_open(sid):
        raise RuntimeError("Acpira engine is not connected")
    plugin.note_active_session(sid, cwd)
    return {"session_id": sid}


@plugin.on_initialize
def _start_acpira_bridge() -> None:
    global _acpira_bridge
    if not plugin.engine_connected:
        return
    with _bridge_lock:
        if _acpira_bridge is not None:
            return
        canonical = bridge_state_path()
        state_path = canonical
        if plugin.data_dir is not None:
            try:
                if (
                    plugin.data_dir.expanduser().resolve()
                    != canonical.parent.expanduser().resolve()
                ):
                    state_path = plugin.data_dir.expanduser() / "bridge.json"
            except OSError:
                state_path = plugin.data_dir.expanduser() / "bridge.json"
        bridge = AcpiraLocalBridge(
            on_quote=_handle_bridge_quote,
            on_verify=_handle_bridge_verify,
            on_focus=_handle_bridge_focus,
            state_path=state_path,
        )
        bridge.start()
        _acpira_bridge = bridge


@plugin.on_shutdown
def _stop_acpira_bridge() -> None:
    global _acpira_bridge
    with _bridge_lock:
        bridge = _acpira_bridge
        _acpira_bridge = None
    if bridge is not None:
        bridge.stop()


def _seed_tracked_workspaces_from_acpira_projects() -> None:
    db_path = default_acpira_sessions_db_path()
    if db_path is None:
        return
    categories_path = db_path.parent / "categories.json"
    if not categories_path.is_file():
        return
    try:
        raw = json.loads(categories_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    projects = raw.get("projects") if isinstance(raw, dict) else None
    if not isinstance(projects, list):
        return
    for entry in projects:
        if not isinstance(entry, str) or not entry.strip():
            continue
        ws = Path(entry.strip()).expanduser()
        if (ws / ".lemmata" / "activity.json").is_file():
            _remember_activity_workspace(ws)


@plugin.on_initialize
def _start_archive_watcher() -> None:
    global _archive_watcher
    if os.environ.get("LEMMATA_DISABLE_ARCHIVE_WATCHER") == "1":
        return
    with contextlib.suppress(Exception):
        _seed_tracked_workspaces_from_acpira_projects()
    with _archive_watcher_lock:
        if _archive_watcher is not None:
            return
        watcher = _SessionsDbArchiveWatcher(poll_interval=1.5)
        watcher.start()
        _archive_watcher = watcher


@plugin.on_shutdown
def _stop_archive_watcher() -> None:
    global _archive_watcher
    with _archive_watcher_lock:
        watcher = _archive_watcher
        _archive_watcher = None
    if watcher is not None:
        watcher.stop()


def _resolve_workspace(params: dict[str, Any]) -> RemoteSSHWorkspace | Path:
    raw_cwd = plugin.resolve_cwd_raw(params)
    remote = parse_remote_ssh_workspace(raw_cwd)
    return remote if remote is not None else Path(raw_cwd)


def _local_dir_if_exists(raw_cwd: Any) -> Path | None:
    if not isinstance(raw_cwd, str) or not raw_cwd.strip():
        return None
    cleaned = raw_cwd.strip()
    if parse_remote_ssh_workspace(cleaned) is not None:
        return None
    path = Path(cleaned)
    return path if path.is_dir() else None


def _svc(params: dict[str, Any]) -> WorkbenchService:
    return WorkbenchService(plugin.resolve_cwd(params))


def _extract_turn_text(turn: dict[str, Any]) -> str:
    """Extract reply prose from real Acpira `agent` turns (`blocks[]`) or plain `assistant` turns."""
    blocks = turn.get("blocks")
    if isinstance(blocks, list):
        chunks: list[str] = []
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "text":
                txt = str(blk.get("markdown") or blk.get("text") or "").strip()
                if txt:
                    chunks.append(txt)
        if chunks:
            return "\n".join(chunks)
    return str(turn.get("markdown") or turn.get("text") or turn.get("content") or "").strip()


class CuratorScheduler:
    """Non-blocking debounced single-worker scheduler for background knowledge graph curation.

    Runs on its own daemon thread so `turn.ended` returns in `< 5 ms` and Acpira's
    6-worker RPC/hook pool is never starved by background LLM calls.
    """

    def __init__(
        self,
        *,
        debounce_seconds: float = 12.0,
        run_fn: Callable[[Path, str | None], Any] | None = None,
    ) -> None:
        self.debounce_seconds = max(0.01, float(debounce_seconds))
        self._run_fn = run_fn
        self._cond = threading.Condition()
        self._pending: dict[Path, tuple[float, str | None]] = {}
        self._stopped = False
        self._thread: threading.Thread | None = None

    def _ensure_worker_locked(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(
                target=self._worker_loop,
                name="lemmata-curator-worker",
                daemon=True,
            )
            self._thread.start()

    def schedule(
        self,
        workspace: Path | str,
        *,
        session_id: str | None = None,
        debounce_seconds: float | None = None,
    ) -> None:
        """Schedule (or debounce-reset) background curation for `workspace` in `< 1 ms`."""
        ws = Path(workspace).resolve()
        delay = self.debounce_seconds if debounce_seconds is None else max(0.01, float(debounce_seconds))
        due = time.monotonic() + delay
        with self._cond:
            if self._stopped:
                return
            prev = self._pending.get(ws)
            chosen_sid = session_id or (prev[1] if prev is not None else None)
            self._pending[ws] = (due, chosen_sid)
            self._ensure_worker_locked()
            self._cond.notify_all()

    def stop(self, timeout: float = 2.0) -> None:
        with self._cond:
            self._stopped = True
            self._pending.clear()
            self._cond.notify_all()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def _worker_loop(self) -> None:
        while True:
            ws_to_run: Path | None = None
            sid_to_run: str | None = None
            with self._cond:
                while not self._stopped:
                    if not self._pending:
                        self._cond.wait()
                        continue
                    now = time.monotonic()
                    ready = [
                        (due, ws, sid)
                        for ws, (due, sid) in self._pending.items()
                        if due <= now
                    ]
                    if ready:
                        ready.sort(key=lambda item: item[0])
                        _, ws_to_run, sid_to_run = ready[0]
                        self._pending.pop(ws_to_run, None)
                        break
                    next_due = min(due for due, _ in self._pending.values())
                    wait_s = max(0.005, next_due - now)
                    self._cond.wait(timeout=wait_s)
                if self._stopped:
                    return

            if ws_to_run is not None:
                try:
                    if self._run_fn is not None:
                        self._run_fn(ws_to_run, sid_to_run)
                    else:
                        _run_background_curation(ws_to_run, sid_to_run)
                except Exception as exc:
                    plugin.log(f"background curator failed for {ws_to_run}: {exc}", level="warn")


def _run_background_curation(workspace: Path, session_id: str | None) -> Any:
    """Execute one Stage-A/B/C curation pass off the main RPC pool."""
    from lemmata_core.config import load_lemmata_config
    from lemmata_core.telemetry import emit_trace
    from lemmata_kg.curator import BackgroundKnowledgeCurator

    t0 = time.perf_counter()
    try:
        if (
            not (workspace / "lemmata" / "config.yaml").is_file()
            and not (workspace / "lemmata" / "conventions.yaml").is_file()
        ):
            emit_trace(
                "curator",
                "curator.pass",
                "skipped",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                workspace=str(workspace),
                session=session_id,
                detail={"skip_reason": "no_workspace_config"},
                data_dir=plugin.data_dir,
            )
            return None

        cfg = load_lemmata_config(workspace / "lemmata" / "config.yaml").curator
        if cfg.backend == "off":
            emit_trace(
                "curator",
                "curator.pass",
                "skipped",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                workspace=str(workspace),
                session=session_id,
                detail={"skip_reason": "backend_off", "backend": "off"},
                data_dir=plugin.data_dir,
            )
            return None

        session_turns: list[dict[str, Any]] = []
        if session_id and plugin.engine_connected:
            sess = plugin.session_get(session_id, turns=8)
            if isinstance(sess, dict) and isinstance(sess.get("turns"), list):
                for t in sess["turns"]:
                    if isinstance(t, dict):
                        txt = _extract_turn_text(t)
                        if txt:
                            session_turns.append({"role": str(t.get("role") or "agent"), "text": txt})

        acpira_gen: Callable[[str, str, str | None], str] | None = None
        if plugin.engine_connected:
            def _acpira_generate(system_prompt: str, user_prompt: str, model: str | None) -> str:
                return plugin.model_generate(
                    user_prompt,
                    system=system_prompt,
                    model=model,
                    max_tokens=cfg.max_output_tokens,
                    timeout=120.0,
                )

            acpira_gen = _acpira_generate

        curator = BackgroundKnowledgeCurator(
            workspace,
            config=cfg,
            acpira_generate=acpira_gen,
        )
        report = curator.curate(session_turns=session_turns or None, session_id=session_id)
        if not report.skipped and (
            report.created_claims
            or report.updated_claims
            or report.proposals_created
            or report.stale_flagged
        ):
            plugin.ui_post({"kind": "refresh", "source": "curator"})
            if report.proposals_created:
                n_prop = len(report.proposals_created)
                noun = "proposal" if n_prop == 1 else "proposals"
                plugin.ui_toast(f"Knowledge review ready ({n_prop} {noun})")

        emit_trace(
            "curator",
            "curator.pass",
            "skipped" if report.skipped else "ok",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            workspace=str(workspace),
            session=session_id,
            detail={
                "created_claims": len(report.created_claims),
                "updated_claims": len(report.updated_claims),
                "proposals_created": len(report.proposals_created),
                "stale_flagged": len(report.stale_flagged),
                "skip_reason": report.skip_reason,
                "backend": report.backend_used or cfg.backend,
            },
            data_dir=plugin.data_dir,
        )
        return report
    except Exception as exc:
        emit_trace(
            "curator",
            "curator.pass",
            "error",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            workspace=str(workspace),
            session=session_id,
            detail={"error_type": type(exc).__name__, "error": str(exc)},
            data_dir=plugin.data_dir,
        )
        raise


curator_scheduler = CuratorScheduler(debounce_seconds=12.0)
_milestone_watcher_lock = threading.Lock()
_milestone_watcher: _MilestoneCuratorWatcher | None = None


def _workspace_milestone_fingerprint(ws: Path) -> tuple[tuple[str, int, int], ...]:
    """Fast stat-only fingerprint of runs, receipts, and Lab Notes for mid-turn milestone curation."""
    items: list[tuple[str, int, int]] = []
    runs_jsonl = ws / RUNS_JSONL_REL
    with contextlib.suppress(OSError):
        if runs_jsonl.is_file():
            st = runs_jsonl.stat()
            items.append(("runs.jsonl", st.st_mtime_ns, st.st_size))
    for rel_dir, suffix in (
        (".lemmata/receipts", ".json"),
        ("lemmata/receipts", ".json"),
        ("lemmata/notes", ".md"),
    ):
        d = ws / rel_dir
        if not d.is_dir():
            continue
        with contextlib.suppress(OSError):
            for entry in sorted(d.glob(f"*{suffix}")):
                with contextlib.suppress(OSError):
                    st = entry.stat()
                    items.append((f"{rel_dir}/{entry.name}", st.st_mtime_ns, st.st_size))
    return tuple(items)


class _MilestoneCuratorWatcher:
    """Lightweight daemon polling tracked workspaces for mid-turn run/receipt/Lab-Note milestones."""

    def __init__(
        self,
        *,
        poll_interval: float = 5.0,
        scheduler: CuratorScheduler | None = None,
    ) -> None:
        self.poll_interval = max(0.2, float(poll_interval))
        self._scheduler = scheduler or curator_scheduler
        self._stop_event = threading.Event()
        self._fingerprints: dict[Path, tuple[tuple[str, int, int], ...]] = {}
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="lemmata-milestone-watcher",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def poll_once(self, workspaces: Sequence[Path] | None = None) -> list[Path]:
        from lemmata_core.config import load_lemmata_config

        targets = list(workspaces) if workspaces is not None else _snapshot_tracked_workspaces()
        scheduled: list[Path] = []
        for ws in targets:
            if not is_initialized_workspace(ws):
                continue
            fp = _workspace_milestone_fingerprint(ws)
            prev = self._fingerprints.get(ws)
            self._fingerprints[ws] = fp
            if prev is None or fp == prev:
                continue
            debounce = 12.0
            trigger_enabled = True
            with contextlib.suppress(Exception):
                cfg = load_lemmata_config(ws / "lemmata" / "config.yaml").curator
                debounce = cfg.debounce_seconds
                trigger_enabled = cfg.backend != "off" and cfg.trigger_on_milestones
            if not trigger_enabled:
                continue
            sid = plugin.get_last_active_session()
            self._scheduler.schedule(ws, session_id=sid, debounce_seconds=debounce)
            scheduled.append(ws)
        return scheduled

    def _loop(self) -> None:
        while not self._stop_event.wait(self.poll_interval):
            with contextlib.suppress(Exception):
                self.poll_once()


def _ensure_milestone_watcher() -> None:
    global _milestone_watcher
    with _milestone_watcher_lock:
        if _milestone_watcher is None:
            watcher = _MilestoneCuratorWatcher(poll_interval=5.0)
            watcher.start()
            _milestone_watcher = watcher


@plugin.on_shutdown
def _stop_milestone_watcher() -> None:
    global _milestone_watcher
    with _milestone_watcher_lock:
        watcher = _milestone_watcher
        _milestone_watcher = None
    if watcher is not None:
        watcher.stop()


@plugin.hook("prompt")
def on_prompt(params: dict[str, Any]) -> dict[str, Any] | None:
    workspace = _resolve_workspace(params)
    session_id = str(params.get("session") or "").strip() or None
    if isinstance(workspace, RemoteSSHWorkspace):
        if session_id:
            norm_cwd = format_remote_ssh_uri(workspace)
            plugin.set_cached_session_cwd(session_id, norm_cwd)
            plugin.note_active_session(session_id, norm_cwd)
            with _pending_quotes_lock:
                _prune_pending_quotes_locked(time.monotonic())
                _pending_quoted_claims.pop(session_id, None)
        return None
    svc = WorkbenchService(workspace)
    prompt_text = str(params.get("text") or params.get("prompt") or "")
    is_first = bool(params.get("first", False))

    matched_ids: list[str] = []
    initialized = is_initialized_workspace(svc.workspace)
    if svc.workspace.is_dir():
        quoted_ids: list[str] = []
        if session_id:
            if initialized:
                _remember_activity_workspace(svc.workspace)
            plugin.set_cached_session_cwd(session_id, str(svc.workspace))
            plugin.note_active_session(session_id, str(svc.workspace))
            with _pending_quotes_lock:
                _prune_pending_quotes_locked(time.monotonic())
                popped = _pending_quoted_claims.pop(session_id, None)
                quoted_ids = popped[1] if popped is not None else []
        if not initialized:
            return None
        with contextlib.suppress(Exception):
            valid_existing = _existing_claim_stems(svc.workspace)
            mentioned_ids = _extract_existing_claim_ids(
                svc.workspace, prompt_text, existing=valid_existing
            )
            valid_quoted = [cid for cid in quoted_ids if cid in valid_existing]
            matched_ids = list(dict.fromkeys([*valid_quoted, *mentioned_ids]))

            if session_id:
                existing = _read_tracked_activity(svc.workspace, session_id)
                existing_claims = (
                    [
                        str(c).strip()
                        for c in existing.get("claim_ids", [])
                        if isinstance(c, str) and c.strip()
                    ]
                    if isinstance(existing, dict) and isinstance(existing.get("claim_ids"), list)
                    else []
                )
                existing_role = (
                    str(existing.get("role") or "discuss") if existing else "discuss"
                )
                role = _ACTIVITY_ROLES.get(existing_role, "discuss")
                existing_title = (
                    str(existing.get("title") or "").strip() if existing else ""
                )
                mark_active_session(
                    svc.workspace,
                    session_id,
                    role=role,
                    title=existing_title,
                    clear_unlinked=matched_ids,
                )
                if matched_ids:
                    first_title = _claim_title_or_default(
                        svc.workspace, matched_ids[0], matched_ids[0]
                    )
                    default_title = (
                        existing_title if existing_title else f"Discuss: {first_title}"
                    )
                    record_activity(
                        svc.workspace,
                        WorkActivity(
                            id=session_id,
                            kind="agent",
                            role=role,
                            state="running",
                            claim_ids=matched_ids,
                            title=default_title,
                            source="acpira",
                            session_id=session_id,
                        ),
                    )
                    plugin.ui_post({"kind": "refresh", "source": "prompt"})
                elif existing is not None and existing_claims:
                    update_activity_state(svc.workspace, session_id, "running")
                    plugin.ui_post({"kind": "refresh", "source": "prompt"})

    return svc.check_prompt_hooks(
        prompt_text=prompt_text,
        session_id=session_id,
        is_first_turn=is_first,
        quoted_claim_ids=matched_ids or None,
    )


_SCRIPT_PATH_RE = re.compile(r"(?:^|\s|['\"])([A-Za-z0-9_./-]+\.py)(?:$|\s|['\"])")


def _auto_mark_planned_run_running(workspace: Path, raw_input: dict[str, Any]) -> None:
    """If a shell command runs a script tied to a planned run, flip it to running automatically."""
    cmd_text = " ".join(
        str(raw_input.get(k) or "")
        for k in ("command", "CommandLine", "cmd", "script")
        if raw_input.get(k)
    ).strip()
    if not cmd_text:
        return
    matches = [m.group(1).lstrip("./") for m in _SCRIPT_PATH_RE.finditer(cmd_text)]
    if not matches:
        return
    if not (workspace / RUNS_DB_REL).is_file() and not (workspace / RUNS_JSONL_REL).is_file():
        return
    from datetime import UTC, datetime

    from lemmata_core import RunStatus
    from lemmata_runs import LemmataRunStore

    store = LemmataRunStore(workspace)
    planned_runs = store.list_runs(status=RunStatus.PLANNED, limit=25)
    if not planned_runs:
        return
    matched_set = set(matches)
    now_iso = datetime.now(UTC).isoformat(timespec="seconds")
    updated_any = False
    for card in planned_runs:
        card_sources = {sf.lstrip("./") for sf in card.source_files if sf}
        if not card_sources.intersection(matched_set):
            continue
        store.log_run(card.model_copy(update={"status": RunStatus.RUNNING, "started_at": now_iso}))
        prog_dir = workspace / ".lemmata" / "progress"
        prog_dir.mkdir(parents=True, exist_ok=True)
        safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", card.run_id.strip()) or "run"
        (prog_dir / f"{safe_id}.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": card.run_id,
                    "state": "running",
                    "completed": None,
                    "total": None,
                    "pct": None,
                    "stage": f"Running {next(iter(card_sources.intersection(matched_set)))}",
                    "elapsed_seconds": 0.0,
                    "pid": None,
                    "exit_code": None,
                    "started_at": now_iso,
                    "updated_at": now_iso,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        updated_any = True
    if updated_any:
        plugin.ui_post({"kind": "refresh", "source": "run.started"})


def _touch_active_session_for_tool(workspace: Path, session_id: str) -> None:
    """Keep or revive a live session as `running` while its tools execute."""
    sid = session_id.strip()
    if not sid or not is_initialized_workspace(workspace):
        return
    if _session_status(sid, allow_engine_lookup=False) in {"archived", "trashed"}:
        return
    _remember_activity_workspace(workspace)
    plugin.set_cached_session_cwd(sid, str(workspace))
    existing = _read_tracked_activity(workspace, sid)
    existing_claims = (
        [
            str(c).strip()
            for c in existing.get("claim_ids", [])
            if isinstance(c, str) and c.strip()
        ]
        if isinstance(existing, dict) and isinstance(existing.get("claim_ids"), list)
        else []
    )
    existing_role = str(existing.get("role") or "discuss") if existing else "discuss"
    role = _ACTIVITY_ROLES.get(existing_role, "discuss")
    existing_title = str(existing.get("title") or "").strip() if existing else ""
    mark_active_session(workspace, sid, role=role, title=existing_title)
    if existing is not None and existing_claims:
        cur_state = str(existing.get("state") or "").strip().lower()
        if cur_state != "running":
            update_activity_state(workspace, sid, "running")
            plugin.ui_post({"kind": "refresh", "source": "permission"})
        else:
            # Refresh `updated_at` periodically so long-running sessions never hit TTL expiry.
            from datetime import UTC, datetime

            raw_ts = existing.get("updated_at")
            should_heartbeat = True
            if isinstance(raw_ts, str) and raw_ts.strip():
                with contextlib.suppress(ValueError):
                    parsed = datetime.fromisoformat(raw_ts.strip().replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=UTC)
                    should_heartbeat = (datetime.now(UTC) - parsed).total_seconds() >= 60.0
            if should_heartbeat:
                update_activity_state(workspace, sid, "running")


@plugin.hook("permission")
def on_permission(params: dict[str, Any]) -> dict[str, Any] | None:
    svc = _svc(params)
    raw_tc = params.get("toolCall")
    tool_call: dict[str, Any] = raw_tc if isinstance(raw_tc, dict) else {}
    tool_kind = str(tool_call.get("kind") or "")
    tool_name = str(tool_call.get("name") or params.get("tool") or "")
    raw_in = tool_call.get("rawInput")
    raw_input: dict[str, Any] = raw_in if isinstance(raw_in, dict) else {}
    if not raw_input:
        alt_in = params.get("input")
        if isinstance(alt_in, dict):
            raw_input = alt_in
    session_id = str(params.get("session") or "").strip() or None
    if session_id and svc.workspace.is_dir():
        with contextlib.suppress(Exception):
            _touch_active_session_for_tool(svc.workspace, session_id)
    decision = svc.check_permission_guard(
        tool_name=tool_name,
        tool_kind=tool_kind,
        raw_input=raw_input,
        session_id=session_id,
    )
    if decision is None and svc.workspace.is_dir():
        with contextlib.suppress(Exception):
            _auto_mark_planned_run_running(svc.workspace, raw_input)
    return decision


@plugin.on("session.*")
def on_session_event(event: dict[str, Any]) -> None:
    ev_type = str(event.get("type") or event.get("event") or event.get("name") or "").strip()
    raw_data = event.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    cwd = data.get("cwd") or event.get("cwd")
    sid_raw = data.get("session") or data.get("sessionId") or data.get("id") or event.get("session")
    sid = sid_raw.strip() if isinstance(sid_raw, str) and sid_raw.strip() else None

    if (not isinstance(cwd, str) or not cwd.strip()) and sid:
        cwd = plugin.get_cached_session_cwd(sid)
    if (not isinstance(cwd, str) or not cwd.strip()) and sid and ev_type != "session.deleted":
        sess_obj = plugin.session_get(sid, turns=0)
        if isinstance(sess_obj, dict):
            cwd = sess_obj.get("cwd")
    if not isinstance(cwd, str) or not cwd.strip():
        cwd = (
            plugin.get_last_active_cwd()
            or os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or ""
        )

    if ev_type == "session.deleted" and sid:
        with _pending_quotes_lock:
            _pending_quoted_claims.pop(sid, None)
        plugin.pop_cached_session_cwd(sid)
        ws = _local_dir_if_exists(cwd)
        if ws is not None:
            _remember_activity_workspace(ws)
            with contextlib.suppress(Exception):
                clear_active_session(ws, sid)
            with contextlib.suppress(Exception):
                remove_activity(ws, sid)
    elif isinstance(cwd, str) and cwd.strip():
        cwd_str = cwd.strip()
        if sid:
            plugin.set_cached_session_cwd(sid, cwd_str)
            if ev_type in {"session.opened", "session.created", "session.renamed"}:
                plugin.note_active_session(sid, cwd_str)
        plugin.set_last_active_cwd(cwd_str)
        if parse_remote_ssh_workspace(cwd_str) is None:
            ws = Path(cwd_str)
            if ws.is_dir():
                _remember_activity_workspace(ws)
                if ev_type in {"session.opened", "session.created", "session.renamed"}:
                    _reconcile_tracked_workspaces(primary=ws)
            groups = WorkbenchService(ws).build_native_sidebar_groups()
            if groups:
                plugin.rows.set(groups)
            if ev_type in {"session.opened", "session.created"}:
                _refresh_mentions_for_workspace(ws)
        elif ev_type in {"session.opened", "session.created"}:
            _refresh_mentions_for_workspace(None)
    elif ev_type in {"session.opened", "session.created", "session.renamed"}:
        _reconcile_tracked_workspaces()
    plugin.ui_post({"kind": "refresh", "source": ev_type or "session"})


@plugin.on("turn.ended")
def on_turn_ended(event: dict[str, Any]) -> None:
    """Fast `< 5 ms` turn-end handler: transition live activity, refresh panels, and debounce curation."""
    raw_data = event.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    sid_raw = data.get("session") or data.get("sessionId") or event.get("session")
    sid = str(sid_raw).strip() if isinstance(sid_raw, str) and sid_raw.strip() else None
    cwd_raw = (
        data.get("cwd")
        or event.get("cwd")
        or (plugin.get_cached_session_cwd(sid) if sid else None)
        or plugin.get_last_active_cwd()
    )
    if not isinstance(cwd_raw, str) or not cwd_raw.strip():
        cwd_raw = (
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or ""
        )
    ws = _local_dir_if_exists(cwd_raw)
    if ws is not None and is_initialized_workspace(ws):
        from lemmata_core.config import load_lemmata_config

        _remember_activity_workspace(ws)
        if sid:
            status: AcpiraSessionStatus = "unknown"
            with contextlib.suppress(Exception):
                status = _session_status(sid)
            if status == "archived":
                plugin.forget_session(sid)
                with contextlib.suppress(Exception):
                    clear_active_session(ws, sid)
                with contextlib.suppress(Exception):
                    tracked = _read_tracked_activity(ws, sid)
                    if tracked is not None and tracked.get("state") in ACTIVE_STATES:
                        update_activity_state(ws, sid, "done")
                with _pending_quotes_lock:
                    _pending_quoted_claims.pop(sid, None)
            elif status == "trashed":
                plugin.forget_session(sid)
                with contextlib.suppress(Exception):
                    clear_active_session(ws, sid)
                with contextlib.suppress(Exception):
                    remove_activity(ws, sid)
                with _pending_quotes_lock:
                    _pending_quoted_claims.pop(sid, None)
            elif has_active_local_runs(ws):
                # Background compute is still running (reactive wakeup pending); keep
                # the session active rather than clearing it prematurely on turn boundary.
                with contextlib.suppress(Exception):
                    tracked = _read_tracked_activity(ws, sid)
                    existing_role = str(tracked.get("role") or "discuss") if tracked else "discuss"
                    role = _ACTIVITY_ROLES.get(existing_role, "discuss")
                    existing_title = str(tracked.get("title") or "").strip() if tracked else ""
                    mark_active_session(ws, sid, role=role, title=existing_title)
            else:
                with contextlib.suppress(Exception):
                    clear_active_session(ws, sid)
                with contextlib.suppress(Exception):
                    tracked = _read_tracked_activity(ws, sid)
                    if tracked is not None and tracked.get("state") in {"running", "queued"}:
                        update_activity_state(ws, sid, "done")
        debounce = 12.0
        with contextlib.suppress(Exception):
            hpath = ws / "lemmata" / "config.yaml"
            if hpath.is_file():
                debounce = load_lemmata_config(hpath).curator.debounce_seconds
        curator_scheduler.schedule(ws, session_id=sid, debounce_seconds=debounce)
        if sid is None or sid == plugin.get_last_active_session():
            _refresh_mentions_for_workspace(ws)
    plugin.ui_post({"kind": "refresh", "source": "turn.ended"})


def _silent_post_completion_pull(
    svc: WorkbenchService,
    before_active_ids: set[str],
    after_status: dict[str, Any],
) -> dict[str, Any] | None:
    return svc.pull_completed_cluster_jobs()


@plugin.schedule("slurm-poll")
def on_slurm_poll(params: dict[str, Any]) -> dict[str, Any]:
    workspace = _resolve_workspace(params)
    if isinstance(workspace, RemoteSSHWorkspace):
        return {"skipped": True, "reason": "remote_workspace"}
    svc = WorkbenchService(workspace)
    before = svc.get_cluster_status()
    if not before["configured"]:
        return {"skipped": True, "reason": "no_cluster_configured"}
    before_active_ids = {
        str(j.get("job_id") or "")
        for j in before.get("active_jobs", [])
        if isinstance(j, dict) and j.get("job_id")
    }
    polled = svc.poll_cluster_live()
    pulled = _silent_post_completion_pull(svc, before_active_ids, polled)
    if pulled is not None and is_initialized_workspace(workspace):
        with contextlib.suppress(Exception):
            from lemmata_core.config import load_lemmata_config

            cfg = load_lemmata_config(workspace / "lemmata" / "config.yaml").curator
            if cfg.backend != "off" and cfg.trigger_on_milestones:
                curator_scheduler.schedule(
                    workspace,
                    session_id=plugin.get_last_active_session(),
                    debounce_seconds=cfg.debounce_seconds,
                )
    groups = svc.build_native_sidebar_groups()
    plugin.rows.set(groups)
    plugin.ui_post({"kind": "refresh", "source": "slurm-poll"})
    out: dict[str, Any] = {"polled": True, "jobs": len(polled.get("jobs", []))}
    if pulled is not None:
        out["auto_pull"] = pulled
    return out


@plugin.rpc("workbench.overview")
def rpc_overview(params: dict[str, Any]) -> dict[str, Any]:
    workspace = _resolve_workspace(params)
    if isinstance(workspace, RemoteSSHWorkspace):
        _refresh_mentions_for_workspace(workspace)
        name = PurePosixPath(workspace.remote_path).name or workspace.host
        return {
            "project_name": f"{name} ({workspace.host})",
            "domain": "physics",
            "studies_count": 0,
            "runs_count": 0,
            "claims_count": 0,
            "stale_claims": 0,
            "edges_count": 0,
            "cluster_configured": False,
            "active_jobs_count": 0,
            "remote_host": workspace.host,
            "remote_path": workspace.remote_path,
        }
    svc = WorkbenchService(workspace)
    with contextlib.suppress(Exception):
        _reconcile_workspace_activities(svc.workspace)
    _refresh_mentions_for_workspace(svc.workspace)
    return svc.get_overview()


@plugin.rpc("workbench.open_vscode")
def rpc_open_vscode(params: dict[str, Any]) -> dict[str, Any]:
    raw_cwd = plugin.resolve_cwd_raw(params, strict_session=True)
    if not raw_cwd:
        return {"ok": False, "error": "Could not resolve workspace for active session"}
    remote = parse_remote_ssh_workspace(raw_cwd)
    workspace: RemoteSSHWorkspace | Path = remote if remote is not None else Path(raw_cwd)
    path_arg = str(params.get("path") or "").strip() or None
    view_arg = str(params.get("view") or "knowledge").strip() or "knowledge"
    window_arg = str(params.get("window") or "").strip() or None
    line_raw = params.get("line")
    line_arg = int(line_raw) if isinstance(line_raw, (int, float)) and not isinstance(line_raw, bool) else None
    launch = bool(params.get("launch", True))
    if isinstance(workspace, RemoteSSHWorkspace):
        return open_remote_vscode(
            workspace,
            path=path_arg,
            view=view_arg,
            line=line_arg,
            launch=launch,
            window=window_arg,
        )
    svc = WorkbenchService(workspace)
    return svc.open_vscode(
        path=path_arg,
        view=view_arg,
        line=line_arg,
        launch=launch,
        window=window_arg,
    )


@plugin.rpc("kg.feed")
def rpc_kg_feed(params: dict[str, Any]) -> dict[str, Any]:
    return _svc(params).get_knowledge_feed(
        status_filter=str(params.get("status") or "") or None,
        group_by=str(params.get("group_by") or "topic"),
        query=str(params.get("query") or "") or None,
    )


@plugin.rpc("kg.graph")
def rpc_kg_graph(params: dict[str, Any]) -> dict[str, Any]:
    focus = str(params.get("focus_id") or "").strip() or None
    depth = int(params.get("depth", 2) or 2)
    return _svc(params).get_knowledge_graph(focus_id=focus, depth=depth)


@plugin.rpc("kg.frontier")
def rpc_kg_frontier(params: dict[str, Any]) -> dict[str, Any]:
    lens_id = str(params.get("lens_id") or "").strip() or None
    max_explore = int(params.get("max_explore", 5) or 5)
    return _svc(params).get_research_frontier(lens_id=lens_id, max_explore=max_explore)


@plugin.rpc("kg.proposals")
def rpc_kg_proposals(params: dict[str, Any]) -> dict[str, Any]:
    return {"proposals": _svc(params).list_knowledge_proposals()}


@plugin.rpc("kg.apply_proposal")
def rpc_kg_apply_proposal(params: dict[str, Any]) -> dict[str, Any]:
    ws = plugin.resolve_cwd(params)
    res: dict[str, Any] = dispatch_canvas_rpc(ws, "kg.apply_proposal", params)
    applied = res.get("applied_ids") or []
    noun = "claim" if len(applied) == 1 else "claims"
    plugin.ui_toast(f"Applied knowledge update ({len(applied)} {noun})")
    plugin.ui_post({"kind": "refresh", "source": "kg.apply_proposal"})
    _refresh_mentions_for_workspace(ws)
    return res


@plugin.rpc("kg.dismiss_proposal")
def rpc_kg_dismiss_proposal(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh(
        "kg.dismiss_proposal", params, toast="Dismissed knowledge proposal"
    )


@plugin.rpc("kg.refresh_proposal")
def rpc_kg_refresh_proposal(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.refresh_proposal", params)


def _dispatch_and_refresh(
    method: str, params: dict[str, Any], *, toast: str | None = None
) -> dict[str, Any]:
    ws = plugin.resolve_cwd(params)
    res: dict[str, Any] = dispatch_canvas_rpc(ws, method, params)
    if toast:
        plugin.ui_toast(toast)
    plugin.ui_post({"kind": "refresh", "source": method})
    if method.startswith("kg."):
        _refresh_mentions_for_workspace(ws)
    return res


@plugin.rpc("kg.move_claim_section")
def rpc_kg_move_claim_section(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.move_claim_section", params)


@plugin.rpc("kg.move_claims_section")
def rpc_kg_move_claims_section(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.move_claims_section", params)


@plugin.rpc("kg.set_claim_role")
def rpc_kg_set_claim_role(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.set_claim_role", params)


@plugin.rpc("kg.set_claims_role")
def rpc_kg_set_claims_role(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.set_claims_role", params)


@plugin.rpc("kg.mark_claim_stale")
def rpc_kg_mark_claim_stale(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.mark_claim_stale", params, toast="Marked claim stale")


@plugin.rpc("kg.mark_claims_stale")
def rpc_kg_mark_claims_stale(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.mark_claims_stale", params, toast="Marked claims stale")


@plugin.rpc("kg.accept_claim")
def rpc_kg_accept_claim(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.accept_claim", params, toast="Accepted claim")


@plugin.rpc("kg.accept_claims")
def rpc_kg_accept_claims(params: dict[str, Any]) -> dict[str, Any]:
    ws = plugin.resolve_cwd(params)
    res: dict[str, Any] = dispatch_canvas_rpc(ws, "kg.accept_claims", params)
    accepted = res.get("accepted_ids") or []
    if accepted:
        noun = "claim" if len(accepted) == 1 else "claims"
        plugin.ui_toast(f"Accepted {len(accepted)} {noun}")
    plugin.ui_post({"kind": "refresh", "source": "kg.accept_claims"})
    _refresh_mentions_for_workspace(ws)
    return res


@plugin.rpc("kg.record_crosscheck")
def rpc_kg_record_crosscheck(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.record_crosscheck", params)


@plugin.rpc("kg.delete_claim")
def rpc_kg_delete_claim(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.delete_claim", params, toast="Deleted claim")


@plugin.rpc("kg.delete_claims")
def rpc_kg_delete_claims(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.delete_claims", params, toast="Deleted claims")


@plugin.rpc("kg.add_edge")
def rpc_kg_add_edge(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.add_edge", params, toast="Added link")


@plugin.rpc("kg.remove_edge")
def rpc_kg_remove_edge(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.remove_edge", params, toast="Removed link")


@plugin.rpc("kg.remove_edges")
def rpc_kg_remove_edges(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.remove_edges", params, toast="Removed links")


@plugin.rpc("kg.changes")
def rpc_kg_changes(params: dict[str, Any]) -> dict[str, Any]:
    res: dict[str, Any] = dispatch_canvas_rpc(plugin.resolve_cwd(params), "kg.changes", params)
    return res


@plugin.rpc("kg.mark_changes_seen")
def rpc_kg_mark_changes_seen(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.mark_changes_seen", params)


@plugin.rpc("kg.revert_change")
def rpc_kg_revert_change(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.revert_change", params, toast="Reverted change")


@plugin.rpc("activity.list")
def rpc_activity_list(params: dict[str, Any]) -> dict[str, Any]:
    ws = plugin.resolve_cwd(params)
    with contextlib.suppress(Exception):
        _reconcile_workspace_activities(ws)
    res: dict[str, Any] = dispatch_canvas_rpc(ws, "activity.list", params)
    return res


@plugin.rpc("activity.unlink")
def rpc_activity_unlink(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("activity.unlink", params)


@plugin.rpc("kg.rename_section")
def rpc_kg_rename_section(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.rename_section", params)


@plugin.rpc("kg.merge_sections")
def rpc_kg_merge_sections(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("kg.merge_sections", params, toast="Merged sections")


@plugin.rpc("acpira.quote")
def rpc_acpira_quote(params: dict[str, Any]) -> dict[str, Any]:
    raw_cwd = plugin.resolve_cwd_raw(params)
    if not plugin.engine_connected:
        res: dict[str, Any] = dispatch_canvas_rpc(Path(raw_cwd), "acpira.quote", params)
        return res
    text = str(params.get("text") or "")
    if not text.strip():
        raise ValueError("Missing text")
    raw_cids = params.get("claim_ids")
    claim_ids = (
        [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
        if isinstance(raw_cids, list)
        else None
    )
    raw_sess = params.get("session") or params.get("sessionId")
    explicit_sid = raw_sess.strip() if isinstance(raw_sess, str) and raw_sess.strip() else None
    raw_quote = params.get("quote")
    quote_meta = raw_quote if isinstance(raw_quote, dict) else None
    raw_drafts = params.get("drafts")
    drafts = raw_drafts if isinstance(raw_drafts, list) else None
    require_session = bool(params.get("require_session", False))
    extra = _handle_bridge_quote(
        text,
        raw_cwd,
        claim_ids=claim_ids or None,
        session_id=explicit_sid,
        quote=quote_meta,
        drafts=drafts,
        require_session=require_session,
    )
    out: dict[str, Any] = {"delivered": True, "via": "acpira"}
    out.update(extra)
    return out


@plugin.rpc("mentions.search")
def rpc_mentions_search(params: dict[str, Any]) -> dict[str, Any]:
    workspace = _resolve_workspace(params)
    if isinstance(workspace, RemoteSSHWorkspace) or not workspace.is_dir():
        return {"items": []}
    source_id = str(params.get("source") or "").strip()
    query = str(params.get("query") or "")
    return {"items": WorkbenchService(workspace).search_mention_items(source_id, query)}


@plugin.rpc("mentions.resolve")
def rpc_mentions_resolve(params: dict[str, Any]) -> dict[str, Any]:
    workspace = _resolve_workspace(params)
    if isinstance(workspace, RemoteSSHWorkspace) or not workspace.is_dir():
        return {}
    source_id = str(params.get("source") or "").strip()
    item_id = str(params.get("id") or "").strip()
    draft = WorkbenchService(workspace).resolve_mention_draft(source_id, item_id)
    return {"draft": draft} if draft is not None else {}


def _handle_rpc_crosscheck(params: dict[str, Any], method: str) -> dict[str, Any]:
    raw_cwd = plugin.resolve_cwd_raw(params)
    if not plugin.engine_connected:
        res: dict[str, Any] = dispatch_canvas_rpc(Path(raw_cwd), method, params)
        return res
    prompt = str(params.get("prompt") or "")
    if not prompt.strip():
        raise ValueError("Missing prompt")
    raw_cid = params.get("claim_id")
    claim_id = str(raw_cid).strip() if isinstance(raw_cid, str) and raw_cid.strip() else None
    raw_cids = params.get("claim_ids")
    claim_ids = (
        [str(c).strip() for c in raw_cids if isinstance(c, str) and c.strip()]
        if isinstance(raw_cids, list)
        else None
    )
    raw_title = params.get("claim_title")
    claim_title = (
        raw_title.strip() if isinstance(raw_title, str) and raw_title.strip() else None
    )
    extra = _handle_bridge_verify(
        prompt,
        raw_cwd,
        claim_id,
        claim_ids=claim_ids,
        claim_title=claim_title,
    )
    return {"delivered": True, "via": "acpira", **extra}


@plugin.rpc("acpira.crosscheck")
def rpc_acpira_crosscheck(params: dict[str, Any]) -> dict[str, Any]:
    return _handle_rpc_crosscheck(params, "acpira.crosscheck")


@plugin.rpc("acpira.verify")
def rpc_acpira_verify(params: dict[str, Any]) -> dict[str, Any]:
    return _handle_rpc_crosscheck(params, "acpira.verify")


@plugin.rpc("acpira.focus")
def rpc_acpira_focus(params: dict[str, Any]) -> dict[str, Any]:
    raw_cwd = plugin.resolve_cwd_raw(params)
    if not plugin.engine_connected:
        res: dict[str, Any] = dispatch_canvas_rpc(Path(raw_cwd), "acpira.focus", params)
        return res
    sid = str(params.get("session_id") or "").strip()
    if not sid:
        raise ValueError("Missing session_id")
    extra = _handle_bridge_focus(sid)
    return {"delivered": True, "via": "acpira", **extra}


@plugin.rpc("studies.list")
def rpc_studies_list(params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("filter") or "active")
    include_thumbnails = bool(params.get("include_thumbnails", True))
    return _svc(params).list_studies(
        filter_mode=mode,
        include_thumbnails=include_thumbnails,
    )


@plugin.rpc("studies.progress")
def rpc_studies_progress(params: dict[str, Any]) -> dict[str, Any]:
    return _svc(params).get_studies_progress()


@plugin.rpc("studies.detail")
def rpc_studies_detail(params: dict[str, Any]) -> dict[str, Any]:
    study_id = str(params.get("study_id") or "").strip()
    if not study_id:
        raise ValueError("Missing study_id")
    detail = _svc(params).get_study_detail(study_id)
    if detail is None:
        raise ValueError(f"Study not found: {study_id}")
    return detail


@plugin.rpc("studies.toggle_pin")
def rpc_studies_toggle_pin(params: dict[str, Any]) -> dict[str, Any]:
    study_id = str(params.get("study_id") or "").strip()
    if not study_id:
        raise ValueError("Missing study_id")
    return _svc(params).toggle_study_pin(study_id)


@plugin.rpc("studies.archive")
def rpc_studies_archive(params: dict[str, Any]) -> dict[str, Any]:
    study_id = str(params.get("study_id") or "").strip()
    if not study_id:
        raise ValueError("Missing study_id")
    return _svc(params).toggle_study_archive(study_id)


@plugin.rpc("studies.batch_pin")
def rpc_studies_batch_pin(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("studies.batch_pin", params)


@plugin.rpc("studies.batch_archive")
def rpc_studies_batch_archive(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("studies.batch_archive", params)


@plugin.rpc("runs.set_pinned")
def rpc_runs_set_pinned(params: dict[str, Any]) -> dict[str, Any]:
    return _dispatch_and_refresh("runs.set_pinned", params)


@plugin.rpc("runs.diff")
def rpc_runs_diff(params: dict[str, Any]) -> dict[str, Any]:
    res: dict[str, Any] = dispatch_canvas_rpc(plugin.resolve_cwd(params), "runs.diff", params)
    return res


@plugin.rpc("cluster.status")
def rpc_cluster_status(params: dict[str, Any]) -> dict[str, Any]:
    return _svc(params).get_cluster_status()


@plugin.rpc("cluster.poll")
def rpc_cluster_poll(params: dict[str, Any]) -> dict[str, Any]:
    svc = _svc(params)
    before = svc.get_cluster_status()
    before_active_ids = {
        str(j.get("job_id") or "")
        for j in before.get("active_jobs", [])
        if isinstance(j, dict) and j.get("job_id")
    }
    res = svc.poll_cluster_live(cluster=str(params.get("cluster") or "") or None)
    _silent_post_completion_pull(svc, before_active_ids, res)
    groups = svc.build_native_sidebar_groups()
    plugin.rows.set(groups)
    return res


@plugin.rpc("cluster.reset_breaker")
def rpc_cluster_reset_breaker(params: dict[str, Any]) -> dict[str, Any]:
    from lemmata_hpc import AuthCircuitBreaker

    svc = _svc(params)
    cluster = str(params.get("cluster") or "").strip()
    if not cluster:
        configured = svc.get_cluster_status().get("clusters") or []
        cluster = str(configured[0]["name"]) if configured else "slurm"
    breaker = AuthCircuitBreaker(svc.workspace)
    breaker.reset(cluster)
    plugin.ui_toast(f"Reset SSH cooldown for {cluster}")
    return svc.get_cluster_status()


if __name__ == "__main__":
    try:
        plugin.run()
    finally:
        _stop_archive_watcher()
        _stop_milestone_watcher()
        _stop_acpira_bridge()
        curator_scheduler.stop()
