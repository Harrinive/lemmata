"""Pure-stdlib Antigravity lifecycle hooks for Lemmata cross-host parity (ADR 0009 W3).

Handlers follow Antigravity's camelCase protojson hook contract strictly and fail open
with `{}` on any unexpected error so active research sessions are never disrupted.

Usage (from `.agents/plugins/lemmata/hooks.json`, cwd = plugin dir):
    python3 ./agy_hooks.py post-tool
    python3 ./agy_hooks.py pre-invocation
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

MILESTONE_BUCKETS: tuple[int, ...] = (18, 48)
_NOTE_TRIGGER_TOOLS = frozenset({"write_file", "edit_file", "multi_replace_file_content"})
_STATE_REL = Path(".lemmata") / "agy_hook_state.json"


def _resolve_workspace_root(payload: dict[str, Any]) -> Path | None:
    candidates: list[Path] = []
    env_root = os.environ.get("LEMMATA_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root))
    cwd_raw = payload.get("cwd")
    if isinstance(cwd_raw, str) and cwd_raw.strip():
        candidates.append(Path(cwd_raw))
    for wp in payload.get("workspacePaths") or []:
        if isinstance(wp, str) and wp.strip():
            candidates.append(Path(wp))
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


def _spawn_async_curate(ws: Path) -> bool:
    cli_exe = _resolve_lemmata_cli()
    if not cli_exe:
        return False
    env = dict(os.environ)
    env["LEMMATA_ROOT"] = str(ws)
    env["LEMMATA_PROJECT_ROOT"] = str(ws)
    try:
        subprocess.Popen(
            [cli_exe, "curate", "--async", "-w", str(ws)],
            cwd=str(ws),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        return True
    except OSError:
        return False


def _load_hook_state(ws: Path) -> dict[str, list[int]]:
    path = ws / _STATE_REL
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {
                str(k): [int(x) for x in v if isinstance(x, int)]
                for k, v in raw.items()
                if isinstance(v, list)
            }
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return {}


def _save_hook_state(ws: Path, state: dict[str, list[int]]) -> None:
    path = ws / _STATE_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def handle_post_tool(payload: dict[str, Any]) -> dict[str, Any]:
    ws = _resolve_workspace_root(payload)
    if ws is None:
        return {}
    raw_path = _extract_edited_path(payload)
    if raw_path and _is_curation_trigger_path(raw_path, ws):
        _spawn_async_curate(ws)
    return {}


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    ws = _resolve_workspace_root(payload)
    if ws is None:
        return {}
    inv_raw = payload.get("invocationNum")
    if not isinstance(inv_raw, int) or isinstance(inv_raw, bool):
        return {}
    if inv_raw < MILESTONE_BUCKETS[0]:
        return {}

    conv_id = str(payload.get("conversationId") or "default")
    notes_dir = ws / "lemmata" / "notes"
    has_notes = notes_dir.is_dir() and any(notes_dir.glob("*.md"))
    runs_jsonl = ws / "lemmata" / "runs.jsonl"
    has_runs = runs_jsonl.is_file() and runs_jsonl.stat().st_size > 0
    has_root_progress = (ws / "progress.md").is_file()

    state = _load_hook_state(ws)
    fired = set(state.get(conv_id, []))

    bucket: int | None = None
    if inv_raw >= MILESTONE_BUCKETS[1] and MILESTONE_BUCKETS[1] not in fired and (
        not has_notes or (has_root_progress and not has_notes)
    ):
        bucket = MILESTONE_BUCKETS[1]
    elif inv_raw >= MILESTONE_BUCKETS[0] and MILESTONE_BUCKETS[0] not in fired and (
        not has_notes and not has_runs
    ):
        bucket = MILESTONE_BUCKETS[0]

    if bucket is None:
        return {}

    fired.add(bucket)
    state[conv_id] = sorted(fired)
    _save_hook_state(ws, state)

    extra = (
        " Detected root `progress.md` — move milestone summaries into `lemmata/notes/` instead so the live Knowledge Map stays updated."
        if has_root_progress and not has_notes
        else ""
    )
    msg = (
        "Milestone checkpoint: record your current verified setup, key numbers, and ruled-out "
        "dead ends incrementally in `lemmata/notes/<stage>.md` (not root `progress.md`) and "
        "`lemmata/BACKTRACKS.md`, and run major sweeps/optimizations via "
        "`lemmata track --study \"<Name>\" -- <script>` (or `log_study_run` / `verify_physics` "
        "via `call_mcp_tool` on server `lemmata`) so the live Knowledge Map updates for human review."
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
        if mode == "post-tool":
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
