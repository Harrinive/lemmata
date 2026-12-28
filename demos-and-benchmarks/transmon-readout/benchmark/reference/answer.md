# How far can we drive a transmon during readout?

**The spectrum identifies resonances but leaves the maximum reliable drive open.** Consider 7.26 GHz as a test case for sensitivity to offset charge. The two qubit states still produce distinct resonator frequencies there. A narrow resonance can nevertheless mix the qubit with a highly excited state. At all nine tested frequencies from 7.24 to 7.32 GHz, both interpretations of the coupling admit such a resonance at some offset charge.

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

At 7 GHz the close-up uses $\bar n=6.5$ and gives $n_g^*=0.406595$ Cooper pairs. The [frequency survey](runs/03_survey.png) uses integer means. Its first detection at 7 GHz occurs at $\bar n=7$ and $n_g^*=0.407699$. That is why the filled point sits at six. The open circle uses only $n_g=0$ and misses the resonance.

The blue diamonds mark candidates for further study. This historical scan used only $G_N=100$ MHz and a chosen gap of $h\times0.50$ MHz to compare resonances. Even a smaller gap can hide strong mixing.

## What does a photon do to the joint system?

We now quantize the resonator. Its annihilation operator $a$ removes one photon. The static Hamiltonian is
$$
H/h=H_t/h+f_r a^\dagger a+G_N(\hat N-n_g)(a+a^\dagger).
$$
Write $|k,m\rangle$ for transmon level $k$ and $m$ photons. The [charge scan](runs/04_crossing.png) shows two eigenstates exchanging their dominant components as charge changes. To study increasing photon occupation we hold charge fixed and follow a sequence of joint eigenstates.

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

## Why the uniform survey misses resonances

For each frequency we count each of 401 evenly spaced charges on $[0,0.5]$ once if either branch reaches its threshold by a specified occupation. We use parallel assignment and the minimum over the whole tracked branch. The table gives the **largest count across the nine candidate frequencies** at each budget using 18 transmon levels and 88 photon states. The separate 7 GHz control is excluded.

| Mean occupation budget | 10 | 20 | 30 | 40 |
|---|---:|---:|---:|---:|
| $G_N=100$ MHz | 1 | 1 | 5 | 9 |
| $G_{01}=100$ MHz | 0 | 3 | 5 | 7 |

These counts depend on charge spacing and basis size. At 7.26 GHz with $G_N=100$ MHz, [one peak on the excited branch](runs/13_zoom.png) exceeds threshold over only about $3.6\times10^{-6}$ Cooper pairs. One grid spacing spans more than 300 such widths. At $n_g=0.135$ a different apparent hit disappears when we enlarge the basis. The counts cannot rank nearby frequencies reliably.

![Filled symbols show resonant charges found by minimizing the splitting between the states dominated away from resonance by levels zero and seven. Open symbols give the nearest grid samples. Each pair uses the same photon addition step.](runs/10_charges.png)

At each candidate frequency and both calibrations, four photons mix $|0,10\rangle$ and $|7,6\rangle$. Both assignments cross the ground-branch threshold at step ten, with $N_r\simeq8$ there. The parallel construction gives a later minimum near seven. This explains how even a zero count in the table can coexist with a resolved resonance.

## What would establish a reliable operating window?

At 7.26 GHz compare the energies $E_{j,n}$ of successive states on branch $j$. The signed separation of the two resonator frequencies is
$$
\chi_1(n)=\frac{E_{1,n+1}-E_{1,n}-E_{0,n+1}+E_{0,n}}{h}.
$$
At step ten its charge median $\widetilde\chi_1$ is about $-2.23$ MHz for the charge calibration and $-1.89$ MHz for the transition calibration. The circled samples lie on a smooth trend. They give no decisive advantage to 7.26 GHz. The [dressing comparison at this frequency](runs/06_pull.png) shows how the qubit can mix with higher levels while the resonator frequencies remain distinct.

![Charge medians for the transition from step ten to step eleven. The circles mark 7.26 GHz under the two coupling conventions.](runs/15_contrast.png)

A median over charges can hide individual resonances. Determining readout time and fidelity requires the response to a specific pulse.

Earlier recommendations of nine or twelve photons combined a 15% median dressing tolerance, a gap criterion and a [Poisson occupancy tail](runs/07_tail.png). Those choices belong to the historical comparison. A gap alone gives no traversal rate.

**Which changes survive readout?** Even a strongly mixed eigenstate can return to its starting state if an isolated system follows a nondegenerate eigenstate adiabatically and retraces the path. Only a phase $\phi$ remains,
$$
|\psi_f\rangle=e^{i\phi}|\psi_i\rangle,\qquad
1-|\langle\psi_i|\psi_f\rangle|^2=0.
$$
This example separates reversible dressing from a residual measurement-induced state transition. [Sank et al.](https://arxiv.org/abs/1606.05721) measured populations after stimulation and ringdown. A branch can acquire high transmon excitation during the pulse and still return to its initial character afterward.

Before setting a drive limit, compare the measured charge distribution with the resolved resonances and check the final populations for the intended pulse and resonator linewidth. The present comparison excludes pulse dynamics and dissipation.
