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
