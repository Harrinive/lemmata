# ISSUES — independent operational confirmation review

- **Verdict:** `ISSUES` (1 reproduced defect in P1; P2, P3, and P4 confirmed clean across all frozen probes, regression gates, and adversarial edge cases)
- **Repository:** `/Users/harry/Documents/Programs/Auto Research`
- **Branch:** `codex/package-audit-hillclimb`
- **Reviewed HEAD SHA:** `657e8de65363653179dce9930468a69a70b48141` (diff inspected: `54e487a..657e8de`, 5 commits: `66b8e06`, `7dc30c5`, `ba5c49f`, `57c58b5`, `657e8de`)
- **Repository hygiene:** Strictly read-only. `git status --short` reports only pre-existing untracked `?? docs/audits/`; zero tracked files, original audit docs, or original probe/evidence files were modified.
- **Evidence directory:** `/tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/`

---

## Reproduced Defect

### 1. Medium-High (P1): `os.killpg` raises `PermissionError` (`EPERM`) on macOS/Darwin when chaining a raising preexisting `SIGTERM` handler or unwinding over a zombie child

- **Location:** `packages/lemmata-core/src/lemmata_core/agent_runner.py:223-224` and `packages/lemmata-core/src/lemmata_core/agent_runner.py:280-288`
- **Reproducing tests (`/tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/test_ops_confirm_edges.py`):**
  1. `test_p1_preexisting_callable_sigterm_chains_after_reaping_group[raise]`
  2. `test_p1_zombie_child_before_exception_does_not_clobber_with_eperm`
