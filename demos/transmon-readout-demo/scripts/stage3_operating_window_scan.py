"""Stage 3: Global (omega_r, n_g, n_bar) ionization landscape and active-crossing convergence.

1. Verifies the BLAS-batched Floquet engine (`floquet_fast.py`) against `transmon_physics.py`
   to < 1e-12.
2. Runs truncation (N_t) and photon-step (dn_bar) convergence ladders directly on active
   ionization crossings (wr = 7.0 GHz, n_g = 0.50 and n_g = 0.40), distinguishing MHz-scale
   physical crossings from sub-100 kHz diabatic needles.
3. Scans the global readout landscape across below-qubit (3.50-4.75 GHz) and above-qubit
   (5.80-8.60 GHz) resonator frequencies and offset charge n_g in [0, 0.5], up to n_bar = 80,
   evaluating multiple complementary safety metrics:
   - strong ionization (N_t^(j) > j + 0.5),
   - high-level leakage (P_{>=3} > 0.05 and > 0.01),
   - sustained physical-width leakage (avoiding single-point sub-100 kHz needles),
   - full bare-state infidelity (1 - P_j^(j) > 0.10 and > 0.20, tracking P_2 and 0<->1 mixing),
   - exact non-RWA dispersive pull |chi_1|, matched-kappa readout rate proxy |chi_1| * n_safe,
     and unfiltered Purcell decay factor (g_01 / Delta)^2.
"""

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import numpy as np

from floquet_fast import diagonalize_and_track_fast, floquet_propagator_fast
from transmon_physics import (
    EC_GHZ_DEFAULT,
    EJ_GHZ_DEFAULT,
    G_GHZ_DEFAULT,
    circular_quasi_gap_ghz,
    diagonalize_floquet_batch,
    floquet_propagator_batch,
    solve_bare_transmon,
    track_floquet_branches,
)


def exact_nonrwa_chi1_pt_ghz(evals_ghz: np.ndarray, n_op: np.ndarray, g_ghz: float, omega_r_ghz: float) -> float:
    """Exact non-RWA second-order perturbation theory chi_1 = omega_r^(1) - omega_r^(0)."""
    n_dim = evals_ghz.shape[0]
    shifts = np.zeros(2, dtype=np.float64)
    for j in (0, 1):
        acc = 0.0
        for k in range(n_dim):
            if k == j:
                continue
            mat_sq = float(n_op[j, k] ** 2)
            de = float(evals_ghz[j] - evals_ghz[k])
            acc += mat_sq * (1.0 / (de - omega_r_ghz) + 1.0 / (de + omega_r_ghz))
        shifts[j] = (g_ghz ** 2) * acc
    return float(shifts[1] - shifts[0])


def first_sustained_crossing(mask: np.ndarray, nbar_grid: np.ndarray, min_run: int = 2) -> tuple[float, bool]:
    """Return first n_bar where `mask` stays True for at least `min_run` consecutive points."""
    if min_run <= 1:
        idx = np.where(mask)[0]
        return (float(nbar_grid[idx[0]]), True) if len(idx) > 0 else (float(nbar_grid[-1]), False)
    # Count consecutive runs
    run = 0
    for i, val in enumerate(mask):
        if val:
            run += 1
            if run >= min_run:
                return float(nbar_grid[i - min_run + 1]), True
        else:
            run = 0
    return float(nbar_grid[-1]), False


