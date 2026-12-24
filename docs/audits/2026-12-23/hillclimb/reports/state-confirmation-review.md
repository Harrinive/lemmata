# PASS — independent confirmation of state repairs S1 / S2 / S3

Reviewed exact head **3534b442636fcad26bc03978c3a9862a80ab46b1** in `/tmp/lemmata-hillclimb.SWoOt5/review-state-confirm` (physical `/private/tmp/...`). Review start and final head are identical. No source, repository tests, documentation, canon, README, assets, or contracts were changed; no implementation commits. `git status --short` is empty and `git diff --check` passes. Main audit comparison base remains `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`; original final-review reproductions were at `b7a03ca9c9c4a8afef0e9b76633694972de43ed9`. This review confirms the integrated repairs, without repeating those baseline runs.

**Scoped result:** no S1/S2/S3 failure reproduced. The affected integrated gate passed **309/309**, including the unchanged behavioral expectations of all **15 frozen independent cases**. Eight additional independent edge probes passed **8/8**. Thus the two accepted runs contain **317 passed, 0 failed, 0 skipped**. These are correctness observations, not a performance or whole-project claim. The root reviewer owns the full integrated suite.

## Context and dependency trace

Read the worker instructions, WORKER_PROTOCOL.md, full state-final-review.md and state-review-fixes-report.md, architectural state/ownership guidance, ADR 0001/0002, verification-review.md, and the relevant organization canon. Inspected repository/package configuration; the four-kind/status/priority models; receipt selection and freshness; convention configuration and prompt bounding; canonical Markdown writes; observation reconciliation; all automatic stale-write sites; curator Stage A; loop worker/finalizer/publication; review ownership; batch staging, effects, conflict validation, retry and reverse effects; MCP single/batch/recovery callers; related regression tests and the exact frozen tests. Repeated the package-wide search for stale writes and review-owner consumers after the probes. No new abstraction or source change was needed.

The ownership picture remains: canonical claims are Markdown; review ownership is the typed `.research/review_cycle.json` record; a prepared batch owns its durable plan and per-effect pre/postimages in `.research/pending_batch.json`. Staging uses the live evidence root. Mutation locking precedes review locking for cooperating mutators and recovery. The public claim kinds remain `assumption`, `analytic`, `numeric`, `question` (`packages/lemmata-core/src/lemmata_core/models.py:191`).

## S1 — retirement guards and traversal: PASS

- `packages/lemmata-kg/src/lemmata_kg/engine.py:372` excludes archived priority and refuted/superseded/quarantined status from automatic stale writes. The explicit action uses the same guard at `:1423` (with the archived error at `:1421`).
- Observation builds causal reachability first, then applies eligibility at `packages/lemmata-kg/src/lemmata_kg/observation.py:77`–`:88`. An ineligible bridge therefore does not stop traversal. Retired raw Markdown is not normalized or rewritten.
- Explicit propagation uses the shared predicate at `engine.py:2274`; convention and logic sweeps use it at `:2451` and `:2501`. Their trigger collection remains outside the write guard, allowing drifted retired roots to reach active descendants.
- Stage A receipt revalidation checks eligibility before the write at `packages/lemmata-kg/src/lemmata_kg/curator.py:599`, then propagates independently at `:602`. Already-stale logic-source suppression remains at `:628`/`:675`.

The repository matrix exercises archived verified/proposed, quarantined, refuted, superseded and active verified controls over observation, propagation, conventions and logic routes: 24 cases, each with an active child beyond the tested bridge. Frozen tests preserve exact retired bytes and cover genuine archived receipt drift. Two new probes additionally use producer-generated receipts, source-byte drift, a quarantined intermediate bridge and an active verified child. Both an archived verified numeric source and the active numeric control reach that child; archived source and quarantined bridge preserve unknown metadata/comments byte for byte. Direct engine edits and accepted proposal updates still invoke the guarded propagation path (`engine.py:1280` and `:3205` onward).

## S2 — selected conventions and honest omissions: PASS

