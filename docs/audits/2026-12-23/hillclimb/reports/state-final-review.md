# ISSUES — independent final state/trust review

Reviewed exact head `b7a03ca9c9c4a8afef0e9b76633694972de43ed9`, branch `codex/hillclimb-review-state-final`, worktree `/tmp/lemmata-hillclimb.SWoOt5/review-state-final`. Main audit comparison base: `001cd0d0bab511c0eea595f4ef8fe72e0560c6dc`. Read-only source review: no tracked source/tests/docs changes or implementation commits. Worktree is clean; `git diff --check` passes. This is a fresh independent context on the same vendor, not cross-provider review.

## Remaining issues requiring repair

### S1 — automatic staleness overwrites archived and quarantined states

**High, reproduced on this head.** After an external edit to a verified premise, `observation.reconcile` changes an archived verified descendant and an archived proposed descendant to `stale`. It also changes a quarantined descendant to `stale`. The active verified control correctly becomes stale; refuted and superseded controls retain their exact Markdown bytes. Explicit `mark_claim_stale` rejects archived and quarantined targets, so the automatic path contradicts the existing eligibility contract and the operator's requirement to leave archived claims retired.

Evidence: `packages/lemmata-kg/src/lemmata_kg/observation.py:88`–`91` excludes stale/refuted/superseded but neither archived priority nor quarantined status. Contrast `engine.py:1396`–`1403`. The observation path is new relative to the main audit base.

A second reproduced route uses an actual producer-generated numeric receipt, a human-created archived verified numeric claim with that receipt, and a subsequent source edit. `run_stage_a` changes the archived claim to stale because `curator.py:617`–`624` tests only verified status before receipt revalidation. No receipt data is altered or fabricated. The receipt-revalidation path is also new since the main audit base.

Minimal repair: use one existing-contract eligibility predicate for automatic stale writes and apply it in reconciliation and receipt revalidation; retain the previous archival/quarantine status and raw bytes while allowing causal traversal to reach active descendants. Check all automatic staleness callers consistently rather than fixing only this exact branch.

Baseline caveat, not a newly introduced finding: `propagate_staleness` already omitted archived/quarantined exclusions at `001cd0d:engine.py:1933` (current `engine.py:2256`); include it in the consistency repair.

### S2 — independent review prompt identifies the wrong conventions file and silently drops content

**Medium, reproduced on this head.** A genuine passing receipt was produced against `custom-contract.yaml`, whose meaningful unit/scope keys follow a long YAML comment prefix. `review_evidence_snapshot` correctly includes that exact file. The captured reviewer prompt instead authorizes `conventions.yaml`, labels the 1500-character prefix as `conventions.yaml`, contains no `custom-contract.yaml` pointer, and contains none of the meaningful tail keys. No omission record describes the convention truncation. A default `conventions.yaml` case also silently loses the tail without a truncation notice. The reviewer callback only captures arguments and returns `needs_revision`; no model or scientific approval was invoked.

Evidence: `packages/lemmata-kg/src/lemmata_kg/loop.py:266`–`270` resolves the selected receipt's file but slices it; lines `288` and `296` retain the hard-coded default filename. Compare `engine.py:1071`–`1085`, which snapshots the actual selected convention path. `bounded_json` covers the claim payload, not this separate convention excerpt.

Minimal repair: carry the actual convention path in the prompt/payload, label the excerpt with that path, and authorize a complete read of it. If any convention text is omitted, disclose it explicitly and require the full file before assessment. Retain the snapshot comparison. Silent default-file truncation existed previously; the supported custom-path selection now exposes an additional filename/allowed-read mismatch.

### S3 — cycle cleanup strands its interrupted numeric batch

**High, reproduced through actual loop and MCP integration on this head.** `run_single_cycle` owns a real review marker. Its worker calls `record_claims_batch` for a numeric verified request supported by a genuine receipt. After staging creates the pending-review delta, a controlled `OSError` interrupts application immediately after the first actual live claim write. The worker returns failure. The loop reports `worker_failed`, then its `finally` unlinks the review marker. The prepared batch still requires that exact cycle/pid. A new engine's recovery fails twice with `Interrupted batch conflict: review cycle changed`; no human edit occurred. Starting a new review cycle is allowed while the batch is pending but still cannot satisfy recovery. Supported graph reads remain blocked by the stranded journal.

