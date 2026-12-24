# Execution hillclimb report — ISSUES (tested slices ready; AG03 remains delegated)

Actual base: `e766399e4b42389c81ceb75ba6b03fed5197530d`.
Audit reference baseline: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc` (not the implementation base).
Final: `25020b1bcd43d5b13b3529b7de64b69f5b936a3e`, branch `codex/hillclimb-execution`.
Worktree: `/private/tmp/lemmata-hillclimb.SWoOt5/execution`, clean at handoff.

## Scope and shape

Read worker protocol, complete agents audit, existing agent runner, loop/frontier/callers, canonical harness/graph rules, ADRs 0001/0002, verification-review policy, existing verification and ownership tests, deterministic host check implementation, and relevant architecture sections. No contracts, immutable canons, README/images, real metadata, paid agents, or remote jobs changed or used.

Compared a shared mutable budget object with retaining LoopConfig as task-selected estimates and passing absolute deadlines/remaining durations. Chose the smaller latter shape. CycleOutcome now separates admitted attempt, worker exit, original failure, retry stop reason, selected budgets, and truncation. Existing claim kinds and guarded mutation → independent review → publication ordering remain intact.

## Accepted commits

- `e8d4fa8`: POSIX-owned local process groups, bounded 256 KiB stream tails, explicit truncation fields. Cancels ordinary descendants on timeout and finally cleanup. One second additional cleanup allowance. No arbitrary low-level timeout default.
- `6637f24`: explicit pipe ownership assertions for static typing; no behavior change.
- `5329b99`: explicit task duration estimates, positive fractions through week-long values, no universal duration/job-count defaults; remaining run/cycle deadlines shared by worker/reviewer; failed admitted exploratory attempts count for explicit and automatic exploration; diagnostics do not become completed findings; nonzero CLI outcome; original worker exit/failure retained separately from retry cap. Local-only tasks do not need a cluster estimate.
- `0084163`: one semantic proposed-hypothesis predicate for ranking and context witnesses. Incoming supports/refutes carry affirmative/counterexample hypotheses; ordinary cites links alone do not assert competition. Exact edges/statements/artifact pointers reach context.
- `8fbe725`: deterministic terminal convention/backtrack preflight warning context and post-run selected artifact/new-or-changed supported-text checks reuse packaged hook parsers. Postcheck failure is unsuccessful and leaves edits on disk. Architecture/docs accurately distinguish this from filesystem interception.
- `25020b1`: 32 KiB packet envelope prioritizes target and paired witnesses; explicit omitted-section/excerpt counts; exact IDs and artifact pointers. Worker+system context bounded within 64 KiB; verifier JSON within 48 KiB, parseable with canonical claim pointer and omission disclosure.

## Evidence and counts

Isolated environment created with `uv sync --all-packages`. Import assertion printed and checked all three modules beneath the worktree:

- `packages/lemmata-core/src/lemmata_core/__init__.py`
- `packages/lemmata-kg/src/lemmata_kg/__init__.py`
- `packages/lemmata-cli/src/lemmata_cli/__init__.py`

New fixtures assert their roots are beneath the OS temporary directory before writes. Local stand-ins only; process tests launch the environment's Python interpreter.

| Frozen behavior set | Baseline failures / total | Final failures / total | Evidence |
|---|---:|---:|---|
| Process descendant/capture/clean control | 2 / 3 | 0 / 3 | `execution-baseline.log`, `execution-runner-final.log` |
| Budget/deadline/attempt/CLI loop cases | 15 / 17 | 0 / 17 | `execution-loop-baseline-frozen.log`, `execution-loop-final.log` |
| Selection witnesses | 3 / 3 | 0 / 3 | `execution-witness-baseline.log`, `execution-witness-final.log` (10 total with existing frontier controls) |
| Terminal checks, including clean control | 5 / 6 | 0 / 6 | `execution-terminal-baseline.log`, `execution-terminal-final.log` (29 total including loop controls) |
| Overall context envelopes | 3 / 3 | 0 / 3 | `execution-context-baseline.log`, `execution-context-final.log` (13 total with witness/frontier controls) |

All evidence paths above are under `/tmp/lemmata-hillclimb.SWoOt5/`.

Final combined gate: **0 failed / 128 total** (`execution-final-gate.log`, 18.42 seconds). Command:

```sh
uv run python -m pytest tests/test_context_limits.py tests/test_selection_witnesses.py tests/test_frontier.py tests/test_terminal_checks.py tests/test_execution_limits.py tests/test_loop.py tests/test_audit_trust_regressions.py tests/test_trust_followup.py tests/test_workbench_phase1.py tests/test_agent_process_limits.py evals/test_offline_harness.py -ra
```

Earlier coherent gates: runner+offline harness 0/12, loop/trust/workbench 0/97, terminal+trust/workbench/offline 0/112. Mypy passed on changed runner, loop, frontier, terminal_checks, context_limits modules. Ruff passed on new helper/test modules and runner. `git diff --check` clean. Final project-wide concept search checked deadline/budget/omission references and removed the architecture's hard terminal write-fence claim.

### Measurement corrections and deliberate expectations

The first aggregate baseline had 18 failures / 21 cases, but its supervised question fixture lacked an ownership watermark and therefore stopped at a checkpoint before intended workers. That preliminary aggregate is superseded. The fixture was corrected with legitimate agent ownership and its matching watermark; the activity filename typo was corrected. Frozen assertions were not weakened. The corrected loop baseline was rerun with loop/models/CLI restored from `git show e766399`; runner was already repaired but these loop cases use stand-ins. The terminal baseline restores loop from `5329b99` after the independent frontier repair, so it measures terminal changes without a prior in-progress frontier bug.

One initial missing-cluster-budget refusal case was removed per lead's explicit direction that local-only work must not require a cluster estimate. Missing duration estimates still fail before actual execution. Existing test callers now choose explicit 30s/15s local fixture budgets without changing their assertions. Existing frontier fixture edges changed from cites to supports/refutes because their intended meaning is a competing physical explanation; new citation-distractor regression preserves discovery-only semantics.

An attempted early gate named nonexistent `tests/test_synthesizer.py` and collected zero tests; it was corrected to actual runner/offline-harness tests. The early `execution-loop-first.log`, `execution-loop-baseline-corrected.log`, and first terminal failed experiment are not acceptance evidence.

## Proven external integration issue

Broader selected plugin gate: 110 passed, 1 failed, 4 skipped (`execution-loop-gate.log`). Exact unchanged baseline reproduction at e766399 also fails `tests/test_plugins.py::test_studies_grouping_2d_heatmap_and_silent_binary_guard` at line327: generic RunCard PASS with no RegimeCoverage yields coverage0, test expects100 (`execution-data-baseline.log`, 1/1 failed). All modified tracked files, including runner, were restored from base for this reproduction, then repaired files restored. Lead acknowledged this as existing DATA1 fixture integration work; its assertion was not altered here. Four skips require missing Node/esbuild frontend fixtures.

## Remaining limits and next review targets

1. **AG03 is not closed.** Through this head the cluster cap remains worker guidance. HPC continuation owns durable intents/atomic reservation and required managed-submit estimate. Its helper commit `f03ae8c` was supplied after this worker's final gate and is NOT cherry-picked here.
2. Agreed handoff: `lemmata_core.admission.configure_admission(root: Path, scope: str, max_cluster_jobs: int|None)` persists immutable scope policy. `run_research_loop` should create one UUID scope and pass it through cycles; direct single cycle creates one after dry-run/empty/checkpoint/budget checks. Worker env and explicit Claude/Codex MCP server env carry only `LEMMATA_MANAGED_ADMISSION_SCOPE`. Scope's persisted None rejects submit with missing-estimate guidance; zero rejects all; local execution remains valid. Budget count includes workspace active/reserved/indeterminate intents across scopes. No supervisor-expiry cancellation of independently submitted jobs. Exact patch locations/interfaces sent directly to `/root/fix_hpc_continuation`, which owns remaining wiring.
3. Native Claude/Codex/Acpira model behavior, callback order, auto-loading, verifier sandbox and direct scheduler escape have not been tested. No claim of raw filesystem enforcement. Terminal postchecks leave invalid edits on disk and fail the cycle.
4. Supported POSIX process-group cleanup was observed on this macOS host for an ordinary child. Windows supervision deliberately raises unsupported-host error. Deliberately detached sessions and independent scheduler jobs are outside scope. Interrupt cleanup uses finally but dedicated real-interruption regression and other OS execution remain review targets; SIGTERM supervisor behavior has not been established.
5. Preparation, file inventories, parsing, graph loading, approval callbacks, and local bookkeeping are boundary-checked Python operations, not forcibly preempted. Process timeout has an explicit extra one-second cleanup allowance. Transport envelope bounds do not promise bounded graph-discovery memory/time.
6. Changed-text discovery uses mtime/size, excludes hidden trees/node_modules/__pycache__, and skips directory symlinks. Metadata-preserving adversarial edits or excluded files need configured host interception or explicit checking. Selected artifacts are rechecked; this is an honest scoped check, not isolation/promotion.
7. Prompt omission recovery is an instruction to read exact claim/artifact pointers; real-model compliance has not been observed. Extremely long exact pointers fail before launch rather than being fabricated/truncated. Review tests continue to protect numeric proposed-until-independent-review behavior.
8. Final full repository integration suite and fresh review are lead-owned. In the concurrently renamed custom-contract regression, preserve the lead's new test shape and apply only this branch's explicit test budgets.

Status is ISSUES rather than claiming AG02–AG07 universally closed. All accepted slices have passing focused behavior and combined gates; remaining host, admission, and broader integration boundaries are explicit.
