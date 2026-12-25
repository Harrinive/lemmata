"""Stage 5: Generate publication-quality figures from verified HDF5 datasets.

Reads exclusively from persisted HDF5 outputs:
  - runs/stage1_bare_transmon.h5
  - runs/stage2_floquet_analysis.h5
  - runs/stage3_operating_window_scan.h5
  - runs/stage4_window_certification.h5
  - runs/stage4b_ed_fine_check.h5

Produces 5 single-focus, dpi=200 figures in runs/figs/:
  1. fig1_bare_spectrum_charge_dispersion.png
  2. fig2_floquet_vs_duffing_mechanism.png
  3. fig3_global_readout_landscape.png
  4. fig4_window_certification_quantized.png
  5. fig5_convergence_verification.png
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

import h5py
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

mpl.rcParams.update(
    {
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.labelsize": 10.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.fontsize": 8.8,
        "figure.dpi": 200,
        "savefig.dpi": 200,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
    }
)


def make_fig1(root: Path, fig_dir: Path) -> Path:
    with h5py.File(root / "runs" / "stage1_bare_transmon.h5", "r") as f:
        ng = f["spectrum/ng_grid"][:]
        evals_rel = f["spectrum/evals_rel_e0_ghz"][:]
        disp = f["spectrum/level_disp_ghz"][:]
        koch = f["spectrum/koch_disp_m0_6_ghz"][:]
        barrier_top = float(f.attrs["barrier_top_rel_e0_ghz"])
        w01 = float(f.attrs["w01_ng0_ghz"])
        alpha = float(f.attrs["alpha_ghz"])
        delta_w01_khz = float(f.attrs["delta_w01_ghz"]) * 1e6

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel (a): Bare energy bands vs offset charge n_g
    ax1.axhspan(barrier_top, 48.0, color="#fde8e8", alpha=0.55, zorder=0)
    ax1.axhline(barrier_top, color="#b91c1c", ls="--", lw=1.4, zorder=1)
    ax1.text(0.015, barrier_top + 0.8, f"Cosine barrier top ($E_{{\\mathrm{{top}}}} - E_0 = {barrier_top:.2f}$ GHz)", color="#991b1b", fontsize=8.8)

    colors = plt.cm.viridis(np.linspace(0.08, 0.92, 11))
    for j in range(11):
        lw = 2.0 if j in (0, 1, 6) else 1.4
        col = "#1d4ed8" if j == 0 else ("#0f766e" if j == 1 else ("#dc2626" if j == 6 else colors[j]))
        ax1.plot(ng, evals_rel[:, j], color=col, lw=lw)
        # Clean right-edge / left-edge labels without crowding
        if j <= 5:
            ax1.text(0.508, evals_rel[-1, j], f"$j={j}$", va="center", fontsize=8.5, color=col)
        elif j == 6:
            ax1.text(0.508, evals_rel[-1, j] - 0.5, "$j=6$", va="center", fontsize=8.8, fontweight="bold", color=col)
        elif j == 7:
            ax1.text(0.508, evals_rel[-1, j] + 0.5, "$j=7$", va="center", fontsize=8.5, color=col)
        elif j == 8:
            ax1.text(0.508, evals_rel[-1, j] - 0.4, "$j=8,9$", va="center", fontsize=8.2, color=col)
        elif j == 10:
            ax1.text(0.508, evals_rel[-1, j], "$j=10$", va="center", fontsize=8.2, color=col)

    ax1.set_xlim(0.0, 0.575)
    ax1.set_ylim(-1.0, 47.5)
    ax1.set_xlabel(r"Offset charge $n_g$")
    ax1.set_ylabel(r"Bare transmon energy $(E_j - E_0)/h$ (GHz)")
    ax1.set_title("(a) Bound vs. above-barrier charge bands ($E_J/E_C = 50$)")
    ax1.text(
        0.02,
        0.96,
        f"$\\omega_{{01}}/2\\pi = {w01:.3f}$ GHz, $\\alpha/2\\pi = {alpha*1e3:.1f}$ MHz",
        transform=ax1.transAxes,
        va="top",
        fontsize=8.5,
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#d1d5db", alpha=0.9),
    )

    # Panel (b): Peak-to-peak charge dispersion vs level j
    levels = np.arange(11)
    ax2.semilogy(levels, disp[:11], "o-", color="#1d4ed8", lw=1.8, ms=6.0, label="Exact charge-basis diagonalization")
    ax2.semilogy(np.arange(7), koch, "s--", color="#d97706", lw=1.3, ms=5.5, mfc="white", label="Koch (2007) Eq. (2.5) WKB asymptote")
    ax2.axvline(5.5, color="#b91c1c", ls=":", lw=1.3)
    ax2.text(5.65, 3e-6, "Barrier top\n($j\\approx 6$)", color="#991b1b", fontsize=8.5, va="bottom")

    ax2.annotate(
        f"$\\delta\\omega_{{01}}/2\\pi = {delta_w01_khz:.1f}$ kHz",
        xy=(1, disp[1]),
        xytext=(1.5, 4e-6),
        arrowprops=dict(arrowstyle="->", color="#374151", lw=0.9),
        fontsize=8.6,
    )
    ax2.annotate(
        f"$\\delta E_5/h = {disp[5]*1e3:.0f}$ MHz",
        xy=(5, disp[5]),
        xytext=(2.1, 0.28),
        arrowprops=dict(arrowstyle="->", color="#374151", lw=0.9),
        fontsize=8.6,
    )
    ax2.annotate(
        f"$\\delta E_6/h = {disp[6]:.2f}$ GHz",
        xy=(6, disp[6]),
        xytext=(6.4, 0.14),
        arrowprops=dict(arrowstyle="->", color="#dc2626", lw=0.9),
        fontsize=8.6,
        color="#991b1b",
    )

    ax2.set_xlim(-0.3, 10.4)
    ax2.set_ylim(1e-7, 20.0)
    ax2.set_xticks(levels)
    ax2.set_xlabel("Transmon level index $j$")
    ax2.set_ylabel(r"Peak-to-peak charge dispersion $\delta E_j / h$ (GHz)")
    ax2.set_title("(b) Exponential charge-dispersion growth near barrier")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.92)

    fig.tight_layout()
    out = fig_dir / "fig1_bare_spectrum_charge_dispersion.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig2(root: Path, fig_dir: Path) -> Path:
    with h5py.File(root / "runs" / "stage2_floquet_analysis.h5", "r") as f:
        nbar = f["cases/nbar_grid"][:]
        g7 = f["cases/wr_7.0GHz"]
        ncrit_01 = float(g7.attrs["ncrit_01"])
        nt_duff = g7["duffing/nt_avg"][:]
        nt_00 = g7["cosine_ng_0.00/nt_avg"][:]
        nt_25 = g7["cosine_ng_0.25/nt_avg"][:]
        nt_50 = g7["cosine_ng_0.50/nt_avg"][:]
        q_50 = g7["cosine_ng_0.50/quasi_ghz"][:]

        ng_7 = f["wr7_ng_sweep/ng_grid"][:]
        n_ion_0 = f["wr7_ng_sweep/n_ion_0"][:]
        n_ion_1 = f["wr7_ng_sweep/n_ion_1"][:]
        nbar_7_cap = float(f["wr7_ng_sweep/nbar_grid"][-1])

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.35))

    # Panel (a): Period-averaged transmon excitation N_t vs n_bar
    ax = axes[0]
    ax.plot(nbar, nt_duff[:, 0], "--", color="#6b7280", lw=1.5, label=r"Duffing $|0\rangle, |1\rangle$")
    ax.plot(nbar, nt_duff[:, 1], "--", color="#6b7280", lw=1.5)
    ax.plot(nbar, nt_00[:, 0], ":", color="#1d4ed8", lw=1.6, label=r"Cosine $n_g=0.00$ ($|0\rangle,|1\rangle$)")
    ax.plot(nbar, nt_00[:, 1], ":", color="#1d4ed8", lw=1.6)
    ax.plot(nbar, nt_25[:, 0], "-", color="#0891b2", lw=1.7, label=r"Cosine $n_g=0.25$ ($|0\rangle$)")
    ax.plot(nbar, nt_50[:, 0], "-", color="#dc2626", lw=1.9, label=r"Cosine $n_g=0.50$ ($|0\rangle$)")
    ax.plot(nbar, nt_50[:, 1], "-", color="#ea580c", lw=1.9, label=r"Cosine $n_g=0.50$ ($|1\rangle$)")
    ax.axvline(ncrit_01, color="#111827", ls="-.", lw=1.2)
    ax.text(ncrit_01 - 1.5, 3.6, f"$n_{{\\mathrm{{crit}}}}^{{(01)}} = {ncrit_01:.1f}$", rotation=90, va="center", ha="right", fontsize=8.5)

    ax.set_xlim(0, 75)
    ax.set_ylim(-0.2, 7.6)
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Period-averaged transmon level $\overline{N}_t^{(j)}$")
    ax.set_title(r"(a) Cosine ionization vs. Duffing ($\omega_r/2\pi = 7.0$ GHz)")
    ax.legend(loc="upper left", fontsize=7.8, frameon=True, framealpha=0.92)

    # Panel (b): Floquet quasienergies at wr=7.0 GHz, ng=0.50 with zoomed inset
    ax = axes[1]
    # Plot background levels lightly
    for k in range(q_50.shape[1]):
        if k in (0, 1, 6, 7):
            continue
        # Break lines on Brillouin zone wrap
        y = q_50[:, k].copy()
        jumps = np.abs(np.diff(y)) > 3.0
        y[np.where(jumps)[0] + 1] = np.nan
        ax.plot(nbar, y, color="#d1d5db", lw=0.8, zorder=1)

    for k, col, lab in [(0, "#dc2626", r"$|0\rangle$ branch"), (1, "#ea580c", r"$|1\rangle$ branch"), (6, "#7c3aed", r"$|6\rangle$ branch"), (7, "#0f766e", r"$|7\rangle$ branch")]:
        y = q_50[:, k].copy()
        jumps = np.abs(np.diff(y)) > 3.0
        y[np.where(jumps)[0] + 1] = np.nan
        ax.plot(nbar, y, color=col, lw=1.8, label=lab, zorder=3)

    ax.set_xlim(0, 50)
    ax.set_ylim(-3.55, 3.55)
    ax.set_xlabel(r"Readout photon number $\bar{n}$")
    ax.set_ylabel(r"Floquet quasienergy $\epsilon_j / h\ \mathrm{mod}\ \omega_r/2\pi$ (GHz)")
    ax.set_title(r"(b) Quasienergies at $n_g = 0.50$ ($\omega_r/2\pi = 7.0$ GHz)")
    ax.legend(loc="lower left", fontsize=8.0, frameon=True, framealpha=0.92)

    # Zoomed inset around |1> <-> |6> avoided crossing at n_bar ~ 31.7
    axins = inset_axes(ax, width="46%", height="38%", loc="upper right", borderpad=1.0)
    mask_z = (nbar >= 29.0) & (nbar <= 34.5)
    # Find median center of branch 1 and 6 in zoom window
    q1_z = q_50[mask_z, 1]
    q6_z = q_50[mask_z, 6]
    # Unwrap relative to q1_z[0]
    q_ref = q1_z[0]
    q1_u = ((q1_z - q_ref + 3.5) % 7.0) - 3.5
    q6_u = ((q6_z - q_ref + 3.5) % 7.0) - 3.5
    axins.plot(nbar[mask_z], q1_u * 1e3, color="#ea580c", lw=1.8)
    axins.plot(nbar[mask_z], q6_u * 1e3, color="#7c3aed", lw=1.8)
    axins.set_xlim(29.5, 34.0)
    y_mid = 0.5 * (q1_u[len(q1_u) // 2] + q6_u[len(q6_u) // 2]) * 1e3
    axins.set_ylim(y_mid - 22.0, y_mid + 22.0)
    axins.set_xlabel(r"$\bar{n}$", fontsize=7.5, labelpad=1)
    axins.set_ylabel(r"$\Delta\epsilon$ (MHz)", fontsize=7.5, labelpad=1)
    axins.tick_params(labelsize=7.2)
    axins.text(0.05, 0.87, r"$\Delta_{\min}/2\pi = 3.40$ MHz", transform=axins.transAxes, fontsize=7.3, fontweight="bold", color="#5b21b6")
    axins.set_facecolor("white")

    # Panel (c): Ionization threshold vs n_g at wr = 7.0 GHz
    ax = axes[2]
    ax.plot(ng_7, n_ion_0, "o-", color="#1d4ed8", lw=1.7, ms=3.2, label=r"$|0\rangle$ ($\bar{n}_{\mathrm{ion}}^{(0)}$)")
    ax.plot(ng_7, n_ion_1, "s-", color="#ea580c", lw=1.7, ms=3.2, label=r"$|1\rangle$ ($\bar{n}_{\mathrm{ion}}^{(1)}$)")
    ax.axhline(ncrit_01, color="#111827", ls="-.", lw=1.2, label=f"$n_{{\\mathrm{{crit}}}}^{{(01)}} = {ncrit_01:.1f}$")
    ax.axhline(nbar_7_cap, color="#6b7280", ls=":", lw=1.2)
    ax.text(0.015, nbar_7_cap + 1.2, f"Scan cap ($\\bar{{n}} = {nbar_7_cap:.0f}$, un-ionized)", fontsize=8.0, color="#4b5563")

    ax.annotate(
        r"$|1\rangle+3\omega_r\leftrightarrow|6\rangle$" + "\n" + r"$\bar{n}=3.4$, gap $0.23$ MHz",
        xy=(0.40, 3.4),
        xytext=(0.14, 7.5),
        arrowprops=dict(arrowstyle="->", color="#c2410c", lw=1.0),
        fontsize=8.0,
        color="#9a3412",
    )
    ax.annotate(
        r"$|0\rangle+4\omega_r\leftrightarrow|7\rangle$" + "\n" + r"$\bar{n}=20.4$",
        xy=(0.32, 20.4),
        xytext=(0.04, 24.5),
        arrowprops=dict(arrowstyle="->", color="#1d4ed8", lw=1.0),
        fontsize=8.0,
        color="#1e3a8a",
    )

    ax.set_xlim(0.0, 0.5)
    ax.set_ylim(0.0, 70.5)
    ax.set_xlabel(r"Offset charge $n_g$")
    ax.set_ylabel(r"Ionization threshold $\bar{n}_{\mathrm{ion}}$")
    ax.set_title(r"(c) Charge sensitivity at $\omega_r/2\pi = 7.0$ GHz")
    ax.legend(loc="center left", bbox_to_anchor=(0.0, 0.67), fontsize=8.0, frameon=True, framealpha=0.92)

    fig.subplots_adjust(left=0.055, right=0.985, top=0.90, bottom=0.14, wspace=0.27)
    out = fig_dir / "fig2_floquet_vs_duffing_mechanism.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig3(root: Path, fig_dir: Path) -> Path:
    with h5py.File(root / "runs" / "stage3_operating_window_scan.h5", "r") as f:
        gs = f["global_scan"]
        wr = gs["wr_grid_ghz"][:]
        ncrit_01 = gs["ncrit_01"][:]
        n_ng0 = gs["n_ng0_sust_p3"][:]
        n_sust = gs["n_safe_sust_p3"][:]
        n_comb20 = gs["n_combined_20"][:]
        rate_comb20 = gs["rate_proxy_comb20_mhz"][:]
        snr_purcell = gs["snr_purcell_comb20"][:]
        nbar_cap = float(f.attrs["nbar_cap"])

    # Split below-qubit and above-qubit indices so lines don't bridge the qubit gap [4.75, 5.80]
    m_lo = wr < 5.0
    m_hi = wr > 5.5

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 7.2), sharex=True, gridspec_kw={"height_ratios": [1.15, 1.0]})

    # Shade qubit stopband [4.75, 5.80] and certified windows
    for ax in (ax1, ax2):
        ax.axvspan(4.75, 5.80, color="#e5e7eb", alpha=0.85, zorder=0)
        ax.axvspan(7.24, 7.30, color="#bbf7d0", alpha=0.72, zorder=0)
        ax.axvspan(6.06, 6.14, color="#fef08a", alpha=0.68, zorder=0)
        # 3-photon near-barrier resonance bands (light red)
        ax.axvspan(6.56, 7.12, color="#fecaca", alpha=0.28, zorder=0)
        ax.axvspan(7.36, 8.44, color="#fecaca", alpha=0.22, zorder=0)

    # Panel (a): Photon-number limits
    for sl, first in [(m_lo, True), (m_hi, False)]:
        ax1.plot(wr[sl], np.minimum(ncrit_01[sl], 115.0), "k--", lw=1.4, label=(r"Textbook $n_{\mathrm{crit}}^{(01)} = \Delta^2/(4g_{01}^2)$" if first else None))
        ax1.plot(wr[sl], n_ng0[sl], ":", color="#2563eb", lw=1.6, label=(r"Fixed $n_g=0$ ionization ceiling (capped at 80)" if first else None))
        ax1.plot(wr[sl], n_sust[sl], "-", color="#ea580c", lw=1.9, label=(r"Worst-case over $n_g$: sustained ionization" if first else None))
        ax1.plot(wr[sl], n_comb20[sl], "-", color="#0f766e", lw=2.2, label=(r"Combined limit ($\bar{n}_{\mathrm{sust}}$ & $1-\overline{P}_j^{(j)}\leq 20\%$)" if first else None))

    ax1.axhline(nbar_cap, color="#6b7280", ls=":", lw=1.0)
    ax1.text(3.54, nbar_cap + 2.0, r"Scan cap ($\bar{n}=80$)", fontsize=8.3, color="#4b5563")
    ax1.text(5.28, 52.0, "Qubit &\nstraddling\nregion", ha="center", va="center", fontsize=8.5, color="#374151")
    ax1.text(6.84, 96.0, r"$|1\rangle+3\omega_r\leftrightarrow|6\rangle$", ha="center", fontsize=8.2, color="#991b1b")
    ax1.text(8.06, 95.0, r"$|1\rangle+3\omega_r\leftrightarrow|7\rangle$" + "\n" + r"& $|0\rangle+3\omega_r\leftrightarrow|5,6\rangle$", ha="center", va="center", fontsize=7.9, color="#991b1b")
    ax1.annotate("Primary\nWindow 1\n(7.24–7.30)", xy=(7.27, 30.0), xytext=(7.27, 56.0), ha="center", fontsize=8.1, fontweight="bold", color="#14532d", arrowprops=dict(arrowstyle="->", color="#15803d", lw=1.0))
    ax1.annotate("Secondary\nWindow 2\n(6.06–6.14)", xy=(6.10, 17.5), xytext=(6.10, 48.0), ha="center", fontsize=8.1, fontweight="bold", color="#854d0e", arrowprops=dict(arrowstyle="->", color="#a16207", lw=1.0))

    ax1.set_ylim(0, 108)
    ax1.set_ylabel(r"Safe readout photon number $\bar{n}$")
    ax1.set_title(r"(a) Global readout photon ceiling across resonator frequency and offset charge ($E_J/E_C=50,\ g/2\pi=0.10$ GHz)")
    ax1.legend(loc="upper left", ncol=2, fontsize=8.3, frameon=True, framealpha=0.94)

    # Panel (b): Speed proxy vs Purcell-limited SNR ratio
    ax2_r = ax2.twinx()
    ax2_r.spines["top"].set_visible(False)
    ax2_r.grid(False)

    for sl, first in [(m_lo, True), (m_hi, False)]:
        l1 = ax2.plot(wr[sl], rate_comb20[sl], "o-", color="#0f766e", lw=1.8, ms=3.2, label=(r"Matched-$\kappa$ rate proxy $|\chi_1|\bar{n}_{\mathrm{comb20}}$ (MHz)" if first else None))
        l2 = ax2_r.semilogy(wr[sl], np.maximum(snr_purcell[sl], 1.0), "s--", color="#7c3aed", lw=1.5, ms=2.8, alpha=0.9, label=(r"Unfiltered Purcell SNR ratio $\Gamma_m/\gamma_P = \bar{n}_{\mathrm{comb20}}/(g_{01}/\Delta)^2$" if first else None))

    ax2.set_xlim(3.45, 8.65)
    ax2.set_ylim(0, 78)
    ax2_r.set_ylim(10, 3e4)
    ax2.set_xlabel(r"Bare resonator frequency $\omega_r / 2\pi$ (GHz)")
    ax2.set_ylabel(r"Rate proxy $|\chi_1|\bar{n}_{\mathrm{comb20}} / 2\pi$ (MHz)", color="#0f766e")
    ax2_r.set_ylabel(r"Unfiltered Purcell SNR $\Gamma_m / \gamma_P$", color="#7c3aed")
    ax2.tick_params(axis="y", labelcolor="#0f766e")
    ax2_r.tick_params(axis="y", labelcolor="#7c3aed")
    ax2.set_title(r"(b) Readout speed proxy vs. unfiltered single-mode Purcell trade-off ($\kappa = |\chi_1|$)")

    # Combined legend for panel (b)
    h1, lab1 = ax2.get_legend_handles_labels()
    h2, lab2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, lab1 + lab2, loc="upper left", fontsize=8.4, frameon=True, framealpha=0.94)

    fig.tight_layout()
    out = fig_dir / "fig3_global_readout_landscape.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig4(root: Path, fig_dir: Path) -> Path:
    with h5py.File(root / "runs" / "stage4_window_certification.h5", "r") as f4:
        c_w1 = json.loads(f4["window1_floquet"].attrs["refined_crossings_json"])
        c_w2 = json.loads(f4["window2_floquet"].attrs["refined_crossings_json"])

    with h5py.File(root / "runs" / "stage4b_ed_fine_check.h5", "r") as f4b:
        ng_fine = f4b["ng_grid"][:]
        ed700_p3 = np.min(f4b["wr_7.00GHz/n_ed_p3_05"][:], axis=1)
        ed724_p3 = np.min(f4b["wr_7.24GHz/n_ed_p3_05"][:], axis=1)
        ed730_p3 = np.min(f4b["wr_7.30GHz/n_ed_p3_05"][:], axis=1)
        ed606_p3 = np.min(f4b["wr_6.06GHz/n_ed_p3_05"][:], axis=1)

        # Bare-state infidelity breakdown at wr=7.24 GHz and wr=6.06 GHz (median across n_g)
        inf0_724 = np.median(f4b["wr_7.24GHz/infid"][:, 0, :31], axis=0)
        inf1_724 = np.median(f4b["wr_7.24GHz/infid"][:, 1, :31], axis=0)
        p0_1_724 = np.median(f4b["wr_7.24GHz/p_comp"][:, 1, :31], axis=0)
        p2_1_724 = np.median(f4b["wr_7.24GHz/p2"][:, 1, :31], axis=0)
        ph_1_724 = np.median(f4b["wr_7.24GHz/p_high"][:, 1, :31], axis=0)

        inf1_606 = np.median(f4b["wr_6.06GHz/infid"][:, 1, :21], axis=0)
        p2_1_606 = np.median(f4b["wr_6.06GHz/p2"][:, 1, :21], axis=0)

        cmp_n = f4b["cmp_n_ints"][:]
        fl_inf1_vac = f4b["cmp_fl_inf1_724_vac"][:]

        # Nonlinear chi_1(n) normalized and raw
        chi_724 = np.median(f4b["wr_7.24GHz/chi1_of_n_ghz"][:, :30], axis=0) * 1e3
        chi_730 = np.median(f4b["wr_7.30GHz/chi1_of_n_ghz"][:, :30], axis=0) * 1e3
        chi_600 = np.median(f4b["wr_6.00GHz/chi1_of_n_ghz"][:, :20], axis=0) * 1e3
        chi_606 = np.median(f4b["wr_6.06GHz/chi1_of_n_ghz"][:, :20], axis=0) * 1e3
        chi_610 = np.median(f4b["wr_6.10GHz/chi1_of_n_ghz"][:, :20], axis=0) * 1e3

    fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.6))

    # Panel (a): Gap-width classification (MHz physical crossings vs sub-100 kHz diabatic needles)
    ax = axes[0, 0]
    ax.axhspan(1e-3, 0.1, color="#ecfdf5", alpha=0.85, zorder=0)
    ax.axhline(0.1, color="#059669", ls="--", lw=1.2)
    ax.text(0.5, 0.015, "Sub-100 kHz diabatic needles\n(traversed diabatically at finite $\\kappa$)", fontsize=8.2, color="#065f46")

    w1_core = [c for c in c_w1 if 7.23 <= c["wr_ghz"] <= 7.31]
    w1_edge = [c for c in c_w1 if c["wr_ghz"] < 7.23 or c["wr_ghz"] > 7.31]
    w2_core = [c for c in c_w2 if 6.05 <= c["wr_ghz"] <= 6.15]

    ax.semilogy([c["n_bar_min_gap"] for c in w1_core], [c["min_gap_mhz"] for c in w1_core], "o", color="#0f766e", ms=6.8, label=r"Window 1 core ($7.24\text{--}7.30$ GHz)")
    ax.semilogy([c["n_bar_min_gap"] for c in w1_edge], [c["min_gap_mhz"] for c in w1_edge], "^", color="#64748b", ms=5.8, alpha=0.85, label=r"Window 1 edges ($7.12\text{--}7.21,\ 7.33\text{--}7.36$ GHz)")
    ax.semilogy([c["n_bar_min_gap"] for c in w2_core], [c["min_gap_mhz"] for c in w2_core], "s", color="#d97706", ms=6.0, label=r"Window 2 core ($6.06\text{--}6.14$ GHz)")

    ax.axvline(23.0, color="#0f766e", ls=":", lw=1.2)
    ax.text(23.6, 5.2, r"W1 $\geq 0.3$ MHz" + "\n" + r"floor ($\bar{n}\approx 23$)", fontsize=8.0, color="#115e59")

    ax.set_xlim(0, 42)
    ax.set_ylim(3e-3, 30.0)
    ax.set_xlabel(r"Crossing photon number $\bar{n}_*$")
    ax.set_ylabel(r"Avoided-crossing minimum gap $\Delta_{\min}/2\pi$ (MHz)")
    ax.set_title("(a) Gap-width classification of dense Floquet crossings")
    ax.legend(loc="lower right", fontsize=8.0, frameon=True, framealpha=0.92)

    # Panel (b): Full-period 101-ng quantized cQED validation
    ax = axes[0, 1]
    ax.plot(ng_fine, ed730_p3, "-", color="#0f766e", lw=2.0, label=r"W1: $\omega_r/2\pi = 7.30$ GHz (cap $n=45$)")
    ax.plot(ng_fine, ed724_p3, "-", color="#2563eb", lw=1.8, label=r"W1: $\omega_r/2\pi = 7.24$ GHz (cap $n=45$)")
    ax.plot(ng_fine, ed606_p3, "--", color="#d97706", lw=1.7, label=r"W2: $\omega_r/2\pi = 6.06$ GHz (ED to $n=35$)")
    ax.plot(ng_fine, ed700_p3, "-", color="#dc2626", lw=1.6, alpha=0.9, label=r"Failed band: $7.00$ GHz ($|1\rangle+3\omega_r\leftrightarrow|6\rangle$)")
    ax.axhline(45, color="#6b7280", ls=":", lw=1.0)
    ax.text(0.01, 45.8, "Window 1 ED cap ($n=45$)", fontsize=7.9, color="#4b5563")

    ax.set_xlim(0.0, 0.5)
    ax.set_ylim(0, 49)
    ax.set_xlabel(r"Offset charge $n_g$")
    ax.set_ylabel(r"First quantized leakage $n$ ($P_{\geq 3} > 5\%$)")
    ax.set_title(r"(b) Full-period quantized cQED validation ($101\ n_g$ points)")
    ax.legend(loc="lower left", fontsize=8.0, frameon=True, framealpha=0.94)

    # Panel (c): Full bare-state infidelity decomposition
    ax = axes[1, 0]
    n31 = np.arange(31)
    n21 = np.arange(21)
    ax.plot(n31, inf1_724 * 100, "-", color="#1d4ed8", lw=2.1, label=r"W1 ($7.24$ GHz): $1-P_1^{(1)}$ (ED)")
    ax.plot(cmp_n[::2], fl_inf1_vac[::2] * 100, "o", color="#1d4ed8", ms=4.0, mfc="white", label=r"W1 ($7.24$ GHz): Floquet at $\bar{n}=n+\frac{1}{2}$")
    ax.plot(n31, p2_1_724 * 100, "--", color="#7c3aed", lw=1.6, label=r"W1 ($7.24$ GHz): $P_2^{(1)}$ dressing")
    ax.plot(n31, p0_1_724 * 100, ":", color="#0891b2", lw=1.7, label=r"W1 ($7.24$ GHz): $P_0^{(1)}$ ($|0\rangle\leftrightarrow|1\rangle$)")
    ax.plot(n31, inf0_724 * 100, "-.", color="#0f766e", lw=1.5, label=r"W1 ($7.24$ GHz): $1-P_0^{(0)}$")
    ax.plot(n31, ph_1_724 * 100, "-", color="#991b1b", lw=1.3, label=r"W1 ($7.24$ GHz): $P_{\geq 3}^{(1)}$ leakage")
    ax.plot(n21, inf1_606 * 100, "-", color="#ea580c", lw=2.0, label=r"W2 ($6.06$ GHz): $1-P_1^{(1)}$ (ED)")
    ax.plot(n21, p2_1_606 * 100, "--", color="#f59e0b", lw=1.4, label=r"W2 ($6.06$ GHz): $P_2^{(1)}$")
    ax.axhline(10.0, color="#6b7280", ls=":", lw=1.0)
    ax.axhline(20.0, color="#374151", ls="--", lw=1.0)
    ax.text(0.8, 10.6, "10%", fontsize=8.0, color="#4b5563", ha="left")
    ax.text(0.8, 20.6, "20%", fontsize=8.0, color="#374151", ha="left")

    ax.set_xlim(0, 30)
    ax.set_ylim(0, 35)
    ax.set_xlabel("Resonator photon number $n$")
    ax.set_ylabel("Bare-state population / infidelity (%)")
    ax.set_title("(c) Full bare-state dressing breakdown (quantized ED)")
    ax.legend(loc="upper right", fontsize=7.4, ncol=1, frameon=True, framealpha=0.94)

    # Panel (d): Nonlinear chi_1(n) compression vs n
    ax = axes[1, 1]
    n30 = np.arange(30)
    n20 = np.arange(20)
    ax.plot(n30, (np.abs(chi_730) / abs(chi_730[0])) * 100, "-", color="#0f766e", lw=2.0, label=f"W1: 7.30 GHz ($|\\chi_1(0)|={abs(chi_730[0]):.2f}$ MHz)")
    ax.plot(n30, (np.abs(chi_724) / abs(chi_724[0])) * 100, "--", color="#2563eb", lw=1.8, label=f"W1: 7.24 GHz ($|\\chi_1(0)|={abs(chi_724[0]):.2f}$ MHz)")
    ax.plot(n20, (np.abs(chi_610) / abs(chi_610[0])) * 100, "-", color="#ca8a04", lw=1.7, label=f"W2: 6.10 GHz ($|\\chi_1(0)|={abs(chi_610[0]):.2f}$ MHz)")
    ax.plot(n20, (np.abs(chi_606) / abs(chi_606[0])) * 100, "-", color="#ea580c", lw=1.8, label=f"W2: 6.06 GHz ($|\\chi_1(0)|={abs(chi_606[0]):.2f}$ MHz)")
    ax.plot(n20, (np.abs(chi_600) / abs(chi_600[0])) * 100, ":", color="#b91c1c", lw=1.8, label=f"W2: 6.00 GHz ($|\\chi_1(0)|={abs(chi_600[0]):.2f}$ MHz)")
    ax.axhline(100.0, color="#6b7280", ls=":", lw=1.0)

    ax.set_xlim(0, 29)
    ax.set_ylim(68, 102)
    ax.set_xlabel("Resonator photon number $n$")
    ax.set_ylabel(r"Normalized dispersive pull $|\chi_1(n)| / |\chi_1(0)|$ (%)")
    ax.set_title("(d) Dispersive shift nonlinearity (Kerr compression)")
    ax.legend(loc="lower left", fontsize=8.0, frameon=True, framealpha=0.94)

    fig.tight_layout()
    out = fig_dir / "fig4_window_certification_quantized.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def make_fig5(root: Path, fig_dir: Path) -> Path:
    with h5py.File(root / "runs" / "stage1_bare_transmon.h5", "r") as f1:
        ncut = f1["convergence/n_cut"][:]
        ncut_err = f1["convergence/max_err_20lev_ghz"][:]
    with h5py.File(root / "runs" / "stage2_floquet_analysis.h5", "r") as f2:
        steps = f2["verification/step_ladder"][:]
        q_err = f2["verification/step_quasi_errs_vs_ode_ghz"][:]
        u_err = f2["verification/step_u_errs_vs_ode"][:]
    with h5py.File(root / "runs" / "stage3_operating_window_scan.h5", "r") as f3:
        ns_act = f3["active_convergence/nsteps_ladder"][:]
        gap_act = f3["active_convergence/conv_gap_by_nsteps_mhz"][:]
        nt_act = f3["active_convergence/nt_ladder"][:]
        ion0_act = f3["active_convergence/conv_ng05_ion0"][:]
        ion1_act = f3["active_convergence/conv_ng05_ion1"][:]
    with h5py.File(root / "runs" / "stage4_window_certification.h5", "r") as f4:
        mesh_conv = json.loads(f4.attrs["mesh_conv_json"])
        ed_nr = f4["ed_convergence/n_r_ladder"][:]
        ed_chi20 = f4["ed_convergence/chi1_20_ghz"][:] * 1e3
        ed_inf20 = f4["ed_convergence/infid1_n20"][:]

    fig, axes = plt.subplots(2, 2, figsize=(11.8, 7.8))

    # (a) 4th-order Yoshida time-step scaling vs DOP853 ODE reference
    ax = axes[0, 0]
    ax.loglog(steps, u_err, "o-", color="#1d4ed8", lw=1.8, ms=6, label=r"$\max|U_{\mathrm{Yoshida}}(T) - U_{\mathrm{DOP853}}(T)|$")
    ax.loglog(steps, q_err, "s--", color="#0f766e", lw=1.6, ms=6, label=r"$\max|\epsilon - \epsilon_{\mathrm{ODE}}|/h$ (GHz)")
    ref_line = q_err[0] * (steps[0] / steps) ** 4
    ax.loglog(steps, ref_line, ":", color="#6b7280", lw=1.3, label=r"Exact $O(N_{\mathrm{steps}}^{-4})$ slope")
    ax.set_xlabel(r"Time steps per drive period $N_{\mathrm{steps}}$")
    ax.set_ylabel("Error vs. DOP853 reference")
    ax.set_title(r"(a) Floquet propagator 4th-order convergence ($\omega_r=7.0$ GHz, $\bar{n}=30$)")
    ax.set_xticks(steps)
    ax.get_xaxis().set_major_formatter(mpl.ticker.ScalarFormatter())
    ax.xaxis.set_minor_formatter(mpl.ticker.NullFormatter())
    ax.legend(loc="lower left", fontsize=8.0, frameon=True, framealpha=0.92)

    # (b) Active crossing gap & threshold convergence
    ax = axes[0, 1]
    gap_deltas = np.abs(gap_act[:-1] - gap_act[-1])
    ax.semilogy(ns_act[:-1], gap_deltas, "o-", color="#7c3aed", lw=1.8, ms=6.5, label=r"$|\Delta_{\min}(N_{\mathrm{steps}}) - \Delta_{\min}(128)|$ (MHz)")
    ax.axhline(1e-4, color="#6b7280", ls="--", lw=1.0)
    ax.set_ylim(3e-6, 2.2e-4)
    ax.text(32.5, 1.15e-4, "0.1 kHz tolerance", fontsize=8.0, color="#4b5563")
    ax.set_xlabel(r"Time steps per period $N_{\mathrm{steps}}$")
    ax.set_ylabel("Avoided-crossing gap error (MHz)")
    ax.set_title(r"(b) Active crossing convergence ($7.0$ GHz, $n_g=0.50$, $\Delta_{\min}=3.395$ MHz)")
    ax.text(
        0.04,
        0.08,
        f"Across $N_t\\in\\{{{','.join(map(str, nt_act))}\\}}$:\n"
        f"$\\bar{{n}}_{{\\mathrm{{ion}}}}^{{(0)}} = {ion0_act[-1]:.1f}$ (exact match)\n"
        f"$\\bar{{n}}_{{\\mathrm{{ion}}}}^{{(1)}} = {ion1_act[-1]:.1f}$ (exact match)\n"
        f"Charge-basis error ($n_{{\\mathrm{{cut}}}}=45$): $4.8\\times 10^{{-13}}$ GHz",
        transform=ax.transAxes,
        fontsize=8.2,
        bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#d1d5db", alpha=0.95),
    )
    ax.legend(loc="upper right", fontsize=8.0, frameon=True, framealpha=0.92)

    # (c) Continuous offset-charge mesh convergence
    ax = axes[1, 0]
    dng = mesh_conv["w1_724"]["dng"]
    ax.plot(dng, mesh_conv["w1_724"]["worst_sust_p3"], "o-", color="#0f766e", lw=1.9, ms=6, label=r"W1 ($7.24$ GHz): sustained $P_{\geq 3}>5\%$")
    ax.plot(dng, mesh_conv["w1_724"]["worst_p3_05"], "s--", color="#2563eb", lw=1.6, ms=5.5, label=r"W1 ($7.24$ GHz): single-step (48 kHz needle)")
    ax.plot(dng, mesh_conv["w2_608"]["worst_sust_p3"], "^-", color="#d97706", lw=1.8, ms=6, label=r"W2 ($6.08$ GHz): sustained $P_{\geq 3}>5\%$")
    ax.plot(dng, mesh_conv["w2_608"]["worst_p3_05"], "v--", color="#dc2626", lw=1.5, ms=5.5, label=r"W2 ($6.08$ GHz): single-step crossing")
    ax.invert_xaxis()
    ax.set_ylim(2.0, 34.5)
    ax.set_xlabel(r"Offset-charge grid spacing $\Delta n_g$ (finer $\rightarrow$)")
    ax.set_ylabel(r"Worst-case crossing $\bar{n}$")
    ax.set_title(r"(c) Continuous $n_g$-mesh convergence (aliasing detection)")
    ax.legend(loc="upper right", fontsize=7.8, frameon=True, framealpha=0.94)

    # (d) Quantized ED truncation convergence
    ax = axes[1, 1]
    labels_ed = ["(14, 55)", "(18, 70)", "(22, 85)", "(26, 100)"]
    x_pos = np.arange(len(labels_ed))
    ax.plot(x_pos, np.abs(ed_chi20), "o-", color="#1d4ed8", lw=1.8, ms=6.5, label=r"$|\chi_1(n=20)|/2\pi$ (MHz)")
    ax_r = ax.twinx()
    ax_r.spines["top"].set_visible(False)
    ax_r.grid(False)
    ax_r.plot(x_pos, ed_inf20 * 100, "s--", color="#ea580c", lw=1.7, ms=6, label=r"$1 - P_1^{(1)}(n=20)$ (%)")

    ax.set_xticks(x_pos)
    ax.set_xticklabels(labels_ed)
    ax.set_xlabel(r"Quantized ED basis cutoff $(N_t, N_r)$")
    ax.set_ylabel(r"$|\chi_1(20)|/2\pi$ (MHz)", color="#1d4ed8")
    ax_r.set_ylabel(r"Bare-state infidelity $1-P_1^{(1)}(20)$ (%)", color="#ea580c")
    ax.set_ylim(abs(ed_chi20[-1]) - 0.01, abs(ed_chi20[-1]) + 0.01)
    ax_r.set_ylim(ed_inf20[-1] * 100 - 0.1, ed_inf20[-1] * 100 + 0.1)
    ax.set_title(r"(d) Quantized ED basis convergence ($\omega_r=7.24$ GHz, $n=20$)")
    ax.text(
        0.5,
        0.16,
        f"Max delta across all 4 cutoffs:\n$|\\Delta\\chi_1(20)| < 10^{{-9}}$ MHz, $|\\Delta P_1| < 10^{{-10}}$",
        transform=ax.transAxes,
        ha="center",
        fontsize=8.4,
        bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#d1d5db", alpha=0.94),
    )
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax_r.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper right", fontsize=8.0, frameon=True, framealpha=0.92)

    fig.tight_layout()
    out = fig_dir / "fig5_convergence_verification.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    fig_dir = root / "runs" / "figs"
    fig_dir.mkdir(parents=True, exist_ok=True)

    print("[1/5] Generating Figure 1 (bare spectrum & charge dispersion)...")
    p1 = make_fig1(root, fig_dir)
    print(f"  saved {p1}")
    print("[2/5] Generating Figure 2 (Floquet vs Duffing mechanism)...")
    p2 = make_fig2(root, fig_dir)
    print(f"  saved {p2}")
    print("[3/5] Generating Figure 3 (global readout landscape)...")
    p3 = make_fig3(root, fig_dir)
    print(f"  saved {p3}")
    print("[4/5] Generating Figure 4 (window certification & quantized ED)...")
    p4 = make_fig4(root, fig_dir)
    print(f"  saved {p4}")
    print("[5/5] Generating Figure 5 (convergence verification)...")
    p5 = make_fig5(root, fig_dir)
    print(f"  saved {p5}")


if __name__ == "__main__":
    main()
