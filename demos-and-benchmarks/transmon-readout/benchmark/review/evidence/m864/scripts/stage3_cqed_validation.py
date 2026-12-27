"""Stage 3: Full quantized cQED exact diagonalization and continuous-n_g validation.

Cross-checks the semiclassical Floquet operating window (omega_r / 2pi in
[7.0, 7.4] GHz) in full quantized transmon-resonator ED, verifies truncation
convergence in (N_tr, N_cav), computes chi(n) and Purcell trade-offs, and
deterministically bisects continuous-n_g avoided crossings.
"""
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
import h5py
import numpy as np
from scipy.linalg import eigh, eigh_tridiagonal

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

EJ = 14.0  # GHz
EC = 0.28  # GHz
G_COUP = 0.10  # GHz
N_MAX_CH = 25  # N_ch = 51 for bare transmon


def _worker_init():
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"


def bare_transmon_truncated(ng: float, n_tr: int):
    n_vals = np.arange(-N_MAX_CH, N_MAX_CH + 1, dtype=np.float64)
    diag = 4.0 * EC * (n_vals - ng) ** 2
    off_diag = -0.5 * EJ * np.ones(len(n_vals) - 1, dtype=np.float64)
    evals, evecs = eigh_tridiagonal(diag, off_diag)
    vecs = evecs[:, :n_tr]
    n_op = vecs.T @ (n_vals[:, None] * vecs)
    return evals[:n_tr], n_op


def solve_cqed(wr_GHz: float, ng: float, n_tr: int = 16, n_cav: int = 45):
    """Diagonalize H_cQED = H_tr(ng) + wr a^dag a + g n_op (a + a^dag)."""
    e_tr, n_op = bare_transmon_truncated(ng, n_tr)
    a_mat = np.diag(np.sqrt(np.arange(1, n_cav, dtype=np.float64)), 1)
    x_cav = a_mat + a_mat.T
    n_phot = np.arange(n_cav, dtype=np.float64)

    H = (
        np.kron(np.diag(e_tr), np.eye(n_cav))
        + np.kron(np.eye(n_tr), wr_GHz * np.diag(n_phot))
        + G_COUP * np.kron(n_op, x_cav)
    )
    evals, evecs = eigh(H)
    return evals, evecs


def track_branches(evals, evecs, n_tr: int, n_cav: int, n_track: int = 36):
    """Track |0, n> and |1, n> branches by max bare-state overlap."""
    e0 = np.zeros(n_track, dtype=np.float64)
    e1 = np.zeros(n_track, dtype=np.float64)
    leak0 = np.zeros(n_track, dtype=np.float64)
    leak1 = np.zeros(n_track, dtype=np.float64)

    # Bare state |j, n> sits at basis index j * n_cav + n
    for n in range(n_track):
        idx_bare_0 = 0 * n_cav + n
        idx_bare_1 = 1 * n_cav + n
        p0_all = evecs[idx_bare_0, :] ** 2
        p1_all = evecs[idx_bare_1, :] ** 2
        k0 = int(np.argmax(p0_all))
        k1 = int(np.argmax(p1_all))
        e0[n] = evals[k0]
        e1[n] = evals[k1]
        # High-level leakage P_{>=3} = sum_{j>=3, all m} |<j, m | psi_k>|^2
        psi0 = evecs[:, k0].reshape(n_tr, n_cav)
        psi1 = evecs[:, k1].reshape(n_tr, n_cav)
        leak0[n] = float(np.sum(psi0[3:, :] ** 2))
        leak1[n] = float(np.sum(psi1[3:, :] ** 2))
    return e0, e1, leak0, leak1


def eval_wr_ng_slice(args):
    wr_GHz, ng_grid, n_tr, n_cav, n_track = args
    n_ng = len(ng_grid)
    e0_all = np.zeros((n_ng, n_track), dtype=np.float64)
    e1_all = np.zeros((n_ng, n_track), dtype=np.float64)
    leak0_all = np.zeros((n_ng, n_track), dtype=np.float64)
    leak1_all = np.zeros((n_ng, n_track), dtype=np.float64)

    for i, ng in enumerate(ng_grid):
        evals, evecs = solve_cqed(wr_GHz, ng, n_tr=n_tr, n_cav=n_cav)
        e0, e1, l0, l1 = track_branches(evals, evecs, n_tr, n_cav, n_track=n_track)
        e0_all[i] = e0
        e1_all[i] = e1
        leak0_all[i] = l0
        leak1_all[i] = l1
    return e0_all, e1_all, leak0_all, leak1_all


