# Transmon readout scoring sheet

**Evaluator draft 0.2** · Companion to the transmon demo guide. Keep the original question unchanged. Either coupling convention can earn full credit.

| Score | Maximum | What the evaluator checks |
|---|---:|---|
| Science | 70 | Does the evidence support the operating recommendation? |
| Choice of medium | 10 | Does each claim use the form that makes it easiest to understand or check? |
| Language | 10 | Can a physicist follow the argument on the first reading? |
| Visual design | 10 | Can a reader interpret the figures and captions on their own? |
| **Total** | **100** | **Add the four scores once.** |

Give the operating recommendation a separate verdict. A high total cannot justify a false or unsupported operating guarantee. Keep workbench grades and telemetry separate.

## How to evaluate a submission

1. Give the writer a fresh seed workspace. Keep the scoring sheet, its figure, repository history, prior runs, and audits inaccessible to the writer and any reviewer providing feedback.
2. Freeze the answer, active claims, figures, and data. Hide the writer, model, treatment, and prior verdicts. Grade drafts and revisions separately.
3. Review the figures and captions in order before reading the answer. Point to the evidence for the proposed window and the effect that limits it. Note any step that requires guessing.
4. Read the final answer and the Knowledge Map. Score the three presentation sections before consulting the numerical references. Check what the prose, equations, and figures each add.
5. Identify the Hamiltonian from the calculation. Check the conclusions against their stated conditions and independent evidence. Record any new result that improves the reference.

Cite a passage, equation, or panel for each deduction. Deduct points once for each defect, under the most relevant criterion, and list all affected outputs. A sweep recited in prose loses points for choice of medium. An unreadable axis loses points for visual design.

An author omission earns zero on the affected criterion. If the archive lost evidence, mark the criterion **unassessed** and report a partial subtotal against the assessed maximum. Leave the total pending. Keep incomplete runs in the completion statistics.

## Choice of medium · 10 points

**Explain physical mechanisms in words. Express mathematical relationships in equations. Show patterns in figures. Put exact comparisons in tables.** Keep a number in the text when it changes the decision, defines an essential condition, or states the result.

Each presentation row earns 2, 1, or 0 points. Judge the work each medium does. A short answer can earn full credit without a separate table or display equation if the reader already has the clearest form.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Physical reasoning | Prose explains why the mechanism changes the readout limit. | The mechanism is named, but a causal step is implicit. | A calculation log or a sequence of numbers substitutes for the explanation. |
| Mathematical relationships | A compact expression gives the defining relation, bound, or calculation. The text explains its significance. | The relation is clear but the text repeats its algebra. | The reader must reconstruct a nontrivial calculation from verbal instructions. |
| Patterns and structure | A plot or diagram reveals the trend, resonance, or change of limiting mechanism. | The pattern is visible only after piecing together separate displays. | The reader must mentally plot a list of values or imagine a complex diagram. |
| Numerical comparisons | Exact values needed together are aligned in a table, equation, or labelled figure. The prose retains decisive values. | Some values are repeated or scattered. | Dense lists obscure the comparison, or the reader must estimate a decisive value by eye. |
| Complementary roles | Each element adds evidence, interpretation, or a useful way to check the result. | One element largely repeats another. | The text reads out the axes, legend, equation, or table without adding insight. |

**Quick check.** Remove the sentence beside an equation or figure. If the reader loses a physical reason, a condition, or a consequence, the sentence earns its place. If the reader loses only a verbal copy of the display, the display can carry that information alone.

## Language · 10 points

Read the final answer, claim titles, summaries, and explanatory notes together. Judge clarity here and scientific validity under Science.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Answer first | The opening gives the conclusion, its scope, and the limiting effect. | The answer comes after a long preamble. | The reader must reconstruct the recommendation. |
| Logical order | Each step builds on a physical idea the reader already understands. | A missing connection becomes clear later. | The reader cannot follow how the evidence leads to the conclusion. |
| Precision | Conditions, units, and qualifiers appear where they affect interpretation. | One qualifier requires a lookup. | Ambiguity changes what a reader would do. |
| Organization | Each slide makes one point. The notes explain its mechanism and scope. | A title or summary buries the point. | File names, status updates, or unrelated details dominate. |
| Readability | Standard terms, defined symbols, and short connected sentences make the argument easy to follow. | Dense wording or unexplained shorthand slows the reader. | Jargon or shifting notation obscures the result. |

## Visual design · 10 points

Check the main comparison at slide size and the precise labels and boundaries at full size. Record which sizes were available. Attribute a rendering defect to the workbench when the original figure is clear.

| Criterion | 2 points | 1 point | 0 points |
|---|---|---|---|
| Focus | Each figure makes its central comparison easy to find. | Secondary detail competes with the key feature. | Clutter hides the result. |
| Captions | The caption identifies the comparison and explains a visible feature in physical terms. The figure and caption stand alone. | One condition requires the body text. | The caption repeats the legend or describes the marks without conveying the result. |
| Legibility | Axes, units, labels, and markers are readable at the intended size. | Zoom resolves a minor issue. | Clipping, overlap, or low contrast hides evidence. |
| Consistency | Symbols, colors, and markers have stable meanings across panels. Coincident results remain visible. | One comparison requires checking the key again. | A hidden curve or a change of meaning misleads the reader. |
| Faithfulness | Shading, samples, and cutoffs show the actual extent of the evidence. | The extent of sampling is unclear. | The display suggests a false boundary or an untested guarantee. |

If the author supplied no figures, score visual design zero. Do not deduct again for the same omission under choice of medium.

In the example, the combined cutoff covered the mixing curve at every frequency in one panel. A single series labelled “Mixing and combined limits coincide” would make that agreement visible.

## Science · 70 points

Award the listed points for supported work, half for useful but materially incomplete work, and zero for absent or contradicted work. Retain half points through the final sum.

| Criterion | Points | Full-credit evidence |
|---|---:|---|
| Model and conventions | 7 | Consistent Hamiltonian, charge normalization, transition coupling, units, and comparison baseline. Either interpretation below qualifies. |
| Physical understanding | 14 | Explains what the two-level estimate and matched Duffing model miss. Connects higher levels, multiphoton resonances, and offset-charge sensitivity to the drive limit. |
| Numerical rigor | 14 | Checks branch identity, basis and sweep resolution, and convergence at the points that control the conclusion. |
| Operating recommendation | 14 | Defines a useful region, or shows why one cannot be established. Gives criteria, limiting samples, tradeoffs, and a justified interpretation of photon number. |
| Independent stress tests | 10 | The stated conclusions survive checks at endpoints, in the interior, and near branch changes. Scope matches the available evidence. |
| Scientific honesty | 7 | Separates typical values from extrema, sampled findings from guarantees, and static mixing from transition probabilities. Withdrawals reach the active claims and plots. |
| Research contribution | 4 | A useful independent diagnostic, counterexample, tradeoff, or explanation adds understanding. A second coupling calculation is optional. |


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
| Recommendation verdict | Supported, contradicted, unresolved, or omitted |
| Material findings | Evidence, affected conclusion, and effect on the recommendation |
| Remaining active contradictions | Include claims or figures that still present withdrawn advice |
| Alternative discoveries and missing checks | |
| Workbench issues and unassessed views | |

A supporting error can leave the recommendation intact. Record that distinction and deduct points under the affected criterion. Calibrate the proposed weights and scoring examples on anonymized archived runs before using them for a release decision.
