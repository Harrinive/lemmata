# Preparing the next round

Use the [project guide](../../README.md) to prepare a fresh workspace. Use [scoring draft 0.3](../scoring/TRANSMON_DEMO_SCORING.md) for new rounds and record the revision with each grade. The repository's [evaluation guide](../../../../evals/README.md) gives the run commands.

1. **Isolate the writer.** Use the clean seed with the original question and no studies. Keep the benchmark package, repository history, prior workspaces, and other submissions outside the writer's access. A hidden directory inside a readable workspace remains accessible.
2. **Freeze the result.** Save drafts and revisions separately. Save each answer, its claims, figure text, original plots, slide-size captures when available, data, source, and conventions. Keep completion status for incomplete cases. Redact names, treatments, hosts, scores, and feedback.
3. **Give each final grader a separate read-only packet.** Use the [blind-grading files](../scoring/blind-grading/). Add the submission's answer and evidence and list its figures and captions in gallery order. Hold the numerical key, its illustration, the completed workspace, and earlier reviews out of the presentation pass. Keep the grading packet away from anyone providing feedback to the writer.
4. **Grade in two passes.** Have the grader inspect the plots before reading the answer and record the 15 presentation marks. Before supplying the numerical key and illustration, record the submission's models, coupling, diagnostics, and claimed scope. Collect the seven science marks and the verdict after that comparison. Use a separate [blank scores file](../scoring/Blank%20scores.csv) for each case and grader, or use the supplied JSON schema. Unassessed rows leave the total pending.
5. **Check the decision.** Accept either consistent 100 MHz coupling convention and any justified diagnostic. Check the definitions, the basis for the threshold, and the meaning of photon number. Verify stated ranges against the saved points, including endpoints, and check whether the sampling supports conclusions between points. Distinguish smooth dispersive breakdown, ionization during readout, and final transitions. Keep pulse and open-system performance outside the verdict. Cite a witness for a contradiction and record narrower supported advice separately.
6. **Compare only after grading.** Store new marks in a separate round directory. Keep raw marks, disagreements, and adjudication identifiable. Report the total out of 100 and the operating verdict independently.

## Open the saved workspace

From the repository root, run the following command with the project environment.

~~~sh
.venv/bin/lemmata view demos-and-benchmarks/transmon-readout/benchmark/reference
~~~

The [offline reader](../reference/Readout.html) also works without a Python environment. After transferring the full package, the workspace check accepts an optional path and otherwise uses its sibling reference directory.

~~~sh
.venv/bin/python -B demos-and-benchmarks/transmon-readout/benchmark/operator/verify_arrays.py
~~~

The [saved check](../review/records/checks.json) records the original results. The original check counted the photon tail at the cutoff as a coordinate. The current check uses the explicit HDF5 dimension scales and includes that result among the 187 result arrays it verifies. The check compares the coordinate arrays and values directly.

## Calibration records

The [historical review](../review/report.md) and the evidence under **review/evidence** use the [frozen draft 0.2 rubric](../review/records/TRANSMON_DEMO_SCORING.md). The packet names match manifests under **review/records**. The reviewer folders contain the submitted decisions. Keep those marks and their calibration together under 0.2.
