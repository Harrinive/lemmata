# PASS — four operational review repairs (offline supported scope)

Actual base: `bb4d8916b1f29e0e1c5f0ee88798ed6a74cd3967`.
Final: `1dfb5f49bfad41d26c333a5599de755694a6799e`.
Branch: `codex/hillclimb-operation-review-fixes`.
Worktree: `/private/tmp/lemmata-hillclimb.SWoOt5/operation-review-fixes`.
Final tracked working tree is clean. No push, PR, release, real upgrade, native installation, real SSH, scheduler job, or remote transfer occurred. README, docs/assets, contracts, scientific canons, and original review evidence are unchanged. No delegation or cryptanalytic work occurred.

## Accepted commits and behavior

1. `0af9c5eb678bfecab5f3719853e54777b1e1aca8` — P1: the main-thread runner owns a temporary SIGTERM handler during supervision, kills only its child's ordinary process group, forwards the preexisting callable/default handler, respects SIG_IGN, and restores the previous handler on normal/timeout/exception exit. Existing SIGINT, timeout, bounded output, and successful-process controls remain. Independent process sessions survive ordinary group cleanup. Thread callers retain timeout/exception cleanup but cannot install process handlers; research-loop documentation states this boundary.
2. `b517673510ef020c1a92d3dd2c24452127d33850` — P2: wheel layout does not authorize an upgrade. The active module's bundled root must be under the active sys.prefix; the receipt must identify Lemmata; the selected uv executable's tool-directory query must identify that same environment; and the environment interpreter must exist. Unknown ownership returns one failed action before any upgrade/integration. Supported upgrades launch that owned interpreter with `-I`, importing replacement lifecycle code and passing the selected role/profile/client/scope/paths/optional setting through a JSON argument. Failed upgrade or failed/malformed handoff stops, with no execution of old integrations. Source-checkout sync remains unchanged.
3. `1718bc1089ab5ae91fbec222246aa3c775aa2643` — P3: fresh reservations parse/validate associated manifests and persist their normalized snapshots before scheduler dispatch. Post-acceptance projection, reconciliation, and replay use the saved snapshot, even when the local file changes or disappears. Automatic identity continues binding the specification plus script/staging bytes, but manifest content is an association snapshot rather than a retry identity. Deliberate repeat/changed-association experiments use a new explicit submission_id. A matching old manifest-bound implicit intent conservatively reports its identity/job and directs reconciliation instead of silently dispatching a duplicate. All three submit transports share this path.
4. `1dfb5f49bfad41d26c333a5599de755694a6799e` — P4: reconciliation retains the first observation of the same matched job ID (squeue precedes sacct). Stale completed accounting cannot overwrite live running state, release capacity/lease, or trigger scheduled pull. Distinct matching IDs stay ambiguous. Accounting-only completion still releases capacity and pulls once. This final hash includes a type annotation required by mypy; the earlier P4 hash `7507986` is superseded.

The existing submission ledger, job/lease projections, handler boundary, and LifecyclePlan remain the owners. No parallel scheduling state or alternate installation manager was introduced. Compared embedding manifests only in job projections with persisting them on intents: intents are smaller coherent ownership because they exist before a job ID. Compared same-process replanning with fresh interpreter execution: only the latter loads replacement integration implementation. Read WORKER_PROTOCOL, FINAL_REVIEW_QUEUE, review/probe files, execution/HPC/installation reports, architecture/decision index, research-loop/install guidance, runner→loop/synthesizer callers, lifecycle→CLI/install consumers, core job/manifest definitions, submission→projection/status→service/callback paths, and relevant existing controls.

## Frozen evidence and measurements

Every evidence path below is under `/tmp/lemmata-hillclimb.SWoOt5/`.

The independent `operations-review-probes.py` is unchanged. Its copy `operations-repair-probes.py` differs only by changing the asserted import root from the review worktree to this repair worktree. A final exact-text comparison enforces that restriction (`operations-repair-imports.txt`).

| Measurement | Baseline | Fixed | Evidence |
|---|---:|---:|---|
| Copied independent probes at exact bb4d891 | 5 failed, 4 passed / 9 | 9 passed / 9 | operations-repair-baseline.txt; operations-repair-final.txt |
| P1 committed process regressions and original controls | 1 failed, 6 passed / 7 | 8 passed / 8 including added independent-session control | operations-p1-before.txt; operations-p1-controls.txt |
| P1 selected execution gate | — | 36 passed / 36 before independent-session control was added | operations-p1-after.txt |
| P2 frozen ownership/fresh-process cases | 7 failed / 7 | 7 passed / 7 | operations-p2-before.txt; operations-p2-focused.txt |
| P2 lifecycle/audit gate | — | 91 passed / 91 | operations-p2-after.txt |
| P2 final ownership and independent probe controls | — | 9 passed, 7 deselected | operations-p2-controls.txt |
| P3 snapshot/transport cases with corrected fallback fixture and exact bb4d891 submission/adapter source | 5 failed / 5 | 5 passed / 5 within HPC gate | operations-p3-before-corrected.txt; operations-p3-after.txt |
| P3 supplemental legacy refusal at intermediate snapshot implementation | 1 failed, 6 passed / 7 | 7 passed / 7 within HPC gate | operations-p3-legacy-before.txt; operations-p3-after.txt |
| P3 selected HPC gate | — | 58 passed / 58 | operations-p3-after.txt |
| P4 live/ambiguous/accounting callback/capacity cases at 1718bc1 | 1 failed, 2 passed / 3 | 3 passed / 3 within HPC gate | operations-p4-before.txt; operations-p4-after.txt |
| P4 selected HPC gate | — | 61 passed / 61 | operations-p4-after.txt |
| Existing 196 operational controls plus 22 added cases | — | 218 passed / 218, no skips | operations-repair-gate.txt |

