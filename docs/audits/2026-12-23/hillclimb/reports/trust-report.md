# ISSUES — initial trust repair

Goal: make numerical verification and independent review represent the current claim accurately. This commit repairs reproduced eligibility, freshness and loop publication defects, but does not complete all of T1–T4 or AG-01.

Base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`.
Accepted commit: `638fbdb5b9a96f37b19d3c8c328fe40c3e656a05`.
Worktree: `/tmp/lemmata-hillclimb.SWoOt5/trust`, branch `codex/hillclimb-trust`. No integration or push.

## Changes and design

Keep the four kinds and canonical Markdown. Extend existing invariant results with observation counts; extend existing receipts with checked source hashes and the configured convention path. One core selector enforces explicit run/receipt selection, consistency, current source/conventions, observed numerical checks and failure chronology across MCP, curator and loop. A later passing check can recover an older failure; equal-timestamp conflicting results reject promotion. New receipts use microsecond timestamps. Old receipts lacking structured coverage do not qualify and require rerunning verification.

Compared scattered consumer predicates with a shared domain selector. Chose the selector. Compared staging all Markdown separately with keeping drafts visible and deferring only status publication. Chose a durable workspace review-cycle marker and the existing proposed status. Engine upserts coordinate through the marker lock, including subprocess writers. The loop reviews all pending claim IDs before publishing any of them. Publication checks the current claim hash under the same cooperating-writer lock. Clean affirmative reviews require zero exit code, nonempty rationale and explicit empty missing_checks. Review outcome events retain reviewed hashes, rationale and cycle identity; affirmative publication records the published hash.

The marker owns cycle identity, process PID and pending hashes. A live owner prevents another cycle; a dead owner can be replaced. Finally removes only the current cycle's marker. Writes use the existing atomic text helper. Scope is workspace-wide for cooperating automated upsert actors; unrelated automated promotions during the cycle remain proposed. Human actor names bypass pending gating. Raw Markdown writes and proposal/restore paths are not protected by this new lock; this is not a filesystem sandbox.

MCP response status now reflects the saved claim. A failed eligibility request no longer preserves old verified status on changed content. Numerical promotions with matched run evidence persist a receipt artifact and convention pin; Stage A rechecks those pinned receipts and marks claims stale after source changes, convention changes or later failed checks. Questions cannot promote through upsert or curator deduplication.

## Verification

Isolated worktree `.venv`, `uv run python` and `uv run pytest`. Confirmed imported core, verify and KG modules resolve under `/private/tmp/lemmata-hillclimb.SWoOt5/trust/packages/.../src/`.

Final focused suite: **0 failed / 25 cases**. Exact-base replay: **19 failed / 25 cases**, with 6 valid controls. Replay used an archive of the exact base under `/tmp/lemmata-hillclimb.SWoOt5/trust-base` and explicit package PYTHONPATH; the log starts with actual module paths. Two failures exercise newly required marker lifecycle APIs absent at base. The first 15 tests were written before implementation and observed failing baseline behavior; two subprocess promotion cases were added and failed before their engine/loop implementation. Later freshness/recovery cases were replayed at exact base after implementation. No baseline behavior expectations were weakened.

Final combined gate: **0 failed / 113 cases** in `trust-final.log`:

```
uv run pytest tests/test_verify.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_audit_trust_regressions.py tests/test_kg.py tests/test_frontier.py tests/test_kg_storage_workflow.py tests/test_mcp_wire.py
```

Ruff on changed files and `git diff --check` passed. No speed claim. Related legacy tests now use actual gate-produced receipts instead of synthetic passing flags. The old loop test's expected annotation of scientific statement text was replaced with an assertion that worker history did not leak into the statement; rejection now leaves the scientific statement intact. Receipt artifact count expectations account for persisted selected evidence.

Cases include empty numeric/static checks, numeric-equivalent duplicate cutoffs, valid scalar/vector ladders, absent/unrelated/matching/conflicting runs, newer success recovery, malformed/deleted conventions, real subprocess target/sibling writes, rejecting and affirmative reviews, timeout with affirmative stdout, blank rationale, outstanding checks, intervening human claim edit, live-cycle exclusion, wrong-cycle cleanup, dead-owner recovery, and source/convention/failure staleness. No external models, scientific executables, external citation services or native UI were run.

Evidence:
- [Exact-base replay](trust-final-baseline.log)
- [Final 113-test run](trust-final.log)
- [Focused regressions](trust/tests/test_audit_trust_regressions.py)
- [Core policy](trust/packages/lemmata-core/src/lemmata_core/models.py)
- [Engine cycle/publication](trust/packages/lemmata-kg/src/lemmata_kg/engine.py)
- [Loop consumer](trust/packages/lemmata-kg/src/lemmata_kg/loop.py)
- [Curator consumer](trust/packages/lemmata-kg/src/lemmata_kg/curator.py)

## Remaining issues and next review

1. **T1/AG-01 statement applicability remains incomplete.** A matching run and finite values do not establish the requested statement, observable or regime. Receipts still do not bind those fields or the supplied metrics/data revision. Direct MCP/curator eligibility outside a loop remains weaker than independent scientific review. Do not call this universally repaired.
2. **T4 analytic/literature support remains incomplete.** Bare citations/local file pointers still permit analytical eligibility. Locator bounds, resolved citation identity, attributable source assessment, and proposition mismatch rejection need a fresh repair. Explicit human designations and imported Markdown still lack calibrated provenance/status reporting.
3. **T4 canonical question paths remain incomplete.** Upsert and curator dedup are fixed, but raw Markdown and proposal application can still carry a verified question and suppress frontier exploration. Follow-up must preserve canonical human content while exposing invalid status and preventing false closure.
4. **T1 persistence parity needs completion.** MCP receipt-only requests persist selected receipt artifacts, and engine upserts with matching runs pin receipts. Curator receipt-ID-only requests with no run artifact can still omit the selected pin. Existing receipt-file-only artifacts also need unified selection parity. Low-level engine numeric writes intentionally remain able to represent human canonical status and are not universally eligibility-gated.
5. **T3 cooperating-writer boundary is incomplete.** Engine upserts share the new lock, but raw Markdown, proposal application, restore and deletion do not. Publication checks claim revisions, not a separate immutable snapshot of every source artifact throughout review. A source edit during the reviewer can evade claim-hash CAS. Receipt producer also hashes source paths after reading them for checks, leaving a read/hash race. Add source mutation during reviewer tests and coordinate the full mutation lock with ownership work.
6. Review-cycle ownership uses PID liveness, not process start identity. PID reuse fails closed but may require recovery. Malformed pre-existing marker JSON fails closed and has no dedicated recovery interface. Interrupted marker recovery was tested for a completed subprocess owner, not machine reboot.
7. Structured coverage is populated for finiteness, convergence and selected static checks; other pure invariant constructors can still have default zero observations. Existing gate metrics normally supply finiteness coverage, but standalone invariant-only contracts need explicit coverage controls before claiming uniform support.
8. Explicit direct receipts without run identity can qualify at the selector but may fail to associate downstream. Receipt timestamp ordering assumes producer ISO timestamps; ambiguous equal timestamps reject, but arbitrary legacy timestamp format normalization was not added.
9. Full package suite and fresh independent review remain outstanding. The selected 113 tests are the measured gate, not a claim that all repository behavior is green.

Test Behavior, Not Implementation shaped the regressions: assertions inspect persisted claim status, public producer outcomes and review-time graph visibility, with genuine receipts and disposable workspace assertions. Some selection/lifecycle cases call internal policy helpers to isolate the boundary; broader public MCP/curator parity coverage remains a follow-up.
