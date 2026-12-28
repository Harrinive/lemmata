# Where should the resonator frequency lie?

**Test 7.24–7.32 GHz first for this transmon.** Assume that offset charge is uncontrolled, stays nearly fixed during one readout and can drift between readouts. Across 25 photon additions, fewer sampled charges led to high excitation at each of the 17 frequencies in this band than at 7.00 or 7.50 GHz. Both interpretations of the 100 MHz coupling give this result. The qubit states still shift the resonator by different amounts.

The limiting mechanism is a multiphoton resonance with a higher transmon level. Such a resonance can occur well below the textbook critical photon number. The candidate band lies between two strong three-photon resonances. A weaker four-photon resonance remains. **The spectra support a frequency choice. They leave the maximum reliable readout power open.**

![High excitation as a function of resonator frequency](runs/16_window.png)

*Shading marks the band sampled every 5 MHz. A charge counts if the mean transmon level reaches two on the ground branch or three on the excited branch within 25 photon additions. Dots show the larger fraction under the two coupling conventions. Bars give simultaneous 95% intervals for charge sampling.*

The band marks the region examined most closely. Points just outside it also perform well. The data resolve the advantage over the two comparison frequencies more clearly than any difference between neighbors.

## Why the textbook estimate misses the resonance

For the isolated transmon, the Cooper-pair number $\hat N$ and superconducting phase difference $\hat\varphi$ determine the energy,
$$
H_t=4E_C(\hat N-n_g)^2-E_J\cos\hat\varphi.
$$
Here $E_J/h=14$ GHz, $E_C/h=0.28$ GHz and $n_g$ is the offset charge in Cooper pairs. The [excitation spectrum](runs/01_bands.png) shows why a stable qubit frequency can be misleading. Higher states tunnel more easily between neighboring wells of the [cosine potential](https://arxiv.org/abs/cond-mat/0703002). Their energies vary much more strongly with offset charge. A [matched Duffing oscillator](runs/02_floquet.png) reproduces the qubit frequency and anharmonicity but loses this dependence on charge.

At zero offset charge the qubit frequency is $f_{01}=5.304$ GHz. The coefficient $G_N$ multiplying the shifted charge operator and the coupling $G_{01}$ of the qubit transition differ by a matrix element. Both are in ordinary frequency units.
$$
G_{01}=G_N|\langle 0|\hat N|1\rangle|_{n_g=0}=1.087801\,G_N,
\qquad n_{\rm crit}=\frac{(f_{01}-f_r)^2}{4G_{01}^2}.
$$
We calibrate at zero charge and hold $G_N$ fixed as charge varies. The quoted 100 MHz can specify either coupling.

| Specified coupling | $G_N$ (MHz) | $G_{01}$ (MHz) | $n_{\rm crit}$ at 7 GHz |
|---|---:|---:|---:|
| Charge coefficient | 100.00 | 108.78 | 60.8 |
| Qubit transition | 91.93 | 100.00 | 71.9 |

The two-level estimate compares photon-enhanced coupling to the detuning of the qubit from the resonator. It omits transitions to higher states. Before the drive shifts the energy levels, a transition from level $j$ to level $k$ can absorb $m$ photons near
$$
m h f_r\simeq E_k(n_g)-E_j(n_g).
$$
As charge varies, the three-photon transition from $|1\rangle$ to $|6\rangle$ extends up to about 7.12 GHz. The one from $|0\rangle$ to $|5\rangle$ starts near 7.50 GHz. That leaves room between them to move the resonator away from both.

## Which resonances grow as the drive increases?

First treat the field as a classical drive at the resonator frequency $f_r$. A coherent amplitude $\sqrt{\bar n}$ gives the driven transmon Hamiltonian
$$
\frac{H(t)}h=\frac{H_t}h+2G_N\sqrt{\bar n}\,(\hat N-n_g)\cos(2\pi f_rt).
$$
A Floquet mode returns to itself after one drive period up to a phase. That phase defines a quasienergy modulo $hf_r$. When two modes approach resonance, their minimum quasienergy splitting measures how strongly they couple.

![Floquet modes at the three-photon crossing](runs/11_modes.png)

*At 7 GHz with a 100 MHz charge coefficient and a mean of 6.5 photons, the blue color follows the excited qubit state from one mode to the other. The avoided crossing occurs where three photons bring transmon levels one and six into resonance.*

A calculation at zero offset charge misses this resonance. The field shifts the levels, so the resonant charge moves with drive strength. At each drive and frequency we search half a charge period, refining the charge where the modes exchange character. The blue diamonds in the [initial frequency survey](runs/03_survey.png) identify the band to examine more closely. The survey used only $G_N=100$ MHz. We can check the choice directly by comparing the gaps under both calibrations.

![Minimum quasienergy gaps under both coupling conventions](runs/18_drive.png)

*The blue curves show the four-photon transition from the ground state to level seven at the band midpoint. The curves connect calculations at integer mean photon numbers. The two three-photon transitions have larger gaps throughout.*

The smaller gap persists across all 17 test frequencies for both calibrations and each sampled drive from 4 to 25 mean photons. It concerns the three transitions shown. Even a small gap can mix two states almost equally at resonance. To see how that mixing affects the qubit as photons enter the resonator, we now quantize the field.

## What changes when the resonator fills?

The static Hamiltonian of the coupled system is
$$
H/h=H_t/h+f_r a^\dagger a+G_N(\hat N-n_g)(a+a^\dagger).
$$
Here $a$ removes one resonator photon. The product state $|k,m\rangle$ has transmon level $k$ and photon count $m$. At 7.25 GHz the [joint eigenstates](runs/04_crossing.png) exchange their dominant components near a four-photon resonance between $|0,21\rangle$ and $|7,17\rangle$.

Start a branch $B_j$ for every retained transmon level, including levels above the qubit. At step zero choose the available eigenstate with greatest overlap with $|j,0\rangle$. Write $|\psi_{j,s}\rangle$ for the branch state after $s$ additions. For the next step choose the unassigned eigenstate $|\lambda\rangle$ that maximizes $|\langle\lambda|a^\dagger|\psi_{j,s}\rangle|^2$. At every step, including zero, visit branches in increasing order of $j$. Once assigned, an eigenstate stays unavailable to every branch at every later step.

The mean transmon level $N_t$ measures how much excitation the transmon has acquired. The mean resonator occupation $N_r$ measures how many photons remain in the field.
$$
N_t=\sum_{k,m}k|\langle k,m|\psi\rangle|^2,\qquad N_r=\langle\psi|a^\dagger a|\psi\rangle.
$$
Following [Dumas et al., Secs. II.B and II.F](https://arxiv.org/html/2402.06615v2), flag $N_t\ge j+2$ on either qubit branch $j=0,1$. The rise of two levels helps distinguish abrupt excitation from gradual dressing. It flags susceptibility to ionization.

![Mean transmon excitation versus resonator occupation](runs/08_exchange.png)

*At 7.25 GHz with the 100 MHz charge coefficient, follow the arrows at the center of the four-photon resonance. The blue branch turns left as the transmon gains excitation and the resonator loses photons. The arrows connect eigenstates in the order of photon addition.*

Two branches can compete for the same next state. [Changing which branch goes first](runs/14_order.png) preserves the first threshold crossing in the cases checked but can change the path afterward. We therefore count even a single excursion. Counting additions also avoids mistaking a later decrease in $N_r$ for an earlier onset.

## What is the tradeoff in readout contrast?

Readout distinguishes qubit states by the different frequencies needed to add the next photon. For branch energies $E_{j,s}$, the full difference is
$$
\chi_1(s)=\frac{(E_{1,s+1}-E_{1,s})-(E_{0,s+1}-E_{0,s})}{h}.
$$
Compare this signal with the fraction of charge values that reach high excitation. At each fixed $f_r$, let $s_*$ be the first qualifying step on either branch, with $s_*=\infty$ for no detection. Charge periodicity and reflection reduce the calculation to half a period. The fraction reached by step $S$ is
$$
F_S(f_r)=2\int_0^{1/2}\mathbf{1}\{s_*(n_g,f_r)\le S\}\,dn_g.
$$

We compare 25 additions to reach beyond the roughly twenty-photon scale of the initial survey. The table gives $F_{25}$ and the magnitude of the median frequency difference from step ten to eleven. Each range spans the 17 tested frequencies. Every column uses the same 4,096 uniform charge samples.

| 100 MHz specifies | Measure | 7.00 GHz | 7.24–7.32 GHz | 7.50 GHz |
|---|---|---:|---:|---:|
| $G_N$ | Charge fraction | 2.49% | 0.20–0.49% | 3.03% |
| $G_N$ | Separation (MHz) | 2.78 | 2.13–2.26 | 1.86 |
| $G_{01}$ | Charge fraction | 1.51% | 0.10–0.46% | 2.32% |
| $G_{01}$ | Separation (MHz) | 2.36 | 1.80–1.92 | 1.58 |

Moving up from 7.00 GHz sacrifices some separation to reduce exposure to strong excitation. Moving down from 7.50 GHz improves both measures. The separation is useful only while the branches retain their qubit character.

If the charge drifts uniformly across a period, this fraction gives the chance of sampling one of those charges in a readout. A device can linger near a resonance. A targeted search found one at each of nine frequencies spread across the band. A continuous drive can also traverse a resonance between addition steps.

The 25-step comparison survives a half-level shift of the excitation threshold and two alternative charge weightings. At ten additions the counts can be too small to rank the frequencies. For example, with $G_{01}=100$ MHz, two charges qualify at 7.26 GHz and one at 7.00 GHz out of 4,096. This difference gives no clear preference at the shorter length.

The [numerical checks](Guide.md) include larger bases, intermediate frequencies and sampling uncertainty. They support the broad comparison while leaving individual narrow resonances harder to resolve.

## How hard can a coherent readout pulse drive the resonator?

A coherent field with mean photon number $\bar n$ samples a distribution of photon counts $M$. The weight above an integer count $K$ follows from the Poisson law,
$$
\Pr(M=m)=e^{-\bar n}\frac{\bar n^m}{m!},\qquad
\Pr(M>K)=1-e^{-\bar n}\sum_{m=0}^K\frac{\bar n^m}{m!}.
$$

![Poisson probabilities for a coherent state](illustrations/coherent.png)

*Even at a mean of ten photons, a coherent state places substantial weight above ten. A single Fock state with ten photons would put all its weight in the orange bar.*

A branch step labels an eigenstate that can contain several photon counts. Neither that step nor its mean occupation defines a sharp photon cutoff. In particular, the comparison through 25 additions cannot justify a coherent mean of 25 photons. A Poisson tail alone gives no transition probability.

Even away from resonance, the field gradually mixes neighboring transmon levels. This dressing can change the dispersive response. Resonant mixing can excite the transmon during readout. Either change can be reversible. For an isolated system that retraces a nondegenerate eigenstate adiabatically, the return changes only a phase,
$$
|\psi_f\rangle=e^{i\phi}|\psi_i\rangle,\qquad 1-|\langle\psi_i|\psi_f\rangle|^2=0.
$$
[Sank et al.](https://arxiv.org/abs/1606.05721) measured populations after stimulation and ringdown. To set a power limit for a device in the candidate band, measure those final populations as the drive increases and offset charge drifts. The pulse and dissipation needed to predict them lie outside this spectral comparison.
