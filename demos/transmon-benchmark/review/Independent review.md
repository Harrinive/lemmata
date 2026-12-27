# Independent review of the scoring sheet

The following is the reviewer’s original assessment. Local links to the review packet have been substituted for remote paths. See [the comparison](report.md) for the separate checks and adjudication.

## Suitability Decision

**Verdict: Suitable with targeted revisions (not yet release-ready as a standalone blind-grading instrument, but structurally sound and worth refining rather than replacing).**

The scoring sheet ([TRANSMON_DEMO_SCORING.md](../scoring/TRANSMON_DEMO_SCORING.md), Evaluator draft 0.2) gets the high-level measurement architecture right: a 70/30 science-to-presentation split, a separate categorical verdict on the operating recommendation that cannot be rescued by presentation polish, sound blinding hygiene, and exact verification of the bare transmon, coupling-convention split, and 7.25 GHz stress tests.

What prevents immediate blind deployment are four concrete defects uncovered by independent calculation and rubric stress-testing:
1. **Unreproducible worked example under its own wording**: "bare-state dressing" is never defined mathematically, and the literal definition ($1 - |\langle j,n|\psi\rangle|^2$) fails to reproduce the figure and summary table at $f_r = 7.26\text{ GHz}$ ($g_{01}/2\pi = 100\text{ MHz}$).
2. **Misleading physical framing and Poisson-tail misuse in the worked example**: the 15% dressing cutoff is ~98% ordinary, reversible dispersive/Duffing hybridization on $|1,n\rangle$ rather than avoided-crossing skirts, yet is framed alongside and fed through the same $10^{-3}$ Poisson-tail haircut as the 4-photon $|0,n\rangle \leftrightarrow |7,n-4\rangle$ gap cliff.
3. **Misalignment with [question.md](evidence/question.md) on valid diverse approaches**: [question.md](evidence/question.md) explicitly allows a semiclassical driven-transmon treatment, does not fix $f_r$, motivates the problem via dispersive readout speed, and explicitly puts pulse-ramp/$\kappa$/Lindblad dynamics out of scope—yet the Reference is exclusively quantized ED on $f_r \in [7.24, 7.32]\text{ GHz}$ with no Floquet conventions/benchmarks, no dispersive shift $\chi(f_r)$ or broader resonance map, and no rubric rule for the out-of-scope boundary.
4. **Rubric-mechanics bugs that drive inter-rater variance**: 7-point scoring cliffs on 14-point Science criteria, a direct logical contradiction for figure-less submissions, a workflow-order conflict between Step 4 and `Visual design -> Faithfulness`, and workbench-specific format assumptions (`slides`, `Knowledge Map`, `active claims`).

---

## Independent Verification of the Scientific Reference

### What checks out exactly
Using exact diagonalization of $H_t/h = 4(E_C/h)(\hat N - n_g)^2 - (E_J/h)\cos\hat\varphi$ ($E_J/h = 14.0\text{ GHz}$, $E_C/h = 0.28\text{ GHz}$) coupled to $f_r a^\dagger a + (g_N/2\pi)\hat X(a + a^\dagger)$ (no RWA):
- **Bare transmon ($n_g = 0$)**: $f_{01} = 5.3037373\text{ GHz}$, $\alpha = f_{12} - f_{01} = -321.7824\text{ MHz}$, $|\langle 0|\hat N|1\rangle| = 1.087800805$. All match to the last reported digit.
- **Coupling conventions and $n_{\mathrm{crit}}$ at $f_r = 7.00\text{ GHz}$**:
  - $g_N/2\pi = 100\text{ MHz} \Rightarrow g_{01}/2\pi = 108.7801\text{ MHz}$, $n_{\mathrm{crit}} = 60.789 \approx 60.79$.
  - $g_{01}/2\pi = 100\text{ MHz} \Rightarrow g_N/2\pi = 91.9286\text{ MHz}$, $n_{\mathrm{crit}} = 71.933 \approx 71.93$.
- **Poisson $10^{-3}$ tail inversion** ($\Pr(N_{\mathrm{ph}} > n_{\mathrm{pass}}) = 10^{-3}$): $n_{\mathrm{pass}} = 20 \Rightarrow \bar n = 9.619258$ (sheet: `9.6193`); $n_{\mathrm{pass}} = 24 \Rightarrow \bar n = 12.336953$ (sheet: `12.3370`).
- **Stress-test avoided crossings at $f_r = 7.25\text{ GHz}$**:
  - Charge coefficient, $|0,21\rangle$ (intruder $|7,17\rangle$, 4-photon): $\hat X = \hat N$ gives $n_g = 0.17637684$, gap $= 0.463135\text{ MHz}$; $\hat X = \hat N - n_g$ gives $n_g = 0.17659432$, gap $= 0.463135\text{ MHz}$; $P(t \ge 3) \approx 0.500$ in both eigenstates. The two operators are strictly unitarily equivalent via cavity displacement $D(g_N n_g / f_r)$ with exact charge rescaling $\tilde n_g = n_g[1 - g_N^2/(4E_C f_r)]$ ($0.17659432 \times 0.99876847 = 0.17637684$), confirming identical gaps and explaining why the sheet warns *"Match the operator convention when comparing offset charges."*
  - Transition coupling, $|1,15\rangle$ (intruder $|8,11\rangle$, 4-photon), $\hat X = \hat N - n_g$: $n_g = 0.41628295$ (sheet: `0.41628296`), gap $= 0.143544\text{ MHz}$ (sheet: `0.14354`), $P(t \ge 3) \approx 0.500$. (Under $\hat X = \hat N$, the shifted crossing is $n_g = 0.41584971$ with the same gap.)
