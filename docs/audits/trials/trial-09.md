# Trial 9 · Four remote transmon readout runs

The goal was to test the [Trial 8 fixes](trial-08.md) in four independent experiments and report recurring problems. **All four sessions finished.** I left the Trial 9 findings unfixed as requested. The largest obstacle to comparing their recommendations is that the same 100 MHz input produced two different qubit–resonator couplings.

## What the four answers mean

| Host | Agent | Elapsed | Candidate resonator frequency | Reported photons | Scope |
|---|---|---:|---|---|---|
| Mononoke | Neon | 81 min 00 s | 7.225–7.375 GHz | 20–21 | Fock cutoff, 0.5 MHz gap screen and 15% median dressing |
| Haku | Neon | 94 min 01 s | 7.22–7.38 GHz | 20–21 | Same two screens, sampled on a 10 MHz frequency grid |
| Mononoke | Astra | 26 min 40 s | 7.30 GHz | Mean 8 | $0.20\le n_g\le0.22$, 10% dressing and 99% coverage of cavity spacings |
| Haku | Astra | 25 min 34 s | 7.270–7.280 GHz | Mean 4–4.5 | Within 0.05 Cooper pairs of integer charge, 99% coverage of tested photon numbers |

**A cutoff at 20 photons cannot by itself justify a mean of 20.** For a Poisson distribution with mean 20, 44.1% of the weight lies above 20 and 35.6% lies above 21. Neither Neon answer budgets for that tail. The two Astra answers also count coverage differently. Mononoke requires both states of each adjacent spacing to be tested. Haku counts populated photon states and separately checks the next state for its restricted charge interval. None of these static tests determines the readout fidelity or transition probability during a pulse.

### The coupling convention changes the comparison

The [seed question](../../../demos-and-benchmarks/transmon-readout/demo/knowledge/claims/Q-01.md) gives $g/(2\pi)=0.10$ GHz. It does not specify whether this multiplies the charge operator or denotes the transition matrix element. At zero offset charge the bare transmon has $|\langle0|\hat N|1\rangle|=1.087800805$.

- Both Neon runs use 100 MHz as the coefficient of charge. They obtain $g_{01}/(2\pi)=108.780$ MHz.
- Both Astra runs divide by the dipole matrix element so that $g_{01}/(2\pi)=100$ MHz. This matches Trial 8.
- At 7.00 GHz the two interpretations give two-level critical photon numbers of 60.79 and 71.93, respectively. Both interpretations were explicit in the calculations. The trial does not isolate a model effect.

Even within Neon the operators differ. Mononoke uses $\hat N-n_g$ and Haku uses $\hat N$. At 7.25 GHz and 21 photons I reproduced the same 0.463135 MHz gap with both Hamiltonians. The charge centers were 0.17659432 and 0.17637684, respectively. Displacing the resonator coordinate maps the latter charge to the former by dividing by $1-G^2/(4E_C f_r)$, with $G$ and $E_C$ both expressed in GHz. Compare charge locations in the same convention.

The Neon grids share six frequencies. At 7.15, 7.20, 7.25, 7.30, 7.35 and 7.40 GHz, both yield joint cutoffs of 14, 17, 20, 21, 21 and 15. They also agree at each of those points for both gap thresholds. The different quoted band edges reflect the sampled grids. Continuous searches over charge at fixed frequency leave the intervals between frequencies untested.

## Recurring failures

| Scope | Finding | Consequence |
|---|---|---|
| 4 of 4 | Every verification record stores an absolute path to the conventions file. | 29 of 42 records were current on the originating hosts. After transfer, all 42 retained valid integrity checks but zero registered as current. The copied conventions files were byte-identical. |
| 4 of 4 | The graphs contain no explicit refutation edge and no follow-up question beyond the seed. | The negative findings appear in prose and backtrack notes. A reader following the graph cannot distinguish a rejected approximation from an unresolved one by status alone. |
| 4 of 4 | All 43 distinct registered figures have blank caption fields. | Figure labels on claim cards partially compensate. Detached plots often lack the condition or threshold needed to interpret them. |
| Both Neon runs | Extra validation calculations bypassed run tracking. Both responses contain absolute remote links. | Mononoke ran two checks at 7.15 GHz lasting 138 s and 40 s. Haku ran a 258 s frequency check outside the history. The saved links cannot open the local copies. The exported responses also include interim progress text before the answer. |
| Both Astra runs | Neither invoked citation lookup or attached a citation to a core claim. | All 10 Astra core claims lack bibliographic grounding. Both Neon runs cited every core claim, with 20 and 25 lookups respectively. |
| Both Astra runs | The reset preview leaves the top-level `figures/` directory and the generated analysis Markdown in place. | A later reset would retain 23 PNGs and two reports. Trial 8's `figs/` directory is covered by the new reset logic. Only dry runs were performed. |