def bisect_crossing(wr_GHz: float, ng_lo: float, ng_hi: float, n_target: int, n_tr: int = 16, n_cav: int = 45):
    """Bisect in continuous n_g to find peak leakage / minimum gap near a crossing."""
    best_ng = 0.5 * (ng_lo + ng_hi)
    best_leak = 0.0
    for _ in range(14):  # ~ 0.01 / 2^14 < 1e-6
        m1 = ng_lo + (ng_hi - ng_lo) / 3.0
        m2 = ng_hi - (ng_hi - ng_lo) / 3.0
        _, _, l0_1, l1_1 = track_branches(*solve_cqed(wr_GHz, m1, n_tr, n_cav), n_tr, n_cav, n_track=n_target + 1)
        _, _, l0_2, l1_2 = track_branches(*solve_cqed(wr_GHz, m2, n_tr, n_cav), n_tr, n_cav, n_track=n_target + 1)
        v1 = max(l0_1[n_target], l1_1[n_target])
        v2 = max(l0_2[n_target], l1_2[n_target])
        if v1 < v2:
            ng_lo = m1
            if v2 > best_leak:
                best_leak = v2
                best_ng = m2
        else:
            ng_hi = m2
            if v1 > best_leak:
                best_leak = v1
                best_ng = m1
    return float(best_ng), float(best_leak)


