"""Fast exploratory landscape probe: scan (f_d, ng, n_bar) and inspect Floquet quasienergies."""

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

import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from scipy.optimize import linear_sum_assignment

from floquet_core import G01_GHZ, BareModel, build_transmon_bare_model


def floquet_sweep_batched(
    model: BareModel,
    f_d_ghz: float,
    n_bar_grid: np.ndarray,
    n_steps: int = 96,
    n_avg_samples: int = 16,
) -> dict[str, np.ndarray]:
    """Vectorized Floquet propagator & branch tracking over all n_bar values at once."""
    B = len(n_bar_grid)
    N = len(model.evals_ghz)
    T = 1.0 / f_d_ghz
    dt = T / n_steps

    e_rel = model.evals_ghz - model.evals_ghz[0]
    half_free = np.exp(-1j * np.pi * e_rel * dt)  # (N,)
    V = model.op_evecs                             # (N, N)
    Vt = V.T.conj()
    lam = model.op_evals                           # (N,)

    eps_t = 2.0 * model.g_drive_ghz * np.sqrt(np.maximum(n_bar_grid, 0.0))  # (B,)
    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    cos_t = np.cos(2.0 * np.pi * f_d_ghz * t_mid)  # (n_steps,)

    stride = max(1, n_steps // n_avg_samples)
    U = np.broadcast_to(np.eye(N, dtype=np.complex128), (B, N, N)).copy()
    snaps = []

    for m in range(n_steps):
        if m % stride == 0:
            snaps.append(U.copy())
        tmp = half_free[None, :, None] * U
        tmp = Vt @ tmp
        # phase shape: (B, N)
        d_phase = np.exp(-2j * np.pi * (eps_t[:, None] * cos_t[m]) * lam[None, :] * dt)
        tmp = d_phase[:, :, None] * tmp
        tmp = V @ tmp
        U = half_free[None, :, None] * tmp

    # Batched eigendecomposition via numpy.linalg.eig
    w, vecs = np.linalg.eig(U)  # w: (B, N), vecs: (B, N, N)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs = vecs / norms
    quasi_raw = -np.angle(w) * f_d_ghz / (2.0 * np.pi)

    # Period-averaged bare populations: avg_pops[b, k, alpha]
    avg_pops = np.zeros((B, N, N), dtype=np.float64)
    for U_s in snaps:
        psi_s = U_s @ vecs
        avg_pops += np.abs(psi_s) ** 2
    avg_pops /= len(snaps)

    # Track branches via max-overlap Hungarian assignment
    ks = np.arange(N, dtype=np.float64)
    quasi_tr = np.zeros((B, N), dtype=np.float64)
    nt_tr = np.zeros((B, N), dtype=np.float64)
    p_high_tr = np.zeros((B, N), dtype=np.float64)
    min_ov_tr = np.ones((B, N), dtype=np.float64)

    prev = np.eye(N, dtype=np.complex128)
    for b in range(B):
        if n_bar_grid[b] == 0.0:
            q_ord = ((e_rel + 0.5 * f_d_ghz) % f_d_ghz) - 0.5 * f_d_ghz
            vecs_ord = np.eye(N, dtype=np.complex128)
            pops_ord = np.eye(N, dtype=np.float64)
            step_ov = np.ones(N)
        else:
            ov = np.abs(prev.T.conj() @ vecs[b]) ** 2
            r, c = linear_sum_assignment(-ov)
            perm = np.zeros(N, dtype=int)
            perm[r] = c
            vecs_ord = vecs[b][:, perm]
            q_ord = quasi_raw[b][perm]
            pops_ord = avg_pops[b][:, perm]
            step_ov = ov[r, c]
        quasi_tr[b] = q_ord
        nt_tr[b] = ks @ pops_ord
        p_high_tr[b] = np.sum(pops_ord[5:], axis=0)
        min_ov_tr[b] = step_ov
        prev = vecs_ord

    return {
        "quasi_ghz": quasi_tr,
        "N_t": nt_tr,
        "P_high": p_high_tr,
        "step_ov": min_ov_tr,
    }


def first_jump(n_bar: np.ndarray, nt: np.ndarray, ph: np.ndarray, idx: int) -> float:
    m = (nt >= idx + 1.5) | (ph >= 0.25)
    w = np.where(m)[0]
    return float(n_bar[w[0]]) if len(w) else float("nan")


def main() -> None:
    t0 = time.time()
    n_bar = np.linspace(0.0, 150.0, 301)  # delta_n = 0.5
    ng_list = np.linspace(0.0, 0.5, 11)
    fd_list = [6.0, 6.2, 6.5, 6.8, 7.0, 7.2, 7.5, 7.8, 8.0, 8.5]

    bare0 = build_transmon_bare_model(n_levels=24, n_cut=45, ng=0.0)
    models = [build_transmon_bare_model(n_levels=22, n_cut=45, ng=float(ng)) for ng in ng_list]

    print(f"omega_01 = {bare0.omega_01_ghz:.4f} GHz, alpha = {bare0.alpha_ghz*1e3:.1f} MHz")
    print(f"{'f_d':>5} {'Delta':>6} {'ncrit':>6} | {'n0_min':>6} {'n0_med':>6} {'n0_ng0':>6} | {'n1_min':>6} {'n1_med':>6} {'n1_ng0':>6} | {'min_all':>7}")
    for fd in fd_list:
        delta = fd - bare0.omega_01_ghz
        ncrit = delta**2 / (4 * G01_GHZ**2)
        n0s, n1s = [], []
        for mod in models:
            res = floquet_sweep_batched(mod, fd, n_bar, n_steps=96, n_avg_samples=16)
            n0s.append(first_jump(n_bar, res["N_t"][:, 0], res["P_high"][:, 0], 0))
            n1s.append(first_jump(n_bar, res["N_t"][:, 1], res["P_high"][:, 1], 1))
        n0_arr = np.array(n0s)
        n1_arr = np.array(n1s)
        n0_min = np.nanmin(n0_arr) if not np.all(np.isnan(n0_arr)) else np.nan
        n0_med = np.nanmedian(n0_arr) if not np.all(np.isnan(n0_arr)) else np.nan
        n1_min = np.nanmin(n1_arr) if not np.all(np.isnan(n1_arr)) else np.nan
        n1_med = np.nanmedian(n1_arr) if not np.all(np.isnan(n1_arr)) else np.nan
        min_all = np.nanmin([n0_min, n1_min]) if not (np.isnan(n0_min) and np.isnan(n1_min)) else np.nan
        print(f"{fd:5.2f} {delta:6.3f} {ncrit:6.1f} | {n0_min:6.1f} {n0_med:6.1f} {n0_arr[0]:6.1f} | {n1_min:6.1f} {n1_med:6.1f} {n1_arr[0]:6.1f} | {min_all:7.1f}")
    print(f"Elapsed: {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
