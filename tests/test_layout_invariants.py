"""Structural and behavioral invariants for the consolidated `lemmata/` + `.lemmata/` layout."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from lemmata_cli.doctor import run_doctor
from lemmata_cli.scaffolder import init_physics_project
from lemmata_core import (
    BACKTRACKS_REL,
    CLAIMS_REL,
    CONFIG_REL,
    CONVENTIONS_REL,
    DEFAULT_EVENTS_REL,
    LOCAL_RECEIPTS_REL,
    TRACKED_RECEIPTS_REL,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ConventionLock,
    EpistemicStatus,
    VerificationContract,
    evaluate_write_request,
    load_workspace_receipts,
    save_conventions,
)
from lemmata_core.models import select_claim_receipt
from lemmata_kg import KnowledgeGraphEngine
from lemmata_verify import PhysicsVerificationGate

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_init_consolidated_layout_never_touches_user_agent_files(tmp_path: Path) -> None:
    fresh = tmp_path / "fresh_proj"
    res = init_physics_project(fresh, name="fresh-proj", init_git=True)
    assert res.git_initialized is True

    assert (fresh / CONFIG_REL).is_file()
    assert (fresh / CONVENTIONS_REL).is_file()
    assert (fresh / BACKTRACKS_REL).is_file()
    assert (fresh / CLAIMS_REL).is_dir()
    assert (fresh / TRACKED_RECEIPTS_REL).is_dir()
    assert (fresh / "lemmata" / "lenses").is_dir()
    assert (fresh / "lemmata" / "views").is_dir()
    assert (fresh / "lemmata" / "contracts").is_dir()
    assert (fresh / DEFAULT_EVENTS_REL).is_file()
    assert (fresh / ".lemmata" / "trash").is_dir()
    assert (fresh / "pyproject.toml").is_file()
    assert (fresh / ".gitignore").is_file()

    for forbidden in (
        "AGENTS.md",
        ".agents",
        "hooks",
        "knowledge",
        "contracts",
        "lemmata.yaml",
        "conventions.yaml",
        ".research",
    ):
        assert not (fresh / forbidden).exists(), f"Unexpected legacy/user path created: {forbidden}"

    gitignore = (fresh / ".gitignore").read_text(encoding="utf-8")
    assert ".lemmata/" in gitignore
    assert ".research/" not in gitignore

    checks = {c.name: c for c in run_doctor(project_dir=fresh) if c.category == "project"}
    assert checks[CONFIG_REL].status == "ok"
    assert checks[CONVENTIONS_REL].status == "ok"
    assert checks["pyproject.toml"].status == "ok"
    assert checks[DEFAULT_EVENTS_REL].status == "ok"
    assert "AGENTS.md" not in checks

    # Existing user-owned AGENTS.md and .agents/hooks.json must remain untouched even with force=True.
    existing = tmp_path / "existing_user_repo"
    existing.mkdir()
    user_agents = existing / "AGENTS.md"
    user_hooks = existing / ".agents" / "hooks.json"
    user_hooks.parent.mkdir(parents=True)
    user_agents.write_text("# My custom personal instructions\n", encoding="utf-8")
    user_hooks.write_text('{"beforePrompt": {"run": "echo user-hook"}}\n', encoding="utf-8")

    init_physics_project(existing, name="existing", force=True, init_git=False)
    assert user_agents.read_text(encoding="utf-8") == "# My custom personal instructions\n"
    assert user_hooks.read_text(encoding="utf-8") == '{"beforePrompt": {"run": "echo user-hook"}}\n'
    assert not (existing / "hooks").exists()


def test_receipt_promotion_clone_portability_and_local_failure_override(tmp_path: Path) -> None:
    ws = tmp_path / "proj"
    ws.mkdir()
    save_conventions(ConventionLock(hbar="1", energy_unit="GHz"), ws / CONVENTIONS_REL)
    script = ws / "scripts" / "sim.py"
    script.parent.mkdir(parents=True)
    script.write_text("x = 1.0\n", encoding="utf-8")

    gate = PhysicsVerificationGate(ws)
    contract = VerificationContract(
        contract_id="c-01",
        title="Smoke contract",
        required_invariants=["no_nan_inf", "conventions_match"],
    )
    passing = gate.verify_contract(
        contract,
        metrics={"gap": 1.25},
        source_files=[Path("scripts/sim.py")],
        run_id="run-001",
    )
    assert passing.passed is True
    assert (ws / LOCAL_RECEIPTS_REL / f"{passing.receipt_id}.json").is_file()
    assert not (ws / TRACKED_RECEIPTS_REL / f"{passing.receipt_id}.json").exists()

    eng = KnowledgeGraphEngine(ws)
    saved = eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Gap is finite",
            statement="Numerical gap check passes.",
            status=EpistemicStatus.PROPOSED,
            artifacts=[ArtifactRef(run_id="run-001")],
        ),
        actor="agent",
    )
    promoted_path = ws / TRACKED_RECEIPTS_REL / f"{passing.receipt_id}.json"
    assert promoted_path.is_file()
    assert (promoted_path.stat().st_mode & 0o777) == 0o644
    assert any(
        a.file == f"{TRACKED_RECEIPTS_REL}/{passing.receipt_id}.json"
        and a.role == "verification_receipt"
        for a in saved.artifacts
    )

    # Simulate a fresh Git clone: wipe disposable `.lemmata/` completely.
    shutil.rmtree(ws / ".lemmata")
    assert not (ws / ".lemmata").exists()
    loaded = load_workspace_receipts(ws)
    assert [r.receipt_id for r in loaded] == [passing.receipt_id]
    selected_on_clone = select_claim_receipt(ws, saved.artifacts)
    assert selected_on_clone is not None
    assert selected_on_clone.receipt_id == passing.receipt_id
    assert selected_on_clone.is_current(ws)

    # A newer local failed receipt in `.lemmata/receipts/` must override the older tracked pass.
    failed = gate.verify_contract(
        contract,
        metrics={"gap": float("nan")},
        source_files=[Path("scripts/sim.py")],
        run_id="run-001",
    )
    assert failed.passed is False
    assert (ws / LOCAL_RECEIPTS_REL / f"{failed.receipt_id}.json").is_file()
    assert not (ws / TRACKED_RECEIPTS_REL / f"{failed.receipt_id}.json").exists()
    assert select_claim_receipt(ws, saved.artifacts) is None


def test_write_guard_multi_segment_contracts_and_no_false_positive(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "lemmata" / "contracts").mkdir(parents=True)
    (ws / "scripts").mkdir(parents=True)

    blocked = evaluate_write_request(
        {"tool_name": "write", "file_path": "lemmata/contracts/c1.yaml", "cwd": str(ws)},
        workspace_root=ws,
    )
    assert not blocked.allowed

    blocked_shell = evaluate_write_request(
        {"command": "echo hacked > lemmata/contracts/c1.yaml", "cwd": str(ws)},
        workspace_root=ws,
    )
    assert not blocked_shell.allowed

    allowed_helper = evaluate_write_request(
        {"tool_name": "write", "file_path": "scripts/contracts_helper.py", "cwd": str(ws)},
        workspace_root=ws,
    )
    assert allowed_helper.allowed

    allowed_root = evaluate_write_request(
        {"tool_name": "write", "file_path": "contracts/notes.txt", "cwd": str(ws)},
        workspace_root=ws,
    )
    assert allowed_root.allowed


def test_plugin_run_hook_and_cli_hooks_on_consolidated_layout(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    init_physics_project(ws, name="hook-smoke", init_git=False)
    (ws / "lemmata" / "BACKTRACKS.md").write_text(
        "# Backtracks\n\n```yaml backtrack\nid: BT-1\ntitle: Cutoff too low\n"
        "regime:\n  N_cut:\n    max: 10\nreason_ruled_out: Diverges\n```\n",
        encoding="utf-8",
    )

    run_hook = REPO_ROOT / "plugins" / "lemmata" / "run_hook.py"

    # 1. before-edit blocks write to lemmata/contracts/
    proc_contract = subprocess.run(
        [sys.executable, str(run_hook), "before-edit"],
        input=json.dumps(
            {
                "cwd": str(ws),
                "tool_name": "edit",
                "tool_input": {"file_path": "lemmata/contracts/locked.yaml", "content": "x: 1"},
            }
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_contract.returncode == 2

    # 2. before-edit blocks ASSERT_CONVENTION mismatch against lemmata/conventions.yaml
    proc_conv = subprocess.run(
        [sys.executable, str(run_hook), "before-edit"],
        input=json.dumps(
            {
                "cwd": str(ws),
                "tool_name": "edit",
                "tool_input": {
                    "file_path": "scripts/bad.py",
                    "content": "# ASSERT_CONVENTION(hbar == 2)\n",
                },
            }
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_conv.returncode == 2
    assert "Convention drift" in proc_conv.stderr

    # 3. after-turn blocks NaN in JSON file
    bad_json = ws / "runs" / "out.json"
    bad_json.write_text('{"energy": "NaN"}\n', encoding="utf-8")
    proc_nan = subprocess.run(
        [sys.executable, str(run_hook), "after-turn", str(bad_json)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_nan.returncode == 2
    assert "NaN" in proc_nan.stderr

    # 4. before-prompt catches numeric range match in lemmata/BACKTRACKS.md
    proc_bt = subprocess.run(
        [sys.executable, str(run_hook), "before-prompt", "--cwd", str(ws), "--prompt", "Try N_cut=8"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_bt.returncode == 0
    payload = json.loads(proc_bt.stdout)
    assert any(m["id"] == "BT-1" for m in payload["matched_backtracks"])


def test_no_stale_legacy_layout_paths_in_live_sources() -> None:
    forbidden = re.compile(
        r"\.research/|knowledge/claims|knowledge/BACKTRACKS\.md|knowledge/lenses|"
        r"knowledge/events\.jsonl|hooks/(?:track_run|run_before_edit|check_nan_and_conventions|"
        r"guard_gitignored_binaries|preflight_backtracks)\.py|"
        r"(?<![/\w])lemmata\.yaml|(?<![/\w])runs/runs\.jsonl|"
        r"(?<![/\w])runs/figures\.jsonl|\.lemmata/views"
    )
    scan_roots = [
        REPO_ROOT / "packages",
        REPO_ROOT / "plugins" / "lemmata",
        REPO_ROOT / "templates",
        REPO_ROOT / "scripts",
        REPO_ROOT / "vscode-extension" / "src",
        REPO_ROOT / "vscode-extension" / "webview" / "src",
        REPO_ROOT / "vscode-extension" / "package.json",
    ]
    violations: list[str] = []
    for root in scan_roots:
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in files:
            if not path.is_file():
                continue
            if any(part in {"__pycache__", "node_modules", "dist", "media", "assets"} for part in path.parts):
                continue
            if path.suffix not in {".py", ".ts", ".tsx", ".json", ".yaml", ".yml", ".md", ".tex", ".toml"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for lineno, line in enumerate(text.splitlines(), start=1):
                if forbidden.search(line):
                    rel = path.relative_to(REPO_ROOT).as_posix()
                    violations.append(f"{rel}:{lineno}: {line.strip()}")
    assert not violations, "Stale legacy layout paths found:\n" + "\n".join(violations[:20])
