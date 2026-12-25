# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

## [BT-001] Duffing and Dispersive Approximations for High-Power Above-Qubit Readout

- **Ruled out:** Using the matched Duffing oscillator or constant-$\chi$ dispersive model to predict safe readout photon numbers $\bar{n}$ when $\omega_r > \omega_{01}$ at $E_J/E_C = 50$, $g/2\pi = 0.10\text{ GHz}$.
- **Reconsider when:** Restricting strictly to low-photon perturbative dressing ($\bar{n} \ll \bar{n}_{\mathrm{ion}}$) inside a pre-certified full-cosine ionization-free frequency window.

```yaml backtrack
id: BT-001
title: Duffing and Dispersive Approximations for High-Power Above-Qubit Readout
regime:
  EJ_over_EC:
    min: 40
    max: 60
  omega_r_GHz:
    min: 5.8
    max: 8.6
  n_bar:
    min: 3.0
hypothesis: "A matched Duffing oscillator with identical omega_01, alpha, and g_01 predicts readout stability well below n_crit = Delta^2/(4 g_01^2)."
reason_ruled_out: "Negative Duffing anharmonicity pushes all higher transitions further below omega_r > omega_01 and lacks the finite cosine barrier (25.27 GHz above E_0) and positive-curvature free-rotor bands. At omega_r/2pi = 7.00 GHz (n_crit^(01) = 60.8), the Duffing model predicts zero ionization to n_bar = 80, whereas the full cosine transmon ionizes |1> at n_bar = 3.4 (n_g = 0.40) and n_bar = 31.3 (n_g = 0.50, 3.40 MHz gap)."
evidence_refs:
  - "runs/stage2_floquet_analysis.h5#/cases/wr_7.0GHz/duffing/nt_avg"
  - "runs/stage2_floquet_analysis.h5#/cases/wr_7.0GHz/cosine_ng_0.50/nt_avg"
  - "runs/stage2_floquet_analysis.h5#/wr7_ng_sweep/n_ion_1"
reconsider_when: "Only for low-power perturbative dispersive shifts inside a full-cosine certified window where multiphoton ionization is independently excluded."
```

## [BT-002] Fixed Offset Charge ($n_g = 0$) or Coarse $\Delta n_g \ge 0.02$ Meshes at $E_J/E_C = 50$

- **Ruled out:** Evaluating high-power transmon readout stability at a single offset charge (such as $n_g = 0$) or on a coarse mesh $\Delta n_g \ge 0.02$ under the assumption that $\delta\omega_{01}/2\pi = 11.1\text{ kHz}$ renders $n_g$ negligible.
- **Reconsider when:** Sweeping the full half-period $n_g \in [0, 0.5]$ with $\Delta n_g \le 0.005$ in both Floquet and full quantized circuit-QED diagonalization, paired with avoided-crossing gap classification.

```yaml backtrack
id: BT-002
title: Fixed Offset Charge (n_g = 0) or Coarse Charge Meshes at E_J/E_C = 50
regime:
  EJ_over_EC:
    min: 40
    max: 60
  delta_ng:
    min: 0.02
hypothesis: "Because delta_omega_01 / 2pi = 11.1 kHz at E_J/E_C = 50, fixing n_g = 0 or sampling coarse delta_n_g = 0.02 certifies high-power readout stability."
reason_ruled_out: "Near- and above-barrier levels (j >= 5) disperse by 0.49-5.72 GHz with slopes |dE_j/dn_g| = 5.0-12.0 GHz. At omega_r/2pi = 7.00 GHz, n_g = 0 remains un-ionized past n_bar = 80, while n_g = 0.40 ionizes |1> at n_bar = 3.4 (n = 5 in quantized ED). Coarse delta_n_g = 0.02 also aliases across narrow resonances at 7.24 GHz (n_bar = 6.2 needle) and 6.00-6.08 GHz (quantized crossing at n = 5, n_g = 0.175 for 6.00 GHz)."
evidence_refs:
  - "runs/stage1_bare_transmon.h5#/spectrum/level_disp_ghz"
  - "runs/stage2_floquet_analysis.h5#/wr7_ng_sweep/n_ion_1"
  - "runs/stage4_window_certification.h5#/window1_floquet/n_p3_05"
  - "runs/stage4b_ed_fine_check.h5#/wr_6.00GHz/n_ed_p3_05"
reconsider_when: "Active offset-charge stabilization is engineered or full-period sweeps at delta_n_g <= 0.005 with gap-width classification are completed."
```

## [BT-003] Below-Qubit Readout and Large-Detuning 3-Photon Resonance Bands ($\omega_r/2\pi < 4.75\text{ GHz}$, $6.56\text{--}7.12\text{ GHz}$, $7.36\text{--}8.60\text{ GHz}$)

- **Ruled out:** Placing the readout resonator below the transmon ($\omega_r/2\pi \in [3.50, 4.75]\text{ GHz}$) or blindly pushing $\omega_r/2\pi$ into large detunings ($7.36\text{--}8.60\text{ GHz}$) or the $6.56\text{--}7.12\text{ GHz}$ band in order to raise $n_{\mathrm{crit}} = \Delta^2 / (4 g_{01}^2)$.
- **Reconsider when:** Changing transmon parameters ($E_J/E_C$ or $\omega_{01}$) so the 3-photon near-barrier bands $(E_{5,6,7} - E_{0,1})/3$ shift away from the target resonator frequency, or adopting longitudinal / non-transverse readout coupling.

```yaml backtrack
id: BT-003
title: Below-Qubit Readout and Above-Qubit 3-Photon Charge-Band Zones
regime:
  omega_r_GHz:
    min: 3.5
    max: 8.6
  EJ_GHz:
    min: 13.5
    max: 14.5
  EC_GHz:
    min: 0.27
    max: 0.29
hypothesis: "Increasing |Delta| monotonically increases the usable readout photon number via n_crit = Delta^2/(4 g_01^2), or placing omega_r below omega_01 offers comparable high-power readout."
reason_ruled_out: "Below omega_01 (3.50-4.75 GHz), negative anharmonicity places in-well ladder transitions across omega_r, capping safe n_bar at 0.25-13 (rate proxy <= 31 MHz). Above omega_01, 3-photon charge bands |1>+3*omega_r <-> |6> (6.56-7.12 GHz), |1>+3*omega_r <-> |7> (7.36-8.44 GHz), and |0>+3*omega_r <-> |5,6> (7.50-8.89 GHz) collapse worst-case safe n_bar to 1-16 photons even where n_crit^(01) = 100-230, reducing |chi_1|*n_safe by 4-6x compared to the 7.24-7.30 GHz inter-band window."
evidence_refs:
  - "runs/stage3_operating_window_scan.h5#/global_scan/n_safe_sust_p3"
  - "runs/stage3_operating_window_scan.h5#/global_scan/rate_proxy_comb20_mhz"
reconsider_when: "Transmon E_J or E_C is retuned to shift the near-barrier levels j=5..7, or a longitudinal/cloaked readout coupling suppresses multiphoton matrix elements."
```
