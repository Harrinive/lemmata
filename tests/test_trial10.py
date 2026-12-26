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
    for name in ("codex", "agy"):
        fake = tmp_path / name
        fake.write_text("#!/usr/bin/env python3\n" + FAKE_CLIENT)
        fake.chmod(0o700)
    return out


FAKE_CLIENT = r"""
import json, os, sys, time
from pathlib import Path
args = sys.argv
neon = Path(args[0]).name == "agy"
mode = os.environ.get("FAKE_RESULT", "correct")
if "--output-schema" in args:
    assert "--no-read-memories" in args and "--no-subagents" in args
    assert args[args.index("--sandbox")+1] == "read-only"
    assert not any("mcp_servers" in s for s in args)
    assert Path("answer.md").read_text() == "peak = 7"
    assert 'writer transcript' not in args[-1] and 'What is the peak?' in args[-1]
    assert Path("runs/values.json").read_text() == "[3, 9, 7]"
    if mode == "timeout":
        time.sleep(60)
    if mode == "failed":
        sys.exit(4)
    outcome = "supported" if mode == "clean" else "error"
    checks = [dict(target=t, outcome=outcome, evidence="The middle value is 9.") for t in ["answer", "C-01"]]
    answer = json.dumps({"checks":checks[:1] if mode == "missing" else checks})
    if mode == "malformed":
        answer = "looks good"
elif "Objections:" in args[-1]:
    assert "The middle value is 9." in args[-1]
    assert "peak = 7" in args[-1]
    answer = "peak = 9"
    Path("runs/values.json").write_text("[3, 9, 7, 1]")
else:
    print(json.dumps({"ignored": "writer transcript"}))
    Path("runs").mkdir()
    Path("runs/values.json").write_text("[3, 9, 7]")
    Path("knowledge/claims/C-01.md").write_text("---\nid: C-01\nkind: numeric\ntitle: Peak\npriority: core\nstatus: proposed\n---\nPeak is 7.")
    answer = "peak = 7"
if neon:
    print(json.dumps({"event":"result","result":{"status":"SUCCESS","response":answer}}))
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
    if arm == "C":
        assert status["review"] == "revised_unreviewed"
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
