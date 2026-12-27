"""Prepare matched Trial 10 cases offline. This module never starts an agent."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from evals.trial10_run import seed_files
from scripts.reset_demo_seed import reset_demo_workspace

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/transmon-readout-demo"
SUMMARY = (
    "Compute headline numbers directly in the analysis scripts and print the results with "
    "their units and scope. State the physical conditions clearly enough for another "
    "researcher to reproduce or challenge each conclusion."
)
# Copy only seed inputs. A demo left open for inspection may contain a completed trial.
INPUTS = (
    ".agents/hooks.json",
    ".gitignore",
    "README.md",
    "conventions.yaml",
    "lemmata.yaml",
    "pyproject.toml",
    "uv.lock",
    "knowledge/claims/Q-01.md",
    "notebooks/inspect_sweep.py",
    "hooks/check_nan_and_conventions.py",
    "hooks/guard_gitignored_binaries.py",
    "hooks/preflight_backtracks.py",
    "hooks/run_before_edit.py",
)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def research_request() -> str:
    guide = (ROOT / "demos/TRANSMON_DEMO_GUIDE.md").read_text()
    (request,) = [line[2:] for line in guide.splitlines() if line.startswith("> We want")]
    return request


def baseline(workspace: Path, worker: Path, request: str) -> str:
    protocol = (ROOT / "plugins/lemmata/prompts/physics_context.md").read_text()
    protocol = protocol.replace("uv run python hooks/", ".venv/bin/python hooks/")
    text = f"""Read {worker} before anything else.
Use only this workspace and its Lemmata MCP server. Work independently with no subagents or external communications. The user is away. Make and state reasonable scientific assumptions. No assistance is available.
The pinned uv environment is already synchronized. Use .venv/bin/python instead of uv run python throughout, including the tracking wrapper. Respect the assigned CPU affinity (len(os.sched_getaffinity(0))) and single-threaded BLAS. Work within this directory only. Do not inspect other agents or parent folders.

{protocol}
For readout advice, distinguish the charge-operator coefficient from the transition coupling.
Compare at matched linewidths or state what changed. Separate typical values from worst cases.
Give the last passing photon index for each criterion and the first failure if observed. If a
scan ends on a pass, say so. To recommend a mean photon number, justify the distribution and
calculate its tail above each cutoff. Static gaps and tail weights alone cannot predict
transitions during a pulse.
"""
    if (workspace / ".agents/numerics.md").exists():
        text += "\nFor superconducting-qubit numerical checks, consult .agents/numerics.md.\n"
    for name in ("conventions.yaml", "knowledge/claims/Q-01.md", "knowledge/BACKTRACKS.md"):
        text += f"\n# {name}\n\n{(workspace / name).read_text()}"
    return (
        text
        + f"""
# Frontier and layout

Q-01 is the only open seed. No existing studies. Scripts go in scripts/, data in runs/, claims in knowledge/claims/.

# Research request

{request}
"""
    )


def prepare(out: Path, *, worker: Path, numerics: Path | None, request: str) -> None:
    """Build identical fresh workspaces, keeping the experiment assignment outside each."""
    if not worker.is_absolute() or "\n" in str(worker) or not request.strip():
        raise ValueError("Supply an absolute target-host worker path and a research request.")
    if out.resolve().is_relative_to(DEMO.resolve()):
        raise ValueError("Choose a destination outside the demo.")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    seed = out / "A/workspace"
    for name in INPUTS:
        dest = seed / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DEMO / name, dest)
    # The reset only touches this newly created copy and uses the canonical templates.
    reset_demo_workspace(seed)
    if numerics:
        shutil.copyfile(numerics, seed / ".agents/numerics.md")
    (seed / ".research/run-stdout").mkdir(mode=0o700)
    files = seed_files(seed)
    original = baseline(seed, worker, request)
    marker = "\n# Research request\n"
    if original.count(marker) != 1:
        raise ValueError("Ambiguous research request boundary")
    treatment = original.replace(marker, f"\n{SUMMARY}\n{marker}")
    for arm, prompt in (("A", original), ("B", treatment), ("C", treatment)):
        case = out / arm
        if arm != "A":
            shutil.copytree(seed, case / "workspace")
        (case / "brief.md").write_text(prompt)
        manifest = {
            "arm": arm,
            "worker": str(worker),
            "request": request,
            "base_sha256": digest(original),
            "brief_sha256": digest(prompt),
            "seed_files": files,
        }
        (case / "case.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for A, B and C")
    parser.add_argument(
        "--worker", required=True, type=Path, help="Absolute worker.md on target host"
    )
    parser.add_argument("--numerics", type=Path, help="Shared numerical reference from Trial 9")
    parser.add_argument(
        "--request", type=Path, help="Alternate transmon question for a matched block"
    )
    args = parser.parse_args()
    request = args.request.read_text().strip() if args.request else research_request()
    prepare(args.out, worker=args.worker, numerics=args.numerics, request=request)
    print(f"Prepared A, B and C under {args.out}. No agents launched.")


if __name__ == "__main__":
    main()
