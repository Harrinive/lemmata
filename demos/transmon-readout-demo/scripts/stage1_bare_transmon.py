"""Stage 1: Bare transmon spectrum, cosine well depth, and offset-charge dispersion.

Computes exact bare eigenvalues, transition frequencies, charge dispersion,
and charge matrix elements of the cosine transmon Hamiltonian at E_J/E_C = 50,
comparing against the Duffing/Kerr approximation across a multi-cutoff
convergence ladder in the charge basis.
"""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == true)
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


E_J_GHZ = 14.0
E_C_GHZ = 0.28
G_01_GHZ = 0.10
N_LEVELS_KEEP = 14
N_CUT_LADDER = [25, 40, 60]
N_NG_GRID = 51


def build_transmon_charge_hamiltonian(
    e_j: float, e_c: float, n_g: float, n_cut: int
) -> tuple[np.ndarray, np.ndarray]:
    """Build transmon Hamiltonian (in GHz, i.e. H/h) and charge operator n_hat."""
    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    dim = n_vals.size
    h_mat = np.diag(4.0 * e_c * (n_vals - n_g) ** 2)
    off = -0.5 * e_j * np.ones(dim - 1, dtype=np.float64)
    h_mat += np.diag(off, k=1) + np.diag(off, k=-1)
    n_op = np.diag(n_vals)
    return h_mat, n_op


