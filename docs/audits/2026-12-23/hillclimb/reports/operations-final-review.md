# ISSUES — independent operational lifecycle review

Reviewed head and final unchanged head: `f0a29c16951a26bf8c76a6d832c280971f65e5ed`, branch `codex/hillclimb-review-operations`, worktree `/private/tmp/lemmata-hillclimb.SWoOt5/review-operations`. No tracked source edits or implementation commits. Final `git status --short` is empty. Four reproduced issues require repair; five failing assertions cover those four issues.

## Reproduced findings

1. **High: ordinary supervisor SIGTERM leaves owned local work running.** `packages/lemmata-core/src/lemmata_core/agent_runner.py:209` starts a new process session, but cancellation at `:259–269` depends solely on Python `finally`. The external probe launches a Python supervisor, its owned worker, and an ordinary worker descendant. SIGTERM exits the supervisor with -15; the descendant subsequently writes `orphan`. SIGINT through the identical setup passes. The harness captures the exact temporary worker PGID, verifies PID=PGID and separation from the harness group, and cleans that group in `finally`; no arbitrary process groups are signalled. This is an ordinary graceful termination gap, distinct from unavoidable SIGKILL or deliberately independent sessions/remote jobs. Minimal repair: establish explicit SIGTERM ownership at the supported supervisor boundary, preserve/restore preexisting handlers, and ensure both the worker group and ordinary descendants are stopped. Keep existing timeout, SIGINT, bounded-stream, and successful-process controls.

2. **High: updating a wheel can upgrade a different installation.** `packages/lemmata-cli/src/lemmata_cli/lifecycle.py:192–196` classifies a bundled layout as a wheel; `:663–670` turns the presence of uv into `uv tool upgrade lemmata` without proving uv owns the executing distribution. An isolated pip-venv-shaped `_bundled` root plus an unrelated fixture uv tool updates the latter from 0.3.0 to 0.4.1 while the active manifest remains 0.4.0; lifecycle reports successful execution. No real installer runs. Missing-uv control passes. Minimal repair: fail closed when ownership of the active install cannot be established, retaining source checkout sync and a positive known-owner update route. After a real supported upgrade, re-enter the installed interpreter/CLI for integrations: recursion at `:889` reloads data but continues old Python implementation. That implementation-reload residual is source-established, not an additional reproduced fifth bug.

3. **High: manifest errors are reported after accepting a remote job, and fixing the local error duplicates work.** `packages/lemmata-hpc/src/lemmata_hpc/adapter.py:792–806` persists successful scheduler state, then parses the optional artifact manifest in `_record_submission`. An invalid `{}` manifest causes ValueError only after fake scheduler acceptance of job 20. Correcting the manifest and retrying the otherwise same spec accepts job 21, because `SubmissionStore.reserve` includes current manifest bytes in the automatic identity. The caller receives only the second job as the successful operation. Two frozen probes cover preflight ordering and this concrete duplicate. A valid-manifest/replay control submits once and attaches job 21 to the stored manifest. Minimal repair: resolve and validate associated local manifests before dispatch, persist the validated association with the intent, and do not turn a post-acceptance local association error into an unqualified submission failure. Keep explicit repeated-experiment identities distinct.

4. **High: uncertain-submission reconciliation lets stale accounting override the live queue.** `packages/lemmata-hpc/src/lemmata_hpc/adapter.py:823–833` reads squeue and sacct into one dictionary and overwrites the same matched identity unconditionally. The probe first stores a genuine lost-reply intent, then returns exact-comment job 21 RUNNING from squeue and COMPLETED from sacct. Reconciliation returns completed, persists terminal state at `:841`, and marks its lease inactive at `:843–844`. Downstream capacity excludes terminal intents/jobs and completed-job transfer can run prematurely. The accounting-only completed control passes. Minimal repair: retain live queue precedence for the same identity/job, as normal `status()` already does; retain conservative ambiguity for distinct matching job IDs. Add a capacity/pull regression for this disagreement, in addition to the frozen result assertion.

