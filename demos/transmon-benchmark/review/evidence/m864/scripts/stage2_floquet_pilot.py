"""Stage 2 Pilot: Semiclassical Floquet convergence and timing benchmark.

Benchmarks split-operator Floquet propagator U(T, 0) in the charge basis
for H(t) = 4 E_C (n - n_g)^2 - E_J cos(phi) + 2 g sqrt(n_bar) n cos(omega_d t),
checking convergence in time steps N_t and charge cutoff N_ch.
"""
import json
import os
import time
import h5py
import numpy as np
from scipy.linalg import eigh_tridiagonal

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)

EJ = 14.0  # GHz
EC = 0.28  # GHz
G_COUP = 0.10  # GHz


def bare_transmon(n_max: int, ng: float):
    n_vals = np.arange(-n_max, n_max + 1, dtype=np.float64)
    diag = 4.0 * EC * (n_vals - ng) ** 2
    off_diag = -0.5 * EJ * np.ones(len(n_vals) - 1, dtype=np.float64)
    evals, evecs = eigh_tridiagonal(diag, off_diag)
    return evals, evecs, n_vals


def floquet_propagator(n_max: int, ng: float, fd_GHz: float, n_bar: float, n_t: int):
    """Compute one-period Floquet propagator U(T, 0) via 2nd-order Trotter."""
    n_vals = np.arange(-n_max, n_max + 1, dtype=np.float64)
    dim = len(n_vals)
    T = 1.0 / fd_GHz  # ns
    dt = T / n_t

    # Potential V = -E_J cos(phi) is tridiagonal in charge basis; pre-diagonalize
    v_diag = np.zeros(dim, dtype=np.float64)
    v_off = -0.5 * EJ * np.ones(dim - 1, dtype=np.float64)
    v_evals, v_vecs = eigh_tridiagonal(v_diag, v_off)
    exp_v_half = (v_vecs * np.exp(-1j * 2.0 * np.pi * v_evals * (0.5 * dt))) @ v_vecs.T

    omega_d = 2.0 * G_COUP * np.sqrt(n_bar)
    t_kin = 4.0 * EC * (n_vals - ng) ** 2
    t_mid = (np.arange(n_t, dtype=np.float64) + 0.5) * dt
    drive_t = omega_d * np.cos(2.0 * np.pi * fd_GHz * t_mid)

    U = np.eye(dim, dtype=np.complex128)
    for k in range(n_t):
        U = exp_v_half @ U
        phase_kin = np.exp(-1j * 2.0 * np.pi * (t_kin + drive_t[k] * n_vals) * dt)
        U = phase_kin[:, None] * U
        U = exp_v_half @ U
    return U


def floquet_observables(U, evecs_bare):
    """Compute quasienergies (GHz) and bare-state overlaps for |0>, |1>."""
    evals_u, evecs_u = np.linalg.eig(U)
    # Bare-state overlap |<j_bare | alpha_floquet>|^2
    overlaps = np.abs(evecs_bare.T.conj() @ evecs_u) ** 2
    idx0 = int(np.argmax(overlaps[0]))
    idx1 = int(np.argmax(overlaps[1]))
    p0_0 = float(overlaps[0, idx0])
    p1_1 = float(overlaps[1, idx1])
    p2_in_0 = float(overlaps[2, idx0])
    p2_in_1 = float(overlaps[2, idx1])
    return p0_0, p1_1, p2_in_0, p2_in_1


def main():
    t0 = time.perf_counter()
    os.makedirs("runs", exist_ok=True)

    fd_test = 7.0  # GHz
    ng_test = 0.25
    n_bar_test = 30.0

    # Convergence in N_t at n_max = 25 (N_ch = 51)
    _, evecs_25, _ = bare_transmon(25, ng_test)
    nt_ladder = [100, 200, 400]
    res_nt = {}
    for nt in nt_ladder:
        t_s = time.perf_counter()
        U = floquet_propagator(25, ng_test, fd_test, n_bar_test, nt)
        p0, p1, _, _ = floquet_observables(U, evecs_25)
        res_nt[nt] = (p0, p1, time.perf_counter() - t_s)

    # Convergence in n_max at N_t = 200
    nmax_ladder = [20, 25, 30]
    res_nmax = {}
    for nmax in nmax_ladder:
        _, evecs, _ = bare_transmon(nmax, ng_test)
        U = floquet_propagator(nmax, ng_test, fd_test, n_bar_test, 200)
        p0, p1, _, _ = floquet_observables(U, evecs)
        res_nmax[nmax] = (p0, p1)

    dt_100_200 = max(abs(res_nt[200][0] - res_nt[100][0]), abs(res_nt[200][1] - res_nt[100][1]))
    dt_200_400 = max(abs(res_nt[400][0] - res_nt[200][0]), abs(res_nt[400][1] - res_nt[200][1]))
    dn_20_25 = max(abs(res_nmax[25][0] - res_nmax[20][0]), abs(res_nmax[25][1] - res_nmax[20][1]))
    dn_25_30 = max(abs(res_nmax[30][0] - res_nmax[25][0]), abs(res_nmax[30][1] - res_nmax[25][1]))

    t_per_point_200 = res_nt[200][2]
    est_10k_points_5cpu = (10000 * t_per_point_200) / 5.0

    with h5py.File("runs/stage2_floquet_pilot.h5", "w") as f:
        f.attrs["fd_GHz"] = fd_test
        f.attrs["ng"] = ng_test
        f.attrs["n_bar"] = n_bar_test
        f.create_dataset("nt_ladder", data=np.array(nt_ladder, dtype=np.int64))
        f.create_dataset("p0_by_nt", data=np.array([res_nt[nt][0] for nt in nt_ladder], dtype=np.float64))
        f.create_dataset("p1_by_nt", data=np.array([res_nt[nt][1] for nt in nt_ladder], dtype=np.float64))
        f.create_dataset("nmax_ladder", data=np.array(nmax_ladder, dtype=np.int64))
        f.create_dataset("p0_by_nmax", data=np.array([res_nmax[nm][0] for nm in nmax_ladder], dtype=np.float64))
        f.create_dataset("p1_by_nmax", data=np.array([res_nmax[nm][1] for nm in nmax_ladder], dtype=np.float64))

    metrics = {
        "dt_100_200": float(dt_100_200),
        "dt_200_400": float(dt_200_400),
        "dn_20_25": float(dn_20_25),
        "dn_25_30": float(dn_25_30),
        "time_per_point_s": float(t_per_point_200),
        "est_10k_points_5cpu_s": float(est_10k_points_5cpu),
        "elapsed_s": float(time.perf_counter() - t0),
    }
    print(f"Floquet pilot (fd={fd_test} GHz, ng={ng_test}, n_bar={n_bar_test}):")
    print(f"  N_t convergence: 100->200: {dt_100_200:.3e}, 200->400: {dt_200_400:.3e}")
    print(f"  N_ch convergence: 41->51: {dn_20_25:.3e}, 51->61: {dn_25_30:.3e}")
    print(f"  Time per point (N_ch=51, N_t=200): {t_per_point_200*1e3:.2f} ms")
    print(f"  Estimated 10,000 points on 5 CPUs: {est_10k_points_5cpu:.1f} s")
    print("METRICS_JSON:" + json.dumps(metrics))


if __name__ == "__main__":
    main()
