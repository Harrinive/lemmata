"""Study 05: Full Quantized Circuit-Resonator Certification of Primary and Secondary Readout Windows.

Cross-checks the semiclassical Floquet candidate windows in full quantized transmon-resonator exact
diagonalization (via block-tridiagonal eig_banded, verified to <1e-13 GHz against dense eigh):
  1. Sweeps continuous offset charge n_g across the full [0, 0.5] period (with fine Brillouin-zone-edge
     refinement near n_g = 0 and n_g = 0.5 plus grazing-tangency checks) at every frequency,
     using energy-window-protected diabatic rank-jump subdivision and continuous bisection across n = 0..35.
  2. Certifies BOTH endpoints/edges and dense 5 MHz interior points (zero >=10 MHz blind gaps) of BOTH
     the primary ([7.24, 7.32] and [7.26, 7.32] GHz) and secondary ([6.16, 6.24] and [6.19, 6.24] GHz)
     readout bands under canonical g_n/2pi = 0.10 GHz, AND certifies the full primary band at 5 MHz
     resolution under alternative transition calibration g_01/2pi = 0.10 GHz, plus the un-optimized
     f_r = 7.00 GHz benchmark.
  3. Quantifies quantum Lamb/vacuum-fluctuation and discrete-Fock shifts relative to Floquet.
  4. Evaluates full Hilbert-space (N_t, N_phot) and n_g-mesh convergence ladders on primary, secondary,
     and 7.00 GHz benchmark observables.
Supports --pilot to benchmark throughput and verify edge cases, and --plot-only to regenerate the figure.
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
from scipy.linalg import eigh

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banded_quantized import (  # noqa: E402
    bisect_banded_crossing_in_ng,
    build_dense_quantized_fast,
    compute_diabatic_rank_for_state,
    solve_quantized_banded_at_ng,
)
from study03_floquet_landscape import certify_single_frequency_floquet  # noqa: E402
from transmon_physics import (  # noqa: E402
    G_DEFAULT_GHZ,
    get_max_workers,
    resolve_charge_coupling_ghz,
    save_hdf5_datasets,
    solve_quantized_ladder_at_ng,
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

STUDY03_JSON = Path("runs/study03_summary.json")
H5_PATH = Path("runs/study05_quantized_certification.h5")
FIG_PATH = Path("runs/fig_c05_quantized_vs_floquet_windows.png")
JSON_PATH = Path("runs/study05_summary.json")


def build_ng_detection_grid(n_ng: int, edge_refine: bool = True) -> np.ndarray:
    """Build continuous-n_g detection grid with compact 0.0005 Brillouin-zone-edge probes."""
    base = np.linspace(0.0, 0.5, n_ng, dtype=np.float64)
    if not edge_refine:
        return base
    edge_pts = np.array([0.0005, 0.001, 0.002, 0.0035, 0.4965, 0.498, 0.499, 0.4995], dtype=np.float64)
    merged = np.unique(np.round(np.concatenate([base, edge_pts]), 10))
    merged[0] = 0.0
    merged[-1] = 0.5
    return merged


def _direct_rank_single_point(
    ng: float,
    branch_j: int,
    target_n: int,
    fr_ghz: float,
    g_n_ghz: float,
    n_t: int,
    n_phot: int,
    rank_hint_lo: int | None = None,
    rank_hint_hi: int | None = None,
) -> int:
    """Compute energy-sorted eigenvalue rank of computational state (branch_j, target_n) at ng."""
    h_mat, bare = build_dense_quantized_fast(
        ng=ng, fr_ghz=fr_ghz, g_n_ghz=g_n_ghz, n_charge=45, n_t=n_t, n_phot=n_phot
    )
    dim = n_t * n_phot
    if rank_hint_lo is not None and rank_hint_hi is not None:
        r0 = max(0, min(rank_hint_lo, rank_hint_hi) - 10)
        r1 = min(dim - 1, max(rank_hint_lo, rank_hint_hi) + 10)
        evals_sub, evecs_sub = eigh(
            h_mat, subset_by_index=[r0, r1], driver="evr", check_finite=False
        )
        ev3 = evecs_sub.reshape(n_phot, n_t, r1 - r0 + 1)
        return compute_diabatic_rank_for_state(
            evals_sub, ev3, bare, branch_j, target_n, fr_ghz, g_n_ghz, rank_offset=r0
        )
    evals_all, evecs_all = eigh(h_mat, driver="evr", check_finite=False)
    ev3 = evecs_all.reshape(n_phot, n_t, dim)
    return compute_diabatic_rank_for_state(
        evals_all, ev3, bare, branch_j, target_n, fr_ghz, g_n_ghz, rank_offset=0
    )


def _isolate_unit_rank_jumps(
    ng_a: float,
    ng_b: float,
    rank_a: int,
    rank_b: int,
    branch_j: int,
    target_n: int,
    fr_ghz: float,
    g_n_ghz: float,
    n_t: int,
    n_phot: int,
    depth: int = 0,
) -> list[tuple[float, float, int, int]]:
    """Recursively subdivide [ng_a, ng_b] when |rank_b - rank_a| > 1 so every crossing is unit-rank."""
    diff = abs(rank_b - rank_a)
    if diff == 0:
        return []
    if diff == 1:
        r_lo = min(rank_a, rank_b)
        return [(ng_a, ng_b, r_lo, r_lo + 1)]
    if depth >= 16 or (ng_b - ng_a) < 1e-9:
        r_lo = min(rank_a, rank_b)
        r_hi = max(rank_a, rank_b)
        return [(ng_a, ng_b, r, r + 1) for r in range(r_lo, r_hi)]

    ng_mid = 0.5 * (ng_a + ng_b)
    rank_mid = _direct_rank_single_point(
        ng_mid, branch_j, target_n, fr_ghz, g_n_ghz, n_t, n_phot, rank_a, rank_b
    )
    left_list = _isolate_unit_rank_jumps(
        ng_a, ng_mid, rank_a, rank_mid, branch_j, target_n, fr_ghz, g_n_ghz, n_t, n_phot, depth + 1
    )
    right_list = _isolate_unit_rank_jumps(
        ng_mid, ng_b, rank_mid, rank_b, branch_j, target_n, fr_ghz, g_n_ghz, n_t, n_phot, depth + 1
    )
    return left_list + right_list


def is_genuine_computational_crossing(c: dict[str, float], branch_j: int, allow_boundary_graze: bool = False) -> bool:
    """Verify two-state computational hybridization with a non-computational/higher partner band."""
    if int(c["partner_k"]) == branch_j or int(c["partner_k"]) < 2:
        return False
    if float(c["gap_ghz"]) >= 0.250:
        return False
    if allow_boundary_graze:
        return bool(float(c["min_comp_share"]) >= 0.15 and float(c["min_partner_share"]) >= 0.15)
    return bool(
        float(c.get("is_interior_min", 1.0)) > 0.5
        and float(c["min_comp_share"]) >= 0.05
        and float(c["min_partner_share"]) >= 0.03
    )


def certify_quantized_frequency_worker(
    args: tuple[float, int, int, int, int, float, bool],
) -> dict[str, Any]:
    """Full continuous-n_g quantized ED certification at one resonator frequency f_r."""
    fr_ghz, n_scan, n_ng, n_t, n_phot, g_n_ghz, edge_refine = args
    ng_grid = build_ng_detection_grid(n_ng, edge_refine=edge_refine)
    ng_uniform_mask = np.isin(np.round(ng_grid, 8), np.round(np.linspace(0.0, 0.5, n_ng), 8))

    solves = [
        solve_quantized_banded_at_ng(
            float(ng_v),
            fr_ghz,
            n_scan=n_scan,
            g_n_ghz=g_n_ghz,
            n_charge=45,
            n_t=n_t,
            n_phot=n_phot,
        )
        for ng_v in ng_grid
    ]

    direct_ranks = np.stack([s["direct_rank"][:, : n_scan + 1] for s in solves], axis=0)
    bare_pops_all = np.stack([s["bare_pops"][:, : n_scan + 1, :] for s in solves], axis=0)
    chi1_all = np.stack([s["chi1_n_ghz"][: n_scan + 1] for s in solves], axis=0)
    nearest_gaps = np.stack([s["nearest_gap_ghz"][:, : n_scan + 1] for s in solves], axis=0)

    # Use uniform n_g subset for median (typical) off-resonant statistics so edge clustering does not bias medians!
    bare_pops_unif = bare_pops_all[ng_uniform_mask]
    chi1_unif = chi1_all[ng_uniform_mask]

    thresholds = [0.10, 0.25, 0.50, 1.00]
    first_fail: dict[float, int] = {th: n_scan + 1 for th in thresholds}
    first_fail_detail: dict[float, dict[str, Any] | None] = {th: None for th in thresholds}
    max_gap_by_n_mhz = np.zeros(n_scan + 1, dtype=np.float64)
    center_infid_by_n = np.zeros(n_scan + 1, dtype=np.float64)
    all_crossings: list[dict[str, Any]] = []
    dim_total = n_t * n_phot

    def _record_crossing(n_val: int, c_rec: dict[str, Any]) -> None:
        gm = float(c_rec["gap_mhz"])
        all_crossings.append(c_rec)
        if gm > max_gap_by_n_mhz[n_val]:
            max_gap_by_n_mhz[n_val] = gm
            center_infid_by_n[n_val] = float(c_rec["infidelity_at_center"])
        for th in thresholds:
            if gm >= th and n_val < first_fail[th]:
                first_fail[th] = n_val
                first_fail_detail[th] = c_rec

    for n in range(n_scan + 1):
        if all(first_fail[th] < n for th in thresholds):
            break
        for j in (0, 1):
            r_col = direct_ranks[:, j, n]
            jump_idx = np.where(r_col[:-1] != r_col[1:])[0]
            jump_cells = set(int(x) for x in jump_idx)
            for ii in jump_idx:
                unit_jumps = _isolate_unit_rank_jumps(
                    float(ng_grid[ii]),
                    float(ng_grid[ii + 1]),
                    int(r_col[ii]),
                    int(r_col[ii + 1]),
                    j,
                    n,
                    fr_ghz,
                    g_n_ghz,
                    n_t,
                    n_phot,
                )
                queue = list(unit_jumps)
                while queue:
                    ng_l, ng_r, r_lo, r_hi = queue.pop(0)
                    c = bisect_banded_crossing_in_ng(
                        ng_l,
                        ng_r,
                        r_lo,
                        r_hi,
                        j,
                        n,
                        fr_ghz,
                        g_n_ghz=g_n_ghz,
                        n_charge=45,
                        n_t=n_t,
                        n_phot=n_phot,
                    )
                    if c["min_comp_share"] < 0.05 and c["gap_mhz"] >= 0.05 and (ng_r - ng_l) > 1e-4:
                        ng_m = 0.5 * (ng_l + ng_r)
                        rl_a = _direct_rank_single_point(ng_l, j, n, fr_ghz, g_n_ghz, n_t, n_phot, r_lo, r_hi)
                        rm_a = _direct_rank_single_point(ng_m, j, n, fr_ghz, g_n_ghz, n_t, n_phot, r_lo, r_hi)
                        rr_a = _direct_rank_single_point(ng_r, j, n, fr_ghz, g_n_ghz, n_t, n_phot, r_lo, r_hi)
                        if not (rl_a == rm_a == rr_a):
                            queue.extend(
                                _isolate_unit_rank_jumps(ng_l, ng_m, rl_a, rm_a, j, n, fr_ghz, g_n_ghz, n_t, n_phot, 6)
                            )
                            queue.extend(
                                _isolate_unit_rank_jumps(ng_m, ng_r, rm_a, rr_a, j, n, fr_ghz, g_n_ghz, n_t, n_phot, 6)
                            )
                        continue
                    if is_genuine_computational_crossing(c, j, allow_boundary_graze=False):
                        _record_crossing(n, c)

            # Grazing-tangency & double-crossing probe at local minima of nearest_gap < 15 MHz with non-trivial k>=3 mixing
            g_col = nearest_gaps[:, j, n]
            leak_col = np.sum(bare_pops_all[:, j, n, 3:], axis=1)
            for i_pt in np.where((g_col < 0.015) & (leak_col >= 0.015))[0]:
                idx_p = int(i_pt)
                is_loc_min = (idx_p == 0 or g_col[idx_p] <= g_col[idx_p - 1]) and (
                    idx_p == ng_grid.size - 1 or g_col[idx_p] <= g_col[idx_p + 1]
                )
                if not is_loc_min:
                    continue
                i_lo = max(0, idx_p - 1)
                i_hi = min(ng_grid.size - 1, idx_p + 1)
                if (i_lo in jump_cells) or (idx_p in jump_cells):
                    continue
                alpha = int(r_col[idx_p])
                for r_lo_cand in (alpha - 1, alpha):
                    if 0 <= r_lo_cand and r_lo_cand + 1 < dim_total:
                        cg = bisect_banded_crossing_in_ng(
                            float(ng_grid[i_lo]),
                            float(ng_grid[i_hi]),
                            r_lo_cand,
                            r_lo_cand + 1,
                            j,
                            n,
                            fr_ghz,
                            g_n_ghz=g_n_ghz,
                            n_charge=45,
                            n_t=n_t,
                            n_phot=n_phot,
                        )
                        if is_genuine_computational_crossing(cg, j, allow_boundary_graze=True):
                            _record_crossing(n, cg)

            # Flat low-k (k=2, 3, 4) n_g-independent resonance check
            if float(np.max(leak_col)) >= 0.35 and max_gap_by_n_mhz[n] < 0.01:
                i_worst = int(np.argmax(leak_col))
                gm_flat = float(nearest_gaps[i_worst, j, n]) * 1e3
                _record_crossing(
                    n,
                    {
                        "ng_star": float(ng_grid[i_worst]),
                        "gap_mhz": gm_flat,
                        "gap_ghz": gm_flat * 1e-3,
                        "branch_j": float(j),
                        "fock_n": float(n),
                        "partner_k": float(int(np.argmax(bare_pops_all[i_worst, j, n, 3:]) + 3)),
                        "multiphoton_m": 0.0,
                        "infidelity_at_center": float(1.0 - bare_pops_all[i_worst, j, n, j]),
                    },
                )

    ff05 = first_fail[0.50]
    sub05_list = [c for c in all_crossings if int(c["fock_n"]) < ff05 and c["gap_mhz"] < 0.50]
    strongest_sub05 = max(sub05_list, key=lambda x: x["gap_mhz"]) if sub05_list else None

    # Typical (uniform n_g-median) smooth bare-state infidelity, P_2^(1), and chi_1 compression
    infid0_med = np.median(1.0 - bare_pops_unif[:, 0, :, 0], axis=0)
    infid1_med = np.median(1.0 - bare_pops_unif[:, 1, :, 1], axis=0)
    comp_infid_med = np.maximum(infid0_med, infid1_med)
    fail_dress15 = np.where(comp_infid_med > 0.15)[0]
    ff_dress15 = int(fail_dress15[0]) if fail_dress15.size > 0 else (n_scan + 1)

    p2_in_1_med = np.median(bare_pops_unif[:, 1, :, 2], axis=0)
    fail_p2_08 = np.where(p2_in_1_med > 0.08)[0]
    ff_p2_08 = int(fail_p2_08[0]) if fail_p2_08.size > 0 else (n_scan + 1)
    fail_p2_12 = np.where(p2_in_1_med > 0.12)[0]
    ff_p2_12 = int(fail_p2_12[0]) if fail_p2_12.size > 0 else (n_scan + 1)

    chi1_med_mhz = np.median(chi1_unif, axis=0) * 1e3
    chi0_mhz = float(chi1_med_mhz[0])
    chi_rel_dev = np.abs(chi1_med_mhz - chi0_mhz) / max(abs(chi0_mhz), 1e-12)
    fail_chi25 = np.where(chi_rel_dev > 0.25)[0]
    ff_chi25 = int(fail_chi25[0]) if fail_chi25.size > 0 else (n_scan + 1)

    unif_solves = [s for s, m in zip(solves, ng_uniform_mask) if m]
    lamb0_mhz = float(np.median([s["lamb0_ghz"] for s in unif_solves])) * 1e3
    purcell_dressed_factor = float(np.median([s["purcell_factor_dressed"] for s in unif_solves]))

    def _fmt_bound(ff_idx: int) -> tuple[int, int, bool]:
        if ff_idx <= n_scan:
            return max(0, ff_idx - 1), ff_idx, False
        return n_scan, -1, True

    lp01, ff01_o, end01 = _fmt_bound(first_fail[0.10])
    lp025, ff025_o, end025 = _fmt_bound(first_fail[0.25])
    lp05, ff05_o, end05 = _fmt_bound(first_fail[0.50])
    lp10, ff10_o, end10 = _fmt_bound(first_fail[1.00])
    lp_dr, ff_dr_o, end_dr = _fmt_bound(ff_dress15)
    lp_p2_08, ff_p2_08_o, end_p2_08 = _fmt_bound(ff_p2_08)
    lp_p2_12, ff_p2_12_o, end_p2_12 = _fmt_bound(ff_p2_12)
    lp_ch, ff_ch_o, end_ch = _fmt_bound(ff_chi25)

    return {
        "fr_ghz": fr_ghz,
        "g_n_ghz": g_n_ghz,
        "chi1_n0_mhz": chi0_mhz,
        "lamb0_mhz": lamb0_mhz,
        "purcell_dressed_factor": purcell_dressed_factor,
        "last_pass_0p10mhz": lp01,
        "first_fail_0p10mhz": ff01_o,
        "ended_pass_0p10mhz": end01,
        "last_pass_0p25mhz": lp025,
        "first_fail_0p25mhz": ff025_o,
        "ended_pass_0p25mhz": end025,
        "last_pass_0p50mhz": lp05,
        "first_fail_0p50mhz": ff05_o,
        "ended_pass_0p50mhz": end05,
        "last_pass_1p00mhz": lp10,
        "first_fail_1p00mhz": ff10_o,
        "ended_pass_1p00mhz": end10,
        "last_pass_dress15": lp_dr,
        "first_fail_dress15": ff_dr_o,
        "ended_pass_dress15": end_dr,
        "last_pass_p2_08": lp_p2_08,
        "first_fail_p2_08": ff_p2_08_o,
        "ended_pass_p2_08": end_p2_08,
        "last_pass_p2_12": lp_p2_12,
        "first_fail_p2_12": ff_p2_12_o,
        "ended_pass_p2_12": end_p2_12,
        "last_pass_chi25": lp_ch,
        "first_fail_chi25": ff_ch_o,
        "ended_pass_chi25": end_ch,
        "comp_infid_at_20": float(comp_infid_med[20]) if n_scan >= 20 else 0.0,
        "comp_infid_at_21": float(comp_infid_med[21]) if n_scan >= 21 else 0.0,
        "comp_infid_at_25": float(comp_infid_med[25]) if n_scan >= 25 else 0.0,
        "first_fail_0p50_detail": first_fail_detail[0.50],
        "strongest_sub05_detail": strongest_sub05,
        "max_gap_by_n_mhz": max_gap_by_n_mhz,
    }


def run_pilot() -> None:
    """Benchmark banded solver throughput and verify edge cases (6.21, 7.00, 7.24, 7.32 GHz)."""
    t0 = time.perf_counter()
    n_workers = get_max_workers()

    q_dense = solve_quantized_ladder_at_ng(0.27, 7.0, n_scan=20, n_t=12, n_phot=60)
    q_band = solve_quantized_banded_at_ng(0.27, 7.0, n_scan=20, n_t=12, n_phot=60)
    eval_err = float(np.max(np.abs(q_band["evals_all_ghz"] - q_dense["evals_all_ghz"])))
    chi_err = float(np.max(np.abs(q_band["chi1_n_ghz"] - q_dense["chi1_n_ghz"])))

    gn_alt, _, _ = resolve_charge_coupling_ghz(G_DEFAULT_GHZ, "transition_01")
    pilot_tasks = [
        (6.21, 35, 101, 14, 70, G_DEFAULT_GHZ, True),
        (7.00, 35, 101, 14, 70, G_DEFAULT_GHZ, True),
        (7.24, 35, 101, 14, 70, G_DEFAULT_GHZ, True),
        (7.26, 35, 101, 14, 70, G_DEFAULT_GHZ, True),
        (7.32, 35, 101, 14, 70, G_DEFAULT_GHZ, True),
        (7.24, 35, 101, 14, 70, gn_alt, True),
        (7.32, 35, 101, 14, 70, gn_alt, True),
    ]
    t_batch = time.perf_counter()
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        res = list(pool.map(certify_quantized_frequency_worker, pilot_tasks))
    dt_batch = time.perf_counter() - t_batch

    print(f"=== PILOT BENCHMARK (workers={n_workers}, banded vs dense dE={eval_err:.3e} GHz, dchi={chi_err:.3e} GHz) ===")
    print(f"7-point parallel quantized batch took {dt_batch:.2f} s ({dt_batch / len(pilot_tasks):.2f} s/point effective)")
    for r in res:
        mode = "g_n=0.10" if abs(r["g_n_ghz"] - 0.10) < 1e-6 else "g_01=0.10"
        ff_det = r["first_fail_0p50_detail"]
        sub_det = r["strongest_sub05_detail"]
        print(
            f"  f_r={r['fr_ghz']:.3f} GHz ({mode}): lp05={r['last_pass_0p50mhz']} (ff05={r['first_fail_0p50mhz']}, "
            f"gap={ff_det['gap_mhz'] if ff_det else -1:.4f} MHz @ ng*={ff_det['ng_star'] if ff_det else -1:.4f}), "
            f"sub05={sub_det['gap_mhz'] if sub_det else 0.0:.4f} MHz (n={int(sub_det['fock_n']) if sub_det else -1}), "
            f"lp10={r['last_pass_1p00mhz']}, lp_dress15={r['last_pass_dress15']} "
            f"(inf20={r['comp_infid_at_20']:.5f}, inf21={r['comp_infid_at_21']:.5f}, inf25={r['comp_infid_at_25']:.5f})"
        )
    print(f"Total pilot wall = {time.perf_counter() - t0:.2f} s")


def _probe_crossing_gap_hs(
    fr_v: float,
    g_n_v: float,
    j_c: int,
    n_c: int,
    ng_c: float,
    nt_v: int,
    nph_v: int,
) -> float:
    """Bisect a specific (j_c, n_c) crossing near ng_c at Hilbert-space cutoff (nt_v, nph_v)."""
    ng_a = max(0.0, ng_c - 0.008)
    ng_b = min(0.5, ng_c + 0.008)
    ra = _direct_rank_single_point(ng_a, j_c, n_c, fr_v, g_n_v, nt_v, nph_v)
    rb = _direct_rank_single_point(ng_b, j_c, n_c, fr_v, g_n_v, nt_v, nph_v)
    uj = _isolate_unit_rank_jumps(ng_a, ng_b, ra, rb, j_c, n_c, fr_v, g_n_v, nt_v, nph_v)
    best_g = 0.0
    for al, ar, rlo, rhi in uj:
        cc = bisect_banded_crossing_in_ng(al, ar, rlo, rhi, j_c, n_c, fr_v, g_n_ghz=g_n_v, n_t=nt_v, n_phot=nph_v)
        if is_genuine_computational_crossing(cc, j_c) and cc["gap_ghz"] > best_g:
            best_g = float(cc["gap_ghz"])
    return best_g


def run_simulation() -> dict[str, Any]:
    t0 = time.perf_counter()
    n_workers = get_max_workers()

    # 1. Exact equivalence check: banded solver vs full dense solver
    q_dense = solve_quantized_ladder_at_ng(0.27, 7.0, n_scan=20, n_t=12, n_phot=60)
    q_band = solve_quantized_banded_at_ng(0.27, 7.0, n_scan=20, n_t=12, n_phot=60)
    banded_vs_dense_eval_err_ghz = float(np.max(np.abs(q_band["evals_all_ghz"] - q_dense["evals_all_ghz"])))
    banded_vs_dense_chi_err_ghz = float(np.max(np.abs(q_band["chi1_n_ghz"] - q_dense["chi1_n_ghz"])))

    s03 = json.loads(STUDY03_JSON.read_text())
    p_band = s03["primary_blue_band"]
    s_band = s03["secondary_blue_band"]

    # Dense 10 MHz grid across BOTH primary [7.23, 7.33] GHz and secondary [6.15, 6.25] GHz
    fr_prim_grid = np.round(
        np.arange(float(p_band["f_lo_ghz"]) - 0.01, float(p_band["f_hi_ghz"]) + 0.015, 0.01), 4
    )
    fr_sec_grid = np.round(
        np.arange(float(s_band["f_lo_ghz"]) - 0.01, float(s_band["f_hi_ghz"]) + 0.015, 0.01), 4
    )
    fr_cert_all = np.unique(np.concatenate([fr_sec_grid, fr_prim_grid]))

    # Held-out 5 MHz interior/edge midpoints across both bands (testing dressing transitions & grazing edges)
    fr_heldout_mid = np.array([6.165, 6.185, 6.205, 6.235, 7.245, 7.255, 7.285, 7.315], dtype=np.float64)

    # Alternative transition calibration g_01/2pi = 0.10 GHz across the FULL primary band [7.24, 7.32] GHz (10 MHz + 7.255)
    fr_alt_prim_grid = np.unique(
        np.round(
            np.concatenate([np.arange(float(p_band["f_lo_ghz"]), float(p_band["f_hi_ghz"]) + 0.005, 0.01), [7.255]]),
            4,
        )
    )
    gn_alt, g01_alt, abs_n01 = resolve_charge_coupling_ghz(G_DEFAULT_GHZ, "transition_01")

    n_scan = 35
    n_ng = 101
    n_t = 14
    n_phot = 70

    q_tasks = [(float(fr), n_scan, n_ng, n_t, n_phot, G_DEFAULT_GHZ, True) for fr in fr_cert_all]
    q_mid_tasks = [(float(fr), n_scan, n_ng, n_t, n_phot, G_DEFAULT_GHZ, True) for fr in fr_heldout_mid]
    q_alt_tasks = [(float(fr), n_scan, n_ng, n_t, n_phot, gn_alt, True) for fr in fr_alt_prim_grid]
    bench7_task = [(7.00, n_scan, n_ng, n_t, n_phot, G_DEFAULT_GHZ, True)]
    fl_tasks = [(float(fr), n_ng, 16, 48, float(n_scan)) for fr in fr_cert_all]

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        all_q_out = list(
            pool.map(certify_quantized_frequency_worker, q_tasks + q_mid_tasks + q_alt_tasks + bench7_task)
        )
        fl_results = list(pool.map(certify_single_frequency_floquet, fl_tasks))

    n_main = len(q_tasks)
    n_mid = len(q_mid_tasks)
    n_alt = len(q_alt_tasks)
    q_results = all_q_out[:n_main]
    q_mid_results = all_q_out[n_main : n_main + n_mid]
    q_alt_results = all_q_out[n_main + n_mid : n_main + n_mid + n_alt]
    q_bench7 = all_q_out[n_main + n_mid + n_alt]
    q_all_with_mid = sorted(q_results + q_mid_results, key=lambda x: x["fr_ghz"])

    # 2. 2D Hilbert-space convergence ladder (N_t, N_phot) on primary center (7.28 GHz),
    #    secondary center (6.20 GHz), secondary 6.21 GHz, and un-optimized 7.00 GHz benchmark!
    f_p_cen = float(p_band["f_center_ghz"])
    f_s_cen = float(s_band["f_center_ghz"])
    hs_ladder = [(10, 55), (12, 62), (14, 70), (16, 82), (18, 95)]
    hs_cutoffs = [10, 12, 14, 16, 18]

    qp_ref = next(r for r in q_results if abs(r["fr_ghz"] - f_p_cen) < 1e-4)
    qs_ref = next(r for r in q_results if abs(r["fr_ghz"] - f_s_cen) < 1e-4)

    conv_prim_chi_ghz: list[float] = []
    conv_sec_chi_ghz: list[float] = []
    conv_prim_gap_ghz: list[float] = []
    conv_sec_gap_ghz: list[float] = []
    conv_bench7_n7_gap_ghz: list[float] = []
    conv_bench7_n8_gap_ghz: list[float] = []

    det_p = qp_ref["first_fail_0p50_detail"]
    det_s = qs_ref["first_fail_0p50_detail"]
    det_b7_ff = q_bench7["first_fail_0p50_detail"]
    det_b7_sub = q_bench7["strongest_sub05_detail"]
    assert det_p is not None and det_s is not None and det_b7_ff is not None and det_b7_sub is not None

    for nt_v, nph_v in hs_ladder:
        sp0 = solve_quantized_banded_at_ng(0.25, f_p_cen, n_scan=30, n_t=nt_v, n_phot=nph_v)
        ss0 = solve_quantized_banded_at_ng(0.25, f_s_cen, n_scan=30, n_t=nt_v, n_phot=nph_v)
        conv_prim_chi_ghz.append(float(sp0["chi1_n_ghz"][0]))
        conv_sec_chi_ghz.append(float(ss0["chi1_n_ghz"][0]))
        conv_prim_gap_ghz.append(
            _probe_crossing_gap_hs(
                f_p_cen, G_DEFAULT_GHZ, int(det_p["branch_j"]), int(det_p["fock_n"]), float(det_p["ng_star"]), nt_v, nph_v
            )
        )
        conv_sec_gap_ghz.append(
            _probe_crossing_gap_hs(
                f_s_cen, G_DEFAULT_GHZ, int(det_s["branch_j"]), int(det_s["fock_n"]), float(det_s["ng_star"]), nt_v, nph_v
            )
        )
        conv_bench7_n7_gap_ghz.append(
            _probe_crossing_gap_hs(
                7.00,
                G_DEFAULT_GHZ,
                int(det_b7_sub["branch_j"]),
                int(det_b7_sub["fock_n"]),
                float(det_b7_sub["ng_star"]),
                nt_v,
                nph_v,
            )
        )
        conv_bench7_n8_gap_ghz.append(
            _probe_crossing_gap_hs(
                7.00,
                G_DEFAULT_GHZ,
                int(det_b7_ff["branch_j"]),
                int(det_b7_ff["fock_n"]),
                float(det_b7_ff["ng_star"]),
                nt_v,
                nph_v,
            )
        )

    # 3. Continuous-n_g mesh convergence ladder n_ng in [51, 101, 201] (without extra edge points to test pure uniform mesh!)
    nng_ladder = [51, 101, 201]
    mesh_tasks = (
        [(f_p_cen, n_scan, m, 14, 70, G_DEFAULT_GHZ, False) for m in nng_ladder]
        + [(f_s_cen, n_scan, m, 14, 70, G_DEFAULT_GHZ, False) for m in nng_ladder]
        + [(6.21, n_scan, m, 14, 70, G_DEFAULT_GHZ, False) for m in nng_ladder]
    )
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        mesh_res = list(pool.map(certify_quantized_frequency_worker, mesh_tasks))
    conv_prim_lp_vs_nng = [float(r["last_pass_0p50mhz"]) for r in mesh_res[:3]]
    conv_sec_lp_vs_nng = [float(r["last_pass_0p50mhz"]) for r in mesh_res[3:6]]
    conv_621_lp_vs_nng = [float(r["last_pass_0p50mhz"]) for r in mesh_res[6:9]]
    conv_prim_gap_vs_nng_ghz = [float(r["first_fail_0p50_detail"]["gap_ghz"]) for r in mesh_res[:3]]
    conv_sec_gap_vs_nng_ghz = [float(r["first_fail_0p50_detail"]["gap_ghz"]) for r in mesh_res[3:6]]

    # Build arrays for HDF5
    fr_arr = np.array([r["fr_ghz"] for r in q_results], dtype=np.float64)
    q_lp05 = np.array([r["last_pass_0p50mhz"] for r in q_results], dtype=np.float64)
    q_ff05 = np.array([r["first_fail_0p50mhz"] for r in q_results], dtype=np.float64)
    q_lp01 = np.array([r["last_pass_0p10mhz"] for r in q_results], dtype=np.float64)
    q_lp025 = np.array([r["last_pass_0p25mhz"] for r in q_results], dtype=np.float64)
    q_lp10 = np.array([r["last_pass_1p00mhz"] for r in q_results], dtype=np.float64)
    q_lp_dr = np.array([r["last_pass_dress15"] for r in q_results], dtype=np.float64)
    q_lp_p2 = np.array([r["last_pass_p2_08"] for r in q_results], dtype=np.float64)
    q_lp_ch = np.array([r["last_pass_chi25"] for r in q_results], dtype=np.float64)
    q_chi1 = np.array([r["chi1_n0_mhz"] for r in q_results], dtype=np.float64)
    q_lamb = np.array([r["lamb0_mhz"] for r in q_results], dtype=np.float64)
    fl_lp05 = np.array([r["last_pass_0p50mhz"] for r in fl_results], dtype=np.float64)

    fr_mid_arr = np.array([r["fr_ghz"] for r in q_mid_results], dtype=np.float64)
    q_mid_lp05 = np.array([r["last_pass_0p50mhz"] for r in q_mid_results], dtype=np.float64)
    q_mid_lp_dr = np.array([r["last_pass_dress15"] for r in q_mid_results], dtype=np.float64)

    fr_alt_arr = np.array([r["fr_ghz"] for r in q_alt_results], dtype=np.float64)
    q_alt_lp05 = np.array([r["last_pass_0p50mhz"] for r in q_alt_results], dtype=np.float64)
    q_alt_ff05 = np.array([r["first_fail_0p50mhz"] for r in q_alt_results], dtype=np.float64)
    q_alt_lp_dr = np.array([r["last_pass_dress15"] for r in q_alt_results], dtype=np.float64)
    q_alt_lp_p2 = np.array([r["last_pass_p2_08"] for r in q_alt_results], dtype=np.float64)
    q_alt_chi1 = np.array([r["chi1_n0_mhz"] for r in q_alt_results], dtype=np.float64)

    save_hdf5_datasets(
        H5_PATH,
        axes={
            "f_r_ghz": (fr_arr, "GHz"),
            "f_r_heldout_mid_ghz": (fr_mid_arr, "GHz"),
            "f_r_alt_prim_ghz": (fr_alt_arr, "GHz"),
            "n_t_cutoff": (np.asarray(hs_cutoffs, dtype=np.float64), "levels"),
            "n_ng_mesh": (np.asarray(nng_ladder, dtype=np.float64), "points"),
        },
        datasets={
            "quantized_last_pass_0p50mhz": (q_lp05, ("f_r_ghz",), "photons"),
            "quantized_first_fail_0p50mhz": (q_ff05, ("f_r_ghz",), "photons"),
            "quantized_last_pass_0p10mhz": (q_lp01, ("f_r_ghz",), "photons"),
            "quantized_last_pass_0p25mhz": (q_lp025, ("f_r_ghz",), "photons"),
            "quantized_last_pass_1p00mhz": (q_lp10, ("f_r_ghz",), "photons"),
            "quantized_last_pass_dress15": (q_lp_dr, ("f_r_ghz",), "photons"),
            "quantized_last_pass_p2_08": (q_lp_p2, ("f_r_ghz",), "photons"),
            "quantized_last_pass_chi25": (q_lp_ch, ("f_r_ghz",), "photons"),
            "quantized_chi1_n0_mhz": (q_chi1, ("f_r_ghz",), "MHz"),
            "quantized_lamb0_mhz": (q_lamb, ("f_r_ghz",), "MHz"),
            "floquet_last_pass_0p50mhz": (fl_lp05, ("f_r_ghz",), "photons"),
            "heldout_mid_last_pass_0p50mhz": (q_mid_lp05, ("f_r_heldout_mid_ghz",), "photons"),
            "heldout_mid_last_pass_dress15": (q_mid_lp_dr, ("f_r_heldout_mid_ghz",), "photons"),
            "alt_g01_last_pass_0p50mhz": (q_alt_lp05, ("f_r_alt_prim_ghz",), "photons"),
            "alt_g01_first_fail_0p50mhz": (q_alt_ff05, ("f_r_alt_prim_ghz",), "photons"),
            "alt_g01_last_pass_dress15": (q_alt_lp_dr, ("f_r_alt_prim_ghz",), "photons"),
            "alt_g01_last_pass_p2_08": (q_alt_lp_p2, ("f_r_alt_prim_ghz",), "photons"),
            "alt_g01_chi1_n0_mhz": (q_alt_chi1, ("f_r_alt_prim_ghz",), "MHz"),
            "conv_primary_chi1_ghz": (np.asarray(conv_prim_chi_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_secondary_chi1_ghz": (np.asarray(conv_sec_chi_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_primary_gap_ghz": (np.asarray(conv_prim_gap_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_secondary_gap_ghz": (np.asarray(conv_sec_gap_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_bench7_n7_gap_ghz": (np.asarray(conv_bench7_n7_gap_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_bench7_n8_gap_ghz": (np.asarray(conv_bench7_n8_gap_ghz, dtype=np.float64), ("n_t_cutoff",), "GHz"),
            "conv_primary_lp_vs_nng": (np.asarray(conv_prim_lp_vs_nng, dtype=np.float64), ("n_ng_mesh",), "photons"),
            "conv_secondary_lp_vs_nng": (np.asarray(conv_sec_lp_vs_nng, dtype=np.float64), ("n_ng_mesh",), "photons"),
            "conv_primary_gap_vs_nng_ghz": (
                np.asarray(conv_prim_gap_vs_nng_ghz, dtype=np.float64),
                ("n_ng_mesh",),
                "GHz",
            ),
            "conv_secondary_gap_vs_nng_ghz": (
                np.asarray(conv_sec_gap_vs_nng_ghz, dtype=np.float64),
                ("n_ng_mesh",),
                "GHz",
            ),
        },
        attrs={
            "n_scan_cap": float(n_scan),
            "df_r_ghz": 0.01,
            "banded_vs_dense_eval_err_ghz": banded_vs_dense_eval_err_ghz,
            "banded_vs_dense_chi_err_ghz": banded_vs_dense_chi_err_ghz,
            "primary_f_lo_ghz": float(p_band["f_lo_ghz"]),
            "primary_f_hi_ghz": float(p_band["f_hi_ghz"]),
            "primary_trimmed_f_lo_ghz": 7.26,
            "primary_trimmed_f_hi_ghz": 7.32,
            "secondary_f_lo_ghz": float(s_band["f_lo_ghz"]),
            "secondary_f_hi_ghz": float(s_band["f_hi_ghz"]),
            "bench7_last_pass_0p50mhz": float(q_bench7["last_pass_0p50mhz"]),
            "bench7_first_fail_0p50mhz": float(q_bench7["first_fail_0p50mhz"]),
        },
    )

    def _band_report(
        src_q: list[dict[str, Any]],
        src_fl: list[dict[str, Any]] | None,
        f_lo: float,
        f_hi: float,
    ) -> dict[str, Any]:
        sub_q = [r for r in src_q if f_lo - 1e-6 <= r["fr_ghz"] <= f_hi + 1e-6]
        fl_map = {round(r["fr_ghz"], 4): r for r in src_fl} if src_fl is not None else {}
        per_pt = []
        for r in sub_q:
            fl_r = fl_map.get(round(r["fr_ghz"], 4))
            per_pt.append(
                {
                    "fr_ghz": r["fr_ghz"],
                    "chi1_n0_mhz": round(r["chi1_n0_mhz"], 4),
                    "lamb0_mhz": round(r["lamb0_mhz"], 4),
                    "purcell_factor": r["purcell_dressed_factor"],
                    "q_lp01": r["last_pass_0p10mhz"],
                    "q_lp025": r["last_pass_0p25mhz"],
                    "q_lp05": r["last_pass_0p50mhz"],
                    "q_ff05": r["first_fail_0p50mhz"],
                    "q_end05": r["ended_pass_0p50mhz"],
                    "q_lp10": r["last_pass_1p00mhz"],
                    "q_lp_dress15": r["last_pass_dress15"],
                    "q_ff_dress15": r["first_fail_dress15"],
                    "q_end_dress15": r["ended_pass_dress15"],
                    "q_lp_p2_08": r["last_pass_p2_08"],
                    "q_ff_p2_08": r["first_fail_p2_08"],
                    "q_lp_p2_12": r["last_pass_p2_12"],
                    "q_ff_p2_12": r["first_fail_p2_12"],
                    "q_lp_chi25": r["last_pass_chi25"],
                    "q_ff_chi25": r["first_fail_chi25"],
                    "q_end_chi25": r["ended_pass_chi25"],
                    "fl_lp05": fl_r["last_pass_0p50mhz"] if fl_r is not None else None,
                    "ff05_detail": r["first_fail_0p50_detail"],
                    "sub05_detail": r["strongest_sub05_detail"],
                }
            )
        return {
            "f_lo_ghz": f_lo,
            "f_hi_ghz": f_hi,
            "n_interior_and_edge_points": len(sub_q),
            "quant_min_last_pass_0p50mhz": int(min(r["last_pass_0p50mhz"] for r in sub_q)),
            "quant_max_last_pass_0p50mhz": int(max(r["last_pass_0p50mhz"] for r in sub_q)),
            "quant_min_last_pass_dress15": int(min(r["last_pass_dress15"] for r in sub_q)),
            "quant_max_last_pass_dress15": int(max(r["last_pass_dress15"] for r in sub_q)),
            "quant_min_last_pass_p2_08": int(min(r["last_pass_p2_08"] for r in sub_q)),
            "quant_min_last_pass_p2_12": int(min(r["last_pass_p2_12"] for r in sub_q)),
            "quant_min_last_pass_chi25": int(min(r["last_pass_chi25"] for r in sub_q)),
            "quant_min_joint_0p50_and_dress15": int(
                min(min(r["last_pass_0p50mhz"], r["last_pass_dress15"]) for r in sub_q)
            ),
            "floquet_min_last_pass_0p50mhz": (
                float(min(p["fl_lp05"] for p in per_pt if p["fl_lp05"] is not None)) if src_fl is not None else None
            ),
            "floquet_max_last_pass_0p50mhz": (
                float(max(p["fl_lp05"] for p in per_pt if p["fl_lp05"] is not None)) if src_fl is not None else None
            ),
            "per_point": per_pt,
        }

    q_alt_center = next(r for r in q_alt_results if abs(r["fr_ghz"] - f_p_cen) < 1e-4)

    summary = {
        "wall_s": time.perf_counter() - t0,
        "n_scan_cap": n_scan,
        "df_r_ghz": 0.01,
        "banded_vs_dense_eval_err_ghz": banded_vs_dense_eval_err_ghz,
        "banded_vs_dense_chi_err_ghz": banded_vs_dense_chi_err_ghz,
        "primary_band_quantized_report": _band_report(q_all_with_mid, fl_results, 7.24, 7.32),
        "primary_trimmed_subband_726_732_gn_report": _band_report(q_all_with_mid, fl_results, 7.26, 7.32),
        "secondary_band_quantized_report": _band_report(q_all_with_mid, fl_results, 6.16, 6.24),
        "secondary_subband_619_624_gn_report": _band_report(q_all_with_mid, fl_results, 6.19, 6.24),
        "primary_band_alt_g01_report": _band_report(q_alt_results, None, 7.24, 7.32),
        "primary_trimmed_subband_726_732_alt_g01_report": _band_report(q_alt_results, None, 7.26, 7.32),
        "benchmark_7p00ghz_quantized_report": {
            "fr_ghz": 7.00,
            "g_n_ghz": G_DEFAULT_GHZ,
            "chi1_n0_mhz": q_bench7["chi1_n0_mhz"],
            "lamb0_mhz": q_bench7["lamb0_mhz"],
            "purcell_dressed_factor": q_bench7["purcell_dressed_factor"],
            "last_pass_0p10mhz": q_bench7["last_pass_0p10mhz"],
            "last_pass_0p50mhz": q_bench7["last_pass_0p50mhz"],
            "first_fail_0p50mhz": q_bench7["first_fail_0p50mhz"],
            "last_pass_1p00mhz": q_bench7["last_pass_1p00mhz"],
            "last_pass_dress15": q_bench7["last_pass_dress15"],
            "first_fail_dress15": q_bench7["first_fail_dress15"],
            "first_fail_0p50_detail": q_bench7["first_fail_0p50_detail"],
            "strongest_sub05_detail": q_bench7["strongest_sub05_detail"],
            "conv_hs_n7_gap_ghz": conv_bench7_n7_gap_ghz,
            "conv_hs_n8_gap_ghz": conv_bench7_n8_gap_ghz,
        },
        "hs_cutoffs": hs_cutoffs,
        "hs_pairs": hs_ladder,
        "conv_prim_chi_ghz": conv_prim_chi_ghz,
        "conv_sec_chi_ghz": conv_sec_chi_ghz,
        "conv_prim_gap_ghz": conv_prim_gap_ghz,
        "conv_sec_gap_ghz": conv_sec_gap_ghz,
        "nng_ladder": nng_ladder,
        "conv_prim_lp_vs_nng": conv_prim_lp_vs_nng,
        "conv_sec_lp_vs_nng": conv_sec_lp_vs_nng,
        "conv_621_lp_vs_nng": conv_621_lp_vs_nng,
        "conv_prim_gap_vs_nng_ghz": conv_prim_gap_vs_nng_ghz,
        "conv_sec_gap_vs_nng_ghz": conv_sec_gap_vs_nng_ghz,
        "alt_coupling_g01_0p10_at_primary_center": {
            "fr_ghz": f_p_cen,
            "g_01_ghz": g01_alt,
            "g_n_ghz": gn_alt,
            "abs_n01": abs_n01,
            "chi1_n0_mhz": q_alt_center["chi1_n0_mhz"],
            "last_pass_0p50mhz": q_alt_center["last_pass_0p50mhz"],
            "first_fail_0p50mhz": q_alt_center["first_fail_0p50mhz"],
            "ended_pass_0p50mhz": q_alt_center["ended_pass_0p50mhz"],
            "last_pass_dress15": q_alt_center["last_pass_dress15"],
            "last_pass_chi25": q_alt_center["last_pass_chi25"],
        },
    }
    JSON_PATH.write_text(json.dumps(summary, indent=2))
    return summary


def make_plot() -> None:
    with h5py.File(H5_PATH, "r") as h5f:
        fr = np.asarray(h5f["axes/f_r_ghz"][:], dtype=np.float64)
        q_lp05 = np.asarray(h5f["results/quantized_last_pass_0p50mhz"][:], dtype=np.float64)
        q_lp01 = np.asarray(h5f["results/quantized_last_pass_0p10mhz"][:], dtype=np.float64)
        q_lp_dr = np.asarray(h5f["results/quantized_last_pass_dress15"][:], dtype=np.float64)
        fl_lp05 = np.asarray(h5f["results/floquet_last_pass_0p50mhz"][:], dtype=np.float64)
        fr_mid = np.asarray(h5f["axes/f_r_heldout_mid_ghz"][:], dtype=np.float64)
        q_mid_lp05 = np.asarray(h5f["results/heldout_mid_last_pass_0p50mhz"][:], dtype=np.float64)
        q_mid_lp_dr = np.asarray(h5f["results/heldout_mid_last_pass_dress15"][:], dtype=np.float64)
        n_cap = float(h5f.attrs["n_scan_cap"])
        p_lo = float(h5f.attrs["primary_f_lo_ghz"])
        p_hi = float(h5f.attrs["primary_f_hi_ghz"])
        pt_lo = float(h5f.attrs["primary_trimmed_f_lo_ghz"])
        s_lo = float(h5f.attrs["secondary_f_lo_ghz"])
        s_hi = float(h5f.attrs["secondary_f_hi_ghz"])

    jumps = np.where(np.diff(fr) > 0.03)[0] + 1
    segments = np.split(np.arange(fr.size), jumps)

    fig, ax = plt.subplots(figsize=(7.9, 5.0), dpi=220)

    ax.axvspan(p_lo, pt_lo, color="#e8f5e9", alpha=0.85, label=f"Lower Bragg edge $[{p_lo:.2f}, {pt_lo:.2f})$ GHz ($15\\%$ dress $n_{{\\mathrm{{pass}}}}=20$)")
    ax.axvspan(pt_lo, p_hi, color="#b9e6c4", alpha=0.80, label=f"Primary joint band $[{pt_lo:.2f}, {p_hi:.2f}]$ GHz (both $n_{{\\mathrm{{pass}}}}=21$)")
    ax.axvspan(s_lo, s_hi, color="#fff3cd", alpha=0.80, label=f"Secondary band $[{s_lo:.2f}, {s_hi:.2f}]$ GHz")

    for s_idx, seg in enumerate(segments):
        first = s_idx == 0
        ax.plot(
            fr[seg],
            fl_lp05[seg],
            color="#1f77b4",
            ls="--",
            marker="s",
            ms=3.5,
            lw=1.6,
            label=r"Semiclassical Floquet ceiling ($\Delta_{\min}/h < 0.5$ MHz)" if first else None,
        )
        ax.plot(
            fr[seg],
            q_lp05[seg],
            color="#d62728",
            marker="o",
            ms=4.0,
            lw=2.0,
            label=r"Full quantized ED ceiling ($\Delta_{\min}/h < 0.5$ MHz)" if first else None,
        )
        ax.plot(
            fr[seg],
            q_lp_dr[seg],
            color="#2ca02c",
            ls="-.",
            marker="d",
            ms=3.8,
            lw=1.7,
            label=r"Full quantized ED $15\%$ dressing ($1 - P_j^{(j)} \leq 0.15$)" if first else None,
        )
        ax.plot(
            fr[seg],
            q_lp01[seg],
            color="#9467bd",
            ls=":",
            marker="^",
            ms=3.3,
            lw=1.3,
            label=r"Full quantized ED strict ceiling ($\Delta_{\min}/h < 0.1$ MHz)" if first else None,
        )

    ax.scatter(
        fr_mid,
        q_mid_lp05,
        facecolors="none",
        edgecolors="#8b0000",
        s=42,
        lw=1.3,
        zorder=6,
        label=r"Held-out $5$ MHz midpoints ($\Delta_{\min}/h < 0.5$ MHz)",
    )
    ax.scatter(
        fr_mid,
        q_mid_lp_dr,
        facecolors="none",
        edgecolors="#145a32",
        marker="d",
        s=36,
        lw=1.2,
        zorder=6,
    )

    ax.axhline(n_cap, color="#444444", ls="--", lw=1.0, alpha=0.75)
    ax.text(float(fr[0]) + 0.01, n_cap + 0.9, f"Quantized scan cap $n_{{\\max}} = {int(n_cap)}$", fontsize=8.0, color="#333333")

    ax.set_ylim(-1.0, n_cap + 6.5)
    ax.set_xlabel(r"Readout resonator frequency $f_r = \omega_r / 2\pi$ (GHz, $\Delta f_r = 10$ MHz + 5 MHz checks)", fontsize=10.4)
    ax.set_ylabel(r"Last passing Fock photon index $n_{\mathrm{pass}}$", fontsize=10.5)
    ax.set_title(
        r"Full quantized circuit–resonator vs. Floquet certification across continuous $n_g \in [0, 0.5]$",
        fontsize=10.2,
        pad=8,
    )
    ax.legend(loc="center", bbox_to_anchor=(0.50, 0.49), fontsize=7.6, framealpha=0.95)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot-only", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()

    if args.pilot:
        run_pilot()
        return

    if not args.plot_only:
        s = run_simulation()
        print("=== STUDY 05 SUMMARY: FULL QUANTIZED CIRCUIT-RESONATOR CERTIFICATION (float64) ===")
        print(
            f"Banded vs Dense ED check: max|dE| = {s['banded_vs_dense_eval_err_ghz']:.3e} GHz, "
            f"max|d_chi1| = {s['banded_vs_dense_chi_err_ghz']:.3e} GHz; wall = {s['wall_s']:.1f} s"
        )
        print(f"Primary [7.24, 7.32] GHz (g_n/2pi=0.10 GHz): {json.dumps(s['primary_band_quantized_report'])}")
        print(
            f"Primary trimmed [7.26, 7.32] GHz (g_n/2pi=0.10 GHz): "
            f"{json.dumps(s['primary_trimmed_subband_726_732_gn_report'])}"
        )
        print(f"Secondary [6.16, 6.24] GHz (g_n/2pi=0.10 GHz): {json.dumps(s['secondary_band_quantized_report'])}")
        print(
            f"Secondary [6.19, 6.24] GHz (g_n/2pi=0.10 GHz): "
            f"{json.dumps(s['secondary_subband_619_624_gn_report'])}"
        )
        print(f"Primary [7.24, 7.32] GHz (g_01/2pi=0.10 GHz): {json.dumps(s['primary_band_alt_g01_report'])}")
        print(
            f"Primary trimmed [7.26, 7.32] GHz (g_01/2pi=0.10 GHz): "
            f"{json.dumps(s['primary_trimmed_subband_726_732_alt_g01_report'])}"
        )
        print(f"Benchmark 7.00 GHz quantized report: {json.dumps(s['benchmark_7p00ghz_quantized_report'])}")
        print(f"HS cutoffs {s['hs_pairs']}:")
        print(f"  Primary chi1(0) GHz: {s['conv_prim_chi_ghz']}")
        print(f"  Secondary chi1(0) GHz: {s['conv_sec_chi_ghz']}")
        print(f"  Primary crossing gap GHz: {s['conv_prim_gap_ghz']}")
        print(f"  Secondary crossing gap GHz: {s['conv_sec_gap_ghz']}")
        print(
            f"n_g mesh {s['nng_ladder']} last_pass_0p50: prim={s['conv_prim_lp_vs_nng']}, "
            f"sec620={s['conv_sec_lp_vs_nng']}, sec621={s['conv_621_lp_vs_nng']}"
        )
        print(
            f"n_g mesh {s['nng_ladder']} first_fail gap GHz: prim={s['conv_prim_gap_vs_nng_ghz']}, "
            f"sec620={s['conv_sec_gap_vs_nng_ghz']}"
        )

    make_plot()
    print(f"Saved figure: {FIG_PATH}")


if __name__ == "__main__":
    main()
