# Exploring the transmon reference

Open the [offline reader](Readout.html) for the [answer](answer.md), the two coupling choices and all 16 figures. In [Compare](Readout.html#limits), select a frequency and move the photon budget. Compare the number of charges reaching threshold in each basis with the result at a refined resonance. All views use saved data.

For the native Knowledge Map and Compute Matrix, open this directory as a Lemmata workspace in VS Code or run the following command here.

~~~sh
lemmata view .
~~~

Keep the worked example separate from the seed supplied to new researchers. The [graded 0.2 snapshot](../review/records/reference.zip) preserves the original answer and its evaluation.

## Knowledge Map

Eight core claims connect the main argument. The complete graph contains 31 claims and 59 connections. It distinguishes models from the interpretation of their results. Expand a claim for its notes and evidence. Show archived claims to inspect the two refutations and the two replacements.

| Section | What to look for |
|---|---|
| Isolated Transmon | Higher levels acquire a much stronger charge dependence. Calibrate the coupling before applying a two-level estimate. |
| Classically Driven Transmon | Compare the cosine potential and the matched Duffing oscillator. Follow the color through the Floquet gap to see the excited qubit state change branches. |
| Quantized Transmon and Resonator | Read the product-state labels at the ends of each curve. Changing charge at fixed photon labels can exchange the character of the states. An adiabatic return can reverse the mixing. |
| Photon Addition | Hold charge fixed and follow successive eigenstates. Compare parallel assignment with constructing one entire branch first. Examine the narrow peak missed by a coarse grid. |
| Readout Stability | Compare the two resonator frequencies with the charge sensitivity. Which information would a readout pulse supply? |
| Historical Screening Criteria | Inspect the old gap and dressing cutoffs and the Poisson tail. These explain the earlier answer. They cannot determine post-readout transition probabilities. |

The fixed-charge hypothesis and the claim that dressing forces a residual transition are refuted. The branch diagnostic supersedes the original screening assumption. The conditional recommendation supersedes the proposed coherent means. The original calculation remains reproducible. Numerical claims start as proposals. A researcher can accept them after scientific review.

## Compute Matrix

Use **Studies** to switch studies and **Data** to view the selected arrays. The 11 studies contain 17 runs. The table groups calculations by the question they address.

| Question | Saved results |
|---|---|
| How does offset charge change the isolated spectrum? | [Charge bands and coupling calibration](runs/01_bands.h5). |
| What does the classical drive mix? | [Cosine transmon](runs/02_floquet.h5), [matched oscillator](runs/02_control.h5) and [quasienergies and level weights](runs/11_modes.h5). Compare a period average with the mode weights at a fixed drive phase. |
| Where did the candidates come from? | The [historical frequency scan](runs/03_survey.h5) used the 100 MHz charge coefficient alone. The [resonant charge](runs/17_refinement.h5) shifts as the field moves the energy levels. The five blue diamonds motivated the denser nine-frequency comparison under both calibrations. |
| Which states mix at a small gap? | [Charge scan](runs/04_crossing.h5) with product overlaps on both sides of the crossing. |
| Can the branch label change? | [Fixed-charge trajectories](runs/08_exchange.h5) and [assignment comparison](runs/14_order.h5). For each case compare the first qualifying occupation with the minimum along the branch. |
| How often does the grid detect an excitation? | [Baseline grid and threshold variations](runs/09_survey.h5), [larger basis](runs/12_basis.h5) and [local charge refinement](runs/13_zoom.h5). |
| What lies between samples? | [Refined four-photon resonances](runs/10_charges.h5) with direct projections onto both products for both members of each doublet. |
| Can we still distinguish the two resonator frequencies? | [Frequency contrast and dressing](runs/06_pull.h5) for the historical charge calibration. The [step-ten comparison](runs/15_contrast.h5) gives the contrast for both devices at each frequency from the baseline grid. |
| How did the earlier recommendation arise? | [Historical cutoffs](runs/05_limits.h5) and [coherent photon statistics](runs/07_tail.h5). |

## Numerical scope

The [source manifest](Sources.md) distinguishes archived inputs from the [current calculations](scripts/). The interaction uses the shifted charge operator throughout. A Floquet period describes a stationary periodic drive. No calculation propagates a readout pulse through ringdown.

- The survey follows 56 additions for 401 charges, nine candidate frequencies and a separate 7 GHz control. It repeats all 8,020 combinations at 14 × 74 and 18 × 88 transmon and photon basis states. A saved onset of $-1$ means no hit on the tracked sequence. Grid counts include both endpoints with equal weight. They carry no assumed device charge distribution.
- The baseline saves the two nominal thresholds and shifts of half a level in either direction. Across the candidates at a budget of 30 photons, raising the thresholds reduces the maximum count from five to three for the charge calibration and four for the transition calibration. Lowering them raises both counts to six. The samples have insufficient resolution for precise probabilities.
- The 7.26 GHz trajectory uses 20 × 94 states. The file also holds the 18 × 88 survey and the sequence of four basis sizes used to check the early onset. The zoom estimates the interval above threshold from a local interpolation. Its width concerns this one peak.
- The targeted searches resolve one pair at each frequency and calibration. They cannot exclude other resonances. The assignment comparison checks those 18 pairs, the 7.25 GHz doublet with 21 photons on the ground branch and the early excited-branch peak at 7.26 GHz. It does not repeat the entire survey with a different assignment.
- The two independently executed baseline grids gave identical integer-budget counts. The largest difference in a reported branch minimum was below $3\times10^{-7}$ photons. Increasing the basis changes some classifications. A passing convergence check for one observable cannot certify an entire curve.

## Reproduction

Use a separate copy of this complete workspace to preserve the supplied results. Run the following commands in that copy. The worker count controls simultaneous solves. Start with one worker on a memory-constrained machine. The two full surveys dominate the cost.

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
uv run --frozen python hooks/track_run.py --study 'Charge tuning of the four-photon resonance' --claim C-10 -- scripts/10_charges.py
uv run --frozen python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-11 -- scripts/11_modes.py
uv run --frozen python hooks/track_run.py --study 'Ionization across offset charges' --claim C-12 -- scripts/12_basis.py
uv run --frozen python hooks/track_run.py --study 'Ionization across offset charges' --claim C-13 -- scripts/13_zoom.py
uv run --frozen python hooks/track_run.py --study 'Photon addition at fixed charge' --claim C-14 -- scripts/14_order.py
uv run --frozen python hooks/track_run.py --study 'Resonator frequency separation and dressing' --claim C-15 -- scripts/15_contrast.py
uv run --frozen python hooks/track_run.py --study 'Offset charge and the frequency survey' --claim C-17 -- scripts/17_refinement.py
~~~

These commands replay the numerical work from the preserved inputs. They leave the original historical search and the editorial graph reconstruction outside the replay. To verify a clean checkout, run [verify_arrays.py](../operator/verify_arrays.py) in the repository environment. To regenerate the self-contained reader, run [build_reader.py](../operator/build_reader.py) with Pandoc, h5py, NumPy and PyYAML installed.
