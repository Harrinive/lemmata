# ISSUES — trust followup

Base: `638fbdb5b9a96f37b19d3c8c328fe40c3e656a05`.
Final: `ac1387f85d4bbe0e16f1b7fae10f2236a0b0d0a3`.
Branch/worktree: `codex/hillclimb-trust-followup`, `/tmp/lemmata-hillclimb.SWoOt5/trust-followup`.
Accepted implementation commits: `2bff927`, `fd8be5d`, `1fb2def`, `fce61fd`, `ac1387f` (in that order). No push, merge, main checkout edits, paid model, external scientific reviewer, fabricated assessment, or forged receipt.

## Results and selected shape

Compared consumer-specific flags/parallel assessment registry with extending the existing receipt selector and existing independent-review event. Selected the shared selector plus revision-bound review events. Numerical receipts describe checks, including source and metric revisions; the reviewer assesses applicability to the claim's statement, observable and regime. Existing statuses and all four kinds remain unchanged. No claim that software proved a theorem.

- R1: rejecting or incomplete review transitions an unchanged previously verified target, even with no-op worker. Semantic and raw Markdown preimage checks preserve concurrent edits.
- R2: workspace convention drift no longer compares contract-specific receipt pins against the wrong convention file. Exact receipt freshness still checks its own convention path.
- R3: all setup after review-owner acquisition is within cleanup coverage; filesystem failure writing the activity ledger releases ownership.
- Producer snapshots contract, metric and bound inputs; source digest comes from exactly the bytes scanned. Receipts bind metric snapshot digest separately from review attribution.
- Review captures claim/evidence revisions and rechecks before publication, including source-only receipt pins, conventions and receipt files. Source mutation during analytic/numeric review fails closed. Failed publication returns needs_revision with an evidence/claim-change reason.
- Automated numeric engine/MCP/curator requests remain proposed after checks. Selected receipt/convention pins persist and the existing loop can promote after a complete independent review. New tests cover receipt-ID-only and receipt-file-only evidence, including no run ID, through all three paths. Canonical human decisions remain representable.
- Analytical/assumption local-artifact promotion contract remains. MCP/curator reject bare citations as automatic grounding; line bounds are checked in MCP/curator/loop. Citation identity and local pointer existence are not advertised as theorem support.
- Imported verified questions remain discoverable in the exploration frontier without rewriting canonical human Markdown.
- Pure Hermiticity/unitarity/density-matrix/branch-overlap results record observations. ISO timestamps normalize offsets; naive legacy ISO timestamps mean UTC, malformed chronology fails closed.
- Explicit engine keyword signature restored; review owner uses a typed ReviewCycleState. Narrow recovery interface copied from the agreed worker interface: mutation_lock is outermost, then review_cycle lock; raw expected_markdown_sha256 is forwarded to _upsert_node and conflict becomes a failed publication. No recovery branch was merged.

Guidance: `docs/verification-review.md` and the numeric status sentence in `templates/AGENTS.md`. README, images, contracts and canons unchanged.

## Verification

All fixtures use temporary roots; imports printed under `/private/tmp/lemmata-hillclimb.SWoOt5/trust-followup/packages/*/src`. An isolated uv .venv was built for this worktree.

Frozen tests before fixes:
- R1/R2/R3: 4 failed / 6 at base; 0 failed / 6 after. The two passing controls were configured custom conventions and ordinary worker-exception cleanup. Existing trust/loop/curator gate: 43 passed.
- Review source mutation + producer read/hash race: 3 failed / 3 before; combined after: 53 passed.
- Pending numeric review/bare MCP citation: 2 failed / 2 before; locator bounds + pure invariant coverage: 6 failed / 6; offset chronology: 1 failed / 1; curator bare citation: 1 failed / 1; branch-overlap observation: 1 failed / 1. These outcomes were observed before their changes.
- Exact-base archive replay: **23 failed, 2 passed / 25**, using current final followup tests against `638fbdb`; imports in `trust-followup-baseline.log`. Final current tests additionally include post-implementation controls for receipt-only parity and imported-question frontier. First-unit custom-convention tests intentionally changed to assert proposed then perform a controlled independent review before testing staleness; this is the approved numeric policy, not a changed staleness expectation.

Commands/evidence:

