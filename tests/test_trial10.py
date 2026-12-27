"""Offline Trial 10 checks. Never contact a model, SSH host or remote service."""

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("alternate", [False, True])
def test_prepare_matched_cases_without_old_results(
    tmp_path: Path, alternate: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from evals.trial10 import SUMMARY, prepare, research_request, seed_files

    question = "Compare the two couplings at fixed detuning." if alternate else research_request()
    notes = tmp_path / "reference.md"
    notes.write_text("Check resolution.")
    out = tmp_path / "block"
    options = dict(
        worker=tmp_path / "worker.md", numerics=notes if alternate else None, request=question
    )
    prepare(out, **options)
    prompts = [(out / arm / "brief.md").read_text() for arm in "ABC"]
    original, summaries, reviewed = prompts
    assert original.endswith(question + "\n") and SUMMARY not in original
    assert "first failure if observed" in original and "tail above each cutoff" in original
    assert summaries == reviewed and summaries.count(SUMMARY) == 1
    assert summaries.replace(SUMMARY + "\n\n", "") == original
    for arm in "ABC":
        case = out / arm
        manifest = json.loads((case / "case.json").read_text())
        ws = case / "workspace"
        assert seed_files(ws) == manifest["seed_files"] == seed_files(out / "A/workspace")
        assert (ws / ".agents/numerics.md").exists() == alternate
        assert (ws / ".research/run-stdout").is_dir()
        assert [p.name for p in (ws / "knowledge/claims").iterdir()] == ["Q-01.md"]
        assert not (ws / "runs").exists() and not (ws / "scripts").exists()
    (out / "B/workspace/knowledge/claims/Q-01.md").write_text("changed")
    assert (out / "C/workspace/knowledge/claims/Q-01.md").read_text() != "changed"
    with pytest.raises(FileExistsError):
        prepare(out, **options)


@pytest.fixture
def prepared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    import sys

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from evals.trial10 import prepare

    out = tmp_path / "three cases"
    prepare(out, worker=tmp_path / "worker.md", numerics=None, request="What is the peak?")
    # Fake executables are the only commands on PATH, even if a real client is installed.
    monkeypatch.setenv("PATH", str(tmp_path))
    (tmp_path / "python3").symlink_to(sys.executable)
    wrapper = tmp_path / "bwrap"
    wrapper.write_text("#!/usr/bin/env python3\n" + FAKE_BWRAP)
    wrapper.chmod(0o700)
    for name in ("codex", "agy"):
        fake = tmp_path / name
        fake.write_text("#!/usr/bin/env python3\n" + FAKE_CLIENT)
        fake.chmod(0o700)
    return out


FAKE_BWRAP = r"""
import os, sys
from pathlib import Path
args = sys.argv[1:]
prefix = args[:args.index("--")]
command = args[args.index("--")+1:]
cwd = str(Path.cwd())
block = str(Path.cwd().parent.parent.parent)
probe = command[0] == "/bin/sh"
schema = command[-2] if probe else command[command.index("--json-schema")+1]
assert prefix[prefix.index("--tmpfs")+1] == block
assert prefix[prefix.index("--remount-ro")+1] == block
mounts = [prefix[i+1:i+3] for i, arg in enumerate(prefix) if arg == "--ro-bind"]
assert mounts == [[cwd, cwd], [schema, schema]]
if probe:
    assert command[-3] == "check-review" and schema.endswith("/brief.md")
    sys.exit(1 if os.environ.get("FAKE_RESULT") == "no-namespaces" else 0)
os.environ["REVIEW_SANDBOX"] = "1"
os.execvp(command[0], command)
"""

FAKE_CLIENT = r"""
import json, os, sys, time
from pathlib import Path
args = sys.argv
neon = Path(args[0]).name == "agy"
mode = os.environ.get("FAKE_RESULT", "correct")
claims = Path("knowledge/claims")

def record(name, text, priority="supporting"):
    (claims / f"{name}.md").write_text(f"---\nid: {name}\nkind: numeric\ntitle: Peak\npriority: {priority}\nstatus: proposed\n---\n{text}")

schema = json.loads(Path(args[args.index("--json-schema")+1]).read_text()) if neon else {}
review = "checks" in schema.get("required", [])
if neon and not review:
    assert schema["required"] == ["answer"]
if review:
    assert neon and os.environ["REVIEW_SANDBOX"] == "1" and "--sandbox" in args
    assert args[args.index("--model")+1] == "gemini-4-neon-xhigh"
    permissions = json.loads(args[args.index("--settings")+1])["permissions"]
    assert all(p.startswith("read_file(") for p in permissions["allow"])
    assert "mcp(*)" in permissions["deny"]
    assert "checks" in json.loads(Path(args[args.index("--json-schema")+1]).read_text())["required"]
    assert not list(Path().rglob("*.jsonl"))
    recheck = Path("draft").is_dir()
    original = Path("draft") if recheck else Path()
    assert (original / "answer.md").read_text() == "peak = 7"
    assert 'writer transcript' not in args[-1] and 'What is the peak?' in args[-1]
    assert (original / "runs/values.json").read_text() == "[3, 9, 7]"
    targets = ["answer", "C-01"]
    if recheck:
        assert "draft/" in args[-1] and "The middle value is 9." not in args[-1]
        assert Path("runs/values.json").read_text() == "[3, 9, 7, 1]"
        assert Path("answer.md").read_text().startswith("peak = 9")
        targets.extend(["C-02", "C-03", "C-04"])
        assert all(f'"{t}"' in args[-1] for t in targets)
        mode = mode.removeprefix("recheck-") if mode.startswith("recheck-") else "clean"
    if mode == "timeout":
        time.sleep(60)
    if mode == "failed":
        sys.exit(4)
    outcome = "supported" if mode == "clean" else "error"
    if mode == "uncertain":
        outcome = "unresolved"
    evidence = "Minimum is 1, not 3." if mode == "wrong" else "The middle value is 9."
    checks = [dict(target=t, outcome=outcome, evidence=evidence) for t in targets]
    if mode == "claim":
        for check in checks:
            check["outcome"] = "error" if check["target"] == "C-01" else "supported"
    if mode == "duplicate":
        checks[-1] = checks[0]
    if mode == "empty":
        checks[-1]["evidence"] = " "
    answer = json.dumps({"checks":checks[:1] if mode == "missing" else checks})
    if mode == "malformed":
        answer = "looks good"
elif "Draft:" in args[-1]:
    if Path.cwd().parent.name == "D":
        assert "Objections:" not in args[-1] and "The middle value is 9." not in args[-1]
    else:
        assert "The middle value is 9." in args[-1]
    assert "peak = 7" in args[-1]
    print(json.dumps({"ignored": "writer transcript"}))
    answer = "peak = 9"
    if mode == "recheck-wrong":
        answer += ", minimum = 3"
    record("C-01", "Peak is 9.")
    (claims / "C-02.md").unlink()
    record("C-03", "Four samples.")
    record("C-04", answer)
    Path("runs/values.json").write_text("[3, 9, 7, 1]")
else:
    print(json.dumps({"ignored": "writer transcript"}))
    Path("runs").mkdir()
    Path("runs/values.json").write_text("[3, 9, 7]")
    record("C-01", "Peak is 7.", "core")
    record("C-02", "Old estimate.")
    record("C-03", "Three samples.")
    record("C-05", "Unchanged supporting claim.")
    answer = "peak = 7"
if neon:
    result = {"status":"SUCCESS","response":answer, "usage":{"input_tokens":101}}
    if review and mode != "malformed":
        result["structured_output"] = json.loads(answer)
        result["response"] = "Finished."
    elif not review:
        result["response"] = "Working on the calculations.\n" + answer
        if mode != "no-final":
            result["structured_output"] = {"answer": answer}
    print(json.dumps({"event":"result","result":result}))
else:
    Path(args[args.index("--output-last-message")+1]).write_text(answer)
    print(json.dumps({"type":"turn.completed","usage":{"input_tokens":101}}))
"""


@pytest.mark.parametrize("writer", ["neon", "astra"])
@pytest.mark.parametrize("arm", ["A", "B", "C"])
def test_single_case_keeps_original_and_only_reviews_c(
    prepared: Path, writer: str, arm: str
) -> None:
    from evals.trial10_run import run

    case = prepared / arm
    run(case, writer, "fake", 15)
    results = case / "results"
    status = json.loads((results / "status.json").read_text())
    assert status["status"] == "completed"
    assert (results / "draft-evidence/runs/values.json").read_text() == "[3, 9, 7]"
    assert (results / "draft-evidence/answer.md").read_text() == "peak = 7"
    assert (results / "review.json").exists() == (arm == "C")
    assert (results / "revision.json").exists() == (arm == "C")
    assert (results / "recheck.json").exists() == (arm == "C")
    if arm == "C":
        assert status["review_model"] == "gemini-4-neon-xhigh"
        assert status["review"] == "objections"
        assert status["recheck"] == "no_objections"
        assert status["recheck_targets"] == ["answer", "C-01", "C-02", "C-03", "C-04"]
        assert (results / "revised-evidence/answer.md").read_text() == "peak = 9"
        assert (results / "answer.md").read_text() == "peak = 9\n"
        assert json.loads((results / "review.json").read_text())["usage"]["input_tokens"] == 101
    else:
        assert status["review"] == "not_requested"
        assert (results / "answer.md").read_text() == "peak = 7\n"
    assert not (prepared / ("B" if arm == "A" else "A") / "results").exists()
    with pytest.raises(FileExistsError):
        run(case, writer, "fake", 15)


@pytest.mark.parametrize("mode", ["clean", "missing", "malformed", "failed", "timeout"])
def test_review_boundaries(prepared: Path, mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", mode)
    case = prepared / "C"
    results = case / "results"
    if mode == "clean":
        run(case, "astra", "fake", 15)
        assert json.loads((results / "status.json").read_text())["review"] == "no_objections"
        assert (results / "answer.md").read_text() == "peak = 7\n"
    else:
        with pytest.raises((ValueError, RuntimeError)):
            run(case, "astra", "fake", 1.5 if mode == "timeout" else 15)
        report = json.loads((results / "status.json").read_text())
        assert report["review"] == report["status"] == "incomplete"
        assert not (results / "answer.md").exists()
        if mode == "timeout":
            assert json.loads((results / "review.json").read_text())["exit_code"] == 124
    assert not (results / "revision.json").exists()
    assert not (results / "recheck.json").exists()


@pytest.mark.parametrize("mode, verdict", [("wrong", "objections"), ("uncertain", "unresolved")])
def test_recheck_is_advisory_and_final(
    prepared: Path, monkeypatch: pytest.MonkeyPatch, mode: str, verdict: str
) -> None:
    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", f"recheck-{mode}")
    case = prepared / "C"
    results = case / "results"
    run(case, "neon", "fake", 15)
    report = json.loads((results / "status.json").read_text())
    assert report["status"] == "completed"
    assert report["recheck"] == verdict
    if mode == "wrong":
        assert (results / "answer.md").read_text() == "peak = 9, minimum = 3\n"
        assert "Minimum is 1" in (results / "recheck.md").read_text()


@pytest.mark.parametrize(
    "mode", ["missing", "duplicate", "empty", "malformed", "failed", "timeout"]
)
def test_invalid_recheck_retains_both_snapshots(
    prepared: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", f"recheck-{mode}")
    case = prepared / "C"
    results = case / "results"
    with pytest.raises((ValueError, RuntimeError)):
        run(case, "astra", "fake", 2 if mode == "timeout" else 15)
    report = json.loads((results / "status.json").read_text())
    assert report["review"] == "objections"
    assert report["recheck"] == report["status"] == "incomplete"
    if mode == "timeout":
        assert json.loads((results / "recheck.json").read_text())["exit_code"] == 124
    assert (results / "draft-evidence/answer.md").read_text() == "peak = 7"
    assert (results / "revised-evidence/answer.md").read_text() == "peak = 9"
    assert not (results / "answer.md").exists()


def test_phase_deadlines_reserve_time_and_carry_savings_forward(
    prepared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time
    from types import SimpleNamespace

    from evals import trial10_run

    run_client = trial10_run.run_agent_subprocess
    timeouts = []
    elapsed = 0

    def timed_client(argv, cwd, env, timeout):
        nonlocal elapsed
        if "check-review" not in argv:
            timeouts.append(timeout)
            elapsed += 10
        return run_client(argv, cwd, env, timeout)

    monkeypatch.setattr(
        trial10_run, "time", SimpleNamespace(time=time.time, monotonic=lambda: elapsed)
    )
    monkeypatch.setattr(trial10_run, "run_agent_subprocess", timed_client)
    monkeypatch.setenv("FAKE_RESULT", "uncertain")
    case = prepared / "C"
    trial10_run.run(case, "astra", "fake", 100)
    assert timeouts == [60, 65, 70, 70]
    results = case / "results"
    assert json.loads((results / "status.json").read_text())["review"] == "unresolved"
    draft = (results / "draft.prompt").read_text()
    assert "pilot" in draft and "12.0 seconds" in draft


def test_preview_and_contaminated_inputs(prepared: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from evals.trial10_run import main

    case = prepared / "B"
    monkeypatch.setattr(sys, "argv", ["trial10_run", str(case), "--writer", "neon"])
    main()
    assert not (case / "results").exists()
    (case / "workspace/old-results.md").write_text("old results")
    with pytest.raises(ValueError, match="Unexpected file"):
        main()
    (case / "brief.md").write_text("new request")
    with pytest.raises(ValueError, match="input changed"):
        main()


def test_review_requires_isolation_before_drafting(prepared: Path) -> None:
    from evals.trial10_run import run

    (prepared.parent / "bwrap").unlink()
    with pytest.raises(RuntimeError, match="Bubblewrap"):
        run(prepared / "C", "astra", "fake", 15)
    assert not (prepared / "C/results").exists()


def test_unusable_sandbox_stops_before_drafting(
    prepared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", "no-namespaces")
    with pytest.raises(RuntimeError, match="isolation"):
        run(prepared / "C", "neon", "fake", 15)
    assert not (prepared / "C/results").exists()


def test_control_gets_the_same_draft_and_time_without_the_critique(
    prepared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time
    from types import SimpleNamespace

    from evals import trial10_run

    monkeypatch.setattr(trial10_run, "time", SimpleNamespace(time=time.time, monotonic=lambda: 0))
    original, control = prepared / "C", prepared / "D"
    (original / "workspace/.local").mkdir()
    (original / "workspace/.local/private").write_text("cache")
    trial10_run.run(original, "neon", "fake", 30, save_control=True)
    assert not (control / "results").exists()
    assert not (control / "workspace/.local").exists()
    assert not list(control.rglob("review.*"))
    assert (control / "draft.md").read_text() == "peak = 7"
    assert (control / "workspace/runs/values.json").read_text() == "[3, 9, 7]"
    assert (original / "workspace/runs/values.json").read_text() == "[3, 9, 7, 1]"
    assert (control / "workspace/.research/events.jsonl").is_file()
    for writer, budget in (("astra", None), ("neon", 999)):
        with pytest.raises(ValueError, match="original writer"):
            trial10_run.run(control, writer, "fake", budget)
    trial10_run.run(control, "neon", "fake", None)
    results = control / "results"
    status = json.loads((results / "status.json").read_text())
    assert status["review"] == "not_requested" and status["recheck"] == "no_objections"
    assert not (results / "draft.jsonl").exists() and not (results / "review.jsonl").exists()
    assert (results / "revision.prompt").read_text() == (
        (original / "results/revision.prompt").read_text().split("\nAssess each objection")[0]
    )
    assert (results / "draft-evidence/answer.md").read_bytes() == (
        original / "results/draft-evidence/answer.md"
    ).read_bytes()


def test_matched_rewrite_requires_an_unchanged_draft(prepared: Path) -> None:
    from evals.trial10_run import run

    run(prepared / "C", "astra", "fake", 15, save_control=True)
    (prepared / "D/draft.md").write_text("peak = 9")
    with pytest.raises(ValueError, match="draft.md"):
        run(prepared / "D", "astra", "fake", None)
    assert not (prepared / "D/results").exists()


def test_transcript_keeps_observed_usage_separate_from_argument_bytes(
    prepared: Path,
) -> None:
    from evals.trial10_run import transcript

    log = prepared / "provider.jsonl"
    arguments = {"claims": [{"summary": "Δ = 1 MHz"}]}
    params = {"ToolName": "record_claims", "Arguments": arguments}
    for neon, item in [
        (
            True,
            {
                "step_update": {
                    "step_type": "tool",
                    "state": "DONE",
                    "tool_info": {"parameters": params},
                }
            },
        ),
        (
            False,
            {
                "type": "item.completed",
                "item": {"type": "mcp_tool_call", "tool": "record_claims", "arguments": arguments},
            },
        ),
    ]:
        log.write_text(json.dumps(item) + "\n")
        _, stats = transcript(log, neon=neon)
        assert stats["usage"] is None
        assert stats["observed_calls"] == 1
        assert stats["observed_record_argument_bytes"] == len(
            json.dumps(arguments, ensure_ascii=False).encode()
        )
        assert not stats["terminal_success"]


def test_objection_on_a_claim_is_visible_even_if_answer_passes(
    prepared: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lemmata_cli.workbench_service import WorkbenchService

    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", "recheck-claim")
    case = prepared / "C"
    run(case, "neon", "fake", 15)
    results = case / "results"
    status = json.loads((results / "status.json").read_text())
    assert status["status"] == "completed"
    assert status["open_findings"] == {"C-01": "error"}
    assert (results / "answer.md").read_text() == "peak = 9\n"
    assert "C-01" in (results / "reviewed-answer.md").read_text()
    ws = case / "workspace"
    service = WorkbenchService(ws)

    def node():
        return next(n for n in service.get_knowledge_graph()["nodes"] if n["id"] == "C-01")

    assert node()["review_finding"]["outcome"] == "error"
    assert node()["status"] == "proposed"
    item = next(i for g in service.get_knowledge_feed()["groups"] for i in g["items"] if i["id"] == "C-01")
    assert item["review_finding"] == node()["review_finding"]
    claim = ws / "knowledge/claims/C-01.md"
    claim.write_text(claim.read_text().replace("Peak is 9.", "Peak after a new check."))
    assert not node().get("review_finding")


def test_published_review_follows_claim_revision(tmp_path: Path) -> None:
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_core import ClaimNode, EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine

    engine = KnowledgeGraphEngine(tmp_path)
    claim = engine.upsert_node(
        ClaimNode(id="C-01", title="Operating range", statement="Upper bound 3.", kind="numeric")
    )
    cycle = engine.begin_review_cycle()
    assert engine.publish_reviewed_claim(
        claim.id, claim.semantic_sha256(), cycle,
        status=EpistemicStatus.PROPOSED, rationale="Missing lower endpoint.",
    )
    engine.finish_review_cycle(cycle)
    service = WorkbenchService(tmp_path)
    finding = service.get_knowledge_graph()["nodes"][0]["review_finding"]
    assert finding == {"outcome": "unresolved", "evidence": "Missing lower endpoint."}
    assert "Open review [C-01]" in service._format_first_turn_header()
    engine.upsert_node(claim.model_copy(update={"statement": "Upper bound 4."}))
    assert not service.get_knowledge_graph()["nodes"][0].get("review_finding")

def test_progress_alone_cannot_become_an_answer(prepared: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from evals.trial10_run import run

    monkeypatch.setenv("FAKE_RESULT", "no-final")
    case = prepared / "A"
    with pytest.raises(RuntimeError, match="Empty response"):
        run(case, "neon", "fake", 15)
    assert "Working on the calculations" in (case / "results/draft.jsonl").read_text()
    assert not (case / "results/answer.md").exists()
