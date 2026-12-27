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

## [BT-001] Fixing charge at the symmetry point misses multiphoton crossings

At 7 GHz the first sampled 0.50 MHz crossing appears at a mean of 6.5 photons in the charge scan. Fixing charge at zero misses it.

```yaml backtrack
id: BT-001
title: Fixed charge misses the three-photon crossing
regime:
  G_N_MHz: 100
  f_r_GHz: 7
hypothesis: Fixing offset charge at zero preserves the gap cutoff.
reason_ruled_out: An interior charge brings levels one and six into resonance well below the two-level mixing scale.
evidence_refs:
 - runs/02_floquet.h5#/results/avoided_gap
 - runs/03_survey.h5#/results/zero_charge_limit
reconsider_when: Restricting the device to measured offset charges far from these resonances.
```

## [BT-002] Weak gaps do not bound static admixture uniformly

A subthreshold resonance in the quantized spectrum produces a large peak between uniform charge samples.

```yaml backtrack
id: BT-002
title: Small gap with large mixing
regime:
  f_r_GHz: 7.25
  G_N_MHz: 100
  photon_number: 21
hypothesis: A gap smaller than 0.50 MHz guarantees less than one percent admixture of transmon levels three and higher.
reason_ruled_out: Both eigenstates carry about half their weight in higher levels at the crossing center.
evidence_refs:
 - runs/04_crossing.h5#/results/lower_high_weight
 - runs/04_crossing.h5#/results/charge_center
reconsider_when: The measured charge distribution excludes the resonant interval or the criterion concerns a specified quantile.
```
