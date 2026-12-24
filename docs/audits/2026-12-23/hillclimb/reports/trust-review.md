# ISSUES — independent trust review

Base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Treatment and unchanged review HEAD: `638fbdb5b9a96f37b19d3c8c328fe40c3e656a05`.
Review worktree/evidence directory: `/tmp/lemmata-hillclimb.SWoOt5/review-trust`.
No implementation edits or commits. Only external review scripts/logs were added under that worktree. No root checkout metadata, user data, external model, scientific executable, forged receipt, or cryptanalytic work. No performance claim.

## Result

The focused repairs work on their stated examples, but three newly introduced regressions require repair before integration. A separately acknowledged source-change race remains reproduced. No claim here that all nine residual categories are repaired.

## Reproduction and counts

- Isolated `.venv` via `uv run`. `imports.log` confirms core, KG, verify, and CLI resolve under `/private/tmp/lemmata-hillclimb.SWoOt5/review-trust/packages/.../src/`.
- One treatment replay of the supplied 25 focused cases plus the eight existing relevant test modules: **113 passed, 0 failed** (`gate.log`). Command: `uv run pytest tests/test_verify.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_audit_trust_regressions.py tests/test_kg.py tests/test_frontier.py tests/test_kg_storage_workflow.py tests/test_mcp_wire.py`.
- One exact-base focused replay: **19 failed, 6 passed / 25** (`focused-baseline.log`). `replay_focused_baseline.py` uses explicit baseline package PYTHONPATH, prints actual imports, and byte-compares five decisive modules against `git show <base>:<path>` before execution. This reproduces the author's baseline result, including two absent lifecycle API failures.
- Independent public API cases in `review_cases.py`: **16 distinct cases: 10 pass, 6 fail** on treatment. First 15: `independent-final.log` (**10 pass, 5 fail**); added lifecycle setup case: `setup-failure.log` (**1 fail**). Cases use registered MCP `.fn`, real gate-produced receipts, engine APIs, Stage A, and `run_single_cycle` with deterministic worker/reviewer callbacks. Every fixture asserts temporary-workspace boundaries and disables telemetry.
- Independent baseline comparison: **8 passed, 2 failed / 10** (`baseline-comparison.log`); setup-failure baseline: **1 passed / 1** (`setup-baseline.log`). Baseline failures are only the pre-existing source-change race. All four standalone valid invariant contracts and both conventions-path cases pass at base.
- `independent.log` retains the first exploratory run, which had one additional harness error: the question MCP call omitted required `statement`. Corrected that call without changing its expectation. `independent-final.log` and `question-control.log` demonstrate the corrected question passes. No product issue is inferred from that harness error.
- `git diff --check` passes; tracked source diff remains empty. No full package suite or performance measurement.

## Newly introduced issues

### R1 — rejecting re-review retains an already verified target

**High.** `loop.py:583–610` adds an unchanged target to the pending review set but applies only affirmative verdicts. Existing verified claims that the worker does not write are never demoted. Two cases seed a verified analytic claim with an existing proof, use a no-op worker, and return either `refuted` or `needs_revision` with a complete structured reviewer response. The outcome reports that verdict while canonical `eng.get_node('A').status` remains `verified`. Both expectations pass at exact base, which downgraded rejected verified targets.

Evidence: `test_existing_verified_target_rejected_without_worker_write` (2 parametrizations), treatment `independent-final.log`, base `baseline-comparison.log`.

Smallest repair: apply a compare-and-swap status transition for rejecting reviews of an unchanged, already verified candidate. Preserve statement text and refuse to overwrite a concurrently changed claim. Add controls for pre-gate rejection and intervening edits. This is not a request to restore the old prose annotation.

### R2 — custom contract conventions are compared with an unrelated workspace lock

**Medium.** New `engine.py:1004–1005` automatically pins the receipt's conventions hash. Stage A's pre-existing global sweep (`curator.py:558–591`) compares every pinned claim with the workspace conventions path, before the new exact-receipt check. A contract legitimately uses `custom.yaml` (MHz), while workspace `conventions.yaml` uses GHz. The gate passes and MCP persists verified, but Stage A immediately marks it stale although neither file changed. The same case passes at base; configuring `lemmata.yaml` to use `custom.yaml` is a passing treatment control.

Evidence: `test_custom_conventions_survive_stage_a[False]` fails, `[True]` passes. `baseline-comparison.log` has both passing.

Smallest repair: for receipt-backed claims, evaluate convention freshness against the receipt's recorded path and digest; do not feed a contract-specific digest into a global unrelated-file comparison. Keep the global sweep for legacy claims whose pin is explicitly workspace-scoped. A receipt-backed claim must still become stale when its actual selected convention file changes.

### R3 — setup exception leaks a live review-cycle owner