### False running states on Haku

Four cancelled Neon attempts still count as running in a same-host replay after every worker exited. They affect the driven calculation, frequency survey and quantized calculation. All three studies remain unverified even though each has a current passing record.

The last recorded elapsed times are 190.13, 200.11, 80.06 and 70.07 seconds. The saved process numbers 23, 20 and 21 identify unrelated kernel threads on the host. Two attempts used 21. On the host, the process names were `migration/2`, `kworker/1:0H-kblockd` and `cpuhp/2`. The sandbox and the host resolve those numbers in different process namespaces. Checking whether a process with the same number exists does not establish that the original simulation is alive. The frozen progress records total 540.37 seconds, a lower bound on time spent on cancelled attempts.

### Evidence disconnected from claims

- **Haku Astra** changed shared scripts after verification. Ten of fourteen numerical claims refer exclusively to outdated records. The changed files are `interior.py`, `window.py`, `quantized.py` and `sheets.py`. Three studies pass, two are unverified and one has a warning.
- **Mononoke Neon** has four passing studies. Core claim C-04 links the calculation, data, figure and literature but omits the run and verification record. Neighboring claims C-03 and C-05 retain them.
- **Haku Neon** has one figure whose saved digest differs from the PNG on the original host, `runs/figures/fig3_floquet_ionization_f7p0.png`. The other 42 final figures match their registrations. A mismatch establishes file drift, not an error in the numerical data.

## Corrections to the reported physics

1. **Mononoke Neon, C-08.** Over the 13 sampled frequencies from 7.225 to 7.375 GHz, the 1 MHz column of `results/prim_last_safe` spans **29–30 photons**. The claim and final table give 26–30. The 0.5 MHz result of 20–21 is unchanged.
2. **Mononoke Neon, C-08 and Fig. 9.** A shift of one or two photons from the semiclassical to the quantized ceiling is not universal. The two 0.5 MHz ceilings agree at 9.275 GHz (12) and 9.325 GHz (11). At the primary survey edge of 7.425 GHz the values are 9 and 14.
3. **Haku Neon, C-09.** The maximum matched measurement-rate to Purcell-rate ratio is **7,577 at 7.37 GHz**. The reported maximum of 7,286 is the value at the upper endpoint, 7.38 GHz. The full stored range is 6,206–7,577.
4. **Haku Neon, secondary window.** The claimed greater-than-20-fold Purcell relaxation penalty compares different linewidth choices. At a common 10 MHz linewidth the primary lifetime spans 4.94–5.80 μs and the secondary lifetime spans 1.06–1.28 μs. These ranges imply ratios of roughly 3.9–5.5.
5. **Both Neon runs.** The 15% mixing screen applies to median dressing over charge. The avoided-crossing search refines charge continuously. At the 7.25 GHz, 21-photon crossing the two static eigenstates each have approximately 50% population in transmon levels 3 and above despite the sub-0.5 MHz gap. A worst-case dressing guarantee would be false.

### Independent checks

I used a separate sparse diagonalization of the cosine Hamiltonian in the full charge and photon number basis. Increasing the charge cutoff from 14 to 20 and the photon dimension from 37 to 49 changed the spot-checked pulls by less than $2\times10^{-10}$ MHz and the populations by less than $10^{-9}$. These checks sampled endpoints and representative interior points. They do not certify all charge and frequency pairs.

