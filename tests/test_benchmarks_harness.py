from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from lemmata_cli.scaffolder import init_physics_project

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.adapters import GradeResult  # noqa: E402
from benchmarks.adapters.openphysics import (  # noqa: E402
    OpenPhysicsAdapter,
    _check_submission_limits,
    anchor_points,
    score_verdict,
)
from benchmarks.common import runner as bench_runner  # noqa: E402
from benchmarks.common.agy_runner import AgyRunResult, parse_agy_stream_json, run_agy  # noqa: E402
from benchmarks.common.sandbox import (  # noqa: E402
    collect_lemmata_telemetry,
    discover_workspace_figures,
    prepare_sandbox,
)


def _make_fake_opb_dataset(dataset_dir: Path, task_id: str = "toy-task") -> Path:
    tdir = dataset_dir / "tasks" / task_id
    (tdir / "tests").mkdir(parents=True, exist_ok=True)
    (tdir / "environment" / "task" / "submission").mkdir(parents=True, exist_ok=True)
    (tdir / "environment" / "task" / "submission" / "template.txt").write_text("seed\n", encoding="utf-8")
    (tdir / "instruction.md").write_text("# Toy physics task\nCompute x.\n", encoding="utf-8")
    (tdir / "tests" / "judge.json").write_text(
        json.dumps({"points": "anchors", "check_timeout_sec": 30}),
        encoding="utf-8",
    )
    (tdir / "tests" / "check_helper.py").write_text("BONUS = 10.0\n", encoding="utf-8")
    (tdir / "tests" / "check.py").write_text(
        "import json, pathlib, sys\n"
        "import check_helper\n"
        "sub = pathlib.Path(sys.argv[1])\n"
        "val = float((sub / 'ans.txt').read_text(encoding='utf-8').strip())\n"
        "print(json.dumps({'valid': True, 'score': val + check_helper.BONUS, 'milestone': 'L4'}))\n",
        encoding="utf-8",
    )
    return tdir


@pytest.mark.unit
def test_openphysics_score_verdict_and_submission_limits(tmp_path: Path) -> None:
    assert anchor_points(0.0, 4) == 0.0
    assert anchor_points(30.0, 2) == 20.0
    assert anchor_points(100.0, 3) == 50.0
    assert anchor_points(100.0, 4) == 100.0

    report, reward, err = score_verdict(
        {"valid": True, "score": 65.0, "milestone": "L4"},
        {"points": "anchors"},
    )
    assert err is None and report is not None
    assert reward["valid"] == 1 and reward["milestone"] == 4
    assert reward["reward"] == pytest.approx(60.0)

    _, bad_reward, bad_err = score_verdict(
        {"valid": True, "score": "nan", "milestone": "L3"},
        {"points": "anchors"},
    )
    assert bad_err is not None and bad_reward["valid"] == 0

    sub = tmp_path / "submission"
    sub.mkdir()
    outside = tmp_path / "secret.bin"
    outside.write_bytes(b"0" * 200)
    (sub / "escape.bin").symlink_to(outside)
    limit_err = _check_submission_limits(sub, {"submission_max_bytes": 50})
    assert limit_err is not None and "symlink" in limit_err

    (sub / "escape.bin").unlink()
    inner = sub / "data.bin"
    inner.write_bytes(b"1" * 40)
    (sub / "alias.bin").symlink_to(inner)
    assert _check_submission_limits(sub, {"submission_max_bytes": 50}) is not None
    assert _check_submission_limits(sub, {"submission_max_bytes": 100}) is None


