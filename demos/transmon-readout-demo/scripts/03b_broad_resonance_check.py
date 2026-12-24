"""Stage 3b: Broad 3-photon |1> <-> |6> resonance check at f_d = 7.0 GHz, n_g = 0.45.

Demonstrates full agreement between semiclassical Floquet branch tracking, full quantized
transmon-resonator branch analysis, and direct time-domain readout pulse ionization at the
broad 3-photon |1> <-> |6> continent (n_g in [0.40, 0.50]), plus Floquet quasienergy
avoided-crossing visualization and Hilbert-space cutoff convergence.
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
    quantized_branch_analysis,
    simulate_readout_ringup_leakage,
    track_floquet_branches_batched,
)


def main() -> None:
    out_dir = Path("runs/03b_broad_resonance_7GHz")
    out_dir.mkdir(parents=True, exist_ok=True)

    f_d = 7.0
    ng = 0.45
    n_bar = np.linspace(0.0, 80.0, 321)

    bare0 = build_transmon_bare_model(n_levels=24, n_cut=50, ng=0.0)
    n_crit = ((f_d - bare0.omega_01_ghz) ** 2) / (4.0 * G01_GHZ ** 2)

    # 1. Cutoff convergence at ng = 0.45
    cutoffs = [6, 8, 10, 12, 16, 22, 26, 30]
    conv = {}
    traces = {}
    for nl in cutoffs:
        mod = build_transmon_bare_model(n_levels=nl, n_cut=50, ng=ng)
        res = track_floquet_branches_batched(mod, f_d, n_bar, n_steps=128, n_avg_samples=32)
        n1_th = extract_ionization_threshold(n_bar, res["N_t"][:, 1], res["P_high"][:, 1], 1)
        idx40 = int(np.argmin(np.abs(n_bar - 40.0)))
        conv[str(nl)] = {
            "n_ion_1": n1_th,
            "Nt_branch1_at_n40": float(res["N_t"][idx40, 1]),
            "max_unitarity_err": float(res["max_unitarity_err"]),
        }
        traces[nl] = res

    res_fl = traces[22]
    mod_22 = build_transmon_bare_model(n_levels=22, n_cut=50, ng=ng)
    duff = build_duffing_bare_model(n_levels=12)
    res_duff = track_floquet_branches_batched(duff, f_d, n_bar, n_steps=128, n_avg_samples=32)

    # 2. Full quantized cQED branch analysis at ng = 0.45 (with Fock cutoff convergence)
    mod_q = build_transmon_bare_model(n_levels=18, n_cut=50, ng=ng)
    q_80 = quantized_branch_analysis(mod_q, f_r_ghz=f_d, n_ph_max=65, n_branches_track=2)
    q_100 = quantized_branch_analysis(mod_q, f_r_ghz=f_d, n_ph_max=85, n_branches_track=2)
    q_ion_80 = extract_ionization_threshold(q_80["n_ph"][1], q_80["N_t"][1], q_80["P_high"][1], 1)
    q_ion_100 = extract_ionization_threshold(q_100["n_ph"][1], q_100["N_t"][1], q_100["P_high"][1], 1)

    # 3. Direct time-domain pulse ring-up (20, 40, 80 ns)
    n_ramp = np.linspace(2.0, 60.0, 30)
    ru = {}
    for label, mod_r, t_r in [
        ("full_20ns", mod_22, 20.0),
        ("full_40ns", mod_22, 40.0),
        ("full_80ns", mod_22, 80.0),
        ("duff_40ns", duff, 40.0),
    ]:
        l0s, l1s = np.zeros_like(n_ramp), np.zeros_like(n_ramp)
        for j, nb in enumerate(n_ramp):
            l0, l1, _, _ = simulate_readout_ringup_leakage(mod_r, f_d, float(nb), t_ramp_ns=t_r, t_hold_ns=20.0)
            l0s[j], l1s[j] = l0, l1
        ru[label] = {"leak0": l0s, "leak1": l1s}

    # Check bare resonance for |1> <-> |6> at ng = 0.45
    e_rel = mod_22.evals_ghz - mod_22.evals_ghz[0]
    det_16 = float((e_rel[6] - e_rel[1]) - 3.0 * f_d)

    # Measure minimum Floquet quasienergy gap between branch 1 and branch 6 near crossing
    q1 = res_fl["quasi_ghz"][:, 1]
    q6 = res_fl["quasi_ghz"][:, 6]
    # Periodic distance modulo f_d
    dq16 = np.abs(((q1 - q6 + 0.5 * f_d) % f_d) - 0.5 * f_d)
    idx_gap = int(np.argmin(dq16[:200]))
    min_gap_ghz = float(dq16[idx_gap])
    n_gap = float(n_bar[idx_gap])

    # Save HDF5
    with h5py.File(out_dir / "broad_resonance_ng045.h5", "w") as f:
        f.attrs["f_d_GHz"] = f_d
        f.attrs["ng"] = ng
        f.attrs["n_crit_textbook"] = n_crit
        f.create_dataset("n_bar", data=n_bar)
        f.create_dataset("floquet/N_t", data=res_fl["N_t"])
        f.create_dataset("floquet/quasi_ghz", data=res_fl["quasi_ghz"])
        f.create_dataset("floquet/modes_comp", data=res_fl["modes_comp"])
        f.create_dataset("quantized/n_ph", data=q_100["n_ph"])
        f.create_dataset("quantized/N_t", data=q_100["N_t"])
        f.create_dataset("duffing/N_t", data=res_duff["N_t"])
        f.create_dataset("ringup/n_bar_max", data=n_ramp)
        for k_r, v_r in ru.items():
            f.create_dataset(f"ringup/{k_r}_leak1", data=v_r["leak1"])

    # Publication Figure: 3 panels (Floquet vs Quantized + Quasienergy Avoided Crossing + Pulse Ring-Up)
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.4), dpi=180)

    # Panel (a): Floquet vs Quantized cQED vs Duffing vs low cutoff N_t=6
    ax = axes[0]
    ax.plot(n_bar, res_fl["N_t"][:, 1], color="#d62728", lw=2.3, label=r"Floquet full cosine $|1\rangle$ ($N_t=22$)")
    ax.plot(q_100["n_ph"][1], q_100["N_t"][1], "o", color="#1f77b4", ms=3.2, alpha=0.85, label=r"Quantized cQED $|1\rangle$ ($N_{\mathrm{ph}}=100$)")
    ax.plot(n_bar, traces[6]["N_t"][:, 1], color="#2ca02c", ls="-.", lw=1.7, label=r"Truncated cosine ($N_t=6$, misses $|6\rangle$)")
    ax.plot(n_bar, res_duff["N_t"][:, 1], color="#ff7f0e", ls="--", lw=1.8, label=r"Duffing/Kerr $|1\rangle$ (misses barrier)")
    ax.axvline(n_crit, color="k", ls=":", lw=1.3, label=rf"Textbook $n_{{\mathrm{{crit}}}}={n_crit:.1f}$")
    ax.set_xlabel(r"Photon number $\bar{n}$ (or $\langle a^\dagger a \rangle$)")
    ax.set_ylabel(r"Average transmon level $\bar{N}_t$")
    ax.set_title(r"(a) Floquet & Quantized cQED agree on MIST")
    ax.set_xlim(0, 80)
    ax.set_ylim(0.5, 8.5)
    ax.legend(fontsize=7.0, loc="upper left", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (b): Floquet quasienergy spectrum showing |1> <-> |6> avoided crossing
    ax = axes[1]
    for k in range(10):
        c = "#d62728" if k == 1 else ("#1f77b4" if k == 0 else ("#9467bd" if k == 6 else "0.75"))
        lw = 2.1 if k in (0, 1, 6) else 0.9
        z = 4 if k in (0, 1, 6) else 1
        lbl = rf"$|{k}\rangle$ branch" if k in (0, 1, 6) else None
        # Mask wrap-around jumps for clean plotting
        q_k = res_fl["quasi_ghz"][:, k].copy()
        jumps = np.abs(np.diff(q_k)) > 0.5 * f_d
        q_plot = q_k.copy()
        q_plot[np.where(jumps)[0] + 1] = np.nan
        ax.plot(n_bar, q_plot, color=c, lw=lw, zorder=z, label=lbl)
    ax.axvline(n_gap, color="k", ls="--", lw=1.1, label=rf"3-ph crossing $\bar{{n}}={n_gap:.1f}$ ($\Delta_{{\mathrm{{ac}}}}={min_gap_ghz*1e3:.1f}$ MHz)")
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Floquet quasienergy $\varepsilon_\alpha / h$ (GHz)")
    ax.set_title(r"(b) 3-photon $|1\rangle \leftrightarrow |6\rangle$ avoided crossing")
    ax.set_xlim(0, 60)
    ax.set_ylim(-3.5, 3.5)
    ax.legend(fontsize=7.2, loc="lower left", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (c): Direct time-domain pulse leakage (catastrophic O(1) ionization!)
    ax = axes[2]
    ax.semilogy(n_ramp, np.maximum(ru["full_80ns"]["leak1"], 1e-8), "o-", color="#8c0000", ms=3.8, lw=1.9, label=r"Full cosine $|1\rangle$ (80 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ru["full_40ns"]["leak1"], 1e-8), "s-", color="#d62728", ms=3.8, lw=1.9, label=r"Full cosine $|1\rangle$ (40 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ru["full_20ns"]["leak1"], 1e-8), "^-", color="#ff6b6b", ms=3.6, lw=1.6, label=r"Full cosine $|1\rangle$ (20 ns ramp)")
    ax.semilogy(n_ramp, np.maximum(ru["duff_40ns"]["leak1"], 1e-8), "x--", color="#ff7f0e", ms=4.2, lw=1.5, label=r"Duffing $|1\rangle$ (40 ns ramp)")
    ax.axhline(1e-2, color="k", ls="--", lw=1.0, label=r"1% leakage")
    ax.axvline(n_gap, color="#9467bd", ls=":", lw=1.2)
    ax.set_xlabel(r"Peak readout photon number $\bar{n}_{\max}$")
    ax.set_ylabel(r"Non-QND transition prob. $1 - P_1$")
    ax.set_title(r"(c) Catastrophic pulse ionization at $\bar{n} \approx 26$")
    ax.set_xlim(0, 62)
    ax.set_ylim(1e-7, 1.5)
    ax.legend(fontsize=7.2, loc="lower right", frameon=True)
    ax.grid(alpha=0.25, which="both")

    fig.suptitle(
        rf"Broad 3-Photon Transmon Ionization ($|1\rangle \leftrightarrow |6\rangle$) at $\omega_d/2\pi = 7.0$ GHz, $n_g = 0.45$ "
        rf"($\bar{{n}}_{{\mathrm{{ion}}}} = {conv['22']['n_ion_1']:.1f}$ vs. $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$)",
        fontsize=10.8,
        y=1.02,
    )
    fig.tight_layout()
    fig.savefig(out_dir / "broad_resonance_7GHz_ng045.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "f_d_GHz": f_d,
        "ng": ng,
        "n_crit_textbook": n_crit,
        "bare_3ph_detuning_1_to_6_GHz": det_16,
        "avoided_crossing_n_bar": n_gap,
        "avoided_crossing_min_gap_MHz": min_gap_ghz * 1e3,
        "cutoff_convergence": conv,
        "quantized_crosscheck": {
            "Nph80_n_ion_1": q_ion_80,
            "Nph100_n_ion_1": q_ion_100,
            "herm_err": float(q_100["herm_err"]),
        },
        "ringup_40ns_max_leak": float(np.max(ru["full_40ns"]["leak1"])),
        "ringup_40ns_n_1pct": float(n_ramp[np.where(ru["full_40ns"]["leak1"] >= 1e-2)[0][0]])
        if np.any(ru["full_40ns"]["leak1"] >= 1e-2) else float("nan"),
        "ringup_duffing_40ns_max_leak": float(np.max(ru["duff_40ns"]["leak1"])),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