- At 7.30 GHz and $n_g=0.20,0.22$, the Astra convention gives 9.62% excited-state dressing at 16 photons and 10.17% at 17. For a mean of eight the weight at 16 photons and above is 0.823%.
- At 7.270 GHz and integer charge, the other Astra window gives 6.387% dressing at ten photons. The pull at 7.275 GHz and $n_g=0.025$ changes from −1.896 MHz to −1.869 MHz. The weight above ten photons at a mean of 4.5 is 0.667%.
- At 7.25 GHz and $n_g=0.25$, the Neon convention gives 15.05% excited-state dressing at 21 photons. The joint cutoff is 20 even though the gap screen alone permits 21. A separate resonance-center calculation used charge cutoffs 18 and 24 with photon dimensions 47 and 65.

## What the figures leave out

All 43 final PNGs were inspected. These examples affect how a reader interprets the result.

- Mononoke Neon Fig. 5 shows mean level, while its reported breakdown uses a 5% high-level population threshold. Fig. 7 clips Purcell lifetimes below 1 μs. Fig. 4 does not identify the two resonance branches used to explain the threshold.
- Haku Neon Fig. 9 draws the joint cutoff directly over the mixing cutoff at all 21 frequencies, hiding the curve that explains the limiting mechanism. Fig. 6 shades a different secondary interval from its annotation.
- Mononoke Astra retains `growth.png` and `survey.png` alongside updated plots. Neither older figure is linked to a claim. The earlier survey highlights an unexplained band. The charge map lacks a quantitative key for marker size.
- Haku Astra plots 7.275 GHz in `floquet.png` while the headline thresholds apply at 7.280 GHz. `matching.png` omits the Duffing line used in the comparison. The frequency spans in `guard.png` are nearly hidden by the markers.

## Audit counts and scope

| Host and agent | Claims / edges | Cited core | Numerical claims with current evidence | Passing studies | Datasets opened | Figures | Failed or cancelled share |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mononoke Neon | 11 / 21 | 3 / 3 | 9 / 10 | 4 / 4 | 251 | 10 | 0.23% |
| Haku Neon | 12 / 27 | 4 / 4 | 10 / 10 | 1 / 4 | 257 | 10 | 19.16% |
| Mononoke Astra | 16 / 30 | 0 / 5 | 13 / 13 | 6 / 6 | 164 | 9 | 2.43% |
| Haku Astra | 15 / 23 | 0 / 5 | 4 / 14 | 3 / 6 | 308 | 14 | 17.23% |

All 54 claims remained proposed. Each session reported its own negative results, with four, three, two and five backtrack entries respectively.

The last column divides failed or cancelled tracked seconds by all recorded attempt seconds. It excludes untracked work, successful reruns and agent time. It understates unattended computation when the tracker stops early. For comparison, the reported Trial 8 share was 30.27%. The 5% target was missed on both Haku runs. One trial per model and host is insufficient to explain that pattern.

All 980 datasets across 30 HDF5 files opened and serialized as strict JSON. All 1,037 axes on the 612 non-coordinate arrays point to matching-length datasets. The files used explicit dimension metadata. Counting automatic inference alone misses this improvement over the 51 of 230 fully named arrays in the Trial 8 replay. Seventeen Neon arrays contain nonfinite entries, including deliberately skipped resonance-center populations and thresholds that were never reached. A missing value must not be read as zero. All four graphs have connected cores, explicit summaries, no section cycles and no detected dependency cycles.

**Run conditions.** Both hosts started from the same single question, prompt, conventions and packaged revision `494e011` at 07:37:09 UTC on 26 December 2026. Mononoke assigned 12 CPU cores per run and Haku assigned five. Separate directories and single-threaded linear algebra limited contention. The exact clients were Antigravity Gemini 4 Neon XHigh and Codex GPT-6.3 Astra Max. Max was the available single-agent setting above XHigh. The remote clients ran headlessly with the Lemmata service and the same numerical reference. This tested computed results and workbench projections. The two clients also report tool calls differently, so I did not compare raw call counts or overhead percentages. The remote trial did not exercise the live Acpira or VS Code interfaces, their callbacks or UI CPU usage. The pre-launch browser tests are separate evidence.

The first launch exited before producing any session event. The retry produced four distinct sessions. Passive host monitors recorded 109 and 126 snapshots at approximately 45-second intervals. After completion I checked original-host evidence, replayed studies on same-host copies, compared local copies and removed the temporary service registrations. The remote workspaces remain under `~/Projects/lemmata-trial9/{neon,astra}` on their respective hosts.
