"""Behavioral unit tests for `lemmata track` (`lemmata_runs.track_run`) auto-registration and legacy compatibility."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.mcp_compute import register_compute_tools
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import HealthStatus, ParameterSplit, RunCard, RunStatus
from lemmata_runs import LemmataRunStore
from lemmata_runs import track_run as track_run_mod


class _FakeMCP:
    def __init__(self) -> None:
        self.tools: dict[str, Any] = {}

    def tool(self) -> Any:
        def _dec(fn: Any) -> Any:
            self.tools[fn.__name__] = fn
            return fn

        return _dec


def _resolve_lemmata_cli() -> str:
    for parent in (Path(sys.executable).parent, Path(sys.executable).resolve().parent):
        candidate = parent / "lemmata"
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("lemmata")
    assert found is not None, "lemmata CLI executable not found"
    return found


def _run_track_cli(args: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [_resolve_lemmata_cli(), "track", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


@pytest.mark.unit
def test_optional_run_output_keeps_a_bounded_tail_per_attempt(tmp_path: Path) -> None:
    script = tmp_path / "report.py"
    script.write_text("import sys\nprint('peak = 51.2 MHz')\nprint('debug', file=sys.stderr)\n")
    args = ["run-test", "--study", "Peak", "--", script.name]
    capture = tmp_path / ".lemmata" / "run-stdout"
    original = _run_track_cli(args, cwd=tmp_path)
    assert original.returncode == 0 and not capture.exists()
    capture.mkdir(parents=True)
    repeated = _run_track_cli(args, cwd=tmp_path)
    assert repeated.stdout == original.stdout and repeated.stderr == original.stderr
    script.write_text("print('x' * 300000)\nprint('peak = 52 MHz')\nraise SystemExit(3)\n")
    assert _run_track_cli(args, cwd=tmp_path).returncode == 3
    saved = [json.loads(file.read_text()) for file in capture.glob("*.json")]
    assert len(saved) == 2 and all(item["run_id"] == "run-test" for item in saved)
    success, failure = sorted(saved, key=lambda item: item["exit_code"])
    assert success["stdout"] == "peak = 51.2 MHz\n" and not success["truncated"]
    assert failure["exit_code"] == 3 and failure["truncated"]
    assert len(failure["stdout"]) == 256 * 1024 and failure["stdout"].endswith("peak = 52 MHz\n")


@pytest.mark.unit
def test_track_run_auto_registers_running_card_and_integrates_with_log_study_run(
    tmp_path: Path,
) -> None:
    # Seed a prior study in SQLite so we prove live auto-registration coexists with existing runs
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-prior",
            name="stage0-seed",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"E_J": 10.0}),
            tags=["study:Seed Study"],
        )
    )

    script = tmp_path / "scripts" / "stage1_bare.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    snapshot_file = tmp_path / "mid_run_snapshot.json"
    script.write_text(
        "import json, os\n"
        "from pathlib import Path\n"
        "rid = os.environ['LEMMATA_RUN_ID']\n"
        "lines = [json.loads(l) for l in Path('lemmata/runs.jsonl').read_text().splitlines() if l.strip()]\n"
        "mine = [r for r in lines if r['run_id'] == rid]\n"
        "Path('mid_run_snapshot.json').write_text(json.dumps({'run_id': rid, 'cards': mine}))\n"
        "for i in range(1, 4):\n"
        "    print(f'[{i}/3] Diagonalizing ng point {i}', flush=True)\n",
        encoding="utf-8",
    )

    proc = _run_track_cli(
        [
            "--study",
            "Bare Transmon Spectrum",
            "--claim",
            "C-01",
            "--claim",
            "C-02",
            "--name",
            "stage1-bare",
            "--params",
            '{"E_J": 14.0, "E_C": 0.28}',
            "--",
            "scripts/stage1_bare.py",
        ],
        cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr

    m = re.search(r"^LEMMATA_RUN_ID=(run-[0-9a-f]+)$", proc.stdout, re.MULTILINE)
    assert m is not None, f"Missing LEMMATA_RUN_ID in stdout:\n{proc.stdout}"
    run_id = m.group(1)

    # Verify the card was genuinely registered as `running` while the script was executing
    mid = json.loads(snapshot_file.read_text(encoding="utf-8"))
    assert mid["run_id"] == run_id
    assert len(mid["cards"]) == 1
    running_card = mid["cards"][0]
    assert running_card["status"] == "running"
    assert running_card["name"] == "stage1-bare"
    assert running_card["claim_ids"] == ["C-01", "C-02"]
    assert "study:Bare Transmon Spectrum" in running_card["tags"]
    assert "track_run_wrapper" in running_card["tags"]
    assert running_card["parameters"]["physical"] == {"E_J": 14.0, "E_C": 0.28}
    assert running_card["source_files"] == ["scripts/stage1_bare.py"]

    # After exit, progress JSON and RunCard (in both runs.jsonl and SQLite) reflect completion
    prog = json.loads((tmp_path / ".lemmata" / "progress" / f"{run_id}.json").read_text(encoding="utf-8"))
    assert prog["state"] == "completed"
    assert prog["completed"] == 3
    assert prog["total"] == 3
    assert prog["pct"] == 100.0
    assert prog["exit_code"] == 0

    card_after = store.get_run(run_id)
    assert card_after is not None
    assert card_after.status == RunStatus.SUCCESS
    assert card_after.overall_health == HealthStatus.UNVERIFIED
    assert card_after.runtime_seconds is not None and card_after.runtime_seconds >= 0.0
    assert card_after.claim_ids == ["C-01", "C-02"]

    # WorkbenchService sees both the prior study and the auto-registered study cleanly
    svc = WorkbenchService(tmp_path)
    titles = {s["title"] for s in svc.list_studies(include_thumbnails=False)["studies"]}
    assert {"Seed Study", "Bare Transmon Spectrum"} == titles

    # Follow-up log_study_run updates the same run_id in place, inheriting study/claims/params
    mcp = _FakeMCP()
    register_compute_tools(mcp, tmp_path, cluster_configured=False)
    done = mcp.tools["log_study_run"](
        run_id=run_id,
        name="stage1-bare",
        status="success",
        observables={"omega_01_GHz": 5.3037},
        workspace=str(tmp_path),
    )
    assert done["run_id"] == run_id
    assert done["claim_ids"] == ["C-01", "C-02"]
    stored_done = store.get_run(run_id)
    assert stored_done is not None
    assert "study:Bare Transmon Spectrum" in stored_done.tags
    assert "track_run_wrapper" in stored_done.tags
    assert done["parameters"]["physical"] == {"E_J": 14.0, "E_C": 0.28}
    assert done["observables"] == {"omega_01_GHz": 5.3037}
    assert len(svc.list_studies(include_thumbnails=False)["studies"]) == 2


@pytest.mark.unit
def test_track_run_auto_keyword_kv_params_and_failure_status(tmp_path: Path) -> None:
    script = tmp_path / "scripts" / "fail_sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        "import sys\n"
        "print('[1/5] Starting failing point', flush=True)\n"
        "sys.exit(3)\n",
        encoding="utf-8",
    )

    proc = _run_track_cli(
        [
            "auto",
            "--study",
            "Failure Handling",
            "--claim",
            "C-03,C-04",
            "--params",
            "omega_r=7.2,n_g=0.25,mode=floquet",
            "--",
            "scripts/fail_sweep.py",
        ],
        cwd=tmp_path,
    )
    assert proc.returncode == 3

    m = re.search(r"^LEMMATA_RUN_ID=(run-[0-9a-f]+)$", proc.stdout, re.MULTILINE)
    assert m is not None
    run_id = m.group(1)

    card = LemmataRunStore(tmp_path).get_run(run_id)
    assert card is not None
    assert card.status == RunStatus.FAILED
    assert card.overall_health == HealthStatus.FAIL
    assert card.name == "fail_sweep"
    assert card.claim_ids == ["C-03", "C-04"]
    assert card.parameters.physical == {"omega_r": 7.2, "n_g": 0.25, "mode": "floquet"}

    jsonl_records = [
        json.loads(line)
        for line in (tmp_path / "lemmata" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(jsonl_records) == 1
    assert jsonl_records[0]["run_id"] == run_id
    assert jsonl_records[0]["status"] == "failed"


@pytest.mark.unit
def test_track_run_legacy_explicit_run_id_mode_remains_backwards_compatible(tmp_path: Path) -> None:
    script = tmp_path / "scripts" / "legacy.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("print('[2/2] done', flush=True)\n", encoding="utf-8")

    proc = _run_track_cli(["run-legacy-42", "--", "scripts/legacy.py"], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "LEMMATA_RUN_ID=" not in proc.stdout
    assert not (tmp_path / "lemmata" / "runs.jsonl").exists()

    prog = json.loads(
        (tmp_path / ".lemmata" / "progress" / "run-legacy-42.json").read_text(encoding="utf-8")
    )
    assert prog["run_id"] == "run-legacy-42"
    assert prog["state"] == "completed"
    assert prog["pct"] == 100.0
    assert prog["exit_code"] == 0


@pytest.mark.unit
def test_track_run_monotonic_multiphase_progress_and_word_boundary_truncation() -> None:
    """Nested/sequential `[done/total]` counters never jump `pct` backwards and `stage` truncates at word boundaries."""
    mod = track_run_mod

    # 1. Sequential multi-phase script (Trial 4 Stage 3a: 60/68 -> 1/4 -> 2/4 -> 4/4)
    tracker1 = mod._ProgressTracker()
    state1: dict[str, Any] = {"completed": None, "total": None, "pct": None, "stage": ""}
    pcts1: list[float] = []
    for line in (
        "[10/68] Sweeping f_r=4.80 GHz",
        "[60/68] Sweeping f_r=8.20 GHz",
        "[1/4] Convergence ladder N_ch=18",
        "[2/4] Convergence ladder N_ch=24",
        "[4/4] Convergence ladder N_ch=38",
    ):
        parsed = mod.parse_progress_line(line)
        assert parsed is not None
        tracker1.apply(parsed, state1)
        pcts1.append(float(state1["pct"]))
    assert pcts1 == sorted(pcts1)
    assert pcts1[1] == pytest.approx(88.2, abs=0.1)
    assert pcts1[2] > pcts1[1]
    assert state1["completed"] == 4 and state1["total"] == 4

    # 2. Nested outer + inner phases (Trial 4 Stage 3b: [1/4] -> [1/14]..[14/14] -> [2/4] -> [2/17]..[17/17] -> [4/4])
    tracker2 = mod._ProgressTracker()
    state2: dict[str, Any] = {"completed": None, "total": None, "pct": None, "stage": ""}
    pcts2: list[float] = []
    for line in (
        "[1/4] Running fine verification zoom on Window A candidate [7.12, 7.38] GHz (df_r=0.02 GHz)",
        "[1/14] f_r=7.12 GHz",
        "[11/14] f_r=7.32 GHz",
        "[14/14] f_r=7.38 GHz",
        "[2/4] Window B zoom",
        "[2/17] f_r=5.94 GHz",
        "[11/17] f_r=6.12 GHz",
        "[17/17] f_r=6.24 GHz",
        "[3/4] Convergence check",
        "[4/4] Figures saved",
    ):
        parsed = mod.parse_progress_line(line)
        assert parsed is not None
        tracker2.apply(parsed, state2)
        pcts2.append(float(state2["pct"]))
    assert pcts2 == sorted(pcts2)
    assert pcts2[0] == 25.0
    assert 25.0 < pcts2[2] < 50.0
    assert pcts2[4] == 50.0
    assert 50.0 < pcts2[6] < 75.0
    assert pcts2[-1] == 99.0

    # 3. Explicit `[phase 2/4]` syntax works cleanly
    p_phase = mod.parse_progress_line("[phase 2/4] Diagonalizing quantized basis")
    assert p_phase is not None
    assert p_phase["completed"] == 2
    assert p_phase["total"] == 4
    assert p_phase["pct"] == 50.0
    assert p_phase["stage"] == "Diagonalizing quantized basis"

    # 4. Word-boundary stage truncation never chops mid-word at char 80
    long_line = (
        "[1/4] Computing dense Floquet quasienergy map across frequencies and Running fine zoom sweep"
    )
    p_long = mod.parse_progress_line(long_line)
    assert p_long is not None
    stage = p_long["stage"]
    assert len(stage) <= 80
    assert stage.endswith("…")
    assert not stage.endswith(" f…")
    assert "Running" not in stage or stage.endswith("Running…") or "Running fine" in stage


@pytest.mark.unit
def test_track_run_warns_on_settled_or_missing_linked_claims(tmp_path: Path) -> None:
    claims_dir = tmp_path / "lemmata" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    (claims_dir / "A-01.md").write_text(
        "---\nid: A-01\nkind: assumption\nstatus: accepted\ntitle: Baseline model\n---\n\nBody.\n",
        encoding="utf-8",
    )
    (claims_dir / "Q-01.md").write_text(
        "---\nid: Q-01\nkind: question\nstatus: draft\ntitle: Where does onset happen?\n---\n\nOpen question.\n",
        encoding="utf-8",
    )
    (claims_dir / "D-01.md").write_text(
        "---\nid: D-01\nkind: numeric\nstatus: draft\ntitle: Sweep draft\n---\n\nBody.\n",
        encoding="utf-8",
    )
    (claims_dir / "W-01.md").write_text(
        "---\nid: W-01\nkind: numeric\nstatus: working\ntitle: Legacy working sweep\n---\n\nBody.\n",
        encoding="utf-8",
    )
    script = tmp_path / "scripts" / "sweep.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("print('[1/1] done', flush=True)\n", encoding="utf-8")

    settled_only = _run_track_cli(
        ["--study", "Settled Only", "--claim", "A-01", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert settled_only.returncode == 0
    assert "LEMMATA_RUN_ID=" in settled_only.stdout
    assert "A-01" in settled_only.stderr
    assert "open question" in settled_only.stderr.lower()
    assert "draft" in settled_only.stderr.lower()

    missing_only = _run_track_cli(
        ["--study", "Missing Claim", "--claim", "X-99", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert missing_only.returncode == 0
    assert "X-99" in missing_only.stderr

    question_only = _run_track_cli(
        ["--study", "Question Sweep", "--claim", "Q-01", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert question_only.returncode == 0
    assert question_only.stderr.strip() == ""
    q_run_id = next(
        line.split("=", 1)[1].strip()
        for line in question_only.stdout.splitlines()
        if line.startswith("LEMMATA_RUN_ID=")
    )
    q_card = LemmataRunStore(tmp_path).get_run(q_run_id)
    assert q_card is not None and q_card.claim_ids == ["Q-01"]

    mixed_question = _run_track_cli(
        ["--study", "Mixed Question", "--claim", "A-01", "--claim", "Q-01", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert mixed_question.returncode == 0
    assert "A-01" not in mixed_question.stderr

    draft_only = _run_track_cli(
        ["--study", "Draft Only", "--claim", "D-01", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert draft_only.returncode == 0
    assert draft_only.stderr.strip() == ""

    legacy_working_only = _run_track_cli(
        ["--study", "Legacy Working Only", "--claim", "W-01", "--", "scripts/sweep.py"],
        cwd=tmp_path,
    )
    assert legacy_working_only.returncode == 0
    assert legacy_working_only.stderr.strip() == ""


@pytest.mark.unit
def test_claim_link_warnings_handles_yaml_comments_nested_keys_and_path_boundaries(
    tmp_path: Path,
) -> None:
    claims_dir = tmp_path / "lemmata" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    # Inline YAML comment on settled status + UTF-8 BOM
    (claims_dir / "A-COMMENT.md").write_text(
        "\ufeff---\nid: A-COMMENT\nstatus: accepted # human verified\ntitle: Settled\n---\n",
        encoding="utf-8",
    )
    (claims_dir / "D-NESTED.md").write_text(
        "---\nid: D-NESTED\nregime:\n  status: accepted\nstatus: draft\ntitle: Draft\n---\n",
        encoding="utf-8",
    )
    (claims_dir / "W-NESTED.md").write_text(
        "---\nid: W-NESTED\nregime:\n  status: accepted\nstatus: working\ntitle: Legacy Working\n---\n",
        encoding="utf-8",
    )
    # File in nested subdirectory inside claims/ must not match flat claim lookup
    sub_dir = claims_dir / "sub"
    sub_dir.mkdir()
    (sub_dir / "A-SUB.md").write_text("---\nid: A-SUB\nstatus: accepted\n---\n", encoding="utf-8")

    # Deduplicates repeated claim IDs and parses inline-comment settled status
    dup_warnings = track_run_mod._claim_link_warnings(tmp_path, ["A-COMMENT", " A-COMMENT "])
    assert len(dup_warnings) == 1
    assert "linked claim A-COMMENT is already settled" in dup_warnings[0]

    assert track_run_mod._claim_link_warnings(tmp_path, ["D-NESTED"]) == []
    assert track_run_mod._claim_link_warnings(tmp_path, ["W-NESTED"]) == []

    # Traversal and subdirectory claim IDs are treated as missing
    traversal_warnings = track_run_mod._claim_link_warnings(tmp_path, ["../A-COMMENT", "sub/A-SUB"])
    assert len(traversal_warnings) == 1
    assert "../A-COMMENT" in traversal_warnings[0]
    assert "sub/A-SUB" in traversal_warnings[0]


@pytest.mark.unit
def test_knowledge_graph_hydrates_live_progress_for_running_compute_on_accepted_claim(
    tmp_path: Path,
) -> None:
    claims_dir = tmp_path / "lemmata" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    (claims_dir / "A-01.md").write_text(
        "---\nid: A-01\nkind: assumption\nstatus: accepted\ntitle: Baseline model\n---\n\nBody.\n",
        encoding="utf-8",
    )
    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-live-1",
            name="accepted_sweep",
            status=RunStatus.RUNNING,
            claim_ids=["A-01"],
            tags=["study:Baseline Sweep", "track_run_wrapper"],
        )
    )
    prog_dir = tmp_path / ".lemmata" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "run-live-1.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "run_id": "run-live-1",
                "state": "running",
                "completed": 3,
                "total": 10,
                "pct": 30.0,
                "stage": "Sweeping n_g",
                "elapsed_seconds": 4.2,
                "updated_at": "2099-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    graph = WorkbenchService(tmp_path).get_knowledge_graph()
    work = [w for w in graph["active_work"] if w["id"] == "run:run-live-1"]
    assert len(work) == 1
    assert work[0]["kind"] == "compute"
    assert work[0]["claim_ids"] == ["A-01"]
    assert work[0]["progress"]["pct"] == 30.0
    assert work[0]["progress"]["current"] == 3
    assert work[0]["progress"]["total"] == 10
    assert work[0]["progress"]["stage"] == "Sweeping n_g"


@pytest.mark.unit
def test_track_run_bash_c_hashes_observables_and_banner_cleanup(tmp_path: Path) -> None:
    from lemmata_core import ConventionLock, save_conventions

    save_conventions(ConventionLock(), tmp_path / "lemmata" / "conventions.yaml")
    scripts = tmp_path / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "a.py").write_text(
        '"""Compute primary spectral gap."""\n'
        "print('=== STAGE 1 ===')\n"
        "print('LEMMATA_OBS: {\"gap_ghz\": 1.25, \"converged\": true}')\n",
        encoding="utf-8",
    )
    (scripts / "b.py").write_text("print('done')\n", encoding="utf-8")

    import shlex

    rc = track_run_mod.run_tracked(
        "run-bash-c",
        [
            "bash",
            "-c",
            f"{shlex.quote(sys.executable)} scripts/a.py && {shlex.quote(sys.executable)} scripts/b.py",
        ],
        workspace=tmp_path,
        study="Compound Sweep",
        observables={"manual_note": "ok"},
        trigger_curate=False,
    )
    assert rc == 0
    card = LemmataRunStore(tmp_path).get_run("run-bash-c")
    assert card is not None
    assert card.source_files == ["scripts/a.py", "scripts/b.py"]
    assert "Compute primary spectral gap" in card.scientific_intent
    assert card.logic_hash is not None
    assert card.ast_hash is not None
    assert card.source_hash is not None
    assert card.conventions_sha256 is not None
    assert card.observables["gap_ghz"] == pytest.approx(1.25)
    assert card.observables["converged"] is True
    assert card.observables["manual_note"] == "ok"

    assert track_run_mod._clean_stage("=== STAGE 1 ===") == "STAGE 1"
    assert track_run_mod._clean_stage("=== *** ===") == ""
    assert track_run_mod._clean_stage("* h^3 ===") == "h^3"


@pytest.mark.unit
def test_track_run_sigterm_and_reconcile_stale_running_runs(tmp_path: Path) -> None:
    import os
    import signal

    from lemmata_core import RunProgress
    from lemmata_runs import reconcile_stale_running_runs

    # 1. SIGTERM cancels a tracked run with status='cancelled' (not 'failed')
    sleeper = tmp_path / "sleeper.py"
    sleeper.write_text("import time\nprint('started', flush=True)\ntime.sleep(30)\n", encoding="utf-8")
    proc = subprocess.Popen(
        [
            _resolve_lemmata_cli(),
            "track",
            "run-sigterm",
            "--study",
            "Sigterm Check",
            "--no-curate",
            "--",
            "sleeper.py",
        ],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        saw_started = False
        for _ in range(50):
            line = proc.stdout.readline()
            if "started" in line:
                saw_started = True
                break
        assert saw_started
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)

    store = LemmataRunStore(tmp_path)
    sig_card = store.get_run("run-sigterm")
    assert sig_card is not None
    assert sig_card.status == RunStatus.CANCELLED
    assert sig_card.progress is not None and sig_card.progress.state == "cancelled"

    # 2. reconcile_stale_running_runs cleans dead wrapper PIDs while sparing live and non-wrapper runs
    dead_pid = 999999
    while True:
        try:
            os.kill(dead_pid, 0)
            dead_pid += 1
        except ProcessLookupError:
            break
        except PermissionError:
            dead_pid += 1

    store.log_run(
        RunCard(
            run_id="run-dead-wrap",
            name="dead_wrap",
            status=RunStatus.RUNNING,
            tags=["track_run_wrapper"],
            progress=RunProgress(state="running", pid=dead_pid, elapsed_seconds=12.5),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-live-wrap",
            name="live_wrap",
            status=RunStatus.RUNNING,
            tags=["track_run_wrapper"],
            progress=RunProgress(state="running", pid=os.getpid(), elapsed_seconds=1.0),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-non-wrap",
            name="manual_run",
            status=RunStatus.RUNNING,
            tags=["manual"],
            progress=RunProgress(state="running", pid=dead_pid, elapsed_seconds=3.0),
        )
    )

    reconciled = reconcile_stale_running_runs(tmp_path)
    assert reconciled == ["run-dead-wrap"]
    dead_after = store.get_run("run-dead-wrap")
    live_after = store.get_run("run-live-wrap")
    manual_after = store.get_run("run-non-wrap")
    assert dead_after is not None and dead_after.status == RunStatus.CANCELLED
    assert dead_after.runtime_seconds == pytest.approx(12.5)
    assert live_after is not None and live_after.status == RunStatus.RUNNING
    assert manual_after is not None and manual_after.status == RunStatus.RUNNING


@pytest.mark.unit
def test_track_run_shell_parsing_big_int_sidecar_reconcile_and_process_group(
    tmp_path: Path,
) -> None:
    import os
    import shlex
    import signal

    from lemmata_core import RunProgress
    from lemmata_runs import reconcile_stale_running_runs

    # 1. Shell option and metacharacter parsing for bash -c
    scripts = tmp_path / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "a.py").write_text("print('a')\n", encoding="utf-8")
    (scripts / "b.py").write_text("print('b')\n", encoding="utf-8")

    assert track_run_mod._extract_source_files(
        ["bash", "-c", "python scripts/a.py; python scripts/b.py"], tmp_path
    ) == ["scripts/a.py", "scripts/b.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "-c", "python scripts/a.py&&python scripts/b.py"], tmp_path
    ) == ["scripts/a.py", "scripts/b.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "-c", "(python scripts/a.py)>out.log"], tmp_path
    ) == ["scripts/a.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "--norc", "-euo", "pipefail", "-c", "python scripts/a.py"], tmp_path
    ) == ["scripts/a.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "-c", "--", "python scripts/a.py"], tmp_path
    ) == ["scripts/a.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "-c", "-e", "python scripts/a.py"], tmp_path
    ) == ["scripts/a.py"]

    # 2. Large 400-digit ints in METRICS_JSON do not crash run_tracked with OverflowError
    big_script = scripts / "big.py"
    big_script.write_text(
        "print('METRICS_JSON: {\"big_int\": ' + '9'*400 + ', \"ok\": 1.5}')\n"
        "print('LEMMATA_OBS: {\"step2\": 42}')\n",
        encoding="utf-8",
    )
    rc_big = track_run_mod.run_tracked(
        "run-bigint",
        [sys.executable, str(big_script)],
        workspace=tmp_path,
        study="BigInt",
        trigger_curate=False,
    )
    assert rc_big == 0
    big_card = LemmataRunStore(tmp_path).get_run("run-bigint")
    assert big_card is not None and big_card.status == RunStatus.SUCCESS
    assert big_card.observables["big_int"] == int("9" * 400)
    assert big_card.observables["step2"] == 42

    with pytest.raises(ValueError, match="Non-finite"):
        track_run_mod._parse_params_args(['{"x": NaN}'], flag_name="--obs")

    # 3. reconcile_stale_running_runs harvests .lemmata/progress/<id>.json and skips foreign hosts
    dead_pid = 999999
    while True:
        try:
            os.kill(dead_pid, 0)
            dead_pid += 1
        except ProcessLookupError:
            break
        except PermissionError:
            dead_pid += 1

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-sidecar",
            name="sidecar_run",
            status=RunStatus.RUNNING,
            tags=["track_run_wrapper"],
            progress=RunProgress(state="running", pid=dead_pid, elapsed_seconds=0.0),
        )
    )
    store.log_run(
        RunCard(
            run_id="run-remote",
            name="remote_run",
            status=RunStatus.RUNNING,
            host="other-cluster-node.invalid",
            tags=["track_run_wrapper"],
            progress=RunProgress(state="running", pid=dead_pid, elapsed_seconds=5.0),
        )
    )
    sidecar = tmp_path / ".lemmata" / "progress" / "run-sidecar.json"
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(
        json.dumps(
            {
                "run_id": "run-sidecar",
                "state": "running",
                "pid": dead_pid,
                "elapsed_seconds": 47.25,
                "stage": "Grid refinement",
            }
        ),
        encoding="utf-8",
    )

    reconciled = reconcile_stale_running_runs(tmp_path)
    assert reconciled == ["run-sidecar"]
    sc_card = store.get_run("run-sidecar")
    rem_card = store.get_run("run-remote")
    assert sc_card is not None and sc_card.status == RunStatus.CANCELLED
    assert sc_card.runtime_seconds == pytest.approx(47.25)
    assert sc_card.progress is not None and sc_card.progress.stage == "Grid refinement"
    sidecar_after = json.loads(sidecar.read_text(encoding="utf-8"))
    assert sidecar_after["state"] == "cancelled" and sidecar_after["pid"] is None
    assert rem_card is not None and rem_card.status == RunStatus.RUNNING

    # 4. SIGTERM terminates bash -c child process group cleanly without hanging
    sleeper = scripts / "sleep_child.py"
    sleeper.write_text(
        "import time\nprint('child_ready', flush=True)\ntime.sleep(30)\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [
            _resolve_lemmata_cli(),
            "track",
            "run-bash-term",
            "--study",
            "Bash Term",
            "--no-curate",
            "--",
            "bash",
            "-c",
            f"{shlex.quote(sys.executable)} {shlex.quote(str(sleeper))} && echo done",
        ],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        saw = False
        for _ in range(50):
            line = proc.stdout.readline()
            if "child_ready" in line:
                saw = True
                break
        assert saw
        proc.send_signal(signal.SIGTERM)
        rc_term = proc.wait(timeout=5)
        assert rc_term == 128 + signal.SIGTERM
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    bt_card = store.get_run("run-bash-term")
    assert bt_card is not None and bt_card.status == RunStatus.CANCELLED


@pytest.mark.unit
def test_track_run_cancelled_extracts_observables_and_triggers_curate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import signal
    import threading
    from contextlib import suppress

    ready_flag = tmp_path / "ready.flag"
    script = tmp_path / "emit_then_sleep.py"
    script.write_text(
        "import pathlib, time\n"
        "print('METRICS_JSON: {\"checkpoint_val\": 42.5}', flush=True)\n"
        f"pathlib.Path({str(ready_flag)!r}).write_text('ok', encoding='utf-8')\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    triggered: list[Path] = []
    monkeypatch.setattr(
        track_run_mod,
        "_maybe_trigger_milestone_curation",
        lambda ws: triggered.append(ws) or True,
    )
    proc_box: dict[str, Any] = {}
    orig_popen = subprocess.Popen

    def _capture_popen(*args: Any, **kwargs: Any) -> subprocess.Popen[Any]:
        p = orig_popen(*args, **kwargs)
        proc_box["pid"] = p.pid

        def _stopper() -> None:
            import os
            import time

            deadline = time.monotonic() + 10.0
            while not ready_flag.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            time.sleep(0.05)
            with suppress(ProcessLookupError):
                os.kill(p.pid, signal.SIGTERM)

        threading.Thread(target=_stopper, daemon=True).start()
        return p

    monkeypatch.setattr(track_run_mod.subprocess, "Popen", _capture_popen)

    rc = track_run_mod.run_tracked(
        "run-cancel-obs",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Cancelled Checkpoint",
        trigger_curate=True,
    )
    assert rc in (-signal.SIGTERM, 128 + signal.SIGTERM)
    card = LemmataRunStore(tmp_path).get_run("run-cancel-obs")
    assert card is not None
    assert card.status == RunStatus.CANCELLED
    assert card.observables.get("checkpoint_val") == pytest.approx(42.5)
    assert triggered == [tmp_path.resolve()]


@pytest.mark.unit
def test_track_run_sigterm_escalates_and_kills_grandchild_workers(tmp_path: Path) -> None:
    import os
    import signal
    import time

    gc_pid_file = tmp_path / "grandchild.pid"
    child_script = tmp_path / "stubborn_parent.py"
    child_script.write_text(
        "import pathlib, signal, subprocess, sys, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "gc = subprocess.Popen(\n"
        "    [sys.executable, '-c', 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)'],\n"
        "    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,\n"
        ")\n"
        f"pathlib.Path({str(gc_pid_file)!r}).write_text(str(gc.pid), encoding='utf-8')\n"
        "print('STUBBORN_READY', flush=True)\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    wrapper_code = (
        "import pathlib, sys\n"
        "from lemmata_runs import track_run\n"
        f"rc = track_run.run_tracked('run-stubborn', [sys.executable, {str(child_script)!r}], "
        f"workspace=pathlib.Path({str(tmp_path)!r}), study='Stubborn', trigger_curate=False, "
        "cancel_grace_seconds=0.3)\n"
        "raise SystemExit(128 - rc if rc < 0 else rc)\n"
    )
    wrapper = subprocess.Popen(
        [sys.executable, "-c", wrapper_code],
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    gc_pid: int | None = None
    try:
        import selectors

        assert wrapper.stdout is not None
        saw_ready = False
        ready_deadline = time.monotonic() + 15.0
        with selectors.DefaultSelector() as sel:
            sel.register(wrapper.stdout, selectors.EVENT_READ)
            while time.monotonic() < ready_deadline:
                events = sel.select(timeout=0.1)
                if not events:
                    if wrapper.poll() is not None:
                        break
                    continue
                line = wrapper.stdout.readline()
                if not line:
                    break
                if "STUBBORN_READY" in line:
                    saw_ready = True
                    break
        if not saw_ready:
            err_tail = wrapper.stderr.read() if wrapper.stderr is not None else ""
            pytest.fail(f"wrapper did not print STUBBORN_READY (stderr={err_tail!r})")
        gc_pid = int(gc_pid_file.read_text(encoding="utf-8").strip())
        wrapper.send_signal(signal.SIGTERM)
        rc = wrapper.wait(timeout=15.0)
        assert rc == 128 + signal.SIGTERM

        card = LemmataRunStore(tmp_path).get_run("run-stubborn")
        assert card is not None
        assert card.status == RunStatus.CANCELLED

        deadline = time.monotonic() + 2.0
        dead = False
        while time.monotonic() < deadline:
            try:
                os.kill(gc_pid, 0)
            except ProcessLookupError:
                dead = True
                break
            time.sleep(0.05)
        assert dead, f"grandchild pid {gc_pid} survived SIGTERM escalation"
    finally:
        if wrapper.poll() is None:
            wrapper.kill()
            wrapper.wait(timeout=15.0)
        if gc_pid is not None:
            import contextlib

            with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
                os.kill(gc_pid, signal.SIGKILL)

    with pytest.raises(ValueError, match="cancel_grace_seconds"):
        track_run_mod.run_tracked(
            "run-bad-grace",
            [sys.executable, "-c", "pass"],
            workspace=tmp_path,
            cancel_grace_seconds=float("inf"),
        )


@pytest.mark.unit
def test_track_run_extract_source_files_python_dash_m(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "worker.py").write_text("print('w')\n", encoding="utf-8")
    (tmp_path / "pkg" / "__main__.py").write_text("print('m')\n", encoding="utf-8")
    (tmp_path / "pkg.py").write_text("print('shadowed')\n", encoding="utf-8")
    (tmp_path / "src" / "srcmod").mkdir(parents=True)
    (tmp_path / "src" / "srcmod" / "run.py").write_text("print('s')\n", encoding="utf-8")

    assert track_run_mod._extract_source_files(
        ["python3", "-m", "pkg.worker", "--n", "10"], tmp_path
    ) == ["pkg/worker.py"]
    assert track_run_mod._extract_source_files(
        ["python3", "-u", "-W", "ignore", "-m", "pkg.worker", "--n", "10"], tmp_path
    ) == ["pkg/worker.py"]
    assert track_run_mod._extract_source_files(
        ["python3", "-mpkg.worker"], tmp_path
    ) == ["pkg/worker.py"]
    assert track_run_mod._extract_source_files(
        ["python3", "-um", "pkg.worker"], tmp_path
    ) == ["pkg/worker.py"]
    assert track_run_mod._extract_source_files(
        [sys.executable, "-m", "pkg"], tmp_path
    ) == ["pkg/__main__.py"]
    assert track_run_mod._extract_source_files(
        ["python3", "-m", "srcmod.run"], tmp_path
    ) == ["src/srcmod/run.py"]
    assert track_run_mod._extract_source_files(
        ["bash", "-c", "python3 -u -O -m pkg.worker --n 10"], tmp_path
    ) == ["pkg/worker.py"]
    assert track_run_mod._extract_source_files(["pytest", "-m", "unit"], tmp_path) == []


@pytest.mark.unit
def test_track_run_max_wall_seconds_cancels_and_warns_without_observables(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import signal

    script = tmp_path / "slow_no_obs.py"
    script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    rc = track_run_mod.run_tracked(
        "run-wallcap",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Wallcap Test",
        trigger_curate=False,
        cancel_grace_seconds=0.3,
        max_wall_seconds=0.4,
    )
    assert rc == -signal.SIGTERM
    card = LemmataRunStore(tmp_path).get_run("run-wallcap")
    assert card is not None
    assert card.status == RunStatus.CANCELLED
    assert not card.observables
    stderr = capsys.readouterr().err
    assert "cancelled without observables" in stderr
    assert "run-wallcap" in stderr


@pytest.mark.unit
@pytest.mark.parametrize("bad_wall", [-1.0, 0.0, float("nan"), float("inf"), True])
def test_track_run_rejects_invalid_max_wall_seconds(tmp_path: Path, bad_wall: Any) -> None:
    script = tmp_path / "noop.py"
    script.write_text("print('ok')\n", encoding="utf-8")
    with pytest.raises(ValueError, match="max_wall_seconds"):
        track_run_mod.run_tracked(
            "run-bad-wall",
            [sys.executable, str(script)],
            workspace=tmp_path,
            trigger_curate=False,
            max_wall_seconds=bad_wall,
        )


@pytest.mark.unit
def test_track_run_max_wall_seconds_no_false_cancel_warning_when_child_exits_zero(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script = tmp_path / "graceful_sigterm.py"
    script.write_text(
        "import signal, sys, time\n"
        "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    rc = track_run_mod.run_tracked(
        "run-graceful",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Graceful Exit",
        trigger_curate=False,
        cancel_grace_seconds=0.5,
        max_wall_seconds=0.6,
    )
    assert rc == 0
    card = LemmataRunStore(tmp_path).get_run("run-graceful")
    assert card is not None and card.status == RunStatus.SUCCESS
    assert "cancelled without observables" not in capsys.readouterr().err


@pytest.mark.unit
def test_track_run_max_wall_seconds_with_observables_suppresses_empty_cancel_warning(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import signal

    script = tmp_path / "obs_then_sleep.py"
    script.write_text(
        "import time\n"
        'print(\'METRICS_JSON: {"gap": 0.42}\', flush=True)\n'
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    rc = track_run_mod.run_tracked(
        "run-wallcap-obs",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Wallcap With Obs",
        trigger_curate=False,
        cancel_grace_seconds=0.3,
        max_wall_seconds=0.6,
    )
    assert rc == -signal.SIGTERM
    card = LemmataRunStore(tmp_path).get_run("run-wallcap-obs")
    assert card is not None
    assert card.status == RunStatus.CANCELLED
    assert card.observables.get("gap") == 0.42
    assert "cancelled without observables" not in capsys.readouterr().err


@pytest.mark.unit
def test_track_run_max_wall_seconds_escalates_to_sigkill_for_stubborn_child(tmp_path: Path) -> None:
    import signal

    script = tmp_path / "ignore_sigterm.py"
    script.write_text(
        "import signal, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )
    rc = track_run_mod.run_tracked(
        "run-stubborn-wall",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Stubborn Wallcap",
        trigger_curate=False,
        cancel_grace_seconds=0.3,
        max_wall_seconds=0.6,
    )
    assert rc == -signal.SIGTERM
    card = LemmataRunStore(tmp_path).get_run("run-stubborn-wall")
    assert card is not None and card.status == RunStatus.CANCELLED


@pytest.mark.unit
def test_track_run_artifact_discovery_skips_third_party_python_dirs(tmp_path: Path) -> None:
    script = tmp_path / "install_like.py"
    script.write_text(
        "from pathlib import Path\n"
        "for rel in (\n"
        "    'figs/real.png',\n"
        "    'scratch/venv/lib/site-packages/scipy/dots.png',\n"
        "    'scratch/customenv/share/icon.png',\n"
        "    'scratch/bundle/scipy/dots.png',\n"
        "):\n"
        "    p = Path(rel)\n"
        "    p.parent.mkdir(parents=True, exist_ok=True)\n"
        "    p.write_bytes(b'png')\n"
        "Path('scratch/customenv/pyvenv.cfg').write_text('home = /usr/bin\\n', encoding='utf-8')\n"
        "Path('scratch/bundle/scipy-1.14.0.dist-info').mkdir(parents=True, exist_ok=True)\n",
        encoding="utf-8",
    )
    rc = track_run_mod.run_tracked(
        "run-skip-venv",
        [sys.executable, str(script)],
        workspace=tmp_path,
        study="Skip Venv",
        trigger_curate=False,
    )
    assert rc == 0
    card = LemmataRunStore(tmp_path).get_run("run-skip-venv")
    assert card is not None
    assert card.figures == ["figs/real.png"]


