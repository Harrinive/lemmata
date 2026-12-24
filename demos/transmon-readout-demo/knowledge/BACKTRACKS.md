# Negative Results & Ruled-Out Regimes (`BACKTRACKS.md`)

Surfaced automatically before new parameter sweeps so agents and researchers do not repeat dead ends.

## [BT-001] Dispersive $n_{\mathrm{crit}}$ and Duffing/Kerr Models for High-Power Readout Safety

- **Ruled out:** Using $n_{\mathrm{crit}} = \Delta^2/(4 g^2)$ or a coupled Duffing/Kerr oscillator to certify transmon readout stability or dispersive shifts at $E_J/E_C = 50$, $g/2\pi = 0.10\text{ GHz}$.
- **Physical failure mode:** Even at $n = 0$ ($\omega_r/2\pi = 7.20\text{ GHz}$), Duffing underestimates $|\chi_{01}|$ by $22.8\%$ ($-1.558\text{ MHz}$ vs. exact cosine $-2.018\text{ MHz}$) because cosine anharmonicity lowers $|\langle 2|\hat{n}|1\rangle|^2 / |\langle 1|\hat{n}|0\rangle|^2$ from $2.0$ to $1.877$. At elevated photon number, Duffing lacks the finite $2E_J$ cosine barrier and above-barrier transition turnaround, completely missing above-barrier ionization well below $n_{\mathrm{crit}}$ (e.g., $n_{\mathrm{ion}}^{(0)} = 57$ at $7.20\text{ GHz}, n_g = 0.15$ vs. $n_{\mathrm{crit}} = 89.9$) while mispredicting spurious early transitions in red-detuned readout ($n = 4$ vs. exact cosine $n = 12$ at $4.50\text{ GHz}$).
- **Reconsider when:** Only for qualitative low-photon estimates ($\bar{n} \ll 10$, well away from resonances) when a $\sim 25\%$ shift error is acceptable; never for high-power MIST/ionization certification.

```yaml backtrack
id: BT-001
title: Dispersive n_crit and Duffing/Kerr Models for High-Power Readout Safety
regime:
  E_J_over_E_C:
    min: 20.0
    max: 100.0
  n_bar:
    min: 10.0
hypothesis: "Coupled Duffing/Kerr oscillator and n_crit = Delta^2/(4 g^2) certify safe high-power dispersive readout."
reason_ruled_out: "Duffing misses chi_01(0) by 22.8% (matrix-element suppression) and misses finite-barrier above-barrier ionization occurring well below n_crit (e.g. n=42-57 vs n_crit=89.9 at 7.20 GHz)."
evidence_refs:
  - "runs/stage2_model_comparison.h5#/quantized_ng15/nt_branch"
  - "runs/stage2_model_comparison.h5#/quantized_duffing/nt_branch"
  - "runs/fig2_model_comparison_branches.png"
reconsider_when: "Full cosine-potential transmon Hamiltonian is used with at least N_t >= 16 bare levels (verified by multi-cutoff convergence)."
```

## [BT-002] Fixed $n_g = 0$ (or Symmetry-Point-Only) Ionization Checks at $E_J/E_C = 50$

- **Ruled out:** Evaluating transmon readout stability at $n_g = 0$ alone (or only at symmetry points $n_g \in \{0, 0.5\}$) based on the small bare qubit charge dispersion ($\epsilon_{01}/h = 11.1\text{ kHz}$).
- **Physical failure mode:** Levels $k \ge 5$ sit near or above the cosine barrier ($+E_J$) and disperse by $0.49\text{–}3.23\text{ GHz}$ across $n_g \in [0, 0.5]$. Moreover, $n_g \in \{0, 0.5\}$ enforce parity selection rules that hide multiphoton transitions active at intermediate $n_g$. At $\omega_r/2\pi = 7.20\text{ GHz}$, both $n_g = 0$ and $n_g = 0.5$ appear clean up to $n = 95$, yet $33\%$ of intermediate $n_g$ values ionize below $n_{\mathrm{crit}} = 89.9$, down to $n = 42$ ($|0\rangle$, $n_g = 0.175$) and $n = 64$ ($|1\rangle$, $n_g = 0.400$).
- **Reconsider when:** Offset charge is actively stabilized/measured in real time, or worst-case safety is certified across a dense grid over $n_g \in [0, 0.5]$.

```yaml backtrack
id: BT-002
title: Fixed n_g = 0 (or Symmetry-Point-Only) Ionization Checks at E_J/E_C = 50
regime:
  E_J_over_E_C:
    max: 80.0
  n_g_sampling:
    points: 1
hypothesis: "Because bare eps_01/h = 11.1 kHz at E_J/E_C = 50, checking readout ionization at n_g = 0 suffices."
reason_ruled_out: "Above-barrier levels k >= 5 have GHz charge dispersion and broken parity at intermediate n_g, collapsing n_ion from >95 at n_g=0,0.5 down to n=42 at n_g=0.175 (7.20 GHz)."
evidence_refs:
  - "runs/stage3_charge_sensitivity.h5#/nt_q_map"
  - "runs/stage3_charge_sensitivity.h5#/n_ion_q"
  - "runs/fig3_charge_sensitivity_map.png"
reconsider_when: "Sweep n_g densely over [0, 0.5] (including interior non-symmetry points) and report worst-case min_{n_g} n_safe."
```
