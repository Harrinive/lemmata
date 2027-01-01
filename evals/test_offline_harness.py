"""Tier-1 Offline CI-Blocking Backend Agent Harness Evals (H1–H4).

Marked `@pytest.mark.eval_offline`, runs in `< 15 s` at `$0` cost with zero network/SSH calls.
Verifies all deterministic invariants from `docs/canons/HARNESS_CANON.md`:
- H2: Fast 1-RTT SSH stdin submit, `#SBATCH` preservation, safe `$HOME`/`$SCRATCH` expansion
  & injection rejection, `stage_files` without `--delete`, `.lemmata/cluster_jobs.json` upsert,
  and `execute_selective_pull()` breaker/mount/max_file_mb/checksum enforcement.
- H4: High-DPI (`> 300 KiB`) thumbnail caching + workspace-confined `/api/file` serving,
  deterministic `format_physics_key` label humanizer, physics-priority headline ranker,
  word-boundary truncation, per-file `H5Web` deduplication, and `rows/set` (`Quest` + `waiting`).
- H3: `BackgroundKnowledgeCurator` Stage-A zero-token skip, hallucinated artifact stripping,
  receipt-gated `verified` downgrade, visual layout preservation, `semantic_sha256` human-edit
  drift -> Knowledge PR protection, and non-blocking debounced `CuratorScheduler` (`< 50 ms`).
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from lemmata_cli.view_server import create_view_server
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactManifest,
    ClusterJobSpec,
    ConventionLock,
    EpistemicStatus,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    save_conventions,
)
from lemmata_hpc import AuthCircuitBreaker, CommandResult, SrunxHpcAdapter, UnsafePullTargetError
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore

from evals.fixtures import (
    MIN_HIGH_DPI_BYTES,
    build_fluxonium_adversarial_fixture,
    generate_high_dpi_plot,
)

pytestmark = pytest.mark.eval_offline

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_sample_sbatch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        """#!/bin/bash
#SBATCH --job-name=flux_sweep
#SBATCH --account=p00000
#SBATCH --partition=normal
#SBATCH --nodes=2
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=08:00:00

