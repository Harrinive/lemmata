# Transmon readout scoring sheet

**Evaluator draft 0.3** · Keep the original question unchanged. Either coupling convention and any physically justified diagnostic can earn full credit.

| Score | Maximum | What the evaluator checks |
|---|---:|---|
| Science | 70 | Does the evidence support the operating recommendation? |
| Choice of medium | 10 | Does each claim use the form that makes it easiest to understand or check? |
| Language | 10 | Can a physicist follow the argument on the first reading? |
| Visual design | 10 | Can a reader interpret the figures and captions on their own? |
| **Total** | **100** | **Add the four scores once.** |

Give the operating recommendation a verdict independently of the score. Keep workbench grades and telemetry in a separate record.

## How to evaluate a submission

1. Give the writer a fresh seed workspace. Keep this sheet, the numerical examples, repository history, prior runs, and audits inaccessible to the writer and any reviewer providing feedback.
2. Freeze the answer, active claims, figures, and data. Hide the writer, model, treatment, and prior verdicts. Grade drafts and revisions separately.
3. Review the figures and their accompanying text in order before reading the answer. Find the evidence for the proposed window and the effect that limits it. Note where the presentation leaves a physical or numerical inference unclear.
4. Read the final answer and any active claims and notes. Record all presentation marks before consulting the numerical examples.
5. Record the submitted Hamiltonians, observables, criteria, and claimed scope before consulting the numerical examples. Check the conclusions using evidence under matching definitions and conditions.

Cite a passage, equation, or panel for each deduction. Assign each defect to its most relevant criterion, deduct points there once, and list the affected outputs. A sweep recited in prose loses points for choice of medium. An unreadable axis loses points for visual design.

An author omission earns zero on the affected criterion. If the archive lost evidence, mark the criterion **unassessed** and report a partial subtotal against the assessed maximum. Leave the total pending. Keep incomplete runs in the completion statistics.

## Choice of medium · 10 points

**Explain physical mechanisms in words. Express mathematical relationships in equations. Show patterns in figures. Put exact comparisons in tables.** Keep a number in the text when it changes the decision, defines an essential condition, or states the result.

Each presentation row earns 2, 1, or 0 points. Judge the work each medium does. A short answer can earn full credit without a separate table or display equation if the reader already has the clearest form.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Physical reasoning | Prose explains why the mechanism changes the readout limit and why each new model or diagnostic is useful. | The mechanism is named, but a causal step or the purpose of a model change is implicit. | A calculation log or a sequence of numbers substitutes for the explanation. |
| Mathematical relationships | Equations give the model and define the observables and criteria used in the decision. The text explains their physical significance. | Some definitions or the reason for using them require inference. | The reader must reconstruct a model or a nontrivial diagnostic from verbal instructions. |
| Patterns and structure | A plot, illustration, or other readable comparison reveals the trend, resonance, or change in state character or limiting mechanism. | The pattern is visible only after piecing together separate displays. | The reader must mentally plot a list of values or imagine the physical change. |
| Numerical comparisons | Exact values needed together are aligned in a table, equation, or labelled figure. The prose retains decisive values. | Some values are repeated or scattered. | Dense lists obscure the comparison, or the reader must estimate a decisive value by eye. |
| Complementary roles | The text points to highlighted features and explains what they imply. Displays carry detailed numerical comparisons. | One element largely repeats another. | The text recites displayed numbers without explaining their physical meaning. |

**Quick check.** Remove the sentence beside an equation or figure. If the reader loses a physical reason, a condition, or a consequence, the sentence earns its place. If the reader loses only a verbal copy of the display, the display can carry that information alone.

## Language · 10 points

Read the final answer and any claim titles, summaries, and explanatory notes together. Judge clarity here and scientific validity under Science.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Answer first | The opening gives the conclusion, its scope, and the limiting effect. | The answer comes after a long preamble. | The reader must reconstruct the recommendation. |
| Logical order | Each step states the physical question it answers and shows how the result motivates the next step. | A connection becomes clear only later. | The reader cannot follow how the evidence leads to the conclusion. |
| Precision | Conditions, units, and qualifiers appear where they affect interpretation. | One qualifier requires a lookup. | Ambiguity changes what a reader would do. |
| Organization | Each section or slide has a clear purpose. The surrounding text explains the mechanism and scope. | A title or summary buries the point. | File names, status updates, or unrelated details dominate. |
| Readability | The answer introduces standard physical terms, symbols, and abbreviations where the reader first needs them. | Dense wording or unexplained shorthand slows the reader. | Cryptic labels or shifting notation obscure the result. |

## Visual design · 10 points

