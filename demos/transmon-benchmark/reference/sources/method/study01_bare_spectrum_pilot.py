"""Study 01 & Pilot Timing: Bare Transmon Spectrum, Charge Dispersion, and Solver Benchmarks.

Computes exact Cooper-pair charge-basis transmon energy bands E_k(n_g)/h, charge dispersions
epsilon_k/h, maximum interior slopes |dE_k/dn_g|/h, charge-vs-transition coupling ratios,
analytical vs Floquet vs quantized ED limiting-case checks, and pilot wall-clock timings.
Supports --plot-only to regenerate the single-panel figure from runs/study01_bare_spectrum.h5.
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

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import solve_ivp

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transmon_physics import (  # noqa: E402
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    TWO_PI,
    bisect_quantized_crossing_in_ng,
    floquet_sweep_nbar_at_ng,
    get_max_workers,
    perturbative_chi_ghz,
    resolve_charge_coupling_ghz,
    save_hdf5_datasets,
    solve_bare_transmon,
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

H5_PATH = Path("runs/study01_bare_spectrum.h5")
FIG_PATH = Path("runs/fig_c01_bare_charge_dispersion.png")
JSON_PATH = Path("runs/study01_summary.json")


def _pilot_floquet_worker(ng_val: float) -> float:
    nbar_grid = np.linspace(0.0, 50.0, 101, dtype=np.float64)
    res = floquet_sweep_nbar_at_ng(
        ng=ng_val,
        fr_ghz=7.0,
        nbar_grid=nbar_grid,
        g_n_ghz=G_DEFAULT_GHZ,
        n_charge=45,
        n_levels=16,
        n_steps_period=128,
    )
    return float(np.min(res["min_mod_gap_ghz"]))


def _pilot_quantized_worker(ng_val: float) -> float:
    res = solve_quantized_ladder_at_ng(
        ng=ng_val,
        fr_ghz=7.0,
        n_scan=45,
        g_n_ghz=G_DEFAULT_GHZ,
        n_charge=45,
        n_t=14,
        n_phot=100,
    )
    return float(res["chi1_n_ghz"][0])


def run_simulation() -> dict[str, object]:
    t_start = time.perf_counter()
    n_workers = get_max_workers()

    n_levels = 12
    ng_grid = np.linspace(0.0, 0.5, 501, dtype=np.float64)
    cutoffs = [8, 10, 12, 16, 25, 45]

    # 1. Charge-basis truncation convergence ladder across cutoffs
    disp_ladder: dict[int, np.ndarray] = {}
    band_top_ladder: dict[int, np.ndarray] = {}
    for nc in cutoffs:
        b0 = solve_bare_transmon(0.0, n_charge=nc, n_levels=n_levels)
        b5 = solve_bare_transmon(0.5, n_charge=nc, n_levels=n_levels)
        disp_ladder[nc] = np.abs(b5.evals_ghz - b0.evals_ghz)
        band_top_ladder[nc] = b5.evals_ghz - b0.evals_ghz[0]

    # Primary dense n_g sweep at n_charge = 45
    evals_ng = np.zeros((ng_grid.size, n_levels), dtype=np.float64)
    n01_ng = np.zeros(ng_grid.size, dtype=np.float64)
    n12_ng = np.zeros(ng_grid.size, dtype=np.float64)
    for i, ng_val in enumerate(ng_grid):
        b = solve_bare_transmon(float(ng_val), n_charge=45, n_levels=n_levels)
        evals_ng[i] = b.evals_ghz
        n01_ng[i] = np.abs(b.n_op_eig[0, 1])
        n12_ng[i] = np.abs(b.n_op_eig[1, 2])

    e0_ref = float(evals_ng[0, 0])
    bands_rel_ghz = evals_ng - e0_ref
    barrier_top_rel_ghz = float(EJ_DEFAULT_GHZ - e0_ref)  # +E_J relative to E_0(0)
    well_min_rel_ghz = float(-EJ_DEFAULT_GHZ - e0_ref)    # -E_J relative to E_0(0)

    # Interior derivative |dE_k / dn_g| across n_g in (0, 0.5)
    d_evals_dng = np.gradient(evals_ng, ng_grid, axis=0)
    max_slope_ghz_per_e = np.max(np.abs(d_evals_dng), axis=0)
    charge_disp_ghz = np.abs(evals_ng[-1] - evals_ng[0])

    # Verify strict monotonicity (interior extrema check: min/max over full grid == endpoints)
    endpoint_span = np.abs(evals_ng[-1] - evals_ng[0])
    full_grid_span = np.max(evals_ng, axis=0) - np.min(evals_ng, axis=0)
    interior_monotonic_defect_ghz = float(np.max(np.abs(full_grid_span - endpoint_span)))

    # Coupling convention distinction: charge-operator coefficient g_n vs transition coupling g_01
    g_n_modeA, g_01_modeA, abs_n01 = resolve_charge_coupling_ghz(
        G_DEFAULT_GHZ, coupling_mode="charge_operator", n_charge=45
    )
    g_n_modeB, g_01_modeB, _ = resolve_charge_coupling_ghz(
        G_DEFAULT_GHZ, coupling_mode="transition_01", n_charge=45
    )
    n_zpf_harmonic = float((EJ_DEFAULT_GHZ / (32.0 * EC_DEFAULT_GHZ)) ** 0.25)

    f01_ng0 = float(evals_ng[0, 1] - evals_ng[0, 0])
    f12_ng0 = float(evals_ng[0, 2] - evals_ng[0, 1])
    f23_ng0 = float(evals_ng[0, 3] - evals_ng[0, 2])
    f34_ng0 = float(evals_ng[0, 4] - evals_ng[0, 3])
    alpha_ghz = float(f12_ng0 - f01_ng0)

    # 2. Limiting-case & solver cross-checks at benchmark f_r = 7.0 GHz, n_g = 0.25
    fr_test = 7.0
    ng_test = 0.25
    bare_test = solve_bare_transmon(ng_test, n_charge=45, n_levels=16)

    # Zero-coupling check (g_n = 0)
    q_zero = solve_quantized_ladder_at_ng(ng_test, fr_test, n_scan=10, g_n_ghz=0.0, n_t=12, n_phot=20)
    zero_coup_err_ghz = float(np.max(np.abs(q_zero["chi1_n_ghz"])))

    # Analytical perturbative chi (full counter-rotating vs RWA) vs Floquet d(Delta eps)/dnbar vs Quantized ED
    chi_pert_full, lamb_pert_full, _ = perturbative_chi_ghz(
        fr_test, bare_test, g_n_ghz=G_DEFAULT_GHZ, include_counter_rotating=True
    )
    chi_pert_rwa, lamb_pert_rwa, _ = perturbative_chi_ghz(
        fr_test, bare_test, g_n_ghz=G_DEFAULT_GHZ, include_counter_rotating=False
    )

    nbar_tiny = np.array([0.0, 1e-4, 2e-4], dtype=np.float64)
    fl_tiny = floquet_sweep_nbar_at_ng(
        ng_test, fr_test, nbar_tiny, g_n_ghz=G_DEFAULT_GHZ, n_levels=16, n_steps_period=128
    )
    eps01_tiny = fl_tiny["quasi_unwrapped_ghz"][:, 1] - fl_tiny["quasi_unwrapped_ghz"][:, 0]
    chi_floquet_slope = float((eps01_tiny[1] - eps01_tiny[0]) / nbar_tiny[1])
    pert_vs_floquet_diff_ghz = float(abs(chi_floquet_slope - chi_pert_full))

    # Cross-check CF4 Floquet propagator at strong drive nbar = 25.0 against DOP853 ODE solver!
    nbar_ode = 25.0
    fl_strong = floquet_sweep_nbar_at_ng(
        ng_test,
        fr_test,
        np.array([0.0, nbar_ode], dtype=np.float64),
        g_n_ghz=G_DEFAULT_GHZ,
        n_levels=12,
        n_steps_period=128,
    )
    b12 = solve_bare_transmon(ng_test, n_charge=45, n_levels=12)
    d12 = np.diag((b12.evals_ghz - b12.evals_ghz[0]) / fr_test)
    v12 = (2.0 * G_DEFAULT_GHZ * np.sqrt(nbar_ode) / fr_test) * b12.n_op_eig

    def _ode_rhs(theta: float, y_flat: np.ndarray) -> np.ndarray:
        u_mat = y_flat.reshape(12, 12)
        h_th = d12 + np.cos(theta) * v12
        return (-1j * (h_th @ u_mat)).ravel()

    sol = solve_ivp(
        _ode_rhs,
        (0.0, TWO_PI),
        np.eye(12, dtype=np.complex128).ravel(),
        method="DOP853",
        rtol=1e-12,
        atol=1e-14,
    )
    u_dop = sol.y[:, -1].reshape(12, 12)
    eig_dop = np.linalg.eigvals(u_dop)
    quasi_dop_sorted = np.sort((np.angle(eig_dop.conj()) / TWO_PI) * fr_test)
    quasi_cf4_sorted = np.sort(fl_strong["quasi_mod_ghz"][1])
    cf4_vs_dop853_max_err_ghz = float(np.max(np.abs(quasi_cf4_sorted - quasi_dop_sorted)))

    q_full = solve_quantized_ladder_at_ng(
        ng_test, fr_test, n_scan=10, g_n_ghz=G_DEFAULT_GHZ, n_t=16, n_phot=60
    )
    chi_quant_n0 = float(q_full["chi1_n_ghz"][0])
    lamb_quant_n0 = float(q_full["lamb0_ghz"])

    # 3. Pilot Wall-Clock Timing on assigned CPU cores
    ng_bench = np.linspace(0.0, 0.5, 28, dtype=np.float64)
    t_fl0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        list(pool.map(_pilot_floquet_worker, [float(x) for x in ng_bench]))
    t_fl_28 = time.perf_counter() - t_fl0
    floquet_rate_curves_per_sec = 28.0 / max(t_fl_28, 1e-9)

    ng_q_bench = np.linspace(0.0, 0.5, 14, dtype=np.float64)
    t_q0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        list(pool.map(_pilot_quantized_worker, [float(x) for x in ng_q_bench]))
    t_q_14 = time.perf_counter() - t_q0
    quant_rate_solves_per_sec = 14.0 / max(t_q_14, 1e-9)

    # Test deterministic crossing bisection timing
    q_a = solve_quantized_ladder_at_ng(0.10, 7.0, n_scan=30, n_t=14, n_phot=90)
    q_b = solve_quantized_ladder_at_ng(0.12, 7.0, n_scan=30, n_t=14, n_phot=90)
    t_bis0 = time.perf_counter()
    rank_test = int(q_a["ladder_idx"][1, 15])
    _ = bisect_quantized_crossing_in_ng(
        0.10, 0.12, max(0, rank_test - 1), max(1, rank_test), 1, 15, 7.0, n_t=14, n_phot=90
    )
    t_bisect_single = time.perf_counter() - t_bis0

    # Save float64 HDF5 with dimension scales
    level_axis = np.arange(n_levels, dtype=np.float64)
    cutoff_axis = np.asarray(cutoffs, dtype=np.float64)
    ladder_disp_arr = np.vstack([disp_ladder[nc] for nc in cutoffs])
    ladder_top_arr = np.vstack([band_top_ladder[nc] for nc in cutoffs])

    save_hdf5_datasets(
        H5_PATH,
        axes={
            "n_g": (ng_grid, "2e"),
            "level_k": (level_axis, "dimensionless"),
            "n_charge_cutoff": (cutoff_axis, "Cooper_pairs"),
        },
        datasets={
            "energy_bands_rel_ghz": (bands_rel_ghz, ("n_g", "level_k"), "GHz"),
            "energy_bands_abs_ghz": (evals_ng, ("n_g", "level_k"), "GHz"),
            "d_energy_d_ng_ghz": (d_evals_dng, ("n_g", "level_k"), "GHz_per_2e"),
            "charge_dispersion_ghz": (charge_disp_ghz, ("level_k",), "GHz"),
            "max_charge_slope_ghz": (max_slope_ghz_per_e, ("level_k",), "GHz_per_2e"),
            "abs_n01_vs_ng": (n01_ng, ("n_g",), "dimensionless"),
            "abs_n12_vs_ng": (n12_ng, ("n_g",), "dimensionless"),
            "convergence_dispersion_ghz": (
                ladder_disp_arr,
                ("n_charge_cutoff", "level_k"),
                "GHz",
            ),
            "convergence_band_top_ghz": (
                ladder_top_arr,
                ("n_charge_cutoff", "level_k"),
                "GHz",
            ),
        },
        attrs={
            "ej_ghz": EJ_DEFAULT_GHZ,
            "ec_ghz": EC_DEFAULT_GHZ,
            "ej_over_ec": EJ_DEFAULT_GHZ / EC_DEFAULT_GHZ,
            "g_charge_ghz": g_n_modeA,
            "g_01_ghz_when_gn_0p10": g_01_modeA,
            "g_n_ghz_when_g01_0p10": g_n_modeB,
            "abs_n01_ng0": abs_n01,
            "barrier_top_rel_ghz": barrier_top_rel_ghz,
            "well_min_rel_ghz": well_min_rel_ghz,
        },
    )

    total_wall_s = time.perf_counter() - t_start
    summary = {
        "cpu_workers": n_workers,
        "total_wall_s": total_wall_s,
        "ej_ghz": EJ_DEFAULT_GHZ,
        "ec_ghz": EC_DEFAULT_GHZ,
        "plasma_freq_ghz": float(np.sqrt(8.0 * EJ_DEFAULT_GHZ * EC_DEFAULT_GHZ)),
        "f01_ng0_ghz": f01_ng0,
        "f12_ng0_ghz": f12_ng0,
        "f23_ng0_ghz": f23_ng0,
        "f34_ng0_ghz": f34_ng0,
        "anharmonicity_alpha_ghz": alpha_ghz,
        "barrier_top_rel_e0_ghz": barrier_top_rel_ghz,
        "abs_n01_ng0": abs_n01,
        "abs_n01_sq_ng0": float(abs_n01 ** 2),
        "n_zpf_harmonic": n_zpf_harmonic,
        "g_n_modeA_ghz": g_n_modeA,
        "g_01_modeA_ghz": g_01_modeA,
        "g_n_modeB_ghz": g_n_modeB,
        "g_01_modeB_ghz": g_01_modeB,
        "charge_dispersion_ghz_by_k": [float(x) for x in charge_disp_ghz],
        "max_charge_slope_ghz_by_k": [float(x) for x in max_slope_ghz_per_e],
        "interior_monotonic_defect_ghz": interior_monotonic_defect_ghz,
        "zero_coup_err_ghz": zero_coup_err_ghz,
        "chi_pert_full_7ghz_mhz": chi_pert_full * 1e3,
        "chi_pert_rwa_7ghz_mhz": chi_pert_rwa * 1e3,
        "chi_floquet_slope_7ghz_mhz": chi_floquet_slope * 1e3,
        "chi_quant_n0_7ghz_mhz": chi_quant_n0 * 1e3,
        "lamb_pert_full_7ghz_mhz": lamb_pert_full * 1e3,
        "lamb_quant_n0_7ghz_mhz": lamb_quant_n0 * 1e3,
        "pert_vs_floquet_diff_ghz": pert_vs_floquet_diff_ghz,
        "cf4_vs_dop853_max_err_ghz": cf4_vs_dop853_max_err_ghz,
        "convergence_cutoffs": cutoffs,
        "convergence_k8_disp_ghz": [float(disp_ladder[nc][8]) for nc in cutoffs],
        "convergence_k10_band_top_ghz": [float(band_top_ladder[nc][10]) for nc in cutoffs],
        "pilot_floquet_101nbar_curves_per_sec": floquet_rate_curves_per_sec,
        "pilot_quantized_14x100_solves_per_sec": quant_rate_solves_per_sec,
        "pilot_bisect_single_sec": t_bisect_single,
    }
    JSON_PATH.write_text(json.dumps(summary, indent=2))
    return summary


def make_plot() -> None:
    with h5py.File(H5_PATH, "r") as h5f:
        ng_grid = np.asarray(h5f["axes/n_g"][:], dtype=np.float64)
        bands_rel = np.asarray(h5f["results/energy_bands_rel_ghz"][:], dtype=np.float64)
        disp_ghz = np.asarray(h5f["results/charge_dispersion_ghz"][:], dtype=np.float64)
        barrier_top = float(h5f.attrs["barrier_top_rel_ghz"])

    fig, ax = plt.subplots(figsize=(7.5, 5.0), dpi=220)
    high_colors = ["#008080", "#1b9e77", "#2b8cbe", "#7570b3"]  # k = 5, 6, 7, 8 (high contrast)
    n_plot = 9  # levels k = 0..8

    for k in range(n_plot):
        if k in (0, 1):
            color = "#1f4e79"
        elif k in (2, 3, 4):
            color = "#b85d00"
        else:
            color = high_colors[k - 5]
        lw = 2.2 if k in (0, 1) else 1.8
        ax.plot(ng_grid, bands_rel[:, k], color=color, lw=lw)

        # Format charge dispersion label cleanly on right side without overlap
        eps_g = float(disp_ghz[k])
        if eps_g < 1e-3:
            disp_txt = f"$k={k}$: $\\epsilon_{k}/h = {eps_g * 1e6:.2f}$ kHz"
        elif eps_g < 1.0:
            disp_txt = f"$k={k}$: $\\epsilon_{k}/h = {eps_g * 1e3:.1f}$ MHz"
        else:
            disp_txt = f"$k={k}$: $\\epsilon_{k}/h = {eps_g:.2f}$ GHz"

        y_right = float(bands_rel[-1, k])
        # Separate adjacent band endpoints cleanly around n_g = 0.5 zone boundary
        y_offset = 0.0
        if k == 5:
            y_offset = -0.65
        elif k == 6:
            y_offset = -0.75
        elif k == 7:
            y_offset = 0.85
        elif k == 8:
            y_offset = 0.35
        ax.text(
            0.508,
            y_right + y_offset,
            disp_txt,
            fontsize=8.3,
            va="center",
            ha="left",
            color=color,
            fontweight="bold" if k in (0, 1, 5, 6) else "normal",
        )

    ax.axhline(
        barrier_top,
        color="#c00000",
        ls="--",
        lw=1.4,
        label=f"Cosine barrier top $(E_J - E_0)/h = {barrier_top:.2f}$ GHz ($2E_J/h = 28.0$ GHz)",
    )
    ax.axhspan(barrier_top, 45.0, color="#fde9e8", alpha=0.38, zorder=0)

    ax.set_xlim(0.0, 0.72)
    ax.set_ylim(-1.2, 44.5)
    ax.set_xticks([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
    ax.axvline(0.5, color="#888888", ls=":", lw=0.9)
    ax.set_xlabel(r"Offset charge $n_g$ (Cooper pairs, $2e$)", fontsize=10.5)
    ax.set_ylabel(r"Bare excitation energy $[E_k(n_g) - E_0(0)] / h$ (GHz)", fontsize=10.5)
    ax.set_title(
        r"Transmon bands ($E_J/h = 14.0$ GHz, $E_C/h = 0.28$ GHz, $E_J/E_C = 50$): barrier-top dispersion",
        fontsize=10.5,
        pad=9,
    )
    ax.legend(loc="upper left", fontsize=8.4, framealpha=0.92)
    ax.grid(True, which="major", alpha=0.25)
    fig.tight_layout()
    FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_PATH, dpi=220)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot-only", action="store_true", help="Regenerate plot from existing HDF5.")
    args = parser.parse_args()

    if not args.plot_only:
        summary = run_simulation()
        print("=== STUDY 01 & PILOT TIMING SUMMARY (float64) ===")
        print(f"Scope: E_J/h = {summary['ej_ghz']:.4f} GHz, E_C/h = {summary['ec_ghz']:.4f} GHz (E_J/E_C = 50), n_g in [0, 0.5]")
        print(
            f"Bare transitions at n_g=0: f_01 = {summary['f01_ng0_ghz']:.6f} GHz, "
            f"f_12 = {summary['f12_ng0_ghz']:.6f} GHz, alpha/2pi = {summary['anharmonicity_alpha_ghz']*1e3:.3f} MHz"
        )
        print(
            f"Higher transitions at n_g=0: f_23 = {summary['f23_ng0_ghz']:.6f} GHz, "
            f"f_34 = {summary['f34_ng0_ghz']:.6f} GHz; cosine barrier top (E_J - E_0)/h = {summary['barrier_top_rel_e0_ghz']:.6f} GHz"
        )
        print(
            f"Charge matrix element |<1|n|0>|(n_g=0) = {summary['abs_n01_ng0']:.9f} "
            f"(|<1|n|0>|^2 = {summary['abs_n01_sq_ng0']:.9f}, harmonic n_zpf = {summary['n_zpf_harmonic']:.9f})"
        )
        print(
            f"Coupling distinction: if g_n/2pi = 0.100000 GHz => g_01/2pi = {summary['g_01_modeA_ghz']:.6f} GHz; "
            f"if g_01/2pi = 0.100000 GHz => g_n/2pi = {summary['g_n_modeB_ghz']:.6f} GHz"
        )
        for k_idx, (eps_v, sl_v) in enumerate(
            zip(summary["charge_dispersion_ghz_by_k"], summary["max_charge_slope_ghz_by_k"])
        ):
            print(
                f"  Band k={k_idx:2d}: epsilon_k/h = {eps_v:.9e} GHz ({eps_v*1e3:.6f} MHz), "
                f"max_{'{n_g in [0,0.5]}'} |dE_k/dn_g|/h = {sl_v:.6f} GHz/(2e)"
            )
        print(f"Interior monotonicity defect max|span_grid - span_endpoints| = {summary['interior_monotonic_defect_ghz']:.3e} GHz")
        print(
            f"Sanity checks (f_r=7.0 GHz, n_g=0.25): zero_coup_err = {summary['zero_coup_err_ghz']:.3e} GHz, "
            f"|chi_pert_full - chi_floquet_slope| = {summary['pert_vs_floquet_diff_ghz']:.3e} GHz, "
            f"CF4_vs_DOP853_err = {summary['cf4_vs_dop853_max_err_ghz']:.3e} GHz"
        )
        print(
            f"Dispersive shift comparison at f_r=7.0 GHz, n_g=0.25: "
            f"chi_pert_RWA = {summary['chi_pert_rwa_7ghz_mhz']:.4f} MHz, "
            f"chi_pert_full = {summary['chi_pert_full_7ghz_mhz']:.4f} MHz, "
            f"chi_Floquet(0) = {summary['chi_floquet_slope_7ghz_mhz']:.4f} MHz, "
            f"chi_quantized_ED(n=0) = {summary['chi_quant_n0_7ghz_mhz']:.4f} MHz"
        )
        print(
            f"Pilot throughput ({summary['cpu_workers']} cores): "
            f"Floquet(101 nbar) = {summary['pilot_floquet_101nbar_curves_per_sec']:.1f} curves/s, "
            f"QuantizedED(14x100) = {summary['pilot_quantized_14x100_solves_per_sec']:.1f} solves/s, "
            f"Single crossing bisection = {summary['pilot_bisect_single_sec']*1e3:.1f} ms"
        )

    make_plot()
    print(f"Saved figure: {FIG_PATH}")


if __name__ == "__main__":
    main()
