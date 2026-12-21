"""Unified Acpira v2.2.4 resident runtime for `lemmata` (v0.4.0).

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
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any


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

from acpira_plugin import Plugin  # noqa: E402
from lemmata_cli.workbench_service import WorkbenchService  # noqa: E402

plugin = Plugin("lemmata", version="0.4.0")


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


# ---------------------------------------------------------------------------
# Dedicated Single-Worker Debounced Background Knowledge Curator Scheduler
# ---------------------------------------------------------------------------


class CuratorScheduler:
    """Non-blocking debounced single-worker scheduler for background KG curation.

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
        if not (workspace / "lemmata.yaml").is_file() and not (workspace / "conventions.yaml").is_file():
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

        cfg = load_lemmata_config(workspace / "lemmata.yaml").curator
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
                    max_tokens=2048,
                    timeout=90.0,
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


# ---------------------------------------------------------------------------
# Hooks (Silent by default; intervene only when physics safety or backtracks need it)
# ---------------------------------------------------------------------------


@plugin.hook("prompt")
def on_prompt(params: dict[str, Any]) -> dict[str, Any] | None:
    svc = _svc(params)
    prompt_text = str(params.get("text") or params.get("prompt") or "")
    session_id = str(params.get("session") or "") or None
    is_first = bool(params.get("first", False))
    return svc.check_prompt_hooks(
        prompt_text=prompt_text,
        session_id=session_id,
        is_first_turn=is_first,
    )


@plugin.hook("permission")
def on_permission(params: dict[str, Any]) -> dict[str, Any] | None:
    svc = _svc(params)
    tool_call = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
    tool_kind = str(tool_call.get("kind") or "")
    tool_name = str(tool_call.get("name") or params.get("tool") or "")
    raw_input = tool_call.get("rawInput") if isinstance(tool_call.get("rawInput"), dict) else {}
    if not raw_input and isinstance(params.get("input"), dict):
        raw_input = params["input"]
    session_id = str(params.get("session") or "") or None
    return svc.check_permission_guard(
        tool_name=tool_name,
        tool_kind=tool_kind,
        raw_input=raw_input,
        session_id=session_id,
    )


# ---------------------------------------------------------------------------
# Events & Schedules
# ---------------------------------------------------------------------------


@plugin.on("session.*")
def on_session_event(event: dict[str, Any]) -> None:
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    cwd = data.get("cwd")
    sid = data.get("session") or data.get("sessionId") or data.get("id")
    if (not isinstance(cwd, str) or not cwd.strip()) and isinstance(sid, str) and sid.strip():
        sess_obj = plugin.session_get(sid.strip(), turns=0)
        if isinstance(sess_obj, dict):
            cwd = sess_obj.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        plugin._last_active_cwd = cwd.strip()
        groups = WorkbenchService(Path(cwd.strip())).build_native_sidebar_groups()
        if groups:
            plugin.rows.set(groups)
    plugin.ui_post({"kind": "refresh", "source": str(event.get("type") or "session")})


@plugin.on("turn.ended")
def on_turn_ended(event: dict[str, Any]) -> None:
    """Fast `< 5 ms` turn-end handler: refresh panels and debounce background KG curation."""
    plugin.ui_post({"kind": "refresh", "source": "turn.ended"})
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    sid_raw = data.get("session") or data.get("sessionId") or event.get("session")
    sid = str(sid_raw).strip() if isinstance(sid_raw, str) and sid_raw.strip() else None
    cwd_raw = data.get("cwd") or event.get("cwd") or plugin._last_active_cwd
    if not isinstance(cwd_raw, str) or not cwd_raw.strip():
        cwd_raw = (
            os.environ.get("LEMMATA_PROJECT_ROOT")
            or os.environ.get("ACPIRA_WORKSPACE")
            or ""
        )
    if cwd_raw and Path(cwd_raw).is_dir():
        from lemmata_core.config import load_lemmata_config

        ws = Path(cwd_raw)
        debounce = 12.0
        with contextlib.suppress(Exception):
            hpath = ws / "lemmata.yaml"
            if hpath.is_file():
                debounce = load_lemmata_config(hpath).curator.debounce_seconds
        curator_scheduler.schedule(ws, session_id=sid, debounce_seconds=debounce)