Evidence: `loop.py:741` calls `finish_review_cycle`; `engine.py:1065`–`1069` unconditionally removes the matching marker; `batch_recovery.py:107`–`110` stores cycle identity and `:178`–`181` rejects the missing/replaced marker before completing any remaining effects. `engine.py:1039`–`1055` does not guard review-cycle creation against pending batch recovery. The standalone script records the actual marker, journal effect, failure response, inspection conflicts, repeated recovery failures, and newly allowed owner. This is a composition defect, not a manually edited sidecar conflict.

Minimal repair: coordinate review-owner cleanup/replacement with durable batch recovery. Retain or explicitly retire the prepared review ownership without promoting the proposed numeric result or resurrecting a different cycle; do not erase recovery prerequisites on ordinary worker failure. Refuse or safely resolve a new cycle while its predecessor's prepared batch is pending. Provide a supported recovery path rather than requiring manual reconstruction of a deleted marker.

`state_final_cycle_recovery.py` / `state-final-cycle-recovery.log` are the initial reproduction. `test_state_final_cycle_recovery.py` / `state-final-cycle-recovery-tests.log` freeze the desired recovery behavior: **1 failed / 1 passed**. The passing control runs the same real numeric batch in the same failed-worker/finalizer lifecycle without an I/O interruption. Both require the numerical claim to remain proposed. No verifier callback or live model is used.

```sh
LEMMATA_LOG_DIR=off uv run --offline python /tmp/lemmata-hillclimb.SWoOt5/state_final_cycle_recovery.py
uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/test_state_final_cycle_recovery.py -o addopts='' -q
```

## Independent evidence

All artifacts below are external to the source worktree under `/tmp/lemmata-hillclimb.SWoOt5/`.

- `state_final_probe.py`, `state-final-probe.log`: initial exact-head archival/quarantine reproduction plus explicit archived action rejection and active/refuted/superseded controls; prints exact import provenance.
- `test_state_final_independent.py`, `state-final-independent.log`: first corrected 10-case review suite, **6 failed / 4 passed**. The six failures are three observation retirement cases, two convention prompt cases, and archived receipt drift. Genuine receipt association, pending numeric status, explicit human status, later failure chronology, later successful rerun, and source revision controls pass in one composite case.
- `state-final-independent-expanded.log`: same six failing cases plus independent proposal and recovery controls, **6 failed / 7 passed / 13 cases**. Raw proposal diff applied with the system `patch` utility exactly predicts resulting Markdown except for the commit timestamp; the diff discloses preexisting human metadata/comment removal. A late human edit blocks acceptance and retains the proposal. A batch interruption after the first canonical write blocks a fresh engine's point read; a subsequent human correction creates a recovery conflict and survives with the journal retained.
- `state-final-prompt-custom.txt`, `state-final-prompt-default.txt`: actual prompt arguments captured from the offline reviewer callback.
- `state-final-independent-first.log`: initial run had one additional test-fixture error (unvalidated string passed to Pydantic `model_copy` for enum status). Corrected to `EpistemicStatus.VERIFIED`; no implementation or expected outcome changed. This artifact is retained rather than counted as a product defect.

Commands from the review worktree:

```sh
uv run --offline python /tmp/lemmata-hillclimb.SWoOt5/state_final_probe.py
uv run --offline python -m pytest /tmp/lemmata-hillclimb.SWoOt5/test_state_final_independent.py -o addopts='' -q
uv run --offline python /tmp/lemmata-hillclimb.SWoOt5/state_final_scale.py
```

The external tests assert imports resolve inside `/private/tmp/lemmata-hillclimb.SWoOt5/review-state-final`; fixtures assert temporary-directory confinement. Offline uv created only this worktree's ignored `.venv`. Receipts are produced by `PhysicsVerificationGate`; no hashes/receipts were attacked, forged, or manually altered. No network, live models, HPC, home runtime state, main checkout, or scientific user data was touched.

## Existing integrated gate independently rerun

