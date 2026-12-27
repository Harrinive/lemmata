# Exploring the readout result

Open [Readout.html](Readout.html) for a self-contained reading copy. It includes the [answer](answer.md), the nine-frequency comparison, all claim notes and all seven figures. The **Compare limits** tab lets you change the interpretation of 100 MHz and the resonator frequency. It reads precomputed samples. Its dressing column shows the independent 21-charge calculation for comparison with the 101-charge decision.

Open the directory itself in Lemmata for the native Knowledge Map and Compute Matrix. With Lemmata installed, the standalone viewer also opens from the directory with the following command.

~~~sh
lemmata view .
~~~

Keep this completed workspace separate from the blank seed given to new researchers. It contains the worked answer.

## Knowledge Map

The map has 18 claims in three sections. The six core results form a connected argument. Select a section title and switch to Micro to read each slide. Double-click a claim to inspect the notes and sources. The initial whole-map view is compact.

| Section | What to inspect |
|---|---|
| Charge and resonances | Compare the growth of charge dispersion with the driven oscillator control. The fixed-charge hypothesis is refuted by the frequency scan. |
| Quantized spectrum | Compare the population exchange at a narrow avoided crossing with the two separate photon cutoffs. Open the dressing definition to see why the sum over photon states matters. |
| Readout Stability | Compare the signed frequency pull with state dressing, then trace the conversion from Fock index to coherent mean. The pulse question remains open. |

The seven numerical claims retain proposed status. Passing numerical checks indicate reproducible checks within a model. Model validity and experimental performance require separate judgment.

## Compute Matrix

Each row below leads to a saved study in order. Use **Studies** to switch and **Data** to browse the arrays. The frequency axes are sampled coordinates. Colors between samples carry no additional certification.

| Study | Suggested inspection | Origin |
|---|---|---|
| 1. Charge dispersion | [Excitation bands](runs/01_bands.h5) with level and charge axes. Compare with the basis ladder. | Fresh charge diagonalization checked against a saved spectrum after aligning the energy origin. |
| 2. Multiphoton resonances | Open **Runs** for the [Duffing](runs/02_control.h5) and [cosine](runs/02_floquet.h5) controls. Both contain the same mean-photon axis and the observable **upper_weight**. The cosine value is the largest over 101 charges, while the oscillator lacks a charge coordinate. | Fresh matched Duffing basis sweep, archived Floquet scan, fresh midpoint evolution at the limiting doublet. |
| 3. Offset charge | Compare [zero-charge and charge-refined limits](runs/03_survey.h5). Points at the scan cap are lower bounds. | Saved 111-point positive-detuning subset of a wider Floquet survey. |
| 4. Narrow crossing | Open the [upper and lower eigenstate weights](runs/04_crossing.h5). | Fresh shift-invert diagonalization in Cooper-pair and photon bases. |
| 5. Photon cutoffs | Compare [both calibrations](runs/05_limits.h5) at the same nine frequencies. The level and product deficits refer to the 7.26 GHz diagnostic with 25 photons. | Archived full photon ladders plus fresh independent checks of the limiting branches and a separate two-point comparison. |
| 6. Cavity pull | Compare [dressing and loss of pull](runs/06_pull.h5). | Archived 7.26 GHz spectrum with 151 charges and 72 photon states. |
| 7. Coherent statistics | Inspect [the tail surface](runs/07_tail.h5) and its direct finite sums. | New probability calculation based on study 5. |

In study 2, choose the cosine file and open **cosine_upper_weight** for an offset-charge versus mean-photon heatmap. Open **period_propagator** and switch among magnitude, phase, real and imaginary parts. This matrix acts on 16 bare levels over one drive period. It describes a periodic Hamiltonian. It does not simulate a readout pulse.

## Evidence and scope

The [input manifest](Sources.md) separates the preserved data from the newly computed arrays. The archived solvers live under [sources](sources/). The [current calculations](scripts/) read those inputs and save dimensioned arrays under [runs](runs/). All results are local. For portability, the eight verification records use a workspace-relative path to the conventions file. Their checksums were recomputed after this change. The inputs, measured values and tolerances are unchanged. No access to the original cluster is needed for the reader.

- At 7 GHz the independent midpoint calculation uses 256, 512, 1024 and 2048 steps per period. The final gap differs from the archived result by less than 1 Hz.
- At 7.25 GHz the independent narrow-crossing calculation increases the charge cutoff from 14 to 24 Cooper pairs and the photon basis from 43 to 65 states. It uses the charge operator shifted by the offset charge throughout.
- Across the nine samples the baseline uses 14 transmon levels and 70 photon states. The independent local checks use a charge cutoff of 16 and 49 photon states for the gaps. They use 16 transmon levels and 50 photon states for dressing. The local solver searches near each candidate identified by the baseline. Agreement checks the identity and size of the limiting doublet. It cannot exclude all other pairs.
- At a gap cutoff, the reported local minima on each side of the boundary refer to the level-seven partner. At a dressing cutoff, the median is over uniform offset charges for each computational branch. The larger of the two medians sets the decision. The full product-state deficit and reduced level deficit are distinct observables.
- The example threshold on the Poisson tail is a design choice. A different tolerance or a time-dependent question can yield a different recommendation.

## Reproduction

For a numerical replay, use a separate working copy and materialize its locked environment with **uv sync --frozen**. Preserve the original evidence. Run the eight calculations in the order below from the working copy of the complete workspace. This repeats the local calculations using the included inputs. It does not rerun the full historical search.

~~~sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
uv run python hooks/track_run.py --study 'Charge dispersion and coupling calibration' --claim C-01 -- scripts/01_bands.py
uv run python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-02 -- scripts/matched.py
uv run python hooks/track_run.py --study 'Multiphoton resonances at 7 GHz' --claim C-02 -- scripts/02_floquet.py
uv run python hooks/track_run.py --study 'Offset charge and the frequency survey' --claim C-03 -- scripts/03_survey.py
uv run python hooks/track_run.py --study 'Static mixing at a narrow crossing' --claim C-04 -- scripts/04_crossing.py
uv run python hooks/track_run.py --study 'Photon cutoffs under both calibrations' --claim C-05 -- scripts/05_limits.py
uv run python hooks/track_run.py --study 'Cavity pull and state dressing' --claim C-06 -- scripts/06_pull.py
uv run python hooks/track_run.py --study 'Coherent photon statistics' --claim C-07 -- scripts/07_tail.py
~~~
