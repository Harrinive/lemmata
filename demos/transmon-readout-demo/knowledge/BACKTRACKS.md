# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

## [BT-001] Quartic / Kerr-Duffing Truncation for High-Power Transmon Readout

- **Ruled out:** Both the matched RWA Kerr/Duffing oscillator ($\hat{H}_{\mathrm{Kerr}}/h = \omega_{01}\hat{b}^\dagger\hat{b} + \frac{\alpha}{2}\hat{b}^\dagger\hat{b}^\dagger\hat{b}\hat{b}$) and the raw quartic Taylor expansion ($-E_J\hat{\varphi}^4/24$) fail qualitatively at elevated readout photon numbers ($\bar{n} \gtrsim 10$): Kerr/Duffing exhibits zero $\ge 1\text{ MHz}$ ionization crossings up to $\bar{n} = 100$ across all tested frequencies ($\omega_r/2\pi \in \{4.20, 6.20, 7.00, 7.50\}\text{ GHz}$) because it lacks the finite cosine barrier ($E_J - E_0 = 25.27\text{ GHz}$) and free-rotor levels ($k \ge 6$), and underestimates $|\chi_1(0)|$ by $22$–$28\%$ via harmonic dipole scaling $g_{12} = \sqrt{2}g_{01}$; raw quartic truncation is unbounded below ($E_0$ collapses from $-11.3$ to $-78.2\text{ GHz}$ from $N_{\mathrm{fock}}=15$ to $30$).
- **Reconsider when:** Restricting strictly to low-photon perturbative estimates ($\bar{n} \ll 5$) confined to $\ket{0}$–$\ket{2}$ with exact cosine dipole matrix elements.

```yaml backtrack
id: BT-001
title: Quartic / Kerr-Duffing Truncation for High-Power Transmon Readout
regime:
  EJ_over_EC:
    min: 40.0
    max: 60.0
  n_bar:
    min: 10.0
hypothesis: "A matched Kerr/Duffing or quartic expansion of -E_J cos(phi) predicts high-power readout stability and shifts."
reason_ruled_out: "Misses all multiphoton MIST/ionization crossings up to n_bar=100 (no cosine barrier or free-rotor states), errs by >=2.0 GHz at k=6, underestimates |chi_1(0)| by 28% at 7.0 GHz, and raw -E_J phi^4/24 is unbounded below."
evidence_refs:
  - "runs/stage1_bare_spectrum.h5#/duffing_err_ghz"
  - "runs/stage2a_floquet_models.h5#/wr_7p00/kerr/nt_br1"
  - "runs/stage3_cqed_validation.h5#/bench_7p00_ng0p00/chi1_mhz"
reconsider_when: "Low-photon perturbative checks (n_bar << 5) restricted to {|0>, |1>, |2>} using exact cosine charge matrix elements."
```

## [BT-002] Textbook Critical Photon Number $n_{\mathrm{crit}} = \Delta^2/(4g^2)$ as a Safe Readout Bound

- **Ruled out:** Assuming dispersive readout remains benign well below $n_{\mathrm{crit}} = \Delta^2/(4g^2)$ overestimates safe photon ceilings by $4$–$10\times$: MHz-scale multiphoton ionization hits at $\bar{n} = 13.3$ vs. $n_{\mathrm{crit}} = 71.9$ ($7.00\text{ GHz}$), $\bar{n} = 20.6$ vs. $120.6$ ($7.50\text{ GHz}$), and $\bar{n} = 1.9$ vs. $30.5$ ($4.20\text{ GHz}$), while smooth bare-state mixing $1 - P_1^{(1)}$ already reaches $15.2\%$ at $\bar{n} = 20$ at $7.00\text{ GHz}$.
- **Reconsider when:** Never as a standalone safety criterion; always bound high-power readout with full cosine Floquet and quantized circuit-QED branch analysis across $n_g \in [0, 0.5]$.

```yaml backtrack
id: BT-002
title: Textbook Critical Photon Number n_crit as a Safe Readout Bound
regime:
  EJ_over_EC:
    min: 40.0
    max: 60.0
  g_ghz:
    min: 0.05
    max: 0.15
hypothesis: "Dispersive readout stays well-behaved well below n_crit = Delta^2 / (4 g^2)."
reason_ruled_out: "Multiphoton ionization crossings occur 4x to 10x below n_crit across n_g in [0, 0.5], and intermediate |1><->|2> and |0><->|1> dressing degrades bare |1> fidelity above 10-15% well below n_crit."
evidence_refs:
  - "runs/stage2a_floquet_models.h5#/wr_7p00/cos_ng_0p50/nt_br1"
  - "runs/stage2b_offset_charge_sweep.h5#/wr_7p00/n_safe_1mhz"
  - "runs/stage2b_offset_charge_sweep.h5#/wr_7p50/n_safe_1mhz"
reconsider_when: "Never as a standalone stability limit; use only as a rough two-level perturbative scale."
```

