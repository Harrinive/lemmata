"""Block-tridiagonal banded exact quantized transmon-resonator solver and crossing bisector.

Combines BLAS-3 MRRR eigenvector diagonalization (scipy.linalg.eigh driver='evr') with
O(kd * N) banded eigenvalue-only gap minimization (scipy.linalg.eigvals_banded),
mathematically identical to full dense diagonalization to float64 machine precision (< 1e-13 GHz).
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

from typing import Any

import numpy as np
from scipy.linalg import eigh, eigvals_banded
from scipy.optimize import brentq, minimize_scalar

from transmon_physics import (
    BareTransmonResult,
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    perturbative_chi_ghz,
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


def build_banded_quantized_ab(
    ng: float,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 100,
) -> tuple[np.ndarray, BareTransmonResult]:
    """Build lower-banded array ab of shape (2*n_t, n_t*n_phot) for H_quant(n_g)/h in GHz."""
    bare = solve_bare_transmon(ng, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=n_t)
    dim = n_t * n_phot
    kd = 2 * n_t - 1
    ab = np.zeros((kd + 1, dim), dtype=np.float64)

    phot_ns = np.arange(n_phot, dtype=np.float64)
    diag_2d = float(fr_ghz) * phot_ns[:, None] + bare.evals_ghz[None, :]
    ab[0, :] = diag_2d.ravel()

    sqrt_np1 = float(g_n_ghz) * np.sqrt(np.arange(1, n_phot, dtype=np.float64))
    k_grid, kp_grid = np.meshgrid(np.arange(n_t), np.arange(n_t), indexing="ij")
    offsets_2d = n_t + kp_grid - k_grid
    v_trans = bare.n_op_eig.T
    all_cols = np.arange((n_phot - 1) * n_t, dtype=np.int64)[:, None]
    all_offsets = np.tile(offsets_2d, (n_phot - 1, 1))
    all_vals = (sqrt_np1[:, None, None] * v_trans[None, :, :]).reshape((n_phot - 1) * n_t, n_t)
    ab[all_offsets, all_cols] = all_vals

    return ab, bare


def build_dense_quantized_fast(
    ng: float,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 70,
) -> tuple[np.ndarray, BareTransmonResult]:
    """Fast vectorized dense H_quant(n_g)/h in basis index = n * n_t + k."""
    bare = solve_bare_transmon(ng, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=n_t)
    dim = n_t * n_phot
    h_mat = np.zeros((dim, dim), dtype=np.float64)
    phot_ns = np.arange(n_phot, dtype=np.float64)
    diag_2d = float(fr_ghz) * phot_ns[:, None] + bare.evals_ghz[None, :]
    np.fill_diagonal(h_mat, diag_2d.ravel())

    h_4d = h_mat.reshape(n_phot, n_t, n_phot, n_t)
    idx_n = np.arange(n_phot - 1, dtype=np.int64)
    couplings = (float(g_n_ghz) * np.sqrt(np.arange(1, n_phot, dtype=np.float64)))[:, None, None] * bare.n_op_eig[None, :, :]
    h_4d[idx_n, :, idx_n + 1, :] = couplings
    h_4d[idx_n + 1, :, idx_n, :] = couplings
    return h_mat, bare


def compute_diabatic_rank_for_state(
    evals_sub: np.ndarray,
    evecs_3d_sub: np.ndarray,
    bare: BareTransmonResult,
    branch_j: int,
    target_n: int,
    fr_ghz: float,
    g_n_ghz: float,
    rank_offset: int = 0,
    energy_half_window_ghz: float = 0.42,
) -> int:
    """Identify exact energy-sorted rank of computational state (branch_j, target_n).

    Uses perturbative AC-Stark reference energy E_ref = E_j^bare(n_g) + n * (f_r + df_r^(j))
    with half-window 0.42 GHz (< |Delta_01|, |Delta_12|, f_r across dispersive bands) so adjacent
    Fock states |bar(j, n+-1)> or |bar(1-j, n+-1)> cannot steal the rank when |bar(j, n)> splits
    50:50 at a narrow avoided crossing.
    """
    _, _, shifts_ghz = perturbative_chi_ghz(fr_ghz, bare, g_n_ghz, include_counter_rotating=True)
    e_ref = float(bare.evals_ghz[branch_j] + float(target_n) * (float(fr_ghz) + float(shifts_ghz[branch_j])))

    n_phot = evecs_3d_sub.shape[0]
    scores = evecs_3d_sub[target_n, branch_j, :] ** 2
    if target_n > 0:
        scores = scores + 0.04 * (evecs_3d_sub[target_n - 1, branch_j, :] ** 2)
    if target_n + 1 < n_phot:
        scores = scores + 0.04 * (evecs_3d_sub[target_n + 1, branch_j, :] ** 2)

    in_win = np.abs(evals_sub - e_ref) <= energy_half_window_ghz
    if np.any(in_win):
        masked = np.where(in_win, scores, -1.0)
        best_local = int(np.argmax(masked))
        if float(scores[best_local]) >= 0.02:
            return int(rank_offset + best_local)
    return int(rank_offset + int(np.argmax(scores)))


def solve_quantized_banded_at_ng(
    ng: float,
    fr_ghz: float,
    n_scan: int,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 70,
) -> dict[str, Any]:
    """Fast BLAS-3 MRRR (driver='evr') exact diagonalization and photon-ladder branch tracking."""
    if n_scan + 2 >= n_phot:
        raise ValueError(f"n_scan={n_scan} too close to n_phot={n_phot}; increase Fock cutoff buffer.")

    h_mat, bare = build_dense_quantized_fast(
        ng=ng,
        fr_ghz=fr_ghz,
        g_n_ghz=g_n_ghz,
        ej_ghz=ej_ghz,
        ec_ghz=ec_ghz,
        n_charge=n_charge,
        n_t=n_t,
        n_phot=n_phot,
    )
    evals, evecs = eigh(h_mat, driver="evr", check_finite=False)
    dim = n_t * n_phot
    evecs_3d = evecs.reshape(n_phot, n_t, dim)

    n_track = n_scan + 1
    n_branches = min(4, n_t)
    ladder_idx = np.zeros((n_branches, n_track + 1), dtype=np.int64)
    ladder_step_ov = np.ones((n_branches, n_track + 1), dtype=np.float64)

    used_n0: set[int] = set()
    for j in range(n_branches):
        ov0 = evecs_3d[0, j, :].copy() ** 2
        for u in used_n0:
            ov0[u] = -1.0
        best = int(np.argmax(ov0))
        ladder_idx[j, 0] = best
        used_n0.add(best)
        ladder_step_ov[j, 0] = float(evecs_3d[0, j, best] ** 2)

    sqrt_fock = np.sqrt(np.arange(1, n_phot, dtype=np.float64))
    for n in range(n_track):
        used_step: set[int] = set()
        for j in range(n_branches):
            prev_vec = evecs_3d[:, :, ladder_idx[j, n]]
            adag_psi = np.zeros((n_phot, n_t), dtype=np.float64)
            adag_psi[1:, :] = prev_vec[:-1, :] * sqrt_fock[:, None]
            norm2 = float(np.sum(adag_psi * adag_psi))
            ov_next = (adag_psi.ravel() @ evecs) ** 2 / max(norm2, 1e-30)
            for u in used_step:
                ov_next[u] = -1.0
            best_next = int(np.argmax(ov_next))
            ladder_idx[j, n + 1] = best_next
            used_step.add(best_next)
            ladder_step_ov[j, n + 1] = float(ov_next[best_next])

    _, _, shifts_ghz = perturbative_chi_ghz(fr_ghz, bare, g_n_ghz, include_counter_rotating=True)
    direct_rank = np.zeros((2, n_track + 1), dtype=np.int64)
    for j in (0, 1):
        f_eff_j = float(fr_ghz) + float(shifts_ghz[j])
        e_base_j = float(bare.evals_ghz[j])
        for n in range(n_track + 1):
            e_ref = e_base_j + float(n) * f_eff_j
            scores = evecs_3d[n, j, :] ** 2
            if n > 0:
                scores = scores + 0.04 * (evecs_3d[n - 1, j, :] ** 2)
            if n + 1 < n_phot:
                scores = scores + 0.04 * (evecs_3d[n + 1, j, :] ** 2)
            in_win = np.abs(evals - e_ref) <= 0.42
            if np.any(in_win):
                masked = np.where(in_win, scores, -1.0)
                best_l = int(np.argmax(masked))
                if float(scores[best_l]) >= 0.02:
                    direct_rank[j, n] = best_l
                    continue
            direct_rank[j, n] = int(np.argmax(scores))

    dressed_energies = np.zeros((2, n_track + 1), dtype=np.float64)
    bare_pops = np.zeros((2, n_track + 1, n_t), dtype=np.float64)
    mean_phot = np.zeros((2, n_track + 1), dtype=np.float64)
    nearest_gap_ghz = np.zeros((2, n_track + 1), dtype=np.float64)
    fock_nums = np.arange(n_phot, dtype=np.float64)

    for j in (0, 1):
        for n in range(n_track + 1):
            alpha = int(ladder_idx[j, n])
            dressed_energies[j, n] = float(evals[alpha])
            vec_2d = evecs_3d[:, :, alpha]
            prob_2d = vec_2d * vec_2d
            bare_pops[j, n, :] = np.sum(prob_2d, axis=0)
            mean_phot[j, n] = float(np.sum(np.sum(prob_2d, axis=1) * fock_nums))
            g_left = float(evals[alpha] - evals[alpha - 1]) if alpha > 0 else np.inf
            g_right = float(evals[alpha + 1] - evals[alpha]) if alpha + 1 < evals.size else np.inf
            nearest_gap_ghz[j, n] = min(g_left, g_right)

    fr_dressed = dressed_energies[:, 1:] - dressed_energies[:, :-1]
    lamb0_ghz = float(fr_dressed[0, 0] - float(fr_ghz))
    chi1_n_ghz = fr_dressed[1, :] - fr_dressed[0, :]

    vec_00 = evecs_3d[:, :, ladder_idx[0, 0]]
    vec_10 = evecs_3d[:, :, ladder_idx[1, 0]]
    a_vec_10 = np.zeros((n_phot, n_t), dtype=np.float64)
    a_vec_10[:-1, :] = vec_10[1:, :] * sqrt_fock[:, None]
    purcell_factor_dressed = float(np.sum(vec_00 * a_vec_10) ** 2)

    return {
        "ng": float(ng),
        "bare_evals_ghz": bare.evals_ghz,
        "evals_all_ghz": evals,
        "ladder_idx": ladder_idx[:2, :],
        "direct_rank": direct_rank,
        "ladder_step_ov": ladder_step_ov[:2, :],
        "dressed_energies_ghz": dressed_energies,
        "fr_dressed_ghz": fr_dressed,
        "lamb0_ghz": lamb0_ghz,
        "chi1_n_ghz": chi1_n_ghz,
        "bare_pops": bare_pops,
        "mean_phot": mean_phot,
        "nearest_gap_ghz": nearest_gap_ghz,
        "purcell_factor_dressed": purcell_factor_dressed,
    }


def bisect_banded_crossing_in_ng(
    ng_left: float,
    ng_right: float,
    rank_low: int,
    rank_high: int,
    branch_j: int,
    target_n: int,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 70,
) -> dict[str, float]:
    """Fast eigenvalue-banded gap bisection + BLAS-3 MRRR eigenvector verification at ng_star."""
    assert rank_high == rank_low + 1
    n_lo_w = max(0, target_n - 2)
    n_hi_w = min(n_phot, target_n + 3)

    def _pair_solve(ng_val: float) -> tuple[np.ndarray, np.ndarray]:
        h_mat, _ = build_dense_quantized_fast(
            ng=ng_val,
            fr_ghz=fr_ghz,
            g_n_ghz=g_n_ghz,
            ej_ghz=ej_ghz,
            ec_ghz=ec_ghz,
            n_charge=n_charge,
            n_t=n_t,
            n_phot=n_phot,
        )
        w, v = eigh(
            h_mat,
            subset_by_index=[rank_low, rank_high],
            driver="evr",
            check_finite=False,
        )
        return w, v.reshape(n_phot, n_t, 2)

    def _gap_only(ng_val: float) -> float:
        ab, _ = build_banded_quantized_ab(
            ng=ng_val,
            fr_ghz=fr_ghz,
            g_n_ghz=g_n_ghz,
            ej_ghz=ej_ghz,
            ec_ghz=ec_ghz,
            n_charge=n_charge,
            n_t=n_t,
            n_phot=n_phot,
        )
        w = eigvals_banded(
            ab,
            lower=True,
            select="i",
            select_range=(rank_low, rank_high),
            check_finite=False,
        )
        return float(w[1] - w[0])

    def _weight_diff(ng_val: float) -> float:
        _, v3 = _pair_solve(ng_val)
        p_low = float(np.sum(v3[n_lo_w:n_hi_w, branch_j, 0] ** 2))
        p_high = float(np.sum(v3[n_lo_w:n_hi_w, branch_j, 1] ** 2))
        return p_high - p_low

    g_left = _gap_only(ng_left)
    g_right = _gap_only(ng_right)
    ng_probe = (ng_left * g_right + ng_right * g_left) / max(g_left + g_right, 1e-30)
    ng_probe = min(max(ng_probe, ng_left + 1e-11), ng_right - 1e-11)
    g_probe = _gap_only(ng_probe)

    for _ in range(4):
        if g_probe < 5.0e-6:
            break
        eps_fd = 1.0e-7
        ng_eps = ng_probe + eps_fd if (ng_probe + eps_fd <= ng_right) else (ng_probe - eps_fd)
        slope_fd = (_gap_only(ng_eps) - g_probe) / (ng_eps - ng_probe)
        if abs(slope_fd) < 1e-6:
            break
        ng_next = ng_probe - g_probe / slope_fd
        if not (ng_left < ng_next < ng_right):
            break
        g_next = _gap_only(ng_next)
        if g_next < g_probe:
            ng_probe, g_probe = ng_next, g_next
        else:
            break

    def _finalize_crossing(ng_star: float, swapped_sign: bool) -> dict[str, float]:
        w_star, v3_star = _pair_solve(ng_star)
        gap_ghz = float(w_star[1] - w_star[0])
        pops_0 = np.sum(v3_star[:, :, 0] ** 2, axis=0)
        pops_1 = np.sum(v3_star[:, :, 1] ** 2, axis=0)
        comp_fock_0 = float(np.sum(v3_star[n_lo_w:n_hi_w, branch_j, 0] ** 2))
        comp_fock_1 = float(np.sum(v3_star[n_lo_w:n_hi_w, branch_j, 1] ** 2))
        chosen_pops = pops_0 if comp_fock_0 >= comp_fock_1 else pops_1

        partner_scores = pops_0 + pops_1
        partner_scores[branch_j] = -1.0
        partner_k = int(np.argmax(partner_scores))

        focks = np.arange(n_phot, dtype=np.float64)
        partner_fock_dist = v3_star[:, partner_k, 0] ** 2 + v3_star[:, partner_k, 1] ** 2
        n_partner = float(np.sum(partner_fock_dist * focks) / max(float(np.sum(partner_fock_dist)), 1e-30))
        multiphoton_m = int(np.round(float(target_n) - n_partner))

        min_comp_fock = min(comp_fock_0, comp_fock_1)
        min_partner_share = float(min(pops_0[partner_k], pops_1[partner_k]))
        is_interior_min = bool(swapped_sign or (gap_ghz < min(g_left, g_right) - 1e-9))

        return {
            "ng_star": float(ng_star),
            "gap_ghz": gap_ghz,
            "gap_mhz": gap_ghz * 1e3,
            "branch_j": float(branch_j),
            "fock_n": float(target_n),
            "partner_k": float(partner_k),
            "multiphoton_m": float(multiphoton_m),
            "p_j_at_center": float(chosen_pops[branch_j]),
            "min_comp_share": float(min_comp_fock),
            "min_partner_share": min_partner_share,
            "is_interior_min": 1.0 if is_interior_min else 0.0,
            "infidelity_at_center": float(1.0 - chosen_pops[branch_j]),
            "p_partner_at_center": float(chosen_pops[partner_k]),
        }

    if g_probe < 5.0e-6:
        return _finalize_crossing(ng_probe, True)

    # Pure banded eigenvalue-only gap minimization (~0.2 ms/eval): bracket tightly around best probe first
    # Evaluate 9 coarse interior points with _gap_only to localize narrow V-shaped minima before Brent!
    coarse_pts = np.linspace(ng_left, ng_right, 11, dtype=np.float64)[1:-1]
    best_ng = ng_probe
    best_g = g_probe
    for pt in coarse_pts:
        gp = _gap_only(float(pt))
        if gp < best_g:
            best_g = gp
            best_ng = float(pt)

    step_c = 0.22 * (ng_right - ng_left)
    res1 = minimize_scalar(
        _gap_only,
        bounds=(max(ng_left, best_ng - step_c), min(ng_right, best_ng + step_c)),
        method="bounded",
        options={"xatol": 1e-11, "maxiter": 60},
    )
    ng_star = float(res1.x) if float(res1.fun) <= best_g else best_ng

    fa = _weight_diff(ng_left)
    fb = _weight_diff(ng_right)
    swapped = bool(fa * fb <= 0.0)
    cand = _finalize_crossing(ng_star, swapped)

    # Fallback to exact eigenvector root-finding ONLY if branches swapped across [ng_left, ng_right]
    # yet eigenvalue gap minimization landed off the computational crossing (e.g., 3-level kink)
    if swapped and cand["min_comp_share"] < 0.08:
        ng_root = float(brentq(_weight_diff, ng_left, ng_right, xtol=1e-9, rtol=1e-9, maxiter=35))
        hw = min(1e-5, 0.25 * (ng_right - ng_left))
        res2 = minimize_scalar(
            _gap_only,
            bounds=(max(ng_left, ng_root - hw), min(ng_right, ng_root + hw)),
            method="bounded",
            options={"xatol": 1e-11, "maxiter": 30},
        )
        ng_star2 = float(res2.x) if float(res2.fun) <= _gap_only(ng_root) else ng_root
        cand = _finalize_crossing(ng_star2, True)

    return cand
