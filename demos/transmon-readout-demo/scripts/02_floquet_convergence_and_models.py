"""Stage 2: Floquet convergence checks (N_t, n_steps, delta_n) and Full Cosine vs. Duffing model comparison.

Tests a representative above-qubit readout frequency f_d = 7.0 GHz (Delta = 1.70 GHz,
textbook n_crit = 71.9) across:
1. Hilbert-space cutoff N_t = 6, 8, 12, 16, 22, 28, 34 (showing under-resolved cutoffs fail!)
2. Time-step convergence n_steps = 64, 128, 256 per drive period
3. Matched-coordinate comparison of Full Cosine transmon vs. Kerr/Duffing oscillator
4. Direct time-domain pulse ring-up verification (smooth ramp up + hold + ramp down)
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

import json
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
    build_duffing_bare_model,
    build_transmon_bare_model,
    extract_ionization_threshold,
    simulate_readout_ringup_leakage,
    track_floquet_branches,
)


def main() -> None:
    out_dir = Path("runs/02_floquet_convergence_and_models")
    out_dir.mkdir(parents=True, exist_ok=True)

    f_d = 7.0  # GHz
    n_bar_grid = np.linspace(0.0, 80.0, 321)  # delta_n = 0.25 photons

    ref_bare = build_transmon_bare_model(n_levels=24, n_cut=45, ng=0.0)
    delta_ghz = f_d - ref_bare.omega_01_ghz
    n_crit_textbook = (delta_ghz ** 2) / (4.0 * G01_GHZ ** 2)

    # 1. Hilbert-space cutoff convergence at ng = 0 and ng = 0.25
    nt_cutoffs = [6, 8, 12, 16, 22, 24, 28, 34]
    conv_results = {"ng0": {}, "ng25": {}}
    branch_traces_ng0 = {}

    for ng_label, ng_val in [("ng0", 0.0), ("ng25", 0.25)]:
        for n_lev in nt_cutoffs:
            model = build_transmon_bare_model(n_levels=n_lev, n_cut=50, ng=ng_val)
            res = track_floquet_branches(model, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)
            n_ion_0 = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 0], res["P_high"][:, 0], 0)
            n_ion_1 = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 1], res["P_high"][:, 1], 1)
            # Also track quasienergy difference (AC Stark shift) at n_bar = 10 (pre-ionization)
            idx10 = int(np.argmin(np.abs(n_bar_grid - 10.0)))
            dq10 = float(res["quasi_ghz"][idx10, 1] - res["quasi_ghz"][idx10, 0])
            # Wrap into nearest branch of w01
            dq10 = ((dq10 - ref_bare.omega_01_ghz + 0.5 * f_d) % f_d) - 0.5 * f_d + ref_bare.omega_01_ghz
            conv_results[ng_label][str(n_lev)] = {
                "n_ion_0": n_ion_0,
                "n_ion_1": n_ion_1,
                "w01_dressed_at_n10_GHz": dq10,
                "max_unitarity_err": float(np.max(res["unitarity_err"])),
            }
            if ng_label == "ng0":
                branch_traces_ng0[n_lev] = res

    # 2. Time-step convergence at N_t = 24, ng = 0
    step_counts = [64, 128, 256]
    step_conv = {}
    model_24_ng0 = build_transmon_bare_model(n_levels=24, n_cut=50, ng=0.0)
    for ns in step_counts:
        res = track_floquet_branches(model_24_ng0, f_d, n_bar_grid, n_steps=ns, n_avg_samples=32)
        n_ion_0 = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 0], res["P_high"][:, 0], 0)
        n_ion_1 = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 1], res["P_high"][:, 1], 1)
        idx10 = int(np.argmin(np.abs(n_bar_grid - 10.0)))
        dq10 = float(res["quasi_ghz"][idx10, 1] - res["quasi_ghz"][idx10, 0])
        dq10 = ((dq10 - ref_bare.omega_01_ghz + 0.5 * f_d) % f_d) - 0.5 * f_d + ref_bare.omega_01_ghz
        step_conv[str(ns)] = {
            "n_ion_0": n_ion_0,
            "n_ion_1": n_ion_1,
            "w01_dressed_at_n10_GHz": dq10,
            "max_unitarity_err": float(np.max(res["unitarity_err"])),
        }

    # 3. Matched Duffing/Kerr model comparison on the exact same n_bar_grid
    duff_model = build_duffing_bare_model(n_levels=12)
    res_duff = track_floquet_branches(duff_model, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)
    duff_n_ion_0 = extract_ionization_threshold(n_bar_grid, res_duff["N_t"][:, 0], res_duff["P_high"][:, 0], 0)
    duff_n_ion_1 = extract_ionization_threshold(n_bar_grid, res_duff["N_t"][:, 1], res_duff["P_high"][:, 1], 1)

    # Also reuse N_t = 24 results for model comparison
    model_24_ng25 = build_transmon_bare_model(n_levels=24, n_cut=50, ng=0.25)
    res_full_ng0 = branch_traces_ng0[24]
    res_full_ng25 = track_floquet_branches(model_24_ng25, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)

    # 4. Direct time-domain readout pulse ring-up test (t_ramp = 40 ns, t_hold = 20 ns)
    n_ramp_grid = np.linspace(2.0, 60.0, 30)
    leak0_ng0 = np.zeros_like(n_ramp_grid)
    leak1_ng0 = np.zeros_like(n_ramp_grid)
    leak0_ng25 = np.zeros_like(n_ramp_grid)
    leak1_ng25 = np.zeros_like(n_ramp_grid)
    leak0_duff = np.zeros_like(n_ramp_grid)
    leak1_duff = np.zeros_like(n_ramp_grid)

    for i, nb in enumerate(n_ramp_grid):
        l0, l1, _, _ = simulate_readout_ringup_leakage(model_24_ng0, f_d, float(nb), t_ramp_ns=40.0, t_hold_ns=20.0)
        leak0_ng0[i], leak1_ng0[i] = l0, l1
        l0, l1, _, _ = simulate_readout_ringup_leakage(model_24_ng25, f_d, float(nb), t_ramp_ns=40.0, t_hold_ns=20.0)
        leak0_ng25[i], leak1_ng25[i] = l0, l1
        l0, l1, _, _ = simulate_readout_ringup_leakage(duff_model, f_d, float(nb), t_ramp_ns=40.0, t_hold_ns=20.0)
        leak0_duff[i], leak1_duff[i] = l0, l1

    # Save HDF5 including complex128 Floquet modes
    h5_path = out_dir / "floquet_convergence_and_models.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["f_d_GHz"] = f_d
        f.attrs["n_crit_textbook"] = n_crit_textbook
        f.create_dataset("n_bar", data=n_bar_grid)
        f.create_dataset("full_cosine_ng0/N_t", data=res_full_ng0["N_t"])
        f.create_dataset("full_cosine_ng0/quasi_ghz", data=res_full_ng0["quasi_ghz"])
        f.create_dataset("full_cosine_ng0/P_high", data=res_full_ng0["P_high"])
        f.create_dataset("full_cosine_ng0/modes_comp", data=res_full_ng0["modes_comp"])
        f.create_dataset("full_cosine_ng25/N_t", data=res_full_ng25["N_t"])
        f.create_dataset("full_cosine_ng25/quasi_ghz", data=res_full_ng25["quasi_ghz"])
        f.create_dataset("full_cosine_ng25/modes_comp", data=res_full_ng25["modes_comp"])
        f.create_dataset("duffing/N_t", data=res_duff["N_t"])
        f.create_dataset("duffing/quasi_ghz", data=res_duff["quasi_ghz"])
        f.create_dataset("duffing/modes_comp", data=res_duff["modes_comp"])
        f.create_dataset("ringup/n_bar_max", data=n_ramp_grid)
        f.create_dataset("ringup/leak0_ng0", data=leak0_ng0)
        f.create_dataset("ringup/leak1_ng0", data=leak1_ng0)
        f.create_dataset("ringup/leak0_ng25", data=leak0_ng25)
        f.create_dataset("ringup/leak1_ng25", data=leak1_ng25)
        f.create_dataset("ringup/leak0_duff", data=leak0_duff)
        f.create_dataset("ringup/leak1_duff", data=leak1_duff)
        for n_lev in nt_cutoffs:
            f.create_dataset(f"cutoff_convergence/Nt_{n_lev}/N_t_comp", data=branch_traces_ng0[n_lev]["N_t"][:, :2])

    # Plot figure: 3 panels
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.3), dpi=180)

    # Panel (a): Full cosine vs Duffing branch average N_t
    ax = axes[0]
    ax.plot(n_bar_grid, res_full_ng0["N_t"][:, 0], color="#1f77b4", lw=2.0, label=r"Full cosine $|0\rangle$ ($n_g=0$)")
    ax.plot(n_bar_grid, res_full_ng0["N_t"][:, 1], color="#d62728", lw=2.0, label=r"Full cosine $|1\rangle$ ($n_g=0$)")
    ax.plot(n_bar_grid, res_full_ng25["N_t"][:, 1], color="#9467bd", lw=1.6, ls="-.", label=r"Full cosine $|1\rangle$ ($n_g=0.25$)")
    ax.plot(n_bar_grid, res_duff["N_t"][:, 0], color="#1f77b4", lw=1.4, ls="--", alpha=0.8, label=r"Duffing $|0\rangle$")
    ax.plot(n_bar_grid, res_duff["N_t"][:, 1], color="#ff7f0e", lw=1.6, ls="--", label=r"Duffing $|1\rangle$")
    ax.axvline(n_crit_textbook, color="k", ls=":", lw=1.4, label=rf"Textbook $n_{{\mathrm{{crit}}}}={n_crit_textbook:.1f}$")
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Period-averaged transmon level $\bar{N}_t$")
    ax.set_title(r"(a) Full cosine vs. Duffing at $\omega_d/2\pi = 7.0$ GHz")
    ax.set_ylim(-0.3, 12.0)
    ax.set_xlim(0, 80)
    ax.legend(fontsize=7.2, loc="upper left", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (b): Hilbert-space cutoff convergence for branch |1> at ng=0
    ax = axes[1]
    cmap = plt.cm.viridis(np.linspace(0.1, 0.92, len(nt_cutoffs)))
    for c, n_lev in zip(cmap, nt_cutoffs):
        ls = "--" if n_lev <= 8 else "-"
        lw = 1.6 if n_lev <= 12 else 1.8
        ax.plot(n_bar_grid, branch_traces_ng0[n_lev]["N_t"][:, 1], color=c, ls=ls, lw=lw, label=rf"$N_t = {n_lev}$")
    ax.axvline(n_crit_textbook, color="k", ls=":", lw=1.2)
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Branch $|1\rangle$ level $\bar{N}_t$")
    ax.set_title(r"(b) Cutoff convergence ($N_t \leq 8$ misses MIST)")
    ax.set_ylim(0.5, 11.5)
    ax.set_xlim(0, 80)
    ax.legend(fontsize=7.5, loc="upper left", ncol=2, frameon=True)
    ax.grid(alpha=0.25)

    # Panel (c): Time-domain readout pulse leakage (40 ns ramp + 20 ns hold)
    ax = axes[2]
    ax.semilogy(n_ramp_grid, np.maximum(leak1_ng0, 1e-8), "o-", color="#d62728", ms=4, lw=1.8, label=r"Full cosine $|1\rangle$ ($n_g=0$)")
    ax.semilogy(n_ramp_grid, np.maximum(leak0_ng0, 1e-8), "s-", color="#1f77b4", ms=3.5, lw=1.6, label=r"Full cosine $|0\rangle$ ($n_g=0$)")
    ax.semilogy(n_ramp_grid, np.maximum(leak1_ng25, 1e-8), "^-.", color="#9467bd", ms=4, lw=1.6, label=r"Full cosine $|1\rangle$ ($n_g=0.25$)")
    ax.semilogy(n_ramp_grid, np.maximum(leak1_duff, 1e-8), "x--", color="#ff7f0e", ms=4.5, lw=1.5, label=r"Duffing $|1\rangle$")
    ax.axhline(1e-2, color="0.4", ls="--", lw=1.0, label=r"1% leakage threshold")
    ax.set_xlabel(r"Peak readout photon number $\bar{n}_{\max}$")
    ax.set_ylabel(r"Non-QND transition probability $1 - P_{\mathrm{init}}$")
    ax.set_title(r"(c) Time-domain pulse ring-up (40 ns ramp)")
    ax.set_ylim(1e-7, 1.5)
    ax.set_xlim(0, 62)
    ax.legend(fontsize=7.2, loc="lower right", frameon=True)
    ax.grid(alpha=0.25, which="both")

    fig.suptitle(
        rf"Transmon Ionization vs. Duffing Approximation at $\omega_d/2\pi = {f_d:.1f}$ GHz "
        rf"($\Delta/2\pi = {delta_ghz:.2f}$ GHz, $n_{{\mathrm{{crit}}}} = {n_crit_textbook:.1f}$)",
        fontsize=11,
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_dir / "floquet_convergence_and_models.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "f_d_GHz": f_d,
        "delta_GHz": delta_ghz,
        "n_crit_textbook": n_crit_textbook,
        "cutoff_convergence": conv_results,
        "step_convergence": step_conv,
        "duffing_n_ion_0": duff_n_ion_0,
        "duffing_n_ion_1": duff_n_ion_1,
        "ringup_leak1_ng0_at_n20_30_40": {
            f"n_{nb:.0f}": float(leak1_ng0[int(np.argmin(np.abs(n_ramp_grid - nb)))])
            for nb in [10, 20, 30, 40, 50]
        },
        "ringup_leak1_ng25_at_n20_30_40": {
            f"n_{nb:.0f}": float(leak1_ng25[int(np.argmin(np.abs(n_ramp_grid - nb)))])
            for nb in [10, 20, 30, 40, 50]
        },
        "ringup_leak1_duff_at_n20_30_40": {
            f"n_{nb:.0f}": float(leak1_duff[int(np.argmin(np.abs(n_ramp_grid - nb)))])
            for nb in [10, 20, 30, 40, 50]
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
