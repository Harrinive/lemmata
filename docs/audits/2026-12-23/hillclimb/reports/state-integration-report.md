# State integration and O3 closure — PASS on the named gates

Worktree: `/tmp/lemmata-hillclimb.SWoOt5/state-integration`.
Branch: `codex/hillclimb-state-integration`.
Base: `5749029870c5f4d97cc182c9aa9a05d05166d62d`.
Final: `a8c2d22` (full SHA recorded below after the final gate).
No main checkout modifications, pushes, README/assets/contracts/canons changes, model calls, or external messages.

## Shape and ownership

Retained the existing engine-owned mutation boundary, exact raw Markdown preimages, and local review/observation sidecars rather than introducing another transaction model or serializer. Canonical Markdown stays authoritative. The batch journal still stages only domain text, points evidence checks at the actual workspace, and retains intended observation postimages and prepared before/after JSON deltas. Mutation remains outside review/history locks. No numeric promotion policy, analytical grounding contract, or four-kind ontology was weakened.

Accepted commits, in order:

- `6042ade`: replace invalid synthetic batch sidecars with actual receipt/review/observation producers; narrow type corrections and import hygiene.
- `ffca448`: hold engine mutation snapshots, curator ownership decisions through watermark persistence, and proposal simulation/application inside one mutation boundary. Curator create/update/edge writes use raw preimage fences; proposal guards bind raw bytes and structural graph membership.
- `e532c71`: point reads reuse existing canonical snapshot freshness instead of returning an old SQLite row when semantic observations correctly report no drift.
- `137bc3e`: preserve the established card-template parser's actionable `ValueError` during batch preflight.
- `f3169c6`: add the actual new public recovery tool to the existing authoritative MCP wire specification, plus a real subprocess inspection call.
- `b8d5797`: close the same cooperating snapshot race in convention/logic sweeps and Stage A receipt revalidation.
- `a8c2d22`: show exact raw preimage text in proposal diffs, including existing human comments and unknown metadata that application would remove. No broad serializer was introduced; these removals now require visible approval.

Most source diff volume in the mutation commits is indentation under existing locks; `git diff -w` isolates the substantive changes.

## Frozen evidence and fixture correction

1. Original batch suite at exact base: **13 failed, 14 passed / 27**, `state-integration-original-before.txt`. The failures came from tests overwriting real staged observations with incomplete content-only synthetic records and replacing review hashes with placeholders.
2. Intentional fixture adjustment: use `PhysicsVerificationGate.verify_contract` with finite measured fixture metrics, `begin_review_cycle`, and real numeric verified requests through the actual batch MCP tool. They remain proposed, retain actual receipt identity, and produce actual pending semantic hashes and full observation revisions. Inject observation failures at the actual observation producer. The same before/after producer matrix, restart, partial-read guards, unrelated edits, event uniqueness, chain integrity, undo, and recovery assertions remain. These **27 passed before any runtime repair** (`state-integration-real-before.txt`), establishing fixture invalidity rather than concealing a policy bug. Undo's original synthetic pending fixture was likewise replaced with a real cycle and claim requests.
3. O3 original frozen tests at `6042ade`: **10 failed, 2 passed / 12**, `state-o3-before.txt`. Expanded source replayed in isolated detached `/tmp/lemmata-hillclimb.SWoOt5/state-o3-baseline` at the same SHA: **13 failed, 4 passed / 17**, `state-o3-expanded-before.txt`. Final corresponding cases pass. Covered six stale read/write entry points, curator late raw update/edge/create conflicts, a real concurrent curator writer, proposal raw metadata changes at preview/simulation/write, structural new-neighbor conflict, unchanged controls, and repeated curator updates/edges.
4. Additional convention/logic sweep reproductions at `f3169c6`: **2 failed / 2**, `state-o3-sweep-before.txt`. Stage A with a genuinely produced, then stale, source-bound receipt: **1 failed / 1**, `state-o3-stage-a-before.txt`. Final tests retain the same expectations.
5. Point-read frozen cases at `ffca448`: **3 failed, 2 passed / 5**, `state-point-before.txt`. Layout, newly verified status, and citation-edge changes exposed stale cache reads; content change and deletion were passing controls. Fixed point/observation/batch/KG gate: **67 passed**, `state-point-gate.txt`.
6. Existing card-template and MCP-wire tests reproduced **3 failures / 3**, `state-extra-before.txt`. After the stale-card assertion was repaired, the same card test exposed a later preflight error-type regression (**1 failed, 15 passed / 16**, `state-point-after.txt`). This was fixed in source by invoking the existing enum parser before new Pydantic batch validation; no assertion was relaxed.
7. Existing human metadata absent from the preview was frozen at `b8d5797`: **1 failed / 1**, `state-preview-before.txt`. Raw-preimage rendering then passed a **67-case** proposal/ownership/KG/organizer gate (`state-preview-after.txt`).

No forged receipts, invented scientific observations, fake review approval, or externally submitted work was used. Temporary workspace assertions are present in new fixture roots; subprocess and uv imports are isolated. Actual module paths are recorded in `state-imports.txt` under this worktree's `packages/*/src`; the baseline replay independently asserted its own module path.

## Final validation

Final combined gate command:

```sh
uv run --offline python -m pytest tests/test_proposal_raw_preview.py tests/test_mutation_boundaries.py tests/test_point_read_freshness.py tests/test_batch_recovery.py tests/test_claim_observations.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_audit_ownership_regressions.py tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_organizer.py tests/test_card_templates.py tests/test_mcp_wire.py -o addopts='' -q
```

The final measured result is appended below. `uv run --offline mypy packages` covers 75 source files; changed-file Ruff and `git diff --check` are required and recorded below. The project-wide consistency search is `state-consistency.txt`. All logs named here are under `/tmp/lemmata-hillclimb.SWoOt5/`.

## Limits and next review targets

- Supported writers serialize through the existing advisory mutation lock. Raw external editor saves do not participate. Guarded writes compare raw preimages, but there is no OS filesystem CAS or whole-store transaction against a save after the last comparison. Ordinary non-batch mutations/proposal application are not newly crash-journaled by this repair.
- Existing human metadata may be normalized away by an approved proposal; the raw preview now shows this deletion. This is explicit reviewed behavior, not an invisible serializer loss.
- Public point/graph reads reconcile the canonical corpus outside active mutation scopes; reconciliation parses Markdown. The point-read repair reuses the existing snapshot/fingerprint path but adds no new memoization. No production-scale latency, benchmark, or performance claim was measured.
- Existing trust limitations from `trust-followup-report.md` remain, including the preserved local analytical-artifact grounding contract and non-universal source-passage applicability assessment. Automated numeric requests stay proposed until the existing attributable review path; explicit human authority remains representable.
- Parent's newer A3 global-layout configuration rejection is not present in this base. Parent owns adapting the conflicting `configured=True` trust fixture while retaining contract-specific custom convention success. This report does not claim that later configuration composition was tested here.
- Fresh independent review and the whole-root suite remain the lead's round. Inspect lock ordering, raw proposal preview/acceptance scope, intended observation acknowledgements, receipt evidence roots, and root configuration composition. No known failing case remains in the named state gate after the final result below.

Final SHA: `a8c2d22ba6bdd951450941c20b54f5f9137b65ce`.
Final combined gate: **260 passed, 0 failed, 0 skipped** in `state-final-gate.txt`.
Mypy: **success, 75 source files**, `state-final-mypy.txt`.
Changed-file Ruff: **all checks passed**, `state-final-ruff.txt`.
`git diff --check`: passed. Worktree clean. No push or main integration performed.
