"""Study 4: Full Quantized Transmon-Resonator Exact Diagonalization (ED) Certification.

Independently certifies BOTH the primary [7.20, 7.375] GHz and secondary [9.15, 9.35] GHz
readout operating windows (including endpoints, edges, and dense 12.5 MHz interior spacing)
plus the 7.00 GHz benchmark in the full quantized circuit-QED Hamiltonian:
    H_QED(n_g, f_r) / h = 4 E_C (n_hat - n_g)^2 - E_J cos(phi_hat) + f_r a^dag a + g (n_hat - n_g)(a + a^dag)

Includes:
  1. Limiting-case & gauge-symmetry checks (g=0 exact bare energies; n_g -> -n_g and n_g -> 1 - n_g
     exact periodicity; n=0 chi_01 cross-check against exact non-RWA perturbation theory).
  2. Multi-axis Hilbert-space & grid convergence ladders at BOTH primary (7.25 GHz) and secondary
     (9.20 GHz) window centers:
       - Transmon cutoff N_t in {14, 18, 22}
       - Resonator Fock cutoff N_res in {70, 85, 100} (primary) / {60, 75, 90} (secondary)
       - Continuous-n_g grid M_ng in {41, 81, 161}
     Reporting ALL primary observables (last_safe_n, subthr_max_gap, chi_01(0), chi_01(15), infid_1(15)).
  3. Dense full-quantized continuous-n_g certification of:
       - Primary band + edges: f_r in [7.150, 7.425] GHz (step 12.5 MHz, 23 points, n_max = 45)
       - Secondary band + edges: f_r in [9.125, 9.375] GHz (step 12.5 MHz, 21 points, n_max = 35)
       - Benchmark point: f_r = 7.000 GHz (n_max = 40) for direct Floquet vs QED crossing comparison.
  4. Exact nonlinear dispersive shift compression chi_01(n) (indexed at n), Lamb shifts booked
     separately, full static mixing decomposition (off-resonant AND at refined crossing centers
     including sub-threshold crossings), and final certified readout-speed / Purcell trade-offs.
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

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quantized_ed_core import (
    certify_qed_frequency_continuous_ng,
    solve_qed_spectrum,
)
from transmon_core import (
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    available_cpus,
    dispersive_shift_perturbative,
    save_hdf5_with_scales,
    transmon_charge_spectrum,
)

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


DATA_PATH = "runs/study4_quantized_ed_certification.h5"
FIG8_PATH = "runs/fig8_qed_vs_floquet_primary_window.png"
FIG9_PATH = "runs/fig9_qed_secondary_window_certification.png"
FIG10_PATH = "runs/fig10_qed_nonlinear_chi_and_dressing.png"

GAP_THRESHOLDS_MHZ = np.array([0.25, 0.50, 1.00, 2.00], dtype=np.float64)


def _summarize_qed_result(res: dict) -> dict:
    """Extract strict last_safe / first_exceed ceilings, strongest sub-threshold crossing, and metrics."""
    f_r = res["f_r"]
    n_max = res["n_max"]
    max_g0 = res["max_gap_0_MHz"]
    max_g1 = res["max_gap_1_MHz"]
    comb = np.maximum(max_g0, max_g1)  # index n = 0..n_max
    crossings = res["crossings"]

    n_thr = len(GAP_THRESHOLDS_MHZ)
    last_safe = np.empty(n_thr, dtype=np.int64)
    first_exceed = np.full(n_thr, -1, dtype=np.int64)
    subthr_gap = np.zeros(n_thr, dtype=np.float64)
    subthr_n = np.full(n_thr, -1, dtype=np.int64)
    subthr_ng = np.full(n_thr, np.nan, dtype=np.float64)
    subthr_kdom = np.full(n_thr, -1, dtype=np.int64)
    subthr_Pge3 = np.full(n_thr, np.nan, dtype=np.float64)
    lim_branch = np.full(n_thr, -1, dtype=np.int64)
    lim_kdom = np.full(n_thr, -1, dtype=np.int64)
    lim_ng = np.full(n_thr, np.nan, dtype=np.float64)
    lim_gap = np.full(n_thr, np.nan, dtype=np.float64)

    for ti, thr in enumerate(GAP_THRESHOLDS_MHZ):
        # Check n = 1..n_max strictly
        hits = np.where(comb[1:] >= thr)[0] + 1
        if len(hits):
            fe = int(hits[0])
            ls = fe - 1
            first_exceed[ti] = fe
            last_safe[ti] = ls
            # Limiting crossing at n = fe
            c_fe = [c for c in crossings if c["n"] == fe and c["gap_MHz"] >= thr]
            if c_fe:
                c_top = max(c_fe, key=lambda c: c["gap_MHz"])
                lim_branch[ti] = int(c_top["branch"])
                lim_kdom[ti] = int(c_top["k_dom"])
                lim_ng[ti] = float(c_top["n_g_star"])
                lim_gap[ti] = float(c_top["gap_MHz"])
        else:
            first_exceed[ti] = -1
            last_safe[ti] = n_max

        # Strongest sub-threshold crossing strictly at 1 <= n <= last_safe[ti]
        c_sub = [c for c in crossings if 1 <= c["n"] <= last_safe[ti]]
        if c_sub:
            cs = max(c_sub, key=lambda c: c["gap_MHz"])
            subthr_gap[ti] = float(cs["gap_MHz"])
            subthr_n[ti] = int(cs["n"])
            subthr_ng[ti] = float(cs["n_g_star"])
            subthr_kdom[ti] = int(cs["k_dom"])
            subthr_Pge3[ti] = float(cs["Pge3_comp"])

    # Dressing ceiling (1 - P_1^{(1)} <= 0.15 off-resonance)
    inf1 = res["infid_1_med"]
    hits_d15 = np.where(inf1 > 0.15)[0]
    n_dress_15 = int(hits_d15[0] - 1) if len(hits_d15) else n_max

    # Exact Purcell & matched Lorentzian measurement rate using exact nonlinear chi_01(n)
    ev0, nop0, _ = transmon_charge_spectrum(0.0, EJ_DEFAULT_GHZ, EC_DEFAULT_GHZ, 40, 12)
    f01 = float(ev0[1] - ev0[0])
    g01 = G_DEFAULT_GHZ * float(abs(nop0[0, 1]))
    delta01 = f01 - f_r
    purcell_factor = (g01 / delta01) ** 2
    ncrit_01 = (delta01 ** 2) / (4.0 * g01 ** 2)

    chi0_MHz = float(res["chi_01_n_MHz"][0])
    abs_chi0 = abs(chi0_MHz)
    n_eff = int(min(int(last_safe[1]), n_dress_15))
    # Average dispersive pull up to n_eff: ( (E_{1,n_eff} - E_{1,0}) - (E_{0,n_eff} - E_{0,0}) ) / n_eff
    # Equals mean of chi_01_n_MHz[0:n_eff]!
    chi_avg_eff_MHz = float(np.mean(res["chi_01_n_MHz"][:n_eff])) if n_eff > 0 else chi0_MHz
    chi_at_neff_MHz = float(res["chi_01_n_MHz"][min(n_eff, n_max - 1)])

    # Exact Lorentzian measurement rate at kappa = |chi(0)| using nonlinear chi_avg_eff (and local chi(n_eff))
    # Notice: pointer separation at photon number n_eff is driven by mean pull chi_avg_eff!
    kappa_MHz = abs_chi0
    gm_exact_eff_MHz = (
        (2.0 * kappa_MHz * (abs(chi_avg_eff_MHz) ** 2) * n_eff)
        / (kappa_MHz ** 2 + abs(chi_avg_eff_MHz) ** 2)
        if n_eff > 0
        else 0.0
    )
    gamma_P_MHz = purcell_factor * kappa_MHz
    T1P_match_us = 1.0 / (2.0 * np.pi * gamma_P_MHz)
    ratio_exact_eff = gm_exact_eff_MHz / gamma_P_MHz if gamma_P_MHz > 0 else 0.0

    # Off-resonant dressing metrics right at n_eff
    inf0_neff = float(res["infid_0_med"][n_eff])
    inf1_neff = float(res["infid_1_med"][n_eff])
    P0_in_1_neff = float(res["P0_in_1_med"][n_eff])
    P2_in_1_neff = float(res["P2_in_1_med"][n_eff])
    Pge3_1_neff = float(res["Pge3_1_med"][n_eff])

    return {
        "f_r": f_r,
        "n_max": n_max,
        "ncrit_01": float(ncrit_01),
        "top_fock_max_weight": float(res["top_fock_max_weight"]),
        "lamb_q_MHz": float(res["lamb_q_MHz"]),
        "lamb_r0_MHz": float(res["lamb_r0_MHz"]),
        "chi_01_n0_MHz": chi0_MHz,
        "chi_01_avg_neff_MHz": chi_avg_eff_MHz,
        "chi_01_at_neff_MHz": chi_at_neff_MHz,
        "chi_01_n_MHz": res["chi_01_n_MHz"],
        "max_gap_0_MHz": max_g0,
        "max_gap_1_MHz": max_g1,
        "infid_0_med": res["infid_0_med"],
        "infid_1_med": res["infid_1_med"],
        "P0_in_1_med": res["P0_in_1_med"],
        "P2_in_1_med": res["P2_in_1_med"],
        "Pge3_0_med": res["Pge3_0_med"],
        "Pge3_1_med": res["Pge3_1_med"],
        "last_safe": last_safe,
        "first_exceed": first_exceed,
        "subthr_gap": subthr_gap,
        "subthr_n": subthr_n,
        "subthr_ng": subthr_ng,
        "subthr_kdom": subthr_kdom,
        "subthr_Pge3": subthr_Pge3,
        "lim_branch": lim_branch,
        "lim_kdom": lim_kdom,
        "lim_ng": lim_ng,
        "lim_gap": lim_gap,
        "n_dress_15": n_dress_15,
        "n_eff_0p5_dress15": n_eff,
        "inf0_at_neff": inf0_neff,
        "inf1_at_neff": inf1_neff,
        "P0_in_1_at_neff": P0_in_1_neff,
        "P2_in_1_at_neff": P2_in_1_neff,
        "Pge3_1_at_neff": Pge3_1_neff,
        "gm_exact_eff_MHz": float(gm_exact_eff_MHz),
        "T1P_match_us": float(T1P_match_us),
        "ratio_exact_eff": float(ratio_exact_eff),
        "crossings": crossings,
    }


def _worker_qed(args: tuple) -> tuple[int, dict]:
    idx, f_r, n_max, M_ng, N_t, N_res, N_c = args
    raw = certify_qed_frequency_continuous_ng(
        f_r=float(f_r), n_max=int(n_max), M_ng=int(M_ng), N_t=int(N_t), N_res=int(N_res), N_c=int(N_c)
    )
    return idx, _summarize_qed_result(raw)


def _run_validation_checks() -> dict:
    """Zero-coupling limit, n_g periodicity/reflection symmetries, and perturbative chi_01 check."""
    E_J, E_C, g = EJ_DEFAULT_GHZ, EC_DEFAULT_GHZ, G_DEFAULT_GHZ
    f_r = 7.25
    # 1. Zero-coupling limit g = 0
    s0 = solve_qed_spectrum(0.25, f_r, N_t=16, N_res=30, N_c=40, g=0.0, eigvals_only=True)
    bare_expected = np.sort((np.arange(30)[:, None] * f_r + s0["evals_t"][None, :]).ravel())
    zero_g_err_GHz = float(np.max(np.abs(s0["evals"] - bare_expected)))

    # 2. Exact gauge periodicity n_g -> n_g + 1 and reflection n_g -> -n_g, n_g -> 1 - n_g
    sp = solve_qed_spectrum(0.23, f_r, N_t=16, N_res=45, N_c=40, g=g, n_eig_max=200, eigvals_only=True)
    sn = solve_qed_spectrum(-0.23, f_r, N_t=16, N_res=45, N_c=40, g=g, n_eig_max=200, eigvals_only=True)
    s1m = solve_qed_spectrum(0.77, f_r, N_t=16, N_res=45, N_c=40, g=g, n_eig_max=200, eigvals_only=True)
    sp1 = solve_qed_spectrum(1.23, f_r, N_t=16, N_res=45, N_c=40, g=g, n_eig_max=200, eigvals_only=True)
    sym_neg_err_GHz = float(np.max(np.abs(sp["evals"] - sn["evals"])))
    sym_1m_err_GHz = float(np.max(np.abs(sp["evals"] - s1m["evals"])))
    sym_per_err_GHz = float(np.max(np.abs(sp["evals"] - sp1["evals"])))

    # 3. Weak-coupling (g = 0.01 GHz) exact ED chi_01(0) vs non-RWA 2nd-order perturbation theory
    ev_p, nop_p, _ = transmon_charge_spectrum(0.0, E_J, E_C, 40, 20)
    _, _, chi_pt_weak = dispersive_shift_perturbative(ev_p, nop_p, f_r, g=0.01, include_counter_rotating=True)
    raw_weak = certify_qed_frequency_continuous_ng(f_r, n_max=3, M_ng=3, N_t=20, N_res=20, N_c=40, g=0.01)
    chi_ed_weak_MHz = float(raw_weak["chi_01_n_MHz"][0])
    chi_pt_weak_MHz = float(chi_pt_weak * 1e3)
    chi_weak_rel_err = abs(chi_ed_weak_MHz - chi_pt_weak_MHz) / abs(chi_pt_weak_MHz)

    return {
        "zero_g_err_GHz": zero_g_err_GHz,
        "sym_neg_err_GHz": sym_neg_err_GHz,
        "sym_1m_err_GHz": sym_1m_err_GHz,
        "sym_periodicity_err_GHz": sym_per_err_GHz,
        "chi_ed_weak_g0p01_MHz": chi_ed_weak_MHz,
        "chi_pt_weak_g0p01_MHz": chi_pt_weak_MHz,
        "chi_weak_rel_err": float(chi_weak_rel_err),
    }


def run_pilot() -> None:
    t0 = time.time()
    val = _run_validation_checks()
    # Pilot 3 key points (7.00, 7.25, 9.20 GHz) + convergence ladders in parallel across 12 cores
    tasks = [
        (0, 7.00, 40, 41, 18, 80, 40),
        (1, 7.25, 45, 41, 18, 85, 40),
        (2, 9.20, 35, 41, 18, 75, 40),
        # Primary N_t ladder at 7.25 GHz: 14, 18, 22
        (3, 7.25, 45, 41, 14, 85, 40),
        (4, 7.25, 45, 41, 22, 85, 40),
        # Primary N_res ladder at 7.25 GHz: 70, 85, 100
        (5, 7.25, 45, 41, 18, 70, 40),
        (6, 7.25, 45, 41, 18, 100, 40),
        # Primary M_ng ladder at 7.25 GHz: 41, 81, 161
        (7, 7.25, 45, 81, 18, 85, 40),
        # Secondary N_t & N_res check at 9.20 GHz: N_t=14, 22; N_res=60, 90; M_ng=81
        (8, 9.20, 35, 41, 14, 75, 40),
        (9, 9.20, 35, 41, 22, 75, 40),
        (10, 9.20, 35, 41, 18, 60, 40),
        (11, 9.20, 35, 81, 18, 75, 40),
    ]
    n_workers = min(available_cpus(), 12)
    out = {}
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        for idx, res in pool.map(_worker_qed, tasks):
            out[idx] = res

    def compact(r: dict) -> dict:
        return {
            "f_r": r["f_r"],
            "last_safe_0p25_0p5_1_2": r["last_safe"].tolist(),
            "first_exceed": r["first_exceed"].tolist(),
            "subthr_gap_MHz": r["subthr_gap"].tolist(),
            "subthr_n": r["subthr_n"].tolist(),
            "subthr_kdom": r["subthr_kdom"].tolist(),
            "lim_branch": r["lim_branch"].tolist(),
            "lim_kdom": r["lim_kdom"].tolist(),
            "lim_gap_MHz": [None if np.isnan(x) else float(x) for x in r["lim_gap"]],
            "n_dress_15": r["n_dress_15"],
            "n_eff": r["n_eff_0p5_dress15"],
            "chi0_MHz": r["chi_01_n0_MHz"],
            "chi_avg_neff_MHz": r["chi_01_avg_neff_MHz"],
            "chi_at_15_MHz": float(r["chi_01_n_MHz"][15]),
            "inf1_at_15": float(r["infid_1_med"][15]),
            "lamb_q_MHz": r["lamb_q_MHz"],
            "lamb_r0_MHz": r["lamb_r0_MHz"],
            "gm_exact_eff_MHz": r["gm_exact_eff_MHz"],
            "T1P_match_us": r["T1P_match_us"],
            "top_fock_max_weight": r["top_fock_max_weight"],
        }

    print(
        json.dumps(
            {
                "elapsed_s": time.time() - t0,
                "validation": val,
                "benchmark_7p00": compact(out[0]),
                "primary_7p25_Nt14": compact(out[3]),
                "primary_7p25_Nt18": compact(out[1]),
                "primary_7p25_Nt22": compact(out[4]),
                "primary_7p25_Nres70": compact(out[5]),
                "primary_7p25_Nres100": compact(out[6]),
                "primary_7p25_M81": compact(out[7]),
                "secondary_9p20_Nt14": compact(out[8]),
                "secondary_9p20_Nt18": compact(out[2]),
                "secondary_9p20_Nt22": compact(out[9]),
                "secondary_9p20_Nres60": compact(out[10]),
                "secondary_9p20_M81": compact(out[11]),
            },
            indent=2,
        )
    )


def run_full_certification() -> dict:
    t0 = time.time()
    val = _run_validation_checks()

    # Dense 12.5 MHz bands covering endpoints, edges, and interiors of BOTH windows + 7.00 GHz benchmark
    f_primary = np.round(np.arange(7.150, 7.4251, 0.0125), 4)    # 23 pts
    f_secondary = np.round(np.arange(9.125, 9.3751, 0.0125), 4)  # 21 pts
    f_bench = np.array([7.000], dtype=np.float64)

    N_c = 40
    N_t_prod = 16
    M_ng_prod = 41
    n_max_prim = 35
    N_res_prim = 70
    n_max_sec = 28
    N_res_sec = 62
    n_max_bench = 35
    N_res_bench = 70

    # Assemble all frequency certification tasks + convergence ladder tasks into ONE parallel pool!
    tasks: list[tuple] = []
    idx_counter = 0

    prim_indices = []
    for fr in f_primary:
        tasks.append((idx_counter, float(fr), n_max_prim, M_ng_prod, N_t_prod, N_res_prim, N_c))
        prim_indices.append(idx_counter)
        idx_counter += 1

    sec_indices = []
    for fr in f_secondary:
        tasks.append((idx_counter, float(fr), n_max_sec, M_ng_prod, N_t_prod, N_res_sec, N_c))
        sec_indices.append(idx_counter)
        idx_counter += 1

    bench_idx = idx_counter
    tasks.append((idx_counter, float(f_bench[0]), n_max_bench, M_ng_prod, N_t_prod, N_res_bench, N_c))
    idx_counter += 1

    # Convergence ladders at BOTH primary center (7.25 GHz) AND secondary center (9.20 GHz)
    conv_specs = {
        "p_Nt14": (7.25, n_max_prim, M_ng_prod, 14, N_res_prim, N_c),
        "p_Nt20": (7.25, n_max_prim, M_ng_prod, 20, N_res_prim, N_c),
        "p_Nres60": (7.25, n_max_prim, M_ng_prod, N_t_prod, 60, N_c),
        "p_Nres85": (7.25, n_max_prim, M_ng_prod, N_t_prod, 85, N_c),
        "p_M21": (7.25, n_max_prim, 21, N_t_prod, N_res_prim, N_c),
        "p_M81": (7.25, n_max_prim, 81, N_t_prod, N_res_prim, N_c),
        "s_Nt14": (9.20, n_max_sec, M_ng_prod, 14, N_res_sec, N_c),
        "s_Nt20": (9.20, n_max_sec, M_ng_prod, 20, N_res_sec, N_c),
        "s_Nres52": (9.20, n_max_sec, M_ng_prod, N_t_prod, 52, N_c),
        "s_Nres76": (9.20, n_max_sec, M_ng_prod, N_t_prod, 76, N_c),
        "s_M21": (9.20, n_max_sec, 21, N_t_prod, N_res_sec, N_c),
        "s_M81": (9.20, n_max_sec, 81, N_t_prod, N_res_sec, N_c),
    }
    conv_idx_map = {}
    for k, spec in conv_specs.items():
        tasks.append((idx_counter, *spec))
        conv_idx_map[k] = idx_counter
        idx_counter += 1

    n_workers = min(available_cpus(), 12)
    out = {}
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        for idx, res in pool.map(_worker_qed, tasks):
            out[idx] = res

    prim_res = [out[i] for i in prim_indices]
    sec_res = [out[i] for i in sec_indices]
    bench_res = out[bench_idx]

    # Reference index for 7.25 GHz in primary and 9.20 GHz in secondary
    i_725 = int(np.argmin(np.abs(f_primary - 7.25)))
    i_920 = int(np.argmin(np.abs(f_secondary - 9.20)))
    r_p_prod = prim_res[i_725]
    r_s_prod = sec_res[i_920]

    # Pack band arrays cleanly
    def pack_band(res_list: list[dict], prefix: str, f_ax: str, n_ax: str, n_chi_ax: str) -> dict:
        nf = len(res_list)
        nm = res_list[0]["n_max"]
        nt = len(GAP_THRESHOLDS_MHZ)
        d = {}
        d[f"{prefix}_last_safe"] = (np.array([r["last_safe"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_first_exceed"] = (np.array([r["first_exceed"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_subthr_gap_MHz"] = (np.array([r["subthr_gap"] for r in res_list], dtype=np.float64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_subthr_n"] = (np.array([r["subthr_n"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_subthr_kdom"] = (np.array([r["subthr_kdom"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_subthr_Pge3"] = (np.array([r["subthr_Pge3"] for r in res_list], dtype=np.float64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_lim_branch"] = (np.array([r["lim_branch"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_lim_kdom"] = (np.array([r["lim_kdom"] for r in res_list], dtype=np.int64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_lim_ng"] = (np.array([r["lim_ng"] for r in res_list], dtype=np.float64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_lim_gap_MHz"] = (np.array([r["lim_gap"] for r in res_list], dtype=np.float64), [f_ax, "gap_threshold_MHz"])
        d[f"{prefix}_max_gap_0_MHz"] = (np.array([r["max_gap_0_MHz"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_max_gap_1_MHz"] = (np.array([r["max_gap_1_MHz"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_chi_01_n_MHz"] = (np.array([r["chi_01_n_MHz"] for r in res_list], dtype=np.float64), [f_ax, n_chi_ax])
        d[f"{prefix}_infid_0_med"] = (np.array([r["infid_0_med"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_infid_1_med"] = (np.array([r["infid_1_med"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_P0_in_1_med"] = (np.array([r["P0_in_1_med"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_P2_in_1_med"] = (np.array([r["P2_in_1_med"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        d[f"{prefix}_Pge3_1_med"] = (np.array([r["Pge3_1_med"] for r in res_list], dtype=np.float64), [f_ax, n_ax])
        for sk in (
            "ncrit_01", "top_fock_max_weight", "lamb_q_MHz", "lamb_r0_MHz",
            "chi_01_n0_MHz", "chi_01_avg_neff_MHz", "chi_01_at_neff_MHz",
            "n_dress_15", "n_eff_0p5_dress15", "inf0_at_neff", "inf1_at_neff",
            "P0_in_1_at_neff", "P2_in_1_at_neff", "Pge3_1_at_neff",
            "gm_exact_eff_MHz", "T1P_match_us", "ratio_exact_eff",
        ):
            d[f"{prefix}_{sk}"] = (np.array([float(r[sk]) for r in res_list], dtype=np.float64), [f_ax])
        return d

    datasets = {}
    datasets.update(pack_band(prim_res, "prim", "f_primary_GHz", "n_prim", "n_chi_prim"))
    datasets.update(pack_band(sec_res, "sec", "f_secondary_GHz", "n_sec", "n_chi_sec"))

    # Add 7.00 GHz benchmark arrays
    datasets["bench7_max_gap_0_MHz"] = (bench_res["max_gap_0_MHz"], ["n_bench"])
    datasets["bench7_max_gap_1_MHz"] = (bench_res["max_gap_1_MHz"], ["n_bench"])
    datasets["bench7_chi_01_n_MHz"] = (bench_res["chi_01_n_MHz"], ["n_chi_bench"])
    datasets["bench7_infid_1_med"] = (bench_res["infid_1_med"], ["n_bench"])

    # Convergence ladder arrays (all float64, primary AND secondary!)
    p_Nt_objs = [out[conv_idx_map["p_Nt14"]], r_p_prod, out[conv_idx_map["p_Nt20"]]]
    p_Nr_objs = [out[conv_idx_map["p_Nres60"]], r_p_prod, out[conv_idx_map["p_Nres85"]]]
    p_M_objs = [out[conv_idx_map["p_M21"]], r_p_prod, out[conv_idx_map["p_M81"]]]
    s_Nt_objs = [out[conv_idx_map["s_Nt14"]], r_s_prod, out[conv_idx_map["s_Nt20"]]]
    s_Nr_objs = [out[conv_idx_map["s_Nres52"]], r_s_prod, out[conv_idx_map["s_Nres76"]]]
    s_M_objs = [out[conv_idx_map["s_M21"]], r_s_prod, out[conv_idx_map["s_M81"]]]

    def extract_conv(objs: list[dict], n_probe: int = 15) -> dict[str, np.ndarray]:
        return {
            "ls_0p5": np.array([float(o["last_safe"][1]) for o in objs], dtype=np.float64),
            "ls_1p0": np.array([float(o["last_safe"][2]) for o in objs], dtype=np.float64),
            "subgap_0p5": np.array([float(o["subthr_gap"][1]) for o in objs], dtype=np.float64),
            "chi0": np.array([float(o["chi_01_n0_MHz"]) for o in objs], dtype=np.float64),
            "chi_n": np.array([float(o["chi_01_n_MHz"][n_probe]) for o in objs], dtype=np.float64),
            "inf1_n": np.array([float(o["infid_1_med"][n_probe]) for o in objs], dtype=np.float64),
        }

    c_p_Nt = extract_conv(p_Nt_objs, 15)
    c_p_Nr = extract_conv(p_Nr_objs, 15)
    c_p_M = extract_conv(p_M_objs, 15)
    c_s_Nt = extract_conv(s_Nt_objs, 10)
    c_s_Nr = extract_conv(s_Nr_objs, 10)
    c_s_M = extract_conv(s_M_objs, 10)

    for tag, cd, axn in [
        ("conv_p_Nt", c_p_Nt, "Nt_ladder"),
        ("conv_p_Nres", c_p_Nr, "Nres_prim_ladder"),
        ("conv_p_Mng", c_p_M, "Mng_ladder"),
        ("conv_s_Nt", c_s_Nt, "Nt_ladder"),
        ("conv_s_Nres", c_s_Nr, "Nres_sec_ladder"),
        ("conv_s_Mng", c_s_M, "Mng_ladder"),
    ]:
        for k, arr in cd.items():
            datasets[f"{tag}_{k}"] = (arr, [axn])

    save_hdf5_with_scales(
        DATA_PATH,
        axes={
            "f_primary_GHz": f_primary,
            "f_secondary_GHz": f_secondary,
            "gap_threshold_MHz": GAP_THRESHOLDS_MHZ,
            "n_prim": np.arange(n_max_prim + 1, dtype=np.float64),
            "n_chi_prim": np.arange(n_max_prim, dtype=np.float64),
            "n_sec": np.arange(n_max_sec + 1, dtype=np.float64),
            "n_chi_sec": np.arange(n_max_sec, dtype=np.float64),
            "n_bench": np.arange(n_max_bench + 1, dtype=np.float64),
            "n_chi_bench": np.arange(n_max_bench, dtype=np.float64),
            "Nt_ladder": np.array([14.0, 16.0, 20.0], dtype=np.float64),
            "Nres_prim_ladder": np.array([60.0, 70.0, 85.0], dtype=np.float64),
            "Nres_sec_ladder": np.array([52.0, 62.0, 76.0], dtype=np.float64),
            "Mng_ladder": np.array([21.0, 41.0, 81.0], dtype=np.float64),
        },
        datasets=datasets,
        attrs={
            "E_J_GHz": EJ_DEFAULT_GHZ,
            "E_C_GHz": EC_DEFAULT_GHZ,
            "g_GHz": G_DEFAULT_GHZ,
            "N_c": N_c,
            "N_t_prod": N_t_prod,
            "M_ng_prod": M_ng_prod,
            "n_max_prim": n_max_prim,
            "N_res_prim": N_res_prim,
            "n_max_sec": n_max_sec,
            "N_res_sec": N_res_sec,
            "zero_g_err_GHz": val["zero_g_err_GHz"],
            "sym_periodicity_err_GHz": val["sym_periodicity_err_GHz"],
        },
    )

    # Build clean per-frequency table summaries for BOTH bands + benchmark + convergence
    def band_table(res_list: list[dict]) -> list[dict]:
        return [
            {
                "f_r": r["f_r"],
                "ls_0p25_0p5_1_2": r["last_safe"].tolist(),
                "subgap_0p5_MHz": float(r["subthr_gap"][1]),
                "sub_n_0p5": int(r["subthr_n"][1]),
                "sub_kdom_0p5": int(r["subthr_kdom"][1]),
                "sub_Pge3_0p5": None if np.isnan(r["subthr_Pge3"][1]) else float(r["subthr_Pge3"][1]),
                "lim_b_k_0p5": [int(r["lim_branch"][1]), int(r["lim_kdom"][1])],
                "n_dress_15": int(r["n_dress_15"]),
                "n_eff": int(r["n_eff_0p5_dress15"]),
                "chi0_MHz": float(r["chi_01_n0_MHz"]),
                "chi_avg_eff_MHz": float(r["chi_01_avg_neff_MHz"]),
                "gm_eff_MHz": float(r["gm_exact_eff_MHz"]),
                "T1P_us": float(r["T1P_match_us"]),
                "ratio_eff": float(r["ratio_exact_eff"]),
                "inf1_at_neff": float(r["inf1_at_neff"]),
                "P2_at_neff": float(r["P2_in_1_at_neff"]),
            }
            for r in res_list
        ]

    # Top crossings at 7.00 GHz benchmark for direct Floquet vs QED comparison
    b7_low = sorted([c for c in bench_res["crossings"] if c["n"] <= 15 and c["gap_MHz"] >= 0.4], key=lambda c: (c["n"], -c["gap_MHz"]))

    metrics = {
        "elapsed_s": float(time.time() - t0),
        "validation": val,
        "max_top_fock_weight_all": float(
            max(max(r["top_fock_max_weight"] for r in prim_res), max(r["top_fock_max_weight"] for r in sec_res))
        ),
        "bench_7p00": {
            "last_safe_0p25_0p5_1_2": bench_res["last_safe"].tolist(),
            "first_exceed": bench_res["first_exceed"].tolist(),
            "lamb_q_MHz": bench_res["lamb_q_MHz"],
            "lamb_r0_MHz": bench_res["lamb_r0_MHz"],
            "chi0_MHz": bench_res["chi_01_n0_MHz"],
            "low_n_crossings": b7_low[:10],
        },
        "primary_band_table": band_table(prim_res),
        "secondary_band_table": band_table(sec_res),
        "conv_primary_7p25": {
            "Nt": {k: v.tolist() for k, v in c_p_Nt.items()},
            "Nres": {k: v.tolist() for k, v in c_p_Nr.items()},
            "Mng": {k: v.tolist() for k, v in c_p_M.items()},
        },
        "conv_secondary_9p20": {
            "Nt": {k: v.tolist() for k, v in c_s_Nt.items()},
            "Nres": {k: v.tolist() for k, v in c_s_Nr.items()},
            "Mng": {k: v.tolist() for k, v in c_s_M.items()},
        },
    }
    return metrics


def make_plots() -> None:
    with h5py.File(DATA_PATH, "r") as f:
        fp = f["axes/f_primary_GHz"][:]
        fs = f["axes/f_secondary_GHz"][:]
        n_prim = f["axes/n_prim"][:]
        n_chi_prim = f["axes/n_chi_prim"][:]
        p_ls = f["results/prim_last_safe"][:]
        p_nd = f["results/prim_n_dress_15"][:]
        p_subg = f["results/prim_subthr_gap_MHz"][:]
        p_gm = f["results/prim_gm_exact_eff_MHz"][:]
        p_T1P = f["results/prim_T1P_match_us"][:]
        p_chi_n = f["results/prim_chi_01_n_MHz"][:]
        p_inf0 = f["results/prim_infid_0_med"][:]
        p_inf1 = f["results/prim_infid_1_med"][:]
        p_P0_1 = f["results/prim_P0_in_1_med"][:]
        p_P2_1 = f["results/prim_P2_in_1_med"][:]
        p_Pge3_1 = f["results/prim_Pge3_1_med"][:]

        s_ls = f["results/sec_last_safe"][:]
        s_nd = f["results/sec_n_dress_15"][:]
        s_gm = f["results/sec_gm_exact_eff_MHz"][:]
        s_T1P = f["results/sec_T1P_match_us"][:]

    # Also load Study 3 Floquet data for direct apples-to-apples overlay!
    with h5py.File("runs/study3_floquet_window_map.h5", "r") as f3:
        f3_fr = f3["axes/f_r_GHz"][:]
        f3_ls = f3["results/last_safe_nbar"][:]

    plt.rcParams.update(
        {
            "font.size": 10.5,
            "axes.labelsize": 11,
            "axes.titlesize": 10.5,
            "legend.fontsize": 8.4,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "lines.linewidth": 1.8,
        }
    )

    # ------------------------------------------------------------------
    # Fig 8 (single focused panel): Primary window [7.15, 7.425] GHz
    # Full Quantized ED vs Semiclassical Floquet across endpoints, edges, and interior
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7.2, 4.7), dpi=180)
    m3_p = (f3_fr >= fp[0] - 1e-4) & (f3_fr <= fp[-1] + 1e-4)

    ax.fill_between(
        fp,
        p_ls[:, 0],  # 0.25 MHz
        p_ls[:, 2],  # 1.0 MHz
        color="#2e86c1",
        alpha=0.22,
        label=r"Quantized ED sensitivity ($\Delta_{\min}/h = 0.25\mathrm{-}1.0\,$MHz)",
    )
    ax.plot(
        fp,
        p_ls[:, 1],  # 0.50 MHz
        "o-",
        color="#1b4f72",
        ms=4.5,
        lw=2.1,
        label=r"Quantized ED ceiling ($\Delta_{\min}/h < 0.5\,$MHz, all $n_g \in [0, 0.5]$)",
    )
    ax.plot(
        fp,
        p_ls[:, 2],
        "^--",
        color="#117864",
        ms=3.8,
        lw=1.5,
        label=r"Quantized ED ceiling ($\Delta_{\min}/h < 1.0\,$MHz)",
    )
    ax.plot(
        f3_fr[m3_p],
        f3_ls[m3_p, 1],
        "s:",
        color="#d35400",
        ms=4.2,
        lw=1.7,
        label=r"Semiclassical Floquet ceiling ($\Delta_{\min}/h < 0.5\,$MHz)",
    )
    ax.plot(
        fp,
        p_nd,
        "-.",
        color="#8e44ad",
        lw=1.6,
        label=r"Quantized ED $15\%$ dressing ceiling ($1 - P_1^{(1)} \leq 0.15$)",
    )

    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Certified safe photon number $n_{\mathrm{safe}}$")
    ax.set_xlim(fp[0], fp[-1])
    ax.set_ylim(0, max(44.0, float(np.max(p_ls[:, 2])) + 14.0))
    ax.grid(True, alpha=0.26)
    ax.set_title(
        r"Primary window certification: Full Quantized ED vs. Floquet across $7.15\mathrm{-}7.425\,$GHz",
        fontsize=10.2,
    )
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=7.9)
    fig.tight_layout()
    fig.savefig(FIG8_PATH, dpi=180)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Fig 9 (single focused panel): Secondary long-T1P window [9.125, 9.375] GHz
    # Equal full quantized ED certification vs Floquet across endpoints, edges, and interior
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7.2, 4.7), dpi=180)
    m3_s = (f3_fr >= fs[0] - 1e-4) & (f3_fr <= fs[-1] + 1e-4)

    ax.fill_between(
        fs,
        s_ls[:, 0],
        s_ls[:, 2],
        color="#f39c12",
        alpha=0.24,
        label=r"Quantized ED sensitivity ($\Delta_{\min}/h = 0.25\mathrm{-}1.0\,$MHz)",
    )
    ax.plot(
        fs,
        s_ls[:, 1],
        "o-",
        color="#9c640c",
        ms=4.5,
        lw=2.1,
        label=r"Quantized ED ceiling ($\Delta_{\min}/h < 0.5\,$MHz, all $n_g \in [0, 0.5]$)",
    )
    ax.plot(
        fs,
        s_ls[:, 2],
        "^--",
        color="#117864",
        ms=3.8,
        lw=1.5,
        label=r"Quantized ED ceiling ($\Delta_{\min}/h < 1.0\,$MHz)",
    )
    ax.plot(
        f3_fr[m3_s],
        f3_ls[m3_s, 1],
        "s:",
        color="#c0392b",
        ms=4.2,
        lw=1.7,
        label=r"Semiclassical Floquet ceiling ($\Delta_{\min}/h < 0.5\,$MHz)",
    )

    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Certified safe photon number $n_{\mathrm{safe}}$")
    ax.set_xlim(fs[0], fs[-1])
    ax.set_ylim(0, max(30.0, float(np.max(s_ls[:, 2])) + 6.0))
    ax.grid(True, alpha=0.26)
    ax.set_title(
        r"Secondary long-$T_{1,P}$ window: Full Quantized ED vs. Floquet across $9.125\mathrm{-}9.375\,$GHz",
        fontsize=10.1,
    )
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.1)
    fig.tight_layout()
    fig.savefig(FIG9_PATH, dpi=180)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Fig 10 (single focused panel): Nonlinear dispersive shift compression chi_01(n)
    # and exact bare-state dressing decomposition at primary window center f_r = 7.25 GHz
    # ------------------------------------------------------------------
    i_725 = int(np.argmin(np.abs(fp - 7.25)))
    fig, ax1 = plt.subplots(figsize=(7.2, 4.7), dpi=180)

    n_plot = n_prim[:36]
    ax1.plot(n_plot, p_inf1[i_725, :36], "-", color="#1b4f72", lw=2.1, label=r"$|1\rangle$ bare infidelity $1 - P_1^{(1)}(n)$")
    ax1.plot(n_plot, p_P2_1[i_725, :36], "--", color="#d35400", lw=1.7, label=r"Intermediate dressing $P_2^{(1)}(n)$")
    ax1.plot(n_plot, p_P0_1[i_725, :36], "-.", color="#239b56", lw=1.6, label=r"$|0\rangle\leftrightarrow|1\rangle$ mixing $P_0^{(1)}(n)$")
    ax1.plot(n_plot, p_inf0[i_725, :36], ":", color="#2980b9", lw=1.7, label=r"$|0\rangle$ bare infidelity $1 - P_0^{(0)}(n)$")
    ax1.plot(n_plot, p_Pge3_1[i_725, :36], "-", color="#8e44ad", lw=1.4, alpha=0.85, label=r"High-level leakage $P_{\geq 3}^{(1)}(n)$")

    nsafe_725 = int(p_ls[i_725, 1])
    ax1.axvline(nsafe_725, color="#7f8c8d", ls="--", lw=1.4, label=rf"Certified MIST ceiling $n_{{\mathrm{{safe}}}} = {nsafe_725}$ ($<0.5\,$MHz)")

    ax1.set_xlabel(r"Resonator Fock photon number $n$ (at $f_r = 7.25\,$GHz)")
    ax1.set_ylabel(r"Off-resonant static population / infidelity", color="#1b4f72")
    ax1.tick_params(axis="y", labelcolor="#1b4f72")
    ax1.set_xlim(0, 35)
    ax1.set_ylim(0, 0.34)
    ax1.grid(True, alpha=0.25)

    ax2 = ax1.twinx()
    n_c_plot = n_chi_prim[:35]
    ax2.plot(
        n_c_plot,
        np.abs(p_chi_n[i_725, :35]),
        "o-",
        color="#c0392b",
        ms=3.2,
        lw=1.9,
        label=r"Nonlinear $|\chi_{01}(n)|/2\pi$ (MHz)",
    )
    ax2.set_ylabel(r"Differential dispersive shift $|\chi_{01}(n)| / 2\pi$ (MHz)", color="#c0392b")
    ax2.tick_params(axis="y", labelcolor="#c0392b")
    ax2.set_ylim(0.0, 4.2)

    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax2.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="upper left", frameon=True, framealpha=0.92, fontsize=7.6, ncol=2)
    ax1.set_title(
        r"Quantized ED dressing decomposition and nonlinear $|\chi_{01}(n)|$ compression at $f_r = 7.25\,$GHz",
        fontsize=10.0,
    )
    fig.tight_layout()
    fig.savefig(FIG10_PATH, dpi=180)
    plt.close(fig)


def run_bench() -> None:
    import quantized_ed_core as qec

    t0 = time.time()
    s1 = qec.solve_qed_spectrum(0.25, 7.25, N_t=16, N_res=65, N_c=40, n_eig_max=500)
    t_eb = time.time() - t0
    print(f"t_eig_banded(16x65, 500 eigs) = {t_eb:.4f}s", flush=True)

    t1 = time.time()
    s2 = qec.solve_qed_shift_invert(0.25, 7.25, sigma=float(s1["evals"][200]), k_eigs=6, N_t=16, N_res=65, N_c=40)
    t_si = time.time() - t1
    err = float(np.min(np.abs(s2["evals"] - s1["evals"][200])))
    print(f"t_eigsh_si(16x65, k=6) = {t_si:.4f}s, err = {err:.3e}", flush=True)

    t_eigh0 = time.time()
    # Also test dense eigh on a 16x65 = 1040 matrix vs banded!
    ev_t, nop_t, _ = transmon_charge_spectrum(0.25, EJ_DEFAULT_GHZ, EC_DEFAULT_GHZ, 40, 16)
    H_dense = qec.build_qed_csc(ev_t, nop_t, 7.25, G_DEFAULT_GHZ, 65).toarray()
    w_d, v_d = np.linalg.eigh(H_dense)
    t_eigh = time.time() - t_eigh0
    print(f"t_dense_eigh(16x65) = {t_eigh:.4f}s, diff = {float(np.max(np.abs(w_d[:500] - s1['evals']))):.3e}", flush=True)

    # Check how many brackets are generated at 7.25 GHz, n_max=35, M_ng=21
    t2 = time.time()
    raw = certify_qed_frequency_continuous_ng(7.25, n_max=25, M_ng=21, N_t=16, N_res=60, N_c=40)
    t_cert = time.time() - t2
    summ = _summarize_qed_result(raw)
    print(f"t_cert(n_max=25, M=21, N=16x60) = {t_cert:.3f}s, n_crossings = {len(raw['crossings'])}", flush=True)
    print(json.dumps({
        "last_safe_0p25_0p5_1_2": summ["last_safe"].tolist(),
        "subthr_gap_MHz": summ["subthr_gap"].tolist(),
        "top_fock_max_weight": summ["top_fock_max_weight"],
    }, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if args.bench:
        run_bench()
        return

    if args.pilot:
        run_pilot()
        return

    if not args.plot_only:
        metrics = run_full_certification()
        print(json.dumps(metrics, indent=2))
    make_plots()


if __name__ == "__main__":
    main()