```
uv run pytest tests/test_trust_followup.py tests/test_audit_trust_regressions.py tests/test_verify.py tests/test_curator.py tests/test_loop.py tests/test_workbench_phase1.py tests/test_kg.py tests/test_frontier.py tests/test_kg_storage_workflow.py tests/test_mcp_wire.py
# 137 passed at 1fb2def, trust-followup-final-gate.log
uv run pytest
# 337 passed, 19 skipped, 0 failed at 1fb2def, trust-followup-full-final.log
uv run pytest tests/test_trust_followup.py tests/test_verify.py tests/test_audit_trust_regressions.py
# 63 passed at fce61fd, trust-followup-invariants-final.log
uv run pytest tests/test_workbench_phase1.py
# 24 passed at final ac1387f, trust-followup-fixture-final.log
uv run python /tmp/lemmata-hillclimb.SWoOt5/trust-followup-replay.py
# exact-base replay, trust-followup-baseline.log / .xml
```

Full suite initially found five compatibility failures (327 passed, 19 skipped). Canonical numeric fixtures now explicitly use human actor where they establish preexisting graph state for visual/history/organizer checks; public numeric MCP test now expects proposed and invokes actual controlled independent review before proceeding. Final fixture audit restored three analytical/assumption fixture actors inadvertently changed in the broad seed update; no analytic fixture actor changes remain. One history count changes from 5 to 4 because the numeric seed is now a human write. Failed slices subsequently passed 40 cases with four skips; full rerun passed as above. Final branch-overlap-only addition was checked with 63 focused tests; full suite was not repeated solely for that final small coverage correction or the subsequent fixture-only actor restoration.

Skipped cases are not passes: 13 VS Code index/bridge + 4 plugin frontend checks lack worktree-local `vscode-extension/node_modules/.bin/esbuild`; two optional external corpus fixtures are unconfigured. This accounts for the 17 additional skips over the audit environment's two. `trust-followup-skip-reasons.log` records the 13 VS Code reasons; plugin source conditions and broader log record its four. Integrated root environment should run its existing frontend dependencies.

Ruff on changed source and followup tests and `git diff --check` passed. No performance claim.

## Nine residual categories and limits

1. **Numerical applicability:** automatic numeric requests now require existing-loop attributable review; checks alone stay proposed and selected receipts remain attached. Reviewer quality is not algorithmic proof. Human canonical verification remains an explicit authority, not fabricated machine assessment.
2. **Analytical/literature applicability remains incomplete:** line locators and bare-citation promotion are repaired, but resolved citation identity, precise source-passage identity, and attributable proposition-support assessment are not uniformly persisted/enforced. Established local analytical artifact contract was deliberately preserved per lead direction. Direct low-level analytic engine writes still can represent canonical status. Do not report T4 universally fixed.
3. **Question status:** raw/proposal imported verified question markers no longer suppress exploration. Canonical raw content is preserved rather than silently rewritten. Other status presentation still displays the canonical marker; semantic status diagnostics could be improved.
4. **Receipt persistence parity:** relative receipt-file-only and explicit receipt-ID-only/no-run cases pass MCP/curator/engine -> review. Conflicting identifiers still fail selection. No claim that every legacy arbitrary artifact path encoding has been normalized.
5. **Mutation boundary:** agreed shared lock and exact Markdown guard compose with recovery. Raw external editors/source files are not transactional or sandboxed; an edit after the final comparison remains possible. Recovery/proposal/undo/reconciliation integration is owned by separate branches and must preserve mutation-before-review lock order. Fresh source/metric/convention revisions during checking/review are captured/rechecked as described; this is not a filesystem-wide atomic snapshot.
6. **Review ownership recovery:** typed state and setup cleanup are repaired. PID start identity/reuse, machine-reboot semantics and a dedicated malformed-marker recovery command remain open; malformed state fails closed.
7. **Coverage:** standalone numeric matrix and branch-overlap checks now record observations. Static-only results intentionally do not establish numerical applicability. No blanket assertion that every future/custom invariant participates automatically.
8. **Legacy evidence:** ISO timestamps normalize correctly; invalid chronology fails closed. New metric-revision metadata changes receipt digest schema; old receipts lacking current integrity/coverage metadata need rerunning, with no fabricated migration. No generalized non-ISO timestamp parser.
9. **Full suite/review:** full Python suite measured at policy commit; final focused tests measured at final commit. Frontend worktree dependencies missing as listed. Fresh independent review and integrated-root suite remain lead responsibilities.