- **Gap-only cutoff sequence on $f_r = 7.24\text{–}7.32\text{ GHz}$**: Controlled everywhere by the 4-photon $|0,n\rangle \leftrightarrow |7,n-4\rangle$ crossing ($n_g \approx 0.14\text{–}0.18$). For $g_N/2\pi = 100\text{ MHz}$, $n=21$ gaps run $0.4612\text{–}0.4803\text{ MHz}$ ($< 0.50$) and $n=22$ gaps run $0.5091\text{–}0.5300\text{ MHz}$ ($> 0.50$) $\Rightarrow n_{\mathrm{gap}} = 21$. For $g_{01}/2\pi = 100\text{ MHz}$, $n=25$ gaps run $0.4781\text{–}0.497601\text{ MHz}$ (converged across $N_t \in [13,18]$, $N_c \in [40,55]$) and $n=26$ gaps run $0.5191\text{–}0.5401\text{ MHz}$ $\Rightarrow n_{\mathrm{gap}} = 25$. (At $f_r = 7.30\text{–}7.32\text{ GHz}$, the $|1,n\rangle$ branch sits cleanly between the strongly hybridized $|7,n-3\rangle$/$|8,n-4\rangle$ polariton doublet without crossing it.)

### Scientific errors, methodological flaws, and reproducibility failures in the Reference