set -euo pipefail
python3 solvers/fluxonium_sweep.py
""",
        encoding="utf-8",
    )
    return path


def _make_high_dpi_png(path: Path) -> Path:
    x = np.linspace(0.0, 1.0, 120)
    y = np.linspace(0.0, 1.0, 90)
    xm, ym = np.meshgrid(x, y)
    z = np.sin(6.0 * xm) * np.cos(4.0 * ym)
    return generate_high_dpi_plot(
        path,
        title="Offline Eval High-DPI Plot",
        xlabel="Phi_ext / Phi_0",
        ylabel="f01 (GHz)",
        cbar_label="Weight",
        z_grid=z,
        x_extent=(0.0, 1.0),
        y_extent=(0.0, 1.0),
        curves=[(x, 0.5 + 0.3 * np.cos(np.pi * x), "f01", "#f97316", (249, 115, 22))],
    )


def _extract_bracketed_token(remote_cmd: str) -> tuple[str, str]:
    """Extract UUID-bracketed BEGIN/END markers if present in a remote SSH command."""
    m_b = re.search(r"(__LEMMATA_SBATCH_BEGIN_[0-9a-f]+__)", remote_cmd)
    m_e = re.search(r"(__LEMMATA_SBATCH_END_[0-9a-f]+__)", remote_cmd)
    if m_b and m_e:
        return m_b.group(1), m_e.group(1)
    return "", ""


# ---------------------------------------------------------------------------
# H2: Fast 1-RTT SSH Stdin Submit, #SBATCH Preservation, Injection Guard & Pull
# ---------------------------------------------------------------------------


def test_h2_fast_1rtt_ssh_stdin_submit_and_sbatch_preservation(tmp_path: Path) -> None:
    """Verify 1-RTT SSH stdin submit preserves `#SBATCH` headers & upserts `.lemmata/cluster_jobs.json`."""
    script_path = _make_sample_sbatch(tmp_path / "jobs" / "flux_sweep.sbatch")
    calls: list[dict[str, Any]] = []

    def mock_runner(argv: Any, timeout: int = 30, *, stdin_text: str | None = None) -> CommandResult:
        cmd_list = list(argv)
        calls.append({"argv": cmd_list, "timeout": timeout, "stdin_text": stdin_text})
        remote_cmd = cmd_list[-1] if cmd_list else ""
        begin_m, end_m = _extract_bracketed_token(remote_cmd)
        if begin_m and end_m:
            out = f"{begin_m}\nSubmitted batch job 7712045\n{end_m}:0\n"
        else:
            out = "Submitted batch job 7712045\n"
        return CommandResult(returncode=0, stdout=out, stderr="")

    adapter = SrunxHpcAdapter(tmp_path, runner=mock_runner)
    spec = ClusterJobSpec(
        cluster="quest",
        name="flux_sweep",
        script_path=str(script_path),
        work_dir="$SCRATCH/fluxonium_jobs",
    )
    status = adapter.submit(spec)

    assert status.job_id == "7712045"
    assert status.state.value == "pending"
    assert len(calls) == 1, f"Expected 1-RTT SSH submit, saw {len(calls)} subprocess calls"

    call = calls[0]
    remote_cmd = call["argv"][-1]
    assert call["stdin_text"] is not None and "#SBATCH --mem=32G" in call["stdin_text"]
    assert str(script_path) not in remote_cmd, "Local Mac script path must NOT be passed to remote sbatch"
    assert "mkdir -p" in remote_cmd and "sbatch" in remote_cmd

    # Must NOT clobber script's #SBATCH directives with Pydantic defaults!
    for forbidden_default in ("--mem=4G", "--time=01:00:00", "--cpus-per-task=1", "--nodes=1", "--ntasks=1"):
        assert forbidden_default not in remote_cmd, (
            f"Default flag {forbidden_default} clobbered #SBATCH directive in: {remote_cmd}"
        )

    # Allowlisted $SCRATCH must expand cleanly (never locked inside single quotes '$SCRATCH/...')
    assert "'$SCRATCH" not in remote_cmd

    # Immediate visibility in `.lemmata/cluster_jobs.json` and `.lemmata/cluster_leases.json`
    jobs_file = tmp_path / ".lemmata" / "cluster_jobs.json"
    assert jobs_file.is_file(), "submit() must upsert pending job into .lemmata/cluster_jobs.json"
    jobs_data = json.loads(jobs_file.read_text(encoding="utf-8"))
    job_entries = jobs_data if isinstance(jobs_data, list) else jobs_data.get("jobs", [])
    assert any(str(j.get("job_id")) == "7712045" and str(j.get("state")).lower() == "pending" for j in job_entries)

    # Explicit override (in spec.model_fields_set) MUST emit the override flag
    calls.clear()
    override_spec = ClusterJobSpec(
        cluster="quest",
        name="flux_sweep",
        script_path=str(script_path),
        work_dir="$HOME/fluxonium_jobs",
        mem="64G",
    )
    adapter.submit(override_spec)
    assert "--mem=64G" in calls[0]["argv"][-1]
    assert "'$HOME" not in calls[0]["argv"][-1]


def test_h2_remote_path_injection_rejected_and_stage_files_no_delete(tmp_path: Path) -> None:
    """Verify shell injection in remote paths is rejected and `stage_files` never uses `--delete`."""
    script_path = _make_sample_sbatch(tmp_path / "jobs" / "flux.sbatch")
    solver_file = tmp_path / "solvers" / "run.py"
    solver_file.parent.mkdir(parents=True, exist_ok=True)
    solver_file.write_text("print('ok')\n", encoding="utf-8")

    recorded: list[list[str]] = []

    def mock_runner(argv: Any, timeout: int = 30, *, stdin_text: str | None = None) -> CommandResult:
        cmd = list(argv)
        recorded.append(cmd)
        if cmd and cmd[0] == "rsync":
            return CommandResult(returncode=0, stdout="", stderr="")
        remote_cmd = cmd[-1] if cmd else ""
        begin_m, end_m = _extract_bracketed_token(remote_cmd)
        out = f"{begin_m}\nSubmitted batch job 7712099\n{end_m}:0\n" if begin_m else "Submitted batch job 7712099\n"
        return CommandResult(returncode=0, stdout=out, stderr="")

    adapter = SrunxHpcAdapter(tmp_path, runner=mock_runner)

    # Injection payloads MUST be rejected BEFORE running SSH
    for bad_dir in (
        "$SCRATCH/jobs; rm -rf /",
        "$HOME/$(whoami)/run",
        "$SCRATCH/`id`",
        "$HOME/run | cat /etc/passwd",
        "$SCRATCH/run && echo pwn",
    ):
        bad_spec = ClusterJobSpec(
            cluster="quest",
            name="bad",
            script_path=str(script_path),
            work_dir=bad_dir,
        )
        with pytest.raises((ValueError, RuntimeError)):
            adapter.submit(bad_spec)
    assert len(recorded) == 0, "Injection payload must be rejected before invoking runner"

    # Targeted `stage_files` must use rsync WITHOUT `--delete`
    good_spec = ClusterJobSpec(
        cluster="quest",
        name="staged_job",
        script_path=str(script_path),
        work_dir="$SCRATCH/staged_run",
        stage_files=["solvers/run.py"],
    )
    status = adapter.submit(good_spec)
    assert status.job_id == "7712099"
    rsync_cmds = [c for c in recorded if c and c[0] == "rsync"]
    assert len(rsync_cmds) == 1, f"Expected 1 targeted rsync stage call, saw {rsync_cmds}"
    for tok in rsync_cmds[0]:
        assert not tok.startswith("--delete"), f"Forbidden --delete flag in stage rsync: {rsync_cmds[0]}"
        assert tok != "--remove-source-files"


def test_h2_execute_selective_pull_safety_breaker_mount_and_checksums(tmp_path: Path) -> None:
    """Verify `execute_selective_pull` enforces AuthCircuitBreaker, synced-mount guard, max_file_mb, and checksums."""
    synced_mount = tmp_path / "synced_code"
    synced_mount.mkdir()
    (synced_mount / ".srunx-manifest.json").write_text("{}", encoding="utf-8")

    pull_dest = tmp_path / "pulled_outputs"
    pull_dest.mkdir()
    resident_summary = pull_dest / "local_summary.json"
    resident_summary.write_text('{"note": "existing local result"}\n', encoding="utf-8")
    summary_bytes = b'{"f01_GHz": 0.4873}\n'
    rsync_invocations: list[list[str]] = []

    def mock_runner(argv: Any, timeout: int = 30, *, stdin_text: str | None = None) -> CommandResult:
        cmd = list(argv)
        rsync_invocations.append(cmd)
        receiver = Path(cmd[-1]).resolve()
        assert cmd[0] == "rsync"
        assert receiver.is_dir() and receiver.is_relative_to(tmp_path.resolve())
        assert receiver != pull_dest.resolve() and not receiver.is_relative_to(pull_dest.resolve())
        assert not (pull_dest / "summary.json").exists()
        (receiver / "summary.json").write_bytes(summary_bytes)
        return CommandResult(returncode=0, stdout="summary.json\n", stderr="")

    breaker = AuthCircuitBreaker(tmp_path)
    adapter = SrunxHpcAdapter(
        tmp_path,
        circuit_breaker=breaker,
        runner=mock_runner,
        synced_mounts=[synced_mount],
    )
    assert hasattr(adapter, "execute_selective_pull"), (
        "SrunxHpcAdapter.execute_selective_pull() must be implemented per H2"
    )

    # 1. Synced mount destination MUST be rejected
    bad_manifest = ArtifactManifest(
        job_id="7712045",
        remote_dir="$SCRATCH/flux_run",
        local_target_dir=str(synced_mount / "sub"),
        max_file_mb=15.0,
    )
    with pytest.raises(UnsafePullTargetError):
        adapter.execute_selective_pull(bad_manifest, cluster="quest")
    assert len(rsync_invocations) == 0

    # 2. Clean selective pull records checksums and never emits --delete
    good_manifest = ArtifactManifest(
        job_id="7712045",
        remote_dir="$SCRATCH/flux_run",
        local_target_dir=str(pull_dest),
        max_file_mb=15.0,
    )
    res = adapter.execute_selective_pull(good_manifest, cluster="quest")
    assert res.get("ok") is True
    assert "summary.json" in res.get("checksums", {})
    assert res["checksums"]["summary.json"] == sha256(summary_bytes).hexdigest()
    assert res["pulled_files"] == ["summary.json"]
    assert res["bytes_pulled"] == len(summary_bytes)
    assert (pull_dest / "summary.json").read_bytes() == summary_bytes
    assert resident_summary.name not in res["checksums"]
    assert resident_summary.read_text(encoding="utf-8") == '{"note": "existing local result"}\n'
    assert len(rsync_invocations) >= 1
    rsync_cmd = rsync_invocations[-1]
    assert not Path(rsync_cmd[-1]).exists(), "Temporary receiver must be cleaned after publication"
    assert "--max-size=15360K" in rsync_cmd
    assert not any(t.startswith("--delete") or t == "--remove-source-files" for t in rsync_cmd)

    # 3. Tripped AuthCircuitBreaker MUST block pull
    breaker.record_auth_failure("quest", "Permission denied (publickey,keyboard-interactive)")
    before_blocked = len(rsync_invocations)
    with pytest.raises(RuntimeError):
        adapter.execute_selective_pull(good_manifest, cluster="quest")
    assert len(rsync_invocations) == before_blocked


# ---------------------------------------------------------------------------
# H4: High-DPI Thumbnails, /api/file Serving, Humanizer, Ranker, Dedup, rows/set
# ---------------------------------------------------------------------------


def test_h4_high_dpi_thumbnail_caching_and_api_file_serving(tmp_path: Path) -> None:
    """Verify >300 KiB PNGs never drop to None, cache in `.lemmata/thumbs/`, and serve via `/api/file`."""
    fig_path = _make_high_dpi_png(tmp_path / "figs" / "big_spectrum.png")
    orig_bytes = fig_path.stat().st_size
    assert orig_bytes > MIN_HIGH_DPI_BYTES

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-hidpi-01",
            name="fluxonium_hidpi",
            status=RunStatus.SUCCESS,
            scientific_intent="High-DPI fluxonium spectrum plot survival test",
            logic_hash="hidpi-logic-1",
            parameters=ParameterSplit(physical={"Phi_ext": 0.5}, numerical={"N_cut": 80}),
            observables={"f01_GHz": 0.4873},
            overall_health=HealthStatus.PASS,
            figures=["figs/big_spectrum.png"],
        )
    )

    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies()["studies"]
    assert len(studies) == 1
    thumb = studies[0].get("thumbnail_data_uri")
    assert isinstance(thumb, str) and thumb.startswith("data:image/"), (
        "High-DPI (>300 KiB) PNG was silently dropped to None instead of downscaled/cached!"
    )
    thumbs_dir = tmp_path / ".lemmata" / "thumbs"
    assert thumbs_dir.is_dir() and any(thumbs_dir.iterdir()), (
        "Expected downscaled thumbnail cached under .lemmata/thumbs/"
    )

    # Verify view_server `/api/file` serves exact full-DPI bytes and blocks path traversal
    outside_secret = tmp_path.parent / f"secret-{tmp_path.name}.txt"
    outside_secret.write_text("TOP_SECRET", encoding="utf-8")
    srv = create_view_server(tmp_path, host="127.0.0.1", port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{port}/api/file?path={urllib.parse.quote('figs/big_spectrum.png')}"
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            body = resp.read()
            assert len(body) == orig_bytes
            assert resp.headers.get("X-Content-Type-Options", "").lower() == "nosniff"

        # Path traversal MUST be rejected (403/400/404, never 200)
        for bad_path in (f"../{outside_secret.name}", "/etc/passwd", "../../etc/hosts"):
            bad_url = f"http://127.0.0.1:{port}/api/file?path={urllib.parse.quote(bad_path)}"
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(bad_url, timeout=5)
            assert exc_info.value.code in (400, 403, 404)
    finally:
        srv.shutdown()
        srv.server_close()
        outside_secret.unlink(missing_ok=True)


def test_h4_label_humanizer_headline_ranker_truncation_h5_dedup_and_rows_set(tmp_path: Path) -> None:
    """Verify format_physics_key, priority ranker, word-boundary truncation, H5Web dedup, and Quest rows/set."""
    import lemmata_cli.workbench_service as ws_mod

    assert hasattr(ws_mod, "format_physics_key"), (
        "format_physics_key() must be implemented in lemmata_cli.workbench_service"
    )
    format_physics_key = ws_mod.format_physics_key

    # 1. Label humanizer precedence: explicit > conventions > deterministic fallback (zero raw snake_case)
    conv_labels = {"Phi_ext": r"$\Phi_{\text{ext}} / \Phi_0$"}
    explicit = {"custom_gap": r"$\Delta_{\text{gap}}$ (GHz)"}
    assert format_physics_key("custom_gap", explicit, conv_labels) == r"$\Delta_{\text{gap}}$ (GHz)"
    assert format_physics_key("Phi_ext", explicit, conv_labels) == r"$\Phi_{\text{ext}} / \Phi_0$"

    f01_lbl = format_physics_key("f01_GHz", {}, {})
    assert "f01_GHz" not in f01_lbl and "GHz" in f01_lbl and ("f_{01}" in f01_lbl or "f01" in f01_lbl)
    n01_lbl = format_physics_key("abs_n_01_half", {}, {})
    assert "abs_n_01_half" not in n01_lbl and ("\\hat{n}" in n01_lbl or "n" in n01_lbl)
    ncut_lbl = format_physics_key("num.N_cut_ladder", {}, {})
    assert "num." not in ncut_lbl and "N_cut_ladder" not in ncut_lbl

    # 2. Exercise full adversarial fluxonium fixture against WorkbenchService
    build_fluxonium_adversarial_fixture(tmp_path, idle_cluster=False)
    svc = WorkbenchService(tmp_path)
    studies = svc.list_studies()["studies"]
    single = next(s for s in studies if s["run_count"] == 1)

    # Headline pill fields (`headline_observable*`) were retired from StudySummary
    assert "headline_observable" not in single
    assert "headline_observable_label" not in single

    # Word-boundary title truncation (never slicing mid-word without ellipsis)
    title = str(single["title"])
    full_intent = str(single["scientific_intent"])
    stem = title.rstrip("….").rstrip()
    if full_intent.startswith(stem) and len(title) < len(full_intent):
        assert title.endswith("…") or title.endswith("..."), f"Truncated title missing ellipsis: {title!r}"
        if len(stem) < len(full_intent):
            assert full_intent[len(stem)] in (" ", ",", ".", ";", ":", ")", "-"), (
                f"Mid-word truncation detected: {title!r}"
            )
    truncated_intent = ws_mod.truncate_word_boundary(full_intent, max_chars=72)
    if len(truncated_intent) < len(full_intent):
        assert truncated_intent.endswith("…")
        t_stem = truncated_intent.rstrip("…").rstrip()
        assert full_intent[len(t_stem)] in (" ", ",", ".", ";", ":", ")", "-")

    # Per-file H5Web deduplication (3 datasets in outputs/fluxonium.h5 -> 1 unique file entry!)
    detail = svc.get_study_detail(single["study_id"])
    assert detail is not None
    h5_files = detail.get("hdf5_files") or detail.get("h5web_targets") or []
    flux_entries = [h for h in h5_files if "fluxonium.h5" in str(h.get("path") or h.get("file") or "")]
    assert len(flux_entries) == 1, f"Expected 1 deduplicated H5Web entry for fluxonium.h5, got {len(flux_entries)}: {flux_entries}"

    # Native Acpira sidebar `rows/set`: `Quest` (never `Quest (quest)`) + `waiting` (never `queued`)
    groups = svc.build_native_sidebar_groups()
    assert len(groups) == 1 and len(groups[0]["rows"]) == 1
    row = groups[0]["rows"][0]
    assert row["title"] == "Quest", f"Expected tidy 'Quest' label, got {row['title']!r}"
    assert row["state"] == "waiting", f"Expected Acpira 'waiting' state, got {row['state']!r}"

    # Idle Quest workspace MUST produce zero sidebar rows
    (tmp_path / ".lemmata" / "cluster_jobs.json").write_text('{"jobs": []}\n', encoding="utf-8")
    assert svc.build_native_sidebar_groups() == []


def test_h1_log_study_run_auto_discovers_figures_and_persists_labels(tmp_path: Path) -> None:
    """Verify `log_study_run` auto-discovers literal `savefig(...)` targets and persists display labels."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    fig_rel = "figs/auto_discovered_spectrum.png"
    _make_high_dpi_png(tmp_path / fig_rel)
    solver = tmp_path / "solvers" / "plot_flux.py"
    solver.parent.mkdir(parents=True, exist_ok=True)
    solver.write_text(
        f'import matplotlib.pyplot as plt\nplt.savefig("{fig_rel}", dpi=180)\n',
        encoding="utf-8",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)
    log_fn = mcp_srv._tool_manager._tools["log_study_run"].fn  # type: ignore[attr-defined]
    sig = inspect.signature(log_fn)

    kwargs: dict[str, Any] = {
        "name": "fluxonium_auto_fig",
        "scientific_intent": "Verify savefig discovery on log_study_run",
        "physical_params": {"Phi_ext": 0.5, "E_C_GHz": 1.0},
        "numerical_params": {"N_cut": 80},
        "observables": {"abs_n_01_half": 0.0412, "f01_GHz": 0.4873},
        "source_files": ["solvers/plot_flux.py"],
        "workspace": str(tmp_path),
    }
    if "primary_observable" in sig.parameters:
        kwargs["primary_observable"] = "f01_GHz"
    if "observable_labels" in sig.parameters:
        kwargs["observable_labels"] = {"f01_GHz": r"$f_{01}$ (GHz)"}
    if "parameter_labels" in sig.parameters:
        kwargs["parameter_labels"] = {"Phi_ext": r"$\Phi_{\text{ext}} / \Phi_0$"}

    saved = log_fn(**kwargs)
    discovered = saved.get("figures") or []
    assert any("auto_discovered_spectrum.png" in str(f) for f in discovered), (
        f"log_study_run failed to auto-discover savefig PNG figure; got figures={discovered!r}"
    )
    if "primary_observable" in sig.parameters:
        assert saved.get("primary_observable") == "f01_GHz"
        assert saved.get("observable_labels", {}).get("f01_GHz") == r"$f_{01}$ (GHz)"