Independent command (baseline and final):

```sh
uv run python -m pytest -q -o addopts=--strict-markers /tmp/lemmata-hillclimb.SWoOt5/operations-repair-probes.py
```

Final operational gate:

```sh
uv run python -m pytest -q -o addopts=--strict-markers tests/test_hpc.py tests/test_hpc_lifecycle_regressions.py tests/test_hpc_submission_regressions.py tests/test_hpc_publish_recovery.py tests/test_hpc_scope_handoff.py tests/test_audit_infrastructure_regressions.py tests/test_gc.py tests/test_audit_installation_regressions.py tests/test_lifecycle.py tests/test_agent_process_limits.py tests/test_execution_limits.py tests/test_context_limits.py tests/test_selection_witnesses.py tests/test_terminal_checks.py tests/test_lifecycle_ownership.py tests/test_hpc_operation_review.py
```

Focused commands used the named test files above (P4 baseline selects `-k queue_precedence`). Source modules import beneath this worktree's `packages/`, as asserted in `operations-repair-imports.txt`. The isolated `.venv` was created by uv for this worktree.

Static checks:

```sh
uv run ruff check packages/lemmata-core/src/lemmata_core/agent_runner.py packages/lemmata-cli/src/lemmata_cli/lifecycle.py packages/lemmata-hpc/src/lemmata_hpc/adapter.py packages/lemmata-hpc/src/lemmata_hpc/submissions.py tests/test_agent_process_limits.py tests/test_lifecycle_ownership.py tests/test_audit_installation_regressions.py tests/test_lifecycle.py tests/test_hpc_operation_review.py
uv run mypy packages/lemmata-core/src/lemmata_core/agent_runner.py packages/lemmata-cli/src/lemmata_cli/lifecycle.py packages/lemmata-hpc/src/lemmata_hpc/adapter.py packages/lemmata-hpc/src/lemmata_hpc/submissions.py
git diff --check
```

All pass; logs: `operations-repair-ruff.txt`, `operations-repair-mypy.txt`. The final type-only P4 amendment required no behavior change. Concept/reference consistency evidence: `operations-repair-consistency.txt`. Research-loop now describes enforced managed admission and snapshot/reconciliation semantics, replacing obsolete guidance-only text.

## Fixture corrections and expectation changes

- Original external probe assertions were never changed or weakened.
- Initial P3 fallback stub wrongly treated its SSH control-master preflight like a framed sbatch response. Corrected it to a successful local preflight stand-in, tracked preflights separately, and retained the assertion that invalid manifests cause neither preflight nor dispatch. Reran the five tests with both changed HPC source files temporarily restored from exact bb4d891, then restored the repair bytes in a finally block. `operations-p3-before.txt` is superseded by `operations-p3-before-corrected.txt`; the first attempted post-fix gate had 1 fixture failure/56 and is not acceptance evidence.
- Existing wheel-preview test deliberately changes from “any bundled layout permits uv upgrade” to failed unknown ownership. Positive supported-owner coverage now resides in test_lifecycle_ownership. The original manifest-refresh assertions remain; its runner now simulates the fresh-process return protocol. The failed-upgrade controls inject positive ownership so they still reach and test actual failed-upgrade handling.
- New process-handoff tests launch a disposable no-pip Python venv containing a fixture lifecycle module. A stub upgrade replaces that module; the child process asserts a different PID, retained arguments, and replacement implementation marker. They prove process/argument wiring, not a released package upgrade. Temp fixture roots are asserted before operations. Scheduler/install/transfer runners are stand-ins; callback parameters are `cwd` with resolved temp-scope assertions immediately before invocation.
- Static checking initially required annotating the reconciliation matches dictionary after switching assignment to setdefault; fixed in the final P4 amendment.

## Limits and handoff

All four reproduced findings pass their frozen behavioral assertions. There is no newly established remaining failure in this scoped repair. Root owns integrated full-suite and package/frontend gates and any later independent confirmation. Per the user's stopping instruction, no additional task or review round was started.

POSIX main-thread SIGTERM is the supported signal boundary tested here. This does not establish Windows supervision, arbitrary host shutdown behavior, SIGKILL recovery, or signal ownership for worker threads. Detached sessions and independently submitted jobs remain outside supervisor cleanup. Selected fractional/week-long task budgets and existing timeout/SIGINT/success/transport controls remain passing; no universal duration/job default was added.

Receipt ownership recognizes the current structured uv requirement shape and fails closed on unknown/legacy shapes. The uv source consulted for tool-directory/receipt layout was [uv-tool lib.rs](https://github.com/astral-sh/uv/blob/main/crates/uv-tool/src/lib.rs), [receipt.rs](https://github.com/astral-sh/uv/blob/main/crates/uv-tool/src/receipt.rs), and [tool.rs](https://github.com/astral-sh/uv/blob/main/crates/uv-tool/src/tool.rs). There was no real installer, real release-to-release upgrade, native client activation, live Slurm/accounting/Comment behavior, remote transfer, power-loss, or noncooperating-writer guarantee. Existing general filesystem/crash limitations remain. The source-only sibling-verdict observation was not treated as a proven bug and was not expanded.
