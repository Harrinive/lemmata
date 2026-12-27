# Preparing the next round

This directory is the operator’s copy. For a new run, start from the current project guide at **demos-and-benchmarks/transmon-readout/README.md**. A [historical copy](../scoring/sources/TRANSMON_DEMO_GUIDE.md) is included for context. For evaluation commands, see the project’s **evals/README.md**.

1. **Isolate the writer.** Use a fresh copy of the clean demo with the original question and no studies. Keep the benchmark package, repository history, old workspaces and other submissions outside the writer’s access. A hidden or Git-ignored directory alone does not provide isolation.
2. **Freeze the result.** Keep drafts and revisions distinct. Save the answer, claims, figure captions, full-size plots, slide-size captures, numerical files, source and conventions. Keep completion status even for incomplete cases. Redact names, treatments, hosts, scores and feedback.
3. **Give each final grader a separate read-only copy.** The [grading files](../scoring/blind-grading/) contain only the question, criteria, numerical key and illustration, instructions and response schema. Supply the submission’s own answer and evidence. List plots and captions in reading order in its gallery. Keep the completed workspace and review folder out of this copy.
4. **Grade in two passes.** Have each grader open the plots before the answer. Save the 15 presentation marks before supplying the numerical key and its illustration. Then collect the seven science marks and the verdict. Use a separate [blank scores file](../scoring/Blank%20scores.csv) for each case and grader, or the supplied JSON schema. Unassessed rows leave the total pending.
5. **Check the decision.** Record whether 100 MHz multiplies charge or includes the transition matrix element. Either consistent convention can earn full credit. Keep a Fock index distinct from a coherent mean. Check each stated range against its saved points, including both endpoints. Cite a witness for a contradiction. Record a narrower supported result separately from unresolved advice.
6. **Compare only after grading.** Keep raw marks, disagreements and any adjudication separate. Report the total out of 100 and the operating verdict independently. Save new work in a separate round directory. Preserve the frozen reference and calibration.

## Open the saved workspace

From the repository root, run the following command with the project environment.

~~~sh
.venv/bin/lemmata view demos-and-benchmarks/transmon-readout/benchmark/reference
~~~

The [offline reader](../reference/Readout.html) also works without a Python environment. After transferring the full package, the workspace check accepts an optional path and otherwise uses its sibling reference directory.

~~~sh
.venv/bin/python -B demos-and-benchmarks/transmon-readout/benchmark/operator/verify_arrays.py
~~~

The [saved check](../review/records/checks.json) records the original results. The original check counted the photon tail at the cutoff as a coordinate. The current check uses the explicit HDF5 dimension scales and includes that result among the 79 arrays it verifies. The check compares the coordinate arrays and values directly.

## Calibration records

The [comparison](../review/report.md) distinguishes the frozen sheet from proposed amendments. The evidence folders contain the three historical packets and the assembled reference as they were graded. Each four-character packet name matches a manifest under **review/records**. The reviewer folders contain the final graders’ submitted decisions. The historical sheet with updated links is preserved in **review/records/TRANSMON_DEMO_SCORING.md** for audit purposes. Use the [linked edition](../scoring/TRANSMON_DEMO_SCORING.md) for reading.
