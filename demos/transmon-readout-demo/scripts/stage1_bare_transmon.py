"""Stage 1: Bare transmon spectrum, charge dispersion, and Kerr/Duffing comparison.

Computes exact eigenstates of the full cosine transmon Hamiltonian
    H_t(n_g) / h = 4 E_C (n_hat - n_g)^2 - E_J cos(phi_hat)
at E_J/h = 14.0 GHz, E_C/h = 0.28 GHz (E_J/E_C = 50), verifies multi-cutoff
charge-basis convergence across low and above-barrier levels, quantifies
charge dispersion and parity-breaking matrix elements across n_g in [0, 0.5],
and compares against the normal-ordered Kerr/Duffing oscillator.
"""

from __future__ import annotations

import json
from pathlib import Path

import h5py
import matplotlib
import numpy as np
from scipy.linalg import eigh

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

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
N_LEVELS = 15
CUTOFF_LADDER = [15, 25, 35, 45]
NG_GRID = np.linspace(0.0, 0.5, 51)


def build_transmon_charge_basis(ej: float, ec: float, ng: float, n_ch: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (H_t/h [GHz], n_hat) in the charge basis {-n_ch, ..., +n_ch}."""
    charges = np.arange(-n_ch, n_ch + 1, dtype=np.float64)
    h_mat = np.diag(4.0 * ec * (charges - ng) ** 2)
    off = -0.5 * ej * np.ones(len(charges) - 1, dtype=np.float64)
    h_mat += np.diag(off, k=1) + np.diag(off, k=-1)
    n_op = np.diag(charges)
    return h_mat, n_op


def solve_transmon_spectrum(ej: float, ec: float, ng_grid: np.ndarray, n_ch: int, n_levels: int) -> dict[str, np.ndarray]:
    """Diagonalize H_t(n_g)/h across ng_grid and return energies and matrix elements."""
    n_ng = len(ng_grid)
    energies_raw = np.zeros((n_ng, n_levels), dtype=np.float64)
    n_mat_abs = np.zeros((n_ng, n_levels, n_levels), dtype=np.float64)
    for idx, ng in enumerate(ng_grid):
        h_mat, n_op = build_transmon_charge_basis(ej, ec, float(ng), n_ch)
        evals, evecs = eigh(h_mat)
        energies_raw[idx] = evals[:n_levels]
        vecs = evecs[:, :n_levels]
        n_eig = vecs.T @ n_op @ vecs
        n_mat_abs[idx] = np.abs(n_eig)
    return {"energies_raw": energies_raw, "n_mat_abs": n_mat_abs}


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    print("[1/4] Running charge-basis cutoff convergence ladder...")
    conv_f01 = []
    conv_alpha = []
    conv_e10_ng0 = []
    conv_disp_m6 = []
    conv_disp_m8 = []
    conv_n01 = []

    prod_res: dict[str, np.ndarray] = {}
    for n_ch in CUTOFF_LADDER:
        res_pair = solve_transmon_spectrum(EJ_GHZ, EC_GHZ, np.array([0.0, 0.5]), n_ch, N_LEVELS)
        e0 = res_pair["energies_raw"][0]
        e5 = res_pair["energies_raw"][1]
        f01 = float(e0[1] - e0[0])
        alpha = float((e0[2] - e0[1]) - (e0[1] - e0[0]))
        e10_rel = float(e0[10] - e0[0])
        disp_m6 = float(abs(e5[6] - e0[6]))
        disp_m8 = float(abs(e5[8] - e0[8]))
        n01 = float(res_pair["n_mat_abs"][0, 0, 1])
        conv_f01.append(f01)
        conv_alpha.append(alpha)
        conv_e10_ng0.append(e10_rel)
        conv_disp_m6.append(disp_m6)
        conv_disp_m8.append(disp_m8)
        conv_n01.append(n01)
        print(
            f"  N_ch={n_ch:2d} (dim={2*n_ch+1:2d}): f01={f01:.9f} GHz, "
            f"alpha={alpha:.9f} GHz, E10-E0={e10_rel:.9f} GHz, disp(m=6)={disp_m6:.9f} GHz"
        )

    print("[2/4] Computing full n_g sweep at converged cutoff N_ch=35...")
    n_ch_prod = 35
    prod_res = solve_transmon_spectrum(EJ_GHZ, EC_GHZ, NG_GRID, n_ch_prod, N_LEVELS)
    energies_raw = prod_res["energies_raw"]
    n_mat_abs = prod_res["n_mat_abs"]

    e0_ref = float(energies_raw[0, 0])
    energies_rel = energies_raw - e0_ref
    barrier_top_rel = float(EJ_GHZ - e0_ref)

    f01_ng0 = float(energies_rel[0, 1] - energies_rel[0, 0])
    f12_ng0 = float(energies_rel[0, 2] - energies_rel[0, 1])
    alpha_ng0 = float(f12_ng0 - f01_ng0)
    level_idx = np.arange(N_LEVELS, dtype=np.int64)

    # Normal-ordered Kerr/Duffing ladder matched to f01 and alpha at n_g = 0
    duffing_rel = level_idx * f01_ng0 + 0.5 * alpha_ng0 * level_idx * (level_idx - 1)
    cosine_spacing_ng0 = np.diff(energies_rel[0])
    duffing_spacing = np.diff(duffing_rel)

    # Full charge dispersion across n_g in [0, 0.5]
    e_min = np.min(energies_rel, axis=0)
    e_max = np.max(energies_rel, axis=0)
    e_mid = 0.5 * (e_min + e_max)
    charge_disp_level = e_max - e_min  # GHz
    f01_ng = energies_rel[:, 1] - energies_rel[:, 0]
    f01_disp = float(np.max(f01_ng) - np.min(f01_ng))

    # Coupling normalization and harmonic zero-point check
    n_zpf = float((EJ_GHZ / (32.0 * EC_GHZ)) ** 0.25)
    n01_exact = float(n_mat_abs[0, 0, 1])
    g_ch_ghz = float(G01_GHZ / n01_exact)
    n12_exact = float(n_mat_abs[0, 1, 2])
    n03_ng0 = float(n_mat_abs[0, 0, 3])
    n02_max_ng = float(np.max(n_mat_abs[:, 0, 2]))
    n04_max_ng = float(np.max(n_mat_abs[:, 0, 4]))
    n13_max_ng = float(np.max(n_mat_abs[:, 1, 3]))

    # Number of levels strictly below the cosine barrier top (+E_J)
    n_bound_below_barrier = int(np.sum(energies_raw[0] < EJ_GHZ))

    print("[3/4] Saving HDF5 dataset runs/stage1_bare_transmon.h5...")
    h5_path = runs_dir / "stage1_bare_transmon.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ_GHZ
        f.attrs["EC_GHz"] = EC_GHZ
        f.attrs["EJ_over_EC"] = EJ_GHZ / EC_GHZ
        f.attrs["g01_GHz"] = G01_GHZ
        f.attrs["g_ch_GHz"] = g_ch_ghz
        f.attrs["n_zpf"] = n_zpf
        f.attrs["n01_exact_ng0"] = n01_exact
        f.attrs["f01_ng0_GHz"] = f01_ng0
        f.attrs["alpha_ng0_GHz"] = alpha_ng0
        f.attrs["barrier_top_rel_GHz"] = barrier_top_rel
        f.attrs["n_ch_prod"] = n_ch_prod

        g_grid = f.create_group("grids")
        g_grid.create_dataset("level_index", data=level_idx)
        g_grid.create_dataset("transition_index", data=np.arange(N_LEVELS - 1, dtype=np.int64))
        g_grid.create_dataset("ng_grid", data=NG_GRID)
        g_grid.create_dataset("cutoff_ladder", data=np.array(CUTOFF_LADDER, dtype=np.int64))

        g_spec = f.create_group("spectrum")
        g_spec.create_dataset("energies_raw_GHz", data=energies_raw)
        g_spec.create_dataset("energies_rel_GHz", data=energies_rel)
        g_spec.create_dataset("energies_rel_ng0_GHz", data=energies_rel[0])
        g_spec.create_dataset("energies_rel_ng05_GHz", data=energies_rel[-1])
        g_spec.create_dataset("energies_rel_min_GHz", data=e_min)
        g_spec.create_dataset("energies_rel_max_GHz", data=e_max)
        g_spec.create_dataset("energies_rel_mid_GHz", data=e_mid)
        g_spec.create_dataset("duffing_rel_GHz", data=duffing_rel)
        g_spec.create_dataset("cosine_spacing_ng0_GHz", data=cosine_spacing_ng0)
        g_spec.create_dataset("duffing_spacing_GHz", data=duffing_spacing)
        g_spec.create_dataset("charge_dispersion_GHz", data=charge_disp_level)
        g_spec.create_dataset("charge_dispersion_MHz", data=charge_disp_level * 1e3)
        g_spec.create_dataset("f01_vs_ng_GHz", data=f01_ng)
        g_spec.create_dataset("n_mat_abs", data=n_mat_abs)

        g_conv = f.create_group("convergence")
        g_conv.create_dataset("f01_GHz", data=np.array(conv_f01))
        g_conv.create_dataset("alpha_GHz", data=np.array(conv_alpha))
        g_conv.create_dataset("e10_rel_GHz", data=np.array(conv_e10_ng0))
        g_conv.create_dataset("disp_m6_GHz", data=np.array(conv_disp_m6))
        g_conv.create_dataset("disp_m8_GHz", data=np.array(conv_disp_m8))
        g_conv.create_dataset("n01_exact", data=np.array(conv_n01))

    print("[4/4] Generating single-focus publication figures...")
    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 12,
        "legend.fontsize": 10,
        "figure.dpi": 200,
    })

    # Figure 1: Bare level energies (cosine Bloch bands vs Kerr/Duffing) & barrier top
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    m_plot = np.arange(13)
    ax.fill_between(
        m_plot,
        e_min[:13],
        e_max[:13],
        color="#1f77b4",
        alpha=0.28,
        label=r"Full cosine $n_g \in [0, 0.5]$ Bloch band",
    )
    ax.plot(
        m_plot,
        energies_rel[0, :13],
        "o-",
        color="#1f77b4",
        lw=2.0,
        ms=5.0,
        label=r"Full cosine ($n_g = 0$)",
    )
    ax.plot(
        m_plot,
        energies_rel[-1, :13],
        "s--",
        color="#0b4f8a",
        lw=1.4,
        ms=4.2,
        label=r"Full cosine ($n_g = 0.5$)",
    )
    ax.plot(
        m_plot,
        duffing_rel[:13],
        "D-.",
        color="#d62728",
        lw=1.8,
        ms=4.8,
        label=r"Normal-ordered Kerr/Duffing",
    )
    ax.axhline(
        barrier_top_rel,
        color="#444444",
        ls=":",
        lw=1.6,
        label=rf"Cosine barrier top ($E_{{\mathrm{{top}}}} - E_0 = {barrier_top_rel:.2f}$ GHz)",
    )
    ax.annotate(
        r"Free-rotor bands" "\n" r"($E_m \sim 4E_C m^2$)",
        xy=(10, energies_rel[0, 10]),
        xytext=(6.8, 46.0),
        arrowprops={"arrowstyle": "->", "color": "#1f77b4", "lw": 1.1},
        fontsize=10,
        color="#0b4f8a",
    )
    ax.annotate(
        r"Kerr/Duffing bends down",
        xy=(10, duffing_rel[10]),
        xytext=(7.2, 29.0),
        arrowprops={"arrowstyle": "->", "color": "#d62728", "lw": 1.1},
        fontsize=10,
        color="#b01e1e",
    )
    ax.set_xlabel(r"Bare transmon level index $m$")
    ax.set_ylabel(r"Excitation energy $(E_m - E_0(0))/h$ (GHz)")
    ax.set_title(r"Full Cosine Spectrum vs. Kerr/Duffing Across the Barrier ($E_J/E_C = 50$)")
    ax.set_xticks(m_plot)
    ax.set_ylim(-1.0, 56.0)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92)
    fig.tight_layout()
    fig1_path = runs_dir / "fig1_bare_spectrum_vs_duffing.png"
    fig.savefig(fig1_path, dpi=200)
    plt.close(fig)

    # Figure 2: Charge dispersion across transmon levels (log scale)
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    disp_mhz = np.maximum(charge_disp_level * 1e3, 1e-6)
    ax.semilogy(level_idx, disp_mhz, "o-", color="#1f77b4", lw=2.2, ms=6.0, label=r"Full cosine $\delta E_m / h$")
    ax.axvline(
        n_bound_below_barrier - 0.5,
        color="#444444",
        ls=":",
        lw=1.5,
        label=rf"Cosine barrier top ($E_{{\mathrm{{top}}}} - E_0 = {barrier_top_rel:.2f}$ GHz)",
    )
    ax.axhspan(1e-4, 0.1, color="#2ca02c", alpha=0.09, label=r"Computational scale ($\lesssim 0.1$ MHz)")
    ax.axhspan(1e2, 2e4, color="#d62728", alpha=0.09, label=r"Strong dispersion ($\gtrsim 100$ MHz)")
    ax.annotate(
        rf"$m=1$: {charge_disp_level[1]*1e6:.1f} kHz",
        xy=(1, disp_mhz[1]),
        xytext=(2.0, disp_mhz[1] * 0.15),
        arrowprops={"arrowstyle": "->", "color": "#222222", "lw": 1.0},
        fontsize=10,
    )
    ax.annotate(
        rf"$m=5$: {charge_disp_level[5]*1e3:.0f} MHz",
        xy=(5, disp_mhz[5]),
        xytext=(1.7, disp_mhz[5] * 2.5),
        arrowprops={"arrowstyle": "->", "color": "#222222", "lw": 1.0},
        fontsize=10,
    )
    ax.annotate(
        rf"$m=7$: {charge_disp_level[7]:.2f} GHz",
        xy=(7, disp_mhz[7]),
        xytext=(8.3, disp_mhz[7] * 0.14),
        arrowprops={"arrowstyle": "->", "color": "#222222", "lw": 1.0},
        fontsize=10,
    )
    ax.set_xlabel(r"Bare transmon eigenstate index $m$")
    ax.set_ylabel(r"Peak-to-peak charge dispersion $\delta E_m / h$ (MHz)")
    ax.set_title(r"Charge Dispersion Explodes by $4\times 10^5\times$ Across the Cosine Barrier ($E_J/E_C = 50$)")
    ax.set_xticks(level_idx)
    ax.set_ylim(1e-4, 2e4)
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(loc="lower right", frameon=True, framealpha=0.92)
    fig.tight_layout()
    fig2_path = runs_dir / "fig2_charge_dispersion_levels.png"
    fig.savefig(fig2_path, dpi=200)
    plt.close(fig)

    summary = {
        "f01_ng0_GHz": f01_ng0,
        "f12_ng0_GHz": f12_ng0,
        "alpha_ng0_GHz": alpha_ng0,
        "barrier_top_rel_GHz": barrier_top_rel,
        "n_bound_below_barrier": n_bound_below_barrier,
        "n_zpf": n_zpf,
        "n01_exact_ng0": n01_exact,
        "n12_exact_ng0": n12_exact,
        "g_ch_GHz": g_ch_ghz,
        "f01_charge_disp_kHz": f01_disp * 1e6,
        "disp_m0_kHz": float(charge_disp_level[0] * 1e6),
        "disp_m1_kHz": float(charge_disp_level[1] * 1e6),
        "disp_m3_MHz": float(charge_disp_level[3] * 1e3),
        "disp_m4_MHz": float(charge_disp_level[4] * 1e3),
        "disp_m5_MHz": float(charge_disp_level[5] * 1e3),
        "disp_m6_MHz": float(charge_disp_level[6] * 1e3),
        "disp_m7_MHz": float(charge_disp_level[7] * 1e3),
        "disp_m8_MHz": float(charge_disp_level[8] * 1e3),
        "n03_ng0": n03_ng0,
        "n02_max_ng": n02_max_ng,
        "n04_max_ng": n04_max_ng,
        "n13_max_ng": n13_max_ng,
        "duffing_err_m5_GHz": float(abs(energies_rel[0, 5] - duffing_rel[5])),
        "duffing_err_m7_GHz": float(abs(energies_rel[0, 7] - duffing_rel[7])),
        "conv_cutoffs": CUTOFF_LADDER,
        "conv_e10_rel_GHz": conv_e10_ng0,
        "conv_disp_m6_GHz": conv_disp_m6,
        "conv_f01_GHz": conv_f01,
        "energies_rel_ng0_GHz": [round(float(x), 6) for x in energies_rel[0]],
        "charge_disp_MHz": [round(float(x * 1e3), 6) for x in charge_disp_level],
    }
    print("STAGE1_SUMMARY_JSON=" + json.dumps(summary))


if __name__ == "__main__":
    main()
