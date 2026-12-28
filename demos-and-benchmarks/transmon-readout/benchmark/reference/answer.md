# Which resonator frequency would I choose?

**I would target 7.28 GHz, the center of a 7.24–7.32 GHz design window.** This leaves 40 MHz to either end of the tested band. The choice requires no charge bias line. With either interpretation of the 100 MHz coupling, fewer offset charges produce high transmon excitation within the first 25 photon additions here than at 7.00 or 7.50 GHz. The two qubit states still produce distinct resonator frequencies.

**A device can still sit at a resonant charge.** We found such a charge at every frequency where we refined the search. If the requirement is reliable readout at *every* offset charge, the calculation establishes no such window.

## Why a stable qubit frequency can be misleading

For the isolated transmon, the Cooper-pair number $\hat N$ and phase difference $\hat\varphi$ determine the energy,
$$
H_t=4E_C(\hat N-n_g)^2-E_J\cos\hat\varphi.
$$
Here $E_J/h=14$ GHz and $E_C/h=0.28$ GHz. Tunnelling between neighboring wells of the cosine potential makes the energy depend on offset charge $n_g$. The [excitation bands](runs/01_bands.png) are nearly flat for the qubit and much wider for higher levels. A matched Duffing oscillator reproduces the qubit frequency and anharmonicity while missing this charge dependence. See [Koch et al.](https://arxiv.org/abs/cond-mat/0703002).

At zero charge the qubit frequency is $f_{01}=5.304$ GHz. Write $G_N$ for the coupling coefficient multiplying the shifted charge operator in frequency units. The qubit transition samples one matrix element,
$$
G_{01}=G_N|\langle 0|\hat N|1\rangle|_{n_g=0}=1.087801\,G_N.
$$
We calibrate once and hold $G_N$ fixed as charge varies. Both readings of the quoted 100 MHz are possible.

| Quantity specified | $G_N$ (MHz) | $G_{01}$ (MHz) | Two-level $n_{\rm crit}$ at 7 GHz |
|---|---:|---:|---:|
| Charge coefficient | 100.00 | 108.78 | 60.8 |
| Transition coupling | 91.93 | 100.00 | 71.9 |

The two-level estimate $n_{\rm crit}=(f_{01}-f_r)^2/(4G_{01}^2)$ compares photon-enhanced coupling with detuning from the resonator frequency $f_r$. It omits multiphoton resonances with upper levels.

## What changes under a classical drive?

A coherent field of mean photon number $\bar n$ drives the transmon periodically,
$$
H(t)/h=H_t/h+2G_N\sqrt{\bar n}\,(\hat N-n_g)\cos(2\pi f_rt).
$$
A Floquet mode repeats after one period up to a phase. That phase defines its quasienergy modulo $hf_r$. The excited qubit state $|1\rangle$ matters because readout must distinguish it from $|0\rangle$. Follow the blue color across the gap below. Three drive photons bring $|1\rangle$ into resonance with $|6\rangle$ at a drive far below the two-level estimate.

![Quasienergies at 7 GHz with the charge coefficient set to 100 MHz and a mean of 6.5 photons. Color gives the weight of the excited qubit state at a fixed drive phase.](runs/11_modes.png)

Where should we look for this crossing if the device has no charge bias line? For each frequency and drive strength we search the charge interval $0\le n_g\le 0.5$. When two modes exchange character, we refine the charge near their closest approach. The field shifts their energies, so [the resonant charge moves with the drive](runs/17_refinement.png).

At 7 GHz the close-up uses $\bar n=6.5$ and gives $n_g^*=0.406595$ Cooper pairs. The [frequency survey](runs/03_survey.png) tests integer values of $\bar n$. Its first detection at 7 GHz occurs at $\bar n=7$ and $n_g^*=0.407699$. That is why the filled point sits at six. The open circle uses only $n_g=0$ and misses the resonance.

The blue diamonds mark candidates for further study. This historical scan used only $G_N=100$ MHz and a chosen gap of $h\times0.50$ MHz to compare resonances. Even a smaller gap can hide strong mixing.

## Why look near 7.3 GHz?

To locate a multiphoton resonance before the field shifts the levels, divide a transmon transition frequency by the number $m$ of photons it absorbs,
$$f_r\simeq\frac{E_k(n_g)-E_j(n_g)}{mh}.$$
The three-photon transition from level one to six extends up to about 7.12 GHz. The three-photon transition from zero to five starts near 7.50 GHz. Between them the ground state can still absorb four photons and reach level seven.

![At equal drive strength, the blue four-photon gap at the design frequency is smaller than the two three-photon examples. The solid and dashed curves use the two coupling conventions.](runs/18_drive.png)

For each selected pair we minimized its Floquet splitting over charge. Across the 17 frequencies in the design band, this four-photon gap stays below both comparison gaps at every sampled drive from four to 25 mean photons. Other transitions can occur. At 7.28 GHz with $G_N=100$ MHz the resonant charge shifts from 0.193 to 0.150 Cooper pairs over that drive range. Even at fixed charge, increasing the drive can carry the transmon through resonance.

## Photon addition at an unknown offset charge

We now quantize the resonator. Its annihilation operator $a$ removes one photon. The static Hamiltonian is
$$
H/h=H_t/h+f_r a^\dagger a+G_N(\hat N-n_g)(a+a^\dagger).
$$
Write $|k,m\rangle$ for transmon level $k$ and $m$ photons. The [charge scan](runs/04_crossing.png) shows two eigenstates exchanging their dominant components as charge changes. We assume that the charge changes slowly enough to treat it as fixed during one readout. We repeat the photon additions at different charges to account for our ignorance of its value. No step requires setting the charge experimentally.

Following [Dumas et al., Secs. II.B and II.F](https://arxiv.org/html/2402.06615v2), start branch $B_j$ at the eigenstate with greatest overlap with $|j,0\rangle$. Advance all branches one step at a time. At each step, in increasing seed order, choose the unassigned state $\lambda$ maximizing $|\langle\lambda|a^\dagger|\psi\rangle|^2$. In each state measure the mean transmon level and resonator occupation,
$$
N_t=\sum_{k,m}k|\langle k,m|\psi\rangle|^2,\qquad N_r=\langle\psi|a^\dagger a|\psi\rangle .
$$
A rise of two levels helps distinguish abrupt excitation from gradual dressing. For each charge and each logical branch we record
$$
N_j^*(n_g)=\min_{\psi\in B_j}\{N_r(\psi)\mid N_t(\psi)\ge j+2\},\quad j=0,1.
$$
An empty set means the tracked states leave this onset unresolved. These thresholds flag susceptibility to ionization. They give no transition probability.

![At 7.25 GHz the arrows connect successive photon additions at fixed charge. With parallel assignment the branches exchange character. A leftward step reduces the mean photon number in the resonator.](runs/08_exchange.png)

The two mixed states compete for the same successor. With parallel assignment $B_7$ reaches the pair at step 17 and claims the preferred successor before $B_0$ reaches the pair at step 21. Building the entire ground branch first lets it return to low excitation at the next step. [Changing the assignment order](runs/14_order.png) preserves strong mixing at all 20 tested resonances. The first qualifying step survives in each case. The minimum qualifying occupation can occur later and depends on the assignment.

## Which frequencies are least sensitive to charge?

A resonance that extends over a broad interval of charge is harder to avoid than one confined to a very narrow interval. We ask which charges give high excitation on at least one discrete step of either branch. A brief excursion counts even if the branch returns immediately. A continuous drive can cross a resonance between steps. We compare branches after the same number of additions so that a later drop in $N_r$ cannot make a resonance appear earlier.

Let $s$ count photon additions, and let $q=n_g$ in Cooper pairs. Record the first qualifying step at each charge,
$$
s_*(q,f_r)=\min\{s:\ \exists j\in\{0,1\},\ N_t(B_j,s)\ge j+2\}.
$$
If neither branch qualifies, set $s_*=\infty$ for this finite scan. Charge periodicity and reflection symmetry reduce one period to $[0,1/2]$. The affected fraction by step $S$ is
$$
F_S(f_r)=2\int_0^{1/2}\mathbf{1}\{s_*(q,f_r)\le S\}\,dq .
$$
This gives equal weight to equal intervals of charge. It describes how often a device encounters those charges only if it samples the period uniformly. A particular device may spend most of its time near one charge.

![Each point shows the larger affected fraction for the two coupling conventions at a fixed frequency. Vertical bars give simultaneous 95% bounds for charge sampling. Blue marks the frequencies selected for closer study.](runs/16_window.png)

We use 25 additions as a common comparison point beyond the roughly twenty-photon scale in the earlier survey. An addition step, the mean occupation $N_r$ of a joint eigenstate and the coherent field strength $\bar n$ are different quantities. The comparison sets no drive limit.

| Meaning of 100 MHz | 7.00 GHz | 7.24–7.32 GHz | 7.50 GHz |
|---|---:|---:|---:|
| Charge coefficient $G_N$ | 2.49% | 0.20–0.49% | 3.03% |
| Transition coupling $G_{01}$ | 1.51% | 0.10–0.46% | 2.32% |

Each range spans **17 frequencies spaced by 5 MHz**. The design interval came from the earlier Floquet survey. Nearby samples outside it also do well. Its endpoints mark the interval we examined closely. Choosing the midpoint leaves room for fabrication variation on both sides.

We used the same 4,096 random charges at every frequency. We repeated the comparison with excitation thresholds shifted by half a level. We also gave more weight to charges near one end of the interval and then the other. In each test, the estimated fractions within the band remained below those at both comparison frequencies. The [numerical checks](Guide.md) distinguish sampling uncertainty from basis sensitivity. At low drive the events are too sparse to rank frequencies precisely.

## What if a device sits at a resonant charge?

At 7.26 GHz, [one peak on the excited branch](runs/13_zoom.png) exceeds threshold over only about $3.6\times10^{-6}$ Cooper pairs. One spacing of the original 401-point charge grid spans more than 300 such widths. Even a grid with zero detections can miss a resonance.

![Filled symbols show resonant charges found by minimizing the four-photon splitting. Open symbols show the nearest uniform charge samples at the same addition step.](runs/10_charges.png)

At nine frequencies spaced by 10 MHz across the band, we searched directly for the resonance between $|0,10\rangle$ and $|7,6\rangle$. At every one of them, for both calibrations, the ground branch crosses the excitation threshold at step ten for some charge. There the mean resonator occupation is about eight. These examples explain why a small affected fraction cannot protect a device at every charge.

## What is the cost in readout contrast?

Let $E_{j,n}$ be the energy after $n$ additions on branch $B_j$. The difference between the two frequencies needed to add the next photon is
$$
\chi_1(n)=\frac{E_{1,n+1}-E_{1,n}-E_{0,n+1}+E_{0,n}}{h}.
$$
The band trades some frequency separation for fewer resonances that cause high excitation on the sampled steps. Across the candidate band, the two branches still differ by about 1.8–2.3 MHz in the charge median at step ten. The circled frequency illustrates the [effect of dressing](runs/06_pull.png).

![Median frequency separation from step ten to step eleven. The circles mark the 7.26 GHz example used in the charge scan.](runs/15_contrast.png)

This signal matters only while the branches retain their qubit character. A larger separation by itself cannot establish a faster readout.

Earlier recommendations of nine or twelve photons combined a 15% median dressing tolerance, a gap criterion and a [Poisson occupancy tail](runs/07_tail.png). Those choices belong to the historical comparison. A gap alone gives no traversal rate.

**Which changes survive readout?** Even a strongly mixed eigenstate can return to its starting state if an isolated system follows a nondegenerate eigenstate adiabatically and retraces the path. Only a phase $\phi$ remains,
$$
|\psi_f\rangle=e^{i\phi}|\psi_i\rangle,\qquad
1-|\langle\psi_i|\psi_f\rangle|^2=0.
$$
This example separates reversible dressing from a residual measurement-induced state transition. [Sank et al.](https://arxiv.org/abs/1606.05721) measured populations after stimulation and ringdown. A branch can acquire high transmon excitation during the pulse and still return to its initial character afterward.

For a device without charge control, test the intended pulse repeatedly as charge drifts and measure the final populations after ringdown. A device pinned near a resonance may behave differently from the charge average. The present comparison excludes pulse dynamics and dissipation.
