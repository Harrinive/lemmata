"""Stage 3: Offset-charge (n_g) sensitivity of high-power transmon readout ionization.

Maps transmon ionization across the full reduced offset-charge period n_g in [0, 0.5]
and photon number n in [0, 95] at omega_r/2pi = 7.20 GHz (n_crit = 89.9) using:
  1. Full quantized transmon-resonator ED + max-overlap branch tracking (21 n_g slices)
  2. Semiclassical Floquet branch tracking (41 n_g slices)
Identifies the dominant hybridized above-barrier transmon levels (k >= 5) and verifies
convergence across (N_t, N_r) cutoffs at the worst-case offset charge.
"""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == true)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

from __future__ import annotations

import json
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from stage2_model_comparison import (
    E_C_GHZ,
    E_J_GHZ,
    G_01_GHZ,
    OMEGA_R_GHZ,
    bare_transmon_eigensystem,
    first_threshold_crossing,
    run_floquet_branch_analysis,
    run_quantized_branch_analysis,
)


N_NG_QUANT = 21
N_NG_FL = 41
N_MAX_TRACK = 95
N_T_Q = 20
N_R_Q = 140
N_T_FL = 24
M_STEPS_FL = 256
CONV_QUANT_LADDER = [(16, 120), (20, 140), (24, 160)]


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    e_ref, n_ref = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, 0.0, 28)
    w01 = float(e_ref[1] - e_ref[0])
    n01 = float(abs(n_ref[1, 0]))
    g_charge = G_01_GHZ / n01
    delta = w01 - OMEGA_R_GHZ
    n_crit = float(delta ** 2 / (4.0 * G_01_GHZ ** 2))

    ng_q_grid = np.linspace(0.0, 0.5, N_NG_QUANT)
    ng_fl_grid = np.linspace(0.0, 0.5, N_NG_FL)
    n_phot_grid = np.arange(N_MAX_TRACK + 1, dtype=np.float64)
    n_bar_grid = np.linspace(0.0, float(N_MAX_TRACK), 2 * N_MAX_TRACK + 1)

    total_steps = N_NG_QUANT + N_NG_FL + len(CONV_QUANT_LADDER) + 1
    step_i = 0

    # 1. Full quantized ED sweep over 21 n_g slices in [0, 0.5]
    nt_q_map = np.zeros((2, N_NG_QUANT, N_MAX_TRACK + 1), dtype=np.float64)
    pnc_q_map = np.zeros((2, N_NG_QUANT, N_MAX_TRACK + 1), dtype=np.float64)
    phigh_q_map = np.zeros((2, N_NG_QUANT, N_MAX_TRACK + 1), dtype=np.float64)
    chi_q_map = np.zeros((N_NG_QUANT, N_MAX_TRACK), dtype=np.float64)
    n_ion_q = np.full((2, N_NG_QUANT), np.nan, dtype=np.float64)
    n_hyb_q = np.full((2, N_NG_QUANT), np.nan, dtype=np.float64)
    nt_jump_q = np.full((2, N_NG_QUANT), np.nan, dtype=np.float64)
    max_herm_err = 0.0

    for j, ng in enumerate(ng_q_grid):
        step_i += 1
        print(f"[{step_i}/{total_steps}] Quantized ED sweep: n_g={ng:.3f}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, float(ng), N_T_Q)
        q_res = run_quantized_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, N_R_Q, N_MAX_TRACK)
        max_herm_err = max(max_herm_err, float(q_res["herm_err"]))
        nt_q_map[:, j, :] = q_res["nt_branch"][:2]
        pnc_q_map[:, j, :] = q_res["p_noncomp_branch"][:2]
        phigh_q_map[:, j, :] = q_res["p_high_branch"][:2]
        chi_q_map[j, :] = q_res["chi_01"]
        for b in (0, 1):
            dnt = q_res["nt_branch"][b] - float(b)
            n_ion_q[b, j] = first_threshold_crossing(n_phot_grid, dnt, 1.0)
            n_hyb_q[b, j] = first_threshold_crossing(n_phot_grid, dnt, 0.20)
            if np.isfinite(n_ion_q[b, j]):
                idx_ion = int(n_ion_q[b, j])
                nt_jump_q[b, j] = float(np.max(q_res["nt_branch"][b, idx_ion:min(idx_ion + 6, N_MAX_TRACK + 1)]))

    # 2. Semiclassical Floquet sweep over 41 n_g slices in [0, 0.5]
    nt_fl_map = np.zeros((2, N_NG_FL, n_bar_grid.size), dtype=np.float64)
    n_ion_fl = np.full((2, N_NG_FL), np.nan, dtype=np.float64)
    max_unitarity_err = 0.0

    for j, ng in enumerate(ng_fl_grid):
        step_i += 1
        if j % 5 == 0 or j == N_NG_FL - 1:
            print(f"[{step_i}/{total_steps}] Floquet n_g sweep: n_g={ng:.3f}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, float(ng), N_T_FL)
        res = run_floquet_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, n_bar_grid, M_STEPS_FL)
        max_unitarity_err = max(max_unitarity_err, float(res["unitarity_err"]))
        nt_fl_map[:, j, :] = res["nt_avg"]
        for b in (0, 1):
            dnt = res["nt_avg"][b] - float(b)
            n_ion_fl[b, j] = first_threshold_crossing(n_bar_grid, dnt, 1.0)

    # 3. Quantized multi-cutoff convergence at worst-case n_g (minimum quantized n_ion across branches 0 and 1)
    q_comb = np.fmin(
        np.where(np.isfinite(n_ion_q[0]), n_ion_q[0], 999.0),
        np.where(np.isfinite(n_ion_q[1]), n_ion_q[1], 999.0),
    )
    worst_j = int(np.argmin(q_comb))
    ng_worst = float(ng_q_grid[worst_j])
    worst_branch = 0 if (np.isfinite(n_ion_q[0, worst_j]) and (not np.isfinite(n_ion_q[1, worst_j]) or n_ion_q[0, worst_j] <= n_ion_q[1, worst_j])) else 1

    conv_worst_nion: list[float] = []
    conv_worst_nt_after: list[float] = []
    n_ion_ref_idx = int(min(q_comb[worst_j] + 2, N_MAX_TRACK)) if q_comb[worst_j] < 999 else 50
    for n_t_c, n_r_c in CONV_QUANT_LADDER:
        step_i += 1
        print(f"[{step_i}/{total_steps}] Quantized convergence at worst n_g={ng_worst:.3f}, N_t={n_t_c}, N_r={n_r_c}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, ng_worst, n_t_c)
        q_c = run_quantized_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, n_r_c, N_MAX_TRACK)
        max_herm_err = max(max_herm_err, float(q_c["herm_err"]))
        conv_worst_nion.append(
            first_threshold_crossing(n_phot_grid, q_c["nt_branch"][worst_branch] - float(worst_branch), 1.0)
        )
        conv_worst_nt_after.append(float(q_c["nt_branch"][worst_branch, n_ion_ref_idx]))

    step_i += 1
    print(f"[{step_i}/{total_steps}] Saving HDF5 datasets and charge-sensitivity figure", flush=True)

    # Save HDF5
    h5_path = runs_dir / "stage3_charge_sensitivity.h5"
    with h5py.File(h5_path, "w") as hf:
        hf.attrs["omega_r_GHz"] = OMEGA_R_GHZ
        hf.attrs["n_crit"] = n_crit
        hf.attrs["ng_worst"] = ng_worst
        hf.attrs["worst_branch"] = worst_branch
        hf.create_dataset("ng_q_grid", data=ng_q_grid)
        hf.create_dataset("n_phot_grid", data=n_phot_grid)
        hf.create_dataset("nt_q_map", data=nt_q_map)
        hf.create_dataset("p_noncomp_q_map", data=pnc_q_map)
        hf.create_dataset("p_high_q_map", data=phigh_q_map)
        hf.create_dataset("chi_q_map_GHz", data=chi_q_map)
        hf.create_dataset("n_ion_q", data=n_ion_q)
        hf.create_dataset("n_hyb_q", data=n_hyb_q)
        hf.create_dataset("ng_fl_grid", data=ng_fl_grid)
        hf.create_dataset("n_bar_grid", data=n_bar_grid)
        hf.create_dataset("nt_fl_map", data=nt_fl_map)
        hf.create_dataset("n_ion_fl", data=n_ion_fl)

    # Publication-clean 2-panel heatmap (Quantized ED maps with Floquet threshold overlay)
    plt.rcParams.update({
        "font.size": 10,
        "axes.labelsize": 10.5,
        "axes.titlesize": 11,
        "legend.fontsize": 8.3,
    })
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.7), dpi=200, sharey=True)

    for b, ax in enumerate(axes):
        dnt_img = np.clip(nt_q_map[b] - float(b), 0.0, 7.0)
        im = ax.pcolormesh(
            n_phot_grid, ng_q_grid, dnt_img,
            shading="auto", cmap="inferno", vmin=0.0, vmax=7.0
        )
        valid_q = np.isfinite(n_ion_q[b])
        if np.any(valid_q):
            ax.plot(
                n_ion_q[b, valid_q], ng_q_grid[valid_q],
                "o-", color="#4ade80", mec="#052e16", mew=0.9, ms=5.5, lw=1.6,
                label=r"Quantized ED $n_{\mathrm{ion}}(n_g)$ ($\Delta\langle\hat{N}_t\rangle \geq 1$)"
            )
        valid_fl = np.isfinite(n_ion_fl[b])
        if np.any(valid_fl):
            ax.plot(
                n_ion_fl[b, valid_fl], ng_fl_grid[valid_fl],
                "--", color="#38bdf8", lw=1.5, alpha=0.9,
                label=r"Floquet $n_{\mathrm{ion}}(n_g)$"
            )
        ax.axvline(n_crit, color="#f8fafc", ls="-.", lw=1.3, alpha=0.85, label=rf"$n_{{\mathrm{{crit}}}} = {n_crit:.1f}$")
        if np.any(valid_q):
            w_val = float(np.nanmin(n_ion_q[b]))
            ax.axvline(w_val, color="#facc15", ls=":", lw=1.7, label=rf"Worst-case ED $\min_{{n_g}} n_{{\mathrm{{ion}}}} = {w_val:.0f}$")
        ax.set_xlabel(r"Resonator photon number $n$")
        ax.set_title(rf"Branch $|{b}\rangle$: Quantized ED $\Delta\langle\hat{{N}}_t\rangle = \langle\hat{{N}}_t\rangle - {b}$")
        ax.set_xlim(0, N_MAX_TRACK)
        ax.set_ylim(0.0, 0.5)
        ax.legend(loc="lower left", frameon=True, framealpha=0.90, fontsize=7.9)

    axes[0].set_ylabel(r"Reduced offset charge $n_g$")
    cbar = fig.colorbar(im, ax=axes, shrink=0.95, pad=0.02)
    cbar.set_label(r"Excess transmon excitation $\Delta\langle\hat{N}_t\rangle$")

    fig.suptitle(
        rf"Offset-Charge Sensitivity of Ionization at $\omega_r/2\pi = {OMEGA_R_GHZ:.2f}$ GHz ($E_J/E_C = 50$, $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$)",
        fontsize=11.5, fontweight="bold", y=1.01
    )
    fig_path = runs_dir / "fig3_charge_sensitivity_map.png"
    fig.savefig(fig_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    q_hyb_comb = np.fmin(
        np.where(np.isfinite(n_hyb_q[0]), n_hyb_q[0], 999.0),
        np.where(np.isfinite(n_hyb_q[1]), n_hyb_q[1], 999.0),
    )

    summary = {
        "omega_r_GHz": OMEGA_R_GHZ,
        "n_crit": n_crit,
        "quant_branch0_ng0": float(n_ion_q[0, 0]),
        "quant_branch1_ng0": float(n_ion_q[1, 0]),
        "quant_branch0_min": float(np.nanmin(n_ion_q[0])) if np.any(np.isfinite(n_ion_q[0])) else float("nan"),
        "quant_branch1_min": float(np.nanmin(n_ion_q[1])) if np.any(np.isfinite(n_ion_q[1])) else float("nan"),
        "quant_combined_min": float(np.min(q_comb)) if np.min(q_comb) < 999 else float("nan"),
        "quant_hyb_combined_min": float(np.min(q_hyb_comb)) if np.min(q_hyb_comb) < 999 else float("nan"),
        "quant_frac_ng_ionizing_below_ncrit": float(np.mean(q_comb < n_crit)),
        "ng_worst": ng_worst,
        "worst_branch": worst_branch,
        "nt_after_jump_at_worst": float(nt_jump_q[worst_branch, worst_j]),
        "fl_branch0_min": float(np.nanmin(n_ion_fl[0])) if np.any(np.isfinite(n_ion_fl[0])) else float("nan"),
        "fl_branch1_min": float(np.nanmin(n_ion_fl[1])) if np.any(np.isfinite(n_ion_fl[1])) else float("nan"),
        "n_ion_q_by_ng_b0": [None if np.isnan(x) else float(x) for x in n_ion_q[0]],
        "n_ion_q_by_ng_b1": [None if np.isnan(x) else float(x) for x in n_ion_q[1]],
        "ng_q_grid": [float(x) for x in ng_q_grid],
        "conv_worst_nion": conv_worst_nion,
        "conv_worst_nt_after": conv_worst_nt_after,
        "max_herm_err": max_herm_err,
        "max_unitarity_err": max_unitarity_err,
    }
    (runs_dir / "stage3_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
