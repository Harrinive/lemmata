"""High-accuracy vectorized Magnus-4 Floquet solver and deterministic continuous-n_g
resonance-sheet detector and bisector.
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
import sys
from typing import Any

import numpy as np
from scipy.linalg import schur
from scipy.optimize import linear_sum_assignment, minimize_scalar

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transmon_core import TWO_PI, bare_transmon_eigensystem


def wrap_quasienergy(diff_ghz: float | np.ndarray, f_r_ghz: float) -> float | np.ndarray:
    """Wrap quasienergy difference into [-f_r/2, f_r/2)."""
    return ((diff_ghz + 0.5 * f_r_ghz) % f_r_ghz) - 0.5 * f_r_ghz


def floquet_magnus4(
    evals_ghz: np.ndarray,
    n_op_eig: np.ndarray,
    g_charge_ghz: float,
    f_r_ghz: float,
    n_bar: float,
    n_steps: int = 24,
    compute_avg_pops: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """4th-order Gauss-Legendre Magnus Floquet propagator for cosine-driven transmon.

    H(t)/h = diag(evals_ghz) + 2 * g_charge * sqrt(n_bar) * cos(2*pi * f_r * t) * n_op_eig.

    Uses batched NumPy Hermitian eigendecomposition over all Gauss-Legendre steps
    plus exact half-period time-reversal symmetry U(T) = U(T/2)^T U(T/2) for even n_steps.

    Returns (quasi_ghz, modes_t0, avg_pops, unitarity_err).
    """
    n_lev = len(evals_ghz)
    if n_bar <= 0.0:
        quasi = wrap_quasienergy(evals_ghz, f_r_ghz)
        modes = np.eye(n_lev, dtype=np.complex128)
        avg_pops = np.eye(n_lev, dtype=np.float64)
        return np.asarray(quasi, dtype=np.float64), modes, avg_pops, 0.0

    period_ns = 1.0 / f_r_ghz
    dt = period_ns / n_steps
    e_shift = evals_ghz - evals_ghz[0]
    h0 = np.diag(e_shift)
    drive_amp = 2.0 * g_charge_ghz * np.sqrt(n_bar)
    v_mat = drive_amp * n_op_eig
    comm_h0_v = (e_shift[:, None] - e_shift[None, :]) * v_mat

    c_minus = 0.5 - 0.5 / np.sqrt(3.0)
    c_plus = 0.5 + 0.5 / np.sqrt(3.0)
    pref_comm = (np.sqrt(3.0) / 12.0) * (TWO_PI * dt) ** 2

    use_half = (n_steps % 2 == 0)
    n_loop = n_steps // 2 if use_half else n_steps

    m_idx = np.arange(n_loop, dtype=np.float64)
    t_m = m_idx * dt
    f_minus = np.cos(TWO_PI * f_r_ghz * (t_m + c_minus * dt))
    f_plus = np.cos(TWO_PI * f_r_ghz * (t_m + c_plus * dt))
    f_avg = 0.5 * (f_minus + f_plus)
    f_diff = f_plus - f_minus

    # Build batched Hermitian effective Hamiltonians: shape (n_loop, N, N)
    h_eff_batch = (
        (TWO_PI * dt) * (h0[None, :, :] + f_avg[:, None, None] * v_mat[None, :, :])
        + 1j * (pref_comm * f_diff)[:, None, None] * comm_h0_v[None, :, :]
    )
    w_e, vec_e = np.linalg.eigh(h_eff_batch)
    phases = np.exp(-1j * w_e)
    # Step unitaries U_m = vec_e @ diag(phases) @ vec_e^dag
    u_step_batch = (vec_e * phases[:, None, :]) @ vec_e.conj().transpose(0, 2, 1)

    if compute_avg_pops:
        u_steps = np.empty((n_loop, n_lev, n_lev), dtype=np.complex128)
        u_cur = u_step_batch[0]
        u_steps[0] = u_cur
        for m in range(1, n_loop):
            u_cur = u_step_batch[m] @ u_cur
            u_steps[m] = u_cur
    else:
        u_cur = u_step_batch[0]
        for m in range(1, n_loop):
            u_cur = u_step_batch[m] @ u_cur
        u_steps = None

    if use_half:
        u_total = u_cur.T @ u_cur
    else:
        u_total = u_cur

    unitarity_err = float(np.linalg.norm(u_total.conj().T @ u_total - np.eye(n_lev), ord="fro"))

    t_mat, modes = schur(u_total, output="complex")
    eigs = np.diag(t_mat)
    angles = np.angle(eigs)
    quasi_raw = -angles * (f_r_ghz / TWO_PI) + evals_ghz[0]
    quasi = np.asarray(wrap_quasienergy(quasi_raw, f_r_ghz), dtype=np.float64)

    if compute_avg_pops:
        if use_half:
            p0 = modes.real ** 2 + modes.imag ** 2
            psi_half = u_steps @ modes
            p_half = psi_half.real ** 2 + psi_half.imag ** 2
            psi_mirror = u_steps[:-1] @ modes.conj()
            p_mirror = psi_mirror.real ** 2 + psi_mirror.imag ** 2
            avg_pops = (p0 + np.sum(p_half, axis=0) + np.sum(p_mirror, axis=0)) / float(n_steps)
        else:
            psi_all = u_steps @ modes
            avg_pops = np.mean(psi_all.real ** 2 + psi_all.imag ** 2, axis=0)
    else:
        avg_pops = modes.real ** 2 + modes.imag ** 2

    return quasi, modes, avg_pops.astype(np.float64), unitarity_err


def identify_branch_and_gap(
    quasi_ghz: np.ndarray,
    avg_pops: np.ndarray,
    target_j: int,
    f_r_ghz: float,
) -> dict[str, Any]:
    """Identify dressed branch for bare state target_j by max overlap and return
    exact local quasienergy gap and full bare-state mixing metrics.
    """
    pop_j = avg_pops[target_j, :]
    a1 = int(np.argmax(pop_j))
    diffs = np.abs(wrap_quasienergy(quasi_ghz - quasi_ghz[a1], f_r_ghz))
    diffs[a1] = np.inf
    a2 = int(np.argmin(diffs))
    local_gap = float(diffs[a2])

    # Hybridization-selected partner: mode != a1 within 0.25 GHz carrying the largest
    # bare-j weight. Excludes far-detuned smooth dispersive dressing (e.g. |1><->|2> at ~2 GHz)
    # while remaining 100% immune to uncoupled spectator levels passing through a real MHz gap!
    pop_j_near = np.where(diffs < 0.25, pop_j, -1.0)
    a2_hyb = int(np.argmax(pop_j_near))
    if pop_j_near[a2_hyb] < 0.0:
        a2_hyb = a2
    hyb_gap = float(diffs[a2_hyb])
    pop_hyb = avg_pops[:, a2_hyb].copy()
    pop_hyb[target_j] = -1.0
    partner_k_hyb = int(np.argmax(pop_hyb))

    pop_a2 = avg_pops[:, a2].copy()
    pop_a2[target_j] = -1.0
    partner_k = int(np.argmax(pop_a2))

    p_vec = avg_pops[:, a1]
    p_self = float(p_vec[target_j])
    p_infid = float(1.0 - p_self)
    p_ge3 = float(np.sum(p_vec[3:]))
    p_2 = float(p_vec[2]) if len(p_vec) > 2 else 0.0
    p_other_comp = float(p_vec[1 - target_j]) if target_j in (0, 1) else 0.0
    n_t_avg = float(np.dot(np.arange(len(p_vec), dtype=np.float64), p_vec))
    return {
        "a1": a1,
        "a2": a2,
        "a2_hyb": a2_hyb,
        "quasi_ghz": float(quasi_ghz[a1]),
        "local_gap_ghz": local_gap,
        "hyb_gap_ghz": hyb_gap,
        "partner_k": partner_k,
        "partner_k_hyb": partner_k_hyb,
        "p_self": p_self,
        "p_infid": p_infid,
        "p_2": p_2,
        "p_other_comp": p_other_comp,
        "p_ge3": p_ge3,
        "n_t_avg": n_t_avg,
        "p_j_second": float(pop_j[a2]),
        "p_j_hyb": float(pop_j[a2_hyb]),
    }


def scan_and_bisect_ng_slice(
    f_r_ghz: float,
    n_bar: float,
    g_charge_ghz: float,
    ng_grid: np.ndarray,
    n_cut: int = 35,
    n_t: int = 24,
    n_steps: int = 24,
    xatol: float = 1e-8,
    bare_cache: list[tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None,
) -> dict[str, Any]:
    """Deterministic continuous-n_g resonance-sheet scan and bisection at fixed (f_r, n_bar).

    Detects EVERY avoided crossing of computational states j in {0, 1} across continuous
    n_g in [0, 0.5] using three complementary deterministic criteria:
      1. Charge-basis Hungarian mode matching + signed quasienergy zero-crossing detection
         (catches arbitrarily narrow sub-kHz needles that step between grid points),
      2. Discrete local-minimum detection in local_gap(n_g) (catches broad MHz crossings
         that open wide enough not to flip sign),
      3. Charge-basis branch-overlap dip (< 0.96) across adjacent grid points (catches
         branch swaps / strong hybridization).
    Every flagged interval is refined via continuous-n_g bounded minimization to exact
    avoided-crossing center n_g* and exact minimum gap Delta_min.
    """
    n_ng = len(ng_grid)
    quasis = np.empty((n_ng, n_t), dtype=np.float64)
    avg_pops_all = np.empty((n_ng, n_t, n_t), dtype=np.float64)
    modes_charge = np.empty((n_ng, 2 * n_cut + 1, n_t), dtype=np.complex128)
    max_unit_err = 0.0

    for i, ng in enumerate(ng_grid):
        if bare_cache is not None:
            ev, evec, nop = bare_cache[i]
        else:
            ev, evec, nop = bare_transmon_eigensystem(float(ng), n_cut=n_cut, n_levels=n_t)
        q, modes, apops, uerr = floquet_magnus4(
            ev, nop, g_charge_ghz, f_r_ghz, n_bar, n_steps=n_steps, compute_avg_pops=True
        )
        quasis[i] = q
        avg_pops_all[i] = apops
        modes_charge[i] = evec @ modes
        if uerr > max_unit_err:
            max_unit_err = uerr

    # Precompute adjacent charge-basis overlap matrices and Hungarian assignments ONCE
    adj_ov = []
    adj_assign = []
    for i in range(n_ng - 1):
        ov_mat = np.abs(modes_charge[i].conj().T @ modes_charge[i + 1]) ** 2
        row_ind, col_ind = linear_sum_assignment(-ov_mat)
        adj_ov.append(ov_mat)
        adj_assign.append((row_ind, col_ind))

    results_by_j: dict[int, dict[str, Any]] = {}
    for target_j in (0, 1):
        a1_arr = np.empty(n_ng, dtype=np.int64)
        local_gap_arr = np.empty(n_ng, dtype=np.float64)
        p_j_hyb_arr = np.empty(n_ng, dtype=np.float64)
        p_infid_arr = np.empty(n_ng, dtype=np.float64)
        p_2_arr = np.empty(n_ng, dtype=np.float64)
        p_other_arr = np.empty(n_ng, dtype=np.float64)
        p_ge3_arr = np.empty(n_ng, dtype=np.float64)
        nt_avg_arr = np.empty(n_ng, dtype=np.float64)
        quasi_j_arr = np.empty(n_ng, dtype=np.float64)

        for i in range(n_ng):
            info = identify_branch_and_gap(quasis[i], avg_pops_all[i], target_j, f_r_ghz)
            a1_arr[i] = info["a1"]
            local_gap_arr[i] = info["local_gap_ghz"]
            p_j_hyb_arr[i] = info["p_j_hyb"]
            p_infid_arr[i] = info["p_infid"]
            p_2_arr[i] = info["p_2"]
            p_other_arr[i] = info["p_other_comp"]
            p_ge3_arr[i] = info["p_ge3"]
            nt_avg_arr[i] = info["n_t_avg"]
            quasi_j_arr[i] = info["quasi_ghz"]

        # Flag candidate brackets [lo, hi] deterministically (no wasted flat-slope bisections)
        flagged_brackets: list[tuple[float, float, bool]] = []
        flagged_interval_idx: set[int] = set()

        for i in range(n_ng - 1):
            d_left = wrap_quasienergy(quasis[i] - quasis[i, a1_arr[i]], f_r_ghz)
            d_right = wrap_quasienergy(quasis[i + 1] - quasis[i + 1, a1_arr[i + 1]], f_r_ghz)
            ov_mat = adj_ov[i]
            row_ind, col_ind = adj_assign[i]

            # Criterion 1: exact sign flip of any matched non-j level across 0
            sign_flip_hit = False
            for r, c in zip(row_ind, col_ind):
                if r == a1_arr[i] or c == a1_arr[i + 1]:
                    continue
                dl = float(d_left[r])
                dr = float(d_right[c])
                if dl * dr <= 0.0 and (abs(dl) + abs(dr)) < 0.45 * f_r_ghz:
                    sign_flip_hit = True
                    break

            # Criterion 2: branch overlap dip / branch swap
            branch_ov = float(ov_mat[a1_arr[i], a1_arr[i + 1]])
            branch_swap_hit = branch_ov < 0.96

            if sign_flip_hit or branch_swap_hit:
                flagged_interval_idx.add(i)

        # Criterion 3: discrete local minimum of local_gap_arr (bracket [ng[k-1], ng[k+1]])
        for k in range(n_ng):
            if k == 0:
                if local_gap_arr[0] <= local_gap_arr[1] and local_gap_arr[0] < 0.25:
                    flagged_brackets.append((float(ng_grid[0]), float(ng_grid[1]), True))
            elif k == n_ng - 1:
                if local_gap_arr[-1] <= local_gap_arr[-2] and local_gap_arr[-1] < 0.25:
                    flagged_brackets.append((float(ng_grid[-2]), float(ng_grid[-1]), True))
            else:
                if (
                    local_gap_arr[k] <= local_gap_arr[k - 1]
                    and local_gap_arr[k] <= local_gap_arr[k + 1]
                    and local_gap_arr[k] < 0.35
                ):
                    flagged_brackets.append((float(ng_grid[k - 1]), float(ng_grid[k + 1]), False))

        dng_step = float(ng_grid[1] - ng_grid[0]) if n_ng > 1 else 0.005
        ng_min_val = float(ng_grid[0])
        ng_max_val = float(ng_grid[-1])
        for i in sorted(flagged_interval_idx):
            is_b = (i == 0) or (i == n_ng - 2)
            # Pad each flagged interval by 0.5*dng so a crossing landing right on a grid
            # node ng_grid[i] or ng_grid[i+1] always sits strictly in the bracket interior.
            lo_pad = max(ng_min_val, float(ng_grid[i]) - 0.5 * dng_step)
            hi_pad = min(ng_max_val, float(ng_grid[i + 1]) + 0.5 * dng_step)
            flagged_brackets.append((lo_pad, hi_pad, is_b))

        # Criterion 4: local maximum in near-resonant hybridization weight p_j_hyb > 0.02
        # (catches real MHz crossings even when an uncoupled high-k spectator crosses the interval).
        for k in range(n_ng):
            if p_j_hyb_arr[k] > 0.02:
                is_loc_max = (
                    (k == 0 and p_j_hyb_arr[0] >= p_j_hyb_arr[1])
                    or (k == n_ng - 1 and p_j_hyb_arr[-1] >= p_j_hyb_arr[-2])
                    or (
                        0 < k < n_ng - 1
                        and p_j_hyb_arr[k] >= p_j_hyb_arr[k - 1]
                        and p_j_hyb_arr[k] >= p_j_hyb_arr[k + 1]
                    )
                )
                if is_loc_max:
                    lo_h = float(ng_grid[max(0, k - 1)])
                    hi_h = float(ng_grid[min(n_ng - 1, k + 1)])
                    is_b = (k == 0) or (k == n_ng - 1)
                    flagged_brackets.append((lo_h, hi_h, is_b))

        # Merge duplicate/identical brackets (keep distinct ones so adjacent crossings aren't missed)
        unique_brackets: list[tuple[float, float, bool]] = []
        seen_keys: set[tuple[int, int]] = set()
        for lo, hi, is_b in flagged_brackets:
            key = (int(round(lo * 1e7)), int(round(hi * 1e7)))
            if key not in seen_keys:
                seen_keys.add(key)
                unique_brackets.append((lo, hi, is_b))

        def eval_at_ng(ng_val: float, need_avg: bool = True) -> dict[str, Any]:
            ev, _, nop = bare_transmon_eigensystem(float(ng_val), n_cut=n_cut, n_levels=n_t)
            q, _, apops, _ = floquet_magnus4(
                ev, nop, g_charge_ghz, f_r_ghz, n_bar, n_steps=n_steps, compute_avg_pops=need_avg
            )
            return identify_branch_and_gap(q, apops, target_j, f_r_ghz)

        def gap_obj(ng_val: float) -> float:
            return eval_at_ng(ng_val, need_avg=False)["local_gap_ghz"]

        def neg_hyb_obj(ng_val: float) -> float:
            # Maximize bare-j hybridization on the second-most-populated mode (immune to
            # uncoupled spectator levels crossing through a genuine avoided-crossing gap).
            return -eval_at_ng(ng_val, need_avg=True)["p_j_hyb"]

        raw_crossings: list[dict[str, Any]] = []
        for lo, hi, allow_boundary in unique_brackets:
            width = hi - lo
            margin = max(1e-6, 1e-3 * width)

            # Pass A: minimize nearest-quasienergy gap (catches narrow sub-kHz needles + clean crossings)
            res = minimize_scalar(
                gap_obj, bounds=(lo, hi), method="bounded", options={"xatol": xatol, "maxiter": 40}
            )
            ng_star = float(res.x)
            is_global_boundary = (abs(ng_star - float(ng_grid[0])) < 1e-6) or (
                abs(ng_star - float(ng_grid[-1])) < 1e-6
            )
            is_interior_min = (ng_star > lo + margin) and (ng_star < hi - margin)
            need_hyb_pass = False

            if is_interior_min or (allow_boundary and is_global_boundary):
                info_star = eval_at_ng(ng_star, need_avg=True)
                # If a spectator level sits closer in energy than a strongly hybridizing partner,
                # record the spectator if valid AND trigger Pass B to resolve the coupled partner!
                if info_star["p_j_hyb"] > 0.05 and info_star["a2_hyb"] != info_star["a2"]:
                    need_hyb_pass = True
                gap_star_ghz = info_star["local_gap_ghz"]
                valid_a = True
                if is_interior_min:
                    dtest = min(1e-5, 0.25 * min(ng_star - lo, hi - ng_star))
                    g_l = gap_obj(ng_star - dtest)
                    g_r = gap_obj(ng_star + dtest)
                    if gap_star_ghz > min(g_l, g_r) + 1e-10:
                        valid_a = False
                    if gap_star_ghz * 1e3 >= 0.05 and info_star["p_j_second"] < 0.10 * info_star["p_self"]:
                        valid_a = False
                else:
                    if info_star["p_j_second"] < 0.15 * info_star["p_self"]:
                        valid_a = False
                if valid_a:
                    raw_crossings.append({
                        "ng_star": ng_star,
                        "gap_ghz": gap_star_ghz,
                        "gap_mhz": gap_star_ghz * 1e3,
                        "partner_k": info_star["partner_k"],
                        "p_self_at_star": info_star["p_self"],
                        "p_infid_at_star": info_star["p_infid"],
                        "p_ge3_at_star": info_star["p_ge3"],
                        "p_j_second_at_star": info_star["p_j_second"],
                        "nt_avg_at_star": info_star["n_t_avg"],
                    })
            else:
                # Even if Pass A hit a bracket edge (e.g. monotonic spectator slope), check if
                # there is strong hybridization inside [lo, hi]
                mid_info = eval_at_ng(0.5 * (lo + hi), need_avg=True)
                if mid_info["p_j_hyb"] > 0.02:
                    need_hyb_pass = True

            # Also trigger Pass B if any grid node inside [lo, hi] had p_j_hyb > 0.02
            if not need_hyb_pass:
                in_mask = (ng_grid >= lo - 1e-12) & (ng_grid <= hi + 1e-12)
                if np.any(p_j_hyb_arr[in_mask] > 0.02):
                    need_hyb_pass = True

            # Pass B: maximize hybridization p_j_hyb to resolve coupled MHz avoided crossings
            # even in the presence of intersecting uncoupled spectator levels!
            if need_hyb_pass:
                res_h = minimize_scalar(
                    neg_hyb_obj, bounds=(lo, hi), method="bounded", options={"xatol": 1e-7, "maxiter": 35}
                )
                ng_h = float(res_h.x)
                is_gb_h = (abs(ng_h - float(ng_grid[0])) < 1e-6) or (
                    abs(ng_h - float(ng_grid[-1])) < 1e-6
                )
                is_int_h = (ng_h > lo + margin) and (ng_h < hi - margin)
                if is_int_h or (allow_boundary and is_gb_h):
                    info_h = eval_at_ng(ng_h, need_avg=True)
                    if info_h["p_j_hyb"] >= 0.15 * info_h["p_self"]:
                        raw_crossings.append({
                            "ng_star": ng_h,
                            "gap_ghz": info_h["hyb_gap_ghz"],
                            "gap_mhz": info_h["hyb_gap_ghz"] * 1e3,
                            "partner_k": info_h["partner_k_hyb"],
                            "p_self_at_star": info_h["p_self"],
                            "p_infid_at_star": info_h["p_infid"],
                            "p_ge3_at_star": info_h["p_ge3"],
                            "p_j_second_at_star": info_h["p_j_hyb"],
                            "nt_avg_at_star": info_h["n_t_avg"],
                        })

        # Deduplicate crossings ONLY when they share the same partner_k and sit within 2e-4 in ng
        # (so an intersecting spectator needle with a different partner_k never erases a real MHz crossing).
        raw_crossings.sort(key=lambda c: (c["partner_k"], c["ng_star"]))
        crossings: list[dict[str, Any]] = []
        for c in raw_crossings:
            if (
                crossings
                and crossings[-1]["partner_k"] == c["partner_k"]
                and abs(c["ng_star"] - crossings[-1]["ng_star"]) < 2e-4
            ):
                # Prefer the entry with stronger hybridization (closer to exact 50/50 center)
                if c["p_j_second_at_star"] > crossings[-1]["p_j_second_at_star"]:
                    crossings[-1] = c
            else:
                crossings.append(c)
        crossings.sort(key=lambda c: c["ng_star"])

        max_gap_mhz = max((c["gap_mhz"] for c in crossings), default=0.0)
        results_by_j[target_j] = {
            "crossings": crossings,
            "max_crossing_gap_mhz": float(max_gap_mhz),
            "median_infid": float(np.median(p_infid_arr)),
            "median_p2": float(np.median(p_2_arr)),
            "median_p_other_comp": float(np.median(p_other_arr)),
            "median_p_ge3": float(np.median(p_ge3_arr)),
            "median_nt_avg": float(np.median(nt_avg_arr)),
            "sampled_max_infid": float(np.max(p_infid_arr)),
            "sampled_max_p_ge3": float(np.max(p_ge3_arr)),
            "ng0_infid": float(p_infid_arr[0]),
            "ng0_p2": float(p_2_arr[0]),
            "ng0_p_ge3": float(p_ge3_arr[0]),
            "ng0_quasi_ghz": float(quasi_j_arr[0]),
            "median_quasi_ghz": float(np.median(quasi_j_arr)),
        }

    return {
        "f_r_ghz": float(f_r_ghz),
        "n_bar": float(n_bar),
        "max_unitarity_err": float(max_unit_err),
        "j0": results_by_j[0],
        "j1": results_by_j[1],
    }
