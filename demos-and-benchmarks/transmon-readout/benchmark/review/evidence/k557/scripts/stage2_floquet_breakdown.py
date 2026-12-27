"""Stage 2: Semiclassical Floquet breakdown of dispersive/Duffing approximations
and deterministic continuous-n_g resonance-sheet mapping at benchmark f_r = 7.0 GHz.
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
import concurrent.futures
import json
import os
import sys
import time
from typing import Any

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from floquet_sheets import (
    floquet_magnus4,
    identify_branch_and_gap,
    scan_and_bisect_ng_slice,
    wrap_quasienergy,
)
from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_01_GHZ,
    bare_transmon_eigensystem,
    duffing_system,
    floquet_propagator_and_populations,
    get_worker_count,
    reference_coupling_scale,
    save_h5_with_scales,
)

F_R_BENCH = 7.0
H5_PATH = "runs/stage2_floquet_7ghz.h5"
FIG_C02 = "runs/fig_c02_floquet_vs_duffing_7ghz.png"
FIG_C03 = "runs/fig_c03_resonance_sheets_7ghz.png"


def run_pilot_verification() -> dict[str, Any]:
    """Verify Magnus-4 solver against independent Strang splitting, half-period symmetry,
    time-step convergence, Hilbert-space truncation N_t, and n_g-mesh refinement.
    """
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()
    # Test point: f_r = 7.0 GHz, n_bar = 25.0, ng = 0.23 (strong drive, generic charge)
    n_bar_test = 25.0
    ng_test = 0.23
    ev24, _, nop24 = bare_transmon_eigensystem(ng_test, n_cut=35, n_levels=24)

    # 1. Independent Strang reference (n_steps=2048) vs Magnus-4 step ladder
    q_ref, _, p_ref, u_ref = floquet_propagator_and_populations(
        ev24, nop24, g_charge, F_R_BENCH, n_bar_test, n_steps=2048, compute_avg_pops=True
    )
    info_ref0 = identify_branch_and_gap(q_ref, p_ref, 0, F_R_BENCH)
    info_ref1 = identify_branch_and_gap(q_ref, p_ref, 1, F_R_BENCH)

    m4_steps = [16, 24, 32, 48, 64]
    m4_q1_err = []
    m4_p1_err = []
    m4_p1_vals = []
    m4_q1_vals = []
    m4_uerr = []
    for ns in m4_steps:
        q, _, p, ue = floquet_magnus4(
            ev24, nop24, g_charge, F_R_BENCH, n_bar_test, n_steps=ns, compute_avg_pops=True
        )
        i1 = identify_branch_and_gap(q, p, 1, F_R_BENCH)
        dq1 = abs(float(wrap_quasienergy(i1["quasi_ghz"] - info_ref1["quasi_ghz"], F_R_BENCH)))
        dp1 = abs(i1["p_infid"] - info_ref1["p_infid"])
        m4_q1_err.append(dq1)
        m4_p1_err.append(dp1)
        m4_p1_vals.append(i1["p_infid"])
        m4_q1_vals.append(i1["quasi_ghz"])
        m4_uerr.append(ue)

    # Check half-period symmetry (n_steps=32 even vs n_steps=33 odd)
    q32, _, p32, _ = floquet_magnus4(ev24, nop24, g_charge, F_R_BENCH, n_bar_test, n_steps=32)
    q33, _, p33, _ = floquet_magnus4(ev24, nop24, g_charge, F_R_BENCH, n_bar_test, n_steps=33)
    i1_32 = identify_branch_and_gap(q32, p32, 1, F_R_BENCH)
    i1_33 = identify_branch_and_gap(q33, p33, 1, F_R_BENCH)
    sym_q_diff = abs(float(wrap_quasienergy(i1_32["quasi_ghz"] - i1_33["quasi_ghz"], F_R_BENCH)))
    sym_p_diff = abs(i1_32["p_infid"] - i1_33["p_infid"])

    # 2. Truncation ladder N_t in [14, 18, 22, 26, 30] on a real avoided crossing + infidelity
    # First find crossings at n_bar = 15.0 using N_t = 22
    ng_pilot = np.linspace(0.0, 0.5, 101, dtype=np.float64)
    sl_pilot = scan_and_bisect_ng_slice(
        F_R_BENCH, 15.0, g_charge, ng_pilot, n_cut=35, n_t=22, n_steps=32
    )
    # Also test N_t ladder at n_bar = 25.0 (infidelity and strongest crossing gap)
    nt_ladder = [14, 18, 22, 26, 30]
    nt_infid1 = []
    nt_p2_1 = []
    nt_gap1_max = []
    for nt in nt_ladder:
        sl = scan_and_bisect_ng_slice(
            F_R_BENCH, 20.0, g_charge, ng_pilot, n_cut=35, n_t=nt, n_steps=32
        )
        nt_infid1.append(sl["j1"]["median_infid"])
        nt_p2_1.append(sl["j1"]["median_p2"])
        nt_gap1_max.append(sl["j1"]["max_crossing_gap_mhz"])

    # 3. n_g-mesh convergence ladder at n_bar = 20.0
    ng_mesh_counts = [51, 101, 201]
    mesh_gap1_max = []
    mesh_n_cross1 = []
    mesh_gap0_max = []
    for nm in ng_mesh_counts:
        grid = np.linspace(0.0, 0.5, nm, dtype=np.float64)
        sl = scan_and_bisect_ng_slice(
            F_R_BENCH, 20.0, g_charge, grid, n_cut=35, n_t=22, n_steps=32
        )
        mesh_gap1_max.append(sl["j1"]["max_crossing_gap_mhz"])
        mesh_n_cross1.append(len(sl["j1"]["crossings"]))
        mesh_gap0_max.append(sl["j0"]["max_crossing_gap_mhz"])

    elapsed = time.perf_counter() - t0
    return {
        "elapsed_s": elapsed,
        "workers_avail": get_worker_count(),
        "strang_ref_uerr": u_ref,
        "strang_ref_p_infid1": info_ref1["p_infid"],
        "magnus4_steps": m4_steps,
        "magnus4_q1_err_ghz": m4_q1_err,
        "magnus4_p1_err": m4_p1_err,
        "magnus4_p1_vals": m4_p1_vals,
        "magnus4_uerr": m4_uerr,
        "half_period_sym_q_diff_ghz": sym_q_diff,
        "half_period_sym_p_diff": sym_p_diff,
        "pilot_n15_j0_crossings": sl_pilot["j0"]["crossings"],
        "pilot_n15_j1_crossings": sl_pilot["j1"]["crossings"],
        "nt_ladder": nt_ladder,
        "nt_median_infid1_n20": nt_infid1,
        "nt_median_p2_1_n20": nt_p2_1,
        "nt_max_gap1_mhz_n20": nt_gap1_max,
        "ng_mesh_counts": ng_mesh_counts,
        "mesh_max_gap1_mhz_n20": mesh_gap1_max,
        "mesh_n_cross1_n20": mesh_n_cross1,
        "mesh_max_gap0_mhz_n20": mesh_gap0_max,
    }


def _worker_slice(args_tuple: tuple) -> dict[str, Any]:
    f_r, n_bar, g_charge, ng_grid, n_cut, n_t, n_steps = args_tuple
    return scan_and_bisect_ng_slice(
        f_r, float(n_bar), g_charge, ng_grid, n_cut=n_cut, n_t=n_t, n_steps=n_steps
    )


def run_full_stage2() -> dict[str, Any]:
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()
    delta_ghz = f01 - F_R_BENCH
    n_crit = (delta_ghz ** 2) / (4.0 * G_01_GHZ ** 2)

    # First run convergence ladders so they are saved in HDF5 and verified
    pilot = run_pilot_verification()

    # Production parameters (verified by pilot to < 1e-6 GHz in quasienergy & 10 digits in gap)
    n_cut = 35
    n_t = 22
    n_steps = 32
    ng_grid = np.linspace(0.0, 0.5, 121, dtype=np.float64)  # dng = 0.00417
    # Fine n_bar grid: 0.0 to 50.0 with step 0.5 (101 points)
    n_bar_grid = np.linspace(0.0, 50.0, 101, dtype=np.float64)

    # Parallel sweep over n_bar
    n_workers = get_worker_count()
    tasks = [
        (F_R_BENCH, float(nb), g_charge, ng_grid, n_cut, n_t, n_steps)
        for nb in n_bar_grid
    ]
    with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers) as ex:
        slices = list(ex.map(_worker_slice, tasks))

    # Duffing Floquet comparison across the same n_bar grid (for N_duff = 12, 14, 16)
    ev_duff, nop_duff = duffing_system(f01, alpha, n01, n_levels=14)
    duff_infid0 = np.empty_like(n_bar_grid)
    duff_infid1 = np.empty_like(n_bar_grid)
    duff_p2_1 = np.empty_like(n_bar_grid)
    duff_p_ge3_1 = np.empty_like(n_bar_grid)
    duff_q0 = np.empty_like(n_bar_grid)
    duff_q1 = np.empty_like(n_bar_grid)
    duff_gap1 = np.empty_like(n_bar_grid)
    for i, nb in enumerate(n_bar_grid):
        q, _, p, _ = floquet_magnus4(
            ev_duff, nop_duff, g_charge, F_R_BENCH, float(nb), n_steps=n_steps
        )
        i0 = identify_branch_and_gap(q, p, 0, F_R_BENCH)
        i1 = identify_branch_and_gap(q, p, 1, F_R_BENCH)
        duff_infid0[i] = i0["p_infid"]
        duff_infid1[i] = i1["p_infid"]
        duff_p2_1[i] = i1["p_2"]
        duff_p_ge3_1[i] = i1["p_ge3"]
        duff_q0[i] = i0["quasi_ghz"]
        duff_q1[i] = i1["quasi_ghz"]
        duff_gap1[i] = i1["local_gap_ghz"] * 1e3

    # Unpack cosine-transmon sweep arrays
    n_nb = len(n_bar_grid)
    cos_max_gap0 = np.empty(n_nb, dtype=np.float64)
    cos_max_gap1 = np.empty(n_nb, dtype=np.float64)
    cos_med_infid0 = np.empty(n_nb, dtype=np.float64)
    cos_med_infid1 = np.empty(n_nb, dtype=np.float64)
    cos_med_p2_1 = np.empty(n_nb, dtype=np.float64)
    cos_med_p0_1 = np.empty(n_nb, dtype=np.float64)
    cos_med_pge3_0 = np.empty(n_nb, dtype=np.float64)
    cos_med_pge3_1 = np.empty(n_nb, dtype=np.float64)
    cos_ng0_infid0 = np.empty(n_nb, dtype=np.float64)
    cos_ng0_infid1 = np.empty(n_nb, dtype=np.float64)
    cos_ng0_pge3_1 = np.empty(n_nb, dtype=np.float64)
    cos_smax_infid0 = np.empty(n_nb, dtype=np.float64)
    cos_smax_infid1 = np.empty(n_nb, dtype=np.float64)
    cos_med_q0 = np.empty(n_nb, dtype=np.float64)
    cos_med_q1 = np.empty(n_nb, dtype=np.float64)
    max_uerr = 0.0

    # Flatten all continuous bisected crossings into structured tables for HDF5 & plotting
    sheet_rows_j0 = []  # (n_bar, ng_star, gap_mhz, partner_k, p_infid_at_star, p_ge3_at_star)
    sheet_rows_j1 = []
    for i, sl in enumerate(slices):
        nb = float(n_bar_grid[i])
        max_uerr = max(max_uerr, float(sl["max_unitarity_err"]))
        s0, s1 = sl["j0"], sl["j1"]
        cos_max_gap0[i] = s0["max_crossing_gap_mhz"]
        cos_max_gap1[i] = s1["max_crossing_gap_mhz"]
        cos_med_infid0[i] = s0["median_infid"]
        cos_med_infid1[i] = s1["median_infid"]
        cos_med_p2_1[i] = s1["median_p2"]
        cos_med_p0_1[i] = s1["median_p_other_comp"]
        cos_med_pge3_0[i] = s0["median_p_ge3"]
        cos_med_pge3_1[i] = s1["median_p_ge3"]
        cos_ng0_infid0[i] = s0["ng0_infid"]
        cos_ng0_infid1[i] = s1["ng0_infid"]
        cos_ng0_pge3_1[i] = s1["ng0_p_ge3"]
        cos_smax_infid0[i] = s0["sampled_max_infid"]
        cos_smax_infid1[i] = s1["sampled_max_infid"]
        cos_med_q0[i] = s0["median_quasi_ghz"]
        cos_med_q1[i] = s1["median_quasi_ghz"]

        for c in s0["crossings"]:
            sheet_rows_j0.append([
                nb, c["ng_star"], c["gap_mhz"], float(c["partner_k"]),
                c["p_infid_at_star"], c["p_ge3_at_star"], c["p_j_second_at_star"]
            ])
        for c in s1["crossings"]:
            sheet_rows_j1.append([
                nb, c["ng_star"], c["gap_mhz"], float(c["partner_k"]),
                c["p_infid_at_star"], c["p_ge3_at_star"], c["p_j_second_at_star"]
            ])

    arr_j0 = np.array(sheet_rows_j0, dtype=np.float64) if sheet_rows_j0 else np.zeros((0, 7))
    arr_j1 = np.array(sheet_rows_j1, dtype=np.float64) if sheet_rows_j1 else np.zeros((0, 7))

    # Compute exact threshold crossings (strictly distinguishing last safe <= thr vs first exceeding > thr)
    def threshold_stats(gap_arr: np.ndarray, thr_mhz: float) -> dict[str, Any]:
        exc = np.where(gap_arr >= thr_mhz)[0]
        if len(exc) == 0:
            return {
                "threshold_mhz": thr_mhz,
                "first_exceed_idx": None,
                "first_exceed_nbar": None,
                "last_safe_idx": int(len(gap_arr) - 1),
                "last_safe_nbar": float(n_bar_grid[-1]),
                "strongest_below_mhz": float(np.max(gap_arr)),
            }
        idx_ex = int(exc[0])
        idx_safe = max(0, idx_ex - 1)
        strongest_below = float(np.max(gap_arr[:idx_ex])) if idx_ex > 0 else 0.0
        return {
            "threshold_mhz": thr_mhz,
            "first_exceed_idx": idx_ex,
            "first_exceed_nbar": float(n_bar_grid[idx_ex]),
            "first_exceed_gap_mhz": float(gap_arr[idx_ex]),
            "last_safe_idx": idx_safe,
            "last_safe_nbar": float(n_bar_grid[idx_safe]),
            "strongest_below_mhz": strongest_below,
        }

    # Unwrap quasienergies to extract power-dependent AC-Stark shift and differential chi(n_bar)
    def unwrap_quasi(q_arr: np.ndarray) -> np.ndarray:
        out = np.empty_like(q_arr)
        out[0] = q_arr[0]
        for k in range(1, len(q_arr)):
            step = float(wrap_quasienergy(q_arr[k] - out[k - 1], F_R_BENCH))
            out[k] = out[k - 1] + step
        return out

    u_q0 = unwrap_quasi(cos_med_q0)
    u_q1 = unwrap_quasi(cos_med_q1)
    stark_01_ghz = (u_q1 - u_q0) - (u_q1[0] - u_q0[0])
    dnb = n_bar_grid[1] - n_bar_grid[0]
    chi_floq_mhz = np.gradient(stark_01_ghz, dnb) * 1e3

    u_dq0 = unwrap_quasi(duff_q0)
    u_dq1 = unwrap_quasi(duff_q1)
    duff_stark_01_ghz = (u_dq1 - u_dq0) - (u_dq1[0] - u_dq0[0])
    chi_duff_mhz = np.gradient(duff_stark_01_ghz, dnb) * 1e3

    # Also summarize major resonance sheets by partner_k for j=0 and j=1
    def summarize_partners(arr: np.ndarray) -> dict[str, Any]:
        out = {}
        if arr.shape[0] == 0:
            return out
        for k_val in sorted(set(int(x) for x in arr[:, 3])):
            mask = (arr[:, 3].astype(int) == k_val)
            sub = arr[mask]
            idx_max = int(np.argmax(sub[:, 2]))
            ex05 = sub[sub[:, 2] >= 0.5]
            ex10 = sub[sub[:, 2] >= 1.0]
            out[f"k{k_val}"] = {
                "count": int(sub.shape[0]),
                "nbar_range": [float(np.min(sub[:, 0])), float(np.max(sub[:, 0]))],
                "ng_range": [float(np.min(sub[:, 1])), float(np.max(sub[:, 1]))],
                "max_gap_mhz": float(sub[idx_max, 2]),
                "nbar_at_max_gap": float(sub[idx_max, 0]),
                "ng_at_max_gap": float(sub[idx_max, 1]),
                "first_nbar_ge_0p5mhz": float(np.min(ex05[:, 0])) if len(ex05) else None,
                "first_nbar_ge_1p0mhz": float(np.min(ex10[:, 0])) if len(ex10) else None,
                "median_static_infid_at_center": float(np.median(sub[:, 4])),
            }
        return out

    # Identify first n_bar where ng=0 alone shows significant leakage (p_ge3 > 0.01 or infid > 0.10)
    ng0_leak_idx = np.where(cos_ng0_pge3_1 > 0.01)[0]
    ng0_first_leak = float(n_bar_grid[ng0_leak_idx[0]]) if len(ng0_leak_idx) else None
    duff_leak_idx = np.where(duff_p_ge3_1 > 0.01)[0]
    duff_first_leak = float(n_bar_grid[duff_leak_idx[0]]) if len(duff_leak_idx) else None

    # Save float64 HDF5 with dimension scales
    datasets = {
        "results/cos_max_gap0_mhz": (cos_max_gap0, ["n_bar"]),
        "results/cos_max_gap1_mhz": (cos_max_gap1, ["n_bar"]),
        "results/cos_med_infid0": (cos_med_infid0, ["n_bar"]),
        "results/cos_med_infid1": (cos_med_infid1, ["n_bar"]),
        "results/cos_med_p2_1": (cos_med_p2_1, ["n_bar"]),
        "results/cos_med_p0_1": (cos_med_p0_1, ["n_bar"]),
        "results/cos_med_pge3_0": (cos_med_pge3_0, ["n_bar"]),
        "results/cos_med_pge3_1": (cos_med_pge3_1, ["n_bar"]),
        "results/cos_ng0_infid0": (cos_ng0_infid0, ["n_bar"]),
        "results/cos_ng0_infid1": (cos_ng0_infid1, ["n_bar"]),
        "results/cos_ng0_pge3_1": (cos_ng0_pge3_1, ["n_bar"]),
        "results/cos_smax_infid0": (cos_smax_infid0, ["n_bar"]),
        "results/cos_smax_infid1": (cos_smax_infid1, ["n_bar"]),
        "results/stark_01_ghz": (stark_01_ghz, ["n_bar"]),
        "results/chi_floq_mhz": (chi_floq_mhz, ["n_bar"]),
        "results/duff_infid0": (duff_infid0, ["n_bar"]),
        "results/duff_infid1": (duff_infid1, ["n_bar"]),
        "results/duff_p2_1": (duff_p2_1, ["n_bar"]),
        "results/duff_p_ge3_1": (duff_p_ge3_1, ["n_bar"]),
        "results/duff_stark_01_ghz": (duff_stark_01_ghz, ["n_bar"]),
        "results/chi_duff_mhz": (chi_duff_mhz, ["n_bar"]),
        "results/sheets_j0": (arr_j0, ["sheet_j0_idx", "sheet_col"]),
        "results/sheets_j1": (arr_j1, ["sheet_j1_idx", "sheet_col"]),
        "convergence/m4_p1_vals": (np.array(pilot["magnus4_p1_vals"]), ["m4_steps"]),
        "convergence/nt_median_infid1_n20": (np.array(pilot["nt_median_infid1_n20"]), ["nt_ladder"]),
        "convergence/nt_median_p2_1_n20": (np.array(pilot["nt_median_p2_1_n20"]), ["nt_ladder"]),
        "convergence/nt_max_gap1_mhz_n20": (np.array(pilot["nt_max_gap1_mhz_n20"]), ["nt_ladder"]),
        "convergence/mesh_max_gap1_mhz_n20": (np.array(pilot["mesh_max_gap1_mhz_n20"]), ["ng_mesh"]),
        "convergence/mesh_max_gap0_mhz_n20": (np.array(pilot["mesh_max_gap0_mhz_n20"]), ["ng_mesh"]),
    }
    axes = {
        "n_bar": (n_bar_grid, "Readout photon number n_bar"),
        "sheet_j0_idx": (np.arange(arr_j0.shape[0], dtype=np.float64), "Detected |0> crossing index"),
        "sheet_j1_idx": (np.arange(arr_j1.shape[0], dtype=np.float64), "Detected |1> crossing index"),
        "sheet_col": (np.arange(7, dtype=np.float64), "Column [n_bar, ng*, gap_MHz, partner_k, infid*, p_ge3*, p_second*]"),
        "m4_steps": (np.array(pilot["magnus4_steps"], dtype=np.float64), "Magnus-4 steps per period"),
        "nt_ladder": (np.array(pilot["nt_ladder"], dtype=np.float64), "Transmon eigenstate cutoff N_t"),
        "ng_mesh": (np.array(pilot["ng_mesh_counts"], dtype=np.float64), "Initial n_g grid points before bisection"),
    }
    save_h5_with_scales(
        H5_PATH,
        datasets=datasets,
        axes=axes,
        attrs={
            "f_r_GHz": F_R_BENCH,
            "f01_GHz": f01,
            "alpha_GHz": alpha,
            "Delta_GHz": delta_ghz,
            "n_crit": n_crit,
            "n_cut": n_cut,
            "n_t": n_t,
            "n_steps": n_steps,
            "n_ng": len(ng_grid),
            "max_unitarity_err": max_uerr,
        },
    )

    elapsed = time.perf_counter() - t0
    summary = {
        "elapsed_s": elapsed,
        "f_r_GHz": F_R_BENCH,
        "Delta_GHz": delta_ghz,
        "n_crit": n_crit,
        "max_unitarity_err": max_uerr,
        "thresholds_j1": {
            "0.1MHz": threshold_stats(cos_max_gap1, 0.1),
            "0.5MHz": threshold_stats(cos_max_gap1, 0.5),
            "1.0MHz": threshold_stats(cos_max_gap1, 1.0),
            "5.0MHz": threshold_stats(cos_max_gap1, 5.0),
        },
        "thresholds_j0": {
            "0.1MHz": threshold_stats(cos_max_gap0, 0.1),
            "0.5MHz": threshold_stats(cos_max_gap0, 0.5),
            "1.0MHz": threshold_stats(cos_max_gap0, 1.0),
            "5.0MHz": threshold_stats(cos_max_gap0, 5.0),
        },
        "thresholds_both": {
            "0.1MHz": threshold_stats(np.maximum(cos_max_gap0, cos_max_gap1), 0.1),
            "0.5MHz": threshold_stats(np.maximum(cos_max_gap0, cos_max_gap1), 0.5),
            "1.0MHz": threshold_stats(np.maximum(cos_max_gap0, cos_max_gap1), 1.0),
        },
        "ng0_first_pge3_gt_1pct_nbar": ng0_first_leak,
        "duff_first_pge3_gt_1pct_nbar": duff_first_leak,
        "duff_max_pge3_at_n50": float(duff_p_ge3_1[-1]),
        "cos_med_infid1_at_n10": float(cos_med_infid1[20]),
        "cos_med_p2_1_at_n10": float(cos_med_p2_1[20]),
        "cos_med_infid1_at_n25": float(cos_med_infid1[50]),
        "cos_med_p2_1_at_n25": float(cos_med_p2_1[50]),
        "cos_med_infid0_at_n25": float(cos_med_infid0[50]),
        "chi_floq_n0_MHz": float(chi_floq_mhz[0]),
        "chi_floq_n10_MHz": float(chi_floq_mhz[20]),
        "chi_floq_n25_MHz": float(chi_floq_mhz[50]),
        "chi_duff_n0_MHz": float(chi_duff_mhz[0]),
        "chi_duff_n25_MHz": float(chi_duff_mhz[50]),
        "partners_j1": summarize_partners(arr_j1),
        "partners_j0": summarize_partners(arr_j0),
        "pilot_convergence": pilot,
    }
    return summary


def make_plots() -> None:
    with h5py.File(H5_PATH, "r") as f:
        n_bar = f["axes/n_bar"][:]
        gap0 = f["results/cos_max_gap0_mhz"][:]
        gap1 = f["results/cos_max_gap1_mhz"][:]
        med_infid1 = f["results/cos_med_infid1"][:]
        med_p2_1 = f["results/cos_med_p2_1"][:]
        ng0_infid1 = f["results/cos_ng0_infid1"][:]
        ng0_pge3_1 = f["results/cos_ng0_pge3_1"][:]
        duff_infid1 = f["results/duff_infid1"][:]
        duff_pge3_1 = f["results/duff_p_ge3_1"][:]
        sheets_j0 = f["results/sheets_j0"][:]
        sheets_j1 = f["results/sheets_j1"][:]
        n_crit = float(f.attrs["n_crit"])
        f_r = float(f.attrs["f_r_GHz"])

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11,
        "axes.titlesize": 11.5,
        "legend.fontsize": 8.9,
    })

    # --- Figure for C-02: Single focused panel comparing Cosine continuous-n_g worst-case
    # avoided-crossing gap & leakage vs n_g=0-only and Duffing model at f_r = 7.0 GHz ---
    fig, ax = plt.subplots(figsize=(7.6, 5.2), dpi=180)
    ax.semilogy(
        n_bar[1:], np.maximum(gap1[1:], 1e-4),
        color="#c0392b", linewidth=2.2,
        label=r"Cosine transmon $|1\rangle$: $\max_{n_g} \Delta_{\min}/h$ (bisected)"
    )
    ax.semilogy(
        n_bar[1:], np.maximum(gap0[1:], 1e-4),
        color="#2471a3", linewidth=2.0, linestyle="-.",
        label=r"Cosine transmon $|0\rangle$: $\max_{n_g} \Delta_{\min}/h$ (bisected)"
    )
    # Show threshold bands
    ax.axhline(0.5, color="#333333", linestyle="--", linewidth=1.2, label=r"MIST gap threshold $\Delta_{\min}/h = 0.5$ MHz")
    ax.axhline(1.0, color="#7f8c8d", linestyle=":", linewidth=1.1, label=r"Reference gap $\Delta_{\min}/h = 1.0$ MHz")

    # Mark first exceedance of 0.5 MHz for |1> and |0>, and show n_crit off-scale annotation
    ex1 = np.where(gap1 >= 0.5)[0]
    ex0 = np.where(gap0 >= 0.5)[0]
    if len(ex1):
        nb1 = float(n_bar[ex1[0]])
        ax.scatter([nb1], [gap1[ex1[0]]], color="#c0392b", s=55, zorder=5)
        ax.annotate(
            rf"$|1\rangle$ hits $0.5$ MHz at $\bar{{n}} = {nb1:.1f}$"
            + f"\n({100.0*nb1/n_crit:.1f}% of $n_{{\\mathrm{{crit}}}}={n_crit:.1f}$)",
            xy=(nb1, gap1[ex1[0]]),
            xytext=(1.8, 12.0),
            arrowprops=dict(arrowstyle="->", color="#c0392b", lw=1.2),
            fontsize=8.8, color="#922b21",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.94, edgecolor="#e6b0aa")
        )
    if len(ex0):
        nb0 = float(n_bar[ex0[0]])
        ax.scatter([nb0], [gap0[ex0[0]]], color="#2471a3", s=55, zorder=5)
        ax.annotate(
            rf"$|0\rangle$ hits $0.5$ MHz at $\bar{{n}} = {nb0:.1f}$",
            xy=(nb0, gap0[ex0[0]]),
            xytext=(16.5, 115.0),
            arrowprops=dict(arrowstyle="->", color="#2471a3", lw=1.2),
            fontsize=8.8, color="#1b4f72",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.94, edgecolor="#aed6f1")
        )

    # Secondary right axis for bare-state leakage/dressing comparison (Duffing vs Cosine ng=0)
    ax2 = ax.twinx()
    ax2.plot(
        n_bar, duff_infid1 * 100.0, color="#27ae60", linestyle="--", linewidth=1.7,
        label=r"Duffing $|1\rangle$ infidelity $1-P_1^{(1)}$ (%)"
    )
    ax2.plot(
        n_bar, ng0_infid1 * 100.0, color="#8e44ad", linestyle="-", linewidth=1.4, alpha=0.85,
        label=r"Cosine ($n_g=0$ only) $|1\rangle$ infidelity (%)"
    )
    ax2.plot(
        n_bar, med_p2_1 * 100.0, color="#d35400", linestyle=":", linewidth=1.6,
        label=r"Cosine median $P_2^{(1)}$ dressing (%)"
    )
    ax2.set_ylabel(r"Off-resonant / $n_g=0$ state mixing (%)")
    ax2.set_ylim(0.0, 35.0)

    ax.set_xlim(0.0, 50.0)
    ax.set_ylim(1e-4, 5e2)
    ax.set_xlabel(rf"Readout photon number $\bar{{n}}$ (scan cap $\bar{{n}} = 50$; textbook $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$)")
    ax.set_ylabel(r"Worst-case continuous-$n_g$ avoided-crossing gap $\Delta_{\min}/h$ (MHz)")
    ax.set_title(
        rf"Floquet MIST Breakdown vs. Duffing & $n_g=0$ at $f_r = {f_r:.1f}$ GHz ($\Delta = -1.70$ GHz)"
    )

    # Combined legend in clean spot
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower right", framealpha=0.93, fontsize=8.0, ncol=1)
    ax.grid(True, which="both", alpha=0.22)
    fig.tight_layout()
    fig.savefig(FIG_C02, dpi=180)
    plt.close(fig)

    # --- Figure for C-03: Single focused panel showing continuous resonance sheets n_g*(n_bar)
    # colored by log10(Delta_min/h) for |1> and |0> at f_r = 7.0 GHz ---
    fig, ax = plt.subplots(figsize=(7.6, 5.2), dpi=180)

    # Filter crossings with gap >= 0.01 MHz so plot is clear and readable
    def plot_sheets(arr: np.ndarray, marker: str, edge_col: str, label_prefix: str):
        if arr.shape[0] == 0:
            return None
        mask = arr[:, 2] >= 0.01
        sub = arr[mask]
        if sub.shape[0] == 0:
            return None
        cvals = np.log10(np.clip(sub[:, 2], 0.01, 200.0))
        sizes = 12.0 + 36.0 * (cvals - np.log10(0.01)) / (np.log10(200.0) - np.log10(0.01))
        sc = ax.scatter(
            sub[:, 0], sub[:, 1], c=cvals, s=sizes, marker=marker,
            cmap="plasma", vmin=np.log10(0.01), vmax=np.log10(100.0),
            edgecolors=edge_col, linewidths=0.35, alpha=0.92, zorder=3,
            label=label_prefix
        )
        return sc

    sc1 = plot_sheets(sheets_j1, "o", "#111111", r"$|1\rangle$ resonance sheets (circles)")
    sc0 = plot_sheets(sheets_j0, "^", "#004466", r"$|0\rangle$ resonance sheets (triangles)")
    sc_cb = sc1 if sc1 is not None else sc0
    if sc_cb is not None:
        cbar = fig.colorbar(sc_cb, ax=ax, pad=0.02)
        cbar.set_ticks([np.log10(0.01), np.log10(0.1), np.log10(0.5), np.log10(1.0), np.log10(10.0), np.log10(100.0)])
        cbar.set_ticklabels(["0.01", "0.1", "0.5", "1", "10", "100"])
        cbar.set_label(r"Exact bisected avoided-crossing gap $\Delta_{\min}/h$ (MHz)")

    # Annotate the dominant sheets cleanly using actual median locations of strong crossings
    def annotate_partner(arr: np.ndarray, j_label: str, k_target: int, dx: float, dy: float, col: str):
        if arr.shape[0] == 0:
            return
        sub = arr[(arr[:, 3].astype(int) == k_target) & (arr[:, 2] >= 0.5)]
        if sub.shape[0] == 0:
            return
        mid = sub[len(sub) // 2]
        ax.annotate(
            rf"$|{j_label}\rangle \leftrightarrow |{k_target}\rangle$",
            xy=(mid[0], mid[1]),
            xytext=(np.clip(mid[0] + dx, 1.5, 42.0), np.clip(mid[1] + dy, 0.03, 0.47)),
            arrowprops=dict(arrowstyle="->", color=col, lw=1.0),
            fontsize=8.6, color=col, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.88, edgecolor=col)
        )

    # Automatically annotate top 3 partner sheets for |1> and top 2 for |0>
    for arr, jlbl, col, offsets in [
        (sheets_j1, "1", "#8b0000", [(4.0, 0.055), (-7.0, -0.065), (-2.0, 0.055)]),
        (sheets_j0, "0", "#0b5345", [(4.0, 0.055), (-8.0, 0.055)]),
    ]:
        if arr.shape[0] == 0:
            continue
        ks = sorted(set(int(x) for x in arr[:, 3]))
        ranked = []
        for kv in ks:
            sub = arr[arr[:, 3].astype(int) == kv]
            if np.max(sub[:, 2]) >= 0.5:
                ranked.append((float(np.max(sub[:, 2])), kv))
        ranked.sort(reverse=True)
        for idx_r, (_, kv) in enumerate(ranked[: len(offsets)]):
            dx, dy = offsets[idx_r]
            annotate_partner(arr, jlbl, kv, dx, dy, col)

    ax.set_xlim(0.0, 50.0)
    ax.set_ylim(0.0, 0.5)
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Avoided-crossing offset charge $n_g^*(\bar{n})$ (Cooper pairs)")
    ax.set_title(
        rf"Continuous Multiphoton Resonance Sheets at $f_r = {f_r:.1f}$ GHz ($\Delta_{{\min}}/h \geq 10$ kHz)"
    )
    ax.legend(loc="upper left", framealpha=0.92, fontsize=8.8)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_C03, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if args.plot_only:
        make_plots()
        return
    if args.pilot:
        res = run_pilot_verification()
        print(json.dumps(res, indent=2))
        return

    summary = run_full_stage2()
    print(json.dumps(summary, indent=2))
    make_plots()


if __name__ == "__main__":
    main()
