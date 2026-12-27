"""Stage 2: Semiclassical Floquet breakdown mechanism — Full cosine transmon vs.
driven Duffing oscillator and deterministic continuous resonance sheets in (n_g, n_bar).

All cross-n_g mode overlaps and subspace projections are performed strictly in the
fixed, n_g-independent charge basis |m> (via V_bare(n_g) @ m_bare) to eliminate
bare-eigenbasis rotation artifacts near high-lying free-rotor doublets.

Saves float64 HDF5 to runs/stage2_floquet_mechanism.h5 and generates two single-panel
figures:
  - runs/fig_c03_cosine_vs_duffing_floquet.png
  - runs/fig_c04_ng_resonance_sheets_7ghz.png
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
from scipy import integrate, linalg, optimize

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transmon_core import (
    TWO_PI,
    coupling_charge_coeff,
    floquet_propagators_batch,
    match_floquet_step,
    solve_bare_transmon,
    solve_duffing_bare,
    track_floquet_sweep,
    wrap_quasienergy_diff,
)

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
H5_PATH = RUNS / "stage2_floquet_mechanism.h5"


def floquet_ode_reference(
    evals_ghz: np.ndarray,
    op_mat: np.ndarray,
    omega_r_ghz: float,
    eps_ghz: float,
) -> np.ndarray:
    """Independent DOP853 ODE integration of U(T, 0) for verifying Suzuki-4 propagator."""
    n_t = evals_ghz.size
    e_rel = evals_ghz - evals_ghz[0]
    period_ns = 1.0 / omega_r_ghz

    def rhs(t: float, y_flat: np.ndarray) -> np.ndarray:
        u = y_flat.reshape(n_t, n_t)
        c = np.cos(TWO_PI * omega_r_ghz * t)
        du = -1j * TWO_PI * (e_rel[:, None] * u + (eps_ghz * c) * (op_mat @ u))
        return du.ravel()

    y0 = np.eye(n_t, dtype=np.complex128).ravel()
    sol = integrate.solve_ivp(
        rhs,
        (0.0, period_ns),
        y0,
        method="DOP853",
        rtol=1e-11,
        atol=1e-13,
    )
    if not sol.success:
        raise RuntimeError(f"ODE reference failed: {sol.message}")
    return sol.y[:, -1].reshape(n_t, n_t)


def eval_floquet_charge_basis(
    ng: float,
    nbar: float,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_t: int,
    n_charge: int,
    n_steps: int,
    compute_avg: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """Evaluate single-point Floquet quasienergies and modes in the FIXED charge basis |m>."""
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
        compute_avg=compute_avg,
    )
    m_chg = v_bare @ res["modes"][0]
    return res["quasienergies"][0], m_chg, res.get("avg_pop", [None])[0]


def _bisect_bracket_worker(task: tuple) -> dict | None:
    """Screen and exactly bisect one bracketed crossing using fixed charge-basis projection."""
    (
        axis,
        alpha,
        x_lo,
        x_hi,
        fixed_val,
        d_lo,
        d_hi,
        omega_r_ghz,
        g_ch_ghz,
        mode_a_chg,
        mode_b_chg,
        j_partner,
        n_t_partner,
        n_t,
        n_charge,
        n_steps,
        screen_mhz,
    ) = task

    basis_2 = np.column_stack([mode_a_chg, mode_b_chg])  # (2*n_charge+1, 2), fixed charge basis

    def gap_and_proj_at(x_val: float) -> tuple[float, float]:
        if axis == "ng":
            q, m_chg, _ = eval_floquet_charge_basis(
                x_val, fixed_val, omega_r_ghz, g_ch_ghz, n_t, n_charge, n_steps, compute_avg=False
            )
        else:
            q, m_chg, _ = eval_floquet_charge_basis(
                fixed_val, x_val, omega_r_ghz, g_ch_ghz, n_t, n_charge, n_steps, compute_avg=False
            )
        proj = np.sum(np.abs(basis_2.conj().T @ m_chg) ** 2, axis=0)
        idx2 = np.argsort(proj)[-2:]
        gap_ghz = abs(float(wrap_quasienergy_diff(q[idx2[0]] - q[idx2[1]], omega_r_ghz)))
        proj_sum = float(proj[idx2[0]] + proj[idx2[1]])
        return gap_ghz, proj_sum

    def gap_at(x_val: float) -> float:
        return gap_and_proj_at(x_val)[0]

    # Case 1 (sign change): exact linear interpolation root gives tight upper bound Delta_min <= gap(x_lin)
    if d_lo * d_hi <= 0.0 and abs(d_hi - d_lo) > 1e-14:
        frac = float(np.clip(-d_lo / (d_hi - d_lo), 0.02, 0.98))
    else:
        frac = 0.5
    x_lin = x_lo + frac * (x_hi - x_lo)
    gap_lin_ghz, proj_lin = gap_and_proj_at(x_lin)
    gap_lin_mhz = gap_lin_ghz * 1e3

    # Exact inequality: Delta_min <= gap(x_lin). Zero false negatives.
    if gap_lin_mhz < screen_mhz and proj_lin > 1.7:
        return {
            "alpha": int(alpha),
            "nbar": float(fixed_val if axis == "ng" else x_lin),
            "ng_star": float(x_lin if axis == "ng" else fixed_val),
            "gap_mhz": float(gap_lin_mhz),
            "j_partner": int(j_partner),
            "n_t_partner": float(n_t_partner),
            "direction": axis,
            "screened": True,
        }

    tol = 1e-9 if axis == "ng" else 1e-6
    res = optimize.minimize_scalar(
        gap_at,
        bounds=(x_lo, x_hi),
        method="bounded",
        options={"xatol": tol, "maxiter": 45},
    )
    x_star = float(res.x)
    gap_star_ghz, proj_star = gap_and_proj_at(x_star)
    gap_mhz = float(min(gap_star_ghz, gap_lin_ghz) * 1e3)
    # Sanity check: reject non-crossing edge hits where subspace tracking failed or gap didn't dip
    if proj_star < 1.5:
        return None
    edge_tol = 1e-3 * (x_hi - x_lo)
    if d_lo * d_hi > 0.0:
        # Broad adiabatic check (no sign change): require strict interior minimum (or symmetry boundary ng=0/0.5)
        at_sym_edge = axis == "ng" and (
            (x_lo < 1e-9 and x_star < x_lo + edge_tol)
            or (x_hi > 0.5 - 1e-9 and x_star > x_hi - edge_tol)
        )
        if (not at_sym_edge) and (x_star <= x_lo + edge_tol or x_star >= x_hi - edge_tol):
            return None
        if gap_mhz >= 0.999 * min(abs(d_lo), abs(d_hi)) * 1e3 and not at_sym_edge:
            return None

    return {
        "alpha": int(alpha),
        "nbar": float(fixed_val if axis == "ng" else x_star),
        "ng_star": float(x_star if axis == "ng" else fixed_val),
        "gap_mhz": gap_mhz,
        "j_partner": int(j_partner),
        "n_t_partner": float(n_t_partner),
        "direction": axis,
        "screened": False,
    }


def _eval_ng_slice_worker(args: tuple) -> tuple[int, np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict]:
    i_ng, ng, omega_r_ghz, eps_grid, n_t, n_charge, n_steps = args
    ev, v_bare, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=n_charge, n_levels=n_t)
    res = floquet_propagators_batch(
        ev, n_eff, omega_r_ghz, eps_grid, n_steps=n_steps, order=4, return_modes_and_avg=True
    )
    tr = track_floquet_sweep(res["quasienergies"], res["modes"], res["avg_pop"], omega_r_ghz)
    # Transform all Floquet modes into the fixed charge basis: (n_nb, 2*n_charge+1, n_t)
    m_chg = np.matmul(v_bare[None, :, :], res["modes"])
    return i_ng, res["quasienergies"], m_chg, res["avg_pop"], tr


def detect_and_bisect_sheets_at_wr(
    omega_r_ghz: float,
    g_ch_ghz: float,
    nbar_grid: np.ndarray,
    ng_grid: np.ndarray,
    n_t: int = 22,
    n_charge: int = 40,
    n_steps: int = 64,
    screen_mhz: float = 0.05,
    max_workers: int = 8,
) -> dict:
    """Scan (n_g, n_bar) in parallel and deterministically detect + bisect every crossing."""
    n_ng = ng_grid.size
    n_nb = nbar_grid.size
    n_chg_dim = 2 * n_charge + 1
    eps_grid = 2.0 * g_ch_ghz * np.sqrt(np.maximum(nbar_grid, 0.0))

    q_all = np.empty((n_ng, n_nb, n_t), dtype=np.float64)
    m_chg_all = np.empty((n_ng, n_nb, n_chg_dim, n_t), dtype=np.complex128)
    avg_all = np.empty((n_ng, n_nb, n_t, n_t), dtype=np.float64)
    comp_idx = np.empty((n_ng, n_nb, 2), dtype=np.int64)
    comp_nt_avg = np.empty((n_ng, n_nb, 2), dtype=np.float64)
    comp_bare_fid = np.empty((n_ng, n_nb, 2), dtype=np.float64)
    comp_p2 = np.empty((n_ng, n_nb, 2), dtype=np.float64)
    comp_pge3 = np.empty((n_ng, n_nb, 2), dtype=np.float64)

    slice_tasks = [
        (i_ng, float(ng), omega_r_ghz, eps_grid, n_t, n_charge, n_steps)
        for i_ng, ng in enumerate(ng_grid)
    ]
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as ex:
        for i_ng, q_s, mc_s, avg_s, tr in ex.map(_eval_ng_slice_worker, slice_tasks):
            q_all[i_ng] = q_s
            m_chg_all[i_ng] = mc_s
            avg_all[i_ng] = avg_s
            for alpha in (0, 1):
                comp_idx[i_ng, :, alpha] = tr["idx_map"][:, alpha]
                comp_nt_avg[i_ng, :, alpha] = tr["n_t_avg"][:, alpha]
                comp_bare_fid[i_ng, :, alpha] = tr["avg_pop"][:, alpha, alpha]
                comp_p2[i_ng, :, alpha] = tr["avg_pop"][:, 2, alpha]
                comp_pge3[i_ng, :, alpha] = np.sum(tr["avg_pop"][:, 3:, alpha], axis=1)

    j_vec = np.arange(n_t, dtype=np.float64)
    bisect_tasks: list[tuple] = []

    # A. Deterministic ng-direction crossing detection in the FIXED charge basis
    for i_nb in range(1, n_nb):
        nbar_val = float(nbar_grid[i_nb])
        # Precompute fixed-charge-basis matching across all adjacent ng intervals
        perms = []
        ovs = []
        for i_ng in range(n_ng - 1):
            p_step, o_step = match_floquet_step(m_chg_all[i_ng, i_nb], m_chg_all[i_ng + 1, i_nb])
            perms.append(p_step)
            ovs.append(o_step)

        for i_ng in range(n_ng - 1):
            m_lo = m_chg_all[i_ng, i_nb]
            m_hi = m_chg_all[i_ng + 1, i_nb]
            q_lo = q_all[i_ng, i_nb]
            q_hi = q_all[i_ng + 1, i_nb]
            avg_lo = avg_all[i_ng, i_nb]
            avg_hi = avg_all[i_ng + 1, i_nb]
            perm = perms[i_ng]
            ov = ovs[i_ng]

            # Choose reference endpoint farther from degeneracy points {0, 0.5}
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

                    # Case 1: exact diabatic zero crossing (catches ALL narrow/medium gaps)
                    crossed_zero = (d_lo * d_hi <= 0.0) and (abs(d_hi - d_lo) < 0.4 * omega_r_ghz)
                    # Case 2: broad adiabatic avoided crossing (specific pair a<->b hybridization, never spectators)
                    broad_adiab = False
                    if (not crossed_zero) and (min(abs(d_lo), abs(d_hi)) < 0.20):
                        mix_b = max(float(avg_lo[alpha, b_lo]), float(avg_hi[alpha, b_hi]))
                        cross_ov = float(
                            abs(m_lo[:, a_lo].conj() @ m_hi[:, b_hi]) ** 2
                            + abs(m_lo[:, b_lo].conj() @ m_hi[:, a_hi]) ** 2
                        )
                        if mix_b > 0.12 or cross_ov > 0.06:
                            broad_adiab = True

                    if crossed_zero or broad_adiab:
                        ref_avg = avg_hi if use_hi_ref else avg_lo
                        ref_b = b_hi if use_hi_ref else b_lo
                        ref_a = a_hi if use_hi_ref else a_lo
                        ref_m = m_hi if use_hi_ref else m_lo

                        # Dominant bare level of partner (masking alpha if strongly hybridized)
                        pop_b = ref_avg[:, ref_b].copy()
                        if int(np.argmax(pop_b)) == alpha:
                            pop_b[alpha] = -1.0
                        j_p = int(np.argmax(pop_b))
                        nt_p = float(np.dot(ref_avg[:, ref_b], j_vec))

                        bisect_tasks.append(
                            (
                                "ng",
                                alpha,
                                float(ng_grid[i_ng]),
                                float(ng_grid[i_ng + 1]),
                                nbar_val,
                                d_lo,
                                d_hi,
                                omega_r_ghz,
                                g_ch_ghz,
                                ref_m[:, ref_a],
                                ref_m[:, ref_b],
                                j_p,
                                nt_p,
                                n_t,
                                n_charge,
                                n_steps,
                                screen_mhz,
                            )
                        )

    # B. Deterministic nbar-direction brackets along representative ng values (catches flat low-j sheets)
    for i_ng in np.linspace(0, n_ng - 1, 11, dtype=int):
        ng_val = float(ng_grid[i_ng])
        for i_nb in range(n_nb - 1):
            m_lo = m_chg_all[i_ng, i_nb]
            m_hi = m_chg_all[i_ng, i_nb + 1]
            q_lo = q_all[i_ng, i_nb]
            q_hi = q_all[i_ng, i_nb + 1]
            avg_lo = avg_all[i_ng, i_nb]
            perm, _ = match_floquet_step(m_lo, m_hi)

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
                    crossed_zero = (d_lo * d_hi <= 0.0) and (abs(d_hi - d_lo) < 0.4 * omega_r_ghz)
                    if crossed_zero:
                        pop_b = avg_lo[:, b_lo].copy()
                        if int(np.argmax(pop_b)) == alpha:
                            pop_b[alpha] = -1.0
                        j_p = int(np.argmax(pop_b))
                        nt_p = float(np.dot(avg_lo[:, b_lo], j_vec))
                        bisect_tasks.append(
                            (
                                "nbar",
                                alpha,
                                float(nbar_grid[i_nb]),
                                float(nbar_grid[i_nb + 1]),
                                ng_val,
                                d_lo,
                                d_hi,
                                omega_r_ghz,
                                g_ch_ghz,
                                m_lo[:, a_lo],
                                m_lo[:, b_lo],
                                j_p,
                                nt_p,
                                n_t,
                                n_charge,
                                n_steps,
                                screen_mhz,
                            )
                        )

    crossings: list[dict] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as ex:
        for res_c in ex.map(_bisect_bracket_worker, bisect_tasks, chunksize=max(1, len(bisect_tasks) // 32)):
            if res_c is not None:
                crossings.append(res_c)

    # Deduplicate close crossings of same branch & direction
    dedup: list[dict] = []
    for c in crossings:
        dup = False
        for d in dedup:
            if (
                d["alpha"] == c["alpha"]
                and d["direction"] == c["direction"]
                and abs(d["nbar"] - c["nbar"]) < 0.05
                and abs(d["ng_star"] - c["ng_star"]) < 1.5e-3
            ):
                if c["gap_mhz"] < d["gap_mhz"]:
                    d.update(c)
                dup = True
                break
        if not dup:
            dedup.append(c)

    return {
        "comp_nt_avg": comp_nt_avg,
        "comp_bare_fid": comp_bare_fid,
        "comp_p2": comp_p2,
        "comp_pge3": comp_pge3,
        "crossings": dedup,
        "n_brackets_total": len(bisect_tasks),
        "n_refined_exact": sum(1 for c in dedup if not c["screened"]),
    }


def run_simulation() -> dict:
    RUNS.mkdir(parents=True, exist_ok=True)
    g_ch_ghz, n01, omega01_ghz, alpha_ghz = coupling_charge_coeff(EJ_GHZ, EC_GHZ, G01_GHZ, n_charge=40)

    # 1. Floquet engine verification at wr = 7.0 GHz, nbar = 30, ng = 0.25
    wr_ref = 7.0
    nbar_ver = 30.0
    ng_ver = 0.25
    eps_ver = 2.0 * g_ch_ghz * np.sqrt(nbar_ver)

    ev24, _, _, ne24 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=ng_ver, n_charge=45, n_levels=24)
    u_ode = floquet_ode_reference(ev24, ne24, wr_ref, eps_ver)
    q_ode = np.sort(-np.angle(linalg.eigvals(u_ode)) / TWO_PI * wr_ref)

    step_ladder = [48, 64, 96, 128]
    step_u_err = []
    step_q_err = []
    for ns in step_ladder:
        r_s = floquet_propagators_batch(ev24, ne24, wr_ref, np.array([eps_ver]), n_steps=ns, order=4)
        u_s = r_s["U"][0]
        q_s = r_s["quasienergies"][0]
        step_u_err.append(float(np.max(np.abs(u_s - u_ode))))
        dq = np.abs(wrap_quasienergy_diff(q_s - q_ode, wr_ref))
        step_q_err.append(float(np.max(dq)))

    nt_ladder = [18, 22, 26, 32]
    conv_q0 = []
    conv_q1 = []
    conv_infid0 = []
    conv_infid1 = []
    conv_nt1 = []
    unitarity_max = 0.0
    for nt_c in nt_ladder:
        ev_c, _, _, ne_c = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=ng_ver, n_charge=45, n_levels=nt_c)
        r_c = floquet_propagators_batch(ev_c, ne_c, wr_ref, np.array([eps_ver]), n_steps=96, order=4)
        unitarity_max = max(unitarity_max, float(r_c["unitarity_err"]))
        avg_c = r_c["avg_pop"][0]
        i0 = int(np.argmax(avg_c[0]))
        i1 = int(np.argmax(avg_c[1]))
        conv_q0.append(float(r_c["quasienergies"][0, i0]))
        conv_q1.append(float(r_c["quasienergies"][0, i1]))
        conv_infid0.append(float(1.0 - avg_c[0, i0]))
        conv_infid1.append(float(1.0 - avg_c[1, i1]))
        conv_nt1.append(float(np.dot(avg_c[:, i1], np.arange(nt_c, dtype=np.float64))))

    # Charge symmetry check of Floquet spectrum
    q_023, _, _ = eval_floquet_charge_basis(0.23, 30.0, wr_ref, g_ch_ghz, n_t=22, n_charge=40, n_steps=96)
    q_077, _, _ = eval_floquet_charge_basis(0.77, 30.0, wr_ref, g_ch_ghz, n_t=22, n_charge=40, n_steps=96)
    q_m23, _, _ = eval_floquet_charge_basis(-0.23, 30.0, wr_ref, g_ch_ghz, n_t=22, n_charge=40, n_steps=96)
    q_123, _, _ = eval_floquet_charge_basis(1.23, 30.0, wr_ref, g_ch_ghz, n_t=22, n_charge=40, n_steps=96)
    floquet_sym_reflect = float(np.max(np.abs(wrap_quasienergy_diff(q_023 - q_077, wr_ref))))
    floquet_sym_even = float(np.max(np.abs(wrap_quasienergy_diff(q_023 - q_m23, wr_ref))))
    floquet_sym_period = float(np.max(np.abs(wrap_quasienergy_diff(q_023 - q_123, wr_ref))))

    # 2. Head-to-head Cosine vs Duffing sweep at wr = 7.0 GHz (nbar in [0, 80], 401 pts)
    n_t_prod = 24
    n_steps_prod = 96
    nbar_fine_7 = np.linspace(0.0, 80.0, 401, dtype=np.float64)
    eps_fine_7_cos = 2.0 * g_ch_ghz * np.sqrt(nbar_fine_7)
    eps_fine_7_duf = 2.0 * G01_GHZ * np.sqrt(nbar_fine_7)

    ng_samples = np.array([0.0, 0.25, 0.50], dtype=np.float64)
    cos7_nt = np.empty((3, nbar_fine_7.size, 2), dtype=np.float64)
    cos7_infid = np.empty((3, nbar_fine_7.size, 2), dtype=np.float64)
    cos7_p2 = np.empty((3, nbar_fine_7.size, 2), dtype=np.float64)
    cos7_pge3 = np.empty((3, nbar_fine_7.size, 2), dtype=np.float64)
    cos7_qdiff = np.empty((3, nbar_fine_7.size), dtype=np.float64)

    for idx_ng, ng in enumerate(ng_samples):
        ev, _, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=40, n_levels=n_t_prod)
        res = floquet_propagators_batch(
            ev, n_eff, wr_ref, eps_fine_7_cos, n_steps=n_steps_prod, order=4, return_modes_and_avg=True
        )
        tr = track_floquet_sweep(res["quasienergies"], res["modes"], res["avg_pop"], wr_ref)
        for a in (0, 1):
            cos7_nt[idx_ng, :, a] = tr["n_t_avg"][:, a]
            cos7_infid[idx_ng, :, a] = 1.0 - tr["avg_pop"][:, a, a]
            cos7_p2[idx_ng, :, a] = tr["avg_pop"][:, 2, a]
            cos7_pge3[idx_ng, :, a] = np.sum(tr["avg_pop"][:, 3:, a], axis=1)
        cos7_qdiff[idx_ng] = wrap_quasienergy_diff(
            tr["quasienergies"][:, 1] - tr["quasienergies"][:, 0], wr_ref
        )

    duff7_nt = {}
    duff7_infid = {}
    for n_duff in (8, 10):
        e_d, x_d = solve_duffing_bare(omega01_ghz, alpha_ghz, n_levels=n_duff)
        r_d = floquet_propagators_batch(
            e_d, x_d, wr_ref, eps_fine_7_duf, n_steps=n_steps_prod, order=4, return_modes_and_avg=True
        )
        tr_d = track_floquet_sweep(r_d["quasienergies"], r_d["modes"], r_d["avg_pop"], wr_ref)
        duff7_nt[n_duff] = tr_d["n_t_avg"][:, :2].copy()
        duff7_infid[n_duff] = np.column_stack(
            [1.0 - tr_d["avg_pop"][:, 0, 0], 1.0 - tr_d["avg_pop"][:, 1, 1]]
        )

    # Red-detuned comparison at wr = 4.0 GHz
    wr_red = 4.0
    nbar_fine_4 = np.linspace(0.0, 45.0, 226, dtype=np.float64)
    eps_fine_4_cos = 2.0 * g_ch_ghz * np.sqrt(nbar_fine_4)
    eps_fine_4_duf = 2.0 * G01_GHZ * np.sqrt(nbar_fine_4)
    cos4_nt = np.empty((3, nbar_fine_4.size, 2), dtype=np.float64)
    cos4_infid = np.empty((3, nbar_fine_4.size, 2), dtype=np.float64)
    for idx_ng, ng in enumerate(ng_samples):
        ev, _, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=40, n_levels=n_t_prod)
        res = floquet_propagators_batch(
            ev, n_eff, wr_red, eps_fine_4_cos, n_steps=n_steps_prod, order=4, return_modes_and_avg=True
        )
        tr = track_floquet_sweep(res["quasienergies"], res["modes"], res["avg_pop"], wr_red)
        for a in (0, 1):
            cos4_nt[idx_ng, :, a] = tr["n_t_avg"][:, a]
            cos4_infid[idx_ng, :, a] = 1.0 - tr["avg_pop"][:, a, a]
    e_d8, x_d8 = solve_duffing_bare(omega01_ghz, alpha_ghz, n_levels=8)
    r_d4 = floquet_propagators_batch(
        e_d8, x_d8, wr_red, eps_fine_4_duf, n_steps=n_steps_prod, order=4, return_modes_and_avg=True
    )
    tr_d4 = track_floquet_sweep(r_d4["quasienergies"], r_d4["modes"], r_d4["avg_pop"], wr_red)
    duff4_nt = tr_d4["n_t_avg"][:, :2].copy()
    duff4_infid = np.column_stack(
        [1.0 - tr_d4["avg_pop"][:, 0, 0], 1.0 - tr_d4["avg_pop"][:, 1, 1]]
    )

    # 3. Deterministic continuous resonance-sheet map at wr = 7.0 GHz and 4.0 GHz
    ng_sheet_grid = np.linspace(0.0, 0.5, 101, dtype=np.float64)
    nbar_sheet_grid = np.linspace(0.0, 75.0, 76, dtype=np.float64)
    sheet7 = detect_and_bisect_sheets_at_wr(
        wr_ref, g_ch_ghz, nbar_sheet_grid, ng_sheet_grid, n_t=22, n_charge=40, n_steps=64
    )

    nbar_sheet_4 = np.linspace(0.0, 30.0, 61, dtype=np.float64)
    sheet4 = detect_and_bisect_sheets_at_wr(
        wr_red, g_ch_ghz, nbar_sheet_4, ng_sheet_grid, n_t=22, n_charge=40, n_steps=64
    )

    def pack_crossings(cr_list: list[dict]) -> dict[str, np.ndarray]:
        if not cr_list:
            return {
                "alpha": np.zeros(0, dtype=np.int64),
                "nbar": np.zeros(0, dtype=np.float64),
                "ng_star": np.zeros(0, dtype=np.float64),
                "gap_mhz": np.zeros(0, dtype=np.float64),
                "j_partner": np.zeros(0, dtype=np.int64),
                "n_t_partner": np.zeros(0, dtype=np.float64),
                "is_ng_dir": np.zeros(0, dtype=np.int64),
            }
        return {
            "alpha": np.array([c["alpha"] for c in cr_list], dtype=np.int64),
            "nbar": np.array([c["nbar"] for c in cr_list], dtype=np.float64),
            "ng_star": np.array([c["ng_star"] for c in cr_list], dtype=np.float64),
            "gap_mhz": np.array([c["gap_mhz"] for c in cr_list], dtype=np.float64),
            "j_partner": np.array([c["j_partner"] for c in cr_list], dtype=np.int64),
            "n_t_partner": np.array([c["n_t_partner"] for c in cr_list], dtype=np.float64),
            "is_ng_dir": np.array([1 if c["direction"] == "ng" else 0 for c in cr_list], dtype=np.int64),
        }

    cr7 = pack_crossings(sheet7["crossings"])
    cr4 = pack_crossings(sheet4["crossings"])

    def summarize_crossings(cr: dict[str, np.ndarray], nbar_max: float) -> dict:
        out = {}
        for alpha in (0, 1):
            mask_a = cr["alpha"] == alpha
            for th_mhz in (0.5, 1.0, 5.0):
                m = mask_a & (cr["gap_mhz"] >= th_mhz)
                key = f"state{alpha}_first_gap_ge_{th_mhz}mhz"
                if np.any(m):
                    idx_min = int(np.argmin(cr["nbar"][m]))
                    out[key] = {
                        "nbar_first": float(cr["nbar"][m][idx_min]),
                        "ng_star": float(cr["ng_star"][m][idx_min]),
                        "gap_mhz": float(cr["gap_mhz"][m][idx_min]),
                        "j_partner": int(cr["j_partner"][m][idx_min]),
                    }
                else:
                    out[key] = {"nbar_first": None, "scanned_max": nbar_max}
        return out

    def first_ion_nbar(nt_curve: np.ndarray, nbar_arr: np.ndarray, alpha: int) -> float | None:
        idx = np.where(nt_curve > alpha + 0.5)[0]
        return float(nbar_arr[idx[0]]) if idx.size > 0 else None

    ion7_ng_samples = {
        f"ng_{ng:.2f}": {
            "state0_ion_nbar": first_ion_nbar(cos7_nt[i, :, 0], nbar_fine_7, 0),
            "state1_ion_nbar": first_ion_nbar(cos7_nt[i, :, 1], nbar_fine_7, 1),
        }
        for i, ng in enumerate(ng_samples)
    }
    ion4_ng_samples = {
        f"ng_{ng:.2f}": {
            "state0_ion_nbar": first_ion_nbar(cos4_nt[i, :, 0], nbar_fine_4, 0),
            "state1_ion_nbar": first_ion_nbar(cos4_nt[i, :, 1], nbar_fine_4, 1),
        }
        for i, ng in enumerate(ng_samples)
    }

    with h5py.File(H5_PATH, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ
        f.attrs["ec_ghz"] = EC_GHZ
        f.attrs["g01_ghz"] = G01_GHZ
        f.attrs["g_ch_ghz"] = g_ch_ghz
        f.attrs["omega01_ghz"] = omega01_ghz
        f.attrs["alpha_ghz"] = alpha_ghz
        f.attrs["wr_ref_ghz"] = wr_ref
        f.attrs["wr_red_ghz"] = wr_red
        f.attrs["ncrit_7ghz"] = float(((wr_ref - omega01_ghz) ** 2) / (4.0 * G01_GHZ ** 2))
        f.attrs["ncrit_4ghz"] = float(((wr_red - omega01_ghz) ** 2) / (4.0 * G01_GHZ ** 2))

        g_ver = f.create_group("verify")
        g_ver.create_dataset("step_ladder", data=np.array(step_ladder, dtype=np.int64))
        g_ver.create_dataset("step_u_err", data=np.array(step_u_err, dtype=np.float64))
        g_ver.create_dataset("step_q_err", data=np.array(step_q_err, dtype=np.float64))
        g_ver.create_dataset("nt_ladder", data=np.array(nt_ladder, dtype=np.int64))
        g_ver.create_dataset("conv_q0", data=np.array(conv_q0, dtype=np.float64))
        g_ver.create_dataset("conv_q1", data=np.array(conv_q1, dtype=np.float64))
        g_ver.create_dataset("conv_infid0", data=np.array(conv_infid0, dtype=np.float64))
        g_ver.create_dataset("conv_infid1", data=np.array(conv_infid1, dtype=np.float64))
        g_ver.create_dataset("conv_nt1", data=np.array(conv_nt1, dtype=np.float64))

        g7 = f.create_group("wr_7p0ghz")
        g7.create_dataset("nbar_fine", data=nbar_fine_7)
        g7.create_dataset("ng_samples", data=ng_samples)
        g7.create_dataset("cos_nt", data=cos7_nt)
        g7.create_dataset("cos_infid", data=cos7_infid)
        g7.create_dataset("cos_p2", data=cos7_p2)
        g7.create_dataset("cos_pge3", data=cos7_pge3)
        g7.create_dataset("cos_qdiff", data=cos7_qdiff)
        g7.create_dataset("duff8_nt", data=duff7_nt[8])
        g7.create_dataset("duff8_infid", data=duff7_infid[8])
        g7.create_dataset("duff10_nt", data=duff7_nt[10])
        g7.create_dataset("duff10_infid", data=duff7_infid[10])
        g7.create_dataset("ng_sheet_grid", data=ng_sheet_grid)
        g7.create_dataset("nbar_sheet_grid", data=nbar_sheet_grid)
        g7.create_dataset("sheet_nt_avg", data=sheet7["comp_nt_avg"])
        g7.create_dataset("sheet_bare_fid", data=sheet7["comp_bare_fid"])
        g7.create_dataset("sheet_p2", data=sheet7["comp_p2"])
        g7.create_dataset("sheet_pge3", data=sheet7["comp_pge3"])
        gc7 = g7.create_group("crossings")
        for k, v in cr7.items():
            gc7.create_dataset(k, data=v)

        g4 = f.create_group("wr_4p0ghz")
        g4.create_dataset("nbar_fine", data=nbar_fine_4)
        g4.create_dataset("cos_nt", data=cos4_nt)
        g4.create_dataset("cos_infid", data=cos4_infid)
        g4.create_dataset("duff8_nt", data=duff4_nt)
        g4.create_dataset("duff8_infid", data=duff4_infid)
        g4.create_dataset("ng_sheet_grid", data=ng_sheet_grid)
        g4.create_dataset("nbar_sheet_grid", data=nbar_sheet_4)
        g4.create_dataset("sheet_nt_avg", data=sheet4["comp_nt_avg"])
        g4.create_dataset("sheet_bare_fid", data=sheet4["comp_bare_fid"])
        gc4 = g4.create_group("crossings")
        for k, v in cr4.items():
            gc4.create_dataset(k, data=v)

    summary = {
        "ncrit_7ghz": float(((wr_ref - omega01_ghz) ** 2) / (4.0 * G01_GHZ ** 2)),
        "ncrit_4ghz": float(((wr_red - omega01_ghz) ** 2) / (4.0 * G01_GHZ ** 2)),
        "ion7_ng_samples": ion7_ng_samples,
        "ion4_ng_samples": ion4_ng_samples,
        "duff7_n8_max_nt1": float(np.max(duff7_nt[8][:, 1])),
        "duff7_n10_max_nt1": float(np.max(duff7_nt[10][:, 1])),
        "duff7_n8_infid1_at_nbar40": float(duff7_infid[8][200, 1]),
        "cos7_ng0_infid1_at_nbar10": float(cos7_infid[0, 50, 1]),
        "cos7_ng0_p2_at_nbar10": float(cos7_p2[0, 50, 1]),
        "crossings_7ghz_summary": summarize_crossings(cr7, 75.0),
        "crossings_4ghz_summary": summarize_crossings(cr4, 30.0),
        "sheet7_counts": {
            "total_brackets": sheet7["n_brackets_total"],
            "dedup_crossings": int(cr7["gap_mhz"].size),
            "exact_refined": sheet7["n_refined_exact"],
        },
        "sheet4_counts": {
            "total_brackets": sheet4["n_brackets_total"],
            "dedup_crossings": int(cr4["gap_mhz"].size),
            "exact_refined": sheet4["n_refined_exact"],
        },
        "verify": {
            "unitarity_max_err": unitarity_max,
            "step_ladder": step_ladder,
            "step_u_err_vs_dop853": step_u_err,
            "step_q_err_ghz_vs_dop853": step_q_err,
            "nt_ladder": nt_ladder,
            "conv_q0_ghz": conv_q0,
            "conv_q1_ghz": conv_q1,
            "conv_infid0": conv_infid0,
            "conv_infid1": conv_infid1,
            "conv_nt1": conv_nt1,
            "floquet_sym_reflect_err_ghz": floquet_sym_reflect,
            "floquet_sym_even_err_ghz": floquet_sym_even,
            "floquet_sym_period_err_ghz": floquet_sym_period,
            "nt_step_delta_infid1_last": float(abs(conv_infid1[-1] - conv_infid1[-2])),
            "nt_step_delta_q1_last": float(abs(conv_q1[-1] - conv_q1[-2])),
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
            "legend.fontsize": 8.9,
            "xtick.labelsize": 10.0,
            "ytick.labelsize": 10.0,
            "axes.linewidth": 0.9,
        }
    )

    with h5py.File(H5_PATH, "r") as f:
        ncrit7 = float(f.attrs["ncrit_7ghz"])
        nbar7 = f["wr_7p0ghz/nbar_fine"][:]
        cos7_nt = f["wr_7p0ghz/cos_nt"][:]
        duff8_nt = f["wr_7p0ghz/duff8_nt"][:]

        cr_a = f["wr_7p0ghz/crossings/alpha"][:]
        cr_nb = f["wr_7p0ghz/crossings/nbar"][:]
        cr_ng = f["wr_7p0ghz/crossings/ng_star"][:]
        cr_gap = f["wr_7p0ghz/crossings/gap_mhz"][:]

    # --- Figure C-03: Full cosine transmon vs driven Duffing Floquet branches at 7.0 GHz ---
    fig, ax = plt.subplots(figsize=(7.0, 4.5), dpi=180)
    ax.plot(
        nbar7,
        duff8_nt[:, 1],
        "--",
        color="#222222",
        lw=2.0,
        label=r"Driven Duffing $|1\rangle$ ($N_{\mathrm{Duff}}=8$, $n_g$-independent)",
    )
    ax.plot(
        nbar7,
        duff8_nt[:, 0],
        ":",
        color="#555555",
        lw=1.7,
        label=r"Driven Duffing $|0\rangle$",
    )
    ax.plot(nbar7, cos7_nt[0, :, 1], color="#1f77b4", lw=1.9, label=r"Cosine transmon $|1\rangle$, $n_g = 0.00$")
    ax.plot(nbar7, cos7_nt[1, :, 1], color="#ff7f0e", lw=1.9, label=r"Cosine transmon $|1\rangle$, $n_g = 0.25$")
    ax.plot(nbar7, cos7_nt[2, :, 1], color="#d62728", lw=2.1, label=r"Cosine transmon $|1\rangle$, $n_g = 0.50$")
    ax.plot(nbar7, cos7_nt[2, :, 0], "-.", color="#9467bd", lw=1.9, label=r"Cosine transmon $|0\rangle$, $n_g = 0.50$")
    ax.plot(nbar7, cos7_nt[1, :, 0], "-.", color="#2ca02c", lw=1.6, label=r"Cosine transmon $|0\rangle$, $n_g = 0.25$")

    ax.axvline(ncrit7, color="#444444", ls="--", lw=1.2, alpha=0.85)
    ax.text(
        ncrit7 - 1.1,
        8.6,
        f"Textbook $n_{{\\mathrm{{crit}}}} = \\Delta^2/(4g^2) = {ncrit7:.1f}$",
        rotation=90,
        ha="right",
        va="top",
        fontsize=9.1,
        color="#333333",
    )
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Period-averaged transmon level $\langle \hat{N}_t \rangle$")
    ax.set_title(
        r"Cosine transmon ionization vs. Duffing stability ($\omega_r/2\pi = 7.0\ \mathrm{GHz}$)"
    )
    ax.set_xlim(0.0, 80.0)
    ax.set_ylim(-0.2, 9.2)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left", frameon=True, framealpha=0.94, fontsize=8.4)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c03_cosine_vs_duffing_floquet.png", dpi=180)
    plt.close(fig)

    # --- Figure C-04: Continuous bisected multiphoton resonance sheets in (n_g, n_bar) at 7.0 GHz ---
    fig, ax = plt.subplots(figsize=(7.2, 4.7), dpi=180)
    m1 = (cr_a == 1) & (cr_gap >= 0.2)
    m0 = (cr_a == 0) & (cr_gap >= 0.2)
    m_weak = cr_gap < 0.2

    if np.any(m_weak):
        ax.scatter(
            cr_ng[m_weak],
            cr_nb[m_weak],
            s=5,
            c="#d0d0d0",
            alpha=0.45,
            marker=".",
            label=r"Sub-$0.2\ \mathrm{MHz}$ narrow needles",
            zorder=1,
        )

    norm = matplotlib.colors.LogNorm(vmin=0.2, vmax=100.0)
    sc1 = ax.scatter(
        cr_ng[m1],
        cr_nb[m1],
        c=np.clip(cr_gap[m1], 0.2, 100.0),
        cmap="plasma_r",
        norm=norm,
        s=15 + 22 * np.log10(np.clip(cr_gap[m1], 0.2, 100.0) / 0.2 + 1.0),
        marker="o",
        edgecolors="k",
        linewidths=0.25,
        label=r"Branch $|1\rangle$ crossings ($\Delta_{\min}/h \geq 0.2\ \mathrm{MHz}$)",
        zorder=3,
    )
    ax.scatter(
        cr_ng[m0],
        cr_nb[m0],
        c=np.clip(cr_gap[m0], 0.2, 100.0),
        cmap="plasma_r",
        norm=norm,
        s=19 + 22 * np.log10(np.clip(cr_gap[m0], 0.2, 100.0) / 0.2 + 1.0),
        marker="^",
        edgecolors="k",
        linewidths=0.3,
        label=r"Branch $|0\rangle$ crossings ($\Delta_{\min}/h \geq 0.2\ \mathrm{MHz}$)",
        zorder=2,
    )
    cbar = fig.colorbar(sc1, ax=ax, pad=0.02)
    cbar.set_label(r"Exact bisected avoided-crossing gap $\Delta_{\min} / h$ (MHz)")

    ax.axhline(ncrit7, color="#333333", ls="-.", lw=1.2)
    ax.text(
        0.042,
        ncrit7 - 1.5,
        f"Textbook $n_{{\\mathrm{{crit}}}} = {ncrit7:.1f}$",
        fontsize=9.0,
        va="top",
        color="#333333",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85),
    )

    # Annotate the three dominant continuous MIST resonance sheets
    ax.annotate(
        r"$|1\rangle\!\leftrightarrow\!|6\rangle$",
        xy=(0.435, 22.0),
        xytext=(0.355, 16.0),
        arrowprops=dict(arrowstyle="->", color="#444444", lw=0.9),
        fontsize=9.0,
        color="#222222",
    )
    ax.annotate(
        r"$|1\rangle\!\leftrightarrow\!|8\rangle$",
        xy=(0.285, 55.0),
        xytext=(0.315, 58.0),
        arrowprops=dict(arrowstyle="->", color="#444444", lw=0.9),
        fontsize=9.0,
        color="#222222",
    )
    ax.annotate(
        r"$|0\rangle\!\leftrightarrow\!|7\rangle$",
        xy=(0.258, 58.0),
        xytext=(0.155, 52.0),
        arrowprops=dict(arrowstyle="->", color="#444444", lw=0.9),
        fontsize=9.0,
        color="#222222",
    )

    ax.set_xlabel(r"Offset charge $n_g$ (fundamental domain $[0, 0.5]$)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(
        r"Bisected multiphoton resonance sheets in $(n_g, \bar{n})$ at $\omega_r/2\pi = 7.0\ \mathrm{GHz}$"
    )
    ax.set_xlim(0.0, 0.5)
    ax.set_ylim(0.0, 76.0)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower left", frameon=True, framealpha=0.93, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c04_ng_resonance_sheets_7ghz.png", dpi=180)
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
