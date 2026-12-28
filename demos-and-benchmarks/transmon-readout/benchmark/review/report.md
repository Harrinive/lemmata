# How well does the transmon scoring sheet work?

**Use draft 0.2 for guided review. It needs a separate check of numerical claims before it can serve as an automatic pass criterion.** The two readers agreed on the overall verdict in all three historical cases. Both missed the same three incorrect ranges in one report.

[Scoring sheet](records/TRANSMON_DEMO_SCORING.md) · [Independent critique](Independent%20review.md) · [Proposed amendments](Calibration.md) · [Scorecard](records/Scorecard.csv) · [Every deduction and its evidence](records/Row%20scores.csv)

## Historical grades

Both graders gave the following section totals. Scores are out of 70 for science and 10 each for choice of medium, language and visual design.

| Submission | Science | Medium | Language | Visual | Reviewer A | Reviewer B | Reviewers’ verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| [One frequency](evidence/b236/answer.md) | 70 | 9 | 7 | 7 | 93 | 93 | Supported at the stated point |
| [Broad survey](evidence/k557/answer.md) | 63 | 8 | 8 | 6 | 85 | 85 | Supported for the static comparison |
| [Uniform charge claim](evidence/m864/answer.md) | 26.5 | 6 | 7 | 6 | 45.5 | 45.5 | Contradicted |

**Exact agreement was 64 of 66 paired row scores (97.0%).** Both differences concerned the survey. Reviewer A assigned 1 for visual focus and 2 for faithfulness. Reviewer B assigned 2 and 1, respectively. One reader emphasized a crowded dual axis. The other emphasized a smooth curve without sample markers. The two differences canceled in the totals. All 21 science marks matched. The three total-score differences were zero. A common omission matters more here than the small observed spread.

### What the scores mean

- **One frequency** was the final answer from Trial 10, Host-A Astra A. It sets the transition coupling to 100 MHz. A charge-dependent, photon-weighted criterion supports a conservative mean of 2.5 at 7.250 GHz for unknown offset charge. The recommendation is conditional and useful even though it does not establish a band. Both reviewers accepted the alternative criterion. They wanted the charge conditions, notation and reasoning for the strict Fock cutoff closer to the recommendation. Figure captions and stable model colors would help.
- **Broad survey** was the final answer from Trial 10, Host-A repeat B. It also sets the transition coupling to 100 MHz. The reviewers accepted the main static comparison and deducted seven points for treating a Fock cutoff as a coherent mean. They also identified repeated number lists and coincident curves that conceal one criterion. I would mark the proposed *coherent drive setting* unresolved. The narrower static claim can stand independently. The recommendation verdict should say which part was judged.
- **Uniform charge claim** was the draft from Trial 11, Host-A hy C. It fixes the charge coefficient at 100 MHz and uses the unshifted charge operator. The small population bound over all charges is contradicted at 7.25 GHz near $n_g=0.17637684$ for $|0,21\rangle$. The two resonant eigenstates have roughly half their weight in transmon levels three and above. A fine basis calculation at the wrong charge cannot catch this peak. Both reviewers detected the problem. The sheet already contained this witness, so this is evidence of applying a known test. It does not measure discovery on an unseen case.

### What both readers missed

I rechecked the [survey’s saved Floquet arrays](evidence/k557/runs/stage3_frequency_landscape.h5) against its claims in the section on ruled-out regimes. All three intervals are outside the two preferred bands. The discrepancies weaken the survey’s explanation of excluded regions. They do not by themselves reject the preferred static samples.

| Frequency range (GHz) | Reported mean at the gap cutoff | Observed range | Example | Conflicting samples |
|---|---:|---:|---|---:|
| 4.00–4.75 | At most 2.5 | 0–11.5 | 11.5 at 4.00 GHz | 1/16 |
| 7.50–8.40 | 8–10 | 8–12 | 12 at 7.50 GHz | 6/37 |
| 8.60–8.80 | 1 | 1–5 | 5 at 8.80 GHz | 1/9 |

The 4.00 GHz combined limit is 3.5. Substituting this number for the gap-only result would still contradict the stated upper bound. The [sample-by-sample comparison](records/range-checks.csv) preserves both observables. The [original six grades](records/Row%20scores.csv) remain unchanged.

## Which reviewer concerns survived independent checking?

**The definition of dressing changes a decision.** With a measured transition coupling of 100 MHz at 7.26 GHz, the excited branch at photon index 25 passes a 15% test when all photon states at the original transmon level are counted. It fails when only the original product state is counted. An independent 101-charge calculation gave 14.969812% and 15.004106%. The worked example needs the first definition explicitly.

**The Poisson prescription is a choice.** The reviewer challenged a Poisson tail applied to smooth dressing. I would retain it as an optional conservative occupancy constraint. The calculation is well-defined for a specified set of passing Fock states. The sharp cutoff is a design rule. It cannot predict a sudden transition at that photon number. I would also retain the two-calibration illustration and distinguish the Floquet mean from a Fock index prominently.

**The scoring instructions need sharper boundaries.** Three 14-point rows jump by seven points on a single partial mark. The rubric is ambiguous when figures are absent and when a scientific error also affects visual faithfulness. Defining the supported scope matters when a static spectrum is sound but the proposed coherent mean remains unjustified. The [proposed addendum](Calibration.md) includes a component breakdown, examples of appropriate alternatives, a verdict rule and a checklist for extrema. Those changes have not been calibrated.

