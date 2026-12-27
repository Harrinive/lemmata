"""Canonical transmon-resonator physics helpers, branch tracking, and HDF5 writers.

Follows conventions.yaml strictly:
- hbar = 1, frequency_unit = GHz, energy_unit = GHz, time_unit = ns
- hamiltonian_factor = 2*pi*f, fourier_sign = exp(-i*omega*t)
- chi_convention = scqubits_relative_to_ground_zero (lamb_booked_separately = True)
- bare_to_dressed_rule = max_overlap_branch_tracking
"""
from __future__ import annotations

import os

for _blas_var in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_blas_var] = "1"

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import h5py
import numpy as np
from scipy.linalg import eigh, eigh_tridiagonal
from scipy.optimize import brentq, minimize_scalar
from scipy.special import gammainc

# ASSERT_CONVENTION(hbar == "1")
# ASSERT_CONVENTION(frequency_unit == "GHz")
# ASSERT_CONVENTION(energy_unit == "GHz")
# ASSERT_CONVENTION(time_unit == "ns")
# ASSERT_CONVENTION(fourier_sign == "exp(-i*omega*t)")
# ASSERT_CONVENTION(hamiltonian_factor == "2*pi*f")
# ASSERT_CONVENTION(chi_convention == "scqubits_relative_to_ground_zero")
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == "max_overlap_branch_tracking")

TWO_PI: float = float(2.0 * np.pi)
EJ_DEFAULT_GHZ: float = 14.0
EC_DEFAULT_GHZ: float = 0.28
G_DEFAULT_GHZ: float = 0.10


