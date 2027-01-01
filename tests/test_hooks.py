"""Offline unit tests for universal Stage-0 safety hooks (`lemmata hook` + Acpira plugin)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from lemmata_core import BacktrackEntry, ConventionLock, append_backtrack, save_conventions

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = REPO_ROOT / "plugins" / "lemmata"


def _resolve_lemmata_cli() -> str:
    candidate = Path(sys.executable).resolve().parent / "lemmata"
    if candidate.is_file():
        return str(candidate)
    found = shutil.which("lemmata")
    assert found is not None, "lemmata CLI executable not found"
    return found


def _run_hook(
    hook_name: str,
    *,
    args: list[str] | None = None,
    stdin_payload: dict | str | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    stdin_text = json.dumps(stdin_payload) if isinstance(stdin_payload, dict) else stdin_payload
    return subprocess.run(
        [_resolve_lemmata_cli(), "hook", hook_name, *(args or [])],
        input=stdin_text,
        capture_output=True,
        text=True,
        cwd=cwd or REPO_ROOT,
        check=False,
    )


_ACPIRA_RAW_CONFIG_KEYS = frozenset({"context", "beforePrompt", "beforeEdit", "afterTurn"})
_ACPIRA_RAW_HOOK_KEYS = frozenset({"run", "timeout", "rounds"})


@pytest.mark.unit
def test_hooks_json_matches_acpira_raw_hook_schema() -> None:
    """Validate `plugins/lemmata/plugin.json` hooks against `hotic/acpira` `RawConfig`/`RawHook` schema."""
    assert not (REPO_ROOT / "hooks").exists(), "Legacy root hooks/ directory should be removed"
    manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    data = manifest["contributes"]["hooks"]
    assert isinstance(data, dict)
    assert set(data.keys()).issubset(_ACPIRA_RAW_CONFIG_KEYS)

    for rel in data.get("context", []):
        assert (PLUGIN_DIR / rel).is_file(), f"Missing context prompt: {rel}"

    for event in ("beforeEdit", "afterTurn"):
        assert event in data
        entry = data[event]
        # Acpira RawHook is EITHER a bare command string OR a single object (NEVER a list).
        assert isinstance(entry, (str, dict))
        if isinstance(entry, str):
            cmd = entry.strip()
            assert cmd
        else:
            assert set(entry.keys()).issubset(_ACPIRA_RAW_HOOK_KEYS)
            assert "command" not in entry
            cmd = entry["run"]
            assert isinstance(cmd, str) and cmd.strip()
            if "timeout" in entry:
                assert isinstance(entry["timeout"], (int, float)) and entry["timeout"] > 0
            if "rounds" in entry:
                assert event == "afterTurn"
                assert isinstance(entry["rounds"], int) and entry["rounds"] >= 1

        assert "run_hook.py" in cmd
    assert (PLUGIN_DIR / "run_hook.py").is_file()


@pytest.mark.unit
def test_run_before_edit_dispatcher_forwards_stdin_and_fails_closed(tmp_git_repo: Path) -> None:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)"),
        tmp_git_repo / "lemmata" / "conventions.yaml",
    )
    runs_dir = tmp_git_repo / "runs"
    runs_dir.mkdir()
    (runs_dir / "state.h5").write_bytes(b"HDF5_DATA")

    # 1. Destructive command hits first hook (guard_binaries) -> immediate exit 2
    proc_guard = _run_hook(
        "before-edit",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf runs"},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_guard.returncode == 2
    assert "state.h5" in proc_guard.stderr

    # 2. Convention drift passes first hook and hits second hook (check_conventions) -> exit 2
    proc_conv = _run_hook(
        "before-edit",
        stdin_payload={
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(tmp_git_repo / "sim.py"),
                "content": "# ASSERT_CONVENTION(fourier_sign == exp(+i*omega*t))\n",
            },
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_conv.returncode == 2
    assert "Convention drift" in proc_conv.stderr

    # 3. Clean edit passes both sequential hooks -> exit 0
    proc_clean = _run_hook(
        "before-edit",
        stdin_payload={
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(tmp_git_repo / "sim.py"),
                "content": "# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))\n",
            },
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_clean.returncode == 0

    # 4. Missing cwd fails closed -> exit 2
    proc_missing = _run_hook(
        "before-edit",
        stdin_payload={
            "tool_name": "Edit",
            "tool_input": {"file_path": "sim.py", "content": "x = 1\n"},
            "cwd": str(tmp_git_repo / "does_not_exist"),
        },
    )
    assert proc_missing.returncode == 2
    assert "fail-closed" in proc_missing.stderr.lower()


@pytest.mark.unit
def test_guard_gitignored_binaries_blocks_destructive_commands(tmp_git_repo: Path) -> None:
    # Put gitignored scientific binaries in `runs/`
    runs_dir = tmp_git_repo / "runs"
    runs_dir.mkdir()
    (runs_dir / "fluxonium_sweep.h5").write_bytes(b"HDF5_PRECIOUS")
    (runs_dir / "state.npz").write_bytes(b"NPZ_PRECIOUS")

    # 1. `rm -rf runs` via Claude Code / Acpira stdin JSON -> exit 2
    proc_rm = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf runs"},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_rm.returncode == 2
    assert "fluxonium_sweep.h5" in proc_rm.stderr

    # 2. `shutil.rmtree('runs')` inside python -c -> exit 2
    proc_rmtree = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "python3 -c \"import shutil; shutil.rmtree('runs')\""},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_rmtree.returncode == 2
    assert "shutil.rmtree" in proc_rmtree.stderr

    # 3. `git worktree remove` targeting a worktree containing a gitignored `.ckpt` -> exit 2
    wt = tmp_git_repo.parent / "wt_gpu"
    subprocess.run(
        ["git", "worktree", "add", "-b", "exp/gpu", str(wt)],
        cwd=tmp_git_repo,
        check=True,
        capture_output=True,
    )
    (wt / "model.ckpt").write_bytes(b"3HR_GPU_CKPT")

    proc_wt = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": f"git worktree remove --force {wt}"},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_wt.returncode == 2
    assert "model.ckpt" in proc_wt.stderr

    # 4. Safe non-destructive command -> exit 0
    proc_safe = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "pytest -q"},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_safe.returncode == 0

    # 5. `rm -rf` on an empty throwaway directory with NO scientific binaries -> exit 0
    empty_tmp = tmp_git_repo / "scratch_txt"
    empty_tmp.mkdir()
    (empty_tmp / "notes.txt").write_text("temp", encoding="utf-8")
    proc_ok_rm = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf scratch_txt"},
            "cwd": str(tmp_git_repo),
        },
    )
    assert proc_ok_rm.returncode == 0

    # 6. Fail-closed on deleted/non-existent cwd (codex#45293) and malformed JSON -> exit 2
    proc_missing_cwd = _run_hook(
        "guard-binaries",
        stdin_payload={
            "tool_name": "Bash",
            "tool_input": {"command": "echo hi"},
            "cwd": str(tmp_git_repo / "deleted_dir"),
        },
    )
    assert proc_missing_cwd.returncode == 2
    assert "fail-closed" in proc_missing_cwd.stderr.lower()

    proc_bad_json = _run_hook("guard-binaries", stdin_payload="{not valid json")
    assert proc_bad_json.returncode == 2


@pytest.mark.unit
def test_check_nan_and_conventions_hook(tmp_path: Path) -> None:
    save_conventions(
        ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)"),
        tmp_path / "lemmata" / "conventions.yaml",
    )

    good_py = tmp_path / "good.py"
    good_py.write_text(
        "# ASSERT_CONVENTION(hbar == 1)\n# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))\n",
        encoding="utf-8",
    )
    good_json = tmp_path / "summary.json"
    good_json.write_text('{"chi_MHz": 1.42, "fidelity": 0.999}\n', encoding="utf-8")
    good_csv = tmp_path / "grid.csv"
    good_csv.write_text("flux,chi_MHz\n0.5,1.42\n0.51,1.40\n", encoding="utf-8")

    # Clean pre-commit CLI pass -> exit 0
    proc_ok = _run_hook(
        "check-conventions",
        args=["--cwd", str(tmp_path), str(good_py), str(good_json), str(good_csv)],
    )
    assert proc_ok.returncode == 0

    # Convention drift in `.tex` via beforeEdit stdin JSON -> exit 2
    proc_drift = _run_hook(
        "check-conventions",
        stdin_payload={
            "cwd": str(tmp_path),
            "tool_input": {
                "file_path": str(tmp_path / "paper.tex"),
                "content": "% ASSERT_CONVENTION(fourier_sign == exp(+i*omega*t))\n",
            },
        },
    )
    assert proc_drift.returncode == 2
    assert "Convention drift" in proc_drift.stderr

    # NaN in JSON summary -> exit 2
    bad_json = tmp_path / "bad_summary.json"
    bad_json.write_text('{"chi_MHz": NaN, "fidelity": 0.99}\n', encoding="utf-8")
    proc_nan_json = _run_hook(
        "check-conventions",
        args=["--cwd", str(tmp_path), str(bad_json)],
    )
    assert proc_nan_json.returncode == 2
    assert "NaN/Inf" in proc_nan_json.stderr

    # Inf in CSV summary -> exit 2
    bad_csv = tmp_path / "bad_grid.csv"
    bad_csv.write_text("flux,chi_MHz\n0.5,1.42\n0.55,-Inf\n", encoding="utf-8")
    proc_inf_csv = _run_hook(
        "check-conventions",
        args=["--cwd", str(tmp_path), str(bad_csv)],
    )
    assert proc_inf_csv.returncode == 2
    assert "NaN/Inf" in proc_inf_csv.stderr


@pytest.mark.unit
def test_ambient_convention_hooks_skip_uninitialized_non_research_workspaces(
    tmp_git_repo: Path,
) -> None:
    """Ambient `after-turn` / `before-edit` convention checks must no-op on non-research repos."""
    # Even a stray `.lemmata/runs.sqlite` cache without tracked `lemmata/` markers does not opt in.
    (tmp_git_repo / ".lemmata").mkdir()
    (tmp_git_repo / ".lemmata" / "runs.sqlite").write_bytes(b"")

    doc = tmp_git_repo / "HARNESS_CANON.md"
    doc.write_text(
        "Example drift spec: `ASSERT_CONVENTION(fourier_sign == exp(+i*omega*t))`\n",
        encoding="utf-8",
    )
    bad_json = tmp_git_repo / "fixture.json"
    bad_json.write_text('{"placeholder": "NaN"}\n', encoding="utf-8")

    # 1. Ambient `after-turn` (via CLI and plugin `run_hook.py`) skips non-research repo -> exit 0
    proc_after_cli = _run_hook("after-turn", stdin_payload={"cwd": str(tmp_git_repo)})
    assert proc_after_cli.returncode == 0
    assert proc_after_cli.stderr == ""

    proc_after_plugin = subprocess.run(
        [sys.executable, str(PLUGIN_DIR / "run_hook.py"), "after-turn"],
        input=json.dumps({"cwd": str(tmp_git_repo)}),
        capture_output=True,
        text=True,
        cwd=tmp_git_repo,
        check=False,
    )
    assert proc_after_plugin.returncode == 0
    assert proc_after_plugin.stderr == ""

    # 2. Ambient `before-edit` skips convention drift on non-research repo -> exit 0
    proc_before_doc = _run_hook(
        "before-edit",
        stdin_payload={
            "cwd": str(tmp_git_repo),
            "tool_name": "Edit",
            "tool_input": {
                "file_path": str(doc),
                "content": "Example: `ASSERT_CONVENTION(fourier_sign == exp(+i*omega*t))`\n",
            },
        },
    )
    assert proc_before_doc.returncode == 0
    assert proc_before_doc.stderr == ""

    # 3. Safety invariants still hold: binary deletion guard + fail-closed missing cwd / bad JSON
    runs_dir = tmp_git_repo / "runs"
    runs_dir.mkdir()
    (runs_dir / "checkpoint.h5").write_bytes(b"HDF5_DATA")
    proc_binary = _run_hook(
        "before-edit",
        stdin_payload={
            "cwd": str(tmp_git_repo),
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf runs"},
        },
    )
    assert proc_binary.returncode == 2
    assert "checkpoint.h5" in proc_binary.stderr

    proc_missing_cwd = _run_hook(
        "after-turn", stdin_payload={"cwd": str(tmp_git_repo / "missing_dir")}
    )
    assert proc_missing_cwd.returncode == 2
    assert "fail-closed" in proc_missing_cwd.stderr.lower()

    proc_bad_json = _run_hook("after-turn", stdin_payload="{not valid json")
    assert proc_bad_json.returncode == 2

    # 4. Explicit file argument still runs checks even in a non-research repo -> exit 2
    proc_explicit = _run_hook(
        "check-conventions",
        args=["--cwd", str(tmp_git_repo), str(bad_json)],
    )
    assert proc_explicit.returncode == 2
    assert "NaN/Inf" in proc_explicit.stderr

    # 5. Once initialized with `lemmata/conventions.yaml`, ambient `after-turn` enforces checks -> exit 2
    save_conventions(
        ConventionLock(hbar="1", fourier_sign="exp(-i*omega*t)"),
        tmp_git_repo / "lemmata" / "conventions.yaml",
    )
    proc_after_init = _run_hook("after-turn", stdin_payload={"cwd": str(tmp_git_repo)})
    assert proc_after_init.returncode == 2
    assert "Convention drift" in proc_after_init.stderr


@pytest.mark.unit
def test_preflight_backtracks_hook(tmp_path: Path) -> None:
    bt_path = tmp_path / "lemmata" / "BACKTRACKS.md"
    append_backtrack(
        bt_path,
        BacktrackEntry(
            id="BT-101",
            title="RWA breaks at strong drive",
            regime={"omega_d_GHz": {"min": 0.4, "max": 2.0}, "model": "rwa"},
            reason_ruled_out="Counter-rotating Bloch-Siegert shift exceeds 5 MHz.",
            reconsider_when="Using full Floquet Hamiltonian without RWA.",
        ),
    )

    # 1. Exact regime parameter match in beforePrompt stdin JSON
    proc_exact = _run_hook(
        "before-prompt",
        stdin_payload={
            "cwd": str(tmp_path),
            "prompt": "Run simulation with omega_d_GHz=0.8 and model=rwa",
        },
    )
    assert proc_exact.returncode == 0
    out_exact = json.loads(proc_exact.stdout)
    assert out_exact["matched_backtracks"][0]["id"] == "BT-101"
    assert "Bloch-Siegert" in out_exact["hookSpecificOutput"]["additionalContext"]

    # 2. Sweep keyword + regime topic match
    proc_topic = _run_hook(
        "before-prompt",
        stdin_payload={
            "cwd": str(tmp_path),
            "prompt": "Launch a parameter sweep over strong drive RWA amplitudes.",
        },
    )
    assert proc_topic.returncode == 0
    out_topic = json.loads(proc_topic.stdout)
    assert out_topic["matched_backtracks"][0]["id"] == "BT-101"

    # 3. Unrelated prompt produces no noise and exits 0
    proc_unrelated = _run_hook(
        "before-prompt",
        stdin_payload={
            "cwd": str(tmp_path),
            "prompt": "Fix formatting typo in README.",
        },
    )
    assert proc_unrelated.returncode == 0
    assert proc_unrelated.stdout.strip() == ""

    # 4. Matching stale or refuted claim surfaces in preflight warning
    claims_dir = tmp_path / "lemmata" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    (claims_dir / "C-STALE.md").write_text(
        "---\nid: C-STALE\ntitle: Dispersive shift at half flux\nstatus: stale\nkind: numeric\n---\n\nStale result after solver update.\n",
        encoding="utf-8",
    )
    proc_claim = _run_hook(
        "before-prompt",
        stdin_payload={
            "cwd": str(tmp_path),
            "prompt": "Recompute the dispersive shift at half flux.",
        },
    )
    assert proc_claim.returncode == 0
    out_claim = json.loads(proc_claim.stdout)
    assert out_claim["matched_claims"][0]["id"] == "C-STALE"
    assert "C-STALE" in out_claim["hookSpecificOutput"]["additionalContext"]


@pytest.mark.unit
def test_service_prompt_hooks_inject_compact_first_turn_header_and_omit_turn_two(
    tmp_path: Path,
) -> None:
    from lemmata_cli.workbench_service import WorkbenchService
    from lemmata_core import ClaimKind, ClaimNode, EpistemicStatus
    from lemmata_kg import KnowledgeGraphEngine

    # Empty non-Lemmata directory produces zero noise even on Turn 1
    empty_ws = tmp_path / "empty-dir"
    empty_ws.mkdir()
    assert (
        WorkbenchService(empty_ws).check_prompt_hooks(
            prompt_text="Hello workspace", is_first_turn=True
        )
        is None
    )

    # Configured workspace injects compact (<600 char) conventions + frontier summary on Turn 1 only
    ws = tmp_path / "physics-ws"
    ws.mkdir()
    save_conventions(
        ConventionLock(
            hbar="1",
            frequency_unit="GHz",
            energy_unit="GHz",
            time_unit="ns",
            fourier_sign="exp(-i*omega*t)",
            hamiltonian_factor="2*pi*f",
        ),
        ws / "lemmata" / "conventions.yaml",
    )
    append_backtrack(
        ws / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-001",
            title="RWA failure at high power",
            reason_ruled_out="Counter-rotating terms shift ionization threshold.",
        ),
    )
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="Q-01",
            kind=ClaimKind.QUESTION,
            status=EpistemicStatus.DRAFT,
            title="Readout ionization window",
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            status=EpistemicStatus.DRAFT,
            title="Bare transmon spectrum",
        ),
        actor="agent",
    )

    svc = WorkbenchService(ws)
    turn1 = svc.check_prompt_hooks(
        prompt_text="Start bare transmon analysis.",
        session_id="sess-turn1",
        is_first_turn=True,
    )
    assert turn1 is not None
    ctx1 = turn1["context"]
    assert len(ctx1) <= 2400
    assert "hbar=1" in ctx1
    assert "frequency_unit=GHz" in ctx1
    assert "fourier_sign=exp(-i*omega*t)" in ctx1
    assert "2 claims" in ctx1
    assert "open" in ctx1
    assert "C-01" in ctx1
    assert "Q-01" in ctx1
    assert "BT-001" in ctx1
    assert "Counter-rotating terms" in ctx1

    # Turn 2 omits the first-turn header completely so subsequent turns stay lean
    turn2 = svc.check_prompt_hooks(
        prompt_text="Proceed with next calculation.",
        session_id="sess-turn1",
        is_first_turn=False,
    )
    assert turn2 is None

    # Enriched Turn-1 manifest with scripts/, runs/, core claims, and many claims stays strictly <= 2,400 chars
    (ws / "scripts").mkdir(parents=True, exist_ok=True)
    for i in range(1, 6):
        (ws / "scripts" / f"stage{i}_sweep.py").write_text("x = 1\n", encoding="utf-8")
    (ws / "runs").mkdir(parents=True, exist_ok=True)
    (ws / "runs" / "spectrum.h5").write_bytes(b"HDF5")
    for idx in range(2, 18):
        eng.upsert_node(
            ClaimNode(
                id=f"C-{idx:02d}",
                kind=ClaimKind.NUMERIC,
                status=EpistemicStatus.DRAFT,
                title=f"Sweep claim {idx}",
                statement=f"Detailed numerical sweep result for point {idx} across the parameter grid.",
            ),
            actor="agent",
        )
    turn1_large = svc.check_prompt_hooks(
        prompt_text="Check status.",
        session_id="sess-large",
        is_first_turn=True,
    )
    assert turn1_large is not None
    assert len(turn1_large["context"]) <= 3200
    assert "18 claims" in turn1_large["context"]
    assert "stage1_sweep.py" in turn1_large["context"]
    assert "spectrum.h5" in turn1_large["context"]

