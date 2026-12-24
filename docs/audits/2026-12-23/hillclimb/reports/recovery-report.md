# Recovery checkpoint

Status: **ISSUES / continuation required**. This is a context-capacity handoff, not an external blocker and not a claim that O3–O6 are complete. No pushes. Worktree clean.

Base: `3b0ccdf41ed0cedaa83974192dd9ca2c1386287e`.
Head: `b34a2165769162579d7b1cb4ef2b9471629f7813`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/recovery`, branch `codex/hillclimb-recovery`.

## Accepted units

1. `8a1768b604be5fd9ade4ae3c50a56215f37ad239`: isolate malformed cached proposal read/validation errors per file. Missing/disappearing files skipped. Valid stale proposals retain flags and refusal; valid fresh proposals remain applicable. Sent SHA immediately to lead.
2. `36992ec52b12ab1a3504963920b9be38b17ffb48`: validate all batch claim models and IDs before the mutation loop, declare expected version fields on BatchClaimInput, forward expectations and report conflict-deferred members in routed results.
3. `6d9d29f8df2c6f6fd0126c7fd14c8d036b6f0401`: carry exact canonical preimage from MCP read through engine upsert; detect audited post-check editor save. Shared outer change scope gains writer lock.
4. `65eca4c89c8f4c7bc643db1a7519ee15a166ebda`: expose reentrant workspace mutation lock; nesting works across engine instances on same thread and excludes another thread's cooperating writer.
5. `b34a2165769162579d7b1cb4ef2b9471629f7813`: preflight inline and top-level edge parsed values and identifiers before any batch mutations.

## Interfaces and integration

`KnowledgeGraphEngine.upsert_node(..., expected_markdown_sha256: str | None = None)` is added to the original upsert body. Trust branch renames this body `_upsert_node`, so preserve the argument on that body and explicitly forward it through the trust public wrapper.

- Hash is SHA256 of exact UTF-8 canonical Markdown bytes represented as Python text; `_current_disk_hashes([cid])[cid]` provides it.
- String `absent` requires no canonical file. `None` means no supplied preimage constraint.
- Compare inside the mutation scope before current read and immediately before persistence (including creation).
- Mismatch raises `ClaimWriteConflict(ValueError)` from engine.py; MCP maps it to `conflict_deferred` and `concurrency_conflict: true` without writing.
- The guard catches the audited check-then-edit interval. It is not an OS compare-and-swap and does not protect against an arbitrary editor save after the final check.

`KnowledgeGraphEngine.mutation_lock(self) -> Iterator[None]` is public. It holds the `file_lock(root / '.research' / 'claim_mutations')` advisory lock. Thread-local held-root state makes it reentrant even across independent engine instances on the same thread. `_change_scope` uses it. **Order: mutation_lock first, then review_cycle/history locks.** Trust followup worker `/root/fix_trust_followup` was sent this interface and committed SHA; it plans outer mutation_lock around review wrapper/publication.

Existing mutation methods that read/simulate outside their `_change_scope` are not thereby fully fenced. Revert currently uses history locking directly and still needs outer mutation_lock. A shared engine instance concurrently used by different threads also retains old `_active_before_files` state design; the two-engine tests do not establish shared-instance thread safety.

## Frozen evidence

New committed behavioral suite: `tests/test_audit_recovery_regressions.py`, now 22 cases. All fixtures use pytest temporary directories. Imports were asserted under this worktree before first post-fix run and again at head:

- `/private/tmp/lemmata-hillclimb.SWoOt5/recovery/packages/lemmata-kg/src/lemmata_kg/engine.py`
- `/private/tmp/lemmata-hillclimb.SWoOt5/recovery/packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py`

Frozen expectations were not relaxed. Each unit's before run occurred before its source repair:

| Unit | Before | After | Logs |
|---|---|---|---|
| Listing | 4 failed / 10 at exact base | 0 / 10; ownership combined 25 passed | recovery-listing-before.txt, recovery-listing-after.txt |
| Batch claims/version | 5 failed / 6 new at 8a1768b | 48 combined passed | recovery-batch-before.txt, recovery-batch-after.txt |
| Audited editor race | 1 failed / 1 new | 68 combined passed | recovery-race-before.txt, recovery-race-after.txt |
| Reentrant lock | 2 failed / 2 new | 94 combined passed | recovery-lock-before.txt, recovery-lock-after.txt |
| Top-level edges | 3 failed / 3 new | 54 combined passed | recovery-edges-before.txt, recovery-edges-after.txt |

Commands used `uv run --offline python -m pytest`, appending `-q`, with selections:

- Listing after: recovery + ownership regression files.
- Batch/edge after: recovery regressions, test_kg_storage_workflow.py, test_workbench_phase1.py.
- Race after: recovery, ownership, storage, curator, kg.
- Lock after: recovery, ownership, storage, kg, curator, workbench_phase1.

The final edge run is 54 passing cases at final source. The earlier 94-case full targeted run was before the final edge-only repair; do not label it a 97-case final run. Ruff check passed changed source and regression file; git diff --check passed. Import ordering was fixed in the initial commit before its final SHA; lock-test nested-with formatting was corrected before commit. Consistency search is `recovery-consistency.txt`.

## Rejected O5 hypothesis / frozen residual

Read ownership audit/probe, ADR 0002, engine store/index/snapshot/change history/upsert/proposal/revert/staleness paths, batch handler/schema and curator Stage A/call sites, existing ownership and storage tests, reviewer extra cases, and trust `638fbdb` engine diff. No trust branch merged.

Compared introducing a wholesale alternate store with extending current snapshots/events. Chose existing local state and canonical Markdown. For O5, tried comparing prior disposable SQLite node/edge rows with live Markdown during rebuild, using existing downstream edge/BFS helpers. Frozen four-case desired behavior test: text change/removal should stale child and grandchild; layout/citation-only changes should not; refuted dependent remains refuted.

Baseline: 2 failed / 4. Evidence `recovery-drift-before.txt`; frozen desired tests retained externally at `drift-frozen.py`. **No O5 implementation committed.** The trial implementation caused a targeted run to hang after 84 cases: undo holds history lock, then rebuild sees its own restoration as an apparent external revision, and reconciliation tries to acquire history lock again. Interrupted that trial and removed all trial source/test edits from worktree. `recovery-drift-after.txt` is an incomplete rejected experiment, not a passing gate. The subsequent 94-case gate passes without the experiment.

This rules out treating disposable cache refresh as authoritative observation without distinguishing intentional engine writes/restores. Lead suggests durable observed semantic revisions updated from intended engine postimages, with calibrated legacy first observation. Do not silently mark every claim stale or overwrite all claims. Reuse `_content_sha256`, `_downstream_targets_for_edge`, `_build_downstream_adjacency`, `_collect_downstream_bfs`, and retirement exclusions; union prior/current load-bearing edges matters for removed prerequisites.

## Remaining task: fresh worker should continue

- **O3 incomplete:** guard curator update paths, proposal simulation/apply and ownership decisions at shared mutation boundary; account for expected event versions and all relevant structural preimages. Current direct guard is MCP upsert only. Trust publication followup composes separately. External editor saves after final compare still require explicit limitation, not an all-writer atomicity claim.
- **O4 incomplete:** deterministic malformed claim/top-level-edge cases are repaired; partial I/O failure still can leave canonical/event/proposal writes without recoverable history/watermark state. Preflight does not constitute a durable batch transaction. Add fault tests at claim, proposal, event, history and watermark boundaries. Durable prepared records should name exact completed/remaining subsets and survive restart; preserve successful one-entry batch undo.
- **O5 not repaired:** direct canonical assumption changes/removals still leave dependents verified. Preserve controls (layout/cites, retired statuses, solver literal versus logic hash). Prior revision/unknown-first-observation must be explicit.
- **O6 not repaired:** revert computes full plan before writes but applies deletes/writes sequentially, then ownership/history/event/cache. Fault after first file leaves partial state; retry currently loses full affected subset. Introduce durable prepared undo plan before first canonical mutation, with expected pre/post raw files, full restoration ownership evidence, history/event IDs or idempotence marker, and recovery that refuses intervening human edits. Wrap operation in mutation_lock outside history lock. Keep neighbor edge-merge semantics. Do not describe per-file replacement as all-file OS atomicity.

Suggested next concrete unit: prepared multi-file undo recovery, then extend that domain machinery to batch failures. Freeze file/event/history/sidecar faults and restart/retry/human-edit controls first. Report exact subset on interruption, preserve journal if recovery itself fails, and keep cache reads consistent with canonical disk. No external blocker exists; this checkpoint is solely a context-capacity handoff.
