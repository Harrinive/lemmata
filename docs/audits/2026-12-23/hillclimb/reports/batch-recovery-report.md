# O4 durable multi-claim batch recovery

Status: **PASS on assigned base and tested branch. Integration composition with O5/trust requires the explicit notes below; it was not silently merged or claimed tested here.**

Base: `36602536d689683079856e57598abe8c1249f604`.
Final: `a242d4cb81de229aac2cf961a47213cbba748e85`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/batch-recovery`.
Branch: `codex/hillclimb-batch-recovery`.
One coherent commit, clean worktree, no pushes or main integration.

## Chosen operation

Compared incrementally journaling producers plus replaying MCP control flow with staging the complete domain result. Chose staging because protected routing, ownership decisions, generated IDs, downstream staleness, and one undo must not be recomputed from partially changed disk.

The engine stages only canonical Markdown, proposal JSON, local events/history, curator ownership, review-cycle state and claim-observation state. It neither copies nor modifies scientific files. MCP artifact/receipt checks keep the actual workspace root; staged engine receives `evidence_root` pointing to the actual workspace for trust's evidence checks.

Before any live batch write, `.research/pending_batch.json` captures fixed claim/proposal preimages and postimages, event/history identities, JSON leaf deltas, and the original result. The existing `.research/pending_revert.json` remains the undo journal. Recovery merges events/history and JSON leaves rather than rolling back whole files. A change to a touched human field or claim yields an explicit conflict and preserves the pending operation. Unrelated events, seen-history updates, and review pending members survive.

The public engine APIs are `recover_pending_batch()` and `pending_batch_status()`. The MCP tool `recover_pending_batch(workspace=None, inspect_only=False)` exposes both recovery and exact current effect status. Actual status is inferred from disk, so a crash after a producer but before its journal acknowledgement does not misclassify the completed write. Graph reads, cache rebuild, history reads, mutations, and shared pending checking refuse partial batches. Recovery does not rebuild from partial canonical disk.

History stores reversible proposal and review-pending deltas alongside the single batch claim snapshot. One undo removes/restores the batch's proposals and pending review members while preserving unrelated members; proposal edits conflict before any undo mutation. Protected-only proposal batches now also have one undo entry. Undo-of-undo works. A completed/replaced review cycle is not resurrected. Events/history remain append-only within their established retention behavior.

Lock order remains workspace mutation, review cycle, history. Recovery holds review lock through all application; begin/finish cycle cannot race marker application. Pending undo blocks batch preparation/recovery; pending batch blocks undo.

## Verification

Isolated `.venv` created with `uv run --offline`; actual imports asserted under this worktree:

- `packages/lemmata-kg/src/lemmata_kg/engine.py`
- `packages/lemmata-kg/src/lemmata_kg/batch_recovery.py`
- `packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py`

All fixture workspaces are pytest temporary roots. Actual process-exit test uses the same Python interpreter. Artifact test asserts the actual workspace is supplied to validation, scientific bytes remain unchanged, and the scientific file is absent from staging.

- Exact-base frozen desired behavior: **5 failed / 6**, `batch-recovery-before.txt`. Same original external frozen source already supplied by predecessor.
- Final unchanged external frozen test: **0 failed / 6**, `batch-recovery-frozen-after.txt`.
- Added coherent side-effect undo assertions before implementation: **2 failed / 2**, `batch-recovery-undo-before.txt` (core O4 implementation was already uncommitted at this point; this is not represented as another exact-base run).
- Final combined gate: **133 passed**, `batch-recovery-gate-final.txt`.
- Ruff on all four changed files and `git diff --check`: passed.
- Project consistency search: `batch-recovery-consistency.txt`.

Final gate command:

```
uv run --offline python -m pytest tests/test_batch_recovery.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_kg_storage_workflow.py tests/test_audit_ownership_regressions.py tests/test_kg.py tests/test_curator.py tests/test_workbench_phase1.py -o addopts='' -q
```

External unchanged gate:

```
LEMMATA_LOG_DIR=off uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/recovery-continuation-o4-frozen.py -o addopts='' -q
```

New suite has 27 cases. It covers before/after the actual live claim, proposal, event, history and ownership producers; before/after the generic live review/observation JSON producers; original staging-boundary faults; process `os._exit(29)` after the first live claim; repeated recovery failure; post-interruption human edit; exact pending subset; recovery idempotence; protected successful control; one complete undo; unrelated event/history/sidecar preservation; side-effect undo interruption; proposal-only undo; undo-of-undo; evidence-root/no-scientific-copy control; pending-revert refusal; MCP inspection/recovery.

Review/observation sidecar producer tests insert staged marker/observation deltas directly because actual trust/O5 producers live on separate branches. They exercise actual live application and recovery, not those separate branches' policy decisions. Parent must run their integration tests after composition.

One test fixture correction: the artifact evidence control initially supplied a string where `BatchClaimInput.artifacts` requires `ArtifactInput` dictionaries. Changed to `{'file': 'scientific.bin'}`; assertions were not weakened. External frozen test remained unchanged. Local copied frozen test received import formatting and an additional non-null-result assertion only.

## Integration notes (must retain)

1. O5 `e19343e` owns `_write_claim`/`_delete_claim`. Keep O5's implementations during conflict resolution rather than this branch's base fallback bodies. The signatures agree. Ordinary prepared claims use those wrappers.
2. Staged observation JSON deltas acknowledge intended observations even when a canonical write is already complete and skipped on retry. Raw reconciled Markdown that deliberately preserves unknown human metadata is written exactly; its explicitly prepared observation delta follows. Never reconstruct its intended observation from a new disk read.
3. `_check_pending_revert()` now invokes `_check_pending_batch()` first. Keep this when integrating O5 `reconcile_claims()` and read/mutation wrappers so reconciliation never serves a partial batch.
4. Trust `ac1387f` uses `self.project_root` in two evidence locations. Change **only** `review_evidence_snapshot`'s evidence `root` and `select_claim_receipt(self.project_root, node.artifacts)` to `self.evidence_root`. Constructor here defaults `evidence_root` to real project root; stage overrides it with live engine's evidence root. Review-cycle and observation state paths must remain `self.project_root`.
5. Retain the outer review-cycle lock newly added to `revert_change`, and both batch/revert guards. Existing O5 undo postimage acknowledgement remains required.
6. O3 proposal producers may add new proposal events. Full staging already captures appended events; use their stable prepared effect IDs at live application.

## Practical limits and remaining review targets

No whole-store OS atomicity or power-loss durability claim. Files use the existing atomic replace/fsync primitive; directory fsync and torn JSONL append repair are not added. Malformed/torn event tails can still block recovery explicitly. Raw filesystem readers can see a partial batch; supported engine graph readers refuse it. Noncooperating editors can still save after the last preimage comparison; this change neither claims nor implements OS CAS.

Recovery retries are idempotent for the prepared operation. A new unrelated `record_claims_batch` call is not assigned an externally supplied idempotency key. No performance claim.

Next review targets: integration evidence roots in trust; actual O5 reconciliation plus raw preserved Markdown and observation acknowledgement; actual review-cycle producer tests; new MCP tool schema snapshot consumers. No proven remaining standalone O4 failure from the final gate.
