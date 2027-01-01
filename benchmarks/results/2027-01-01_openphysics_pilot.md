# OpenPhysics-Bench pilot scorecard (2027-01-01)

Sanitized summary of an exploratory A/B pilot comparing bare Antigravity CLI (`gemini-4-neon-high`) against Antigravity CLI (`gemini-4-neon-high`) paired with Lemmata v0.9.0 plus Iteration 2 updates (native `agy_cli` Curator backend on `gemini-4-neon-medium`, `NOTES_REL` creation, `plugins/lemmata/agy_hooks.py`, updated `physics_context.md`, and `agy` Figure Presenter support).

No benchmark problem statements, reference constants, checker code, canary strings, trajectories, or raw workspace files are stored in this repository.

## Citation and compliance

- **Benchmark.** OpenPhysics-Bench (`arXiv:2612.18501`), Lite non-Lean subset (7 tasks across 6 physics domains, 19 runs total across two remote Linux CPU hosts).
- **Terms observed.** Tasks, checkers, solutions, and trajectories are not used for model training and are not redistributed. All 19 primary agent transcripts reported zero `project-resource` hits under the pilot trajectory check (`audit_clean=true` in pilot JSON logs; post-pilot fixes hardened `audit_trajectory` to fail closed on `task-pattern` hits and non-zero exits and to include post-turn Curator and Presenter logs).

## Summary results (Iteration 2 Arm B vs. reference baseline)

- **Official reward verdict: inconclusive (`n=1` per task).** Across the 7 evaluated tasks, strict Iteration 2 Arm B minus the reference baseline recorded **3 wins, 3 ties, and 1 loss** (`site-percolation-square` `-0.0012`, `22.1333` vs. `22.1345`). Mean reward delta is `+6.03` points, and **median reward delta is `0.00` points** (range `-0.0012` to `+34.0870`).
- **Confounders and limiters.** Three of the 7 reference baselines (`fermion-encoding-lattice-v2`, `site-percolation-square`, `stellarator-coil-reconstruction`) are reused from Wave 1 rather than paired Iteration 2 runs; on the 4 paired Iteration 2 tasks (`bb84`, `maxwell`, `lj-morse`, `lieb`), the record is 2 wins, 2 ties, 0 losses. One `n=1` outlier (`bb84-capacity-threshold`, `+34.09`, where Arm B produced `0` claims and `0` Lab Notes) accounts for `80.7%` of the `+6.03` mean delta. Thirteen of 19 runs hit the `2700s` wall-time cap, which limits reward on long-horizon optimization tasks.
- **Workflow telemetry jump (Wave 1 to Iteration 2).** Live mid-run Knowledge Map claims rose from `0` to `61` across `6/7` tasks (zero post-turn reliance, zero self-accepted claims), Lab Notes rose from `2` to `9`, tracked runs rose from `0` to `63`, and curator timeouts dropped from `2` to `0`, alongside 1 end-to-end Figure Presenter captioning pass.

| Wave | Task ID | Arm | Reward | Milestone | Valid | Primary Wall (s) | Timed Out | Primary Tokens (in+out) | Tools | Audit | Claims (mid/fin) | Notes | Runs | Figs (reg/disk) | Polish |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| W1 | `bb84-capacity-threshold` | baseline | 0.0000 | - | 0 | 2701.4 | false* | 449,466 | 95* | clean | - | - | - | -/0 | - |
| W1 | `bb84-capacity-threshold` | lemmata | 0.0000 | - | 0 | 2701.5 | false* | 387,144 | 72* | clean | 0/0 | 0 | 0 | 0/0 | false |
| W1 | `fermion-encoding-lattice-v2` | baseline | 50.0000 | L3 | 1 | 2701.2 | false* | 1,045,698 | 176* | clean | - | - | - | -/0 | - |
| W1 | `fermion-encoding-lattice-v2` | lemmata | 50.0000 | L3 | 1 | 2307.9 | false | 779,932 | 101* | clean | 0/0 | 1 | 0 | 0/0 | false |
| W1 | `site-percolation-square` | baseline | 22.1345 | L3 | 1 | 2016.6 | false | 659,006 | 81* | clean | - | - | - | -/0 | - |
| W1 | `site-percolation-square` | lemmata | 22.1333 | L3 | 1 | 2239.1 | false | 707,077 | 97* | clean | 0/0 | 1 | 0 | 0/1 | true** |
| W1 | `stellarator-coil-reconstruction` | baseline | 22.7301 | L3 | 1 | 2701.4 | true | 479,202 | 87 | clean | - | - | - | -/0 | - |
| W1 | `stellarator-coil-reconstruction` | lemmata | 24.2972 | L3 | 1 | 2701.6 | true | 538,045 | 104 | clean | 0/0 | 0 | 0 | 0/0 | false |
| I2 | `bb84-capacity-threshold` | baseline | 16.6667 | L2 | 1 | 2701.4 | true | 486,996 | 79 | clean | - | - | - | -/0 | - |
| I2 | `bb84-capacity-threshold` | lemmata | 50.7537 | L4 | 1 | 2701.5 | true | 443,232 | 70 | clean | 0/0 | 0 | 10 | 0/0 | false |
| I2 | `fermion-encoding-lattice-v2` | lemmata | 50.0000 | L3 | 1 | 2701.9 | true | 934,873 | 106 | clean | 13/13 | 2 | 0 | 0/0 | false |
| I2 | `site-percolation-square` | lemmata | 22.1333 | L3 | 1 | 2408.0 | false | 710,105 | 93 | clean | 5/5 | 1 | 9 | 0/1 | false |
| I2 | `stellarator-coil-reconstruction` | lemmata | 24.9938 | L3 | 1 | 2701.5 | true | 449,340 | 78 | clean | 6/6 | 1 | 9 | 0/0 | false |
| I2 | `maxwell-equilibria` | baseline | 47.4286 | L4 | 1 | 2701.7 | true | 889,303 | 141 | clean | - | - | - | -/0 | - |
| I2 | `maxwell-equilibria` | lemmata | 47.4286 | L4 | 1 | 2701.5 | true | 900,692 | 134 | clean | 15/15 | 2 | 15 | 0/0 | false |
| I2 | `lj-morse-clusters` | baseline | 28.6848 | L3 | 1 | 2701.5 | true | 401,655 | 57 | clean | - | - | - | -/0 | - |
| I2 | `lj-morse-clusters` | lemmata | 34.5751 | L4 | 1 | 2701.6 | true | 517,480 | 82 | clean | 14/14 | 2 | 12 | 0/0 | false |
| I2 | `lieb-permanental-dominance` | baseline | 100.0000 | L4 | 1 | 952.6 | false | 289,644 | 37 | clean | - | - | - | -/0 | - |
| I2 | `lieb-permanental-dominance` | lemmata | 100.0000 | L4 | 1 | 829.2 | false | 243,907 | 44 | clean | 8/8 | 1 | 8 | 1/1 | true |

