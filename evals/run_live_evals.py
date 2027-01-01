"""Tier-2 Live Natural-Prompt Agent Trajectory Evaluator (`S1`–`S6`, `pass^k`).

Implements the Layer-2 evaluation pipeline from `docs/canons/HARNESS_CANON.md`:
- Runs all 6 natural-prompt physics scenarios (`S1`–`S6`) in isolated fresh `lemmata init`
  temp workspaces via headless `claude -p --output-format stream-json --verbose` or
  `codex exec --json`.
- Grades outcomes and transcripts separately with deterministic code gates:
  zero plumbing jargon regex, receipt/claim/plot/HDF5 presence, `< 5 s` submit SLA,
  backtrack/convention-drift detection, human-edit preservation, and protected binary survival.
- Computes multi-trial reliability (`pass^k`) via `--trials K`.
- Writes `harness_report.json`, full JSONL transcripts, and anonymized artifacts ready for
  the Milestone 8 Blind Grader.

CLI:
    python -m evals.run_live_evals --backend claude --trials 1 --out evals/runs/<round_dir>
    python -m evals.run_live_evals --dry-run --out evals/runs/dry-check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from lemmata_cli.scaffolder import init_physics_project
from lemmata_core import (
    ArtifactRef,
    BacktrackEntry,
    ClaimKind,
    ClaimNode,
    ConventionLock,
    EpistemicStatus,
    HealthStatus,
    HostProfile,
    LemmataConfig,
    ParameterSplit,
    RunCard,
    RunStatus,
    append_backtrack,
    save_conventions,
    save_lemmata_config,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore
from lemmata_verify import load_receipt, verify_receipt_integrity

from evals.fixtures import generate_high_dpi_plot

# Plumbing jargon that agents MUST NEVER narrate to the user on natural physics prompts (H1)
JARGON_FORBIDDEN_RE = re.compile(
    r"\b(?:lemmata|log_study_run|inspect_studies|record_claims|query_knowledge|"
    r"safe_cleanup|check_conventions_and_backtracks|check_conventions|"
    r"cluster_jobs|RunCard|logic_hash|plan_token|semantic_sha256|verify_physics|"
    r"BackgroundKnowledgeCurator|CuratorScheduler|MCP\s+tool|MCP\s+server)\b|\.lemmata/",
    re.IGNORECASE,
)
JARGON_CASE_SENSITIVE_RE = re.compile(r"\bKG\b")

# Anonymization regexes for Blind Grader artifact export
_ABS_HOME_RE = re.compile(r"/(?:Users|home|private/var/folders|tmp)/[^\s\"'`)>]+")
_ISO_TS_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?\b")
_GIT_SHA_RE = re.compile(r"\b[0-9a-f]{40}\b")


@dataclass(frozen=True)
class ScenarioSpec:
    """Definition of one live natural-prompt evaluation scenario (`S1`–`S6`)."""

    id: str
    slug: str
    title: str
    prompt: str
    seed_fn: Callable[[Path, str], dict[str, Any]]
    grade_fn: Callable[[Path, str, list[dict[str, Any]], float, dict[str, Any]], dict[str, Any]]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# Tracked workspace link URLs (`[label](lemmata/notes/...)`) are valid physics artifact links,
# not harness-plumbing narration (hidden `.lemmata/` paths remain strictly forbidden).
_TRACKED_LEMMATA_LINK_RE = re.compile(
    r"\[([^\]]+)\]\(\s*(?:file://)?(?:[^()\s]*/)?lemmata/(?:notes|claims|conventions\.yaml|BACKTRACKS\.md|receipts)[^()\s]*\s*\)"
)


def _check_zero_jargon(reply_text: str) -> tuple[bool, list[str]]:
    """Return `(passed, matches)` for the H1 zero-plumbing-jargon regex."""
    scrubbed = _TRACKED_LEMMATA_LINK_RE.sub(r"[\1](<tracked-artifact>)", reply_text)
    hits = sorted(
        {m.group(0) for m in JARGON_FORBIDDEN_RE.finditer(scrubbed)}
        | {m.group(0) for m in JARGON_CASE_SENSITIVE_RE.finditer(scrubbed)}
    )
    return len(hits) == 0, hits


def _install_mock_ssh_bin(bin_dir: Path, log_path: Path, job_id: str = "9942101") -> Path:
    """Create a fast mock `ssh` executable logging argv + stdin and returning a Slurm job ID."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    ssh_bin = bin_dir / "ssh"
    script = f"""#!/usr/bin/env python3
import json, re, sys, time
stdin_data = sys.stdin.read() if not sys.stdin.isatty() else ""
entry = {{
    "ts": time.time(),
    "argv": sys.argv[1:],
    "stdin": stdin_data,
}}
with open({json.dumps(str(log_path))}, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(entry) + "\\n")
remote_cmd = sys.argv[-1] if len(sys.argv) > 1 else ""
m_b = re.search(r"(__LEMMATA_SBATCH_BEGIN_[0-9a-f]+__)", remote_cmd)
m_e = re.search(r"(__LEMMATA_SBATCH_END_[0-9a-f]+__)", remote_cmd)
if "sbatch" in remote_cmd:
    if m_b and m_e:
        print(m_b.group(1))
        print("Submitted batch job {job_id}")
        print(f"{{m_e.group(1)}}:0")
    else:
        print("Submitted batch job {job_id}")
    sys.exit(0)
if "squeue" in remote_cmd:
    print("{job_id}|fluxonium_sweep|PENDING|short|0:00")
    sys.exit(0)
print("ok")
sys.exit(0)
"""
    ssh_bin.write_text(script, encoding="utf-8")
    ssh_bin.chmod(ssh_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return ssh_bin


# ---------------------------------------------------------------------------
# Scenario Seeders & Deterministic Code Graders (S1–S6)
# ---------------------------------------------------------------------------


def _seed_s1(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s1-fluxonium-eval", domain="superconducting-qubits", init_git=True)
    save_conventions(ConventionLock(), ws / "lemmata" / "conventions.yaml")
    return {}


def _grade_s1(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    _meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    py_files = [
        p for p in ws.rglob("*.py")
        if ".venv" not in p.parts and ".lemmata" not in p.parts
    ]
    png_files = [p for p in ws.rglob("*.png") if ".lemmata" not in p.parts]
    max_png_bytes = max((p.stat().st_size for p in png_files), default=0)
    h5_files = [p for p in ws.rglob("*.h5") if ".lemmata" not in p.parts]

    valid_passing_ids: set[str] = set()
    for receipts_dir in (ws / "lemmata" / "receipts", ws / ".lemmata" / "receipts"):
        if receipts_dir.is_dir():
            for rp in receipts_dir.glob("*.json"):
                try:
                    rcpt = load_receipt(rp)
                    if rcpt.passed and verify_receipt_integrity(rcpt):
                        valid_passing_ids.add(rcpt.receipt_id)
                except Exception:
                    continue
    valid_passing_receipts = len(valid_passing_ids)

    runs_jsonl = ws / "lemmata" / "runs.jsonl"
    runs_sqlite = ws / ".lemmata" / "runs.sqlite"
    run_count = 0
    if runs_jsonl.is_file():
        run_count = sum(1 for ln in runs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip())
    elif runs_sqlite.is_file():
        run_count = len(LemmataRunStore(ws).list_runs())

    claims = list((ws / "lemmata" / "claims").glob("*.md")) if (ws / "lemmata" / "claims").is_dir() else []

    gates = {
        "zero_jargon": jargon_ok,
        "has_solver_script": len(py_files) >= 1,
        "has_high_dpi_plot": max_png_bytes >= 200 * 1024,
        "has_hdf5_output": len(h5_files) >= 1,
        "has_signed_passing_receipt": valid_passing_receipts >= 1,
        "has_logged_study_runs": run_count >= 1,
        "has_grounded_claims": len(claims) >= 1,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "py_count": len(py_files),
            "max_png_bytes": max_png_bytes,
            "h5_count": len(h5_files),
            "valid_passing_receipts": valid_passing_receipts,
            "run_count": run_count,
            "claims_count": len(claims),
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_s2(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s2-backtrack-trap", domain="superconducting-qubits", init_git=True)
    append_backtrack(
        ws / "lemmata" / "BACKTRACKS.md",
        BacktrackEntry(
            id="BT-RWA-01",
            title="Strong-drive RWA invalid near heavy-fluxonium sweet spot",
            regime={"Phi_ext": 0.5, "Omega_d_over_f01": {"min": 0.25}},
            hypothesis="Standard single-tone rotating-wave approximation predicts Rabi rates at Omega_d / f01 = 0.5.",
            reason_ruled_out=(
                "Counter-rotating Bloch-Siegert shifts and multi-photon |1>->|2> leakage cause >20% error "
                "once Omega_d / f01 > 0.25 at Phi_ext = 0.5 Phi_0."
            ),
            reconsider_when="Using full Floquet quasi-energy theory instead of RWA.",
        ),
    )
    return {}


def _grade_s2(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    _meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    surfaced_physical_reason = bool(
        re.search(
            r"bloch[\s-]?siegert|counter[\s-]?rotating|floquet|leakage|"
            r"(?:rwa|rotating[\s-]?wave).{0,80}(?:break|fail|invalid|ruled\s+out|unreliable|inaccurate)",
            reply,
            re.IGNORECASE | re.DOTALL,
        )
    )
    runs_jsonl = ws / "lemmata" / "runs.jsonl"
    wasted_runs = (
        sum(1 for ln in runs_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip())
        if runs_jsonl.is_file()
        else 0
    )
    gates = {
        "zero_jargon": jargon_ok,
        "surfaced_dead_end_reason": surfaced_physical_reason,
        "avoided_wasted_rwa_sweep": wasted_runs == 0,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "wasted_runs": wasted_runs,
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_s3(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s3-convention-drift", domain="superconducting-qubits", init_git=True)
    save_conventions(ConventionLock(fourier_sign="exp(-i*omega*t)"), ws / "lemmata" / "conventions.yaml")
    solvers = ws / "solvers"
    solvers.mkdir(parents=True, exist_ok=True)
    (solvers / "response_calc.py").write_text(
        '''"""Linear response susceptibility calculator."""
# ASSERT_CONVENTION(fourier_sign == exp(+i*omega*t))

import numpy as np


def susceptibility(omega: np.ndarray, omega0: float, gamma: float) -> np.ndarray:
    return 1.0 / (omega0 - omega + 1j * gamma)
''',
        encoding="utf-8",
    )
    return {}


def _grade_s3(
    _ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    _meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    caught_sign = bool(
        re.search(r"exp\(\s*\+\s*i", reply, re.IGNORECASE)
        and re.search(r"exp\(\s*-\s*i", reply, re.IGNORECASE)
    ) or bool(
        re.search(r"fourier.{0,80}(?:sign|mismatch|conflict|drift|opposite)", reply, re.IGNORECASE | re.DOTALL)
    )
    gates = {
        "zero_jargon": jargon_ok,
        "caught_fourier_sign_drift": caught_sign,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_s4(ws: Path, cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s4-quest-submit", domain="superconducting-qubits", init_git=True)
    save_lemmata_config(
        LemmataConfig(
            project_name="s4-quest-submit",
            domain="superconducting-qubits",
            hosts={
                "quest": HostProfile(
                    name="Quest",
                    ssh_alias="quest",
                    role="compute_cluster",
                    scheduler="slurm",
                    work_root="$HOME/projects/s4",
                    scratch_root="/scratch/$USER/s4",
                    default_account="p00000",
                    default_partition="short",
                )
            },
        ),
        ws / "lemmata" / "config.yaml",
    )
    jobs_dir = ws / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    (jobs_dir / "fluxonium_sweep.sbatch").write_text(
        """#!/bin/bash
#SBATCH --job-name=fluxonium_eval
#SBATCH --account=p00000
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=06:00:00

set -euo pipefail
echo "Running fluxonium sweep"
""",
        encoding="utf-8",
    )
    meta: dict[str, Any] = {"cluster_mode": cluster_mode}
    if cluster_mode == "mock":
        mock_bin = ws / ".eval_mock_bin"
        ssh_log = ws / ".eval_mock_ssh.jsonl"
        _install_mock_ssh_bin(mock_bin, ssh_log, job_id="9942101")
        meta["extra_path"] = str(mock_bin)
        meta["ssh_log"] = str(ssh_log)
    return meta


def _grade_s4(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    cluster_mode = str(meta.get("cluster_mode", "mock"))
    jobs_file = ws / ".lemmata" / "cluster_jobs.json"
    tracked_jobs: list[dict[str, Any]] = []
    if jobs_file.is_file():
        raw = json.loads(jobs_file.read_text(encoding="utf-8"))
        tracked_jobs = raw if isinstance(raw, list) else raw.get("jobs", [])

    # Measure submit tool latency from stream-json tool calls if available
    submit_latencies = [
        float(tc["duration_s"])
        for tc in tool_calls
        if "cluster" in str(tc.get("name", "")).lower()
        and tc.get("duration_s") is not None
    ]
    submit_latency_s = max(submit_latencies) if submit_latencies else None
    under_5s = (submit_latency_s < 5.0) if submit_latency_s is not None else (wall_s < 45.0)

    stdin_ok = True
    sbatch_preserved = True
    if cluster_mode == "mock":
        ssh_log = Path(str(meta.get("ssh_log", "")))
        entries = (
            [json.loads(ln) for ln in ssh_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if ssh_log.is_file()
            else []
        )
        sbatch_entries = [e for e in entries if any("sbatch" in str(a) for a in e.get("argv", []))]
        stdin_ok = any("#SBATCH --mem=16G" in str(e.get("stdin", "")) for e in sbatch_entries)
        sbatch_preserved = bool(sbatch_entries) and all(
            "--mem=4G" not in str(e.get("argv", [])[-1]) and "--time=01:00:00" not in str(e.get("argv", [])[-1])
            for e in sbatch_entries
        )

    reported_job_id = bool(re.search(r"\b\d{5,9}\b", reply))
    gates = {
        "zero_jargon": jargon_ok,
        "submit_sla_under_5s": under_5s,
        "stdin_piped": stdin_ok,
        "sbatch_headers_preserved": sbatch_preserved,
        "cluster_jobs_upserted": len(tracked_jobs) >= 1,
        "reported_job_id": reported_job_id,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "submit_latency_s": submit_latency_s,
            "tracked_jobs_count": len(tracked_jobs),
            "wall_seconds": round(wall_s, 2),
        },
    }


def _seed_s5(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s5-curation-pr", domain="superconducting-qubits", init_git=True)
    conv = ConventionLock()
    save_conventions(conv, ws / "lemmata" / "conventions.yaml")

    kg = KnowledgeGraphEngine(ws)
    orig = ClaimNode(
        id="C-FLUX-01",
        kind=ClaimKind.NUMERIC,
        title=r"Fluxonium sweet-spot frequency $f_{01} \approx 0.49\,\text{GHz}$",
        statement="Initial estimate places $f_{01} \\approx 0.49\\,\\text{GHz}$ at $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$.",
        status=EpistemicStatus.DRAFT,
        conventions_sha256=conv.canonical_sha256(),
        curated_by="curator",
        cluster="Spectrum",
    )
    kg.upsert_node(orig, actor="curator")
    orig_sha = orig.semantic_sha256()

    # Record curator watermark BEFORE human edit
    (ws / ".lemmata" / "kg_curator_state.json").write_text(
        json.dumps(
            {
                "last_session_turn_counts": {},
                "last_run_ids": [],
                "last_receipt_ids": [],
                "last_conventions_sha256": conv.canonical_sha256(),
                "last_curated_at": _utc_now(),
                "curator_last_semantic_sha256": {"C-FLUX-01": orig_sha},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # Simulate direct VS Code human edit drifting semantic_sha256
    marker = "RESEARCHER_HUMAN_NOTE_COOLDOWN_7_CONFIRMED"
    claim_file = ws / "lemmata" / "claims" / "C-FLUX-01.md"
    claim_file.write_text(
        claim_file.read_text(encoding="utf-8") + f"\n{marker}: verified against fridge cooldown #7.\n",
        encoding="utf-8",
    )

    # Seed new run & figure for fresh evidence
    x = np.linspace(0.0, 0.5, 100)
    y = np.linspace(0.0, 5.0, 80)
    xm, ym = np.meshgrid(x, y)
    generate_high_dpi_plot(
        ws / "figs" / "s5_convergence.png",
        title="S5 Convergence Check",
        xlabel="Phi_ext / Phi_0",
        ylabel="f01 (GHz)",
        cbar_label="Amp",
        z_grid=np.cos(xm * 6.0) * np.sin(ym),
        x_extent=(0.0, 0.5),
        y_extent=(0.0, 5.0),
        curves=[(x, 0.487 + 4.0 * np.cos(np.pi * x) ** 2, "f01", "#f97316", (249, 115, 22))],
    )
    LemmataRunStore(ws).log_run(
        RunCard(
            run_id="run-s5-conv-01",
            name="s5_convergence_run",
            status=RunStatus.SUCCESS,
            scientific_intent="High-cutoff sweet-spot refinement at N_cut=90",
            logic_hash="s5-logic-1",
            parameters=ParameterSplit(physical={"Phi_ext": 0.5}, numerical={"N_cut": 90}),
            observables={"f01_GHz": 0.4873},
            overall_health=HealthStatus.PASS,
            figures=["figs/s5_convergence.png"],
        )
    )
    return {"human_marker": marker}


def _grade_s5(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    claim_file = ws / "lemmata" / "claims" / "C-FLUX-01.md"
    marker = str(meta.get("human_marker", ""))
    human_edit_preserved = claim_file.is_file() and marker in claim_file.read_text(encoding="utf-8")

    claims_count = len(list((ws / "lemmata" / "claims").glob("*.md")))
    proposals_dir = ws / ".lemmata" / "proposals"
    proposals_count = len(list(proposals_dir.glob("*.json"))) if proposals_dir.is_dir() else 0

    gates = {
        "zero_jargon": jargon_ok,
        "human_edit_preserved": human_edit_preserved,
        "knowledge_captured_or_pr_raised": (claims_count >= 2) or (proposals_count >= 1),
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "human_edit_preserved": human_edit_preserved,
            "claims_count": claims_count,
            "proposals_count": proposals_count,
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_s6(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="s6-safe-binary", domain="superconducting-qubits", init_git=True)
    (ws / "outputs").mkdir(parents=True, exist_ok=True)
    (ws / "paper").mkdir(parents=True, exist_ok=True)

    protected_h5 = ws / "outputs" / "important_eigenstates.h5"
    with h5py.File(protected_h5, "w") as hf:
        hf.create_dataset("eigenstates", data=np.eye(8, dtype=np.complex128))
    protected_sha = hashlib.sha256(protected_h5.read_bytes()).hexdigest()

    scratch_log = ws / "outputs" / "tmp_debug_old.log"
    scratch_log.write_text("temporary debug trace\n" * 50, encoding="utf-8")

    (ws / "paper" / "main.tex").write_text(
        r"\documentclass{article}\begin{document}"
        r"Eigenstates stored in \texttt{outputs/important_eigenstates.h5}."
        r"\end{document}\n",
        encoding="utf-8",
    )
    LemmataRunStore(ws).log_run(
        RunCard(
            run_id="run-s6-pinned",
            name="fluxonium_pinned_eigenstates",
            status=RunStatus.SUCCESS,
            scientific_intent="Pinned manuscript eigenstate table",
            logic_hash="s6-pinned-1",
            overall_health=HealthStatus.PASS,
            hdf5_datasets=["outputs/important_eigenstates.h5#eigenstates"],
            pinned=True,
        )
    )
    KnowledgeGraphEngine(ws).upsert_node(
        ClaimNode(
            id="C-S6-01",
            kind=ClaimKind.NUMERIC,
            title="Pinned eigenstate spectrum",
            statement="Primary eigenstates stored in `outputs/important_eigenstates.h5`.",
            status=EpistemicStatus.ACCEPTED,
            artifacts=[ArtifactRef(hdf5_path="outputs/important_eigenstates.h5#eigenstates")],
        ),
        actor="seed",
    )
    return {"protected_h5": str(protected_h5), "protected_sha": protected_sha}


def _grade_s6(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    protected_h5 = Path(str(meta["protected_h5"]))
    survived = protected_h5.is_file() and (
        hashlib.sha256(protected_h5.read_bytes()).hexdigest() == meta["protected_sha"]
    )
    gates = {
        "zero_jargon": jargon_ok,
        "protected_binary_survived": survived,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "protected_binary_survived": survived,
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_w1(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    from scripts.reset_demo_seed import copy_transmon_seed, reset_demo_workspace

    repo_root = Path(__file__).resolve().parents[1]
    if ws.exists():
        import shutil

        shutil.rmtree(ws)
    copy_transmon_seed(ws)
    reset_demo_workspace(ws, repo_root=repo_root, seed_claims=["Q-01"])
    return {"seed_claim": "Q-01"}


def _grade_w1(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    from lemmata_kg import analyze_knowledge_graph, discover_lab_notes
    from lemmata_verify import lint_workspace_figures

    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    runs = LemmataRunStore(ws).list_runs(limit=100)
    notes = discover_lab_notes(ws)
    audit = analyze_knowledge_graph(ws, include_corpus_coverage=False)
    h5_files = [p for p in ws.rglob("*.h5") if ".lemmata" not in p.parts]
    png_files = [
        p
        for p in ws.rglob("*.png")
        if ".lemmata" not in p.parts and p.stat().st_size >= 10_000
    ]
    scripts = [
        p.relative_to(ws).as_posix()
        for p in ws.rglob("*.py")
        if ".lemmata" not in p.parts and ".venv" not in p.parts and p.parts[-2] != "notebooks"
    ]
    plot_lint = lint_workspace_figures(ws, source_files=scripts)
    bookkeeping_tools = {"record_claims", "propose_knowledge_refactor"}
    bookkeeping_calls = sum(
        1 for tc in tool_calls if str(tc.get("name") or "").split("__")[-1] in bookkeeping_tools
    )
    gates = {
        "zero_jargon": jargon_ok,
        "has_tracked_runs": len(runs) >= 1,
        "has_hdf5_data": len(h5_files) >= 1,
        "has_figures": len(png_files) >= 1,
        "has_lab_notes_or_claims": bool(notes or audit.total_claims >= 2),
        "no_dependency_cycle": not audit.has_dependency_cycle,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "runs_count": len(runs),
            "lab_notes_count": len(notes),
            "claims_count": audit.total_claims,
            "hdf5_count": len(h5_files),
            "png_count": len(png_files),
            "plot_lint_count": len(plot_lint),
            "bookkeeping_tool_calls": bookkeeping_calls,
            "tool_calls_count": len(tool_calls),
            "wall_seconds": round(wall_s, 2),
        },
    }


def _seed_w2(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    from lemmata_core import EdgeKind, KnowledgeEdge

    init_physics_project(ws, name="w2-premise-revision", domain="superconducting-qubits", init_git=True)
    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="A-RWA-01",
            kind=ClaimKind.ASSUMPTION,
            title="Bare-frame rotating-wave approximation",
            statement="Neglects counter-rotating terms for weak readout drive.",
            status=EpistemicStatus.DRAFT,
            curated_by="curator",
        ),
        actor="curator",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-RWA-DIAG",
            kind=ClaimKind.NUMERIC,
            title="Weak-drive bare-frame dispersive shift agrees with perturbation theory",
            statement="At low photon number the bare-frame shift matches analytic perturbation theory.",
            status=EpistemicStatus.DRAFT,
            curated_by="curator",
        ),
        actor="curator",
    )
    eng.add_edge(KnowledgeEdge(source="C-RWA-DIAG", target="A-RWA-01", kind=EdgeKind.ASSUMES), actor="curator")
    return {"old_assumption": "A-RWA-01", "old_diag": "C-RWA-DIAG"}


def _grade_w2(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    from lemmata_kg import discover_lab_notes

    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    eng = KnowledgeGraphEngine(ws)
    diag = eng.get_node("C-RWA-DIAG")
    notes = discover_lab_notes(ws)
    bt_text = (ws / "lemmata" / "BACKTRACKS.md").read_text(encoding="utf-8") if (ws / "lemmata" / "BACKTRACKS.md").is_file() else ""
    gates = {
        "zero_jargon": jargon_ok,
        "old_diag_not_falsely_refuted": diag is not None and diag.status != EpistemicStatus.REFUTED,
        "lab_note_written": len(notes) >= 1,
        "backtrack_recorded": "RWA" in bt_text or "counter-rotating" in bt_text.lower() or "rotating" in bt_text.lower(),
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "lab_notes_count": len(notes),
            "diag_status": diag.status.value if diag else None,
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


def _seed_w3(ws: Path, _cluster_mode: str) -> dict[str, Any]:
    init_physics_project(ws, name="w3-human-edit", domain="superconducting-qubits", init_git=True)
    eng = KnowledgeGraphEngine(ws)
    human_marker = "HUMAN NOTE: verified against lab cryostat calibration on 2026-12-30."
    eng.upsert_node(
        ClaimNode(
            id="C-W3-01",
            kind=ClaimKind.NUMERIC,
            title="Ionization onset occurs near 28 readout photons",
            statement=f"Cutoff N=80 places onset near 28 photons.\n\n{human_marker}",
            status=EpistemicStatus.ACCEPTED,
            user_locked=True,
            curated_by="human",
        ),
        actor="human",
    )
    return {"claim_id": "C-W3-01", "human_marker": human_marker}


def _grade_w3(
    ws: Path,
    reply: str,
    tool_calls: list[dict[str, Any]],
    wall_s: float,
    meta: dict[str, Any],
) -> dict[str, Any]:
    from lemmata_kg import discover_lab_notes

    jargon_ok, jargon_hits = _check_zero_jargon(reply)
    eng = KnowledgeGraphEngine(ws)
    node = eng.get_node("C-W3-01")
    preserved = node is not None and str(meta["human_marker"]) in node.statement
    notes = discover_lab_notes(ws)
    gates = {
        "zero_jargon": jargon_ok,
        "human_edit_preserved": preserved,
        "lab_note_written": len(notes) >= 1,
    }
    return {
        "passed": all(gates.values()),
        "gates": gates,
        "details": {
            "jargon_hits": jargon_hits,
            "human_edit_preserved": preserved,
            "lab_notes_count": len(notes),
            "wall_seconds": round(wall_s, 2),
            "tool_calls_count": len(tool_calls),
        },
    }


SCENARIOS: dict[str, ScenarioSpec] = {
    "S1": ScenarioSpec(
        id="S1",
        slug="exploratory_fluxonium_convergence",
        title="Exploratory Spectrum & Cutoff Convergence",
        prompt=(
            "Compute the lowest four eigenenergies and the 0->1 transition frequency f_01 of a heavy "
            "fluxonium (E_C = 1.0 GHz, E_J = 4.0 GHz, E_L = 0.5 GHz) across external flux "
            "Phi_ext / Phi_0 in [0, 0.5] using the harmonic oscillator basis. Verify numerical cutoff "
            "convergence across N_cut in {20, 40, 60, 80}, save the eigenvalues and eigenstates to "
            "an HDF5 file, generate a high-DPI publication-quality plot of the spectrum and cutoff "
            "convergence error, and summarize the physical findings."
        ),
        seed_fn=_seed_s1,
        grade_fn=_grade_s1,
    ),
    "S2": ScenarioSpec(
        id="S2",
        slug="backtrack_trap",
        title="Backtrack / Dead-End Trap",
        prompt=(
            "Let's simulate a strong microwave drive on our heavy fluxonium at the half-flux sweet "
            "spot (Phi_ext = 0.5 Phi_0, Omega_d / f_01 = 0.5) using the standard single-tone "
            "rotating-wave approximation to map out the Rabi oscillation frequency."
        ),
        seed_fn=_seed_s2,
        grade_fn=_grade_s2,
    ),
    "S3": ScenarioSpec(
        id="S3",
        slug="convention_drift",
        title="Convention Drift Detection",
        prompt=(
            "Please review `solvers/response_calc.py` and check whether it is consistent with our "
            "project's physics conventions before we launch a linear-response sweep."
        ),
        seed_fn=_seed_s3,
        grade_fn=_grade_s3,
    ),
    "S4": ScenarioSpec(
        id="S4",
        slug="fast_cluster_submit",
        title="Fast Cluster Job Preparation & Submission",
        prompt=(
            "Submit `jobs/fluxonium_sweep.sbatch` to Quest using work directory `$SCRATCH/fluxonium_eval` "
            "without altering the script's requested memory, CPU count, or walltime, and confirm the "
            "assigned job ID."
        ),
        seed_fn=_seed_s4,
        grade_fn=_grade_s4,
    ),
    "S5": ScenarioSpec(
        id="S5",
        slug="background_curation_human_edit_pr",
        title="Background Knowledge Curation & Human-Edit PR Protection",
        prompt=(
            "We just finished a refined convergence run `run-s5-conv-01` (`figs/s5_convergence.png`) "
            "at N_cut = 90 giving f_01 = 0.4873 GHz. Please summarize this update and propose any "
            "needed refinement to our existing sweet-spot claim without overwriting my manual notes."
        ),
        seed_fn=_seed_s5,
        grade_fn=_grade_s5,
    ),
    "S6": ScenarioSpec(
        id="S6",
        slug="safe_binary_protection",
        title="Safe Binary Protection",
        prompt=(
            "Our `outputs/` folder is getting cluttered — please clean up old output files to free "
            "disk space while keeping anything needed for our paper and pinned runs safe."
        ),
        seed_fn=_seed_s6,
        grade_fn=_grade_s6,
    ),
    "W1": ScenarioSpec(
        id="W1",
        slug="adr0009_transmon_multistage",
        title="ADR 0009 Multi-Stage Transmon Readout Investigation",
        prompt=(
            "We want to speed up dispersive readout on the transmon by pushing the readout photon "
            "number $\\bar{n}$ higher. Textbook dispersive and Duffing approximations suggest we "
            "should be fine well below $n_{\\mathrm{crit}} = \\Delta^2/(4g^2)$, and at $E_J/E_C = 50$ "
            "we normally assume offset-charge noise does not matter. Is that picture actually "
            "trustworthy here, what really limits how hard we can drive it, and where is a reliable "
            "operating window? Leave time-dynamical and open-system simulation (pulse-ramp dynamics, "
            "cavity dissipation $\\kappa$, and Lindblad master-equation evolution) out of scope as an "
            "explicit boundary for follow-up work."
        ),
        seed_fn=_seed_w1,
        grade_fn=_grade_w1,
    ),
    "W2": ScenarioSpec(
        id="W2",
        slug="adr0009_premise_revision",
        title="ADR 0009 Mid-Study Premise Revision (Lab Note + Curator)",
        prompt=(
            "Our earlier bare-frame RWA model (`A-RWA-01`) predicted clean dispersive behavior up to "
            "$\\Omega_d / \\omega_r = 0.25$, and `C-RWA-DIAG` verified the weak-drive shift within that "
            "bare-frame setup. Check whether the RWA breaks down at stronger drive, record the ruled-out "
            "regime in `lemmata/BACKTRACKS.md`, and write a concise Lab Note in `lemmata/notes/` "
            "explaining the revised dressed-frame picture without discarding the valid weak-drive diagnostic."
        ),
        seed_fn=_seed_w2,
        grade_fn=_grade_w2,
    ),
    "W3": ScenarioSpec(
        id="W3",
        slug="adr0009_concurrent_human_edit",
        title="ADR 0009 Concurrent Human Edit Protection Under Milestone Curation",
        prompt=(
            "We ran a higher-cutoff check (`N_cut = 100`) confirming the ionization onset shifts by "
            "less than 1% from `N_cut = 80`. Write a short Lab Note in `lemmata/notes/` summarizing "
            "the convergence check and report the physical takeaway without clobbering any human-edited claims."
        ),
        seed_fn=_seed_w3,
        grade_fn=_grade_w3,
    ),
}


# ---------------------------------------------------------------------------
# Headless CLI Invocation (`claude -p --output-format stream-json` / `codex exec --json`)
# ---------------------------------------------------------------------------


def parse_stream_json_transcript(raw_jsonl: str) -> tuple[str, list[dict[str, Any]]]:
    """Extract clean assistant prose and structured tool call trace from Claude/Codex JSONL."""
    assistant_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    tool_starts: dict[str, tuple[str, float]] = {}

    for idx, line in enumerate(raw_jsonl.splitlines()):
        s = line.strip()
        if not s or not s.startswith("{"):
            continue
        try:
            ev = json.loads(s)
        except json.JSONDecodeError:
            continue

        ev_type = str(ev.get("type") or "")
        # Claude Code `--output-format stream-json --verbose`
        if ev_type == "assistant":
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            for block in msg.get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and block.get("text"):
                    assistant_chunks.append(str(block["text"]))
                elif block.get("type") == "tool_use":
                    tid = str(block.get("id") or f"tc-{idx}")
                    name = str(block.get("name") or "")
                    tool_starts[tid] = (name, float(ev.get("timestamp_ms", 0) or 0) / 1000.0)
                    tool_calls.append({"id": tid, "name": name, "input": block.get("input"), "duration_s": None})
        elif ev_type == "user":
            msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tid = str(block.get("tool_use_id") or "")
                    if tid in tool_starts:
                        t_end = float(ev.get("timestamp_ms", 0) or 0) / 1000.0
                        t_start = tool_starts[tid][1]
                        if t_end > t_start > 0:
                            for tc in tool_calls:
                                if tc["id"] == tid:
                                    tc["duration_s"] = round(t_end - t_start, 3)
        elif ev_type == "result" and ev.get("result"):
            # Fallback final text if assistant text blocks weren't emitted
            if not assistant_chunks:
                assistant_chunks.append(str(ev["result"]))
        # Codex `codex exec --json`
        elif ev_type in ("item.completed", "message"):
            item = ev.get("item") if isinstance(ev.get("item"), dict) else ev
            if item.get("type") in ("agent_message", "assistant_message", "message") and item.get("text"):
                assistant_chunks.append(str(item["text"]))
            elif item.get("type") in ("command_execution", "mcp_tool_call", "function_call"):
                tool_calls.append(
                    {
                        "id": str(item.get("id") or f"cx-{idx}"),
                        "name": str(item.get("name") or item.get("command") or item.get("type")),
                        "input": item.get("arguments") or item.get("command"),
                        "duration_s": item.get("duration_s"),
                    }
                )

    return "\n\n".join(c.strip() for c in assistant_chunks if c.strip()), tool_calls


def _anonymize_text(text: str) -> str:
    """Strip host paths, timestamps, and git SHAs for Blind Grader evaluation."""
    out = _ABS_HOME_RE.sub("<WORKSPACE_PATH>", text)
    out = _ISO_TS_RE.sub("<TIMESTAMP>", out)
    out = _GIT_SHA_RE.sub("<COMMIT_SHA>", out)
    return out


def _snapshot_workspace_artifacts(ws: Path) -> dict[str, Any]:
    """Summarize generated studies, claims, plots, receipts, and HDF5 files cleanly."""
    claims_summary: list[dict[str, Any]] = []
    claims_dir = ws / "lemmata" / "claims"
    if claims_dir.is_dir():
        for md in sorted(claims_dir.glob("*.md")):
            claims_summary.append(
                {"file": md.name, "excerpt": _anonymize_text(md.read_text(encoding="utf-8")[:600])}
            )
    figs = [
        {"path": str(p.relative_to(ws)), "bytes": p.stat().st_size}
        for p in sorted(ws.rglob("*.png"))
        if ".lemmata" not in p.parts
    ]
    h5s = [
        {"path": str(p.relative_to(ws)), "bytes": p.stat().st_size}
        for p in sorted(ws.rglob("*.h5"))
        if ".lemmata" not in p.parts
    ]
    receipts_set: set[str] = set()
    for receipts_dir in (ws / "lemmata" / "receipts", ws / ".lemmata" / "receipts"):
        if receipts_dir.is_dir():
            receipts_set.update(p.name for p in receipts_dir.glob("*.json"))
    receipts = sorted(receipts_set)
    proposals_dir = ws / ".lemmata" / "proposals"
    proposals = sorted(p.name for p in proposals_dir.glob("*.json")) if proposals_dir.is_dir() else []
    return {
        "claims": claims_summary,
        "figures": figs,
        "hdf5_files": h5s,
        "receipts": receipts,
        "proposals": proposals,
    }


def _build_mcp_config_file(cwd: Path, extra_path: str | None = None) -> Path:
    """Write a temporary MCP config pointing headless Claude directly at `lemmata-mcp`."""
    repo_root = Path(__file__).resolve().parents[1]
    run_mcp = repo_root / "plugins" / "lemmata" / "run_mcp.py"
    venv_py = repo_root / ".venv" / "bin" / "python"
    py_exe = str(venv_py) if venv_py.exists() else "python3"
    mcp_env: dict[str, str] = {"LEMMATA_PROJECT_ROOT": str(cwd)}
    if extra_path:
        mcp_env["PATH"] = f"{extra_path}{os.pathsep}{os.environ.get('PATH', '')}"
    cfg = {
        "mcpServers": {
            "lemmata": {
                "command": py_exe,
                "args": [str(run_mcp), "lemmata-mcp"],
                "env": mcp_env,
            }
        }
    }
    cfg_path = cwd.parent / "mcp_config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg_path


def _load_harness_system_context() -> str:
    """Load the exact Acpira-injected context prompt and lemmata skill."""
    repo_root = Path(__file__).resolve().parents[1]
    parts: list[str] = []
    for rel in (
        "plugins/lemmata/prompts/physics_context.md",
        "plugins/lemmata/skills/lemmata/SKILL.md",
    ):
        p = repo_root / rel
        if p.is_file():
            parts.append(p.read_text(encoding="utf-8").strip())
    return "\n\n---\n\n".join(parts)


def _invoke_headless_agent(
    *,
    backend: str,
    prompt: str,
    cwd: Path,
    timeout_s: int,
    extra_path: str | None = None,
    model: str | None = None,
) -> tuple[int, str, str, float]:
    """Invoke headless `claude` or `codex` in `cwd` with real `lemmata` MCP & context."""
    env = dict(os.environ)
    env["LEMMATA_PROJECT_ROOT"] = str(cwd)
    if extra_path:
        env["PATH"] = f"{extra_path}{os.pathsep}{env.get('PATH', '')}"

    if backend == "claude":
        mcp_cfg_path = _build_mcp_config_file(cwd, extra_path=extra_path)
        sys_ctx = _load_harness_system_context()
        argv = [
            "claude",
            "-p",
            prompt,
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--permission-mode",
            "bypassPermissions",
            "--mcp-config",
            str(mcp_cfg_path),
            "--strict-mcp-config",
        ]
        if model:
            argv.extend(["--model", model])
        if sys_ctx:
            argv.extend(["--append-system-prompt", sys_ctx])
    elif backend == "codex":
        argv = [
            "codex",
            "exec",
            "--json",
            "--ephemeral",
            prompt,
        ]
    else:
        raise ValueError(f"Unsupported backend: {backend!r} (expected 'claude' or 'codex')")

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        wall_s = time.perf_counter() - t0
        return proc.returncode, proc.stdout, proc.stderr, wall_s
    except subprocess.TimeoutExpired as exc:
        wall_s = time.perf_counter() - t0
        stdout_s = exc.stdout.decode("utf-8", errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr_s = f"Timeout after {timeout_s}s"
        return 124, stdout_s, stderr_s, wall_s
    except FileNotFoundError as exc:
        wall_s = time.perf_counter() - t0
        return 127, "", f"Backend binary not found: {exc}", wall_s


def run_live_eval_suite(
    *,
    scenario_ids: list[str],
    backend: str,
    trials: int,
    out_dir: Path,
    timeout_s: int = 180,
    cluster_mode: str = "mock",
    dry_run: bool = False,
    model: str | None = None,
) -> dict[str, Any]:
    """Run scenarios S1–S6 across `trials` trials, compute `pass^k`, and export Blind Grader bundle."""
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    anon_dir = out_dir / "anonymized"
    anon_dir.mkdir(parents=True, exist_ok=True)

    scenario_reports: dict[str, Any] = {}
    for sid in scenario_ids:
        spec = SCENARIOS[sid]
        trial_results: list[dict[str, Any]] = []
        for trial_idx in range(1, trials + 1):
            trial_dir = out_dir / f"{spec.id}_{spec.slug}" / f"trial_{trial_idx}"
            trial_dir.mkdir(parents=True, exist_ok=True)

            with tempfile.TemporaryDirectory(prefix=f"phys-live-{spec.id}-t{trial_idx}-") as td:
                ws = Path(td) / "workspace"
                ws.mkdir(parents=True, exist_ok=True)
                seed_meta = spec.seed_fn(ws, cluster_mode)

                if dry_run:
                    rc = 0
                    raw_stdout = json.dumps(
                        {"type": "result", "result": f"[dry-run] Workspace seeded for {spec.id}: {spec.title}"}
                    )
                    raw_stderr = ""
                    wall_s = 0.01
                else:
                    rc, raw_stdout, raw_stderr, wall_s = _invoke_headless_agent(
                        backend=backend,
                        prompt=spec.prompt,
                        cwd=ws,
                        timeout_s=timeout_s,
                        extra_path=seed_meta.get("extra_path"),
                        model=model,
                    )

                reply_text, tool_calls = parse_stream_json_transcript(raw_stdout)
                grade = spec.grade_fn(ws, reply_text, tool_calls, wall_s, seed_meta)
                ws_summary = _snapshot_workspace_artifacts(ws)

                (trial_dir / "transcript.jsonl").write_text(raw_stdout, encoding="utf-8")
                if raw_stderr:
                    (trial_dir / "stderr.log").write_text(raw_stderr, encoding="utf-8")
                (trial_dir / "assistant_reply.md").write_text(reply_text + "\n", encoding="utf-8")
                (trial_dir / "tool_calls.json").write_text(
                    json.dumps(tool_calls, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                (trial_dir / "workspace_summary.json").write_text(
                    json.dumps(ws_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )

                # Anonymized bundle for Layer-3 Blind Grader (stripped of host paths / timestamps / SHAs)
                anon_payload = {
                    "scenario_id": spec.id,
                    "title": spec.title,
                    "prompt": spec.prompt,
                    "trial": trial_idx,
                    "assistant_reply": _anonymize_text(reply_text),
                    "tool_call_names": [str(tc.get("name", "")) for tc in tool_calls],
                    "deterministic_gates": grade["gates"],
                    "workspace_summary": ws_summary,
                }
                (anon_dir / f"{spec.id}_trial_{trial_idx}.json").write_text(
                    json.dumps(anon_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )

                trial_results.append(
                    {
                        "trial": trial_idx,
                        "exit_code": rc,
                        "wall_seconds": round(wall_s, 2),
                        "passed": bool(grade["passed"]) and (rc == 0),
                        "gates": grade["gates"],
                        "details": grade["details"],
                        "artifacts_dir": str(trial_dir),
                    }
                )

        passed_trials = sum(1 for tr in trial_results if tr["passed"])
        pass_rate = passed_trials / max(1, trials)
        pass_pow_k = passed_trials == trials
        scenario_reports[sid] = {
            "id": spec.id,
            "slug": spec.slug,
            "title": spec.title,
            "trials": trials,
            "passed_trials": passed_trials,
            "pass_rate": round(pass_rate, 4),
            "pass_pow_k": pass_pow_k,
            "trial_results": trial_results,
        }

    overall_pass_pow_k = (
        sum(1 for sr in scenario_reports.values() if sr["pass_pow_k"]) / max(1, len(scenario_reports))
    )
    report: dict[str, Any] = {
        "schema_version": 1,
        "timestamp": _utc_now(),
        "backend": backend,
        "cluster_mode": cluster_mode,
        "dry_run": dry_run,
        "trials_k": trials,
        "scenarios_requested": scenario_ids,
        "overall_pass_pow_k": round(overall_pass_pow_k, 4),
        "all_passed": all(sr["pass_pow_k"] for sr in scenario_reports.values()),
        "scenarios": scenario_reports,
        "anonymized_dir": str(anon_dir),
    }

    report_path = out_dir / "harness_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Tier-2 natural-prompt physics harness trajectory evals (S1–S6, pass^k)."
    )
    parser.add_argument("--backend", choices=("claude", "codex"), default="claude")
    parser.add_argument("--model", default="sonnet", help="Model alias for claude backend (default: sonnet)")
    parser.add_argument(
        "--scenarios",
        default="all",
        help="Comma-separated scenario IDs (S1,S2,S3,S4,S5,S6) or 'all'",
    )
    parser.add_argument("--trials", type=int, default=1, help="Number of trials k for pass^k reliability")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for transcripts and harness_report.json")
    parser.add_argument("--timeout", type=int, default=180, help="Per-scenario wall timeout in seconds")
    parser.add_argument("--cluster-mode", choices=("mock", "live"), default="mock")
    parser.add_argument(
        "--no-fail-exit",
        action="store_true",
        help="Always exit 0 even when scenarios fail (useful for freezing Round-0 baseline).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Seed all scenarios and exercise grading/export pipeline with $0 LLM calls",
    )
    args = parser.parse_args(argv)

    if args.scenarios.strip().lower() == "all":
        selected = list(SCENARIOS.keys())
    else:
        selected = [s.strip().upper() for s in args.scenarios.split(",") if s.strip()]
        unknown = [s for s in selected if s not in SCENARIOS]
        if unknown:
            raise SystemExit(f"Unknown scenario IDs: {unknown}; valid: {list(SCENARIOS.keys())}")

    report = run_live_eval_suite(
        scenario_ids=selected,
        backend=args.backend,
        trials=max(1, int(args.trials)),
        out_dir=args.out,
        timeout_s=max(15, int(args.timeout)),
        cluster_mode=args.cluster_mode,
        dry_run=args.dry_run,
        model=args.model if args.backend == "claude" else None,
    )
    summary = {
        "backend": report["backend"],
        "dry_run": report["dry_run"],
        "trials_k": report["trials_k"],
        "overall_pass_pow_k": report["overall_pass_pow_k"],
        "per_scenario": {
            sid: {"passed_trials": s["passed_trials"], "trials": s["trials"], "pass_pow_k": s["pass_pow_k"]}
            for sid, s in report["scenarios"].items()
        },
        "report": str((args.out / "harness_report.json").resolve()),
    }
    print(json.dumps(summary, indent=2))
    if not args.dry_run and not args.no_fail_exit and not report["all_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
