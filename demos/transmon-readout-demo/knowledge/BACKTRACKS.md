# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

## [BT-001] Textbook RWA Duffing and Two-Level $n_{\mathrm{crit}} = \Delta^2/(4g^2)$ Readout Limit

- **Ruled out:** Using the quartic Duffing approximation or the two-level critical photon number $n_{\mathrm{crit}} = \Delta^2/(4g^2)$ to predict high-power transmon readout stability (or even zero-photon dispersive shift $\chi(0)$ within 20%) at $E_J/E_C = 50$.
- **Reconsider when:** Photon numbers remain deeply perturbative ($\bar{n} \ll 5$) and exact cosine matrix elements ($g_{12}^2/g_{01}^2 = 1.877$) are substituted into $\chi$.

```yaml backtrack
id: BT-001
title: Textbook RWA Duffing and Two-Level n_crit Readout Limit
regime:
  EJ_over_EC: 50
  g01_ghz: 0.10
  n_bar:
    min: 5.0
hypothesis: "A driven Duffing model and n_bar << Delta^2/(4g^2) accurately bound high-power transmon dispersive readout."
reason_ruled_out: "At omega_r/2pi = 7.0 GHz (n_crit = 71.9), the Duffing model stays flat past n_bar = 80 with zero n_g sensitivity, whereas the cosine transmon encounters MIST avoided crossings >= 0.5 MHz at n_bar = 8 (|1><->|6>) and >= 1.0 MHz at n_bar = 13 (|1><->|8>), plus 7.9% smooth bare-state mixing at n_bar = 10. Even at n=0, RWA Duffing mispredicts |chi(0)| by 22-38% above 6.5 GHz."
evidence_refs:
  - "runs/stage1_bare_baseline.h5#/dispersive/chi_ed_n0_ghz"
  - "runs/stage2_floquet_mechanism.h5#/wr_7p0ghz/cos_nt"
  - "runs/stage2_floquet_mechanism.h5#/wr_7p0ghz/crossings/gap_mhz"
reconsider_when: "Using full cosine transmon Hamiltonian with exact above-barrier rotor states."
```

## [BT-002] Single-Offset-Charge ($n_g = 0$ Only) High-Power Readout Certification

- **Ruled out:** Certifying a readout operating point at fixed $n_g = 0$ (or a sparse handful of $n_g$ values without continuous-sheet bisection) under the assumption that $E_J/E_C = 50$ suppresses charge noise.
- **Reconsider when:** Deterministic continuous-$n_g$ resonance-sheet detection and bisection over $n_g \in [0, 0.5]$ is performed.

```yaml backtrack
id: BT-002
title: Single-Offset-Charge (ng=0 Only) High-Power Readout Certification
regime:
  EJ_over_EC: 50
  ng: 0.0
  n_bar:
    min: 8.0
hypothesis: "Because bare |0>-|1> charge dispersion is <= 10.9 kHz at EJ/EC = 50, certifying readout at ng = 0 suffices at high photon number."
reason_ruled_out: "At omega_r/2pi = 7.0 GHz, ng = 0 shows no ionization up to n_bar = 80, whereas continuous-ng bisection finds MIST crossings >= 0.5 MHz at n_bar = 8 (ng = 0.407, |1><->|6>), >= 1.0 MHz at n_bar = 13 (ng = 0.296, |1><->|8>), and full branch ionization at ng = 0.50 by n_bar = 31.2 (|0>) and 37.0 (|1>)."
evidence_refs:
  - "runs/stage1_bare_baseline.h5#/bare/charge_disp_ghz"
  - "runs/stage2_floquet_mechanism.h5#/wr_7p0ghz/crossings/ng_star"
reconsider_when: "Sweeping and bisecting all continuous multiphoton sheets across n_g in [0, 0.5]."
```

## [BT-003] Red-Detuned ($\omega_r < \omega_{01}$) and Two-Photon-Crater ($8.6\text{--}8.85\ \mathrm{GHz}$) High-Power Readout

- **Ruled out:** Placing the readout resonator below the transmon ($\omega_r/2\pi \in [3.50, 4.80]\ \mathrm{GHz}$) or blindly pushing to large blue detuning around $8.60\text{--}8.85\ \mathrm{GHz}$ in hopes of higher safe photon numbers.
- **Reconsider when:** Using a transmon with substantially different $E_J/E_C$ or longitudinal/non-transverse readout coupling that suppresses multiphoton transitions.

```yaml backtrack
id: BT-003
title: Red-Detuned and Two-Photon-Crater High-Power Readout
regime:
  EJ_over_EC: 50
  g01_ghz: 0.10
  omega_r_ghz_red: [3.50, 4.80]
  omega_r_ghz_crater: [8.60, 8.85]
hypothesis: "Negative detuning Delta < 0 performs comparably to positive detuning, and larger blue detuning monotonically increases n_safe."
reason_ruled_out: "Across 3.50-4.80 GHz, median MIST ceiling (Delta_min/h < 1 MHz) is only 2 photons (max combined ceiling 8 photons, max Gamma_m/2pi = 14.9 MHz) because single-photon higher transitions (omega_23..omega_45) sit inside the band and AC Stark shifts pull omega_01 toward omega_r. Above omega_01, n_safe is non-monotonic: it plateaus at 13 photons across 7.95-8.35 GHz and plunges to 1-2 photons across 8.60-8.85 GHz due to two-photon near-barrier resonances (2*omega_r ~ omega_15)."
evidence_refs:
  - "runs/stage3_operating_map.h5#/map/n_safe_1p0"
  - "runs/stage3_operating_map.h5#/map/n_safe_comb"
  - "runs/stage3_operating_map.h5#/map/gamma_m_opt_mhz"
reconsider_when: "Operating in certified blue-detuned sweet-spot bands (e.g., 7.20-7.38 GHz or 7.95-8.35 GHz)."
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
