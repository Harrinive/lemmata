# Numerical checks and claim review

A passing numerical receipt records the configured checks on the supplied inputs. It does not establish that a claim uses the same observable or regime. Automated numeric writes through MCP, curator, or engine remain proposed, retaining the selected receipt and convention pin. Proposed numeric claims remain verification obligations in the frontier. The existing independent review loop can publish verified after a complete affirmative assessment of that statement and regime.

Review results record the reviewer actor, rationale, claim revision, evidence revisions, and cycle. Publication compares those revisions again. A changed source, receipt, convention, or canonical claim prevents publication. A rejecting or incomplete re-review downgrades an unchanged verified target while preserving concurrent edits. Review is an attributable assessment, not a machine proof of a theorem.

The four claim kinds are unchanged. Canonical human decisions remain readable. Local analytical and assumption recording retains the established artifact-grounding contract; this is not a guarantee that the software assessed the proposition. MCP rejects bare citation pointers as automatic verification evidence, and supplied line ranges must exist. The independent reviewer needs readable local evidence. External citation resolution and attributable source-passage assessment are not yet uniformly enforced across all write paths.

Receipt-producing checks copy inputs before evaluation and bind consumed source bytes and metric values. Receipt selection rejects conflicting run/receipt identities and later failures. ISO timestamp offsets are normalized; naive historical ISO timestamps are interpreted as UTC, and malformed chronology fails closed. Older receipts with unsupported integrity/coverage metadata require a fresh check.

Cooperating graph writers use the mutation lock before the review-cycle lock. Guarded publication additionally compares exact raw Markdown. Arbitrary external file edits are not a filesystem transaction; an editor saving after the final check remains outside this boundary. The review owner uses PID liveness; PID reuse and malformed-marker recovery remain limitations.

Review prompts identify the selected conventions file, including contract-specific paths. Excerpts disclose omitted text and require the reviewer to read the full file before assessing the claim. Automatic staleness propagation preserves archived, refuted, superseded, and quarantined claims while following their causal links to active descendants.

Prepared claim batches expose `recover_pending_batch(workspace=..., inspect_only=True)` over MCP. Inspection returns `no_pending_batch` or the pending operation's completed, remaining, and conflicting effects. Calling the same tool with `inspect_only=False` resumes the saved plan and refuses conflicting edits. Recovery preserves the planned claims, proposals, events, and undo entry across retries. A pending undo must finish first. This tool recovers batch effects, not malformed review-owner state. The exact advertised names are asserted in `MCP_SERVER_SPECS` in `tests/test_mcp_wire.py`.

If a cycle ends with an interrupted batch, its owner remains in a closing state until recovery completes. A closing cycle cannot publish results, and a successor cannot replace it while the batch remains pending. Recovery retains the original cycle identity and refuses conflicting human edits; it does not manufacture an independent review or promote recovered numerical claims.

## Reusing evidence while writing

A tracked script can print one line beginning with `METRICS_JSON: ` followed by a JSON object of full-precision checks. Use `log_study_run(run_id=..., verify={})` to check the captured values from that successful attempt. Explicit metrics still take precedence. Ambiguous retries need a run ID. Changed sources, missing captures or multiple reports cannot provide automatic evidence. Recording the entire console log remains optional.

Saving a study returns related work with its own run IDs and status. Treat matches as leads. For small real HDF5 arrays the response can also show sampled extrema. The first four reported ranges take priority. Without reported ranges the first four eligible dataset references are considered. Only complete, finite arrays and chunks up to 512 KiB each qualify. For a one-dimensional interval, use the existing `observables` field if a direct comparison is useful.

```json
{"results.h5#/response": {"axis": "/frequency", "interval": [1.2, 1.5], "max": 17.5}}
```

The range covers stored points inside the closed interval and reports the limiting samples. It cannot establish a continuous bound or infer a statistic from prose. Select the array for the intended model and statistic. Integer comparisons are exact. Floating-point comparisons allow a relative difference of 1e-10. A range warning calls for investigation and never changes publication status.

With `record_claims`, a numeric draft can use a single run ID or a current receipt. An output path can identify a run only when ownership is unambiguous. On a correction put `edges=[{"kind":"supersedes","target":"OLD"}]` on the new claim. The saved effects include the old claim's retirement, newly stale dependents and the evidence retained by each numeric draft. Withdrawn figures remain on disk. Human-protected claims require a reviewed change. A correction in chat alone cannot revise the board.

Independent findings apply to the reviewed revision. The Knowledge Map surfaces open objections even when the overall answer passed review. In the comparison harness, `reviewed-answer.md` includes these objections alongside the answer. The original answer and review remain separate.
