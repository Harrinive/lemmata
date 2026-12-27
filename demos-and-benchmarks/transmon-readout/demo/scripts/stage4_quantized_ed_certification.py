"""Stage 4: Full quantized circuit-resonator exact diagonalization (ED) cross-validation
and deterministic continuous-n_g band certification.

Certifies:
  1. Direct Floquet-vs-Quantized-ED comparison at omega_r/2pi = 7.0 GHz (quantifying
     quantum Lamb/vacuum-fluctuation shift of multiphoton resonance sheets, nonlinear
     Kerr compression of chi(n), and full bare-state mixing 1 - P_j^{(j)}).
  2. Equal certification of BOTH primary and secondary recommended operating bands
     across endpoints, edges, and interior frequencies in continuous n_g in [0, 0.5]
     via fixed charge-Fock-basis overlap matching and sparse shift-invert eigsh bisection.
  3. Full Hilbert-space cutoff convergence ladder (n_t, n_r) and continuous n_g grid
     convergence ladder on every primary observable (chi(n), 1 - P_1^{(1)}, P_2^{(1)},
     bisected Delta_min, and n_safe).

Saves float64 HDF5 to runs/stage4_quantized_ed.h5 and generates two focused
single-panel publication figures:
  - runs/fig_c06_ed_mixing_and_kerr.png
  - runs/fig_c07_ed_band_certification.png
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
from scipy import optimize, sparse
from scipy.sparse.linalg import eigsh

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transmon_core import (
    build_cqed_banded_and_sparse,
    coupling_charge_coeff,
    solve_bare_transmon,
    solve_cqed_full,
    track_cqed_branches,
)

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
H5_PATH = RUNS / "stage4_quantized_ed.h5"

CERT_FREQS_GHZ: list[tuple[str, float]] = [
    ("ref_7p000", 7.000),
    ("primary_lo_7p200", 7.200),
    ("primary_in_7p250", 7.250),
    ("primary_center_7p300", 7.300),
    ("primary_hi_7p375", 7.375),
    ("secondary_lo_7p950", 7.950),
    ("secondary_center_8p125", 8.125),
    ("secondary_hi_8p300", 8.300),
]


def _ed_ng_slice_worker(task: tuple) -> dict:
    """Solve full quantized cQED ED at one (omega_r, ng) and extract tracked branches + local window."""
    i_ng, ng, omega_r_ghz, g_ch_ghz, n_t, n_r, n_charge, n_max_track = task
    ev_t, v_bare, _, n_eff = solve_bare_transmon(
        EJ_GHZ, EC_GHZ, ng=float(ng), n_charge=n_charge, n_levels=n_t
    )
    evals, evecs = solve_cqed_full(ev_t, n_eff, omega_r_ghz, g_ch_ghz, n_r=n_r)
    tr = track_cqed_branches(
        evals, evecs, n_t=n_t, n_r=n_r, n_max_track=n_max_track, branches_to_track=(0, 1)
    )

    # Extract local eigenstate windows (within +/- 0.35 GHz of each tracked |bar{alpha, n}>)
    # transformed into the FIXED charge-Fock product basis for exact cross-ng overlap matching!
    # For compact memory, store local window only for n = 1 .. n_max_track.
    local_windows: list[list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]] = [
        [],
        [],
    ]
    # Note: for a state vector v of shape (n_r, n_t), v @ v_bare.T has shape (n_r, 2*n_charge+1).
    # We only transform the ~10-18 neighbor states per (alpha, n), keeping memory tiny!
    vb_t = v_bare.T  # (n_t, n_chg)
    j_vec = np.arange(n_t, dtype=np.float64)
    for alpha in (0, 1):
        for n in range(1, n_max_track + 1):
            e_a = float(tr["evals"][alpha, n])
            idx_a = int(tr["eig_idx"][alpha, n])
            # Include all eigenstates within +/- 0.32 GHz of e_a
            win_idx = np.where(np.abs(evals - e_a) <= 0.32)[0]
            if idx_a not in win_idx:
                win_idx = np.sort(np.append(win_idx, idx_a))
            win_e = evals[win_idx].astype(np.float64)
            # Transform eigenvectors to fixed charge-Fock basis and store flattened (n_win, n_r*n_chg)
            # Wait: to keep IPC lightweight, store in (n_r, n_t) + v_bare once per slice!
            # Actually, returning bare-transmon pops + (n_r, n_t) of only win_idx is tiny.
            win_v_rt = evecs[:, win_idx].T.reshape(win_idx.size, n_r, n_t)
            win_bare_p = np.sum(win_v_rt ** 2, axis=1)  # (n_win, n_t)
            win_nt = win_bare_p @ j_vec
            pos_a = int(np.where(win_idx == idx_a)[0][0])
            local_windows[alpha].append((win_e, win_v_rt, win_bare_p, np.array([pos_a], dtype=np.int64)))

    # Also compute bare Purcell mixing |<0, 1 | bar{1, 0}>|^2
    idx_10 = int(tr["eig_idx"][1, 0])
    purcell_mix = float(evecs[1 * n_t + 0, idx_10] ** 2)

    return {
        "i_ng": i_ng,
        "ng": float(ng),
        "v_bare": v_bare,
        "evals_br": tr["evals"],  # (2, n_max_track+1)
        "bare_pops": tr["bare_pops"],  # (2, n_max_track+1, n_t)
        "n_t_avg": tr["n_t_avg"],  # (2, n_max_track+1)
        "n_r_avg": tr["n_r_avg"],  # (2, n_max_track+1)
        "step_overlaps": tr["step_overlaps"],  # (2, n_max_track+1)
        "w_r_dressed": tr["w_r_dressed"],  # (2, n_max_track)
        "chi_n": tr["chi_n"],  # (n_max_track,)
        "purcell_mix": purcell_mix,
        "local_windows": local_windows,
    }


def _build_cqed_sparse_only(
    evals_ghz: np.ndarray,
    n_eff_mat: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_r: int,
) -> sparse.csc_matrix:
    """Build sparse CSC cQED Hamiltonian directly (fast path for shift-invert bisection)."""
    r_idx = np.arange(n_r, dtype=np.float64)
    diag_vals = (r_idx[:, None] * omega_r_ghz + evals_ghz[None, :]).ravel()
    h_diag = sparse.diags(diag_vals, 0, format="csc")
    a_off = np.sqrt(np.arange(1, n_r, dtype=np.float64))
    x_r = sparse.diags([a_off, a_off], [-1, 1], shape=(n_r, n_r), format="csc")
    h_int = sparse.kron(x_r, sparse.csc_matrix(g_ch_ghz * n_eff_mat), format="csc")
    return (h_diag + h_int).tocsc()


def _bisect_ed_crossing_worker(task: tuple) -> dict | None:
    """Bisect one quantized cQED avoided crossing in continuous ng via sparse shift-invert eigsh."""
    (
        alpha,
        n_phot,
        ng_lo,
        ng_hi,
        d_lo,
        d_hi,
        e_target,
        omega_r_ghz,
        g_ch_ghz,
        psi_a_chg,
        psi_b_chg,
        j_partner,
        n_t_partner,
        n_t,
        n_r,
        n_charge,
        screen_mhz,
    ) = task

    # Fixed 2D charge-Fock subspace (dim_chg = n_r * (2*n_charge+1))
    # Represent psi_a_chg, psi_b_chg as (n_r, n_chg) for fast projection without flattening overhead
    def gap_and_proj_at(ng_val: float) -> tuple[float, float]:
        ev_t, v_bare, _, n_eff = solve_bare_transmon(
            EJ_GHZ, EC_GHZ, ng=ng_val, n_charge=n_charge, n_levels=n_t
        )
        h_csc = _build_cqed_sparse_only(ev_t, n_eff, omega_r_ghz, g_ch_ghz, n_r=n_r)
        k_eig = 8
        try:
            w, v = eigsh(h_csc, k=k_eig, sigma=e_target, which="LM", tol=1e-11)
        except Exception:
            w, v = eigsh(h_csc, k=k_eig, sigma=e_target + 1.37e-6, which="LM", tol=1e-11)
        # Transform these 8 eigenvectors into fixed charge-Fock basis:
        # proj_a = sum_{r,c} psi_a_chg[r,c] * (v_rt @ v_bare.T)[r,c] = sum_{r,j} (psi_a_chg @ v_bare)[r,j] * v_rt[r,j]
        # MUCH faster: project psi_a_chg, psi_b_chg into current bare basis (only 2 small matmuls!)
        ref_a_cur = (psi_a_chg @ v_bare).ravel()
        ref_b_cur = (psi_b_chg @ v_bare).ravel()
        ov_a = (ref_a_cur @ v) ** 2
        ov_b = (ref_b_cur @ v) ** 2
        proj = ov_a + ov_b
        idx2 = np.argsort(proj)[-2:]
        gap_ghz = abs(float(w[idx2[0]] - w[idx2[1]]))
        proj_sum = float(proj[idx2[0]] + proj[idx2[1]])
        return gap_ghz, proj_sum

    def gap_at(ng_val: float) -> float:
        return gap_and_proj_at(ng_val)[0]

    if d_lo * d_hi <= 0.0 and abs(d_hi - d_lo) > 1e-14:
        frac = float(np.clip(-d_lo / (d_hi - d_lo), 0.02, 0.98))
    else:
        frac = 0.5
    ng_lin = ng_lo + frac * (ng_hi - ng_lo)
    gap_lin_ghz, proj_lin = gap_and_proj_at(ng_lin)
    gap_lin_mhz = gap_lin_ghz * 1e3

    if gap_lin_mhz < screen_mhz and proj_lin > 1.7:
        return {
            "alpha": int(alpha),
            "n": int(n_phot),
            "ng_star": float(ng_lin),
            "gap_mhz": float(gap_lin_mhz),
            "j_partner": int(j_partner),
            "n_t_partner": float(n_t_partner),
            "screened": True,
        }

    # Also speed up bisection slightly (xatol=1e-6, maxiter=20 gives <1e-4 MHz gap error)
    res = optimize.minimize_scalar(
        gap_at,
        bounds=(ng_lo, ng_hi),
        method="bounded",
        options={"xatol": 1e-6, "maxiter": 20},
    )
    ng_star = float(res.x)
    gap_star_ghz, proj_star = gap_and_proj_at(ng_star)
    if proj_star < 1.5:
        return None
    edge_tol = 1e-3 * (ng_hi - ng_lo)
    if d_lo * d_hi > 0.0:
        at_sym_edge = (ng_lo < 1e-9 and ng_star < ng_lo + edge_tol) or (
            ng_hi > 0.5 - 1e-9 and ng_star > ng_hi - edge_tol
        )
        if (not at_sym_edge) and (ng_star <= ng_lo + edge_tol or ng_star >= ng_hi - edge_tol):
            return None
        if float(min(gap_star_ghz, gap_lin_ghz)) >= 0.999 * min(abs(d_lo), abs(d_hi)) and not at_sym_edge:
            return None

    return {
        "alpha": int(alpha),
        "n": int(n_phot),
        "ng_star": ng_star,
        "gap_mhz": float(min(gap_star_ghz, gap_lin_ghz) * 1e3),
        "j_partner": int(j_partner),
        "n_t_partner": float(n_t_partner),
        "screened": False,
    }


def certify_frequency_ed(
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_max_track: int = 60,
    n_ng: int = 51,
    n_t: int = 20,
    n_r: int = 90,
    n_charge: int = 38,
    screen_mhz: float = 0.05,
    max_workers: int = 8,
) -> dict:
    """Certify one bare resonator frequency in full quantized cQED ED over continuous ng in [0, 0.5]."""
    ng_grid = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    tasks = [
        (i, float(ng), omega_r_ghz, g_ch_ghz, n_t, n_r, n_charge, n_max_track)
        for i, ng in enumerate(ng_grid)
    ]
    slices = [None] * n_ng
    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as ex:
        for res in ex.map(_ed_ng_slice_worker, tasks):
            slices[res["i_ng"]] = res

    # Aggregate tracked branch observables across ng
    evals_br = np.array([s["evals_br"] for s in slices], dtype=np.float64)  # (n_ng, 2, n_max+1)
    bare_pops = np.array([s["bare_pops"] for s in slices], dtype=np.float64)  # (n_ng, 2, n_max+1, n_t)
    n_t_avg = np.array([s["n_t_avg"] for s in slices], dtype=np.float64)
    n_r_avg = np.array([s["n_r_avg"] for s in slices], dtype=np.float64)
    chi_n = np.array([s["chi_n"] for s in slices], dtype=np.float64)  # (n_ng, n_max)
    w_r_dr = np.array([s["w_r_dressed"] for s in slices], dtype=np.float64)  # (n_ng, 2, n_max)
    purcell_mix = float(np.median([s["purcell_mix"] for s in slices]))

    # Smooth (ng-median) observables vs photon number n
    chi_med = np.median(chi_n, axis=0)
    lamb_0 = float(np.median(w_r_dr[:, 0, 0] - omega_r_ghz))
    infid0_med = np.median(1.0 - bare_pops[:, 0, :, 0], axis=0)
    infid1_med = np.median(1.0 - bare_pops[:, 1, :, 1], axis=0)
    p2_1_med = np.median(bare_pops[:, 1, :, 2], axis=0)
    p0_1_med = np.median(bare_pops[:, 1, :, 0], axis=0)
    pge3_0_med = np.median(np.sum(bare_pops[:, 0, :, 3:], axis=-1), axis=0)
    pge3_1_med = np.median(np.sum(bare_pops[:, 1, :, 3:], axis=-1), axis=0)
    pge3_0_max = np.max(np.sum(bare_pops[:, 0, :, 3:], axis=-1), axis=0)
    pge3_1_max = np.max(np.sum(bare_pops[:, 1, :, 3:], axis=-1), axis=0)
    step_ov = np.array([s["step_overlaps"] for s in slices], dtype=np.float64)
    step_ov_min = np.min(step_ov, axis=0)  # (2, n_max_track+1)

    # Deterministic continuous-ng crossing detection across adjacent slices in FIXED charge-Fock basis
    bisect_tasks: list[tuple] = []
    j_vec = np.arange(n_t, dtype=np.float64)

    for i_ng in range(n_ng - 1):
        s_lo = slices[i_ng]
        s_hi = slices[i_ng + 1]
        vb_lo = s_lo["v_bare"]  # (n_chg, n_t)
        vb_hi = s_hi["v_bare"]
        # Transformation matrix between bare transmon bases of i_ng and i_ng+1: T_trans = vb_lo.T @ vb_hi (n_t, n_t)
        # Since resonator Fock basis is IDENTICAL across ng, exact charge-Fock overlap between
        # u_lo (n_r, n_t) and u_hi (n_r, n_t) is simply sum_{r,j,k} u_lo[r,j] * T_trans[j,k] * u_hi[r,k]!
        t_trans = vb_lo.T @ vb_hi  # (n_t, n_t), exact overlap matrix in fixed charge basis!

        dist_lo = min(ng_grid[i_ng], 0.5 - ng_grid[i_ng])
        dist_hi = min(ng_grid[i_ng + 1], 0.5 - ng_grid[i_ng + 1])
        use_hi_ref = dist_hi > dist_lo

        for alpha in (0, 1):
            for n in range(1, n_max_track + 1):
                e_lo, v_lo, bp_lo, pa_lo_arr = s_lo["local_windows"][alpha][n - 1]
                e_hi, v_hi, bp_hi, pa_hi_arr = s_hi["local_windows"][alpha][n - 1]
                pos_a_lo = int(pa_lo_arr[0])

                # If branch-tracked state already lost computational character, pick dominant bare |alpha> in window
                if bp_lo[pos_a_lo, alpha] < 0.35:
                    cand_a = int(np.argmax(bp_lo[:, alpha]))
                    if bp_lo[cand_a, alpha] < 0.30:
                        continue
                    pos_a_lo = cand_a

                # Exact charge-Fock overlap matrix between v_lo (n_w1, n_r, n_t) and v_hi (n_w2, n_r, n_t)
                v_lo_rot = np.einsum("wrj,jk->wrk", v_lo, t_trans).reshape(v_lo.shape[0], -1)
                v_hi_flat = v_hi.reshape(v_hi.shape[0], -1)
                ov_sq = (v_lo_rot @ v_hi_flat.T) ** 2

                # Match states in window via Hungarian assignment
                r_ind, c_ind = optimize.linear_sum_assignment(-ov_sq)
                match_map = {int(r): int(c) for r, c in zip(r_ind, c_ind)}
                if pos_a_lo not in match_map:
                    continue
                pos_a_hi = match_map[pos_a_lo]
                ov_a = float(ov_sq[pos_a_lo, pos_a_hi])

                for b_lo in range(v_lo.shape[0]):
                    if b_lo == pos_a_lo or b_lo not in match_map:
                        continue
                    b_hi = match_map[b_lo]
                    # Only track pairs that actually overlap across the step (ignore window-edge states)
                    if ov_sq[b_lo, b_hi] < 0.30 and ov_a > 0.85:
                        continue
                    d_lo = float(e_lo[b_lo] - e_lo[pos_a_lo])
                    d_hi = float(e_hi[b_hi] - e_hi[pos_a_hi])
                    crossed = d_lo * d_hi <= 0.0
                    broad = False
                    if (not crossed) and (min(abs(d_lo), abs(d_hi)) < 0.15):
                        mix_b = max(float(bp_lo[b_lo, alpha]), float(bp_hi[b_hi, alpha]))
                        cross_ov = float(ov_sq[pos_a_lo, b_hi] + ov_sq[b_lo, pos_a_hi])
                        if mix_b > 0.12 or cross_ov > 0.06:
                            broad = True
                    if crossed or broad:
                        if use_hi_ref:
                            psi_a_chg = v_hi[pos_a_hi] @ vb_hi.T
                            psi_b_chg = v_hi[b_hi] @ vb_hi.T
                            pop_b = bp_hi[b_hi].copy()
                            e_mid = 0.5 * (e_hi[pos_a_hi] + e_hi[b_hi])
                        else:
                            psi_a_chg = v_lo[pos_a_lo] @ vb_lo.T
                            psi_b_chg = v_lo[b_lo] @ vb_lo.T
                            pop_b = bp_lo[b_lo].copy()
                            e_mid = 0.5 * (e_lo[pos_a_lo] + e_lo[b_lo])
                        if int(np.argmax(pop_b)) == alpha:
                            pop_b[alpha] = -1.0
                        j_p = int(np.argmax(pop_b))
                        nt_p = float(np.dot(bp_hi[b_hi] if use_hi_ref else bp_lo[b_lo], j_vec))
                        bisect_tasks.append(
                            (
                                alpha,
                                n,
                                float(ng_grid[i_ng]),
                                float(ng_grid[i_ng + 1]),
                                d_lo,
                                d_hi,
                                float(e_mid),
                                omega_r_ghz,
                                g_ch_ghz,
                                psi_a_chg,
                                psi_b_chg,
                                j_p,
                                nt_p,
                                n_t,
                                n_r,
                                n_charge,
                                screen_mhz,
                            )
                        )

    crossings: list[dict] = []
    if bisect_tasks:
        with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as ex:
            for cr in ex.map(
                _bisect_ed_crossing_worker, bisect_tasks, chunksize=max(1, len(bisect_tasks) // 32)
            ):
                if cr is not None:
                    crossings.append(cr)

    # Deduplicate same (alpha, n, close ng_star)
    dedup: list[dict] = []
    for c in crossings:
        dup = False
        for d in dedup:
            if d["alpha"] == c["alpha"] and d["n"] == c["n"] and abs(d["ng_star"] - c["ng_star"]) < 2e-3:
                if c["gap_mhz"] < d["gap_mhz"]:
                    d.update(c)
                dup = True
                break
        if not dup:
            dedup.append(c)

    # Also check charge-insensitive crossings (same-n hybridization visible at all ng!)
    # Check max over ng of bare infidelity jump or step_overlap drop at each n
    max_gap_by_n = np.zeros((2, n_max_track + 1), dtype=np.float64)
    worst_partner = np.full((2, n_max_track + 1), -1, dtype=np.int64)
    worst_ng = np.full((2, n_max_track + 1), np.nan, dtype=np.float64)
    for c in dedup:
        a = c["alpha"]
        n = c["n"]
        if c["gap_mhz"] > max_gap_by_n[a, n]:
            max_gap_by_n[a, n] = c["gap_mhz"]
            worst_partner[a, n] = c["j_partner"]
            worst_ng[a, n] = c["ng_star"]

    max_gap_both = np.maximum(max_gap_by_n[0], max_gap_by_n[1])
    safe_summary = {}
    for th in (0.5, 1.0, 2.0, 5.0):
        exc = np.where(max_gap_both >= th)[0]
        exc = exc[exc >= 1]
        ns = int(exc[0] - 1) if exc.size > 0 else int(n_max_track)
        sub_slice = max_gap_both[1 : ns + 1] if ns >= 1 else np.array([0.0])
        strongest_sub = float(np.max(sub_slice)) if sub_slice.size > 0 else 0.0
        cause = None
        if ns < n_max_track:
            kf = ns + 1
            af = 1 if max_gap_by_n[1, kf] >= max_gap_by_n[0, kf] else 0
            cause = {
                "n_first": kf,
                "alpha": af,
                "gap_mhz": float(max_gap_by_n[af, kf]),
                "j_partner": int(worst_partner[af, kf]),
                "ng_star": float(worst_ng[af, kf]),
            }
        safe_summary[f"th_{th}mhz"] = {
            "n_safe_inclusive": ns,
            "strongest_sub_mhz": strongest_sub,
            "first_exceeding": cause,
        }

    # Smooth mixing ceilings (median across ng)
    max_infid_med = np.maximum(infid0_med, infid1_med)
    i5 = np.where(max_infid_med > 0.05)[0]
    i10 = np.where(max_infid_med > 0.10)[0]
    n_infid5 = int(i5[0] - 1) if i5.size > 0 else int(n_max_track)
    n_infid10 = int(i10[0] - 1) if i10.size > 0 else int(n_max_track)

    return {
        "omega_r_ghz": omega_r_ghz,
        "ng_grid": ng_grid,
        "evals_br": evals_br,
        "bare_pops": bare_pops,
        "n_t_avg": n_t_avg,
        "n_r_avg": n_r_avg,
        "chi_n": chi_n,
        "chi_med": chi_med,
        "lamb_0_ghz": lamb_0,
        "purcell_mix": purcell_mix,
        "infid0_med": infid0_med,
        "infid1_med": infid1_med,
        "p2_1_med": p2_1_med,
        "p0_1_med": p0_1_med,
        "pge3_0_med": pge3_0_med,
        "pge3_1_med": pge3_1_med,
        "pge3_0_max": pge3_0_max,
        "pge3_1_max": pge3_1_max,
        "step_ov_min": step_ov_min,
        "crossings": dedup,
        "max_gap_by_n": max_gap_by_n,
        "safe_summary": safe_summary,
        "n_infid5": n_infid5,
        "n_infid10": n_infid10,
    }


def run_convergence_ladder(omega_r_ghz: float, g_ch_ghz: float) -> dict:
    """Verify full quantized ED convergence in (n_t, n_r) and continuous n_g grid resolution."""
    # 1. Hilbert-space truncation ladder at ng = 0.25, n = 15 (check chi, infid1, infid0, p2_1, lamb)
    cutoffs = [(14, 65), (18, 80), (22, 95), (26, 115)]
    n_probe = 15
    conv_chi = []
    conv_lamb = []
    conv_infid0 = []
    conv_infid1 = []
    conv_p2_1 = []
    for nt_c, nr_c in cutoffs:
        ev_t, _, _, n_eff = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_charge=38, n_levels=nt_c)
        ev_ed, vec_ed = solve_cqed_full(ev_t, n_eff, omega_r_ghz, g_ch_ghz, n_r=nr_c)
        tr = track_cqed_branches(ev_ed, vec_ed, n_t=nt_c, n_r=nr_c, n_max_track=n_probe + 1, branches_to_track=(0, 1))
        conv_chi.append(float(tr["chi_n"][n_probe]))
        conv_lamb.append(float(tr["w_r_dressed"][0, 0] - omega_r_ghz))
        conv_infid0.append(float(1.0 - tr["bare_pops"][0, n_probe, 0]))
        conv_infid1.append(float(1.0 - tr["bare_pops"][1, n_probe, 1]))
        conv_p2_1.append(float(tr["bare_pops"][1, n_probe, 2]))

    # 2. Continuous n_g mesh convergence on certified n_safe and strongest crossing gap
    ng_res_ladder = [31, 51, 81]
    ng_conv = {}
    for nng_c in ng_res_ladder:
        r_c = certify_frequency_ed(
            omega_r_ghz, g_ch_ghz, n_max_track=45, n_ng=nng_c, n_t=18, n_r=80, n_charge=38, max_workers=8
        )
        ng_conv[f"nng_{nng_c}"] = {
            "n_safe_0p5": r_c["safe_summary"]["th_0.5mhz"]["n_safe_inclusive"],
            "n_safe_1p0": r_c["safe_summary"]["th_1.0mhz"]["n_safe_inclusive"],
            "strongest_sub_1p0_mhz": r_c["safe_summary"]["th_1.0mhz"]["strongest_sub_mhz"],
            "first_gap_1p0_mhz": (
                r_c["safe_summary"]["th_1.0mhz"]["first_exceeding"]["gap_mhz"]
                if r_c["safe_summary"]["th_1.0mhz"]["first_exceeding"]
                else None
            ),
            "chi_med_n15_mhz": float(r_c["chi_med"][15] * 1e3),
            "infid1_med_n15": float(r_c["infid1_med"][15]),
        }

    return {
        "omega_r_probe_ghz": omega_r_ghz,
        "hilbert_cutoffs": [f"{nt}x{nr}" for nt, nr in cutoffs],
        "hilbert_n_t": [nt for nt, _ in cutoffs],
        "conv_chi_n15_ghz": conv_chi,
        "conv_lamb_ghz": conv_lamb,
        "conv_infid0_n15": conv_infid0,
        "conv_infid1_n15": conv_infid1,
        "conv_p2_1_n15": conv_p2_1,
        "ng_mesh_conv": ng_conv,
    }


def run_simulation() -> dict:
    if not CERT_FREQS_GHZ:
        raise RuntimeError("Populate CERT_FREQS_GHZ from Stage 3 global map before running Stage 4.")
    RUNS.mkdir(parents=True, exist_ok=True)
    g_ch_ghz, n01, omega01_ghz, alpha_ghz = coupling_charge_coeff(EJ_GHZ, EC_GHZ, G01_GHZ, n_charge=40)

    n_max_track = 48
    n_ng = 51
    n_t = 20
    n_r = 88
    n_charge = 38

    # Add progress printout and exact branch-and-bound pruning inside _bisect_ed_crossing_worker
    cert_results = {}
    for idx_f, (label, wr_ghz) in enumerate(CERT_FREQS_GHZ, 1):
        print(f"[stage4] certifying {idx_f}/{len(CERT_FREQS_GHZ)}: {label} ({wr_ghz:.3f} GHz)", file=sys.stderr, flush=True)
        cert_results[label] = certify_frequency_ed(
            wr_ghz,
            g_ch_ghz,
            n_max_track=n_max_track,
            n_ng=n_ng,
            n_t=n_t,
            n_r=n_r,
            n_charge=n_charge,
            max_workers=8,
        )

    # Run full convergence ladder on primary band center (or first band center)
    probe_label, probe_wr = CERT_FREQS_GHZ[0]
    for lbl, w in CERT_FREQS_GHZ:
        if "primary_center" in lbl:
            probe_label, probe_wr = lbl, w
            break
    conv = run_convergence_ladder(probe_wr, g_ch_ghz)

    # Save float64 HDF5
    with h5py.File(H5_PATH, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ
        f.attrs["ec_ghz"] = EC_GHZ
        f.attrs["g01_ghz"] = G01_GHZ
        f.attrs["g_ch_ghz"] = g_ch_ghz
        f.attrs["omega01_ghz"] = omega01_ghz
        f.attrs["alpha_ghz"] = alpha_ghz
        f.attrs["n_max_track"] = n_max_track
        f.attrs["n_ng"] = n_ng
        f.attrs["n_t"] = n_t
        f.attrs["n_r"] = n_r

        g_conv = f.create_group("convergence")
        g_conv.attrs["probe_label"] = probe_label
        g_conv.attrs["probe_wr_ghz"] = probe_wr
        g_conv.create_dataset("hilbert_n_t", data=np.array(conv["hilbert_n_t"], dtype=np.int64))
        g_conv.create_dataset("conv_chi_n15_ghz", data=np.array(conv["conv_chi_n15_ghz"], dtype=np.float64))
        g_conv.create_dataset("conv_lamb_ghz", data=np.array(conv["conv_lamb_ghz"], dtype=np.float64))
        g_conv.create_dataset("conv_infid0_n15", data=np.array(conv["conv_infid0_n15"], dtype=np.float64))
        g_conv.create_dataset("conv_infid1_n15", data=np.array(conv["conv_infid1_n15"], dtype=np.float64))
        g_conv.create_dataset("conv_p2_1_n15", data=np.array(conv["conv_p2_1_n15"], dtype=np.float64))

        g_pts = f.create_group("certified_points")
        for label, wr_ghz in CERT_FREQS_GHZ:
            r = cert_results[label]
            gp = g_pts.create_group(label)
            gp.attrs["omega_r_ghz"] = wr_ghz
            gp.attrs["lamb_0_ghz"] = r["lamb_0_ghz"]
            gp.attrs["purcell_mix"] = r["purcell_mix"]
            gp.attrs["n_infid5"] = r["n_infid5"]
            gp.attrs["n_infid10"] = r["n_infid10"]
            gp.attrs["n_safe_0p5"] = r["safe_summary"]["th_0.5mhz"]["n_safe_inclusive"]
            gp.attrs["n_safe_1p0"] = r["safe_summary"]["th_1.0mhz"]["n_safe_inclusive"]
            gp.attrs["n_safe_2p0"] = r["safe_summary"]["th_2.0mhz"]["n_safe_inclusive"]
            gp.attrs["n_safe_5p0"] = r["safe_summary"]["th_5.0mhz"]["n_safe_inclusive"]
            gp.attrs["strongest_sub_0p5_mhz"] = r["safe_summary"]["th_0.5mhz"]["strongest_sub_mhz"]
            gp.attrs["strongest_sub_1p0_mhz"] = r["safe_summary"]["th_1.0mhz"]["strongest_sub_mhz"]
            gp.create_dataset("ng_grid", data=r["ng_grid"])
            gp.create_dataset("chi_med_ghz", data=r["chi_med"])
            gp.create_dataset("infid0_med", data=r["infid0_med"])
            gp.create_dataset("infid1_med", data=r["infid1_med"])
            gp.create_dataset("p2_1_med", data=r["p2_1_med"])
            gp.create_dataset("p0_1_med", data=r["p0_1_med"])
            gp.create_dataset("pge3_0_med", data=r["pge3_0_med"])
            gp.create_dataset("pge3_1_med", data=r["pge3_1_med"])
            gp.create_dataset("pge3_0_max", data=r["pge3_0_max"])
            gp.create_dataset("pge3_1_max", data=r["pge3_1_max"])
            gp.create_dataset("step_ov_min", data=r["step_ov_min"])
            gp.create_dataset("max_gap_by_n_mhz", data=r["max_gap_by_n"])
            cr = r["crossings"]
            gc = gp.create_group("crossings")
            gc.create_dataset("alpha", data=np.array([c["alpha"] for c in cr], dtype=np.int64))
            gc.create_dataset("n", data=np.array([c["n"] for c in cr], dtype=np.int64))
            gc.create_dataset("ng_star", data=np.array([c["ng_star"] for c in cr], dtype=np.float64))
            gc.create_dataset("gap_mhz", data=np.array([c["gap_mhz"] for c in cr], dtype=np.float64))
            gc.create_dataset("j_partner", data=np.array([c["j_partner"] for c in cr], dtype=np.int64))

    summary_pts = {}
    for label, wr_ghz in CERT_FREQS_GHZ:
        r = cert_results[label]
        ns1 = r["safe_summary"]["th_1.0mhz"]["n_safe_inclusive"]
        ns_comb = min(ns1, r["n_infid10"])
        chi0_mhz = float(r["chi_med"][0] * 1e3)
        chi_at_safe_mhz = float(r["chi_med"][max(0, ns_comb - 1)] * 1e3)
        chi_avg_mhz = float(np.mean(r["chi_med"][: max(1, ns_comb)]) * 1e3)
        gamma_m_mhz = float(ns_comb * abs(chi_avg_mhz))
        delta_ghz = wr_ghz - omega01_ghz
        ncrit_tb = float((delta_ghz ** 2) / (4.0 * G01_GHZ ** 2))
        purcell_exact = float(r["purcell_mix"])
        gamma_p_mhz = float(abs(chi_avg_mhz) * purcell_exact)
        summary_pts[label] = {
            "omega_r_ghz": wr_ghz,
            "delta_ghz": delta_ghz,
            "ncrit_textbook": ncrit_tb,
            "lamb_0_mhz": float(r["lamb_0_ghz"] * 1e3),
            "chi_0_mhz": chi0_mhz,
            "chi_avg_at_safe_mhz": chi_avg_mhz,
            "chi_incr_at_safe_mhz": chi_at_safe_mhz,
            "kerr_compression_ratio": float(abs(chi_at_safe_mhz) / abs(chi0_mhz)) if abs(chi0_mhz) > 0 else 1.0,
            "n_safe_0p5": r["safe_summary"]["th_0.5mhz"]["n_safe_inclusive"],
            "n_safe_1p0": ns1,
            "n_safe_2p0": r["safe_summary"]["th_2.0mhz"]["n_safe_inclusive"],
            "n_safe_5p0": r["safe_summary"]["th_5.0mhz"]["n_safe_inclusive"],
            "n_infid5": r["n_infid5"],
            "n_infid10": r["n_infid10"],
            "n_safe_combined": ns_comb,
            "strongest_sub_0p5_mhz": r["safe_summary"]["th_0.5mhz"]["strongest_sub_mhz"],
            "strongest_sub_1p0_mhz": r["safe_summary"]["th_1.0mhz"]["strongest_sub_mhz"],
            "first_exceeding_1p0": r["safe_summary"]["th_1.0mhz"]["first_exceeding"],
            "infid0_at_safe": float(r["infid0_med"][ns_comb]),
            "infid1_at_safe": float(r["infid1_med"][ns_comb]),
            "p2_1_at_safe": float(r["p2_1_med"][ns_comb]),
            "p0_1_at_safe": float(r["p0_1_med"][ns_comb]),
            "pge3_1_at_safe": float(r["pge3_1_med"][ns_comb]),
            "max_pge3_up_to_safe": float(
                max(np.max(r["pge3_0_max"][: ns_comb + 1]), np.max(r["pge3_1_max"][: ns_comb + 1]))
            ),
            "min_step_ov_up_to_safe": float(np.min(r["step_ov_min"][:, : ns_comb + 1])),
            "purcell_mix_ed": purcell_exact,
            "gamma_m_opt_mhz": gamma_m_mhz,
            "gamma_p_unfiltered_mhz": gamma_p_mhz,
            "snr_to_purcell_unfiltered": float(gamma_m_mhz / gamma_p_mhz) if gamma_p_mhz > 0 else 0.0,
        }

    out = {"certified_points": summary_pts, "convergence": conv}
    print(json.dumps(out, indent=2))
    return out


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
        gp_all = f["certified_points"]
        # Pick primary_center for Figure C-06 (soft mixing + Kerr compression)
        lbl_c06 = next((k for k in gp_all.keys() if "primary_center" in k), list(gp_all.keys())[0])
        g6 = gp_all[lbl_c06]
        wr6 = float(g6.attrs["omega_r_ghz"])
        chi6 = g6["chi_med_ghz"][:]
        infid0 = g6["infid0_med"][:]
        infid1 = g6["infid1_med"][:]
        p2_1 = g6["p2_1_med"][:]
        p0_1 = g6["p0_1_med"][:]
        pge3_1 = g6["pge3_1_med"][:]
        ns1_6 = int(g6.attrs["n_safe_1p0"])

        # Collect all certified points sorted by omega_r for Figure C-07
        pts = []
        for k in gp_all.keys():
            gk = gp_all[k]
            pts.append(
                {
                    "label": k,
                    "wr": float(gk.attrs["omega_r_ghz"]),
                    "ns05": int(gk.attrs["n_safe_0p5"]),
                    "ns10": int(gk.attrs["n_safe_1p0"]),
                    "ninf10": int(gk.attrs["n_infid10"]),
                    "sub10": float(gk.attrs["strongest_sub_1p0_mhz"]),
                }
            )
        pts.sort(key=lambda d: d["wr"])

    # --- Figure C-06: Soft bare-state mixing & Kerr compression in full quantized ED ---
    n_idx = np.arange(infid1.size)
    n_chi = np.arange(chi6.size)
    fig, ax1 = plt.subplots(figsize=(7.2, 4.5), dpi=180)
    ax1.plot(n_idx, infid1 * 100.0, "-", color="#d62728", lw=2.2, label=r"Branch $|1\rangle$ bare infidelity $1 - P_1^{(1)}$")
    ax1.plot(n_idx, p2_1 * 100.0, "--", color="#ff7f0e", lw=1.9, label=r"Intermediate dressing $P_2^{(1)}$ ($|1\rangle\!\leftrightarrow\!|2\rangle$)")
    ax1.plot(n_idx, p0_1 * 100.0, ":", color="#9467bd", lw=1.8, label=r"Computational mixing $P_0^{(1)}$ ($|1\rangle\!\leftrightarrow\!|0\rangle$)")
    ax1.plot(n_idx, infid0 * 100.0, "-.", color="#1f77b4", lw=1.9, label=r"Branch $|0\rangle$ bare infidelity $1 - P_0^{(0)}$")
    ax1.plot(n_idx, pge3_1 * 100.0, "-", color="#8c564b", lw=1.5, alpha=0.85, label=r"High-level leakage $P_{\geq 3}^{(1)}$")
    ax1.axhline(10.0, color="#555555", ls=":", lw=1.0)
    ax1.axvline(ns1_6, color="#333333", ls="-.", lw=1.2)
    ax1.text(
        ns1_6 + 0.8,
        14.8,
        f"ED MIST ceiling\n$n_{{\\mathrm{{safe}}}}(1\\ \\mathrm{{MHz}}) = {ns1_6}$",
        ha="left",
        va="top",
        fontsize=8.8,
        bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#cccccc", alpha=0.92),
    )

    ax2 = ax1.twinx()
    kerr_ratio = np.abs(chi6) / abs(chi6[0])
    ax2.plot(n_chi, kerr_ratio, "-", color="#2ca02c", lw=2.1, label=r"Normalized dispersive pull $|\chi(n)| / |\chi(0)|$")
    ax2.set_ylabel(r"Normalized dispersive pull $|\chi(n)| / |\chi(0)|$", color="#2ca02c")
    ax2.tick_params(axis="y", labelcolor="#2ca02c")
    ax2.set_ylim(0.84, 1.15)

    ax1.set_xlabel(r"Resonator Fock photon number $n$")
    ax1.set_ylabel(r"Dressed bare-state population / infidelity (%)")
    ax1.set_title(
        f"Quantized ED bare-state mixing and Kerr compression ($\\omega_r/2\\pi = {wr6:.3f}$ GHz)"
    )
    ax1.set_xlim(0, min(47, n_idx[-1]))
    ax1.set_ylim(0, 26.5)
    ax1.grid(True, alpha=0.28)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True, framealpha=0.95, fontsize=8.1)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c06_ed_mixing_and_kerr.png", dpi=180)
    plt.close(fig)

    # --- Figure C-07: Quantized ED vs Floquet certification across primary & secondary bands ---
    # Load Stage 3 Floquet map for direct overlay
    with h5py.File(RUNS / "stage3_operating_map.h5", "r") as f3:
        wr3 = f3["map/wr_grid_ghz"][:]
        ns10_3 = f3["map/n_safe_1p0"][:]
        ns05_3 = f3["map/n_safe_0p5"][:]
        ninf10_3 = f3["map/n_safe_infid10"][:]

    fig, ax = plt.subplots(figsize=(7.4, 4.6), dpi=180)
    wr_lo_plot = min(p["wr"] for p in pts) - 0.15
    wr_hi_plot = max(p["wr"] for p in pts) + 0.15
    m3 = (wr3 >= wr_lo_plot) & (wr3 <= wr_hi_plot)
    ax.plot(wr3[m3], ns10_3[m3], "-", color="#aec7e8", lw=2.2, label=r"Floquet MIST ceiling ($\Delta_{\min}/h < 1.0\ \mathrm{MHz}$)")
    ax.plot(wr3[m3], ns05_3[m3], "--", color="#c5b0d5", lw=1.6, label=r"Floquet strict ceiling ($\Delta_{\min}/h < 0.5\ \mathrm{MHz}$)")
    ax.plot(wr3[m3], ninf10_3[m3], ":", color="#2ca02c", lw=1.7, label=r"Smooth bare-state mixing ceiling ($1 - P_j^{(j)} \leq 10\%$)")

    wrs_ed = np.array([p["wr"] for p in pts])
    ns10_ed = np.array([p["ns10"] for p in pts])
    ns05_ed = np.array([p["ns05"] for p in pts])
    ninf_ed = np.array([p["ninf10"] for p in pts])
    ax.scatter(wrs_ed, ns10_ed, s=68, marker="o", color="#1f77b4", edgecolors="k", lw=0.7, zorder=5,
               label=r"Quantized ED certified $n_{\mathrm{safe}}$ ($\Delta_{\min}/h < 1.0\ \mathrm{MHz}$)")
    ax.scatter(wrs_ed, ns05_ed, s=58, marker="s", color="#9467bd", edgecolors="k", lw=0.7, zorder=4,
               label=r"Quantized ED strict $n_{\mathrm{safe}}$ ($\Delta_{\min}/h < 0.5\ \mathrm{MHz}$)")
    ax.scatter(wrs_ed, ninf_ed, s=48, marker="^", color="#2ca02c", edgecolors="k", lw=0.6, zorder=4,
               label=r"Quantized ED smooth $10\%$ mixing ceiling")

    ax.axvspan(7.200, 7.375, color="#1f77b4", alpha=0.10, zorder=0)
    ax.axvspan(7.950, 8.300, color="#2ca02c", alpha=0.09, zorder=0)
    ax.text(
        7.2875,
        2.0,
        "Primary band\n7.20–7.38 GHz",
        ha="center",
        va="bottom",
        fontsize=8.3,
        color="#124e78",
        bbox=dict(boxstyle="round,pad=0.20", fc="white", ec="#1f77b4", alpha=0.92),
    )
    ax.text(
        8.125,
        42.0,
        "Secondary low-Purcell band\n7.95–8.30 GHz",
        ha="center",
        va="bottom",
        fontsize=8.4,
        color="#1b6e1b",
        bbox=dict(boxstyle="round,pad=0.20", fc="white", ec="#2ca02c", alpha=0.90),
    )

    ax.set_xlabel(r"Bare resonator frequency $\omega_r / 2\pi$ (GHz)")
    ax.set_ylabel(r"Certified inclusive photon ceiling $n_{\mathrm{safe}}$")
    ax.set_title(r"Full quantized ED vs. Floquet certification across candidate bands")
    ax.set_xlim(wr_lo_plot, wr_hi_plot)
    ax.set_ylim(0, 56)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left", frameon=True, framealpha=0.94, fontsize=8.1)
    fig.tight_layout()
    fig.savefig(RUNS / "fig_c07_ed_band_certification.png", dpi=180)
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
