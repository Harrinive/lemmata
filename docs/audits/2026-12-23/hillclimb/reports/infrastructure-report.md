# ISSUES — infrastructure GC and transfer repair

Base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`
Final: `71e94ff6f29186c477c18ac91c3429ced0d17f31`

Accepted commits:
- `96a93a7b5ae1705234a1123bb4f5003bc247c674`: cleanup snapshot/settings, shared batch revalidation, pinned dataset protection, pending KG fail-closed guard.
- `71e94ff6f29186c477c18ac91c3429ced0d17f31`: staged transfer, current-transfer receipt, publish exception rollback.

Changes reuse CleanupPlan/CleanupCandidate and existing ReachabilityCollector, pinned-run projection, ArtifactManifest and checksum helper. Existing serialized plan is smaller than a second approval ledger; candidate identity and original binary-protection settings travel with that model across MCP/CLI. Older plans require replanning. File identity uses device/inode/mode/size/mtime_ns/ctime_ns, recursively for directory descendants. No cryptanalysis or forged approvals were used. Each regression uses a genuine original plan. Settings and identity enter ordinary deterministic plan generation.

Both `.research/pending_revert.json` and `pending_batch.json` stop reachability rather than certifying a partial graph. CSV/general data_files use study service's `#` fragment convention; hdf5_datasets keep existing `::` / `#` handling. Restores and retention tests remain passing.

Transfer receives into an empty sibling temporary directory. Nonzero receiver exit publishes nothing; receipts list only staged files and include job and cluster. Prior manifest checksum entries and unrelated resident files are excluded. Received unchanged bytes may still be listed because empty staging receives them again; bytes_pulled means staged file sizes, not network wire bytes. Handled publication exceptions restore replaced files. The adapter docstring states the limits.

## Measurement

Isolated `.venv` created by `uv sync --group dev` in assigned worktree. `uv run python` confirmed imported core and GC paths under `/private/tmp/lemmata-hillclimb.SWoOt5/infrastructure/packages/` (not main checkout). All runners in transfer tests are deterministic local receivers; no SSH, real cluster config, model invocation or Acpira callback was executed.

Frozen initial cases on exact base: `uv run pytest -q -o addopts=--strict-markers tests/test_audit_infrastructure_regressions.py`: **11 failed / 18**, 7 controls pass. `/tmp/lemmata-hillclimb.SWoOt5/infrastructure-before.txt`.
Additional pending-marker tests before guard: **2 failed / 2**; `infrastructure-pending-before.txt`.
GC gate: same file + `tests/test_gc.py`: **25 passed / 25**; `infrastructure-gc-final.txt`.
Transfer tests before adapter change: **2 failed / 2**; `infrastructure-pull-before.txt`.
Receipt/prior-manifest and publication-rollback tests before followup fix: **2 failed / 2**; `infrastructure-publish-before.txt` (this is after initial staging edit, not exact base).
Final gate: `uv run pytest -q -o addopts=--strict-markers tests/test_audit_infrastructure_regressions.py tests/test_hpc.py tests/test_gc.py`: **44 passed / 44**; `infrastructure-final.txt`.
Ruff relevant files passed after import formatting fix. `git diff --check` passed. Concept consistency search: `infrastructure-consistency.txt`.
No assertion expectations were changed after freezing.

## Remaining work / next continuation

- Audit 3 unchanged: scheduled polling still conflates bare IDs and queue disappearance; needs cluster+job identity, accounting-confirmed completion, job-associated manifest and durable retry.
- Audit 4 unchanged: durable pre-submission intent, timeout classification, restart reconciliation, idempotent caller identity and explicit distinct repeat semantics still needed. Coordinate task-specific budget admission with intent lifecycle.
- Audit 5 residual: abrupt process death/power failure during multi-file publication needs durable journal/recovery. Current exception rollback is not crash atomic. No concurrent destination writer locking; noncooperating writers can race checks/publish. Temporary backups can be lost on rollback failure.
- GC residual: noncooperating writers can change references after preflight; no global writer coordination. Crash mid multi-candidate quarantine can still precede final index persistence (base issue). File identity is metadata based, not a content digest.
- Real scheduler visibility/accounting metadata, network rsync failure ordering and Slurm retry semantics remain live gaps; deterministic tests do not certify them.
- Canonical reference readers still have existing permissive handling of malformed roots; this slice specifically guards unresolved transaction markers, not every corrupt input format.

No README/images/contracts/canons edits, integration, push, real-root runtime mutation or software installation outside the isolated environment.