def extract_crossing_metrics_for_branch(
    nbar_grid: np.ndarray,
    quasi_ghz: np.ndarray,
    p_avg: np.ndarray,
    nt_avg: np.ndarray,
    omega_r_ghz: float,
    j: int,
) -> dict[str, float]:
    """Extract threshold photon numbers and crossing gap diagnostics for branch j in {0, 1}."""
    p_j = p_avg[:, j, :]
    p_self = p_j[:, j]
    infid = 1.0 - p_self
    p_high = np.sum(p_j[:, 3:], axis=1)
    p2 = p_j[:, 2]
    p_comp_other = p_j[:, 1 - j]
    nt_j = nt_avg[:, j]

    # Single-point thresholds
    idx_nt05 = np.where(nt_j > j + 0.5)[0]
    n_nt05 = float(nbar_grid[idx_nt05[0]]) if len(idx_nt05) > 0 else float(nbar_grid[-1])
    hit_nt05 = 1.0 if len(idx_nt05) > 0 else 0.0

    idx_p3_05 = np.where(p_high > 0.05)[0]
    n_p3_05 = float(nbar_grid[idx_p3_05[0]]) if len(idx_p3_05) > 0 else float(nbar_grid[-1])

    idx_p3_01 = np.where(p_high > 0.01)[0]
    n_p3_01 = float(nbar_grid[idx_p3_01[0]]) if len(idx_p3_01) > 0 else float(nbar_grid[-1])

    # Sustained (broad) ionization: stays ionized across >= 2 consecutive points (width >= dn_bar)
    # or transitions permanently onto an excited branch
    n_sust_nt05, hit_sust_nt05 = first_sustained_crossing(nt_j > j + 0.5, nbar_grid, min_run=2)
    n_sust_p3_05, hit_sust_p3_05 = first_sustained_crossing(p_high > 0.05, nbar_grid, min_run=2)

    # Full bare-state infidelity thresholds (captures 0<->1 + P_2 + P_{>=3} dressing!)
    idx_inf10 = np.where(infid > 0.10)[0]
    n_inf10 = float(nbar_grid[idx_inf10[0]]) if len(idx_inf10) > 0 else float(nbar_grid[-1])

    idx_inf20 = np.where(infid > 0.20)[0]
    n_inf20 = float(nbar_grid[idx_inf20[0]]) if len(idx_inf20) > 0 else float(nbar_grid[-1])

    # Estimate minimum quasienergy gap at first P_{>=3} > 0.05 crossing (if hit)
    gap_at_p3_mhz = float("nan")
    partner_at_p3 = -1.0
    if len(idx_p3_05) > 0:
        i0 = int(idx_p3_05[0])
        # Dominant excited bare level k >= 3 at i0
        k_dom = int(3 + np.argmax(p_j[i0, 3:]))
        partner_at_p3 = float(k_dom)
        # Look for closest quasienergy among all tracked branches k != j in a window around i0
        lo = max(0, i0 - 4)
        hi = min(len(nbar_grid), i0 + 5)
        n_track = quasi_ghz.shape[1]
        best_gap = 1e9
        for k in range(n_track):
            if k == j:
                continue
            g_loc = float(np.min(circular_quasi_gap_ghz(quasi_ghz[lo:hi, j], quasi_ghz[lo:hi, k], omega_r_ghz)))
            if g_loc < best_gap:
                best_gap = g_loc
        gap_at_p3_mhz = best_gap * 1e3

    return {
        "n_nt05": n_nt05,
        "hit_nt05": hit_nt05,
        "n_p3_05": n_p3_05,
        "n_p3_01": n_p3_01,
        "n_sust_nt05": n_sust_nt05,
        "hit_sust_nt05": 1.0 if hit_sust_nt05 else 0.0,
        "n_sust_p3_05": n_sust_p3_05,
        "hit_sust_p3_05": 1.0 if hit_sust_p3_05 else 0.0,
        "n_inf10": n_inf10,
        "n_inf20": n_inf20,
        "gap_at_p3_mhz": gap_at_p3_mhz,
        "partner_at_p3": partner_at_p3,
        # Snapshot of dressing components at n_bar = 10 (if within grid)
        "infid_at_10": float(np.interp(10.0, nbar_grid, infid)),
        "p2_at_10": float(np.interp(10.0, nbar_grid, p2)),
        "p_comp_at_10": float(np.interp(10.0, nbar_grid, p_comp_other)),
        "p_high_at_10": float(np.interp(10.0, nbar_grid, p_high)),
    }