# ---------------------------------------------------------------------------
# H3: BackgroundKnowledgeCurator & Non-Blocking CuratorScheduler
# ---------------------------------------------------------------------------


def _import_curator_module() -> Any:
    try:
        return importlib.import_module("lemmata_kg.curator")
    except ModuleNotFoundError as exc:
        pytest.fail(f"lemmata_kg.curator not yet available (expected from curator-worker): {exc}")


def _resolve_curator_scheduler() -> Any:
    """Locate `CuratorScheduler` from `lemmata_kg.curator` or `plugins/lemmata/runtime.py`."""
    try:
        mod = importlib.import_module("lemmata_kg.curator")
        if hasattr(mod, "CuratorScheduler"):
            return mod.CuratorScheduler
    except ModuleNotFoundError:
        pass

    runtime_path = REPO_ROOT / "plugins" / "lemmata" / "runtime.py"
    if runtime_path.is_file():
        spec = importlib.util.spec_from_file_location("_lemmata_runtime_eval", runtime_path)
        if spec and spec.loader:
            rt_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rt_mod)
            if hasattr(rt_mod, "CuratorScheduler"):
                return rt_mod.CuratorScheduler
    pytest.fail("CuratorScheduler not found in lemmata_kg.curator or plugins/lemmata/runtime.py")