## Evidence and controls

All evidence and probe files below are in `/tmp/lemmata-hillclimb.SWoOt5/`. New independent probes assert imports from the exact review worktree; temporary workspaces are asserted under the OS temp root. HPC profiles are explicitly isolated and every scheduler/transfer runner is a stub. Installer commands are stand-ins operating only on fixture trees. No external jobs, clients, SSH, rsync, host upgrades, forged approvals, or cryptanalytic work occurred.

Frozen probe file: `operations-review-probes.py`. Final command, from the review worktree:

```sh
uv run python -m pytest -q -o addopts=--strict-markers /tmp/lemmata-hillclimb.SWoOt5/operations-review-probes.py
```

Final result: **5 failed, 4 passed / 9**, `operations-review-probes-final.txt`. The four controls are SIGINT cleanup, absent uv, valid manifest acceptance/replay, and accounting-only completion. Earlier preserved logs: `operations-review-probes.txt` (2 failed/4) and `operations-review-probes-expanded.txt` (4 failed/6). Assertions were not weakened or changed after observing their failure. Import assertions/output: `operations-review-imports.txt`.

Independently rerun existing focused gate: **196 passed / 196**, no skips, `operations-review-gate.txt`:

```sh
uv run python -m pytest -q -o addopts=--strict-markers tests/test_hpc.py tests/test_hpc_lifecycle_regressions.py tests/test_hpc_submission_regressions.py tests/test_hpc_publish_recovery.py tests/test_hpc_scope_handoff.py tests/test_audit_infrastructure_regressions.py tests/test_gc.py tests/test_audit_installation_regressions.py tests/test_lifecycle.py tests/test_agent_process_limits.py tests/test_execution_limits.py tests/test_context_limits.py tests/test_selection_witnesses.py tests/test_terminal_checks.py
```

Those controls cover selected fractional/week-long budgets and missing-estimate refusal, shared remaining deadlines, failed admitted attempts and CLI failure, bounded streams and context/omissions, paired selection witnesses, terminal postchecks; scoped HPC admission/rejection/uncertainty/replay and legacy union; cluster-local delayed accounting, per-job manifests and malformed sibling isolation; actual abrupt publication/restart, conflict preflight, accepted receipt before ledger acknowledgement; genuine original GC plans with all-member revalidation and pinned dataset references; structural TOML/scope/layout/activation/update behavior. The actual callback case passes `cwd` and asserts its resolved temporary workspace before invocation. Counts alone do not establish the four missing boundaries above.

## Context, source consistency, and limits

Read worker protocol, final review queue, execution/HPC/infrastructure/installation reports, and validation report once available. Read the original agents/infrastructure/architecture/distribution audit reports. Traced runner→loop→CLI, context models/frontier helpers, scope propagation→submission store→both adapter paths→MCP and service poll/pull→scheduled callback, publication receipts/journal, GC shared sweep, and installer manifests/config/activation consumers. Consulted canonical layout/ADR/harness and maintained research-loop/install guidance. Trust/ownership policy internals are reviewed separately.

The selected source documentation still says the cluster cap is only worker guidance (`docs/research-loop.md:11`), despite integrated admission enforcement. Update this development reference with the repair integration; do not defer it to a release. README and promotional assets remain outside this review.

No native client/live scheduler, actual release-to-release upgrade, power-loss, noncooperating filesystem writer, Windows process backend, or production-scale guarantee was established. Existing GC crash/index and raw-writer limitations remain acknowledged, not newly counted failures. Author wheel artifact checks were read, not independently rebuilt in this review. The full integrated package gate is parent-owned.

Source-only follow-up (not a fifth finding): the loop's aggregate target verdict does not expose every non-target pending-review result. Exploration may legitimately retain proposed drafts; assess outcome visibility against the review-event contract separately before defining a regression. This review does not conflate a negative scientific result with a failed process.

Ready for a fresh repair worker using the frozen probes. No added approval gate, release, push, or merge is requested.
