"""Stage 4: Full quantized transmon-resonator exact diagonalization (cQED ED)
certification of BOTH primary (above-qubit Mathieu-bandgap) and secondary
(below-qubit low-Purcell) operating windows across endpoints, edges, interior
frequencies, and continuous offset charge n_g in [0, 0.5].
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
from scipy.linalg import eig_banded, eigh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cqed_ed_core import build_cqed_banded, build_cqed_sparse, certify_frequency_cqed
from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_01_GHZ,
    bare_transmon_eigensystem,
    get_worker_count,
    measurement_rate_and_purcell,
    reference_coupling_scale,
    save_h5_with_scales,
)

H5_PATH = "runs/stage4_cqed_validation.h5"
FIG_C06 = "runs/fig_c06_cqed_primary_window.png"
FIG_C07 = "runs/fig_c07_cqed_secondary_and_dressing.png"

_WORKER_CACHE: dict[str, Any] = {}


def _init_cqed_worker(n_ng: int, n_cut: int, n_t: int, g_charge: float) -> None:
    ng_grid = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    bare_cache = [
        bare_transmon_eigensystem(float(ng), n_cut=n_cut, n_levels=n_t) for ng in ng_grid
    ]
    _WORKER_CACHE["ng_grid"] = ng_grid
    _WORKER_CACHE["bare_cache"] = bare_cache
    _WORKER_CACHE["n_cut"] = n_cut
    _WORKER_CACHE["n_t"] = n_t
    _WORKER_CACHE["g_charge"] = g_charge


def _worker_certify(args_tuple: tuple) -> dict[str, Any]:
    f_r, n_max, n_cav = args_tuple
    return certify_frequency_cqed(
        float(f_r),
        _WORKER_CACHE["g_charge"],
        n_max=int(n_max),
        ng_grid=_WORKER_CACHE["ng_grid"],
        n_t=_WORKER_CACHE["n_t"],
        n_cav=int(n_cav),
        n_cut=_WORKER_CACHE["n_cut"],
        xatol=1e-8,
        bare_cache=_WORKER_CACHE["bare_cache"],
    )


def run_pilot() -> dict[str, Any]:
    """Verify banded vs dense vs sparse Hamiltonian identity to machine precision,
    and time full continuous-n_g cQED certification at f_r = 7.30 GHz and f_r = 3.10 GHz.
    """
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()

    # 1. Exact identity check: banded vs sparse vs dense H_cQED
    ev_t, _, nop = bare_transmon_eigensystem(0.23, n_cut=40, n_levels=14)
    ab = build_cqed_banded(ev_t, nop, 7.30, g_charge, n_cav=30)
    h_sp = build_cqed_sparse(ev_t, nop, 7.30, g_charge, n_cav=30)
    h_dense = h_sp.toarray()
    w_band = eig_banded(ab, lower=True, eigvals_only=True)
    w_dense = eigh(h_dense, eigvals_only=True)
    band_vs_dense_err = float(np.max(np.abs(w_band - w_dense)))

    # 2. Pilot full continuous-n_g cQED certification at primary (7.30 GHz) & secondary (3.10 GHz)
    t1 = time.perf_counter()
    ng_grid = np.linspace(0.0, 0.5, 51, dtype=np.float64)
    res_730 = certify_frequency_cqed(
        7.30, g_charge, n_max=30, ng_grid=ng_grid, n_t=16, n_cav=65, n_cut=40
    )
    t_730 = time.perf_counter() - t1

    t2 = time.perf_counter()
    res_310 = certify_frequency_cqed(
        3.10, g_charge, n_max=25, ng_grid=ng_grid, n_t=16, n_cav=60, n_cut=40
    )
    t_310 = time.perf_counter() - t2

    def compact(r: dict[str, Any]) -> dict[str, Any]:
        ns = r["thr05"]["last_safe_n"]
        return {
            "f_r_ghz": r["f_r_ghz"],
            "thr01": r["thr01"],
            "thr05": r["thr05"],
            "thr10": r["thr10"],
            "thr05_j0": r["thr05_j0"],
            "thr05_j1": r["thr05_j1"],
            "strongest_sub_rec": r["strongest_sub_rec"],
            "first_exc_rec": r["first_exc_rec"],
            "chi_n0_mhz": float(r["chi_med_mhz"][0]),
            "chi_n10_mhz": float(r["chi_med_mhz"][10]),
            "chi_n15_mhz": float(r["chi_med_mhz"][15]),
            "med_infid1_n10": float(r["med_infid1"][10]),
            "med_p2_1_n10": float(r["med_p2_1"][10]),
            "med_infid1_n15": float(r["med_infid1"][15]),
            "med_p2_1_n15": float(r["med_p2_1"][15]),
            "med_infid0_n15": float(r["med_infid0"][15]),
            "med_infid1_at_nsafe": float(r["med_infid1"][ns]),
            "n_crossings_detected": len(r["all_crossings"]),
        }

    return {
        "total_elapsed_s": time.perf_counter() - t0,
        "t_730_s": t_730,
        "t_310_s": t_310,
        "band_vs_dense_max_err_ghz": band_vs_dense_err,
        "res_730": compact(res_730),
        "res_310": compact(res_310),
    }


def _worker_conv_task(args_tuple: tuple) -> dict[str, Any]:
    label, f_r, n_max, n_ng, n_t, n_cav, n_cut, g_charge = args_tuple
    ng_grid = np.linspace(0.0, 0.5, int(n_ng), dtype=np.float64)
    res = certify_frequency_cqed(
        float(f_r), float(g_charge), n_max=int(n_max), ng_grid=ng_grid,
        n_t=int(n_t), n_cav=int(n_cav), n_cut=int(n_cut), xatol=1e-8
    )
    return {"label": label, "res": res}


def run_full_stage4() -> dict[str, Any]:
    t0 = time.perf_counter()
    f01, alpha, n01, g_charge = reference_coupling_scale()
    n_workers = get_worker_count()

    # Exact banded vs dense check
    ev_t, _, nop = bare_transmon_eigensystem(0.23, n_cut=40, n_levels=14)
    w_band = eig_banded(build_cqed_banded(ev_t, nop, 7.30, g_charge, 30), lower=True, eigvals_only=True)
    w_dense = eigh(build_cqed_sparse(ev_t, nop, 7.30, g_charge, 30).toarray(), eigvals_only=True)
    band_vs_dense_err = float(np.max(np.abs(w_band - w_dense)))

    # 1. Primary window + flanking shoulders: [7.175, 7.425] GHz at 25 MHz spacing (11 freqs)
    fr_primary = np.round(np.arange(7.175, 7.425 + 1e-9, 0.025), 4)
    # 2. Secondary below-qubit low-Purcell window: [3.000, 3.350] GHz at 25 MHz spacing (15 freqs)
    fr_secondary = np.round(np.arange(3.000, 3.350 + 1e-9, 0.025), 4)

    n_max_prim = 30
    n_max_sec = 25
    n_t_prod = 16
    n_cav_prim = 65
    n_cav_sec = 60
    n_ng_prod = 51
    n_cut_prod = 40

    tasks_prim = [(float(fr), n_max_prim, n_cav_prim) for fr in fr_primary]
    tasks_sec = [(float(fr), n_max_sec, n_cav_sec) for fr in fr_secondary]

    with concurrent.futures.ProcessPoolExecutor(
        max_workers=n_workers,
        initializer=_init_cqed_worker,
        initargs=(n_ng_prod, n_cut_prod, n_t_prod, g_charge),
    ) as ex:
        res_prim = list(ex.map(_worker_certify, tasks_prim))
        res_sec = list(ex.map(_worker_certify, tasks_sec))

    # 3. Parallelized formal Hilbert-space truncation (N_t, N_cav) AND n_g-mesh convergence ladders
    #    on BOTH primary (f_r = 7.300 GHz) AND secondary (f_r = 3.100 GHz) windows!
    cutoff_ladder = [(14, 55), (16, 65), (20, 80)]
    ng_mesh_ladder = [31, 51, 101]
    conv_tasks = []
    for idx_c, (nt_c, ncav_c) in enumerate(cutoff_ladder):
        conv_tasks.append((f"prim_cut_{idx_c}", 7.300, 30, 51, nt_c, ncav_c, 40, g_charge))
        conv_tasks.append((f"sec_cut_{idx_c}", 3.100, 25, 51, nt_c, ncav_c - 5, 40, g_charge))
    for idx_m, nm in enumerate(ng_mesh_ladder):
        conv_tasks.append((f"prim_mesh_{idx_m}", 7.300, 30, nm, 16, 65, 40, g_charge))
        conv_tasks.append((f"sec_mesh_{idx_m}", 3.100, 25, nm, 16, 60, 40, g_charge))

    with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers) as ex:
        conv_out_list = list(ex.map(_worker_conv_task, conv_tasks))
    conv_by_lbl = {item["label"]: item["res"] for item in conv_out_list}

    conv_prim_cut = {"strongest_below_mhz": [], "chi_n0_mhz": [], "chi_n15_mhz": [], "infid1_n15": [], "p2_1_n15": [], "n_safe_0p5": []}
    conv_sec_cut = {"strongest_below_mhz": [], "chi_n0_mhz": [], "chi_n10_mhz": [], "infid1_n10": [], "p2_1_n10": [], "n_safe_0p5": []}
    for idx_c in range(len(cutoff_ladder)):
        rp = conv_by_lbl[f"prim_cut_{idx_c}"]
        conv_prim_cut["n_safe_0p5"].append(float(rp["thr05"]["last_safe_n"]))
        conv_prim_cut["strongest_below_mhz"].append(float(rp["thr05"]["strongest_below_mhz"]))
        conv_prim_cut["chi_n0_mhz"].append(float(rp["chi_med_mhz"][0]))
        conv_prim_cut["chi_n15_mhz"].append(float(rp["chi_med_mhz"][15]))
        conv_prim_cut["infid1_n15"].append(float(rp["med_infid1"][15]))
        conv_prim_cut["p2_1_n15"].append(float(rp["med_p2_1"][15]))

        rs = conv_by_lbl[f"sec_cut_{idx_c}"]
        conv_sec_cut["n_safe_0p5"].append(float(rs["thr05"]["last_safe_n"]))
        conv_sec_cut["strongest_below_mhz"].append(float(rs["thr05"]["strongest_below_mhz"]))
        conv_sec_cut["chi_n0_mhz"].append(float(rs["chi_med_mhz"][0]))
        conv_sec_cut["chi_n10_mhz"].append(float(rs["chi_med_mhz"][10]))
        conv_sec_cut["infid1_n10"].append(float(rs["med_infid1"][10]))
        conv_sec_cut["p2_1_n10"].append(float(rs["med_p2_1"][10]))

    conv_prim_mesh = {"n_safe_0p5": [], "strongest_below_mhz": [], "max_gap_n20_mhz": []}
    conv_sec_mesh = {"n_safe_0p5": [], "strongest_below_mhz": [], "max_gap_n15_mhz": []}
    for idx_m in range(len(ng_mesh_ladder)):
        rp = conv_by_lbl[f"prim_mesh_{idx_m}"]
        conv_prim_mesh["n_safe_0p5"].append(float(rp["thr05"]["last_safe_n"]))
        conv_prim_mesh["strongest_below_mhz"].append(float(rp["thr05"]["strongest_below_mhz"]))
        conv_prim_mesh["max_gap_n20_mhz"].append(float(rp["combined_gap_mhz"][20]))

        rs = conv_by_lbl[f"sec_mesh_{idx_m}"]
        conv_sec_mesh["n_safe_0p5"].append(float(rs["thr05"]["last_safe_n"]))
        conv_sec_mesh["strongest_below_mhz"].append(float(rs["thr05"]["strongest_below_mhz"]))
        conv_sec_mesh["max_gap_n15_mhz"].append(float(rs["combined_gap_mhz"][15]))

    # Load Stage 3 Floquet ceilings at matching frequencies for direct Floquet vs cQED comparison
    with h5py.File("runs/stage3_frequency_landscape.h5", "r") as f3:
        fr3 = f3["axes/fr"][:]
        floq_ns05_all = f3["results/n_safe_0p5"][:]
        floq_ncomb_all = f3["results/n_op_combined"][:]
        floq_chi_all = f3["results/chi_full_mhz"][:]

    def lookup_floq(fr_arr: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        ns_out = np.empty_like(fr_arr)
        nc_out = np.empty_like(fr_arr)
        ch_out = np.empty_like(fr_arr)
        for idx, fv in enumerate(fr_arr):
            j = int(np.argmin(np.abs(fr3 - fv)))
            ns_out[idx] = floq_ns05_all[j]
            nc_out[idx] = floq_ncomb_all[j]
            ch_out[idx] = floq_chi_all[j]
        return ns_out, nc_out, ch_out

    floq_prim_ns05, floq_prim_ncomb, _ = lookup_floq(fr_primary)
    floq_sec_ns05, floq_sec_ncomb, _ = lookup_floq(fr_secondary)

    # Pack band results cleanly into float64 arrays
    def pack_band(res_list: list[dict[str, Any]], n_max: int) -> dict[str, Any]:
        n_f = len(res_list)
        n_len = n_max + 1
        out = {
            "n_safe_0p1": np.empty(n_f, dtype=np.float64),
            "n_safe_0p5": np.empty(n_f, dtype=np.float64),
            "n_exc_0p5": np.empty(n_f, dtype=np.float64),
            "strongest_below_0p5_mhz": np.empty(n_f, dtype=np.float64),
            "n_safe_1p0": np.empty(n_f, dtype=np.float64),
            "n_safe_j0_0p5": np.empty(n_f, dtype=np.float64),
            "n_safe_j1_0p5": np.empty(n_f, dtype=np.float64),
            "n_safe_infid10": np.empty(n_f, dtype=np.float64),
            "n_op_combined": np.empty(n_f, dtype=np.float64),
            "gap0_2d": np.empty((n_f, n_len), dtype=np.float64),
            "gap1_2d": np.empty((n_f, n_len), dtype=np.float64),
            "chi_2d": np.empty((n_f, n_len), dtype=np.float64),
            "infid0_2d": np.empty((n_f, n_len), dtype=np.float64),
            "infid1_2d": np.empty((n_f, n_len), dtype=np.float64),
            "p2_1_2d": np.empty((n_f, n_len), dtype=np.float64),
            "p0_1_2d": np.empty((n_f, n_len), dtype=np.float64),
            "pge3_1_2d": np.empty((n_f, n_len), dtype=np.float64),
            "gm_match_comb_mhz": np.empty(n_f, dtype=np.float64),
            "gm_5m_comb_mhz": np.empty(n_f, dtype=np.float64),
            "t1p_match_us": np.empty(n_f, dtype=np.float64),
            "t1p_5m_us": np.empty(n_f, dtype=np.float64),
            "ratio_gm_gp_comb": np.empty(n_f, dtype=np.float64),
            "rows_summary": [],
        }
        for i, r in enumerate(res_list):
            fr = r["f_r_ghz"]
            delta = f01 - fr
            ns05 = r["thr05"]["last_safe_n"]
            nex05 = r["thr05"]["first_exceed_n"]
            out["n_safe_0p1"][i] = r["thr01"]["last_safe_n"]
            out["n_safe_0p5"][i] = ns05
            out["n_exc_0p5"][i] = float(nex05) if nex05 is not None else np.nan
            out["strongest_below_0p5_mhz"][i] = r["thr05"]["strongest_below_mhz"]
            out["n_safe_1p0"][i] = r["thr10"]["last_safe_n"]
            out["n_safe_j0_0p5"][i] = r["thr05_j0"]["last_safe_n"]
            out["n_safe_j1_0p5"][i] = r["thr05_j1"]["last_safe_n"]
            out["gap0_2d"][i] = r["max_gap0_mhz"]
            out["gap1_2d"][i] = r["max_gap1_mhz"]
            out["chi_2d"][i] = r["chi_med_mhz"]
            out["infid0_2d"][i] = r["med_infid0"]
            out["infid1_2d"][i] = r["med_infid1"]
            out["p2_1_2d"][i] = r["med_p2_1"]
            out["p0_1_2d"][i] = r["med_p0_1"]
            out["pge3_1_2d"][i] = r["med_pge3_1"]

            # Strict integer last safe n where max(med_infid0, med_infid1) <= 0.10
            comb_inf = np.maximum(r["med_infid0"], r["med_infid1"])
            exc_inf = np.where(comb_inf > 0.10)[0]
            n_inf10 = int(exc_inf[0] - 1) if len(exc_inf) else n_max
            n_inf10 = max(0, n_inf10)
            n_comb = min(ns05, n_inf10)
            out["n_safe_infid10"][i] = n_inf10
            out["n_op_combined"][i] = n_comb

            # Use exact power-shifted differential chi at n = n_comb (exact Fock index!)
            chi_op_ghz = float(r["chi_med_mhz"][n_comb]) * 1e-3
            mp_m = measurement_rate_and_purcell(chi_op_ghz, float(n_comb), delta, abs(chi_op_ghz))
            mp_5 = measurement_rate_and_purcell(chi_op_ghz, float(n_comb), delta, 0.005)
            out["gm_match_comb_mhz"][i] = float(mp_m["gamma_m_ghz"] * 1e3)
            out["gm_5m_comb_mhz"][i] = float(mp_5["gamma_m_ghz"] * 1e3)
            out["t1p_match_us"][i] = float(mp_m["t1_purcell_us"])
            out["t1p_5m_us"][i] = float(mp_5["t1_purcell_us"])
            out["ratio_gm_gp_comb"][i] = float(mp_m["gamma_m_over_gamma_p"])

            out["rows_summary"].append({
                "f_r_ghz": fr,
                "n_safe_0p1": r["thr01"]["last_safe_n"],
                "n_safe_0p5": ns05,
                "n_exc_0p5": nex05,
                "strongest_below_0p5_mhz": round(r["thr05"]["strongest_below_mhz"], 4),
                "n_safe_1p0": r["thr10"]["last_safe_n"],
                "n_safe_infid10": n_inf10,
                "n_op_combined": n_comb,
                "chi_n0_mhz": round(float(r["chi_med_mhz"][0]), 4),
                "chi_nop_mhz": round(float(r["chi_med_mhz"][n_comb]), 4),
                "infid1_at_nop": round(float(r["med_infid1"][n_comb]), 4),
                "p2_1_at_nop": round(float(r["med_p2_1"][n_comb]), 4),
                "p0_1_at_nop": round(float(r["med_p0_1"][n_comb]), 4),
                "pge3_1_at_nop": round(float(r["med_pge3_1"][n_comb]), 5),
                "infid0_at_nop": round(float(r["med_infid0"][n_comb]), 4),
                "gm_match_comb_mhz": round(float(mp_m["gamma_m_ghz"] * 1e3), 2),
                "gm_5m_comb_mhz": round(float(mp_5["gamma_m_ghz"] * 1e3), 2),
                "t1p_match_us": round(float(mp_m["t1_purcell_us"]), 1),
                "t1p_5m_us": round(float(mp_5["t1_purcell_us"]), 1),
                "ratio_gm_gp_comb": round(float(mp_m["gamma_m_over_gamma_p"]), 1),
                "strongest_sub_rec": r["strongest_sub_rec"],
                "first_exc_rec": r["first_exc_rec"],
            })
        return out

    prim = pack_band(res_prim, n_max_prim)
    sec = pack_band(res_sec, n_max_sec)

    # Save float64 HDF5 with dimension scales
    datasets = {
        "primary/n_safe_0p1": (prim["n_safe_0p1"], ["fr_prim"]),
        "primary/n_safe_0p5": (prim["n_safe_0p5"], ["fr_prim"]),
        "primary/n_exc_0p5": (prim["n_exc_0p5"], ["fr_prim"]),
        "primary/strongest_below_0p5_mhz": (prim["strongest_below_0p5_mhz"], ["fr_prim"]),
        "primary/n_safe_1p0": (prim["n_safe_1p0"], ["fr_prim"]),
        "primary/n_safe_j0_0p5": (prim["n_safe_j0_0p5"], ["fr_prim"]),
        "primary/n_safe_j1_0p5": (prim["n_safe_j1_0p5"], ["fr_prim"]),
        "primary/n_safe_infid10": (prim["n_safe_infid10"], ["fr_prim"]),
        "primary/n_op_combined": (prim["n_op_combined"], ["fr_prim"]),
        "primary/floq_n_safe_0p5": (floq_prim_ns05, ["fr_prim"]),
        "primary/floq_n_op_combined": (floq_prim_ncomb, ["fr_prim"]),
        "primary/gap0_2d": (prim["gap0_2d"], ["fr_prim", "n_prim"]),
        "primary/gap1_2d": (prim["gap1_2d"], ["fr_prim", "n_prim"]),
        "primary/chi_2d": (prim["chi_2d"], ["fr_prim", "n_prim"]),
        "primary/infid0_2d": (prim["infid0_2d"], ["fr_prim", "n_prim"]),
        "primary/infid1_2d": (prim["infid1_2d"], ["fr_prim", "n_prim"]),
        "primary/p2_1_2d": (prim["p2_1_2d"], ["fr_prim", "n_prim"]),
        "primary/p0_1_2d": (prim["p0_1_2d"], ["fr_prim", "n_prim"]),
        "primary/pge3_1_2d": (prim["pge3_1_2d"], ["fr_prim", "n_prim"]),
        "primary/gm_match_comb_mhz": (prim["gm_match_comb_mhz"], ["fr_prim"]),
        "primary/gm_5m_comb_mhz": (prim["gm_5m_comb_mhz"], ["fr_prim"]),
        "primary/t1p_match_us": (prim["t1p_match_us"], ["fr_prim"]),
        "primary/t1p_5m_us": (prim["t1p_5m_us"], ["fr_prim"]),
        "primary/ratio_gm_gp_comb": (prim["ratio_gm_gp_comb"], ["fr_prim"]),
        "secondary/n_safe_0p1": (sec["n_safe_0p1"], ["fr_sec"]),
        "secondary/n_safe_0p5": (sec["n_safe_0p5"], ["fr_sec"]),
        "secondary/n_exc_0p5": (sec["n_exc_0p5"], ["fr_sec"]),
        "secondary/strongest_below_0p5_mhz": (sec["strongest_below_0p5_mhz"], ["fr_sec"]),
        "secondary/n_safe_1p0": (sec["n_safe_1p0"], ["fr_sec"]),
        "secondary/n_safe_j0_0p5": (sec["n_safe_j0_0p5"], ["fr_sec"]),
        "secondary/n_safe_j1_0p5": (sec["n_safe_j1_0p5"], ["fr_sec"]),
        "secondary/n_safe_infid10": (sec["n_safe_infid10"], ["fr_sec"]),
        "secondary/n_op_combined": (sec["n_op_combined"], ["fr_sec"]),
        "secondary/floq_n_safe_0p5": (floq_sec_ns05, ["fr_sec"]),
        "secondary/floq_n_op_combined": (floq_sec_ncomb, ["fr_sec"]),
        "secondary/gap0_2d": (sec["gap0_2d"], ["fr_sec", "n_sec"]),
        "secondary/gap1_2d": (sec["gap1_2d"], ["fr_sec", "n_sec"]),
        "secondary/chi_2d": (sec["chi_2d"], ["fr_sec", "n_sec"]),
        "secondary/infid0_2d": (sec["infid0_2d"], ["fr_sec", "n_sec"]),
        "secondary/infid1_2d": (sec["infid1_2d"], ["fr_sec", "n_sec"]),
        "secondary/p2_1_2d": (sec["p2_1_2d"], ["fr_sec", "n_sec"]),
        "secondary/p0_1_2d": (sec["p0_1_2d"], ["fr_sec", "n_sec"]),
        "secondary/pge3_1_2d": (sec["pge3_1_2d"], ["fr_sec", "n_sec"]),
        "secondary/gm_match_comb_mhz": (sec["gm_match_comb_mhz"], ["fr_sec"]),
        "secondary/gm_5m_comb_mhz": (sec["gm_5m_comb_mhz"], ["fr_sec"]),
        "secondary/t1p_match_us": (sec["t1p_match_us"], ["fr_sec"]),
        "secondary/t1p_5m_us": (sec["t1p_5m_us"], ["fr_sec"]),
        "secondary/ratio_gm_gp_comb": (sec["ratio_gm_gp_comb"], ["fr_sec"]),
        "convergence/prim_cut_strongest_below_mhz": (np.array(conv_prim_cut["strongest_below_mhz"]), ["cut_lvl"]),
        "convergence/prim_cut_chi_n15_mhz": (np.array(conv_prim_cut["chi_n15_mhz"]), ["cut_lvl"]),
        "convergence/prim_cut_infid1_n15": (np.array(conv_prim_cut["infid1_n15"]), ["cut_lvl"]),
        "convergence/prim_cut_p2_1_n15": (np.array(conv_prim_cut["p2_1_n15"]), ["cut_lvl"]),
        "convergence/sec_cut_strongest_below_mhz": (np.array(conv_sec_cut["strongest_below_mhz"]), ["cut_lvl"]),
        "convergence/sec_cut_chi_n10_mhz": (np.array(conv_sec_cut["chi_n10_mhz"]), ["cut_lvl"]),
        "convergence/sec_cut_infid1_n10": (np.array(conv_sec_cut["infid1_n10"]), ["cut_lvl"]),
        "convergence/sec_cut_p2_1_n10": (np.array(conv_sec_cut["p2_1_n10"]), ["cut_lvl"]),
        "convergence/prim_mesh_max_gap_n20_mhz": (np.array(conv_prim_mesh["max_gap_n20_mhz"]), ["mesh_lvl"]),
        "convergence/sec_mesh_max_gap_n15_mhz": (np.array(conv_sec_mesh["max_gap_n15_mhz"]), ["mesh_lvl"]),
    }
    axes = {
        "fr_prim": (fr_primary, "Primary window resonator frequency f_r (GHz)"),
        "n_prim": (np.arange(n_max_prim + 1, dtype=np.float64), "Fock photon number n (primary)"),
        "fr_sec": (fr_secondary, "Secondary window resonator frequency f_r (GHz)"),
        "n_sec": (np.arange(n_max_sec + 1, dtype=np.float64), "Fock photon number n (secondary)"),
        "cut_lvl": (np.array([14.0, 16.0, 20.0], dtype=np.float64), "Transmon truncation N_t (with N_cav=55,65,80)"),
        "mesh_lvl": (np.array(ng_mesh_ladder, dtype=np.float64), "Initial n_g grid points before sparse bisection"),
    }
    save_h5_with_scales(
        H5_PATH,
        datasets=datasets,
        axes=axes,
        attrs={
            "f01_GHz": f01,
            "alpha_GHz": alpha,
            "n_t_prod": n_t_prod,
            "n_cav_prim": n_cav_prim,
            "n_cav_sec": n_cav_sec,
            "n_ng_prod": n_ng_prod,
            "n_cut_prod": n_cut_prod,
            "n_max_prim": n_max_prim,
            "n_max_sec": n_max_sec,
            "band_vs_dense_max_err_ghz": band_vs_dense_err,
        },
    )

    return {
        "elapsed_s": time.perf_counter() - t0,
        "band_vs_dense_max_err_ghz": band_vs_dense_err,
        "primary_rows": prim["rows_summary"],
        "secondary_rows": sec["rows_summary"],
        "conv_prim_cut": conv_prim_cut,
        "conv_sec_cut": conv_sec_cut,
        "conv_prim_mesh": conv_prim_mesh,
        "conv_sec_mesh": conv_sec_mesh,
    }


def make_plots() -> None:
    with h5py.File(H5_PATH, "r") as f:
        fr_p = f["axes/fr_prim"][:]
        n_p = f["axes/n_prim"][:]
        p_ns01 = f["primary/n_safe_0p1"][:]
        p_ns05 = f["primary/n_safe_0p5"][:]
        p_ns10 = f["primary/n_safe_1p0"][:]
        p_ncomb = f["primary/n_op_combined"][:]
        p_floq_ns05 = f["primary/floq_n_safe_0p5"][:]
        p_floq_ncomb = f["primary/floq_n_op_combined"][:]
        p_inf1 = f["primary/infid1_2d"][:]
        p_p2 = f["primary/p2_1_2d"][:]
        p_p0 = f["primary/p0_1_2d"][:]
        p_inf0 = f["primary/infid0_2d"][:]
        p_chi = f["primary/chi_2d"][:]

        fr_s = f["axes/fr_sec"][:]
        n_s = f["axes/n_sec"][:]
        s_ns05 = f["secondary/n_safe_0p5"][:]
        s_ncomb = f["secondary/n_op_combined"][:]
        s_floq_ns05 = f["secondary/floq_n_safe_0p5"][:]
        s_floq_ncomb = f["secondary/floq_n_op_combined"][:]
        s_inf1 = f["secondary/infid1_2d"][:]
        s_p2 = f["secondary/p2_1_2d"][:]
        s_inf0 = f["secondary/infid0_2d"][:]

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11,
        "axes.titlesize": 11.5,
        "legend.fontsize": 8.6,
    })

    # --- Figure C-06: Single focused panel certifying primary above-qubit window
    #     in full quantized cQED ED vs semiclassical Floquet across endpoints & interior ---
    fig, ax = plt.subplots(figsize=(7.8, 5.2), dpi=180)
    # Highlight the certified 150 MHz Mathieu-bandgap plateau where cQED n_safe_0p5 >= 24
    good_idx = np.where(p_ns05 >= 24)[0]
    if len(good_idx) >= 2:
        ax.axvspan(fr_p[good_idx[0]], fr_p[good_idx[-1]], color="#d4efdf", alpha=0.72, zorder=0,
                   label=rf"Certified primary plateau [{fr_p[good_idx[0]]:.3f}, {fr_p[good_idx[-1]]:.3f}] GHz ($n_{{\mathrm{{safe}}}} \geq 24$)")

    ax.fill_between(
        fr_p, p_ns01, p_ns10, color="#f5b7b1", alpha=0.45,
        label=r"Quantized cQED sensitivity: $\Delta_{\min}/h \in [0.1, 1.0]$ MHz"
    )
    ax.plot(
        fr_p, p_ns05, "o-", color="#c0392b", linewidth=2.2, markersize=6,
        label=r"Quantized cQED ED: $n_{\mathrm{safe}}$ ($\Delta_{\min}/h < 0.5$ MHz, all $n_g$)"
    )
    ax.plot(
        fr_p, p_floq_ns05, "s--", color="#e67e22", linewidth=1.6, markersize=5, alpha=0.9,
        label=r"Semiclassical Floquet: $\bar{n}_{\mathrm{safe}}$ ($\Delta_{\min}/h < 0.5$ MHz)"
    )
    ax.plot(
        fr_p, p_ncomb, "D-", color="#1f618d", linewidth=2.2, markersize=6,
        label=r"Quantized cQED QND ceiling $n_{\mathrm{op}}$ ($\Delta_{\min}<0.5$ MHz & $1-P_j \leq 10\%$)"
    )
    ax.plot(
        fr_p, p_floq_ncomb, "^:", color="#5dade2", linewidth=1.5, markersize=5, alpha=0.9,
        label=r"Semiclassical Floquet QND ceiling $\bar{n}_{\mathrm{op}}$"
    )
    ax.axhline(float(n_p[-1]), color="#888888", linestyle=":", linewidth=1.0,
               label=rf"Quantized ED scan cap ($n_{{\max}} = {int(n_p[-1])}$)")

    ax.set_xlim(fr_p[0] - 0.008, fr_p[-1] + 0.008)
    ax.set_ylim(0.0, float(n_p[-1]) + 4.0)
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Inclusive safe Fock photon number $n$")
    ax.set_title(
        r"Full Quantized cQED Certification of Primary Band vs. Semiclassical Floquet"
    )
    ax.legend(loc="lower center", framealpha=0.94, fontsize=8.0)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_C06, dpi=180)
    plt.close(fig)

    # --- Figure C-07: Single focused panel comparing full state-mixing decomposition
    #     (1-P_1, P_2, P_0, 1-P_0) and power-shifted chi(n) between primary (7.30 GHz)
    #     and secondary (3.10 GHz) quantized cQED certified windows ---
    idx_p = int(np.argmin(np.abs(fr_p - 7.300)))
    idx_s = int(np.argmin(np.abs(fr_s - 3.100)))

    fig, ax = plt.subplots(figsize=(7.8, 5.2), dpi=180)
    ax.plot(n_p, p_inf1[idx_p] * 100.0, "o-", color="#1f618d", linewidth=2.1, markersize=4.5,
            label=rf"Primary $f_r={fr_p[idx_p]:.2f}$ GHz: $|1\rangle$ infidelity $1-P_1^{{(1)}}$ (%)")
    ax.plot(n_p, p_p2[idx_p] * 100.0, "s--", color="#2980b9", linewidth=1.6, markersize=3.8,
            label=rf"Primary $f_r={fr_p[idx_p]:.2f}$ GHz: $|1\rangle \to |2\rangle$ dressing $P_2^{{(1)}}$ (%)")
    ax.plot(n_p, p_inf0[idx_p] * 100.0, "^:", color="#5499c7", linewidth=1.6, markersize=3.8,
            label=rf"Primary $f_r={fr_p[idx_p]:.2f}$ GHz: $|0\rangle$ infidelity $1-P_0^{{(0)}}$ (%)")

    ax.plot(n_s, s_inf1[idx_s] * 100.0, "D-", color="#c0392b", linewidth=2.1, markersize=4.5,
            label=rf"Secondary $f_r={fr_s[idx_s]:.2f}$ GHz: $|1\rangle$ infidelity $1-P_1^{{(1)}}$ (%)")
    ax.plot(n_s, s_p2[idx_s] * 100.0, "v--", color="#e67e22", linewidth=1.6, markersize=3.8,
            label=rf"Secondary $f_r={fr_s[idx_s]:.2f}$ GHz: $|1\rangle \to |2\rangle$ dressing $P_2^{{(1)}}$ (%)")
    ax.plot(n_s, s_inf0[idx_s] * 100.0, "x:", color="#cd6155", linewidth=1.5, markersize=4.5,
            label=rf"Secondary $f_r={fr_s[idx_s]:.2f}$ GHz: $|0\rangle$ infidelity $1-P_0^{{(0)}}$ (%)")

    ax.axhline(10.0, color="#333333", linestyle="--", linewidth=1.15,
               label=r"10% bare-state dressing cap ($1 - P_j \leq 10\%$)")

    # Right axis: power-dependent differential dispersive shift |chi(n)| for primary 7.30 GHz
    ax2 = ax.twinx()
    ax2.plot(n_p, np.abs(p_chi[idx_p]), color="#117a65", linewidth=2.0, linestyle="-.",
             label=rf"Primary $|\chi(n)|$ at $f_r={fr_p[idx_p]:.2f}$ GHz (MHz)")
    ax2.set_ylabel(r"Power-dependent dispersive pull $|\chi(n)|$ (MHz)", color="#117a65")
    ax2.tick_params(axis="y", labelcolor="#117a65")
    ax2.set_ylim(0.8, 2.75)

    ax.set_xlim(0, 25)
    ax.set_ylim(0.0, 25.0)
    ax.set_xlabel(r"Cavity Fock photon number $n$")
    ax.set_ylabel(r"Off-resonant median bare-state mixing (%)")
    ax.set_title(
        r"Quantized cQED State-Mixing Decomposition: Primary ($7.30$ GHz) vs. Secondary ($3.10$ GHz)"
    )
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", framealpha=0.94, fontsize=7.8)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_C07, dpi=180)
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

    summary = run_full_stage4()
    print(json.dumps(summary, indent=2))
    make_plots()


if __name__ == "__main__":
    main()
