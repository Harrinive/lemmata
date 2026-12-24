# PASS — state review repairs S1 / S2 / S3

Base: `c38de5d2c95d791b4b655042f7707cd11a4ea6a3`.
Final: `4966be004af930ad60734206aa06d4157a7bb9f5`.
Branch: `codex/hillclimb-state-review-fixes`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/state-review-fixes` (physical `/private/tmp/...`).
No main-checkout changes, pushes, live reviewers, external messages, or remote/HPC operations. No README, assets, canons, contracts, claim-kind changes, or HPC scope handoff changes. Source worktree is clean; `git diff --check` passes.

## Context and data ownership

Read worker instructions, WORKER_PROTOCOL.md, full state-final-review.md, ADR 0001/0002, verification-review.md, package configuration, claim/status/priority and receipt selector definitions, the observation/curator/engine stale routes, reviewer and loop finalizer, batch staging/validation/replay/undo, MCP batch/recovery callers, existing review/recovery regression families, and the exact external test files. Searched all automatic stale writes and review-owner consumers again after implementation.

S1 reuses the explicit mark-stale action's eligibility contract as a shared predicate. Eligibility controls mutation only; causality remains independent. S2 carries the actual file pointer through the existing bounded prompt and preserves snapshot comparison. S3 compared (a) retaining the typed existing owner with a closing state and (b) detaching pending review effects into another durable recovery-owner record. Chose (a), which keeps one owner representation and the original cycle/pid conflict guards without migrating or dropping journal effects.

## Accepted commits

1. `c0c4f116dc80455aba1c23ee124ffb49f0197a4c` — S1, from `c38de5d2c95d791b4b655042f7707cd11a4ea6a3`.
   Shared `is_claim_staleness_eligible` reflects the established archived/refuted/superseded/quarantined exclusions. Observation, propagation, convention and logic sweeps, receipt revalidation, and explicit mark-stale use it for writes. Retired raw Markdown remains unchanged, including unknown frontmatter/comments; traversal still reaches active descendants. Drifted retired sources can trigger traversal. Existing Stage A suppression of unchanged already-stale logic claims remains intact.
2. `25f8b172197d9f1273cae4ef9ece44fba0346cdb` — S2, from `c0c4f116dc80455aba1c23ee124ffb49f0197a4c`.
   Reviewer prompt names and authorizes the exact selected receipt conventions path; fallback uses the configured path, matching snapshot behavior. The 1500-character excerpt explicitly announces omitted characters and requires a full file read before assessment. `conventions_file` is an exact pointer protected from bounded-JSON truncation. No snapshot comparison was weakened. Prompt-capture callbacks return needs_revision and perform no scientific review.
3. `4966be004af930ad60734206aa06d4157a7bb9f5` — S3, from `25f8b172197d9f1273cae4ef9ece44fba0346cdb`.
   `ReviewCycleState.state` is typed active/closing, with active default for existing markers. Begin and finish acquire mutation then review locks. Begin refuses pending batch/undo journals before replacing a predecessor. Finalization with a pending batch marks the same owner closing instead of deleting it; closed owners cannot publish or return work for review. Supported recovery retains cycle/pid and per-leaf/raw conflict checks, applies every prepared effect (including review pending delta), removes the completed journal, then retires a closing owner. That order avoids removing recovery prerequisites before journal completion. A crashed active owner remains PID-bound until recovery permits the next cycle. Numeric results remain proposed, with genuine receipt association; recovery does not invent any review event.

## Frozen independent expectations

Original sources are unchanged:
- `/tmp/lemmata-hillclimb.SWoOt5/test_state_final_independent.py`
- `/tmp/lemmata-hillclimb.SWoOt5/test_state_final_cycle_recovery.py`

Executable copies are `test_state_fix_independent.py` and `test_state_fix_cycle_recovery.py` in that same external directory. The only source change in those copies is the import provenance assertion from `review-state-final` to `state-review-fixes`. No behavioral expectation changed. The frozen tests hard-code prompt capture output filenames, so their replay temporarily overwrote `state-final-prompt-custom.txt` and `state-final-prompt-default.txt` with repaired prompts. Repaired after-captures were first archived as `state-fix-prompt-custom.txt` and `state-fix-prompt-default.txt`. At the parent’s explicit request, reran ONLY the two original prompt cases in the unchanged `review-state-final` worktree at exact `b7a03ca9c9c4a8afef0e9b76633694972de43ed9` to regenerate the baseline captures. Those restored baseline capture filenames now contain a baseline re-capture, not the original bytes (temporary fixture paths differ). `state-fix-baseline-prompt-recapture.log` records **2 failed / 11 deselected** from `uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/test_state_final_independent.py -k verifier_prompt -o addopts='' -q`. Original failure logs and other review artifacts were preserved; the baseline worktree remains clean.

At the actual new base c38de5d the frozen 15 cases reproduced **7 failed / 8 passed**, matching the independent report. At the final head all **15 passed** within the integrated gate.

## Verification

All commands ran from the assigned worktree using its isolated `uv run --offline python` environment. Fixtures assert temporary workspace confinement. `state-fix-provenance.log` records actual resolved imports:

```
/private/tmp/lemmata-hillclimb.SWoOt5/state-review-fixes/packages/lemmata-kg/src/lemmata_kg/engine.py
/private/tmp/lemmata-hillclimb.SWoOt5/state-review-fixes/packages/lemmata-kg/src/lemmata_kg/batch_recovery.py
/private/tmp/lemmata-hillclimb.SWoOt5/state-review-fixes/packages/lemmata-core/src/lemmata_core/models.py
/private/tmp/lemmata-hillclimb.SWoOt5/state-review-fixes/packages/lemmata-cli/src/lemmata_cli/mcp_knowledge.py
```

Every log below is external under `/tmp/lemmata-hillclimb.SWoOt5/`.

| Gate | Before | Accepted after | Evidence |
| --- | --- | --- | --- |
| Frozen independent cases | 7 failed / 15 | 0 failed / 15 | state-fix-baseline.log; state-fix-integrated.log |
| New S1 retirement/traversal matrix | 16 failed / 24 | 0 failed / 24 | state-fix-s1-before.log; state-fix-s1-after.log |
| S1 affected gate | — | 82 passed, 2 deselected | state-fix-s1-after.log |
| New S2 actual prompt captures | 4 failed / 4 | 0 failed / 4 | state-fix-s2-before.log; state-fix-s2-after.log |
| S2 affected gate | — | 47 passed | state-fix-s2-after.log |
| New S3 lifecycle cases | 6 failed / 7 | 0 failed / 7 | state-fix-s3-before.log; state-fix-s3-after.log |
| S3 affected gate | — | 66 passed | state-fix-s3-after.log |
| Integrated affected gate | — | **309 passed, 0 failed, 0 skipped** | state-fix-integrated.log |

S1 matrix covers archived verified/proposed, quarantined, refuted, superseded, and active verified controls through observation, explicit propagation, conventions, and logic drift; every case has an active child beyond the tested bridge. Frozen tests add genuine receipt drift and explicit status/publication controls. S3 lifecycle cases cover actual run_single_cycle/MCP/producer integration with failed worker, automatic finalizer, successful unbroken batch, fresh-engine recovery, repeated post-write recovery faults, a subprocess exit after the first live claim write, successor refusal before recovery, successor success after recovery, stale-owner cleanup isolation, human raw edits, pending-review member conflict, and intervening-cycle conflict. Existing gates also retain producer before/after interruption, undo/retry, raw proposal preview, point reads, observation, receipt freshness/chronology, publication snapshot and lock-boundary coverage.

Commands (all with `uv run --offline python -m pytest`, ending `-o addopts='' -q`):

```
# Baseline frozen tests
/tmp/lemmata-hillclimb.SWoOt5/test_state_fix_independent.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_cycle_recovery.py
# New per-finding before cases
tests/test_retired_staleness.py
tests/test_review_convention_prompt.py
tests/test_review_batch_lifecycle.py
# S1 affected after gate (also -k 'not verifier_prompt')
tests/test_retired_staleness.py tests/test_claim_observations.py tests/test_kg.py tests/test_curator.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_independent.py
# S2 affected after gate
tests/test_review_convention_prompt.py tests/test_loop.py tests/test_trust_followup.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_independent.py
# S3 affected after gate
tests/test_review_batch_lifecycle.py tests/test_batch_recovery.py tests/test_trust_followup.py tests/test_loop.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_cycle_recovery.py
# Full affected integrated gate
tests/test_proposal_raw_preview.py tests/test_mutation_boundaries.py tests/test_point_read_freshness.py tests/test_batch_recovery.py tests/test_claim_observations.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_audit_ownership_regressions.py tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_organizer.py tests/test_card_templates.py tests/test_mcp_wire.py tests/test_retired_staleness.py tests/test_review_convention_prompt.py tests/test_review_batch_lifecycle.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_independent.py /tmp/lemmata-hillclimb.SWoOt5/test_state_fix_cycle_recovery.py
```

The integrated total comprises the same 259 existing cases, 35 new repository cases, and 15 external frozen cases. Counts describe correctness, not performance. During S1 development the first affected run exposed redundant repeated flagging of already-stale logic claims; restored that existing suppression before the accepted passing commit. No test expectation was weakened.

## Limits and next review targets

No reproduced S1/S2/S3 failure remains at this head in these gates. Recovery is still explicit local per-file recovery, not a filesystem transaction. Raw editor writes after the final comparison, torn event tails, power loss/fsync durability, PID reuse/reboot identity, malformed marker recovery, and ordinary non-batch crash journaling remain existing limitations; the subprocess exit test does not establish power-loss durability. Recovery does not retroactively reconstruct a marker already deleted by an older version; it prevents the automatic finalizer from deleting a required marker. No manual marker resurrection is used by supported recovery or the passing tests.

The analytic/assumption local-artifact contract (T4) remains deliberately partial, with no universal source-passage or theorem-checking claim. No model-quality, UI, HPC, or whole-project test claim is made. Fresh read-only review should inspect closing-owner/journal ordering and conflict retention, all retirement write guards versus traversal, and exact prompt pointers under excerpting. Parent owns final integration/gates and any documentation synchronization; docs were not changed in this semantic worker.
