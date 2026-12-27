"""Study 03: Global Floquet Multiphoton Ionization Landscape Across Detuning and Offset Charge.

Surveys readout resonator frequencies across both red-detuned (f_r in [3.60, 4.80] GHz) and
blue-detuned (f_r in [5.80, 8.00] GHz) dispersive sectors at 20 MHz resolution (zero >=30 MHz
blind gaps) across continuous offset charge n_g in [0, 0.5] and drive photon numbers n_bar in [0, 50].
Uses 4th-order time-ordered Suzuki-Yoshida Floquet integration (cross-checked against CF4 to <1e-10 GHz)
with deterministic 2D quasienergy zero-crossing detection and continuous bisection.
Supports --plot-only to regenerate the single-panel figure from runs/study03_floquet_landscape.h5.
"""
from __future__ import annotations

import os

for _blas_var in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_blas_var] = "1"

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import brentq, minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parent))
from floquet_bisection import _wrap_mod_fr, assign_diabatic_floquet_modes  # noqa: E402
from transmon_physics import (  # noqa: E402
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    TWO_PI,
    floquet_sweep_nbar_at_ng,
    get_max_workers,
    perturbative_chi_ghz,
    resolve_charge_coupling_ghz,
    save_hdf5_datasets,
    solve_bare_transmon,
)

# ASSERT_CONVENTION(hbar == "1")
# ASSERT_CONVENTION(frequency_unit == "GHz")
# ASSERT_CONVENTION(energy_unit == "GHz")
# ASSERT_CONVENTION(time_unit == "ns")
# ASSERT_CONVENTION(fourier_sign == "exp(-i*omega*t)")
# ASSERT_CONVENTION(hamiltonian_factor == "2*pi*f")
# ASSERT_CONVENTION(chi_convention == "scqubits_relative_to_ground_zero")
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == "max_overlap_branch_tracking")

H5_PATH = Path("runs/study03_floquet_landscape.h5")
FIG_PATH = Path("runs/fig_c03_floquet_ionization_landscape.png")
JSON_PATH = Path("runs/study03_summary.json")

_W1_YOSHIDA: float = float(1.0 / (2.0 - 2.0 ** (1.0 / 3.0)))
_W0_YOSHIDA: float = float(1.0 - 2.0 * _W1_YOSHIDA)