def get_max_workers() -> int:
    """Return assigned CPU core count from OS affinity mask."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except AttributeError:
        return 1


@dataclass(frozen=True)
class BareTransmonResult:
    """Exact bare transmon spectrum and charge operator in the eigenbasis."""

    ng: float
    evals_ghz: np.ndarray          # shape (n_levels,), float64, in GHz (E_k / h)
    evecs_charge: np.ndarray       # shape (2*n_charge+1, n_levels), float64
    n_op_eig: np.ndarray           # <j| (n_hat - n_g) |k>, shape (n_levels, n_levels), float64
    n_raw_eig: np.ndarray          # <j| n_hat |k>, shape (n_levels, n_levels), float64


def solve_bare_transmon(
    ng: float,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_levels: int = 16,
) -> BareTransmonResult:
    """Solve H_t(n_g)/h = 4*E_C*(n - n_g)^2 - E_J*cos(phi) in Cooper-pair charge basis."""
    charges = np.arange(-n_charge, n_charge + 1, dtype=np.float64)
    shifted = charges - float(ng)
    diag = 4.0 * float(ec_ghz) * (shifted * shifted)
    offdiag = np.full(2 * n_charge, -0.5 * float(ej_ghz), dtype=np.float64)

    evals, evecs = eigh_tridiagonal(
        diag,
        offdiag,
        select="i",
        select_range=(0, n_levels - 1),
    )
    evals = np.asarray(evals, dtype=np.float64)
    evecs = np.asarray(evecs, dtype=np.float64)

    # Deterministic gauge: make the largest-amplitude charge component positive
    max_idx = np.argmax(np.abs(evecs), axis=0)
    signs = np.sign(evecs[max_idx, np.arange(n_levels)])
    signs[signs == 0.0] = 1.0
    evecs = evecs * signs[None, :]

    # Matrix elements <j| (n - n_g) |k> and <j| n |k>
    n_shifted_eig = evecs.T @ (shifted[:, None] * evecs)
    n_shifted_eig = 0.5 * (n_shifted_eig + n_shifted_eig.T)
    n_raw_eig = n_shifted_eig + float(ng) * np.eye(n_levels, dtype=np.float64)

    return BareTransmonResult(
        ng=float(ng),
        evals_ghz=evals,
        evecs_charge=evecs,
        n_op_eig=np.asarray(n_shifted_eig, dtype=np.float64),
        n_raw_eig=np.asarray(n_raw_eig, dtype=np.float64),
    )


def resolve_charge_coupling_ghz(
    g_param_ghz: float = G_DEFAULT_GHZ,
    coupling_mode: str = "charge_operator",
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
) -> tuple[float, float, float]:
    """Distinguish charge-operator coefficient g_n/2pi from 0-1 transition coupling g_01/2pi.

    Returns (g_n_ghz, g_01_ghz, abs_n01_ng0).
    - coupling_mode == 'charge_operator': g_n/2pi = g_param_ghz, g_01 = g_n * |<1|n|0>|_{ng=0}.
    - coupling_mode == 'transition_01':   g_01/2pi = g_param_ghz, g_n = g_01 / |<1|n|0>|_{ng=0}.
    """
    bare0 = solve_bare_transmon(0.0, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=4)
    abs_n01 = float(np.abs(bare0.n_op_eig[0, 1]))
    if coupling_mode == "charge_operator":
        g_n_ghz = float(g_param_ghz)
        g_01_ghz = g_n_ghz * abs_n01
    elif coupling_mode == "transition_01":
        g_01_ghz = float(g_param_ghz)
        g_n_ghz = g_01_ghz / abs_n01
    else:
        raise ValueError(f"Unknown coupling_mode: {coupling_mode}")
    return g_n_ghz, g_01_ghz, abs_n01


def perturbative_chi_ghz(
    fr_ghz: float,
    bare: BareTransmonResult,
    g_n_ghz: float,
    include_counter_rotating: bool = True,
) -> tuple[float, float, np.ndarray]:
    """Second-order multi-level resonator shifts (GHz) following scqubits convention.

    Returns (chi1_ghz, lamb0_ghz, state_shifts_ghz) where:
    - state_shifts_ghz[j] = f_r^{(j)} - f_r
    - lamb0_ghz = state_shifts_ghz[0] (booked separately)
    - chi1_ghz = state_shifts_ghz[1] - state_shifts_ghz[0] (relative to ground |0>)
    """
    n_lev = bare.evals_ghz.shape[0]
    shifts = np.zeros(n_lev, dtype=np.float64)
    g2 = float(g_n_ghz) ** 2
    for j in range(n_lev):
        acc = 0.0
        for k in range(n_lev):
            if k == j:
                continue
            f_jk = float(bare.evals_ghz[k] - bare.evals_ghz[j])
            w2 = float(bare.n_op_eig[j, k]) ** 2
            if include_counter_rotating:
                acc += w2 * (1.0 / (fr_ghz - f_jk) - 1.0 / (fr_ghz + f_jk))
            else:
                # RWA: upward transitions (k > j) absorb photon, downward (k < j) emit photon
                if k > j:
                    acc += w2 / (fr_ghz - f_jk)
                else:
                    acc -= w2 / (fr_ghz + f_jk)  # note f_jk < 0 => -f_jk = |f_jk|, so 1/(fr - |f_jk|)
        shifts[j] = g2 * acc
    lamb0 = float(shifts[0])
    chi1 = float(shifts[1] - shifts[0])
    return chi1, lamb0, shifts


def floquet_sweep_nbar_at_ng(
    ng: float,
    fr_ghz: float,
    nbar_grid: np.ndarray,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_levels: int = 16,
    n_steps_period: int = 128,
) -> dict[str, np.ndarray]:
    """Batched 4th-order Commutator-Free Magnus Floquet solver using half-period symmetry.

    Integrates i dU/dtheta = [D0/fr + (2*g_n*sqrt(nbar)/fr)*cos(theta)*V] U over theta in [0, pi],
    then uses exact time-reversal symmetry U(2*pi, 0) = U_half.T @ U_half.
    Tracks branches from nbar = 0 via max_overlap_branch_tracking.
    """
    nbar_arr = np.asarray(nbar_grid, dtype=np.float64)
    if nbar_arr[0] != 0.0:
        raise ValueError("nbar_grid[0] must be 0.0 to anchor bare-to-dressed branch tracking.")
    b_size = nbar_arr.shape[0]

    bare = solve_bare_transmon(ng, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=n_levels)
    e_rel = bare.evals_ghz - bare.evals_ghz[0]
    d_mat = np.diag(e_rel / float(fr_ghz))
    v_mat = bare.n_op_eig / float(fr_ghz)
    amp_vec = 2.0 * float(g_n_ghz) * np.sqrt(nbar_arr)  # shape (B,)

    n_half = max(16, int(n_steps_period) // 2)
    h_step = np.pi / float(n_half)
    s3 = np.sqrt(3.0) / 6.0
    c1 = 0.5 - s3
    c2 = 0.5 + s3
    a1 = 0.25 - s3
    a2 = 0.25 + s3

    u_half = np.broadcast_to(np.eye(n_levels, dtype=np.complex128), (b_size, n_levels, n_levels)).copy()
    # Accumulate period-averaged state projectors M_avg[b] = (1/pi) int_0^pi U(theta)^H diag_k U(theta)
    # Even faster: store sampled U(theta_mid) at n_sample points along [0, pi] to compute exact
    # period-averaged bare transmon populations for every Floquet mode!
    sample_stride = max(1, n_half // 32)
    u_samples: list[np.ndarray] = []

    for step_idx in range(n_half):
        th0 = step_idx * h_step
        cos1 = np.cos(th0 + c1 * h_step)
        cos2 = np.cos(th0 + c2 * h_step)

        w_first = a1 * cos1 + a2 * cos2
        w_second = a2 * cos1 + a1 * cos2

        # First exponential: exp(-i * h_step * ((a1+a2)*D + w_first * amp * V))
        # Note a1 + a2 = 0.5
        m1 = 0.5 * d_mat[None, :, :] + (w_first * amp_vec)[:, None, None] * v_mat[None, :, :]
        w1, q1 = np.linalg.eigh(m1)
        exp1 = (q1 * np.exp(-1j * h_step * w1)[:, None, :]) @ np.swapaxes(q1, -1, -2)

        m2 = 0.5 * d_mat[None, :, :] + (w_second * amp_vec)[:, None, None] * v_mat[None, :, :]
        w2, q2 = np.linalg.eigh(m2)
        exp2 = (q2 * np.exp(-1j * h_step * w2)[:, None, :]) @ np.swapaxes(q2, -1, -2)

        if step_idx % sample_stride == 0:
            u_mid = exp2 @ u_half
            u_samples.append(u_mid)

        u_half = exp1 @ (exp2 @ u_half)

    # Full-period propagator: U_full = U_half.T @ U_half (complex symmetric unitary!)
    u_full = np.swapaxes(u_half, -1, -2) @ u_half
    c_real = np.real(u_full)
    s_real = -np.imag(u_full)

    # Simultaneous real-symmetric diagonalization of commuting C = cos(Lambda), S = sin(Lambda)
    # Use random-angle Hermitian combination cos(phi0)*C + sin(phi0)*S + tiny tie-break at nbar=0
    phi0 = 0.731928471
    combo = np.cos(phi0) * c_real + np.sin(phi0) * s_real
    _, modes_t0 = np.linalg.eigh(combo)  # shape (B, N, N), real orthonormal!

    # Refine any nearly degenerate subspaces where C and S might mix if cos(lambda - phi0) ties
    # Compute exact phases from diagonal expectations of C - i*S
    # First check residual ||U*v - lambda*v||; if > 1e-10 for any batch entry, fallback to eig/QR
    c_proj = np.einsum("bji,bjk,bki->bi", modes_t0, c_real, modes_t0)
    s_proj = np.einsum("bji,bjk,bki->bi", modes_t0, s_real, modes_t0)
    eigvals = c_proj - 1j * s_proj
    resid = np.linalg.norm(
        u_full @ modes_t0 - modes_t0 * eigvals[:, None, :],
        axis=(1, 2),
    )
    bad_batches = np.where(resid > 1e-9)[0]
    for b_idx in bad_batches:
        if b_idx == 0:
            modes_t0[0] = np.eye(n_levels, dtype=np.float64)
        else:
            # Project second operator in any near-degenerate pair of combo
            _, q_c = np.linalg.eigh(c_real[b_idx])
            s_in_c = q_c.T @ s_real[b_idx] @ q_c
            # Block-diagonalize 2x2 / small blocks where C eigenvalues match within 1e-6
            c_vals = np.diag(q_c.T @ c_real[b_idx] @ q_c)
            q_fix = q_c.copy()
            used = np.zeros(n_levels, dtype=bool)
            for idx_a in range(n_levels):
                if used[idx_a]:
                    continue
                cluster = np.where(np.abs(c_vals - c_vals[idx_a]) < 1e-5)[0]
                used[cluster] = True
                if cluster.size > 1:
                    sub_s = s_in_c[np.ix_(cluster, cluster)]
                    _, sub_q = np.linalg.eigh(0.5 * (sub_s + sub_s.T))
                    q_fix[:, cluster] = q_c[:, cluster] @ sub_q
            modes_t0[b_idx] = q_fix

    # Force exact bare identity ordering at nbar = 0
    modes_t0[0] = np.eye(n_levels, dtype=np.float64)

    c_proj = np.einsum("bji,bjk,bki->bi", modes_t0, c_real, modes_t0)
    s_proj = np.einsum("bji,bjk,bki->bi", modes_t0, s_real, modes_t0)
    phases = np.arctan2(s_proj, c_proj)  # in (-pi, pi], since U = exp(-i * 2*pi * eps / fr)
    quasi_mod_ghz = (phases / TWO_PI) * float(fr_ghz)  # in (-fr/2, fr/2]

    # Period-averaged bare populations: avg over u_samples of |U(theta) @ modes_t0|^2
    # u_samples has length M, each (B, N, N); modes_t0 is (B, N, alpha)
    avg_bare_pops = np.zeros((b_size, n_levels, n_levels), dtype=np.float64)  # (B, bare_k, mode_alpha)
    for u_s in u_samples:
        psi_s = u_s @ modes_t0  # (B, bare_k, mode_alpha)
        avg_bare_pops += np.abs(psi_s) ** 2
    avg_bare_pops /= float(len(u_samples))

    # Step-by-step adiabatic branch tracking along nbar (max_overlap_branch_tracking)
    # perm[b, j] = mode index alpha at step b assigned to branch j
    perm = np.zeros((b_size, n_levels), dtype=np.int64)
    perm[0] = np.arange(n_levels, dtype=np.int64)
    step_overlaps = np.ones((b_size, n_levels), dtype=np.float64)

    for b_idx in range(1, b_size):
        prev_vecs = modes_t0[b_idx - 1][:, perm[b_idx - 1]]  # columns are tracked branches j
        curr_vecs = modes_t0[b_idx]                          # columns are raw modes alpha
        ov2 = (prev_vecs.T @ curr_vecs) ** 2                 # shape (branch_j, mode_alpha)

        # Greedy max-overlap assignment prioritizing computational & low branches 0, 1, 2, ...
        assigned_modes = np.zeros(n_levels, dtype=bool)
        for j in range(n_levels):
            scores = ov2[j].copy()
            scores[assigned_modes] = -1.0
            best_alpha = int(np.argmax(scores))
            perm[b_idx, j] = best_alpha
            assigned_modes[best_alpha] = True
            step_overlaps[b_idx, j] = float(ov2[j, best_alpha])

    # Reorder quasienergies and period-averaged bare populations by tracked branch j
    tracked_quasi_mod = np.take_along_axis(quasi_mod_ghz, perm, axis=1)  # (B, branch_j)
    # Unwrap quasienergies continuously from bare energies at nbar = 0
    tracked_quasi_unwrapped = np.zeros_like(tracked_quasi_mod)
    tracked_quasi_unwrapped[0] = e_rel
    for b_idx in range(1, b_size):
        diff = tracked_quasi_mod[b_idx] - tracked_quasi_mod[b_idx - 1]
        diff_wrapped = diff - float(fr_ghz) * np.round(diff / float(fr_ghz))
        tracked_quasi_unwrapped[b_idx] = tracked_quasi_unwrapped[b_idx - 1] + diff_wrapped

    # tracked_pops[b, j, k] = period-averaged population of bare state k in tracked branch j
    tracked_pops = np.zeros((b_size, n_levels, n_levels), dtype=np.float64)
    for b_idx in range(b_size):
        # avg_bare_pops[b_idx] has shape (bare_k, mode_alpha)
        tracked_pops[b_idx] = avg_bare_pops[b_idx][:, perm[b_idx]].T

    # Minimum modulo-fr quasienergy gap between branch j in {0, 1} and ALL other branches beta != j
    min_mod_gap_ghz = np.zeros((b_size, 2), dtype=np.float64)
    nearest_partner = np.zeros((b_size, 2), dtype=np.int64)
    for j in (0, 1):
        diffs = np.abs(tracked_quasi_mod - tracked_quasi_mod[:, [j]])
        diffs_mod = np.minimum(diffs, float(fr_ghz) - diffs)
        diffs_mod[:, j] = np.inf
        partner = np.argmin(diffs_mod, axis=1)
        min_mod_gap_ghz[:, j] = diffs_mod[np.arange(b_size), partner]
        nearest_partner[:, j] = partner

    k_idx = np.arange(n_levels, dtype=np.float64)
    mean_nt = tracked_pops @ k_idx  # (B, branch_j)

    return {
        "bare_evals_ghz": bare.evals_ghz,
        "quasi_mod_ghz": tracked_quasi_mod,
        "quasi_unwrapped_ghz": tracked_quasi_unwrapped,
        "bare_pops": tracked_pops,
        "mean_nt": mean_nt,
        "step_overlaps": step_overlaps,
        "min_mod_gap_ghz": min_mod_gap_ghz,
        "nearest_partner": nearest_partner,
    }


def build_quantized_hamiltonian_ghz(
    ng: float,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 100,
) -> tuple[np.ndarray, BareTransmonResult]:
    """Construct exact quantized transmon-resonator Hamiltonian H(n_g)/h in GHz.

    Basis ordering: index = k * n_phot + n, where k in [0, n_t-1] is bare transmon eigenstate
    at n_g and n in [0, n_phot-1] is resonator Fock photon number.
    H/h = E_t(n_g)/h x I_r + I_t x (f_r * a^dag a) + (g_n/2pi) * (n_hat - n_g) x (a + a^dag).
    """
    bare = solve_bare_transmon(ng, ej_ghz=ej_ghz, ec_ghz=ec_ghz, n_charge=n_charge, n_levels=n_t)
    dim = n_t * n_phot
    h_mat = np.zeros((dim, dim), dtype=np.float64)

    phot_ns = np.arange(n_phot, dtype=np.float64)
    diag_blocks = bare.evals_ghz[:, None] + float(fr_ghz) * phot_ns[None, :]
    np.fill_diagonal(h_mat, diag_blocks.ravel())

    sqrt_n = np.sqrt(np.arange(1, n_phot, dtype=np.float64))
    a_plus_adag = np.zeros((n_phot, n_phot), dtype=np.float64)
    idx = np.arange(n_phot - 1)
    a_plus_adag[idx, idx + 1] = sqrt_n
    a_plus_adag[idx + 1, idx] = sqrt_n

    h_mat += float(g_n_ghz) * np.kron(bare.n_op_eig, a_plus_adag)
    return h_mat, bare


def solve_quantized_ladder_at_ng(
    ng: float,
    fr_ghz: float,
    n_scan: int,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 100,
) -> dict[str, Any]:
    """Diagonalize quantized H(n_g)/h and track computational branches (j, n) for n = 0..n_scan.

    Provides BOTH:
    1. Direct bare-transmon-subspace max-overlap identification (for rank-jump crossing detection
       across n_g at each fixed Fock number n), and
    2. Photon-ladder max-overlap branch tracking |<psi_alpha | a^dag | bar(j, n)>|^2 / (n+1)
       anchored at n = 0 by bare max overlap (conventions.yaml: max_overlap_branch_tracking).
    """
    if n_scan + 2 >= n_phot:
        raise ValueError(f"n_scan={n_scan} too close to Fock cutoff n_phot={n_phot}; leave buffer.")

    h_mat, bare = build_quantized_hamiltonian_ghz(
        ng=ng,
        fr_ghz=fr_ghz,
        g_n_ghz=g_n_ghz,
        ej_ghz=ej_ghz,
        ec_ghz=ec_ghz,
        n_charge=n_charge,
        n_t=n_t,
        n_phot=n_phot,
    )
    evals, evecs = eigh(h_mat)  # evals ascending, shape (dim,), evecs (dim, dim)

    # Reshape eigenvectors to (n_t, n_phot, dim_alpha)
    evecs_3d = evecs.reshape(n_t, n_phot, n_t * n_phot)

    # 1. Photon-ladder branch tracking for j = 0, 1, 2 across n = 0..n_scan+1
    n_track = n_scan + 1
    n_branches = min(4, n_t)
    ladder_idx = np.zeros((n_branches, n_track + 1), dtype=np.int64)
    ladder_step_ov = np.ones((n_branches, n_track + 1), dtype=np.float64)

    # Anchor n = 0 by bare max overlap with |j, 0>
    used_n0: set[int] = set()
    for j in range(n_branches):
        ov0 = evecs_3d[j, 0, :] ** 2
        for u in used_n0:
            ov0[u] = -1.0
        best = int(np.argmax(ov0))
        ladder_idx[j, 0] = best
        used_n0.add(best)
        ladder_step_ov[j, 0] = float(evecs_3d[j, 0, best] ** 2)

    sqrt_fock = np.sqrt(np.arange(1, n_phot, dtype=np.float64))  # length n_phot - 1
    for n in range(n_track):
        used_step: set[int] = set()
        for j in range(n_branches):
            prev_vec = evecs_3d[:, :, ladder_idx[j, n]]  # (n_t, n_phot)
            # Apply a^dag: (a^dag psi)[k, m] = sqrt(m) * psi[k, m-1] for m >= 1
            adag_psi = np.zeros((n_t, n_phot), dtype=np.float64)
            adag_psi[:, 1:] = prev_vec[:, :-1] * sqrt_fock[None, :]
            norm2 = float(np.sum(adag_psi * adag_psi))
            adag_flat = adag_psi.ravel()
            ov_next = (adag_flat @ evecs) ** 2 / max(norm2, 1e-30)
            for u in used_step:
                ov_next[u] = -1.0
            best_next = int(np.argmax(ov_next))
            ladder_idx[j, n + 1] = best_next
            used_step.add(best_next)
            ladder_step_ov[j, n + 1] = float(ov_next[best_next])

    # Extract dressed energies E_{j, n}/h and bare-transmon populations P_k^{(j)}(n)
    dressed_energies = np.zeros((2, n_track + 1), dtype=np.float64)
    bare_pops = np.zeros((2, n_track + 1, n_t), dtype=np.float64)
    mean_phot = np.zeros((2, n_track + 1), dtype=np.float64)
    nearest_gap_ghz = np.zeros((2, n_track + 1), dtype=np.float64)
    fock_nums = np.arange(n_phot, dtype=np.float64)

    for j in (0, 1):
        for n in range(n_track + 1):
            alpha = int(ladder_idx[j, n])
            dressed_energies[j, n] = float(evals[alpha])
            vec_2d = evecs_3d[:, :, alpha]  # (n_t, n_phot)
            prob_2d = vec_2d * vec_2d
            bare_pops[j, n, :] = np.sum(prob_2d, axis=1)
            mean_phot[j, n] = float(np.sum(np.sum(prob_2d, axis=0) * fock_nums))
            g_left = float(evals[alpha] - evals[alpha - 1]) if alpha > 0 else np.inf
            g_right = float(evals[alpha + 1] - evals[alpha]) if alpha + 1 < evals.size else np.inf
            nearest_gap_ghz[j, n] = min(g_left, g_right)

    # Resonator transition frequencies f_r^{(j)}(n) = E_{j, n+1} - E_{j, n} at 0-based index n
    fr_dressed = dressed_energies[:, 1:] - dressed_energies[:, :-1]  # shape (2, n_track)
    lamb0_ghz = float(fr_dressed[0, 0] - float(fr_ghz))
    chi1_n_ghz = fr_dressed[1, :] - fr_dressed[0, :]  # scqubits convention: relative to |0>, index n

    # Exact dressed Purcell matrix element at n = 0: |<bar(0,0)| a |bar(1,0)>|^2
    vec_00 = evecs_3d[:, :, ladder_idx[0, 0]]
    vec_10 = evecs_3d[:, :, ladder_idx[1, 0]]
    a_vec_10 = np.zeros((n_t, n_phot), dtype=np.float64)
    a_vec_10[:, :-1] = vec_10[:, 1:] * sqrt_fock[None, :]
    purcell_factor_dressed = float(np.sum(vec_00 * a_vec_10) ** 2)

    return {
        "ng": float(ng),
        "bare_evals_ghz": bare.evals_ghz,
        "evals_all_ghz": evals,
        "ladder_idx": ladder_idx[:2, :],          # energy-sorted ranks of (0, n) and (1, n)!
        "ladder_step_ov": ladder_step_ov[:2, :],
        "dressed_energies_ghz": dressed_energies,
        "fr_dressed_ghz": fr_dressed,
        "lamb0_ghz": lamb0_ghz,
        "chi1_n_ghz": chi1_n_ghz,
        "bare_pops": bare_pops,
        "mean_phot": mean_phot,
        "nearest_gap_ghz": nearest_gap_ghz,
        "purcell_factor_dressed": purcell_factor_dressed,
    }


def bisect_quantized_crossing_in_ng(
    ng_left: float,
    ng_right: float,
    rank_low: int,
    rank_high: int,
    branch_j: int,
    target_n: int,
    fr_ghz: float,
    g_n_ghz: float = G_DEFAULT_GHZ,
    ej_ghz: float = EJ_DEFAULT_GHZ,
    ec_ghz: float = EC_DEFAULT_GHZ,
    n_charge: int = 45,
    n_t: int = 14,
    n_phot: int = 100,
) -> dict[str, float]:
    """Deterministically bisect an exact avoided crossing between energy ranks (rank_low, rank_high).

    Uses subset_by_index=[rank_low, rank_high] partial eigensolver to find the exact n_g* where
    the energy splitting E_{rank_high}(n_g) - E_{rank_low}(n_g) attains its continuous minimum
    (and computational state weight splits 50:50), returning float64 gap, n_g*, partner k, and
    static bare-state populations right at n_g*.
    """
    assert rank_high == rank_low + 1

    def _pair_solve(ng_val: float) -> tuple[np.ndarray, np.ndarray]:
        h_mat, _ = build_quantized_hamiltonian_ghz(
            ng=ng_val,
            fr_ghz=fr_ghz,
            g_n_ghz=g_n_ghz,
            ej_ghz=ej_ghz,
            ec_ghz=ec_ghz,
            n_charge=n_charge,
            n_t=n_t,
            n_phot=n_phot,
        )
        w, v = eigh(h_mat, subset_by_index=[rank_low, rank_high])
        return w, v.reshape(n_t, n_phot, 2)

    def _gap_func(ng_val: float) -> float:
        w, _ = _pair_solve(ng_val)
        return float(w[1] - w[0])

    def _weight_diff(ng_val: float) -> float:
        _, v3 = _pair_solve(ng_val)
        # Bare transmon state branch_j total weight in upper vs lower eigenstate
        p_low = float(np.sum(v3[branch_j, :, 0] ** 2))
        p_high = float(np.sum(v3[branch_j, :, 1] ** 2))
        return p_high - p_low

    fa = _weight_diff(ng_left)
    fb = _weight_diff(ng_right)
    if fa * fb <= 0.0:
        ng_root = float(brentq(_weight_diff, ng_left, ng_right, xtol=1e-13, rtol=1e-13, maxiter=80))
        half_win = min(1e-5, 0.25 * (ng_right - ng_left))
        lo = max(ng_left, ng_root - half_win)
        hi = min(ng_right, ng_root + half_win)
        res = minimize_scalar(_gap_func, bounds=(lo, hi), method="bounded", options={"xatol": 1e-14})
        ng_star = float(res.x) if float(res.fun) <= _gap_func(ng_root) else ng_root
    else:
        res = minimize_scalar(
            _gap_func,
            bounds=(ng_left, ng_right),
            method="bounded",
            options={"xatol": 1e-13},
        )
        ng_star = float(res.x)

    w_star, v3_star = _pair_solve(ng_star)
    gap_ghz = float(w_star[1] - w_star[0])

    # Identify which of the two hybridized states at ng_star has slightly larger branch_j weight
    pops_0 = np.sum(v3_star[:, :, 0] ** 2, axis=1)
    pops_1 = np.sum(v3_star[:, :, 1] ** 2, axis=1)
    chosen_pops = pops_0 if pops_0[branch_j] >= pops_1[branch_j] else pops_1

    # Identify dominant non-computational partner state k
    partner_scores = pops_0 + pops_1
    partner_scores[branch_j] = -1.0
    partner_k = int(np.argmax(partner_scores))

    # Mean photon number of partner component to infer multiphoton order m = target_n - n_partner
    focks = np.arange(n_phot, dtype=np.float64)
    partner_fock_dist = v3_star[partner_k, :, 0] ** 2 + v3_star[partner_k, :, 1] ** 2
    n_partner = float(np.sum(partner_fock_dist * focks) / max(float(np.sum(partner_fock_dist)), 1e-30))
    multiphoton_m = int(np.round(float(target_n) - n_partner))

    return {
        "ng_star": ng_star,
        "gap_ghz": gap_ghz,
        "gap_mhz": gap_ghz * 1e3,
        "branch_j": float(branch_j),
        "fock_n": float(target_n),
        "partner_k": float(partner_k),
        "multiphoton_m": float(multiphoton_m),
        "p_j_at_center": float(chosen_pops[branch_j]),
        "infidelity_at_center": float(1.0 - chosen_pops[branch_j]),
        "p_partner_at_center": float(chosen_pops[partner_k]),
    }


def poisson_tail_above_cutoff(nbar: float | np.ndarray, n_fail: int) -> np.ndarray | float:
    """Exact Poisson upper-tail weight P(n >= n_fail | nbar) = gammainc(n_fail, nbar)."""
    if n_fail <= 0:
        return np.ones_like(nbar, dtype=np.float64) if isinstance(nbar, np.ndarray) else 1.0
    val = gammainc(float(n_fail), np.asarray(nbar, dtype=np.float64))
    return float(val) if np.ndim(nbar) == 0 else np.asarray(val, dtype=np.float64)


def max_nbar_for_poisson_tail(n_fail: int, tail_tol: float = 1e-3) -> float:
    """Invert P(n >= n_fail | nbar) == tail_tol for maximum safe coherent mean photon number."""
    if n_fail <= 0:
        return 0.0
    hi = max(float(n_fail) * 2.0, 10.0)
    while float(poisson_tail_above_cutoff(hi, n_fail)) < tail_tol:
        hi *= 2.0
    return float(
        brentq(
            lambda x: float(poisson_tail_above_cutoff(x, n_fail)) - tail_tol,
            0.0,
            hi,
            xtol=1e-12,
            rtol=1e-12,
        )
    )


def exact_lorentzian_measurement_rate_per_us(
    chi1_ghz: float | np.ndarray,
    kappa_ghz: float | np.ndarray,
    nbar: float | np.ndarray,
) -> np.ndarray | float:
    """Exact dispersive measurement rate Gamma_m = 2 * kappa * chi^2 * nbar / (kappa^2 + chi^2).

    Inputs chi1_ghz = (omega_r^{(1)} - omega_r^{(0)}) / 2pi and kappa_ghz = kappa / 2pi in GHz.
    Returns Gamma_m in us^{-1} (since 1 GHz * 2*pi = 2*pi rad/ns = 2000*pi rad/us).
    """
    chi_rad_ns = TWO_PI * np.asarray(chi1_ghz, dtype=np.float64)
    kap_rad_ns = TWO_PI * np.asarray(kappa_ghz, dtype=np.float64)
    nb = np.asarray(nbar, dtype=np.float64)
    denom = kap_rad_ns * kap_rad_ns + chi_rad_ns * chi_rad_ns
    rate_ns = np.where(denom > 0.0, 2.0 * kap_rad_ns * (chi_rad_ns * chi_rad_ns) * nb / denom, 0.0)
    rate_us = 1e3 * rate_ns
    if np.ndim(chi1_ghz) == 0 and np.ndim(kappa_ghz) == 0 and np.ndim(nbar) == 0:
        return float(rate_us)
    return np.asarray(rate_us, dtype=np.float64)


def save_hdf5_datasets(
    path: str | Path,
    axes: dict[str, tuple[np.ndarray, str]],
    datasets: dict[str, tuple[np.ndarray, Sequence[str], str]],
    attrs: dict[str, Any] | None = None,
) -> None:
    """Write strictly float64 HDF5 file with attached dimension scales and axis_datasets."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(out_path, "w") as h5f:
        if attrs:
            for k, v in attrs.items():
                h5f.attrs[k] = v

        ax_grp = h5f.create_group("axes")
        scale_map: dict[str, h5py.Dataset] = {}
        for ax_name, (ax_vals, ax_units) in axes.items():
            arr64 = np.asarray(ax_vals, dtype=np.float64)
            if not np.all(np.isfinite(arr64)):
                raise ValueError(f"Non-finite values in axis {ax_name}")
            ds_ax = ax_grp.create_dataset(ax_name, data=arr64, dtype=np.float64)
            ds_ax.attrs["units"] = str(ax_units)
            ds_ax.make_scale(ax_name)
            scale_map[ax_name] = ds_ax

        res_grp = h5f.create_group("results")
        for ds_name, (data_vals, ds_axes, ds_units) in datasets.items():
            arr64 = np.asarray(data_vals, dtype=np.float64)
            if not np.all(np.isfinite(arr64)):
                raise ValueError(f"Non-finite values in dataset {ds_name}")
            ds = res_grp.create_dataset(ds_name, data=arr64, dtype=np.float64)
            ds.attrs["units"] = str(ds_units)
            if ds_axes:
                if arr64.ndim != len(ds_axes):
                    raise ValueError(
                        f"Dataset {ds_name} ndim={arr64.ndim} != len(ds_axes)={len(ds_axes)}"
                    )
                axis_paths: list[str] = []
                for dim_idx, ax_name in enumerate(ds_axes):
                    scale_ds = scale_map[ax_name]
                    ds.dims[dim_idx].label = ax_name
                    ds.dims[dim_idx].attach_scale(scale_ds)
                    axis_paths.append(f"/axes/{ax_name}")
                ds.attrs["axis_datasets"] = axis_paths