`state-final-existing-gate.log`: **259 passed, 0 failed, 0 skipped**, 48.60 seconds, exact reviewed head. This is the measured count, not the author's prior 260-case count.

```sh
uv run --offline python -m pytest tests/test_proposal_raw_preview.py tests/test_mutation_boundaries.py tests/test_point_read_freshness.py tests/test_batch_recovery.py tests/test_claim_observations.py tests/test_recovery_continuation.py tests/test_audit_recovery_regressions.py tests/test_audit_ownership_regressions.py tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_kg_storage_workflow.py tests/test_kg.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_organizer.py tests/test_card_templates.py tests/test_mcp_wire.py -o addopts='' -q
```

This gate exercises receipt/run identity, receipt revisions and failure chronology, proposed numeric publication pending review, reviewer nonzero/incomplete outcomes, sibling reviews, locator validation, custom convention freshness, guarded raw preimages, cooperating threads, curator watermark merging, intended observations, partial-batch and undo guard/retry/conflict composition, and wire schemas. Passing counts did not establish closure; the six newly reproduced failures are absent from that gate.

## Contracts and bounded review conclusions

Context included `WORKER_PROTOCOL.md`, `FINAL_REVIEW_QUEUE.md`, trust/state/reconciliation/batch reports, original trust/ownership audits, ADR 0001 and ADR 0002, review guidance, root/package configuration, model definitions and receipt selector/producer, engine read/write/review/observation/history/proposal operations, curator stages and state saves, MCP single/batch boundary/schema, loop review publication, and service/frontend proposal consumers. Existing fixture and regression families were read alongside the changed source/contracts; main-base source was checked for the preexisting propagation exclusion.

The four kinds remain unchanged. Automated numeric checks stay proposed and the independent loop owns publication; canonical human decisions remain representable. The analytic/assumption local-artifact contract is deliberately retained. T4 source-passage applicability remains partial and is not represented as universally solved.

The mutation lock is outermost for cooperating mutations, review publication and undo/batch recovery; review/history locks remain inside those paths. Raw guards bind canonical Markdown, and intended observations are supplied postimages rather than reread authorship. Selected receipt checks use the live evidence root while batch staging holds only domain text. S3 is the consequential lifecycle composition failure in those recovery paths; no other additional failure was reproduced within this review's scope. Proposal raw content is actually available in the frontend's expandable `Unified change preview` (`KnowledgeMapView.tsx:4884`); the operation summary is not the complete diff. The independent patch comparison confirms the new raw-before preview discloses normalization for the tested update, without imposing a requirement to preserve every unknown field.

Local recovery remains per-file and explicit, not a filesystem transaction. Noncooperating saves after a final comparison, torn event tails, PID reuse/reboot identity, malformed review-marker recovery, and ordinary non-batch crash journaling retain the already documented limitations. No native UI interaction, live reviewer quality, power-loss behavior, or whole-project final gate is claimed here.

## Small point-read measurement (nonblocking)

`state_final_scale.py` / `state-final-scale.log` measure five unchanged `get_node('C-0')` calls after warm-up on simple temporary corpora. Results on this machine:

| Claims | Median seconds/read | Min–max seconds/read | Markdown parses across five reads | Observation writes |
|---:|---:|---:|---:|---:|
| 10 | 0.00573 | 0.00551–0.00689 | 50 | 5 |
| 100 | 0.04416 | 0.04364–0.04606 | 500 | 5 |
| 300 | 0.14195 | 0.13177–0.14476 | 1500 | 5 |

Source matches the measurement: `engine.py:982` reconciles and then loads the graph for each point read; `observation.py:66` parses the corpus and `:126` saves observations even without drift. This shows repeated full-corpus work and sidecar writes, not a production latency claim or measured regression ratio. No latency threshold was supplied, so this is a follow-up optimization concern, not an additional correctness blocker.

Independent new probes total **7 failed / 8 passed / 15 cases**, across the 13-case state suite and two-case cycle/batch suite. These coexist with the 259 passing existing cases.

Fresh fix worker should address S1/S2/S3 and rerun the frozen external expectations plus the affected integrated state/trust gate. No additional approval/review requirement is introduced by this report.