def test_h3_curator_stage_a_skip_grounding_receipt_gate_layout_and_human_edit_pr(tmp_path: Path) -> None:
    """Verify Stage-A zero-token skip, hallucinated path stripping, receipt-gated verified, layout & PR protection."""
    curator_mod = _import_curator_module()
    BackgroundKnowledgeCurator = curator_mod.BackgroundKnowledgeCurator

    save_conventions(ConventionLock(), tmp_path / "lemmata" / "conventions.yaml")

    backend_calls: list[str] = []
    next_delta_payload: dict[str, Any] = {}

    def fake_acpira_generate(system_prompt: str, user_prompt: str, model: str | None = None) -> str:
        backend_calls.append(user_prompt)
        return json.dumps(next_delta_payload)

    curator = BackgroundKnowledgeCurator(tmp_path, acpira_generate=fake_acpira_generate)

    def _call_curate(turns: list[dict[str, str]]) -> Any:
        fn = getattr(curator, "curate", None) or getattr(curator, "run", None)
        assert callable(fn), "BackgroundKnowledgeCurator must expose curate() or run()"
        return fn(session_turns=turns)

    # 1. Stage-A zero-token skip on chitchat / unchanged workspace
    report_skip = _call_curate([{"role": "assistant", "text": "Sure, happy to help!"}])
    assert report_skip.skipped is True
    assert len(backend_calls) == 0, "Stage-A chitchat skip must make 0 LLM backend calls"

    # 2. Stage-B grounding: strip hallucinated file + downgrade unverified 'verified' -> 'proposed'
    (tmp_path / "figs").mkdir(parents=True, exist_ok=True)
    real_fig = tmp_path / "figs" / "real_plot.png"
    real_fig.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    next_delta_payload = {
        "new_claims": [
            {
                "id": "C-CUR-01",
                "kind": "numeric",
                "title": "Sweet-spot transition $f_{01} = 0.487\\,\\text{GHz}$",
                "statement": "Harmonic basis sweep at $N_{\\text{cut}} = 80$ yields $f_{01} = 0.487\\,\\text{GHz}$.",
                "status": "verified",
                "artifacts": [
                    {"file": "figs/real_plot.png"},
                    {"file": "figs/hallucinated_missing.png"},
                ],
                "cluster": "Spectrum",
            }
        ],
        "update_claims": [],
        "new_edges": [],
        "staleness_notes": [],
        "skip_reason": "",
    }
    substantive_turns = [
        {
            "role": "assistant",
            "text": (
                "Computed heavy fluxonium spectrum for $E_C = 1.0\\,\\text{GHz}, E_J = 4.0\\,\\text{GHz}, "
                "E_L = 0.5\\,\\text{GHz}$ at $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$, yielding $f_{01} = 0.487\\,\\text{GHz}$ "
                "and saving `figs/real_plot.png` after convergence checks."
            ),
        }
    ]
    rep1 = _call_curate(substantive_turns)
    assert rep1.skipped is False
    assert rep1.stripped_artifacts >= 1, "Hallucinated non-existent artifact path must be stripped"
    assert "C-CUR-01" in rep1.created_claims

    kg = KnowledgeGraphEngine(tmp_path)
    loaded = kg.store.read_claim("C-CUR-01")
    assert loaded is not None
    node1, _ = loaded
    assert node1.status == EpistemicStatus.DRAFT, (
        "Claim marked 'verified' without passing VerificationReceipt must be downgraded to PROPOSED"
    )
    art_files = [a.file for a in node1.artifacts if a.file]
    assert "figs/real_plot.png" in art_files and "figs/hallucinated_missing.png" not in art_files

    # 3. Visual layout preservation across curator in-place update on unmodified curator-owned PROPOSED claim
    kg.update_visual_layout(
        "C-CUR-01",
        layout_x=320.0,
        layout_y=180.0,
        cluster="Spectrum",
        color="#10b981",
        pinned_layout=True,
    )
    next_delta_payload = {
        "new_claims": [],
        "update_claims": [
            {
                "id": "C-CUR-01",
                "title": "Sweet-spot transition $f_{01} = 0.4873\\,\\text{GHz}$",
                "statement": "Refined harmonic sweep gives $f_{01} = 0.4873\\,\\text{GHz}$ at $N_{\\text{cut}} = 80$.",
                "status": "proposed",
            }
        ],
        "new_edges": [],
        "staleness_notes": [],
        "skip_reason": "",
    }
    rep2 = _call_curate(
        [
            {
                "role": "assistant",
                "text": (
                    "Refined the half-flux calculation to $N_{\\text{cut}} = 90$ giving $f_{01} = 0.4873\\,\\text{GHz}$ "
                    "with residual truncation shift below $15\\,\\text{Hz}$ in `figs/real_plot.png`."
                ),
            }
        ]
    )
    assert "C-CUR-01" in rep2.updated_claims
    loaded2 = kg.store.read_claim("C-CUR-01")
    assert loaded2 is not None
    node2, _ = loaded2
    assert node2.layout_x == 320.0 and node2.layout_y == 180.0 and node2.pinned_layout is True

    # 4. Sacred Human-Edit Drift -> Knowledge PR Protection (NEVER clobber human edit!)
    claim_md_path = tmp_path / "lemmata" / "claims" / "C-CUR-01.md"
    raw_md = claim_md_path.read_text(encoding="utf-8")
    human_edit_note = "\nHuman researcher note: validated experimentally on cooldown #4.\n"
    claim_md_path.write_text(raw_md + human_edit_note, encoding="utf-8")

    next_delta_payload = {
        "new_claims": [],
        "update_claims": [
            {
                "id": "C-CUR-01",
                "title": "Curator attempted overwrite",
                "statement": "Curator must NOT clobber the researcher's direct VS Code edit.",
                "status": "proposed",
            }
        ],
        "new_edges": [],
        "staleness_notes": [],
        "skip_reason": "",
    }
    rep3 = _call_curate(
        [
            {
                "role": "assistant",
                "text": (
                    "Another sweep with $E_J = 4.2\\,\\text{GHz}$ shifted $f_{01}$ to $0.451\\,\\text{GHz}$ "
                    "across $\\Phi_{\\text{ext}} \\in [0, 0.5]$."
                ),
            }
        ]
    )
    assert len(rep3.proposals_created) >= 1, (
        "Curator must emit a reviewable Knowledge PR when semantic_sha256 drifted from human edit"
    )
    assert "C-CUR-01" not in rep3.updated_claims
    surviving_text = claim_md_path.read_text(encoding="utf-8")
    assert "validated experimentally on cooldown #4" in surviving_text, (
        "Direct human edit in VS Code was overwritten!"
    )


