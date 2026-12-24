# HPC continuation — ISSUES (tested repair slices pass; live boundaries remain)

Actual base: `e6bd28162c82ab78ece06d952fd876f4b0351f71`.
Final: `3a3303d56b7e3a74e261e083c6c7f98cb0ee9d20`.
Worktree: `/private/tmp/lemmata-hillclimb.SWoOt5/hpc-continuation`, branch `codex/hillclimb-hpc-continuation`; clean at report.

Unique HPC commits, in order:

- `e5991af`: queue/accounting reconciliation, exact cluster+job association, durable pending/completed pull state.
- `f03ae8c`: supervisor-owned immutable named admission policy in core.
- `c0062cc`: durable pre-request submission identity, replay guard, atomic reservation, reconciliation, both adapter paths and MCP exposure.
- `a20cc0f`: durable multi-file publication rollback journal, all-member recovery preflight, accepted transfer receipt, malformed manifest isolation.
- `5744d20`: supervisor scope propagation to worker environment and explicit Claude/Codex MCP server environments.
- `7e5c74b`: actual scheduler callback/MCP boundary tests; recovery typing and inherited fallback plan signature.
- `3a3303d`: capacity union includes legacy tracked active/unknown jobs without double-counting matching intent/job projections.

The branch also cherry-picked execution originals `e8d4fa8`, `6637f24`, `5329b99`, `0084163`, `8fbe725`, `25020b1` as `07b22a6`, `773c03e`, `8e53ab1`, `3e03285`, `0c857f7`, `ec69ec6` solely to implement/test the agreed scope handoff. **Do not replay these six on the parent's already-integrated execution work.**

## Context, shape, and ownership

Read worker protocol, original infrastructure audit, previous infrastructure repair report, execution handoff/report, relevant ADR/local-state conventions, core job/manifest/protocol definitions, complete submission/status/pull paths and fallback implementation, scheduler/service/MCP consumers, job/lease stores, subprocess/loop MCP configuration, and existing HPC/workbench/cleanup regressions. Source imports under the isolated uv environment were explicitly checked under this worktree's packages.

Compared overloading `cluster_jobs.json` with pre-ID rows against a separate submission-intent ledger. Chose `.research/cluster_submissions.json`: a submission can exist without any scheduler job ID; `cluster_jobs.json` stays a job projection. Existing file locks serialize read/modify/write. New intent state persists and fsyncs before any runner request. Local bytes and explicitly selected spec fields bind the reusable identity; same identity/different spec fails, implicit equivalent calls replay, and deliberate repeats need a new identity. Unknown/submitting outcomes cannot replay. Explicit rejection frees capacity. TimeoutExpired and lost replies become indeterminate. Queue/accounting queries match exact persisted Slurm Comment identity; missing metadata stays unknown.

`lemmata_core.admission.configure_admission(root, scope, max_cluster_jobs)` owns immutable supervisor policy. Only the scope selector travels in worker/MCP env. None permits local work but blocks managed submission with estimate guidance; zero admits none. Reservations count uncertain intents plus the deduplicated cluster+job union from active intents and tracked jobs, including pre-upgrade tracked rows. One scope persists across a supervisor run's cycles. A finished local supervisor does not cancel or expire independent remote jobs. This is a cooperating local managed-adapter boundary, not control over arbitrary direct SSH, external scheduler clients, or other workspaces.

Both Srunx SSH/CLI and the fallback adapter use the durable wrapper. Fallback's current invoker schema is explicitly limited to name/script/work_dir/memory/time; unsupported resource/staging options fail instead of being dropped. Its invoker must preserve the supplied comment in Slurm Comment metadata. It uses SSH queue/accounting for identity reconciliation. Failure to retain metadata leaves the intent uncertain rather than permitting resubmission.

Polling retains absent jobs as unknown until accounting confirms terminal status; failed/cancelled outcomes do not become completed. Job-local manifests are attached when artifact_manifest_path is supplied at submission. Scheduler pulls require matching job manifests, not a global manifest or the first cluster. Pull state and results survive repeated ticks; malformed manifests fail per job without blocking valid siblings.

Publication uses staged files and durable backups/plan before any replacement, fsyncs content/metadata, and records completion before cleanup. Restart recovery preflights every member and required backup before restoring anything. Detected human edits block the whole rollback. Scheduled transfer identity binds cluster, job, and manifest; a durable accepted receipt closes the crash window between output publication and job-ledger acknowledgment. A retry reuses that receipt without transferring over post-interruption human corrections.

## Measurement

All scheduler, SSH, rsync, MCP invoker, and model runners were local deterministic stubs. Crash probes invoke only the isolated environment Python process and `os._exit`, writing synthetic temporary text files. Every actual Acpira callback is passed `cwd`, with assertions immediately before each call that the resolved workspace equals the temporary fixture and is beneath the OS temp root. No scientific user binaries, real workspace state, client settings, SSH hosts, models, or remote transfers were operated on.

