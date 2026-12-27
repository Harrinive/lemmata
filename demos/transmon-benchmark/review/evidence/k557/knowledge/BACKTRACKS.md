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


## [BT-001] Textbook Dispersive / Duffing $n_{\mathrm{crit}}$ Heuristic for High-Power Readout

- **Ruled out:** Using $n_{\mathrm{crit}} = \Delta^2 / (4 g^2)$ or a truncated Duffing/Kerr oscillator ($H_{\mathrm{Duff}}/h = f_{01}\hat{b}^\dagger\hat{b} + \frac{\alpha}{2}\hat{b}^\dagger\hat{b}^\dagger\hat{b}\hat{b}$) to certify readout stability for the $E_J/E_C = 50$ transmon. At $f_r = 7.0\text{ GHz}$ ($n_{\mathrm{crit}} = 71.93$), the Duffing model misses all above-barrier multiphoton resonances ($P_{\ge 3}^{(1)} < 1\%$ through $\bar{n} = 36.0$) and underpredicts $|\chi(0)|$ by $20\text{–}31\%$ for $f_r \in [7.0, 8.0]\text{ GHz}$, while the exact cosine transmon develops a $\ge 0.5\text{ MHz}$ avoided crossing in $|1\rangle$ at $\bar{n} = 7.5$ ($10.4\%$ of $n_{\mathrm{crit}}$).
- **Reconsider when:** Only at ultra-low drive power ($\bar{n} \lesssim 1\text{–}2$ photons) far from any multiphoton crossing and after replacing harmonic matrix elements with exact cosine dipole elements $g_{jk}$.

```yaml backtrack
id: BT-001
title: Textbook Dispersive / Duffing n_crit Heuristic for High-Power Readout
regime:
  EJ_over_EC:
    min: 50
    max: 50
  n_bar:
    min: 2.5
hypothesis: "Readout remains safe well below n_crit = Delta^2/(4 g^2) and is captured by a Duffing oscillator."
reason_ruled_out: "Duffing omits the finite cosine barrier (25.27 GHz) and GHz-scale above-barrier charge dispersion, missing |1><->|6> and |1><->|8> MIST crossings that exceed 0.5 MHz at n_bar = 7.5 (10.4% of n_crit = 71.9 at 7.0 GHz)."
evidence_refs:
  - "runs/stage2_floquet_7ghz.h5#/results/cos_max_gap1_mhz"
  - "runs/stage2_floquet_7ghz.h5#/results/duff_p_ge3_1"
reconsider_when: "Full cosine-potential Floquet or quantized cQED modeling is used instead of Duffing."
```

## [BT-002] Single-Offset-Charge ($n_g = 0$) Stability Certification at $E_J/E_C = 50$

- **Ruled out:** Checking high-power readout stability only at a fixed offset charge such as $n_g = 0$ based on the small qubit charge dispersion ($\epsilon_1 = 11.1\text{ kHz}$). At $f_r = 7.0\text{ GHz}$, $n_g = 0$ stays free of $>1\%$ high-level leakage up to $\bar{n} = 41.0$, missing the $|1\rangle \leftrightarrow |6\rangle$ ($n_g^* \in [0.393, 0.499]$) and $|1\rangle \leftrightarrow |8\rangle$ ($n_g^* \in [0.283, 0.308]$) MIST sheets that exceed $0.5\text{ MHz}$ already at $\bar{n} = 7.5$ and $9.0$ and $1.0\text{ MHz}$ at $\bar{n} = 12.5$ and $13.0$.
- **Reconsider when:** Active charge-offset stabilization is implemented AND verified to avoid all continuous sheets $n_g^*(\bar{n})$ (practically impossible over long times due to quasiparticle parity jumps and slow charge drift).

```yaml backtrack
id: BT-002
title: Single-Offset-Charge (n_g = 0) Stability Certification at E_J/E_C = 50
regime:
  EJ_over_EC:
    min: 50
    max: 50
  n_g:
    min: 0.0
    max: 0.0
hypothesis: "Offset charge n_g is negligible for high-power readout at E_J/E_C = 50 because epsilon_1 = 11.1 kHz."
reason_ruled_out: "Above-barrier levels j >= 6 have 1.7-5.7 GHz charge dispersion, sweeping MIST avoided crossings across the full n_g in [0, 0.5] Brillouin zone and lowering the 0.5 MHz ceiling at 7.0 GHz from n_bar > 41 (at n_g=0) to n_bar = 7.0."
evidence_refs:
  - "runs/stage2_floquet_7ghz.h5#/results/sheets_j1"
  - "runs/stage2_floquet_7ghz.h5#/results/cos_ng0_pge3_1"
reconsider_when: "Full continuous n_g in [0, 0.5] resonance-sheet detection and bisection is performed."
```