- **Observed failure:**
  When a main-thread caller installs a standard preexisting callable `SIGTERM` handler that raises (for example `raise SystemExit(42)` or a shutdown exception):
  1. `terminate()` (`:223-224`) calls `os.killpg(proc.pid, signal.SIGKILL)`, killing the child process group and leaving `proc` as an unreaped zombie.
  2. `terminate()` (`:226`) invokes `previous_sigterm(signum, frame)`, which raises `SystemExit(42)`.
  3. Unwinding enters `finally:` (`:276`), restores the `SIGTERM` handler (`:278`), and executes `os.killpg(proc.pid, signal.SIGKILL)` a second time (`:281`) *before* `proc.wait()` (`:283`).
  4. On macOS/Darwin, `killpg(pgid, SIGKILL)` on a process group whose only remaining member is an unreaped zombie returns `EPERM` (`PermissionError: [Errno 1] Operation not permitted`), **not** `ESRCH` (`ProcessLookupError`).
  5. Because `:280` suppresses only `ProcessLookupError`, `PermissionError` replaces `SystemExit(42)` (process exits with code `1` and an unhandled `PermissionError` traceback instead of the handler's `SystemExit(42)`), skips `proc.wait(timeout=_CLEANUP_SECONDS)` (`:283`), and skips closing `proc.stdout`/`proc.stderr`/`proc.stdin` (`:285-287`).
  6. The same `EPERM` clobbering reproduces whenever a short-lived child exits (becoming an unreaped zombie) just before an exception unwinds into `finally:` (`test_p1_zombie_child_before_exception_does_not_clobber_with_eperm`), and would likewise fire at `:224` if `SIGTERM` arrives after `proc` became a zombie.
- **Darwin kernel behavior verified directly:**
  If `proc` is a zombie *and* a live ordinary descendant still exists in `proc.pid`'s process group, `os.killpg(proc.pid, signal.SIGKILL)` succeeds (`0`) and kills the live descendant; only once no live members remain in the group does Darwin return `EPERM`.
- **Minimal repair guidance:**
  Suppress `(ProcessLookupError, PermissionError)` around `os.killpg(proc.pid, signal.SIGKILL)` at both `agent_runner.py:223-224` and `agent_runner.py:280-281` (or via a 2-line local helper), ensuring `proc.wait(timeout=_CLEANUP_SECONDS)` and stream closure in `finally:` are always reached and the chained `SIGTERM` handler's exception / exit code propagates intact. Add regression coverage for a raising preexisting callable `SIGTERM` handler (`SystemExit`) and zombie-child exception unwind.

---

## Verification Matrix & Exact Commands

### 1. Frozen probes replay (unmodified behavioral assertions)

- **Original file SHA256 (verified before and after):**
  `5331eac5d792f0cee10183192b3a62bba2c733d5cab99e2604a23cb6f11f5c53  /tmp/lemmata-hillclimb.SWoOt5/operations-review-probes.py`
- **Copied probe:** `/tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/operations_confirm_probes.py`
- **Exact `diff -u` (`/tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/frozen-probes.diff`):**
  ```diff
  --- /tmp/lemmata-hillclimb.SWoOt5/operations-review-probes.py	2026-12-23 21:45:21
  +++ /tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/operations_confirm_probes.py	2026-12-23 22:09:22
  @@ -12,7 +12,7 @@
   import lemmata_core.agent_runner as agent_runner
   import lemmata_cli.lifecycle as lifecycle
   
  -ROOT = Path('/tmp/lemmata-hillclimb.SWoOt5/review-operations').resolve()
  +ROOT = Path('/Users/harry/Documents/Programs/Auto Research').resolve()
   for module in (agent_runner, lifecycle):
       assert Path(module.__file__).resolve().is_relative_to(ROOT)
  ```
- **Command:**
  ```sh
  uv run --offline python -m pytest -q -o addopts='--strict-markers' /tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/operations_confirm_probes.py
  ```
- **Result:** **9 passed, 0 failed, 0 skipped** in 3.78s (`frozen-probes.log`).

### 2. Operational 16-file regression gate & module provenance

- **Imported module `__file__` provenance (`module-provenance.log`):**
  - `lemmata_core.agent_runner`: `/Users/harry/Documents/Programs/Auto Research/packages/lemmata-core/src/lemmata_core/agent_runner.py`
  - `lemmata_cli.lifecycle`: `/Users/harry/Documents/Programs/Auto Research/packages/lemmata-cli/src/lemmata_cli/lifecycle.py`
  - `lemmata_hpc.adapter`: `/Users/harry/Documents/Programs/Auto Research/packages/lemmata-hpc/src/lemmata_hpc/adapter.py`
  - `lemmata_hpc.submissions`: `/Users/harry/Documents/Programs/Auto Research/packages/lemmata-hpc/src/lemmata_hpc/submissions.py`
- **Command:**
  ```sh
  uv run --offline python -m pytest -q -o addopts='--strict-markers' \
    tests/test_hpc.py tests/test_hpc_lifecycle_regressions.py tests/test_hpc_submission_regressions.py \
    tests/test_hpc_publish_recovery.py tests/test_hpc_scope_handoff.py tests/test_audit_infrastructure_regressions.py \
    tests/test_gc.py tests/test_audit_installation_regressions.py tests/test_lifecycle.py \
    tests/test_agent_process_limits.py tests/test_execution_limits.py tests/test_context_limits.py \
    tests/test_selection_witnesses.py tests/test_terminal_checks.py tests/test_lifecycle_ownership.py \
    tests/test_hpc_operation_review.py
  ```
- **Result:** **218 passed, 0 failed, 0 skipped** in 15.82s (`operational-gate.log`).

### 3. Adversarial edge-case probes (`test_ops_confirm_edges.py`)

- **Command:**
  ```sh
  uv run --offline python -m pytest -v -o addopts='--strict-markers' /tmp/lemmata-hillclimb.SWoOt5/closure/ops-confirm/test_ops_confirm_edges.py
  ```
- **Result:** **55 passed, 2 failed, 0 skipped** in 8.29s (`adversarial-edges.log`).

#### Edge cases exercised by slice

- **P1 (`agent_runner.py`) — 5 passed, 2 failed:**
  - `FAIL`: Preexisting callable `SIGTERM` handler that raises `SystemExit(42)` (`test_p1_preexisting_callable_sigterm_chains_after_reaping_group[raise]`) — owned descendant is killed and handler is invoked, but `finally:`'s second `os.killpg` raises `PermissionError` on macOS, clobbering `SystemExit(42)` and skipping `proc.wait`/stream closure.
  - `FAIL`: Short-lived child exiting to zombie before exception unwinds into `finally:` (`test_p1_zombie_child_before_exception_does_not_clobber_with_eperm`) — `finally:` raises `PermissionError`, clobbering the caller's exception.
  - `PASS`: Non-raising preexisting callable `SIGTERM` handler (`[flag]`) reaps owned group, runs chained handler, restores handler, returns `-9`.
  - `PASS`: `signal.SIG_IGN` is respected (SIGTERM ignored, child finishes normally, `SIG_IGN` preserved).
  - `PASS`: Handler restored after selector exception (`test_p1_handler_restored_after_exception`).
  - `PASS`: Deliberately independent grandchild session (`start_new_session=True`) survives supervisor `SIGTERM` while ordinary sibling descendant in the owned group is killed.
  - `PASS`: Worker-thread invocation (`threading.Thread`) cleans up ordinary descendant on timeout and succeeds on normal exit without raising `signal only works in main thread` or touching the main thread's `SIGTERM` handler.
  - *Race inspection:* `subprocess.Popen(..., start_new_session=True)` runs `setsid()` in the child before returning to Python via CPython's `_posixsubprocess` exec pipe, so there is no PGID-creation race. A small ~10-statement Python window exists between `Popen` returning (`:206`) and `signal.signal(signal.SIGTERM, terminate)` (`:230`), noted as an inherent micro-window rather than a reproduced failure.

- **P2 (`lifecycle.py`) — 24 passed, 0 failed:**
  - `PASS`: Fail-closed ownership rejection across 14 edge cases: empty `uv-receipt.toml`, empty `requirements = []`, legacy string requirement `["lemmata"]`, `lemmata` not primary (`[{name="other"}, {name="lemmata"}]`), non-table `tool = "lemmata"`, invalid UTF-8 receipt bytes, missing `bin/python`, `uv tool dir` nonzero exit / empty output / relative path / `OSError` / `TimeoutExpired`, bundled root outside `sys.prefix`, and mismatched `lifecycle.__file__`.
  - `PASS`: Symlinked `sys.prefix`, symlinked `_bundled` root, symlinked `uv tool dir`, and extra `--with` requirement (`[{name="lemmata"}, {name="ipython"}]`) resolve consistently and succeed on dry-run preview.
  - `PASS`: Positive owned upgrade launches owned `bin/python` with `-I` (isolated mode verified via `sys.flags.isolated == 1` and poisoned `PYTHONPATH` ignored), runs replacement code in a new PID, and preserves all 16 serializable arguments — both with `None` optionals remaining `None` and with paths containing spaces, single/double quotes, `$()`, and Unicode (no injection or argument loss).
  - `PASS`: Failed upgrade (`nonzero`, `OSError`) and failed/malformed child handoff (`empty`, `bad-schema`, `oserror`, `timeout`) stop immediately with zero execution of old integrations (`install_acpira_plugins`, `register_mcp_clients`, `install_lemmata_vscode_extension`).
  - `PASS`: Source-checkout `update` sync (`uv sync --group dev`) unchanged; wheel `setup` (non-update) does not require uv tool ownership.

- **P3 (`submissions.py`, `adapter.py`) — 16 passed, 0 failed:**
  - `PASS`: All three submit transports (`ssh`, `srunx`, `fallback` ControlMaster) reject invalid manifests before any dispatch or ControlMaster preflight, leaving no intent file, and persist normalized snapshots that survive manifest deletion on replay.
  - `PASS`: Malformed/missing manifests (missing file, `{}`, YAML null/list/scalar/syntax error, invalid UTF-8, missing `local_target_dir`, missing `remote_dir`) fail preflight without creating stuck intents, and correcting the file accepts cleanly once.
  - `PASS`: Automatic identity ignores manifest bytes (manifest edits do not duplicate implicit jobs) while script-byte edits create a distinct automatic identity; explicit repeated experiment (`submission_id='exp-2'`) with a different manifest dispatches a separate job with its own snapshot; reusing the same explicit `submission_id='exp-1'` with a different `artifact_manifest_path` raises `ValueError`.
  - `PASS`: Legacy manifest-bound implicit intent (missing `'artifact_manifest'` key, matching `spec`) refuses silent duplicate dispatch and directs reconciliation or new `submission_id`; unrelated legacy intents and explicit `submission_id` submissions are unaffected.
  - `PASS`: Replay after a job reaches `completed` preserves inactive lease state and the original manifest snapshot even after the local manifest file is deleted.

- **P4 (`adapter.py`, scheduled `runtime.on_slurm_poll`) — 10 passed, 0 failed:**
  - `PASS`: `squeue` `PENDING`/`COMPLETING`/`RUNNING` vs `sacct` `COMPLETED`/`FAILED` preserves live non-terminal state, keeps lease active, blocks second submit under `cap=1`, prevents premature pull via actual `runtime.on_slurm_poll({'cwd': str(tmp_ws)})` (with resolved temp-root assertions), and subsequent `reconcile_submission` delegates to `status()` without querying `sacct` when live in `squeue`.
  - `PASS`: Distinct matching job IDs (`two-in-squeue`, `two-in-sacct`, `squeue-and-extra-sacct`) stay conservatively ambiguous (`SbatchIndeterminateError`), write no `cluster_jobs.json`, and keep capacity reserved.
  - `PASS`: Accounting-only completion (`squeue` empty stdout, `sacct` with `.batch`/`.extern` step lines and unrelated comments) ignores step rows, marks lease inactive, releases capacity for the next submit under `cap=1`, and pulls exactly once across 3 repeated `on_slurm_poll` ticks.
  - `PASS`: Job array IDs (`21_0`) and multi-line `squeue` output preserve the first live observation over terminal `sacct`.

---

## Caller & Consistency Check

- Audited all callers of `run_agent_subprocess` (`lemmata_kg/loop.py:325,586`, `lemmata_kg/synthesizer.py:595`), `run_lifecycle` (`lemmata_cli/main.py:953,1046`), `SubmissionStore` (`lemmata_cli/mcp_compute.py:365-366`, `lemmata_hpc/adapter.py:513`), `_record_submission` (`lemmata_hpc/adapter.py:768,793,841`), and `reconcile_submission` (`lemmata_cli/mcp_compute.py:387`). Zero signature or contract mismatches.
- The non-bug note in `HANDOFF.md` / `operations-final-review.md` regarding aggregate sibling review visibility is explicitly **not** treated as a defect here.

## Scope Limits

- Verified on macOS (Darwin, Python 3.12.2) using offline stand-in stubs and temporary workspaces under `tempfile.gettempdir()`.
- Does **not** exercise live Slurm/SSH/rsync clusters, real `uv tool upgrade` or release-to-release upgrades, native VS Code/Acpira client activation, Windows process-group supervision, `SIGKILL` / power-loss durability, or noncooperating filesystem writers.

---

## Re-verification at HEAD `09d028c90c358dbec68cf41b49cdba9008516f96` (2026-12-23)

- **Final Verdict at `09d028c`:** **`PASS`**
- **Verified HEAD SHA:** `09d028c90c358dbec68cf41b49cdba9008516f96` (`codex/package-audit-hillclimb`)
- **Delta inspected (`git show 2b34f1c`):**
  - `packages/lemmata-core/src/lemmata_core/agent_runner.py:223` and `:280`: `with suppress(ProcessLookupError, PermissionError):` around both `os.killpg(proc.pid, signal.SIGKILL)` calls.
  - `tests/test_agent_process_limits.py`: added `test_raising_sigterm_handler_propagates_after_reaping_group` and `test_zombie_child_unwind_preserves_caller_exception`.
- **Repository & original evidence integrity:**
  - Strictly read-only: `git status --short` shows only pre-existing untracked `?? docs/audits/`.
  - Original `/tmp/lemmata-hillclimb.SWoOt5/operations-review-probes.py` SHA256 unchanged: `5331eac5d792f0cee10183192b3a62bba2c733d5cab99e2604a23cb6f11f5c53`.
  - Imported module `__file__` provenance verified under `/Users/harry/Documents/Programs/Auto Research/packages/` (`module-provenance-09d028c.log`).
- **Fresh re-run results (zero assertion changes):**
  1. **Frozen probes (`operations_confirm_probes.py`):** **9 passed, 0 failed, 0 skipped** in 2.04s (`frozen-probes-09d028c.log`).
  2. **Adversarial edge-case probes (`test_ops_confirm_edges.py`):** **57 passed, 0 failed, 0 skipped** in 7.15s (`adversarial-edges-09d028c.log`), confirming both previously failing Darwin zombie-group `EPERM` reproductions (`test_p1_preexisting_callable_sigterm_chains_after_reaping_group[raise]` and `test_p1_zombie_child_before_exception_does_not_clobber_with_eperm`) now pass cleanly.
  3. **16-file operational regression gate:** **220 passed, 0 failed, 0 skipped** in 19.45s (`operational-gate-09d028c.log`).
- **Scope limits:** Same offline stand-in and Darwin host scope limits as recorded above.
