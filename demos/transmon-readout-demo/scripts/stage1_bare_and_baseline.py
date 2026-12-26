"""Stage 1: Bare transmon spectrum, above-barrier charge dispersion, Duffing
divergence, and textbook dispersive baseline (chi, Lamb shift, n_crit, Purcell).

Saves float64 HDF5 to runs/stage1_bare_baseline.h5 and generates two single-panel
publication figures:
  - runs/fig_c01_bare_charge_dispersion.png
  - runs/fig_c02_dispersive_baseline.png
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

import argparse
import json
import sys
from pathlib import Path

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transmon_core import (
    coupling_charge_coeff,
    exact_second_order_shifts,
    solve_bare_transmon,
    solve_cqed_full,
    solve_duffing_bare,
    track_cqed_branches,
)

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
H5_PATH = RUNS / "stage1_bare_baseline.h5"


def run_simulation() -> dict:
    RUNS.mkdir(parents=True, exist_ok=True)

    # 1. Charge-basis truncation convergence ladder for bare transmon
    conv_nc = [20, 30, 40, 50]
    n_lev_check = 15
    conv_e01 = []
    conv_alpha = []
    conv_disp_j0 = []
    conv_disp_j1 = []
    conv_disp_j6 = []
    conv_disp_j8 = []
    conv_max_e14_diff = []

    ref_evals_ng0 = None
    for nc in conv_nc:
        e0, _, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_charge=nc, n_levels=n_lev_check)
        eh, _, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.5, n_charge=nc, n_levels=n_lev_check)
        conv_e01.append(float(e0[1] - e0[0]))
        conv_alpha.append(float((e0[2] - e0[1]) - (e0[1] - e0[0])))
        conv_disp_j0.append(float(abs(eh[0] - e0[0])))
        conv_disp_j1.append(float(abs(eh[1] - e0[1])))
        conv_disp_j6.append(float(abs(eh[6] - e0[6])))
        conv_disp_j8.append(float(abs(eh[8] - e0[8])))
        if ref_evals_ng0 is not None:
            conv_max_e14_diff.append(float(np.max(np.abs(e0 - ref_evals_ng0))))
        ref_evals_ng0 = e0

    # Production bare spectrum at n_charge = 40 across dense ng in [0, 0.5]
    n_charge = 40
    n_levels = 16
    ng_grid = np.linspace(0.0, 0.5, 201, dtype=np.float64)
    evals_ng = np.empty((ng_grid.size, n_levels), dtype=np.float64)
    for i, ng in enumerate(ng_grid):
        ev, _, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=n_charge, n_levels=n_levels)
        evals_ng[i] = ev

    # Verify symmetry E_j(ng) = E_j(1 - ng) and E_j(ng + 1) = E_j(ng)
    ev_023, _, _, n_eff_023 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.23, n_charge=n_charge, n_levels=n_levels)
    ev_077, _, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.77, n_charge=n_charge, n_levels=n_levels)
    ev_123, _, _, n_eff_123 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=1.23, n_charge=n_charge, n_levels=n_levels)
    sym_reflect_err = float(np.max(np.abs(ev_023 - ev_077)))
    sym_period_err = float(np.max(np.abs(ev_023 - ev_123)))
    # Off-diagonal magnitudes of (n - ng) must be identical under ng -> ng + 1
    sym_neff_err = float(np.max(np.abs(np.abs(n_eff_023) - np.abs(n_eff_123))))

    # Bare quantities at ng = 0
    g_ch_ghz, n01, omega01_ghz, alpha_ghz = coupling_charge_coeff(EJ_GHZ, EC_GHZ, G01_GHZ, n_charge=n_charge)
    evals_ng0, _, n_mat_ng0, n_eff_ng0 = solve_bare_transmon(
        EJ_GHZ, EC_GHZ, ng=0.0, n_charge=n_charge, n_levels=n_levels
    )
    evals_ng05, _, _, _ = solve_bare_transmon(
        EJ_GHZ, EC_GHZ, ng=0.5, n_charge=n_charge, n_levels=n_levels
    )

    # Exact charge dispersion and max slope |dE_j/dng| for each level
    charge_disp = np.max(evals_ng, axis=0) - np.min(evals_ng, axis=0)
    dE_dng = np.gradient(evals_ng, ng_grid, axis=0)
    max_slope_ng = np.max(np.abs(dE_dng), axis=0)

    # Shift energies relative to ground state at ng=0 for ladder comparisons
    e_rel_ng0 = evals_ng0 - evals_ng0[0]
    e_rel_ng05 = evals_ng05 - evals_ng0[0]
    # Cosine potential barrier top lies at E = +E_J; relative to E_0 this is +E_J - E_0
    barrier_rel_ghz = float(EJ_GHZ - evals_ng0[0])
    n_bound_ng0 = int(np.sum(evals_ng0 <= EJ_GHZ))
    n_bound_ng05 = int(np.sum(evals_ng05 <= EJ_GHZ))

    # Duffing bare spectrum matched to exact (omega01, alpha)
    e_duff, _ = solve_duffing_bare(omega01_ghz, alpha_ghz, n_levels)
    duff_err = e_duff - e_rel_ng0
    duff_spacing = np.diff(e_duff)
    cosine_spacing_ng0 = np.diff(evals_ng0)

    # Nearest-neighbor charge matrix element ratios |<j|n|j+1>| / n01 vs sqrt(j+1)
    nn_ratio = np.array([abs(n_mat_ng0[j, j + 1]) / n01 for j in range(n_levels - 1)], dtype=np.float64)
    harm_ratio = np.sqrt(np.arange(1, n_levels, dtype=np.float64))

    # 2. Textbook dispersive baseline vs exact 2nd-order & full quantized ED across omega_r
    # Exclude immediate resonant band around omega01 (~5.29 GHz) for clean dispersive sweeps,
    # keeping points both below (3.5..4.85 GHz) and above (5.75..9.0 GHz) the qubit.
    wr_below = np.linspace(3.50, 4.85, 55, dtype=np.float64)
    wr_above = np.linspace(5.75, 9.00, 131, dtype=np.float64)
    wr_grid = np.concatenate([wr_below, wr_above])
    n_wr = wr_grid.size

    delta_grid = wr_grid - omega01_ghz
    ncrit_textbook = (delta_grid ** 2) / (4.0 * G01_GHZ ** 2)
    purcell_factor_bare = (G01_GHZ / delta_grid) ** 2

    # Textbook RWA Duffing formula: chi = 2 g^2 alpha / [Delta (Delta - alpha)]
    # (Remember alpha < 0, omega_12 = omega_01 + alpha, so omega_r - omega_12 = Delta - alpha.)
    chi_duff_rwa = (2.0 * G01_GHZ ** 2 * alpha_ghz) / (delta_grid * (delta_grid - alpha_ghz))
    # Textbook two-level RWA formula: chi_tls = -2 g^2 / Delta (for reference)
    chi_tls_rwa = -2.0 * G01_GHZ ** 2 / delta_grid

    chi_2nd_rwa = np.empty(n_wr, dtype=np.float64)
    chi_2nd_full = np.empty(n_wr, dtype=np.float64)
    lamb_2nd_full = np.empty(n_wr, dtype=np.float64)
    chi_ed_n0 = np.empty(n_wr, dtype=np.float64)
    lamb_ed_n0 = np.empty(n_wr, dtype=np.float64)
    purcell_mix_ed = np.empty(n_wr, dtype=np.float64)

    # Use n_t = 14, n_r = 12 for exact n=0,1 quantized ED baseline (and verify convergence at 7.0 GHz)
    evals_t14, _, _, n_eff_t14 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_charge=40, n_levels=14)
    for i, wr in enumerate(wr_grid):
        s2 = exact_second_order_shifts(evals_t14, n_eff_t14, float(wr), g_ch_ghz)
        chi_2nd_rwa[i] = s2["chi_rwa_multilevel_ghz"]
        chi_2nd_full[i] = s2["chi_full_multilevel_ghz"]
        lamb_2nd_full[i] = s2["lamb_full_ghz"]

        ev_ed, vec_ed = solve_cqed_full(evals_t14, n_eff_t14, float(wr), g_ch_ghz, n_r=12)
        tr = track_cqed_branches(ev_ed, vec_ed, n_t=14, n_r=12, n_max_track=1, branches_to_track=(0, 1))
        chi_ed_n0[i] = float(tr["chi_n"][0])
        lamb_ed_n0[i] = float(tr["w_r_dressed"][0, 0] - wr)
        # Dressed qubit-to-resonator photon hybridization |<0, 1 | bar{1, 0}>|^2
        idx_10 = int(tr["eig_idx"][1, 0])
        # Basis index for bare |j=0, r=1> is 1 * n_t + 0
        purcell_mix_ed[i] = float(vec_ed[1 * 14 + 0, idx_10] ** 2)

    # Convergence check of ED n=0 chi & Lamb at wr = 7.0 GHz across (n_t, n_r)
    ed_conv_cutoffs = [(10, 8), (14, 12), (20, 18)]
    ed_conv_chi = []
    ed_conv_lamb = []
    for nt_c, nr_c in ed_conv_cutoffs:
        et_c, _, _, ne_c = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_charge=40, n_levels=nt_c)
        ev_c, vec_c = solve_cqed_full(et_c, ne_c, 7.0, g_ch_ghz, n_r=nr_c)
        tr_c = track_cqed_branches(ev_c, vec_c, n_t=nt_c, n_r=nr_c, n_max_track=1, branches_to_track=(0, 1))
        ed_conv_chi.append(float(tr_c["chi_n"][0]))
        ed_conv_lamb.append(float(tr_c["w_r_dressed"][0, 0] - 7.0))

    # Zero-coupling limiting check at wr = 7.0 GHz
    ev_g0, vec_g0 = solve_cqed_full(evals_t14, n_eff_t14, 7.0, 0.0, n_r=8)
    tr_g0 = track_cqed_branches(ev_g0, vec_g0, n_t=14, n_r=8, n_max_track=1, branches_to_track=(0, 1))
    zero_g_chi_err = float(abs(tr_g0["chi_n"][0]))
    zero_g_lamb_err = float(abs(tr_g0["w_r_dressed"][0, 0] - 7.0))

    # Low-order bare multiphoton resonance locations (E_k - E_j) / m for j in {0, 1}
    # using ng=0 and ng=0.5 bounds
    bare_res_records = []
    for j_init in (0, 1):
        for k_fin in range(j_init + 1, 12):
            de_min = float(np.min(evals_ng[:, k_fin] - evals_ng[:, j_init]))
            de_max = float(np.max(evals_ng[:, k_fin] - evals_ng[:, j_init]))
            for m_ph in range(1, 7):
                f_lo = de_min / m_ph
                f_hi = de_max / m_ph
                if f_hi >= 3.4 and f_lo <= 9.1:
                    bare_res_records.append(
                        {
                            "j": j_init,
                            "k": k_fin,
                            "m": m_ph,
                            "f_min_ghz": f_lo,
                            "f_max_ghz": f_hi,
                        }
                    )

    # Save float64 HDF5
    with h5py.File(H5_PATH, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ
        f.attrs["ec_ghz"] = EC_GHZ
        f.attrs["ej_over_ec"] = EJ_GHZ / EC_GHZ
        f.attrs["g01_ghz"] = G01_GHZ
        f.attrs["g_ch_ghz"] = g_ch_ghz
        f.attrs["n01"] = n01
        f.attrs["omega01_ghz"] = omega01_ghz
        f.attrs["alpha_ghz"] = alpha_ghz
        f.attrs["barrier_rel_ghz"] = barrier_rel_ghz
        f.attrs["n_bound_ng0"] = n_bound_ng0
        f.attrs["n_bound_ng05"] = n_bound_ng05

        g_bare = f.create_group("bare")
        g_bare.create_dataset("ng_grid", data=ng_grid)
        g_bare.create_dataset("evals_ng", data=evals_ng)
        g_bare.create_dataset("evals_ng0", data=evals_ng0)
        g_bare.create_dataset("evals_ng05", data=evals_ng05)
        g_bare.create_dataset("e_rel_ng0", data=e_rel_ng0)
        g_bare.create_dataset("e_rel_ng05", data=e_rel_ng05)
        g_bare.create_dataset("charge_disp_ghz", data=charge_disp)
        g_bare.create_dataset("max_slope_ng_ghz", data=max_slope_ng)
        g_bare.create_dataset("e_duff_ghz", data=e_duff)
        g_bare.create_dataset("duff_err_ghz", data=duff_err)
        g_bare.create_dataset("cosine_spacing_ng0_ghz", data=cosine_spacing_ng0)
        g_bare.create_dataset("duff_spacing_ghz", data=duff_spacing)
        g_bare.create_dataset("nn_ratio", data=nn_ratio)
        g_bare.create_dataset("harm_ratio", data=harm_ratio)

        g_disp = f.create_group("dispersive")
        g_disp.create_dataset("wr_grid_ghz", data=wr_grid)
        g_disp.create_dataset("delta_ghz", data=delta_grid)
        g_disp.create_dataset("ncrit_textbook", data=ncrit_textbook)
        g_disp.create_dataset("purcell_factor_bare", data=purcell_factor_bare)
        g_disp.create_dataset("purcell_mix_ed", data=purcell_mix_ed)
        g_disp.create_dataset("chi_duff_rwa_ghz", data=chi_duff_rwa)
        g_disp.create_dataset("chi_tls_rwa_ghz", data=chi_tls_rwa)
        g_disp.create_dataset("chi_2nd_rwa_ghz", data=chi_2nd_rwa)
        g_disp.create_dataset("chi_2nd_full_ghz", data=chi_2nd_full)
        g_disp.create_dataset("lamb_2nd_full_ghz", data=lamb_2nd_full)
        g_disp.create_dataset("chi_ed_n0_ghz", data=chi_ed_n0)
        g_disp.create_dataset("lamb_ed_n0_ghz", data=lamb_ed_n0)

        g_conv = f.create_group("convergence")
        g_conv.create_dataset("n_charge_cutoffs", data=np.array(conv_nc, dtype=np.int64))
        g_conv.create_dataset("conv_e01_ghz", data=np.array(conv_e01, dtype=np.float64))
        g_conv.create_dataset("conv_alpha_ghz", data=np.array(conv_alpha, dtype=np.float64))
        g_conv.create_dataset("conv_disp_j0_ghz", data=np.array(conv_disp_j0, dtype=np.float64))
        g_conv.create_dataset("conv_disp_j1_ghz", data=np.array(conv_disp_j1, dtype=np.float64))
        g_conv.create_dataset("conv_disp_j6_ghz", data=np.array(conv_disp_j6, dtype=np.float64))
        g_conv.create_dataset("conv_disp_j8_ghz", data=np.array(conv_disp_j8, dtype=np.float64))
        g_conv.create_dataset("ed_conv_chi_7ghz", data=np.array(ed_conv_chi, dtype=np.float64))
        g_conv.create_dataset("ed_conv_lamb_7ghz", data=np.array(ed_conv_lamb, dtype=np.float64))

    # Reference point wr = 7.0 GHz index
    i70 = int(np.argmin(np.abs(wr_grid - 7.0)))
    i40 = int(np.argmin(np.abs(wr_grid - 4.0)))
    summary = {
        "omega01_ghz": omega01_ghz,
        "alpha_ghz": alpha_ghz,
        "n01": n01,
        "n_zpf_harm": float((EJ_GHZ / (32.0 * EC_GHZ)) ** 0.25),
        "g_ch_ghz": g_ch_ghz,
        "n01_sq_rescale": float(n01 ** 2),
        "barrier_rel_ghz": barrier_rel_ghz,
        "n_bound_ng0": n_bound_ng0,
        "n_bound_ng05": n_bound_ng05,
        "charge_disp_ghz": [float(x) for x in charge_disp[:12]],
        "max_slope_ng_ghz": [float(x) for x in max_slope_ng[:12]],
        "duff_err_ghz": [float(x) for x in duff_err[:12]],
        "cosine_spacing_ng0_ghz": [float(x) for x in cosine_spacing_ng0[:11]],
        "at_7p0ghz": {
            "delta_ghz": float(delta_grid[i70]),
            "ncrit_textbook": float(ncrit_textbook[i70]),
            "chi_duff_rwa_mhz": float(chi_duff_rwa[i70] * 1e3),
            "chi_2nd_rwa_mhz": float(chi_2nd_rwa[i70] * 1e3),
            "chi_2nd_full_mhz": float(chi_2nd_full[i70] * 1e3),
            "chi_ed_n0_mhz": float(chi_ed_n0[i70] * 1e3),
            "lamb_ed_n0_mhz": float(lamb_ed_n0[i70] * 1e3),
            "purcell_factor_bare": float(purcell_factor_bare[i70]),
            "purcell_mix_ed": float(purcell_mix_ed[i70]),
        },
        "at_4p0ghz": {
            "delta_ghz": float(delta_grid[i40]),
            "ncrit_textbook": float(ncrit_textbook[i40]),
            "chi_duff_rwa_mhz": float(chi_duff_rwa[i40] * 1e3),
            "chi_ed_n0_mhz": float(chi_ed_n0[i40] * 1e3),
            "lamb_ed_n0_mhz": float(lamb_ed_n0[i40] * 1e3),
            "purcell_factor_bare": float(purcell_factor_bare[i40]),
        },
        "verify": {
            "sym_reflect_err": sym_reflect_err,
            "sym_period_err": sym_period_err,
            "sym_neff_err": sym_neff_err,
            "zero_g_chi_err": zero_g_chi_err,
            "zero_g_lamb_err": zero_g_lamb_err,
            "conv_nc": conv_nc,
            "conv_e01_ghz": conv_e01,
            "conv_disp_j1_ghz": conv_disp_j1,
            "conv_disp_j6_ghz": conv_disp_j6,
            "ed_conv_chi_7ghz": ed_conv_chi,
            "ed_conv_lamb_7ghz": ed_conv_lamb,
            "max_ed_step_delta_chi": float(abs(ed_conv_chi[-1] - ed_conv_chi[-2])),
            "max_ed_step_delta_lamb": float(abs(ed_conv_lamb[-1] - ed_conv_lamb[-2])),
            "max_rel_err_rwa_vs_ed_above6p5": float(
                np.max(
                    np.abs(chi_duff_rwa[wr_grid >= 6.5] - chi_ed_n0[wr_grid >= 6.5])
                    / np.abs(chi_ed_n0[wr_grid >= 6.5])
                )
            ),
            "max_rel_err_2ndfull_vs_ed_above6p5": float(
                np.max(
                    np.abs(chi_2nd_full[wr_grid >= 6.5] - chi_ed_n0[wr_grid >= 6.5])
                    / np.abs(chi_ed_n0[wr_grid >= 6.5])
                )
            ),
        },
    }
    print(json.dumps(summary, indent=2))
    return summary


def make_figures() -> None:
    plt.rcParams.update(
        {
            "font.size": 10.5,
            "axes.labelsize": 11.5,
            "axes.titlesize": 12.0,
            "legend.fontsize": 9.5,
            "xtick.labelsize": 10.0,
            "ytick.labelsize": 10.0,
            "axes.linewidth": 0.9,
        }
    )

    with h5py.File(H5_PATH, "r") as f:
        omega01 = float(f.attrs["omega01_ghz"])
        alpha = float(f.attrs["alpha_ghz"])
        barrier_rel = float(f.attrs["barrier_rel_ghz"])
        n_bound = int(f.attrs["n_bound_ng0"])
        e_rel_ng0 = f["bare/e_rel_ng0"][:]
        charge_disp = f["bare/charge_disp_ghz"][:]
        duff_err = f["bare/duff_err_ghz"][:]
        max_slope = f["bare/max_slope_ng_ghz"][:]

        wr_grid = f["dispersive/wr_grid_ghz"][:]
        chi_duff_rwa = f["dispersive/chi_duff_rwa_ghz"][:]
        chi_2nd_full = f["dispersive/chi_2nd_full_ghz"][:]
        chi_ed_n0 = f["dispersive/chi_ed_n0_ghz"][:]
        lamb_ed_n0 = f["dispersive/lamb_ed_n0_ghz"][:]

    # --- Figure C-01: Bare charge dispersion & Duffing divergence across transmon ladder ---
    j_idx = np.arange(12)
    fig, ax = plt.subplots(figsize=(6.8, 4.4), dpi=180)
    ax.semilogy(
        j_idx,
        charge_disp[:12],
        "o-",
        color="#1f77b4",
        lw=2.0,
        ms=6.5,
        label=r"Charge dispersion $\epsilon_j / h = \max E_j(n_g) - \min E_j(n_g)$",
    )
    # Plot |E_Duff - E_cos| for j >= 3 (it is exact 0 for j=0,1,2 by construction)
    j_duff = np.arange(3, 12)
    ax.semilogy(
        j_duff,
        np.abs(duff_err[3:12]),
        "s--",
        color="#d62728",
        lw=1.8,
        ms=6.0,
        label=r"Duffing level error $|E_j^{\mathrm{Duff}} - E_j^{\mathrm{cos}}(n_g\!=\!0)| / h$",
    )
    # Mark cosine barrier top (between j=5 and j=6/7 where E_j crosses +E_J)
    j_bar = float(np.interp(barrier_rel, e_rel_ng0[:12], j_idx))
    ax.axvline(j_bar, color="#444444", ls=":", lw=1.4)
    ax.axvspan(j_bar, 11.4, color="#f2e6d9", alpha=0.45, zorder=0)
    ax.text(
        j_bar + 0.15,
        2.5e-5,
        f"Cosine barrier top\n$E_j = +E_J$ ($j \\approx {j_bar:.1f}$)\nFree-rotor states",
        fontsize=9.2,
        color="#333333",
        va="bottom",
    )
    ax.annotate(
        f"$|0\\rangle, |1\\rangle$: $\\epsilon_{{0,1}}/h \\leq {charge_disp[1]*1e6:.1f}\\ \\mathrm{{kHz}}$",
        xy=(1, charge_disp[1]),
        xytext=(1.6, 5e-6),
        arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=1.0),
        fontsize=9.2,
        color="#1f77b4",
    )
    ax.annotate(
        f"$j=7$: $\\epsilon_7/h = {charge_disp[7]:.2f}$ GHz\n($|dE/dn_g|_{{\\max}} = {max_slope[7]:.1f}$ GHz)",
        xy=(7, charge_disp[7]),
        xytext=(1.4, 7.5),
        arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=1.0),
        fontsize=9.0,
        color="#1f77b4",
    )
    ax.set_xlabel(r"Bare transmon level index $j$")
    ax.set_ylabel(r"Energy scale (GHz)")
    ax.set_title(
        r"Above-barrier charge dispersion and Duffing breakdown ($E_J/E_C = 50$)"
    )
    ax.set_xlim(-0.3, 11.4)
    ax.set_ylim(1e-7, 8e1)
    ax.set_xticks(j_idx)
    ax.grid(True, which="major", alpha=0.3)
    ax.legend(loc="lower right", frameon=True, framealpha=0.92)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c01_bare_charge_dispersion.png", dpi=180)
    plt.close(fig)

    # --- Figure C-02: Exact vs textbook dispersive shift chi(0) across omega_r ---
    fig, ax = plt.subplots(figsize=(6.8, 4.4), dpi=180)
    mask_lo = wr_grid < omega01
    mask_hi = wr_grid > omega01

    for mask, first in ((mask_lo, True), (mask_hi, False)):
        ax.plot(
            wr_grid[mask],
            np.abs(chi_ed_n0[mask]) * 1e3,
            color="#1f77b4",
            lw=2.2,
            label=r"Exact quantized ED $|\chi(n\!=\!0)|/2\pi$" if first else None,
        )
        ax.plot(
            wr_grid[mask],
            np.abs(chi_2nd_full[mask]) * 1e3,
            "--",
            color="#2ca02c",
            lw=1.7,
            label=r"2nd-order multi-level + Bloch–Siegert" if first else None,
        )
        ax.plot(
            wr_grid[mask],
            np.abs(chi_duff_rwa[mask]) * 1e3,
            ":",
            color="#d62728",
            lw=1.8,
            label=r"Textbook RWA Duffing $|2 g^2 \alpha / [\Delta(\Delta - \alpha)]|$" if first else None,
        )

    ax.axvspan(4.85, 5.75, color="#dddddd", alpha=0.6, zorder=0)
    ax.axvline(omega01, color="#555555", ls="-.", lw=1.1)
    ax.text(
        omega01,
        1.15,
        f"$\\omega_{{01}}/2\\pi = {omega01:.2f}$ GHz\n(straddling / resonant)",
        ha="center",
        va="center",
        fontsize=8.6,
        color="#333333",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#aaaaaa", alpha=0.92),
    )

    # Mark single-photon higher transmon transitions omega_{23}, omega_{34}, omega_{45} below omega01
    with h5py.File(H5_PATH, "r") as f:
        sp = f["bare/cosine_spacing_ng0_ghz"][:]
        nn_r = f["bare/nn_ratio"][:]
    print(f"g12^2/g01^2 = {nn_r[1]**2:.6f} (harmonic = 2.0), n12/n01 = {nn_r[1]:.6f}")
    for k_tr, lbl in [(2, r"$\omega_{23}$"), (3, r"$\omega_{34}$"), (4, r"$\omega_{45}$")]:
        f_tr = float(sp[k_tr])
        if 3.5 <= f_tr <= 4.85:
            ax.axvline(f_tr, color="#ff7f0e", ls=":", lw=1.0, alpha=0.8)
            ax.text(f_tr - 0.03, 25.0, lbl, color="#cc5500", fontsize=8.8, ha="right", rotation=90)

    ax.set_yscale("log")
    ax.set_xlim(3.5, 9.0)
    ax.set_ylim(0.3, 40.0)
    ax.set_xlabel(r"Bare resonator frequency $\omega_r / 2\pi$ (GHz)")
    ax.set_ylabel(r"Full dispersive shift $|\chi(n\!=\!0)| / 2\pi$ (MHz)")
    ax.set_title(
        r"Dispersive shift baseline vs. RWA Duffing ($g/2\pi = 0.10\ \mathrm{GHz}$, $n_g = 0$)"
    )
    ax.grid(True, which="major", alpha=0.3)
    ax.legend(loc="upper right", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c02_dispersive_baseline.png", dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()
    if not args.plot_only:
        run_simulation()
    make_figures()


if __name__ == "__main__":
    main()