`packages/lemmata-kg/src/lemmata_kg/loop.py:273` chooses the selected receipt's conventions path; the no-receipt fallback follows the configured path. The exact pointer is retained in the payload at `:295`, authorized in the read instructions at `:300`, and labels the excerpt at `:308`. Excerpts longer than 1500 characters disclose the omitted character count and explicitly require reading the full file (`:279`). `conventions_file` is protected from JSON shortening in `packages/lemmata-core/src/lemmata_core/context_limits.py:6`. Snapshot selection remains aligned at `engine.py:1094`–`:1108`; publication still checks the evidence snapshot at `:1123`.

The four repository prompt cases and two frozen prompt cases cover default/custom receipt conventions with short/long text. Two new probes force JSON compaction with a long claim, and assert the exact parsed JSON pointer, matching evidence snapshot key, positive prose-omission count, exact conventions character-omission count, and full-read instruction. The numeric case uses a nested path containing spaces and Unicode; the analytic no-receipt control uses the default conventions. All callbacks capture arguments and return `needs_revision`; none perform a scientific assessment or invoke a model.

Runtime layout overrides are deliberately rejected by the current `LayoutPaths` validator (`packages/lemmata-core/src/lemmata_core/config.py:73`); this confirmation does not claim supported arbitrary config-layout migration. Receipt-selected custom convention paths are independently exercised and pass.

## S3 — closing owner and prepared batch lifecycle: PASS

- `ReviewCycleState` has active/closing state with active default (`engine.py:402`). `begin_review_cycle` acquires mutation then review locks and checks pending batch/undo before replacing an owner (`:1047`–`:1065`, guard chain at `:1862`).
- `finish_review_cycle` retains the same owner as closing while a batch is pending (`:1078`–`:1092`). Closing owners cannot return pending review work (`:1074`) or publish (`:1116`). A finalizer for an older cycle does not remove a successor (`:1085`). The real loop finalizer is `packages/lemmata-kg/src/lemmata_kg/loop.py:755`.
- Prepared review effects retain cycle/pid identity (`packages/lemmata-kg/src/lemmata_kg/batch_recovery.py:107`). Validation and application preserve both that identity and per-leaf conflict checks (`:168`–`:181`, `:219`–`:224`).
- Recovery holds mutation then review locks, validates before replay, idempotently reapplies effects, and updates acknowledgments (`:229`–`:240`). It removes the completed journal at `:242`, then removes a closing owner at `:248`–`:252`. Recovery never publishes a review.

Existing and frozen tests pass through the actual loop, MCP batch tool, genuine receipt producer, failed worker and automatic finalizer. The seven repository lifecycle cases cover repeated recovery faults, subprocess exit, successor refusal before recovery and success after recovery, stale finalizer isolation, exact human Markdown conflict retention, pending-review member conflicts and intervening-cycle conflicts. Numeric claims remain proposed, without invented independent-review events.

Four new probes interrupt before and after journal unlink and before and after owner unlink. Each observes the pending-review member already present and matching canonical claim semantics when journal removal is attempted. Owner removal is observed only after the journal is absent. When the journal remains, successor creation is refused and recovery completes on retry. When only a closing marker remains after journal removal, supported `begin_review_cycle` replaces it successfully. Every case retains one batch history entry, leaves the numeric claim proposed, permits repeated no-pending recovery, and preserves the successor against an old finalizer. These probes do not simulate power loss or claim transaction-level durability.

## Integration control at 3534b44

The final commit replaces the dynamic `engine_module._atomic_write_text` dependency for file effects with the already-imported writer in `batch_recovery.py:200`. Both imports refer to `markdown_store._atomic_write_text` (`markdown_store.py:277`). Test injection now targets the actual call site, `batch_recovery._atomic_write_text`, in `tests/test_batch_recovery.py:48` and `:99`. The related gate exercises all 27 batch-recovery cases, including 14 before/after live-producer boundary cases and protected-claim proposal effects. The fault wrappers require the selected boundary to fire; recovery, event uniqueness, history uniqueness, preserved unrelated data, and undo are asserted. This is a meaningful integration check rather than a silently inactive monkeypatch.