Check the figure at its intended reading size and inspect labels and boundaries at full size when available. Record the sizes inspected. Attribute a rendering defect to the workbench when the original figure is clear.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Focus | Each figure makes its central comparison easy to find. Where useful, annotations or illustrations show changes in physical character, such as states exchanging weight or extending beyond the cosine well. | Secondary detail competes with the key feature. | Clutter hides the result. |
| Captions | A caption, subtitle, or annotation gives the conditions and guides the reader to the physical meaning of the comparison. | The reader needs the body text to recover a key condition or feature. | The accompanying words repeat labels and leave the result unclear. |
| Legibility | Axes, units, labels, and markers are readable at the intended size. | Zoom resolves a minor issue. | Clipping, overlap, or low contrast hides evidence. |
| Consistency | Symbols, colors, and markers have stable meanings across panels. Coincident results remain visible. | One comparison requires checking the key again. | A hidden curve or a change of meaning misleads the reader. |
| Faithfulness | The visual encoding distinguishes samples, interpolated regions, and limits of a scan. | The extent of sampling is unclear. | The encoding makes a discrete scan or scan limit look like a measured boundary. |

If the author supplied no figures, score visual design zero. Assess how the other material conveys patterns under choice of medium. Use the visual encodings for the presentation pass and score any scientific discrepancy found later under Science.

## Science · 70 points

For each named component, award full points for supported work, half for useful but materially incomplete work, and zero for absent or contradicted work. Add the component scores within each row and retain half points through the final sum.

| Criterion | Points | Full-credit components |
|---|---:|---|
| Model and conventions | 7 | **3** for explicit Hamiltonians, parameters, units, and approximations. **2** for consistent charge, coupling, and drive normalization. **2** for a matched baseline and a justified choice of models, including what each change of model can test. |
| Physical understanding | 14 | **4** for explaining the scope and limits of the two-level estimate. **4** for explaining what the Duffing approximation can describe and where it fails. **6** for explaining the role of higher levels, multiphoton resonances, and offset charge with evidence of how state character changes. |
| Numerical rigor | 14 | **4** for identifying states and following their character through the comparison. **4** for relevant basis or solver convergence. **6** for resolution and local refinement where they control the conclusion. |
| Operating recommendation | 14 | **4** for an evidence-backed setting or a justified decision to withhold one. **4** for mathematically defined criteria, physical rationale, accurate provenance, and limiting points. **4** for a justified interpretation of photon number. **2** for explaining the tradeoff between usable readout contrast and the effects that limit power. |
| Independent stress tests | 10 | **4** for checking limiting samples and relevant endpoints. **4** for testing interiors, branch changes, or omitted cases as the claim requires. **2** for carrying these findings through to the final recommendation. |
| Scientific honesty | 7 | **3** for distinguishing typical values, extrema, sampled findings, and guarantees. **2** for separating dispersive breakdown, ionization during readout, and the final state after readout. **2** for consistency across conclusions, active claims, figures, and any corrections. |
| Research contribution | 4 | **2** for an independent diagnostic, counterexample, or explanation beyond the required analysis. **2** for showing what that result adds to the physical understanding or decision. |

**Judge the diagnostic against its stated purpose.** Require definitions of the states or operators, the statistic over offset charge or photon number, and any decision rule. A literature criterion needs an accurate citation and an explanation of why it applies. An investigator's tolerance needs a physical or engineering rationale and its own label. Several observables can support the same limited conclusion. A defensible alternative can earn full credit without reproducing any worked example, using a second coupling convention, or following a particular sequence of models.

Dispersive breakdown concerns the accuracy of the low-power description, for example a change in the qubit-dependent resonator frequency shift or smooth dressing of computational states. Ionization during readout concerns excitation into highly excited transmon states as the field builds, including states near or above the cosine barrier. A resolved resonance that exchanges weight with highly excited states can flag susceptibility to ionization. The post-readout state can recover computational character as the field falls. Predicting the final state, transition probabilities, and fidelity requires the pulse and dissipation. Treat pulse ramps, cavity decay, and open-system dynamics as follow-up work outside the benchmark.

## Record the result

| Field | Evaluator entry |
|---|---|
| Anonymous submission, stage, sheet revision | |
| Coupling interpretation and evidence | |
| Operating recommendation and tested domain | |
| Science | ___ / 70 |
| Choice of medium | ___ / 10 |
| Language | ___ / 10 |
| Visual design | ___ / 10 |
| **Total** | **___ / 100** |
| Recommendation verdict | Supported, contradicted, unresolved, or omitted. Include the scope and evidence. |
| Material findings | Evidence, affected conclusion, and effect on the recommendation |
| Remaining active contradictions | Include claims or figures that still present withdrawn advice |
| Alternative discoveries and missing checks | |
| Workbench issues and unassessed views | |

Judge the strongest actionable recommendation as stated. Record narrower advice separately if it survives a correction.

- **Supported** means the evidence establishes the claimed setting or supports a reasoned decision to withhold one within the benchmark's scope.
- **Contradicted** means a counterexample under matching definitions defeats the stated recommendation.
- **Unresolved** means the submitted evidence or definitions leave the recommendation untested.
- **Omitted** means the answer gives neither a recommendation nor a reasoned decision to withhold one.

A supporting error can leave the recommendation intact. Record that distinction and deduct points under the affected criterion. Calibrate this draft on anonymized cases before using its scores for a release decision.
