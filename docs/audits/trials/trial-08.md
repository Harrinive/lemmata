# Trial 8 corrections and replay

The goal was to reproduce the Trial 8 failures, preserve the original results and test the fixes before four independent Trial 9 runs. Commit `fc7947d` preserved the original tracked files. The [completed demo](../../../demos-and-benchmarks/transmon-readout/demo) also includes all four data files and the four verification records cited by the claims. These records use a relative path to the conventions file with updated checksums. Two interrupted attempts are marked stale in the saved progress records so that the viewer can distinguish them from the completed retries. The run log, measurements and tolerances are unchanged. The corrections below take precedence over the quoted bounds in that snapshot.

## The charge grid missed large static mixing

**The claim that $P_{\ge3}\le 0.26\%$ for every offset charge is false** (C-07 and C-13). The [certification script](../../../demos-and-benchmarks/transmon-readout/demo/scripts/stage4_quantized_ed_certification.py#L296-L299) took population maxima on 51 points with $\Delta n_g=0.01$. It refined avoided crossings for a different observable, the energy gap. A gap smaller than an engineering threshold can still produce two strongly mixed stationary states at its center.

I independently diagonalized the following Hamiltonian in the charge and photon number basis, with ordinary frequencies in GHz.

$$
H/h = 1.12(\hat N-n_g)^2-14\cos\hat\phi
       +f_r a^\dagger a+0.09192859533(\hat N-n_g)(a+a^\dagger).
$$

Here $\hat N$ counts Cooper pairs. The coupling corresponds to $g_{01}/(2\pi)=0.10$ GHz at $n_g=0$. For each saved candidate, I minimized the squared energy gap locally and projected each state of the pair onto the subspace of bare transmon levels $j\ge3$, summing over all photon numbers. Both eigenstates have large weight in this subspace, so swapping the branch labels does not restore the bound.

| $f_r$ (GHz) | Initial branch | Photons | Refined $n_g$ | Gap (MHz) | $P_{\ge3}$ of the two eigenstates |
|---:|---:|---:|---:|---:|---:|
| 7.200 | 1 | 15 | 0.39268189 | 0.27691 | 49.99%, 50.11% |
| 7.250 | 1 | 15 | 0.41628296 | 0.14354 | 49.99%, 50.10% |
| 7.300 | 0 | 15 | 0.16572223 | 0.16437 | 50.01%, 49.99% |
| 7.375 | 0 | 17 | 0.12124299 | 0.22884 | 49.99%, 50.01% |

Raising the charge cutoff from $|N|\le18$ to $24$ and the photon basis from 47 to 65 states changed each listed gap by less than $10^{-6}$ MHz and each probability by less than $3\times10^{-6}$ in absolute units. This is a set of counterexamples. It does not establish an exhaustive map of all crossings. The static admixture also cannot predict the transition probability during a pulse. Any 10% bare-state mixing ceiling based on medians or smooth dressing must retain that qualifier.

At 7.375 GHz and 35 photons a further local minimization near $n_g=0.08832199$ gave **0.96955 MHz** with both 67 and 85 photon states. The archived maximum below 1 MHz was 0.82443 MHz. This extra crossing alone leaves the 1 MHz threshold index unchanged.

## Corrections from the archived arrays

| Claim | What the data support |
|---|---|
| C-02 | The magnitude of the rotating-wave Duffing pull falls short of exact diagonalization by 15.85% to 37.69% on the 6.5 to 9 GHz grid. The 22.1% lower endpoint applies from 7 GHz. |
| C-04 | At 7 GHz and 13 mean photons, the gap from level 1 to 6 is 1.063 MHz, slightly larger than the 1.012 MHz gap from 1 to 8. |
| C-05, C-11 | The sampled 1 MHz ceiling is 10 photons at 8.775 GHz, 7 at 8.800 GHz and 5 at 8.850 GHz. A single ceiling of one or two photons over the whole interval omits those exceptions. |
| C-06 | At 7.3 GHz the incremental pull has magnitude 1.820 MHz for the step from 15 to 16 photons and 1.818 MHz for the step from 16 to 17. |
| C-07, C-15 | The 1 MHz ceiling at 7.375 GHz falls from 36 semiclassical photons to 35 in the quantized calculation. The direction of the shift varies. |
| C-12 | The excited branch reaches the limit strictly earlier at 114 of 137 blue-detuned frequencies (83.2%). Counting three ties gives 85.4%. |

The Stage 4 convergence record checks selected quantities at 15 photons. It cannot certify every claimed boundary at other photon numbers. The updated instructions call for separate checks of each reported extremum, including weak crossings.

## Replay with revision `494e011`

- All four studies returned to chronological order with one effective run apiece and passing health. The two abandoned processes no longer appear active. The four current checks passed. Two older checks remain available as history.
- All 254 datasets opened and serialized as strict JSON. The browser identified 24 coordinate datasets and inferred at least one axis for 70 of the other 230 arrays. Only 51 of those 230 had a name for every dimension. Missing coordinates in the archive still limit interpretation.
- The graph has 19 claims and 30 edges. It reports a cycle between the mechanism and operating-window sections despite an acyclic claim graph. The original assignments remain available for inspection.
- The new browser checks exercised the initially hidden map, growth after Fit, manual navigation, automatic detail selection, numeric ranges, section order and long filenames. The historical five-study regression tests use a separate fixture when the demo has changed. They do not certify these four studies.

The Python suite passed with four skips. Six browser regression programs passed, and both interactive fixtures passed 25 checks each. The release-readiness scan flagged 12 pre-existing absolute paths in five older audit documents. None of those documents went into the trial distribution.
