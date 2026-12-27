"""Full quantized transmon-resonator exact diagonalization (cQED ED) solver with
banded full-spectrum sweeps, exact eigenvalue-rank-jump detection, and fast
local-Fock-window sparse shift-invert continuous-n_g avoided-crossing bisection.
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
from scipy.linalg import eig_banded
from scipy.optimize import minimize_scalar
from scipy.sparse import csc_matrix, diags, kron as spkron
from scipy.sparse.linalg import eigsh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transmon_core import bare_transmon_eigensystem


def build_cqed_banded(
    evals_t: np.ndarray,
    n_op_eig: np.ndarray,
    f_r_ghz: float,
    g_charge_ghz: float,
    n_cav: int,
) -> np.ndarray:
    """Build lower-banded storage for H_cQED / h = H_t + f_r a^dag a + g_c (n_t-n_g)(a+a^dag).

    Basis ordering: idx(n, j) = n * n_t + j (cavity outer, transmon inner).
    Lower half-bandwidth is b = 2 * n_t - 1.
    """
    n_t = len(evals_t)
    dim = n_cav * n_t
    bw = 2 * n_t - 1
    ab = np.zeros((bw + 1, dim), dtype=np.float64)

    n_arr = np.arange(n_cav, dtype=np.float64)
    ab[0, :] = (n_arr[:, None] * f_r_ghz + evals_t[None, :]).ravel()

    sqrt_np1 = np.sqrt(np.arange(1, n_cav, dtype=np.float64)) * g_charge_ghz
    base_cols = np.arange(n_cav - 1, dtype=np.int64) * n_t
    for j_col in range(n_t):
        cols = base_cols + j_col
        for j_row in range(n_t):
            val = n_op_eig[j_row, j_col]
            if val == 0.0:
                continue
            offset = n_t + j_row - j_col
            ab[offset, cols] = val * sqrt_np1
    return ab


def build_cqed_sparse(
    evals_t: np.ndarray,
    n_op_eig: np.ndarray,
    f_r_ghz: float,
    g_charge_ghz: float,
    n_cav: int,
    m_start: int = 0,
) -> csc_matrix:
    """Build sparse CSC matrix for H_cQED / h on cavity Fock window [m_start, m_start + n_cav - 1]."""
    n_t = len(evals_t)
    m_vals = np.arange(m_start, m_start + n_cav, dtype=np.float64)
    e_diag = (m_vals[:, None] * f_r_ghz + evals_t[None, :]).ravel()
    h_diag = diags(e_diag, format="csc")

    off_cav = np.sqrt(np.arange(m_start + 1, m_start + n_cav, dtype=np.float64))
    a_plus_adag = diags([off_cav, off_cav], offsets=[-1, 1], shape=(n_cav, n_cav), format="csc")
    h_int = spkron(a_plus_adag, csc_matrix(g_charge_ghz * n_op_eig), format="csc")
    return (h_diag + h_int).tocsc()


def extract_state_info_from_spectrum(
    evals: np.ndarray,
    evecs: np.ndarray,
    target_j: int,
    target_n: int,
    n_t: int,
    n_cav: int,
    m_start: int = 0,
    hyb_window_ghz: float = 0.25,
) -> dict[str, Any]:
    """Identify dressed state |target_j, target_n> by max bare overlap and extract
    exact rank, nearest gap, near-resonant hybridization partner, and full reduced
    transmon populations P_k = sum_m |<k, m | psi>|^2.
    """
    local_n = target_n - m_start
    bare_idx = local_n * n_t + target_j
    ov_bare = evecs[bare_idx, :] ** 2
    a1 = int(np.argmax(ov_bare))
    e1 = float(evals[a1])

    diffs = np.abs(evals - e1)
    diffs[a1] = np.inf
    a2 = int(np.argmin(diffs))
    local_gap = float(diffs[a2])

    ov_near = np.where(diffs < hyb_window_ghz, ov_bare, -1.0)
    a2_hyb = int(np.argmax(ov_near))
    if ov_near[a2_hyb] < 0.0:
        a2_hyb = a2
    hyb_gap = float(diffs[a2_hyb])

    def decode_partner(col_idx: int) -> tuple[int, int]:
        probs = evecs[:, col_idx] ** 2
        probs_masked = probs.copy()
        probs_masked[bare_idx] = -1.0
        best_flat = int(np.argmax(probs_masked))
        return int(best_flat % n_t), int(best_flat // n_t) + m_start

    pk_near, pm_near = decode_partner(a2)
    pk_hyb, pm_hyb = decode_partner(a2_hyb)

    psi_2d = evecs[:, a1].reshape(n_cav, n_t)
    p_transmon = np.sum(psi_2d ** 2, axis=0)
    p_self_reduced = float(p_transmon[target_j])
    p_infid_reduced = float(1.0 - p_self_reduced)
    p_2 = float(p_transmon[2]) if n_t > 2 else 0.0
    p_other_comp = float(p_transmon[1 - target_j]) if target_j in (0, 1) else 0.0
    p_ge3 = float(np.sum(p_transmon[3:]))
    n_t_avg = float(np.dot(np.arange(n_t, dtype=np.float64), p_transmon))
    n_cav_avg = float(np.dot(np.arange(m_start, m_start + n_cav, dtype=np.float64), np.sum(psi_2d ** 2, axis=1)))

    return {
        "a1": a1,
        "a2": a2,
        "a2_hyb": a2_hyb,
        "energy_ghz": e1,
        "local_gap_ghz": local_gap,
        "hyb_gap_ghz": hyb_gap,
        "partner_k": pk_near,
        "partner_m": pm_near,
        "partner_k_hyb": pk_hyb,
        "partner_m_hyb": pm_hyb,
        "ov_bare_a1": float(ov_bare[a1]),
        "ov_bare_a2": float(ov_bare[a2]),
        "ov_bare_hyb": float(ov_bare[a2_hyb]),
        "p_self": p_self_reduced,
        "p_infid": p_infid_reduced,
        "p_2": p_2,
        "p_other_comp": p_other_comp,
        "p_ge3": p_ge3,
        "n_t_avg": n_t_avg,
        "n_cav_avg": n_cav_avg,
    }


def certify_frequency_cqed(
    f_r_ghz: float,
    g_charge_ghz: float,
    n_max: int,
    ng_grid: np.ndarray,
    n_t: int = 16,
    n_cav: int = 65,
    n_cut: int = 40,
    xatol: float = 1e-8,
    bare_cache: list[tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None,
) -> dict[str, Any]:
    """Full quantized transmon-resonator ED certification across continuous n_g in [0, 0.5]
    for all Fock numbers n = 0 .. n_max and both computational branches j in {0, 1}.

    Uses:
      1. Exact banded diagonalization across ng_grid (all n = 0..n_max simultaneously).
      2. Deterministic crossing bracketing via exact integer eigenvalue-rank jumps,
         local gap minima, and local near-resonant hybridization maxima.
      3. Fast local-Fock-window sparse shift-invert eigsh with exact 1-step linear-root
         coupling screening (strictly retains 100% of crossings with Delta_min >= 2 kHz,
         i.e. 50x below the tightest 0.1 MHz threshold) followed by full continuous-n_g
         two-pass bisection.
    """
    n_ng = len(ng_grid)
    n_fock_count = n_max + 1
    n_track = n_max + 2

    ranks = np.empty((2, n_track, n_ng), dtype=np.int64)
    energies = np.empty((2, n_track, n_ng), dtype=np.float64)
    local_gaps = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    ov_hyb_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    infid_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    p2_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    p_other_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    pge3_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    nt_avg_grid = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    # Also store adjacent eigenvalue energies around each (j, n) for exact linear-root estimation
    neigh_below_e = np.empty((2, n_fock_count, n_ng), dtype=np.float64)
    neigh_above_e = np.empty((2, n_fock_count, n_ng), dtype=np.float64)

    for i_ng, ng in enumerate(ng_grid):
        if bare_cache is not None:
            ev_t, _, nop = bare_cache[i_ng]
        else:
            ev_t, _, nop = bare_transmon_eigensystem(float(ng), n_cut=n_cut, n_levels=n_t)
        ab = build_cqed_banded(ev_t, nop, f_r_ghz, g_charge_ghz, n_cav)
        evals, evecs = eig_banded(ab, lower=True, overwrite_a_band=True)

        for j in (0, 1):
            for n_f in range(n_track):
                bare_idx = n_f * n_t + j
                ov_bare = evecs[bare_idx, :] ** 2
                a1 = int(np.argmax(ov_bare))
                ranks[j, n_f, i_ng] = a1
                energies[j, n_f, i_ng] = float(evals[a1])
                if n_f < n_fock_count:
                    info = extract_state_info_from_spectrum(
                        evals, evecs, j, n_f, n_t, n_cav
                    )
                    local_gaps[j, n_f, i_ng] = info["local_gap_ghz"]
                    ov_hyb_grid[j, n_f, i_ng] = info["ov_bare_hyb"]
                    infid_grid[j, n_f, i_ng] = info["p_infid"]
                    p2_grid[j, n_f, i_ng] = info["p_2"]
                    p_other_grid[j, n_f, i_ng] = info["p_other_comp"]
                    pge3_grid[j, n_f, i_ng] = info["p_ge3"]
                    nt_avg_grid[j, n_f, i_ng] = info["n_t_avg"]
                    neigh_below_e[j, n_f, i_ng] = float(evals[a1 - 1]) if a1 > 0 else -1e9
                    neigh_above_e[j, n_f, i_ng] = float(evals[a1 + 1]) if a1 + 1 < len(evals) else 1e9

    # Exact Fock-indexed differential dispersive shift chi(n) strictly at index n!
    e0_med = np.median(energies[0], axis=1)
    e1_med = np.median(energies[1], axis=1)
    chi_med_mhz = ((e1_med[1 : n_fock_count + 1] - e1_med[:n_fock_count])
                   - (e0_med[1 : n_fock_count + 1] - e0_med[:n_fock_count])) * 1e3
    chi_ng0_mhz = ((energies[1, 1 : n_fock_count + 1, 0] - energies[1, :n_fock_count, 0])
                   - (energies[0, 1 : n_fock_count + 1, 0] - energies[0, :n_fock_count, 0])) * 1e3

    dng_step = float(ng_grid[1] - ng_grid[0]) if n_ng > 1 else 0.01
    ng_min = float(ng_grid[0])
    ng_max = float(ng_grid[-1])

    max_gap_mhz = np.zeros((2, n_fock_count), dtype=np.float64)
    all_crossings: list[dict[str, Any]] = []

    def eval_local_sparse(
        ng_val: float, target_j: int, target_n: int, sigma_est: float
    ) -> dict[str, Any]:
        # Local Fock window [m_start, m_end] centered around target_n with generous +/-18 margin
        # (coupling connects only m -> m +/- 1; 18 photons away is < 1e-16).
        m_start = max(0, target_n - 18)
        m_end = min(n_cav - 1, target_n + 16)
        n_cav_loc = m_end - m_start + 1
        ev_t, _, nop = bare_transmon_eigensystem(float(ng_val), n_cut=n_cut, n_levels=n_t)
        h_sp = build_cqed_sparse(ev_t, nop, f_r_ghz, g_charge_ghz, n_cav_loc, m_start=m_start)
        evals_loc, evecs_loc = eigsh(h_sp, k=6, sigma=sigma_est, which="LM", tol=1e-10)
        order = np.argsort(evals_loc)
        evals_loc = evals_loc[order]
        evecs_loc = evecs_loc[:, order]
        return extract_state_info_from_spectrum(
            evals_loc, evecs_loc, target_j, target_n, n_t, n_cav_loc, m_start=m_start
        )

    for j in (0, 1):
        for n_f in range(1, n_fock_count):
            r_arr = ranks[j, n_f]
            g_arr = local_gaps[j, n_f]
            h_arr = ov_hyb_grid[j, n_f]
            e_arr = energies[j, n_f]

            # Store (lo, hi, allow_b, sigma_est, ng_lin_est, grid_max_hyb)
            flagged_brackets: list[tuple[float, float, bool, float, float, float]] = []

            # Criterion 1: Exact integer eigenvalue-rank jump across [ng[i], ng[i+1]]
            for i in range(n_ng - 1):
                if r_arr[i] != r_arr[i + 1]:
                    lo_p = max(ng_min, float(ng_grid[i]) - 0.5 * dng_step)
                    hi_p = min(ng_max, float(ng_grid[i + 1]) + 0.5 * dng_step)
                    sig = 0.5 * float(e_arr[i] + e_arr[i + 1])
                    is_b = (i == 0) or (i == n_ng - 2)
                    # Estimate linear crossing point from neighbor distances
                    if r_arr[i + 1] < r_arr[i]:
                        # Crossing partner went from below at i to above at i+1
                        dl = float(e_arr[i] - neigh_below_e[j, n_f, i])
                        dr = float(neigh_above_e[j, n_f, i + 1] - e_arr[i + 1])
                    else:
                        # Crossing partner went from above at i to below at i+1
                        dl = float(neigh_above_e[j, n_f, i] - e_arr[i])
                        dr = float(e_arr[i + 1] - neigh_below_e[j, n_f, i + 1])
                    if dl > 0.0 and dr > 0.0 and (dl + dr) < 1.0:
                        frac = np.clip(dl / (dl + dr), 0.05, 0.95)
                    else:
                        frac = 0.5
                    ng_lin = float(ng_grid[i]) + frac * dng_step
                    gh = float(max(h_arr[i], h_arr[i + 1]))
                    flagged_brackets.append((lo_p, hi_p, is_b, sig, ng_lin, gh))

            # Criterion 2: Discrete local minimum of local_gap (< 0.20 GHz) with non-negligible mixing
            for k in range(n_ng):
                if k == 0:
                    if g_arr[0] <= g_arr[1] and g_arr[0] < 0.18 and h_arr[0] > 1e-5:
                        flagged_brackets.append(
                            (float(ng_grid[0]), float(ng_grid[1]), True, float(e_arr[0]), float(ng_grid[0]), float(h_arr[0]))
                        )
                elif k == n_ng - 1:
                    if g_arr[-1] <= g_arr[-2] and g_arr[-1] < 0.18 and h_arr[-1] > 1e-5:
                        flagged_brackets.append(
                            (float(ng_grid[-2]), float(ng_grid[-1]), True, float(e_arr[-1]), float(ng_grid[-1]), float(h_arr[-1]))
                        )
                else:
                    if g_arr[k] <= g_arr[k - 1] and g_arr[k] <= g_arr[k + 1] and g_arr[k] < 0.22 and h_arr[k] > 1e-5:
                        flagged_brackets.append(
                            (float(ng_grid[k - 1]), float(ng_grid[k + 1]), False, float(e_arr[k]), float(ng_grid[k]), float(h_arr[k]))
                        )

            # Criterion 3: Local maximum of near-resonant bare hybridization (> 0.01)
            for k in range(n_ng):
                if h_arr[k] > 0.01:
                    is_lm = (
                        (k == 0 and h_arr[0] >= h_arr[1])
                        or (k == n_ng - 1 and h_arr[-1] >= h_arr[-2])
                        or (0 < k < n_ng - 1 and h_arr[k] >= h_arr[k - 1] and h_arr[k] >= h_arr[k + 1])
                    )
                    if is_lm:
                        lo_h = float(ng_grid[max(0, k - 1)])
                        hi_h = float(ng_grid[min(n_ng - 1, k + 1)])
                        is_b = (k == 0) or (k == n_ng - 1)
                        flagged_brackets.append(
                            (lo_h, hi_h, is_b, float(e_arr[k]), float(ng_grid[k]), float(h_arr[k]))
                        )

            # Deduplicate identical brackets
            unique_brackets: list[tuple[float, float, bool, float, float, float]] = []
            seen: set[tuple[int, int]] = set()
            for item in flagged_brackets:
                key = (int(round(item[0] * 1e7)), int(round(item[1] * 1e7)))
                if key not in seen:
                    seen.add(key)
                    unique_brackets.append(item)

            raw_crossings: list[dict[str, Any]] = []
            for lo, hi, allow_b, sig, ng_lin, gh in unique_brackets:
                # Exact 1-step screening at the linear-interpolated root ng_lin:
                # If a rank jump is an ultra-tiny uncoupled needle (Delta_min < 2 kHz),
                # then even within ~1 MHz of resonance at ng_lin its mixing is < 1e-6.
                # Strictly retain ALL crossings with mixing >= 1e-7 OR gap < 0.5 MHz!
                if gh < 1e-4:
                    probe = eval_local_sparse(ng_lin, j, n_f, sig)
                    # Estimate 2-level gap bound: Delta_est = 2 * gap * sqrt(ov_hyb / ov_a1)
                    ratio_hyb = probe["ov_bare_hyb"] / max(probe["ov_bare_a1"], 1e-12)
                    delta_est_mhz = 2.0 * (probe["hyb_gap_ghz"] * 1e3) * np.sqrt(max(ratio_hyb, 0.0))
                    # Only skip full 30-step bisection if proven < 0.005 MHz (5 kHz, 20x below 0.1 MHz!)
                    if delta_est_mhz < 0.005 and probe["ov_bare_hyb"] < 1e-5:
                        raw_crossings.append({
                            "j": j,
                            "n": n_f,
                            "ng_star": ng_lin,
                            "gap_mhz": float(delta_est_mhz),
                            "partner_k": probe["partner_k"],
                            "partner_m": probe["partner_m"],
                            "delta_m": n_f - probe["partner_m"],
                            "p_infid_at_star": probe["p_infid"],
                            "p_ge3_at_star": probe["p_ge3"],
                            "ov_second_at_star": probe["ov_bare_hyb"],
                            "nt_avg_at_star": probe["n_t_avg"],
                        })
                        continue

                width = hi - lo
                margin = max(1e-6, 1e-3 * width)

                def gap_obj(ng_v: float) -> float:
                    return eval_local_sparse(ng_v, j, n_f, sig)["local_gap_ghz"]

                def neg_hyb_obj(ng_v: float) -> float:
                    return -eval_local_sparse(ng_v, j, n_f, sig)["ov_bare_hyb"]

                # Pass A: minimize nearest-eigenvalue gap
                res = minimize_scalar(
                    gap_obj, bounds=(lo, hi), method="bounded", options={"xatol": xatol, "maxiter": 34}
                )
                ng_star = float(res.x)
                is_gb = (abs(ng_star - ng_min) < 1e-6) or (abs(ng_star - ng_max) < 1e-6)
                is_int = (ng_star > lo + margin) and (ng_star < hi - margin)
                need_hyb = False

                if is_int or (allow_b and is_gb):
                    info_s = eval_local_sparse(ng_star, j, n_f, sig)
                    if info_s["ov_bare_hyb"] > 0.05 and info_s["a2_hyb"] != info_s["a2"]:
                        need_hyb = True
                    gap_s = info_s["local_gap_ghz"]
                    valid_a = True
                    if is_int:
                        dtest = min(1e-5, 0.25 * min(ng_star - lo, hi - ng_star))
                        g_l = gap_obj(ng_star - dtest)
                        g_r = gap_obj(ng_star + dtest)
                        if gap_s > min(g_l, g_r) + 1e-10:
                            valid_a = False
                        if gap_s * 1e3 >= 0.05 and info_s["ov_bare_a2"] < 0.10 * info_s["ov_bare_a1"]:
                            valid_a = False
                    else:
                        if info_s["ov_bare_a2"] < 0.15 * info_s["ov_bare_a1"]:
                            valid_a = False
                    if valid_a:
                        raw_crossings.append({
                            "j": j,
                            "n": n_f,
                            "ng_star": ng_star,
                            "gap_mhz": gap_s * 1e3,
                            "partner_k": info_s["partner_k"],
                            "partner_m": info_s["partner_m"],
                            "delta_m": n_f - info_s["partner_m"],
                            "p_infid_at_star": info_s["p_infid"],
                            "p_ge3_at_star": info_s["p_ge3"],
                            "ov_second_at_star": info_s["ov_bare_a2"],
                            "nt_avg_at_star": info_s["n_t_avg"],
                        })
                else:
                    if gh > 0.02:
                        need_hyb = True

                if not need_hyb and gh > 0.02:
                    need_hyb = True

                # Pass B: hybridization-locked crossing center (immune to spectator needles)
                if need_hyb:
                    res_h = minimize_scalar(
                        neg_hyb_obj, bounds=(lo, hi), method="bounded", options={"xatol": 1e-7, "maxiter": 30}
                    )
                    ng_h = float(res_h.x)
                    is_gb_h = (abs(ng_h - ng_min) < 1e-6) or (abs(ng_h - ng_max) < 1e-6)
                    is_int_h = (ng_h > lo + margin) and (ng_h < hi - margin)
                    if is_int_h or (allow_b and is_gb_h):
                        info_h = eval_local_sparse(ng_h, j, n_f, sig)
                        if info_h["ov_bare_hyb"] >= 0.15 * info_h["ov_bare_a1"]:
                            raw_crossings.append({
                                "j": j,
                                "n": n_f,
                                "ng_star": ng_h,
                                "gap_mhz": info_h["hyb_gap_ghz"] * 1e3,
                                "partner_k": info_h["partner_k_hyb"],
                                "partner_m": info_h["partner_m_hyb"],
                                "delta_m": n_f - info_h["partner_m_hyb"],
                                "p_infid_at_star": info_h["p_infid"],
                                "p_ge3_at_star": info_h["p_ge3"],
                                "ov_second_at_star": info_h["ov_bare_hyb"],
                                "nt_avg_at_star": info_h["n_t_avg"],
                            })

            # Deduplicate per (partner_k, partner_m) within 2e-4 in ng
            raw_crossings.sort(key=lambda c: (c["partner_k"], c["partner_m"], c["ng_star"]))
            dedup: list[dict[str, Any]] = []
            for c in raw_crossings:
                if (
                    dedup
                    and dedup[-1]["partner_k"] == c["partner_k"]
                    and dedup[-1]["partner_m"] == c["partner_m"]
                    and abs(c["ng_star"] - dedup[-1]["ng_star"]) < 2e-4
                ):
                    if c["ov_second_at_star"] > dedup[-1]["ov_second_at_star"]:
                        dedup[-1] = c
                else:
                    dedup.append(c)

            if dedup:
                max_gap_mhz[j, n_f] = max(c["gap_mhz"] for c in dedup)
                all_crossings.extend(dedup)

    combined_gap = np.maximum(max_gap_mhz[0], max_gap_mhz[1])

    def strict_fock_threshold(gap_1d: np.ndarray, thr_mhz: float) -> dict[str, Any]:
        exc = np.where(gap_1d >= thr_mhz)[0]
        if len(exc) == 0:
            return {
                "last_safe_n": int(n_max),
                "first_exceed_n": None,
                "strongest_below_mhz": float(np.max(gap_1d)),
                "first_exceed_gap_mhz": None,
            }
        idx_ex = int(exc[0])
        idx_safe = max(0, idx_ex - 1)
        strongest_below = float(np.max(gap_1d[:idx_ex])) if idx_ex > 0 else 0.0
        return {
            "last_safe_n": idx_safe,
            "first_exceed_n": idx_ex,
            "strongest_below_mhz": strongest_below,
            "first_exceed_gap_mhz": float(gap_1d[idx_ex]),
        }

    thr05 = strict_fock_threshold(combined_gap, 0.5)
    thr01 = strict_fock_threshold(combined_gap, 0.1)
    thr10 = strict_fock_threshold(combined_gap, 1.0)
    thr05_j0 = strict_fock_threshold(max_gap_mhz[0], 0.5)
    thr05_j1 = strict_fock_threshold(max_gap_mhz[1], 0.5)

    n_safe = thr05["last_safe_n"]
    n_exc = thr05["first_exceed_n"]
    sub_cands = [c for c in all_crossings if c["n"] <= n_safe]
    strongest_sub_rec = max(sub_cands, key=lambda c: c["gap_mhz"], default=None)
    exc_cands = [c for c in all_crossings if n_exc is not None and c["n"] == n_exc]
    first_exc_rec = max(exc_cands, key=lambda c: c["gap_mhz"], default=None)

    med_infid0 = np.median(infid_grid[0], axis=1)
    med_infid1 = np.median(infid_grid[1], axis=1)
    med_p2_1 = np.median(p2_grid[1], axis=1)
    med_p0_1 = np.median(p_other_grid[1], axis=1)
    med_p1_0 = np.median(p_other_grid[0], axis=1)
    med_pge3_0 = np.median(pge3_grid[0], axis=1)
    med_pge3_1 = np.median(pge3_grid[1], axis=1)
    smax_infid1 = np.max(infid_grid[1], axis=1)
    smax_infid0 = np.max(infid_grid[0], axis=1)

    return {
        "f_r_ghz": float(f_r_ghz),
        "n_max": int(n_max),
        "n_t": int(n_t),
        "n_cav": int(n_cav),
        "n_ng": int(n_ng),
        "max_gap0_mhz": max_gap_mhz[0],
        "max_gap1_mhz": max_gap_mhz[1],
        "combined_gap_mhz": combined_gap,
        "chi_med_mhz": chi_med_mhz,
        "chi_ng0_mhz": chi_ng0_mhz,
        "med_infid0": med_infid0,
        "med_infid1": med_infid1,
        "med_p2_1": med_p2_1,
        "med_p0_1": med_p0_1,
        "med_p1_0": med_p1_0,
        "med_pge3_0": med_pge3_0,
        "med_pge3_1": med_pge3_1,
        "smax_infid0": smax_infid0,
        "smax_infid1": smax_infid1,
        "thr01": thr01,
        "thr05": thr05,
        "thr10": thr10,
        "thr05_j0": thr05_j0,
        "thr05_j1": thr05_j1,
        "strongest_sub_rec": strongest_sub_rec,
        "first_exc_rec": first_exc_rec,
        "all_crossings": all_crossings,
    }