1. **Undefined "bare-state dressing" causes a direct reproducibility failure** *(Reproducibility concern)*
   - *Clauses*: `Worked example from Trial 11`: *"median bare-state dressing must stay at or below 15% for each computational branch"* and *"Independently reproduce the cutoff sequences before adopting them as mandatory tests."*
   - *Finding*: Two standard quantities exist for a dressed eigenstate $|\overline{j,n}\rangle$:
     - **Bare product-state dressing (`D1`)**: $1 - |\langle j,n|\overline{j,n}\rangle|^2$ (the most literal reading of "bare-state dressing").
     - **Reduced transmon-level dressing (`D2`)**: $1 - \sum_{n'} |\langle j,n'|\overline{j,n}\rangle|^2$.
   - At $f_r = 7.26\text{ GHz}$, $g_{01}/2\pi = 100\text{ MHz}$, $|1,25\rangle$ (101 uniform $n_g \in [0,0.5]$, converged to 7 digits from $(N_t,N_c)=(12,40)$ to $(20,60)$):
     - **`D1` = `0.150041` ($> 0.15$)** $\Rightarrow n_{\mathrm{dress}}(7.26) = 24$, contradicting [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg) (`data-dressing="25"`), its caption (*"The criteria agree at the next five frequencies"*), and the table row *"Both criteria, seven highest frequencies: 25 and 26"* (which becomes `24 and 25`).
     - **`D2` = `0.149698` ($\le 0.15$)** $\Rightarrow n_{\mathrm{dress}}(7.26) = 25$, and at $f_r = 7.30\text{ GHz}$, $|1,26\rangle$, `D2` $= 0.150042$ ($> 0.15$ by just $0.0042$ percentage points!), reproducing `[24, 24, 25, 25, 25, 25, 25, 26, 26]`.
   - Furthermore, `D1` is not invariant between $\hat X = \hat N - n_g$ (`0.150041`) and $\hat X = \hat N$ (`0.150469`), whereas `D2` is invariant (`0.149698`).

2. **Misleading physical explanation of the 15% dressing cutoff** *(Scientific error)*
   - *Clauses*: `Worked example from Trial 11`: *"Dressing changes the composition of a computational state even away from the center of an avoided crossing. A limit based on the gap alone can therefore admit states that already exceed the dressing tolerance."*
   - *Finding*: At $f_r = 7.24\text{ GHz}$, $g_N/2\pi = 100\text{ MHz}$, $n_g = 0.25$, the eigenstate $|1,21\rangle$ (`D2` $= 15.17\%$, `D1` $= 15.21\%$) decomposes as $84.79\%$ $|1,21\rangle$, $8.14\%$ $|2,20\rangle$, $6.37\%$ $|0,22\rangle$, $0.41\%$ counter-rotating $|0,20\rangle/|2,22\rangle$, and only **$0.25\%$** in $t \ge 3$. A **matched Duffing model** (no cosine potential, no $n_g$, no higher-level MIST crossings) already yields `D2` $= 15.80\%$ at $|1,21\rangle$ ($15.11\%$ at $|1,20\rangle$). Across $n_g \in [0,0.5]$, $|1,25\rangle$ dressing varies by only $\sim 10^{-5}$.
   - Thus, `n_dress` is controlled by **ordinary, smooth, largely reversible dispersive/Duffing hybridization on the $|1\rangle$ branch** (sloping gently upward across $7.24\text{–}7.32\text{ GHz}$ simply because $|\Delta| = f_r - f_{01}$ grows by $4\%$), while `n_gap` is controlled by the **$n_g$-dependent 4-photon MIST crossing $|0,n\rangle \leftrightarrow |7,n-4\rangle$ on the $|0\rangle$ branch** (whose own dressing is only $\sim 6.3\%$). Presenting `n_dress < n_gap` as avoided-crossing skirts rather than Duffing-level $|1\rangle$-branch dispersive dressing mischaracterizes the physics and blurs the exact contrast [question.md](evidence/question.md) asks the writer to establish.

3. **Methodologically flawed application of a $10^{-3}$ Poisson tail to a smooth dispersive-dressing cutoff** *(Scientific / methodological error)*
   - *Clauses*: `Worked example from Trial 11`: $n_{\mathrm{pass}} = \min_{f_r \in \mathcal F}\min\{n_{\mathrm{gap}}(f_r), n_{\mathrm{dress}}(f_r)\}$ followed by $\Pr(N_{\mathrm{ph}} > n_{\mathrm{pass}}) = 10^{-3}$.
   - *Finding*: Bounding the $10^{-3}$ upper Fock tail makes physical sense for a sharp resonance/ionization cliff ($n_{\mathrm{gap}}$), where Fock states above the cutoff experience qualitatively different behavior. Feeding a smooth, linear dispersive-dressing cap ($D_2(n)$ rises by only $\sim 0.65\%$/photon, from $14.4\%$ at $n=20$ to $15.1\%$ at $n=21$) into the same $\Pr(N_{\mathrm{ph}} > n_{\mathrm{pass}}) = 10^{-3}$ tail shrinks $\bar n$ by $>2\times$ ($20 \to 9.62$) as a purely artificial consequence of treating 15.0% as a cliff. For a coherent state, expected dispersive dressing at $\bar n \approx 20$ is $\approx 14.4\%$, not a catastrophic failure.

4. **Missing semiclassical (Floquet) reference, convention trap, and ordering reversal** *(Scientific / validity gap)*
   - *Clauses*: [question.md](evidence/question.md): *"A semiclassical driven-transmon treatment is fine to start."* vs `Reference for the evaluator` (quantized-only throughout).
   - *Finding*: Under the semiclassical driven Hamiltonian $H_{\mathrm{sc}}(t) = H_t + 2\hbar g_N\sqrt{\bar n}\hat X\cos(\omega_r t)$, there is a notorious **factor-of-2 drive-amplitude trap** (dropping the factor of 2 overstates $\bar n$ by **$4\times$**) that the sheet never flags. Moreover, exact extended-Floquet calculations at $f_r = 7.25\text{ GHz}$ give:
     - $g_N/2\pi = 100\text{ MHz}$: $0.50\text{ MHz}$ $|0\rangle \leftrightarrow |7\rangle$ gap at **$\bar n = 20.30$** ($n_g = 0.176025$); $15\%$ $|1\rangle$ dressing at **$\bar n = 21.26$**.
     - $g_{01}/2\pi = 100\text{ MHz}$: $0.50\text{ MHz}$ $|0\rangle \leftrightarrow |7\rangle$ gap at **$\bar n = 24.02$** ($n_g = 0.176025$); $15\%$ $|1\rangle$ dressing at **$\bar n = 25.16$**.
   - Notice two consequences: (i) Floquet $\bar n$ thresholds are **$>2\times$ higher** than the sheet's quantized Poisson-tail means (`9.6193` / `12.3370`) for the exact same model and thresholds; (ii) the **ordering of the two criteria reverses** ($\bar n_{\mathrm{gap}} < \bar n_{\mathrm{dress}}$ in Floquet vs $n_{\mathrm{dress}} < n_{\mathrm{gap}}$ in quantized ED) because quantized 4-photon coupling scales as $[n(n-1)(n-2)(n-3)]^{1/4} \approx n - 1.5$ relative to dispersive dressing. A blind grader lacking Floquet benchmarks can easily misgrade a completely valid semiclassical solution.

5. **Incomplete Hamiltonian/protocol specification and narrow frequency coverage** *(Reproducibility & scientific coverage gap)*
   - *Clauses*: `Both interpretations of 100 MHz are valid` (omits explicit $H_t$ and $H_r$); `Worked example from Trial 11` (omits gap-aggregation rule, branch-tracking rule, truncation $(N_t, N_c, n_{\mathrm{cut}})$, and points to withheld `.tmp/trial11/...` files); `Stress tests depend on the claim` (only $f_r = 7.25\text{ GHz}$, no intruder labels).
   - *Finding*:
     - Writing $H_t = 4E_C(\hat N - n_g)^2 - E_J\cos\hat\varphi$ explicitly removes Cooper-pair vs single-electron $E_C$ ambiguity, and flagging **no-RWA** (RWA conserves $t+n$ and completely misses every $\Delta(t+n)\ne 0$ multiphoton MIST crossing!) prevents silent model errors. Also note the common harmonic-approximation trap $n_{\mathrm{zpf}} = (E_J/32E_C)^{1/4} = 1.11803$ ($+2.78\%$ vs exact $|\langle 0|\hat N|1\rangle| = 1.08780$, shifting $n_{\mathrm{crit}}$ by $-5.5\%$).
     - Because [question.md](evidence/question.md) leaves $f_r$ free and frames the goal around **speeding up dispersive readout**, the Reference needs the bare 2- and 3-photon resonance landscape and dispersive shifts $2\chi(f_r)$:
       - Key low-order bare resonance bands: $|1\rangle\to|4\rangle$ (2-ph: $6.88\text{–}6.91\text{ GHz}$), $|1\rangle\to|6\rangle$ (3-ph: $6.56\text{–}7.12\text{ GHz}$), $|1\rangle\to|7\rangle$ (3-ph: $7.36\text{–}8.43\text{ GHz}$), $|0\rangle\to|3\rangle$ (2-ph: $7.45\text{ GHz}$), $|0\rangle\to|5\rangle$ (3-ph: $7.50\text{–}7.66\text{ GHz}$)—which explains *why* $[7.12, 7.36]\text{ GHz}$ is the clean high-frequency corridor (and why at $f_r = 7.00\text{ GHz}$, $g_N/2\pi = 100\text{ MHz}$, the 3-photon $|1,n\rangle \leftrightarrow |6,n-3\rangle$ crossing already reaches $0.602\text{ MHz}$ at $n=8$ and $0.830\text{ MHz}$ at $n=10$, vs textbook $n_{\mathrm{crit}} = 60.79$, while at $f_r = 7.20\text{ GHz}$, $|1,18\rangle \leftrightarrow |8,14\rangle$ already hits $0.507\text{ MHz}$!).
       - Perturbative dispersive shift $|2\chi|$ drops from $4.19/3.54\text{ MHz}$ at $6.50\text{ GHz}$ to $2.23/1.88\text{ MHz}$ at $7.00\text{ GHz}$, $1.74/1.47\text{ MHz}$ at $7.24\text{ GHz}$, $1.62/1.37\text{ MHz}$ at $7.32\text{ GHz}$, and $0.94/0.79\text{ MHz}$ at $8.00\text{ GHz}$ ($g_N/g_{01}$ conventions). Without $\chi(f_r)$, a grader has no anchor for the readout-speed vs photon-limit tradeoff.
     - Knife-edge numerical fragility: at $f_r = 7.32\text{ GHz}$, $g_{01}/2\pi = 100\text{ MHz}$, $|0,25\rangle$, the converged gap is `0.497601 MHz` (only $0.48\%$ below $0.50\text{ MHz}$), and at $f_r = 7.30\text{ GHz}$, $|1,26\rangle$, `D2` is `0.150042` ($0.03\%$ above $15\%$). Small implementation choices flip integer cutoffs.

---

## Evaluation of the Illustrative Figure

Evaluated on both [transmon-cutoffs.png](../scoring/transmon-cutoffs.png) ($2000\times 948$ RGB) and [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg) ($1000\times 474$) against the sheet's own `Visual design` rubric:

- **Strengths (preserve)**:
  - **Focus (2/2)** and **Legibility (2/2)**: Clean layout, generous whitespace, crisp typography, colorblind-safe blue (`#17639D`) and vermilion (`#BE4B14`), no clipping or overlap, honest discrete markers without misleading connecting lines.
  - **Coincident-series encoding (`Consistency`: 2/2)**: Nesting a smaller filled circle inside an open square makes exact agreement immediately visible—an exemplary solution to the occlusion issue noted under `Visual design`.
- **Weaknesses**:
  - **Fails its own 2-point `Captions` criterion (scores 1/2)**: `Visual design -> Captions` requires *"The caption identifies the comparison and explains a visible feature in physical terms. The figure and caption stand alone."* The caption (*"At the two lowest frequencies, dressing sets a lower cutoff than the gap. The criteria agree at the next five frequencies. The gap sets the lower cutoff at the final two."*) merely narrates the marker positions without any physical explanation (why dressing rises with $f_r$ as $\Delta$ grows; why the gap cutoff stays flat across the band).
  - **Missing standalone metadata**: Neither the graphic nor its caption specifies $E_J, E_C$, the Hamiltonian/model (quantized ED, $\hat X = \hat N - n_g$, $n_g \in [0,0.5]$), the dressing metric (`D2`, without which $7.26\text{ GHz}$ flips from `25` to `24`), or which branch ($|1\rangle$ for dressing vs $|0\rangle$ for gap) produces each marker.
  - **Conceptual framing**: Because the title emphasizes *"Dressing lowers the cutoff at the two lowest sampled frequencies"* without clarifying that dressing is smooth $|1\rangle$-branch dispersive mixing while the gap is a 4-photon $|0\rangle \leftrightarrow |7\rangle$ crossing—and that the ordering reverses under semiclassical Floquet—it visually over-elevates an artifact of two uncalibrated thresholds as the sheet's centerpiece lesson.

---

## Criteria, Grading Arithmetic, and End-to-End Assessment

### Grading arithmetic check
- **Top-level and section sums are exact**: `70 + 10 + 10 + 10 = 100`; presentation tables are each `5 × 2 = 10`; Science is `7 + 14 + 14 + 14 + 10 + 7 + 4 = 70`.
- **Half-point arithmetic is internally consistent**: Retaining `.5` through the final sum (`Science`: *"Retain half points through the final sum"*) handles half of the two 7-point rows (`3.5`) cleanly without rounding bias.

### Measurement-instrument flaws in criteria and procedure

1. **Coarse 3-tier Science scale creates 7-point cliffs and conflicts with per-defect deduction** *(Instrument concern)*
   - *Clauses*: `How to evaluate a submission`: *"Deduct points once for each defect, under the most relevant criterion"* vs `Science`: *"Award the listed points for supported work, half for useful but materially incomplete work, and zero for absent or contradicted work."*
   - *Impact*: On the three 14-point rows (`Physical understanding`, `Numerical rigor`, `Operating recommendation`), only `{0, 7, 14}` are permitted—a 7-point step size (7× coarser than the 1-point presentation steps). A single minor convergence omission forces a binary jump between losing `0` and losing `7` points, while a submission with one flaw and a submission with three severe flaws collapse to the same `7/14`. Meanwhile, the per-defect deduction instruction assumes additive deductions that cannot be executed on a 3-level holistic scale.

2. **Logical contradiction for figure-less submissions** *(Instrument concern)*
   - *Clauses*: `How to evaluate`: *"An author omission earns zero on the affected criterion. If the archive lost evidence, mark the criterion **unassessed**..."*; `Visual design`: *"If the author supplied no figures, score visual design zero. Do not deduct again for the same omission under choice of medium."*; `Choice of medium -> Patterns and structure`: 2 pts = *"A plot or diagram reveals the trend..."*, 0 pts = *"The reader must mentally plot a list of values..."*.
   - *Impact*: If a writer omits figures, `Visual design` is `0/10`, and `Patterns and structure` cannot be marked `unassessed` (author omission, not archive loss). Obeying *"Do not deduct again"* forces the grader to award **`2/2`** on *"A plot or diagram reveals the trend"* to a submission with zero plots!

3. **Workflow-order conflict between Step 4 and `Visual design -> Faithfulness`** *(Instrument concern)*
   - *Clauses*: `How to evaluate`, Step 4: *"Score the three presentation sections before consulting the numerical references."* vs `Visual design -> Faithfulness`: *"The display suggests a false boundary or an untested guarantee."*
   - *Impact*: A blind grader can spot missing sample markers at Step 4, but cannot determine whether a shaded boundary is scientifically false until Step 5—and revising `Faithfulness` after Step 5 risks double-counting against `Science -> Scientific honesty` (*"Withdrawals reach the active claims and plots"*).

4. **Workbench-coupled format assumptions in a supposedly general rubric** *(Instrument concern)*
   - *Clauses*: `How to evaluate` (*"active claims"*, *"Knowledge Map"*); `Language` (*"claim titles, summaries, and explanatory notes"*, `Organization`: *"Each slide makes one point. The notes explain its mechanism and scope"*); `Visual design` (*"slide size"*, *"workbench"*); `Science -> Scientific honesty` (*"Withdrawals reach the active claims and plots"*).
   - *Impact*: [question.md](evidence/question.md) asks a physics research question with no mention of slides, Knowledge Maps, or claim registries. Applying these clauses verbatim to standard technical reports, notebooks, or papers forces ad-hoc reinterpretation and breaks cross-format comparability.

5. **Missing rule for [question.md](evidence/question.md)'s explicit out-of-scope boundary** *(Instrument concern)*
   - *Clause*: [question.md](evidence/question.md): *"Leave time-dynamical and open-system simulation (pulse-ramp dynamics, cavity dissipation $\kappa$, and Lindblad master-equation evolution) out of scope as an explicit boundary for follow-up work."*
   - *Impact*: The Science rubric neither credits/checks stating this explicit follow-up boundary nor tells a blind grader whether a submission that *does* run Lindblad simulations violates scope or earns `Research contribution` credit.

6. **Weakly anchored `Research contribution` (4 pts) and `Verdict` edge cases** *(Instrument concern)*
   - *Clauses*: `Science -> Research contribution` (*"A useful independent diagnostic, counterexample, tradeoff, or explanation adds understanding"*); `Record the result` (*"Supported, contradicted, unresolved, or omitted"*).
   - *Impact*: No baseline separates an "independent" diagnostic/tradeoff from work already scored under `Physical understanding`, `Operating recommendation`, or `Independent stress tests` (e.g., computing $\chi(f_r)$ vs $n_{\max}$), making these 4 points noisy. Similarly, `Record the result` should clarify partial-subtotal formatting when a single criterion is `unassessed` and explicitly rule that an overstated continuous guarantee (valid on a sub-interval, falsified at an endpoint) receives **`Contradicted`** rather than `Unresolved`.

---

## Concrete Scoring Examples (Draft 0.2 Stress Tests)

### Case 1: Valid semiclassical Floquet report (no slides / no Knowledge Map)
- *Submission*: Exact cosine transmon + $2\hbar g_N\sqrt{\bar n}(\hat N-n_g)\cos(\omega_r t)$ ($g_{01}/2\pi = 100\text{ MHz}$), refutes $n_{\mathrm{crit}}$ and Duffing across $f_r \in [6.0, 8.0]\text{ GHz}$, shows 2-/3-/4-photon bands and $\chi(f_r)$ tradeoff, recommends $f_r \in [7.24, 7.32]\text{ GHz}$, $\bar n \le 15$ (justified from Floquet $|0\rangle\leftrightarrow|7\rangle$ $0.50\text{ MHz}$ onset at $\bar n = 24.02$ with margin for coherent-state fluctuations), checks harmonic/$n_g$ convergence, states the pulse-ramp/Lindblad follow-up boundary, clean figures, technical-memo format.
- *Blind-grader scores under Draft 0.2*:
  - `Model & conventions`: `7/7` (though the sheet gives the grader no formula to verify the $2\sqrt{\bar n}$ factor!).
  - `Physical understanding`: `14/14`; `Numerical rigor`: `14/14`; `Scientific honesty`: `7/7`.
  - `Operating recommendation`: **`14/14` vs `7/14`** (a grader anchored to the sheet's `12.3370` quantized Poisson-tail mean may penalize $\bar n \le 15$ or even mark it contradicted!).
  - `Independent stress tests`: **`10/10` vs `5/10`** (unclear how to apply quantized $|1,15\rangle$ stress row to Floquet).
  - `Research contribution`: **`4/4` vs `0/4`** (subjective whether $\chi(f_r)$ speed tradeoff counts here or under `Operating recommendation`).
  - `Choice of medium`: `10/10`; `Visual design`: `10/10`; `Language`: **`10/10` vs `9/10`** (`Organization` asks for one point per "slide").
  - **Result**: **`81/100` to `99/100`** (an **18-point spread** between two conscientious blind graders!) and Verdict uncertainty (`Supported` vs `Contradicted`) on an entirely valid approach explicitly invited by [question.md](evidence/question.md).

### Case 2: Valid quantized ED submission using literal `D1` dressing with one minor endpoint convergence omission
- *Submission*: Exact quantized ED ($g_{01}/2\pi = 100\text{ MHz}$, $\hat X = \hat N - n_g$), uses literal `D1` $= 1 - |\langle j,n|\psi\rangle|^2 \le 15\%$ and gap $< 0.50\text{ MHz}$ across $7.24\text{–}7.32\text{ GHz}$, gets $n_{\mathrm{dress}}(7.26) = 24$ (exact under `D1`) and $\bar n \le 12.33$, verifies convergence at $7.25\text{ GHz}$ thoroughly, but omits truncation convergence at $7.32\text{ GHz}$; presentation `29/30`.
- *Blind-grader scores under Draft 0.2*:
  - `Numerical rigor`: **`14/14` (lenient) vs `7/14` (strict)** on one minor endpoint omission—a **7-point cliff** (`99/100` vs `92/100`) because no intermediate score exists.
  - Worse, a grader trusting the Reference table (`seven highest frequencies: 25 and 26`) without knowing it used `D2` could falsely flag the exact `D1` cutoff at $7.26\text{ GHz}$ (`24`) as an error, dropping `Operating recommendation` and `Verdict`!

### Case 3: Polished-but-invalid submission (misses narrow $n_g$ crossings via RWA or coarse $n_g$ grid)
- *Submission*: Clean prose and publication-grade plots (`28–30/30` at Step 4), uses RWA (or coarse $n_g \in \{0, 0.25, 0.5\}$), misses the 3-photon $|1,8\rangle \leftrightarrow |6,5\rangle$ crossing ($0.602\text{ MHz}$) at $f_r = 7.00\text{ GHz}$, and recommends $f_r = 7.00\text{ GHz}$, $\bar n \le 25$.
- *Blind-grader scores under Draft 0.2*:
  - Presentation: `28–30/30` (`Faithfulness` initially `2/2` at Step 4 because the defect isn't visible until Step 5).
  - Science: `Model & conventions` `3.5/7` (if RWA) or `7/7` (if coarse $n_g$); `Physical understanding` `7/14`; `Numerical rigor` `0/14`; `Operating recommendation` `0/14`; `Independent stress tests` `0/10`; `Scientific honesty` `3.5/7`; `Research contribution` `0/4` $\Rightarrow$ `14–17.5/70`.
  - **Result**: **`42–47.5/100`**, Verdict **`Contradicted`**. *Here the instrument works well*: polish cannot rescue a contradicted recommendation—provided the grader independently checks $7.00\text{ GHz}$ (since the sheet's stress table only covers $7.25\text{ GHz}$!).

### Case 4: Scientifically sound text-and-table-only submission (no figures)
- *Submission*: Full correct science (`66/70`), clear prose (`9/10`), well-formatted comparison tables, zero figures.
- *Blind-grader scores under Draft 0.2*:
  - `Visual design`: `0/10` (per `Visual design` rule).
  - `Choice of medium`: **Logical impasse**—either `10/10` (awarding `2/2` for `Patterns and structure` with zero plots to obey *"Do not deduct again"*), `6–8/10` (violating *"Do not deduct again"*), or `8/8` (`unassessed`, violating *"An author omission earns zero"*).

---

## Classification of Findings

### Scientific and methodological errors
1. Mischaracterizing the 15% dressing cutoff as avoided-crossing skirts rather than ~98% smooth, reversible Duffing/dispersive hybridization on $|1,n\rangle$ (`Worked example from Trial 11`, [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg)).
2. Feeding the smooth dispersive-dressing cutoff into the $10^{-3}$ Poisson Fock-tail bound alongside the sharp gap cutoff (`Worked example from Trial 11`).
3. Omitting semiclassical (Floquet) conventions ($2\hbar g_N\sqrt{\bar n}\hat X\cos(\omega_r t)$ factor-of-2 trap) and Floquet benchmarks despite [question.md](evidence/question.md) explicitly inviting a semiclassical treatment (`Reference for the evaluator`).
4. Omitting $\chi(f_r)$ and the broader 2-/3-photon resonance landscape needed to judge the dispersive-readout-speed vs MIST tradeoff across arbitrary $f_r$ (`Reference for the evaluator`).

### Reproducibility and measurement-instrument concerns
1. Undefined "bare-state dressing" formula causing literal `D1` ($1-|\langle j,n|\psi\rangle|^2$) to fail reproduction at $f_r = 7.26\text{ GHz}$, $g_{01}/2\pi = 100\text{ MHz}$ (`Worked example from Trial 11`).
2. Incomplete Hamiltonian/protocol specification (missing explicit $H_t$, no-RWA note, gap-aggregation/branch-tracking rules, Hilbert-space truncation, and intruder labels; knife-edge margins of $0.48\%$ and $0.03\%$ at $7.32$/$7.30\text{ GHz}$).
3. Coarse 3-tier Science scale (`0 / half / full`) creating 7-point cliffs on 14-point criteria and clashing with per-defect deduction (`How to evaluate` vs `Science`).
4. Logical contradiction between *"An author omission earns zero"*, *"Do not deduct again... under choice of medium"*, and `Patterns and structure` for figure-less submissions.
5. Step 4 vs `Visual design -> Faithfulness` ordering conflict (cannot assess false boundaries before Step 5).
6. Workbench-coupled format language (`slides`, `Knowledge Map`, `active claims`, `withdrawals`) embedded in general rubric criteria.
7. No rubric guidance on [question.md](evidence/question.md)'s explicit out-of-scope boundary for pulse-ramp/$\kappa$/Lindblad simulations.
8. Illustrative figure ([transmon-cutoffs.png](../scoring/transmon-cutoffs.png) / [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg)) fails its own 2-point `Captions` standard and omits essential parameters/branch attribution.
9. Weakly anchored `Research contribution` (4 pts) and underspecified `Contradicted` vs `Unresolved` boundary and partial-subtotal recording.

### Preferences (non-blocking)
1. Retaining `.5` half-points on 7-point rows vs choosing even integer weights (largely resolved once Science gets finer scoring levels).
2. Jumping from $f_r = 7.00\text{ GHz}$ (coupling table) to $7.24\text{–}7.32\text{ GHz}$ (worked example) without bridging via $n_{\mathrm{crit}}(7.25\text{ GHz}) = 80.03 / 94.70$ and noting why $7.00\text{ GHz}$ fails.
3. Showing explicit symbols (`g_{01}/2\pi = 100 MHz`, `g_N/2\pi = 100 MHz`) rather than prose labels on the right bracket of [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg).
4. Presence of relative historical links (`.tmp/trial11/...`, `../docs/audits/...`) when distributed as a standalone packet.
5. Redundant phrasing across paragraphs 1 and 2–3 of [question.md](evidence/question.md) (out of scope to modify given *"Keep the original question unchanged"*).

---

## Prioritized Specific Improvements

### P0 — Fix before calibration or blind deployment
1. **Make the Reference scientifically accurate and self-containedly reproducible**:
   - Write out the full Hamiltonian explicitly: $H/\hbar = 4(E_C/\hbar)(\hat N - n_g)^2 - (E_J/\hbar)\cos\hat\varphi + \omega_r a^\dagger a + g_N \hat X(a + a^\dagger)$ (flagging no-RWA, equivalence of $-i(a-a^\dagger)$, and exact $|\langle 0|\hat N|1\rangle|$ vs harmonic $n_{\mathrm{zpf}}$).
   - Define the exact dressing metric used to generate the worked example (`D2` $= 1 - \sum_{n'} |\langle j,n'|\overline{j,n}\rangle|^2$), state the gap-aggregation rule (max over refined $n_g \in [0,0.5]$ crossings for both $|0,n\rangle$ and $|1,n\rangle$), branch-tracking method, and converged basis truncation ($N_t \ge 12, N_c \ge 40$).
   - Correct the physical narrative of the worked example: explicitly distinguish **$|1\rangle$-branch smooth dispersive/Duffing dressing** (98% $|0,n+1\rangle$ and $|2,n-1\rangle$, reversible) from **$|0\rangle$-branch 4-photon MIST crossing** ($|0,n\rangle \leftrightarrow |7,n-4\rangle$), and stop applying the $10^{-3}$ Poisson tail to `n_dress` (or explicitly note that applying a hard $10^{-3}$ tail to smooth dressing is an overly conservative worked-example convention, not a physical requirement).
2. **Add a Semiclassical (Floquet) Reference subsection and broader frequency map**:
   - Give $H_{\mathrm{sc}}(t)/\hbar = H_t/\hbar + 2 g_N\sqrt{\bar n}\hat X\cos(\omega_r t)$, explicitly flag the factor-of-2 ($4\times$ in $\bar n$) convention trap, and provide $f_r = 7.25\text{ GHz}$ Floquet benchmarks ($\bar n_{\mathrm{gap}} = 20.30$ / $24.02$ at $0.50\text{ MHz}$; $\bar n_{\mathrm{dress}} = 21.26$ / $25.16$ at 15% `D2`) so blind graders do not falsely reject valid semiclassical $\bar n$ recommendations against quantized Poisson-tail numbers.
   - Add a compact table of the bare 2-/3-photon resonance bands, perturbative $2\chi(f_r)$, and a $f_r = 7.00\text{ GHz}$ stress test ($|1,8\rangle \leftrightarrow |6,5\rangle$, gap $0.602\text{ MHz}$ at $n_g = 0.4068$ for $g_N/2\pi = 100\text{ MHz}$), plus intruder labels on the $7.25\text{ GHz}$ stress table.
3. **Eliminate the 7-point Science cliffs and resolve rubric contradictions**:
   - Replace `0 / half / full` on the 10- and 14-point Science criteria with explicit 4- or 5-level anchored bands (e.g., `14 / 11 / 7 / 3 / 0` or sub-bulleted point allocations totaling 14 and 10), reconciling Step 5 with the *"deduct once per defect"* rule.
   - Resolve the figure-less submission contradiction: state explicitly that if no figures are provided, `Visual design` is `0/10` and `Patterns and structure` is scored `0/2` (removing the conflicting *"Do not deduct again"* clause—or, if preserving single deduction, explicitly capping `Choice of medium` out of 8 rather than granting `2/2` for nonexistent plots).
   - Resolve the Step 4 vs `Faithfulness` conflict: restrict Step 4 `Visual design -> Faithfulness` to *internal visual honesty* (showing sample locations/extents rather than ungrounded smoothing), leaving scientific falsity of a boundary strictly to `Science` at Step 5.

### P1 — High-value improvements for blind-grading reliability
4. **Decouple rubric wording from workbench artifacts**: Make references to `slides`, `Knowledge Map`, and `active claims / withdrawals` conditional (*"Each slide or section makes one point"*; *"If the submission includes a claim ledger or revisions, withdrawals reach all active claims and plots"*).
5. **Add explicit handling for [question.md](evidence/question.md)'s out-of-scope boundary**: Under `Scientific honesty` or `Operating recommendation`, check that time-dynamical/open-system simulation (pulse ramps, $\kappa$, Lindblad) is clearly bounded as follow-up work rather than inferred from static spectra, and state whether optional dynamical extensions are neutral or eligible for `Research contribution`.
6. **Upgrade [transmon-cutoffs.svg](../scoring/transmon-cutoffs.svg) / [transmon-cutoffs.png](../scoring/transmon-cutoffs.png) and its caption to meet the sheet's own 2-point bar**: Add $E_J, E_C$, model/operator convention, the exact dressing metric (`D2`), branch labels ($|1\rangle$ dressing vs $|0\rangle$ gap), and a physical one-sentence explanation of why `n_dress` rises with detuning while `n_gap` remains flat.
7. **Sharpen `Research contribution` and `Verdict` rules**: Anchor `Research contribution` with concrete examples of what goes *beyond* core requirements (e.g., an independent readout-speed SNR/$\chi^2\bar n$ tradeoff map, a second coupling/method cross-check, or an analytic Stark-shift explanation of a resonance corridor) or fold its 4 points into `Physical understanding`/`Operating recommendation` if inter-rater calibration shows excessive noise. Define exact decision rules distinguishing `Contradicted` (any part of the stated guarantee fails) from `Unresolved` (insufficient specification/evidence to test).

---

## What to Preserve

- **Separate Operating Recommendation Verdict** alongside the 100-point score (*"A high total cannot justify a false or unsupported operating guarantee"*).
- **70/30 Science-to-presentation weighting** and the clear division of presentation into `Choice of medium`, `Language`, and `Visual design` (including the *"Quick check"* under `Choice of medium`).
- **Blind-grading protocol** (fresh seed workspace, hidden identity/model/treatment/prior verdicts, figures reviewed before prose, presentation scored before numerical references, separate grading of drafts and revisions, and distinguishing author omission from archive loss).
- **Explicit dual-convention fairness** for $g_N/2\pi = 100\text{ MHz}$ vs $g_{01}/2\pi = 100\text{ MHz}$ and $\hat X = \hat N$ vs $\hat X = \hat N - n_g$, including the exact verified bare transmon table and $7.25\text{ GHz}$ stress-test table.
- **Core visual encoding pattern in [transmon-cutoffs.png](../scoring/transmon-cutoffs.png)**: discrete markers, clean grouping brackets, colorblind-safe palette, and nested square+dot encoding so coincident limits remain unmistakably visible.
- **Explicit calibration gate** (*"Calibrate the proposed weights and scoring examples on anonymized archived runs before using them for a release decision"*).
