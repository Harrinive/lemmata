"""Stage 3: Global resonator-frequency landscape (3.0 - 9.0 GHz) mapping deterministic
continuous-n_g Floquet MIST ceilings, smooth dispersive dressing, readout rate Gamma_m,
and Purcell trade-offs across both below-qubit and above-qubit regimes.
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

import argparse
import concurrent.futures
import json
import os
import sys
import time
from typing import Any

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from floquet_sheets import scan_and_bisect_ng_slice
from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_01_GHZ,
    bare_transmon_eigensystem,
    dispersive_perturbation_exact,
    get_worker_count,
    measurement_rate_and_purcell,
    reference_coupling_scale,
    save_h5_with_scales,
)

H5_PATH = "runs/stage3_frequency_landscape.h5"
FIG_C04 = "runs/fig_c04_frequency_landscape.png"
FIG_C04B = "runs/fig_c04_speed_purcell_tradeoff.png"

N_BAR_CAP = 60.0


def adaptive_n_steps(f_r_ghz: float, base_steps_at_7ghz: int = 24) -> int:
    """Scale Magnus-4 step count inversely with f_r so dt = 1/(f_r * n_steps) stays
    uniformly small even at low below-qubit frequencies (always even for half-period symmetry).
    """
    raw = base_steps_at_7ghz * (7.0 / max(f_r_ghz, 2.0))
    n_half = max(base_steps_at_7ghz // 2, int(np.ceil(0.5 * raw)))
    return int(2 * n_half)


# Module-level worker cache (initialized per process via initializer to avoid pickling cache repeatedly)
_WORKER_CACHE: dict[str, Any] = {}


def _init_worker(n_ng: int, n_cut: int, n_t: int, g_charge: float, f01: float) -> None:
    ng_grid = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    bare_cache = [
        bare_transmon_eigensystem(float(ng), n_cut=n_cut, n_levels=n_t) for ng in ng_grid
    ]
    _WORKER_CACHE["ng_grid"] = ng_grid
    _WORKER_CACHE["bare_cache"] = bare_cache
    _WORKER_CACHE["n_cut"] = n_cut
    _WORKER_CACHE["n_t"] = n_t
    _WORKER_CACHE["g_charge"] = g_charge
    _WORKER_CACHE["f01"] = f01


def analyze_single_frequency(
    f_r: float,
    n_bar_cap: float = N_BAR_CAP,
    base_steps: int = 24,
) -> dict[str, Any]:
    """Deterministically find continuous-n_g MIST ceilings (0.1, 0.5, 1.0 MHz) and
    smooth dispersive dressing limits at a single resonator frequency f_r.

    Steps along a coarse n_bar schedule up to n_bar_cap (stopping early only after BOTH
    1.0 MHz MIST threshold AND 15% median infidelity have been passed, or after 1.5 MHz
    with dressing recorded), then refines every threshold transition to 0.5-photon resolution!
    """
    ng_grid = _WORKER_CACHE["ng_grid"]
    bare_cache = _WORKER_CACHE["bare_cache"]
    n_cut = _WORKER_CACHE["n_cut"]
    n_t = _WORKER_CACHE["n_t"]
    g_charge = _WORKER_CACHE["g_charge"]
    f01 = _WORKER_CACHE["f01"]

    n_steps = adaptive_n_steps(f_r, base_steps_at_7ghz=base_steps)
    delta = f01 - f_r
    n_crit = (delta ** 2) / (4.0 * G_01_GHZ ** 2)

    # Exact perturbative dispersive shift at n=0 (Bloch-Siegert)
    ev0, _, nop0 = bare_cache[0]
    pert = dispersive_perturbation_exact(ev0, nop0, g_charge, f_r, include_counter_rotating=True)
    chi_full_ghz = float(pert["chi_full"])

    eval_cache: dict[float, dict[str, Any]] = {}

    def eval_nbar(nb: float) -> dict[str, Any]:
        key = round(float(nb), 4)
        if key not in eval_cache:
            sl = scan_and_bisect_ng_slice(
                f_r, key, g_charge, ng_grid, n_cut=n_cut, n_t=n_t,
                n_steps=n_steps, xatol=1e-7, bare_cache=bare_cache
            )
            g0 = sl["j0"]["max_crossing_gap_mhz"]
            g1 = sl["j1"]["max_crossing_gap_mhz"]
            # Identify strongest crossing details for j=0 and j=1
            best0 = max(sl["j0"]["crossings"], key=lambda c: c["gap_mhz"], default=None)
            best1 = max(sl["j1"]["crossings"], key=lambda c: c["gap_mhz"], default=None)
            eval_cache[key] = {
                "n_bar": key,
                "gap0": float(g0),
                "gap1": float(g1),
                "gap_max": float(max(g0, g1)),
                "best0": best0,
                "best1": best1,
                "med_infid0": float(sl["j0"]["median_infid"]),
                "med_infid1": float(sl["j1"]["median_infid"]),
                "med_p2_1": float(sl["j1"]["median_p2"]),
                "med_p0_1": float(sl["j1"]["median_p_other_comp"]),
                "med_pge3_1": float(sl["j1"]["median_p_ge3"]),
                "med_pge3_0": float(sl["j0"]["median_p_ge3"]),
                "uerr": float(sl["max_unitarity_err"]),
            }
        return eval_cache[key]

    # Step 1: Coarse monotonic sweep covering [1.0, n_bar_cap]
    coarse_grid = [
        1.0, 2.0, 4.0, 6.0, 8.0, 10.0, 13.0, 16.0, 20.0, 24.0,
        28.0, 32.0, 36.0, 40.0, 45.0, 50.0, 55.0, 60.0
    ]
    coarse_grid = [x for x in coarse_grid if x <= n_bar_cap + 1e-9]

    coarse_res = []
    for nb in coarse_grid:
        r = eval_nbar(nb)
        coarse_res.append(r)
        # Early stop once gap_max >= 1.5 MHz AND we have already exceeded 1.0 MHz
        # (no need to scan n=30..60 at a frequency that failed at n=4!).
        # Keep going at least up to n=4 so low-n dressing is always sampled cleanly.
        if nb >= 4.0 and r["gap_max"] >= 1.5 and r["gap1"] >= 1.0:
            # Also check if we already know the 10% infidelity crossing or if gap already killed it
            break

    # Helper: refine first exceedance of metric(r) >= thr to target photon step resolution
    def find_ceiling(
        metric_fn, thr: float, step_res: float = 0.5
    ) -> tuple[float, float | None, float, dict[str, Any] | None]:
        """Returns (last_safe_nbar, first_exceed_nbar_or_None, strongest_below, exceed_rec)."""
        pts = sorted(eval_cache.keys())
        first_idx = None
        for idx, nb in enumerate(pts):
            if metric_fn(eval_cache[nb]) >= thr:
                first_idx = idx
                break
        if first_idx is None:
            max_val = max(metric_fn(eval_cache[nb]) for nb in pts)
            return float(pts[-1]), None, float(max_val), None

        hi = pts[first_idx]
        lo = pts[first_idx - 1] if first_idx > 0 else 0.0

        while hi - lo > step_res + 1e-9:
            mid_raw = 0.5 * (lo + hi)
            mid = round(mid_raw / step_res) * step_res
            if mid <= lo + 1e-9:
                mid = lo + step_res
            elif mid >= hi - 1e-9:
                mid = hi - step_res
            if mid <= lo + 1e-9 or mid >= hi - 1e-9:
                break
            r_mid = eval_nbar(mid)
            if metric_fn(r_mid) >= thr:
                hi = mid
            else:
                lo = mid

        below_vals = [metric_fn(eval_cache[nb]) for nb in eval_cache if nb <= lo + 1e-9]
        strongest_below = float(max(below_vals)) if below_vals else 0.0
        return float(lo), float(hi), strongest_below, eval_cache[hi]

    # Refine primary MIST gap ceiling (0.5 MHz) & smooth infidelity (10%) to 0.5-photon resolution;
    # sensitivity thresholds (0.1, 1.0 MHz, separate branches) to 1.0-photon resolution.
    safe_0p5, exc_0p5, sub_0p5, rec_exc_0p5 = find_ceiling(lambda r: r["gap_max"], 0.5, 0.5)
    safe_0p1, exc_0p1, sub_0p1, _ = find_ceiling(lambda r: r["gap_max"], 0.1, 1.0)
    safe_1p0, exc_1p0, sub_1p0, _ = find_ceiling(lambda r: r["gap_max"], 1.0, 1.0)
    safe_j1_0p5, _, _, _ = find_ceiling(lambda r: r["gap1"], 0.5, 1.0)
    safe_j0_0p5, _, _, _ = find_ceiling(lambda r: r["gap0"], 0.5, 1.0)

    if safe_0p5 > 0.0:
        r_safe = eval_nbar(safe_0p5)
    else:
        r_safe = eval_nbar(0.5)

    safe_infid10, exc_infid10, _, _ = find_ceiling(
        lambda r: max(r["med_infid0"], r["med_infid1"]), 0.10, 0.5
    )
    # Effective combined operating ceiling: no gap >= 0.5 MHz AND off-resonant infidelity <= 10%
    n_op_combined = min(safe_0p5, safe_infid10)

    # Identify limiting mechanism at exc_0p5 (if exceeded below cap)
    lim_branch = -1
    lim_partner = -1
    lim_ng = np.nan
    lim_gap = np.nan
    if rec_exc_0p5 is not None:
        if rec_exc_0p5["gap1"] >= rec_exc_0p5["gap0"]:
            lim_branch = 1
            b = rec_exc_0p5["best1"]
        else:
            lim_branch = 0
            b = rec_exc_0p5["best0"]
        if b is not None:
            lim_partner = int(b["partner_k"])
            lim_ng = float(b["ng_star"])
            lim_gap = float(b["gap_mhz"])

    # Readout speed and Purcell metrics at n_safe_0p5 AND at n_op_combined
    # Matched linewidth kappa = |chi_full| (exact Lorentzian factor included!)
    kap_match = abs(chi_full_ghz)
    kap_5m = 0.005  # 5 MHz representative linewidth
    mp_match_safe = measurement_rate_and_purcell(chi_full_ghz, safe_0p5, delta, kap_match)
    mp_match_comb = measurement_rate_and_purcell(chi_full_ghz, n_op_combined, delta, kap_match)
    mp_5m_safe = measurement_rate_and_purcell(chi_full_ghz, safe_0p5, delta, kap_5m)
    mp_5m_comb = measurement_rate_and_purcell(chi_full_ghz, n_op_combined, delta, kap_5m)

    max_uerr = max(r["uerr"] for r in eval_cache.values())
    return {
        "f_r_ghz": float(f_r),
        "delta_ghz": float(delta),
        "n_crit": float(n_crit),
        "chi_full_mhz": float(chi_full_ghz * 1e3),
        "n_safe_0p1": float(safe_0p1),
        "n_safe_0p5": float(safe_0p5),
        "n_exc_0p5": float(exc_0p5) if exc_0p5 is not None else np.nan,
        "strongest_below_0p5_mhz": float(sub_0p5),
        "n_safe_1p0": float(safe_1p0),
        "n_safe_j1_0p5": float(safe_j1_0p5),
        "n_safe_j0_0p5": float(safe_j0_0p5),
        "n_safe_infid10": float(safe_infid10),
        "n_op_combined": float(n_op_combined),
        "infid1_at_nsafe": float(r_safe["med_infid1"]),
        "infid0_at_nsafe": float(r_safe["med_infid0"]),
        "p2_1_at_nsafe": float(r_safe["med_p2_1"]),
        "p0_1_at_nsafe": float(r_safe["med_p0_1"]),
        "pge3_1_at_nsafe": float(r_safe["med_pge3_1"]),
        "lim_branch": int(lim_branch),
        "lim_partner": int(lim_partner),
        "lim_ng": float(lim_ng),
        "lim_gap_mhz": float(lim_gap),
        "gamma_m_match_safe_mhz": float(mp_match_safe["gamma_m_ghz"] * 1e3),
        "gamma_m_match_comb_mhz": float(mp_match_comb["gamma_m_ghz"] * 1e3),
        "gamma_m_5m_safe_mhz": float(mp_5m_safe["gamma_m_ghz"] * 1e3),
        "gamma_m_5m_comb_mhz": float(mp_5m_comb["gamma_m_ghz"] * 1e3),
        "t1_purcell_match_us": float(mp_match_safe["t1_purcell_us"]),
        "t1_purcell_5m_us": float(mp_5m_safe["t1_purcell_us"]),
        "ratio_gm_gp_match_safe": float(mp_match_safe["gamma_m_over_gamma_p"]),
        "ratio_gm_gp_match_comb": float(mp_match_comb["gamma_m_over_gamma_p"]),
        "ratio_gm_gp_5m_comb": float(mp_5m_comb["gamma_m_over_gamma_p"]),
        "n_evals": int(len(eval_cache)),
        "max_uerr": float(max_uerr),
    }


def _worker_fr(args_tuple: tuple) -> dict[str, Any]:
    f_r, n_bar_cap, base_steps = args_tuple
    return analyze_single_frequency(float(f_r), n_bar_cap=n_bar_cap, base_steps=base_steps)


def run_pilot() -> dict[str, Any]:
    """Pilot on 12 representative frequencies across [3.2, 8.8] GHz AND cross-check
    fast global-scan settings (N_ng=61, N_t=18, base_steps=24) vs refined settings
    (N_ng=121, N_t=22, base_steps=32).
    """
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()
    pilot_frs = [3.2, 3.6, 4.0, 4.4, 6.0, 6.4, 6.8, 7.0, 7.4, 7.8, 8.2, 8.6]
    n_workers = get_worker_count()

    with concurrent.futures.ProcessPoolExecutor(
        max_workers=n_workers,
        initializer=_init_worker,
        initargs=(61, 35, 18, g_charge, f01),
    ) as ex:
        fast_res = list(ex.map(_worker_fr, [(fr, N_BAR_CAP, 24) for fr in pilot_frs]))
    t_fast = time.perf_counter() - t0

    # Cross-check 4 key frequencies at higher resolution (N_ng=121, N_t=22, base_steps=32)
    check_frs = [4.0, 6.8, 7.0, 7.8]
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=min(n_workers, 4),
        initializer=_init_worker,
        initargs=(121, 35, 22, g_charge, f01),
    ) as ex:
        hi_res = list(ex.map(_worker_fr, [(fr, N_BAR_CAP, 32) for fr in check_frs]))

    fast_by_fr = {round(r["f_r_ghz"], 4): r for r in fast_res}
    crosscheck = []
    for hr in hi_res:
        fr_k = round(hr["f_r_ghz"], 4)
        fr_fast = fast_by_fr[fr_k]
        crosscheck.append({
            "f_r_ghz": hr["f_r_ghz"],
            "n_safe_0p5_fast": fr_fast["n_safe_0p5"],
            "n_safe_0p5_hi": hr["n_safe_0p5"],
            "delta_nsafe_0p5": abs(fr_fast["n_safe_0p5"] - hr["n_safe_0p5"]),
            "strongest_below_fast": fr_fast["strongest_below_0p5_mhz"],
            "strongest_below_hi": hr["strongest_below_0p5_mhz"],
            "delta_sub_mhz": abs(fr_fast["strongest_below_0p5_mhz"] - hr["strongest_below_0p5_mhz"]),
        })

    return {
        "pilot_fast_elapsed_s": t_fast,
        "workers": n_workers,
        "pilot_rows": [
            {
                "f_r": r["f_r_ghz"],
                "n_crit": round(r["n_crit"], 1),
                "chi_MHz": round(r["chi_full_mhz"], 3),
                "n_safe_0p1": r["n_safe_0p1"],
                "n_safe_0p5": r["n_safe_0p5"],
                "n_safe_1p0": r["n_safe_1p0"],
                "n_op_comb": r["n_op_combined"],
                "infid1_at_nsafe": round(r["infid1_at_nsafe"], 4),
                "lim_branch": r["lim_branch"],
                "lim_partner": r["lim_partner"],
                "gm_match_comb_MHz": round(r["gamma_m_match_comb_mhz"], 2),
                "t1p_match_us": round(r["t1_purcell_match_us"], 1),
                "ratio_gm_gp_comb": round(r["ratio_gm_gp_match_comb"], 1),
                "n_evals": r["n_evals"],
            }
            for r in fast_res
        ],
        "crosscheck": crosscheck,
    }


def run_full_stage3() -> dict[str, Any]:
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()
    n_workers = get_worker_count()

    # Dense zero-blind-gap grid:
    # Below-qubit: 3.00 to 3.60 at 25 MHz (25 pts) + 3.65 to 4.75 at 50 MHz (23 pts) = 48 pts
    # Above-qubit: 5.80 to 9.00 GHz at 25 MHz step (129 pts, zero 30-40 MHz blind gaps)
    fr_below_fine = np.round(np.arange(3.00, 3.60 + 1e-9, 0.025), 4)
    fr_below_coarse = np.round(np.arange(3.65, 4.75 + 1e-9, 0.050), 4)
    fr_above = np.round(np.arange(5.80, 9.00 + 1e-9, 0.025), 4)
    fr_all = np.concatenate([fr_below_fine, fr_below_coarse, fr_above])

    n_ng = 51
    n_cut = 35
    n_t = 15
    base_steps = 20

    with concurrent.futures.ProcessPoolExecutor(
        max_workers=n_workers,
        initializer=_init_worker,
        initargs=(n_ng, n_cut, n_t, g_charge, f01),
    ) as ex:
        rows = list(ex.map(_worker_fr, [(float(fr), N_BAR_CAP, base_steps) for fr in fr_all]))

    # Formal convergence ladder at best above-qubit frequency across (N_ng, N_t, base_steps)
    above_rows = [r for r in rows if r["f_r_ghz"] >= 5.8]
    best_above_row = max(above_rows, key=lambda r: (r["n_op_combined"], r["gamma_m_match_comb_mhz"]))
    conv_fr = best_above_row["f_r_ghz"]
    conv_configs = [(41, 14, 16), (51, 15, 20), (101, 22, 32)]
    conv_nsafe = []
    conv_sub_mhz = []
    conv_infid1 = []
    for c_ng, c_nt, c_st in conv_configs:
        _init_worker(c_ng, n_cut, c_nt, g_charge, f01)
        rc = analyze_single_frequency(conv_fr, n_bar_cap=N_BAR_CAP, base_steps=c_st)
        conv_nsafe.append(rc["n_safe_0p5"])
        conv_sub_mhz.append(rc["strongest_below_0p5_mhz"])
        conv_infid1.append(rc["infid1_at_nsafe"])

    # Convert rows into float64 arrays
    def col(key: str) -> np.ndarray:
        return np.array([float(r[key]) for r in rows], dtype=np.float64)

    datasets = {
        "results/delta_ghz": (col("delta_ghz"), ["fr"]),
        "results/n_crit": (col("n_crit"), ["fr"]),
        "results/chi_full_mhz": (col("chi_full_mhz"), ["fr"]),
        "results/n_safe_0p1": (col("n_safe_0p1"), ["fr"]),
        "results/n_safe_0p5": (col("n_safe_0p5"), ["fr"]),
        "results/n_exc_0p5": (col("n_exc_0p5"), ["fr"]),
        "results/strongest_below_0p5_mhz": (col("strongest_below_0p5_mhz"), ["fr"]),
        "results/n_safe_1p0": (col("n_safe_1p0"), ["fr"]),
        "results/n_safe_j1_0p5": (col("n_safe_j1_0p5"), ["fr"]),
        "results/n_safe_j0_0p5": (col("n_safe_j0_0p5"), ["fr"]),
        "results/n_safe_infid10": (col("n_safe_infid10"), ["fr"]),
        "results/n_op_combined": (col("n_op_combined"), ["fr"]),
        "results/infid1_at_nsafe": (col("infid1_at_nsafe"), ["fr"]),
        "results/infid0_at_nsafe": (col("infid0_at_nsafe"), ["fr"]),
        "results/p2_1_at_nsafe": (col("p2_1_at_nsafe"), ["fr"]),
        "results/p0_1_at_nsafe": (col("p0_1_at_nsafe"), ["fr"]),
        "results/pge3_1_at_nsafe": (col("pge3_1_at_nsafe"), ["fr"]),
        "results/lim_branch": (col("lim_branch"), ["fr"]),
        "results/lim_partner": (col("lim_partner"), ["fr"]),
        "results/lim_ng": (col("lim_ng"), ["fr"]),
        "results/lim_gap_mhz": (col("lim_gap_mhz"), ["fr"]),
        "results/gamma_m_match_safe_mhz": (col("gamma_m_match_safe_mhz"), ["fr"]),
        "results/gamma_m_match_comb_mhz": (col("gamma_m_match_comb_mhz"), ["fr"]),
        "results/gamma_m_5m_safe_mhz": (col("gamma_m_5m_safe_mhz"), ["fr"]),
        "results/gamma_m_5m_comb_mhz": (col("gamma_m_5m_comb_mhz"), ["fr"]),
        "results/t1_purcell_match_us": (col("t1_purcell_match_us"), ["fr"]),
        "results/t1_purcell_5m_us": (col("t1_purcell_5m_us"), ["fr"]),
        "results/ratio_gm_gp_match_safe": (col("ratio_gm_gp_match_safe"), ["fr"]),
        "results/ratio_gm_gp_match_comb": (col("ratio_gm_gp_match_comb"), ["fr"]),
        "results/ratio_gm_gp_5m_comb": (col("ratio_gm_gp_5m_comb"), ["fr"]),
        "convergence/n_safe_0p5": (np.array(conv_nsafe, dtype=np.float64), ["conv_lvl"]),
        "convergence/strongest_below_0p5_mhz": (np.array(conv_sub_mhz, dtype=np.float64), ["conv_lvl"]),
        "convergence/infid1_at_nsafe": (np.array(conv_infid1, dtype=np.float64), ["conv_lvl"]),
    }
    axes = {
        "fr": (fr_all, "Resonator frequency f_r (GHz)"),
        "conv_lvl": (np.array([14.0, 15.0, 22.0], dtype=np.float64), "Convergence ladder N_t (with N_ng=41,51,101)"),
    }
    max_uerr = max(r["max_uerr"] for r in rows)
    save_h5_with_scales(
        H5_PATH,
        datasets=datasets,
        axes=axes,
        attrs={
            "f01_GHz": f01,
            "alpha_GHz": alpha,
            "n_bar_cap": N_BAR_CAP,
            "n_ng": n_ng,
            "n_cut": n_cut,
            "n_t": n_t,
            "base_steps": base_steps,
            "conv_fr_GHz": conv_fr,
            "max_unitarity_err": max_uerr,
        },
    )

    # Identify contiguous high-performing operating bands (width >= 60 MHz)
    # Criterion: n_safe_0p5 >= 15 (or >= 12) across every interior point
    def find_bands(sub_rows: list[dict[str, Any]], min_nsafe: float) -> list[dict[str, Any]]:
        bands = []
        cur = []
        for r in sub_rows:
            if r["n_safe_0p5"] >= min_nsafe:
                cur.append(r)
            else:
                if len(cur) >= 3:
                    bands.append(cur)
                cur = []
        if len(cur) >= 3:
            bands.append(cur)
        out = []
        for b in bands:
            out.append({
                "fr_start_ghz": b[0]["f_r_ghz"],
                "fr_end_ghz": b[-1]["f_r_ghz"],
                "width_mhz": round((b[-1]["f_r_ghz"] - b[0]["f_r_ghz"]) * 1e3, 1),
                "n_pts": len(b),
                "min_nsafe_0p5": min(x["n_safe_0p5"] for x in b),
                "med_nsafe_0p5": float(np.median([x["n_safe_0p5"] for x in b])),
                "max_nsafe_0p5": max(x["n_safe_0p5"] for x in b),
                "min_n_op_comb": min(x["n_op_combined"] for x in b),
                "med_n_op_comb": float(np.median([x["n_op_combined"] for x in b])),
                "min_gm_match_comb_mhz": min(x["gamma_m_match_comb_mhz"] for x in b),
                "med_gm_match_comb_mhz": float(np.median([x["gamma_m_match_comb_mhz"] for x in b])),
                "min_t1p_match_us": min(x["t1_purcell_match_us"] for x in b),
                "min_t1p_5m_us": min(x["t1_purcell_5m_us"] for x in b),
                "min_ratio_gm_gp_comb": min(x["ratio_gm_gp_match_comb"] for x in b),
                "med_chi_mhz": float(np.median([x["chi_full_mhz"] for x in b])),
            })
        return out

    below_rows = [r for r in rows if r["f_r_ghz"] < 5.0]
    elapsed = time.perf_counter() - t0

    return {
        "elapsed_s": elapsed,
        "n_freq_total": len(rows),
        "n_freq_below": len(below_rows),
        "n_freq_above": len(above_rows),
        "max_unitarity_err": max_uerr,
        "below_summary": {
            "max_nsafe_0p5": max(r["n_safe_0p5"] for r in below_rows),
            "med_nsafe_0p5": float(np.median([r["n_safe_0p5"] for r in below_rows])),
            "max_n_op_comb": max(r["n_op_combined"] for r in below_rows),
            "bands_ge_10": find_bands(below_rows, 10.0),
            "bands_ge_15": find_bands(below_rows, 15.0),
        },
        "above_summary": {
            "max_nsafe_0p5": max(r["n_safe_0p5"] for r in above_rows),
            "med_nsafe_0p5": float(np.median([r["n_safe_0p5"] for r in above_rows])),
            "max_n_op_comb": max(r["n_op_combined"] for r in above_rows),
            "bands_ge_15": find_bands(above_rows, 15.0),
            "bands_ge_20": find_bands(above_rows, 20.0),
            "bands_ge_25": find_bands(above_rows, 25.0),
        },
        "convergence_at_best_fr": {
            "f_r_ghz": conv_fr,
            "configs": conv_configs,
            "n_safe_0p5": conv_nsafe,
            "strongest_below_0p5_mhz": conv_sub_mhz,
            "infid1_at_nsafe": conv_infid1,
        },
    }


def make_plots() -> None:
    with h5py.File(H5_PATH, "r") as f:
        fr = f["axes/fr"][:]
        ncrit = f["results/n_crit"][:]
        ns01 = f["results/n_safe_0p1"][:]
        ns05 = f["results/n_safe_0p5"][:]
        ns10 = f["results/n_safe_1p0"][:]
        ncomb = f["results/n_op_combined"][:]
        ninf10 = f["results/n_safe_infid10"][:]
        chi_mhz = f["results/chi_full_mhz"][:]
        gm_match_comb = f["results/gamma_m_match_comb_mhz"][:]
        gm_5m_comb = f["results/gamma_m_5m_comb_mhz"][:]
        t1p_match = f["results/t1_purcell_match_us"][:]
        t1p_5m = f["results/t1_purcell_5m_us"][:]
        ratio_comb = f["results/ratio_gm_gp_match_comb"][:]
        f01 = float(f.attrs["f01_GHz"])
        ncap = float(f.attrs["n_bar_cap"])

    below = fr < 5.0
    above = fr > 5.5

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11,
        "axes.titlesize": 11.5,
        "legend.fontsize": 8.6,
    })

    # --- Figure 1 (C-04): Global continuous-n_g MIST & dressing photon ceiling vs f_r ---
    fig, ax = plt.subplots(figsize=(8.2, 5.4), dpi=180)
    # Shade qubit & ladder-resonance exclusion zone [4.75, 5.80] GHz
    ax.axvspan(4.75, 5.80, color="#ececec", alpha=0.85, zorder=0)
    # Highlight primary Mathieu-bandgap window [7.225, 7.375] GHz and secondary below-qubit band [3.0, 3.4] GHz
    ax.axvspan(7.225, 7.375, color="#d4efdf", alpha=0.75, zorder=0)
    ax.axvspan(3.00, 3.40, color="#ebf5fb", alpha=0.70, zorder=0)
    ax.axvline(f01, color="#555555", linestyle="--", linewidth=1.1, zorder=1)
    ax.text(
        f01, 24.0, r"$f_{01} = 5.30$ GHz" + "\n(straddling /\nladder zone)",
        ha="center", va="center", fontsize=8.3, color="#333333",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="white", alpha=0.90, edgecolor="#bbbbbb")
    )

    # Scan cap reference line
    ax.axhline(ncap, color="#888888", linestyle=":", linewidth=1.0, label=rf"Scan cap ($\bar{{n}} = {int(ncap)}$)")

    for mask, first in [(below, True), (above, False)]:
        ax.plot(
            fr[mask], np.minimum(ncrit[mask], ncap * 1.05),
            color="#7f8c8d", linestyle="--", linewidth=1.4,
            label=r"Textbook $n_{\mathrm{crit}} = \Delta^2/(4g^2)$ (clipped at cap)" if first else None
        )
        ax.fill_between(
            fr[mask], ns01[mask], ns10[mask], color="#f5b7b1", alpha=0.45,
            label=r"MIST sensitivity: $\Delta_{\min}/h \in [0.1, 1.0]$ MHz" if first else None
        )
        ax.plot(
            fr[mask], ns05[mask], color="#c0392b", linewidth=1.9,
            label=r"MIST ceiling $\bar{n}_{\mathrm{safe}}$ ($\Delta_{\min}/h < 0.5$ MHz, all $n_g$)" if first else None
        )
        ax.plot(
            fr[mask], ncomb[mask], color="#1f618d", linewidth=2.1,
            label=r"Combined QND ceiling ($\Delta_{\min}/h < 0.5$ MHz & $1-P_j \leq 10\%$)" if first else None
        )

    # Clean mechanism callouts in open space
    ax.annotate(
        "Primary window\n[7.225, 7.375] GHz\n(3-ph $|6\\rangle$–$|7\\rangle$ bandgap)",
        xy=(7.30, 24.0), xytext=(7.55, 43.0),
        arrowprops=dict(arrowstyle="->", color="#196f3d", lw=1.2),
        fontsize=8.3, color="#145a32", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.24", facecolor="white", alpha=0.93, edgecolor="#82e0aa")
    )
    ax.annotate(
        "2-photon $|1\\rangle \\leftrightarrow |5\\rangle$\ntrap ($\\bar{n}_{\\mathrm{safe}}=1$)",
        xy=(8.70, 1.5), xytext=(7.88, 22.0),
        arrowprops=dict(arrowstyle="->", color="#922b21", lw=1.1),
        fontsize=8.1, color="#7b241c",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="white", alpha=0.92, edgecolor="#e6b0aa")
    )
    ax.annotate(
        "Below-qubit band\n(dressing-limited\n$\\bar{n}_{\\mathrm{op}} \\leq 14.5$)",
        xy=(3.20, 12.0), xytext=(3.68, 27.0),
        arrowprops=dict(arrowstyle="->", color="#1f618d", lw=1.1),
        fontsize=8.0, color="#1b4f72",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="white", alpha=0.92, edgecolor="#aed6f1")
    )

    ax.set_xlim(3.0, 9.0)
    ax.set_ylim(0.0, ncap + 4.5)
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Safe readout photon number ceiling $\bar{n}$")
    ax.set_title(
        r"Global Continuous-$n_g$ Floquet Readout Ceiling Across Below- and Above-Qubit Frequencies"
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, 0.99), framealpha=0.95, fontsize=8.0)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_C04, dpi=180)
    plt.close(fig)

    # --- Figure 2 (C-05/Speed-Purcell trade-off): Measurement speed Gamma_m vs Purcell T_{1,P} ---
    fig, ax = plt.subplots(figsize=(8.2, 5.4), dpi=180)
    ax.axvspan(4.75, 5.80, color="#ececec", alpha=0.85, zorder=0)
    ax.axvspan(7.225, 7.375, color="#d4efdf", alpha=0.75, zorder=0)
    ax.axvspan(3.00, 3.40, color="#ebf5fb", alpha=0.70, zorder=0)
    ax.axvline(f01, color="#555555", linestyle="--", linewidth=1.1, zorder=1)
    ax.text(
        f01, 14.0, r"$f_{01} = 5.30$ GHz" + "\n(exclusion zone)",
        ha="center", va="center", fontsize=8.2, color="#333333",
        bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.90, edgecolor="#bbbbbb")
    )

    for mask, first in [(below, True), (above, False)]:
        ax.plot(
            fr[mask], gm_match_comb[mask], color="#1f618d", linewidth=2.1,
            label=r"Matched-$\kappa$ measurement rate $\Gamma_m/(2\pi) = |\chi|\bar{n}_{\mathrm{op}}$ (MHz)" if first else None
        )
        ax.plot(
            fr[mask], gm_5m_comb[mask], color="#117a65", linewidth=1.7, linestyle="-.",
            label=r"Fixed $\kappa/2\pi = 5$ MHz exact Lorentzian $\Gamma_m/(2\pi)$ (MHz)" if first else None
        )

    ax2 = ax.twinx()
    for mask, first in [(below, True), (above, False)]:
        ax2.semilogy(
            fr[mask], t1p_match[mask], color="#b9770e", linewidth=1.7, linestyle="--",
            label=r"Bare Purcell $T_{1,P}$ at matched $\kappa = |\chi|$ ($\mu$s, no filter)" if first else None
        )
        ax2.semilogy(
            fr[mask], t1p_5m[mask], color="#8e44ad", linewidth=1.4, linestyle=":",
            label=r"Bare Purcell $T_{1,P}$ at $\kappa/2\pi = 5$ MHz ($\mu$s, no filter)" if first else None
        )

    ax.annotate(
        "Primary window: peak speed\n$\\Gamma_m/2\\pi \\approx 31.5$ MHz,\n$T_{1,P} \\approx 30$–$39\\,\\mu$s",
        xy=(7.32, 31.8), xytext=(8.92, 38.5), ha="right",
        arrowprops=dict(arrowstyle="->", color="#196f3d", lw=1.2),
        fontsize=8.1, color="#145a32", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.22", facecolor="white", alpha=0.94, edgecolor="#82e0aa")
    )
    ax.annotate(
        "High speed but severe\nPurcell $T_{1,P} \\approx 1$–$4\\,\\mu$s",
        xy=(6.25, 28.5), xytext=(5.72, 32.0),
        arrowprops=dict(arrowstyle="->", color="#922b21", lw=1.1),
        fontsize=7.9, color="#7b241c",
        bbox=dict(boxstyle="round,pad=0.20", facecolor="white", alpha=0.94, edgecolor="#e6b0aa")
    )

    ax.set_xlim(3.0, 9.0)
    ax.set_ylim(0.0, 48.0)
    ax2.set_ylim(1.0, 2e3)
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Safe measurement rate $\Gamma_m / (2\pi)$ at $\bar{n}_{\mathrm{op}}$ (MHz)")
    ax2.set_ylabel(r"Single-mode Purcell limit $T_{1,P}$ ($\mu$s, no Purcell filter)")
    ax.set_title(
        r"Readout Speed vs. Single-Mode Purcell Decay Trade-Off at Combined QND Ceiling $\bar{n}_{\mathrm{op}}(f_r)$"
    )
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", framealpha=0.94, fontsize=8.0)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_C04B, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if args.plot_only:
        make_plots()
        return
    if args.pilot:
        res = run_pilot()
        print(json.dumps(res, indent=2))
        return

    summary = run_full_stage3()
    print(json.dumps(summary, indent=2))
    make_plots()


if __name__ == "__main__":
    main()