## [BT-003] Below-Qubit Ladder-Resonance Band ($f_r \in [4.0, 4.75]\text{ GHz}$)

- **Ruled out:** Placing the readout resonator in $f_r \in [4.0, 4.75]\text{ GHz}$ (below $f_{01} = 5.304\text{ GHz}$). Because negative anharmonicity stacks higher transmon transitions directly below $f_{01}$ ($f_{12} = 4.982$, $f_{23} = 4.622$, $f_{34} = 4.149$, $f_{45} = 3.919\text{ GHz}$), both multi-step ladder MIST resonances ($\bar{n}_{\mathrm{safe}} \le 2.5$ across almost all of $4.05\text{–}4.75\text{ GHz}$, hitting $0.0$ at $4.4\text{ GHz}$) and strong off-resonant $|1\rangle \to |2\rangle$ dressing ($1 - P_1^{(1)} = 27.8\%$ at $\bar{n} = 11.5$ even on the narrow $4.0\text{ GHz}$ peak, capping $\bar{n}_{\mathrm{op}} \le 3.5$) collapse QND readout alongside poor bare Purcell $T_{1,P} \le 7.3\,\mu\text{s}$.
- **Reconsider when:** Moving far below the transmon ladder to $f_r \le 3.4\text{ GHz}$ (secondary low-Purcell alternative, though still dressing-limited and $2.6\times$ slower than the primary above-qubit window).

```yaml backtrack
id: BT-003
title: Below-Qubit Ladder-Resonance Band (4.0-4.75 GHz)
regime:
  f_r_GHz:
    min: 4.0
    max: 4.75
hypothesis: "Detuning the resonator 0.6-1.3 GHz below f_01 = 5.304 GHz provides safe dispersive readout."
reason_ruled_out: "Resonator overlaps the descending anharmonic transmon ladder (f_23=4.62, f_34=4.15, f_45=3.92 GHz), causing immediate MIST (n_safe_0p5 <= 2.5 across 4.05-4.75 GHz), severe |1>->|2> dressing (n_op <= 3.5), and bare Purcell T1_P <= 7.3 us."
evidence_refs:
  - "runs/stage3_frequency_landscape.h5#/results/n_safe_0p5"
  - "runs/stage3_frequency_landscape.h5#/results/n_op_combined"
reconsider_when: "Resonator is detuned far below the ladder (f_r <= 3.4 GHz) or above the qubit in the 7.225-7.375 GHz bandgap."
```

## [BT-004] Naive Large-Detuning Above-Qubit Trap ($f_r \in [7.50, 8.85]\text{ GHz}$, especially $8.55\text{–}8.85\text{ GHz}$)

- **Ruled out:** Pushing the readout resonator to very large positive frequency detuning ($f_r \in [7.5, 8.85]\text{ GHz}$, $n_{\mathrm{crit}} = 121\text{–}310$) under the assumption that larger $n_{\mathrm{crit}}$ monotonically increases safe photon number. Across $7.50\text{–}8.40\text{ GHz}$, the 3-photon $|1\rangle \leftrightarrow |7\rangle$ sheet caps $\bar{n}_{\mathrm{safe}}$ to $8\text{–}10$ photons (cutting matched readout speed to $8\text{–}15\text{ MHz}$), and across $8.55\text{–}8.85\text{ GHz}$ the 2-photon $|1\rangle \leftrightarrow |5\rangle$ resonance collapses $\bar{n}_{\mathrm{safe}}$ to $1.0$ photon despite $n_{\mathrm{crit}} \approx 272$.
- **Reconsider when:** Targeting the specific 3-photon $|6\rangle\text{–}|7\rangle$ Mathieu bandgap at $7.225\text{–}7.375\text{ GHz}$ rather than maximizing $|\Delta|$ blindly.

```yaml backtrack
id: BT-004
title: Naive Large-Detuning Above-Qubit Trap (7.50-8.85 GHz)
regime:
  f_r_GHz:
    min: 7.5
    max: 8.85
hypothesis: "Increasing |Delta| above 2.2 GHz raises n_crit > 120-270 and monotonically improves high-power readout headroom."
reason_ruled_out: "3-photon |1><->|7> caps n_safe to 8-10 across 7.5-8.4 GHz, and 2-photon |1><->|5> collapses n_safe to 1.0 photon across 8.6-8.8 GHz despite n_crit = 272."
evidence_refs:
  - "runs/stage3_frequency_landscape.h5#/results/n_safe_0p5"
  - "runs/stage3_frequency_landscape.h5#/results/lim_partner"
reconsider_when: "Operating inside the 3-photon |6>-|7> Mathieu bandgap (7.225-7.375 GHz) or changing E_J/E_C to shift the 2-photon |1><->|5> resonance."
```
