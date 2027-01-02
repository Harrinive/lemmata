"""Pure-stdlib Antigravity lifecycle hooks for Lemmata cross-host parity (ADR 0009 W3).

Handlers follow Antigravity's camelCase protojson hook contract and fail open
with `{}` on any unexpected error so active research sessions are never disrupted.

Usage (from `<plugin_root>/hooks.json`, cwd = plugin dir):
    python3 ./agy_hooks.py post-tool
    python3 ./agy_hooks.py pre-invocation
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_fcntl: Any
try:
    import fcntl as _fcntl
except ImportError:
    _fcntl = None


def _is_relative_to(path: Path, root: Path) -> bool:
    """Python 3.8-compatible replacement for `Path.is_relative_to`."""
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False

MILESTONE_BUCKETS: tuple[int, ...] = (18, 48)
MILESTONE_WALL_SECONDS: dict[int, float] = {18: 900.0, 48: 1800.0}
_NOTE_TRIGGER_TOOLS = frozenset(
    {
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    }
)
_SUPPRESSED_ROLE_ENVS = ("LEMMATA_CURATOR_ACTIVE", "LEMMATA_PRESENTER_ACTIVE")
_SHELL_TOOL_NAMES = frozenset({"run_command", "bash", "shell", "terminal"})
_PROTECTED_BINARY_GLOBS = ("*.h5", "*.hdf5", "*.npz", "*.zarr", "*.ckpt", "*.jld2")
_SHELL_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||[;|\n])\s*")
_SHELL_WRAPPER_CMDS = frozenset({"env", "command", "sudo", "nice", "nohup", "xargs"})
_SHELL_WRITE_REDIR_RE = re.compile(r"(?:>>?|\btee\s+(?:-a\s+)?)\s*['\"]?([^\s'\"|;&]+)")
_SHELL_MUTATE_CMD_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup)\s+)*(?:\S*/)?(mv|cp|rm|unlink|truncate|touch|sed|perl|chmod)\b"
)
_RECURSIVE_DESTRUCTIVE_RE = (
    re.compile(
        r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?rm\s+[^\n]*(?:-[^\s]*[rR]|--recursive)"
    ),
    re.compile(r"\bgit\s+worktree\s+remove\b"),
    re.compile(r"\bgit\s+clean\s+[^\n]*-[^\s]*[fdxX]"),
    re.compile(r"\bfind\b[^\n]*\s-delete\b"),
    re.compile(r"\bshutil\.rmtree\b"),
)
_DIRECT_RM_RE = re.compile(
    r"(?:^|[;&|\n]\s*)(?:(?:sudo|env|command|nice|nohup|xargs)\s+)*(?:\S*/)?(?:rm|unlink)\b"
)


def _is_nested_lemmata_role() -> bool:
    return any(os.environ.get(var, "").strip() == "1" for var in _SUPPRESSED_ROLE_ENVS)


def _resolve_workspace_root(payload: dict[str, Any]) -> Path | None:
    candidates: list[Path] = []
    cwd_raw = payload.get("cwd")
    if isinstance(cwd_raw, str) and cwd_raw.strip():
        candidates.append(Path(cwd_raw))
    for wp in payload.get("workspacePaths") or []:
        if isinstance(wp, str) and wp.strip():
            candidates.append(Path(wp))
    env_proj = os.environ.get("LEMMATA_PROJECT_ROOT", "").strip()
    if env_proj:
        candidates.append(Path(env_proj))
    for cand in candidates:
        try:
            ws = cand.expanduser().resolve()
        except OSError:
            continue
        if (ws / "lemmata" / "config.yaml").is_file():
            return ws
    return None


def _resolve_lemmata_cli() -> str | None:
    plugin_dir = Path(__file__).resolve().parent
    ws_bin_cfg = plugin_dir / "workspace_bin.json"
    if ws_bin_cfg.is_file():
        try:
            data = json.loads(ws_bin_cfg.read_text(encoding="utf-8"))
            venv_bin = data.get("venv_bin")
            if isinstance(venv_bin, str) and venv_bin.strip():
                cand = Path(venv_bin) / "lemmata"
                if cand.is_file():
                    return str(cand)
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    mcp_cfg = plugin_dir / "mcp_config.json"
    if mcp_cfg.is_file():
        try:
            data = json.loads(mcp_cfg.read_text(encoding="utf-8"))
            cmd = ((data.get("mcpServers") or {}).get("lemmata") or {}).get("command")
            if isinstance(cmd, str) and cmd:
                cand = Path(cmd).parent / "lemmata"
                if cand.is_file():
                    return str(cand)
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    env_bin = os.environ.get("LEMMATA_VENV_BIN", "").strip()
    if env_bin:
        cand = Path(env_bin) / "lemmata"
        if cand.is_file():
            return str(cand)
    return shutil.which("lemmata")


def _extract_edited_path(payload: dict[str, Any]) -> str | None:
    tc = payload.get("toolCall")
    if not isinstance(tc, dict):
        return None
    name = str(tc.get("name") or "")
    if name not in _NOTE_TRIGGER_TOOLS:
        return None
    args = tc.get("args")
    if not isinstance(args, dict):
        return None
    for key in ("Path", "path", "TargetFile", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _is_curation_trigger_path(raw_path: str, ws: Path) -> bool:
    try:
        p = Path(raw_path).expanduser()
        if not p.is_absolute():
            p = ws / p
        rel = p.resolve().relative_to(ws).as_posix()
    except (OSError, ValueError):
        return False
    return (
        (rel.startswith("lemmata/notes/") and rel.endswith(".md"))
        or rel == "lemmata/BACKTRACKS.md"
    )


_WORKER_LOG_MAX_BYTES = 2 * 1024 * 1024


def _spawn_async_curate(ws: Path) -> bool:
    cli_exe = _resolve_lemmata_cli()
    if not cli_exe:
        return False
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(ws)
    log_path = ws / ".lemmata" / "curator_worker.log"
    log_fh = None
    try:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if log_path.is_file() and log_path.stat().st_size > _WORKER_LOG_MAX_BYTES:
                with contextlib.suppress(OSError):
                    os.replace(log_path, log_path.with_suffix(".log.1"))
            log_fh = log_path.open("ab")
            out_target: Any = log_fh
        except OSError:
            out_target = subprocess.DEVNULL
        subprocess.Popen(
            [cli_exe, "curate", "--async", "-w", str(ws)],
            cwd=str(ws),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out_target,
            stderr=out_target,
            start_new_session=True,
            close_fds=True,
        )
        return True
    except OSError:
        return False
    finally:
        if log_fh is not None:
            with contextlib.suppress(OSError):
                log_fh.close()


def _state_file_path(ws: Path, payload: dict[str, Any], conv_id: str) -> Path:
    art_dir = payload.get("artifactDirectoryPath")
    if isinstance(art_dir, str) and art_dir.strip():
        return Path(art_dir).expanduser() / "scratch" / "lemmata_hook_state.json"
    conv_digest = hashlib.sha256(conv_id.encode("utf-8")).hexdigest()[:12]
    return ws / ".lemmata" / f"agy_hook_state_{conv_digest}.json"


def _parse_conv_state(entry: Any, *, now: float) -> dict[str, Any]:
    if isinstance(entry, list):
        fired = sorted({int(x) for x in entry if isinstance(x, int) and not isinstance(x, bool)})
        return {
            "fired": fired,
            "count": 0,
            "last_invocation_num": 0,
            "first_seen_epoch": now,
            "late_checkpoint_fired": False,
            "session_briefing_fired": bool(fired),
        }
    if isinstance(entry, dict):
        raw_fired = entry.get("fired")
        fired = (
            sorted({int(x) for x in raw_fired if isinstance(x, int) and not isinstance(x, bool)})
            if isinstance(raw_fired, list)
            else []
        )
        raw_count = entry.get("count")
        count = raw_count if isinstance(raw_count, int) and not isinstance(raw_count, bool) and raw_count >= 0 else 0
        raw_last = entry.get("last_invocation_num")
        last_inv = (
            raw_last
            if isinstance(raw_last, int) and not isinstance(raw_last, bool) and raw_last >= 0
            else 0
        )
        raw_first = entry.get("first_seen_epoch")
        first_seen = (
            float(raw_first)
            if isinstance(raw_first, (int, float))
            and not isinstance(raw_first, bool)
            and math.isfinite(float(raw_first))
            and float(raw_first) > 0
            else now
        )
        return {
            "fired": fired,
            "count": count,
            "last_invocation_num": last_inv,
            "first_seen_epoch": first_seen,
            "late_checkpoint_fired": bool(entry.get("late_checkpoint_fired", False)),
            "session_briefing_fired": bool(entry.get("session_briefing_fired", False)),
        }
    return {
        "fired": [],
        "count": 0,
        "last_invocation_num": 0,
        "first_seen_epoch": now,
        "late_checkpoint_fired": False,
        "session_briefing_fired": False,
    }


def _load_conv_state(path: Path, conv_id: str, *, now: float) -> dict[str, Any]:
    if not path.is_file():
        return _parse_conv_state(None, now=now)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and conv_id in raw:
            return _parse_conv_state(raw.get(conv_id), now=now)
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return _parse_conv_state(None, now=now)


def _save_conv_state(path: Path, conv_id: str, state: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict[str, Any] = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = dict(raw)
            except (OSError, json.JSONDecodeError, ValueError):
                existing = {}
        existing[conv_id] = {
            "fired": sorted({int(x) for x in state.get("fired", []) if isinstance(x, int) and not isinstance(x, bool)}),
            "count": int(state.get("count", 0)),
            "last_invocation_num": int(state.get("last_invocation_num", 0)),
            "first_seen_epoch": float(state.get("first_seen_epoch", time.time())),
            "late_checkpoint_fired": bool(state.get("late_checkpoint_fired", False)),
            "session_briefing_fired": bool(state.get("session_briefing_fired", False)),
        }
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".agy_hook_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(existing, indent=2) + "\n")
                fh.flush()
            os.replace(tmp_name, path)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
    except OSError:
        pass


def _is_scientific_binary(path: Path | str) -> bool:
    p = Path(str(path).rstrip("/"))
    return any(fnmatch.fnmatch(part.lower(), pat) for part in p.parts for pat in _PROTECTED_BINARY_GLOBS)


def _is_readonly_contract_path(raw_path: str, ws: Path) -> bool:
    cleaned = raw_path.strip()
    if not cleaned:
        return False
    try:
        cand = Path(cleaned).expanduser()
        resolved = cand.resolve() if cand.is_absolute() else (ws / cand).resolve()
        rel = resolved.relative_to(ws)
    except (OSError, ValueError):
        return False
    parts = tuple(p.lower() for p in rel.parts)
    return len(parts) >= 2 and parts[:2] == ("lemmata", "contracts")


def _find_protected_binaries_under(target: Path, *, max_results: int = 10) -> list[str]:
    if not target.exists():
        return []
    if target.is_file():
        return [str(target)] if _is_scientific_binary(target.name) else []
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = [d for d in dirnames if d not in {".git", ".venv", "node_modules", ".lemmata"}]
        for d in list(dirnames):
            if _is_scientific_binary(d):
                found.append(os.path.relpath(os.path.join(dirpath, d), target))
                dirnames.remove(d)
                if len(found) >= max_results:
                    return sorted(set(found))
        for fname in filenames:
            if _is_scientific_binary(fname):
                found.append(os.path.relpath(os.path.join(dirpath, fname), target))
                if len(found) >= max_results:
                    return sorted(set(found))
    return sorted(set(found))


def handle_pre_tool(payload: dict[str, Any]) -> dict[str, Any]:
    if _is_nested_lemmata_role():
        return {}
    ws = _resolve_workspace_root(payload)
    if ws is None:
        return {}
    tc = payload.get("toolCall")
    if not isinstance(tc, dict):
        return {}
    name = str(tc.get("name") or "")
    name_low = name.lower()
    args = tc.get("args")
    if not isinstance(args, dict):
        return {}

    if name in _NOTE_TRIGGER_TOOLS:
        for key in ("Path", "path", "TargetFile", "file_path"):
            val = args.get(key)
            if isinstance(val, str) and _is_readonly_contract_path(val, ws):
                return {
                    "decision": "deny",
                    "reason": (
                        f"Blocked write to read-only verification contract ({val.strip()}). "
                        "Verification contracts under lemmata/contracts/ are caller-owned."
                    ),
                }
        return {}

    if name_low not in _SHELL_TOOL_NAMES:
        return {}

    command = ""
    for key in ("CommandLine", "command", "cmd"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            command = val
            break
    if not command:
        return {}

    active_cwd = ws
    for seg in _SHELL_SPLIT_RE.split(command):
        seg = seg.strip()
        if not seg:
            continue
        for m in _SHELL_WRITE_REDIR_RE.finditer(seg):
            raw = m.group(1).strip()
            if raw and _is_readonly_contract_path(str(active_cwd / raw if not Path(raw).is_absolute() else raw), ws):
                return {
                    "decision": "deny",
                    "reason": (
                        f"Blocked shell mutation targeting read-only verification contract ({raw}). "
                        "Verification contracts under lemmata/contracts/ are caller-owned."
                    ),
                }
        try:
            tokens = shlex.split(seg)
        except ValueError:
            tokens = seg.split()
        while tokens and (
            Path(tokens[0]).name in _SHELL_WRAPPER_CMDS
            or ("=" in tokens[0] and not tokens[0].startswith("-"))
        ):
            if Path(tokens[0]).name in _SHELL_WRAPPER_CMDS:
                tokens = tokens[1:]
                while tokens and tokens[0].startswith("-"):
                    tokens = tokens[1:]
            else:
                tokens = tokens[1:]
        if not tokens:
            continue
        cmd_name = Path(tokens[0]).name
        if cmd_name == "cd" and len(tokens) >= 2:
            cand = Path(tokens[1]).expanduser()
            active_cwd = cand if cand.is_absolute() else (active_cwd / cand)
            continue
        if _SHELL_MUTATE_CMD_RE.search(seg):
            for tok in tokens[1:]:
                if tok.startswith("-") or tok in {">", ">>"}:
                    continue
                p = Path(tok).expanduser()
                full = p if p.is_absolute() else (active_cwd / p)
                if _is_readonly_contract_path(str(full), ws):
                    return {
                        "decision": "deny",
                        "reason": (
                            f"Blocked shell mutation targeting read-only verification contract ({tok}). "
                            "Verification contracts under lemmata/contracts/ are caller-owned."
                        ),
                    }
        is_recursive = any(pat.search(seg) for pat in _RECURSIVE_DESTRUCTIVE_RE)
        is_direct_rm = bool(_DIRECT_RM_RE.search(seg))
        if is_recursive or is_direct_rm:
            targets: list[Path] = []
            if cmd_name in {"rm", "unlink", "git", "find"}:
                for tok in tokens[1:]:
                    if tok.startswith("-") or tok in {"worktree", "remove", "clean"}:
                        continue
                    p = Path(tok).expanduser()
                    targets.append(p if p.is_absolute() else (active_cwd / p))
            scan_targets = targets if targets else ([active_cwd] if is_recursive else [])
            protected: list[str] = []
            for target in scan_targets:
                if _is_scientific_binary(target):
                    protected.append(str(target))
                elif is_recursive and target.exists():
                    protected.extend(_find_protected_binaries_under(target))
            if protected:
                preview = ", ".join(sorted(set(protected))[:5])
                return {
                    "decision": "deny",
                    "reason": (
                        f"Blocked destructive delete over simulation data ({preview}). "
                        "Use safe_cleanup instead of raw rm."
                    ),
                }
    return {}


def handle_post_tool(payload: dict[str, Any]) -> dict[str, Any]:
    if _is_nested_lemmata_role():
        return {}
    if payload.get("error"):
        return {}
    ws = _resolve_workspace_root(payload)
    if ws is None:
        return {}
    raw_path = _extract_edited_path(payload)
    if raw_path and _is_curation_trigger_path(raw_path, ws):
        _spawn_async_curate(ws)
    return {}


@contextlib.contextmanager
def _state_lock(path: Path, *, max_wait_s: float = 0.5) -> Iterator[bool]:
    lock_path = path.parent / f".{path.name}.lock"
    fh = None
    acquired = False
    try:
        try:
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            fh = lock_path.open("a+", encoding="utf-8")
            if _fcntl is not None:
                deadline = time.monotonic() + max_wait_s
                while True:
                    try:
                        _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX | _fcntl.LOCK_NB)
                        acquired = True
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            with contextlib.suppress(OSError):
                                fh.close()
                            fh = None
                            break
                        time.sleep(0.02)
            else:
                acquired = True
        except OSError:
            if fh is not None:
                with contextlib.suppress(OSError):
                    fh.close()
            fh = None
            acquired = True
        yield acquired
    finally:
        if fh is not None:
            with contextlib.suppress(OSError):
                if acquired and _fcntl is not None:
                    _fcntl.flock(fh.fileno(), _fcntl.LOCK_UN)
                fh.close()


def _has_nonempty_regular_file(path: Path) -> bool:
    try:
        return not path.is_symlink() and path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _has_nonempty_markdown_under(directory: Path, ws: Path, *, ignore_readme: bool = False) -> bool:
    if not directory.is_dir() or directory.is_symlink():
        return False
    for dirpath, dirnames, filenames in os.walk(directory, followlinks=False):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "node_modules"]
        for fname in filenames:
            if not fname.lower().endswith(".md") or fname.startswith("."):
                continue
            if ignore_readme and fname.lower() == "readme.md":
                continue
            fpath = Path(dirpath) / fname
            if not _has_nonempty_regular_file(fpath):
                continue
            try:
                if _is_relative_to(fpath.resolve(), ws):
                    return True
            except OSError:
                continue
    return False


def _parse_claim_frontmatter(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    pending_block_key: str | None = None
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            first = fh.readline()
            if not first or first.lstrip("\ufeff").strip() != "---":
                return fields
            for raw_line in fh:
                line = raw_line.rstrip("\r\n")
                stripped = line.strip()
                if stripped in {"---", "..."} and not line[:1].isspace():
                    break
                if line[:1].isspace():
                    if pending_block_key is not None and stripped:
                        fields[pending_block_key] = stripped
                        pending_block_key = None
                    continue
                pending_block_key = None
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                key = k.strip().lower()
                if key in {"title", "priority", "status"}:
                    val = v.strip().strip("'\"")
                    if val in {">", ">-", ">+", "|", "|-", "|+"}:
                        pending_block_key = key
                    else:
                        fields[key] = val
    except OSError:
        return fields
    return fields


def _strip_html_comments_line(line: str, in_comment: bool) -> tuple[str, bool]:
    out: list[str] = []
    pos = 0
    while pos < len(line):
        if in_comment:
            end_idx = line.find("-->", pos)
            if end_idx == -1:
                return "".join(out), True
            pos = end_idx + 3
            in_comment = False
        else:
            start_idx = line.find("<!--", pos)
            if start_idx == -1:
                out.append(line[pos:])
                break
            out.append(line[pos:start_idx])
            pos = start_idx + 4
            in_comment = True
    return "".join(out), in_comment


def _count_backtracks_entries(bt_path: Path, ws: Path) -> int:
    if not bt_path.is_file() or bt_path.is_symlink():
        return 0
    try:
        resolved = bt_path.resolve()
        if not _is_relative_to(resolved, ws):
            return 0
        raw = resolved.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0

    yaml_ids: set[str] = set()
    prose_sections: list[tuple[str, bool, bool]] = []
    cur_prose_id: str | None = None
    cur_prose_has_body = False
    cur_prose_has_yaml = False
    in_fence: tuple[str, int, bool] | None = None
    in_comment = False

    def _flush_prose() -> None:
        nonlocal cur_prose_id, cur_prose_has_body, cur_prose_has_yaml
        if cur_prose_id is not None:
            prose_sections.append((cur_prose_id, cur_prose_has_body, cur_prose_has_yaml))
        cur_prose_id = None
        cur_prose_has_body = False
        cur_prose_has_yaml = False

    for raw_line in raw.splitlines():
        if in_fence is not None:
            fchar, flen, is_bt_yaml = in_fence
            stripped_close = raw_line.strip()
            if (
                len(raw_line) - len(raw_line.lstrip(" ")) <= 3
                and stripped_close
                and set(stripped_close) == {fchar}
                and len(stripped_close) >= flen
            ):
                if is_bt_yaml and cur_prose_id is not None:
                    cur_prose_has_yaml = True
                in_fence = None
            elif is_bt_yaml:
                m_id = re.match(r"^\s*id:\s*['\"]?([A-Za-z0-9._-]+)['\"]?\s*$", raw_line)
                if m_id:
                    yaml_ids.add(m_id.group(1).strip().lower())
            continue

        visible, in_comment = _strip_html_comments_line(raw_line, in_comment)
        if not visible.strip():
            continue

        fm = re.match(r"^[ ]{0,3}(`{3,}|~{3,})([^\r\n]*)$", visible)
        if fm and not (fm.group(1)[0] == "`" and "`" in fm.group(2)):
            fence_seq, info = fm.group(1), fm.group(2)
            is_bt = fence_seq[0] == "`" and bool(re.match(r"^\s*yaml\s+backtrack\s*$", info))
            in_fence = (fence_seq[0], len(fence_seq), is_bt)
            continue

        if re.match(r"^#{1,2}\s+", visible):
            _flush_prose()
            hm = re.match(r"^##\s+(?:\[)?(BT-[A-Za-z0-9._-]+)(?:\])?", visible, flags=re.IGNORECASE)
            if hm:
                cur_prose_id = hm.group(1).strip().lower()
            continue

        if cur_prose_id is not None:
            cur_prose_has_body = True

    _flush_prose()
    seen_ids = set(yaml_ids)
    for bt_id, has_body, has_yaml in prose_sections:
        if has_body and not has_yaml:
            seen_ids.add(bt_id)
    return len(seen_ids)


def _list_workspace_notes(notes_dir: Path, ws: Path) -> list[str]:
    if not notes_dir.is_dir() or notes_dir.is_symlink():
        return []
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(notes_dir, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d != "node_modules")
        for fname in sorted(filenames):
            if not fname.lower().endswith(".md") or fname.startswith("."):
                continue
            fpath = Path(dirpath) / fname
            if not _has_nonempty_regular_file(fpath):
                continue
            try:
                if _is_relative_to(fpath.resolve(), ws):
                    found.append(fpath.relative_to(notes_dir).as_posix())
            except OSError:
                continue
    return found


def _build_cold_start_briefing(ws: Path) -> str | None:
    claims_dir = ws / "lemmata" / "claims"
    claim_paths: list[Path] = []
    if claims_dir.is_dir() and not claims_dir.is_symlink():
        for p in sorted(claims_dir.glob("*.md")):
            if p.name.startswith(".") or not _has_nonempty_regular_file(p):
                continue
            try:
                if _is_relative_to(p.resolve(), ws):
                    claim_paths.append(p)
            except OSError:
                continue
    note_names = _list_workspace_notes(ws / "lemmata" / "notes", ws)
    bt_count = _count_backtracks_entries(ws / "lemmata" / "BACKTRACKS.md", ws)
    if not claim_paths and bt_count == 0:
        return None

    retired_statuses = frozenset({"superseded", "refuted", "quarantined"})
    core_items: list[str] = []
    active_items: list[str] = []
    retired_items: list[str] = []
    stale_ids: list[str] = []
    for p in claim_paths:
        fm = _parse_claim_frontmatter(p)
        cid = p.stem
        title = fm.get("title", "")
        status = fm.get("status", "").lower()
        priority = fm.get("priority", "").lower()
        label = f"{cid}: {title[:64]}" if title else cid
        if status == "stale":
            stale_ids.append(cid)
        if priority == "archived" or status in retired_statuses:
            tag = status or priority
            retired_items.append(f"{label} [{tag}]")
        elif priority == "core":
            core_items.append(label)
        else:
            active_items.append(label)
    highlights = (core_items + active_items)[:5] or retired_items[:5]

    lines = ["Session briefing (existing workspace state):"]
    if claim_paths:
        stale_note = f" (stale: {', '.join(stale_ids[:4])})" if stale_ids else ""
        lines.append(
            f"- Claims ({len(claim_paths)}){stale_note}: " + "; ".join(highlights)
        )
    if note_names:
        preview = ", ".join(note_names[:6])
        more = f" (+{len(note_names) - 6} more)" if len(note_names) > 6 else ""
        lines.append(f"- Lab Notes ({len(note_names)}): {preview}{more}")
    if bt_count:
        lines.append(f"- Backtracks ({bt_count}): see `lemmata/BACKTRACKS.md`")
    lines.append(
        "Existing workspace knowledge detected. Inspect these files before repeating completed work or ruled-out approaches."
    )
    return "\n".join(lines)


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    if _is_nested_lemmata_role():
        return {}
    ws = _resolve_workspace_root(payload)
    if ws is None:
        return {}
    inv_raw = payload.get("invocationNum")
    if not isinstance(inv_raw, int) or isinstance(inv_raw, bool):
        return {}

    now = time.time()
    conv_id = str(payload.get("conversationId") or "default")
    state_path = _state_file_path(ws, payload, conv_id)

    notes_dir = ws / "lemmata" / "notes"
    has_notes = _has_nonempty_markdown_under(notes_dir, ws)
    has_root_progress = _has_nonempty_regular_file(ws / "progress.md")
    has_root_notes_md = _has_nonempty_regular_file(ws / "notes.md")
    has_root_notes_dir = _has_nonempty_markdown_under(ws / "notes", ws, ignore_readme=True)
    has_root_backtracks = _has_nonempty_regular_file(ws / "BACKTRACKS.md")

    bucket: int | None = None
    emit_late_checkpoint = False
    cold_start_briefing: str | None = None
    with _state_lock(state_path) as lock_acquired:
        if not lock_acquired:
            return {}
        conv_state = _load_conv_state(state_path, conv_id, now=now)

        prev_count = int(conv_state["count"])
        prev_last = int(conv_state["last_invocation_num"])
        first_seen = float(conv_state["first_seen_epoch"])
        eff_count = prev_count + (inv_raw - prev_last) if inv_raw > prev_last else prev_count + 1
        conv_state["count"] = eff_count
        conv_state["last_invocation_num"] = inv_raw
        conv_state["first_seen_epoch"] = first_seen

        elapsed = max(0.0, now - first_seen)
        fired = set(conv_state["fired"])

        if eff_count == 1 and not bool(conv_state.get("session_briefing_fired", False)):
            cold_start_briefing = _build_cold_start_briefing(ws)
            if cold_start_briefing is not None:
                conv_state["session_briefing_fired"] = True
                _save_conv_state(state_path, conv_id, conv_state)

        if cold_start_briefing is None:
            wall_eligible = eff_count >= 2
            hit_high = eff_count >= MILESTONE_BUCKETS[1] or (
                wall_eligible
                and elapsed >= MILESTONE_WALL_SECONDS[MILESTONE_BUCKETS[1]]
                and MILESTONE_BUCKETS[0] in fired
            )
            hit_low = eff_count >= MILESTONE_BUCKETS[0] or (
                wall_eligible and elapsed >= MILESTONE_WALL_SECONDS[MILESTONE_BUCKETS[0]]
            )

            if hit_high and MILESTONE_BUCKETS[1] not in fired and not has_notes:
                bucket = MILESTONE_BUCKETS[1]
            elif hit_low and MILESTONE_BUCKETS[0] not in fired and not has_notes:
                bucket = MILESTONE_BUCKETS[0]
            elif (
                wall_eligible
                and (has_notes or MILESTONE_BUCKETS[1] in fired)
                and elapsed >= MILESTONE_WALL_SECONDS[MILESTONE_BUCKETS[1]]
                and not bool(conv_state.get("late_checkpoint_fired", False))
            ):
                emit_late_checkpoint = True
                conv_state["late_checkpoint_fired"] = True

            if bucket is None and not emit_late_checkpoint:
                _save_conv_state(state_path, conv_id, conv_state)
                return {}

            if bucket is not None:
                for b in MILESTONE_BUCKETS:
                    if b <= bucket:
                        fired.add(b)
                conv_state["fired"] = sorted(fired)
                if elapsed >= MILESTONE_WALL_SECONDS[MILESTONE_BUCKETS[1]]:
                    conv_state["late_checkpoint_fired"] = True
            _save_conv_state(state_path, conv_id, conv_state)

    if cold_start_briefing is not None:
        return {"injectSteps": [{"systemMessage": {"systemMessage": cold_start_briefing}}]}

    extras: list[str] = []
    if has_root_progress:
        extras.append(
            "Detected root `progress.md`; write new milestone Lab Notes in `lemmata/notes/<stage>.md` so the live Knowledge Map updates."
        )
    if has_root_notes_dir or has_root_notes_md:
        extras.append(
            "Detected root notes outside `lemmata/notes/`; write new incremental Lab Notes in `lemmata/notes/<stage>.md` (leave user-owned repo notes in place)."
        )
    if has_root_backtracks:
        extras.append(
            "Detected root `BACKTRACKS.md`; record new ruled-out regimes in `lemmata/BACKTRACKS.md`."
        )
    extra = (" " + " ".join(extras)) if extras else ""

    if emit_late_checkpoint:
        late_msg = (
            "Checkpoint reminder: bound remaining long sweeps with explicit time caps, "
            "update `lemmata/notes/` and `lemmata/BACKTRACKS.md` with new verified results or dead ends, "
            "and save a quick diagnostic figure if plots help summarize your findings."
            + extra
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": late_msg}}]}

    msg = (
        "Milestone checkpoint: record your verified setup, key numbers, and ruled-out "
        "dead ends incrementally in `lemmata/notes/<stage>.md` and `lemmata/BACKTRACKS.md`, "
        "and run major sweeps or optimizations via `lemmata track --study \"<Name>\" -- <script>` "
        "so the live Knowledge Map updates for human review."
        + extra
    )
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    mode = args[0] if args else ""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except (OSError, json.JSONDecodeError):
        payload = {}

    try:
        if mode == "pre-tool":
            out = handle_pre_tool(payload)
        elif mode == "post-tool":
            out = handle_post_tool(payload)
        elif mode == "pre-invocation":
            out = handle_pre_invocation(payload)
        else:
            out = {}
    except Exception:
        out = {}

    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
