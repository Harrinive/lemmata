# Numerical checks and claim review

A passing numerical receipt records the configured checks on the supplied inputs. It does not establish that a claim uses the same observable or regime. Lemmata uses canonical `draft` and `accepted` claim statuses across YAML, MCP, CLI, and Workbench views, while silently accepting legacy `working`, `proposed`, and `verified` aliases at read and write boundaries. Interactive agent auto-acceptance is blocked across all four claim kinds (`assumption`, `analytic`, `numeric`, and `question`). Planned sweeps start as open `question` cards, with one atomic step per claim (multiple claims may share a `run_id` and receipt). A single-step finding promotes the `question` in place to `numeric` or `analytic`. A multi-step chain or parallel set of mechanisms splits into linked atomic claims and closes the `question` either by promoting it as a capstone claim with `depends_on` edges or by superseding it with `supersedes` edges. Still-unresolved umbrella questions stay open and linked. Automated writes through MCP, curator, or engine remain `draft`, retaining the selected receipt and convention pin. Draft numeric claims remain verification obligations in the frontier until a researcher accepts them directly (`kg.accept_claim` or `kg.accept_claims`) or the independent review loop publishes `accepted` after a complete affirmative assessment of that statement and regime.

Review results record the reviewer actor, rationale, claim revision, evidence revisions, and cycle. Publication compares those revisions again. A changed source, receipt, convention, or canonical claim prevents publication. A rejecting or incomplete re-review downgrades an unchanged `accepted` target while preserving concurrent edits. Review is an attributable assessment, not a machine proof of a theorem.

The four claim kinds are unchanged. Canonical human decisions remain readable. Local analytical and assumption recording retains the established artifact-grounding contract; this is not a guarantee that the software assessed the proposition. MCP rejects bare citation pointers as automatic verification evidence, and supplied line ranges must exist. The independent reviewer needs readable local evidence. External citation resolution and attributable source-passage assessment are not yet uniformly enforced across all write paths.

Receipt-producing checks copy inputs before evaluation and bind consumed source bytes and metric values. `verify_physics` (`PhysicsVerificationGate`) writes every check attempt, passing or failing, to gitignored `.lemmata/receipts/`. When a passing, tamper-valid receipt is attached to a claim, Lemmata promotes a copy into tracked `lemmata/receipts/` (`promote_receipt_to_tracked()`). `load_workspace_receipts()` loads tamper-verified receipts from both `lemmata/receipts/` and `.lemmata/receipts/` and discards any receipt ID whose digests conflict across locations. That split lets newer local failures in `.lemmata/receipts/` block older tracked passes while fresh Git clones retain claim verification evidence. Receipt selection rejects conflicting run or receipt identities and later failures. ISO timestamp offsets are normalized, naive historical ISO timestamps are interpreted as UTC, and malformed chronology fails closed. Older receipts with unsupported integrity or coverage metadata require a fresh check.

Cooperating graph writers use the mutation lock before the review-cycle lock. Guarded publication additionally compares exact raw Markdown. Arbitrary external file edits are not a filesystem transaction; an editor saving after the final check remains outside this boundary. The review owner uses PID liveness; PID reuse and malformed-marker recovery remain limitations.

Review prompts identify the selected conventions file (`lemmata/conventions.yaml` by default, or contract-specific paths). Excerpts disclose omitted text and require the reviewer to read the full file before assessing the claim.

## Revision-pinned cross-checks

Agents and tools record independent consistency checks as `ClaimCrosscheck` entries in gitignored `.lemmata/crosschecks.json` rather than promoting claim status directly. Each record stores an outcome (`clean` or `discrepancy`), an optional note, actor metadata, and a revision digest binding both the target claim and its effective upstream context. Cross-check state is orthogonal to claim status (`draft` or `accepted`), so a claim can hold a `clean` or `discrepancy` cross-check without changing human sign-off, and any edit to the claim or its upstream boundary invalidates the prior revision digest.

Cross-checks are written through `record_claims` (supplying `crosscheck={"outcome": ..., "note": ...}` on an existing claim) or the Workbench RPC `kg.record_crosscheck`, and triggered from the Knowledge Map via `acpira.crosscheck` (with `acpira.verify` kept as a compatibility alias).

## Derived 1-hop staleness

