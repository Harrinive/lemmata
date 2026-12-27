"""Study 06: Full State-Mixing Decomposition and Dispersive Pull Compression in Certified Windows.

Evaluates full quantized dressed-state observables across Fock index n = 0..35 (exact 0-based Fock
indexing for chi_1(n) = [E_{1,n+1}-E_{1,n} - (E_{0,n+1}-E_{0,n})]/h) across continuous n_g in [0, 0.5]
at both the certified primary (7.26 GHz) and secondary (6.19 GHz) readout operating points:
  1. Decomposes bare-state infidelity 1 - P_j^{(j)}(n) into |0><->|1| mixing, intermediate |2>
     dressing P_2^{(1)}(n), and high-level leakage P_{>=3}^{(j)}(n).
  2. Separates typical (n_g-median), grid-sampled maxima, and continuous-n_g bisected worst cases.
  3. Quantifies dispersive shift compression |chi_1(n) - chi_1(0)| / |chi_1(0)| and individual-branch
     self-Kerr slopes K_0 = df_{r,0}/dn and K_1 = df_{r,1}/dn.
  4. Logs exact last-passing integer index n_pass, first-failing index n_fail, and explicit
     scan_ended_on_pass status for every safety criterion, under both g_n/2pi = 0.10 GHz and
     g_01/2pi = 0.10 GHz coupling calibrations.
Supports --plot-only to regenerate the single-panel figure from runs/study06_mixing_compression.h5.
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

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banded_quantized import bisect_banded_crossing_in_ng, solve_quantized_banded_at_ng  # noqa: E402
from study05_quantized_certification import (  # noqa: E402
    _direct_rank_single_point,
    _isolate_unit_rank_jumps,
    build_ng_detection_grid,
    is_genuine_computational_crossing,
)
from transmon_physics import (  # noqa: E402
    G_DEFAULT_GHZ,
    get_max_workers,
    resolve_charge_coupling_ghz,
    save_hdf5_datasets,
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

H5_PATH = Path("runs/study06_mixing_compression.h5")
FIG_PATH = Path("runs/fig_c06_dressed_mixing_compression.png")
JSON_PATH = Path("runs/study06_summary.json")


def _solve_ng_worker(args: tuple[float, float, int, int, int, float]) -> dict[str, Any]:
    ng_v, fr_ghz, n_scan, n_t, n_phot, g_n_ghz = args
    return solve_quantized_banded_at_ng(
        ng=ng_v,
        fr_ghz=fr_ghz,
        n_scan=n_scan,
        g_n_ghz=g_n_ghz,
        n_charge=45,
        n_t=n_t,
        n_phot=n_phot,
    )


def _bisect_fock_n_worker(
    args: tuple[int, np.ndarray, np.ndarray, float, float, int, int],
) -> list[dict[str, Any]]:
    n, ng_grid, ranks_n, fr_ghz, g_n_ghz, n_t, n_phot = args
    found: list[dict[str, Any]] = []
    for j in (0, 1):
        rc = ranks_n[:, j]
        jumps = np.where(rc[:-1] != rc[1:])[0]
        for ii in jumps:
            ujs = _isolate_unit_rank_jumps(
                float(ng_grid[ii]),
                float(ng_grid[ii + 1]),
                int(rc[ii]),
                int(rc[ii + 1]),
                j,
                n,
                fr_ghz,
                g_n_ghz,
                n_t,
                n_phot,
            )
            queue = list(ujs)
            while queue:
                nl, nr, rlo, rhi = queue.pop(0)
                cc = bisect_banded_crossing_in_ng(
                    nl, nr, rlo, rhi, j, n, fr_ghz, g_n_ghz=g_n_ghz, n_t=n_t, n_phot=n_phot
                )
                if cc["min_comp_share"] < 0.05 and cc["gap_mhz"] >= 0.05 and (nr - nl) > 1e-4:
                    nm = 0.5 * (nl + nr)
                    rla = _direct_rank_single_point(nl, j, n, fr_ghz, g_n_ghz, n_t, n_phot, rlo, rhi)
                    rma = _direct_rank_single_point(nm, j, n, fr_ghz, g_n_ghz, n_t, n_phot, rlo, rhi)
                    rra = _direct_rank_single_point(nr, j, n, fr_ghz, g_n_ghz, n_t, n_phot, rlo, rhi)
                    if not (rla == rma == rra):
                        queue.extend(_isolate_unit_rank_jumps(nl, nm, rla, rma, j, n, fr_ghz, g_n_ghz, n_t, n_phot, 6))
                        queue.extend(_isolate_unit_rank_jumps(nm, nr, rma, rra, j, n, fr_ghz, g_n_ghz, n_t, n_phot, 6))
                    continue
                if is_genuine_computational_crossing(cc, j, allow_boundary_graze=False):
                    found.append(cc)
    return found


def analyze_operating_point(
    fr_ghz: float,
    g_n_ghz: float,
    n_scan: int = 35,
    n_ng: int = 151,
    n_t: int = 14,
    n_phot: int = 72,
    n_bisect_cap: int = 35,
) -> dict[str, Any]:
    """Dense continuous-n_g state-mixing and chi(n) compression audit at one operating point."""
    n_workers = get_max_workers()
    ng_grid = build_ng_detection_grid(n_ng, edge_refine=True)
    ng_unif_mask = np.isin(np.round(ng_grid, 8), np.round(np.linspace(0.0, 0.5, n_ng), 8))

    tasks = [(float(ng_v), fr_ghz, n_scan, n_t, n_phot, g_n_ghz) for ng_v in ng_grid]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        solves = list(pool.map(_solve_ng_worker, tasks))

    pops_all = np.stack([s["bare_pops"][:, : n_scan + 1, :] for s in solves], axis=0)
    chi1_ghz_all = np.stack([s["chi1_n_ghz"][: n_scan + 1] for s in solves], axis=0)
    fr_dressed_all = np.stack([s["fr_dressed_ghz"][:, : n_scan + 1] for s in solves], axis=0)
    direct_ranks = np.stack([s["direct_rank"][:, : n_scan + 1] for s in solves], axis=0)

    pops = pops_all[ng_unif_mask]
    chi1_ghz_2d = chi1_ghz_all[ng_unif_mask]
    fr_dressed_unif = fr_dressed_all[ng_unif_mask]
    unif_solves = [s for s, m in zip(solves, ng_unif_mask) if m]
    lamb0_ghz_1d = np.array([s["lamb0_ghz"] for s in unif_solves], dtype=np.float64)
    purcell_1d = np.array([s["purcell_factor_dressed"] for s in unif_solves], dtype=np.float64)

    infid0_2d = 1.0 - pops[:, 0, :, 0]
    infid1_2d = 1.0 - pops[:, 1, :, 1]
    mix01_in_0_2d = pops[:, 0, :, 1]
    mix10_in_1_2d = pops[:, 1, :, 0]
    p2_in_0_2d = pops[:, 0, :, 2]
    p2_in_1_2d = pops[:, 1, :, 2]
    leak3_in_0_2d = np.sum(pops[:, 0, :, 3:], axis=-1)
    leak3_in_1_2d = np.sum(pops[:, 1, :, 3:], axis=-1)

    max_gap_mhz_n = np.zeros(n_scan + 1, dtype=np.float64)
    worst_cont_infid_n = np.max(
        np.maximum(1.0 - pops_all[:, 0, :, 0], 1.0 - pops_all[:, 1, :, 1]), axis=0
    ).copy()
    n_b_lim = min(n_scan, n_bisect_cap)
    fock_tasks = [
        (n, ng_grid, direct_ranks[:, :, n].copy(), fr_ghz, g_n_ghz, n_t, n_phot)
        for n in range(n_b_lim + 1)
    ]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        per_n_lists = list(pool.map(_bisect_fock_n_worker, fock_tasks))
    crossings_all: list[dict[str, Any]] = [cc for subl in per_n_lists for cc in subl]
    for cc in crossings_all:
        n = int(cc["fock_n"])
        if cc["gap_mhz"] > max_gap_mhz_n[n]:
            max_gap_mhz_n[n] = float(cc["gap_mhz"])
        if cc["infidelity_at_center"] > worst_cont_infid_n[n]:
            worst_cont_infid_n[n] = float(cc["infidelity_at_center"])

    infid0_typ = np.median(infid0_2d, axis=0)
    infid1_typ = np.median(infid1_2d, axis=0)
    comp_infid_typ = np.maximum(infid0_typ, infid1_typ)
    comp_infid_samp_max = np.max(np.maximum(infid0_2d, infid1_2d), axis=0)
    mix01_typ = np.maximum(np.median(mix01_in_0_2d, axis=0), np.median(mix10_in_1_2d, axis=0))
    p2_1_typ = np.median(p2_in_1_2d, axis=0)
    p2_0_typ = np.median(p2_in_0_2d, axis=0)
    leak3_typ = np.maximum(np.median(leak3_in_0_2d, axis=0), np.median(leak3_in_1_2d, axis=0))
    leak3_samp_max = np.max(np.maximum(leak3_in_0_2d, leak3_in_1_2d), axis=0)

    chi1_typ_mhz = np.median(chi1_ghz_2d, axis=0) * 1e3
    chi1_min_ng_mhz = np.min(chi1_ghz_2d, axis=0) * 1e3
    chi1_max_ng_mhz = np.max(chi1_ghz_2d, axis=0) * 1e3
    chi1_0_mhz = float(chi1_typ_mhz[0])
    chi_comp_rel_typ = np.abs(chi1_typ_mhz - chi1_0_mhz) / max(abs(chi1_0_mhz), 1e-12)

    fr0_typ_mhz = np.median(fr_dressed_unif[:, 0, :], axis=0) * 1e3
    fr1_typ_mhz = np.median(fr_dressed_unif[:, 1, :], axis=0) * 1e3
    self_kerr_k0_mhz_per_photon = float(fr0_typ_mhz[1] - fr0_typ_mhz[0])
    self_kerr_k1_mhz_per_photon = float(fr1_typ_mhz[1] - fr1_typ_mhz[0])
    kerr_slope_mhz_per_photon = float(chi1_typ_mhz[1] - chi1_typ_mhz[0])

    def _criterion_bounds(fail_mask: np.ndarray) -> dict[str, Any]:
        hits = np.where(fail_mask)[0]
        if hits.size == 0:
            return {
                "last_passing_fock_n": int(n_scan),
                "first_failing_fock_n": None,
                "scan_ended_on_pass": True,
            }
        ff = int(hits[0])
        return {
            "last_passing_fock_n": max(0, ff - 1) if ff > 0 else -1,
            "first_failing_fock_n": ff,
            "scan_ended_on_pass": False,
        }

    criteria = {
        "gap_lt_0p10_mhz": _criterion_bounds(max_gap_mhz_n >= 0.10),
        "gap_lt_0p25_mhz": _criterion_bounds(max_gap_mhz_n >= 0.25),
        "gap_lt_0p50_mhz": _criterion_bounds(max_gap_mhz_n >= 0.50),
        "gap_lt_1p00_mhz": _criterion_bounds(max_gap_mhz_n >= 1.00),
        "typical_infidelity_le_0p10": _criterion_bounds(comp_infid_typ > 0.10),
        "typical_infidelity_le_0p15": _criterion_bounds(comp_infid_typ > 0.15),
        "typical_P2_in_state1_le_0p08": _criterion_bounds(p2_1_typ > 0.08),
        "typical_P2_in_state1_le_0p12": _criterion_bounds(p2_1_typ > 0.12),
        "typical_leak3_le_0p01": _criterion_bounds(leak3_typ > 0.01),
        "chi_compression_le_0p25": _criterion_bounds(chi_comp_rel_typ > 0.25),
        "chi_compression_le_0p50": _criterion_bounds(chi_comp_rel_typ > 0.50),
    }

    ff_05 = criteria["gap_lt_0p50_mhz"]["first_failing_fock_n"]
    ceil_05 = ff_05 if ff_05 is not None else (n_scan + 1)
    sub05_cs = [c for c in crossings_all if int(c["fock_n"]) < ceil_05 and c["gap_mhz"] < 0.50]
    strongest_sub05 = max(sub05_cs, key=lambda x: x["gap_mhz"]) if sub05_cs else None
    first_05_detail = (
        max([c for c in crossings_all if int(c["fock_n"]) == ff_05], key=lambda x: x["gap_mhz"])
        if ff_05 is not None
        else None
    )

    return {
        "fr_ghz": fr_ghz,
        "g_n_ghz": g_n_ghz,
        "chi1_n0_typ_mhz": chi1_0_mhz,
        "lamb0_typ_mhz": float(np.median(lamb0_ghz_1d)) * 1e3,
        "self_kerr_k0_mhz_per_photon": self_kerr_k0_mhz_per_photon,
        "self_kerr_k1_mhz_per_photon": self_kerr_k1_mhz_per_photon,
        "kerr_slope_mhz_per_photon": kerr_slope_mhz_per_photon,
        "purcell_factor_dressed_typ": float(np.median(purcell_1d)),
        "infid1_typ_at_n20": float(infid1_typ[20]),
        "p2_1_typ_at_n20": float(p2_1_typ[20]),
        "leak3_typ_max_le_n21": float(np.max(leak3_typ[:22])),
        "leak3_typ_max_le_n35": float(np.max(leak3_typ)),
        "worst_cont_infid_crossing_range": [
            float(np.min(worst_cont_infid_n[max_gap_mhz_n > 0.005])),
            float(np.max(worst_cont_infid_n[max_gap_mhz_n > 0.005])),
        ]
        if np.any(max_gap_mhz_n > 0.005)
        else [0.0, 0.0],
        "criteria": criteria,
        "first_0p50mhz_crossing": first_05_detail,
        "strongest_sub0p50mhz_crossing": strongest_sub05,
        "arrays": {
            "infid0_typ": infid0_typ,
            "infid1_typ": infid1_typ,
            "comp_infid_typ": comp_infid_typ,
            "comp_infid_samp_max": comp_infid_samp_max,
            "worst_cont_infid": worst_cont_infid_n,
            "mix01_typ": mix01_typ,
            "p2_1_typ": p2_1_typ,
            "p2_0_typ": p2_0_typ,
            "leak3_typ": leak3_typ,
            "leak3_samp_max": leak3_samp_max,
            "chi1_typ_mhz": chi1_typ_mhz,
            "chi1_min_ng_mhz": chi1_min_ng_mhz,
            "chi1_max_ng_mhz": chi1_max_ng_mhz,
            "chi_comp_rel_typ": chi_comp_rel_typ,
            "max_gap_mhz_n": max_gap_mhz_n,
        },
    }


def run_simulation() -> dict[str, Any]:
    t0 = time.perf_counter()
    # Canonical primary (7.26 GHz, lower edge of joint [7.26, 7.32] GHz band) and secondary (6.19 GHz) points
    f_prim = 7.26
    f_sec = 6.19

    n_scan = 35
    res_prim = analyze_operating_point(
        f_prim, G_DEFAULT_GHZ, n_scan=n_scan, n_ng=151, n_t=14, n_phot=72, n_bisect_cap=35
    )
    res_sec = analyze_operating_point(
        f_sec, G_DEFAULT_GHZ, n_scan=n_scan, n_ng=151, n_t=14, n_phot=72, n_bisect_cap=16
    )

    gn_alt, _, _ = resolve_charge_coupling_ghz(G_DEFAULT_GHZ, "transition_01")
    res_prim_alt = analyze_operating_point(
        f_prim, gn_alt, n_scan=n_scan, n_ng=101, n_t=14, n_phot=72, n_bisect_cap=35
    )

    hs_pairs = [(8, 45), (10, 55), (12, 62), (14, 72), (16, 84)]
    hs_nt = [p[0] for p in hs_pairs]
    conv_p_infid1_n20: list[float] = []
    conv_p_p2_n20: list[float] = []
    conv_p_chi1_n20_ghz: list[float] = []
    conv_s_infid1_n20: list[float] = []
    conv_s_chi1_n20_ghz: list[float] = []

    for nt_v, nph_v in hs_pairs:
        sp = solve_quantized_banded_at_ng(0.25, f_prim, n_scan=25, n_t=nt_v, n_phot=nph_v)
        ss = solve_quantized_banded_at_ng(0.25, f_sec, n_scan=25, n_t=nt_v, n_phot=nph_v)
        conv_p_infid1_n20.append(float(1.0 - sp["bare_pops"][1, 20, 1]))
        conv_p_p2_n20.append(float(sp["bare_pops"][1, 20, 2]))
        conv_p_chi1_n20_ghz.append(float(sp["chi1_n_ghz"][20]))
        conv_s_infid1_n20.append(float(1.0 - ss["bare_pops"][1, 20, 1]))
        conv_s_chi1_n20_ghz.append(float(ss["chi1_n_ghz"][20]))

    fock_axis = np.arange(n_scan + 1, dtype=np.float64)
    pa = res_prim["arrays"]
    sa = res_sec["arrays"]

    save_hdf5_datasets(
        H5_PATH,
        axes={
            "fock_n": (fock_axis, "photons"),
            "n_t_cutoff": (np.asarray(hs_nt, dtype=np.float64), "levels"),
        },
        datasets={
            "prim_infid0_typ": (pa["infid0_typ"], ("fock_n",), "probability"),
            "prim_infid1_typ": (pa["infid1_typ"], ("fock_n",), "probability"),
            "prim_comp_infid_typ": (pa["comp_infid_typ"], ("fock_n",), "probability"),
            "prim_comp_infid_samp_max": (pa["comp_infid_samp_max"], ("fock_n",), "probability"),
            "prim_worst_cont_infid": (pa["worst_cont_infid"], ("fock_n",), "probability"),
            "prim_mix01_typ": (pa["mix01_typ"], ("fock_n",), "probability"),
            "prim_p2_1_typ": (pa["p2_1_typ"], ("fock_n",), "probability"),
            "prim_leak3_typ": (pa["leak3_typ"], ("fock_n",), "probability"),
            "prim_chi1_typ_mhz": (pa["chi1_typ_mhz"], ("fock_n",), "MHz"),
            "prim_chi_comp_rel_typ": (pa["chi_comp_rel_typ"], ("fock_n",), "dimensionless"),
            "prim_max_bisected_gap_mhz": (pa["max_gap_mhz_n"], ("fock_n",), "MHz"),
            "sec_comp_infid_typ": (sa["comp_infid_typ"], ("fock_n",), "probability"),
            "sec_p2_1_typ": (sa["p2_1_typ"], ("fock_n",), "probability"),
            "sec_chi1_typ_mhz": (sa["chi1_typ_mhz"], ("fock_n",), "MHz"),
            "sec_chi_comp_rel_typ": (sa["chi_comp_rel_typ"], ("fock_n",), "dimensionless"),
            "sec_max_bisected_gap_mhz": (sa["max_gap_mhz_n"], ("fock_n",), "MHz"),
            "conv_prim_infid1_n20": (np.asarray(conv_p_infid1_n20, dtype=np.float64), ("n_t_cutoff",), "probability"),
            "conv_prim_p2_n20": (np.asarray(conv_p_p2_n20, dtype=np.float64), ("n_t_cutoff",), "probability"),
            "conv_prim_chi1_n20_ghz": (np.asarray(conv_p_chi1_n20_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_sec_infid1_n20": (np.asarray(conv_s_infid1_n20, dtype=np.float64), ("n_t_cutoff",), "probability"),
            "conv_sec_chi1_n20_ghz": (np.asarray(conv_s_chi1_n20_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
        },
        attrs={
            "f_primary_ghz": f_prim,
            "f_secondary_ghz": f_sec,
            "n_scan_cap": float(n_scan),
            "prim_chi1_n0_mhz": res_prim["chi1_n0_typ_mhz"],
            "sec_chi1_n0_mhz": res_sec["chi1_n0_typ_mhz"],
        },
    )

    def _strip_arrays(d: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in d.items() if k != "arrays"}

    summary = {
        "wall_s": time.perf_counter() - t0,
        "n_scan_cap": n_scan,
        "primary_operating_point_gn_0p10": _strip_arrays(res_prim),
        "secondary_operating_point_gn_0p10": _strip_arrays(res_sec),
        "primary_operating_point_g01_0p10": _strip_arrays(res_prim_alt),
        "hs_pairs": hs_pairs,
        "hs_nt": hs_nt,
        "conv_p_infid1_n20": conv_p_infid1_n20,
        "conv_p_p2_n20": conv_p_p2_n20,
        "conv_p_chi1_n20_ghz": conv_p_chi1_n20_ghz,
        "conv_s_infid1_n20": conv_s_infid1_n20,
        "conv_s_chi1_n20_ghz": conv_s_chi1_n20_ghz,
    }
    JSON_PATH.write_text(json.dumps(summary, indent=2))
    return summary


def make_plot() -> None:
    with h5py.File(H5_PATH, "r") as h5f:
        n_ax = np.asarray(h5f["axes/fock_n"][:], dtype=np.float64)
        inf0_typ = np.asarray(h5f["results/prim_infid0_typ"][:], dtype=np.float64)
        inf1_typ = np.asarray(h5f["results/prim_infid1_typ"][:], dtype=np.float64)
        p2_1_typ = np.asarray(h5f["results/prim_p2_1_typ"][:], dtype=np.float64)
        leak3_typ = np.asarray(h5f["results/prim_leak3_typ"][:], dtype=np.float64)
        worst_cont = np.asarray(h5f["results/prim_worst_cont_infid"][:], dtype=np.float64)
        chi_comp = np.asarray(h5f["results/prim_chi_comp_rel_typ"][:], dtype=np.float64)
        gap_mhz = np.asarray(h5f["results/prim_max_bisected_gap_mhz"][:], dtype=np.float64)
        f_prim = float(h5f.attrs["f_primary_ghz"])
        chi0_mhz = float(h5f.attrs["prim_chi1_n0_mhz"])

    fig, ax = plt.subplots(figsize=(7.7, 5.0), dpi=220)

    ax.plot(n_ax, inf1_typ, color="#1f77b4", lw=2.1, label=r"Typical ($n_g$-median) $|1\rangle$ infidelity $1 - P_1^{(1)}(n)$")
    ax.plot(n_ax, p2_1_typ, color="#2ca02c", ls="--", lw=1.9, label=r"Intermediate $|2\rangle$ dressing $P_2^{(1)}(n)$")
    ax.plot(n_ax, inf0_typ, color="#008080", ls="-.", lw=1.8, label=r"Typical ($n_g$-median) $|0\rangle$ infidelity $1 - P_0^{(0)}(n)$")
    ax.plot(n_ax, leak3_typ, color="#ff7f0e", lw=1.5, label=r"Off-resonant higher-level leakage $\max_j P_{\geq 3}^{(j)}(n)$")
    ax.plot(
        n_ax,
        chi_comp,
        color="#333333",
        ls=":",
        lw=2.0,
        label=f"Dispersive pull compression $|\\chi_1(n) - \\chi_1(0)|/|\\chi_1(0)|$ ($\\chi_1(0)/2\\pi = {chi0_mhz:.2f}$ MHz)",
    )

    m_sub = (gap_mhz > 0.005) & (gap_mhz < 0.50)
    m_ion = gap_mhz >= 0.50
    if np.any(m_sub):
        ax.scatter(
            n_ax[m_sub],
            worst_cont[m_sub],
            s=26,
            facecolors="none",
            edgecolors="#9467bd",
            lw=1.2,
            zorder=4,
            label=r"Continuous-$n_g$ resonance center ($\Delta_{\min}/h < 0.5$ MHz)",
        )
    if np.any(m_ion):
        ax.scatter(
            n_ax[m_ion],
            worst_cont[m_ion],
            s=34,
            color="#d62728",
            marker="o",
            zorder=5,
            label=r"Continuous-$n_g$ ionization crossing ($\Delta_{\min}/h \geq 0.5$ MHz)",
        )
        first_ion_n = float(n_ax[np.where(m_ion)[0][0]])
        ax.axvline(first_ion_n, color="#d62728", ls="--", lw=1.25, alpha=0.8)

    ax.set_xlim(0.0, float(n_ax[-1]))
    ax.set_ylim(0.0, 0.92)
    ax.set_xlabel(f"0-based resonator Fock photon index $n$ (scan cap $n_{{\\max}} = {int(n_ax[-1])}$)", fontsize=10.5)
    ax.set_ylabel(r"State-mixing probability or relative $|\chi_1(n)|$ compression", fontsize=10.2)
    ax.set_title(
        f"Quantized state mixing and dispersive pull compression at $f_r = {f_prim:.2f}$ GHz",
        fontsize=10.4,
        pad=8,
    )
    ax.legend(loc="upper left", fontsize=7.5, framealpha=0.94)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    if not args.plot_only:
        s = run_simulation()
        print("=== STUDY 06 SUMMARY: DRESSED-STATE MIXING & CHI COMPRESSION (float64) ===")
        print(f"Wall time = {s['wall_s']:.1f} s")
        print(f"Primary operating point (g_n/2pi = 0.10 GHz): {json.dumps(s['primary_operating_point_gn_0p10'])}")
        print(f"Secondary operating point (g_n/2pi = 0.10 GHz): {json.dumps(s['secondary_operating_point_gn_0p10'])}")
        print(f"Primary operating point (g_01/2pi = 0.10 GHz): {json.dumps(s['primary_operating_point_g01_0p10'])}")
        print(f"Convergence HS {s['hs_pairs']}:")
        print(f"  Primary 1-P_1(n=20): {s['conv_p_infid1_n20']}")
        print(f"  Primary P_2(n=20):   {s['conv_p_p2_n20']}")
        print(f"  Primary chi1(n=20):  {s['conv_p_chi1_n20_ghz']}")
        print(f"  Secondary chi1(n=20): {s['conv_s_chi1_n20_ghz']}")

    make_plot()
    print(f"Saved figure: {FIG_PATH}")


if __name__ == "__main__":
    main()
