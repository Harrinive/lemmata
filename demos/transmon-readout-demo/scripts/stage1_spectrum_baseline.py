"""Stage 1: Bare transmon spectrum, charge dispersion, and dispersive/Duffing baseline.

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

Saves full float64 datasets to `runs/stage1_spectrum_baseline.h5`, runs charge-basis
truncation convergence checks, cross-checks 2nd-order dispersive perturbation against
exact quantized ED at n=0,1, and generates slide-readable Figure 1.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_GHZ,
    coupling_calibration,
    perturbation_dispersive_shifts,
    solve_bare_transmon,
    solve_duffing_model,
    solve_quantized_transmon_resonator,
)


def run_simulation(h5_path: Path) -> None:
    print("[1/5] Calibrating bare transmon and coupling convention")
    cal = coupling_calibration(EJ_GHZ, EC_GHZ, G_GHZ, n_ch=50)

    print("[2/5] Charge-basis truncation convergence ladder (N_ch = 8, 10, 12, 16, 25, 45)")
    nch_ladder = np.array([8, 10, 12, 16, 25, 45], dtype=np.int32)
    n_lev_check = 15
    # Measure lowest 15 transition energies E_k - E_0 at ng = 0.25 (broken parity)
    ladder_evals = np.zeros((len(nch_ladder), n_lev_check), dtype=np.float64)
    ladder_disp10 = np.zeros(len(nch_ladder), dtype=np.float64)
    for idx, n_ch in enumerate(nch_ladder):
        ev_0, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_ch=int(n_ch), n_levels=n_lev_check)
        ev_25, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=int(n_ch), n_levels=n_lev_check)
        ev_5, _, _ = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.5, n_ch=int(n_ch), n_levels=n_lev_check)
        ladder_evals[idx] = ev_25 - ev_25[0]
        # Charge dispersion of level k=10 (well above barrier)
        ladder_disp10[idx] = abs((ev_5[10] - ev_5[0]) - (ev_0[10] - ev_0[0]))

    print("[3/5] Sweeping exact bare spectrum vs offset charge ng in [0, 0.5]")
    ng_grid = np.linspace(0.0, 0.5, 201, dtype=np.float64)
    n_levels = 16
    n_ch_prod = 45
    evals_ng = np.zeros((len(ng_grid), n_levels), dtype=np.float64)
    n_op_ng0 = None
    n_op_ng25 = None
    for i, ng in enumerate(ng_grid):
        ev, _, n_op = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_ch=n_ch_prod, n_levels=n_levels)
        evals_ng[i] = ev
        if i == 0:
            n_op_ng0 = n_op
        if abs(ng - 0.25) < 1e-12:
            n_op_ng25 = n_op

    # Reference ground energy E_0(ng=0)
    e0_ref = float(evals_ng[0, 0])
    rel_evals_ng = evals_ng - e0_ref
    # Cosine potential barrier height above ground state:
    # V(phi) = -E_J cos(phi) has min -E_J and max +E_J; barrier top is at +E_J
    barrier_top_rel = EJ_GHZ - e0_ref

    # Peak-to-peak charge dispersion and max |dE_k/dng| for each level k
    disp_ptp_ghz = np.max(rel_evals_ng, axis=0) - np.min(rel_evals_ng, axis=0)
    # Transition dispersion delta(E_k - E_0)
    trans_ng = rel_evals_ng - rel_evals_ng[:, 0:1]
    trans_disp_ptp_ghz = np.max(trans_ng, axis=0) - np.min(trans_ng, axis=0)
    d_ng = ng_grid[1] - ng_grid[0]
    max_slope_ghz = np.max(np.abs(np.gradient(trans_ng, d_ng, axis=0)), axis=0)

    # Duffing comparison
    duff_evals, duff_nop = solve_duffing_model(cal["f01_ghz"], cal["alpha_ghz"], n_levels=n_levels)

    print("[4/5] Computing dispersive shift chi(f_r), Lamb shift, n_crit, and Purcell factor")
    fr_grid = np.linspace(3.5, 9.0, 551, dtype=np.float64)
    # Mask immediate pole neighborhood |f_r - f01| < 0.25 or |f_r - f12| < 0.25 only for plotting/summary
    ev0, _, nop0 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_ch=n_ch_prod, n_levels=24)
    pt_full = perturbation_dispersive_shifts(ev0, nop0, cal["g_ch_ghz"], fr_grid, include_counter_rotating=True)
    pt_rwa = perturbation_dispersive_shifts(ev0, nop0, cal["g_ch_ghz"], fr_grid, include_counter_rotating=False)

    delta_grid = fr_grid - cal["f01_ghz"]
    alpha = cal["alpha_ghz"]
    g = cal["g_ghz"]
    # Textbook 3-level RWA dispersive shift (full pull chi = f_r^{(1)} - f_r^{(0)})
    chi_textbook_rwa = 2.0 * (g**2) * alpha / (delta_grid * (delta_grid - alpha))
    ncrit_grid = (delta_grid**2) / (4.0 * g**2)
    purcell_ratio = (g / delta_grid) ** 2

    print("[5/5] Cross-checking perturbation theory vs full quantized ED at f_r = 7.0 GHz")
    fr_check = 7.0
    ed_check = solve_quantized_transmon_resonator(
        EJ_GHZ, EC_GHZ, cal["g_ch_ghz"], fr_check, ng=0.0, n_t=16, n_r=12, n_ch=40, n_max_track=3
    )
    lamb_ed = float(ed_check["fr_dressed_ghz"][0, 0] - fr_check)
    chi1_ed = float(ed_check["fr_dressed_ghz"][1, 0] - ed_check["fr_dressed_ghz"][0, 0])
    pt_at_7 = perturbation_dispersive_shifts(ev0, nop0, cal["g_ch_ghz"], np.array([fr_check]), include_counter_rotating=True)
    lamb_pt = float(pt_at_7["lamb_ghz"][0])
    chi1_pt = float(pt_at_7["chi1_ghz"][0])
    pt_rwa_7 = perturbation_dispersive_shifts(ev0, nop0, cal["g_ch_ghz"], np.array([fr_check]), include_counter_rotating=False)
    chi1_rwa_7 = float(pt_rwa_7["chi1_ghz"][0])

    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as f:
        meta = f.create_group("params")
        for k, v in cal.items():
            meta.attrs[k] = float(v)
        meta.attrs["ej_ghz"] = EJ_GHZ
        meta.attrs["ec_ghz"] = EC_GHZ
        meta.attrs["ej_over_ec"] = EJ_GHZ / EC_GHZ
        meta.attrs["e0_ref_ghz"] = e0_ref
        meta.attrs["barrier_top_rel_ghz"] = barrier_top_rel
        meta.attrs["cosine_well_depth_ghz"] = 2.0 * EJ_GHZ

        conv = f.create_group("convergence")
        conv.create_dataset("nch_ladder", data=nch_ladder)
        conv.create_dataset("evals_ng025_ghz", data=ladder_evals)
        conv.create_dataset("disp10_ghz", data=ladder_disp10)

        spec = f.create_group("spectrum")
        spec.create_dataset("ng_grid", data=ng_grid)
        spec.create_dataset("evals_ng_ghz", data=evals_ng)
        spec.create_dataset("rel_evals_ng_ghz", data=rel_evals_ng)
        spec.create_dataset("trans_ng_ghz", data=trans_ng)
        spec.create_dataset("disp_ptp_ghz", data=disp_ptp_ghz)
        spec.create_dataset("trans_disp_ptp_ghz", data=trans_disp_ptp_ghz)
        spec.create_dataset("max_slope_ghz", data=max_slope_ghz)
        spec.create_dataset("duffing_evals_ghz", data=duff_evals)
        spec.create_dataset("n_op_ng0", data=n_op_ng0)
        spec.create_dataset("n_op_ng25", data=n_op_ng25)

        disp = f.create_group("dispersive")
        disp.create_dataset("fr_grid_ghz", data=fr_grid)
        disp.create_dataset("delta_ghz", data=delta_grid)
        disp.create_dataset("lamb_full_ghz", data=pt_full["lamb_ghz"])
        disp.create_dataset("chi1_full_ghz", data=pt_full["chi1_ghz"])
        disp.create_dataset("chi1_rwa_ghz", data=pt_rwa["chi1_ghz"])
        disp.create_dataset("chi1_textbook_rwa_ghz", data=chi_textbook_rwa)
        disp.create_dataset("ncrit", data=ncrit_grid)
        disp.create_dataset("purcell_ratio", data=purcell_ratio)

        chk = f.create_group("ed_crosscheck_7ghz")
        chk.attrs["fr_ghz"] = fr_check
        chk.attrs["lamb_ed_ghz"] = lamb_ed
        chk.attrs["lamb_pt_ghz"] = lamb_pt
        chk.attrs["chi1_ed_ghz"] = chi1_ed
        chk.attrs["chi1_pt_ghz"] = chi1_pt
        chk.attrs["chi1_rwa_ghz"] = chi1_rwa_7
        chk.attrs["chi1_rel_diff_pt_vs_ed"] = abs(chi1_pt - chi1_ed) / abs(chi1_ed)
        chk.attrs["lamb_rel_diff_pt_vs_ed"] = abs(lamb_pt - lamb_ed) / abs(lamb_ed)

    # Summary stdout
    print("\n=== Stage 1 Summary ===")
    print(f"f01 = {cal['f01_ghz']:.6f} GHz, f12 = {cal['f12_ghz']:.6f} GHz, alpha = {cal['alpha_ghz']:.6f} GHz")
    print(f"|<0|n|1>| exact = {cal['n01_exact']:.6f} vs harmonic n_zpf = {cal['n_zpf_harmonic']:.6f}")
    print(f"g_ch/2pi = {cal['g_ch_ghz']:.6f} GHz (g_01/2pi = {cal['g_ghz']:.4f} GHz; raw nbar scale = {cal['raw_nbar_scale_factor']:.4f})")
    print(f"Cosine barrier top above |0>: {barrier_top_rel:.4f} GHz (2*E_J/h = {2*EJ_GHZ:.2f} GHz)")
    print("\nLevel | E_k(0)-E_0 [GHz] | Duffing [GHz] | Diff [GHz] | Charge disp [MHz] | Max |dE/dng| [GHz]")
    for k in range(13):
        ek = rel_evals_ng[0, k]
        ed = duff_evals[k]
        print(
            f"  {k:2d}  | {ek:16.5f} | {ed:13.5f} | {ek - ed:+10.5f} | "
            f"{trans_disp_ptp_ghz[k]*1e3:17.5e} | {max_slope_ghz[k]:15.5e}"
        )
    print("\nCharge-basis convergence max |E(N_ch) - E(45)| across k=0..14 [GHz]:")
    for idx, n_ch in enumerate(nch_ladder):
        err = np.max(np.abs(ladder_evals[idx] - ladder_evals[-1]))
        print(f"  N_ch = {n_ch:2d} (dim={2*n_ch+1:3d}): max_err = {err:.3e} GHz, disp10 = {ladder_disp10[idx]:.12f} GHz")
    print("\n7.0 GHz dispersive cross-check:")
    print(f"  Lamb: PT = {lamb_pt*1e3:+.4f} MHz, ED = {lamb_ed*1e3:+.4f} MHz (rel diff {abs(lamb_pt-lamb_ed)/abs(lamb_ed):.3e})")
    print(f"  chi1: PT(full) = {chi1_pt*1e3:+.4f} MHz, PT(RWA) = {chi1_rwa_7*1e3:+.4f} MHz, ED = {chi1_ed*1e3:+.4f} MHz (rel diff {abs(chi1_pt-chi1_ed)/abs(chi1_ed):.3e})")
    # Also check beyond-nearest-neighbor charge matrix elements at ng=0 and ng=0.25
    print("\nSelected charge matrix elements |<0|n|k>|:")
    for k in range(1, 10):
        print(f"  k={k}: ng=0 -> {abs(n_op_ng0[0, k]):.4e},  ng=0.25 -> {abs(n_op_ng25[0, k]):.4e}")


def make_figure(h5_path: Path, fig_path: Path) -> None:
    with h5py.File(h5_path, "r") as f:
        ng = f["spectrum/ng_grid"][:]
        trans_ng = f["spectrum/trans_ng_ghz"][:]
        duff = f["spectrum/duffing_evals_ghz"][:]
        disp_ptp = f["spectrum/trans_disp_ptp_ghz"][:]
        max_slope = f["spectrum/max_slope_ghz"][:]
        barrier_top = float(f["params"].attrs["barrier_top_rel_ghz"])
        f01 = float(f["params"].attrs["f01_ghz"])
        alpha = float(f["params"].attrs["alpha_ghz"])

    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 12.5,
        "legend.fontsize": 9.5,
        "xtick.labelsize": 10.5,
        "ytick.labelsize": 10.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.7), dpi=200)

    # Panel (a): Exact transmon levels vs ng compared to Duffing and cosine barrier
    colors = plt.cm.viridis(np.linspace(0.06, 0.90, 9))
    for k in range(9):
        lw = 2.2 if k in (0, 1) else 1.6
        ax1.plot(ng, trans_ng[:, k], color=colors[k], lw=lw)
        y_pos = trans_ng[-1, k]
        # Avoid slight crowding between near-degenerate |6> (26.67) and |7> (27.38) at ng=0.5
        if k == 6:
            y_pos -= 0.45
        elif k == 7:
            y_pos += 0.45
        ax1.text(0.508, y_pos, f"$|{k}\\rangle$", va="center", ha="left", fontsize=9.2, color=colors[k])
        # Duffing horizontal dashed ticks on left side for k=1..8
        if 1 <= k <= 8:
            ax1.plot([0.0, 0.16], [duff[k], duff[k]], color="#c43c35", ls="--", lw=1.25, alpha=0.9)

    ax1.plot([], [], color="#2c7fb8", lw=2.0, label="Exact cosine transmon $E_k(n_g) - E_0$")
    ax1.plot([], [], color="#c43c35", ls="--", lw=1.3, label="Duffing oscillator (no barrier, $n_g$-flat)")
    ax1.axhline(barrier_top, color="#333333", ls=":", lw=1.6, label=f"Cosine barrier top ({barrier_top:.1f} GHz)")
    ax1.axhspan(barrier_top, 45.0, color="#f2e6d8", alpha=0.35, zorder=0)
    ax1.text(0.185, barrier_top + 0.55, "Unbound rotor states ($k \\geq 6$)", ha="left", va="bottom",
             fontsize=9.0, color="#6b4423", style="italic")

    ax1.set_xlim(0.0, 0.565)
    ax1.set_ylim(-1.5, 44.5)
    ax1.set_xlabel("Offset charge $n_g$")
    ax1.set_ylabel("Transition energy $(E_k - E_0)/h$ [GHz]")
    ax1.set_title("(a) Exact cosine spectrum vs. Duffing ($E_J/E_C = 50$)")
    ax1.legend(loc="upper left", frameon=True, framealpha=0.95)

    # Panel (b): Charge dispersion and max dispersion slope vs level index k
    ks = np.arange(1, 13)
    disp_mhz = disp_ptp[ks] * 1e3
    slope_mhz = max_slope[ks] * 1e3

    ax2.semilogy(ks, disp_mhz, "o-", color="#1b6ca8", lw=2.0, ms=6.2, label="Peak-to-peak dispersion $\\delta E_k / h$ [MHz]")
    ax2.semilogy(ks, slope_mhz, "s--", color="#d95f02", lw=1.7, ms=5.5, label="Max slope $\\max|dE_k/dn_g|/h$ [MHz]")

    ax2.axvline(5.5, color="#333333", ls=":", lw=1.5)
    ax2.axvspan(5.5, 12.5, color="#f2e6d8", alpha=0.35, zorder=0)
    ax2.text(5.7, 2.2e0, "Above cosine\nbarrier ($k \\geq 6$)", ha="left", va="bottom",
             fontsize=9.2, color="#6b4423", style="italic")

    ax2.annotate(
        f"$k=1$: {disp_mhz[0]*1e3:.1f} kHz\n(charge-insensitive)",
        xy=(1.05, disp_mhz[0]), xytext=(1.9, 6.0e-2),
        arrowprops=dict(arrowstyle="->", color="#1b6ca8", lw=1.1),
        fontsize=9.0, color="#1b6ca8",
    )
    ax2.annotate(
        f"$k=6$: {disp_mhz[5]/1e3:.2f} GHz\n($1.5\\times 10^5\\times$ larger)",
        xy=(6, disp_mhz[5]), xytext=(6.6, 1.3e2),
        arrowprops=dict(arrowstyle="->", color="#1b6ca8", lw=1.1),
        fontsize=9.0, color="#1b6ca8",
    )

    ax2.set_xlim(0.6, 12.4)
    ax2.set_ylim(2e-3, 4e4)
    ax2.set_xticks(ks)
    ax2.set_xlabel("Transmon eigenstate index $k$")
    ax2.set_ylabel("Charge sensitivity [MHz]")
    ax2.set_title("(b) Exponential explosion of $n_g$ sensitivity above $|4\\rangle$")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.95)
    ax2.grid(True, which="major", ls=":", alpha=0.35)

    fig.suptitle(
        f"Fixed-Frequency Transmon Baseline ($E_J/h = 14.0$ GHz, $E_C/h = 0.28$ GHz, $\\omega_{{01}}/2\\pi = {f01:.3f}$ GHz, $\\alpha/2\\pi = {alpha:.3f}$ GHz)",
        fontsize=12.5, y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path, dpi=200)
    plt.close(fig)
    print(f"Saved figure to {fig_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    h5_path = ROOT / "runs" / "stage1_spectrum_baseline.h5"
    fig_path = ROOT / "figs" / "fig1_bare_transmon_spectrum.png"

    if not args.plot_only:
        run_simulation(h5_path)
    make_figure(h5_path, fig_path)


if __name__ == "__main__":
    main()
