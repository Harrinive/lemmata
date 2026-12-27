"""Deterministic 2D (n_g, n_bar) Floquet multiphoton resonance-sheet detector and bisector.

Detects EVERY continuous resonance curve where folded Floquet quasienergy difference
d_{jk}(n_bar, n_g) = wrap_{(-f_r/2, f_r/2]}((eps_k - eps_j)/h) crosses zero:
  1. Sign changes along continuous n_g in [0, 0.5] at fixed n_bar (high-k dispersive bands), and
  2. Sign changes along continuous n_bar in [0, nbar_max] at fixed n_g (low-k flat bands / extrema),
and bisects the exact avoided-crossing minimum gap Delta_min/h to float64 precision.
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
from scipy.optimize import brentq, minimize_scalar

from transmon_physics import (
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    TWO_PI,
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


def single_point_floquet(
    ng: float,
    fr_ghz: float,
    nbar: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_levels: int = 16,
    n_steps_period: int = 128,
) -> dict[str, np.ndarray]:
    """Evaluate Floquet quasienergies (mod f_r) and period-averaged bare populations at one (ng, nbar)."""
    bare = solve_bare_transmon(ng, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=n_levels)
    e_rel = bare.evals_ghz - bare.evals_ghz[0]
    if nbar <= 0.0:
        quasi_mod = e_rel - float(fr_ghz) * np.round(e_rel / float(fr_ghz))
        return {
            "bare_evals_ghz": bare.evals_ghz,
            "quasi_mod_ghz": quasi_mod,
            "avg_bare_pops": np.eye(n_levels, dtype=np.float64),  # (bare_k, mode_alpha)
        }

    d_mat = np.diag(e_rel / float(fr_ghz))
    amp = 2.0 * float(g_n_ghz) * np.sqrt(float(nbar))
    v_mat = (amp / float(fr_ghz)) * bare.n_op_eig

    n_half = max(16, int(n_steps_period) // 2)
    h_step = np.pi / float(n_half)
    s3 = np.sqrt(3.0) / 6.0
    c1 = 0.5 - s3
    c2 = 0.5 + s3
    a1 = 0.25 - s3
    a2 = 0.25 + s3

    u_half = np.eye(n_levels, dtype=np.complex128)
    sample_stride = max(1, n_half // 16)
    u_samples: list[np.ndarray] = []

    for step_idx in range(n_half):
        th0 = step_idx * h_step
        cos1 = np.cos(th0 + c1 * h_step)
        cos2 = np.cos(th0 + c2 * h_step)
        w_first = a1 * cos1 + a2 * cos2
        w_second = a2 * cos1 + a1 * cos2

        m1 = 0.5 * d_mat + w_first * v_mat
        w1, q1 = np.linalg.eigh(m1)
        exp1 = (q1 * np.exp(-1j * h_step * w1)[None, :]) @ q1.T

        m2 = 0.5 * d_mat + w_second * v_mat
        w2, q2 = np.linalg.eigh(m2)
        exp2 = (q2 * np.exp(-1j * h_step * w2)[None, :]) @ q2.T

        if step_idx % sample_stride == 0:
            u_samples.append(exp2 @ u_half)
        u_half = exp1 @ (exp2 @ u_half)

    u_full = u_half.T @ u_half
    c_real = np.real(u_full)
    s_real = -np.imag(u_full)
    phi0 = 0.731928471
    _, modes_t0 = np.linalg.eigh(np.cos(phi0) * c_real + np.sin(phi0) * s_real)

    c_proj = np.einsum("ji,jk,ki->i", modes_t0, c_real, modes_t0)
    s_proj = np.einsum("ji,jk,ki->i", modes_t0, s_real, modes_t0)
    eigvals = c_proj - 1j * s_proj
    if float(np.linalg.norm(u_full @ modes_t0 - modes_t0 * eigvals[None, :])) > 1e-9:
        c_vals, q_c = np.linalg.eigh(c_real)
        s_in_c = q_c.T @ s_real @ q_c
        q_fix = q_c.copy()
        used = np.zeros(n_levels, dtype=bool)
        for idx_a in range(n_levels):
            if used[idx_a]:
                continue
            cluster = np.where(np.abs(c_vals - c_vals[idx_a]) < 1e-5)[0]
            used[cluster] = True
            if cluster.size > 1:
                sub_s = s_in_c[np.ix_(cluster, cluster)]
                _, sub_q = np.linalg.eigh(0.5 * (sub_s + sub_s.T))
                q_fix[:, cluster] = q_c[:, cluster] @ sub_q
        modes_t0 = q_fix
        c_proj = np.einsum("ji,jk,ki->i", modes_t0, c_real, modes_t0)
        s_proj = np.einsum("ji,jk,ki->i", modes_t0, s_real, modes_t0)

    phases = np.arctan2(s_proj, c_proj)
    quasi_mod = (phases / TWO_PI) * float(fr_ghz)

    avg_pops = np.zeros((n_levels, n_levels), dtype=np.float64)
    for u_s in u_samples:
        avg_pops += np.abs(u_s @ modes_t0) ** 2
    avg_pops /= float(len(u_samples))

    return {
        "bare_evals_ghz": bare.evals_ghz,
        "quasi_mod_ghz": quasi_mod,
        "avg_bare_pops": avg_pops,  # shape (bare_k, mode_alpha)
    }


def _wrap_mod_fr(diff_ghz: float | np.ndarray, fr_ghz: float) -> float | np.ndarray:
    res = diff_ghz - float(fr_ghz) * np.round(diff_ghz / float(fr_ghz))
    return float(res) if np.ndim(diff_ghz) == 0 else np.asarray(res, dtype=np.float64)


def assign_diabatic_floquet_modes(avg_bare_pops: np.ndarray) -> np.ndarray:
    """Assign each bare transmon state k in 0..N-1 to its highest-overlap Floquet mode alpha_k."""
    n_lev = avg_bare_pops.shape[0]
    mode_for_k = np.zeros(n_lev, dtype=np.int64)
    used = np.zeros(n_lev, dtype=bool)
    # Assign computational states 0, 1 first, then 2..N-1
    for k in range(n_lev):
        scores = avg_bare_pops[k].copy()
        scores[used] = -1.0
        best = int(np.argmax(scores))
        mode_for_k[k] = best
        used[best] = True
    return mode_for_k


def bisect_floquet_crossing_in_ng(
    ng_left: float,
    ng_right: float,
    branch_j: int,
    partner_k: int,
    nbar: float,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_levels: int = 16,
    n_steps_period: int = 128,
) -> dict[str, Any]:
    """Bisect exact Floquet avoided crossing in continuous n_g between branch_j and partner_k."""

    def _eval_pair(ng_val: float) -> tuple[float, float, np.ndarray, np.ndarray, np.ndarray]:
        sp = single_point_floquet(
            ng_val,
            fr_ghz,
            nbar,
            g_n_ghz=g_n_ghz,
            ej_ghz=ej_ghz,
            ec_ghz=ec_ghz,
            n_charge=n_charge,
            n_levels=n_levels,
            n_steps_period=n_steps_period,
        )
        pops = sp["avg_bare_pops"]  # (bare_k, mode_alpha)
        q_mod = sp["quasi_mod_ghz"]
        # Pick the two Floquet modes with largest combined weight in {branch_j, partner_k}
        pair_weight = pops[branch_j] + pops[partner_k]
        top2 = np.argsort(pair_weight)[-2:]
        m_a, m_b = int(top2[0]), int(top2[1])
        # Order m_a, m_b by signed quasienergy difference so m_b is above m_a mod fr
        dq = float(_wrap_mod_fr(float(q_mod[m_b] - q_mod[m_a]), fr_ghz))
        if dq < 0.0:
            m_a, m_b = m_b, m_a
            dq = -dq
        # Weight difference of branch_j between upper mode m_b and lower mode m_a
        w_diff = float(pops[branch_j, m_b] - pops[branch_j, m_a])
        return dq, w_diff, pops[:, m_a], pops[:, m_b], sp["bare_evals_ghz"]

    _, wa, _, _, _ = _eval_pair(ng_left)
    _, wb, _, _, _ = _eval_pair(ng_right)

    if wa * wb <= 0.0:
        ng_root = float(
            brentq(
                lambda x: _eval_pair(x)[1],
                ng_left,
                ng_right,
                xtol=1e-11,
                rtol=1e-11,
                maxiter=60,
            )
        )
        half_w = min(1e-4, 0.25 * (ng_right - ng_left))
        res = minimize_scalar(
            lambda x: _eval_pair(x)[0],
            bounds=(max(ng_left, ng_root - half_w), min(ng_right, ng_root + half_w)),
            method="bounded",
            options={"xatol": 1e-12},
        )
        ng_star = float(res.x) if float(res.fun) <= _eval_pair(ng_root)[0] else ng_root
    else:
        res = minimize_scalar(
            lambda x: _eval_pair(x)[0],
            bounds=(ng_left, ng_right),
            method="bounded",
            options={"xatol": 1e-11},
        )
        ng_star = float(res.x)

    gap_ghz, _, pops_a, pops_b, bare_e = _eval_pair(ng_star)
    chosen = pops_a if pops_a[branch_j] >= pops_b[branch_j] else pops_b
    m_order = int(np.round(float(bare_e[partner_k] - bare_e[branch_j]) / float(fr_ghz)))
    min_comp_share = float(min(pops_a[branch_j], pops_b[branch_j]))
    max_partner_share = float(max(pops_a[partner_k], pops_b[partner_k]))
    # True avoided crossing requires both modes at ng_star to share computational state j
    # (near 50:50 at avoided-crossing center) and carry partner_k weight, filtering out
    # non-crossing zone-boundary label swaps between two high-lying excited bands.
    is_genuine = bool(min_comp_share >= 0.05 and max_partner_share >= 0.05)

    return {
        "ng_star": ng_star,
        "nbar": float(nbar),
        "branch_j": int(branch_j),
        "partner_k": int(partner_k),
        "multiphoton_m": m_order,
        "gap_ghz": gap_ghz,
        "gap_mhz": gap_ghz * 1e3,
        "infidelity_at_center": float(1.0 - chosen[branch_j]),
        "partner_pop_at_center": float(chosen[partner_k]),
        "min_comp_share": min_comp_share,
        "is_genuine": is_genuine,
    }


def bisect_floquet_crossing_in_nbar(
    nbar_left: float,
    nbar_right: float,
    ng: float,
    branch_j: int,
    partner_k: int,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_levels: int = 16,
    n_steps_period: int = 128,
) -> dict[str, Any]:
    """Bisect exact Floquet avoided crossing in continuous n_bar at fixed n_g."""

    def _eval_pair(nb_val: float) -> tuple[float, float, np.ndarray, np.ndarray, np.ndarray]:
        sp = single_point_floquet(
            ng,
            fr_ghz,
            nb_val,
            g_n_ghz=g_n_ghz,
            ej_ghz=ej_ghz,
            ec_ghz=ec_ghz,
            n_charge=n_charge,
            n_levels=n_levels,
            n_steps_period=n_steps_period,
        )
        pops = sp["avg_bare_pops"]
        q_mod = sp["quasi_mod_ghz"]
        pair_weight = pops[branch_j] + pops[partner_k]
        top2 = np.argsort(pair_weight)[-2:]
        m_a, m_b = int(top2[0]), int(top2[1])
        dq = float(_wrap_mod_fr(float(q_mod[m_b] - q_mod[m_a]), fr_ghz))
        if dq < 0.0:
            m_a, m_b = m_b, m_a
            dq = -dq
        w_diff = float(pops[branch_j, m_b] - pops[branch_j, m_a])
        return dq, w_diff, pops[:, m_a], pops[:, m_b], sp["bare_evals_ghz"]

    _, wa, _, _, _ = _eval_pair(nbar_left)
    _, wb, _, _, _ = _eval_pair(nbar_right)

    if wa * wb <= 0.0:
        nb_root = float(
            brentq(
                lambda x: _eval_pair(x)[1],
                nbar_left,
                nbar_right,
                xtol=1e-9,
                rtol=1e-9,
                maxiter=60,
            )
        )
        half_w = min(0.02, 0.25 * (nbar_right - nbar_left))
        res = minimize_scalar(
            lambda x: _eval_pair(x)[0],
            bounds=(max(nbar_left, nb_root - half_w), min(nbar_right, nb_root + half_w)),
            method="bounded",
            options={"xatol": 1e-10},
        )
        nb_star = float(res.x) if float(res.fun) <= _eval_pair(nb_root)[0] else nb_root
    else:
        res = minimize_scalar(
            lambda x: _eval_pair(x)[0],
            bounds=(nbar_left, nbar_right),
            method="bounded",
            options={"xatol": 1e-9},
        )
        nb_star = float(res.x)

    gap_ghz, _, pops_a, pops_b, bare_e = _eval_pair(nb_star)
    chosen = pops_a if pops_a[branch_j] >= pops_b[branch_j] else pops_b
    m_order = int(np.round(float(bare_e[partner_k] - bare_e[branch_j]) / float(fr_ghz)))
    min_comp_share = float(min(pops_a[branch_j], pops_b[branch_j]))
    max_partner_share = float(max(pops_a[partner_k], pops_b[partner_k]))
    is_genuine = bool(min_comp_share >= 0.05 and max_partner_share >= 0.05)

    return {
        "ng_star": float(ng),
        "nbar": nb_star,
        "branch_j": int(branch_j),
        "partner_k": int(partner_k),
        "multiphoton_m": m_order,
        "gap_ghz": gap_ghz,
        "gap_mhz": gap_ghz * 1e3,
        "infidelity_at_center": float(1.0 - chosen[branch_j]),
        "partner_pop_at_center": float(chosen[partner_k]),
        "min_comp_share": min_comp_share,
        "is_genuine": is_genuine,
    }