def _scan_single_frequency(args: tuple) -> dict:
    """Worker function scanning all n_g points for one resonator frequency omega_r."""
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["VECLIB_MAXIMUM_THREADS"] = "1"

    wr, bare_list, g_ghz, nbar_grid, n_steps, sample_stride = args
    amps = 2.0 * g_ghz * np.sqrt(nbar_grid)
    n_ng = len(bare_list)

    keys = [
        "n_nt05",
        "hit_nt05",
        "n_p3_05",
        "n_p3_01",
        "n_sust_nt05",
        "hit_sust_nt05",
        "n_sust_p3_05",
        "hit_sust_p3_05",
        "n_inf10",
        "n_inf20",
        "gap_at_p3_mhz",
        "partner_at_p3",
        "infid_at_10",
        "p2_at_10",
        "p_comp_at_10",
        "p_high_at_10",
    ]
    out = {k: np.empty((n_ng, 2), dtype=np.float64) for k in keys}

    for i_ng, (evals_ghz, n_op_eig) in enumerate(bare_list):
        u_t, u_samp = floquet_propagator_fast(
            evals_ghz, n_op_eig, wr, amps, n_steps=n_steps, sample_stride=sample_stride
        )
        tr = diagonalize_and_track_fast(u_t, u_samp, wr, n_track=14, n_eval_branches=2)
        for j in (0, 1):
            m = extract_crossing_metrics_for_branch(
                nbar_grid, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], wr, j
            )
            for k in keys:
                out[k][i_ng, j] = m[k]

    # Exact non-RWA PT dispersive shift at n_g = 0
    chi1_pt = exact_nonrwa_chi1_pt_ghz(bare_list[0][0], bare_list[0][1], g_ghz, wr)
    out["chi1_pt_ghz"] = chi1_pt
    out["wr_ghz"] = wr
    return out