| Frozen set | Before failures / total | After | Evidence |
|---|---:|---:|---|
| Lifecycle (base e6bd281) | 5 / 6 | 0 / 6 | hpc-lifecycle-before.txt; hpc-lifecycle-after.txt (45-case combined gate) |
| Submission (after lifecycle, before submission code) | 9 / 10 | 0 / 10 | hpc-submission-before.txt; hpc-submission-after.txt (61-case combined gate after supplemental cases) |
| Actual abrupt publish (c0062cc) | 2 / 3 | 0 / 3 | hpc-publish-before.txt; hpc-publish-after.txt |
| Malformed sibling + crash before scheduler ack | 2 / 2 | 0 / 2 | hpc-pull-ack-before.txt; hpc-publish-after.txt (90-case combined gate) |
| Supervisor scope (ec69ec6) | 4 / 5 | 0 / 5 | hpc-scope-before.txt; hpc-scope-after.txt (68-case combined gate) |
| Legacy admission union (7e5c74b) | 1 / 2 | 0 / 2 | hpc-legacy-before.txt; hpc-legacy-after.txt (24 cases) |

All evidence above resides in `/tmp/lemmata-hillclimb.SWoOt5/`. The malformed/ack failing gate was recorded after initial journal implementation but before the final receipt/isolation changes; it is not represented as an exact committed-base run.

Final selected gate: **0 failed / 127 tests**, `hpc-continuation-final.txt`:

```sh
uv run pytest -q -o addopts=--strict-markers tests/test_hpc.py tests/test_hpc_lifecycle_regressions.py tests/test_hpc_submission_regressions.py tests/test_hpc_publish_recovery.py tests/test_hpc_scope_handoff.py tests/test_audit_infrastructure_regressions.py tests/test_gc.py tests/test_execution_limits.py tests/test_loop.py tests/test_workbench_phase1.py
```

Changed-file Ruff passes (`hpc-ruff.txt`); mypy passes all eight selected implementation files (`hpc-mypy.txt`). `git diff --check` passes. Project-wide concept/reference consistency search is saved as `hpc-consistency.txt`. Actual callback and registered MCP timeout/replay/status gates pass (`hpc-boundaries-after.txt`, 30 cases).

Measurement corrections: initial lifecycle collection imported a nonexistent service module; corrected to canonical workbench_service. Initial positive-control ordering also observed a real configured profile because cluster discovery was not isolated; all subprocess calls were already stubbed. Added an autouse empty-profile discovery fixture, restored source to exact HEAD for the corrected failing baseline, and froze expectations there. The final baseline is 5 failures/6, superseding the initial 6-failure attempt. A supplemental script fixture initially omitted required job-name lint metadata; adding that fixture directive made it exercise byte-mismatch behavior. Newly added boundary tests briefly lacked Path imports after Ruff removed previously unused imports; those setup errors were corrected. No assertion was weakened. Three older tests intentionally launch distinct trial simulations with the same spec; they now supply distinct explicit submission IDs to preserve their intended repeated-experiment coverage under replay semantics.

## Remaining boundaries and next review targets

- Real Slurm queue/accounting delays, Comment persistence/format widths, accounting retention, federated/array metadata behavior, and fallback third-party invoker support remain unobserved. These deterministic scheduler models do not certify live operation. Missing identity metadata conservatively blocks replay.
- Local managed adapters enforce atomic admission. Direct SSH/scheduler clients, another workspace's state, and arbitrary agents modifying local policy files lie outside that boundary. Existing noncooperating writers can race filesystem preflight/replacement or edit state independently.
- Multi-file publication is recoverable, not instantaneously invisible to readers. Actual process death was tested at two decisive boundaries; real power-loss, disk failure, and every instruction boundary were not fault-injected. Fsync ordering is implemented, not a blanket power-failure guarantee. Recovery retains backups/journal when a visible human edit conflicts and requires resolving that conflict before a new pull.
- Scheduled cached results are historical accepted transfer receipts (`reused: true`); they do not re-certify later human-edited destination bytes. Manual pulls without transfer identity still perform a new requested transfer.
- Job manifests are explicitly associated at submission via artifact_manifest_path. Legacy global manifests are deliberately not guessed onto jobs; such jobs need an associated manifest for automatic pull.
- Initial GC residuals from infrastructure-report.md are unchanged (noncooperating reference writers, crash mid quarantine, metadata identity assumptions, broader malformed canonical roots). This continuation does not claim the whole infrastructure audit universally closed.
- Broader repository integration, native client behavior, and live scheduler observation remain parent review targets. No main merge, push, contracts/canons/README/promotional changes, forged approvals, or cryptanalytic work occurred.
