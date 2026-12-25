"""High-throughput BLAS-batched Floquet propagator and branch-tracking helpers.

Provides the exact same mathematical 4th-order Yoshida propagator and
maximum-overlap branch tracking as `transmon_physics.py`, reorganized into
single-call BLAS dgemm batches and vectorized eigendecomposition for dense
multi-dimensional (omega_r, n_g, n_bar) scans.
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

import math
from typing import Tuple

import numpy as np
from scipy.linalg import eigh, schur
from scipy.optimize import linear_sum_assignment

from transmon_physics import TWO_PI, _YOSHIDA_D


def _real_left_matmul(mat_real: np.ndarray, arr_complex_2d: np.ndarray) -> np.ndarray:
    """Compute mat_real @ arr_complex_2d via two real BLAS dgemm calls."""
    re = mat_real @ np.ascontiguousarray(arr_complex_2d.real)
    im = mat_real @ np.ascontiguousarray(arr_complex_2d.imag)
    return re + 1j * im


def floquet_propagator_fast(
    evals_ghz: np.ndarray,
    n_op_eig: np.ndarray,
    omega_r_ghz: float,
    drive_amps_ghz: np.ndarray,
    n_steps: int = 64,
    sample_stride: int = 4,
) -> Tuple[np.ndarray, np.ndarray]:
    """4th-order Yoshida Floquet propagator using single-call BLAS dgemm batches.

    Returns
    -------
    U_T : (B, N, N) complex128
    U_samples : (S, B, N, N) complex128 (or empty if sample_stride == 0)
    """
    amps = np.asarray(drive_amps_ghz, dtype=np.float64)
    n_batch = amps.shape[0]
    n_dim = evals_ghz.shape[0]
    e0 = float(evals_ghz[0])
    e_rel = evals_ghz - e0

    lam_n, v_mat = eigh(n_op_eig)
    v_mat = np.ascontiguousarray(v_mat)
    v_t = np.ascontiguousarray(v_mat.T)

    period_ns = 1.0 / omega_r_ghz
    dt = period_ns / n_steps

    sub_dts = [d * dt for d in _YOSHIDA_D]
    sub_h0_halves = [np.exp(-1j * TWO_PI * e_rel * (0.5 * sdt))[:, None, None] for sdt in sub_dts]
    sub_mids = [
        0.5 * _YOSHIDA_D[0] * dt,
        (_YOSHIDA_D[0] + 0.5 * _YOSHIDA_D[1]) * dt,
        (_YOSHIDA_D[0] + _YOSHIDA_D[1] + 0.5 * _YOSHIDA_D[2]) * dt,
    ]
    # Precompute lam_n[:, None] * amps[None, :] once: shape (N, B)
    lam_amp = lam_n[:, None] * amps[None, :]

    # Store U in shape (N, B, N) so reshape(N, B*N) is contiguous for left matmul
    u_curr = np.zeros((n_dim, n_batch, n_dim), dtype=np.complex128)
    idx = np.arange(n_dim)
    u_curr[idx, :, idx] = 1.0

    n_samples = (n_steps // sample_stride) if (sample_stride and sample_stride > 0) else 0
    if n_samples > 0:
        u_samples = np.empty((n_samples, n_batch, n_dim, n_dim), dtype=np.complex128)
    else:
        u_samples = np.empty((0, n_batch, n_dim, n_dim), dtype=np.complex128)

    s_idx = 0
    for step in range(n_steps):
        if n_samples > 0 and (step % sample_stride == 0):
            u_samples[s_idx] = np.transpose(u_curr, (1, 0, 2))
            s_idx += 1
        t0 = step * dt
        for k in range(3):
            sdt = sub_dts[k]
            t_mid = t0 + sub_mids[k]
            cos_val = math.cos(TWO_PI * omega_r_ghz * t_mid)
            ph0 = sub_h0_halves[k]

            u_curr *= ph0
            u_n = _real_left_matmul(v_t, u_curr.reshape(n_dim, n_batch * n_dim)).reshape(n_dim, n_batch, n_dim)
            phase_n = np.exp(-1j * (TWO_PI * sdt * cos_val) * lam_amp)  # (N, B)
            u_n *= phase_n[:, :, None]
            u_curr = _real_left_matmul(v_mat, u_n.reshape(n_dim, n_batch * n_dim)).reshape(n_dim, n_batch, n_dim)
            u_curr *= ph0

    u_t_out = np.transpose(u_curr, (1, 0, 2)) * np.exp(-1j * TWO_PI * e0 * period_ns)
    if n_samples > 0:
        t_samp = (np.arange(n_samples) * sample_stride) * dt
        u_samples *= np.exp(-1j * TWO_PI * e0 * t_samp)[:, None, None, None]
    return u_t_out, u_samples


def diagonalize_and_track_fast(
    u_t_batch: np.ndarray,
    u_samples_batch: np.ndarray,
    omega_r_ghz: float,
    n_track: int = 14,
    n_eval_branches: int = 2,
) -> dict[str, np.ndarray]:
    """Vectorized Floquet diagonalization and max-overlap branch tracking.

    Computes period-averaged bare-state populations only for the lowest
    `n_eval_branches` tracked branches (default j=0, 1) to stay fast, while
    returning quasienergies for `n_track` branches so avoided-crossing gaps can
    be extracted against all nearby levels.
    """
    n_batch, n_dim, _ = u_t_batch.shape
    eigvals, eigvecs = np.linalg.eig(u_t_batch)  # batched (B, N), (B, N, N)

    # Check eigenvector orthonormality per batch item; repair rare degeneracies via Schur
    gram = np.matmul(np.conj(np.swapaxes(eigvecs, -1, -2)), eigvecs)
    eye = np.eye(n_dim, dtype=np.complex128)[None, :, :]
    gram_err = np.max(np.abs(gram - eye), axis=(1, 2))
    bad_idx = np.where(gram_err > 1e-9)[0]
    for b in bad_idx:
        t_mat, z_mat = schur(u_t_batch[b], output="complex")
        eigvals[b] = np.diag(t_mat)
        eigvecs[b] = z_mat

    eps = -np.angle(eigvals) * (omega_r_ghz / TWO_PI)
    eps = ((eps + 0.5 * omega_r_ghz) % omega_r_ghz) - 0.5 * omega_r_ghz

    # Branch tracking from b=0 using global Hungarian max-overlap assignment
    perm = np.empty((n_batch, n_dim), dtype=np.int64)
    step_ov = np.ones((n_batch, n_eval_branches), dtype=np.float64)

    ov0 = np.abs(eigvecs[0]) ** 2
    r0, c0 = linear_sum_assignment(-ov0)
    perm[0, r0] = c0
    step_ov[0] = ov0[r0[:n_eval_branches], c0[:n_eval_branches]]
    prev = eigvecs[0][:, perm[0]]

    for b in range(1, n_batch):
        curr = eigvecs[b]
        ov = np.abs(prev.conj().T @ curr) ** 2
        r, c = linear_sum_assignment(-ov)
        perm[b, r] = c
        step_ov[b] = ov[r[:n_eval_branches], c[:n_eval_branches]]
        prev = curr[:, perm[b]]

    b_idx = np.arange(n_batch)[:, None]
    tracked_quasi = eps[b_idx, perm[:, :n_track]]
    # Extract tracked modes for j = 0 .. n_eval_branches - 1: shape (B, N, n_eval_branches)
    tracked_modes_eval = np.empty((n_batch, n_dim, n_eval_branches), dtype=np.complex128)
    for b in range(n_batch):
        tracked_modes_eval[b] = eigvecs[b][:, perm[b, :n_eval_branches]]

    p_strob = np.transpose(np.abs(tracked_modes_eval) ** 2, (0, 2, 1))
    m_vals = np.arange(n_dim, dtype=np.float64)
    nt_strob = np.einsum("bjm,m->bj", p_strob, m_vals)

    out: dict[str, np.ndarray] = {
        "quasi_ghz": tracked_quasi,
        "step_overlaps": step_ov,
        "p_strob": p_strob,
        "nt_strob": nt_strob,
    }

    if u_samples_batch.shape[0] > 0:
        n_samp = u_samples_batch.shape[0]
        p_avg = np.zeros((n_batch, n_eval_branches, n_dim), dtype=np.float64)
        for s in range(n_samp):
            # u_samples_batch[s]: (B, N, N), tracked_modes_eval: (B, N, n_eval)
            phi_s = np.matmul(u_samples_batch[s], tracked_modes_eval)  # (B, N, n_eval)
            p_avg += np.transpose(np.abs(phi_s) ** 2, (0, 2, 1))
        p_avg /= float(n_samp)
        nt_avg = np.einsum("bjm,m->bj", p_avg, m_vals)
        out["p_avg"] = p_avg
        out["nt_avg"] = nt_avg

    return out
