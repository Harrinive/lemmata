"""Stage 4: Charge-robust readout operating window over resonator frequency omega_r and n_bar.

Maps the transmon readout design space across both blue-detuned (omega_r/2pi in [6.0, 8.4] GHz)
and red-detuned (omega_r/2pi in [3.2, 4.6] GHz) bands using full quantized transmon-resonator
exact diagonalization and maximum-overlap branch tracking across n_g in [0, 0.5].

For each resonator frequency omega_r, evaluates:
  - Textbook critical photon number n_crit = Delta^2 / (4 g^2)
  - Fixed n_g=0 ionization ceiling vs worst-case charge-robust ceiling min_{n_g} n_ion(omega_r, n_g)
  - Conservative MIST-free safe ceiling min_{n_g} n_safe(omega_r, n_g) (P_{>=5} < 0.05 and Delta N_t < 0.5)
  - Exact nonlinear dispersive shift |chi_01(omega_r, n)| and closed-system matched-kappa
    readout speed figure of merit Gamma_meas^opt = |chi_bar_01| * n_safe.

Performs dense 21-point n_g, +/-50 MHz frequency tolerance, and multi-cutoff (N_t, N_r)
convergence verification at the identified optimal operating window(s).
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

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# Prevent BLAS thread oversubscription across worker processes
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from stage2_model_comparison import (
    E_C_GHZ,
    E_J_GHZ,
    G_01_GHZ,
    bare_transmon_eigensystem,
    first_threshold_crossing,
    run_quantized_branch_analysis,
)


WR_RED_GRID = np.round(np.linspace(3.2, 4.6, 8), 4)     # 0.20 GHz spacing
WR_BLUE_GRID = np.round(np.linspace(6.0, 8.4, 25), 4)   # 0.10 GHz spacing
NG_SWEEP_GRID = np.linspace(0.0, 0.5, 9)                # 9 slices across [0, 0.5]
N_T_SCAN = 16
N_MAX_CAP = 100
N_R_BUFFER = 25
CONV_OPT_LADDER = [(16, 125), (20, 145), (24, 165)]
MAX_WORKERS = 6


def eval_single_point(
    omega_r: float,
    e_q: np.ndarray,
    n_eig: np.ndarray,
    g_charge: float,
    n_max_track: int,
    n_r: int,
) -> dict[str, float | np.ndarray]:
    """Run quantized branch tracking at one (omega_r, n_g) and extract thresholds & chi."""
    res = run_quantized_branch_analysis(e_q, n_eig, omega_r, g_charge, n_r, n_max_track, n_branches=2)
    n_grid = np.arange(n_max_track + 1, dtype=np.float64)
    nt = res["nt_branch"]
    p_high = res["p_high_branch"]

    dnt0 = nt[0] - 0.0
    dnt1 = nt[1] - 1.0
    n_ion0 = first_threshold_crossing(n_grid, dnt0, 1.0)
    n_ion1 = first_threshold_crossing(n_grid, dnt1, 1.0)
    n_safe0 = first_threshold_crossing(n_grid, np.maximum(dnt0 / 0.5, p_high[0] / 0.05), 1.0)
    n_safe1 = first_threshold_crossing(n_grid, np.maximum(dnt1 / 0.5, p_high[1] / 0.05), 1.0)

    n_ion_min = min(
        n_ion0 if np.isfinite(n_ion0) else float(n_max_track),
        n_ion1 if np.isfinite(n_ion1) else float(n_max_track),
    )
    n_safe_min = min(
        n_safe0 if np.isfinite(n_safe0) else float(n_max_track),
        n_safe1 if np.isfinite(n_safe1) else float(n_max_track),
    )
    return {
        "n_ion0": n_ion0,
        "n_ion1": n_ion1,
        "n_ion_min": n_ion_min,
        "n_safe0": n_safe0,
        "n_safe1": n_safe1,
        "n_safe_min": n_safe_min,
        "chi0_GHz": float(res["chi_01"][0]),
        "chi_arr": res["chi_01"],
        "herm_err": float(res["herm_err"]),
    }


def _worker_scan_wr(args: tuple[float, float, float, int, int, list[float], int]) -> dict:
    """Evaluate all n_g slices for a single resonator frequency omega_r in a worker process."""
    wr, w01, g_charge, n_max_w, n_r_w, ng_list, n_t = args
    n_ng = len(ng_list)
    n_ion_row = np.zeros(n_ng, dtype=np.float64)
    n_ion0_row = np.zeros(n_ng, dtype=np.float64)
    n_ion1_row = np.zeros(n_ng, dtype=np.float64)
    n_safe_row = np.zeros(n_ng, dtype=np.float64)
    chi0 = 0.0
    chi_ng0_curve = None
    max_herr = 0.0

    for j_ng, ng in enumerate(ng_list):
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, float(ng), n_t)
        out = eval_single_point(wr, e_q, n_eig, g_charge, n_max_w, n_r_w)
        max_herr = max(max_herr, float(out["herm_err"]))
        n_ion_row[j_ng] = float(out["n_ion_min"])
        n_ion0_row[j_ng] = float(out["n_ion0"])
        n_ion1_row[j_ng] = float(out["n_ion1"])
        n_safe_row[j_ng] = float(out["n_safe_min"])
        if j_ng == 0:
            chi0 = float(out["chi0_GHz"])
            chi_ng0_curve = np.asarray(out["chi_arr"], dtype=np.float64)

    n_safe_worst = int(max(1, np.floor(np.min(n_safe_row))))
    n_safe_ng0 = int(max(1, np.floor(n_safe_row[0])))
    assert chi_ng0_curve is not None
    chi_eff_safe = float(abs(np.mean(chi_ng0_curve[:n_safe_worst])))
    chi_eff_ng0 = float(abs(np.mean(chi_ng0_curve[:n_safe_ng0])))
    return {
        "wr": wr,
        "n_max_w": n_max_w,
        "n_ion_row": n_ion_row,
        "n_ion0_row": n_ion0_row,
        "n_ion1_row": n_ion1_row,
        "n_safe_row": n_safe_row,
        "chi0": chi0,
        "chi_eff_safe": chi_eff_safe,
        "chi_eff_ng0": chi_eff_ng0,
        "gamma_opt_safe": chi_eff_safe * float(np.min(n_safe_row)) * 1e3,
        "gamma_opt_ng0": chi_eff_ng0 * float(n_safe_row[0]) * 1e3,
        "max_herr": max_herr,
    }


def _worker_single_ng(args: tuple[float, float, float, int, int, int]) -> tuple[float, float, float, float, float]:
    """Evaluate one (omega_r, n_g) point for dense validation."""
    wr, ng, g_charge, n_t, n_max_track, n_r = args
    e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, float(ng), n_t)
    out = eval_single_point(wr, e_q, n_eig, g_charge, n_max_track, n_r)
    return (
        float(out["n_safe_min"]),
        float(out["n_ion_min"]),
        float(out["chi0_GHz"]),
        float(out["herm_err"]),
        float(ng),
    )


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    e_ref, n_ref = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, 0.0, 24)
    w01 = float(e_ref[1] - e_ref[0])
    n01 = float(abs(n_ref[1, 0]))
    g_charge = G_01_GHZ / n01

    wr_all = np.concatenate([WR_RED_GRID, WR_BLUE_GRID])
    n_wr = wr_all.size
    n_ng = NG_SWEEP_GRID.size

    n_crit_arr = np.zeros(n_wr, dtype=np.float64)
    n_track_arr = np.zeros(n_wr, dtype=np.int64)
    tasks = []
    for i_w, wr in enumerate(wr_all):
        delta = w01 - float(wr)
        ncrit = float(delta ** 2 / (4.0 * G_01_GHZ ** 2))
        n_crit_arr[i_w] = ncrit
        n_max_w = int(min(N_MAX_CAP, max(35, int(np.ceil(1.25 * ncrit)))))
        n_track_arr[i_w] = n_max_w
        tasks.append((float(wr), w01, g_charge, n_max_w, n_max_w + N_R_BUFFER, NG_SWEEP_GRID.tolist(), N_T_SCAN))

    n_ion_mat = np.full((n_wr, n_ng), np.nan, dtype=np.float64)
    n_ion0_mat = np.full((n_wr, n_ng), np.nan, dtype=np.float64)
    n_ion1_mat = np.full((n_wr, n_ng), np.nan, dtype=np.float64)
    n_safe_mat = np.full((n_wr, n_ng), np.nan, dtype=np.float64)
    chi0_arr = np.zeros(n_wr, dtype=np.float64)
    chi_eff_safe_arr = np.zeros(n_wr, dtype=np.float64)
    chi_eff_ng0_arr = np.zeros(n_wr, dtype=np.float64)
    gamma_opt_safe_arr = np.zeros(n_wr, dtype=np.float64)
    gamma_opt_ng0_arr = np.zeros(n_wr, dtype=np.float64)

    total_steps = n_wr + 2 + len(CONV_OPT_LADDER) + 1
    step_i = 0
    max_herm_err = 0.0

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for i_w, res in enumerate(ex.map(_worker_scan_wr, tasks)):
            step_i += 1
            print(
                f"[{step_i}/{total_steps}] Scanned omega_r/2pi={res['wr']:.2f} GHz "
                f"(n_safe_min={np.min(res['n_safe_row']):.0f}, Gamma_opt={res['gamma_opt_safe']:.1f} MHz)",
                flush=True,
            )
            max_herm_err = max(max_herm_err, float(res["max_herr"]))
            n_ion_mat[i_w] = res["n_ion_row"]
            n_ion0_mat[i_w] = res["n_ion0_row"]
            n_ion1_mat[i_w] = res["n_ion1_row"]
            n_safe_mat[i_w] = res["n_safe_row"]
            chi0_arr[i_w] = res["chi0"]
            chi_eff_safe_arr[i_w] = res["chi_eff_safe"]
            chi_eff_ng0_arr[i_w] = res["chi_eff_ng0"]
            gamma_opt_safe_arr[i_w] = res["gamma_opt_safe"]
            gamma_opt_ng0_arr[i_w] = res["gamma_opt_ng0"]

    blue_mask = wr_all > w01
    blue_indices = np.where(blue_mask)[0]
    best_blue_idx = int(blue_indices[np.argmax(gamma_opt_safe_arr[blue_indices])])
    wr_opt_blue = float(wr_all[best_blue_idx])

    red_indices = np.where(~blue_mask)[0]
    best_red_idx = int(red_indices[np.argmax(gamma_opt_safe_arr[red_indices])])
    wr_opt_red = float(wr_all[best_red_idx])

    # Dense 21-point n_g audit at optimal blue-detuned frequency
    step_i += 1
    print(f"[{step_i}/{total_steps}] Dense 21-point n_g audit at optimal omega_r/2pi={wr_opt_blue:.2f} GHz", flush=True)
    ng_dense = np.linspace(0.0, 0.5, 21)
    n_max_opt = int(n_track_arr[best_blue_idx])
    dense_tasks = [(wr_opt_blue, float(ng), g_charge, 20, n_max_opt, n_max_opt + 25) for ng in ng_dense]
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as ex:
        dense_out = list(ex.map(_worker_single_ng, dense_tasks))
    n_safe_dense = np.array([x[0] for x in dense_out], dtype=np.float64)
    n_ion_dense = np.array([x[1] for x in dense_out], dtype=np.float64)
    max_herm_err = max(max_herm_err, max(x[3] for x in dense_out))

    # +/-50 MHz neighborhood robustness audit around wr_opt_blue
    step_i += 1
    wr_neighbors = [round(wr_opt_blue - 0.05, 3), round(wr_opt_blue + 0.05, 3)]
    print(f"[{step_i}/{total_steps}] Checking +/-50 MHz tolerance around {wr_opt_blue:.2f} GHz", flush=True)
    neighbor_audit = {}
    ng_nb = np.linspace(0.0, 0.5, 11)
    for wr_nb in wr_neighbors:
        nb_tasks = [(wr_nb, float(ng), g_charge, 18, n_max_opt, n_max_opt + 25) for ng in ng_nb]
        with ProcessPoolExecutor(max_workers=MAX_WORKERS) as ex:
            nb_out = list(ex.map(_worker_single_ng, nb_tasks))
        neighbor_audit[f"{wr_nb:.2f}"] = {
            "n_safe_min": float(min(x[0] for x in nb_out)),
            "n_ion_min": float(min(x[1] for x in nb_out)),
        }

    # Multi-cutoff convergence at worst-case n_g of wr_opt_blue
    worst_ng_opt = float(ng_dense[int(np.argmin(n_safe_dense))])
    conv_opt_nsafe: list[float] = []
    conv_opt_nion: list[float] = []
    conv_opt_chi0: list[float] = []
    for n_t_c, n_r_c in CONV_OPT_LADDER:
        step_i += 1
        print(f"[{step_i}/{total_steps}] Multi-cutoff convergence at {wr_opt_blue:.2f} GHz, n_g={worst_ng_opt:.3f} (N_t={n_t_c}, N_r={n_r_c})", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, worst_ng_opt, n_t_c)
        out = eval_single_point(wr_opt_blue, e_q, n_eig, g_charge, n_max_opt, n_r_c)
        max_herm_err = max(max_herm_err, float(out["herm_err"]))
        conv_opt_nsafe.append(float(out["n_safe_min"]))
        conv_opt_nion.append(float(out["n_ion_min"]))
        conv_opt_chi0.append(float(out["chi0_GHz"]))

    step_i += 1
    print(f"[{step_i}/{total_steps}] Saving HDF5 datasets and operating-window figure", flush=True)

    n_ion_worst_arr = np.min(n_ion_mat, axis=1)
    n_ion_ng0_arr = n_ion_mat[:, 0]
    n_safe_worst_arr = np.min(n_safe_mat, axis=1)
    n_safe_ng0_arr = n_safe_mat[:, 0]

    h5_path = runs_dir / "stage4_operating_window.h5"
    with h5py.File(h5_path, "w") as hf:
        hf.attrs["omega_01_GHz"] = w01
        hf.attrs["wr_opt_blue_GHz"] = wr_opt_blue
        hf.attrs["wr_opt_red_GHz"] = wr_opt_red
        hf.attrs["worst_ng_opt_blue"] = worst_ng_opt
        hf.create_dataset("wr_all_GHz", data=wr_all)
        hf.create_dataset("ng_sweep_grid", data=NG_SWEEP_GRID)
        hf.create_dataset("n_crit", data=n_crit_arr)
        hf.create_dataset("n_track_cap", data=n_track_arr)
        hf.create_dataset("n_ion_mat", data=n_ion_mat)
        hf.create_dataset("n_ion0_mat", data=n_ion0_mat)
        hf.create_dataset("n_ion1_mat", data=n_ion1_mat)
        hf.create_dataset("n_safe_mat", data=n_safe_mat)
        hf.create_dataset("n_ion_worst", data=n_ion_worst_arr)
        hf.create_dataset("n_safe_worst", data=n_safe_worst_arr)
        hf.create_dataset("chi0_GHz", data=chi0_arr)
        hf.create_dataset("chi_eff_safe_GHz", data=chi_eff_safe_arr)
        hf.create_dataset("gamma_opt_safe_MHz", data=gamma_opt_safe_arr)
        hf.create_dataset("gamma_opt_ng0_MHz", data=gamma_opt_ng0_arr)
        hf.create_dataset("opt_blue_dense/ng_grid", data=ng_dense)
        hf.create_dataset("opt_blue_dense/n_safe", data=n_safe_dense)
        hf.create_dataset("opt_blue_dense/n_ion", data=n_ion_dense)

    # 2x2 publication figure
    plt.rcParams.update({
        "font.size": 9.8,
        "axes.labelsize": 10.2,
        "axes.titlesize": 10.6,
        "legend.fontsize": 7.8,
    })
    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.0), dpi=200, sharex="col")

    bands = [
        (r"Red-Detuned Band ($\omega_r < \omega_{01}$)", ~blue_mask, 0),
        (r"Blue-Detuned Band ($\omega_r > \omega_{01}$)", blue_mask, 1),
    ]

    for title, mask, col in bands:
        w = wr_all[mask]
        nc = n_crit_arr[mask]
        ni_ng0 = n_ion_ng0_arr[mask]
        ni_w = n_ion_worst_arr[mask]
        ns_w = n_safe_worst_arr[mask]
        gam_w = gamma_opt_safe_arr[mask]
        gam_0 = gamma_opt_ng0_arr[mask]
        chi_abs = np.abs(chi0_arr[mask]) * 1e3

        ax = axes[0, col]
        ax.plot(w, np.minimum(nc, 110.0), "--", color="#475569", lw=1.6, label=r"Textbook $n_{\mathrm{crit}} = \Delta^2/(4g^2)$")
        ax.plot(w, ni_ng0, "^:", color="#94a3b8", lw=1.3, ms=4.5, label=r"Fixed $n_g = 0$ $n_{\mathrm{ion}}$")
        ax.plot(w, ni_w, "o-", color="#1d4ed8", lw=1.8, ms=5.0, label=r"Charge-robust $\min_{n_g} n_{\mathrm{ion}}$ ($\Delta\bar{N}_t < 1$)")
        ax.plot(w, ns_w, "s-", color="#0f766e", lw=1.8, ms=4.8, label=r"MIST-free safe ceiling $\min_{n_g} n_{\mathrm{safe}}$")
        ax.fill_between(w, 0.0, ns_w, color="#14b8a6", alpha=0.18, label=r"Charge-robust safe region")
        if col == 1:
            ax.axvline(wr_opt_blue, color="#b45309", ls="-.", lw=1.4, label=rf"Peak speed $\omega_r/2\pi = {wr_opt_blue:.2f}$ GHz")
        ax.set_ylabel(r"Photon number ceiling $n$")
        ax.set_title(title)
        ax.set_ylim(0, 108)
        ax.grid(True, alpha=0.28)
        ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=7.5)

        ax_b = axes[1, col]
        ax_b.plot(w, gam_0, "^:", color="#94a3b8", lw=1.3, ms=4.5, label=r"Naive $n_g=0$: $|\bar{\chi}_{01}| n_{\mathrm{safe}}(0)$ (MHz)")
        ax_b.plot(w, gam_w, "o-", color="#0f766e", lw=2.0, ms=5.2, label=r"Charge-robust: $|\bar{\chi}_{01}| \min_{n_g} n_{\mathrm{safe}}$ (MHz)")
        if col == 1:
            ax_b.axvline(wr_opt_blue, color="#b45309", ls="-.", lw=1.4)
        ax_b.set_xlabel(r"Resonator frequency $\omega_r / 2\pi$ (GHz)")
        ax_b.set_ylabel(r"Matched-$\kappa$ speed proxy $|\bar{\chi}_{01}| n_{\mathrm{safe}}/2\pi$ (MHz)")
        ax_b.grid(True, alpha=0.28)
        ax_b.set_ylim(0, max(160.0, float(np.max(gamma_opt_ng0_arr)) * 1.15))

        ax_r = ax_b.twinx()
        ax_r.plot(w, chi_abs, "d--", color="#dc2626", lw=1.3, ms=3.8, alpha=0.75, label=r"$|\chi_{01}(0)|/2\pi$ (MHz)")
        ax_r.set_ylabel(r"Zero-photon $|\chi_{01}(0)|/2\pi$ (MHz)", color="#b91c1c")
        ax_r.tick_params(axis="y", labelcolor="#b91c1c")
        ax_r.set_ylim(0, max(14.0, float(np.max(chi_abs)) * 1.15))

        lines1, labels1 = ax_b.get_legend_handles_labels()
        lines2, labels2 = ax_r.get_legend_handles_labels()
        ax_b.legend(lines1 + lines2, labels1 + labels2, loc="upper right", frameon=True, framealpha=0.92, fontsize=7.5)

    fig.suptitle(
        r"Charge-Robust Transmon Readout Operating Window ($E_J/E_C = 50$, $g/2\pi = 0.10$ GHz, Quantized ED over $n_g \in [0, 0.5]$)",
        fontsize=11.6, fontweight="bold", y=0.995
    )
    fig.tight_layout()
    fig_path = runs_dir / "fig4_operating_window_map.png"
    fig.savefig(fig_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    rows = []
    for i_w in range(n_wr):
        rows.append({
            "wr_GHz": float(wr_all[i_w]),
            "Delta_GHz": float(w01 - wr_all[i_w]),
            "n_crit": float(n_crit_arr[i_w]),
            "n_track_cap": int(n_track_arr[i_w]),
            "chi0_MHz": float(chi0_arr[i_w] * 1e3),
            "n_ion_ng0": float(n_ion_ng0_arr[i_w]),
            "n_ion_worst": float(n_ion_worst_arr[i_w]),
            "n_safe_ng0": float(n_safe_ng0_arr[i_w]),
            "n_safe_worst": float(n_safe_worst_arr[i_w]),
            "gamma_opt_safe_MHz": float(gamma_opt_safe_arr[i_w]),
            "gamma_opt_ng0_MHz": float(gamma_opt_ng0_arr[i_w]),
        })

    summary = {
        "omega_01_GHz": w01,
        "wr_opt_blue_GHz": wr_opt_blue,
        "wr_opt_blue_n_crit": float(n_crit_arr[best_blue_idx]),
        "wr_opt_blue_chi0_MHz": float(chi0_arr[best_blue_idx] * 1e3),
        "wr_opt_blue_n_safe_dense_min": float(np.min(n_safe_dense)),
        "wr_opt_blue_n_ion_dense_min": float(np.min(n_ion_dense)),
        "wr_opt_blue_gamma_opt_MHz": float(gamma_opt_safe_arr[best_blue_idx]),
        "wr_opt_blue_worst_ng": worst_ng_opt,
        "wr_opt_blue_neighbors": neighbor_audit,
        "wr_opt_red_GHz": wr_opt_red,
        "wr_opt_red_n_safe_worst": float(n_safe_worst_arr[best_red_idx]),
        "wr_opt_red_n_ion_worst": float(n_ion_worst_arr[best_red_idx]),
        "wr_opt_red_gamma_opt_MHz": float(gamma_opt_safe_arr[best_red_idx]),
        "conv_opt_nsafe": conv_opt_nsafe,
        "conv_opt_nion": conv_opt_nion,
        "conv_opt_chi0_GHz": conv_opt_chi0,
        "max_herm_err": max_herm_err,
        "table": rows,
    }
    (runs_dir / "stage4_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "table"}, indent=2), flush=True)
    for r in rows:
        print(
            f"wr={r['wr_GHz']:4.2f} | ncrit={r['n_crit']:5.1f} | chi0={r['chi0_MHz']:+6.2f} MHz | "
            f"nion(0/min)={r['n_ion_ng0']:5.1f}/{r['n_ion_worst']:5.1f} | "
            f"nsafe(0/min)={r['n_safe_ng0']:5.1f}/{r['n_safe_worst']:5.1f} | "
            f"Gamma_opt={r['gamma_opt_safe_MHz']:6.1f} MHz",
            flush=True,
        )


if __name__ == "__main__":
    main()
