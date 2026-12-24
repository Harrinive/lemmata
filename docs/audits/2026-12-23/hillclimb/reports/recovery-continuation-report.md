# Recovery continuation

Status: **ISSUES — O6 repaired for tested interruption boundaries; O4-only fresh continuation needed because of context capacity.** O3 remains separately unimplemented, O5 delegated by lead to `/root/fix_reconciliation`. No external blocker, no pushes, worktree clean.

Base: `b34a2165769162579d7b1cb4ef2b9471629f7813`.
Final: `36602536d689683079856e57598abe8c1249f604`.
Worktree `/tmp/lemmata-hillclimb.SWoOt5/recovery-continuation`, branch `codex/hillclimb-recovery-continuation`.

## Accepted commits

- `58f8896d087c319dc0fe6ce27bd43e54c50681e8`: prepared undo journal, stable operation identity, full pre/post Markdown and ownership/history plan before canonical writes. Resume validates every member as either its original preimage or intended postimage before any new writes, rejects intervening corrections, and retains journal on failure. History and event completion are idempotent across exceptions after those artifacts were written. All graph/node/claim engine reads explicitly refuse pending partial undo with actionable retry ID. Cache reconciles after caught failure; actual crash still exposes pending state before reads. `_change_scope` nested check moves inside reentrant lock so a second thread sharing one instance cannot bypass serialization.
- `9f34efedd339c92f1b8699f58a25417f3f2727cf`: actual subprocess `os._exit(29)` recovery; repeated restoration write failure and restart; restoration ownership and undo-of-undo controls.
- `36602536d689683079856e57598abe8c1249f604`: outer `mutation_lock()` around full MCP batch, including preflight/current ownership reads, existing single `change_batch`, final watermark write, diagnostics and protected-edge proposal creation. This is serialization, **not durable O4 recovery**.

## Shape and ownership

Compared replacing canonical storage with extending existing local domain records. Chose `.research/pending_revert.json` alongside existing history: intended raw files, original raw files, history entry, full result payload, ownership restoration subset/evidence and UUID operation identity. Canonical Markdown remains canonical and SQLite remains disposable. Revert lock order is mutation then history. Event append uses its existing event lock. No whole-store replacement, README, canons, contracts, runtime data or scientific files changed.

The existing ownership merge and delete-neighbor restoration behavior is reused. Retry never replans from partially mutated disk, avoiding the original lost-subset defect. Completed writes remain in the prepared plan. An all-member compare precedes retry, followed by another compare immediately before each individual write. Arbitrary editor saves after this final compare remain outside advisory locking guarantees.

## Verification

Imports explicitly verified under `/private/tmp/lemmata-hillclimb.SWoOt5/recovery-continuation/packages/lemmata-kg/src/lemmata_kg/engine.py`. Environment `uv run --offline python`; all fixtures pytest temporary roots; subprocess uses same Python environment.

- O6 initial frozen 6 cases at exact base: **6 failed / 6** (`recovery-continuation-before.txt`). Failures cover file/history/event/ownership interruptions, restart/editor conflict, shared-instance threads.
- First repaired combined gate: **103 passed** (`recovery-continuation-gate.txt`). Includes recovery/ownership/storage/kg/curator/workbench suites.
- Actual process-exit and restoration controls: focused **8 passed** (`recovery-continuation-process.txt`), then combined **105 passed** (`recovery-continuation-gate-final.txt`).
- Batch lock frozen corrected fixture at `9f34efe`: **1 failed / 1** (`recovery-continuation-batch-lock-before-corrected.txt`); competing writer completed during paused final watermark effect.
- Batch lock final gate: **63 passed** (`recovery-continuation-batch-lock-after-corrected.txt`): continuation + recovery regression + storage workflow + Workbench phase 1 files. This is the final-head gate, not a claimed 106-case full run.
- Ruff checks on changed engine/MCP/test files and `git diff --check` pass. Consistency search is `recovery-continuation-consistency.txt`.

Full-gate command (105):
`uv run --offline python -m pytest tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_kg_storage_workflow.py tests/test_audit_ownership_regressions.py tests/test_kg.py tests/test_curator.py tests/test_workbench_phase1.py -o addopts='' -q`

Frozen-test adjustments disclosed: the original pending-read assertion expected cached absence; before repair it was refined to explicit pending refusal, matching lead's instruction to avoid presenting a partial graph. Initial batch-lock fixture omitted required `statement`, never reached watermark; `*-batch-lock-before.txt` and `*-after.txt` are invalid fixture attempts. Added required statement, restored exact source to `9f34efe`, reran failing baseline, then applied the same outer-lock edit. No product assertion was weakened.

## O4-only continuation: concrete frozen next unit

