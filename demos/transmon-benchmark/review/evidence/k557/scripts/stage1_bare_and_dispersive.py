"""Stage 1: Bare transmon spectrum, charge dispersion, Duffing deviation,
and exact dispersive / Purcell benchmarks across resonator frequencies.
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
import os
import sys

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import eigh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_01_GHZ,
    bare_transmon_eigensystem,
    dispersive_perturbation_exact,
    duffing_system,
    measurement_rate_and_purcell,
    reference_coupling_scale,
    save_h5_with_scales,
)

H5_PATH = "runs/stage1_bare_and_dispersive.h5"
FIG_PATH = "runs/fig_c01_bare_spectrum_dispersion.png"


def static_cqed_chi_spotcheck(
    f_r: float,
    g_charge: float,
    n_t: int = 16,
    n_cav: int = 12,
    n_cut: int = 40,
    ng: float = 0.0,
) -> dict[str, float]:
    """Exact diagonalization of H_t + f_r a^dag a + g_charge (n_t-n_g)(a+a^dag)
    to extract exact n=0 dressed chi_full = (E_{1,1}-E_{1,0}) - (E_{0,1}-E_{0,0})
    and Lamb shift at zero photons via max-overlap branch tracking.
    """
    evals_t, _, n_op = bare_transmon_eigensystem(ng, n_cut=n_cut, n_levels=n_t)
    dim = n_t * n_cav
    # Bare energies
    e_cav = f_r * np.arange(n_cav, dtype=np.float64)
    h_mat = np.diag((evals_t[:, None] + e_cav[None, :]).ravel())
    # Coupling: g_charge * n_op (x) (a + a^dag)
    a_plus_adag = np.zeros((n_cav, n_cav), dtype=np.float64)
    for m in range(n_cav - 1):
        val = np.sqrt(m + 1.0)
        a_plus_adag[m, m + 1] = val
        a_plus_adag[m + 1, m] = val
    h_mat += g_charge * np.kron(n_op, a_plus_adag)
    evals, evecs = eigh(h_mat)

    # Identify bare states |j, n> by maximum overlap
    def find_state(j: int, n: int) -> tuple[float, float]:
        bare_idx = j * n_cav + n
        overlaps = evecs[bare_idx, :] ** 2
        best = int(np.argmax(overlaps))
        return float(evals[best]), float(overlaps[best])

    e00, ov00 = find_state(0, 0)
    e01_c, ov01 = find_state(0, 1)
    e10, ov10 = find_state(1, 0)
    e11, ov11 = find_state(1, 1)

    f_r_0 = e01_c - e00
    f_r_1 = e11 - e10
    chi_full_ed = f_r_1 - f_r_0
    f_q_dressed = e10 - e00
    f_q_bare = float(evals_t[1] - evals_t[0])
    lamb_01_ed = f_q_dressed - f_q_bare
    return {
        "chi_full_ed": chi_full_ed,
        "f_r_0": f_r_0,
        "f_r_1": f_r_1,
        "lamb_01_ed": lamb_01_ed,
        "min_overlap": min(ov00, ov01, ov10, ov11),
    }


def run_simulation() -> dict:
    # 1. Charge-basis cutoff convergence ladder
    n_cuts = [20, 30, 40, 55]
    n_lev_keep = 16
    ng_grid_conv = np.linspace(0.0, 0.5, 51, dtype=np.float64)
    conv_f01 = []
    conv_eps1 = []
    conv_eps5 = []
    conv_eps8 = []
    conv_e12_ng025 = []
    for nc in n_cuts:
        ev0, _, _ = bare_transmon_eigensystem(0.0, n_cut=nc, n_levels=n_lev_keep)
        ev05, _, _ = bare_transmon_eigensystem(0.5, n_cut=nc, n_levels=n_lev_keep)
        ev025, _, _ = bare_transmon_eigensystem(0.25, n_cut=nc, n_levels=n_lev_keep)
        # Transition / level charge dispersion across [0, 0.5]
        # Note: bare E_k(ng) extrema are at ng=0 and ng=0.5 (alternating with parity)
        f01_0 = float(ev0[1] - ev0[0])
        f01_05 = float(ev05[1] - ev05[0])
        conv_f01.append(f01_0)
        conv_eps1.append(abs(f01_05 - f01_0))
        conv_eps5.append(abs(float((ev05[5] - ev05[0]) - (ev0[5] - ev0[0]))))
        conv_eps8.append(abs(float((ev05[8] - ev05[0]) - (ev0[8] - ev0[0]))))
        conv_e12_ng025.append(float(ev025[12] - ev025[0]))

    # 2. High-resolution bare spectrum across n_g in [0, 0.5] at converged n_cut = 45
    n_cut_prod = 45
    ng_grid = np.linspace(0.0, 0.5, 201, dtype=np.float64)
    evals_ng = np.empty((len(ng_grid), n_lev_keep), dtype=np.float64)
    n_op_ng0 = None
    for i, ng in enumerate(ng_grid):
        ev, _, nop = bare_transmon_eigensystem(float(ng), n_cut=n_cut_prod, n_levels=n_lev_keep)
        evals_ng[i, :] = ev
        if i == 0:
            n_op_ng0 = nop

    # Shift energies relative to E_0(ng=0)
    e0_ref = float(evals_ng[0, 0])
    evals_rel = evals_ng - e0_ref

    # Reference scales
    f01, alpha, n01, g_charge = reference_coupling_scale(n_cut=n_cut_prod)
    n_zpf = float((EJ_GHZ / (32.0 * EC_GHZ)) ** 0.25)
    f_plasma = float(np.sqrt(8.0 * EJ_GHZ * EC_GHZ))
    # Barrier top relative to bottom of cosine well (-E_J) is +E_J -> total depth 2*E_J = 28 GHz
    # Relative to E_0(ng=0):
    barrier_height_rel = float(EJ_GHZ - e0_ref)

    # Duffing levels for direct comparison
    evals_duff, n_op_duff = duffing_system(f01, alpha, n01, n_levels=n_lev_keep)

    # Charge dispersion (peak-to-peak of E_k - E_0) and max |dE_k/dng| for each level
    ek_minus_e0 = evals_ng - evals_ng[:, 0:1]
    charge_disp_ghz = np.ptp(ek_minus_e0, axis=0)
    dng = ng_grid[1] - ng_grid[0]
    max_slope_ghz = np.max(np.abs(np.gradient(ek_minus_e0, dng, axis=0)), axis=0)

    # Nearest-neighbor transition frequencies at ng=0 and ng=0.5
    trans_ng0 = np.diff(evals_ng[0, :])
    trans_ng05 = np.diff(evals_ng[-1, :])

    # 3. Dispersive shift, n_crit, and Purcell survey across f_r
    fr_grid = np.linspace(3.0, 9.0, 301, dtype=np.float64)
    # Exclude narrow window right on qubit/f12/f23 poles for smooth perturbative curve mask
    chi_rwa = np.empty_like(fr_grid)
    chi_full_bs = np.empty_like(fr_grid)
    chi_duff_rwa = np.empty_like(fr_grid)
    chi_duff_bs = np.empty_like(fr_grid)
    lamb01_bs = np.empty_like(fr_grid)
    ncrit_grid = np.empty_like(fr_grid)
    t1_purcell_matched_us = np.empty_like(fr_grid)
    t1_purcell_5mhz_us = np.empty_like(fr_grid)

    for i, fr in enumerate(fr_grid):
        delta = f01 - fr
        ncrit_grid[i] = (delta ** 2) / (4.0 * G_01_GHZ ** 2)
        if abs(delta) < 0.08 or abs(delta + alpha) < 0.08:
            chi_rwa[i] = np.nan
            chi_full_bs[i] = np.nan
            chi_duff_rwa[i] = np.nan
            chi_duff_bs[i] = np.nan
            lamb01_bs[i] = np.nan
            t1_purcell_matched_us[i] = np.nan
            t1_purcell_5mhz_us[i] = np.nan
            continue
        p_rwa = dispersive_perturbation_exact(evals_ng[0], n_op_ng0, g_charge, float(fr), False)
        p_bs = dispersive_perturbation_exact(evals_ng[0], n_op_ng0, g_charge, float(fr), True)
        d_rwa = dispersive_perturbation_exact(evals_duff, n_op_duff, g_charge, float(fr), False)
        d_bs = dispersive_perturbation_exact(evals_duff, n_op_duff, g_charge, float(fr), True)
        chi_rwa[i] = p_rwa["chi_full"]
        chi_full_bs[i] = p_bs["chi_full"]
        chi_duff_rwa[i] = d_rwa["chi_full"]
        chi_duff_bs[i] = d_bs["chi_full"]
        lamb01_bs[i] = p_bs["lamb_01"]

        # Purcell T1 at matched kappa = |chi_full_bs| and at fixed kappa/2pi = 5 MHz
        mp_match = measurement_rate_and_purcell(
            p_bs["chi_full"], 1.0, delta, abs(p_bs["chi_full"])
        )
        mp_5m = measurement_rate_and_purcell(p_bs["chi_full"], 1.0, delta, 0.005)
        t1_purcell_matched_us[i] = float(mp_match["t1_purcell_us"])
        t1_purcell_5mhz_us[i] = float(mp_5m["t1_purcell_us"])

    # 4. Exact quantized cQED spot-checks at representative frequencies (4.0, 6.5, 7.0, 7.5, 8.0 GHz)
    spot_frs = np.array([4.0, 6.5, 7.0, 7.5, 8.0], dtype=np.float64)
    spot_chi_ed = np.empty_like(spot_frs)
    spot_chi_pert_bs = np.empty_like(spot_frs)
    spot_chi_pert_rwa = np.empty_like(spot_frs)
    spot_chi_textbook = np.empty_like(spot_frs)
    spot_lamb_ed = np.empty_like(spot_frs)
    spot_lamb_pert = np.empty_like(spot_frs)
    for i, fr in enumerate(spot_frs):
        ed = static_cqed_chi_spotcheck(float(fr), g_charge, n_t=16, n_cav=12, n_cut=40, ng=0.0)
        p_bs = dispersive_perturbation_exact(evals_ng[0], n_op_ng0, g_charge, float(fr), True)
        p_rwa = dispersive_perturbation_exact(evals_ng[0], n_op_ng0, g_charge, float(fr), False)
        delta = f01 - float(fr)
        chi_tb = 2.0 * (G_01_GHZ ** 2) * alpha / (delta * (delta + alpha))
        spot_chi_ed[i] = ed["chi_full_ed"]
        spot_chi_pert_bs[i] = p_bs["chi_full"]
        spot_chi_pert_rwa[i] = p_rwa["chi_full"]
        spot_chi_textbook[i] = chi_tb
        spot_lamb_ed[i] = ed["lamb_01_ed"]
        spot_lamb_pert[i] = p_bs["lamb_01"]

    # Check exact analytical formula for textbook vs ED relative error at f_r = 7.0 GHz
    idx_7 = 2  # f_r = 7.0 GHz
    rel_err_pert_bs_7 = abs(spot_chi_pert_bs[idx_7] - spot_chi_ed[idx_7]) / abs(spot_chi_ed[idx_7])
    rel_err_tb_7 = abs(spot_chi_textbook[idx_7] - spot_chi_ed[idx_7]) / abs(spot_chi_ed[idx_7])
    g12_sq_over_2g01_sq = float((n_op_ng0[1, 2] ** 2) / (2.0 * n_op_ng0[0, 1] ** 2))
    g23_sq_over_3g01_sq = float((n_op_ng0[2, 3] ** 2) / (3.0 * n_op_ng0[0, 1] ** 2))
    g03_sq_over_g01_sq = float((n_op_ng0[0, 3] ** 2) / (n_op_ng0[0, 1] ** 2))

    # Save float64 HDF5 with dimension scales
    save_h5_with_scales(
        H5_PATH,
        datasets={
            "results/evals_rel_ghz": (evals_rel, ["ng", "level"]),
            "results/evals_duffing_ghz": (evals_duff, ["level"]),
            "results/charge_disp_ghz": (charge_disp_ghz, ["level"]),
            "results/max_slope_ghz": (max_slope_ghz, ["level"]),
            "results/n_op_ng0": (n_op_ng0, ["level", "level"]),
            "results/trans_ng0_ghz": (trans_ng0, ["trans_idx"]),
            "results/trans_ng05_ghz": (trans_ng05, ["trans_idx"]),
            "results/chi_rwa_ghz": (chi_rwa, ["fr"]),
            "results/chi_full_bs_ghz": (chi_full_bs, ["fr"]),
            "results/chi_duff_rwa_ghz": (chi_duff_rwa, ["fr"]),
            "results/chi_duff_bs_ghz": (chi_duff_bs, ["fr"]),
            "results/lamb01_bs_ghz": (lamb01_bs, ["fr"]),
            "results/ncrit": (ncrit_grid, ["fr"]),
            "results/t1_purcell_matched_us": (t1_purcell_matched_us, ["fr"]),
            "results/t1_purcell_5mhz_us": (t1_purcell_5mhz_us, ["fr"]),
            "results/spot_chi_ed_ghz": (spot_chi_ed, ["spot_fr"]),
            "results/spot_chi_pert_bs_ghz": (spot_chi_pert_bs, ["spot_fr"]),
            "results/spot_chi_pert_rwa_ghz": (spot_chi_pert_rwa, ["spot_fr"]),
            "results/spot_chi_textbook_ghz": (spot_chi_textbook, ["spot_fr"]),
            "results/spot_lamb_ed_ghz": (spot_lamb_ed, ["spot_fr"]),
            "results/spot_lamb_pert_ghz": (spot_lamb_pert, ["spot_fr"]),
            "convergence/f01_ghz": (np.array(conv_f01), ["n_cut"]),
            "convergence/eps1_ghz": (np.array(conv_eps1), ["n_cut"]),
            "convergence/eps5_ghz": (np.array(conv_eps5), ["n_cut"]),
            "convergence/eps8_ghz": (np.array(conv_eps8), ["n_cut"]),
            "convergence/e12_ng025_ghz": (np.array(conv_e12_ng025), ["n_cut"]),
        },
        axes={
            "ng": (ng_grid, "Offset charge n_g (Cooper pairs)"),
            "level": (np.arange(n_lev_keep, dtype=np.float64), "Transmon bare level index j"),
            "trans_idx": (np.arange(n_lev_keep - 1, dtype=np.float64), "Transition index j -> j+1"),
            "fr": (fr_grid, "Resonator frequency f_r (GHz)"),
            "spot_fr": (spot_frs, "Spot-check resonator frequency f_r (GHz)"),
            "n_cut": (np.array(n_cuts, dtype=np.float64), "Charge basis cutoff N_cut"),
        },
        attrs={
            "EJ_GHz": EJ_GHZ,
            "EC_GHz": EC_GHZ,
            "EJ_over_EC": EJ_GHZ / EC_GHZ,
            "g01_GHz": G_01_GHZ,
            "g_charge_GHz": g_charge,
            "n01_abs": n01,
            "n_zpf": n_zpf,
            "f_plasma_GHz": f_plasma,
            "f01_GHz": f01,
            "alpha_GHz": alpha,
            "e0_ref_GHz": e0_ref,
            "barrier_height_rel_GHz": barrier_height_rel,
            "n_cut_prod": n_cut_prod,
        },
    )

    summary = {
        "EJ_GHz": EJ_GHZ,
        "EC_GHz": EC_GHZ,
        "EJ_over_EC": EJ_GHZ / EC_GHZ,
        "f_plasma_GHz": f_plasma,
        "f01_GHz": f01,
        "f12_GHz": float(trans_ng0[1]),
        "f23_GHz": float(trans_ng0[2]),
        "f34_GHz": float(trans_ng0[3]),
        "f45_GHz": float(trans_ng0[4]),
        "f56_GHz": float(trans_ng0[5]),
        "alpha_GHz": alpha,
        "n01_abs": n01,
        "n_zpf": n_zpf,
        "g12_sq_over_2g01_sq": g12_sq_over_2g01_sq,
        "g23_sq_over_3g01_sq": g23_sq_over_3g01_sq,
        "g03_sq_over_g01_sq": g03_sq_over_g01_sq,
        "g01_GHz": G_01_GHZ,
        "g_charge_GHz": g_charge,
        "e0_ref_GHz": e0_ref,
        "barrier_height_rel_GHz": barrier_height_rel,
        "n_bound_below_barrier": int(np.sum(evals_rel[0, :] < barrier_height_rel)),
        "charge_disp_MHz": {f"j{k}": float(charge_disp_ghz[k] * 1e3) for k in range(11)},
        "max_slope_GHz": {f"j{k}": float(max_slope_ghz[k]) for k in range(11)},
        "duffing_err_GHz": {
            f"j{k}": float(evals_duff[k] - evals_rel[0, k]) for k in range(11)
        },
        "spot_checks": [
            {
                "f_r_GHz": float(spot_frs[i]),
                "Delta_GHz": float(f01 - spot_frs[i]),
                "n_crit": float(((f01 - spot_frs[i]) ** 2) / (4.0 * G_01_GHZ ** 2)),
                "chi_ed_MHz": float(spot_chi_ed[i] * 1e3),
                "chi_pert_bs_MHz": float(spot_chi_pert_bs[i] * 1e3),
                "chi_pert_rwa_MHz": float(spot_chi_pert_rwa[i] * 1e3),
                "chi_textbook_MHz": float(spot_chi_textbook[i] * 1e3),
                "rel_err_pert_bs": float(
                    abs(spot_chi_pert_bs[i] - spot_chi_ed[i]) / abs(spot_chi_ed[i])
                ),
                "rel_err_textbook": float(
                    abs(spot_chi_textbook[i] - spot_chi_ed[i]) / abs(spot_chi_ed[i])
                ),
                "lamb_ed_MHz": float(spot_lamb_ed[i] * 1e3),
                "lamb_pert_MHz": float(spot_lamb_pert[i] * 1e3),
            }
            for i in range(len(spot_frs))
        ],
        "convergence": {
            "n_cuts": n_cuts,
            "f01_ghz": conv_f01,
            "eps1_ghz": conv_eps1,
            "eps5_ghz": conv_eps5,
            "eps8_ghz": conv_eps8,
            "e12_ng025_ghz": conv_e12_ng025,
            "max_step_delta_e12_last": abs(conv_e12_ng025[-1] - conv_e12_ng025[-2]),
            "rel_err_pert_bs_7GHz": float(rel_err_pert_bs_7),
            "rel_err_tb_7GHz": float(rel_err_tb_7),
        },
    }
    return summary


def make_plot() -> None:
    """Single focused panel for C-01: bare cosine spectrum vs Duffing levels
    and cosine-barrier charge dispersion across n_g in [0, 0.5].
    """
    with h5py.File(H5_PATH, "r") as f:
        ng = f["axes/ng"][:]
        evals_rel = f["results/evals_rel_ghz"][:]
        evals_duff = f["results/evals_duffing_ghz"][:]
        charge_disp = f["results/charge_disp_ghz"][:]
        barrier_h = float(f.attrs["barrier_height_rel_GHz"])
        f01 = float(f.attrs["f01_GHz"])
        alpha = float(f.attrs["alpha_GHz"])

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11,
        "axes.titlesize": 11.5,
        "legend.fontsize": 9.2,
    })
    fig, ax = plt.subplots(figsize=(7.6, 5.4), dpi=180)

    n_plot = 10
    colors = plt.cm.viridis(np.linspace(0.08, 0.92, n_plot))

    # Shade above-barrier continuum-like rotor region
    ax.axhspan(barrier_h, 48.0, color="#f6e3dc", alpha=0.52, zorder=0)
    ax.axhline(
        barrier_h, color="#b22222", linestyle="--", linewidth=1.4, zorder=2,
        label=rf"Cosine barrier top ($E_J - E_0(0) = {barrier_h:.2f}$ GHz)"
    )

    for j in range(n_plot):
        lbl = None
        if j == 0:
            lbl = r"Exact cosine transmon $[E_j(n_g) - E_0(0)]/h$"
        ax.plot(ng, evals_rel[:, j], color=colors[j], linewidth=2.0, label=lbl, zorder=3)
        dlbl = r"Duffing/Kerr model $j f_{01} + \frac{\alpha}{2}j(j-1)$" if j == 1 else None
        ax.plot(
            [0.0, 0.5], [evals_duff[j], evals_duff[j]],
            color=colors[j], linestyle=":", linewidth=1.15, alpha=0.82,
            label=dlbl, zorder=2
        )

    # Clean non-overlapping level annotations placed at ng=0.508 with exact vertical ordering
    # Note: at ng=0.5, E_6=26.67 < E_7=27.38 and E_8=35.04 < E_9=35.12.
    label_specs = [
        (0, 0.508, evals_rel[-1, 0], r"$|0\rangle$"),
        (1, 0.508, evals_rel[-1, 1], rf"$|1\rangle$ ($\epsilon_1 = {charge_disp[1]*1e6:.1f}$ kHz)"),
        (2, 0.508, evals_rel[-1, 2], rf"$|2\rangle$ ($\epsilon_2 = {charge_disp[2]*1e3:.2f}$ MHz)"),
        (3, 0.508, evals_rel[-1, 3], rf"$|3\rangle$ ($\epsilon_3 = {charge_disp[3]*1e3:.1f}$ MHz)"),
        (4, 0.508, evals_rel[-1, 4], rf"$|4\rangle$ ($\epsilon_4 = {charge_disp[4]*1e3:.0f}$ MHz)"),
        (5, 0.508, evals_rel[-1, 5], rf"$|5\rangle$ ($\epsilon_5 = {charge_disp[5]:.2f}$ GHz)"),
        (6, 0.508, evals_rel[-1, 6] - 0.55, rf"$|6\rangle$ ($\epsilon_6 = {charge_disp[6]:.2f}$ GHz)"),
        (7, 0.508, evals_rel[-1, 7] + 0.85, rf"$|7\rangle$ ($\epsilon_7 = {charge_disp[7]:.2f}$ GHz)"),
        (8, 0.508, evals_rel[-1, 8] - 0.75, rf"$|8\rangle$ ($\epsilon_8 = {charge_disp[8]:.2f}$ GHz)"),
        (9, 0.508, evals_rel[-1, 9] + 1.05, rf"$|9\rangle$ ($\epsilon_9 = {charge_disp[9]:.2f}$ GHz)"),
    ]
    for j, x_pos, y_pos, txt in label_specs:
        ax.text(
            x_pos, y_pos, txt, color=colors[j], fontsize=8.5,
            va="center", ha="left", fontweight="bold" if j in (1, 5, 6) else "normal"
        )
        # Small leader ticks for closely spaced above-barrier doublets at ng=0.5
        if j in (6, 7, 8, 9):
            ax.plot(
                [0.500, 0.506], [evals_rel[-1, j], y_pos],
                color=colors[j], linewidth=0.8, alpha=0.8
            )

    ax.text(
        0.015, 21.0,
        "Bound well ($j \\leq 4$): tight charge bands\nAbove barrier ($j \\geq 6$): GHz rotor bands",
        color="#333333", fontsize=8.4, va="center", ha="left",
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", alpha=0.90, edgecolor="#bbbbbb")
    )

    ax.set_xlim(0.0, 0.73)
    ax.set_xticks([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
    ax.set_ylim(-1.2, 47.5)
    ax.set_xlabel(r"Offset charge $n_g$ (Cooper pairs)")
    ax.set_ylabel(r"Bare transmon energy $[E_j(n_g) - E_0(0)] / h$ (GHz)")
    ax.set_title(
        rf"Bare $E_J/E_C = 50$ Transmon Spectrum ($f_{{01}} = {f01:.3f}$ GHz, $\alpha = {alpha*1e3:.1f}$ MHz)"
    )
    ax.legend(loc="upper right", framealpha=0.94, fontsize=8.8)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_PATH, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if not args.plot_only:
        summary = run_simulation()
        print(json.dumps(summary, indent=2))
    make_plot()


if __name__ == "__main__":
    main()
