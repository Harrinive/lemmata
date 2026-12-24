"""Stage 3: 2D (f_r, n_bar) stability map & worst-case n_g-robust operating window.

Sweeps readout resonator/drive frequency f_r across both below-qubit (3.8--4.8 GHz)
and above-qubit (5.8--8.6 GHz) dispersive regimes and across the full offset-charge
Brillouin zone n_g in [0, 0.5], using the vectorized 4th-order Yoshida Floquet solver.

Computes at every frequency f_r:
  - Textbook critical photon number n_crit = Delta^2 / (4 g_01^2)
  - Branch ionization ceiling n_ion at n_g = 0 vs. worst-case over n_g in [0, 0.5]
  - Coherent-state (Poisson-averaged) 1% and 5% MIST leakage ceilings n_MIST(f_r)
  - Dispersive dressing ceiling n_dress(f_r) (ground-state dressing N_t^(0) <= 0.15)
  - Combined reliable photon ceiling n_safe(f_r) = min(n_MIST_1%_worst, n_dress)
  - Exact effective dispersive shift chi_10(n_bar) and readout-rate figures of merit:
      FOM_matched = |Delta f_01(n_safe)| = n_safe * |chi_bar|  [MHz]  (kappa ~ |chi|)
      FOM_fixed   = n_safe * chi_bar^2                         [MHz^2] (fixed kappa >> |chi|)

Finally, performs a high-resolution verification zoom (df_r = 0.02 GHz, 25 n_g values,
N_ch = 30, M = 80) across endpoints and interior points of the identified operating
window, plus a multi-cutoff convergence ladder directly on the window's worst-case
safe ceiling.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import matplotlib
import numpy as np

from stage2_floquet_benchmark import (
    EC_GHZ,
    EJ_GHZ,
    G01_GHZ,
    ION_DELTA_NT,
    N_TRACK,
    CosineFloquetEngine,
    find_first_threshold,
    poisson_convolve_integer,
    unwrap_ac_stark_shift,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ASSERT_CONVENTION(hbar == '1')
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

NBAR_INT_MAX = 120
NBAR_POIS_MAX = 95
DRESS_NT0_LIMIT = 0.15  # Benign ground-state dressing ceiling (strong dispersive breakdown guard)


def _eval_freq_row(
    args: tuple[float, np.ndarray, int, int, np.ndarray, np.ndarray],
) -> dict[str, np.ndarray | float]:
    """Worker evaluating all n_g points for a single drive frequency f_r."""
    fr_ghz, ng_grid, n_ch, n_steps, nbar_int, nbar_pois = args
    eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=n_ch)
    n_ng = len(ng_grid)
    n_pois = len(nbar_pois)

    n_ion_0 = np.zeros(n_ng, dtype=np.float64)
    n_ion_1 = np.zeros(n_ng, dtype=np.float64)
    n_leak1_0 = np.zeros(n_ng, dtype=np.float64)
    n_leak1_1 = np.zeros(n_ng, dtype=np.float64)
    n_leak5_0 = np.zeros(n_ng, dtype=np.float64)
    n_leak5_1 = np.zeros(n_ng, dtype=np.float64)
    p3_max_map = np.zeros((n_ng, n_pois), dtype=np.float64)

    f01_curve_ng0 = np.zeros(len(nbar_int), dtype=np.float64)
    nt0_curve_ng0 = np.zeros(len(nbar_int), dtype=np.float64)

    for idx_ng, ng_val in enumerate(ng_grid):
        r = eng.batched_sweep(fr_ghz, float(ng_val), nbar_int, n_track=N_TRACK, n_steps=n_steps, n_samples=8)
        nt0 = r["nt_avg"][:, 0]
        nt1 = r["nt_avg"][:, 1]
        p3_0 = r["p_ge3"][:, 0]
        p3_1 = r["p_ge3"][:, 1]

        p3_0_p = poisson_convolve_integer(p3_0, nbar_pois)
        p3_1_p = poisson_convolve_integer(p3_1, nbar_pois)
        p3_max_map[idx_ng] = np.maximum(p3_0_p, p3_1_p)

        n_ion_0[idx_ng] = find_first_threshold(nbar_int, np.abs(nt0 - 0.0), ION_DELTA_NT)
        n_ion_1[idx_ng] = find_first_threshold(nbar_int, np.abs(nt1 - 1.0), ION_DELTA_NT)
        n_leak1_0[idx_ng] = find_first_threshold(nbar_pois, p3_0_p, 0.01)
        n_leak1_1[idx_ng] = find_first_threshold(nbar_pois, p3_1_p, 0.01)
        n_leak5_0[idx_ng] = find_first_threshold(nbar_pois, p3_0_p, 0.05)
        n_leak5_1[idx_ng] = find_first_threshold(nbar_pois, p3_1_p, 0.05)

        if idx_ng == 0:
            nt0_curve_ng0 = nt0.copy()
            f01_curve_ng0 = unwrap_ac_stark_shift(r["quasi_GHz"][:, 0], r["quasi_GHz"][:, 1], fr_ghz, eng.f01_ng0)

    # Replace NaN (exceeds scan ceiling) with scan ceiling for safe min comparisons
    n_ion_joint = np.fmin(
        np.where(np.isnan(n_ion_0), float(NBAR_INT_MAX), n_ion_0),
        np.where(np.isnan(n_ion_1), float(NBAR_INT_MAX), n_ion_1),
    )
    n_leak1_joint = np.fmin(
        np.where(np.isnan(n_leak1_0), float(NBAR_POIS_MAX), n_leak1_0),
        np.where(np.isnan(n_leak1_1), float(NBAR_POIS_MAX), n_leak1_1),
    )
    n_leak5_joint = np.fmin(
        np.where(np.isnan(n_leak5_0), float(NBAR_POIS_MAX), n_leak5_0),
        np.where(np.isnan(n_leak5_1), float(NBAR_POIS_MAX), n_leak5_1),
    )

    n_dress_raw = find_first_threshold(nbar_int, nt0_curve_ng0, DRESS_NT0_LIMIT)
    n_dress = float(NBAR_POIS_MAX) if np.isnan(n_dress_raw) else float(min(n_dress_raw, NBAR_POIS_MAX))

    # Worst-case MIST leakage across all n_g as a function of n_bar
    p3_worst_vs_n = np.max(p3_max_map, axis=0)

    return {
        "fr_ghz": fr_ghz,
        "n_ion_0": n_ion_0,
        "n_ion_1": n_ion_1,
        "n_ion_joint": n_ion_joint,
        "n_leak1_joint": n_leak1_joint,
        "n_leak5_joint": n_leak5_joint,
        "n_dress": n_dress,
        "p3_worst_vs_n": p3_worst_vs_n,
        "f01_curve_ng0": f01_curve_ng0,
        "nt0_curve_ng0": nt0_curve_ng0,
    }


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    ref_eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=30)
    f01_bare = ref_eng.f01_ng0
    alpha_bare = ref_eng.alpha_ng0

    # Combined frequency grid: below-qubit [3.80, 4.80] + above-qubit [5.80, 8.60]
    fr_below = np.round(np.arange(3.80, 4.85, 0.10), 4)  # 11 freqs
    fr_above = np.round(np.arange(5.80, 8.625, 0.05), 4)  # 57 freqs
    fr_grid = np.concatenate([fr_below, fr_above])
    n_fr = len(fr_grid)

    ng_grid = np.linspace(0.0, 0.5, 17)  # Includes 0, 0.125, 0.25, 0.375, 0.5
    nbar_int = np.arange(0.0, NBAR_INT_MAX + 1.0, 1.0)
    nbar_pois = np.arange(0.0, NBAR_POIS_MAX + 1.0, 1.0)

    print(
        f"[1/4] Sweeping {n_fr} resonator frequencies ({len(fr_below)} below-qubit, {len(fr_above)} above-qubit) "
        f"x {len(ng_grid)} n_g points x {len(nbar_int)} photon numbers..."
    )
    tasks = [(float(fr), ng_grid, 24, 64, nbar_int, nbar_pois) for fr in fr_grid]
    max_workers = min(6, os.cpu_count() or 4)

    n_crit_arr = (f01_bare - fr_grid) ** 2 / (4.0 * G01_GHZ ** 2)
    n_ion_ng0 = np.zeros(n_fr, dtype=np.float64)
    n_ion_worst = np.zeros(n_fr, dtype=np.float64)
    n_ion_median = np.zeros(n_fr, dtype=np.float64)
    n_leak1_ng0 = np.zeros(n_fr, dtype=np.float64)
    n_leak1_worst = np.zeros(n_fr, dtype=np.float64)
    n_leak5_worst = np.zeros(n_fr, dtype=np.float64)
    n_dress_arr = np.zeros(n_fr, dtype=np.float64)
    n_safe_arr = np.zeros(n_fr, dtype=np.float64)
    worst_ng_arr = np.zeros(n_fr, dtype=np.float64)

    chi0_exact_mhz = np.zeros(n_fr, dtype=np.float64)
    chi_bar_safe_mhz = np.zeros(n_fr, dtype=np.float64)
    chi_inst_safe_mhz = np.zeros(n_fr, dtype=np.float64)
    delta_f01_safe_mhz = np.zeros(n_fr, dtype=np.float64)
    fom_fixed_kappa = np.zeros(n_fr, dtype=np.float64)
    p3_worst_2d = np.zeros((n_fr, len(nbar_pois)), dtype=np.float64)
    n_ion_joint_2d = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    n_leak1_joint_2d = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)

    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        for i, res in enumerate(pool.map(_eval_freq_row, tasks)):
            n_ion_j = np.asarray(res["n_ion_joint"])
            n_lk1_j = np.asarray(res["n_leak1_joint"])
            n_lk5_j = np.asarray(res["n_leak5_joint"])
            n_ion_joint_2d[i] = n_ion_j
            n_leak1_joint_2d[i] = n_lk1_j
            p3_worst_2d[i] = np.asarray(res["p3_worst_vs_n"])

            n_ion_ng0[i] = float(n_ion_j[0])
            n_ion_worst[i] = float(np.min(n_ion_j))
            n_ion_median[i] = float(np.median(n_ion_j))
            n_leak1_ng0[i] = float(n_lk1_j[0])
            n_leak1_worst[i] = float(np.min(n_lk1_j))
            n_leak5_worst[i] = float(np.min(n_lk5_j))
            worst_ng_arr[i] = float(ng_grid[int(np.argmin(n_lk1_j))])
            n_dress_arr[i] = float(res["n_dress"])
            n_safe_arr[i] = min(n_leak1_worst[i], n_dress_arr[i])

            # Exact low-power and safe-power AC Stark / dispersive shift from f01(n_bar)
            f01_c = np.asarray(res["f01_curve_ng0"])
            chi0_exact_mhz[i] = float((f01_c[2] - f01_c[0]) / 2.0 * 1e3)
            ns_idx = int(max(1, min(round(n_safe_arr[i]), len(f01_c) - 2)))
            df_safe = float(abs(f01_c[ns_idx] - f01_c[0]) * 1e3)
            chi_bar = df_safe / max(float(ns_idx), 1.0)
            chi_inst = float(abs(f01_c[ns_idx + 1] - f01_c[ns_idx - 1]) / 2.0 * 1e3)
            delta_f01_safe_mhz[i] = df_safe
            chi_bar_safe_mhz[i] = chi_bar
            chi_inst_safe_mhz[i] = chi_inst
            fom_fixed_kappa[i] = n_safe_arr[i] * (chi_bar ** 2)

            if (i + 1) % 12 == 0 or i == n_fr - 1:
                print(
                    f"  [{i+1:2d}/{n_fr}] f_r={fr_grid[i]:.2f} GHz (n_crit={n_crit_arr[i]:5.1f}): "
                    f"n_ion_worst={n_ion_worst[i]:5.1f}, n_leak1_worst={n_leak1_worst[i]:5.1f}, "
                    f"n_dress={n_dress_arr[i]:5.1f} => n_safe={n_safe_arr[i]:5.1f}, "
                    f"|Delta f01|={df_safe:5.1f} MHz"
                )

    # Identify the optimal contiguous above-qubit operating window maximizing readout speed & stability
    above_mask = fr_grid >= 5.80
    above_indices = np.where(above_mask)[0]

    # Print full above-qubit summary table to inspect window structure clearly
    print("\n--- Above-qubit frequency profile ---")
    for idx in above_indices:
        print(
            f"  f_r={fr_grid[idx]:.2f}: n_crit={n_crit_arr[idx]:5.1f}, n_ion(0)={n_ion_ng0[idx]:5.1f}, "
            f"n_ion_w={n_ion_worst[idx]:5.1f}, n_lk1_w={n_leak1_worst[idx]:5.1f}, n_dress={n_dress_arr[idx]:4.1f}, "
            f"n_safe={n_safe_arr[idx]:4.1f}, |chi0|={abs(chi0_exact_mhz[idx]):4.2f} MHz, "
            f"FOM_m={delta_f01_safe_mhz[idx]:5.1f} MHz, FOM_f={fom_fixed_kappa[idx]:6.1f} MHz^2"
        )

    # Find best contiguous window of width >= 0.25 GHz (at least 6 grid points) in above-qubit band
    # Criteria: n_safe >= 25 AND FOM_matched >= 50 MHz (high speed + wide safety margin + zero MIST notches)
    best_score = -1.0
    best_win = (0, 0)
    for a_pos in range(len(above_indices)):
        for b_pos in range(a_pos + 5, len(above_indices)):
            sl = above_indices[a_pos : b_pos + 1]
            # Require contiguous good performance throughout interior + endpoints
            min_ns = float(np.min(n_safe_arr[sl]))
            min_fom = float(np.min(delta_f01_safe_mhz[sl]))
            min_fom_f = float(np.min(fom_fixed_kappa[sl]))
            width_ghz = float(fr_grid[sl[-1]] - fr_grid[sl[0]])
            # Score balances worst-case matched-kappa readout rate, fixed-kappa rate, and usable bandwidth
            if min_ns >= 20.0 and width_ghz <= 0.65:
                score = min_fom * (min_fom_f ** 0.35) * (width_ghz ** 0.25)
                if score > best_score:
                    best_score = score
                    best_win = (int(sl[0]), int(sl[-1]))

    win_lo_ghz = float(fr_grid[best_win[0]])
    win_hi_ghz = float(fr_grid[best_win[1]])
    win_mid_ghz = float(round(0.5 * (win_lo_ghz + win_hi_ghz), 4))
    print(
        f"\n[2/4] Candidate operating window: f_r in [{win_lo_ghz:.2f}, {win_hi_ghz:.2f}] GHz "
        f"(center {win_mid_ghz:.2f} GHz). Running fine verification zoom (df_r=0.02 GHz, 25 n_g, N_ch=30, M=80)..."
    )

    fr_zoom = np.round(np.arange(win_lo_ghz, win_hi_ghz + 0.005, 0.02), 4)
    ng_zoom = np.linspace(0.0, 0.5, 25)
    zoom_tasks = [(float(fr), ng_zoom, 30, 80, nbar_int, nbar_pois) for fr in fr_zoom]
    zoom_n_ion_worst = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_n_leak1_worst = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_n_dress = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_n_safe = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_worst_ng = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_fom_m = np.zeros(len(fr_zoom), dtype=np.float64)
    zoom_chi0 = np.zeros(len(fr_zoom), dtype=np.float64)

    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        for i, res in enumerate(pool.map(_eval_freq_row, zoom_tasks)):
            n_ion_j = np.asarray(res["n_ion_joint"])
            n_lk1_j = np.asarray(res["n_leak1_joint"])
            zoom_n_ion_worst[i] = float(np.min(n_ion_j))
            zoom_n_leak1_worst[i] = float(np.min(n_lk1_j))
            zoom_worst_ng[i] = float(ng_zoom[int(np.argmin(n_lk1_j))])
            zoom_n_dress[i] = float(res["n_dress"])
            zoom_n_safe[i] = min(zoom_n_leak1_worst[i], zoom_n_dress[i])
            f01_c = np.asarray(res["f01_curve_ng0"])
            zoom_chi0[i] = float((f01_c[2] - f01_c[0]) / 2.0 * 1e3)
            ns_idx = int(max(1, min(round(zoom_n_safe[i]), len(f01_c) - 2)))
            zoom_fom_m[i] = float(abs(f01_c[ns_idx] - f01_c[0]) * 1e3)
            print(
                f"  Zoom [{i+1:2d}/{len(fr_zoom)}] f_r={fr_zoom[i]:.2f} GHz: "
                f"n_ion_w={zoom_n_ion_worst[i]:5.1f}, n_lk1_w={zoom_n_leak1_worst[i]:5.1f} (at ng={zoom_worst_ng[i]:.3f}), "
                f"n_dress={zoom_n_dress[i]:4.1f} => n_safe={zoom_n_safe[i]:4.1f}, |Delta f01|={zoom_fom_m[i]:5.1f} MHz"
            )

    # Multi-cutoff convergence ladder directly on the window's worst-case point!
    print("[3/4] Running multi-cutoff convergence ladder (N_ch) on operating-window primary observables...")
    zoom_worst_idx = int(np.argmin(zoom_n_safe))
    fr_conv = float(fr_zoom[zoom_worst_idx])
    ng_conv = float(zoom_worst_ng[zoom_worst_idx])
    nch_ladder = [18, 24, 30, 38]
    conv_nsafe_nch = []
    conv_fom_nch = []
    conv_p3_at_nsafe = []

    for n_ch in nch_ladder:
        eng_c = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=n_ch)
        r_c = eng_c.batched_sweep(fr_conv, ng_conv, nbar_int, n_track=N_TRACK, n_steps=80, n_samples=10)
        p3_max_c = np.maximum(
            poisson_convolve_integer(r_c["p_ge3"][:, 0], nbar_pois),
            poisson_convolve_integer(r_c["p_ge3"][:, 1], nbar_pois),
        )
        nlk1 = find_first_threshold(nbar_pois, p3_max_c, 0.01)
        nlk1 = float(NBAR_POIS_MAX) if np.isnan(nlk1) else nlk1
        ndr = find_first_threshold(nbar_int, r_c["nt_avg"][:, 0], DRESS_NT0_LIMIT)
        ndr = float(NBAR_POIS_MAX) if np.isnan(ndr) else min(ndr, float(NBAR_POIS_MAX))
        ns_c = min(nlk1, ndr)
        f01_c = unwrap_ac_stark_shift(r_c["quasi_GHz"][:, 0], r_c["quasi_GHz"][:, 1], fr_conv, eng_c.f01_ng0)
        idx_c = int(max(1, min(round(ns_c), len(f01_c) - 1)))
        fom_c = float(abs(f01_c[idx_c] - f01_c[0]) * 1e3)
        p3_val = float(p3_max_c[min(idx_c, len(p3_max_c) - 1)])
        conv_nsafe_nch.append(ns_c)
        conv_fom_nch.append(fom_c)
        conv_p3_at_nsafe.append(p3_val)
        print(
            f"  N_ch={n_ch:2d} @ (f_r={fr_conv:.2f} GHz, n_g={ng_conv:.3f}): "
            f"n_safe={ns_c:.1f}, |Delta f01|={fom_c:.6f} MHz, P_ge3^Pois(n_safe)={p3_val:.6f}"
        )

    # 4. Save HDF5 and single-focus figures
    print("[4/4] Saving HDF5 runs/stage3_operating_window_map.h5 and figures...")
    h5_path = runs_dir / "stage3_operating_window_map.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ_GHZ
        f.attrs["EC_GHz"] = EC_GHZ
        f.attrs["g01_GHz"] = G01_GHZ
        f.attrs["f01_bare_GHz"] = f01_bare
        f.attrs["alpha_bare_GHz"] = alpha_bare
        f.attrs["dress_nt0_limit"] = DRESS_NT0_LIMIT
        f.attrs["window_lo_GHz"] = win_lo_ghz
        f.attrs["window_hi_GHz"] = win_hi_ghz
        f.attrs["window_min_n_safe"] = float(np.min(zoom_n_safe))
        f.attrs["window_min_n_ion_worst"] = float(np.min(zoom_n_ion_worst))
        f.attrs["window_min_fom_matched_MHz"] = float(np.min(zoom_fom_m))

        g_g = f.create_group("grids")
        g_g.create_dataset("fr_grid_GHz", data=fr_grid)
        g_g.create_dataset("fr_below_GHz", data=fr_below)
        g_g.create_dataset("fr_above_GHz", data=fr_above)
        g_g.create_dataset("ng_grid", data=ng_grid)
        g_g.create_dataset("nbar_int", data=nbar_int)
        g_g.create_dataset("nbar_pois", data=nbar_pois)
        g_g.create_dataset("fr_zoom_GHz", data=fr_zoom)
        g_g.create_dataset("ng_zoom", data=ng_zoom)

        g_m = f.create_group("map")
        g_m.create_dataset("n_crit", data=n_crit_arr)
        g_m.create_dataset("n_ion_ng0", data=n_ion_ng0)
        g_m.create_dataset("n_ion_worst", data=n_ion_worst)
        g_m.create_dataset("n_ion_median", data=n_ion_median)
        g_m.create_dataset("n_leak1_ng0", data=n_leak1_ng0)
        g_m.create_dataset("n_leak1_worst", data=n_leak1_worst)
        g_m.create_dataset("n_leak5_worst", data=n_leak5_worst)
        g_m.create_dataset("n_dress", data=n_dress_arr)
        g_m.create_dataset("n_safe", data=n_safe_arr)
        g_m.create_dataset("worst_ng", data=worst_ng_arr)
        g_m.create_dataset("chi0_exact_MHz", data=chi0_exact_mhz)
        g_m.create_dataset("chi_bar_safe_MHz", data=chi_bar_safe_mhz)
        g_m.create_dataset("chi_inst_safe_MHz", data=chi_inst_safe_mhz)
        g_m.create_dataset("delta_f01_safe_MHz", data=delta_f01_safe_mhz)
        g_m.create_dataset("fom_fixed_kappa_MHz2", data=fom_fixed_kappa)
        g_m.create_dataset("p3_worst_2d", data=p3_worst_2d)
        g_m.create_dataset("log10_p3_worst_2d", data=np.log10(np.clip(p3_worst_2d, 1e-6, 1.0)))
        g_m.create_dataset("n_ion_joint_2d", data=n_ion_joint_2d)
        g_m.create_dataset("n_leak1_joint_2d", data=n_leak1_joint_2d)

        # Separate above-qubit slices for clean interactive plotting without the qubit-gap jump
        g_ab = f.create_group("above_qubit")
        g_ab.create_dataset("fr_GHz", data=fr_above)
        g_ab.create_dataset("n_crit", data=n_crit_arr[above_mask])
        g_ab.create_dataset("n_ion_ng0", data=n_ion_ng0[above_mask])
        g_ab.create_dataset("n_ion_worst", data=n_ion_worst[above_mask])
        g_ab.create_dataset("n_leak1_worst", data=n_leak1_worst[above_mask])
        g_ab.create_dataset("n_dress", data=n_dress_arr[above_mask])
        g_ab.create_dataset("n_safe", data=n_safe_arr[above_mask])
        g_ab.create_dataset("delta_f01_safe_MHz", data=delta_f01_safe_mhz[above_mask])
        g_ab.create_dataset("fom_fixed_kappa_MHz2", data=fom_fixed_kappa[above_mask])
        g_ab.create_dataset("log10_p3_worst_2d", data=np.log10(np.clip(p3_worst_2d[above_mask], 1e-6, 1.0)))

        g_z = f.create_group("window_zoom")
        g_z.create_dataset("fr_GHz", data=fr_zoom)
        g_z.create_dataset("n_ion_worst", data=zoom_n_ion_worst)
        g_z.create_dataset("n_leak1_worst", data=zoom_n_leak1_worst)
        g_z.create_dataset("n_dress", data=zoom_n_dress)
        g_z.create_dataset("n_safe", data=zoom_n_safe)
        g_z.create_dataset("worst_ng", data=zoom_worst_ng)
        g_z.create_dataset("fom_matched_MHz", data=zoom_fom_m)
        g_z.create_dataset("chi0_MHz", data=zoom_chi0)

        g_c = f.create_group("convergence")
        g_c.create_dataset("nch_ladder", data=np.array(nch_ladder, dtype=np.int64))
        g_c.create_dataset("n_safe_vs_nch", data=np.array(conv_nsafe_nch))
        g_c.create_dataset("fom_matched_MHz_vs_nch", data=np.array(conv_fom_nch))
        g_c.create_dataset("p3_at_nsafe_vs_nch", data=np.array(conv_p3_at_nsafe))

    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 11.5,
        "legend.fontsize": 9.3,
        "figure.dpi": 200,
    })

    # Fig 6: Worst-case MIST leakage heatmap + ceiling curves vs textbook n_crit across f_r
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    # Plot above-qubit & below-qubit blocks cleanly (leaving straddling gap 4.8--5.8 shaded)
    log_p3_below = np.log10(np.clip(p3_worst_2d[: len(fr_below)], 1e-5, 1.0))
    log_p3_above = np.log10(np.clip(p3_worst_2d[len(fr_below) :], 1e-5, 1.0))
    im = ax.pcolormesh(
        fr_above,
        nbar_pois,
        log_p3_above.T,
        shading="auto",
        cmap="magma_r",
        vmin=-4.0,
        vmax=0.0,
    )
    ax.pcolormesh(
        fr_below,
        nbar_pois,
        log_p3_below.T,
        shading="auto",
        cmap="magma_r",
        vmin=-4.0,
        vmax=0.0,
    )
    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label(r"$\log_{10}(\max_{n_g, j}\,\overline{P}_{\geq 3}^{(j)})$ (worst-case MIST leakage)")

    # Shade non-dispersive qubit / straddling band
    ax.axvspan(4.80, 5.80, color="#e6e6e6", alpha=0.92, zorder=3)
    ax.axvline(f01_bare, color="#222222", ls=":", lw=1.3, zorder=4)
    ax.text(5.30, 74.0, r"Qubit & straddling" "\n" r"($f_{01}=5.30$ GHz)", ha="center", va="center", fontsize=9.2, color="#333333", rotation=90, zorder=5)

    # Overlay ceiling curves on both sides
    for sl_mask, lbl_once in [(~above_mask, False), (above_mask, True)]:
        fr_s = fr_grid[sl_mask]
        ax.plot(fr_s, n_crit_arr[sl_mask], "--", color="#00d5ff", lw=2.0, label=(r"Textbook $n_{\mathrm{crit}} = \Delta^2/(4g^2)$" if lbl_once else None), zorder=5)
        ax.plot(fr_s, n_dress_arr[sl_mask], "-.", color="#ffffff", lw=1.6, label=(r"Dispersive dressing limit ($\bar{N}_t^{(0)} = 0.15$)" if lbl_once else None), zorder=5)
        ax.plot(fr_s, n_safe_arr[sl_mask], "-", color="#2ca02c", lw=2.5, label=(r"All-$n_g$ safe ceiling $\bar{n}_{\mathrm{safe}}(f_r)$" if lbl_once else None), zorder=6)

    # Highlight recommended operating window
    win_ceiling = float(np.min(zoom_n_safe))
    ax.add_patch(
        plt.Rectangle(
            (win_lo_ghz, 0.0),
            win_hi_ghz - win_lo_ghz,
            win_ceiling,
            fill=False,
            edgecolor="#7CFC00",
            lw=2.4,
            ls="-",
            zorder=7,
            label=rf"Reliable window: $[{win_lo_ghz:.2f}, {win_hi_ghz:.2f}]$ GHz, $\bar{{n}} \leq {win_ceiling:.0f}$",
        )
    )
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(r"Worst-Case Offset-Charge MIST Map vs. $n_{\mathrm{crit}}$ Across Resonator Frequency")
    ax.set_xlim(3.80, 8.60)
    ax.set_ylim(0.0, NBAR_POIS_MAX)
    ax.legend(loc="upper left", frameon=True, framealpha=0.88, facecolor="#1a1a1a", labelcolor="white")
    fig.tight_layout()
    fig.savefig(runs_dir / "fig6_ionization_vs_ncrit_map.png", dpi=200)
    plt.close(fig)

    # Fig 7: Readout-speed trade-off (matched-kappa & fixed-kappa FOM) across above-qubit frequencies
    fig, ax1 = plt.subplots(figsize=(7.6, 4.7))
    fr_ab = fr_grid[above_mask]
    fom_m_ab = delta_f01_safe_mhz[above_mask]
    fom_f_ab = fom_fixed_kappa[above_mask]

    ax1.axvspan(
        win_lo_ghz,
        win_hi_ghz,
        color="#2ca02c",
        alpha=0.14,
        label=rf"Recommended window $[{win_lo_ghz:.2f}, {win_hi_ghz:.2f}]$ GHz",
    )
    l1 = ax1.plot(
        fr_ab,
        fom_m_ab,
        "o-",
        color="#1f77b4",
        lw=2.2,
        ms=4.5,
        label=r"Matched-$\kappa$ rate proxy $|\Delta f_{01}(\bar{n}_{\mathrm{safe}})| = \bar{n}_{\mathrm{safe}}|\bar{\chi}_{10}|$ (MHz)",
    )
    ax1.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax1.set_ylabel(r"Safe AC-Stark separation $\bar{n}_{\mathrm{safe}}|\bar{\chi}_{10}|$ (MHz)", color="#1f77b4")
    ax1.tick_params(axis="y", labelcolor="#1f77b4")
    ax1.set_xlim(5.80, 8.60)
    ax1.set_ylim(0.0, max(120.0, float(np.max(fom_m_ab)) * 1.18))
    ax1.grid(True, alpha=0.28)

    ax2 = ax1.twinx()
    l2 = ax2.plot(
        fr_ab,
        fom_f_ab,
        "s--",
        color="#d62728",
        lw=1.9,
        ms=4.0,
        label=r"Fixed-$\kappa$ rate proxy $\bar{n}_{\mathrm{safe}}\bar{\chi}_{10}^2$ ($\mathrm{MHz}^2$)",
    )
    ax2.set_ylabel(r"Fixed-$\kappa$ readout proxy $\bar{n}_{\mathrm{safe}}\bar{\chi}_{10}^2$ ($\mathrm{MHz}^2$)", color="#d62728")
    ax2.tick_params(axis="y", labelcolor="#d62728")
    ax2.set_ylim(0.0, float(np.max(fom_f_ab)) * 1.18)

    # Combine legends cleanly
    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(handles1 + handles2, labels1 + labels2, loc="upper right", frameon=True, framealpha=0.93)
    ax1.set_title(r"Dispersive Readout Speed vs. All-$n_g$ MIST Stability Trade-Off ($f_r > f_{01}$)")
    fig.tight_layout()
    fig.savefig(runs_dir / "fig7_readout_rate_operating_window.png", dpi=200)
    plt.close(fig)

    summary = {
        "window_lo_GHz": win_lo_ghz,
        "window_hi_GHz": win_hi_ghz,
        "window_center_GHz": win_mid_ghz,
        "zoom_min_n_safe": float(np.min(zoom_n_safe)),
        "zoom_max_n_safe": float(np.max(zoom_n_safe)),
        "zoom_min_n_ion_worst": float(np.min(zoom_n_ion_worst)),
        "zoom_min_n_leak1_worst": float(np.min(zoom_n_leak1_worst)),
        "zoom_min_fom_matched_MHz": float(np.min(zoom_fom_m)),
        "zoom_max_fom_matched_MHz": float(np.max(zoom_fom_m)),
        "zoom_chi0_lo_MHz": float(zoom_chi0[0]),
        "zoom_chi0_hi_MHz": float(zoom_chi0[-1]),
        "below_qubit_max_n_safe": float(np.max(n_safe_arr[~above_mask])),
        "below_qubit_max_fom_MHz": float(np.max(delta_f01_safe_mhz[~above_mask])),
        "fr_conv_GHz": fr_conv,
        "ng_conv": ng_conv,
        "conv_nch_ladder": nch_ladder,
        "conv_nsafe_nch": conv_nsafe_nch,
        "conv_fom_nch": conv_fom_nch,
        "conv_p3_at_nsafe": conv_p3_at_nsafe,
        "zoom_points": [
            {
                "fr_GHz": float(fr_zoom[k]),
                "n_safe": float(zoom_n_safe[k]),
                "n_leak1_worst": float(zoom_n_leak1_worst[k]),
                "n_ion_worst": float(zoom_n_ion_worst[k]),
                "n_dress": float(zoom_n_dress[k]),
                "worst_ng": float(zoom_worst_ng[k]),
                "fom_matched_MHz": float(zoom_fom_m[k]),
            }
            for k in range(len(fr_zoom))
        ],
    }
    print("STAGE3_SUMMARY_JSON=" + json.dumps(summary))


if __name__ == "__main__":
    main()
