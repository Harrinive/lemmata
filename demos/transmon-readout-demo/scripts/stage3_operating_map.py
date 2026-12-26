"""Stage 3: Global (omega_r, n_bar, n_g) operating-window map with deterministic
continuous resonance-sheet bisection (fixed charge-basis overlaps) and Purcell /
readout-rate trade-off.

Scans bare resonator frequency densely (25 MHz spacing, no 30-40 MHz blind gaps):
  - Red-detuned (Delta < 0): 3.50 .. 4.80 GHz (53 points, n_bar up to 40)
  - Blue-detuned (Delta > 0): 5.80 .. 9.20 GHz (137 points, n_bar up to 80)

Saves float64 HDF5 to runs/stage3_operating_map.h5 and generates one focused
single-panel figure:
  - runs/fig_c05_global_operating_map.png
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

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse
import concurrent.futures
import json
import sys
from pathlib import Path

import h5py
import matplotlib
import numpy as np
from scipy import optimize

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transmon_core import (
    coupling_charge_coeff,
    floquet_propagators_batch,
    match_floquet_step,
    solve_bare_transmon,
    track_floquet_sweep,
    wrap_quasienergy_diff,
)

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
H5_PATH = RUNS / "stage3_operating_map.h5"

GAP_THRESHOLDS_MHZ = (0.5, 1.0, 2.0, 5.0)


def _eval_floquet_chg_single(
    ng: float,
    nbar: float,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_t: int,
    n_charge: int,
    n_steps: int,
) -> tuple[np.ndarray, np.ndarray]:
    ev, v_bare, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=ng, n_charge=n_charge, n_levels=n_t)
    eps = 2.0 * g_ch_ghz * np.sqrt(max(nbar, 0.0))
    res = floquet_propagators_batch(
        ev,
        n_eff,
        omega_r_ghz,
        np.array([eps]),
        n_steps=n_steps,
        order=4,
        return_modes_and_avg=True,
        compute_avg=False,
    )
    return res["quasienergies"][0], v_bare @ res["modes"][0]


def _bisect_one_crossing(
    axis: str,
    x_lo: float,
    x_hi: float,
    fixed_val: float,
    d_lo: float,
    d_hi: float,
    omega_r_ghz: float,
    g_ch_ghz: float,
    mode_a_chg: np.ndarray,
    mode_b_chg: np.ndarray,
    n_t: int,
    n_charge: int,
    n_steps: int,
    prune_below_mhz: float,
) -> tuple[float, float] | None:
    """Return (x_star, exact_gap_mhz) in fixed charge basis.

    Exact branch-and-bound pruning: since Delta_min <= gap(x_lin), any crossing with
    gap(x_lin) <= prune_below_mhz cannot exceed prune_below_mhz and returns immediately
    after 1 evaluation with zero false negatives.
    """
    basis_2 = np.column_stack([mode_a_chg, mode_b_chg])

    def gap_and_proj_at(x_val: float) -> tuple[float, float]:
        if axis == "ng":
            q, m_chg = _eval_floquet_chg_single(
                x_val, fixed_val, omega_r_ghz, g_ch_ghz, n_t, n_charge, n_steps
            )
        else:
            q, m_chg = _eval_floquet_chg_single(
                fixed_val, x_val, omega_r_ghz, g_ch_ghz, n_t, n_charge, n_steps
            )
        proj = np.sum(np.abs(basis_2.conj().T @ m_chg) ** 2, axis=0)
        idx2 = np.argsort(proj)[-2:]
        gap_ghz = abs(float(wrap_quasienergy_diff(q[idx2[0]] - q[idx2[1]], omega_r_ghz)))
        return gap_ghz, float(proj[idx2[0]] + proj[idx2[1]])

    def gap_at(x_val: float) -> float:
        return gap_and_proj_at(x_val)[0]

    if d_lo * d_hi <= 0.0 and abs(d_hi - d_lo) > 1e-14:
        frac = float(np.clip(-d_lo / (d_hi - d_lo), 0.02, 0.98))
    else:
        frac = 0.5
    x_lin = x_lo + frac * (x_hi - x_lo)
    gap_lin_ghz, proj_lin = gap_and_proj_at(x_lin)
    gap_lin_mhz = gap_lin_ghz * 1e3
    if gap_lin_mhz <= prune_below_mhz and proj_lin > 1.7:
        return x_lin, gap_lin_mhz

    tol = 1e-6 if axis == "ng" else 1e-4
    res = optimize.minimize_scalar(
        gap_at,
        bounds=(x_lo, x_hi),
        method="bounded",
        options={"xatol": tol, "maxiter": 20},
    )
    x_star = float(res.x)
    gap_star_ghz, proj_star = gap_and_proj_at(x_star)
    if proj_star < 1.5:
        return None
    edge_tol = 1e-3 * (x_hi - x_lo)
    if d_lo * d_hi > 0.0:
        at_sym_edge = axis == "ng" and (
            (x_lo < 1e-9 and x_star < x_lo + edge_tol)
            or (x_hi > 0.5 - 1e-9 and x_star > x_hi - edge_tol)
        )
        if (not at_sym_edge) and (x_star <= x_lo + edge_tol or x_star >= x_hi - edge_tol):
            return None
        if float(min(gap_star_ghz, gap_lin_ghz)) >= 0.999 * min(abs(d_lo), abs(d_hi)) and not at_sym_edge:
            return None
    return x_star, float(min(gap_star_ghz, gap_lin_ghz) * 1e3)


def _analyze_one_frequency(task: tuple) -> dict:
    """Worker analyzing one bare resonator frequency omega_r across (n_g, n_bar)."""
    (
        idx_wr,
        omega_r_ghz,
        g_ch_ghz,
        omega01_ghz,
        nbar_max,
        n_ng,
        n_t,
        n_charge,
        n_steps,
        screen_mhz,
    ) = task

    ng_grid = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    nbar_grid = np.arange(0, nbar_max + 1, 1, dtype=np.float64)
    n_nb = nbar_grid.size
    n_chg_dim = 2 * n_charge + 1
    eps_grid = 2.0 * g_ch_ghz * np.sqrt(nbar_grid)

    q_all = np.empty((n_ng, n_nb, n_t), dtype=np.float64)
    m_chg_all = np.empty((n_ng, n_nb, n_chg_dim, n_t), dtype=np.complex128)
    avg_all = np.empty((n_ng, n_nb, n_t, n_t), dtype=np.float64)
    comp_idx = np.empty((n_ng, n_nb, 2), dtype=np.int64)
    comp_infid = np.empty((n_ng, n_nb, 2), dtype=np.float64)
    comp_p2 = np.empty((n_ng, n_nb, 2), dtype=np.float64)
    comp_pge3 = np.empty((n_ng, n_nb, 2), dtype=np.float64)

    for i_ng, ng in enumerate(ng_grid):
        ev, v_bare, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=n_charge, n_levels=n_t)
        res = floquet_propagators_batch(
            ev, n_eff, omega_r_ghz, eps_grid, n_steps=n_steps, order=4, return_modes_and_avg=True
        )
        q_all[i_ng] = res["quasienergies"]
        m_chg_all[i_ng] = np.matmul(v_bare[None, :, :], res["modes"])
        avg_all[i_ng] = res["avg_pop"]
        tr = track_floquet_sweep(res["quasienergies"], res["modes"], res["avg_pop"], omega_r_ghz)
        for alpha in (0, 1):
            comp_idx[i_ng, :, alpha] = tr["idx_map"][:, alpha]
            comp_infid[i_ng, :, alpha] = 1.0 - tr["avg_pop"][:, alpha, alpha]
            comp_p2[i_ng, :, alpha] = tr["avg_pop"][:, 2, alpha]
            comp_pge3[i_ng, :, alpha] = np.sum(tr["avg_pop"][:, 3:, alpha], axis=1)

    qdiff_ng = np.empty((n_ng, n_nb), dtype=np.float64)
    for i_ng in range(n_ng):
        q0_tr = np.take_along_axis(q_all[i_ng], comp_idx[i_ng, :, 0:1], axis=1)[:, 0]
        q1_tr = np.take_along_axis(q_all[i_ng], comp_idx[i_ng, :, 1:2], axis=1)[:, 0]
        dq = wrap_quasienergy_diff(q1_tr - q0_tr, omega_r_ghz)
        ddq = wrap_quasienergy_diff(np.diff(dq), omega_r_ghz)
        qdiff_ng[i_ng] = np.concatenate([[0.0], np.cumsum(ddq)])
    ac_stark_w01_ghz = np.median(qdiff_ng, axis=0)

    med_infid0 = np.median(comp_infid[:, :, 0], axis=0)
    med_infid1 = np.median(comp_infid[:, :, 1], axis=0)
    med_p2_1 = np.median(comp_p2[:, :, 1], axis=0)
    med_pge3_1 = np.median(comp_pge3[:, :, 1], axis=0)

    max_med_infid = np.maximum(med_infid0, med_infid1)
    idx_5pct = np.where(max_med_infid > 0.05)[0]
    n_safe_infid5 = int(idx_5pct[0] - 1) if idx_5pct.size > 0 else int(nbar_max)
    idx_10pct = np.where(max_med_infid > 0.10)[0]
    n_safe_infid10 = int(idx_10pct[0] - 1) if idx_10pct.size > 0 else int(nbar_max)

    max_gap_by_nbar = np.zeros((2, n_nb), dtype=np.float64)
    worst_partner_by_nbar = np.full((2, n_nb), -1, dtype=np.int64)
    worst_ng_by_nbar = np.full((2, n_nb), np.nan, dtype=np.float64)

    rep_ng_indices = np.linspace(0, n_ng - 1, 5, dtype=int)
    for i_nb in range(1, n_nb):
        nbar_val = float(nbar_grid[i_nb])
        # A. Horizontal brackets [i_nb-1, i_nb] at rep ng (fixed charge basis)
        for i_ng in rep_ng_indices:
            m_lo = m_chg_all[i_ng, i_nb - 1]
            m_hi = m_chg_all[i_ng, i_nb]
            q_lo = q_all[i_ng, i_nb - 1]
            q_hi = q_all[i_ng, i_nb]
            avg_lo = avg_all[i_ng, i_nb - 1]
            perm, _ = match_floquet_step(m_lo, m_hi)

            for alpha in (0, 1):
                a_lo = int(comp_idx[i_ng, i_nb - 1, alpha])
                if avg_lo[alpha, a_lo] < 0.35:
                    a_lo = int(np.argmax(avg_lo[alpha, :]))
                if avg_lo[alpha, a_lo] < 0.30:
                    continue
                a_hi = int(perm[a_lo])
                for b_lo in range(n_t):
                    if b_lo == a_lo:
                        continue
                    b_hi = int(perm[b_lo])
                    d_lo = float(wrap_quasienergy_diff(q_lo[b_lo] - q_lo[a_lo], omega_r_ghz))
                    d_hi = float(wrap_quasienergy_diff(q_hi[b_hi] - q_hi[a_hi], omega_r_ghz))
                    if (d_lo * d_hi <= 0.0) and (abs(d_hi - d_lo) < 0.4 * omega_r_ghz):
                        pop_b = avg_lo[:, b_lo].copy()
                        if int(np.argmax(pop_b)) == alpha:
                            pop_b[alpha] = -1.0
                        j_p = int(np.argmax(pop_b))
                        prune_lim = max(screen_mhz, float(max_gap_by_nbar[alpha, i_nb]))
                        res_b = _bisect_one_crossing(
                            "nbar",
                            float(nbar_grid[i_nb - 1]),
                            nbar_val,
                            float(ng_grid[i_ng]),
                            d_lo,
                            d_hi,
                            omega_r_ghz,
                            g_ch_ghz,
                            m_lo[:, a_lo],
                            m_lo[:, b_lo],
                            n_t,
                            n_charge,
                            n_steps,
                            prune_lim,
                        )
                        if res_b is not None:
                            _, g_mhz = res_b
                            if g_mhz > max_gap_by_nbar[alpha, i_nb]:
                                max_gap_by_nbar[alpha, i_nb] = g_mhz
                                worst_partner_by_nbar[alpha, i_nb] = j_p
                                worst_ng_by_nbar[alpha, i_nb] = float(ng_grid[i_ng])

        # B. Vertical brackets [ng_i, ng_{i+1}] at fixed nbar = i_nb (fixed charge basis)
        for i_ng in range(n_ng - 1):
            m_lo = m_chg_all[i_ng, i_nb]
            m_hi = m_chg_all[i_ng + 1, i_nb]
            q_lo = q_all[i_ng, i_nb]
            q_hi = q_all[i_ng + 1, i_nb]
            avg_lo = avg_all[i_ng, i_nb]
            avg_hi = avg_all[i_ng + 1, i_nb]
            perm, ov = match_floquet_step(m_lo, m_hi)

            dist_lo = min(ng_grid[i_ng], 0.5 - ng_grid[i_ng])
            dist_hi = min(ng_grid[i_ng + 1], 0.5 - ng_grid[i_ng + 1])
            use_hi_ref = dist_hi > dist_lo

            for alpha in (0, 1):
                a_lo = int(comp_idx[i_ng, i_nb, alpha])
                if avg_lo[alpha, a_lo] < 0.35:
                    a_lo = int(np.argmax(avg_lo[alpha, :]))
                if avg_lo[alpha, a_lo] < 0.30:
                    continue
                a_hi = int(perm[a_lo])

                for b_lo in range(n_t):
                    if b_lo == a_lo:
                        continue
                    b_hi = int(perm[b_lo])
                    d_lo = float(wrap_quasienergy_diff(q_lo[b_lo] - q_lo[a_lo], omega_r_ghz))
                    d_hi = float(wrap_quasienergy_diff(q_hi[b_hi] - q_hi[a_hi], omega_r_ghz))
                    crossed = (d_lo * d_hi <= 0.0) and (abs(d_hi - d_lo) < 0.4 * omega_r_ghz)
                    broad_adiab = False
                    if (not crossed) and (min(abs(d_lo), abs(d_hi)) < 0.20):
                        mix_b = max(float(avg_lo[alpha, b_lo]), float(avg_hi[alpha, b_hi]))
                        cross_ov = float(
                            abs(m_lo[:, a_lo].conj() @ m_hi[:, b_hi]) ** 2
                            + abs(m_lo[:, b_lo].conj() @ m_hi[:, a_hi]) ** 2
                        )
                        if mix_b > 0.12 or cross_ov > 0.06:
                            broad_adiab = True

                    if crossed or broad_adiab:
                        ref_avg = avg_hi if use_hi_ref else avg_lo
                        ref_b = b_hi if use_hi_ref else b_lo
                        ref_a = a_hi if use_hi_ref else a_lo
                        ref_m = m_hi if use_hi_ref else m_lo

                        pop_b = ref_avg[:, ref_b].copy()
                        if int(np.argmax(pop_b)) == alpha:
                            pop_b[alpha] = -1.0
                        j_p = int(np.argmax(pop_b))

                        prune_lim = max(screen_mhz, float(max_gap_by_nbar[alpha, i_nb]))
                        res_b = _bisect_one_crossing(
                            "ng",
                            float(ng_grid[i_ng]),
                            float(ng_grid[i_ng + 1]),
                            nbar_val,
                            d_lo,
                            d_hi,
                            omega_r_ghz,
                            g_ch_ghz,
                            ref_m[:, ref_a],
                            ref_m[:, ref_b],
                            n_t,
                            n_charge,
                            n_steps,
                            prune_lim,
                        )
                        if res_b is not None:
                            ng_star, g_mhz = res_b
                            if g_mhz > max_gap_by_nbar[alpha, i_nb]:
                                max_gap_by_nbar[alpha, i_nb] = g_mhz
                                worst_partner_by_nbar[alpha, i_nb] = j_p
                                worst_ng_by_nbar[alpha, i_nb] = ng_star

        # Early stop once worst-case over {0, 1} has passed 5.0 MHz AND both individual states
        # have passed 1.0 MHz (exact for all thresholds 0.5, 1.0, 2.0, 5.0 MHz and st0/st1 1.0 MHz).
        both_st_1 = (
            np.any(max_gap_by_nbar[0, 1 : i_nb + 1] >= 1.0)
            and np.any(max_gap_by_nbar[1, 1 : i_nb + 1] >= 1.0)
        )
        any_5 = (
            np.any(max_gap_by_nbar[0, 1 : i_nb + 1] >= 5.0)
            or np.any(max_gap_by_nbar[1, 1 : i_nb + 1] >= 5.0)
        )
        if both_st_1 and any_5:
            if i_nb + 1 < n_nb:
                max_gap_by_nbar[:, i_nb + 1 :] = np.nan
            break

    max_gap_both = np.maximum(max_gap_by_nbar[0], max_gap_by_nbar[1])
    n_safe_th = {}
    n_safe_st0 = {}
    n_safe_st1 = {}
    first_cause = {}
    sub_th_max = {}

    for th in GAP_THRESHOLDS_MHZ:
        for arr, out_dict in (
            (max_gap_both, n_safe_th),
            (max_gap_by_nbar[0], n_safe_st0),
            (max_gap_by_nbar[1], n_safe_st1),
        ):
            valid = ~np.isnan(arr)
            exc = np.where(valid & (arr >= th))[0]
            out_dict[th] = int(exc[0] - 1) if exc.size > 0 else int(nbar_max)

        ns = n_safe_th[th]
        if ns < nbar_max:
            k_first = ns + 1
            a_first = 1 if max_gap_by_nbar[1, k_first] >= max_gap_by_nbar[0, k_first] else 0
            first_cause[th] = {
                "n_first": k_first,
                "alpha": a_first,
                "gap_mhz": float(max_gap_by_nbar[a_first, k_first]),
                "j_partner": int(worst_partner_by_nbar[a_first, k_first]),
                "ng_star": float(worst_ng_by_nbar[a_first, k_first]),
            }
        else:
            first_cause[th] = {"n_first": -1, "alpha": -1, "gap_mhz": np.nan, "j_partner": -1, "ng_star": np.nan}

        if ns >= 1:
            sub_slice = max_gap_both[1 : ns + 1]
            sub_th_max[th] = float(np.nanmax(sub_slice)) if np.any(~np.isnan(sub_slice)) else 0.0
        else:
            sub_th_max[th] = 0.0

    n_safe_1 = n_safe_th[1.0]
    n_safe_comb = min(n_safe_1, n_safe_infid10)
    if n_safe_comb >= 1:
        chi_avg_ghz = float(ac_stark_w01_ghz[n_safe_comb] / n_safe_comb)
        chi_n1_ghz = float(ac_stark_w01_ghz[1])
        infid1_at_safe = float(med_infid1[n_safe_comb])
        infid0_at_safe = float(med_infid0[n_safe_comb])
        p2_1_at_safe = float(med_p2_1[n_safe_comb])
        pge3_1_at_safe = float(med_pge3_1[n_safe_comb])
    else:
        chi_avg_ghz = float(ac_stark_w01_ghz[1])
        chi_n1_ghz = float(ac_stark_w01_ghz[1])
        infid1_at_safe = float(med_infid1[0])
        infid0_at_safe = float(med_infid0[0])
        p2_1_at_safe = float(med_p2_1[0])
        pge3_1_at_safe = float(med_pge3_1[0])

    gamma_m_opt_mhz = float(n_safe_comb * abs(chi_avg_ghz) * 1e3)
    delta_ghz = omega_r_ghz - omega01_ghz
    ncrit_tb = float((delta_ghz ** 2) / (4.0 * G01_GHZ ** 2))
    purcell_fac = float((G01_GHZ / delta_ghz) ** 2)
    gamma_p_matched_mhz = float(abs(chi_avg_ghz) * 1e3 * purcell_fac)
    snr_to_purcell = float(n_safe_comb / purcell_fac) if purcell_fac > 0 else 0.0

    return {
        "idx_wr": idx_wr,
        "wr_ghz": omega_r_ghz,
        "delta_ghz": delta_ghz,
        "ncrit_textbook": ncrit_tb,
        "purcell_factor": purcell_fac,
        "n_safe_0p5": n_safe_th[0.5],
        "n_safe_1p0": n_safe_th[1.0],
        "n_safe_2p0": n_safe_th[2.0],
        "n_safe_5p0": n_safe_th[5.0],
        "n_safe_1p0_st0": n_safe_st0[1.0],
        "n_safe_1p0_st1": n_safe_st1[1.0],
        "n_safe_infid5": n_safe_infid5,
        "n_safe_infid10": n_safe_infid10,
        "n_safe_comb": n_safe_comb,
        "sub_th_max_1p0_mhz": sub_th_max[1.0],
        "sub_th_max_0p5_mhz": sub_th_max[0.5],
        "cause_1p0_j": first_cause[1.0]["j_partner"],
        "cause_1p0_alpha": first_cause[1.0]["alpha"],
        "cause_1p0_ng": first_cause[1.0]["ng_star"],
        "cause_1p0_gap_mhz": first_cause[1.0]["gap_mhz"],
        "chi_n1_mhz": chi_n1_ghz * 1e3,
        "chi_avg_safe_mhz": chi_avg_ghz * 1e3,
        "gamma_m_opt_mhz": gamma_m_opt_mhz,
        "gamma_p_matched_mhz": gamma_p_matched_mhz,
        "snr_to_purcell": snr_to_purcell,
        "infid0_at_safe": infid0_at_safe,
        "infid1_at_safe": infid1_at_safe,
        "p2_1_at_safe": p2_1_at_safe,
        "pge3_1_at_safe": pge3_1_at_safe,
    }


def run_simulation() -> dict:
    RUNS.mkdir(parents=True, exist_ok=True)
    g_ch_ghz, n01, omega01_ghz, alpha_ghz = coupling_charge_coeff(EJ_GHZ, EC_GHZ, G01_GHZ, n_charge=40)

    wr_red = np.round(np.arange(3.50, 4.801, 0.025), 6)
    wr_blue = np.round(np.arange(5.80, 9.201, 0.025), 6)
    wr_grid = np.concatenate([wr_red, wr_blue])
    n_wr = wr_grid.size

    n_ng_prod = 51
    n_t_prod = 20
    n_charge_prod = 38
    n_steps_prod = 48
    screen_mhz = 0.15

    tasks = []
    for i, wr in enumerate(wr_grid):
        nb_max = 40 if wr < omega01_ghz else 80
        tasks.append(
            (i, float(wr), g_ch_ghz, omega01_ghz, nb_max, n_ng_prod, n_t_prod, n_charge_prod, n_steps_prod, screen_mhz)
        )

    results = [None] * n_wr
    done_cnt = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_analyze_one_frequency, tasks):
            results[res["idx_wr"]] = res
            done_cnt += 1
            if done_cnt % 30 == 0 or done_cnt == n_wr:
                print(f"[stage3] completed {done_cnt}/{n_wr} frequencies", file=sys.stderr, flush=True)

    def col(key: str, dtype=np.float64) -> np.ndarray:
        return np.array([r[key] for r in results], dtype=dtype)

    n_safe_0p5 = col("n_safe_0p5", np.int64)
    n_safe_1p0 = col("n_safe_1p0", np.int64)
    n_safe_2p0 = col("n_safe_2p0", np.int64)
    n_safe_5p0 = col("n_safe_5p0", np.int64)
    n_safe_1p0_st0 = col("n_safe_1p0_st0", np.int64)
    n_safe_1p0_st1 = col("n_safe_1p0_st1", np.int64)
    n_safe_infid5 = col("n_safe_infid5", np.int64)
    n_safe_infid10 = col("n_safe_infid10", np.int64)
    n_safe_comb = col("n_safe_comb", np.int64)
    sub_th_1p0 = col("sub_th_max_1p0_mhz")
    sub_th_0p5 = col("sub_th_max_0p5_mhz")
    cause_j = col("cause_1p0_j", np.int64)
    cause_a = col("cause_1p0_alpha", np.int64)
    cause_ng = col("cause_1p0_ng")
    cause_gap = col("cause_1p0_gap_mhz")
    chi_n1_mhz = col("chi_n1_mhz")
    chi_avg_safe_mhz = col("chi_avg_safe_mhz")
    gamma_m_opt_mhz = col("gamma_m_opt_mhz")
    gamma_p_matched_mhz = col("gamma_p_matched_mhz")
    snr_to_purcell = col("snr_to_purcell")
    ncrit_tb = col("ncrit_textbook")
    purcell_fac = col("purcell_factor")
    infid0_safe = col("infid0_at_safe")
    infid1_safe = col("infid1_at_safe")
    p2_1_safe = col("p2_1_at_safe")
    pge3_1_safe = col("pge3_1_at_safe")

    blue_mask = wr_grid > omega01_ghz
    blue_idx = np.where(blue_mask)[0]
    best_speed_i = int(blue_idx[np.argmax(gamma_m_opt_mhz[blue_mask])])
    best_n_i = int(blue_idx[np.argmax(n_safe_comb[blue_mask])])
    probe_wrs = sorted(
        list({round(float(wr_grid[best_speed_i]), 3), round(float(wr_grid[best_n_i]), 3), 7.0})
    )

    conv_configs = [
        ("coarse", 31, 18, 40),
        ("prod", 51, 20, 48),
        ("fine", 81, 24, 64),
    ]
    conv_results = {f"wr_{w:.3f}": {} for w in probe_wrs}
    conv_tasks = []
    for w in probe_wrs:
        for lbl, nng_c, nt_c, ns_c in conv_configs:
            conv_tasks.append((0, w, g_ch_ghz, omega01_ghz, 80, nng_c, nt_c, 40, ns_c, screen_mhz))
    with concurrent.futures.ProcessPoolExecutor(max_workers=8) as ex:
        conv_out = list(ex.map(_analyze_one_frequency, conv_tasks))
    k_ptr = 0
    for w in probe_wrs:
        for lbl, _, _, _ in conv_configs:
            r = conv_out[k_ptr]
            k_ptr += 1
            conv_results[f"wr_{w:.3f}"][lbl] = {
                "n_safe_0p5": r["n_safe_0p5"],
                "n_safe_1p0": r["n_safe_1p0"],
                "n_safe_comb": r["n_safe_comb"],
                "gamma_m_opt_mhz": r["gamma_m_opt_mhz"],
                "cause_1p0_gap_mhz": r["cause_1p0_gap_mhz"],
                "chi_avg_safe_mhz": r["chi_avg_safe_mhz"],
            }

    with h5py.File(H5_PATH, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ
        f.attrs["ec_ghz"] = EC_GHZ
        f.attrs["g01_ghz"] = G01_GHZ
        f.attrs["g_ch_ghz"] = g_ch_ghz
        f.attrs["omega01_ghz"] = omega01_ghz
        f.attrs["alpha_ghz"] = alpha_ghz
        f.attrs["n_ng_prod"] = n_ng_prod
        f.attrs["n_t_prod"] = n_t_prod
        f.attrs["n_steps_prod"] = n_steps_prod
        f.attrs["scan_cap_blue"] = 80
        f.attrs["scan_cap_red"] = 40

        g = f.create_group("map")
        g.create_dataset("wr_grid_ghz", data=wr_grid)
        g.create_dataset("delta_ghz", data=wr_grid - omega01_ghz)
        g.create_dataset("ncrit_textbook", data=ncrit_tb)
        g.create_dataset("purcell_factor", data=purcell_fac)
        g.create_dataset("n_safe_0p5", data=n_safe_0p5)
        g.create_dataset("n_safe_1p0", data=n_safe_1p0)
        g.create_dataset("n_safe_2p0", data=n_safe_2p0)
        g.create_dataset("n_safe_5p0", data=n_safe_5p0)
        g.create_dataset("n_safe_1p0_st0", data=n_safe_1p0_st0)
        g.create_dataset("n_safe_1p0_st1", data=n_safe_1p0_st1)
        g.create_dataset("n_safe_infid5", data=n_safe_infid5)
        g.create_dataset("n_safe_infid10", data=n_safe_infid10)
        g.create_dataset("n_safe_comb", data=n_safe_comb)
        g.create_dataset("sub_th_max_1p0_mhz", data=sub_th_1p0)
        g.create_dataset("sub_th_max_0p5_mhz", data=sub_th_0p5)
        g.create_dataset("cause_1p0_j", data=cause_j)
        g.create_dataset("cause_1p0_alpha", data=cause_a)
        g.create_dataset("cause_1p0_ng", data=cause_ng)
        g.create_dataset("cause_1p0_gap_mhz", data=cause_gap)
        g.create_dataset("chi_n1_mhz", data=chi_n1_mhz)
        g.create_dataset("chi_avg_safe_mhz", data=chi_avg_safe_mhz)
        g.create_dataset("gamma_m_opt_mhz", data=gamma_m_opt_mhz)
        g.create_dataset("gamma_p_matched_mhz", data=gamma_p_matched_mhz)
        g.create_dataset("snr_to_purcell", data=snr_to_purcell)
        g.create_dataset("infid0_at_safe", data=infid0_safe)
        g.create_dataset("infid1_at_safe", data=infid1_safe)
        g.create_dataset("p2_1_at_safe", data=p2_1_safe)
        g.create_dataset("pge3_1_at_safe", data=pge3_1_safe)

    def find_bands(min_n: int, mask_region: np.ndarray, arr_metric: np.ndarray = n_safe_comb) -> list[dict]:
        idx_reg = np.where(mask_region)[0]
        good = arr_metric[idx_reg] >= min_n
        bands = []
        start = None
        for k, ok in enumerate(good):
            if ok and start is None:
                start = k
            elif (not ok or k == good.size - 1) and start is not None:
                end = k if ok else k - 1
                sl = idx_reg[start : end + 1]
                width_mhz = float((wr_grid[sl[-1]] - wr_grid[sl[0]]) * 1e3)
                if sl.size >= 3:
                    bands.append(
                        {
                            "f_lo_ghz": float(wr_grid[sl[0]]),
                            "f_hi_ghz": float(wr_grid[sl[-1]]),
                            "width_mhz": width_mhz,
                            "min_n_safe_comb": int(np.min(n_safe_comb[sl])),
                            "median_n_safe_comb": float(np.median(n_safe_comb[sl])),
                            "max_n_safe_comb": int(np.max(n_safe_comb[sl])),
                            "min_n_safe_1p0": int(np.min(n_safe_1p0[sl])),
                            "min_n_safe_0p5": int(np.min(n_safe_0p5[sl])),
                            "min_gamma_m_mhz": float(np.min(gamma_m_opt_mhz[sl])),
                            "max_gamma_m_mhz": float(np.max(gamma_m_opt_mhz[sl])),
                            "median_chi_mhz": float(np.median(np.abs(chi_avg_safe_mhz[sl]))),
                            "median_purcell_fac": float(np.median(purcell_fac[sl])),
                            "median_snr_to_purcell": float(np.median(snr_to_purcell[sl])),
                        }
                    )
                start = None
        return bands

    red_mask = wr_grid < omega01_ghz
    summary = {
        "red_detuned_stats": {
            "max_n_safe_1p0": int(np.max(n_safe_1p0[red_mask])),
            "median_n_safe_1p0": float(np.median(n_safe_1p0[red_mask])),
            "max_n_safe_comb": int(np.max(n_safe_comb[red_mask])),
            "max_gamma_m_opt_mhz": float(np.max(gamma_m_opt_mhz[red_mask])),
            "best_wr_red_ghz": float(wr_grid[red_mask][np.argmax(gamma_m_opt_mhz[red_mask])]),
        },
        "blue_detuned_stats": {
            "max_n_safe_1p0": int(np.max(n_safe_1p0[blue_mask])),
            "median_n_safe_1p0": float(np.median(n_safe_1p0[blue_mask])),
            "max_n_safe_comb": int(np.max(n_safe_comb[blue_mask])),
            "max_gamma_m_opt_mhz": float(np.max(gamma_m_opt_mhz[blue_mask])),
            "best_speed_wr_ghz": float(wr_grid[best_speed_i]),
            "best_n_wr_ghz": float(wr_grid[best_n_i]),
            "frac_st1_fails_first": float(
                np.mean(n_safe_1p0_st1[blue_mask] <= n_safe_1p0_st0[blue_mask])
            ),
        },
        "blue_bands_comb_ge15": find_bands(15, blue_mask, n_safe_comb),
        "blue_bands_comb_ge25": find_bands(25, blue_mask, n_safe_comb),
        "blue_bands_mist1_ge30": find_bands(30, blue_mask, n_safe_1p0),
        "red_bands_comb_ge8": find_bands(8, red_mask, n_safe_comb),
        "convergence_probes": conv_results,
    }
    print(json.dumps(summary, indent=2))
    return summary


def make_figures() -> None:
    plt.rcParams.update(
        {
            "font.size": 10.5,
            "axes.labelsize": 11.5,
            "axes.titlesize": 12.0,
            "legend.fontsize": 8.9,
            "xtick.labelsize": 10.0,
            "ytick.labelsize": 10.0,
            "axes.linewidth": 0.9,
        }
    )

    with h5py.File(H5_PATH, "r") as f:
        omega01 = float(f.attrs["omega01_ghz"])
        wr = f["map/wr_grid_ghz"][:]
        ncrit = f["map/ncrit_textbook"][:]
        ns05 = f["map/n_safe_0p5"][:]
        ns10 = f["map/n_safe_1p0"][:]
        ns_inf10 = f["map/n_safe_infid10"][:]
        ns_comb = f["map/n_safe_comb"][:]

    m_red = wr < omega01
    m_blue = wr > omega01

    fig, ax = plt.subplots(figsize=(7.6, 4.7), dpi=180)
    for mask, first in ((m_red, True), (m_blue, False)):
        ax.plot(
            wr[mask],
            ncrit[mask],
            "--",
            color="#333333",
            lw=1.7,
            label=r"Textbook $n_{\mathrm{crit}} = \Delta^2 / (4g^2)$" if first else None,
        )
        ax.plot(
            wr[mask],
            ns_inf10[mask],
            ":",
            color="#2ca02c",
            lw=1.6,
            label=r"Smooth bare-state mixing limit ($1 - P_j^{(j)} \leq 10\%$)" if first else None,
        )
        ax.fill_between(
            wr[mask],
            ns05[mask],
            ns10[mask],
            color="#1f77b4",
            alpha=0.22,
            label=r"MIST gap threshold band ($0.5$–$1.0\ \mathrm{MHz}$)" if first else None,
        )
        ax.plot(
            wr[mask],
            ns_comb[mask],
            "-",
            color="#1f77b4",
            lw=2.0,
            label=r"Combined safe ceiling $\bar{n}_{\mathrm{safe}}$ (worst $n_g \in [0, 0.5]$, $|0\rangle,|1\rangle$)"
            if first
            else None,
        )

    # Shade primary high-speed window and secondary low-Purcell plateau
    ax.axvspan(7.20, 7.375, color="#1f77b4", alpha=0.11, zorder=0)
    ax.annotate(
        "Primary band\n7.20–7.38 GHz\n(MIST: 30–36,\nmix: 15–18)",
        xy=(7.29, 34.5),
        xytext=(7.62, 50.0),
        arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=1.0),
        fontsize=8.4,
        color="#124e78",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#1f77b4", alpha=0.92),
    )
    ax.annotate(
        r"2-photon crater" + "\n" + r"($2\omega_r \approx \omega_{15}$)",
        xy=(8.70, 3.0),
        xytext=(8.18, 25.0),
        arrowprops=dict(arrowstyle="->", color="#d62728", lw=1.0),
        fontsize=8.3,
        color="#a31c1c",
    )
    ax.axvspan(4.80, 5.80, color="#dddddd", alpha=0.65, zorder=0)
    ax.axvline(omega01, color="#555555", ls="-.", lw=1.0)
    ax.axhline(80, color="#999999", ls=":", lw=0.9)
    ax.text(8.95, 81.2, "Scan cap ($\\bar{n}=80$)", ha="right", va="bottom", fontsize=8.5, color="#666666")
    ax.text(
        omega01,
        46,
        f"$\\omega_{{01}}/2\\pi$\n$= {omega01:.2f}$ GHz",
        ha="center",
        va="center",
        fontsize=8.6,
        color="#333333",
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#aaaaaa", alpha=0.92),
    )

    ax.set_xlabel(r"Bare resonator frequency $\omega_r / 2\pi$ (GHz)")
    ax.set_ylabel(r"Safe readout photon number $\bar{n}_{\mathrm{safe}}$")
    ax.set_title(
        r"Worst-case ($n_g \in [0,0.5]$) safe photon ceiling vs. textbook $n_{\mathrm{crit}}$"
    )
    ax.set_xlim(3.5, 9.2)
    ax.set_ylim(0, 92)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c05_global_operating_map.png", dpi=180)
    plt.close(fig)

    # Print detailed candidate-band rows from HDF5 for exact Stage 4 target selection
    with h5py.File(H5_PATH, "r") as f:
        wr = f["map/wr_grid_ghz"][:]
        ns05 = f["map/n_safe_0p5"][:]
        ns10 = f["map/n_safe_1p0"][:]
        ns20 = f["map/n_safe_2p0"][:]
        ninf5 = f["map/n_safe_infid5"][:]
        ninf10 = f["map/n_safe_infid10"][:]
        ncomb = f["map/n_safe_comb"][:]
        chi = f["map/chi_avg_safe_mhz"][:]
        gm = f["map/gamma_m_opt_mhz"][:]
        pf = f["map/purcell_factor"][:]
        cj = f["map/cause_1p0_j"][:]
        ca = f["map/cause_1p0_alpha"][:]
        sub1 = f["map/sub_th_max_1p0_mhz"][:]
    print("wr_ghz | ns0.5 | ns1.0 | ns2.0 | inf5 | inf10 | comb | |chi|MHz | GmMHz | Purcell | cause(a,j) | sub1MHz")
    for i in range(wr.size):
        if (7.0 <= wr[i] <= 9.201) and (wr[i] <= 7.80 or wr[i] >= 7.90):
            print(
                f"{wr[i]:6.3f} | {ns05[i]:5d} | {ns10[i]:5d} | {ns20[i]:5d} | {ninf5[i]:4d} | {ninf10[i]:5d} | "
                f"{ncomb[i]:4d} | {abs(chi[i]):8.3f} | {gm[i]:5.2f} | {pf[i]:.5f} | ({ca[i]},{cj[i]:2d}) | {sub1[i]:.3f}"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()
    if not args.plot_only:
        run_simulation()
    make_figures()


if __name__ == "__main__":
    main()