**Medium.** `loop.py:506` acquires a review marker before `record_activity`; cleanup's `try/finally` begins only at line 525. A real filesystem error writing the activity ledger therefore leaves a live-PID marker behind. Reproduction creates a directory at the disposable workspace's `.research/activity.json`, calls the public cycle, catches the expected `OSError`, and observes the remaining marker. Exact base raises without leaving such a marker. While the process stays alive, future cycle acquisition is rejected even after the ledger problem is repaired.

Evidence: `test_setup_failure_releases_review_owner`, `setup-failure.log` versus `setup-baseline.log`. Ordinary worker-exception cleanup and wrong-cycle cleanup pass in `test_cycle_cleanup_after_worker_exception`.

Smallest repair: enter `try/finally` immediately after successful acquisition (initialize cleanup state before acquisition), or make acquisition an owned context manager spanning all subsequent setup.

## Confirmed pre-existing residual

Source changes inside the reviewer still publish verified analytic and numeric claims (`test_source_edit_inside_reviewer_blocks_publication`, 2 failures at both SHAs); the treatment report explicitly discloses this boundary. Publication compares the claim hash, not the source snapshot or numeric receipt freshness. Numeric case uses a real receipt over the original source. Smallest closure: capture evidence revisions when review starts and revalidate the exact evidence at publication under the cooperating mutation boundary; analytic evidence also needs a captured source revision. A later Stage A sweep does not make the intervening publication sound.

## Passing independent controls

Public MCP rejects unrelated explicit run/receipt combinations, permits later legitimate recovery from a failed check, rejects an older selected success after a subsequent failure, and persists the selected receipt artifact plus convention pin. Valid gate contracts with only Hermiticity, unitarity, density-matrix, or scalar tolerance requirements all promote successfully (their supplied metrics also yield finiteness coverage). Configured nondefault workspace conventions pass Stage A. A stale pending hash blocks publication; three pending siblings are all reviewed before any publication and mixed verdicts publish only affirmative siblings. Ordinary worker exceptions release the owner; wrong-cycle cleanup leaves the owner intact. Engine and MCP verified-question requests remain proposed. The supplied focused cases independently cover subprocess writers and dead-owner recovery.

## Nine residual categories, scope and impact

1. Statement/observable/regime applicability remains unproved by finite numbers and run association. These tests do not treat receipt existence or reviewer prose as scientific proof.
2. Analytic/literature support remains pointer-based; precise locator and attributable proposition support are not closed here.
3. Raw Markdown and proposal-applied question status remain outside the repaired paths; passing engine/MCP controls do not establish universal question enforcement.
4. Curator receipt-ID-only persistence and receipt-file-only selection parity remain open. Direct MCP matched-run persistence is independently verified here.
5. Full mutation coordination, review-time source snapshots, and producer read/hash race remain open. Review-time source mutation is directly reproduced above.
6. PID reuse and malformed-marker recovery remain open. R3 is an additional new lifecycle defect, distinct from these disclosed recovery limitations.
7. Pure specialized invariant constructors still lack observation counts. Valid standalone *gate contracts* pass because the gate also examines their nonempty metrics. No universal pure-result coverage claim.
8. Explicit receipt-only/no-run downstream association and non-normalized legacy timestamps remain open. Tested chronology uses genuine producer timestamps and explicit run IDs.
9. Full-suite coverage remains outstanding. Independent review is now performed for this slice, but its six failing cases prevent a clean sign-off.

## No-comments / maintainability review (report only)

Read `no-comments/SKILL.md` and its `references/comment-sicko.md`. All four agent slots were occupied; the skill's requested extra fresh subagent could not be launched. Applied its criteria personally in a separate diff pass; this is a disclosed workflow limitation, not a completed fresh subagent review. No comments or code changed (deletion count 0); no restored comments, suppressions, encoding offers, or external-rule REVIEW keeps.

- Candidate deletions: `curator.py:594` (“Revalidate the exact evidence…”) and `loop.py:603` (“Review the entire pending set…”). Both narrate adjacent code. Neither requires unrelated cleanup.
- Public API docstrings for `select_verification_receipt`, `begin_review_cycle`, and `upsert_node` define behavioral scope and qualify for retention. The curator helper docstring is redundant, but no correctness defect follows from it.
- Concrete signature risk: `KnowledgeGraphEngine.upsert_node(node, **kwargs: Any)` erases the existing public keyword contract (`actor`, `edges`, `auto_propagate`, `preserve_visual_layout`, `clear_card_template`) from introspection and static checking, while the wrapper independently reads `actor` and the implementation still has the explicit signature. Smallest repair: preserve those keyword-only arguments in the wrapper and forward them explicitly. No observed runtime compatibility failure is claimed.
- Inline marker dictionaries repeat ownership/pending structure across begin, read, finish, publish, and upsert; parse failures are untyped and acquisition cleanup is not structurally enforced. R3 is the demonstrated consequence of the split lifecycle. Prefer a small validated marker representation plus a lifecycle context manager only as needed for accepted repairs; no blanket architecture rewrite.

Next worker should repair R1–R3, then close the explicitly scoped residuals with public API cases. Keep the failing evidence files above; do not interpret the 113-test gate as a clean integration result.
