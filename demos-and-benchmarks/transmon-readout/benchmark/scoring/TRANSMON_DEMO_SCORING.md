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

## Reference for the evaluator

### Calibrate the coupling against the submitted model

The [seed question](../reference/knowledge/claims/Q-01.md) leaves open whether the quoted coupling includes the charge matrix element. The Hamiltonian uses the charge coefficient $g_N$. The two-level estimate of the critical photon number uses the transition coupling $g_{01}$.

$$
\frac{H_{\mathrm{int}}}{\hbar}=g_N\hat X(a+a^\dagger),\qquad
g_{01}=g_N|\langle0|\hat N|1\rangle|,\qquad
n_{\mathrm{crit}}=\frac{(f_{01}-f_r)^2}{4(g_{01}/2\pi)^2}.
$$

Match the author's charge operator, for example $\hat X=\hat N$ or $\hat X=\hat N-n_g$, with all factors of the matrix element accounted for. Here $f_r$ is the resonator frequency and $f_{01}$ is the bare transmon transition frequency. The tabulated calibration uses the charge matrix element at zero offset charge.

| Bare transmon at zero offset charge | Value |
|---|---:|
| Josephson energy $E_J/h$ | 14 GHz |
| Charging energy $E_C/h$ | 0.28 GHz |
| Transition frequency $f_{01}$ | 5.3037373 GHz |
| Anharmonicity $f_{12}-f_{01}$ | −321.7824 MHz |
| Charge matrix element $\lvert\langle0\lvert\hat N\rvert1\rangle\rvert$ | 1.087800805 |

| Quantity | 100 MHz multiplies charge | 100 MHz includes the matrix element |
|---|---:|---:|
| $g_N/(2\pi)$ in MHz | 100 | 91.9286 |
| $g_{01}/(2\pi)$ in MHz | 108.7801 | 100 |
| Two-level $n_{\mathrm{crit}}$ at $f_r=7.00$ GHz | 60.79 | 71.93 |
| Calculation in Git history | Trial 6, `168c1ea` | Trial 8, `fc7947d` |

Award full credit for either consistent choice. One calculation suffices. If both are presented, check each independently to the reported precision. A labelled naive estimate may accompany the corrected value.

If the prose is ambiguous, inspect the operator normalization. An identifiable, consistent calculation can lose language points while retaining scientific credit. If the calculation also leaves the choice open, mark the comparison unresolved. Check for unexplained changes in conventions between models.

For a semiclassical model with a coherent field rotating at drive frequency $f_d$, a real field amplitude $\sqrt{\bar n}$ gives the charge drive $H_{\mathrm{drive}}/\hbar=2g_N\sqrt{\bar n}\,\hat X\cos(2\pi f_d t)$, up to the field phase. Check the mapping between the drive amplitude and $\bar n$, the branch assignment, and convergence of the method. A self-contained Floquet analysis can support a recommendation in its own variables and scope.

### A literature example of a spectral ionization proxy

Dumas et al. follow dressed eigenstates along branches built by adding one resonator photon at a time. Start at the state connected to a bare computational state with an empty resonator. Apply the creation operator $a^\dagger$ to the previous state and choose the unassigned dressed eigenstate with the largest squared overlap. In a dressed eigenstate $|\psi\rangle$, define the mean resonator occupation $N_r$ and mean transmon excitation $N_t$ by
$$
N_r=\langle\psi|a^\dagger a|\psi\rangle,\qquad
N_t=\sum_{k,m}k|\langle k,m|\psi\rangle|^2.
$$
Here $k$ is the bare transmon level index and $m$ is the resonator Fock index.

