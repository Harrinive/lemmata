"""Stage 4: Full (omega_d, n_bar) operating-window map worst-cased over offset charge n_g in [0, 0.5].

Sweeps readout frequency f_d in [6.0, 8.2] GHz (45 points, df = 0.05 GHz) across 26 values of
n_g in [0, 0.5] to compute:
1. Worst-case, median, and n_g=0 Floquet ionization thresholds n_ion(f_d) for |0> and |1>
2. Direct time-domain readout pulse (40 ns ramp + 20 ns hold) worst-case non-QND leakage P_leak(f_d, n_bar)
3. Exact dispersive shift |chi(f_d)|, dressed Stark-shift compression, and Purcell ratio (g/Delta)^2
4. Optimal linewidth-matched readout measurement rate Gamma_m^max / (2*pi) = (|chi_eff|/2*pi) * n_safe(f_d)
5. Matched-coordinate Duffing/Kerr baseline over the same (f_d, n_bar) grid
"""

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

from __future__ import annotations

import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

from concurrent.futures import ProcessPoolExecutor
import json
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from floquet_core import (
    G01_GHZ,
    BareModel,
    build_duffing_bare_model,
    build_transmon_bare_model,
    extract_ionization_threshold,
    track_floquet_branches_batched,
)


def ringup_leakage_batched_nbar(
    model: BareModel,
    f_d_ghz: float,
    n_bar_vals: np.ndarray,
    t_ramp_ns: float = 40.0,
    t_hold_ns: float = 20.0,
    steps_per_period: int = 24,
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized time-domain ring-up leakage over an array of peak n_bar values."""
    B = len(n_bar_vals)
    N = len(model.evals_ghz)
    T_d = 1.0 / f_d_ghz
    dt = T_d / steps_per_period
    t_tot = 2.0 * t_ramp_ns + t_hold_ns
    n_steps = int(np.ceil(t_tot / dt))
    dt = t_tot / n_steps

    e_rel = model.evals_ghz - model.evals_ghz[0]
    half_free = np.exp(-1j * np.pi * e_rel * dt)  # (N,)
    V = model.op_evecs
    Vt = V.T.conj()
    lam = model.op_evals

    eps_max = 2.0 * model.g_drive_ghz * np.sqrt(np.maximum(n_bar_vals, 0.0))  # (B,)
    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    env = np.ones_like(t_mid)
    up = t_mid < t_ramp_ns
    down = t_mid > (t_ramp_ns + t_hold_ns)
    env[up] = np.sin(0.5 * np.pi * t_mid[up] / t_ramp_ns)
    env[down] = np.sin(0.5 * np.pi * (t_tot - t_mid[down]) / t_ramp_ns)
    cos_env = env * np.cos(2.0 * np.pi * f_d_ghz * t_mid)  # (n_steps,)

    psi = np.zeros((B, N, 2), dtype=np.complex128)
    psi[:, 0, 0] = 1.0
    psi[:, 1, 1] = 1.0

    for m in range(n_steps):
        psi = half_free[None, :, None] * psi
        psi = Vt @ psi
        phase = np.exp(-2j * np.pi * (eps_max[:, None] * cos_env[m]) * lam[None, :] * dt)
        psi = phase[:, :, None] * psi
        psi = V @ psi
        psi = half_free[None, :, None] * psi

    leak0 = 1.0 - np.abs(psi[:, 0, 0]) ** 2
    leak1 = 1.0 - np.abs(psi[:, 1, 1]) ** 2
    return leak0, leak1


def dispersive_chi_full_ghz(model: BareModel, omega_r: float) -> float:
    """Exact 2nd-order perturbative chi_1 = omega_r(|1>) - omega_r(|0>) without RWA."""
    evals = model.evals_ghz
    nmat = model.op_mat
    g = model.g_drive_ghz
    n_sum = len(evals)

    def shift(k: int) -> float:
        s = 0.0
        for j in range(n_sum):
            if j == k:
                continue
            w = evals[j] - evals[k]
            s += float(nmat[j, k] ** 2) * (1.0 / (omega_r - w) - 1.0 / (omega_r + w))
        return (g ** 2) * s

    return shift(1) - shift(0)


def _worker_freq(args: tuple[float, np.ndarray, np.ndarray, np.ndarray]) -> dict:
    """Evaluate one readout frequency f_d across all ng values (Floquet + ring-up + Duffing)."""
    f_d, ng_grid, n_bar_fl, n_bar_ru = args
    n_ng = len(ng_grid)

    n0_ion = np.zeros(n_ng, dtype=np.float64)
    n1_ion = np.zeros(n_ng, dtype=np.float64)
    max_leak0_ru = np.zeros(len(n_bar_ru), dtype=np.float64)
    max_leak1_ru = np.zeros(len(n_bar_ru), dtype=np.float64)
    med_leak_ru_all = np.zeros((n_ng, len(n_bar_ru)), dtype=np.float64)
    ng0_leak_ru = np.zeros(len(n_bar_ru), dtype=np.float64)

    chi_full_0 = 0.0
    chi_eff_n10 = 0.0

    for i, ng in enumerate(ng_grid):
        mod = build_transmon_bare_model(n_levels=22, n_cut=48, ng=float(ng))
        res = track_floquet_branches_batched(mod, f_d, n_bar_fl, n_steps=96, n_avg_samples=16)
        n0_ion[i] = extract_ionization_threshold(n_bar_fl, res["N_t"][:, 0], res["P_high"][:, 0], 0)
        n1_ion[i] = extract_ionization_threshold(n_bar_fl, res["N_t"][:, 1], res["P_high"][:, 1], 1)

        l0, l1 = ringup_leakage_batched_nbar(mod, f_d, n_bar_ru, t_ramp_ns=40.0, t_hold_ns=20.0, steps_per_period=24)
        max_leak0_ru = np.maximum(max_leak0_ru, l0)
        max_leak1_ru = np.maximum(max_leak1_ru, l1)
        med_leak_ru_all[i] = np.maximum(l0, l1)
        if i == 0:
            ng0_leak_ru = np.maximum(l0, l1)
            chi_full_0 = dispersive_chi_full_ghz(mod, f_d)
            # Extract dressed effective chi at n_bar = 10 from Floquet quasienergy difference
            idx10 = int(np.argmin(np.abs(n_bar_fl - 10.0)))
            dq = float(res["quasi_ghz"][idx10, 1] - res["quasi_ghz"][idx10, 0])
            w01_d = ((dq - mod.omega_01_ghz + 0.5 * f_d) % f_d) - 0.5 * f_d + mod.omega_01_ghz
            chi_eff_n10 = (w01_d - mod.omega_01_ghz) / 10.0

    # Duffing comparison at this f_d
    duff = build_duffing_bare_model(n_levels=12)
    duff_l0, duff_l1 = ringup_leakage_batched_nbar(duff, f_d, n_bar_ru, t_ramp_ns=40.0, t_hold_ns=20.0, steps_per_period=24)
    duff_leak = np.maximum(duff_l0, duff_l1)

    return {
        "f_d": f_d,
        "n0_ion": n0_ion,
        "n1_ion": n1_ion,
        "max_leak0_ru": max_leak0_ru,
        "max_leak1_ru": max_leak1_ru,
        "med_leak_ru": np.median(med_leak_ru_all, axis=0),
        "ng0_leak_ru": ng0_leak_ru,
        "duff_leak_ru": duff_leak,
        "chi_full_ghz": chi_full_0,
        "chi_eff_n10_ghz": chi_eff_n10,
    }


def main() -> None:
    t0 = time.time()
    out_dir = Path("runs/04_operating_window_map")
    out_dir.mkdir(parents=True, exist_ok=True)

    fd_grid = np.round(np.arange(6.0, 8.21, 0.05), 3)  # 45 frequencies
    ng_grid = np.linspace(0.0, 0.5, 26)                 # 26 offset charges (dng = 0.02)
    n_bar_fl = np.linspace(0.0, 75.0, 151)              # dn = 0.5 photons
    n_bar_ru = np.array([2, 4, 6, 8, 10, 12, 15, 18, 21, 24, 27, 30, 34, 38, 42, 46, 50, 55, 60, 65], dtype=np.float64)

    bare0 = build_transmon_bare_model(n_levels=22, n_cut=48, ng=0.0)
    w01 = bare0.omega_01_ghz

    tasks = [(float(fd), ng_grid, n_bar_fl, n_bar_ru) for fd in fd_grid]
    with ProcessPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(_worker_freq, tasks))

    n_f = len(fd_grid)
    n_ru = len(n_bar_ru)

    n0_ion_all = np.zeros((n_f, len(ng_grid)))
    n1_ion_all = np.zeros((n_f, len(ng_grid)))
    max_leak_map = np.zeros((n_f, n_ru))
    max_leak0_map = np.zeros((n_f, n_ru))
    max_leak1_map = np.zeros((n_f, n_ru))
    med_leak_map = np.zeros((n_f, n_ru))
    ng0_leak_map = np.zeros((n_f, n_ru))
    duff_leak_map = np.zeros((n_f, n_ru))
    chi_full_arr = np.zeros(n_f)
    chi_eff_arr = np.zeros(n_f)

    for idx, r in enumerate(results):
        n0_ion_all[idx] = r["n0_ion"]
        n1_ion_all[idx] = r["n1_ion"]
        max_leak0_map[idx] = r["max_leak0_ru"]
        max_leak1_map[idx] = r["max_leak1_ru"]
        max_leak_map[idx] = np.maximum(r["max_leak0_ru"], r["max_leak1_ru"])
        med_leak_map[idx] = r["med_leak_ru"]
        ng0_leak_map[idx] = r["ng0_leak_ru"]
        duff_leak_map[idx] = r["duff_leak_ru"]
        chi_full_arr[idx] = r["chi_full_ghz"]
        chi_eff_arr[idx] = r["chi_eff_n10_ghz"]

    # Summarize thresholds per frequency (replace NaN with >75 sentinel for min/med calculations carefully)
    def safe_min(arr_2d: np.ndarray) -> np.ndarray:
        out = np.full(arr_2d.shape[0], np.nan)
        for k in range(arr_2d.shape[0]):
            v = arr_2d[k]
            if not np.all(np.isnan(v)):
                out[k] = np.nanmin(v)
        return out

    n_ion_both = np.fmin(n0_ion_all, n1_ion_all)  # ignores NaN if other is finite
    n_ion_min = safe_min(n_ion_both)
    n_ion_0_min = safe_min(n0_ion_all)
    n_ion_1_min = safe_min(n1_ion_all)
    n_ion_ng0 = n_ion_both[:, 0]

    # Highest safe n_bar from time-domain pulse leakage (< 1e-2 and < 1e-3)
    def safe_n_from_leak(leak_2d: np.ndarray, thresh: float) -> np.ndarray:
        out = np.zeros(leak_2d.shape[0])
        for k in range(leak_2d.shape[0]):
            bad = np.where(leak_2d[k] >= thresh)[0]
            if len(bad) == 0:
                out[k] = float(n_bar_ru[-1])
            elif bad[0] == 0:
                out[k] = 0.0
            else:
                # Linear interpolation in log(leak) or direct conservative step below first bad point
                out[k] = float(n_bar_ru[bad[0] - 1])
        return out

    n_safe_1pct = safe_n_from_leak(max_leak_map, 1e-2)
    n_safe_01pct = safe_n_from_leak(max_leak_map, 1e-3)
    n_safe_ng0_1pct = safe_n_from_leak(ng0_leak_map, 1e-2)

    delta_arr = fd_grid - w01
    ncrit_arr = (delta_arr ** 2) / (4.0 * G01_GHZ ** 2)
    purcell_ratio = (G01_GHZ / delta_arr) ** 2  # gamma_P / kappa = (g/Delta)^2 without Purcell filter

    # Combined conservative safe photon ceiling: min(n_safe_1pct, 0.5*n_crit) to stay dispersive too
    n_safe_disp_and_qnd = np.minimum(n_safe_1pct, 0.5 * ncrit_arr)
    # Optimal linewidth-matched readout rate Gamma_m^max / (2*pi) = (|chi_full|/2*pi) * n_safe [MHz]
    gamma_m_max_mhz = (np.abs(chi_full_arr) * 1e3) * n_safe_disp_and_qnd
    gamma_m_strict_mhz = (np.abs(chi_full_arr) * 1e3) * np.minimum(n_safe_01pct, 0.5 * ncrit_arr)

    # Save HDF5
    h5_path = out_dir / "operating_window_map.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["omega_01_GHz"] = w01
        f.create_dataset("f_d_GHz", data=fd_grid)
        f.create_dataset("ng_grid", data=ng_grid)
        f.create_dataset("n_bar_ru", data=n_bar_ru)
        f.create_dataset("n_crit_textbook", data=ncrit_arr)
        f.create_dataset("chi_full_GHz", data=chi_full_arr)
        f.create_dataset("chi_eff_n10_GHz", data=chi_eff_arr)
        f.create_dataset("purcell_ratio", data=purcell_ratio)
        f.create_dataset("floquet/n0_ion_all", data=n0_ion_all)
        f.create_dataset("floquet/n1_ion_all", data=n1_ion_all)
        f.create_dataset("floquet/n_ion_min", data=n_ion_min)
        f.create_dataset("floquet/n_ion_ng0", data=n_ion_ng0)
        f.create_dataset("ringup/max_leak_map", data=max_leak_map)
        f.create_dataset("ringup/max_leak0_map", data=max_leak0_map)
        f.create_dataset("ringup/max_leak1_map", data=max_leak1_map)
        f.create_dataset("ringup/med_leak_map", data=med_leak_map)
        f.create_dataset("ringup/ng0_leak_map", data=ng0_leak_map)
        f.create_dataset("ringup/duff_leak_map", data=duff_leak_map)
        f.create_dataset("window/n_safe_1pct", data=n_safe_1pct)
        f.create_dataset("window/n_safe_01pct", data=n_safe_01pct)
        f.create_dataset("window/n_safe_disp_and_qnd", data=n_safe_disp_and_qnd)
        f.create_dataset("window/gamma_m_max_MHz", data=gamma_m_max_mhz)
        f.create_dataset("window/gamma_m_strict_MHz", data=gamma_m_strict_mhz)

    # --- Publication Figure: 3-panel Operating Window Map ---
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.6), dpi=180)

    # Panel (a): 2D Heatmap of worst-case pulse leakage log10(P_leak^max) over (f_d, n_bar)
    ax = axes[0]
    log_leak = np.log10(np.clip(max_leak_map.T, 1e-6, 1.0))
    im = ax.pcolormesh(fd_grid, n_bar_ru, log_leak, shading="auto", cmap="magma", vmin=-5, vmax=0)
    ax.plot(fd_grid, np.minimum(ncrit_arr, 65), color="#00e5ff", ls="--", lw=2.0, label=r"Textbook $n_{\mathrm{crit}} = \Delta^2/(4g^2)$")
    ax.plot(fd_grid, np.minimum(0.5 * ncrit_arr, 65), color="#80d8ff", ls=":", lw=1.6, label=r"$0.5\,n_{\mathrm{crit}}$ (dispersive ceiling)")
    ax.plot(fd_grid, n_ion_min, color="#76ff03", lw=2.0, label=r"Worst-case Floquet $\bar{n}_{\mathrm{ion}}^{\min}$")
    ax.set_xlabel(r"Readout frequency $\omega_d / 2\pi$ (GHz)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(r"(a) Worst-case non-QND leakage $\max_{n_g, s} P_{\mathrm{leak}}$")
    ax.set_xlim(6.0, 8.2)
    ax.set_ylim(2, 65)
    ax.legend(fontsize=7.2, loc="upper left", frameon=True, facecolor="black", labelcolor="white", framealpha=0.65)
    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label(r"$\log_{10}(\max_{n_g, s}\, P_{\mathrm{leak}})$")

    # Panel (b): Safe photon ceilings compared (textbook vs ng=0 vs worst-case 1% & 0.1%)
    ax = axes[1]
    ax.plot(fd_grid, ncrit_arr, color="0.35", ls="--", lw=1.6, label=r"Textbook $n_{\mathrm{crit}}$")
    ax.plot(fd_grid, n_safe_ng0_1pct, color="#ff7f0e", ls=":", lw=1.8, label=r"$n_g=0$ only ($P_{\mathrm{leak}}<1\%$)")
    ax.plot(fd_grid, n_safe_1pct, "o-", color="#d62728", ms=3.0, lw=2.0, label=r"All-$n_g$ safe $\bar{n}_{1\%}$ ($P<10^{-2}$)")
    ax.plot(fd_grid, n_safe_01pct, "s-", color="#1f77b4", ms=2.8, lw=1.8, label=r"All-$n_g$ strict $\bar{n}_{0.1\%}$ ($P<10^{-3}$)")
    ax.fill_between(fd_grid, 0, np.minimum(n_safe_01pct, 0.5 * ncrit_arr), color="#1f77b4", alpha=0.14, label="Reliable QND window")
    ax.set_xlabel(r"Readout frequency $\omega_d / 2\pi$ (GHz)")
    ax.set_ylabel(r"Maximum safe photon number $\bar{n}$")
    ax.set_title(r"(b) Safe $\bar{n}$ saturates instead of scaling as $\Delta^2$")
    ax.set_xlim(6.0, 8.2)
    ax.set_ylim(0, 75)
    ax.legend(fontsize=7.2, loc="upper left", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (c): Achievable readout speed Gamma_m^max / 2pi = (|chi|/2pi) * n_safe vs frequency
    ax = axes[2]
    ax.plot(fd_grid, gamma_m_max_mhz, "o-", color="#d62728", ms=3.2, lw=2.0, label=r"$\Gamma_m^{\max}/2\pi$ ($P<10^{-2}$, $\bar{n} \leq 0.5 n_{\mathrm{crit}}$)")
    ax.plot(fd_grid, gamma_m_strict_mhz, "s-", color="#1f77b4", ms=3.0, lw=1.8, label=r"$\Gamma_m^{\mathrm{strict}}/2\pi$ ($P<10^{-3}$, $\bar{n} \leq 0.5 n_{\mathrm{crit}}$)")
    ax2 = ax.twinx()
    ax2.plot(fd_grid, purcell_ratio * 100.0, color="#2ca02c", ls="--", lw=1.5, label=r"$(g/\Delta)^2$ (%)")
    ax.set_xlabel(r"Readout frequency $\omega_d / 2\pi$ (GHz)")
    ax.set_ylabel(r"Matched-linewidth rate $|\chi|\bar{n}_{\mathrm{safe}}/2\pi$ (MHz)")
    ax2.set_ylabel(r"Bare Purcell factor $(g/\Delta)^2$ (%)", color="#2ca02c")
    ax.set_title(r"(c) Readout speed vs. detuning sweet spot")
    ax.set_xlim(6.0, 8.2)
    ax.set_ylim(0, max(120, float(np.max(gamma_m_max_mhz)) * 1.15))
    ax2.set_ylim(0, 3.0)
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, fontsize=7.0, loc="upper right", frameon=True)
    ax.grid(alpha=0.25)

    fig.suptitle(
        r"Reliable High-Power Dispersive Readout Operating Window for Q-01 "
        r"(Worst-Case Over $n_g \in [0, 0.5]$ and $|0\rangle, |1\rangle$, 40 ns Ramp)",
        fontsize=11,
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_dir / "operating_window_map.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Print summary table of key frequencies + top sweet-spot candidates
    rows = []
    for k, fd in enumerate(fd_grid):
        rows.append({
            "f_d_GHz": float(fd),
            "delta_GHz": float(delta_arr[k]),
            "n_crit": float(ncrit_arr[k]),
            "chi_full_MHz": float(chi_full_arr[k] * 1e3),
            "purcell_pct": float(purcell_ratio[k] * 100.0),
            "n_ion_min_floquet": None if np.isnan(n_ion_min[k]) else float(n_ion_min[k]),
            "n_safe_1pct": float(n_safe_1pct[k]),
            "n_safe_01pct": float(n_safe_01pct[k]),
            "n_safe_ng0_1pct": float(n_safe_ng0_1pct[k]),
            "gamma_m_max_MHz": float(gamma_m_max_mhz[k]),
            "gamma_m_strict_MHz": float(gamma_m_strict_mhz[k]),
            "duff_max_leak_at_n60": float(duff_leak_map[k, -2]),
        })

    # Find best sweet spots with Purcell ratio <= 1% (Delta >= 1.0 GHz, f_d >= 6.3 GHz)
    eligible = [r for r in rows if r["delta_GHz"] >= 1.0]
    top_strict = sorted(eligible, key=lambda r: r["gamma_m_strict_MHz"], reverse=True)[:8]
    top_1pct = sorted(eligible, key=lambda r: r["gamma_m_max_MHz"], reverse=True)[:8]

    summary = {
        "omega_01_GHz": w01,
        "elapsed_s": time.time() - t0,
        "duffing_max_leak_across_entire_grid": float(np.max(duff_leak_map)),
        "top_sweet_spots_strict_01pct": top_strict,
        "top_sweet_spots_1pct": top_1pct,
        "all_frequencies": rows,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"Elapsed: {summary['elapsed_s']:.2f}s")
    print(f"Max Duffing leakage across entire (f_d, n_bar<=65) grid: {summary['duffing_max_leak_across_entire_grid']:.3e}")
    print("\nTop sweet spots (Delta >= 1.0 GHz, strict P_leak < 0.1%):")
    for r in top_strict:
        print(
            f"  f_d={r['f_d_GHz']:.2f} GHz (Delta={r['delta_GHz']:.2f}, ncrit={r['n_crit']:.1f}, "
            f"|chi|={abs(r['chi_full_MHz']):.2f} MHz, (g/D)^2={r['purcell_pct']:.2f}%): "
            f"n_0.1%={r['n_safe_01pct']:.0f}, n_1%={r['n_safe_1pct']:.0f}, n_fl={r['n_ion_min_floquet']}, "
            f"Gamma_strict={r['gamma_m_strict_MHz']:.1f} MHz, Gamma_1%={r['gamma_m_max_MHz']:.1f} MHz"
        )
    print("\nFrequency scan summary (every 0.10 GHz):")
    for r in rows[::2]:
        print(
            f"  f_d={r['f_d_GHz']:.2f}: ncrit={r['n_crit']:5.1f} | n_fl_min={str(r['n_ion_min_floquet']):>5} "
            f"| n_0.1%={r['n_safe_01pct']:4.0f} | n_1%={r['n_safe_1pct']:4.0f} | n_ng0={r['n_safe_ng0_1pct']:4.0f} "
            f"| |chi|={abs(r['chi_full_MHz']):5.2f} MHz | G_strict={r['gamma_m_strict_MHz']:5.1f}"
        )


if __name__ == "__main__":
    main()
