# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

<!--
Example entry structure (copy, uncomment the fenced block, and fill in real evidence):

## [BT-001] Under-Resolved Grid at Strong Coupling

- **Ruled out:** Discretization size `N_grid < 64` produces relative observable errors > 1e-2 when `coupling > 2.0`.
- **Reconsider when:** Using adaptive refinement or `N_grid >= 128` verified with a multi-resolution convergence ladder.

# ```yaml backtrack
# id: BT-001
# title: Under-Resolved Grid at Strong Coupling
# regime:
#   coupling:
#     min: 2.0
#   N_grid:
#     max: 64
# hypothesis: "N_grid = 48 suffices across the full parameter sweep."
# reason_ruled_out: "Observables fail to converge within 1e-3 relative tolerance at strong coupling."
# evidence_refs:
#   - "runs/run_0012.h5#/results/observable"
# reconsider_when: "N_grid >= 128 verified via check_convergence_ladder"
# ```
-->

## [BT-001] Using the exchange scale as a charge-independent readout limit

- **Ruled out** — A two-level critical photon number and a charge-independent Duffing ladder suffice to exclude high-state hybridization at large detuning. At 8.70 GHz the two-photon resonance from level 1 to 5 has a 0.613 MHz gap at just two photons. A distinct three-photon resonance mixes above-barrier states. The qubit transition itself changes by only 11 kHz with charge.
- **Reconsider when** — Treat the exchange scale only as a local perturbative diagnostic after resolving the full charge-dependent multilevel spectrum at the chosen frequency and occupation.

```yaml backtrack
id: BT-001
title: Two-level critical number as a charge-independent safety test
regime:
  f_r_GHz:
    min: 8.70
    max: 8.70
  n:
    min: 2
    max: 8
hypothesis: "Far below the exchange scale the logical branches remain weakly mixed at every offset charge."
reason_ruled_out: "Two- and three-photon transitions to charge-dispersive upper bands generate MHz-scale level repulsion."
evidence_refs:
  - "C-FE7C8BF4"
  - "runs/resonance.h5#/pair_gap_MHz"
  - "runs/resonance.h5#/triple_gap_MHz"
reconsider_when: "Check the cosine spectrum including charge, photon number and the displaced resonance centers."
```

## [BT-002] Charge resolution from rank differences alone

- **Ruled out** — A uniform offset-charge mesh with 512 intervals on the symmetry half-period resolves all rank exchanges at 7.25 GHz. It sees 106 of 110 through photon index 13. Opposite changes of rank within a cell cancel, including the five- and ten-photon channels from level 0 at indices 10 and 11.
- **Reconsider when** — Split intervals on small neighboring level separations, cross-check every expected pair and refine in continuous charge.

```yaml backtrack
id: BT-002
title: Uniform charge mesh without local resonance refinement
regime:
  uniform_half_period_intervals:
    max: 512
  f_r_GHz:
    min: 7.25
    max: 7.25
hypothesis: "Counting rank changes on uniform meshes suffices for the joint spectrum."
reason_ruled_out: "Even neighboring rank changes cancel and sampled populations miss narrow splits."
evidence_refs:
  - "C-2DBB565F"
  - "runs/window.h5#/rank"
  - "runs/window.h5#/adaptive_rank"
reconsider_when: "Use the adjacent-level spacing and independently enumerate multiphoton matches."
```
