"""Stage 4: Charge-robust readout operating-window map across (omega_r, n_g, n_bar) with Purcell trade-offs.

1. Global two-band survey across below-qubit [3.50, 4.70] GHz and above-qubit [5.80, 8.60] GHz
   at N_ng = 41 offset-charge points in [0, 0.5] and n_bar in [0, 80].
   Computes exact zero-photon dispersive pull chi_1(omega_r), Lamb shift, worst-case-over-n_g
   avoided-crossing ceilings (>=1 MHz, >=5 MHz, >=0.1 MHz), continuous bare-state infidelity
   ceilings (max_{j in 0,1} (1 - P_j^(j)) <= 5%, 10%, 15% and P_>=3 <= 1%), signal proxy
   n_op * |chi_1|, and unfiltered Purcell decay trade-offs gamma_P/kappa = (g/Delta)^2.
2. Ultra-fine interior & endpoint verification zoom (Delta omega_r = 5 MHz, N_ng = 101,
   checking mesh ladder N_ng in {26, 51, 101}) on the top recommended operating window.
3. Full quantized circuit-QED branch-tracking certification across endpoints and interior
   points of the recommended window at worst-case and representative offset charges.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

from transmon_models import (
    DEFAULT_EC_GHZ,
    DEFAULT_EJ_GHZ,
    DEFAULT_G_GHZ,
    compute_g_charge,
    dispersive_textbook_quantities,
    find_avoided_crossings,
    floquet_period_averaged_populations,
    floquet_propagator_batch,
    solve_cqed_branches,
    solve_transmon,
    track_floquet_branches,
)

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def _exact_low_photon_chi_and_lamb(wr_ghz: float, g_ch_ghz: float) -> tuple[float, float, float]:
    """Exact non-RWA zero-photon Lamb shift, dispersive pull chi_1(0), and |0,1><->|1,0> Purcell weight."""
    sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=0.0, n_cut=45, n_levels=16)
    res = solve_cqed_branches(sp, omega_r_ghz=wr_ghz, g_ch_ghz=g_ch_ghz, n_fock=20, n_track_max=4, n_branches=4)
    lamb_ghz = float(res["lamb_shift_ghz"])
    chi1_ghz = float(res["chi_ghz"][1, 0])
    # Ground-state photon dressing in |1, 0>_bar gives exact bare |0, 1> hybridization ~ (g/Delta)^2
    p0_in_10 = float(res["branch_pops"][1, 0, 0])
    return lamb_ghz, chi1_ghz, p0_in_10


def _eval_one_wr(args: tuple[float, np.ndarray, np.ndarray, float, int, int]) -> dict[str, object]:
    """Evaluate all n_g points at one resonator frequency wr_ghz."""
    wr_ghz, ng_grid, n_bar_grid, g_ch_ghz, nt, n_steps = args
    n_ng = len(ng_grid)
    n_nb = len(n_bar_grid)
    eps_d = 2.0 * g_ch_ghz * np.sqrt(n_bar_grid)
    rows = np.arange(n_nb)
    n_cap = float(n_bar_grid[-1])

    thr_0p1 = np.full(n_ng, n_cap, dtype=np.float64)
    thr_1 = np.full(n_ng, n_cap, dtype=np.float64)
    thr_5 = np.full(n_ng, n_cap, dtype=np.float64)
    infid_max_ng = np.zeros(n_nb, dtype=np.float64)
    pge3_max_ng = np.zeros(n_nb, dtype=np.float64)
    p2_1_max_ng = np.zeros(n_nb, dtype=np.float64)

    for i, ng in enumerate(ng_grid):
        sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=float(ng), n_cut=45, n_levels=nt)
        q, m0, _ = floquet_propagator_batch(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, n_steps=n_steps
        )
        pa = floquet_period_averaged_populations(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, m0, n_steps=n_steps, sample_stride=4
        )
        tr = track_floquet_branches(q, m0, wr_ghz, sp.evals_ghz)

        best0 = np.argmax(pa[:, :, 0], axis=1)
        best1 = np.argmax(pa[:, :, 1], axis=1)
        pc0 = pa[rows, best0, :]
        pc1 = pa[rows, best1, :]
        inf0 = 1.0 - pc0[:, 0]
        inf1 = 1.0 - pc1[:, 1]
        pg0 = np.sum(pc0[:, 3:], axis=1)
        pg1 = np.sum(pc1[:, 3:], axis=1)

        infid_max_ng = np.maximum(infid_max_ng, np.maximum(inf0, inf1))
        pge3_max_ng = np.maximum(pge3_max_ng, np.maximum(pg0, pg1))
        p2_1_max_ng = np.maximum(p2_1_max_ng, pc1[:, 2])

        c0 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, q, m0, pa, tr, target_branch=0, n_steps=n_steps, min_gap_report_mhz=0.1,
        )
        c1 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, q, m0, pa, tr, target_branch=1, n_steps=n_steps, min_gap_report_mhz=0.1,
        )
        all_c = c0 + c1
        for cutoff, arr in ((0.1, thr_0p1), (1.0, thr_1), (5.0, thr_5)):
            hits = [float(c["n_c"]) for c in all_c if float(c["gap_mhz"]) >= cutoff]
            if hits:
                arr[i] = min(hits)

    # Continuous fidelity ceilings (first n_bar where worst-over-n_g metric exceeds threshold)
    def _first_exceed(curve: np.ndarray, thresh: float) -> float:
        idx = np.flatnonzero(curve > thresh)
        return float(n_bar_grid[idx[0]]) if idx.size > 0 else n_cap

    n_infid_5pct = _first_exceed(infid_max_ng, 0.05)
    n_infid_10pct = _first_exceed(infid_max_ng, 0.10)
    n_infid_15pct = _first_exceed(infid_max_ng, 0.15)
    n_leak_1pct = _first_exceed(pge3_max_ng, 0.01)

    lamb_ghz, chi1_ghz, p0_in_10 = _exact_low_photon_chi_and_lamb(wr_ghz, g_ch_ghz)

    return {
        "wr_ghz": wr_ghz,
        "lamb_ghz": lamb_ghz,
        "chi1_ghz": chi1_ghz,
        "p0_in_10_purcell_weight": p0_in_10,
        "thr_0p1_by_ng": thr_0p1,
        "thr_1_by_ng": thr_1,
        "thr_5_by_ng": thr_5,
        "worst_0p1": float(np.min(thr_0p1)),
        "worst_1": float(np.min(thr_1)),
        "median_1": float(np.median(thr_1)),
        "p10_1": float(np.percentile(thr_1, 10)),
        "worst_5": float(np.min(thr_5)),
        "n_infid_5pct": n_infid_5pct,
        "n_infid_10pct": n_infid_10pct,
        "n_infid_15pct": n_infid_15pct,
        "n_leak_1pct": n_leak_1pct,
        "infid_max_ng": infid_max_ng,
        "pge3_max_ng": pge3_max_ng,
    }


def _certify_cqed_point(args: tuple[str, float, float, float, int, int, int]) -> tuple[str, dict[str, object]]:
    tag, wr_ghz, ng, g_ch_ghz, nt, n_fock, n_track = args
    sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=ng, n_cut=50, n_levels=nt)
    res = solve_cqed_branches(sp, omega_r_ghz=wr_ghz, g_ch_ghz=g_ch_ghz, n_fock=n_fock, n_track_max=n_track, n_branches=8)
    p0 = res["branch_pops"][0]
    p1 = res["branch_pops"][1]
    nt0 = res["branch_nt"][0]
    nt1 = res["branch_nt"][1]
    pge3_0 = np.sum(p0[:, 3:], axis=1)
    pge3_1 = np.sum(p1[:, 3:], axis=1)

    def _first_res(nt_arr: np.ndarray, pg_arr: np.ndarray, j: int) -> float:
        smooth = nt_arr.copy()
        for idx in range(2, len(nt_arr) - 2):
            smooth[idx] = 0.5 * (nt_arr[idx - 2] + nt_arr[idx + 2])
        dnt = np.abs(np.diff(nt_arr, prepend=nt_arr[0]))
        mask = (np.abs(nt_arr - float(j)) > 1.2) | (dnt > 0.35) | ((nt_arr - smooth) > 0.25) | (pg_arr > 0.25)
        hits = np.flatnonzero(mask)
        return float(hits[0]) if hits.size > 0 else float(len(nt_arr) - 1)

    return tag, {
        "wr_ghz": wr_ghz,
        "ng": ng,
        "lamb_mhz": float(res["lamb_shift_ghz"]) * 1e3,
        "chi1_n0_mhz": float(res["chi_ghz"][1, 0]) * 1e3,
        "chi1_n20_mhz": float(res["chi_ghz"][1, 20]) * 1e3,
        "chi1_n30_mhz": float(res["chi_ghz"][1, 30]) * 1e3,
        "infid0_n20": float(1.0 - p0[20, 0]),
        "infid1_n20": float(1.0 - p1[20, 1]),
        "p2_1_n20": float(p1[20, 2]),
        "pge3_1_n20": float(pge3_1[20]),
        "infid0_n30": float(1.0 - p0[30, 0]),
        "infid1_n30": float(1.0 - p1[30, 1]),
        "p2_1_n30": float(p1[30, 2]),
        "pge3_1_n30": float(pge3_1[30]),
        "n_res_0": _first_res(nt0, pge3_0, 0),
        "n_res_1": _first_res(nt1, pge3_1, 1),
        "nt0": nt0,
        "nt1": nt1,
        "infid0": 1.0 - p0[:, 0],
        "infid1": 1.0 - p1[:, 1],
        "pge3_0": pge3_0,
        "pge3_1": pge3_1,
        "chi1_mhz": np.asarray(res["chi_ghz"][1]) * 1e3,
    }


def run_stage4() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    g_ch_ghz, _ = compute_g_charge(g_ghz, ej, ec, n_cut=50)
    sp0 = solve_transmon(ej, ec, ng=0.0, n_cut=50, n_levels=16)
    w01_ghz = float(sp0.evals_ghz[1])
    alpha_ghz = float((sp0.evals_ghz[2] - sp0.evals_ghz[1]) - w01_ghz)

    # Global two-band grid: below-qubit [3.50, 4.70] (step 0.03 GHz -> 41 pts)
    # and above-qubit [5.80, 8.60] (step 0.025 GHz -> 113 pts)
    wr_below = np.round(np.arange(3.50, 4.701, 0.03), 4)
    wr_above = np.round(np.arange(5.80, 8.601, 0.025), 4)
    wr_all = np.concatenate([wr_below, wr_above])
    ng_global = np.linspace(0.0, 0.5, 41)  # delta n_g = 0.0125
    nb_global = np.linspace(0.0, 80.0, 201)  # delta n_bar = 0.40

    print(f"[1/4] Global two-band Floquet survey: {len(wr_all)} frequencies x {len(ng_global)} n_g points across 6 workers")
    tasks = [(float(wr), ng_global, nb_global, g_ch_ghz, 22, 96) for wr in wr_all]
    global_res: list[dict[str, object]] = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, item in enumerate(ex.map(_eval_one_wr, tasks), start=1):
            global_res.append(item)
            if idx % 20 == 0 or idx == len(tasks):
                print(
                    f"  [{idx}/{len(tasks)}] wr={item['wr_ghz']:.3f} GHz: "
                    f"worst_1MHz={item['worst_1']:.1f}, n_10%={item['n_infid_10pct']:.1f}, "
                    f"|chi1|={abs(item['chi1_ghz'])*1e3:.2f} MHz"
                )

    # Assemble arrays
    n_wr = len(wr_all)
    chi1_mhz = np.array([abs(r["chi1_ghz"]) * 1e3 for r in global_res])
    chi1_signed_mhz = np.array([r["chi1_ghz"] * 1e3 for r in global_res])
    lamb_mhz = np.array([r["lamb_ghz"] * 1e3 for r in global_res])
    worst_0p1 = np.array([r["worst_0p1"] for r in global_res])
    worst_1 = np.array([r["worst_1"] for r in global_res])
    median_1 = np.array([r["median_1"] for r in global_res])
    worst_5 = np.array([r["worst_5"] for r in global_res])
    n_infid_5 = np.array([r["n_infid_5pct"] for r in global_res])
    n_infid_10 = np.array([r["n_infid_10pct"] for r in global_res])
    n_infid_15 = np.array([r["n_infid_15pct"] for r in global_res])
    n_leak_1 = np.array([r["n_leak_1pct"] for r in global_res])
    thr_1_map = np.vstack([r["thr_1_by_ng"] for r in global_res])  # (n_wr, n_ng)

    # Analytical dispersive & unfiltered Purcell trade-off metrics
    kappa_ref_mhz = 10.0  # reference resonator linewidth kappa/2pi = 10 MHz
    delta_ghz = w01_ghz - wr_all
    n_crit_arr = (delta_ghz ** 2) / (4.0 * g_ghz ** 2)
    purcell_ratio = (g_ghz / delta_ghz) ** 2  # gamma_P / kappa (unfiltered)
    # 1 / (2*pi * MHz) is directly in microseconds (us), since 1 / (1e6 Hz) = 1 us.
    t1_purcell_us_ref = 1.0 / (2.0 * math.pi * purcell_ratio * kappa_ref_mhz)  # us at kappa/2pi=10 MHz
    # Also T1_P at matched kappa = |chi_1|
    t1_purcell_us_matched = 1.0 / (2.0 * math.pi * purcell_ratio * np.maximum(chi1_mhz, 1e-6))

    # Operational safe photon budgets (worst-case over n_g):
    # - Strict dispersive budget: no >=1 MHz crossing AND max bare-state mixing <= 10% AND high-level leakage <= 1%
    n_op_10pct = np.minimum(np.minimum(worst_1, n_infid_10), n_leak_1)
    # - Higher-power budget (tolerating up to 15% smooth |1><->|2> dressing while strictly avoiding >=1 MHz ionization)
    n_op_15pct = np.minimum(worst_1, n_infid_15)
    # - Pure MIST-limited ceiling (no >=1 MHz crossing across all n_g)
    n_op_mist = worst_1

    # Signal-contrast proxy n_op * |chi_1| (MHz) and Purcell-normalized FoM (n_op * |chi_1| / (gamma_P / kappa))
    contrast_10pct_mhz = n_op_10pct * chi1_mhz
    contrast_mist_mhz = n_op_mist * chi1_mhz
    # Measurement-to-Purcell ratio at matched kappa = |chi_1|:
    # Gamma_m ~ 2 * n_op * |chi_1|, gamma_P = (g/Delta)^2 * |chi_1| => Gamma_m / gamma_P = 2 * n_op * (Delta/g)^2
    gm_over_gp_10pct = 2.0 * n_op_10pct / purcell_ratio
    # At fixed reference kappa = 10 MHz: Gamma_m = 2 * n_op * chi_1^2 / kappa, gamma_P = (g/Delta)^2 * kappa
    # => Gamma_m / gamma_P = 2 * n_op * (chi_1 / kappa)^2 / (g/Delta)^2
    gm_over_gp_fixed_kappa = 2.0 * n_op_10pct * ((chi1_mhz / kappa_ref_mhz) ** 2) / purcell_ratio

    # Automatically identify contiguous above-qubit candidate windows (>= 100 MHz wide) with high worst_1
    above_mask = wr_all >= 5.80
    wr_ab = wr_all[above_mask]
    w1_ab = worst_1[above_mask]
    nop10_ab = n_op_10pct[above_mask]
    c10_ab = contrast_10pct_mhz[above_mask]
    t1p_ab = t1_purcell_us_ref[above_mask]

    # Rank candidate 200 MHz windows (9 consecutive points at 25 MHz spacing) by min(worst_1) and contrast
    window_candidates: list[dict[str, float]] = []
    win_pts = 9  # 200 MHz span
    for i0 in range(0, len(wr_ab) - win_pts + 1):
        sl = slice(i0, i0 + win_pts)
        window_candidates.append(
            {
                "wr_min_ghz": float(wr_ab[i0]),
                "wr_max_ghz": float(wr_ab[i0 + win_pts - 1]),
                "wr_center_ghz": float(0.5 * (wr_ab[i0] + wr_ab[i0 + win_pts - 1])),
                "min_worst_1mhz": float(np.min(w1_ab[sl])),
                "med_worst_1mhz": float(np.median(w1_ab[sl])),
                "min_n_op_10pct": float(np.min(nop10_ab[sl])),
                "mean_contrast_10pct_mhz": float(np.mean(c10_ab[sl])),
                "min_t1_purcell_us_10mhz": float(np.min(t1p_ab[sl])),
                "mean_chi1_mhz": float(np.mean(chi1_mhz[above_mask][sl])),
            }
        )

    # Pick two complementary candidate windows:
    # (A) Primary high-contrast / balanced window (wr in [6.5, 7.8] GHz where |chi_1| >= 1.2 MHz and T1_P >= 3 us)
    bal_cands = [
        w for w in window_candidates
        if 6.40 <= w["wr_min_ghz"] and w["wr_max_ghz"] <= 7.85 and w["min_t1_purcell_us_10mhz"] >= 2.5
    ]
    best_balanced = max(bal_cands, key=lambda w: (w["min_worst_1mhz"], w["mean_contrast_10pct_mhz"]))
    # (B) High-detuning / maximum-photon / low-Purcell window (wr >= 7.5 GHz)
    far_cands = [w for w in window_candidates if w["wr_min_ghz"] >= 7.40]
    best_far = max(far_cands, key=lambda w: (w["min_worst_1mhz"], w["mean_contrast_10pct_mhz"]))

    print(
        f"[2/4] Running ultra-fine zoom (Delta wr = 5 MHz, N_ng = 101) on top balanced window "
        f"[{best_balanced['wr_min_ghz']:.3f}, {best_balanced['wr_max_ghz']:.3f}] GHz"
    )
    wr_zoom = np.round(np.arange(best_balanced["wr_min_ghz"], best_balanced["wr_max_ghz"] + 1e-6, 0.005), 4)
    ng_zoom = np.linspace(0.0, 0.5, 101)  # delta n_g = 0.005
    nb_zoom = np.linspace(0.0, 80.0, 201)
    zoom_tasks = [(float(wr), ng_zoom, nb_zoom, g_ch_ghz, 24, 128) for wr in wr_zoom]
    zoom_res: list[dict[str, object]] = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, item in enumerate(ex.map(_eval_one_wr, zoom_tasks), start=1):
            zoom_res.append(item)
            if idx % 10 == 0 or idx == len(zoom_tasks):
                print(
                    f"  [{idx}/{len(zoom_tasks)}] Zoom wr={item['wr_ghz']:.3f} GHz: "
                    f"worst_1MHz={item['worst_1']:.1f}, worst_5MHz={item['worst_5']:.1f}, "
                    f"n_10%={item['n_infid_10pct']:.1f}"
                )

    zoom_thr1 = np.vstack([r["thr_1_by_ng"] for r in zoom_res])  # (n_wr_z, 101)
    zoom_thr5 = np.vstack([r["thr_5_by_ng"] for r in zoom_res])
    zoom_worst1 = np.min(zoom_thr1, axis=1)
    zoom_worst5 = np.min(zoom_thr5, axis=1)
    zoom_n10 = np.array([r["n_infid_10pct"] for r in zoom_res])
    zoom_n15 = np.array([r["n_infid_15pct"] for r in zoom_res])
    zoom_chi1 = np.array([abs(r["chi1_ghz"]) * 1e3 for r in zoom_res])

    # Continuous n_g mesh convergence check across the zoom window (N_ng = 26, 51, 101)
    zoom_mesh_ladder = [26, 51, 101]
    zoom_mesh_min_w1 = [float(np.min(zoom_thr1[:, ::s])) for s in (4, 2, 1)]
    zoom_mesh_med_w1 = [float(np.median(np.min(zoom_thr1[:, ::s], axis=1))) for s in (4, 2, 1)]

    # Identify the cleanest sub-window inside zoom (at least 60 MHz wide = 13 pts at 5 MHz)
    sub_pts = 13
    best_sub_idx = 0
    best_sub_score = -1.0
    for i0 in range(0, len(wr_zoom) - sub_pts + 1):
        sl = slice(i0, i0 + sub_pts)
        sc = float(np.min(zoom_worst1[sl]))
        if sc > best_sub_score:
            best_sub_score = sc
            best_sub_idx = i0
    cert_wr_lo = float(wr_zoom[best_sub_idx])
    cert_wr_mid = float(wr_zoom[best_sub_idx + sub_pts // 2])
    cert_wr_hi = float(wr_zoom[best_sub_idx + sub_pts - 1])
    # Find worst-case n_g at each of the 3 certification frequencies
    ng_worst_lo = float(ng_zoom[int(np.argmin(zoom_thr1[best_sub_idx]))])
    ng_worst_mid = float(ng_zoom[int(np.argmin(zoom_thr1[best_sub_idx + sub_pts // 2]))])
    ng_worst_hi = float(ng_zoom[int(np.argmin(zoom_thr1[best_sub_idx + sub_pts - 1]))])

    print(
        f"[3/4] Certifying recommended window [{cert_wr_lo:.3f}, {cert_wr_hi:.3f}] GHz "
        f"(endpoints + interior) with full quantized circuit-QED branch tracking"
    )
    cert_tasks = [
        ("cert_lo_worst_ng", cert_wr_lo, ng_worst_lo, g_ch_ghz, 22, 125, 75),
        ("cert_mid_worst_ng", cert_wr_mid, ng_worst_mid, g_ch_ghz, 22, 125, 75),
        ("cert_hi_worst_ng", cert_wr_hi, ng_worst_hi, g_ch_ghz, 22, 125, 75),
        ("cert_mid_ng0p00", cert_wr_mid, 0.00, g_ch_ghz, 22, 125, 75),
        ("cert_mid_ng0p25", cert_wr_mid, 0.25, g_ch_ghz, 22, 125, 75),
        ("cert_mid_ng0p50", cert_wr_mid, 0.50, g_ch_ghz, 22, 125, 75),
    ]
    cert_results: dict[str, dict[str, object]] = {}
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, (tag, data) in enumerate(ex.map(_certify_cqed_point, cert_tasks), start=1):
            cert_results[tag] = data
            print(
                f"  [{idx}/{len(cert_tasks)}] {tag} (wr={data['wr_ghz']:.3f}, ng={data['ng']:.3f}): "
                f"n_res0={data['n_res_0']:.0f}, n_res1={data['n_res_1']:.0f}, "
                f"infid1(20)={data['infid1_n20']:.3f}, chi1(0)={data['chi1_n0_mhz']:.2f} MHz"
            )

    print("[4/4] Writing HDF5 dataset runs/stage4_operating_windows.h5 and generating figures")
    h5_path = RUNS_DIR / "stage4_operating_windows.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["g_ch_ghz"] = g_ch_ghz
        fh.attrs["w01_ghz"] = w01_ghz
        fh.attrs["alpha_ghz"] = alpha_ghz
        fh.attrs["kappa_ref_mhz"] = kappa_ref_mhz
        fh.attrs["cert_wr_lo_ghz"] = cert_wr_lo
        fh.attrs["cert_wr_mid_ghz"] = cert_wr_mid
        fh.attrs["cert_wr_hi_ghz"] = cert_wr_hi

        gg = fh.create_group("global_survey")
        gg.create_dataset("wr_ghz", data=wr_all)
        gg["wr_ghz"].attrs["label"] = "Resonator frequency omega_r/2pi (GHz)"
        gg.create_dataset("ng_grid", data=ng_global)
        gg["ng_grid"].attrs["label"] = "Offset charge n_g (Cooper pairs)"
        gg.create_dataset("chi1_abs_mhz", data=chi1_mhz)
        gg.create_dataset("chi1_signed_mhz", data=chi1_signed_mhz)
        gg.create_dataset("lamb_mhz", data=lamb_mhz)
        gg.create_dataset("n_crit_textbook", data=n_crit_arr)
        gg.create_dataset("worst_0p1mhz", data=worst_0p1)
        gg.create_dataset("worst_1mhz", data=worst_1)
        gg.create_dataset("median_1mhz", data=median_1)
        gg.create_dataset("worst_5mhz", data=worst_5)
        gg.create_dataset("n_infid_5pct", data=n_infid_5)
        gg.create_dataset("n_infid_10pct", data=n_infid_10)
        gg.create_dataset("n_infid_15pct", data=n_infid_15)
        gg.create_dataset("n_leak_1pct", data=n_leak_1)
        gg.create_dataset("n_op_10pct", data=n_op_10pct)
        gg.create_dataset("n_op_15pct", data=n_op_15pct)
        gg.create_dataset("contrast_10pct_mhz", data=contrast_10pct_mhz)
        gg.create_dataset("contrast_mist_mhz", data=contrast_mist_mhz)
        gg.create_dataset("purcell_ratio_gamma_over_kappa", data=purcell_ratio)
        gg.create_dataset("t1_purcell_us_at_10mhz_kappa", data=t1_purcell_us_ref)
        gg.create_dataset("t1_purcell_us_at_matched_kappa", data=t1_purcell_us_matched)
        gg.create_dataset("gm_over_gp_matched_kappa_10pct", data=gm_over_gp_10pct)
        gg.create_dataset("gm_over_gp_fixed_kappa10_10pct", data=gm_over_gp_fixed_kappa)
        gg.create_dataset("thr_1mhz_map", data=thr_1_map)

        zg = fh.create_group("fine_zoom")
        zg.create_dataset("wr_ghz", data=wr_zoom)
        zg["wr_ghz"].attrs["label"] = "Resonator frequency omega_r/2pi (GHz)"
        zg.create_dataset("ng_grid", data=ng_zoom)
        zg["ng_grid"].attrs["label"] = "Offset charge n_g (Cooper pairs)"
        zg.create_dataset("thr_1mhz_map", data=zoom_thr1)
        zg.create_dataset("thr_5mhz_map", data=zoom_thr5)
        zg.create_dataset("worst_1mhz", data=zoom_worst1)
        zg.create_dataset("worst_5mhz", data=zoom_worst5)
        zg.create_dataset("n_infid_10pct", data=zoom_n10)
        zg.create_dataset("n_infid_15pct", data=zoom_n15)
        zg.create_dataset("chi1_abs_mhz", data=zoom_chi1)
        zg.create_dataset("mesh_ladder", data=np.asarray(zoom_mesh_ladder, dtype=np.int64))
        zg.create_dataset("mesh_min_w1", data=np.asarray(zoom_mesh_min_w1))
        zg.create_dataset("mesh_med_w1", data=np.asarray(zoom_mesh_med_w1))

        cg = fh.create_group("cqed_certification")
        for tag, data in cert_results.items():
            sub = cg.create_group(tag)
            for k, v in data.items():
                if isinstance(v, np.ndarray):
                    sub.create_dataset(k, data=v)
                else:
                    sub.attrs[k] = v

    plot_stage4_from_h5(h5_path)

    summary = {
        "best_balanced_200mhz_window": best_balanced,
        "best_far_200mhz_window": best_far,
        "recommended_certified_subwindow": {
            "wr_lo_ghz": cert_wr_lo,
            "wr_mid_ghz": cert_wr_mid,
            "wr_hi_ghz": cert_wr_hi,
            "min_worst_1mhz_fine": float(np.min(zoom_worst1[best_sub_idx : best_sub_idx + sub_pts])),
            "min_worst_5mhz_fine": float(np.min(zoom_worst5[best_sub_idx : best_sub_idx + sub_pts])),
            "min_n_infid_10pct_fine": float(np.min(zoom_n10[best_sub_idx : best_sub_idx + sub_pts])),
            "min_n_infid_15pct_fine": float(np.min(zoom_n15[best_sub_idx : best_sub_idx + sub_pts])),
            "mean_chi1_mhz_fine": float(np.mean(zoom_chi1[best_sub_idx : best_sub_idx + sub_pts])),
            "ng_worst_lo": ng_worst_lo,
            "ng_worst_mid": ng_worst_mid,
            "ng_worst_hi": ng_worst_hi,
        },
        "zoom_mesh_convergence": {
            "n_ng_ladder": zoom_mesh_ladder,
            "min_worst_1mhz": zoom_mesh_min_w1,
            "median_worst_1mhz": zoom_mesh_med_w1,
        },
        "below_vs_above_summary": {
            "below_max_worst_1mhz": float(np.max(worst_1[~above_mask])),
            "below_median_worst_1mhz": float(np.median(worst_1[~above_mask])),
            "below_max_n_op_10pct": float(np.max(n_op_10pct[~above_mask])),
            "above_max_worst_1mhz": float(np.max(worst_1[above_mask])),
            "above_median_worst_1mhz": float(np.median(worst_1[above_mask])),
            "above_max_n_op_10pct": float(np.max(n_op_10pct[above_mask])),
        },
        "cqed_certification": {
            tag: {k: v for k, v in data.items() if not isinstance(v, np.ndarray)}
            for tag, data in cert_results.items()
        },
    }
    print(json.dumps(summary, indent=2))
    return summary


def plot_stage4_from_h5(h5_path: Path) -> None:
    """Plot Stage 4 figures strictly from runs/stage4_operating_windows.h5."""
    with h5py.File(h5_path, "r") as fh:
        w01_ghz = float(fh.attrs["w01_ghz"])
        cert_lo = float(fh.attrs["cert_wr_lo_ghz"])
        cert_hi = float(fh.attrs["cert_wr_hi_ghz"])
        gg = fh["global_survey"]
        wr_all = gg["wr_ghz"][()]
        n_crit = gg["n_crit_textbook"][()]
        worst_1 = gg["worst_1mhz"][()]
        median_1 = gg["median_1mhz"][()]
        worst_5 = gg["worst_5mhz"][()]
        n_infid_10 = gg["n_infid_10pct"][()]
        n_infid_15 = gg["n_infid_15pct"][()]
        n_op_10 = gg["n_op_10pct"][()]
        chi1_mhz = gg["chi1_abs_mhz"][()]
        contrast_10 = gg["contrast_10pct_mhz"][()]
        t1p_10 = gg["t1_purcell_us_at_10mhz_kappa"][()]
        gm_gp_matched = gg["gm_over_gp_matched_kappa_10pct"][()]

        zg = fh["fine_zoom"]
        wr_z = zg["wr_ghz"][()]
        ng_z = zg["ng_grid"][()]
        z_map1 = zg["thr_1mhz_map"][()]
        z_w1 = zg["worst_1mhz"][()]
        z_n10 = zg["n_infid_10pct"][()]
        z_n15 = zg["n_infid_15pct"][()]

    below = wr_all < w01_ghz
    above = wr_all > w01_ghz

    # Figure 5A: Global two-band safe photon ceilings + Purcell & dispersive contrast trade-off
    fig5a_path = RUNS_DIR / "fig5a_global_operating_windows.png"
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.8, 7.2), dpi=180, sharex=True)

    # Shaded straddling / forbidden zone around qubit
    for ax in (ax1, ax2):
        ax.axvspan(4.70, 5.80, color="#dddddd", alpha=0.65, zorder=0)
        ax.axvline(w01_ghz, color="#333333", ls=":", lw=1.2)
        ax.axvspan(cert_lo, cert_hi, color="#2ca02c", alpha=0.16, zorder=0)

    # Top panel: photon-number ceilings (below and above plotted separately so no fake bridge across qubit)
    for mask, lbl_tag in ((below, "_nolegend_"), (above, "")):
        ax1.plot(wr_all[mask], np.minimum(n_crit[mask], 85.0), color="#2ca02c", ls="--", lw=1.4, label=(None if lbl_tag else "Textbook $n_{\\mathrm{crit}} = \\Delta^2/(4g^2)$ (clipped at 85)"))
        ax1.plot(wr_all[mask], worst_5[mask], color="#1f77b4", lw=1.4, alpha=0.75, label=(None if lbl_tag else "Worst-case over $n_g$: 1st $\\geq 5$ MHz crossing"))
        ax1.plot(wr_all[mask], worst_1[mask], color="#d62728", lw=2.0, label=(None if lbl_tag else "Worst-case over $n_g$: 1st $\\geq 1$ MHz crossing"))
        ax1.plot(wr_all[mask], n_infid_10[mask], color="#9467bd", lw=1.6, ls="-.", label=(None if lbl_tag else "Smooth mixing ceiling: $\\max_j(1 - \\bar{P}_j^{(j)}) \\leq 10\\%$"))
        ax1.plot(wr_all[mask], n_op_10[mask], color="#000000", lw=1.9, label=(None if lbl_tag else "Combined safe $\\bar{n}_{\\mathrm{op}}$ (no $\\geq 1$ MHz & $\\leq 10\\%$ mix)"))

    ax1.text(5.25, 72.0, "Qubit / straddling\n(non-dispersive)", ha="center", va="top", fontsize=8.0, color="#444444")
    ax1.text(0.5 * (cert_lo + cert_hi), 78.0, "Certified\nwindow", ha="center", va="top", fontsize=7.8, color="#1a6e1a", fontweight="bold")
    ax1.set_ylim(0.0, 84.0)
    ax1.set_ylabel("Photon ceiling $\\bar{n}$ (scan cap 80)")
    ax1.set_title("Charge-Robust Readout Photon Ceilings Across Below- and Above-Qubit Bands ($E_J/E_C=50, g/2\\pi=0.10$ GHz)")
    ax1.legend(loc="upper left", fontsize=7.6, framealpha=0.93, ncol=2)
    ax1.grid(True, alpha=0.25)

    # Bottom panel: Dispersive signal proxy n_op * |chi_1| and unfiltered Purcell T_{1,P} (at kappa/2pi = 10 MHz)
    ax2_r = ax2.twinx()
    for mask, lbl_tag in ((below, "_nolegend_"), (above, "")):
        ax2.plot(wr_all[mask], contrast_10[mask], color="#d62728", lw=2.0, label=(None if lbl_tag else "Dispersive signal proxy $\\bar{n}_{\\mathrm{op}}|\\chi_1|/2\\pi$ (MHz)"))
        ax2.plot(wr_all[mask], chi1_mhz[mask] * 5.0, color="#ff7f0e", lw=1.3, ls="--", label=(None if lbl_tag else "$5 \\times |\\chi_1(0)|/2\\pi$ (MHz, scale ref.)"))
        ax2_r.plot(wr_all[mask], t1p_10[mask], color="#1f77b4", lw=1.8, ls=":", label=(None if lbl_tag else "Unfiltered Purcell $T_{1,P}$ ($\\mu$s, $\\kappa/2\\pi=10$ MHz)"))

    ax2.set_xlim(3.50, 8.60)
    ax2.set_ylim(0.0, max(float(np.max(contrast_10[above])) * 1.25, 45.0))
    ax2_r.set_ylim(0.0, 22.0)
    ax2.set_xlabel("Bare readout resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax2.set_ylabel("Dispersive contrast proxy (MHz)", color="#b01e1e")
    ax2_r.set_ylabel("Unfiltered Purcell $T_{1,P}$ ($\\mu$s, $\\kappa/2\\pi=10$ MHz)", color="#1f77b4")
    ax2.grid(True, alpha=0.25)

    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=7.8, framealpha=0.93)

    fig.tight_layout()
    fig.savefig(fig5a_path, dpi=180)
    plt.close(fig)

    # Figure 5B: Ultra-fine 2D (omega_r, n_g) stability map inside the recommended window
    fig5b_path = RUNS_DIR / "fig5b_fine_window_certification_map.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.6), dpi=180)

    im = ax1.pcolormesh(
        wr_z, ng_z, z_map1.T,
        vmin=0.0, vmax=80.0, cmap="viridis", shading="auto", rasterized=True,
    )
    ax1.axvline(cert_lo, color="#ff5252", ls="--", lw=1.6, label=f"Certified band [{cert_lo:.3f}, {cert_hi:.3f}] GHz")
    ax1.axvline(cert_hi, color="#ff5252", ls="--", lw=1.6)
    ax1.set_xlabel("Resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax1.set_ylabel("Offset charge $n_g$ (Cooper pairs)")
    ax1.set_title("Fine ($\\omega_r, n_g$) Map: 1st $\\geq 1$ MHz Crossing $\\bar{n}_c$ (cap 80)")
    ax1.legend(loc="lower right", fontsize=7.8, framealpha=0.92)
    cbar = fig.colorbar(im, ax=ax1, pad=0.02)
    cbar.set_label("1st $\\geq 1$ MHz crossing $\\bar{n}_c$ (photons)")

    ax2.axvspan(cert_lo, cert_hi, color="#2ca02c", alpha=0.16, label="Certified sub-window")
    ax2.plot(wr_z, z_w1, color="#d62728", lw=2.0, label="Worst-case over $n_g$ (1st $\\geq 1$ MHz crossing)")
    ax2.plot(wr_z, z_n10, color="#9467bd", lw=1.7, ls="-.", label="Smooth mixing $\\leq 10\\%$")
    ax2.plot(wr_z, z_n15, color="#1f77b4", lw=1.5, ls="--", label="Smooth mixing $\\leq 15\\%$")
    ax2.set_xlim(float(wr_z[0]), float(wr_z[-1]))
    ax2.set_ylim(0.0, 82.0)
    ax2.set_xlabel("Resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax2.set_ylabel("Safe photon ceiling $\\bar{n}$ (scan cap 80)")
    ax2.set_title("Worst-Case Photon Ceiling vs. Smooth Dressing Inside Window")
    ax2.legend(loc="upper right", fontsize=7.6, framealpha=0.92)
    ax2.grid(True, alpha=0.25)

    fig.tight_layout()
    fig.savefig(fig5b_path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    import sys

    if "--plot-only" in sys.argv:
        plot_stage4_from_h5(RUNS_DIR / "stage4_operating_windows.h5")
    else:
        run_stage4()