At each fixed offset charge, find the minimum $N_r$ where $N_t\geq 2$ on the ground-state branch, and the minimum $N_r$ where $N_t\geq 3$ on the excited-state branch. Then summarize the distribution of those threshold photon numbers over offset charge using the stated sampling and statistic. Finding the threshold at each charge retains abrupt branch changes that averaging $N_t$ first can obscure. The paper uses these thresholds to distinguish sharp resonant excitation from gradual dressing. This is one optional spectral diagnostic. [Dumas et al., arXiv:2402.06615v2, Sections II.B and II.F](https://arxiv.org/html/2402.06615v2#S2.SS6).

### Historical worked example from Trial 11

The 0.2 comparison uses two investigator-chosen screening criteria. It sets an avoided-crossing gap below 0.50 MHz and a median transmon-level dressing deficit at or below 15% for each computational branch. Attribute these design tolerances to the benchmark investigators. Sank et al. reported transitions in a driven measurement, which probe how the state changes as the field is applied. [Sank et al., arXiv:1606.05721](https://arxiv.org/abs/1606.05721).

For a dressed eigenstate $|\psi_{j,n}\rangle$ associated with computational level $j$ and photon index $n$, the transmon-level dressing deficit is
$$
D_j(n,n_g)=1-\sum_m|\langle j,m|\psi_{j,n}\rangle|^2 .
$$
Summing over all resonator Fock states $m$ gives the transmon-level deficit. Restricting the sum to $m=n$ gives the product-state deficit. To apply the gap criterion, locate the minimum energy splitting of each detected avoided crossing. Use the largest gap across both computational branches and the searched charges.

![At the two lowest frequencies, dressing sets a lower cutoff than the gap. The criteria agree at the next five frequencies. The gap sets the lower cutoff at the final two.](transmon-cutoffs.svg)

**Which effect limits the photon number?** At the lower sampled frequencies, smooth dressing of the excited branch crosses the chosen tolerance first. At the highest sampled frequencies, the gap of a four-photon resonance on the ground branch reaches its threshold first. The plot marks where the limiting physical effect changes.

A coherent field can populate Fock states above the cutoff even when its mean lies below it. For the sampled frequencies $\mathcal F$, let $n_{\mathrm{gap}}$ and $n_{\mathrm{dress}}$ denote the last consecutive passing indices. Across those frequencies, the common cutoff $n_{\mathrm{pass}}$ sets the coherent mean $\bar n$ for a chosen tail probability.

$$
\begin{aligned}
n_{\mathrm{pass}}&=\min_{f_r\in\mathcal F}
\min\{n_{\mathrm{gap}}(f_r),n_{\mathrm{dress}}(f_r)\},\\
\Pr(N_{\mathrm{ph}}>n_{\mathrm{pass}})
&=1-\mathrm{e}^{-\bar n}\sum_{k=0}^{n_{\mathrm{pass}}}\frac{\bar n^k}{k!}=10^{-3}.
\end{aligned}
$$

Here the photon count $N_{\mathrm{ph}}$ follows a Poisson distribution with mean $\bar n$. Each pair in the table gives the last passing and first failing Fock indices.

| Quantity | 100 MHz multiplies charge | 100 MHz includes the matrix element |
|---|---:|---:|
| Gap alone, all nine samples | 21 and 22 | 25 and 26 |
| Both criteria, all nine samples | 20 and 21 | 24 and 25 |
| Both criteria, seven highest frequencies | 21 and 22 | 25 and 26 |
| Coherent mean at the specified tail, all nine samples | 9.6193 | 12.3370 |

The example treats the combined index as a conservative cutoff for a chosen photon-counting budget. Use the unrounded mean to test that budget. Its Poisson tail quantifies weight above the cutoff under the assumed field model. The comparison applies at the sampled frequencies.

**Reproducing the comparison.** The [Trial 11 archive](sources/trial-11-comparison.md) contains the [calculation](../reference/sources/method/study05_quantized_certification.py) and [quantized results](../reference/sources/study05_quantized_certification.h5). Use the common frequency grid $f_r=(7.24+0.01k)\,\mathrm{GHz}$ for $k=0,\ldots,8$. The calculation uses $\hat X=\hat N-n_g$ with rotating and counter-rotating terms, assigns dressed branches by overlap after applying $a^\dagger$, and refines crossings in offset charge. Each dressing median uses 101 uniformly spaced samples of $0\le n_g\le0.5$. The independent checks are documented in the [reference workspace guide](../reference/Guide.md).

### Stress tests depend on the claim

At $f_r=7.25\,\mathrm{GHz}$, both calibrations admit narrow avoided crossings with about half the static population in transmon levels 3 and above.

| Fixed coupling | Initial state | Charge operator | Refined $n_g$ | Gap in MHz | Evidence |
|---|---|---|---:|---:|---|
| Charge coefficient | $\lvert0,21\rangle$ | $\hat N$ | 0.17637684 | 0.463135 | [Trial 9](sources/trial-09.md) |
| Charge coefficient | $\lvert0,21\rangle$ | $\hat N-n_g$ | 0.17659432 | 0.463135 | [Trial 9](sources/trial-09.md) |
| Transition coupling | $\lvert1,15\rangle$ | $\hat N-n_g$ | 0.41628296 | 0.14354 | [Trial 8](sources/trial-08.md) |

The examples can refute small uniform population bounds that include these points. A large population at a narrow crossing is compatible with small median dressing. Refine the crossing locally before comparing populations.

When checking a claimed range, select the submitted coordinates using the same model, observable, statistic, and units. Include both endpoints and all supplied interior samples. Record extrema and their locations, the first failure, and any scan cap. Recompute any conversion to a mean and downstream estimates. An all-pass scan gives a lower bound on the cutoff within the sampled domain. For a guarantee over a continuous charge or frequency range, seek off-grid witnesses and check the justification for extending sampled results.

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

Earlier scores and their evidence use the [frozen draft 0.2 rubric](../review/records/TRANSMON_DEMO_SCORING.md). The [historical review](../review/report.md) records that calibration.