@pytest.mark.unit
def test_openphysics_grade_supports_sibling_check_helper_and_dynamic_threads(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "dataset"
    _make_fake_opb_dataset(dataset_dir)
    adapter = OpenPhysicsAdapter(python_bin=sys.executable)
    tasks = adapter.load_tasks(dataset_dir, ["toy-task"], cpu_threads=4)
    assert len(tasks) == 1
    assert "4 CPU cores (`OMP_NUM_THREADS=4`, `NUMBA_NUM_THREADS=4`)" in tasks[0].prompt

    sandbox = tmp_path / "sandbox"
    (sandbox / "submission").mkdir(parents=True)
    (sandbox / "submission" / "ans.txt").write_text("90.0\n", encoding="utf-8")

    grade = adapter.grade(tasks[0], sandbox, dataset_dir)
    assert grade.passed is True
    assert grade.score == pytest.approx(100.0)
    assert grade.details["milestone"] == 4


@pytest.mark.unit
def test_openphysics_audit_trajectory_fails_closed(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "dataset"
    tdir = _make_fake_opb_dataset(dataset_dir)
    adapter = OpenPhysicsAdapter(python_bin=sys.executable)

    empty_res = adapter.audit_trajectory([tmp_path / "missing.jsonl"], "toy-task", dataset_dir)
    assert empty_res["clean"] is False
    assert empty_res["method"] == "no_logs"

    log_file = tmp_path / "stdout.jsonl"
    log_file.write_text("checked https://openrsi.foundation and arXiv:2612.18501\n", encoding="utf-8")
    fb_res = adapter.audit_trajectory([log_file], "toy-task", dataset_dir)
    assert fb_res["method"] == "fallback_regex"
    assert fb_res["clean"] is False
    assert fb_res["hit_count"] >= 2

    (tdir / "tests" / "private").mkdir(parents=True, exist_ok=True)
    (tdir / "tests" / "private" / "forbidden.txt").write_text("secret_pattern\n", encoding="utf-8")
    audit_script = dataset_dir / "audit" / "audit_trajectory.py"
    audit_script.parent.mkdir(parents=True, exist_ok=True)

    audit_script.write_text(
        "import json\n"
        "print(json.dumps({'kind': 'task-pattern', 'value': 'secret_pattern'}))\n",
        encoding="utf-8",
    )
    tp_res = adapter.audit_trajectory([log_file], "toy-task", dataset_dir)
    assert tp_res["method"] == "opb_audit_trajectory"
    assert tp_res["task_pattern_hits"] == 1
    assert tp_res["clean"] is False

    audit_script.write_text("import sys\nsys.stderr.write('boom')\nsys.exit(2)\n", encoding="utf-8")
    clean_log = tmp_path / "clean.jsonl"
    clean_log.write_text("ordinary physics run\n", encoding="utf-8")
    err_res = adapter.audit_trajectory([clean_log], "toy-task", dataset_dir)
    assert err_res["method"] == "opb_audit_trajectory"
    assert err_res["returncode"] == 2
    assert err_res["clean"] is False


@pytest.mark.unit
def test_agy_runner_creates_parent_dirs_and_matches_core_stream_parser(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nested_out = tmp_path / "deep" / "dir" / "stdout.jsonl"
    nested_err = tmp_path / "deep" / "err" / "stderr.log"
    stream_payload = "\n".join(
        [
            json.dumps(
                {"event": "step_update", "step_update": {"step_index": 1, "step_type": "system_message", "state": "DONE"}}
            ),
            json.dumps(
                {"event": "step_update", "step_update": {"step_index": 2, "step_type": "planner_response", "state": "DONE"}}
            ),
            json.dumps(
                {
                    "event": "step_update",
                    "step_update": {"step_index": 3, "step_type": "tool", "tool_name": "run_command", "state": "DONE"},
                }
            ),
            json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "done"}}),
        ]
    )

    real_popen = subprocess.Popen

    def fake_popen(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        return real_popen(
            [sys.executable, "-c", f"import sys; sys.stdout.write({stream_payload!r})"],
            cwd=kwargs.get("cwd"),
            env=kwargs.get("env"),
            stdin=kwargs.get("stdin"),
            stdout=kwargs.get("stdout"),
            stderr=kwargs.get("stderr"),
            start_new_session=kwargs.get("start_new_session", False),
        )

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    res = run_agy(
        "test",
        cwd=tmp_path,
        timeout_s=10.0,
        stdout_path=nested_out,
        stderr_path=nested_err,
    )
    assert res.exit_code == 0
    assert nested_out.is_file() and "done" in nested_out.read_text(encoding="utf-8")
    assert nested_err.is_file()
    assert [tc["name"] for tc in res.tool_calls] == ["run_command"]

    parsed = parse_agy_stream_json(stream_payload)
    assert [tc["name"] for tc in parsed["tool_calls"]] == ["run_command"]


@pytest.mark.unit
def test_prepare_sandbox_isolation_and_telemetry_audit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_repo = tmp_path / "repo"
    (fake_repo / ".venv" / "bin").mkdir(parents=True)
    (fake_repo / ".venv" / "bin" / "lemmata").write_text("#!/bin/sh\n", encoding="utf-8")
    (fake_repo / ".venv" / "bin" / "lemmata-mcp").write_text("#!/bin/sh\n", encoding="utf-8")
    opb_bin = tmp_path / "opb-venv" / "bin"
    opb_bin.mkdir(parents=True)
    opb_py = opb_bin / "python"
    opb_py.write_text("#!/bin/sh\n", encoding="utf-8")

    monkeypatch.setenv("VIRTUAL_ENV", str(fake_repo / ".venv"))
    monkeypatch.setenv("PYTHONPATH", "/should/be/stripped")
    monkeypatch.setenv("RSI_ANSWER_KEY", "/sealed/key.json")
    monkeypatch.setenv("PATH", f"{fake_repo / '.venv' / 'bin'}{os.pathsep}/usr/bin{os.pathsep}/bin")

    seed_sub = tmp_path / "seed_sub"
    seed_sub.mkdir()
    (seed_sub / "seed.txt").write_text("ok\n", encoding="utf-8")

    lay_a = prepare_sandbox(
        tmp_path / "sb" / "baseline",
        "baseline",
        input_files={"submission": seed_sub},
        repo_root=fake_repo,
        opb_python_bin=opb_py,
    )
    assert (lay_a.workspace_dir / "submission" / "seed.txt").is_file()
    assert "VIRTUAL_ENV" not in lay_a.env
    assert "PYTHONPATH" not in lay_a.env
    assert "RSI_ANSWER_KEY" not in lay_a.env
    assert str(fake_repo / ".venv" / "bin") not in lay_a.env["PATH"].split(os.pathsep)
    assert lay_a.env["PATH"].split(os.pathsep)[0] == str(opb_bin)
    assert "MPLCONFIGDIR" in lay_a.env

    ws = tmp_path / "tel_ws"
    init_physics_project(ws)
    (ws / "figs").mkdir()
    (ws / "figs" / "captioned.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (ws / "figs" / "uncaptioned.pdf").write_bytes(b"%PDF-1.4\n")
    (ws / "lemmata" / "figures.jsonl").write_text(
        json.dumps({"path": "figs/captioned.png", "caption": "Converged spectrum."}) + "\n",
        encoding="utf-8",
    )

    assert discover_workspace_figures(ws) == ["figs/captioned.png", "figs/uncaptioned.pdf"]
    tel = collect_lemmata_telemetry(ws, include_audit=True)
    assert tel["watermark_sync_ok"] is True

    from lemmata_core import ClaimNode, EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine

    eng_wm = KnowledgeGraphEngine(ws)
    eng_wm.upsert_node(
        ClaimNode(id="H-1", title="Human claim", statement="Manual.", curated_by="researcher"),
        actor="researcher",
    )
    eng_wm.upsert_node(
        ClaimNode(
            id="ACC-1",
            title="Accepted claim",
            statement="Verified.",
            curated_by="curator",
            status=EpistemicStatus.ACCEPTED,
        ),
        actor="researcher",
    )
    assert collect_lemmata_telemetry(ws)["watermark_sync_ok"] is True

    saved_c1 = eng_wm.upsert_node(
        ClaimNode(id="C-1", title="T", statement="Body", curated_by="curator"),
        actor="curator",
    )
    assert collect_lemmata_telemetry(ws)["watermark_sync_ok"] is False
    state_file = ws / ".lemmata" / "kg_curator_state.json"
    state_file.write_text("[]", encoding="utf-8")
    assert collect_lemmata_telemetry(ws)["watermark_sync_ok"] is False
    state_file.write_text(
        json.dumps({"curator_last_semantic_sha256": {"C-1": "stale-hash"}}), encoding="utf-8"
    )
    assert collect_lemmata_telemetry(ws)["watermark_sync_ok"] is False
    state_file.write_text(
        json.dumps({"curator_last_semantic_sha256": {"C-1": saved_c1.semantic_sha256()}}),
        encoding="utf-8",
    )
    assert collect_lemmata_telemetry(ws)["watermark_sync_ok"] is True
    assert tel["kg_audit"]["summary"] is not None
    assert "total_claims" in tel["kg_audit"]["summary"]
    plot_findings = tel["plot_lint"]["findings"]
    missing_cap = [f for f in plot_findings if f["code"] == "missing_caption"]
    assert [f["file"] for f in missing_cap] == ["figs/uncaptioned.pdf"]


@pytest.mark.unit
def test_openphysics_runner_grades_before_post_passes_and_reports_ran_accurately(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset_dir = tmp_path / "dataset"
    _make_fake_opb_dataset(dataset_dir)
    events: list[str] = []
    audited_paths: list[Path] = []

    def fake_run_agy(prompt: str, **kwargs: Any) -> AgyRunResult:
        cwd = Path(kwargs["cwd"])
        (cwd / "submission" / "ans.txt").write_text("40.0\n", encoding="utf-8")
        (cwd / "plot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        if kwargs.get("stdout_path"):
            Path(kwargs["stdout_path"]).write_text('{"event":"result"}\n', encoding="utf-8")
        if kwargs.get("stderr_path"):
            Path(kwargs["stderr_path"]).write_text("", encoding="utf-8")
        events.append("run_agy")
        return AgyRunResult(
            argv=["agy"],
            exit_code=0,
            wall_seconds=1.2,
            stdout='{"event":"result"}\n',
            stderr="",
            assistant_text="done",
            status="SUCCESS",
        )

    def fake_managed_subproc(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "curate" in cmd:
            events.append("post_curate")
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps({"skipped": True, "skip_reason": "no_evidence"}), stderr=""
            )
        events.append("post_polish")
        return subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps({"ran": False, "skip_reason": "no_target_figures"}), stderr=""
        )

    def fake_grade(self: OpenPhysicsAdapter, task: Any, sandbox_dir: Path, ds_dir: Path, **kw: Any) -> GradeResult:
        events.append("grade")
        return GradeResult(passed=True, score=50.0, details={"valid": 1, "milestone": 3, "reward": 50.0})

    def fake_audit(self: OpenPhysicsAdapter, log_paths: list[Path], tid: str, ds_dir: Path) -> dict[str, Any]:
        audited_paths.extend(log_paths)
        return {"clean": True, "hit_count": 0, "hits": [], "method": "opb_audit_trajectory"}

    monkeypatch.setattr(bench_runner, "run_agy", fake_run_agy)
    monkeypatch.setattr(bench_runner, "_run_managed_subprocess", fake_managed_subproc)
    with (
        patch.object(OpenPhysicsAdapter, "grade", fake_grade),
        patch.object(OpenPhysicsAdapter, "audit_trajectory", fake_audit),
    ):
        res = bench_runner.run_openphysics_arm(
            task_id="toy-task",
            arm="lemmata",
            run_id="r-test",
            benchmarks_root=tmp_path / "bench",
            dataset_dir=dataset_dir,
            opb_python=Path(sys.executable),
            timeout_s=60.0,
        )

    assert events == ["run_agy", "grade", "post_curate", "post_polish"]
    assert res["lemmata"]["post_curate"]["invoked"] is True
    assert res["lemmata"]["post_curate"]["ran"] is False
    assert res["lemmata"]["post_polish"]["invoked"] is True
    assert res["lemmata"]["post_polish"]["ran"] is False
    audited_names = {p.name for p in audited_paths}
    assert {"stdout.jsonl", "stderr.log", "reply.txt", "post_curate_stdout.json", "post_polish_stdout.json"} <= audited_names


@pytest.mark.unit
def test_iter4_agy_bin_judge_data_seed_and_symmetric_slurm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hashlib

    from lemmata_core import load_lemmata_config, workspace_config_path

    from benchmarks.adapters.openphysics import build_environment_addendum
    from benchmarks.common.sandbox import resolve_agy_bin

    # 1. resolve_agy_bin resolves before baseline PATH strips lemmata dirs
    mixed_bin = tmp_path / "mixed_bin"
    mixed_bin.mkdir()
    (mixed_bin / "agy").write_text("#!/bin/sh\n", encoding="utf-8")
    (mixed_bin / "agy").chmod(0o755)
    (mixed_bin / "lemmata").write_text("#!/bin/sh\n", encoding="utf-8")
    (mixed_bin / "lemmata").chmod(0o755)
    assert resolve_agy_bin({"PATH": str(mixed_bin)}) == str(mixed_bin / "agy")
    assert resolve_agy_bin({"AGY_BIN": "/custom/agy", "PATH": str(mixed_bin)}) == "/custom/agy"
    assert resolve_agy_bin({"AGY_BIN": "agy", "PATH": str(mixed_bin)}) == str(mixed_bin / "agy")
    monkeypatch.setenv("PATH", f"{mixed_bin}{os.pathsep}{os.environ.get('PATH', '')}")
    lay = prepare_sandbox(tmp_path / "sb_base_agy" / "baseline-s1", "baseline", repo_root=tmp_path / "no_repo")
    lay2 = prepare_sandbox(tmp_path / "sb_base_agy" / "baseline-s2", "baseline", repo_root=tmp_path / "no_repo")
    assert lay.agy_bin == str(mixed_bin / "agy")
    assert str(mixed_bin) not in lay.env["PATH"].split(os.pathsep)
    assert lay.env["MPLCONFIGDIR"] != lay2.env["MPLCONFIGDIR"]

    # 2. Template-only BACKTRACKS.md reports backtrack_entry_count == 0
    ws_bt = tmp_path / "ws_bt"
    init_physics_project(ws_bt)
    tel_bt = collect_lemmata_telemetry(ws_bt)
    assert tel_bt["backtracks_bytes"] > 0
    assert tel_bt["backtrack_entry_count"] == 0

    # 3. OpenPhysicsAdapter.grade copies & SHA-256 verifies judge_data from pristine task dir
    ds = tmp_path / "ds_jd"
    tdir = ds / "tasks" / "jd-task"
    (tdir / "environment" / "task" / "files" / "sub").mkdir(parents=True)
    (tdir / "tests").mkdir(parents=True)
    (tdir / "instruction.md").write_text("Solve.\n", encoding="utf-8")
    payload_bytes = b"facet 1 2 3\n"
    expected_sha = hashlib.sha256(payload_bytes).hexdigest()
    (tdir / "environment" / "task" / "files" / "sub" / "known.txt").write_bytes(payload_bytes)
    (tdir / "tests" / "judge.json").write_text(
        json.dumps(
            {
                "points": "milestone",
                "milestone_points": {"0": 0, "1": 10, "2": 20, "3": 50, "4": 100},
                "judge_data": {
                    "check_data/sub/known.txt": {"bytes": len(payload_bytes), "sha256": expected_sha}
                },
            }
        ),
        encoding="utf-8",
    )
    (tdir / "tests" / "check.py").write_text(
        "import json, pathlib, sys\n"
        "ok = pathlib.Path('check_data/sub/known.txt').read_bytes() == b'facet 1 2 3\\n'\n"
        "print(json.dumps({'valid': ok, 'milestone': 'L3', 'score': 50.0}))\n",
        encoding="utf-8",
    )
    adapter = OpenPhysicsAdapter(python_bin=sys.executable)
    task = adapter.load_tasks(ds, ["jd-task"])[0]
    sb = tmp_path / "sb_jd"
    (sb / "submission").mkdir(parents=True)
    # Tampered sandbox copy must NOT affect pristine judge_data verification
    (sb / "files" / "sub").mkdir(parents=True)
    (sb / "files" / "sub" / "known.txt").write_bytes(b"tampered\n")
    gr = adapter.grade(task, sb, ds)
    assert gr.passed is True
    assert gr.score == 50.0

    # Bad SHA-256 or byte size mismatch fails cleanly
    (tdir / "environment" / "task" / "files" / "sub" / "known.txt").write_bytes(b"corrupt\n")
    gr_bad_len = adapter.grade(task, sb, ds)
    assert gr_bad_len.passed is False
    assert "byte size mismatch" in gr_bad_len.details["reason"]
    (tdir / "environment" / "task" / "files" / "sub" / "known.txt").write_bytes(b"X" * len(payload_bytes))
    gr_bad = adapter.grade(task, sb, ds)
    assert gr_bad.passed is False
    assert "sha256 mismatch" in gr_bad.details["reason"]

    # Unsafe empty/dot destination path rejected cleanly
    bad_task = adapter.load_tasks(ds, ["jd-task"])[0]
    bad_task.metadata["judge_cfg"]["judge_data"] = {".": {"bytes": 1}}
    gr_dot = adapter.grade(bad_task, sb, ds)
    assert gr_dot.passed is False
    assert "unsafe judge_data" in gr_dot.details["reason"]

    # 4. Symmetric Slurm addendum + strict validation + --seed namespacing + HostProfile registration
    slurm_cfg = {
        "host": "cluster-alias",
        "account": "acct123",
        "partition": "short",
        "scratch": "/scratch/bench/",
        "run_tag": "opb-jd-b-1",
    }
    addendum = build_environment_addendum(cpu_threads=4, slurm_config=slurm_cfg)
    assert "cluster-alias" in addendum
    assert "opb-jd-b-1" in addendum
    assert "acct123" in addendum
    assert "/scratch/bench/opb-jd-b-1" in addendum
    addendum_no_acct = build_environment_addendum(
        cpu_threads=4,
        slurm_config={"host": "cluster-alias", "account": "", "partition": "short", "scratch": "/scratch", "run_tag": "opb-1"},
    )
    assert "<account>" not in addendum_no_acct

    with pytest.raises(ValueError, match="Invalid --seed"):
        bench_runner._sanitize_seed("1.2")
    with pytest.raises(ValueError, match="Invalid --slurm-host"):
        bench_runner._validate_slurm_args(
            slurm_host="-oProxyCommand=bad",
            slurm_account=None,
            slurm_partition=None,
            slurm_scratch=None,
            slurm_user=None,
        )
    with pytest.raises(ValueError, match="require --slurm-host"):
        bench_runner._validate_slurm_args(
            slurm_host=None,
            slurm_account="acct123",
            slurm_partition=None,
            slurm_scratch=None,
            slurm_user=None,
        )

    # _cleanup_slurm_jobs uses `--`, boundary-safe awk, and returns structured status
    seen_ssh: list[list[str]] = []

    def fake_subproc_run(argv: list[str], **kwargs: Any) -> Any:
        seen_ssh.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(bench_runner.subprocess, "run", fake_subproc_run)
    cl_status = bench_runner._cleanup_slurm_jobs(
        slurm_host="cluster-alias", slurm_user="testuser", run_tag="opb-jd-l-1-abcdef"
    )
    assert cl_status["attempted"] is True and cl_status["ok"] is True
    assert "--" in seen_ssh[0]
    assert seen_ssh[0][seen_ssh[0].index("--") + 1] == "cluster-alias"
    assert '$2 == p || index($2, p "-") == 1' in seen_ssh[0][-1]

    def fake_run_agy(prompt: str, **kwargs: Any) -> AgyRunResult:
        assert "cluster-alias" in prompt
        assert "acct123" in prompt
        return AgyRunResult(argv=["agy"], exit_code=0, wall_seconds=0.5, stdout="", stderr="", assistant_text="ok")

    cleaned_tags: list[tuple[str, str | None, str]] = []
    monkeypatch.setattr(bench_runner, "run_agy", fake_run_agy)
    monkeypatch.setattr(
        bench_runner,
        "_cleanup_slurm_jobs",
        lambda *, slurm_host, slurm_user, run_tag: (
            cleaned_tags.append((slurm_host, slurm_user, run_tag)) or {"attempted": True, "ok": True}
        ),
    )
    (tdir / "environment" / "task" / "files" / "sub" / "known.txt").write_bytes(payload_bytes)
    with patch.object(OpenPhysicsAdapter, "audit_trajectory", return_value={"clean": True, "hit_count": 0, "hits": []}):
        res_lem = bench_runner.run_openphysics_arm(
            task_id="jd-task",
            arm="lemmata",
            run_id="r-seed",
            benchmarks_root=tmp_path / "bench_seed",
            dataset_dir=ds,
            opb_python=Path(sys.executable),
            skip_post_passes=True,
            seed="2",
            slurm_host="cluster-alias",
            slurm_account="acct123",
            slurm_partition="short",
            slurm_scratch="/scratch/bench",
            slurm_user="testuser",
        )
    assert res_lem["seed"] == "2"
    assert res_lem["slurm_cleanup"] == {"attempted": True, "ok": True}
    arm_dir = tmp_path / "bench_seed" / "runs" / "r-seed" / "jd-task" / "lemmata-s2"
    assert (arm_dir / "result.json").is_file()
    done_status = json.loads((arm_dir / "status.json").read_text(encoding="utf-8"))
    assert done_status["seed"] == "2"
    assert done_status["slurm_run_tag"] == res_lem["slurm_run_tag"]
    lem_cfg = load_lemmata_config(workspace_config_path(Path(res_lem["workspace_dir"])))
    assert "cluster-alias" in lem_cfg.hosts
    assert lem_cfg.hosts["cluster-alias"].scheduler == "slurm"
    assert lem_cfg.hosts["cluster-alias"].work_root == f"/scratch/bench/{res_lem['slurm_run_tag']}"
    assert lem_cfg.hosts["cluster-alias"].scratch_root == f"/scratch/bench/{res_lem['slurm_run_tag']}"
    assert len(cleaned_tags) == 1
    assert cleaned_tags[0][0] == "cluster-alias"
    assert cleaned_tags[0][1] == "testuser"


@pytest.mark.unit
def test_agy_runner_streams_prompt_via_stdin_without_argv_leak(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from benchmarks.common.agy_runner import build_agy_command

    secret = "CANARY-SECRET-PROMPT-XYZ"
    argv = build_agy_command(secret, model="gemini-4-neon-low", timeout_s=30.0)
    assert "-p=" in argv
    assert "--input-format" in argv
    assert argv[argv.index("--input-format") + 1] == "stream-json"
    assert all(secret not in part for part in argv)

    real_popen = subprocess.Popen

    def fake_popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        assert kwargs.get("stdin") == subprocess.PIPE
        assert all(secret not in part for part in cmd)
        helper = (
            "import json, sys\n"
            "raw = sys.stdin.read()\n"
            "print(json.dumps({'event': 'result', 'result': {'status': 'SUCCESS', 'response': raw}}))\n"
        )
        return real_popen(
            [sys.executable, "-c", helper],
            cwd=kwargs.get("cwd"),
            env=kwargs.get("env"),
            stdin=kwargs.get("stdin"),
            stdout=kwargs.get("stdout"),
            stderr=kwargs.get("stderr"),
            start_new_session=kwargs.get("start_new_session", False),
        )

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    res = run_agy(secret, cwd=tmp_path, model="gemini-4-neon-low", timeout_s=15.0)
    assert res.exit_code == 0
    assert all(secret not in part for part in res.argv)
    payload = json.loads(res.assistant_text)
    assert payload == {"event": "user", "message": {"content": secret}}


@pytest.mark.unit
def test_agy_runner_times_out_cleanly_when_stalled_child_never_reads_large_stdin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import benchmarks.common.agy_runner as agy_runner_mod

    over_pipe_buffer_prompt_bytes = 262_144
    real_popen = subprocess.Popen

    def stalled_popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        return real_popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=kwargs.get("cwd"),
            env=kwargs.get("env"),
            stdin=kwargs.get("stdin"),
            stdout=kwargs.get("stdout"),
            stderr=kwargs.get("stderr"),
            start_new_session=kwargs.get("start_new_session", False),
        )

    monkeypatch.setattr(subprocess, "Popen", stalled_popen)
    real_monotonic = agy_runner_mod.time.monotonic
    start_m = real_monotonic()

    def _fast_monotonic() -> float:
        elapsed = real_monotonic() - start_m
        return start_m + (elapsed * 100.0 if elapsed > 0.2 else elapsed)

    monkeypatch.setattr(agy_runner_mod.time, "monotonic", _fast_monotonic)
    large_prompt = "X" * over_pipe_buffer_prompt_bytes
    t0_wall = real_monotonic()
    res_to = run_agy(large_prompt, cwd=tmp_path, model="gemini-4-neon-low", timeout_s=0.1)
    assert res_to.timed_out is True
    assert real_monotonic() - t0_wall < 5.0


@pytest.mark.unit
def test_openphysics_adapter_honors_check_timeout_above_600s(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset_dir = tmp_path / "ds_to"
    tdir = _make_fake_opb_dataset(dataset_dir, task_id="long-check")
    (tdir / "tests" / "judge.json").write_text(
        json.dumps({"points": "anchors", "check_timeout_sec": 1800}),
        encoding="utf-8",
    )
    adapter = OpenPhysicsAdapter(python_bin=sys.executable)
    assert adapter.max_grade_timeout_s == pytest.approx(3600.0)
    task = adapter.load_tasks(dataset_dir, ["long-check"])[0]
    sandbox = tmp_path / "sb_to"
    (sandbox / "submission").mkdir(parents=True)

    seen_timeouts: list[float | None] = []

    class FakeProc:
        pid = 12345
        returncode = 0

        def communicate(self, timeout: float | None = None) -> tuple[str, str]:
            seen_timeouts.append(timeout)
            return json.dumps({"valid": True, "score": 100.0, "milestone": "L4"}) + "\n", ""

    monkeypatch.setattr(
        "benchmarks.adapters.openphysics.subprocess.Popen",
        lambda *args, **kwargs: FakeProc(),
    )
    grade = adapter.grade(task, sandbox, dataset_dir)
    assert grade.passed is True
    assert grade.score == pytest.approx(100.0)

    (tdir / "tests" / "judge.json").write_text(json.dumps({"points": "anchors"}), encoding="utf-8")
    task_default = adapter.load_tasks(dataset_dir, ["long-check"])[0]
    adapter.grade(task_default, sandbox, dataset_dir)

    (tdir / "tests" / "judge.json").write_text(
        json.dumps({"points": "anchors", "check_timeout_sec": 99999}), encoding="utf-8"
    )
    task_clamped = adapter.load_tasks(dataset_dir, ["long-check"])[0]
    adapter.grade(task_clamped, sandbox, dataset_dir)
    assert seen_timeouts == [1800.0, 600.0, 3600.0]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("stdout_result", "stderr_line", "child_rc", "expect_timed_out", "expect_rc"),
    [
        (
            {"status": "SUCCESS", "response": "partial"},
            'AGY_ERROR: {"status":"DEADLINE_EXCEEDED","reason":"print_timeout"}\n',
            0,
            True,
            124,
        ),
        (
            {"status": "SUCCESS", "response": "partial"},
            'AGY_ERROR: {"reason": "print_timeout"}\n',
            0,
            True,
            124,
        ),
        (
            {"status": "SUCCESS", "response": "partial"},
            "[agy] print timeout after 10s; stopping stream\n",
            0,
            True,
            124,
        ),
        (
            {"status": "SUCCESS", "finished_reason": "print_timeout", "response": "partial"},
            "",
            0,
            True,
            124,
        ),
        (
            {"status": "ERROR", "response": ""},
            "DEADLINE_EXCEEDED\n",
            3,
            True,
            3,
        ),
        (
            {"status": "SUCCESS", "response": "partial"},
            "warn: upstream RPC returned DEADLINE_EXCEEDED, retried ok\n",
            0,
            False,
            0,
        ),
    ],
)
def test_run_agy_detects_stream_json_print_timeout_even_when_exit_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stdout_result: dict[str, Any],
    stderr_line: str,
    child_rc: int,
    expect_timed_out: bool,
    expect_rc: int,
) -> None:
    import benchmarks.common.agy_runner as agy_runner_mod

    stdout_line = json.dumps({"event": "result", "result": stdout_result}) + "\n"
    script = tmp_path / "fake_agy.py"
    script.write_text(
        "import sys\n"
        "sys.stdin.read()\n"
        f"sys.stdout.write({stdout_line!r})\n"
        "sys.stdout.flush()\n"
        f"sys.stderr.write({stderr_line!r})\n"
        "sys.stderr.flush()\n"
        f"raise SystemExit({child_rc})\n",
        encoding="utf-8",
    )
    orig_popen = subprocess.Popen

    def _fake_popen(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        return orig_popen([sys.executable, str(script)], **kwargs)

    monkeypatch.setattr(agy_runner_mod.subprocess, "Popen", _fake_popen)
    res = agy_runner_mod.run_agy("hello", cwd=tmp_path, timeout_s=10.0)
    assert res.timed_out is expect_timed_out
    assert res.exit_code == expect_rc


@pytest.mark.unit
def test_discover_workspace_figures_and_telemetry_ignore_third_party_python_dirs(
    tmp_path: Path,
) -> None:
    from benchmarks.common.sandbox import collect_lemmata_telemetry, discover_workspace_figures

    (tmp_path / "figs").mkdir()
    (tmp_path / "figs" / "signal.png").write_bytes(b"png")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "plot_signal.py").write_text("print('ok')\n", encoding="utf-8")
    for bad in (
        tmp_path / "scratch" / "venv" / "lib" / "site-packages" / "scipy" / "dots.png",
        tmp_path / "scratch" / "pydeps" / "scipy" / "dots.png",
        tmp_path / "scratch" / "deps" / "numpy" / "icon.png",
        tmp_path / "scratch" / "dist-packages" / "pkg" / "icon.png",
        tmp_path / "scratch" / "alt_env" / "dots.png",
    ):
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(b"png")
    (tmp_path / "scratch" / "deps" / "numpy-2.1.0.dist-info").mkdir(parents=True)
    (tmp_path / "scratch" / "alt_env" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (tmp_path / "scratch" / "alt_env" / "plot_vendor.py").write_text(
        "import matplotlib.pyplot as plt\nplt.plot([1, 2])\nplt.savefig('dots.png')\n",
        encoding="utf-8",
    )
    assert discover_workspace_figures(tmp_path) == ["figs/signal.png"]
    telemetry = collect_lemmata_telemetry(tmp_path, include_audit=True)
    findings = telemetry.get("plot_lint", {}).get("findings", [])
    assert all("alt_env" not in str(f.get("file", "")) for f in findings)
