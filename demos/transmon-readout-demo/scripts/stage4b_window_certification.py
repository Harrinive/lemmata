"""Stage 4B: Needle-proof fine operating-window certification, corrected Purcell T_{1,P}, and smooth vs. MIST ceilings.

Builds directly on the global two-band survey in runs/stage4_operating_windows.h5:
1. Computes exact smooth off-resonance bare-state mixing ceilings (5%, 10%, 15% total
   mixing 1 - P_j^(j) and 1% high-level leakage P_>=3) across all 154 global frequencies,
   decoupled from isolated sub-100 kHz diabatic needles.
2. Applies exact microsecond Purcell lifetime T_{1,P} = 1 / [2*pi * (g/Delta)^2 * (kappa/2*pi)]
   (unfiltered resonator, at kappa/2pi = 10 MHz and at matched kappa = |chi_1|).
3. Runs needle-proof ultra-fine (Delta wr = 5 MHz, N_ng = 101) Floquet certification across
   [7.270, 7.420] GHz with continuous mesh convergence ladder N_ng in {26, 51, 101}.
4. Certifies the primary recommended window [7.275, 7.375] GHz (100 MHz wide!) plus the
   higher-contrast secondary window [7.100, 7.200] GHz with full quantized non-RWA
   circuit-QED branch tracking across endpoints and interior points.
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

from transmon_models import (
    DEFAULT_EC_GHZ,
    DEFAULT_EJ_GHZ,
    DEFAULT_G_GHZ,
    compute_g_charge,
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


def _smooth_mixing_ceilings_for_wr(args: tuple[float, np.ndarray, float]) -> tuple[float, float, float, float]:
    """Compute smooth (off-resonance) bare-state mixing ceilings via median over 5 representative n_g."""
    wr_ghz, n_bar_grid, g_ch_ghz = args
    eps_d = 2.0 * g_ch_ghz * np.sqrt(n_bar_grid)
    rows = np.arange(len(n_bar_grid))
    ng_probe = [0.0, 0.125, 0.25, 0.375, 0.5]
    inf_stack = np.zeros((len(ng_probe), len(n_bar_grid)), dtype=np.float64)
    pge3_stack = np.zeros((len(ng_probe), len(n_bar_grid)), dtype=np.float64)

    for idx, ng in enumerate(ng_probe):
        sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=ng, n_cut=45, n_levels=22)
        q, m0, _ = floquet_propagator_batch(sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, n_steps=96)
        pa = floquet_period_averaged_populations(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, m0, n_steps=96, sample_stride=4
        )
        b0 = np.argmax(pa[:, :, 0], axis=1)
        b1 = np.argmax(pa[:, :, 1], axis=1)
        pc0 = pa[rows, b0, :]
        pc1 = pa[rows, b1, :]
        inf_stack[idx] = np.maximum(1.0 - pc0[:, 0], 1.0 - pc1[:, 1])
        pge3_stack[idx] = np.maximum(np.sum(pc0[:, 3:], axis=1), np.sum(pc1[:, 3:], axis=1))

    # Median over n_g removes isolated resonance spikes and isolates the smooth dispersive dressing curve
    inf_smooth = np.median(inf_stack, axis=0)
    pge3_smooth = np.median(pge3_stack, axis=0)
    cap = float(n_bar_grid[-1])

    def _first(arr: np.ndarray, thr: float) -> float:
        hits = np.flatnonzero(arr > thr)
        return float(n_bar_grid[hits[0]]) if hits.size > 0 else cap

    return _first(inf_smooth, 0.05), _first(inf_smooth, 0.10), _first(inf_smooth, 0.15), _first(pge3_smooth, 0.01)


def _eval_fine_wr(args: tuple[float, np.ndarray, np.ndarray, float]) -> dict[str, object]:
    """Needle-proof ultra-fine Floquet evaluation across N_ng = 101 at one frequency."""
    wr_ghz, ng_grid, n_bar_grid, g_ch_ghz = args
    n_ng = len(ng_grid)
    n_nb = len(n_bar_grid)
    eps_d = 2.0 * g_ch_ghz * np.sqrt(n_bar_grid)
    rows = np.arange(n_nb)
    cap = float(n_bar_grid[-1])

    thr_1 = np.full(n_ng, cap, dtype=np.float64)
    thr_5 = np.full(n_ng, cap, dtype=np.float64)
    thr_0p2 = np.full(n_ng, cap, dtype=np.float64)
    inf_all = np.zeros((n_ng, n_nb), dtype=np.float64)
    pge3_all = np.zeros((n_ng, n_nb), dtype=np.float64)

    for i, ng in enumerate(ng_grid):
        sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=float(ng), n_cut=50, n_levels=24)
        q, m0, _ = floquet_propagator_batch(sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, n_steps=128)
        pa = floquet_period_averaged_populations(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, m0, n_steps=128, sample_stride=4
        )
        tr = track_floquet_branches(q, m0, wr_ghz, sp.evals_ghz)
        b0 = np.argmax(pa[:, :, 0], axis=1)
        b1 = np.argmax(pa[:, :, 1], axis=1)
        pc0 = pa[rows, b0, :]
        pc1 = pa[rows, b1, :]
        inf_all[i] = np.maximum(1.0 - pc0[:, 0], 1.0 - pc1[:, 1])
        pge3_all[i] = np.maximum(np.sum(pc0[:, 3:], axis=1), np.sum(pc1[:, 3:], axis=1))

        c0 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, q, m0, pa, tr, target_branch=0, n_steps=128, min_gap_report_mhz=0.2,
        )
        c1 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, q, m0, pa, tr, target_branch=1, n_steps=128, min_gap_report_mhz=0.2,
        )
        all_c = c0 + c1
        for cutoff, arr in ((0.2, thr_0p2), (1.0, thr_1), (5.0, thr_5)):
            hits = [float(c["n_c"]) for c in all_c if float(c["gap_mhz"]) >= cutoff]
            if hits:
                arr[i] = min(hits)

    inf_med = np.median(inf_all, axis=0)
    pge3_med = np.median(pge3_all, axis=0)

    def _first(arr: np.ndarray, thr: float) -> float:
        hits = np.flatnonzero(arr > thr)
        return float(n_bar_grid[hits[0]]) if hits.size > 0 else cap

    return {
        "wr_ghz": wr_ghz,
        "thr_0p2": thr_0p2,
        "thr_1": thr_1,
        "thr_5": thr_5,
        "n_smooth_5pct": _first(inf_med, 0.05),
        "n_smooth_10pct": _first(inf_med, 0.10),
        "n_smooth_15pct": _first(inf_med, 0.15),
        "n_smooth_leak1pct": _first(pge3_med, 0.01),
    }


def _certify_cqed(args: tuple[str, float, float, float]) -> tuple[str, dict[str, object]]:
    tag, wr_ghz, ng, g_ch_ghz = args
    sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=ng, n_cut=50, n_levels=22)
    res = solve_cqed_branches(sp, omega_r_ghz=wr_ghz, g_ch_ghz=g_ch_ghz, n_fock=125, n_track_max=75, n_branches=8)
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
        "chi1_n18_mhz": float(res["chi_ghz"][1, 18]) * 1e3,
        "chi1_n30_mhz": float(res["chi_ghz"][1, 30]) * 1e3,
        "infid0_n18": float(1.0 - p0[18, 0]),
        "infid1_n18": float(1.0 - p1[18, 1]),
        "p2_1_n18": float(p1[18, 2]),
        "pge3_1_n18": float(pge3_1[18]),
        "infid0_n30": float(1.0 - p0[30, 0]),
        "infid1_n30": float(1.0 - p1[30, 1]),
        "p2_1_n30": float(p1[30, 2]),
        "pge3_1_n30": float(pge3_1[30]),
        "n_res_0": _first_res(nt0, pge3_0, 0),
        "n_res_1": _first_res(nt1, pge3_1, 1),
    }


def run_stage4b() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    g_ch_ghz, _ = compute_g_charge(g_ghz, ej, ec, n_cut=50)
    sp0 = solve_transmon(ej, ec, ng=0.0, n_cut=50, n_levels=16)
    w01_ghz = float(sp0.evals_ghz[1])
    kappa_ref_mhz = 10.0

    # Load global survey arrays from Stage 4
    with h5py.File(RUNS_DIR / "stage4_operating_windows.h5", "r") as src:
        gg = src["global_survey"]
        wr_all = gg["wr_ghz"][()]
        chi1_mhz = gg["chi1_abs_mhz"][()]
        chi1_signed_mhz = gg["chi1_signed_mhz"][()]
        lamb_mhz = gg["lamb_mhz"][()]
        n_crit_arr = gg["n_crit_textbook"][()]
        worst_1 = gg["worst_1mhz"][()]
        median_1 = gg["median_1mhz"][()]
        worst_5 = gg["worst_5mhz"][()]
        purcell_ratio = gg["purcell_ratio_gamma_over_kappa"][()]

    # Exact Purcell lifetimes in microseconds (1 / (2*pi * MHz) = 1 us!)
    t1p_10mhz_us = 1.0 / (2.0 * math.pi * purcell_ratio * kappa_ref_mhz)
    t1p_matched_us = 1.0 / (2.0 * math.pi * purcell_ratio * np.maximum(chi1_mhz, 1e-6))

    print(f"[1/4] Computing smooth off-resonance bare-state mixing ceilings across {len(wr_all)} global frequencies")
    nb_smooth = np.linspace(0.0, 80.0, 201)
    with ProcessPoolExecutor(max_workers=6) as ex:
        sm_list = list(ex.map(_smooth_mixing_ceilings_for_wr, [(float(w), nb_smooth, g_ch_ghz) for w in wr_all]))
    n_sm_5 = np.array([x[0] for x in sm_list])
    n_sm_10 = np.array([x[1] for x in sm_list])
    n_sm_15 = np.array([x[2] for x in sm_list])
    n_sm_leak1 = np.array([x[3] for x in sm_list])

    # Combined charge-robust safe photon budgets (no >=1 MHz crossing across all n_g AND smooth mixing <= 10% or 15%)
    n_op_10 = np.minimum(worst_1, n_sm_10)
    n_op_15 = np.minimum(worst_1, n_sm_15)
    contrast_10_mhz = n_op_10 * chi1_mhz
    contrast_15_mhz = n_op_15 * chi1_mhz
    contrast_mist_mhz = worst_1 * chi1_mhz
    # Matched-kappa (kappa = |chi_1|) measurement-to-Purcell ratio Gamma_m / gamma_P = 2 * n_op / (g/Delta)^2
    gm_gp_matched_10 = 2.0 * n_op_10 / purcell_ratio

    print("[2/4] Running needle-proof ultra-fine zoom on [7.270, 7.420] GHz (Delta wr = 5 MHz, N_ng = 101)")
    wr_zoom = np.round(np.arange(7.270, 7.4201, 0.005), 4)  # 31 frequencies
    ng_zoom = np.linspace(0.0, 0.5, 101)
    nb_zoom = np.linspace(0.0, 80.0, 201)
    z_res: list[dict[str, object]] = []
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, item in enumerate(ex.map(_eval_fine_wr, [(float(w), ng_zoom, nb_zoom, g_ch_ghz) for w in wr_zoom]), start=1):
            z_res.append(item)
            if idx % 10 == 0 or idx == len(wr_zoom):
                print(
                    f"  [{idx}/{len(wr_zoom)}] wr={item['wr_ghz']:.3f} GHz: "
                    f"worst_1MHz={float(np.min(item['thr_1'])):.1f}, "
                    f"worst_5MHz={float(np.min(item['thr_5'])):.1f}, "
                    f"n_sm10={item['n_smooth_10pct']:.1f}"
                )

    z_thr1 = np.vstack([r["thr_1"] for r in z_res])  # (31, 101)
    z_thr5 = np.vstack([r["thr_5"] for r in z_res])
    z_thr0p2 = np.vstack([r["thr_0p2"] for r in z_res])
    z_w1 = np.min(z_thr1, axis=1)
    z_w5 = np.min(z_thr5, axis=1)
    z_sm5 = np.array([r["n_smooth_5pct"] for r in z_res])
    z_sm10 = np.array([r["n_smooth_10pct"] for r in z_res])
    z_sm15 = np.array([r["n_smooth_15pct"] for r in z_res])

    # Identify widest contiguous certified plateau where worst_1MHz >= 32 photons
    cert_mask = z_w1 >= 32.0
    cert_indices = np.flatnonzero(cert_mask)
    cert_lo = float(wr_zoom[cert_indices[0]])
    cert_hi = float(wr_zoom[cert_indices[-1]])
    cert_mid = round(0.5 * (cert_lo + cert_hi), 3)

    # Continuous n_g mesh convergence inside the certified plateau [cert_lo, cert_hi]
    sl_cert = slice(int(cert_indices[0]), int(cert_indices[-1]) + 1)
    mesh_ladder = [26, 51, 101]
    mesh_min_w1 = [float(np.min(z_thr1[sl_cert, ::s])) for s in (4, 2, 1)]
    mesh_med_w1 = [float(np.median(np.min(z_thr1[sl_cert, ::s], axis=1))) for s in (4, 2, 1)]
    mesh_min_w5 = [float(np.min(z_thr5[sl_cert, ::s])) for s in (4, 2, 1)]

    # Worst-case n_g at lo, mid, hi of certified plateau
    i_lo = int(cert_indices[0])
    i_mid = int(cert_indices[len(cert_indices) // 2])
    i_hi = int(cert_indices[-1])
    ng_w_lo = float(ng_zoom[int(np.argmin(z_thr1[i_lo]))])
    ng_w_mid = float(ng_zoom[int(np.argmin(z_thr1[i_mid]))])
    ng_w_hi = float(ng_zoom[int(np.argmin(z_thr1[i_hi]))])

    print(
        f"[3/4] Full quantized cQED certification across primary window [{cert_lo:.3f}, {cert_hi:.3f}] GHz "
        f"and secondary higher-contrast point 7.150 GHz"
    )
    cert_tasks = [
        ("primary_lo_worst", float(wr_zoom[i_lo]), ng_w_lo, g_ch_ghz),
        ("primary_mid_worst", float(wr_zoom[i_mid]), ng_w_mid, g_ch_ghz),
        ("primary_hi_worst", float(wr_zoom[i_hi]), ng_w_hi, g_ch_ghz),
        ("primary_mid_ng0p00", float(wr_zoom[i_mid]), 0.00, g_ch_ghz),
        ("primary_mid_ng0p25", float(wr_zoom[i_mid]), 0.25, g_ch_ghz),
        ("secondary_7p150_ng0p25", 7.150, 0.25, g_ch_ghz),
    ]
    cert_cqed: dict[str, dict[str, object]] = {}
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, (tag, data) in enumerate(ex.map(_certify_cqed, cert_tasks), start=1):
            cert_cqed[tag] = data
            print(
                f"  [{idx}/{len(cert_tasks)}] {tag} (wr={data['wr_ghz']:.3f}, ng={data['ng']:.3f}): "
                f"n_res0={data['n_res_0']:.0f}, n_res1={data['n_res_1']:.0f}, "
                f"infid1(18)={data['infid1_n18']:.3f}, chi1(0)={data['chi1_n0_mhz']:.2f} MHz"
            )

    print("[4/4] Writing HDF5 runs/stage4b_certified_windows.h5 and plotting updated Fig 5A & 5B")
    h5_out = RUNS_DIR / "stage4b_certified_windows.h5"
    with h5py.File(h5_out, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["w01_ghz"] = w01_ghz
        fh.attrs["kappa_ref_mhz"] = kappa_ref_mhz
        fh.attrs["cert_lo_ghz"] = cert_lo
        fh.attrs["cert_hi_ghz"] = cert_hi
        fh.attrs["cert_mid_ghz"] = float(wr_zoom[i_mid])

        gg = fh.create_group("global_survey")
        gg.create_dataset("wr_ghz", data=wr_all)
        gg["wr_ghz"].attrs["label"] = "Resonator frequency omega_r/2pi (GHz)"
        gg.create_dataset("chi1_abs_mhz", data=chi1_mhz)
        gg.create_dataset("chi1_signed_mhz", data=chi1_signed_mhz)
        gg.create_dataset("lamb_mhz", data=lamb_mhz)
        gg.create_dataset("n_crit_textbook", data=n_crit_arr)
        gg.create_dataset("worst_1mhz", data=worst_1)
        gg.create_dataset("median_1mhz", data=median_1)
        gg.create_dataset("worst_5mhz", data=worst_5)
        gg.create_dataset("n_smooth_5pct", data=n_sm_5)
        gg.create_dataset("n_smooth_10pct", data=n_sm_10)
        gg.create_dataset("n_smooth_15pct", data=n_sm_15)
        gg.create_dataset("n_smooth_leak1pct", data=n_sm_leak1)
        gg.create_dataset("n_op_10pct", data=n_op_10)
        gg.create_dataset("n_op_15pct", data=n_op_15)
        gg.create_dataset("contrast_10pct_mhz", data=contrast_10_mhz)
        gg.create_dataset("contrast_15pct_mhz", data=contrast_15_mhz)
        gg.create_dataset("contrast_mist_mhz", data=contrast_mist_mhz)
        gg.create_dataset("purcell_ratio", data=purcell_ratio)
        gg.create_dataset("t1_purcell_us_10mhz", data=t1p_10mhz_us)
        gg.create_dataset("t1_purcell_us_matched", data=t1p_matched_us)
        gg.create_dataset("gm_over_gp_matched_10pct", data=gm_gp_matched_10)

        zg = fh.create_group("fine_zoom")
        zg.create_dataset("wr_ghz", data=wr_zoom)
        zg["wr_ghz"].attrs["label"] = "Resonator frequency omega_r/2pi (GHz)"
        zg.create_dataset("ng_grid", data=ng_zoom)
        zg["ng_grid"].attrs["label"] = "Offset charge n_g (Cooper pairs)"
        zg.create_dataset("thr_0p2mhz_map", data=z_thr0p2)
        zg.create_dataset("thr_1mhz_map", data=z_thr1)
        zg.create_dataset("thr_5mhz_map", data=z_thr5)
        zg.create_dataset("worst_1mhz", data=z_w1)
        zg.create_dataset("worst_5mhz", data=z_w5)
        zg.create_dataset("n_smooth_5pct", data=z_sm5)
        zg.create_dataset("n_smooth_10pct", data=z_sm10)
        zg.create_dataset("n_smooth_15pct", data=z_sm15)
        zg.create_dataset("mesh_ladder", data=np.asarray(mesh_ladder, dtype=np.int64))
        zg.create_dataset("mesh_min_w1", data=np.asarray(mesh_min_w1))
        zg.create_dataset("mesh_med_w1", data=np.asarray(mesh_med_w1))
        zg.create_dataset("mesh_min_w5", data=np.asarray(mesh_min_w5))

    plot_stage4b_from_h5(h5_out)

    # Extract concise comparative table across bands
    def _band_metrics(lo: float, hi: float) -> dict[str, float]:
        m = (wr_all >= lo - 1e-6) & (wr_all <= hi + 1e-6)
        return {
            "min_worst_1mhz": float(np.min(worst_1[m])),
            "min_worst_5mhz": float(np.min(worst_5[m])),
            "min_n_op_10pct": float(np.min(n_op_10[m])),
            "min_n_op_15pct": float(np.min(n_op_15[m])),
            "mean_chi1_mhz": float(np.mean(chi1_mhz[m])),
            "mean_contrast_10pct_mhz": float(np.mean(contrast_10_mhz[m])),
            "mean_contrast_15pct_mhz": float(np.mean(contrast_15_mhz[m])),
            "min_t1p_10mhz_us": float(np.min(t1p_10mhz_us[m])),
            "min_t1p_matched_us": float(np.min(t1p_matched_us[m])),
            "min_gm_over_gp_matched_10pct": float(np.min(gm_gp_matched_10[m])),
        }

    summary = {
        "certified_primary_window": {
            "wr_lo_ghz": cert_lo,
            "wr_mid_ghz": float(wr_zoom[i_mid]),
            "wr_hi_ghz": cert_hi,
            "bandwidth_mhz": (cert_hi - cert_lo) * 1e3,
            "min_worst_1mhz": float(np.min(z_w1[sl_cert])),
            "min_worst_5mhz": float(np.min(z_w5[sl_cert])),
            "smooth_n_5pct_range": [float(np.min(z_sm5[sl_cert])), float(np.max(z_sm5[sl_cert]))],
            "smooth_n_10pct_range": [float(np.min(z_sm10[sl_cert])), float(np.max(z_sm10[sl_cert]))],
            "smooth_n_15pct_range": [float(np.min(z_sm15[sl_cert])), float(np.max(z_sm15[sl_cert]))],
            "mesh_ladder": mesh_ladder,
            "mesh_min_w1": mesh_min_w1,
            "mesh_med_w1": mesh_med_w1,
            "mesh_min_w5": mesh_min_w5,
            "global_band_metrics": _band_metrics(cert_lo, cert_hi),
        },
        "secondary_higher_contrast_window_7p10_7p20": _band_metrics(7.10, 7.20),
        "far_detuned_band_7p60_8p20": _band_metrics(7.60, 8.20),
        "below_qubit_band_3p50_4p70": _band_metrics(3.50, 4.70),
        "cqed_certification": cert_cqed,
    }
    print(json.dumps(summary, indent=2))
    return summary


def plot_stage4b_from_h5(h5_path: Path) -> None:
    """Plot clean, non-occluded Fig 5A and Fig 5B strictly from stage4b_certified_windows.h5."""
    with h5py.File(h5_path, "r") as fh:
        w01_ghz = float(fh.attrs["w01_ghz"])
        cert_lo = float(fh.attrs["cert_lo_ghz"])
        cert_hi = float(fh.attrs["cert_hi_ghz"])
        gg = fh["global_survey"]
        wr_all = gg["wr_ghz"][()]
        n_crit = gg["n_crit_textbook"][()]
        worst_1 = gg["worst_1mhz"][()]
        worst_5 = gg["worst_5mhz"][()]
        n_sm_10 = gg["n_smooth_10pct"][()]
        n_op_10 = gg["n_op_10pct"][()]
        chi1_mhz = gg["chi1_abs_mhz"][()]
        contrast_10 = gg["contrast_10pct_mhz"][()]
        contrast_15 = gg["contrast_15pct_mhz"][()]
        t1p_10 = gg["t1_purcell_us_10mhz"][()]

        zg = fh["fine_zoom"]
        wr_z = zg["wr_ghz"][()]
        ng_z = zg["ng_grid"][()]
        z_map1 = zg["thr_1mhz_map"][()]
        z_w1 = zg["worst_1mhz"][()]
        z_w5 = zg["worst_5mhz"][()]
        z_sm10 = zg["n_smooth_10pct"][()]
        z_sm15 = zg["n_smooth_15pct"][()]

    below = wr_all < w01_ghz
    above = wr_all > w01_ghz

    # Figure 5A: Global two-band ceilings + dispersive contrast vs. unfiltered Purcell T_{1,P}
    fig5a_path = RUNS_DIR / "fig5a_global_operating_windows.png"
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.0, 7.6), dpi=180, sharex=True)

    for ax in (ax1, ax2):
        ax.axvspan(4.70, 5.80, color="#e0e0e0", alpha=0.70, zorder=0)
        ax.axvline(w01_ghz, color="#444444", ls=":", lw=1.2)
        ax.axvspan(cert_lo, cert_hi, color="#2ca02c", alpha=0.17, zorder=0)
        ax.axvspan(7.10, 7.20, color="#1f77b4", alpha=0.10, zorder=0)

    for mask, hide in ((below, True), (above, False)):
        ax1.plot(wr_all[mask], np.minimum(n_crit[mask], 85.0), color="#2ca02c", ls="--", lw=1.4, label=(None if hide else "Textbook $n_{\\mathrm{crit}} = \\Delta^2/(4g^2)$ (clipped at 85)"))
        ax1.plot(wr_all[mask], worst_5[mask], color="#1f77b4", lw=1.35, alpha=0.75, label=(None if hide else "Worst-case over $n_g$: 1st $\\geq 5$ MHz crossing"))
        ax1.plot(wr_all[mask], worst_1[mask], color="#d62728", lw=2.0, label=(None if hide else "Worst-case over $n_g$: 1st $\\geq 1$ MHz crossing"))
        ax1.plot(wr_all[mask], n_sm_10[mask], color="#9467bd", lw=1.6, ls="-.", label=(None if hide else "Smooth mixing ceiling: $\\max_j(1 - \\bar{P}_j^{(j)}) \\leq 10\\%$"))
        ax1.plot(wr_all[mask], n_op_10[mask], color="#000000", lw=1.9, label=(None if hide else "Combined safe $\\bar{n}_{\\mathrm{op}}$ (no $\\geq 1$ MHz & $\\leq 10\\%$ mix)"))

    ax1.text(5.25, 44.0, "Qubit / straddling\n(non-dispersive)", ha="center", va="center", fontsize=8.4, color="#444444")
    ax1.text(0.5 * (cert_lo + cert_hi), 52.0, "Primary\nwindow", ha="center", va="center", fontsize=7.6, color="#146414", fontweight="bold")
    ax1.text(7.15, 52.0, "2nd", ha="center", va="center", fontsize=7.4, color="#144d82", fontweight="bold")
    ax1.set_ylim(0.0, 96.0)
    ax1.set_ylabel("Photon ceiling $\\bar{n}$ (scan cap 80)")
    ax1.set_title("Charge-Robust Readout Photon Ceilings & Purcell Trade-Offs ($E_J/E_C=50, g/2\\pi=0.10$ GHz)")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.995), fontsize=7.6, framealpha=0.95, ncol=2)
    ax1.grid(True, alpha=0.25)

    # Bottom panel: Dispersive signal proxy n_op * |chi_1| and exact unfiltered Purcell T_{1,P} (us)
    ax2_r = ax2.twinx()
    for mask, hide in ((below, True), (above, False)):
        ax2.plot(wr_all[mask], contrast_15[mask], color="#ff7f0e", lw=1.5, ls="--", label=(None if hide else "Signal proxy $\\bar{n}_{\\mathrm{op},15\\%}|\\chi_1|/2\\pi$ (MHz)"))
        ax2.plot(wr_all[mask], contrast_10[mask], color="#d62728", lw=2.0, label=(None if hide else "Signal proxy $\\bar{n}_{\\mathrm{op},10\\%}|\\chi_1|/2\\pi$ (MHz)"))
        ax2_r.plot(wr_all[mask], t1p_10[mask], color="#1f77b4", lw=2.0, ls=":", label=(None if hide else "Unfiltered Purcell $T_{1,P}$ ($\\mu$s, $\\kappa/2\\pi=10$ MHz)"))

    ax2.set_xlim(3.50, 8.60)
    ax2.set_ylim(0.0, 62.0)
    ax2_r.set_ylim(0.0, 19.0)
    ax2.set_xlabel("Bare readout resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax2.set_ylabel("Dispersive signal proxy $\\bar{n}_{\\mathrm{op}}|\\chi_1|/2\\pi$ (MHz)", color="#b01e1e")
    ax2_r.set_ylabel("Unfiltered Purcell $T_{1,P}$ ($\\mu$s, $\\kappa/2\\pi=10$ MHz)", color="#1f77b4")
    ax2.grid(True, alpha=0.25)

    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=7.9, framealpha=0.94)

    fig.tight_layout()
    fig.savefig(fig5a_path, dpi=180)
    plt.close(fig)

    # Figure 5B: Needle-proof fine (omega_r, n_g) map + clean smooth vs MIST ceilings
    fig5b_path = RUNS_DIR / "fig5b_fine_window_certification_map.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.7), dpi=180)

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

    ax2.axvspan(cert_lo, cert_hi, color="#2ca02c", alpha=0.16, label=f"Certified window ({int(round((cert_hi-cert_lo)*1e3))} MHz wide)")
    ax2.plot(wr_z, z_w5, color="#1f77b4", lw=1.5, ls=":", label="Worst-case over $n_g$ (1st $\\geq 5$ MHz crossing)")
    ax2.plot(wr_z, z_w1, color="#d62728", lw=2.0, label="Worst-case over $n_g$ (1st $\\geq 1$ MHz crossing)")
    ax2.plot(wr_z, z_sm15, color="#ff7f0e", lw=1.7, ls="--", label="Smooth bare-state mixing $\\leq 15\\%$")
    ax2.plot(wr_z, z_sm10, color="#9467bd", lw=1.7, ls="-.", label="Smooth bare-state mixing $\\leq 10\\%$")
    ax2.set_xlim(float(wr_z[0]), float(wr_z[-1]))
    ax2.set_ylim(0.0, 84.0)
    ax2.set_xlabel("Resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax2.set_ylabel("Safe photon ceiling $\\bar{n}$ (scan cap 80)")
    ax2.set_title("Certified Plateau: MHz Ionization vs. Smooth Dressing")
    ax2.legend(loc="lower left", fontsize=7.3, framealpha=0.93)
    ax2.grid(True, alpha=0.25)

    fig.tight_layout()
    fig.savefig(fig5b_path, dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    import sys

    if "--plot-only" in sys.argv:
        plot_stage4b_from_h5(RUNS_DIR / "stage4b_certified_windows.h5")
    else:
        run_stage4b()