Staleness is derived in memory from verified upstream baselines (`staleness.py`) instead of eagerly flipping every transitive descendant to `stale`. Each claim resolves to a `ClaimStaleness` level of `fresh`, `direct`, or `indirect` alongside a severity tier (`none`, `soft`, or `hard`).

- **`direct` staleness** flags a claim whose own conventions, logic hash, receipt, or immediate 1-hop upstream dependency drifted or became invalid.
- **`indirect` staleness** marks downstream claims behind a directly stale upstream node and populates `waiting_on` with the blocking roots so re-checking stops at the first unchanged boundary (early cutoff).
- **Editorial edits.** Passing `editorial=True` on wording or layout refinements updates prose without triggering cascading staleness across downstream claims.
- **`Draft` claims stay cascade-free.** Soft upstream edits, `stale` flags, and solver or convention edits do not mark `draft` claims stale (`is_claim_staleness_eligible` remains false so normal exploration stays quiet). Active non-question `draft` claims surface 1-hop `direct`/`hard` staleness only when an immediate hard dependency (`depends_on`, `assumes`, `derived_from`, `valid_in`, `visualizes`) points to a terminally invalidated (`superseded`, `refuted`, `quarantined`) upstream claim, and that signal never cascades to deeper `draft` claims.
- **Terminal statuses preserved.** Staleness evaluation leaves `archived`, `refuted`, `superseded`, and `quarantined` claims in their recorded states while still propagating drift signals from invalidating upstream nodes to active descendants.

## Interrupted batch recovery

Use `lemmata kg recover --inspect` to inspect an interrupted claim update. It lists completed, remaining, and conflicting changes. Use `lemmata kg recover` to resume the saved plan. Recovery preserves the planned claims, proposals, events, and undo entry. It refuses conflicting human edits. A pending undo must finish first. The next recording also checks for an interrupted update before writing.

If a cycle ends with an interrupted batch, its owner remains in a closing state until recovery completes. A closing cycle cannot publish results, and a successor cannot replace it while the batch remains pending. Recovery retains the original cycle identity and refuses conflicting human edits; it does not manufacture an independent review or promote recovered numerical claims.

## Reusing evidence while writing

Wrap local simulation scripts with `lemmata track` (`lemmata track --study "<name>" -- <script>`) to stream live progress to `.lemmata/progress/`, log `RunCard` records to `.lemmata/runs.sqlite` and tracked `lemmata/runs.jsonl`, and capture metrics. A tracked script can print one line beginning with `METRICS_JSON: ` followed by a JSON object of full-precision checks, which `lemmata track` saves under `.lemmata/run-metrics/`. Use `log_study_run(run_id=..., verify={})` to check the captured values from that successful attempt. Explicit metrics still take precedence. Ambiguous retries need a run ID. Changed sources, missing captures, or multiple reports cannot provide automatic evidence. Recording the entire console log under `.lemmata/run-stdout/` remains optional.

Saving a study returns related work with its own run IDs and status. Treat matches as leads. For small real HDF5 arrays the response can also show sampled extrema. The first four reported ranges take priority. Without reported ranges the first four eligible dataset references are considered. Only complete, finite arrays and chunks up to 512 KiB each qualify. For a one-dimensional interval, use the existing `observables` field if a direct comparison is useful.

```json
{"results.h5#/response": {"axis": "/frequency", "interval": [1.2, 1.5], "max": 17.5}}
```

The range covers stored points inside the closed interval and reports the limiting samples. It cannot establish a continuous bound or infer a statistic from prose. Select the array for the intended model and statistic. Integer comparisons are exact. Floating-point comparisons allow a relative difference of 1e-10. A range warning calls for investigation and never changes publication status.

With `record_claims`, a numeric draft can use a single run ID or a current receipt. An output path can identify a run only when ownership is unambiguous. On a correction put `edges=[{"kind":"supersedes","target":"OLD"}]` on the new claim. The saved effects include the old claim's retirement, newly stale dependents, and the evidence retained by each numeric draft. Withdrawn figures remain on disk. Human-protected claims require a reviewed change. A correction in chat alone cannot revise the board.

Independent findings apply to the reviewed revision. The Knowledge Map surfaces open objections even when the overall answer passed review. In the comparison harness, `reviewed-answer.md` includes these objections alongside the answer. The original answer and review remain separate.
