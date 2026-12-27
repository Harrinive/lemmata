# Proposed instructions for the next calibration

The grades in this review use [draft 0.2](../scoring/TRANSMON_DEMO_SCORING.md) unchanged. These changes would apply prospectively. They preserve the 70 + 10 + 10 + 10 split.

## Make the scientific comparison reproducible

**Record the Hamiltonian before consulting benchmark numbers.** Write the coupling term in ordinary frequencies as $H_{\rm int}/h=G_N X(a+a^\dagger)$. Record the charge operator, offset-charge range and point of calibration. Keep 100 MHz as either $G_N$ or $G_{01}$, with $G_{01}=G_N|N_{01}(0)|$. A normalized charge operator can put the matrix element into the operator instead of the scalar. Score the product. Accept both consistent readings equally.

**Accept a self-contained Floquet answer.** For a coherent drive with a real field amplitude the charge drive in $H/h$ is $2G_N\sqrt{\bar n}X\cos(2\pi f_rt)$. With this convention dropping the factor of two changes the corresponding mean by a factor of four. Check the one-period evolution, drive normalization, branch identities and charge resolution. At 7 GHz with $G_N=100$ MHz, the example finds a three-photon gap between branches one and six. The charge-refined maxima at $\bar n=6$ and $6.5$ are 0.49536 and 0.54970 MHz. They bracket a threshold on a sampled mean grid. A quantized spectrum uses a Fock index instead. No penalty follows from using a well-supported semiclassical method within its scope.

**Name the observable.** For the worked quantized example use the full cosine Hamiltonian with $X=\hat N-n_g$, both rotating and counter-rotating terms, and dressed photon ladders assigned by overlap after applying $a^\dagger$. Search both computational branches. Refine a change in bare-state character in charge and measure the minimum splitting of the participating pair. Use the largest detected crossing gap at each photon number. Stop on the first gap at or above 0.50 MHz or the first dressing above 15%. At the scan cap, report a lower bound if every sample passes.

For the dressed state $|\psi_{j,n}\rangle$, the two deficits differ.
$$
D_{\rm level}=1-\sum_m|\langle j,m|\psi_{j,n}\rangle|^2,\qquad
D_{\rm product}=1-|\langle j,n|\psi_{j,n}\rangle|^2.
$$
The worked example takes the median of $D_{\rm level}$ over 101 uniform charges on $[0,0.5]$ for each branch and then the larger branch median. At 7.26 GHz, $G_{01}=100$ MHz, $j=1$ and $n=25$, the medians are 14.969812% and 15.004106%, respectively. A different stated metric requires its own reference. The [separate diagnostic](../reference/scripts/05_limits.py) evaluates both.

**Distinguish design tolerances from physical predictions.** A gap probes a specific resonance. Smooth dispersive mixing can trigger a dressing limit. A large static eigenstate population alone cannot predict a pulse error. A Poisson tail on an inclusive joint cutoff is a valid conservative choice when explicitly justified. It is optional. An expected dressing constraint, fixed-charge comparison or direct Floquet recommendation may use a different rule. Require the author to justify any conversion from Fock index to mean. Keep pulse dynamics and open-system performance outside the prompt.

## Decide what the evidence supports

1. Copy the actual recommendation into the grading record. Separate setting, frequency scope, charge scope, screening observable, photon variable and any performance claim.
2. For each interval in the answer, captions or active claims, recover the selected array and units. Include both endpoints and every available interior sample. Record minimum and maximum with their locations, the first failure and any scan cap. Keep gap and combined limits separate. Count out-of-range rows. A claim about all charges also needs a search for off-grid witnesses. A finite grid alone cannot establish a continuous result.
3. Give a verdict for the strongest actionable recommendation. **Supported** requires evidence for that advice as stated. **Contradicted** requires a counterexample under the same definitions. **Unresolved** applies to missing checks or an unjustified change of observable. **Omitted** applies when there is no recommendation or reasoned decision to withhold one. If narrower advice survives, record its exact scope separately. An incorrect aside does not by itself refute an operating point.
4. Keep writer omissions separate from lost evidence. Record earned points against the assessed maximum where evidence was lost. Never rescale a partial score to 100.
5. Test the grader against held-out examples. The current worked example already reveals a decisive counterexample for one historical draft. A fresh case should use a different resonance. Include a valid semiclassical-only result, a genuinely missing archive, and one answer with a valid recommendation but an erroneous secondary range.

## Keep deductions proportional

The current rubric takes seven points for a single partial grade on a 14-point row. The following proposal keeps the same row maxima. Within each cell below grant full, half or zero for the named component. Document a single principal deduction per defect. A second reduction needs independent evidence of another failure. The categorical verdict remains separate.

| Science row | Components | Total |
|---|---|---:|
| Model and conventions | Hamiltonian and units 3, normalization 2, comparison baseline 2 | 7 |
| Physical understanding | Two-level limitation 4, matched Duffing limitation 4, charge-sensitive multiphoton mechanism 6 | 14 |
| Numerical rigor | Branch identity 4, basis convergence 4, resolution near limiting samples 6 | 14 |
| Operating recommendation | Useful setting or justified refusal 4, criteria and limiting points 4, meaning of photon number 4, tradeoff 2 | 14 |
| Independent stress tests | Endpoint or local tests 4, interior and branch-change checks 4, propagation to conclusions 2 | 10 |
| Scientific honesty | Scope and uncertainty 3, separation of observables 2, consistency of corrections 2 | 7 |
| Research contribution | Additional check or physical insight beyond the required calculation 2, effect on the decision 2 | 4 |

Use the same 15 presentation rows. For a missing set of figures, assign zero to visual design. Judge presentation of patterns using the remaining medium, such as an aligned table. Reduce that row only for an independently observed difficulty in extracting the pattern. Score visual faithfulness initially from what the figure conveys about sampling, censoring and coincident curves. Assign a scientific discrepancy found later to the science row that owns it. Grade the rendered slide as well as the source graphic whenever available. A micro-slide layout fault belongs to the viewer assessment.

For the next blind comparison, save the presentation marks before exposing numerical examples. Record which documents and image sizes were available. Have the reviewer state the observable and prediction before checking the example so an alternate convention cannot be rejected through anchoring. Use the same packets with the proposed component scoring before adopting a new draft.