def test_h3_curator_scheduler_non_blocking_under_50ms_and_debounced(tmp_path: Path) -> None:
    """Verify `CuratorScheduler` returns `< 50 ms` on `turn.ended` bursts and coalesces work."""
    CuratorScheduler = _resolve_curator_scheduler()

    executed = threading.Event()
    call_count = 0

    def slow_run(*args: Any, **kwargs: Any) -> None:
        nonlocal call_count
        time.sleep(0.12)
        call_count += 1
        executed.set()

    # Construct cleanly according to scheduler's signature
    sig = inspect.signature(CuratorScheduler.__init__)
    params = sig.parameters
    init_kwargs: dict[str, Any] = {}
    if "debounce_seconds" in params:
        init_kwargs["debounce_seconds"] = 0.08
    if "callback" in params:
        init_kwargs["callback"] = slow_run
    elif "run_fn" in params:
        init_kwargs["run_fn"] = slow_run
    elif "curator_fn" in params:
        init_kwargs["curator_fn"] = slow_run

    scheduler = CuratorScheduler(**init_kwargs)
    schedule_method = (
        getattr(scheduler, "schedule", None)
        or getattr(scheduler, "enqueue", None)
        or getattr(scheduler, "notify", None)
        or getattr(scheduler, "trigger", None)
    )
    assert schedule_method is not None, "CuratorScheduler must expose schedule/enqueue/notify/trigger"

    # Fire a burst of 5 rapid turn.ended notifications and enforce strict < 50 ms latency
    t0 = time.perf_counter()
    for i in range(5):
        msig = inspect.signature(schedule_method)
        if len(msig.parameters) == 0:
            schedule_method()
        elif "workspace" in msig.parameters:
            schedule_method(workspace=tmp_path)
        elif "cwd" in msig.parameters:
            schedule_method(cwd=str(tmp_path))
        else:
            schedule_method(str(tmp_path))
        assert (time.perf_counter() - t0) < 0.05, f"turn.ended trigger #{i} exceeded 50 ms SLA"
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 50.0, f"5 rapid turn.ended triggers took {elapsed_ms:.1f} ms (>= 50 ms)"

    try:
        if init_kwargs and ("callback" in init_kwargs or "run_fn" in init_kwargs or "curator_fn" in init_kwargs):
            assert executed.wait(timeout=2.0), "Debounced background curator worker did not fire"
            time.sleep(0.15)
            assert call_count == 1, f"Expected 5-event burst to debounce into 1 run, got {call_count}"
    finally:
        stop_fn = getattr(scheduler, "stop", None) or getattr(scheduler, "shutdown", None) or getattr(scheduler, "close", None)
        if callable(stop_fn):
            stop_fn()