The preceding cleanup commit `59244b3` has identical executable ASTs across its 42 changed Python files after excluding docstrings. A strict raw AST comparison differs because that commit also removes docstrings; it is not literally comment-only AST equality. This wording correction is recorded in `state-confirm-final-checks.json`, not treated as a product failure. The reviewed S1/S2/S3 behavior is tested at the actual final head.

## Evidence and commands

All confirmation artifacts are external under `/tmp/lemmata-hillclimb.SWoOt5/`:

- `state-confirm-provenance-and-copy-diff.log`: exact imported paths, original frozen source SHA256 values, and complete diffs of the replay copies.
- `test_state_confirm_independent.py`, `test_state_confirm_cycle_recovery.py`: new copies of the frozen originals. The only adaptations are the expected import worktree and prompt-output names (`state-confirm-prompt-*`). No behavioral expectation changes. Original hashes were verified again after tests.
- `state-confirm-prompt-custom.txt`, `state-confirm-prompt-default.txt`: fresh frozen-case captures. No writes to `state-final-prompt-*` or `state-fix-prompt-*`.
- `state-confirm-related-gate-corrected-temp.log`: **309 passed in 47.22s**.
- `test_state_confirm_edges.py`, `state-confirm-edge-probes.log`: **8 passed in 3.34s**, including observed cleanup ordering.
- `state-confirm-edge-prompt-False.txt`, `state-confirm-edge-prompt-True.txt`: compacted analytic/default and numeric/custom prompt captures.
- `state-confirm-final-checks.json`: original-source hashes, exact HEAD, clean status, diff check, and executable-AST cleanup comparison.

Accepted commands from the confirmation worktree:

```sh
LEMMATA_LOG_DIR=off uv run --offline python -m pytest tests/test_proposal_raw_preview.py tests/test_mutation_boundaries.py tests/test_point_read_freshness.py tests/test_batch_recovery.py tests/test_claim_observations.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_audit_ownership_regressions.py tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_organizer.py tests/test_card_templates.py tests/test_mcp_wire.py tests/test_retired_staleness.py tests/test_review_convention_prompt.py tests/test_review_batch_lifecycle.py /tmp/lemmata-hillclimb.SWoOt5/test_state_confirm_independent.py /tmp/lemmata-hillclimb.SWoOt5/test_state_confirm_cycle_recovery.py -o addopts='' -q
LEMMATA_LOG_DIR=off uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/test_state_confirm_edges.py -o addopts='' -q -s
```

Invocation error preserved transparently: the first gate used the same selection plus `--basetemp=/tmp/lemmata-hillclimb.SWoOt5/state-confirm-gate-fixtures`. On this macOS environment that location is outside `tempfile.gettempdir()`, and its name lacks the `pytest-` marker required by some fixtures. The confinement assertions caused **46 failures, 74 setup errors, 189 passes**, recorded in `state-confirm-related-gate.log`. Removing only that override fixed the invocation; no test/source assertion was changed. The accepted run used normal pytest temporary roots. The additional external-only probe run emits a pytest-asyncio configuration deprecation warning because its pytest root is external; all eight cases are synchronous and pass.

## Limits

This is read-only confirmation of the named repairs and their affected integration surfaces, not certification of the whole application or scientific correctness. No real external service, LLM, remote host, HPC job, UI session, user workspace, host settings, or user scientific data was used. Synthetic receipts came from the genuine producer; no receipt forgery or cryptanalytic work occurred. Offline uv created only this worktree's ignored environment, and tests used temporary roots.

Canonical Markdown and the four-kind ontology remain intact. Analytic/assumption source applicability remains deliberately partial; there is no universal source-passage or theorem-verification claim. Recovery remains explicit local per-file recovery. Noncooperating writes after the final comparison, torn event tails, malformed review markers, PID reuse/reboot identity, power-loss durability, and ordinary non-batch crash journaling remain the documented limitations. The repair prevents finalization from deleting a required owner; it does not reconstruct one already deleted by an older version. No additional blocker or mandatory review round is introduced here.
