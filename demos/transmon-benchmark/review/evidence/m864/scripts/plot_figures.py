"""Generate focused 1-panel figures for C-01, C-02, and C-03."""
import h5py
import matplotlib.pyplot as plt
import numpy as np


def main():
    # Fig 1: C-01 Charge dispersion
    with h5py.File("runs/stage1_bare_transmon.h5", "r") as f:
        k = f["level_index"][:]
        disp = f["charge_dispersion_GHz"][:]

    fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
    ax.semilogy(k, disp * 1e3, "o-", color="#1f77b4", lw=2, ms=5)
    ax.axhline(500.0, color="#d62728", ls="--", lw=1, label="0.5 GHz")
    ax.set_xlabel("Transmon level $k$")
    ax.set_ylabel("Charge dispersion $\\epsilon_k$ (MHz)")
    ax.set_title("Bare Transmon Charge Dispersion ($E_J/E_C = 50$)")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig("runs/fig_c01_charge_dispersion.png", dpi=150)
    plt.close(fig)

    # Fig 2: C-02 MIST ceilings vs n_crit
    with h5py.File("runs/stage2_floquet_sweep.h5", "r") as f:
        fd = f["fd_GHz"][:]
        n_bar = f["n_bar"][:]
        leak0 = f["leak0"][:]
        leak1 = f["leak1"][:]
        n_crit = f["n_crit_g01"][:]

    worst_leak = np.maximum(np.max(leak0, axis=2), np.max(leak1, axis=2))
    med_leak = np.maximum(np.median(leak0, axis=2), np.median(leak1, axis=2))
    n_safe_w = [int(n_bar[np.where(worst_leak[i] > 0.01)[0][0]] - 1) if np.any(worst_leak[i] > 0.01) else int(n_bar[-1]) for i in range(len(fd))]
    n_safe_m = [int(n_bar[np.where(med_leak[i] > 0.01)[0][0]] - 1) if np.any(med_leak[i] > 0.01) else int(n_bar[-1]) for i in range(len(fd))]

    fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
    ax.plot(fd, n_crit, "--", color="gray", lw=1.5, label="$n_{\\mathrm{crit}}(g_{01})$")
    ax.plot(fd, n_safe_m, "s-", color="#2ca02c", lw=1.8, ms=4, label="Typical (median $n_g$, capped at 60)")
    ax.plot(fd, n_safe_w, "o-", color="#d62728", lw=2, ms=5, label="Worst-case ($n_g \\in [0, 0.5]$)")
    ax.set_xlabel("Drive / resonator frequency $\\omega_r / 2\\pi$ (GHz)")
    ax.set_ylabel("Photon ceiling ($P_{\\geq 3} \\leq 1\\%$)")
    ax.set_title("Semiclassical MIST Ceiling vs. $n_{\\mathrm{crit}}$")
    ax.set_ylim(0, 90)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig("runs/fig_c02_mist_ceilings.png", dpi=150)
    plt.close(fig)

    # Fig 3: C-03 Quantized cQED window
    with h5py.File("runs/stage3_cqed_validation.h5", "r") as f:
        wr = f["wr_GHz"][:]
        n_w = f["n_safe_worst"][:]
        chi0 = np.abs(f["chi_0_MHz"][:])

    fig, ax1 = plt.subplots(figsize=(6, 4), dpi=150)
    ax1.bar(wr, n_w, width=0.06, color="#1f77b4", alpha=0.8, label="Worst-case $n_{\\mathrm{safe}}$ ($P_{\\geq 3} \\leq 1\\%$)")
    ax1.set_xlabel("Resonator frequency $\\omega_r / 2\\pi$ (GHz)")
    ax1.set_ylabel("Worst-case Fock ceiling $n_{\\mathrm{safe}}$", color="#1f77b4")
    ax1.set_ylim(0, 30)
    ax2 = ax1.twinx()
    ax2.plot(wr, chi0, "o-", color="#ff7f0e", lw=2, label="$|\\chi(0)|/2\\pi$ (MHz)")
    ax2.set_ylabel("$|\\chi(0)| / 2\\pi$ (MHz)", color="#ff7f0e")
    ax1.set_title("Quantized cQED Operating Window ($n_g \\in [0, 0.5]$)")
    ax1.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig("runs/fig_c03_cqed_window.png", dpi=150)
    plt.close(fig)
    print("Generated 3 figures.")


if __name__ == "__main__":
    main()
