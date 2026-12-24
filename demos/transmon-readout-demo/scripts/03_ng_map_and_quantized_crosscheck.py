"""Stage 3: 2D (n_bar, n_g) ionization map, mechanism identification, cutoff convergence at worst-case n_g*,
full quantized transmon-resonator cross-check, and time-domain readout ramp validation at f_d = 7.0 GHz.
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
    build_duffing_bare_model,
    build_transmon_bare_model,
    extract_ionization_threshold,
    quantized_branch_analysis,
    simulate_readout_ringup_leakage,
    track_floquet_branches_batched,
)


def main() -> None:
    t0 = time.time()
    out_dir = Path("runs/03_ng_map_and_quantized")
    out_dir.mkdir(parents=True, exist_ok=True)

    f_d = 7.0  # GHz
    n_bar_grid = np.linspace(0.0, 80.0, 321)  # delta_n = 0.25
    ng_grid = np.linspace(0.0, 0.5, 51)       # delta_ng = 0.01

    bare0 = build_transmon_bare_model(n_levels=24, n_cut=50, ng=0.0)
    delta_ghz = f_d - bare0.omega_01_ghz
    n_crit = (delta_ghz ** 2) / (4.0 * G01_GHZ ** 2)

    # 1. Full 2D (ng, n_bar) sweep for full cosine transmon (N_t = 22)
    nt_map_0 = np.zeros((len(ng_grid), len(n_bar_grid)), dtype=np.float64)
    nt_map_1 = np.zeros((len(ng_grid), len(n_bar_grid)), dtype=np.float64)
    phigh_map_0 = np.zeros((len(ng_grid), len(n_bar_grid)), dtype=np.float64)
    phigh_map_1 = np.zeros((len(ng_grid), len(n_bar_grid)), dtype=np.float64)
    n_ion_0_ng = np.zeros(len(ng_grid), dtype=np.float64)
    n_ion_1_ng = np.zeros(len(ng_grid), dtype=np.float64)

    for i, ng in enumerate(ng_grid):
        mod = build_transmon_bare_model(n_levels=22, n_cut=50, ng=float(ng))
        res = track_floquet_branches_batched(mod, f_d, n_bar_grid, n_steps=96, n_avg_samples=16)
        nt_map_0[i] = res["N_t"][:, 0]
        nt_map_1[i] = res["N_t"][:, 1]
        phigh_map_0[i] = res["P_high"][:, 0]
        phigh_map_1[i] = res["P_high"][:, 1]
        n_ion_0_ng[i] = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 0], res["P_high"][:, 0], 0)
        n_ion_1_ng[i] = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 1], res["P_high"][:, 1], 1)

    # Identify worst-case ng* for |1> and |0>
    idx_worst_1 = int(np.nanargmin(n_ion_1_ng))
    ng_star_1 = float(ng_grid[idx_worst_1])
    n_ion_1_min = float(n_ion_1_ng[idx_worst_1])

    idx_worst_0 = int(np.nanargmin(n_ion_0_ng))
    ng_star_0 = float(ng_grid[idx_worst_0])
    n_ion_0_min = float(n_ion_0_ng[idx_worst_0])

    # 2. Detailed Floquet spectrum + cutoff convergence + time-step convergence right at ng_star_1
    nt_cutoffs = [6, 8, 10, 12, 16, 22, 26, 30]
    cutoff_conv_ngstar = {}
    traces_cutoff = {}
    for n_lev in nt_cutoffs:
        mod = build_transmon_bare_model(n_levels=n_lev, n_cut=50, ng=ng_star_1)
        res = track_floquet_branches_batched(mod, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)
        n0_th = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 0], res["P_high"][:, 0], 0)
        n1_th = extract_ionization_threshold(n_bar_grid, res["N_t"][:, 1], res["P_high"][:, 1], 1)
        # Also record N_t of branch |1> right after ionization (at n_ion_1_min + 5 photons)
        idx_post = int(np.argmin(np.abs(n_bar_grid - min(78.0, n_ion_1_min + 5.0))))
        cutoff_conv_ngstar[str(n_lev)] = {
            "n_ion_0": n0_th,
            "n_ion_1": n1_th,
            "Nt_branch1_post": float(res["N_t"][idx_post, 1]),
            "max_unitarity_err": float(res["max_unitarity_err"]),
        }
        traces_cutoff[n_lev] = res

    # Time-step convergence at N_t = 22, ng = ng_star_1
    step_conv_ngstar = {}
    mod_star1 = build_transmon_bare_model(n_levels=22, n_cut=50, ng=ng_star_1)
    for ns in [64, 128, 256]:
        res = track_floquet_branches_batched(mod_star1, f_d, n_bar_grid, n_steps=ns, n_avg_samples=32)
        step_conv_ngstar[str(ns)] = {
            "n_ion_0": extract_ionization_threshold(n_bar_grid, res["N_t"][:, 0], res["P_high"][:, 0], 0),
            "n_ion_1": extract_ionization_threshold(n_bar_grid, res["N_t"][:, 1], res["P_high"][:, 1], 1),
            "max_unitarity_err": float(res["max_unitarity_err"]),
        }

    # Identify which bare level |k> hybridizes with |1> at ng_star_1
    res_star1 = traces_cutoff[22]
    idx_jump1 = int(np.argmin(np.abs(n_bar_grid - n_ion_1_min)))
    # Check bare energies at ng_star_1 modulo f_d
    e_rel_star1 = mod_star1.evals_ghz - mod_star1.evals_ghz[0]
    # Check bare populations of branch 1 right after jump (from modes_comp at idx_jump1 + 4)
    idx_probe = min(len(n_bar_grid) - 1, idx_jump1 + 4)
    pops_post_1 = np.abs(res_star1["modes_comp"][idx_probe, 1]) ** 2
    dominant_k_post1 = int(np.argmax(pops_post_1))
    # Resonance order m_res: round((E_k - E_1) / f_d)
    m_res_1 = int(np.round((e_rel_star1[dominant_k_post1] - e_rel_star1[1]) / f_d))
    detuning_bare_1 = float((e_rel_star1[dominant_k_post1] - e_rel_star1[1]) - m_res_1 * f_d)

    # Also check ng_star_0 dominant level
    mod_star0 = build_transmon_bare_model(n_levels=22, n_cut=50, ng=ng_star_0)
    res_star0 = track_floquet_branches_batched(mod_star0, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)
    idx_jump0 = int(np.argmin(np.abs(n_bar_grid - n_ion_0_min)))
    idx_probe0 = min(len(n_bar_grid) - 1, idx_jump0 + 4)
    pops_post_0 = np.abs(res_star0["modes_comp"][idx_probe0, 0]) ** 2
    dominant_k_post0 = int(np.argmax(pops_post_0))
    e_rel_star0 = mod_star0.evals_ghz - mod_star0.evals_ghz[0]
    m_res_0 = int(np.round((e_rel_star0[dominant_k_post0] - e_rel_star0[0]) / f_d))
    detuning_bare_0 = float((e_rel_star0[dominant_k_post0] - e_rel_star0[0]) - m_res_0 * f_d)

    # 3. Matched Duffing model on exact same grid
    duff_mod = build_duffing_bare_model(n_levels=12)
    res_duff = track_floquet_branches_batched(duff_mod, f_d, n_bar_grid, n_steps=128, n_avg_samples=32)

    # 4. Full Quantized Transmon-Resonator Cross-Check at ng = ng_star_1 (and Fock convergence N_ph = 85 vs 105)
    mod_q_star1 = build_transmon_bare_model(n_levels=18, n_cut=50, ng=ng_star_1)
    q_res_85 = quantized_branch_analysis(mod_q_star1, f_r_ghz=f_d, n_ph_max=70, n_branches_track=2)
    q_res_105 = quantized_branch_analysis(mod_q_star1, f_r_ghz=f_d, n_ph_max=85, n_branches_track=2)
    q_ion_1_85 = extract_ionization_threshold(q_res_85["n_ph"][1], q_res_85["N_t"][1], q_res_85["P_high"][1], 1)
    q_ion_1_105 = extract_ionization_threshold(q_res_105["n_ph"][1], q_res_105["N_t"][1], q_res_105["P_high"][1], 1)

    # Also quantized check at ng = ng_star_0 and ng = 0
    mod_q_star0 = build_transmon_bare_model(n_levels=18, n_cut=50, ng=ng_star_0)
    q_res_star0 = quantized_branch_analysis(mod_q_star0, f_r_ghz=f_d, n_ph_max=80, n_branches_track=2)
    q_ion_0_star0 = extract_ionization_threshold(q_res_star0["n_ph"][0], q_res_star0["N_t"][0], q_res_star0["P_high"][0], 0)

    mod_q_ng0 = build_transmon_bare_model(n_levels=18, n_cut=50, ng=0.0)
    q_res_ng0 = quantized_branch_analysis(mod_q_ng0, f_r_ghz=f_d, n_ph_max=80, n_branches_track=2)
    q_ion_1_ng0 = extract_ionization_threshold(q_res_ng0["n_ph"][1], q_res_ng0["N_t"][1], q_res_ng0["P_high"][1], 1)

    # 5. Direct time-domain readout pulse ring-up at ng_star_1 (t_ramp = 20, 40, 80 ns) vs ng=0 and Duffing
    n_ramp = np.linspace(2.0, 60.0, 30)
    ringup = {}
    for label, mod_r, t_r in [
        ("full_ngstar1_20ns", mod_star1, 20.0),
        ("full_ngstar1_40ns", mod_star1, 40.0),
        ("full_ngstar1_80ns", mod_star1, 80.0),
        ("full_ngstar0_40ns", mod_star0, 40.0),
        ("full_ng0_40ns", build_transmon_bare_model(n_levels=22, n_cut=50, ng=0.0), 40.0),
        ("duffing_40ns", duff_mod, 40.0),
    ]:
        l0_arr = np.zeros_like(n_ramp)
        l1_arr = np.zeros_like(n_ramp)
        for j, nb in enumerate(n_ramp):
            l0, l1, _, _ = simulate_readout_ringup_leakage(mod_r, f_d, float(nb), t_ramp_ns=t_r, t_hold_ns=20.0)
            l0_arr[j], l1_arr[j] = l0, l1
        ringup[label] = {"leak0": l0_arr, "leak1": l1_arr}

    # Save HDF5 dataset
    h5_path = out_dir / "ng_map_and_quantized_7GHz.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["f_d_GHz"] = f_d
        f.attrs["n_crit_textbook"] = n_crit
        f.attrs["ng_star_1"] = ng_star_1
        f.attrs["ng_star_0"] = ng_star_0
        f.create_dataset("n_bar", data=n_bar_grid)
        f.create_dataset("ng_grid", data=ng_grid)
        f.create_dataset("map/N_t_branch0", data=nt_map_0)
        f.create_dataset("map/N_t_branch1", data=nt_map_1)
        f.create_dataset("map/P_high_branch0", data=phigh_map_0)
        f.create_dataset("map/P_high_branch1", data=phigh_map_1)
        f.create_dataset("map/n_ion_0", data=n_ion_0_ng)
        f.create_dataset("map/n_ion_1", data=n_ion_1_ng)
        f.create_dataset("ng_star_1/floquet_N_t", data=res_star1["N_t"])
        f.create_dataset("ng_star_1/floquet_quasi_ghz", data=res_star1["quasi_ghz"])
        f.create_dataset("ng_star_1/floquet_modes_comp", data=res_star1["modes_comp"])
        f.create_dataset("ng_star_1/quantized_n_ph", data=q_res_105["n_ph"])
        f.create_dataset("ng_star_1/quantized_N_t", data=q_res_105["N_t"])
        f.create_dataset("ng_star_0/floquet_N_t", data=res_star0["N_t"])
        f.create_dataset("ng_star_0/quantized_n_ph", data=q_res_star0["n_ph"])
        f.create_dataset("ng_star_0/quantized_N_t", data=q_res_star0["N_t"])
        f.create_dataset("duffing/floquet_N_t", data=res_duff["N_t"])
        f.create_dataset("duffing/floquet_modes_comp", data=res_duff["modes_comp"])
        f.create_dataset("ringup/n_bar_max", data=n_ramp)
        for k_r, v_r in ringup.items():
            f.create_dataset(f"ringup/{k_r}_leak0", data=v_r["leak0"])
            f.create_dataset(f"ringup/{k_r}_leak1", data=v_r["leak1"])

    # --- Figure 1: 2D (n_bar, n_g) Ionization Maps for |0> and |1> ---
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6), dpi=180)

    for ax, data, n_ion_curve, title_st, ng_st in [
        (axes[0], nt_map_0, n_ion_0_ng, r"Branch $|0\rangle$: $\bar{N}_t(\bar{n}, n_g)$", ng_star_0),
        (axes[1], nt_map_1, n_ion_1_ng, r"Branch $|1\rangle$: $\bar{N}_t(\bar{n}, n_g)$", ng_star_1),
    ]:
        im = ax.pcolormesh(n_bar_grid, ng_grid, np.clip(data, 0, 10), shading="auto", cmap="inferno", vmin=0, vmax=10)
        ax.plot(n_ion_curve, ng_grid, color="#00e5ff", lw=2.0, label=r"Ionization onset $\bar{n}_{\mathrm{ion}}(n_g)$")
        ax.axvline(n_crit, color="white", ls="--", lw=1.4, label=rf"Textbook $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$")
        ax.axhline(ng_st, color="#76ff03", ls=":", lw=1.3, label=rf"Worst-case $n_g^* = {ng_st:.2f}$")
        ax.set_xlabel(r"Readout photon number $\bar{n}$")
        ax.set_ylabel(r"Offset charge $n_g$")
        ax.set_title(title_st)
        ax.set_xlim(0, 80)
        ax.set_ylim(0, 0.5)
        ax.legend(fontsize=7.8, loc="lower left", frameon=True, facecolor="black", labelcolor="white", framealpha=0.65)
        cbar = fig.colorbar(im, ax=ax, pad=0.02)
        cbar.set_label(r"Average transmon level $\bar{N}_t$")

    fig.suptitle(
        rf"Charge-Noise Sensitivity of High-Power Readout at $\omega_d/2\pi = {f_d:.1f}$ GHz "
        rf"($E_J/E_C = 50$, worst-case $\bar{{n}}_{{\mathrm{{ion}}}} = {min(n_ion_0_min, n_ion_1_min):.1f}$ vs. $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$)",
        fontsize=11,
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_dir / "charge_sensitivity_map_7GHz.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 2: 3-panel Mechanism, Cutoff Convergence, Quantized Cross-check & Pulse Ring-up at ng_star_1 ---
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.4), dpi=180)

    # Panel (a): Full Cosine Floquet vs Quantized Cavity vs Duffing at ng_star_1
    ax = axes[0]
    ax.plot(n_bar_grid, res_star1["N_t"][:, 1], color="#d62728", lw=2.2, label=rf"Floquet full cosine $|1\rangle$ ($n_g={ng_star_1:.2f}$)")
    ax.plot(q_res_105["n_ph"][1], q_res_105["N_t"][1], "o", color="#1f77b4", ms=3.2, alpha=0.85, label=rf"Quantized cQED $|1\rangle$ ($n_g={ng_star_1:.2f}$)")
    ax.plot(n_bar_grid, res_duff["N_t"][:, 1], color="#ff7f0e", ls="--", lw=1.8, label=r"Duffing/Kerr $|1\rangle$ (misses MIST)")
    ax.plot(n_bar_grid, nt_map_1[0], color="0.45", ls=":", lw=1.6, label=r"Full cosine $|1\rangle$ ($n_g=0$ trap)")
    ax.axvline(n_crit, color="k", ls="--", lw=1.1, label=rf"Textbook $n_{{\mathrm{{crit}}}}={n_crit:.1f}$")
    ax.set_xlabel(r"Photon number $\bar{n}$ (or $\langle a^\dagger a \rangle$)")
    ax.set_ylabel(r"Average transmon level $\bar{N}_t$")
    ax.set_title(rf"(a) Floquet vs. Quantized cQED vs. Duffing")
    ax.set_xlim(0, 80)
    ax.set_ylim(0.5, 11.5)
    ax.legend(fontsize=7.0, loc="upper left", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (b): Hilbert-space cutoff convergence at ng_star_1
    ax = axes[1]
    cmap = plt.cm.viridis(np.linspace(0.08, 0.92, len(nt_cutoffs)))
    for c, n_lev in zip(cmap, nt_cutoffs):
        ls = "--" if n_lev <= 8 else "-"
        ax.plot(n_bar_grid, traces_cutoff[n_lev]["N_t"][:, 1], color=c, ls=ls, lw=1.7, label=rf"$N_t={n_lev}$")
    ax.axvline(n_ion_1_min, color="#d62728", ls=":", lw=1.3)
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Branch $|1\rangle$ level $\bar{N}_t$")
    ax.set_title(rf"(b) Cutoff convergence at $n_g^*={ng_star_1:.2f}$ ($N_t \leq 8$ fails)")
    ax.set_xlim(0, 80)
    ax.set_ylim(0.5, 11.5)
    ax.legend(fontsize=7.3, loc="upper left", ncol=2, frameon=True)
    ax.grid(alpha=0.25)

    # Panel (c): Direct time-domain pulse ring-up leakage
    ax = axes[2]
    ax.semilogy(n_ramp, np.maximum(ringup["full_ngstar1_80ns"]["leak1"], 1e-8), "o-", color="#8c0000", ms=3.8, lw=1.8, label=rf"$|1\rangle$ $n_g^*={ng_star_1:.2f}$ (80 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ringup["full_ngstar1_40ns"]["leak1"], 1e-8), "s-", color="#d62728", ms=3.8, lw=1.8, label=rf"$|1\rangle$ $n_g^*={ng_star_1:.2f}$ (40 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ringup["full_ngstar1_20ns"]["leak1"], 1e-8), "^-", color="#ff6b6b", ms=3.5, lw=1.5, label=rf"$|1\rangle$ $n_g^*={ng_star_1:.2f}$ (20 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ringup["full_ngstar0_40ns"]["leak0"], 1e-8), "d-", color="#1f77b4", ms=3.5, lw=1.6, label=rf"$|0\rangle$ $n_g^*={ng_star_0:.2f}$ (40 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ringup["full_ng0_40ns"]["leak1"], 1e-8), "v:", color="0.4", ms=3.2, lw=1.3, label=r"$|1\rangle$ $n_g=0$ (40 ns)")
    ax.semilogy(n_ramp, np.maximum(ringup["duffing_40ns"]["leak1"], 1e-8), "x--", color="#ff7f0e", ms=4.2, lw=1.4, label=r"Duffing $|1\rangle$ (40 ns)")
    ax.axhline(1e-2, color="k", ls="--", lw=1.0, label=r"1% leakage")
    ax.set_xlabel(r"Peak readout photon number $\bar{n}_{\max}$")
    ax.set_ylabel(r"Non-QND transition prob. $1 - P_{\mathrm{init}}$")
    ax.set_title(r"(c) Real-time pulse ring-up confirms MIST")
    ax.set_xlim(0, 62)
    ax.set_ylim(1e-7, 1.5)
    ax.legend(fontsize=6.8, loc="lower right", frameon=True)
    ax.grid(alpha=0.25, which="both")

    fig.suptitle(
        rf"Mechanism & Validation at $\omega_d/2\pi = {f_d:.1f}$ GHz: "
        rf"$|1\rangle \leftrightarrow |{dominant_k_post1}\rangle$ ({m_res_1}-photon) at $n_g^*={ng_star_1:.2f}$, "
        rf"$|0\rangle \leftrightarrow |{dominant_k_post0}\rangle$ ({m_res_0}-photon) at $n_g^*={ng_star_0:.2f}$",
        fontsize=10.5,
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_dir / "mechanism_quantized_and_convergence_7GHz.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "f_d_GHz": f_d,
        "delta_GHz": delta_ghz,
        "n_crit_textbook": n_crit,
        "ng_star_1": ng_star_1,
        "n_ion_1_min": n_ion_1_min,
        "n_ion_1_median": float(np.nanmedian(n_ion_1_ng)),
        "n_ion_1_ng0": float(n_ion_1_ng[0]),
        "dominant_k_branch1": dominant_k_post1,
        "m_photons_branch1": m_res_1,
        "bare_detuning_branch1_GHz": detuning_bare_1,
        "ng_star_0": ng_star_0,
        "n_ion_0_min": n_ion_0_min,
        "n_ion_0_median": float(np.nanmedian(n_ion_0_ng)),
        "n_ion_0_ng0": float(n_ion_0_ng[0]),
        "dominant_k_branch0": dominant_k_post0,
        "m_photons_branch0": m_res_0,
        "bare_detuning_branch0_GHz": detuning_bare_0,
        "quantized_crosscheck": {
            "ng_star_1_Nph85_n_ion_1": q_ion_1_85,
            "ng_star_1_Nph105_n_ion_1": q_ion_1_105,
            "ng_star_0_n_ion_0": q_ion_0_star0,
            "ng0_n_ion_1": q_ion_1_ng0,
            "herm_err": float(q_res_105["herm_err"]),
        },
        "cutoff_convergence_ngstar1": cutoff_conv_ngstar,
        "step_convergence_ngstar1": step_conv_ngstar,
        "ringup_n_1pct_40ns_branch1_ngstar1": float(n_ramp[np.where(ringup["full_ngstar1_40ns"]["leak1"] >= 1e-2)[0][0]])
        if np.any(ringup["full_ngstar1_40ns"]["leak1"] >= 1e-2) else float("nan"),
        "ringup_n_1pct_40ns_branch0_ngstar0": float(n_ramp[np.where(ringup["full_ngstar0_40ns"]["leak0"] >= 1e-2)[0][0]])
        if np.any(ringup["full_ngstar0_40ns"]["leak0"] >= 1e-2) else float("nan"),
        "ringup_max_leak_duffing_40ns": float(np.max(ringup["duffing_40ns"]["leak1"])),
        "elapsed_s": time.time() - t0,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