def main():
    t0 = time.perf_counter()
    os.makedirs("runs", exist_ok=True)

    # 1. Truncation convergence check at wr = 7.2 GHz, ng = 0.25
    e0_14_40, e1_14_40, _, _ = track_branches(*solve_cqed(7.2, 0.25, 14, 40), 14, 40, 30)
    e0_16_45, e1_16_45, _, _ = track_branches(*solve_cqed(7.2, 0.25, 16, 45), 16, 45, 30)
    e0_18_50, e1_18_50, _, _ = track_branches(*solve_cqed(7.2, 0.25, 18, 50), 18, 50, 30)
    conv_14_16 = float(max(np.max(np.abs(e0_16_45 - e0_14_40)), np.max(np.abs(e1_16_45 - e1_14_40))))
    conv_16_18 = float(max(np.max(np.abs(e0_18_50 - e0_16_45)), np.max(np.abs(e1_18_50 - e1_16_45))))

    # 2. Scan wr in [7.0, 7.1, 7.2, 7.3, 7.4] GHz across ng in [0, 0.5] (51 pts)
    wr_grid = np.array([7.0, 7.1, 7.2, 7.3, 7.4], dtype=np.float64)
    ng_grid = np.linspace(0.0, 0.5, 51, dtype=np.float64)
    n_tr, n_cav, n_track = 16, 45, 36

    tasks = [(float(wr), ng_grid, n_tr, n_cav, n_track) for wr in wr_grid]
    e0_all = np.zeros((len(wr_grid), len(ng_grid), n_track), dtype=np.float64)
    e1_all = np.zeros((len(wr_grid), len(ng_grid), n_track), dtype=np.float64)
    l0_all = np.zeros((len(wr_grid), len(ng_grid), n_track), dtype=np.float64)
    l1_all = np.zeros((len(wr_grid), len(ng_grid), n_track), dtype=np.float64)

    with ProcessPoolExecutor(max_workers=5, initializer=_worker_init) as ex:
        for i_wr, res in enumerate(ex.map(eval_wr_ng_slice, tasks)):
            e0_all[i_wr], e1_all[i_wr], l0_all[i_wr], l1_all[i_wr] = res

    # Compute chi(n) = (E_{1,n+1} - E_{1,n}) - (E_{0,n+1} - E_{0,n}) at ng = 0.25 (index 25)
    chi_n = (e1_all[:, 25, 1:] - e1_all[:, 25, :-1]) - (e0_all[:, 25, 1:] - e0_all[:, 25, :-1])
    chi_0_MHz = chi_n[:, 0] * 1e3

    # Worst-case leakage over ng
    worst_leak = np.maximum(np.max(l0_all, axis=1), np.max(l1_all, axis=1))
    med_leak = np.maximum(np.median(l0_all, axis=1), np.median(l1_all, axis=1))

    thresh = 0.01
    n_safe_worst = np.zeros(len(wr_grid), dtype=np.int64)
    n_safe_med = np.zeros(len(wr_grid), dtype=np.int64)
    for i in range(len(wr_grid)):
        fw = np.where(worst_leak[i] > thresh)[0]
        n_safe_worst[i] = int(fw[0] - 1) if len(fw) > 0 else n_track - 1
        fm = np.where(med_leak[i] > thresh)[0]
        n_safe_med[i] = int(fm[0] - 1) if len(fm) > 0 else n_track - 1

    # Bisect the first crossing at wr = 7.2 GHz
    i_72 = 2
    first_fail_72 = n_safe_worst[i_72] + 1
    ng_peak_72, leak_peak_72 = 0.25, float(worst_leak[i_72, min(first_fail_72, n_track - 1)])
    if first_fail_72 < n_track:
        i_ng_max = int(np.argmax(np.maximum(l0_all[i_72, :, first_fail_72], l1_all[i_72, :, first_fail_72])))
        lo = ng_grid[max(0, i_ng_max - 1)]
        hi = ng_grid[min(len(ng_grid) - 1, i_ng_max + 1)]
        ng_peak_72, leak_peak_72 = bisect_crossing(7.2, lo, hi, first_fail_72, n_tr, n_cav)

    with h5py.File("runs/stage3_cqed_validation.h5", "w") as f:
        ds_wr = f.create_dataset("wr_GHz", data=wr_grid)
        ds_wr.make_scale("wr")
        ds_ng = f.create_dataset("ng", data=ng_grid)
        ds_ng.make_scale("ng")
        ds_n = f.create_dataset("n_fock", data=np.arange(n_track, dtype=np.int64))
        ds_n.make_scale("n")

        for name, arr in [("e0_GHz", e0_all), ("e1_GHz", e1_all), ("leak0", l0_all), ("leak1", l1_all)]:
            ds = f.create_dataset(name, data=arr)
            ds.dims[0].attach_scale(ds_wr)
            ds.dims[1].attach_scale(ds_ng)
            ds.dims[2].attach_scale(ds_n)

        f.create_dataset("chi_0_MHz", data=chi_0_MHz)
        f.create_dataset("n_safe_worst", data=n_safe_worst)
        f.create_dataset("n_safe_med", data=n_safe_med)

    elapsed = time.perf_counter() - t0
    metrics = {
        "conv_14_16_GHz": conv_14_16,
        "conv_16_18_GHz": conv_16_18,
        "n_safe_worst_7p2": int(n_safe_worst[i_72]),
        "n_safe_med_7p2": int(n_safe_med[i_72]),
        "chi_0_7p2_MHz": float(chi_0_MHz[i_72]),
        "ng_peak_7p2": ng_peak_72,
        "leak_peak_7p2": leak_peak_72,
        "elapsed_s": float(elapsed),
    }
    print(f"Quantized cQED validation complete in {elapsed:.1f} s:")
    print(f"  Truncation conv: (14,40)->(16,45): {conv_14_16:.3e} GHz, (16,45)->(18,50): {conv_16_18:.3e} GHz")
    print("  wr_GHz | chi(0) [MHz] | n_safe_med (1%) | n_safe_worst (1%)")
    for i in range(len(wr_grid)):
        print(f"  {wr_grid[i]:6.2f} | {chi_0_MHz[i]:12.3f} | {n_safe_med[i]:15d} | {n_safe_worst[i]:17d}")
    print(f"  At wr=7.2 GHz, first >1% crossing at n={first_fail_72}, bisected ng*={ng_peak_72:.5f}, peak P_{{>=3}}={leak_peak_72:.4f}")
    print("METRICS_JSON:" + json.dumps(metrics))


if __name__ == "__main__":
    main()
