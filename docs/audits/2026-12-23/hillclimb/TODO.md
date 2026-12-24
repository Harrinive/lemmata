# Package improvement swarm

- [x] Frame: freeze baseline, issue inventory, worker boundaries, and acceptance rules.
- [x] Fan out: completed the assigned repair and review tasks in separate worktrees.
- [x] Aggregate: integrated assigned commits, completed fresh independent operational confirmation, applied final P1 Darwin EPERM and tracked-doc closure fixes, and verified exact final artifacts and full gates at `09d028c`.
- [x] Report: finalized implementation report, issue register, archived closure evidence, archive manifest, decisions log, and closure summary.

Baseline: 001cd0d0bab511c0eea595f4ef8fe72e0560c6dc.
Shape: partitioned coverage, no race. Three concurrent worker slots.
Metric: named reproduced audit failure groups corrected by behavioral regression checks. Direction: fewer unresolved groups, no regression of passing controls. Issue IDs: T1-T4; O1-O7; DATA-1 through DATA-5; AG-02 through AG-07; infrastructure 1-5; A1-A6. AG-01 duplicates T3.
Done: each technical group has a tested repair or a concrete evidenced blocker; all integrated changes pass relevant regression gates and a fresh adversarial review. Minimum review floor is one implementation/check round and one independent review round per slice, with further repair rounds until no consequential in-scope findings remain. Missing native or remote observations remain gaps, never passes.
Scope: technical code and necessary reference/agent documentation. Preserve the deferred comprehensive README and promotional image revision. Keep main documentation aligned with main code; do not freeze it to an older release. Budgets are task-selected within user constraints, distinct from reliable enforcement and independent remote-job lifetime.
No push, publication, release, or real cluster submission. Local commits and worktrees are reviewable implementation artifacts.

Closure complete at `09d028c90c358dbec68cf41b49cdba9008516f96`: 752 passed / 2 skipped combined pytest + offline evals; 9/9 frozen operational probes; 57/57 adversarial operational edge probes; 220/220 operational gate; exact 09d028c wheel/sdist/VSIX byte checks + `--verify-wheels`; 8/8 + 8/8 data browser suites; 137/137 fluxonium + 137/137 transmon UI evals & stale-approval replay (unchanged frontend/KG from 657e8de); mypy 80 source files clean; tracked Ruff clean; docs/register consistency verified. T4 analytical/source-passage applicability remains explicitly partial; native clients, hosted CI, live Slurm, live upgrades, and power-loss durability remain unobserved limits; README and promotional images remain explicitly deferred. All workers finished.