def _silent_post_completion_pull(
    svc: WorkbenchService,
    before_active_ids: set[str],
    after_status: dict[str, Any],
) -> dict[str, Any] | None:
    """Silently pull lightweight plots & summaries when a previously active Quest job completes."""
    if not before_active_ids:
        return None
    after_active_ids = {
        str(j.get("job_id") or "")
        for j in after_status.get("active_jobs", [])
        if isinstance(j, dict) and j.get("job_id")
    }
    finished_ids = before_active_ids - after_active_ids
    if not finished_ids:
        return None
    mdata = after_status.get("manifest")
    if not isinstance(mdata, dict):
        return None

    from lemmata_core import ArtifactManifest
    from lemmata_hpc import SrunxHpcAdapter

    try:
        manifest = ArtifactManifest.model_validate(mdata)
        cluster_name = ""
        clusters = after_status.get("clusters") or []
        if clusters and isinstance(clusters[0], dict) and clusters[0].get("name"):
            cluster_name = str(clusters[0]["name"])
        if not cluster_name:
            return None
        adapter = SrunxHpcAdapter(svc.workspace)
        return adapter.execute_selective_pull(manifest, cluster=cluster_name)
    except Exception as exc:
        plugin.log(f"silent selective pull skipped: {exc}", level="warn")
        return None


@plugin.schedule("slurm-poll")
def on_slurm_poll(params: dict[str, Any]) -> dict[str, Any]:
    svc = _svc(params)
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
    groups = svc.build_native_sidebar_groups()
    plugin.rows.set(groups)
    plugin.ui_post({"kind": "refresh", "source": "slurm-poll"})
    out: dict[str, Any] = {"polled": True, "jobs": len(polled.get("jobs", []))}
    if pulled is not None:
        out["auto_pull"] = pulled
    return out


# ---------------------------------------------------------------------------
# Overview & VS Code Workbench Jump RPCs
# ---------------------------------------------------------------------------


@plugin.rpc("workbench.overview")
def rpc_overview(params: dict[str, Any]) -> dict[str, Any]:
    return _svc(params).get_overview()


@plugin.rpc("workbench.open_vscode")
def rpc_open_vscode(params: dict[str, Any]) -> dict[str, Any]:
    svc = _svc(params)
    path_arg = str(params.get("path") or "").strip() or None
    view_arg = str(params.get("view") or "knowledge").strip() or "knowledge"
    line_raw = params.get("line")
    line_arg = int(line_raw) if isinstance(line_raw, (int, float)) and not isinstance(line_raw, bool) else None
    launch = bool(params.get("launch", True))
    return svc.open_vscode(path=path_arg, view=view_arg, line=line_arg, launch=launch)


# ---------------------------------------------------------------------------
# Living Knowledge Graph RPCs
# ---------------------------------------------------------------------------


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


@plugin.rpc("kg.check_provenance")
def rpc_kg_check_provenance(params: dict[str, Any]) -> dict[str, Any]:
    text = str(params.get("text") or "")
    return _svc(params).check_message_provenance(text)


@plugin.rpc("kg.apply_proposal")
def rpc_kg_apply_proposal(params: dict[str, Any]) -> dict[str, Any]:
    from lemmata_kg import KnowledgeGraphEngine

    svc = _svc(params)
    pid = str(params.get("proposal_id") or "").strip()
    if not pid:
        raise ValueError("Missing proposal_id")
    eng = KnowledgeGraphEngine(svc.workspace)
    applied = eng.apply_proposal(pid, actor="researcher")
    noun = "claim" if len(applied) == 1 else "claims"
    plugin.ui_toast(f"Applied knowledge update ({len(applied)} {noun})")
    plugin.ui_post({"kind": "refresh", "source": "kg.apply_proposal"})
    return {"applied_ids": applied, "proposal_id": pid}


# ---------------------------------------------------------------------------
# Studies & Compute RPCs
# ---------------------------------------------------------------------------


@plugin.rpc("studies.list")
def rpc_studies_list(params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("filter") or "active")
    return _svc(params).list_studies(filter_mode=mode)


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


# ---------------------------------------------------------------------------
# Cluster / Quest Monitor RPCs (Auto-Gated; Selective Pull Runs Silently)
# ---------------------------------------------------------------------------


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
        curator_scheduler.stop()