def refine_crossing_gap(
    evals_ghz: np.ndarray,
    n_op_eig: np.ndarray,
    g_ghz: float,
    omega_r_ghz: float,
    nbar_center: float,
    half_width: float,
    j_branch: int,
    n_pts: int = 201,
    n_steps: int = 128,
) -> dict[str, float]:
    """Densely zoom around an avoided crossing to measure exact minimum gap (MHz) and FWHM in n_bar."""
    lo = max(0.0, nbar_center - half_width)
    hi = nbar_center + half_width
    nb_full = np.concatenate([np.linspace(0.0, lo, max(20, int(lo / 0.25) + 1))[:-1], np.linspace(lo, hi, n_pts)])
    amps = 2.0 * g_ghz * np.sqrt(nb_full)
    u_t, u_samp = floquet_propagator_fast(evals_ghz, n_op_eig, omega_r_ghz, amps, n_steps=n_steps, sample_stride=4)
    tr = diagonalize_and_track_fast(u_t, u_samp, omega_r_ghz, n_track=14, n_eval_branches=2)

    zoom_sl = slice(len(nb_full) - n_pts, len(nb_full))
    nb_z = nb_full[zoom_sl]
    q_z = tr["quasi_ghz"][zoom_sl]
    p_z = tr["p_avg"][zoom_sl, j_branch, :]
    p_high_z = np.sum(p_z[:, 3:], axis=1)
    nt_z = tr["nt_avg"][zoom_sl, j_branch]

    # Find partner branch k != j minimizing circular quasienergy gap in zoom window
    best_gap = 1e9
    best_k = -1
    best_i = 0
    for k in range(q_z.shape[1]):
        if k == j_branch:
            continue
        g_arr = circular_quasi_gap_ghz(q_z[:, j_branch], q_z[:, k], omega_r_ghz)
        i_min = int(np.argmin(g_arr))
        if g_arr[i_min] < best_gap:
            best_gap = float(g_arr[i_min])
            best_k = k
            best_i = i_min

    # Estimate photon-number width where P_{>=3} > 0.05 inside zoom window
    above = nb_z[p_high_z > 0.05]
    width_nbar = float(above[-1] - above[0]) if len(above) >= 2 else 0.0
    return {
        "n_bar_min_gap": float(nb_z[best_i]),
        "partner_k": int(best_k),
        "min_gap_mhz": best_gap * 1e3,
        "max_p_high": float(np.max(p_high_z)),
        "max_nt": float(np.max(nt_z)),
        "width_p3_05_nbar": width_nbar,
    }


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_h5 = root / "runs" / "stage3_operating_window_scan.h5"
    out_h5.parent.mkdir(parents=True, exist_ok=True)

    ej = EJ_GHZ_DEFAULT
    ec = EC_GHZ_DEFAULT
    g = G_GHZ_DEFAULT
    n_cut = 45

    print("[1/4] Verifying BLAS-batched Floquet engine against reference transmon_physics...")
    b_chk = solve_bare_transmon(ej, ec, ng=0.33, n_cut=n_cut, n_levels=24)
    nb_chk = np.linspace(0.0, 25.0, 26)
    amps_chk = 2.0 * g * np.sqrt(nb_chk)
    u_ref, us_ref = floquet_propagator_batch(b_chk.evals_ghz, b_chk.n_op_eig, 7.0, amps_chk, n_steps=64, order=4, sample_stride=4)
    u_fst, us_fst = floquet_propagator_fast(b_chk.evals_ghz, b_chk.n_op_eig, 7.0, amps_chk, n_steps=64, sample_stride=4)
    max_u_diff = float(np.max(np.abs(u_fst - u_ref)))
    q_ref, m_ref = diagonalize_floquet_batch(u_ref, 7.0)
    tr_ref = track_floquet_branches(q_ref, m_ref, u_samples_batch=us_ref, n_track=14)
    tr_fst = diagonalize_and_track_fast(u_fst, us_fst, 7.0, n_track=14, n_eval_branches=2)
    max_p_diff = float(np.max(np.abs(tr_fst["p_avg"] - tr_ref["p_avg"][:, :2, :])))
    print(f"  max |U_fast - U_ref| = {max_u_diff:.3e}, max |P_avg_fast - P_avg_ref| = {max_p_diff:.3e}")
    assert max_u_diff < 1e-12 and max_p_diff < 1e-11, "Fast Floquet engine mismatch!"

    print("[2/4] Running active-crossing convergence ladder (wr=7.0 GHz, ng=0.50 & ng=0.40)...")
    # Active crossing #1: wr=7.0, ng=0.50 where |0> ionizes ~26.4 and |1> ionizes ~31.3 via k=6
    nt_ladder = [14, 20, 24, 30]
    nb_act = np.linspace(0.0, 45.0, 451)  # dn_bar = 0.1
    conv_ng05_ion0 = []
    conv_ng05_ion1 = []
    conv_ng05_gap1_mhz = []
    for nt in nt_ladder:
        b = solve_bare_transmon(ej, ec, ng=0.50, n_cut=n_cut, n_levels=nt)
        amps = 2.0 * g * np.sqrt(nb_act)
        u_t, u_s = floquet_propagator_fast(b.evals_ghz, b.n_op_eig, 7.0, amps, n_steps=64, sample_stride=4)
        tr = diagonalize_and_track_fast(u_t, u_s, 7.0, n_track=min(14, nt), n_eval_branches=2)
        m0 = extract_crossing_metrics_for_branch(nb_act, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 0)
        m1 = extract_crossing_metrics_for_branch(nb_act, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 1)
        g_ref = refine_crossing_gap(b.evals_ghz, b.n_op_eig, g, 7.0, 31.7, 1.5, j_branch=1, n_pts=151, n_steps=64)
        conv_ng05_ion0.append(m0["n_nt05"])
        conv_ng05_ion1.append(m1["n_nt05"])
        conv_ng05_gap1_mhz.append(g_ref["min_gap_mhz"])

    # Also inspect the exact gap of the low-power crossing at wr=7.0, ng=0.40 (n_bar ~ 3.4)!
    b_40 = solve_bare_transmon(ej, ec, ng=0.40, n_cut=n_cut, n_levels=24)
    zoom_ng40 = refine_crossing_gap(b_40.evals_ghz, b_40.n_op_eig, g, 7.0, 3.4, 1.0, j_branch=1, n_pts=401, n_steps=128)
    # And wr=7.0, ng=0.32 (n_bar ~ 20.4 for |0>)
    b_32 = solve_bare_transmon(ej, ec, ng=0.32, n_cut=n_cut, n_levels=24)
    zoom_ng32 = refine_crossing_gap(b_32.evals_ghz, b_32.n_op_eig, g, 7.0, 20.4, 1.5, j_branch=0, n_pts=301, n_steps=128)
    print(f"  Active N_t ladder={nt_ladder}: ion0={conv_ng05_ion0}, ion1={conv_ng05_ion1}, gap1(MHz)={[round(x, 4) for x in conv_ng05_gap1_mhz]}")
    print(f"  Zoom wr=7.0, ng=0.40 (|1> near n=3.4): {zoom_ng40}")
    print(f"  Zoom wr=7.0, ng=0.32 (|0> near n=20.4): {zoom_ng32}")

    # Step-size n_steps check at wr=7.0, ng=0.50 gap
    b_50_24 = solve_bare_transmon(ej, ec, ng=0.50, n_cut=n_cut, n_levels=24)
    nsteps_ladder = [32, 64, 128]
    conv_gap_by_nsteps = [
        refine_crossing_gap(b_50_24.evals_ghz, b_50_24.n_op_eig, g, 7.0, 31.7, 1.5, j_branch=1, n_pts=151, n_steps=ns)["min_gap_mhz"]
        for ns in nsteps_ladder
    ]
    print(f"  n_steps ladder={nsteps_ladder} gap1(MHz)={conv_gap_by_nsteps}")

    print("[3/4] Running global (omega_r, n_g, n_bar) Floquet scan across 83 frequencies x 26 n_g x 321 n_bar...")
    wr_below = np.round(np.arange(3.50, 4.751, 0.05), 4)  # 26 freqs
    wr_above = np.round(np.arange(5.80, 8.601, 0.05), 4)  # 57 freqs
    wr_grid = np.concatenate([wr_below, wr_above])
    ng_grid = np.linspace(0.0, 0.5, 26)  # dn_g = 0.02
    nbar_grid = np.linspace(0.0, 80.0, 321)  # dn_bar = 0.25
    n_t_scan = 24
    n_steps_scan = 64
    sample_stride_scan = 4

    # Precompute bare transmon matrices for all 26 n_g values once
    bare_list = []
    for ng in ng_grid:
        b = solve_bare_transmon(ej, ec, ng=float(ng), n_cut=n_cut, n_levels=n_t_scan)
        bare_list.append((b.evals_ghz, b.n_op_eig))

    w01_ghz = float(bare_list[0][0][1] - bare_list[0][0][0])
    n01_abs = float(abs(bare_list[0][1][0, 1]))
    g01_ghz = g * n01_abs

    n_workers = min(8, os.cpu_count() or 4)
    tasks = [(float(wr), bare_list, g, nbar_grid, n_steps_scan, sample_stride_scan) for wr in wr_grid]

    results_list = []
    with ProcessPoolExecutor(max_workers=n_workers) as ex:
        for i, res in enumerate(ex.map(_scan_single_frequency, tasks)):
            results_list.append(res)
            if (i + 1) % 15 == 0 or (i + 1) == len(tasks):
                print(f"  [{i+1}/{len(tasks)}] scanned up to omega_r = {res['wr_ghz']:.2f} GHz")

    # Assemble arrays of shape (n_wr, n_ng, 2)
    metric_keys = [
        "n_nt05",
        "hit_nt05",
        "n_p3_05",
        "n_p3_01",
        "n_sust_nt05",
        "hit_sust_nt05",
        "n_sust_p3_05",
        "hit_sust_p3_05",
        "n_inf10",
        "n_inf20",
        "gap_at_p3_mhz",
        "partner_at_p3",
        "infid_at_10",
        "p2_at_10",
        "p_comp_at_10",
        "p_high_at_10",
    ]
    maps = {k: np.stack([r[k] for r in results_list], axis=0) for k in metric_keys}
    chi1_pt_ghz = np.array([r["chi1_pt_ghz"] for r in results_list], dtype=np.float64)

    delta_ghz = w01_ghz - wr_grid
    ncrit_01 = (delta_ghz ** 2) / (4.0 * g01_ghz ** 2)
    ncrit_bare = (delta_ghz ** 2) / (4.0 * g ** 2)
    purcell_approx = (g01_ghz / delta_ghz) ** 2

    # Worst-case across BOTH branches j in {0, 1} and ALL n_g in [0, 0.5]
    n_safe_sust_nt05 = np.min(maps["n_sust_nt05"], axis=(1, 2))
    n_safe_nt05 = np.min(maps["n_nt05"], axis=(1, 2))
    n_safe_sust_p3 = np.min(maps["n_sust_p3_05"], axis=(1, 2))
    n_safe_p3_05 = np.min(maps["n_p3_05"], axis=(1, 2))
    n_safe_p3_01 = np.min(maps["n_p3_01"], axis=(1, 2))
    n_safe_inf10 = np.min(maps["n_inf10"], axis=(1, 2))
    n_safe_inf20 = np.min(maps["n_inf20"], axis=(1, 2))

    # Fixed n_g = 0 values for direct contrast ("naive fixed-n_g estimate")
    n_ng0_nt05 = np.min(maps["n_nt05"][:, 0, :], axis=1)
    n_ng0_sust_p3 = np.min(maps["n_sust_p3_05"][:, 0, :], axis=1)

    # Combined safe ceiling: no sustained ionization AND bare-state infidelity <= 20% (or <= 10%)
    n_combined_20 = np.minimum(n_safe_sust_p3, n_safe_inf20)
    n_combined_10 = np.minimum(n_safe_sust_p3, n_safe_inf10)

    # Matched-kappa measurement-rate proxy |chi_1| * n_safe (in MHz)
    rate_proxy_sust_p3_mhz = np.abs(chi1_pt_ghz) * 1e3 * n_safe_sust_p3
    rate_proxy_comb20_mhz = np.abs(chi1_pt_ghz) * 1e3 * n_combined_20
    rate_proxy_comb10_mhz = np.abs(chi1_pt_ghz) * 1e3 * n_combined_10
    # Unfiltered Purcell SNR ratio at matched kappa = |chi_1|: Gamma_m / gamma_P = n_safe / (g01/Delta)^2
    snr_purcell_comb20 = n_combined_20 / purcell_approx

    print("[4/4] Persisting Stage 3 global scan to HDF5...")
    with h5py.File(out_h5, "w") as f:
        f.attrs["ej_ghz"] = ej
        f.attrs["ec_ghz"] = ec
        f.attrs["g_ghz"] = g
        f.attrs["g01_ghz"] = g01_ghz
        f.attrs["w01_ghz"] = w01_ghz
        f.attrs["n_cut"] = n_cut
        f.attrs["n_t_scan"] = n_t_scan
        f.attrs["n_steps_scan"] = n_steps_scan
        f.attrs["nbar_cap"] = float(nbar_grid[-1])
        f.attrs["max_fast_u_diff"] = max_u_diff
        f.attrs["max_fast_p_diff"] = max_p_diff
        f.attrs["zoom_ng40_json"] = json.dumps(zoom_ng40)
        f.attrs["zoom_ng32_json"] = json.dumps(zoom_ng32)

        grp_c = f.create_group("active_convergence")
        grp_c.create_dataset("nt_ladder", data=np.array(nt_ladder, dtype=np.int64))
        grp_c.create_dataset("conv_ng05_ion0", data=np.array(conv_ng05_ion0))
        grp_c.create_dataset("conv_ng05_ion1", data=np.array(conv_ng05_ion1))
        grp_c.create_dataset("conv_ng05_gap1_mhz", data=np.array(conv_ng05_gap1_mhz))
        grp_c.create_dataset("nsteps_ladder", data=np.array(nsteps_ladder, dtype=np.int64))
        grp_c.create_dataset("conv_gap_by_nsteps_mhz", data=np.array(conv_gap_by_nsteps))

        grp_s = f.create_group("global_scan")
        grp_s.create_dataset("wr_grid_ghz", data=wr_grid)
        grp_s.create_dataset("ng_grid", data=ng_grid)
        grp_s.create_dataset("nbar_grid", data=nbar_grid)
        grp_s.create_dataset("chi1_pt_ghz", data=chi1_pt_ghz)
        grp_s.create_dataset("ncrit_01", data=ncrit_01)
        grp_s.create_dataset("ncrit_bare", data=ncrit_bare)
        grp_s.create_dataset("purcell_approx", data=purcell_approx)
        for k, arr in maps.items():
            grp_s.create_dataset(k, data=arr)
        grp_s.create_dataset("n_safe_sust_nt05", data=n_safe_sust_nt05)
        grp_s.create_dataset("n_safe_nt05", data=n_safe_nt05)
        grp_s.create_dataset("n_safe_sust_p3", data=n_safe_sust_p3)
        grp_s.create_dataset("n_safe_p3_05", data=n_safe_p3_05)
        grp_s.create_dataset("n_safe_p3_01", data=n_safe_p3_01)
        grp_s.create_dataset("n_safe_inf10", data=n_safe_inf10)
        grp_s.create_dataset("n_safe_inf20", data=n_safe_inf20)
        grp_s.create_dataset("n_ng0_nt05", data=n_ng0_nt05)
        grp_s.create_dataset("n_ng0_sust_p3", data=n_ng0_sust_p3)
        grp_s.create_dataset("n_combined_20", data=n_combined_20)
        grp_s.create_dataset("n_combined_10", data=n_combined_10)
        grp_s.create_dataset("rate_proxy_sust_p3_mhz", data=rate_proxy_sust_p3_mhz)
        grp_s.create_dataset("rate_proxy_comb20_mhz", data=rate_proxy_comb20_mhz)
        grp_s.create_dataset("rate_proxy_comb10_mhz", data=rate_proxy_comb10_mhz)
        grp_s.create_dataset("snr_purcell_comb20", data=snr_purcell_comb20)

    # Print readable frequency table to inspect candidate operating windows!
    print("\nSummary table (wr_GHz | ncrit_01 | |chi1|_MHz | ng0_ion | worst_sust_p3 | worst_inf20 | comb20 | |chi1|*comb20_MHz | Purcell_ratio):")
    for i, wr in enumerate(wr_grid):
        print(
            f"  {wr:5.2f} | {ncrit_01[i]:6.1f} | {abs(chi1_pt_ghz[i])*1e3:6.2f} | "
            f"{n_ng0_sust_p3[i]:6.2f} | {n_safe_sust_p3[i]:6.2f} | {n_safe_inf20[i]:6.2f} | "
            f"{n_combined_20[i]:6.2f} | {rate_proxy_comb20_mhz[i]:7.1f} | {snr_purcell_comb20[i]:8.0f}"
        )


if __name__ == "__main__":
    main()
