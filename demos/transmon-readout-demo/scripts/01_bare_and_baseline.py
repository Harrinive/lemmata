"""Stage 1: Bare transmon spectrum, cosine barrier, charge dispersion, and dispersive baseline.

Computes exact bare transmon eigenstates and energies in the charge basis for Q-01
(E_J/h = 14.0 GHz, E_C/h = 0.28 GHz, E_J/E_C = 50, g/2pi = 0.10 GHz), verifies
charge-cutoff convergence across multiple n_cut levels, evaluates charge dispersion
across bound and unconfined levels, and computes textbook dispersive quantities
(n_crit, chi, Lamb shift) across readout frequencies.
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
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import eigh

# Physical parameters from Q-01 (energies/frequencies in GHz, hbar = 1 => H = 2*pi*H_f)
EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10


def build_transmon_hamiltonian_ghz(
    ej: float, ec: float, ng: float, n_cut: int
) -> tuple[np.ndarray, np.ndarray]:
    """Build bare transmon Hamiltonian H_t / (2*pi) and charge operator n_hat in charge basis.

    Returns
    -------
    H_ghz : (2*n_cut+1, 2*n_cut+1) float64 array
        Hamiltonian in frequency units (GHz).
    n_op : (2*n_cut+1, 2*n_cut+1) float64 array
        Charge number operator diag(-n_cut, ..., +n_cut).
    """
    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    H = np.diag(4.0 * ec * (n_vals - ng) ** 2)
    off = -0.5 * ej * np.ones(len(n_vals) - 1, dtype=np.float64)
    H += np.diag(off, 1) + np.diag(off, -1)
    n_op = np.diag(n_vals)
    return H, n_op


def solve_bare_transmon(
    ej: float = EJ_GHZ, ec: float = EC_GHZ, ng: float = 0.0, n_cut: int = 40
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Diagonalize bare transmon Hamiltonian and return (evals_ghz, evecs, n_mat_eig)."""
    H, n_op = build_transmon_hamiltonian_ghz(ej, ec, ng, n_cut)
    # Hermiticity check
    herm_err = float(np.max(np.abs(H - H.T.conj())))
    assert herm_err == 0.0, f"Hamiltonian not Hermitian: {herm_err}"
    evals, evecs = eigh(H)
    # Fix gauge: make largest-magnitude component of each eigenvector positive real
    for k in range(evecs.shape[1]):
        idx = int(np.argmax(np.abs(evecs[:, k])))
        if evecs[idx, k] < 0:
            evecs[:, k] *= -1.0
    n_mat = evecs.T @ n_op @ evecs
    return evals, evecs, n_mat


def perturbative_dispersive_shift(
    evals: np.ndarray, n_mat: np.ndarray, g_tilde: float, omega_r: float, n_sum: int = 20
) -> tuple[float, float, float, float]:
    """Compute 2nd-order perturbative resonator shifts (Lamb and chi) with & without RWA.

    Under conventions.yaml (`chi_convention == scqubits_relative_to_ground_zero`,
    `lamb_booked_separately == true`):
      - lamb = omega_r(|0>) - omega_r_bare
      - chi_1 = omega_r(|1>) - omega_r(|0>)

    For H_int/(2*pi) = g_tilde * n_hat * (a + a^dagger):
      Second-order shift of |k, n_ph> from |j, n_ph +/- 1>:
        delta E_{k, n_ph} = g_tilde^2 * sum_{j!=k} |n_{jk}|^2 *
          [ n_ph / (E_k - E_j + omega_r) + (n_ph + 1) / (E_k - E_j - omega_r) ]
      Coefficient of n_ph gives the dressed resonator frequency shift for qubit state |k>:
        delta omega_r(k) = g_tilde^2 * sum_{j!=k} |n_{jk}|^2 *
          [ 1 / (omega_r - (E_j - E_k)) - 1 / (omega_r + (E_j - E_k)) ]
                         = g_tilde^2 * sum_{j!=k} |n_{jk}|^2 * 2*(E_j - E_k) / (omega_r^2 - (E_j - E_k)^2)
      Note: RWA keeps only the resonant term 1/(omega_r - (E_j - E_k)) for j > k and
      -1/(omega_r - (E_k - E_j)) for j < k.
    """
    def state_shift(k: int, rwa: bool) -> float:
        s = 0.0
        for j in range(n_sum):
            if j == k:
                continue
            w_jk = evals[j] - evals[k]
            m2 = float(n_mat[j, k] ** 2)
            if rwa:
                if j > k:
                    s += m2 / (omega_r - w_jk)
                else:
                    s += -m2 / (omega_r + w_jk)  # w_jk < 0, so omega_r - |w_jk|
            else:
                s += m2 * (1.0 / (omega_r - w_jk) - 1.0 / (omega_r + w_jk))
        return (g_tilde ** 2) * s

    lamb_full = state_shift(0, rwa=False)
    chi_full = state_shift(1, rwa=False) - lamb_full
    lamb_rwa = state_shift(0, rwa=True)
    chi_rwa = state_shift(1, rwa=True) - lamb_rwa
    return lamb_full, chi_full, lamb_rwa, chi_rwa


