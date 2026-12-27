# Where to start high-power transmon readout

**Start at 7.26 GHz with a coherent mean of nine photons.** If 100 MHz is the measured qubit transition coupling, twelve photons also meet the chosen criteria. These starting points apply to nine tested frequencies from 7.24 to 7.32 GHz in 10 MHz steps. State dressing limits the low end. A four-photon resonance limits the high end.

A two-level estimate misses the main hazard. Excited transmon levels extend across neighboring wells of the cosine potential. Offset charge can move these levels through a multiphoton resonance while the qubit line barely shifts. A matched Duffing oscillator reproduces the low transition frequencies but lacks these charge bands.

## Which coupling is 100 MHz?

Write $G_N=g_N/(2\pi)$ and $G_{01}=g_{01}/(2\pi)$ in ordinary frequency units. For the Cooper-pair number $\hat N$, phase difference $\hat\varphi$ and resonator annihilation operator $a$, use
$$
\frac{H}{h}=\frac{4E_C}{h}(\hat N-n_g)^2-\frac{E_J}{h}\cos\hat\varphi
 + f_r a^\dagger a + G_N(\hat N-n_g)(a+a^\dagger).
$$
At $E_J/h=14$ GHz and $E_C/h=0.28$ GHz, the zero-charge qubit frequency is 5.303737 GHz and the anharmonicity is $-321.782$ MHz. Calibrate once at zero charge and keep $G_N$ fixed as $n_g$ varies.
$$
G_{01}=1.087800805\,G_N,\qquad
n_{\rm crit}=\frac{(f_{01}-f_r)^2}{4G_{01}^2}.
$$

| Quoted quantity | $G_N$ (MHz) | $G_{01}$ (MHz) | $n_{\rm crit}$ at 7 GHz |
|---|---:|---:|---:|
| Charge coefficient | 100 | 108.7801 | 60.79 |
| Transition coupling | 91.9286 | 100 | 71.93 |

## Why the frequency matters

For the charge-coefficient calibration, replace $a+a^\dagger$ by $2\sqrt{\bar n}\cos(2\pi f_rt)$ to survey the driven spectrum. At 7 GHz, three photons couple levels one and six. Refining the crossing in charge gives gaps of 0.495 and 0.550 MHz at successive mean photon numbers of 6 and 6.5. A zero-charge calculation misses the crossing. The [frequency survey](runs/03_survey.png) identifies samples near 7.3 GHz that postpone this limitation.

The quantized calculation resolves individual photon states. At 7 GHz, the first detected gap above 0.50 MHz occurs at Fock index 8. At the nine higher frequencies the relevant pair is $|0,n\rangle$ and $|7,n-4\rangle$. The field can admit considerably more photons before that crossing becomes wide.

![Last passing indices for dressing and avoided crossings under both calibrations.](runs/05_limits.png)

## What the two tests measure

Keep every detected computational crossing gap below 0.50 MHz. Also limit typical changes in the qubit state. For the dressed eigenstate $|\psi_{j,n}\rangle$ connected to qubit level $j$ and photon index $n$, require
$$
D(n)=\max_{j=0,1}\operatorname{median}_{n_g}
\left[1-\sum_m|\langle j,m|\psi_{j,n}\rangle|^2\right]\leq 0.15 .
$$
The median uses 101 evenly spaced charges on $[0,0.5]$. Summing over all photon states $m$ isolates changes of transmon level. At 7.26 GHz with $G_{01}=100$ MHz, the median deficit on the excited branch at $n=25$ is 14.970%. Restricting the overlap to $m=n$ would give 15.004% and reject that state.

Ordinary dispersive mixing accounts for much of this dressing. The [cavity pull](runs/06_pull.png) stays large even as the state changes. At 7.26 GHz with $G_N=100$ MHz, the median full cavity frequency difference at $n=9$ is $-2.23$ MHz. The useful contrast motivates this choice among the tested samples.

**Even a small gap can hide strong mixing.** At 7.25 GHz, the [resolved crossing](runs/04_crossing.png) near $n_g=0.17659432$ has a gap of only 0.463 MHz for $G_N=100$ MHz and $n=21$. At its center, roughly half of each eigenstate lies in transmon levels three and higher. The median cannot bound every offset charge.

## From a Fock cutoff to a drive setting

Let $K$ be the last consecutive passing index from vacuum common to the selected frequencies. For a coherent field choose a conservative tail budget
$$
T_K(\bar n)=1-e^{-\bar n}\sum_{m=0}^{K}\frac{\bar n^m}{m!}\leq 10^{-3}.
$$

| Across the nine samples | $G_N=100$ MHz | $G_{01}=100$ MHz |
|---|---:|---:|
| Gap alone, last pass / first failure | 21 / 22 | 25 / 26 |
| Both tests, last pass / first failure | 20 / 21 | 24 / 25 |
| Mean at tail equality, rounded | 9.6193 | 12.3370 |
| **Suggested integer mean** | **9** | **12** |
| Tail at that mean | $4.39\times10^{-4}$ | $6.86\times10^{-4}$ |

The [tail probability](runs/07_tail.png) measures occupancy above an imposed cutoff. Dressing grows smoothly. The first excluded state need not trigger a transition. Predicting readout speed or error would require the actual pulse, cavity linewidth and dissipation.

## How far the evidence reaches

- The [bare bands](runs/01_bands.png) and [matched oscillator comparison](runs/02_floquet.png) explain the failure of the low-level approximation. A separate one-period propagator reproduces the 7 GHz gap at $\bar n=6.5$ within 1 Hz.
- The quantized scan follows photon addition by overlap and refines exchanges of bare-state character in charge. It uses 14 transmon levels and 70 photon states. A separate charge-basis calculation resolves the level-seven pair at both adjacent gap indices for all 18 frequency and coupling combinations. The closest passing gap is 0.497601 MHz at 7.32 GHz for $G_{01}=100$ MHz and $n=25$.
- Independent dressing checks on 11 and 21 charges agree with the 101-charge decisions on both sides of each cutoff. The threshold crossings survive these checks. A different resonance between samples could still escape the search. No continuous frequency interval or uniform charge bound is implied.

The spectrum and branch interpretation build on [Koch et al.](https://arxiv.org/abs/cond-mat/0703002), [Sank et al.](https://arxiv.org/abs/1606.05721), [Shillito et al.](https://arxiv.org/abs/2203.11235) and [Dumas et al.](https://arxiv.org/abs/2402.06615). The thresholds are explicit design choices for this comparison.