Frozen external test `/tmp/lemmata-hillclimb.SWoOt5/recovery-continuation-o4-frozen.py` run at exact final SHA: **5 failed / 6**, log `recovery-continuation-o4-before.txt`. All five injected post-write failures leave changed domain state without durable pending recovery; unchanged success keeps one batch undo entry and protected human prose. Failures: claim, proposal, event, history, watermark. Test accepts clean rollback with retry or an explicit prepared pending batch plus restart recovery; proposed API/path `recover_pending_batch()` / `.research/pending_batch.json` are **not implemented**. The assertion is a frozen desired interface, not a claim the current API exists.

Do not repeat broad exploration. Concrete producer map:

1. `mcp_knowledge.record_claims_batch` now owns one outer workspace mutation lock. Normalizes all claim/edge inputs, reads curator state, computes protected source routing, then invokes `_record_or_propose_claim` under `eng.change_batch`.
2. `_record_or_propose_claim`: artifact/evidence grounding uses actual workspace root; canonical upsert calls engine with expected raw hash; protected updates call `eng.propose_refactor`; updates in-memory curator watermarks.
3. `engine.upsert_node`: canonical `MarkdownClaimStore.write_claim`, SQLite index, events, downstream staleness canonical writes/events; outer history suppressed while in `change_batch`.
4. `engine.change_batch`: captures all canonical preimages and original ownership; one `_record_change` at successful exit. Current exception path records nothing durable.
5. Inline/top-level direct edges use `engine.add_edge`, producing canonical files/events and possibly downstream semantics. Protected source edges are accumulated.
6. After `change_batch` exits, MCP persists touched ownership with `update_curator_watermarks` into `.research/kg_curator_state.json`.
7. MCP diagnostics read graph; then accumulated protected-edge operations call `eng.propose_refactor`, creating `.research/proposals/*.json` and proposal events. These are still outside `change_batch`, though now inside outer mutation lock.
8. Existing undo and event records live `.research/change_history.json`, `.research/events.jsonl`; pending revert blocks canonical engine reads/mutations until explicitly retried.
9. Trust branch integration adds **`.research/review_cycle.json`** as another upsert side effect; do not omit it from a prepared batch. See next paragraph.

Two plausible O4 shapes: staged full domain operation (produce complete intended claim/proposal/event/history/ownership/review postimages before first canonical write), versus incrementally durable write-ahead artifacts retaining exact completed/pending subsets and one reversible partial-batch recovery. Full staging must preserve artifact/evidence checks against actual workspace and must not copy/modify scientific files. No staging source experiment was committed or left uncommitted.

Trust worker `/root/fix_trust_followup` confirmed: public upsert acquires mutation lock then `.research/review_cycle.json` lock; body nests mutation lock through `_change_scope`. Active cycle demotes automated verified to proposed then atomically writes `pending[saved.id] = saved.semantic_sha256()`. Marker schema `ReviewCycleState(cycle_id, pid, pending)`. Review publish same lock ordering, semantic/raw/evidence CAS, body upsert then `independent_review` event. Loop emits `independent_review_result` before publication. begin/finish/pending cycle methods take review lock only and never subsequently mutation lock. Prepared batch must coordinate these marker updates, not reset unrelated cycles/pending entries wholesale.

O5 worker `/root/fix_reconciliation` works from `58f8896`. Its intended `_write_claim`/`_delete_claim` wrappers update durable `.research/claim_observations.json` using intended model postimages (not reread disk). Stage A and outer change scopes reconcile; no rebuild hook/history recursion. O4 canonical recovery must call wrappers or explicitly acknowledge every intended postimage before journal removal, including already-completed files skipped on retry. Pending batch must block reconciliation until recoverable state completes. O5 worker was explicitly told to acknowledge skipped O6 postimages too.

## Remaining limitations/issues

- **O4 not fixed:** five frozen fault boundaries above. Outer lock alone does not prevent partial I/O effects or provide undo for rejected partial batch.
- **O3 incomplete:** curator ownership/update and proposal simulation/application still need shared mutation boundary/raw structural guards. This worker did not change those paths. Prior MCP raw-hash guard remains intact. Lead asked to allocate separately from O4/O5.
- **O5 separate worker:** no implementation in this branch; do not claim direct-editor staleness here.
- **O6 limits:** tested failures before/after whole file/history/event/ownership calls and abrupt process exit. Torn event JSONL append, filesystem power loss/directory metadata durability, corrupted journal recovery were not validated. Existing event append primitive can leave malformed tail on a torn append; journal stays, but retry cannot parse malformed events automatically. Arbitrary noncooperating editor save after final compare remains a race. Raw external file readers can see partial files; engine graph reads refuse pending state.
- Pending undo with intervening human edits intentionally remains blocked and preserves evidence; caller must resolve conflict before retry. No discard/rollback UI added.
- No performance claims or external UI end-to-end tests.