def main() -> None:
    out_dir = Path("runs/01_bare_and_baseline")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Charge-cutoff convergence ladder at ng = 0 and ng = 0.25
    cutoffs = [15, 25, 35, 50]
    n_check = 16
    conv_ng0 = {}
    conv_ng25 = {}
    for nc in cutoffs:
        ev0, _, _ = solve_bare_transmon(ng=0.0, n_cut=nc)
        ev25, _, _ = solve_bare_transmon(ng=0.25, n_cut=nc)
        conv_ng0[str(nc)] = ev0[:n_check].tolist()
        conv_ng25[str(nc)] = ev25[:n_check].tolist()

    # Check convergence between n_cut=35 and n_cut=50
    diff_35_50_ng0 = float(np.max(np.abs(np.array(conv_ng0["50"]) - np.array(conv_ng0["35"]))))
    diff_25_50_ng0 = float(np.max(np.abs(np.array(conv_ng0["50"]) - np.array(conv_ng0["25"]))))
    diff_35_50_ng25 = float(np.max(np.abs(np.array(conv_ng25["50"]) - np.array(conv_ng25["35"]))))

    # Reference exact spectrum at n_cut = 50
    evals0, evecs0, nmat0 = solve_bare_transmon(ng=0.0, n_cut=50)
    w01 = float(evals0[1] - evals0[0])
    w12 = float(evals0[2] - evals0[1])
    alpha = w12 - w01
    n01 = float(abs(nmat0[0, 1]))
    n12 = float(abs(nmat0[1, 2]))
    g_tilde = G01_GHZ / n01

    # Number of bound states (E_k < +E_J)
    n_bound = int(np.sum(evals0 < EJ_GHZ))
    rel_evals0 = evals0[:16] - evals0[0]

    # 2. Charge dispersion across ng in [0, 0.5]
    ng_grid = np.linspace(0.0, 0.5, 101)
    evals_ng = np.zeros((len(ng_grid), 16), dtype=np.float64)
    for i, ng in enumerate(ng_grid):
        ev, _, _ = solve_bare_transmon(ng=float(ng), n_cut=50)
        evals_ng[i] = ev[:16]

    charge_disp_ghz = np.ptp(evals_ng, axis=0)  # max - min over ng in [0, 0.5]
    w01_disp_ghz = float(np.ptp(evals_ng[:, 1] - evals_ng[:, 0]))

    # 3. Dispersive baseline over readout frequency omega_r in [5.8, 8.5] GHz
    wr_grid = np.linspace(5.8, 8.5, 271)
    delta_grid = wr_grid - w01
    ncrit_grid = (delta_grid ** 2) / (4.0 * G01_GHZ ** 2)
    chi_3lev_rwa = (2.0 * (G01_GHZ ** 2) * alpha) / (delta_grid * (delta_grid - alpha))

    lamb_full = np.zeros_like(wr_grid)
    chi_full = np.zeros_like(wr_grid)
    lamb_rwa = np.zeros_like(wr_grid)
    chi_rwa = np.zeros_like(wr_grid)
    for i, wr in enumerate(wr_grid):
        lf, cf, lr, cr = perturbative_dispersive_shift(evals0, nmat0, g_tilde, float(wr), n_sum=20)
        lamb_full[i] = lf
        chi_full[i] = cf
        lamb_rwa[i] = lr
        chi_rwa[i] = cr

    # Save HDF5 dataset
    h5_path = out_dir / "bare_and_baseline.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ_GHZ
        f.attrs["EC_GHz"] = EC_GHZ
        f.attrs["g01_GHz"] = G01_GHZ
        f.attrs["g_tilde_GHz"] = g_tilde
        f.attrs["omega_01_GHz"] = w01
        f.attrs["alpha_GHz"] = alpha
        f.attrs["n_01"] = n01
        f.attrs["n_bound_states"] = n_bound
        f.create_dataset("bare/evals_ng0_GHz", data=evals0[:25])
        f.create_dataset("bare/evecs_ng0_charge_basis", data=evecs0[:, :25].astype(np.complex128))
        f.create_dataset("bare/n_matrix_eig", data=nmat0[:25, :25])
        f.create_dataset("charge_dispersion/ng_grid", data=ng_grid)
        f.create_dataset("charge_dispersion/evals_GHz", data=evals_ng)
        f.create_dataset("charge_dispersion/ptp_GHz", data=charge_disp_ghz)
        f.create_dataset("dispersive/omega_r_GHz", data=wr_grid)
        f.create_dataset("dispersive/delta_GHz", data=delta_grid)
        f.create_dataset("dispersive/n_crit", data=ncrit_grid)
        f.create_dataset("dispersive/chi_full_GHz", data=chi_full)
        f.create_dataset("dispersive/chi_rwa_GHz", data=chi_rwa)
        f.create_dataset("dispersive/chi_3lev_rwa_GHz", data=chi_3lev_rwa)
        f.create_dataset("dispersive/lamb_full_GHz", data=lamb_full)

    # Generate high-DPI publication figure
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), dpi=180)

    # Panel (a): Bare energy bands vs ng and cosine potential barrier
    ax = axes[0]
    for k in range(12):
        color = "#1f77b4" if k < 2 else ("#2ca02c" if k < n_bound else "#d62728")
        lw = 2.0 if k < 2 else 1.3
        ax.plot(ng_grid, evals_ng[:, k], color=color, lw=lw)
        if k in (0, 1, 5, 6, 7, 8, 9, 10):
            ax.text(0.51, evals_ng[-1, k], f"$|{k}\\rangle$", va="center", fontsize=8, color=color)
    ax.axhline(EJ_GHZ, color="k", ls="--", lw=1.2, label=r"Cosine barrier $+E_J = 14$ GHz")
    ax.axhline(-EJ_GHZ, color="0.5", ls=":", lw=1.0, label=r"Well bottom $-E_J = -14$ GHz")
    ax.set_xlim(0, 0.57)
    ax.set_xlabel(r"Offset charge $n_g$")
    ax.set_ylabel(r"Bare transmon energy $E_k / h$ (GHz)")
    ax.set_title(r"(a) Cosine barrier & unconfined bands")
    ax.legend(fontsize=7.5, loc="lower right", frameon=True)
    ax.grid(alpha=0.25)

    # Panel (b): Charge dispersion vs level k (log scale)
    ax = axes[1]
    ks = np.arange(14)
    colors_bar = ["#1f77b4" if k < 2 else ("#2ca02c" if k < n_bound else "#d62728") for k in ks]
    ax.semilogy(ks, charge_disp_ghz[:14], "o-", color="#333333", lw=1.2, ms=4, zorder=2)
    for k, val, c in zip(ks, charge_disp_ghz[:14], colors_bar):
        ax.semilogy(k, val, "o", color=c, ms=6.5, zorder=3)
    ax.axvline(n_bound - 0.5, color="k", ls="--", lw=1.1)
    ax.text(n_bound - 0.35, 1e-6, "Unconfined\n($E_k > +E_J$)", fontsize=8, color="#d62728")
    ax.text(0.3, 3e-7, "Bound at $n_g=0$\n($k \\leq 6$)", fontsize=8, color="#1f77b4")
    ax.set_xlabel(r"Transmon level index $k$")
    ax.set_ylabel(r"Charge dispersion $\Delta E_k / h$ (GHz)")
    ax.set_title(r"(b) $n_g$ dispersion jumps $10^7\times$ above barrier")
    ax.set_xticks(ks)
    ax.set_ylim(1e-8, 1e1)
    ax.grid(alpha=0.25, which="both")

    # Panel (c): Textbook n_crit and |chi| vs readout frequency
    ax = axes[2]
    ax2 = ax.twinx()
    l1, = ax.plot(wr_grid, ncrit_grid, color="#1f77b4", lw=2.0, label=r"$n_{\mathrm{crit}} = \Delta^2 / (4g^2)$")
    l2, = ax2.plot(wr_grid, np.abs(chi_full) * 1e3, color="#d62728", lw=2.0, label=r"$|\chi_{\mathrm{full}}| / 2\pi$ (MHz)")
    l3, = ax2.plot(wr_grid, np.abs(chi_3lev_rwa) * 1e3, color="#ff7f0e", ls="--", lw=1.5, label=r"$|\chi_{\mathrm{3-lev,RWA}}| / 2\pi$ (MHz)")
    ax.set_xlabel(r"Readout frequency $\omega_r / 2\pi$ (GHz)")
    ax.set_ylabel(r"Textbook $n_{\mathrm{crit}}$", color="#1f77b4")
    ax2.set_ylabel(r"Dispersive shift $|\chi| / 2\pi$ (MHz)", color="#d62728")
    ax.set_title(r"(c) Textbook $n_{\mathrm{crit}}$ vs. dispersive shift")
    ax.set_ylim(0, 260)
    ax2.set_ylim(0, 35)
    lines = [l1, l2, l3]
    ax.legend(lines, [l.get_label() for l in lines], fontsize=7.5, loc="upper center", frameon=True)
    ax.grid(alpha=0.25)

    fig.suptitle(
        rf"Q-01 Bare Transmon ($E_J/h = 14$ GHz, $E_C/h = 0.28$ GHz, $E_J/E_C = 50$): "
        rf"$\omega_{{01}}/2\pi = {w01:.4f}$ GHz, $\alpha/2\pi = {alpha*1e3:.1f}$ MHz",
        fontsize=11,
        y=1.02,
    )
    fig.tight_layout()
    fig_path = out_dir / "bare_spectrum_and_dispersive_baseline.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "EJ_GHz": EJ_GHZ,
        "EC_GHz": EC_GHZ,
        "g01_GHz": G01_GHZ,
        "g_tilde_GHz": g_tilde,
        "omega_01_GHz": w01,
        "omega_12_GHz": w12,
        "alpha_GHz": alpha,
        "n_01": n01,
        "n_12": n12,
        "n_bound_states": n_bound,
        "w01_charge_dispersion_GHz": w01_disp_ghz,
        "charge_dispersion_by_level_GHz": {str(k): float(charge_disp_ghz[k]) for k in range(14)},
        "bare_energies_ng0_GHz": {str(k): float(evals0[k]) for k in range(14)},
        "convergence_max_diff_35_50_ng0_GHz": diff_35_50_ng0,
        "convergence_max_diff_25_50_ng0_GHz": diff_25_50_ng0,
        "convergence_max_diff_35_50_ng25_GHz": diff_35_50_ng25,
        "sample_points": {},
    }
    for wr_s in [6.0, 6.5, 7.0, 7.2, 7.5, 8.0]:
        idx = int(np.argmin(np.abs(wr_grid - wr_s)))
        summary["sample_points"][f"{wr_s:.1f}_GHz"] = {
            "delta_GHz": float(delta_grid[idx]),
            "n_crit": float(ncrit_grid[idx]),
            "chi_full_MHz": float(chi_full[idx] * 1e3),
            "chi_rwa_MHz": float(chi_rwa[idx] * 1e3),
            "chi_3lev_rwa_MHz": float(chi_3lev_rwa[idx] * 1e3),
            "lamb_full_MHz": float(lamb_full[idx] * 1e3),
        }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