## The assembled reference

[Current reading copy (revised after grading)](../reference/Readout.html) · [Graded workspace snapshot](records/reference.zip) · [Guide](../reference/Guide.md) · [Sources](../reference/Sources.md) · [Cutoff checks](records/reference-checks.csv)

| Reviewer | Science | Medium | Language | Visual | Total | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Reviewer A | 70 | 10 | 9 | 9 | 98 | Supported |
| Reviewer B | 70 | 9 | 8 | 8 | 95 | Supported |

**The reference met the working goal on the first submitted version.**

The instrument itself defines no passing score. Before any reports arrived, I set a working goal for the reference of at least 85 from each reader, support for the recommendation from both, no unresolved material contradiction in the independent checks and functioning views. This is a local acceptance criterion. It does not change the meaning of a historical score.

The assembled answer uses the same 100 MHz ambiguity as the seed. It recommends starting at 7.26 GHz with a coherent mean of nine photons. If the transition coupling is known to be 100 MHz, twelve photons also meet the chosen tests. The evidence covers nine frequencies from 7.24 to 7.32 GHz, both endpoints included. The highest passing Fock index common to them is 20 for the charge coefficient calibration and 24 for the transition calibration. These are conditional static results. The photon tail budget is an engineering choice and cannot establish a transition rate or a guaranteed readout fidelity.

The workspace combines historical arrays from Trials 9 and 11 with fresh diagonalizations, an independent Floquet propagator, an oscillator control, two charge-refined narrow crossings and independent tests on both sides of the cutoff for each of the 18 frequency and coupling pairs. The smallest passing gap margin was about 2.4 kHz. The independent local crossing solver was seeded near the historical candidate pairs. It checks each candidate’s location, gap and identity. It does not repeat the entire crossing discovery survey.

**Remaining presentation issues.** The graders agreed on 19 of 22 reference marks. Both wanted the screening definitions before the main cutoff figure and more self-contained captions. In particular, the comparison figure should identify the two coupling calibrations and say what is averaged over charge. Reviewer B also wanted an explicit link between detuning and smooth dressing at the low-frequency end, the charge calibration and sign convention repeated where they change interpretation, and more consistent markers. The assembled submission is preserved as graded. These are proposed editorial improvements.

The mean of the two scores is 96.5. The three-point difference arises entirely in presentation. This benchmark illustrates achievable quality under the rubric. It should not become an answer-matching test or the only permitted photon budget.

**Workbench checks.** The [Knowledge Map](evidence/views/spectrum.png) contains 18 claims, 26 edges and three sections, with six connected core claims, one explicitly refuted hypothesis and no graph warnings. The [Compute Matrix](evidence/views/compute.png) has seven studies, eight successful runs and seven original single-panel figures. I opened a claim and its [notes](evidence/views/expanded.png), compared the [matched runs](evidence/views/runpair.png), and inspected [the complex phase](evidence/views/phase.png). The original check classified the photon tail at the cutoff as a coordinate. The portability check uses the HDF5 dimension scales and verifies all 79 result arrays against 27 coordinate datasets. The displayed slice data agree with the original arrays, including magnitude, phase, real and imaginary components of the one-period propagator. The [original](records/checks.json) and [extracted copy](records/portable.json) agree with each other and retain the earlier classification. The overview fits the entire graph at small scale. Focusing a section gives readable slides.

Both readers scored the frozen answer, source figures, claims, code and numerical data. The human-facing offline reader, navigation guide and portable packaging were added separately. The readers did not grade those conveniences or the native interface.


## Independence and limits

The sheet was frozen before scoring. A separate reviewer examined the instrument without prior grades, solution identities or author notes. Two independent Neon extra-high sessions assessed each submission, one on each of two machines. Each session received only its own anonymized packet. Both machines received the same files for a given case. The readers had no access to each other’s assessments or the original audits. They knew the rubric and its numerical examples.

The order of source-image reads matched every historical gallery before the answer was opened. The numerical section was opened later. The two sets of 18 image reads were of original figures. A separate slide-size capture of the historical workbench was unavailable. Presentation marks were requested before opening the numerical guide, but only the final response was recorded. A two-stage form would make that ordering enforceable.

The three historical examples were chosen to test different failure modes and both coupling conventions. Only one was a draft. All reviewers used the same model family. Exact row agreement in this small, deliberately varied sample does not estimate accuracy on future submissions. The reference draws on the worked example itself. Its review tests whether a good submission can meet the sheet, with considerable overlap between the answer and the key.

### Original reviewer decisions

| Case | Reviewer A | Reviewer B |
|---|---|---|
| Single frequency | [Decision](evidence/reviewer-a/b236/report.json) | [Decision](evidence/reviewer-b/b236/report.json) |
| Survey | [Decision](evidence/reviewer-a/k557/report.json) | [Decision](evidence/reviewer-b/k557/report.json) |
| Uniform charge | [Decision](evidence/reviewer-a/m864/report.json) | [Decision](evidence/reviewer-b/m864/report.json) |
| Reference | [Decision](evidence/reviewer-a/d945/report.json) | [Decision](evidence/reviewer-b/d945/report.json) |
