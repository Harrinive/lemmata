"""Study 02: Kerr-Duffing vs Fixed-Charge Cosine vs Continuous-Charge Cosine Breakdown.

Benchmarks high-power driven readout at f_r = 7.00 GHz (Delta_01/2pi = -1.696 GHz,
n_crit^{(01)} = 60.79, naive n_crit = 71.93) across three models:
  1. Kerr-Duffing anharmonic oscillator (matched f_01, alpha, g_01, counter-rotating included),
  2. Full cosine transmon fixed at symmetry point n_g = 0,
  3. Full cosine transmon across continuous offset charge n_g in [0, 0.5] with deterministic
     2D crossing detection and continuous bisection.
Supports --plot-only to regenerate the single-panel figure from runs/study02_duffing_vs_cosine.h5.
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
from floquet_bisection import (  # noqa: E402
    _wrap_mod_fr,
    assign_diabatic_floquet_modes,
    bisect_floquet_crossing_in_nbar,
    bisect_floquet_crossing_in_ng,
    single_point_floquet,
)
from transmon_physics import (  # noqa: E402
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    TWO_PI,
    floquet_sweep_nbar_at_ng,
    get_max_workers,
    resolve_charge_coupling_ghz,
    save_hdf5_datasets,
    solve_bare_transmon,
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

H5_PATH = Path("runs/study02_duffing_vs_cosine.h5")
FIG_PATH = Path("runs/fig_c02_duffing_vs_cosine_breakdown.png")
JSON_PATH = Path("runs/study02_summary.json")


def floquet_sweep_duffing(
    fr_ghz: float,
    nbar_grid: np.ndarray,
    f01_ghz: float,
    alpha_ghz: float,
    g01_ghz: float,
    n_levels: int = 16,
    n_steps_period: int = 128,
) -> dict[str, np.ndarray]:
    """Batched CF4 Floquet solver for matched Kerr-Duffing oscillator with counter-rotating drive."""
    nbar_arr = np.asarray(nbar_grid, dtype=np.float64)
    b_size = nbar_arr.shape[0]
    ks = np.arange(n_levels, dtype=np.float64)
    e_duf = f01_ghz * ks + 0.5 * alpha_ghz * ks * (ks - 1.0)
    d_mat = np.diag(e_duf / float(fr_ghz))

    sqrt_k = np.sqrt(np.arange(1, n_levels, dtype=np.float64))
    b_plus_bdag = np.zeros((n_levels, n_levels), dtype=np.float64)
    idx = np.arange(n_levels - 1)
    b_plus_bdag[idx, idx + 1] = sqrt_k
    b_plus_bdag[idx + 1, idx] = sqrt_k
    v_mat = b_plus_bdag / float(fr_ghz)
    amp_vec = 2.0 * float(g01_ghz) * np.sqrt(nbar_arr)

    n_half = max(16, int(n_steps_period) // 2)
    h_step = np.pi / float(n_half)
    s3 = np.sqrt(3.0) / 6.0
    c1, c2 = 0.5 - s3, 0.5 + s3
    a1, a2 = 0.25 - s3, 0.25 + s3

    u_half = np.broadcast_to(np.eye(n_levels, dtype=np.complex128), (b_size, n_levels, n_levels)).copy()
    sample_stride = max(1, n_half // 32)
    u_samples: list[np.ndarray] = []

    for step_idx in range(n_half):
        th0 = step_idx * h_step
        cos1 = np.cos(th0 + c1 * h_step)
        cos2 = np.cos(th0 + c2 * h_step)
        w1_c = a1 * cos1 + a2 * cos2
        w2_c = a2 * cos1 + a1 * cos2

        m1 = 0.5 * d_mat[None, :, :] + (w1_c * amp_vec)[:, None, None] * v_mat[None, :, :]
        ev1, q1 = np.linalg.eigh(m1)
        exp1 = (q1 * np.exp(-1j * h_step * ev1)[:, None, :]) @ np.swapaxes(q1, -1, -2)

        m2 = 0.5 * d_mat[None, :, :] + (w2_c * amp_vec)[:, None, None] * v_mat[None, :, :]
        ev2, q2 = np.linalg.eigh(m2)
        exp2 = (q2 * np.exp(-1j * h_step * ev2)[:, None, :]) @ np.swapaxes(q2, -1, -2)

        if step_idx % sample_stride == 0:
            u_samples.append(exp2 @ u_half)
        u_half = exp1 @ (exp2 @ u_half)

    u_full = np.swapaxes(u_half, -1, -2) @ u_half
    c_real = np.real(u_full)
    s_real = -np.imag(u_full)
    phi0 = 0.731928471
    _, modes_t0 = np.linalg.eigh(np.cos(phi0) * c_real + np.sin(phi0) * s_real)
    modes_t0[0] = np.eye(n_levels, dtype=np.float64)

    avg_pops = np.zeros((b_size, n_levels, n_levels), dtype=np.float64)
    for u_s in u_samples:
        avg_pops += np.abs(u_s @ modes_t0) ** 2
    avg_pops /= float(len(u_samples))

    perm = np.zeros((b_size, n_levels), dtype=np.int64)
    perm[0] = np.arange(n_levels, dtype=np.int64)
    for b_idx in range(1, b_size):
        ov2 = (modes_t0[b_idx - 1][:, perm[b_idx - 1]].T @ modes_t0[b_idx]) ** 2
        used = np.zeros(n_levels, dtype=bool)
        for j in range(n_levels):
            sc = ov2[j].copy()
            sc[used] = -1.0
            best = int(np.argmax(sc))
            perm[b_idx, j] = best
            used[best] = True

    tracked_pops = np.zeros((b_size, n_levels, n_levels), dtype=np.float64)
    for b_idx in range(b_size):
        tracked_pops[b_idx] = avg_pops[b_idx][:, perm[b_idx]].T

    return {
        "bare_pops": tracked_pops,
        "infid_0": 1.0 - tracked_pops[:, 0, 0],
        "infid_1": 1.0 - tracked_pops[:, 1, 1],
        "leak3_0": np.sum(tracked_pops[:, 0, 3:], axis=1),
        "leak3_1": np.sum(tracked_pops[:, 1, 3:], axis=1),
    }


def _floquet_ng_slice_worker(args: tuple[float, float, np.ndarray, int, int]) -> dict[str, Any]:
    ng_val, fr_ghz, nbar_grid, n_levels, n_steps = args
    res = floquet_sweep_nbar_at_ng(
        ng=ng_val,
        fr_ghz=fr_ghz,
        nbar_grid=nbar_grid,
        g_n_ghz=G_DEFAULT_GHZ,
        n_charge=45,
        n_levels=n_levels,
        n_steps_period=n_steps,
    )
    # Also extract diabatic mode quasienergies for deterministic 2D zero-crossing detection
    # At each nbar step b, assign each bare level k to its dominant tracked branch
    b_size = nbar_grid.shape[0]
    diab_quasi = np.zeros((b_size, n_levels), dtype=np.float64)
    for b_idx in range(b_size):
        # res["bare_pops"][b_idx] has shape (tracked_branch, bare_k); transpose to (bare_k, branch)
        b_for_k = assign_diabatic_floquet_modes(res["bare_pops"][b_idx].T)
        diab_quasi[b_idx] = res["quasi_mod_ghz"][b_idx, b_for_k]

    return {
        "ng": ng_val,
        "infid_0": 1.0 - res["bare_pops"][:, 0, 0],
        "infid_1": 1.0 - res["bare_pops"][:, 1, 1],
        "p2_1": res["bare_pops"][:, 1, 2],
        "leak3_0": np.sum(res["bare_pops"][:, 0, 3:], axis=1),
        "leak3_1": np.sum(res["bare_pops"][:, 1, 3:], axis=1),
        "min_gap_ghz": res["min_mod_gap_ghz"],
        "diab_quasi_mod_ghz": diab_quasi,
    }


def _bisect_ng_task(task: tuple[float, float, int, int, float, float, int, int]) -> dict[str, Any]:
    ng_l, ng_r, j, k, nb, fr, n_lev, n_st = task
    return bisect_floquet_crossing_in_ng(
        ng_l, ng_r, j, k, nb, fr, n_levels=n_lev, n_steps_period=n_st
    )


def _bisect_nb_task(task: tuple[float, float, float, int, int, float, int, int]) -> dict[str, Any]:
    nb_l, nb_r, ng_v, j, k, fr, n_lev, n_st = task
    return bisect_floquet_crossing_in_nbar(
        nb_l, nb_r, ng_v, j, k, fr, n_levels=n_lev, n_steps_period=n_st
    )


def run_simulation() -> dict[str, Any]:
    t0 = time.perf_counter()
    n_workers = get_max_workers()
    fr_ghz = 7.00
    n_levels = 16
    n_steps = 128

    bare0 = solve_bare_transmon(0.0, n_charge=45, n_levels=n_levels)
    f01_ghz = float(bare0.evals_ghz[1] - bare0.evals_ghz[0])
    f12_ghz = float(bare0.evals_ghz[2] - bare0.evals_ghz[1])
    alpha_ghz = f12_ghz - f01_ghz
    g_n_ghz, g_01_ghz, abs_n01 = resolve_charge_coupling_ghz(G_DEFAULT_GHZ, "charge_operator")

    delta01_ghz = f01_ghz - fr_ghz
    ncrit_naive = float((delta01_ghz ** 2) / (4.0 * (g_n_ghz ** 2)))
    ncrit_01 = float((delta01_ghz ** 2) / (4.0 * (g_01_ghz ** 2)))

    nbar_grid = np.linspace(0.0, 65.0, 131, dtype=np.float64)  # step 0.5
    ng_grid = np.linspace(0.0, 0.5, 101, dtype=np.float64)     # step 0.005

    # 1. Kerr-Duffing sweep
    duf = floquet_sweep_duffing(
        fr_ghz=fr_ghz,
        nbar_grid=nbar_grid,
        f01_ghz=f01_ghz,
        alpha_ghz=alpha_ghz,
        g01_ghz=g_01_ghz,
        n_levels=n_levels,
        n_steps_period=n_steps,
    )

    # 2. Full Cosine 2D (n_g, n_bar) sweep across 101 n_g slices in parallel
    worker_args = [(float(ng_v), fr_ghz, nbar_grid, n_levels, n_steps) for ng_v in ng_grid]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        slice_results = list(pool.map(_floquet_ng_slice_worker, worker_args))

    infid0_2d = np.vstack([r["infid_0"] for r in slice_results])      # (N_ng, N_nbar)
    infid1_2d = np.vstack([r["infid_1"] for r in slice_results])
    p2_1_2d = np.vstack([r["p2_1"] for r in slice_results])
    leak3_0_2d = np.vstack([r["leak3_0"] for r in slice_results])
    leak3_1_2d = np.vstack([r["leak3_1"] for r in slice_results])
    diab_q_3d = np.stack([r["diab_quasi_mod_ghz"] for r in slice_results], axis=0)  # (N_ng, N_nbar, N_lev)

    # 3. Deterministic 2D zero-crossing detection of d_{jk}(n_g, n_bar)
    ng_tasks: list[tuple[float, float, int, int, float, float, int, int]] = []
    nb_tasks: list[tuple[float, float, float, int, int, float, int, int]] = []

    for j in (0, 1):
        for k in range(2, min(13, n_levels)):
            if k == j:
                continue
            d_jk = _wrap_mod_fr(diab_q_3d[:, :, k] - diab_q_3d[:, :, j], fr_ghz)
            # A. Sign changes along n_g at each fixed nbar (b >= 1)
            prod_ng = d_jk[:-1, 1:] * d_jk[1:, 1:]
            sum_abs_ng = np.abs(d_jk[:-1, 1:]) + np.abs(d_jk[1:, 1:])
            i_idx, b_sub = np.where((prod_ng <= 0.0) & (sum_abs_ng < 0.45 * fr_ghz))
            for ii, bb in zip(i_idx, b_sub + 1):
                ng_tasks.append(
                    (
                        float(ng_grid[ii]),
                        float(ng_grid[ii + 1]),
                        j,
                        k,
                        float(nbar_grid[bb]),
                        fr_ghz,
                        n_levels,
                        n_steps,
                    )
                )

            # B. Check n_g = 0 and n_g = 0.5 symmetry slices (and interior slices stride 10) for nbar crossings
            for ii in [0, 25, 50, 75, 100]:
                d_line = d_jk[ii, :]
                prod_nb = d_line[:-1] * d_line[1:]
                sum_abs_nb = np.abs(d_line[:-1]) + np.abs(d_line[1:])
                b_hits = np.where((prod_nb <= 0.0) & (sum_abs_nb < 0.45 * fr_ghz))[0]
                for bb in b_hits:
                    if nbar_grid[bb] > 0.0:
                        nb_tasks.append(
                            (
                                float(nbar_grid[bb]),
                                float(nbar_grid[bb + 1]),
                                float(ng_grid[ii]),
                                j,
                                k,
                                fr_ghz,
                                n_levels,
                                n_steps,
                            )
                        )

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        bisected_ng_raw = list(pool.map(_bisect_ng_task, ng_tasks)) if ng_tasks else []
        bisected_nb_raw = list(pool.map(_bisect_nb_task, nb_tasks)) if nb_tasks else []

    bisected_ng = [c for c in bisected_ng_raw if c.get("is_genuine", True)]
    bisected_nb = [c for c in bisected_nb_raw if c.get("is_genuine", True)]
    all_crossings = bisected_ng + bisected_nb

    # Separate fixed n_g = 0 crossings (with gap > 1 kHz, i.e., parity-allowed!) from continuous n_g in [0, 0.5]
    ng0_crossings = [
        c for c in bisected_nb if abs(c["ng_star"]) < 1e-12 and c["gap_mhz"] >= 0.01
    ]
    ng0_crossings.sort(key=lambda c: c["nbar"])

    # Aggregate max bisected gap & exact resonance-center static infidelity vs nbar across continuous n_g
    max_bisected_gap_mhz_vs_nbar = np.zeros(nbar_grid.size, dtype=np.float64)
    center_static_infid_vs_nbar = np.zeros(nbar_grid.size, dtype=np.float64)
    nb_to_idx = {round(float(v), 6): idx for idx, v in enumerate(nbar_grid)}
    for c in bisected_ng:
        key = round(float(c["nbar"]), 6)
        if key in nb_to_idx:
            idx_b = nb_to_idx[key]
            if c["gap_mhz"] > max_bisected_gap_mhz_vs_nbar[idx_b]:
                max_bisected_gap_mhz_vs_nbar[idx_b] = float(c["gap_mhz"])
                center_static_infid_vs_nbar[idx_b] = float(c["infidelity_at_center"])
    worst_center_infid_vs_nbar = np.maximum(
        np.max(np.maximum(infid0_2d, infid1_2d), axis=0),
        center_static_infid_vs_nbar,
    )

    # Find exact threshold photon numbers across continuous n_g for gap >= 0.1, 0.5, 1.0 MHz
    thresholds_mhz = [0.1, 0.5, 1.0]
    first_fail_by_th: dict[str, Any] = {}
    for th in thresholds_mhz:
        hits = [c for c in all_crossings if c["gap_mhz"] >= th]
        hits.sort(key=lambda c: c["nbar"])
        if hits:
            first_c = hits[0]
            # Refine exact nbar onset if this sheet enters at n_g=0 or n_g=0.5 before first grid nbar
            first_fail_by_th[f"{th:.1f}_MHz"] = first_c
        else:
            first_fail_by_th[f"{th:.1f}_MHz"] = None

    # 4. Convergence ladder in BOTH n_levels (12, 16, 20) and n_steps (64, 128, 256)
    # Test on the exact bisected gap of the primary first >= 0.5 MHz crossing!
    ref_cross = first_fail_by_th["0.5_MHz"]
    assert ref_cross is not None, "Expected at least one >= 0.5 MHz crossing in [0, 65] at 7.0 GHz"
    ref_nb = float(ref_cross["nbar"])
    ref_j = int(ref_cross["branch_j"])
    ref_k = int(ref_cross["partner_k"])
    ref_ng = float(ref_cross["ng_star"])
    ng_lo = max(0.0, ref_ng - 0.01)
    ng_hi = min(0.5, ref_ng + 0.01)

    level_cutoffs = [10, 12, 16, 20]
    gap_vs_nlevels: list[float] = []
    for nl in level_cutoffs:
        if ref_k < nl:
            c_nl = bisect_floquet_crossing_in_ng(
                ng_lo, ng_hi, ref_j, ref_k, ref_nb, fr_ghz, n_levels=nl, n_steps_period=128
            )
            gap_vs_nlevels.append(float(c_nl["gap_ghz"]))
        else:
            gap_vs_nlevels.append(0.0)

    step_cutoffs = [32, 64, 128, 256]
    gap_vs_nsteps: list[float] = []
    for ns in step_cutoffs:
        c_ns = bisect_floquet_crossing_in_ng(
            ng_lo, ng_hi, ref_j, ref_k, ref_nb, fr_ghz, n_levels=16, n_steps_period=ns
        )
        gap_vs_nsteps.append(float(c_ns["gap_ghz"]))

    # Typical (median over n_g) vs sampled max vs continuous worst-case max computational infidelity
    comp_infid_2d = np.maximum(infid0_2d, infid1_2d)
    comp_infid_median_ng = np.median(comp_infid_2d, axis=0)
    comp_infid_sampled_max_ng = np.max(comp_infid_2d, axis=0)
    comp_infid_ng0 = comp_infid_2d[0, :]
    comp_infid_duffing = np.maximum(duf["infid_0"], duf["infid_1"])

    save_hdf5_datasets(
        H5_PATH,
        axes={
            "n_bar": (nbar_grid, "photons"),
            "n_g": (ng_grid, "2e"),
            "n_levels_cutoff": (np.asarray(level_cutoffs, dtype=np.float64), "levels"),
            "n_steps_cutoff": (np.asarray(step_cutoffs, dtype=np.float64), "steps"),
        },
        datasets={
            "duffing_max_infidelity": (comp_infid_duffing, ("n_bar",), "probability"),
            "duffing_leak3_state1": (duf["leak3_1"], ("n_bar",), "probability"),
            "cosine_ng0_max_infidelity": (comp_infid_ng0, ("n_bar",), "probability"),
            "cosine_median_ng_max_infidelity": (comp_infid_median_ng, ("n_bar",), "probability"),
            "cosine_sampled_max_ng_infidelity": (comp_infid_sampled_max_ng, ("n_bar",), "probability"),
            "cosine_center_static_infidelity": (center_static_infid_vs_nbar, ("n_bar",), "probability"),
            "cosine_continuous_worst_infidelity": (worst_center_infid_vs_nbar, ("n_bar",), "probability"),
            "cosine_max_bisected_gap_mhz": (max_bisected_gap_mhz_vs_nbar, ("n_bar",), "MHz"),
            "cosine_infid0_2d": (infid0_2d, ("n_g", "n_bar"), "probability"),
            "cosine_infid1_2d": (infid1_2d, ("n_g", "n_bar"), "probability"),
            "cosine_p2_in_1_2d": (p2_1_2d, ("n_g", "n_bar"), "probability"),
            "cosine_leak3_in_1_2d": (leak3_1_2d, ("n_g", "n_bar"), "probability"),
            "convergence_gap_vs_nlevels_ghz": (
                np.asarray(gap_vs_nlevels, dtype=np.float64),
                ("n_levels_cutoff",),
                "GHz",
            ),
            "convergence_gap_vs_nsteps_ghz": (
                np.asarray(gap_vs_nsteps, dtype=np.float64),
                ("n_steps_cutoff",),
                "GHz",
            ),
        },
        attrs={
            "fr_ghz": fr_ghz,
            "f01_ghz": f01_ghz,
            "alpha_ghz": alpha_ghz,
            "g_n_ghz": g_n_ghz,
            "g_01_ghz": g_01_ghz,
            "ncrit_naive": ncrit_naive,
            "ncrit_01": ncrit_01,
        },
    )

    summary = {
        "wall_s": time.perf_counter() - t0,
        "fr_ghz": fr_ghz,
        "delta01_ghz": delta01_ghz,
        "ncrit_naive_gn": ncrit_naive,
        "ncrit_true_g01": ncrit_01,
        "duffing_infid_at_nbar30": float(comp_infid_duffing[nb_to_idx[30.0]]),
        "duffing_infid_at_nbar60": float(comp_infid_duffing[nb_to_idx[60.0]]),
        "duffing_leak3_at_nbar60": float(duf["leak3_1"][nb_to_idx[60.0]]),
        "cosine_ng0_crossings": ng0_crossings[:5],
        "total_bisected_crossings": len(all_crossings),
        "first_fail_by_threshold": first_fail_by_th,
        "top5_strongest_crossings_le_nbar30": sorted(
            [c for c in all_crossings if c["nbar"] <= 30.0],
            key=lambda x: -x["gap_mhz"],
        )[:5],
        "level_cutoffs": level_cutoffs,
        "gap_vs_nlevels_ghz": gap_vs_nlevels,
        "step_cutoffs": step_cutoffs,
        "gap_vs_nsteps_ghz": gap_vs_nsteps,
    }
    JSON_PATH.write_text(json.dumps(summary, indent=2))
    return summary


def make_plot() -> None:
    with h5py.File(H5_PATH, "r") as h5f:
        nbar = np.asarray(h5f["axes/n_bar"][:], dtype=np.float64)
        duf_inf = np.asarray(h5f["results/duffing_max_infidelity"][:], dtype=np.float64)
        ng0_inf = np.asarray(h5f["results/cosine_ng0_max_infidelity"][:], dtype=np.float64)
        med_inf = np.asarray(h5f["results/cosine_median_ng_max_infidelity"][:], dtype=np.float64)
        samp_inf = np.asarray(h5f["results/cosine_sampled_max_ng_infidelity"][:], dtype=np.float64)
        center_inf = np.asarray(h5f["results/cosine_center_static_infidelity"][:], dtype=np.float64)
        max_gap_mhz = np.asarray(h5f["results/cosine_max_bisected_gap_mhz"][:], dtype=np.float64)
        ncrit_01 = float(h5f.attrs["ncrit_01"])
        fr_ghz = float(h5f.attrs["fr_ghz"])

    summary = json.loads(JSON_PATH.read_text())
    c05 = summary["first_fail_by_threshold"]["0.5_MHz"]

    fig, ax = plt.subplots(figsize=(7.6, 5.0), dpi=220)

    mask_strong = max_gap_mhz >= 0.5
    mask_weak = (max_gap_mhz > 0.01) & (max_gap_mhz < 0.5)

    ax.plot(
        nbar,
        duf_inf,
        color="#2ca02c",
        ls="--",
        lw=2.1,
        label=r"Kerr–Duffing oscillator (no barrier, $n_g$-independent)",
    )
    ax.plot(
        nbar,
        ng0_inf,
        color="#1f77b4",
        lw=1.9,
        label=r"Full cosine at fixed $n_g = 0$ (band-edge & parity-restricted)",
    )
    ax.plot(
        nbar,
        med_inf,
        color="#222222",
        ls="-.",
        lw=1.7,
        label=r"Full cosine: typical ($n_g$-median off-resonant dressing)",
    )
    ax.plot(
        nbar,
        samp_inf,
        color="#ff7f0e",
        lw=1.5,
        alpha=0.88,
        label=r"Full cosine: tracked branch max ($\Delta n_g = 0.005$; swaps $\bar{n}\geq 12.5$)",
    )
    if np.any(mask_weak):
        ax.scatter(
            nbar[mask_weak],
            center_inf[mask_weak],
            s=22,
            facecolors="none",
            edgecolors="#9467bd",
            lw=1.15,
            zorder=4,
            label=r"Bisected center mixing ($\Delta_{\min}/h < 0.5$ MHz needles)",
        )
    if np.any(mask_strong):
        ax.scatter(
            nbar[mask_strong],
            center_inf[mask_strong],
            s=28,
            color="#d62728",
            marker="o",
            zorder=5,
            label=r"Bisected ionization centers ($\Delta_{\min}/h \geq 0.5$ MHz)",
        )

    ax.axvline(
        ncrit_01,
        color="#555555",
        ls=":",
        lw=1.6,
        label=f"$n_{{\\mathrm{{crit}}}}^{{(01)}} = \\Delta_{{01}}^2/(4g_{{01}}^2) = {ncrit_01:.1f}$",
    )
    if c05 is not None:
        nb_on = float(c05["nbar"])
        y_pt = float(c05["infidelity_at_center"])
        ax.axvline(nb_on, color="#d62728", ls="--", lw=1.25, alpha=0.8)
        ax.annotate(
            f"First $\\Delta_{{\\min}}/h \\geq 0.5$ MHz\n"
            f"$\\bar{{n}} = {nb_on:.1f}$ ($|{int(c05['branch_j'])}\\rangle \\leftrightarrow |{int(c05['partner_k'])}\\rangle$, "
            f"${int(c05['multiphoton_m'])}\\omega_r$,\n"
            f"$n_g^* = {c05['ng_star']:.3f}$, ${c05['gap_mhz']:.2f}$ MHz)",
            xy=(nb_on, y_pt),
            xytext=(13.5, 0.36),
            fontsize=8.1,
            color="#9e1414",
            bbox=dict(boxstyle="round,pad=0.28", fc="#fff6f6", ec="#d62728", alpha=0.95),
            arrowprops=dict(arrowstyle="->", color="#d62728", lw=1.15),
        )

    ax.set_xlim(0.0, 65.0)
    ax.set_ylim(0.0, 1.08)
    ax.set_xlabel(r"Drive photon number $\bar{n}$ (scan cap $\bar{n}_{\max} = 65$)", fontsize=10.5)
    ax.set_ylabel(r"Computational bare-state infidelity $\max_{j \in \{0,1\}} (1 - \overline{P}_j^{(j)})$", fontsize=10.2)
    ax.set_title(
        f"Duffing vs. cosine driven transmon at $f_r = {fr_ghz:.2f}$ GHz ($g_n/2\\pi = 0.10$ GHz)",
        fontsize=10.5,
        pad=8,
    )
    ax.legend(loc="upper right", bbox_to_anchor=(0.98, 0.945), fontsize=7.2, framealpha=0.95)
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
        print("=== STUDY 02 SUMMARY: DUFFING VS COSINE BREAKDOWN (float64) ===")
        print(
            f"Scope: f_r = {s['fr_ghz']:.4f} GHz, Delta_01/2pi = {s['delta01_ghz']:.6f} GHz, "
            f"n_bar in [0, 65], continuous n_g in [0, 0.5]"
        )
        print(
            f"Critical photon scales: n_crit^(01) = {s['ncrit_true_g01']:.4f} (using transition g_01), "
            f"naive n_crit = {s['ncrit_naive_gn']:.4f} (using charge-op g_n)"
        )
        print(
            f"Kerr-Duffing infidelity: {s['duffing_infid_at_nbar30']:.6f} at n_bar=30, "
            f"{s['duffing_infid_at_nbar60']:.6f} at n_bar=60 (P_>=3 = {s['duffing_leak3_at_nbar60']:.6e})"
        )
        print(f"Fixed n_g=0 bisected crossings (gap >= 0.01 MHz): {json.dumps(s['cosine_ng0_crossings'])}")
        print(f"Continuous n_g in [0, 0.5] first failure by gap threshold: {json.dumps(s['first_fail_by_threshold'])}")
        print(f"Top-5 strongest crossings for n_bar <= 30: {json.dumps(s['top5_strongest_crossings_le_nbar30'])}")
        print(f"Convergence gap vs n_levels {s['level_cutoffs']}: {s['gap_vs_nlevels_ghz']}")
        print(f"Convergence gap vs n_steps {s['step_cutoffs']}: {s['gap_vs_nsteps_ghz']}")

    make_plot()
    print(f"Saved figure: {FIG_PATH}")


if __name__ == "__main__":
    main()
