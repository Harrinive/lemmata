"""Stage 2: Semiclassical Floquet sweep across (omega_r, n_bar, n_g).

Scans omega_r / 2pi in [6.0, 8.0] GHz and n_bar in [1, 60] across n_g in [0, 0.5]
to map measurement-induced state transitions (MIST), separating typical (median
over n_g) from worst-case (max over n_g) bare-state infidelities 1 - P_j^(j)
for j in {0, 1}, and comparing against n_crit = Delta^2 / (4 g_01^2).
"""
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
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
N_MAX = 25  # N_ch = 51
N_T = 200


def _worker_init():
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"


def bare_transmon(n_max: int, ng: float):
    n_vals = np.arange(-n_max, n_max + 1, dtype=np.float64)
    diag = 4.0 * EC * (n_vals - ng) ** 2
    off_diag = -0.5 * EJ * np.ones(len(n_vals) - 1, dtype=np.float64)
    evals, evecs = eigh_tridiagonal(diag, off_diag)
    return evals, evecs, n_vals


def eval_fd_slice(args):
    """Evaluate all (n_bar, n_g) for a single drive frequency fd_GHz."""
    fd_GHz, n_bar_grid, ng_grid = args
    n_vals = np.arange(-N_MAX, N_MAX + 1, dtype=np.float64)
    dim = len(n_vals)
    T = 1.0 / fd_GHz
    dt = T / N_T

    # Pre-diagonalize V = -E_J cos(phi)
    v_diag = np.zeros(dim, dtype=np.float64)
    v_off = -0.5 * EJ * np.ones(dim - 1, dtype=np.float64)
    v_evals, v_vecs = eigh_tridiagonal(v_diag, v_off)
    exp_v_half = (v_vecs * np.exp(-1j * 2.0 * np.pi * v_evals * (0.5 * dt))) @ v_vecs.T

    t_mid = (np.arange(N_T, dtype=np.float64) + 0.5) * dt
    cos_t = np.cos(2.0 * np.pi * fd_GHz * t_mid)

    # Precompute bare eigenstates for each ng
    bare_vecs = []
    t_kins = []
    for ng in ng_grid:
        _, evecs, _ = bare_transmon(N_MAX, ng)
        bare_vecs.append(evecs)
        t_kins.append(4.0 * EC * (n_vals - ng) ** 2)

    n_nb = len(n_bar_grid)
    n_ng = len(ng_grid)
    infid0 = np.zeros((n_nb, n_ng), dtype=np.float64)
    infid1 = np.zeros((n_nb, n_ng), dtype=np.float64)
    leak0 = np.zeros((n_nb, n_ng), dtype=np.float64)
    leak1 = np.zeros((n_nb, n_ng), dtype=np.float64)

    for i_nb, n_bar in enumerate(n_bar_grid):
        omega_d = 2.0 * G_COUP * np.sqrt(n_bar)
        drive_t = omega_d * cos_t
        for i_ng in range(n_ng):
            t_kin = t_kins[i_ng]
            U = np.eye(dim, dtype=np.complex128)
            for k in range(N_T):
                U = exp_v_half @ U
                phase_kin = np.exp(-1j * 2.0 * np.pi * (t_kin + drive_t[k] * n_vals) * dt)
                U = phase_kin[:, None] * U
                U = exp_v_half @ U
            _, evecs_u = np.linalg.eig(U)
            overlaps = np.abs(bare_vecs[i_ng].T.conj() @ evecs_u) ** 2
            idx0 = int(np.argmax(overlaps[0]))
            idx1 = int(np.argmax(overlaps[1]))
            infid0[i_nb, i_ng] = 1.0 - overlaps[0, idx0]
            infid1[i_nb, i_ng] = 1.0 - overlaps[1, idx1]
            leak0[i_nb, i_ng] = 1.0 - np.sum(overlaps[:3, idx0])
            leak1[i_nb, i_ng] = 1.0 - np.sum(overlaps[:3, idx1])

    return infid0, infid1, leak0, leak1