## [BT-003] Fixed $n_g = 0$ or Coarse Offset-Charge Grids ($N_{n_g} \le 51$) at $E_J/E_C = 50$

- **Ruled out:** Evaluating high-power readout only at $n_g = 0$ (where parity forbids even-order transitions and high bands sit at extrema) or on coarse $n_g$ grids misses steep diagonal ionization arcs driven by $0.49$–$4.3\text{ GHz}$ charge dispersion of levels $k = 5$–$8$ ($|dE_k/dn_g|$ up to $9.5\text{ GHz}$). At $7.00\text{ GHz}$, $n_g = 0$ predicts zero $\ge 1\text{ MHz}$ crossings up to $\bar{n} = 80$, whereas the full $n_g \in [0, 0.5]$ sweep plunges to $\bar{n} = 13.32$ ($>6\times$ lower); refining $N_{n_g}$ from $101$ to $201$ lowers the detected $\ge 5\text{ MHz}$ worst case from $58.9$ to $47.8$.
- **Reconsider when:** Active charge-bias stabilization locks $n_g$ within $< 10^{-3}$, or $E_J/E_C$ is large enough that all resonant high-lying levels have $\delta E_k \ll 1\text{ MHz}$.

```yaml backtrack
id: BT-003
title: Fixed n_g = 0 or Coarse Offset-Charge Grids at E_J/E_C = 50
regime:
  EJ_over_EC:
    max: 70.0
  N_ng:
    max: 51
hypothesis: "Because delta E_01 = 11.1 kHz at E_J/E_C = 50, simulating at fixed n_g = 0 (or coarse N_ng <= 51) captures high-power readout thresholds."
reason_ruled_out: "High-lying states k >= 5 disperse by 0.49-4.3 GHz with n_g and break parity at n_g != 0, 0.5; fixed n_g = 0 overestimates worst-case >=1 MHz ceilings by >6x at 7.00 GHz and >31x at 4.20 GHz."
evidence_refs:
  - "runs/stage1_bare_spectrum.h5#/disp_ek_mhz"
  - "runs/stage2b_offset_charge_sweep.h5#/wr_7p00/n_safe_1mhz"
  - "runs/stage2b_offset_charge_sweep.h5#/mesh_convergence_wr7p0/worst_1mhz"
reconsider_when: "Sweeping N_ng >= 101-201 verified by a continuous mesh-resolution ladder, or operating with active offset-charge stabilization."
```

## [BT-004] Below-Qubit Dispersive Readout ($\omega_r < \omega_{01}$) for High-Power Operation

- **Ruled out:** Placing the readout resonator below the transmon ($\omega_r < \omega_{01}$, e.g. $3.5$–$4.7\text{ GHz}$) aligns $\omega_r$ with higher negatively anharmonic transitions ($\omega_{23} = 4.62\text{ GHz}$, $\omega_{34} = 4.15\text{ GHz}$, $\omega_{45} = 3.92\text{ GHz}$), causing smooth resonant ladder climbing ($1 - P_1^{(1)} = 66$–$69\%$, $P_{\ge 3}^{(1)} = 23$–$26\%$ at $\bar{n}=20$ at $4.20\text{ GHz}$ even at $n_g = 0$) and $\ge 1\text{ MHz}$ crossings down to $\bar{n} = 1.9$ photons.
- **Reconsider when:** Operating strictly at ultra-low photon numbers ($\bar{n} \lesssim 2$) or using a qubit with positive anharmonicity.

```yaml backtrack
id: BT-004
title: Below-Qubit Dispersive Readout for High-Power Transmon Operation
regime:
  omega_r_ghz:
    min: 3.5
    max: 4.7
  n_bar:
    min: 3.0
hypothesis: "Below-qubit dispersive detuning (omega_r < omega_01) offers comparable high-power readout stability to above-qubit detuning at the same |Delta|."
reason_ruled_out: "Negative anharmonicity (alpha = -321.8 MHz) brings higher ladder rungs omega_{k,k+1} into near-resonance with omega_r, triggering rapid |1> ladder climbing and >=1 MHz crossings as low as n_bar = 1.9."
evidence_refs:
  - "runs/stage2a_floquet_models.h5#/wr_4p20/cos_ng_0p00/infid1_comp"
  - "runs/stage2b_offset_charge_sweep.h5#/wr_4p20/n_safe_1mhz"
  - "runs/stage3_cqed_validation.h5#/bench_4p20_ng0p50/infid1"
reconsider_when: "Ultra-low-power readout (n_bar <= 2) or qubits with positive anharmonicity."
```
