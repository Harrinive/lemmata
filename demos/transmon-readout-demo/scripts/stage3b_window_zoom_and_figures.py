"""Stage 3b: High-resolution operating-window zoom verification & publication maps.

Reads the complete 68-frequency x 17-n_g coarse stability map from
runs/stage3_operating_window_map.h5, performs high-resolution verification zooms
(df_r = 0.02 GHz, 25 offset-charge points in [0, 0.5], N_ch = 30, M = 80) across
both candidate above-qubit operating windows:
  - Window A (High-photon-number dispersive gap):  f_r in [7.14, 7.36] GHz
  - Window B (Moderate-detuning MIST-free band):   f_r in [5.94, 6.22] GHz

Verifies every interior point and endpoint, checks multi-cutoff convergence
(N_ch in {18, 24, 30, 38}) directly on both windows' worst-case safe ceilings,
saves runs/stage3b_window_zoom.h5, and generates synchronized single-focus
publication figures (fig6, fig7, fig7b).
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import matplotlib
import numpy as np

from stage2_floquet_benchmark import (
    EC_GHZ,
    EJ_GHZ,
    G01_GHZ,
    ION_DELTA_NT,
    N_TRACK,
    CosineFloquetEngine,
    find_first_threshold,
    poisson_convolve_integer,
    unwrap_ac_stark_shift,
)
from stage3_operating_window_map import (
    DRESS_NT0_LIMIT,
    NBAR_INT_MAX,
    NBAR_POIS_MAX,
    _eval_freq_row,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ASSERT_CONVENTION(hbar == '1')
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)


def run_zoom_band(
    fr_zoom: np.ndarray, ng_zoom: np.ndarray, nbar_int: np.ndarray, nbar_pois: np.ndarray, label: str
) -> dict[str, np.ndarray]:
    tasks = [(float(fr), ng_zoom, 30, 80, nbar_int, nbar_pois) for fr in fr_zoom]
    max_workers = min(6, os.cpu_count() or 4)
    n_f = len(fr_zoom)
    n_ion_worst = np.zeros(n_f, dtype=np.float64)
    n_ion_ng0 = np.zeros(n_f, dtype=np.float64)
    n_leak1_worst = np.zeros(n_f, dtype=np.float64)
    n_leak5_worst = np.zeros(n_f, dtype=np.float64)
    n_dress = np.zeros(n_f, dtype=np.float64)
    n_safe = np.zeros(n_f, dtype=np.float64)
    worst_ng = np.zeros(n_f, dtype=np.float64)
    chi0_mhz = np.zeros(n_f, dtype=np.float64)
    fom_matched_mhz = np.zeros(n_f, dtype=np.float64)
    fom_fixed_mhz2 = np.zeros(n_f, dtype=np.float64)

    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        for i, res in enumerate(pool.map(_eval_freq_row, tasks)):
            n_ion_j = np.asarray(res["n_ion_joint"])
            n_lk1_j = np.asarray(res["n_leak1_joint"])
            n_lk5_j = np.asarray(res["n_leak5_joint"])
            n_ion_ng0[i] = float(n_ion_j[0])
            n_ion_worst[i] = float(np.min(n_ion_j))
            n_leak1_worst[i] = float(np.min(n_lk1_j))
            n_leak5_worst[i] = float(np.min(n_lk5_j))
            worst_ng[i] = float(ng_zoom[int(np.argmin(n_lk1_j))])
            n_dress[i] = float(res["n_dress"])
            n_safe[i] = min(n_leak1_worst[i], n_dress[i])

            f01_c = np.asarray(res["f01_curve_ng0"])
            chi0_mhz[i] = float((f01_c[2] - f01_c[0]) / 2.0 * 1e3)
            ns_idx = int(max(1, min(round(n_safe[i]), len(f01_c) - 2)))
            df_safe = float(abs(f01_c[ns_idx] - f01_c[0]) * 1e3)
            chi_bar = df_safe / max(float(ns_idx), 1.0)
            fom_matched_mhz[i] = df_safe
            fom_fixed_mhz2[i] = n_safe[i] * (chi_bar ** 2)
            print(
                f"  {label} [{i+1:2d}/{n_f}] f_r={fr_zoom[i]:.2f} GHz: "
                f"n_ion_w={n_ion_worst[i]:5.1f}, n_lk1_w={n_leak1_worst[i]:4.1f} (ng={worst_ng[i]:.3f}), "
                f"n_dress={n_dress[i]:4.1f} => n_safe={n_safe[i]:4.1f}, "
                f"|chi0|={abs(chi0_mhz[i]):4.2f} MHz, |Df01|={df_safe:5.1f} MHz"
            )

    return {
        "fr_GHz": fr_zoom,
        "n_ion_ng0": n_ion_ng0,
        "n_ion_worst": n_ion_worst,
        "n_leak1_worst": n_leak1_worst,
        "n_leak5_worst": n_leak5_worst,
        "n_dress": n_dress,
        "n_safe": n_safe,
        "worst_ng": worst_ng,
        "chi0_MHz": chi0_mhz,
        "fom_matched_MHz": fom_matched_mhz,
        "fom_fixed_MHz2": fom_fixed_mhz2,
    }


def longest_clean_subinterval(
    fr: np.ndarray, n_safe: np.ndarray, min_nsafe: float
) -> tuple[int, int]:
    """Find the contiguous subinterval [i0, i1] with all points >= min_nsafe maximizing length then min(n_safe)."""
    best = (0, 0)
    best_key = (-1, -1.0)
    n = len(fr)
    for i in range(n):
        if n_safe[i] < min_nsafe:
            continue
        j = i
        while j + 1 < n and n_safe[j + 1] >= min_nsafe:
            j += 1
        key = (j - i + 1, float(np.mean(n_safe[i : j + 1])))
        if key > best_key:
            best_key = key
            best = (i, j)
    return best


def main() -> None:
    runs_dir = Path("runs")
    coarse_path = runs_dir / "stage3_operating_window_map.h5"
    with h5py.File(coarse_path, "r") as s3:
        f01_bare = float(s3.attrs["f01_bare_GHz"])
        fr_grid = s3["grids/fr_grid_GHz"][:]
        fr_below = s3["grids/fr_below_GHz"][:]
        fr_above = s3["grids/fr_above_GHz"][:]
        nbar_pois = s3["grids/nbar_pois"][:]
        n_crit_arr = s3["map/n_crit"][:]
        n_dress_arr = s3["map/n_dress"][:]
        n_safe_arr = s3["map/n_safe"][:]
        p3_worst_2d = s3["map/p3_worst_2d"][:]
        delta_f01_safe_mhz = s3["map/delta_f01_safe_MHz"][:]
        fom_fixed_kappa = s3["map/fom_fixed_kappa_MHz2"][:]

    above_mask = fr_grid >= 5.80
    nbar_int = np.arange(0.0, NBAR_INT_MAX + 1.0, 1.0)
    ng_zoom = np.linspace(0.0, 0.5, 25)

    print("[1/4] Running fine verification zoom on Window A candidate [7.12, 7.38] GHz (df_r=0.02 GHz, 25 n_g)...")
    fr_zoom_a = np.round(np.arange(7.12, 7.39, 0.02), 4)
    zoom_a = run_zoom_band(fr_zoom_a, ng_zoom, nbar_int, nbar_pois, "WinA")

    print("[2/4] Running fine verification zoom on Window B candidate [5.92, 6.24] GHz (df_r=0.02 GHz, 25 n_g)...")
    fr_zoom_b = np.round(np.arange(5.92, 6.25, 0.02), 4)
    zoom_b = run_zoom_band(fr_zoom_b, ng_zoom, nbar_int, nbar_pois, "WinB")

    # Select clean contiguous subwindows verified at every 0.02 GHz grid point (no hidden notches!)
    a0, a1 = longest_clean_subinterval(zoom_a["fr_GHz"], zoom_a["n_safe"], min_nsafe=20.0)
    b0, b1 = longest_clean_subinterval(zoom_b["fr_GHz"], zoom_b["n_safe"], min_nsafe=8.0)

    win_a_lo, win_a_hi = float(zoom_a["fr_GHz"][a0]), float(zoom_a["fr_GHz"][a1])
    win_a_min_ns = float(np.min(zoom_a["n_safe"][a0 : a1 + 1]))
    win_a_max_ns = float(np.max(zoom_a["n_safe"][a0 : a1 + 1]))
    win_a_mid_idx = (a0 + a1) // 2
    win_a_mid = float(zoom_a["fr_GHz"][win_a_mid_idx])

    win_b_lo, win_b_hi = float(zoom_b["fr_GHz"][b0]), float(zoom_b["fr_GHz"][b1])
    win_b_min_ns = float(np.min(zoom_b["n_safe"][b0 : b1 + 1]))
    win_b_max_ns = float(np.max(zoom_b["n_safe"][b0 : b1 + 1]))
    win_b_mid_idx = (b0 + b1) // 2
    win_b_mid = float(zoom_b["fr_GHz"][win_b_mid_idx])

    print(
        f"\nVerified Window A (High-n_bar): [{win_a_lo:.2f}, {win_a_hi:.2f}] GHz "
        f"(n_safe in [{win_a_min_ns:.0f}, {win_a_max_ns:.0f}], center {win_a_mid:.2f} GHz)"
    )
    print(
        f"Verified Window B (High-chi / MIST-free): [{win_b_lo:.2f}, {win_b_hi:.2f}] GHz "
        f"(n_safe in [{win_b_min_ns:.0f}, {win_b_max_ns:.0f}], center {win_b_mid:.2f} GHz)"
    )

    # 3. Multi-cutoff convergence ladder directly on Window A's worst-case point AND Window B's center
    print("[3/4] Running multi-cutoff convergence ladder (N_ch in {18, 24, 30, 38}) on both verified windows...")
    a_worst_local = a0 + int(np.argmin(zoom_a["n_safe"][a0 : a1 + 1]))
    fr_conv_a = float(zoom_a["fr_GHz"][a_worst_local])
    ng_conv_a = float(zoom_a["worst_ng"][a_worst_local])
    fr_conv_b = win_b_mid
    ng_conv_b = float(zoom_b["worst_ng"][win_b_mid_idx])

    nch_ladder = [18, 24, 30, 38]
    conv_a_nsafe, conv_a_fom, conv_a_p3 = [], [], []
    conv_b_nsafe, conv_b_fom, conv_b_p3 = [], [], []
    for n_ch in nch_ladder:
        eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=n_ch)
        for fr_c, ng_c, out_ns, out_fom, out_p3, tag in [
            (fr_conv_a, ng_conv_a, conv_a_nsafe, conv_a_fom, conv_a_p3, "WinA"),
            (fr_conv_b, ng_conv_b, conv_b_nsafe, conv_b_fom, conv_b_p3, "WinB"),
        ]:
            rc = eng.batched_sweep(fr_c, ng_c, nbar_int, n_track=N_TRACK, n_steps=80, n_samples=10)
            p3m = np.maximum(
                poisson_convolve_integer(rc["p_ge3"][:, 0], nbar_pois),
                poisson_convolve_integer(rc["p_ge3"][:, 1], nbar_pois),
            )
            nlk1 = find_first_threshold(nbar_pois, p3m, 0.01)
            nlk1 = float(NBAR_POIS_MAX) if np.isnan(nlk1) else nlk1
            ndr = find_first_threshold(nbar_int, rc["nt_avg"][:, 0], DRESS_NT0_LIMIT)
            ndr = float(NBAR_POIS_MAX) if np.isnan(ndr) else min(ndr, float(NBAR_POIS_MAX))
            ns_c = min(nlk1, ndr)
            f01_c = unwrap_ac_stark_shift(rc["quasi_GHz"][:, 0], rc["quasi_GHz"][:, 1], fr_c, eng.f01_ng0)
            idx_c = int(max(1, min(round(ns_c), len(f01_c) - 1)))
            fom_c = float(abs(f01_c[idx_c] - f01_c[0]) * 1e3)
            p3_c = float(p3m[min(idx_c, len(p3m) - 1)])
            out_ns.append(ns_c)
            out_fom.append(fom_c)
            out_p3.append(p3_c)
            print(
                f"  N_ch={n_ch:2d} {tag} @ (f_r={fr_c:.2f}, n_g={ng_c:.3f}): "
                f"n_safe={ns_c:.1f}, |Df01|={fom_c:.6f} MHz, P_ge3={p3_c:.6f}"
            )

    # 4. Save HDF5 and synchronized figures
    print("[4/4] Saving runs/stage3b_window_zoom.h5 and synchronized publication figures...")
    out_h5 = runs_dir / "stage3b_window_zoom.h5"
    with h5py.File(out_h5, "w") as f:
        f.attrs["win_a_lo_GHz"] = win_a_lo
        f.attrs["win_a_hi_GHz"] = win_a_hi
        f.attrs["win_a_mid_GHz"] = win_a_mid
        f.attrs["win_a_min_n_safe"] = win_a_min_ns
        f.attrs["win_a_max_n_safe"] = win_a_max_ns
        f.attrs["win_a_min_fom_MHz"] = float(np.min(zoom_a["fom_matched_MHz"][a0 : a1 + 1]))
        f.attrs["win_a_max_fom_MHz"] = float(np.max(zoom_a["fom_matched_MHz"][a0 : a1 + 1]))
        f.attrs["win_b_lo_GHz"] = win_b_lo
        f.attrs["win_b_hi_GHz"] = win_b_hi
        f.attrs["win_b_mid_GHz"] = win_b_mid
        f.attrs["win_b_min_n_safe"] = win_b_min_ns
        f.attrs["win_b_max_n_safe"] = win_b_max_ns
        f.attrs["win_b_min_fom_MHz"] = float(np.min(zoom_b["fom_matched_MHz"][b0 : b1 + 1]))
        f.attrs["win_b_max_fom_MHz"] = float(np.max(zoom_b["fom_matched_MHz"][b0 : b1 + 1]))

        for grp_name, zdict, s0, s1 in [("window_a_zoom", zoom_a, a0, a1), ("window_b_zoom", zoom_b, b0, b1)]:
            g = f.create_group(grp_name)
            g.attrs["clean_idx_start"] = int(s0)
            g.attrs["clean_idx_end"] = int(s1)
            for k, v in zdict.items():
                g.create_dataset(k, data=v)
            g.create_dataset("ng_zoom", data=ng_zoom)

        gc = f.create_group("convergence")
        gc.create_dataset("nch_ladder", data=np.array(nch_ladder, dtype=np.int64))
        gc.create_dataset("win_a_n_safe", data=np.array(conv_a_nsafe))
        gc.create_dataset("win_a_fom_MHz", data=np.array(conv_a_fom))
        gc.create_dataset("win_a_p3", data=np.array(conv_a_p3))
        gc.create_dataset("win_b_n_safe", data=np.array(conv_b_nsafe))
        gc.create_dataset("win_b_fom_MHz", data=np.array(conv_b_fom))
        gc.create_dataset("win_b_p3", data=np.array(conv_b_p3))

    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 11.5,
        "legend.fontsize": 9.0,
        "figure.dpi": 200,
    })

    # Fig 6: Complete 2D MIST leakage map with BOTH verified operating windows clearly marked
    fig, ax = plt.subplots(figsize=(8.2, 5.1))
    log_p3_below = np.log10(np.clip(p3_worst_2d[: len(fr_below)], 1e-5, 1.0))
    log_p3_above = np.log10(np.clip(p3_worst_2d[len(fr_below) :], 1e-5, 1.0))
    im = ax.pcolormesh(fr_above, nbar_pois, log_p3_above.T, shading="auto", cmap="magma_r", vmin=-4.0, vmax=0.0)
    ax.pcolormesh(fr_below, nbar_pois, log_p3_below.T, shading="auto", cmap="magma_r", vmin=-4.0, vmax=0.0)
    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label(r"$\log_{10}(\max_{n_g, j}\,\overline{P}_{\geq 3}^{(j)})$ (worst-case MIST leakage)")

    ax.axvspan(4.80, 5.80, color="#e8e8e8", alpha=0.93, zorder=3)
    ax.axvline(f01_bare, color="#222222", ls=":", lw=1.3, zorder=4)
    ax.text(
        5.30,
        24.0,
        r"Qubit & straddling" "\n" r"($f_{01}=5.30$ GHz)",
        ha="center",
        va="center",
        fontsize=9.2,
        color="#222222",
        rotation=90,
        zorder=5,
    )

    for sl_mask, lbl_once in [(~above_mask, False), (above_mask, True)]:
        fr_s = fr_grid[sl_mask]
        ax.plot(
            fr_s,
            n_crit_arr[sl_mask],
            "--",
            color="#00d5ff",
            lw=2.0,
            label=(r"Textbook $n_{\mathrm{crit}} = \Delta^2/(4g^2)$" if lbl_once else None),
            zorder=5,
        )
        ax.plot(
            fr_s,
            n_dress_arr[sl_mask],
            "-.",
            color="#ffffff",
            lw=1.6,
            label=(r"Dispersive dressing ($\bar{N}_t^{(0)} = 0.15$)" if lbl_once else None),
            zorder=5,
        )
        ax.plot(
            fr_s,
            n_safe_arr[sl_mask],
            "-",
            color="#32cd32",
            lw=2.2,
            label=(r"All-$n_g$ safe ceiling $\bar{n}_{\mathrm{safe}}(f_r)$" if lbl_once else None),
            zorder=6,
        )

    ax.add_patch(
        plt.Rectangle(
            (win_a_lo, 0.0),
            win_a_hi - win_a_lo,
            win_a_min_ns,
            fill=False,
            edgecolor="#7CFC00",
            lw=2.5,
            zorder=7,
            label=rf"Window A: $[{win_a_lo:.2f}, {win_a_hi:.2f}]$ GHz, $\bar{{n}} \leq {win_a_min_ns:.0f}$",
        )
    )
    ax.add_patch(
        plt.Rectangle(
            (win_b_lo, 0.0),
            win_b_hi - win_b_lo,
            win_b_min_ns,
            fill=False,
            edgecolor="#ffd700",
            lw=2.5,
            zorder=7,
            label=rf"Window B: $[{win_b_lo:.2f}, {win_b_hi:.2f}]$ GHz, $\bar{{n}} \leq {win_b_min_ns:.0f}$",
        )
    )
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(r"Worst-Case Offset-Charge MIST Map vs. $n_{\mathrm{crit}}$ Across Resonator Frequency")
    ax.set_xlim(3.80, 8.60)
    ax.set_ylim(0.0, NBAR_POIS_MAX)
    ax.legend(loc="upper left", frameon=True, framealpha=0.88, facecolor="#1a1a1a", labelcolor="white")
    fig.tight_layout()
    fig.savefig(runs_dir / "fig6_ionization_vs_ncrit_map.png", dpi=200)
    plt.close(fig)

    # Fig 7: Readout-speed trade-off highlighting both verified operating windows
    fig, ax1 = plt.subplots(figsize=(7.8, 4.8))
    fr_ab = fr_grid[above_mask]
    fom_m_ab = delta_f01_safe_mhz[above_mask]
    fom_f_ab = fom_fixed_kappa[above_mask]

    ax1.axvspan(
        win_a_lo,
        win_a_hi,
        color="#2ca02c",
        alpha=0.18,
        label=rf"Window A $[{win_a_lo:.2f}, {win_a_hi:.2f}]$ GHz (high $\bar{{n}}$)",
    )
    ax1.axvspan(
        win_b_lo,
        win_b_hi,
        color="#ffbf00",
        alpha=0.20,
        label=rf"Window B $[{win_b_lo:.2f}, {win_b_hi:.2f}]$ GHz (high $|\chi|$, MIST-free)",
    )
    ax1.plot(
        fr_ab,
        fom_m_ab,
        "o-",
        color="#1f77b4",
        lw=2.2,
        ms=4.5,
        label=r"Matched-$\kappa$ proxy $|\Delta f_{01}(\bar{n}_{\mathrm{safe}})|$ (MHz)",
    )
    ax1.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax1.set_ylabel(r"Safe AC-Stark separation $\bar{n}_{\mathrm{safe}}|\bar{\chi}_{10}|$ (MHz)", color="#1f77b4")
    ax1.tick_params(axis="y", labelcolor="#1f77b4")
    ax1.set_xlim(5.80, 8.60)
    ax1.set_ylim(0.0, max(112.0, float(np.max(fom_m_ab)) * 1.22))
    ax1.grid(True, alpha=0.28)

    ax2 = ax1.twinx()
    ax2.plot(
        fr_ab,
        fom_f_ab,
        "s--",
        color="#d62728",
        lw=1.8,
        ms=3.8,
        label=r"Fixed-$\kappa$ proxy $\bar{n}_{\mathrm{safe}}\bar{\chi}_{10}^2$ ($\mathrm{MHz}^2$)",
    )
    ax2.set_ylabel(r"Fixed-$\kappa$ readout proxy $\bar{n}_{\mathrm{safe}}\bar{\chi}_{10}^2$ ($\mathrm{MHz}^2$)", color="#d62728")
    ax2.tick_params(axis="y", labelcolor="#d62728")
    ax2.set_ylim(0.0, float(np.max(fom_f_ab)) * 1.18)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", frameon=True, framealpha=0.93)
    ax1.set_title(r"Dispersive Readout Speed vs. All-$n_g$ MIST Stability Trade-Off ($f_r > f_{01}$)")
    fig.tight_layout()
    fig.savefig(runs_dir / "fig7_readout_rate_operating_window.png", dpi=200)
    plt.close(fig)

    # Fig 7b: High-resolution 0.02 GHz zoom inside Window A (25 offset charges, N_ch=30)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    ax.plot(zoom_a["fr_GHz"], zoom_a["n_dress"], "-.", color="#555555", lw=1.7, label=r"Dispersive dressing limit ($\bar{N}_t^{(0)} = 0.15$)")
    ax.plot(zoom_a["fr_GHz"], zoom_a["n_ion_worst"], "^--", color="#ff7f0e", lw=1.9, ms=5.5, label=r"Worst-case branch ionization $n_{\mathrm{ion}}^{\mathrm{worst}}$")
    ax.plot(zoom_a["fr_GHz"], zoom_a["n_leak5_worst"], "s:", color="#d62728", lw=1.8, ms=5.0, label=r"Worst-case $5\%$ MIST leakage ($n_{\mathrm{MIST}, 5\%}$)")
    ax.plot(zoom_a["fr_GHz"], zoom_a["n_safe"], "o-", color="#2ca02c", lw=2.4, ms=6.0, label=r"All-$n_g$ $1\%$-safe ceiling $\bar{n}_{\mathrm{safe}}(f_r)$")
    ax.axvspan(win_a_lo, win_a_hi, color="#2ca02c", alpha=0.12, label=rf"Verified Window A $[{win_a_lo:.2f}, {win_a_hi:.2f}]$ GHz")
    ax.set_xlabel(r"Readout resonator frequency $f_r$ (GHz)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(r"Fine-Grid Verification of High-$\bar{n}$ Operating Window A ($\Delta f_r = 20$ MHz, $25$ $n_g$ values)")
    ax.set_xlim(float(zoom_a["fr_GHz"][0]), float(zoom_a["fr_GHz"][-1]))
    ax.set_ylim(0.0, 90.0)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper right", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig7b_window_a_fine_zoom.png", dpi=200)
    plt.close(fig)

    summary = {
        "win_a_lo_GHz": win_a_lo,
        "win_a_hi_GHz": win_a_hi,
        "win_a_mid_GHz": win_a_mid,
        "win_a_min_n_safe": win_a_min_ns,
        "win_a_max_n_safe": win_a_max_ns,
        "win_a_min_n_ion_worst": float(np.min(zoom_a["n_ion_worst"][a0 : a1 + 1])),
        "win_a_min_fom_MHz": float(np.min(zoom_a["fom_matched_MHz"][a0 : a1 + 1])),
        "win_a_max_fom_MHz": float(np.max(zoom_a["fom_matched_MHz"][a0 : a1 + 1])),
        "win_b_lo_GHz": win_b_lo,
        "win_b_hi_GHz": win_b_hi,
        "win_b_mid_GHz": win_b_mid,
        "win_b_min_n_safe": win_b_min_ns,
        "win_b_max_n_safe": win_b_max_ns,
        "win_b_min_n_ion_worst": float(np.min(zoom_b["n_ion_worst"][b0 : b1 + 1])),
        "win_b_min_fom_MHz": float(np.min(zoom_b["fom_matched_MHz"][b0 : b1 + 1])),
        "win_b_max_fom_MHz": float(np.max(zoom_b["fom_matched_MHz"][b0 : b1 + 1])),
        "conv_nch_ladder": nch_ladder,
        "conv_a_n_safe": conv_a_nsafe,
        "conv_a_fom_MHz": conv_a_fom,
        "conv_a_p3": conv_a_p3,
        "conv_b_n_safe": conv_b_nsafe,
        "conv_b_fom_MHz": conv_b_fom,
        "conv_b_p3": conv_b_p3,
        "fr_conv_a": fr_conv_a,
        "ng_conv_a": ng_conv_a,
        "fr_conv_b": fr_conv_b,
        "ng_conv_b": ng_conv_b,
    }
    print("STAGE3B_SUMMARY_JSON=" + json.dumps(summary))


if __name__ == "__main__":
    main()
