# Exploring the transmon reference

Start with [the frequency comparison](Readout.html#limits). Choose either interpretation of the 100 MHz coupling, select a resonator frequency and compare it with 7.00 and 7.50 GHz. Vary the number of photon additions to see how the fraction of charges reaching high excitation changes. The frequency separation stays at its step-ten value to provide a common reference. For an example of sparse counts, select the transition coupling, 7.26 GHz and ten additions. The ordering at 25 additions need not hold earlier.

The [answer](answer.md) explains why 7.24–7.32 GHz merits testing. The [offline reader](Readout.html) includes the active and historical claims, 14 plots and a [coherent-state illustration](Readout.html#A-07). The [frequency survey](Readout.html#C-16) and the [qubit-dependent frequency difference](Readout.html#C-15) give the two sides of the design choice.

For the native Knowledge Map and Compute Matrix, open this directory as a Lemmata workspace in VS Code or run the following command here.

~~~sh
lemmata view .
~~~

Keep the worked example separate from the seed supplied to new researchers. The [graded 0.2 snapshot](../review/records/reference.zip) preserves the original answer and its evaluation.

## Knowledge Map

Eight core claims connect the main argument. The complete graph contains 29 claims and 52 connections. It distinguishes models from the interpretation of their results. Expand a claim for its notes and evidence. Show archived claims to inspect the two refutations and the two replacements.

| Section | What to look for |
|---|---|
| Isolated Transmon | Higher levels acquire a much stronger charge dependence. Calibrate the coupling before applying a two-level estimate. |
| Classically Driven Transmon | Locate the two three-photon resonances. Compare their gaps with the four-photon gap in the candidate band. |
| Quantized Transmon and Resonator | Read the product-state labels at the ends of each curve. Changing charge at fixed photon labels can exchange the character of the states. An adiabatic return can reverse the mixing. |
| Photon Addition | Follow the arrows as the transmon gains excitation. Check which features survive a change in the order of assigning eigenstates. |
| Choosing the Resonator Frequency | Compare high excitation with the frequency separation that enables readout. The coherent-state example explains why the comparison leaves the maximum power open. |
| Historical Screening Criteria | Inspect how the old gap and dressing cutoffs led to a proposed mean photon number. These explain the earlier answer. They cannot determine post-readout transition probabilities. |

The fixed-charge hypothesis and the claim that dressing forces a residual transition are refuted. The branch diagnostic supersedes the original screening assumption. The conditional recommendation supersedes the proposed coherent means. The original calculation remains reproducible. Numerical claims start as proposals. A researcher can accept them after scientific review.

## Compute Matrix

Use **Studies** to switch studies and **Data** to view the selected arrays. The 13 studies contain 19 runs. The table groups calculations by the question they address. Four supporting checks contribute arrays directly to the other claims. The reference omits their preliminary plots.

| Question | Saved results |
|---|---|
| How does offset charge change the isolated spectrum? | [Charge bands and coupling calibration](runs/01_bands.h5). |
| What does the classical drive mix? | [Cosine transmon](runs/02_floquet.h5), [matched oscillator](runs/02_control.h5) and [quasienergies and level weights](runs/11_modes.h5). Compare a period average with the mode weights at a fixed drive phase. |
| Where did the candidates come from? | The [historical frequency scan](runs/03_survey.h5) used the 100 MHz charge coefficient alone. The [resonant charge](runs/17_refinement.h5) shifts as the field moves the energy levels. The blue diamonds motivated the denser comparisons under both calibrations. Compare the [driven gaps](runs/18_drive.h5) at equal mean photon number. |
| Which states mix at a small gap? | [Charge scan](runs/04_crossing.h5) with product overlaps on both sides of the crossing. |
| Can the branch label change? | [Fixed-charge trajectories](runs/08_exchange.h5) and [assignment comparison](runs/14_order.h5). For each case compare the first qualifying occupation with the minimum along the branch. |
| How often does the grid detect an excitation? | [Baseline grid and threshold variations](runs/09_survey.h5), [larger basis](runs/12_basis.h5) and [local charge refinement](runs/13_zoom.h5). |
| Which frequencies reduce high excitation while preserving the readout signal? | [Charge fractions and individual samples](runs/16_window.h5) across 30 frequencies. The [comparison](Readout.html#limits) varies the number of additions. |
| What lies between samples? | [Refined four-photon resonances](runs/10_charges.h5) with direct projections onto both products for both members of each doublet. |
| Can we still distinguish the two resonator frequencies? | [Frequency contrast and dressing](runs/06_pull.h5) for the historical charge calibration. The [step-ten comparison](runs/15_contrast.h5) gives the contrast for both devices at each frequency from the baseline grid. |
| How did the earlier recommendation arise? | [Historical cutoffs](runs/05_limits.h5) and [coherent photon statistics](runs/07_tail.h5). |

## Numerical scope

The [source manifest](Sources.md) distinguishes archived inputs from the [current calculations](scripts/). The interaction uses the shifted charge operator throughout. A Floquet period describes a stationary periodic drive. No calculation propagates a readout pulse through ringdown.

- The frequency comparison follows the first 25 additions. We sampled 30 frequencies including 17 from 7.24 through 7.32 GHz. The design interval comes from the earlier Floquet scan. Two comparison frequencies, 7.00 and 7.50 GHz, bracket the band. We also report intervening samples. This limited survey cannot establish the global optimum.
- The same 4,096 independent uniform draws of offset charge are used for all frequencies and both calibrations in a basis of 14 transmon levels and 38 photon states. The random seed is 124807. A value of 26 means no qualifying state in steps 0 through 25. The onset column uses the same sentinel for the minimum qualifying occupation in that finite sequence. Neither is the onset on an infinite ladder.
- For the 25-step comparison, exact binomial intervals use a tail area of $0.025/60$ on each side. The union bound gives at least 95% simultaneous coverage over 30 frequencies and two calibrations, conditional on this numerical model. The plotted envelope takes the larger fraction and the larger endpoints at each frequency. It covers sampling variation alone. No distribution of device charges was measured.
- The two alternative weights $1\pm\cos(2\pi n_g)$ favor one end of the half period. Each weighted sum is divided by the sum of its weights. These smooth examples and a half-level change of the excitation criterion test sensitivity. The check at a mean occupation of 20 uses the minimum on the same finite sequence. At any one frequency the largest estimated fraction in the band was 0.49% for the charge coefficient and 0.46% for the transition calibration. Taking the union over all 17 frequencies instead gives 5.20% and 4.30%. This union answers a different question because a device normally has one fixed resonator frequency. The confidence bars apply only to the main comparison.
- The larger bases use the first 1,024 draws at 16 × 44 and the first 512 at 18 × 50. Compare like charges before comparing counts. The per-charge arrays use sorted offset charge as their horizontal coordinate. The frequency separation uses step ten to eleven. At a fixed frequency, up to two of the 1,024 classifications change on the first enlargement. The last two bases agree on the 512 common charges. This small subset cannot establish convergence for every narrow crossing. The last sample doubling changes individual estimates inside the band by up to 0.22 percentage points.
- For the driven transmon, the [three representative transitions](runs/18_drive.h5) were selected from the bare charge bands and refined in continuous charge at each sampled coherent drive. The three-photon comparisons use 7.00 and 7.50 GHz. The four-photon calculation covers every one of the 17 candidate frequencies. We varied the number of transmon states from 14 to 18 and the integration from 64 to 256 substeps per period. This comparison follows selected pairs and does not bound all gaps.
- The earlier survey follows 56 additions for 401 charges, nine candidate frequencies and a separate 7 GHz control. It repeats all 8,020 combinations at 14 × 74 and 18 × 88 transmon and photon basis states. A saved onset of $-1$ means no hit on the tracked sequence. Grid counts include both endpoints with equal weight. They carry no assumed device charge distribution.
- The baseline saves the two nominal thresholds and shifts of half a level in either direction. Across the candidates at a budget of 30 photons, raising the thresholds reduces the maximum count from five to three for the charge calibration and four for the transition calibration. Lowering them raises both counts to six. The samples have insufficient resolution for precise probabilities.
- The 7.26 GHz trajectory uses 20 × 94 states. The file also holds the 18 × 88 survey and the sequence of four basis sizes used to check the early onset. The zoom estimates the interval above threshold from a local interpolation. Its width concerns this one peak.
- The targeted searches resolve one pair at each frequency and calibration. They cannot exclude other resonances. The assignment comparison checks those 18 pairs, the 7.25 GHz doublet with 21 photons on the ground branch and the early excited-branch peak at 7.26 GHz. It does not repeat the entire survey with a different assignment.
- The two independently executed baseline grids gave identical integer-budget counts. The largest difference in a reported branch minimum was below $3\times10^{-7}$ photons. Increasing the basis changes some classifications. A passing convergence check for one observable cannot certify an entire curve.

## Reproduction

Use a separate copy of this complete workspace to preserve the supplied results. Run the following commands in that copy. The worker count controls simultaneous solves. Start with one worker on a memory-constrained machine. The frequency scan is the most expensive calculation. For a full recomputation, use a fresh copy. To redraw its figure from the supplied arrays, append --plot-only to the command for C-16.

~~~sh
uv sync --frozen
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 WORKERS=1
uv run --frozen python hooks/track_run.py --study 'Charge dispersion and coupling calibration' --claim C-01 -- scripts/01_bands.py
uv run --frozen python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-02 -- scripts/matched.py
uv run --frozen python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-02 -- scripts/02_floquet.py
uv run --frozen python hooks/track_run.py --study 'Offset charge and the frequency survey' --claim C-03 -- scripts/03_survey.py
uv run --frozen python hooks/track_run.py --study 'Static mixing at a narrow crossing' --claim C-04 -- scripts/04_crossing.py
uv run --frozen python hooks/track_run.py --study 'Historical gap and dressing criteria' --claim C-05 -- scripts/05_limits.py
uv run --frozen python hooks/track_run.py --study 'Resonator frequency separation and dressing' --claim C-06 -- scripts/06_pull.py
uv run --frozen python hooks/track_run.py --study 'Coherent photon statistics' --claim C-07 -- scripts/07_tail.py
uv run --frozen python hooks/track_run.py --study 'Photon addition at the four-photon resonance' --claim C-08 -- scripts/08_exchange.py
uv run --frozen python hooks/track_run.py --study 'Ionization across offset charges' --claim C-09 -- scripts/09_survey.py
uv run --frozen python hooks/track_run.py --study 'Charge tuning of the four-photon resonance' --claim C-16 -- scripts/10_charges.py
uv run --frozen python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-11 -- scripts/11_modes.py
uv run --frozen python hooks/track_run.py --study 'Ionization across offset charges' --claim C-09 -- scripts/12_basis.py
uv run --frozen python hooks/track_run.py --study 'Ionization across offset charges' --claim C-09 -- scripts/13_zoom.py
uv run --frozen python hooks/track_run.py --study 'Photon addition at fixed charge' --claim C-14 -- scripts/14_order.py
uv run --frozen python hooks/track_run.py --study 'Resonator frequency separation and dressing' --claim C-15 -- scripts/15_contrast.py
uv run --frozen python hooks/track_run.py --study 'Photon addition at uncontrolled offset charge' --claim C-16 -- scripts/16_window.py
uv run --frozen python hooks/track_run.py --study 'Offset charge and the frequency survey' --claim C-03 -- scripts/17_refinement.py
uv run --frozen python hooks/track_run.py --study 'Multiphoton resonances across the design band' --claim C-18 -- scripts/18_drive.py
~~~

The [coherent-state illustration](illustrations/coherent.png) follows directly from the Poisson law in A-07. Run [draw_illustrations.py](../operator/draw_illustrations.py) with the reference Python environment to redraw it and the dressing comparison in C-06. The latter uses the saved branch index in the historical dataset named `fock_index`. The plot labels that index as an addition step to distinguish it from the photon count. The archived occupancy calculation uses separate, historical cutoffs.

These commands replay the numerical work from the preserved inputs. Replays also produce the preliminary plots for calculations 10, 12, 13 and 17. Only their numerical results enter the edited comparison. They leave the original historical search and the editorial graph reconstruction outside the replay. To verify a clean checkout, run [verify_arrays.py](../operator/verify_arrays.py) in the repository environment. To regenerate the self-contained reader, run [build_reader.py](../operator/build_reader.py) with Pandoc, h5py, NumPy and PyYAML installed.
