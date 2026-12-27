# Where to start high-power transmon readout

**The resonator frequency matters as much as the photon number.** A large qubit detuning suppresses single-photon exchange. A different state can still absorb several photons resonantly. For $E_J/h=14$ GHz, $E_C/h=0.28$ GHz and $g/(2\pi)=0.10$ GHz, the calculations below use **7.250 GHz** as a candidate bare resonator frequency and **8.700 GHz** as a counterexample. Neither frequency is a measured device parameter. The results at 7.250 GHz apply to that frequency alone.

## Operating choices at 7.250 GHz

| Charge information | Suggested starting range | Static evidence |
|---|---|---|
| Unknown or wandering over a full period | $\bar n\le 2.5$ | Conservative photon-weighted admixture below 8.46% for input 0 and 9.50% for input 1 |
| $n_g$ stays within 0.04 Cooper pairs of an integer | $\bar n\le5$ | Admixture below 3.35% and 7.90%, including the omitted photon tail |
| Each integer manifold must stay weakly mixed at **all** charges | $n=0,1,2,3$ | Maximum bare transmon losses of 0.808% and 2.187%. The first failures occur at $n=4$ |

The last row is a Fock-state statement. A field with $\bar n=3$ has substantial weight at $n\ge4$. All three rows concern stationary eigenstates. An admixture of 10% is an illustrative design tolerance, unrelated to a specified readout error rate.

![Operating estimates from the stationary spectrum](budget.png)

## What changes at high power

The single-mode frequency Hamiltonian is

$$
H/h=4(E_C/h)(N-q)^2-(E_J/h)\cos\varphi+f_r a^\dagger a+GX(a+a^\dagger),
\qquad X=(N-q)/1.0878008.
$$

$N$ counts Cooper pairs, $q=n_g$ and $G=g/(2\pi)$. The normalizer is the zero-charge $0\leftrightarrow1$ charge matrix element. All energies divided by $h$ are cyclic frequencies. The calculation retains nonadjacent and counter-rotating couplings. Label each energy by maximal projection on the source $|j,n\rangle$ and follow the exchange of character at a crossing.

At $q=0$, $f_{01}=5.303737$ GHz and $f_{12}-f_{01}=-321.78$ MHz. The textbook estimate $n_{\rm crit}=(f_{01}-f_r)^2/(4G^2)$ compares the detuning to $2G\sqrt n$ for one transition. It gives 94.7 at 7.250 GHz and 288.4 at 8.700 GHz. The dangerous denominators involve other levels $k$ and photon orders $m$,

$$
\delta_{jk}^{(m)}=(E_k-E_j)/h-m f_r+\text{differential vacuum and ac Stark shifts}.
$$

Upper transmon states probe the periodic phase boundary. While $f_{01}$ varies by 11.1 kHz over charge, levels 5 and 6 measured from the ground vary by 490 MHz and 1.688 GHz. At zero offset the cosine maximum lies 25.272 GHz above the ground state. Level 6 crosses this energy as $q$ changes. A Duffing fit to the lowest two spacings misses level 6 at $q=0$ by 2.01 GHz and omits this charge dependence. [Bare transition bands](bands.png)

**At 8.700 GHz**, $|1,n\rangle$ mixes with $|5,n-2\rangle$. The minimum splitting grows from 0.613 MHz at $n=2$ to 3.215 MHz at $n=8$. Level 5 is below the barrier. Another resonance, $|1,8\rangle\leftrightarrow|8,5\rangle$, has a 1.308 MHz gap near $q=0.10047$, with about 40% average weight above the barrier in levels $k\ge7$ in the two central states. High-state hybridization can precede ionization. [Exchange of character](exchange.png) · [Growth of the gaps](growth.png)

**At 7.250 GHz** the leading channels are $0\to7$ and $1\to8$, each absorbing four photons. At $q=0,1/2$ charge reflection makes $X$ odd. Four interactions preserve parity and these two transitions connect opposite parities. Generic charge lifts the selection rule and shifts the upper levels. Sampling only the two symmetry charges would miss both effects.

In the stationary Fourier eigenproblem for a classical drive $2G\sqrt{\bar n}X\cos(2\pi f_r t)$, the $0\to7$ resonance occurs near $\bar n=9.935$ for $q=0.20$ and $21.669$ for $q=0.18$, with gaps of 87.2 and 408 kHz. Even at $\bar n=2.5$ a tuned offset near 0.212875 gives an equal-weight crossing of 5.59 kHz. This is why a photon-weighted operating estimate is weaker than a requirement on every Floquet eigenstate.

