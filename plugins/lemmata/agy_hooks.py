"""Pure-stdlib Antigravity lifecycle hooks for Lemmata cross-host parity (ADR 0009 W3).

Handlers follow Antigravity's camelCase protojson hook contract and fail open
with `{}` on any unexpected error so active research sessions are never disrupted.

Usage (from `<plugin_root>/hooks.json`, cwd = plugin dir):
    python3 ./agy_hooks.py post-tool
    python3 ./agy_hooks.py pre-invocation
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MILESTONE_BUCKETS: tuple[int, ...] = (18, 48)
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


def _spawn_async_curate(ws: Path) -> bool:
    cli_exe = _resolve_lemmata_cli()
    if not cli_exe:
        return False
    env = dict(os.environ)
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


def _state_file_path(ws: Path, payload: dict[str, Any], conv_id: str) -> Path:
    art_dir = payload.get("artifactDirectoryPath")
    if isinstance(art_dir, str) and art_dir.strip():
        return Path(art_dir).expanduser() / "scratch" / "lemmata_hook_state.json"
    conv_digest = hashlib.sha256(conv_id.encode("utf-8")).hexdigest()[:12]
    return ws / ".lemmata" / f"agy_hook_state_{conv_digest}.json"


def _load_fired_buckets(path: Path, conv_id: str) -> set[int]:
    if not path.is_file():
        return set()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            entries = raw.get(conv_id)
            if isinstance(entries, list):
                return {int(x) for x in entries if isinstance(x, int) and not isinstance(x, bool)}
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return set()


def _save_fired_buckets(path: Path, conv_id: str, fired: set[int]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict[str, list[int]] = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    existing = {
                        str(k): [int(x) for x in v if isinstance(x, int) and not isinstance(x, bool)]
                        for k, v in raw.items()
                        if isinstance(v, list)
                    }
            except (OSError, json.JSONDecodeError, ValueError):
                existing = {}
        existing[conv_id] = sorted(fired)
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


def handle_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    if _is_nested_lemmata_role():
        return {}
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
    has_notes = notes_dir.is_dir() and any(notes_dir.rglob("*.md"))
    runs_jsonl = ws / "lemmata" / "runs.jsonl"
    has_runs = runs_jsonl.is_file() and runs_jsonl.stat().st_size > 0
    has_root_progress = (ws / "progress.md").is_file()

    state_path = _state_file_path(ws, payload, conv_id)
    fired = _load_fired_buckets(state_path, conv_id)

    bucket: int | None = None
    if inv_raw >= MILESTONE_BUCKETS[1] and MILESTONE_BUCKETS[1] not in fired and not has_notes:
        bucket = MILESTONE_BUCKETS[1]
    elif (
        inv_raw >= MILESTONE_BUCKETS[0]
        and MILESTONE_BUCKETS[0] not in fired
        and not has_notes
        and not has_runs
    ):
        bucket = MILESTONE_BUCKETS[0]

    if bucket is None:
        return {}

    for b in MILESTONE_BUCKETS:
        if b <= bucket:
            fired.add(b)
    _save_fired_buckets(state_path, conv_id, fired)

    extra = (
        " Detected root `progress.md`; move milestone summaries into `lemmata/notes/` so the live Knowledge Map updates."
        if has_root_progress and not has_notes
        else ""
    )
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