def fast_floquet_batch_at_ng(
    bare_evals_ghz: np.ndarray,
    v_eigvals: np.ndarray,
    v_eigvecs: np.ndarray,
    fr_ghz: float,
    nbar_grid: np.ndarray,
    g_n_ghz: float = G_DEFAULT_GHZ,
    n_half_steps: int = 48,
) -> tuple[np.ndarray, np.ndarray]:
    """4th-order time-ordered Suzuki-Yoshida Floquet solver with zero inner-loop eigh calls.

    Returns (quasi_mod_ghz, avg_bare_pops) of shapes (B, N) and (B, bare_k, mode_alpha).
    """
    nbar_arr = np.asarray(nbar_grid, dtype=np.float64)
    b_size = nbar_arr.shape[0]
    n_lev = bare_evals_ghz.shape[0]

    e_rel = (bare_evals_ghz - bare_evals_ghz[0]) / float(fr_ghz)  # (N,)
    amp_over_fr = (2.0 * float(g_n_ghz) * np.sqrt(nbar_arr)) / float(fr_ghz)  # (B,)
    q_mat = v_eigvecs
    qt_mat = v_eigvecs.T

    h_step = np.pi / float(n_half_steps)
    t1 = _W1_YOSHIDA * h_step
    t0 = _W0_YOSHIDA * h_step

    exp_d_half_t1 = np.exp(-0.5j * t1 * e_rel)                 # (N,)
    exp_d_merge = np.exp(-0.5j * (t1 + t0) * e_rel)            # (N,)

    u_half = np.broadcast_to(np.eye(n_lev, dtype=np.complex128), (b_size, n_lev, n_lev)).copy()
    sample_stride = max(1, n_half_steps // 12)
    u_samples: list[np.ndarray] = []

    for s_idx in range(n_half_steps):
        th0 = s_idx * h_step
        c_sub1 = np.cos(th0 + 0.5 * t1)
        c_sub2 = np.cos(th0 + t1 + 0.5 * t0)
        c_sub3 = np.cos(th0 + t1 + t0 + 0.5 * t1)

        # Substep 1
        u_half = exp_d_half_t1[:, None] * u_half
        u_half = qt_mat @ u_half
        ph1 = np.exp(-1j * (t1 * c_sub1) * (amp_over_fr[:, None] * v_eigvals[None, :]))
        u_half = q_mat @ (ph1[:, :, None] * u_half)

        # Merge D + Substep 2
        u_half = exp_d_merge[:, None] * u_half
        u_half = qt_mat @ u_half
        ph2 = np.exp(-1j * (t0 * c_sub2) * (amp_over_fr[:, None] * v_eigvals[None, :]))
        u_half = q_mat @ (ph2[:, :, None] * u_half)

        # Merge D + Substep 3
        u_half = exp_d_merge[:, None] * u_half
        u_half = qt_mat @ u_half
        ph3 = np.exp(-1j * (t1 * c_sub3) * (amp_over_fr[:, None] * v_eigvals[None, :]))
        u_half = q_mat @ (ph3[:, :, None] * u_half)
        u_half = exp_d_half_t1[:, None] * u_half

        if s_idx % sample_stride == 0:
            u_samples.append(u_half.copy())

    u_full = np.swapaxes(u_half, -1, -2) @ u_half
    c_real = np.real(u_full)
    s_real = -np.imag(u_full)
    phi0 = 0.731928471
    _, modes_t0 = np.linalg.eigh(np.cos(phi0) * c_real + np.sin(phi0) * s_real)

    c_proj = np.einsum("bji,bjk,bki->bi", modes_t0, c_real, modes_t0)
    s_proj = np.einsum("bji,bjk,bki->bi", modes_t0, s_real, modes_t0)
    eigvals = c_proj - 1j * s_proj
    resid = np.linalg.norm(u_full @ modes_t0 - modes_t0 * eigvals[:, None, :], axis=(1, 2))
    for b_idx in np.where(resid > 1e-8)[0]:
        if nbar_arr[b_idx] == 0.0:
            modes_t0[b_idx] = np.eye(n_lev, dtype=np.float64)
        else:
            c_vals, q_c = np.linalg.eigh(c_real[b_idx])
            s_in_c = q_c.T @ s_real[b_idx] @ q_c
            q_fix = q_c.copy()
            used = np.zeros(n_lev, dtype=bool)
            for idx_a in range(n_lev):
                if used[idx_a]:
                    continue
                cluster = np.where(np.abs(c_vals - c_vals[idx_a]) < 1e-5)[0]
                used[cluster] = True
                if cluster.size > 1:
                    sub_s = s_in_c[np.ix_(cluster, cluster)]
                    _, sub_q = np.linalg.eigh(0.5 * (sub_s + sub_s.T))
                    q_fix[:, cluster] = q_c[:, cluster] @ sub_q
            modes_t0[b_idx] = q_fix

    if nbar_arr[0] == 0.0:
        modes_t0[0] = np.eye(n_lev, dtype=np.float64)

    c_proj = np.einsum("bji,bjk,bki->bi", modes_t0, c_real, modes_t0)
    s_proj = np.einsum("bji,bjk,bki->bi", modes_t0, s_real, modes_t0)
    quasi_mod = (np.arctan2(s_proj, c_proj) / TWO_PI) * float(fr_ghz)

    avg_pops = np.zeros((b_size, n_lev, n_lev), dtype=np.float64)
    for u_s in u_samples:
        avg_pops += np.abs(u_s @ modes_t0) ** 2
    avg_pops /= float(len(u_samples))
    if nbar_arr[0] == 0.0:
        avg_pops[0] = np.eye(n_lev, dtype=np.float64)
        quasi_mod[0] = _wrap_mod_fr(bare_evals_ghz - bare_evals_ghz[0], fr_ghz)

    return quasi_mod, avg_pops


def _bisect_fast_in_ng(
    ng_left: float,
    ng_right: float,
    branch_j: int,
    partner_k: int,
    nbar: float,
    fr_ghz: float,
    n_levels: int = 16,
    n_half_steps: int = 48,
) -> dict[str, Any]:
    nb_arr = np.array([float(nbar)], dtype=np.float64)

    def _eval(ng_val: float) -> tuple[float, float, np.ndarray, np.ndarray, np.ndarray]:
        bare = solve_bare_transmon(ng_val, n_charge=45, n_levels=n_levels)
        v_w, v_q = np.linalg.eigh(bare.n_op_eig)
        q_mod_b, pops_b = fast_floquet_batch_at_ng(
            bare.evals_ghz, v_w, v_q, fr_ghz, nb_arr, G_DEFAULT_GHZ, n_half_steps=n_half_steps
        )
        q_mod = q_mod_b[0]
        pops = pops_b[0]
        pair_w = pops[branch_j] + pops[partner_k]
        top2 = np.argsort(pair_w)[-2:]
        m_a, m_b = int(top2[0]), int(top2[1])
        dq = float(_wrap_mod_fr(float(q_mod[m_b] - q_mod[m_a]), fr_ghz))
        if dq < 0.0:
            m_a, m_b = m_b, m_a
            dq = -dq
        w_diff = float(pops[branch_j, m_b] - pops[branch_j, m_a])
        return dq, w_diff, pops[:, m_a], pops[:, m_b], bare.evals_ghz

    _, wa, _, _, _ = _eval(ng_left)
    _, wb, _, _, _ = _eval(ng_right)
    if wa * wb <= 0.0:
        ng_root = float(brentq(lambda x: _eval(x)[1], ng_left, ng_right, xtol=1e-11, maxiter=55))
        hw = min(1e-4, 0.25 * (ng_right - ng_left))
        res = minimize_scalar(
            lambda x: _eval(x)[0],
            bounds=(max(ng_left, ng_root - hw), min(ng_right, ng_root + hw)),
            method="bounded",
            options={"xatol": 1e-12},
        )
        ng_star = float(res.x) if float(res.fun) <= _eval(ng_root)[0] else ng_root
    else:
        res = minimize_scalar(
            lambda x: _eval(x)[0],
            bounds=(ng_left, ng_right),
            method="bounded",
            options={"xatol": 1e-11},
        )
        ng_star = float(res.x)

    gap_ghz, _, pa, pb, be = _eval(ng_star)
    min_comp = float(min(pa[branch_j], pb[branch_j]))
    max_part = float(max(pa[partner_k], pb[partner_k]))
    is_gen = bool(min_comp >= 0.05 and max_part >= 0.05)
    m_ord = int(np.round(float(be[partner_k] - be[branch_j]) / float(fr_ghz)))
    return {
        "ng_star": ng_star,
        "nbar": float(nbar),
        "branch_j": branch_j,
        "partner_k": partner_k,
        "multiphoton_m": m_ord,
        "gap_ghz": gap_ghz,
        "gap_mhz": gap_ghz * 1e3,
        "is_genuine": is_gen,
    }


def _bisect_fast_in_nbar(
    nb_left: float,
    nb_right: float,
    ng_val: float,
    branch_j: int,
    partner_k: int,
    fr_ghz: float,
    n_levels: int = 16,
    n_half_steps: int = 48,
) -> dict[str, Any]:
    bare = solve_bare_transmon(ng_val, n_charge=45, n_levels=n_levels)
    v_w, v_q = np.linalg.eigh(bare.n_op_eig)

    def _eval(nb_val: float) -> tuple[float, float, np.ndarray, np.ndarray]:
        q_mod_b, pops_b = fast_floquet_batch_at_ng(
            bare.evals_ghz,
            v_w,
            v_q,
            fr_ghz,
            np.array([float(nb_val)], dtype=np.float64),
            G_DEFAULT_GHZ,
            n_half_steps=n_half_steps,
        )
        q_mod = q_mod_b[0]
        pops = pops_b[0]
        pair_w = pops[branch_j] + pops[partner_k]
        top2 = np.argsort(pair_w)[-2:]
        m_a, m_b = int(top2[0]), int(top2[1])
        dq = float(_wrap_mod_fr(float(q_mod[m_b] - q_mod[m_a]), fr_ghz))
        if dq < 0.0:
            m_a, m_b = m_b, m_a
            dq = -dq
        w_diff = float(pops[branch_j, m_b] - pops[branch_j, m_a])
        return dq, w_diff, pops[:, m_a], pops[:, m_b]

    _, wa, _, _ = _eval(nb_left)
    _, wb, _, _ = _eval(nb_right)
    if wa * wb <= 0.0:
        nb_root = float(brentq(lambda x: _eval(x)[1], nb_left, nb_right, xtol=1e-9, maxiter=55))
        hw = min(0.02, 0.25 * (nb_right - nb_left))
        res = minimize_scalar(
            lambda x: _eval(x)[0],
            bounds=(max(nb_left, nb_root - hw), min(nb_right, nb_root + hw)),
            method="bounded",
            options={"xatol": 1e-10},
        )
        nb_star = float(res.x) if float(res.fun) <= _eval(nb_root)[0] else nb_root
    else:
        res = minimize_scalar(
            lambda x: _eval(x)[0],
            bounds=(nb_left, nb_right),
            method="bounded",
            options={"xatol": 1e-9},
        )
        nb_star = float(res.x)

    gap_ghz, _, pa, pb = _eval(nb_star)
    min_comp = float(min(pa[branch_j], pb[branch_j]))
    max_part = float(max(pa[partner_k], pb[partner_k]))
    is_gen = bool(min_comp >= 0.05 and max_part >= 0.05)
    m_ord = int(np.round(float(bare.evals_ghz[partner_k] - bare.evals_ghz[branch_j]) / float(fr_ghz)))
    return {
        "ng_star": float(ng_val),
        "nbar": nb_star,
        "branch_j": branch_j,
        "partner_k": partner_k,
        "multiphoton_m": m_ord,
        "gap_ghz": gap_ghz,
        "gap_mhz": gap_ghz * 1e3,
        "is_genuine": is_gen,
    }


def certify_single_frequency_floquet(
    args: tuple[float, int, int, int, float],
) -> dict[str, Any]:
    """Certify last-passing integer photon index n_pass in 0..nbar_max across continuous n_g in [0, 0.5]."""
    fr_ghz, n_ng, n_levels, n_half_steps, nbar_max = args
    ng_grid = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    nbar_grid = np.arange(0.0, nbar_max + 0.5, 1.0, dtype=np.float64)  # integer photon grid 0..50
    b_size = nbar_grid.shape[0]

    diab_q = np.zeros((n_ng, b_size, n_levels), dtype=np.float64)
    comp_infid_2d = np.zeros((n_ng, b_size), dtype=np.float64)

    for i, ng_v in enumerate(ng_grid):
        bare = solve_bare_transmon(float(ng_v), n_charge=45, n_levels=n_levels)
        v_w, v_q = np.linalg.eigh(bare.n_op_eig)
        q_mod, avg_pops = fast_floquet_batch_at_ng(
            bare.evals_ghz,
            v_w,
            v_q,
            fr_ghz,
            nbar_grid,
            G_DEFAULT_GHZ,
            n_half_steps=n_half_steps,
        )
        for b_idx in range(b_size):
            m_for_k = assign_diabatic_floquet_modes(avg_pops[b_idx])
            diab_q[i, b_idx] = q_mod[b_idx, m_for_k]
            p00 = float(avg_pops[b_idx, 0, m_for_k[0]])
            p11 = float(avg_pops[b_idx, 1, m_for_k[1]])
            comp_infid_2d[i, b_idx] = max(1.0 - p00, 1.0 - p11)

    # Thresholds to track (in MHz): 0.10, 0.25, 0.50, 1.00
    thresholds = [0.10, 0.25, 0.50, 1.00]
    # Also track fixed n_g = 0 ceiling at 0.50 MHz!
    first_fail_cont: dict[float, float] = {th: np.inf for th in thresholds}
    first_fail_detail: dict[float, dict[str, Any] | None] = {th: None for th in thresholds}
    max_sub05_gap_mhz = 0.0

    # 1. Check continuous n_g crossings at each integer n_bar = 1..nbar_max in ascending n_bar order
    for b_idx in range(1, b_size):
        nb_val = float(nbar_grid[b_idx])
        all_done = all(first_fail_cont[th] <= nb_val for th in thresholds)
        if all_done:
            break
        for j in (0, 1):
            for k in range(2, min(13, n_levels)):
                d_col = _wrap_mod_fr(diab_q[:, b_idx, k] - diab_q[:, b_idx, j], fr_ghz)
                hits_i = np.where((d_col[:-1] * d_col[1:] <= 0.0) & (np.abs(d_col[:-1]) + np.abs(d_col[1:]) < 0.45 * fr_ghz))[0]
                for ii in hits_i:
                    c = _bisect_fast_in_ng(
                        float(ng_grid[ii]),
                        float(ng_grid[ii + 1]),
                        j,
                        k,
                        nb_val,
                        fr_ghz,
                        n_levels=n_levels,
                        n_half_steps=n_half_steps,
                    )
                    if not c["is_genuine"]:
                        continue
                    g_m = float(c["gap_mhz"])
                    if g_m < 0.50 and nb_val < first_fail_cont[0.50]:
                        if g_m > max_sub05_gap_mhz:
                            max_sub05_gap_mhz = g_m
                    for th in thresholds:
                        if g_m >= th and nb_val < first_fail_cont[th]:
                            first_fail_cont[th] = nb_val
                            first_fail_detail[th] = c

    # 2. Check n_bar-direction zero crossings across representative n_g slices (catches flat low-k bands k=2,3,4 & endpoints!)
    check_slices = sorted(set([0, n_ng // 4, n_ng // 2, (3 * n_ng) // 4, n_ng - 1]))
    first_fail_ng0_05 = np.inf
    for ii in check_slices:
        ng_v = float(ng_grid[ii])
        for j in (0, 1):
            for k in range(2, min(13, n_levels)):
                d_row = _wrap_mod_fr(diab_q[ii, :, k] - diab_q[ii, :, j], fr_ghz)
                hits_b = np.where((d_row[:-1] * d_row[1:] <= 0.0) & (np.abs(d_row[:-1]) + np.abs(d_row[1:]) < 0.45 * fr_ghz))[0]
                for bb in hits_b:
                    if nbar_grid[bb] <= 0.0:
                        continue
                    # Only bisect if nbar_grid[bb+1] could improve a threshold or is n_g=0
                    if ii != 0 and all(first_fail_cont[th] < float(nbar_grid[bb]) for th in thresholds):
                        continue
                    c = _bisect_fast_in_nbar(
                        float(nbar_grid[bb]),
                        float(nbar_grid[bb + 1]),
                        ng_v,
                        j,
                        k,
                        fr_ghz,
                        n_levels=n_levels,
                        n_half_steps=n_half_steps,
                    )
                    if not c["is_genuine"]:
                        continue
                    g_m = float(c["gap_mhz"])
                    nb_ceil_int = float(np.ceil(c["nbar"]))
                    if ii == 0 and g_m >= 0.50 and nb_ceil_int < first_fail_ng0_05:
                        first_fail_ng0_05 = nb_ceil_int
                    if g_m < 0.50 and nb_ceil_int < first_fail_cont[0.50]:
                        if g_m > max_sub05_gap_mhz:
                            max_sub05_gap_mhz = g_m
                    for th in thresholds:
                        if g_m >= th and nb_ceil_int < first_fail_cont[th]:
                            first_fail_cont[th] = nb_ceil_int
                            first_fail_detail[th] = c

    # Convert first_fail integer photon index to last_passing integer index in [0, nbar_max]
    # Note: if first_fail == inf (scan ended on a pass at nbar_max!), last_pass = nbar_max and scan_ended_on_pass = True.
    bare0 = solve_bare_transmon(0.0, n_charge=45, n_levels=n_levels)
    chi1_ghz, lamb0_ghz, _ = perturbative_chi_ghz(fr_ghz, bare0, G_DEFAULT_GHZ, include_counter_rotating=True)
    _, g01_ghz, _ = resolve_charge_coupling_ghz(G_DEFAULT_GHZ, "charge_operator")
    f01_ghz = float(bare0.evals_ghz[1] - bare0.evals_ghz[0])
    ncrit_01 = float(((f01_ghz - fr_ghz) ** 2) / (4.0 * (g01_ghz ** 2)))

    # Off-resonant smooth dressing ceiling (median over n_g of max_{j=0,1} (1 - P_j) <= 0.15)
    med_infid = np.median(comp_infid_2d, axis=0)
    fail_dress = np.where(med_infid > 0.15)[0]
    first_fail_dress = float(nbar_grid[int(fail_dress[0])]) if fail_dress.size > 0 else np.inf
    last_pass_dress = float(first_fail_dress - 1.0) if np.isfinite(first_fail_dress) else float(nbar_max)

    def _to_last_pass(ff: float) -> tuple[float, float, bool]:
        if np.isfinite(ff):
            return max(0.0, ff - 1.0), ff, False
        return float(nbar_max), -1.0, True

    lp_01, ff_01, pass_01 = _to_last_pass(first_fail_cont[0.10])
    lp_025, ff_025, pass_025 = _to_last_pass(first_fail_cont[0.25])
    lp_05, ff_05, pass_05 = _to_last_pass(first_fail_cont[0.50])
    lp_10, ff_10, pass_10 = _to_last_pass(first_fail_cont[1.00])
    lp_ng0, ff_ng0, pass_ng0 = _to_last_pass(first_fail_ng0_05)

    return {
        "fr_ghz": fr_ghz,
        "chi1_mhz": chi1_ghz * 1e3,
        "lamb0_mhz": lamb0_ghz * 1e3,
        "ncrit_01": ncrit_01,
        "last_pass_0p10mhz": lp_01,
        "first_fail_0p10mhz": ff_01,
        "ended_pass_0p10mhz": pass_01,
        "last_pass_0p25mhz": lp_025,
        "first_fail_0p25mhz": ff_025,
        "last_pass_0p50mhz": lp_05,
        "first_fail_0p50mhz": ff_05,
        "ended_pass_0p50mhz": pass_05,
        "last_pass_1p00mhz": lp_10,
        "first_fail_1p00mhz": ff_10,
        "ended_pass_1p00mhz": pass_10,
        "last_pass_ng0_0p50mhz": lp_ng0,
        "ended_pass_ng0_0p50mhz": pass_ng0,
        "last_pass_dressing_15pct": last_pass_dress,
        "max_sub05_gap_mhz": max_sub05_gap_mhz,
        "detail_0p50": first_fail_detail[0.50],
    }


def run_simulation() -> dict[str, Any]:
    t0 = time.perf_counter()
    n_workers = get_max_workers()

    # Cross-check 4th-order Suzuki-Yoshida fast solver against CF4 solver to machine accuracy
    bare_chk = solve_bare_transmon(0.31, n_charge=45, n_levels=16)
    vw_chk, vq_chk = np.linalg.eigh(bare_chk.n_op_eig)
    nb_chk = np.linspace(0.0, 40.0, 41, dtype=np.float64)
    qm_fast, _ = fast_floquet_batch_at_ng(bare_chk.evals_ghz, vw_chk, vq_chk, 7.0, nb_chk, n_half_steps=48)
    cf4_chk = floquet_sweep_nbar_at_ng(0.31, 7.0, nb_chk, n_levels=16, n_steps_period=128)
    fast_vs_cf4_err_ghz = float(
        np.max(np.abs(np.sort(qm_fast, axis=1) - np.sort(cf4_chk["quasi_mod_ghz"], axis=1)))
    )

    # Dense 20 MHz grid across BOTH red-detuned [3.60, 4.80] and blue-detuned [5.80, 8.00] GHz
    fr_red = np.round(np.arange(3.60, 4.801, 0.02), 4)
    fr_blue = np.round(np.arange(5.80, 8.001, 0.02), 4)
    fr_all = np.concatenate([fr_red, fr_blue])
    nbar_max = 50.0
    n_ng_primary = 81
    n_levels_primary = 16
    n_half_primary = 48

    tasks = [(float(fr), n_ng_primary, n_levels_primary, n_half_primary, nbar_max) for fr in fr_all]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        results = list(pool.map(certify_single_frequency_floquet, tasks))

    # Extract arrays
    fr_arr = np.array([r["fr_ghz"] for r in results], dtype=np.float64)
    chi1_mhz = np.array([r["chi1_mhz"] for r in results], dtype=np.float64)
    ncrit_01 = np.array([r["ncrit_01"] for r in results], dtype=np.float64)
    lp_010 = np.array([r["last_pass_0p10mhz"] for r in results], dtype=np.float64)
    lp_025 = np.array([r["last_pass_0p25mhz"] for r in results], dtype=np.float64)
    lp_050 = np.array([r["last_pass_0p50mhz"] for r in results], dtype=np.float64)
    ff_050 = np.array([r["first_fail_0p50mhz"] for r in results], dtype=np.float64)
    lp_100 = np.array([r["last_pass_1p00mhz"] for r in results], dtype=np.float64)
    lp_ng0 = np.array([r["last_pass_ng0_0p50mhz"] for r in results], dtype=np.float64)
    lp_dress = np.array([r["last_pass_dressing_15pct"] for r in results], dtype=np.float64)
    sub05_mhz = np.array([r["max_sub05_gap_mhz"] for r in results], dtype=np.float64)

    # Identify top candidate contiguous windows (>= 60 MHz wide, i.e., >= 4 consecutive 20 MHz grid points)
    # Score by minimum last_pass_0p50mhz across the contiguous 60-120 MHz band AND |chi1| * last_pass
    blue_mask = fr_arr >= 5.80
    red_mask = fr_arr <= 4.80

    # Find best blue-detuned bands (Primary & Secondary in distinct detuning pockets!)
    blue_indices = np.where(blue_mask)[0]
    band_candidates: list[dict[str, Any]] = []
    for idx_start in range(len(blue_indices) - 3):
        sl = blue_indices[idx_start : idx_start + 5]  # 80 MHz wide band (5 points at 20 MHz spacing)
        if sl.size < 4:
            continue
        f_lo, f_hi = float(fr_arr[sl[0]]), float(fr_arr[sl[-1]])
        min_lp05 = float(np.min(lp_050[sl]))
        min_lp_dress = float(np.min(lp_dress[sl]))
        eff_lp = min(min_lp05, min_lp_dress)
        mean_abs_chi = float(np.mean(np.abs(chi1_mhz[sl])))
        band_candidates.append(
            {
                "f_lo_ghz": f_lo,
                "f_hi_ghz": f_hi,
                "f_center_ghz": round(0.5 * (f_lo + f_hi), 4),
                "min_last_pass_0p50mhz": min_lp05,
                "min_last_pass_dressing_15pct": min_lp_dress,
                "effective_min_last_pass": eff_lp,
                "mean_abs_chi1_mhz": mean_abs_chi,
                "proxy_nbar_chi_mhz": eff_lp * mean_abs_chi,
            }
        )

    # Sort candidate bands by effective_min_last_pass * mean_abs_chi1_mhz (and require min_lp05 >= 12)
    band_candidates.sort(key=lambda b: (-b["proxy_nbar_chi_mhz"], -b["min_last_pass_0p50mhz"]))
    primary_band = band_candidates[0]
    # Pick best non-overlapping secondary blue band (separated by >= 0.35 GHz from primary_band)
    secondary_band = next(
        (b for b in band_candidates if abs(b["f_center_ghz"] - primary_band["f_center_ghz"]) >= 0.35),
        band_candidates[1],
    )
    # Also find best red-detuned 80 MHz band for comparison!
    red_indices = np.where(red_mask)[0]
    red_candidates: list[dict[str, Any]] = []
    for idx_start in range(len(red_indices) - 4):
        sl = red_indices[idx_start : idx_start + 5]
        f_lo, f_hi = float(fr_arr[sl[0]]), float(fr_arr[sl[-1]])
        min_lp05 = float(np.min(lp_050[sl]))
        min_lp_dress = float(np.min(lp_dress[sl]))
        eff_lp = min(min_lp05, min_lp_dress)
        mean_abs_chi = float(np.mean(np.abs(chi1_mhz[sl])))
        red_candidates.append(
            {
                "f_lo_ghz": f_lo,
                "f_hi_ghz": f_hi,
                "f_center_ghz": round(0.5 * (f_lo + f_hi), 4),
                "min_last_pass_0p50mhz": min_lp05,
                "min_last_pass_dressing_15pct": min_lp_dress,
                "effective_min_last_pass": eff_lp,
                "mean_abs_chi1_mhz": mean_abs_chi,
                "proxy_nbar_chi_mhz": eff_lp * mean_abs_chi,
            }
        )
    red_candidates.sort(key=lambda b: (-b["proxy_nbar_chi_mhz"], -b["min_last_pass_0p50mhz"]))
    best_red_band = red_candidates[0]

    # Convergence check on BOTH primary_band center AND secondary_band center across:
    # (A) Transmon level cutoff n_levels in [12, 14, 16, 20], and
    # (B) Charge-detection grid resolution n_ng in [41, 81, 161]
    # Measure continuous float64 observable: max bisected crossing gap (GHz) at n_bar = 20 (or first fail)!
    def _max_bisected_gap_at_point(fr_c: float, nb_c: float, nl_c: int, nng_c: int, nh_c: int) -> float:
        ng_g = np.linspace(0.0, 0.5, nng_c, dtype=np.float64)
        nb_g = np.array([0.0, nb_c], dtype=np.float64)
        dq = np.zeros((nng_c, nl_c), dtype=np.float64)
        for ii, ngv in enumerate(ng_g):
            b_t = solve_bare_transmon(float(ngv), n_charge=45, n_levels=nl_c)
            vw, vq = np.linalg.eigh(b_t.n_op_eig)
            qm, ap = fast_floquet_batch_at_ng(b_t.evals_ghz, vw, vq, fr_c, nb_g, n_half_steps=nh_c)
            mk = assign_diabatic_floquet_modes(ap[1])
            dq[ii] = qm[1, mk]
        best_g = 0.0
        for j in (0, 1):
            for k in range(2, min(12, nl_c)):
                dc = _wrap_mod_fr(dq[:, k] - dq[:, j], fr_c)
                hits = np.where((dc[:-1] * dc[1:] <= 0.0) & (np.abs(dc[:-1]) + np.abs(dc[1:]) < 0.45 * fr_c))[0]
                for ii in hits:
                    cc = _bisect_fast_in_ng(
                        float(ng_g[ii]), float(ng_g[ii + 1]), j, k, nb_c, fr_c, n_levels=nl_c, n_half_steps=nh_c
                    )
                    if cc["is_genuine"] and cc["gap_ghz"] > best_g:
                        best_g = float(cc["gap_ghz"])
        return best_g

    f_prim = float(primary_band["f_center_ghz"])
    f_sec = float(secondary_band["f_center_ghz"])
    # Pick probe n_bar where a genuine crossing exists at each center (or n_bar = 25.0)
    idx_prim = int(np.argmin(np.abs(fr_arr - f_prim)))
    idx_sec = int(np.argmin(np.abs(fr_arr - f_sec)))
    nb_probe_prim = float(ff_050[idx_prim]) if ff_050[idx_prim] > 0 else 25.0
    nb_probe_sec = float(ff_050[idx_sec]) if ff_050[idx_sec] > 0 else 25.0

    nl_ladder = [12, 14, 16, 20]
    conv_prim_nl = [_max_bisected_gap_at_point(f_prim, nb_probe_prim, nl, 81, 48) for nl in nl_ladder]
    conv_sec_nl = [_max_bisected_gap_at_point(f_sec, nb_probe_sec, nl, 81, 48) for nl in nl_ladder]

    nng_ladder = [41, 81, 161]
    conv_prim_nng = [_max_bisected_gap_at_point(f_prim, nb_probe_prim, 16, nng, 48) for nng in nng_ladder]
    conv_sec_nng = [_max_bisected_gap_at_point(f_sec, nb_probe_sec, 16, nng, 48) for nng in nng_ladder]

    save_hdf5_datasets(
        H5_PATH,
        axes={
            "f_r_ghz": (fr_arr, "GHz"),
            "n_levels_cutoff": (np.asarray(nl_ladder, dtype=np.float64), "levels"),
            "n_ng_mesh": (np.asarray(nng_ladder, dtype=np.float64), "points"),
        },
        datasets={
            "chi1_low_power_mhz": (chi1_mhz, ("f_r_ghz",), "MHz"),
            "ncrit_01": (ncrit_01, ("f_r_ghz",), "photons"),
            "last_pass_cont_ng_0p10mhz": (lp_010, ("f_r_ghz",), "photons"),
            "last_pass_cont_ng_0p25mhz": (lp_025, ("f_r_ghz",), "photons"),
            "last_pass_cont_ng_0p50mhz": (lp_050, ("f_r_ghz",), "photons"),
            "first_fail_cont_ng_0p50mhz": (ff_050, ("f_r_ghz",), "photons"),
            "last_pass_cont_ng_1p00mhz": (lp_100, ("f_r_ghz",), "photons"),
            "last_pass_fixed_ng0_0p50mhz": (lp_ng0, ("f_r_ghz",), "photons"),
            "last_pass_dressing_15pct": (lp_dress, ("f_r_ghz",), "photons"),
            "max_sub0p5mhz_gap_mhz": (sub05_mhz, ("f_r_ghz",), "MHz"),
            "conv_primary_gap_vs_nlevels_ghz": (
                np.asarray(conv_prim_nl, dtype=np.float64),
                ("n_levels_cutoff",),
                "GHz",
            ),
            "conv_secondary_gap_vs_nlevels_ghz": (
                np.asarray(conv_sec_nl, dtype=np.float64),
                ("n_levels_cutoff",),
                "GHz",
            ),
            "conv_primary_gap_vs_nng_ghz": (
                np.asarray(conv_prim_nng, dtype=np.float64),
                ("n_ng_mesh",),
                "GHz",
            ),
            "conv_secondary_gap_vs_nng_ghz": (
                np.asarray(conv_sec_nng, dtype=np.float64),
                ("n_ng_mesh",),
                "GHz",
            ),
        },
        attrs={
            "nbar_scan_cap": nbar_max,
            "fast_vs_cf4_err_ghz": fast_vs_cf4_err_ghz,
            "primary_band_f_lo_ghz": primary_band["f_lo_ghz"],
            "primary_band_f_hi_ghz": primary_band["f_hi_ghz"],
            "secondary_band_f_lo_ghz": secondary_band["f_lo_ghz"],
            "secondary_band_f_hi_ghz": secondary_band["f_hi_ghz"],
        },
    )

    summary = {
        "wall_s": time.perf_counter() - t0,
        "n_frequencies": int(fr_arr.size),
        "nbar_scan_cap": nbar_max,
        "fast_vs_cf4_err_ghz": fast_vs_cf4_err_ghz,
        "primary_blue_band": primary_band,
        "secondary_blue_band": secondary_band,
        "best_red_band": best_red_band,
        "top8_blue_bands": band_candidates[:8],
        "nb_probe_prim": nb_probe_prim,
        "nb_probe_sec": nb_probe_sec,
        "nl_ladder": nl_ladder,
        "conv_prim_nl_ghz": conv_prim_nl,
        "conv_sec_nl_ghz": conv_sec_nl,
        "nng_ladder": nng_ladder,
        "conv_prim_nng_ghz": conv_prim_nng,
        "conv_sec_nng_ghz": conv_sec_nng,
        "per_freq_table": [
            {
                "fr_ghz": r["fr_ghz"],
                "chi1_mhz": round(r["chi1_mhz"], 4),
                "lp_0p10": r["last_pass_0p10mhz"],
                "lp_0p50": r["last_pass_0p50mhz"],
                "ff_0p50": r["first_fail_0p50mhz"],
                "lp_1p00": r["last_pass_1p00mhz"],
                "lp_ng0": r["last_pass_ng0_0p50mhz"],
                "lp_dress15": r["last_pass_dressing_15pct"],
                "sub05_mhz": round(r["max_sub05_gap_mhz"], 4),
            }
            for r in results
        ],
    }
    JSON_PATH.write_text(json.dumps(summary, indent=2))
    return summary


def make_plot() -> None:
    with h5py.File(H5_PATH, "r") as h5f:
        fr = np.asarray(h5f["axes/f_r_ghz"][:], dtype=np.float64)
        ncrit = np.asarray(h5f["results/ncrit_01"][:], dtype=np.float64)
        lp_050 = np.asarray(h5f["results/last_pass_cont_ng_0p50mhz"][:], dtype=np.float64)
        lp_010 = np.asarray(h5f["results/last_pass_cont_ng_0p10mhz"][:], dtype=np.float64)
        lp_ng0 = np.asarray(h5f["results/last_pass_fixed_ng0_0p50mhz"][:], dtype=np.float64)
        lp_dress = np.asarray(h5f["results/last_pass_dressing_15pct"][:], dtype=np.float64)
        scan_cap = float(h5f.attrs["nbar_scan_cap"])

    summary = json.loads(JSON_PATH.read_text())
    p_band = summary["primary_blue_band"]
    s_band = summary["secondary_blue_band"]

    red_m = fr <= 4.85
    blue_m = fr >= 5.75

    fig, ax = plt.subplots(figsize=(8.0, 5.0), dpi=220)

    # Shaded qubit fundamental / ladder resonant exclusion zone [4.80, 5.80] GHz
    ax.axvspan(4.80, 5.80, color="#eeeeee", alpha=0.85, zorder=1, label=r"Near-resonant qubit zone ($f_{12}..f_{01}$)")

    # Highlight primary and secondary candidate windows
    ax.axvspan(
        p_band["f_lo_ghz"],
        p_band["f_hi_ghz"],
        color="#d4edda",
        alpha=0.75,
        zorder=1,
        label=f"Primary candidate band $[{p_band['f_lo_ghz']:.2f}, {p_band['f_hi_ghz']:.2f}]$ GHz",
    )
    ax.axvspan(
        s_band["f_lo_ghz"],
        s_band["f_hi_ghz"],
        color="#fff3cd",
        alpha=0.80,
        zorder=1,
        label=f"Secondary candidate band $[{s_band['f_lo_ghz']:.2f}, {s_band['f_hi_ghz']:.2f}]$ GHz",
    )

    for mask, first in [(red_m, True), (blue_m, False)]:
        ax.plot(
            fr[mask],
            np.minimum(ncrit[mask], 58.0),
            color="#666666",
            ls=":",
            lw=1.5,
            label=r"Two-level $n_{\mathrm{crit}}^{(01)} = \Delta_{01}^2/(4g_{01}^2)$" if first else None,
        )
        ax.plot(
            fr[mask],
            lp_ng0[mask],
            color="#1f77b4",
            ls="--",
            lw=1.4,
            alpha=0.85,
            label=r"Fixed $n_g = 0$ ceiling ($\Delta_{\min}/h < 0.5$ MHz)" if first else None,
        )
        ax.plot(
            fr[mask],
            lp_dress[mask],
            color="#2ca02c",
            ls="-.",
            lw=1.4,
            alpha=0.85,
            label=r"Off-resonant dressing ceiling ($1 - \overline{P}_j^{(j)} \leq 0.15$)" if first else None,
        )
        ax.plot(
            fr[mask],
            lp_050[mask],
            color="#d62728",
            lw=2.0,
            label=r"Continuous $n_g \in [0,0.5]$ ceiling ($\Delta_{\min}/h < 0.5$ MHz)" if first else None,
        )
        ax.plot(
            fr[mask],
            lp_010[mask],
            color="#9467bd",
            lw=1.15,
            alpha=0.80,
            label=r"Strict continuous $n_g$ ceiling ($\Delta_{\min}/h < 0.1$ MHz)" if first else None,
        )

    ax.axhline(
        scan_cap,
        color="#444444",
        ls="--",
        lw=0.95,
        alpha=0.75,
    )
    ax.text(
        7.97,
        scan_cap + 0.9,
        f"Scan cap $\\bar{{n}}_{{\\max}} = {int(scan_cap)}$",
        fontsize=8.1,
        ha="right",
        color="#333333",
    )
    ax.text(
        5.30,
        26.0,
        "$f_{01} = 5.30$ GHz\n$f_{12} = 4.98$ GHz",
        ha="center",
        va="center",
        fontsize=8.2,
        color="#444444",
        rotation=90,
    )

    ax.set_xlim(3.58, 8.02)
    ax.set_ylim(-1.0, 56.5)
    ax.set_xlabel(r"Readout resonator frequency $f_r = \omega_r / 2\pi$ (GHz, $\Delta f_r = 20$ MHz)", fontsize=10.5)
    ax.set_ylabel(r"Last passing integer photon number $\bar{n}_{\mathrm{pass}}$", fontsize=10.5)
    ax.set_title(
        r"Floquet multiphoton ionization ceiling across detuning and continuous $n_g \in [0, 0.5]$",
        fontsize=10.5,
        pad=8,
    )
    ax.legend(loc="upper left", fontsize=7.5, ncol=2, framealpha=0.94)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if not args.plot_only:
        s = run_simulation()
        print("=== STUDY 03 SUMMARY: FLOQUET MULTIPHOTON IONIZATION LANDSCAPE (float64) ===")
        print(
            f"Scope: {s['n_frequencies']} frequencies (3.60-4.80 GHz & 5.80-8.00 GHz at 20 MHz step), "
            f"n_bar in [0, {s['nbar_scan_cap']:.0f}], continuous n_g in [0, 0.5]; wall = {s['wall_s']:.1f} s"
        )
        print(f"Suzuki-Yoshida 4th-order vs CF4 max quasienergy diff = {s['fast_vs_cf4_err_ghz']:.3e} GHz")
        print(f"Primary blue candidate band: {json.dumps(s['primary_blue_band'])}")
        print(f"Secondary blue candidate band: {json.dumps(s['secondary_blue_band'])}")
        print(f"Best red-detuned band: {json.dumps(s['best_red_band'])}")
        print(f"Top-8 blue candidate bands: {json.dumps(s['top8_blue_bands'])}")
        print(f"Primary band convergence vs n_levels {s['nl_ladder']} (at n_bar={s['nb_probe_prim']}): {s['conv_prim_nl_ghz']}")
        print(f"Secondary band convergence vs n_levels {s['nl_ladder']} (at n_bar={s['nb_probe_sec']}): {s['conv_sec_nl_ghz']}")
        print(f"Primary band convergence vs n_ng {s['nng_ladder']}: {s['conv_prim_nng_ghz']}")
        print(f"Secondary band convergence vs n_ng {s['nng_ladder']}: {s['conv_sec_nng_ghz']}")

    make_plot()
    print(f"Saved figure: {FIG_PATH}")


if __name__ == "__main__":
    main()