def test_h5_closed_loop_prompts_stay_within_budget_and_preserve_zero_plumbing() -> None:
    """Verify role-scoped prompt guidance stays readable, bounded, and preserves zero-plumbing voice."""
    skill_text = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    ctx_text = (REPO_ROOT / "plugins" / "lemmata" / "prompts" / "physics_context.md").read_text(
        encoding="utf-8"
    )
    corpus_text = (REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "corpus.md").read_text(
        encoding="utf-8"
    )
    figure_text = (
        REPO_ROOT / "plugins" / "lemmata" / "skills" / "lemmata" / "figure-polish.md"
    ).read_text(encoding="utf-8")
    combined = skill_text + "\n" + ctx_text
    assert len(combined) <= 5_200, f"Combined Researcher + skill size grew too large: {len(combined)} chars"
    for required_phrase in (
        "query_knowledge",
        "context packets",
        "expected_event_seq",
        "BACKTRACKS.md",
        "lemmata/notes/",
        "record_claims",
        "safe_cleanup",
        "structural_warnings",
        "corpus.md",
        "figure-polish.md",
        "pure physics prose, equations, units, tolerances, and figures",
    ):
        assert required_phrase in combined, f"Missing required prompt guidance: {required_phrase!r}"
    for corpus_phrase in ("`core`", "`supporting`", "`archived`"):
        assert corpus_phrase in corpus_text, f"Missing required corpus guidance: {corpus_phrase!r}"
    assert "--plot-only" in figure_text and "twinx" in figure_text


def test_h1_zero_jargon_allows_tracked_artifact_links_but_blocks_plumbing() -> None:
    from evals.run_live_evals import _check_zero_jargon

    clean_reply = (
        "At 7.25 GHz the static mixing stays below 8.5%. "
        "[Detailed derivation](lemmata/notes/readout.md) and "
        "[operating window](lemmata/claims/WIN-01.md)."
    )
    ok, hits = _check_zero_jargon(clean_reply)
    assert ok is True and hits == []

    leaky_reply = "I updated [state](.lemmata/events.jsonl) via lemmata track and record_claims."
    bad_ok, bad_hits = _check_zero_jargon(leaky_reply)
    assert bad_ok is False
    assert any("lemmata" in h.lower() for h in bad_hits)
    assert ".lemmata/" in bad_hits