*Note on wall time and tokens.* `Primary Wall (s)` and `Primary Tokens (in+out)` measure only the primary researcher `agy` process. They exclude mid-run async Curator, post-turn Curator, and post-turn Figure Presenter time and tokens in Arm B.

*\*Early Wave 1 telemetry counted `system_message` wakeups in `tool_call_count` and missed `DEADLINE_EXCEEDED` in `timed_out`; both reporting bugs were fixed before Iteration 2.*

*\*\*Wave 1 `site-percolation-square` recorded `Polish = true` because the pilot runner treated subprocess launch as `ran = true` even when `polish-figures` skipped with `no_target_figures`.*

## Attribution notes

- Transcript audits show that the largest score deltas (`bb84-capacity-threshold` `+34.09`, `lj-morse-clusters` `+5.89`) stemmed primarily from faster numerical bring-up, bug avoidance, and earlier search pivots rather than Knowledge Map reuse.
- On tied tasks, Iteration 2 Arm B produced stronger human-facing deliverables (`lieb-permanental-dominance` finished `123s` faster on primary wall time with `-15.8%` primary tokens, excluding background Curator and Presenter passes, and produced a reading-key figure caption; `maxwell-equilibria` found an all-positive `n=5` configuration and preserved a clean final reply where the baseline reply was empty).
- Across all 11 Arm B runs, `call_mcp_tool` was unused (`0` calls); agents preferred direct CLI (`lemmata track`) and file writes.

## Exploratory qualitative audit averages (1 to 5, internal unblinded author ratings)

These averages are unblinded internal author ratings across Arm B runs only (no baseline ratings) and compare unmatched task sets (4 Wave 1 tasks vs. 7 Iteration 2 tasks).

| Wave | Mean Efficiency | Mean Human-in-the-Loop Readability | Live Mid-Run Curation | Curator Timeouts |
|---|---:|---:|---:|---:|
| Wave 1 (4 tasks) | 1.75 / 5 | 2.25 / 5 | 0 / 4 | 2 |
| Iteration 2 (7 tasks) | 3.21 / 5 | 3.43 / 5 | 6 / 7 | 0 |

## Iteration 3 priority fixes identified

1. **Antigravity hook counter.** Persist invocation counts per conversation across `system_message` segment resets, and stop suppressing Lab Note nudging when `runs.jsonl` is non-empty.
2. **`lemmata track` robustness.** Add signal handlers and dead-PID reconciliation (avoiding stuck `running` entries), parse inner scripts inside `bash -c`, record hashes uniformly, and capture lightweight stdout/sidecar observables.
3. **Curator integrity.** Avoid watermarking in-flight `running` or skipped empty runs, prevent same-pass overwrites across distinct regimes, unescape double-escaped LaTeX, preserve `regime` metadata across updates, and emit structured `supersedes` edges.
4. **Split-brain note paths and unattached figure polish.** Detect root `notes/` and `BACKTRACKS.md` writes and unify `figure_presenter` target discovery with disk `plot_lint`.
5. **Knowledge Map audit calibration.** Exclude `question`/verification nodes from inter-section cycle checks, separate unreviewed `draft` claims from contradictory tension, and guard small-graph core-priority thresholds.
6. **CLI-first ergonomics and polling guidance.** Align tool guidance with agents' CLI preference, discourage repeated background-task status polling, and avoid irrelevant default unit conventions on non-Hamiltonian domains.
