# Numerical key for draft 0.3

Match each example to the submission's model and observable before comparing values.

## Calibrate the coupling against the submitted model

The seed question leaves open whether the quoted coupling includes the charge matrix element. The Hamiltonian uses the charge coefficient $g_N$. The two-level estimate of the critical photon number uses the transition coupling $g_{01}$.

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

Award full credit for either consistent choice. One calculation suffices. If both are presented, check each independently to the reported precision. A labelled naive estimate may accompany the corrected value.

If the prose is ambiguous, inspect the operator normalization. An identifiable, consistent calculation can lose language points while retaining scientific credit. If the calculation also leaves the choice open, mark the comparison unresolved. Check for unexplained changes in conventions between models.

For a semiclassical model with a coherent field rotating at drive frequency $f_d$, a real field amplitude $\sqrt{\bar n}$ gives the charge drive $H_{\mathrm{drive}}/\hbar=2g_N\sqrt{\bar n}\,\hat X\cos(2\pi f_d t)$, up to the field phase. Check the mapping between the drive amplitude and $\bar n$, the branch assignment, and convergence of the method. A self-contained Floquet analysis can support a recommendation in its own variables and scope.

## A literature example of a spectral ionization proxy

Dumas et al. follow dressed eigenstates along branches built by adding one resonator photon at a time. Start at the state connected to a bare computational state with an empty resonator. Apply the creation operator $a^\dagger$ to the previous state and choose the unassigned dressed eigenstate with the largest squared overlap. In a dressed eigenstate $|\psi\rangle$, define the mean resonator occupation $N_r$ and mean transmon excitation $N_t$ by
$$
N_r=\langle\psi|a^\dagger a|\psi\rangle,\qquad
N_t=\sum_{k,m}k|\langle k,m|\psi\rangle|^2.
$$
Here $k$ is the bare transmon level index and $m$ is the resonator Fock index.

At each fixed offset charge, find the minimum $N_r$ where $N_t\geq 2$ on the ground-state branch, and the minimum $N_r$ where $N_t\geq 3$ on the excited-state branch. Then summarize the distribution of those threshold photon numbers over offset charge using the stated sampling and statistic. Finding the threshold at each charge retains abrupt branch changes that averaging $N_t$ first can obscure. The paper uses these thresholds to distinguish sharp resonant excitation from gradual dressing. This is one optional spectral diagnostic. [Dumas et al., arXiv:2402.06615v2, Sections II.B and II.F](https://arxiv.org/html/2402.06615v2#S2.SS6).

## Historical worked example from draft 0.2

The 0.2 comparison uses two investigator-chosen screening criteria. It sets an avoided-crossing gap below 0.50 MHz and a median transmon-level dressing deficit at or below 15% for each computational branch. Attribute these design tolerances to the benchmark investigators. Sank et al. reported transitions in a driven measurement, which probe how the state changes as the field is applied. [Sank et al., arXiv:1606.05721](https://arxiv.org/abs/1606.05721).

For a dressed eigenstate $|\psi_{j,n}\rangle$ associated with computational level $j$ and photon index $n$, the transmon-level dressing deficit is
$$
D_j(n,n_g)=1-\sum_m|\langle j,m|\psi_{j,n}\rangle|^2 .
$$
Summing over all resonator Fock states $m$ gives the transmon-level deficit. Restricting the sum to $m=n$ gives the product-state deficit. To apply the gap criterion, locate the minimum energy splitting of each detected avoided crossing. Use the largest gap across both computational branches and the searched charges.

![At the two lowest frequencies, dressing sets a lower cutoff than the gap. The criteria agree at the next five frequencies. The gap sets the lower cutoff at the final two.](calculation.png)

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

**Reproducing the comparison.** Use the common frequency grid $f_r=(7.24+0.01k)\,\mathrm{GHz}$ for $k=0,\ldots,8$. The calculation uses $\hat X=\hat N-n_g$ with rotating and counter-rotating terms, assigns dressed branches by overlap after applying $a^\dagger$, and refines crossings in offset charge. Each dressing median uses 101 uniformly spaced samples of $0\le n_g\le0.5$.

## Stress tests depend on the claim

At $f_r=7.25\,\mathrm{GHz}$, both calibrations admit narrow avoided crossings with about half the static population in transmon levels 3 and above.

| Fixed coupling | Initial state | Charge operator | Refined $n_g$ | Gap in MHz | Evidence |
|---|---|---|---:|---:|---|
| Charge coefficient | $\lvert0,21\rangle$ | $\hat N$ | 0.17637684 | 0.463135 | Draft 0.2 calibration |
| Charge coefficient | $\lvert0,21\rangle$ | $\hat N-n_g$ | 0.17659432 | 0.463135 | Draft 0.2 calibration |
| Transition coupling | $\lvert1,15\rangle$ | $\hat N-n_g$ | 0.41628296 | 0.14354 | Draft 0.2 calibration |

The examples can refute small uniform population bounds that include these points. A large population at a narrow crossing is compatible with small median dressing. Refine the crossing locally before comparing populations.

When checking a claimed range, select the submitted coordinates using the same model, observable, statistic, and units. Include both endpoints and all supplied interior samples. Record extrema and their locations, the first failure, and any scan cap. Recompute any conversion to a mean and downstream estimates. An all-pass scan gives a lower bound on the cutoff within the sampled domain. For a guarantee over a continuous charge or frequency range, seek off-grid witnesses and check the justification for extending sampled results.
