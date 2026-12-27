# Trial 10 handoff · numerical claims

**The original comparison is complete.** The [current runner](../../../evals/README.md#numerical-review-and-revision) adds a Neon recheck and an optional matched rewrite. The plan and commands below describe the original design. Use the current instructions for future cases. Keep the old workspaces and frozen inputs intact.

## The decision to make

Can we catch incorrect numerical conclusions without taking the researcher's attention away from physics? Harry raised a concern about requiring a form for every reported number. Such a form would repeat selections the script already makes. It can faithfully reproduce a mistaken interpretation. Automatic inference from prose also has limits.

[Trial 9](trial-09.md) supplies an example. At a 1 MHz threshold, the 13 sampled frequencies in 7.225 to 7.375 GHz give a photon range of 29 to 30. The full 23-point survey gives 20 to 30. The reported 26 to 30 matches neither. A reviewer must first identify the relevant interval. Code can then compute the extrema. A second example is a maximum inside a band that the writer replaced with the value at the right endpoint.

[ADR 0004](../../decisions/0004-knowledge-map-slide-model-and-semantic-zoom.md#decision) addresses slide metadata. [ADR 0005](../../decisions/0005-compute-matrix-unified-ui-and-acpira-launchers.md#decision) addresses programmatic data views. Both favor low effort. Neither establishes how much structure improves scientific accuracy. Earlier audits counted calls. A single large form can cost more attention than several short checks. Treat that concern as a hypothesis.

## What varies

| Arm | Research prompt | Independent intervention |
|---|---|---|
| A | Current Trial 9 baseline | None |
| B | A plus the instruction below | None |
| C | Exactly the same writer brief as B | One fresh reviewer after the draft. One separate revision by the same writer model only if the reviewer raises an objection or reports uncertainty. |

> Compute headline numbers directly in the analysis scripts and print the results with their units and scope. State the physical conditions clearly enough for another researcher to reproduce or challenge each conclusion.

A already asks for numerical verification metrics. B extends the instruction to headline results. Adherence is an outcome to measure. No mandatory data-selection fields, extra logging calls, or required response template for the researcher. The structure used to record the review belongs to the reviewer alone.

A and B measure the effect of the instruction. B and C measure the additional effect of review **including** the opportunity to revise. This comparison cannot isolate the benefit of another writing pass. Inspect C's original and revised answers separately. Use the same neutral external audit after completion for every arm.

## What is implemented

- [Preparation](../../../evals/trial10.py) copies only seed files into a new destination. It rebuilds clean history there and duplicates the same inputs across all three cases. Each case contains an operator manifest, a brief and a separate workspace. Only the workspace is the researcher's working directory.
- [Output capture](../../../hooks/track_run.py) activates only in workspaces with a precreated `.research/run-stdout/` directory. All three cases get this directory. Each finished attempt retains its run ID, start time, exit code and up to the last 256 KiB of standard output. The file flags truncation. Failed attempts, partial output and missing output cannot certify a claim. Keep these local logs private.
- [Single-case runner](../../../evals/trial10_run.py) defaults to preview. Each explicit execution reserves a fresh results directory. A failed case retains its evidence. Start a new copy for retries. The total time budget is shared across process calls. The runner uses single-threaded linear algebra and inherits the host CPU allocation.
- Each draft has a separate evidence snapshot with claims, scripts, runs, figures, conventions, captured output and verification records. C sends the research request, draft and evidence to a fresh Astra Max process in a read-only sandbox. It gets no writer transcript in its prompt. It can compute small independent checks on saved arrays. It must assess every core numerical claim and the final recommendations. It cannot promote claims. A revised answer remains independently unreviewed.
- This is an evaluation of one review at the end of a draft. Stage-by-stage background review and integration with interactive chat are future decisions. The existing [publication rules](../../verification-review.md) remain in effect. Hold the separate Trial 9 workbench fixes, citation handling, graph, cleanup and caption proposals constant across arms. Revisit those separately.

## Resume checklist

1. The local untracked template is `.tmp/trial10/prepared/{A,B,C}`. No results belong there. Copy it into a fresh block for each writer, host and repetition. Preserve hidden files and empty directories. The stored A brief matched the Trial 9 brief byte for byte. The shared numerical reference and remote worker path come from the original local Trial 9 inputs. To rebuild under a new destination from the repository root use

   ```sh
   .venv/bin/python -m evals.trial10 --out .tmp/trial10/another-block \
     --worker "$(awk 'NR==1{print $2}' .tmp/trial9/brief)" \
     --numerics .tmp/trial9/seed/.agents/numerics.md
   ```

   The two local inputs are outside Git. If they are unavailable, provide the target host's absolute worker file and a common numerical reference. Record any baseline change. Preserve the original vague scientific question. For a second coherent test input, use `--request FILE` with a variation of the transmon question in a separate matched block. One option fixes the physical transition coupling and asks for a mean photon budget. Keep the same request in all three arms of that block.
2. Recheck access to Mononoke and Haku, model availability and the installed versions. Start from the same committed revision, wheel, Python environment, numerical reference and CPU allocation for each matched block. Do not ship unrelated uncommitted edits. Use separate directories outside the repository. Copy the standalone runner to the host outside the case workspace. Use its Lemmata runtime Python with the numerical dependencies. Sync the case's own `.venv` with the frozen lock on the target host. Check that the worker file in the brief exists there.
3. Preview each case. The following command is offline and needs no model credentials.

   ```sh
   .venv/bin/python evals/trial10_run.py .tmp/trial10/prepared/C --writer neon
   ```

4. **Only when asked to start live work**, run on the assigned remote host. Specify `--writer neon` for Gemini 4 Neon XHigh or `--writer astra` for GPT-6.3 Astra Max. For Neon, register a temporary Antigravity server confined to that case's workspace and supply its name with `--server`. For Astra, supply the absolute path to the pinned `lemmata-mcp` executable. C requires Codex even for a Neon researcher. Remove temporary registrations after completion. Verify each client is attached to its own workspace before collecting measurements.

   ```sh
   taskset -c "$CPU_SET" "$RUNTIME/bin/python" "$RUNNER" "$CASE" \
     --writer "$WRITER" --server "$SERVER" --budget-seconds "$BUDGET" --execute
   ```

   Select the budget before starting based on the job estimate. Keep it fixed within each comparison. Trial 9 used 12 cores per writer on Mononoke and five on Haku. Recheck current availability. Rotate the order of A, B and C across repetitions. Keep agents from sharing writable state or earlier answers. One observation per condition is exploratory. Monitor passively.
5. Preserve `case.json`, the brief, workspace and `results/` together. Check `status.json`, each phase's JSON, JSONL events, stderr, prompt and response. Compare `draft-evidence/answer.md` and `answer.md`. A missing, incomplete or malformed reviewer response must remain incomplete. Review results are advisory. Trial 9 found absolute convention paths in verification records, so evaluate freshness on the originating host before copying. Use a fresh audit of each answer, blinded to the arm and reviewer verdict where feasible.

## How to compare later

| Question | Evidence |
|---|---|
| Did the treatment reach the writer? | Check the saved brief, scripts and output. Count headline numbers computed with an explicit scope. Keep unclear matches separate. |
| Is the science better? | Independently check the actual observable, conditions, units and extrema. Report serious errors per answer and per checkable conclusion. Include omissions, unsupported guarantees and incorrect comparisons. |
| Did review help? | Adjudicate each objection against the evidence. Count real corrections, false alarms, missed errors, new errors and unresolved objections. Retain the original draft. |
| Did research suffer? | Blindly assess useful new mechanisms, counterexamples, exploration breadth and clarity. Fewer numbers or weaker conclusions can artificially lower error counts. |
| What did it cost? | Compare total elapsed time, tracked computation and unsuccessful attempts, review time, usage and cost when available. Separate script work from administration using transcripts. Recorded argument bytes include physics prose and are only a proxy. Missing telemetry is unknown. Avoid comparing raw provider call counts as if the clients reported identically. |

Report results by writer, host and input before combining. Prefer the simplest option with reproducible scientific gains and acceptable cost. Retain A if B and C do not earn their complexity. Discuss the comparison with Harry before selecting one approach, finalizing code or changing any rulings.

Offline checks for this preparation use `.venv/bin/pytest tests/test_trial10.py tests/test_track_run.py`. They use local stand-ins for both providers and exercise the real tracker with tiny synthetic scripts. They establish neither scientific accuracy nor compatibility with the live remote clients.