def main():
    t0 = time.perf_counter()
    os.makedirs("runs", exist_ok=True)

    fd_grid = np.round(np.linspace(6.0, 8.0, 21), 4).astype(np.float64)
    n_bar_grid = np.arange(1, 61, 1, dtype=np.float64)
    ng_grid = np.linspace(0.0, 0.5, 26, dtype=np.float64)

    tasks = [(float(fd), n_bar_grid, ng_grid) for fd in fd_grid]
    n_fd = len(fd_grid)
    n_nb = len(n_bar_grid)
    n_ng = len(ng_grid)

    infid0_all = np.zeros((n_fd, n_nb, n_ng), dtype=np.float64)
    infid1_all = np.zeros((n_fd, n_nb, n_ng), dtype=np.float64)
    leak0_all = np.zeros((n_fd, n_nb, n_ng), dtype=np.float64)
    leak1_all = np.zeros((n_fd, n_nb, n_ng), dtype=np.float64)

    with ProcessPoolExecutor(max_workers=5, initializer=_worker_init) as ex:
        for i_fd, res in enumerate(ex.map(eval_fd_slice, tasks)):
            infid0_all[i_fd], infid1_all[i_fd], leak0_all[i_fd], leak1_all[i_fd] = res

    # Worst-case over n_g and typical (median over n_g)
    worst_infid = np.maximum(np.max(infid0_all, axis=2), np.max(infid1_all, axis=2))
    med_infid = np.maximum(np.median(infid0_all, axis=2), np.median(infid1_all, axis=2))

    # Threshold 0.01 (1% infidelity): last passing n_bar for each fd
    thresh = 0.01
    n_safe_worst = np.zeros(n_fd, dtype=np.int64)
    n_safe_med = np.zeros(n_fd, dtype=np.int64)
    for i_fd in range(n_fd):
        fail_w = np.where(worst_infid[i_fd] > thresh)[0]
        n_safe_worst[i_fd] = int(n_bar_grid[fail_w[0]] - 1) if len(fail_w) > 0 else int(n_bar_grid[-1])
        fail_m = np.where(med_infid[i_fd] > thresh)[0]
        n_safe_med[i_fd] = int(n_bar_grid[fail_m[0]] - 1) if len(fail_m) > 0 else int(n_bar_grid[-1])

    # n_crit(g_01) for comparison
    ev_mid, vecs_mid, n_vals = bare_transmon(N_MAX, 0.25)
    omega_01 = ev_mid[1] - ev_mid[0]
    n_01 = abs((vecs_mid[:, 0].T @ (n_vals * vecs_mid[:, 1])))
    g_01 = G_COUP * n_01
    n_crit_g01 = (fd_grid - omega_01) ** 2 / (4.0 * g_01 ** 2)

    with h5py.File("runs/stage2_floquet_sweep.h5", "w") as f:
        f.attrs["thresh_infid"] = thresh
        ds_fd = f.create_dataset("fd_GHz", data=fd_grid)
        ds_fd.make_scale("fd")
        ds_nb = f.create_dataset("n_bar", data=n_bar_grid)
        ds_nb.make_scale("n_bar")
        ds_ng = f.create_dataset("ng", data=ng_grid)
        ds_ng.make_scale("ng")

        for name, arr in [
            ("infid0", infid0_all),
            ("infid1", infid1_all),
            ("leak0", leak0_all),
            ("leak1", leak1_all),
        ]:
            ds = f.create_dataset(name, data=arr)
            ds.dims[0].attach_scale(ds_fd)
            ds.dims[1].attach_scale(ds_nb)
            ds.dims[2].attach_scale(ds_ng)

        f.create_dataset("n_safe_worst", data=n_safe_worst)
        f.create_dataset("n_safe_med", data=n_safe_med)
        f.create_dataset("n_crit_g01", data=n_crit_g01)

    best_idx = int(np.argmax(n_safe_worst))
    elapsed = time.perf_counter() - t0
    metrics = {
        "best_fd_GHz": float(fd_grid[best_idx]),
        "best_n_safe_worst": int(n_safe_worst[best_idx]),
        "best_n_safe_med": int(n_safe_med[best_idx]),
        "best_n_crit_g01": float(n_crit_g01[best_idx]),
        "elapsed_s": float(elapsed),
    }
    print(f"Floquet sweep complete in {elapsed:.1f} s:")
    print("  fd_GHz | n_crit(g01) | n_safe_med (1%) | n_safe_worst (1%)")
    for i_fd in range(n_fd):
        print(f"  {fd_grid[i_fd]:6.2f} | {n_crit_g01[i_fd]:11.1f} | {n_safe_med[i_fd]:15d} | {n_safe_worst[i_fd]:17d}")
    print("METRICS_JSON:" + json.dumps(metrics))


if __name__ == "__main__":
    main()
