"""Stage 1: Bare transmon spectrum, charge dispersion, and dispersive parameters.

Computes exact charge-basis eigenvalues and eigenstates for E_J/h = 14.0 GHz,
E_C/h = 0.28 GHz (E_J/E_C = 50), verifies truncation convergence across
N_ch = 31, 41, 51, and characterizes charge dispersion and dispersive shifts.
"""
import json
import os
import time
import h5py
import numpy as np
from scipy.linalg import eigh_tridiagonal

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)

EJ = 14.0  # GHz (E_J / h)
EC = 0.28  # GHz (E_C / h)
G_COUP = 0.10  # GHz (g / 2pi)


def solve_transmon_charge_basis(n_max: int, ng: float):
    """Diagonalize transmon Hamiltonian in charge basis n in [-n_max, n_max]."""
    n_vals = np.arange(-n_max, n_max + 1, dtype=np.float64)
    diag = 4.0 * EC * (n_vals - ng) ** 2
    off_diag = -0.5 * EJ * np.ones(len(n_vals) - 1, dtype=np.float64)
    evals, evecs = eigh_tridiagonal(diag, off_diag)
    return evals, evecs, n_vals


def main():
    t0 = time.perf_counter()
    os.makedirs("runs", exist_ok=True)

    ng_grid = np.linspace(0.0, 0.5, 201, dtype=np.float64)
    n_max_ladder = [15, 20, 25]  # N_ch = 31, 41, 51
    n_levels = 14

    evals_by_nmax = {}
    for n_max in n_max_ladder:
        arr = np.zeros((len(ng_grid), n_levels), dtype=np.float64)
        for i, ng in enumerate(ng_grid):
            ev, _, _ = solve_transmon_charge_basis(n_max, ng)
            arr[i] = ev[:n_levels]
        evals_by_nmax[n_max] = arr

    # Convergence deltas
    delta_15_20 = np.max(np.abs(evals_by_nmax[20] - evals_by_nmax[15]))
    delta_20_25 = np.max(np.abs(evals_by_nmax[25] - evals_by_nmax[20]))

    evals = evals_by_nmax[25]
    e_min = np.min(evals, axis=0)
    e_max = np.max(evals, axis=0)
    e_mean = np.mean(evals, axis=0)
    dispersion = e_max - e_min

    # At ng = 0.25 (midpoint)
    ev_mid, vecs_mid, n_vals = solve_transmon_charge_basis(25, 0.25)
    omega_01 = ev_mid[1] - ev_mid[0]
    omega_12 = ev_mid[2] - ev_mid[1]
    alpha = omega_12 - omega_01

    # Charge matrix elements |<j|n|k>| at ng = 0.25
    n_mat = (vecs_mid[:, :n_levels].T @ (n_vals[:, None] * vecs_mid[:, :n_levels]))
    n_01 = abs(n_mat[0, 1])
    n_12 = abs(n_mat[1, 2])

    # Save HDF5
    h5_path = "runs/stage1_bare_transmon.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ
        f.attrs["EC_GHz"] = EC
        f.attrs["g_GHz"] = G_COUP
        f.attrs["n_max_ref"] = 25
        ds_ng = f.create_dataset("ng_grid", data=ng_grid)
        ds_ng.make_scale("ng")
        ds_lvl = f.create_dataset("level_index", data=np.arange(n_levels, dtype=np.int64))
        ds_lvl.make_scale("level")

        ds_e = f.create_dataset("energies_GHz", data=evals)
        ds_e.dims[0].attach_scale(ds_ng)
        ds_e.dims[1].attach_scale(ds_lvl)

        ds_disp = f.create_dataset("charge_dispersion_GHz", data=dispersion)
        ds_disp.dims[0].attach_scale(ds_lvl)

        ds_nmat = f.create_dataset("n_matrix_abs_mid", data=np.abs(n_mat))

    elapsed = time.perf_counter() - t0
    metrics = {
        "omega_01_GHz": float(omega_01),
        "alpha_GHz": float(alpha),
        "n_01_abs": float(n_01),
        "n_12_abs": float(n_12),
        "delta_nmax_15_20_GHz": float(delta_15_20),
        "delta_nmax_20_25_GHz": float(delta_20_25),
        "dispersion_0_GHz": float(dispersion[0]),
        "dispersion_1_GHz": float(dispersion[1]),
        "dispersion_5_GHz": float(dispersion[5]),
        "dispersion_8_GHz": float(dispersion[8]),
        "dispersion_10_GHz": float(dispersion[10]),
        "elapsed_s": float(elapsed),
    }
    print(f"Bare transmon (EJ={EJ} GHz, EC={EC} GHz, EJ/EC={EJ/EC:.1f}):")
    print(f"  omega_01 / 2pi = {omega_01:.6f} GHz, alpha / 2pi = {alpha:.6f} GHz")
    print(f"  |<0|n|1>| = {n_01:.4f}, |<1|n|2>| = {n_12:.4f}")
    print(f"  Truncation convergence (max |dE| over 14 levels, ng in [0, 0.5]):")
    print(f"    N_ch 31->41: {delta_15_20:.3e} GHz")
    print(f"    N_ch 41->51: {delta_20_25:.3e} GHz")
    print("  Charge dispersion (GHz) by level:")
    for k in range(n_levels):
        print(f"    k={k:2d}: E_mean={e_mean[k]:8.4f} GHz, eps_k={dispersion[k]:.3e} GHz")
    print("METRICS_JSON:" + json.dumps(metrics))


if __name__ == "__main__":
    main()