def solve_bare_transmon(
    e_j: float, e_c: float, n_g: float, n_cut: int, n_keep: int = N_LEVELS_KEEP
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Diagonalize H_t(n_g)/h and return lowest n_keep eigenenergies, eigenvectors,
    charge operator in eigenbasis, and Hermiticity residual."""
    h_mat, n_op = build_transmon_charge_hamiltonian(e_j, e_c, n_g, n_cut)
    herm_err = float(np.max(np.abs(h_mat - h_mat.T)))
    evals, evecs = eigh(h_mat, subset_by_index=[0, n_keep - 1])
    # Fix gauge deterministically so <k+1|n|k> >= 0 where nonzero
    for k in range(n_keep - 1):
        elem = float(evecs[:, k + 1].T @ (n_op @ evecs[:, k]))
        if elem < 0:
            evecs[:, k + 1] *= -1.0
    n_eig = evecs.T @ n_op @ evecs
    return evals, evecs, n_eig, herm_err


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    ng_grid = np.linspace(0.0, 0.5, N_NG_GRID)
    total_steps = len(N_CUT_LADDER) + 1

    conv_evals_ng0: dict[str, np.ndarray] = {}
    conv_eps: dict[str, np.ndarray] = {}
    conv_n01: dict[str, float] = {}
    max_herm_err = 0.0

    # Sweep charge-basis cutoffs for convergence verification
    for idx, n_cut in enumerate(N_CUT_LADDER, start=1):
        print(f"[{idx}/{total_steps}] Diagonalizing bare transmon at N_cut={n_cut}", flush=True)
        evals_grid = np.zeros((N_NG_GRID, N_LEVELS_KEEP), dtype=np.float64)
        for j, ng in enumerate(ng_grid):
            ev, _, n_eig, herr = solve_bare_transmon(E_J_GHZ, E_C_GHZ, float(ng), n_cut)
            evals_grid[j] = ev
            max_herm_err = max(max_herm_err, herr)
            if j == 0:
                n_eig_ng0 = n_eig
        conv_evals_ng0[str(n_cut)] = evals_grid[0]
        # Charge dispersion of each level k across n_g in [0, 0.5]
        eps_k = np.max(evals_grid, axis=0) - np.min(evals_grid, axis=0)
        conv_eps[str(n_cut)] = eps_k
        conv_n01[str(n_cut)] = float(abs(n_eig_ng0[1, 0]))
        if n_cut == N_CUT_LADDER[-1]:
            evals_grid_ref = evals_grid
            n_eig_ref = n_eig_ng0

    print(f"[{total_steps}/{total_steps}] Computing Duffing comparison and writing outputs", flush=True)

    evals_ng0 = evals_grid_ref[0]
    evals_ng05 = evals_grid_ref[-1]
    e_rel_ng0 = evals_ng0 - evals_ng0[0]
    e_rel_ng05 = evals_ng05 - evals_ng05[0]
    w_trans_ng0 = np.diff(evals_ng0)
    w_trans_ng05 = np.diff(evals_ng05)
    eps_levels = conv_eps[str(N_CUT_LADDER[-1])]

    # Transition charge dispersion for 0->1 and k->k+1
    w_01_ng = evals_grid_ref[:, 1] - evals_grid_ref[:, 0]
    eps_01 = float(np.max(w_01_ng) - np.min(w_01_ng))

    w01_ghz = float(w_trans_ng0[0])
    alpha_ghz = float(w_trans_ng0[1] - w_trans_ng0[0])
    n01 = float(abs(n_eig_ref[1, 0]))
    n_zpf = float((E_J_GHZ / (32.0 * E_C_GHZ)) ** 0.25)
    g_charge_ghz = G_01_GHZ / n01

    # Cosine potential barrier top is at E = +E_J (well depth 2*E_J from -E_J to +E_J)
    above_barrier_ng0 = evals_ng0 > E_J_GHZ
    first_above_barrier_k = int(np.argmax(above_barrier_ng0))
    n_bound_levels = first_above_barrier_k  # levels 0 .. k-1 have E_k <= +E_J

    # Duffing / Kerr approximation matched to exact w_01 and alpha
    k_idx = np.arange(N_LEVELS_KEEP, dtype=np.float64)
    e_duffing_rel = k_idx * w01_ghz + 0.5 * k_idx * (k_idx - 1.0) * alpha_ghz
    w_trans_duffing = np.diff(e_duffing_rel)

    # Save HDF5 archive
    h5_path = runs_dir / "stage1_bare_transmon.h5"
    with h5py.File(h5_path, "w") as hf:
        hf.attrs["E_J_GHz"] = E_J_GHZ
        hf.attrs["E_C_GHz"] = E_C_GHZ
        hf.attrs["g_01_GHz"] = G_01_GHZ
        hf.attrs["g_charge_GHz"] = g_charge_ghz
        hf.attrs["n_01"] = n01
        hf.attrs["n_zpf"] = n_zpf
        hf.attrs["omega_01_GHz"] = w01_ghz
        hf.attrs["alpha_GHz"] = alpha_ghz
        hf.attrs["first_above_barrier_k"] = first_above_barrier_k
        hf.create_dataset("ng_grid", data=ng_grid)
        hf.create_dataset("evals_grid_GHz", data=evals_grid_ref)
        hf.create_dataset("evals_ng0_GHz", data=evals_ng0)
        hf.create_dataset("evals_ng05_GHz", data=evals_ng05)
        hf.create_dataset("charge_dispersion_GHz", data=eps_levels)
        hf.create_dataset("transition_freq_ng0_GHz", data=w_trans_ng0)
        hf.create_dataset("transition_freq_ng05_GHz", data=w_trans_ng05)
        hf.create_dataset("transition_freq_duffing_GHz", data=w_trans_duffing)
        hf.create_dataset("charge_matrix_ng0", data=n_eig_ref)
        conv_grp = hf.create_group("convergence")
        for n_cut in N_CUT_LADDER:
            conv_grp.create_dataset(f"evals_ng0_Ncut_{n_cut}", data=conv_evals_ng0[str(n_cut)])
            conv_grp.create_dataset(f"eps_Ncut_{n_cut}", data=conv_eps[str(n_cut)])

    # Plot publication-clean 2-panel figure
    plt.rcParams.update({
        "font.size": 10,
        "axes.labelsize": 10.5,
        "axes.titlesize": 11,
        "legend.fontsize": 8.8,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
    })
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=200)

    # Panel A: Transition frequencies omega_{k,k+1} for cosine transmon vs Duffing
    ax = axes[0]
    k_trans = np.arange(len(w_trans_ng0))
    # Band across all n_g in [0, 0.5]
    w_trans_all = np.diff(evals_grid_ref, axis=1)
    w_min = np.min(w_trans_all, axis=0)
    w_max = np.max(w_trans_all, axis=0)
    ax.fill_between(
        k_trans, w_min, w_max, color="#2563eb", alpha=0.22,
        label=r"Cosine transmon band ($n_g \in [0, 0.5]$)"
    )
    ax.plot(k_trans, w_trans_ng0, "o-", color="#1d4ed8", lw=1.8, ms=5, label=r"Cosine ($n_g = 0$)")
    ax.plot(k_trans, w_trans_ng05, "s--", color="#0284c7", lw=1.4, ms=4.5, label=r"Cosine ($n_g = 0.5$)")
    ax.plot(k_trans, w_trans_duffing, "^:", color="#dc2626", lw=1.7, ms=5, label=r"Duffing/Kerr ($\omega_{01} + k\alpha$)")
    ax.axvline(first_above_barrier_k - 0.5, color="#475569", ls="-.", lw=1.2)
    ax.text(
        first_above_barrier_k - 0.35, 9.6,
        f"Cosine barrier\n($E_k > +E_J$ for $k \\geq {first_above_barrier_k}$)",
        fontsize=8.5, color="#334155", va="top"
    )
    ax.set_xlabel(r"Lower level index $k$ (transition $k \to k+1$)")
    ax.set_ylabel(r"Transition frequency $\omega_{k,k+1}/2\pi$ (GHz)")
    ax.set_title(r"Cosine Well Turnaround vs. Duffing Approximation")
    ax.set_xlim(-0.3, 10.3)
    ax.set_ylim(0.5, 10.5)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower left", frameon=True, framealpha=0.92)

    # Panel B: Level charge dispersion epsilon_k (log scale)
    ax2 = axes[1]
    k_disp = np.arange(11)
    ax2.semilogy(k_disp, eps_levels[:11], "o-", color="#0f766e", lw=2.0, ms=6, label=r"Level dispersion $\epsilon_k/h$")
    ax2.axvspan(first_above_barrier_k - 0.5, 10.6, color="#fef3c7", alpha=0.65, label=r"Above cosine barrier ($E_k > +E_J$)")
    ax2.axhline(1e-3, color="#64748b", ls=":", lw=1.0)
    ax2.text(0.15, 1.4e-3, "1 MHz", fontsize=8.2, color="#475569")
    ax2.axhline(1.0, color="#b45309", ls=":", lw=1.0)
    ax2.text(0.15, 1.35, "1 GHz", fontsize=8.2, color="#92400e")
    for k_ann in [1, 4, 5, 6]:
        val = eps_levels[k_ann]
        txt = f"{val*1e6:.1f} kHz" if val < 1e-3 else (f"{val*1e3:.0f} MHz" if val < 1.0 else f"{val:.2f} GHz")
        ax2.annotate(
            txt, xy=(k_ann, val), xytext=(k_ann - 0.2, val * 2.4),
            fontsize=8.2, color="#134e4a", fontweight="semibold"
        )
    ax2.set_xlabel(r"Transmon level index $k$")
    ax2.set_ylabel(r"Peak-to-peak charge dispersion $\epsilon_k/h$ (GHz)")
    ax2.set_title(r"Charge Dispersion Explodes Near/Above Barrier ($E_J/E_C=50$)")
    ax2.set_xlim(-0.3, 10.3)
    ax2.set_ylim(1e-7, 15.0)
    ax2.grid(True, which="both", alpha=0.25)
    ax2.legend(loc="lower right", frameon=True, framealpha=0.92)

    fig.suptitle(
        r"Bare Cosine Transmon ($E_J/h = 14.0$ GHz, $E_C/h = 0.28$ GHz, $E_J/E_C = 50$): Well Depth & Charge Dispersion",
        fontsize=11.5, fontweight="bold", y=1.01
    )
    fig.tight_layout()
    fig_path = runs_dir / "fig1_bare_transmon_spectrum.png"
    fig.savefig(fig_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "E_J_GHz": E_J_GHZ,
        "E_C_GHz": E_C_GHZ,
        "E_J_over_E_C": E_J_GHZ / E_C_GHZ,
        "omega_01_GHz": w01_ghz,
        "alpha_GHz": alpha_ghz,
        "n_01": n01,
        "n_zpf": n_zpf,
        "g_01_GHz": G_01_GHZ,
        "g_charge_GHz": g_charge_ghz,
        "first_above_barrier_k": first_above_barrier_k,
        "n_bound_levels": n_bound_levels,
        "E_levels_ng0_GHz": [float(x) for x in evals_ng0[:11]],
        "E_rel_ng0_GHz": [float(x) for x in e_rel_ng0[:11]],
        "omega_trans_ng0_GHz": [float(x) for x in w_trans_ng0[:10]],
        "omega_trans_duffing_GHz": [float(x) for x in w_trans_duffing[:10]],
        "eps_01_GHz": eps_01,
        "eps_levels_GHz": [float(x) for x in eps_levels[:11]],
        "max_hermiticity_err": max_herm_err,
        "convergence_evals_ng0_k0_to_10": {
            k: [float(x) for x in v[:11]] for k, v in conv_evals_ng0.items()
        },
        "convergence_eps_k0_to_10": {
            k: [float(x) for x in v[:11]] for k, v in conv_eps.items()
        },
        "max_diff_Ncut40_vs_60_GHz": float(
            np.max(np.abs(conv_evals_ng0["40"][:11] - conv_evals_ng0["60"][:11]))
        ),
        "max_eps_diff_Ncut40_vs_60_GHz": float(
            np.max(np.abs(conv_eps["40"][:11] - conv_eps["60"][:11]))
        ),
    }
    summary_path = runs_dir / "stage1_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