![Continuous resonance and discrete joint spectrum](motion.png)

## What the operating estimates test

1. **Gap scale.** In the quantized circuit every initial $n$ is an integer. A 100 kHz comparison scale admits $n\le12$ and first fails at 13. The largest smaller gap is 96.80 kHz at $n=12$, $q=0.1983713$. At 13 the largest is 116.15 kHz. Choosing 50 or 75 kHz instead gives last passing indices 8 or 10, with peak gaps of 40.89 or 66.52 kHz. The scale is a chosen spectral tolerance. [Gaps for both inputs](gaps.png)
2. **Full admixture.** Trace over photons to obtain $P_k$ for each transmon level and write $\ell_{jn}=1-P_j$. At $q=0$, $n=12$ the excited branch has 3.352% in level 0, 4.286% in level 2 and 0.0591% in $k\ge3$. Counting only $k\ge3$ misses most dressing. At $n=4$, $q=0.4187004$ a 5.52 kHz gap instead gives about 51.4% loss of level 1 at its center. [Charge profile](narrow.png)
3. **Signal.** For joint energies $\mathcal E_{j,n}$ the full pull is $\chi_1(n)/(2\pi)=[\mathcal E_{1,n+1}-\mathcal E_{1,n}-\mathcal E_{0,n+1}+\mathcal E_{0,n}]/h$. Through $n=11$ near integer charge this remains about $-1.94$ to $-1.90$ MHz. Even a nearly constant pull can conceal strong mixing. The vacuum photon-annihilation matrix element squared between dressed logical states is 0.00262 at 7.250 GHz and 0.000865 at 8.700 GHz. The closer detuning increases sensitivity to cavity loss. [Full pull](pull.png)

### From photon index to mean

Use Poisson weights $p_n=\exp(-\bar n)\bar n^n/n!$ in a phase-averaged spectral estimate. Count the entire unexamined population above $n=12$ as loss,

$$
A_j=\sum_{n=0}^{12}p_n\ell_{jn}+\Pr(n>12).
$$

For unknown charge, solve for the intervals where $\ell_{jn}$ exceeds a background allowance $b_{0n}=0.006+0.003n$ or $b_{1n}=0.010+0.0065n$. These intervals are disjoint across photon indices for each input. At each charge, at most one photon term per input needs an additional penalty. Set $c_{jn}=0.55$ for resolved resonances (largest central loss 0.53849) or 1 if any gap at this $j,n$ is below 1 Hz. The resulting numerical envelope is

$$
A_j\ \le\ \sum_{n=0}^{12}p_n b_{jn}+\Pr(n>12)+\max_{4\le n\le12}p_n(c_{jn}-b_{jn}).
$$

The 10% envelope first reaches its limit at $\bar n\simeq2.61$. The more conservative choice 2.5 leaves margin. At $\bar n=3$ an explicit excited-state score reaches 10.35% at the four-photon center. Reducing the tolerance to 5% gives an envelope limit near 1.63. For the charge-restricted case all retained manifolds meet the admixture criterion individually. At $\bar n=5$, $\Pr(n>12)=0.202\%$ and $\Pr(n>11)=0.545\%$, below a chosen 1% tail limit for the last inspected pull.

### Resolution and scope

Charge periodicity and reflection reduce the search to $0\le q\le1/2$. Resolving the two branches in continuous charge recovers all 110 bare candidate pairs through $n=13$. Opposite changes of eigenvalue rank within one interval can cancel. Splitting intervals with small neighboring spacings recovers four contacts missed by a uniform 512-interval mesh. Equal-weight centers and minimum spacings were refined separately. Both eigenvectors enter at an assignment tie. Contacts below 1 Hz are retained with a worst-case penalty because their individual eigenvectors are numerically sensitive.

The joint calculation reached charge states $-24$ through $24$, 24 transmon eigenstates and photons 0 through 24. The last two truncations agreed to better than 1 Hz for the leading splittings. The Fourier calculation of the fixed-charge resonances reached 26 transmon eigenstates and sidebands $-16$ through $12$.

A different resonator or drive frequency requires a new resonance search. The analysis gives no transfer probability, speed, fidelity or universal safe power. Pulse ramps, cavity dissipation $\kappa$, and Lindblad dynamics remain follow-up work.

