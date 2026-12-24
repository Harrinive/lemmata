# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

## [BT-001] Under-Resolved Transmon Hilbert-Space Truncation ($N_t \leq 10$)

- **Ruled out:** Truncating the driven transmon Floquet basis to $N_t \leq 10$ bare eigenstates misses unconfined-state multi-photon resonances or severely misplaces the ionization threshold $\bar{n}_{\mathrm{ion}}$. At $\omega_d/2\pi = 7.0\text{ GHz}$ and $n_g = 0.45$, $N_t = 6$ misses the $|1\rangle \leftrightarrow |6\rangle$ transition entirely and $N_t = 8$ shifts $\bar{n}_{\mathrm{ion}}$ from $27.5$ to $46.0$ ($+67\%$ error); at $n_g = 0.30$, even $N_t = 10$ misses the 4-photon $|1\rangle \leftrightarrow |8\rangle$ resonance at $\bar{n} = 7.75$ because the AC Stark shift of $|8\rangle$ requires virtual coupling to $|9\rangle$–$|11\rangle$.
- **Reconsider when:** Using $N_t \geq 16$ (recommended $N_t = 22$–$30$ from a $n_{\mathrm{cut}} \geq 45$ charge basis) verified by a multi-cutoff convergence ladder.

```yaml backtrack
id: BT-001
title: Under-Resolved Transmon Hilbert-Space Truncation (N_t <= 10)
regime:
  N_t:
    max: 10
  n_bar:
    min: 5.0
hypothesis: "Keeping N_t = 6 to 10 transmon levels suffices for high-power dispersive readout simulations at E_J/E_C = 50."
reason_ruled_out: "Unconfined levels above the cosine barrier (+E_J, k >= 6) and their virtual AC Stark partners (k = 9..14) drive multi-photon ionization; N_t <= 10 misses resonances or shifts n_ion by > 60%."
evidence_refs:
  - "runs/03_ng_map_and_quantized/ng_map_and_quantized_7GHz.h5#/map/N_t_branch1"
  - "runs/03b_broad_resonance_7GHz/broad_resonance_ng045.h5#/floquet/N_t"
reconsider_when: "N_t >= 16 verified with multi-cutoff Floquet convergence (N_t = 16, 22, 26, 30)"
```

## [BT-002] Fixed $n_g = 0$ Evaluation of Driven Transmon Stability

- **Ruled out:** Evaluating high-power readout stability at fixed offset charge $n_g = 0$ alone—based on negligible bare qubit charge dispersion ($\Delta\omega_{01}/2\pi = 11.1\text{ kHz}$ at $E_J/E_C = 50$)—produces false stability predictions. At $n_g = 0$, exact dynamical parity symmetry $(t \to t + T/2, \hat{n} \to -\hat{n})$ forbids all multi-photon transitions with $(j - k) \not\equiv m \pmod 2$, while omitting the $1.7$–$6\text{ GHz}$ charge dispersion of unconfined levels ($k \geq 6$). At $\omega_d/2\pi = 7.0\text{ GHz}$, $n_g = 0$ shows no ionization below $\bar{n} = 150$, completely missing catastrophic ionization at $\bar{n} = 27.5$ ($n_g = 0.45$) and narrow resonances down to $\bar{n} = 7.75$ ($n_g = 0.30$).
- **Reconsider when:** Never for uncontrolled-charge transmons; always sweep $n_g \in [0, 0.5]$ and design to the worst-case bound unless active offset-charge stabilization is explicitly present.

```yaml backtrack
id: BT-002
title: Fixed n_g = 0 Evaluation of High-Power Transmon Readout
regime:
  EJ_over_EC:
    min: 30.0
    max: 100.0
  n_g_fixed: 0.0
hypothesis: "Because bare |0>-|1> charge dispersion is ~11 kHz at E_J/E_C = 50, simulating at n_g = 0 accurately predicts high-power readout limits."
reason_ruled_out: "Dynamical parity at n_g = 0 forbids half of multi-photon transitions and ignores 1.7-6 GHz charge dispersion of unconfined levels k >= 6, overestimating safe photon number by > 5x."
evidence_refs:
  - "runs/03_ng_map_and_quantized/ng_map_and_quantized_7GHz.h5#/map/n_ion_1"
  - "runs/03_ng_map_and_quantized/charge_sensitivity_map_7GHz.png"
reconsider_when: "Full sweep over n_g in [0, 0.5] is performed (or active charge locking is verified)"
```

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
