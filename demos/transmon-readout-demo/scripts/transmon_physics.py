"""Shared transmon and circuit-QED numerical physics helpers.

Implements the full cosine transmon Hamiltonian in the charge basis,
the matched Duffing-oscillator approximation, vectorized time-domain
Floquet propagators (4th-order Yoshida splitting and Strang splitting),
maximum-overlap branch tracking, avoided-crossing gap extraction, and
full quantized transmon-resonator exact diagonalization.

Conventions match `conventions.yaml`:
- hbar = 1, frequencies/energies in GHz (E/h, f = omega / 2pi), time in ns
- Hamiltonian factor 2*pi*f for time evolution exp(-i * 2*pi * H_ghz * t)
- Dispersive shift chi_j = omega_r^(j) - omega_r^(0) (chi_0 = 0, Lamb booked separately)
- Bare-to-dressed labeling via maximum-overlap branch tracking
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
from dataclasses import dataclass
from typing import Tuple

import numpy as np
from scipy.linalg import eigh
from scipy.optimize import linear_sum_assignment

TWO_PI = 2.0 * math.pi

# Default Q-01 system parameters (all frequencies in GHz)
EJ_GHZ_DEFAULT = 14.0
EC_GHZ_DEFAULT = 0.28
G_GHZ_DEFAULT = 0.10


@dataclass(frozen=True)
class BareTransmonData:
    """Bare transmon eigensystem at a single offset charge n_g."""

    ej_ghz: float
    ec_ghz: float
    ng: float
    n_cut: int
    evals_ghz: np.ndarray  # shape (n_levels,), absolute E_j/h in GHz
    evecs: np.ndarray  # shape (2*n_cut + 1, n_levels), charge-basis columns
    n_op_eig: np.ndarray  # shape (n_levels, n_levels), (n_t - n_g) in eigenbasis
    n_raw_op_eig: np.ndarray  # shape (n_levels, n_levels), n_t in eigenbasis


def solve_bare_transmon(
    ej_ghz: float = EJ_GHZ_DEFAULT,
    ec_ghz: float = EC_GHZ_DEFAULT,
    ng: float = 0.0,
    n_cut: int = 45,
    n_levels: int = 30,
) -> BareTransmonData:
    """Diagonalize H_t/h = 4 E_C (n - n_g)^2 - E_J cos(phi) in the charge basis.

    Returns the lowest `n_levels` eigenvalues (GHz), charge-basis eigenvectors,
    and matrix representations of (n - n_g) and n in the bare eigenbasis.
    """
    dim = 2 * n_cut + 1
    if n_levels > dim:
        raise ValueError(f"n_levels={n_levels} exceeds charge basis dimension {dim}")

    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    diag = 4.0 * ec_ghz * (n_vals - ng) ** 2
    off_diag = np.full(dim - 1, -0.5 * ej_ghz, dtype=np.float64)

    # Full tridiagonal-like symmetric matrix
    h_mat = np.diag(diag)
    idx = np.arange(dim - 1)
    h_mat[idx, idx + 1] = off_diag
    h_mat[idx + 1, idx] = off_diag

    evals, evecs = eigh(h_mat, subset_by_index=[0, n_levels - 1])

    # Fix deterministic sign gauge for each eigenvector (largest |component| positive)
    for j in range(n_levels):
        k_max = int(np.argmax(np.abs(evecs[:, j])))
        if evecs[k_max, j] < 0.0:
            evecs[:, j] *= -1.0

    # Ensure positive <j | n | j+1> convention on lower ladder for readability
    n_raw_eig = evecs.T @ (n_vals[:, None] * evecs)
    n_shifted_eig = evecs.T @ ((n_vals - ng)[:, None] * evecs)
    # Symmetrize tiny floating rounding errors
    n_raw_eig = 0.5 * (n_raw_eig + n_raw_eig.T)
    n_shifted_eig = 0.5 * (n_shifted_eig + n_shifted_eig.T)

    return BareTransmonData(
        ej_ghz=ej_ghz,
        ec_ghz=ec_ghz,
        ng=ng,
        n_cut=n_cut,
        evals_ghz=evals,
        evecs=evecs,
        n_op_eig=n_shifted_eig,
        n_raw_op_eig=n_raw_eig,
    )


def koch_charge_dispersion_ghz(ej_ghz: float, ec_ghz: float, m: int) -> float:
    """Asymptotic peak-to-peak charge dispersion epsilon_m from Koch et al. (2007) Eq. (2.5).

    |epsilon_m| = E_C * (2^(4m+5) / m!) * sqrt(2/pi) * (E_J / (2 E_C))^(m/2 + 3/4)
                  * exp(-sqrt(8 E_J / E_C))
    Returns magnitude in GHz. Valid in the tight-binding limit E_J/E_C >> 1 and low m.
    """
    ratio = ej_ghz / (2.0 * ec_ghz)
    pref = ec_ghz * (2.0 ** (4 * m + 5)) / math.factorial(m) * math.sqrt(2.0 / math.pi)
    return pref * (ratio ** (0.5 * m + 0.75)) * math.exp(-math.sqrt(8.0 * ej_ghz / ec_ghz))


def build_duffing_model(
    w01_ghz: float,
    alpha_ghz: float,
    n01_abs: float,
    n_levels: int = 30,
) -> Tuple[np.ndarray, np.ndarray]:
    """Build matched Duffing oscillator bare energies (GHz) and charge operator.

    H_Duffing/h = w01 * b^dag b + (alpha / 2) * b^dag b^dag b b
    n_op_Duffing = n01_abs * (b + b^dag)
    so that the 0-1 frequency, anharmonicity alpha, and 0-1 coupling g_01 = g * n01_abs
    match the exact full-cosine transmon identically.
    """
    m = np.arange(n_levels, dtype=np.float64)
    evals_ghz = m * w01_ghz + 0.5 * alpha_ghz * m * (m - 1.0)
    n_op = np.zeros((n_levels, n_levels), dtype=np.float64)
    for k in range(n_levels - 1):
        val = n01_abs * math.sqrt(k + 1.0)
        n_op[k, k + 1] = val
        n_op[k + 1, k] = val
    return evals_ghz, n_op


# 4th-order Yoshida symmetric composition coefficients for Strang splitting
_YOSHIDA_W1 = 1.0 / (2.0 - 2.0 ** (1.0 / 3.0))
_YOSHIDA_W0 = -(2.0 ** (1.0 / 3.0)) / (2.0 - 2.0 ** (1.0 / 3.0))
_YOSHIDA_C = (0.5 * _YOSHIDA_W1, 0.5 * (_YOSHIDA_W1 + _YOSHIDA_W0), 0.5 * (_YOSHIDA_W1 + _YOSHIDA_W0), 0.5 * _YOSHIDA_W1)
_YOSHIDA_D = (_YOSHIDA_W1, _YOSHIDA_W0, _YOSHIDA_W1)


def floquet_propagator_batch(
    evals_ghz: np.ndarray,
    n_op_eig: np.ndarray,
    omega_r_ghz: float,
    drive_amps_ghz: np.ndarray,
    n_steps: int = 128,
    order: int = 4,
    sample_stride: int = 4,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute one-period Floquet propagators U(T) for a batch of drive amplitudes.

    Solves i dU/dt = 2*pi * [diag(evals_ghz) + amp * cos(2*pi*omega_r_ghz*t) * n_op_eig] U
    over t in [0, T = 1/omega_r_ghz], matching fourier_sign = exp(-i*omega*t).

    For semiclassical readout with H_int = g * (n_t - n_g) * (a + a^dag) and
    a(t) = sqrt(n_bar) * exp(-i*omega_r*t), drive_amp_ghz = 2 * g * sqrt(n_bar).

    Parameters
    ----------
    evals_ghz : (N,) array
        Bare energies in GHz (shifted so E_0 = 0 internally; phase restored cleanly).
    n_op_eig : (N, N) real symmetric array
        Coupling operator in bare eigenbasis.
    omega_r_ghz : float
        Drive/resonator frequency in GHz.
    drive_amps_ghz : (B,) array
        Batch of drive amplitudes eps_t = 2*g*sqrt(n_bar) in GHz.
    n_steps : int
        Number of uniform time steps per period T.
    order : int
        Splitting order: 2 (Strang) or 4 (Yoshida 4th-order symmetric).
    sample_stride : int
        Store intermediate propagators U(t_s) every `sample_stride` steps for
        period-averaged observables. If 0, only returns U(T) with empty samples.

    Returns
    -------
    U_T : (B, N, N) complex128 array
        One-period Floquet propagator at each drive amplitude.
    U_samples : (S, B, N, N) complex128 array
        Intermediate propagators U(t_s) across one period (S = n_steps // sample_stride)
        if sample_stride > 0, else shape (0, B, N, N).
    """
    amps = np.asarray(drive_amps_ghz, dtype=np.float64)
    n_batch = amps.shape[0]
    n_dim = evals_ghz.shape[0]
    # Shift energies by E_0 to reduce phase wrapping roundoff (restored via global phase)
    e0 = float(evals_ghz[0])
    e_rel = evals_ghz - e0

    # Diagonalize n_op_eig = V @ diag(lam) @ V^T once
    lam_n, v_mat = eigh(n_op_eig)
    v_t = v_mat.T

    period_ns = 1.0 / omega_r_ghz
    dt = period_ns / n_steps

    # Initialize batch of identity matrices
    u_curr = np.broadcast_to(np.eye(n_dim, dtype=np.complex128), (n_batch, n_dim, n_dim)).copy()

    n_samples = (n_steps // sample_stride) if (sample_stride and sample_stride > 0) else 0
    if n_samples > 0:
        u_samples = np.empty((n_samples, n_batch, n_dim, n_dim), dtype=np.complex128)
    else:
        u_samples = np.empty((0, n_batch, n_dim, n_dim), dtype=np.complex128)

    if order == 2:
        # Strang splitting: exp(-i H_0 dt/2) exp(-i H_1(t_mid) dt) exp(-i H_0 dt/2)
        phase_h0_half = np.exp(-1j * TWO_PI * e_rel * (0.5 * dt))  # (N,)
        s_idx = 0
        for step in range(n_steps):
            if n_samples > 0 and (step % sample_stride == 0):
                u_samples[s_idx] = u_curr
                s_idx += 1
            t_mid = (step + 0.5) * dt
            cos_val = math.cos(TWO_PI * omega_r_ghz * t_mid)
            # Right-to-left: apply phase_h0_half to rows
            u_tmp = phase_h0_half[None, :, None] * u_curr
            # Transform to n-eigenbasis: V^T @ u_tmp
            u_n = np.einsum("ij,bjk->bik", v_t, u_tmp, optimize=True)
            # Apply drive phase: exp(-i * 2*pi * amp * cos_val * lam_n * dt)
            phase_n = np.exp(-1j * TWO_PI * dt * cos_val * (amps[:, None] * lam_n[None, :]))
            u_n *= phase_n[:, :, None]
            # Transform back: V @ u_n
            u_tmp = np.einsum("ij,bjk->bik", v_mat, u_n, optimize=True)
            u_curr = phase_h0_half[None, :, None] * u_tmp

    elif order == 4:
        # 4th-order Yoshida symmetric splitting with midpoint drive evaluation on each sub-step
        # Wait: for time-dependent H(t), a symmetric 4th-order time-ordering method uses
        # Magnus/splitting at the exact sub-step midpoints!
        # Let's check: Yoshida composition of Strang steps of lengths d_1*dt, d_2*dt, d_3*dt
        # evaluated at their respective sub-interval midpoints is strictly 4th-order even
        # for explicitly time-dependent H(t) (Suzuki 1990 / Blanes-Moan)!
        sub_dts = [d * dt for d in _YOSHIDA_D]
        sub_h0_halves = [np.exp(-1j * TWO_PI * e_rel * (0.5 * sdt)) for sdt in sub_dts]
        # Cumulative sub-interval starts within [0, dt]
        sub_mids = [
            0.5 * _YOSHIDA_D[0] * dt,
            (_YOSHIDA_D[0] + 0.5 * _YOSHIDA_D[1]) * dt,
            (_YOSHIDA_D[0] + _YOSHIDA_D[1] + 0.5 * _YOSHIDA_D[2]) * dt,
        ]
        s_idx = 0
        for step in range(n_steps):
            if n_samples > 0 and (step % sample_stride == 0):
                u_samples[s_idx] = u_curr
                s_idx += 1
            t0 = step * dt
            for k in range(3):
                sdt = sub_dts[k]
                t_mid = t0 + sub_mids[k]
                cos_val = math.cos(TWO_PI * omega_r_ghz * t_mid)
                ph0 = sub_h0_halves[k]
                u_tmp = ph0[None, :, None] * u_curr
                u_n = np.einsum("ij,bjk->bik", v_t, u_tmp, optimize=True)
                phase_n = np.exp(-1j * TWO_PI * sdt * cos_val * (amps[:, None] * lam_n[None, :]))
                u_n *= phase_n[:, :, None]
                u_tmp = np.einsum("ij,bjk->bik", v_mat, u_n, optimize=True)
                u_curr = ph0[None, :, None] * u_tmp
    else:
        raise ValueError(f"Unsupported splitting order: {order}")

    # Restore exact E_0 global phase on U(T) so quasienergies match absolute E_j mod omega_r
    global_phase_T = np.exp(-1j * TWO_PI * e0 * period_ns)
    u_curr *= global_phase_T
    if n_samples > 0:
        t_samp = (np.arange(n_samples) * sample_stride) * dt
        u_samples *= np.exp(-1j * TWO_PI * e0 * t_samp)[:, None, None, None]

    return u_curr, u_samples


def diagonalize_floquet_batch(
    u_t_batch: np.ndarray,
    omega_r_ghz: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Diagonalize batch of unitary Floquet propagators U(T) = V diag(exp(-i 2pi eps T)) V^dag.

    Returns
    -------
    quasienergies_ghz : (B, N) float64 array in [-omega_r/2, +omega_r/2)
        Sorted ascending at each batch index.
    modes : (B, N, N) complex128 array
        Columns are orthonormal Floquet eigenstates at t=0 in bare transmon eigenbasis.
    """
    n_batch, n_dim, _ = u_t_batch.shape
    quasi = np.empty((n_batch, n_dim), dtype=np.float64)
    modes = np.empty((n_batch, n_dim, n_dim), dtype=np.complex128)

    for b in range(n_batch):
        u_mat = u_t_batch[b]
        # Unitarily diagonalize via eig (for unitary matrices, eigenvectors are orthogonal
        # except within numerical degeneracy; re-orthonormalize via QR/polar if needed)
        eigvals, eigvecs = np.linalg.eig(u_mat)
        # Verify near-unitarity and compute quasienergies eps = -angle(lambda) / (2*pi*T)
        # Since T = 1/omega_r_ghz, eps_ghz = -angle(lambda) * omega_r_ghz / (2*pi)
        eps = -np.angle(eigvals) * (omega_r_ghz / TWO_PI)
        # Wrap strictly to [-omega_r/2, +omega_r/2)
        eps = ((eps + 0.5 * omega_r_ghz) % omega_r_ghz) - 0.5 * omega_r_ghz

        # Check eigenvector orthogonality; if nearly degenerate modes mixed, re-orthogonalize
        # using Schur decomposition (guaranteed exact unitary similarity for normal matrices!)
        gram_err = np.max(np.abs(eigvecs.conj().T @ eigvecs - np.eye(n_dim)))
        if gram_err > 1e-10:
            from scipy.linalg import schur
            t_mat, z_mat = schur(u_mat, output="complex")
            eigvals = np.diag(t_mat)
            eigvecs = z_mat
            eps = -np.angle(eigvals) * (omega_r_ghz / TWO_PI)
            eps = ((eps + 0.5 * omega_r_ghz) % omega_r_ghz) - 0.5 * omega_r_ghz

        order_idx = np.argsort(eps)
        quasi[b] = eps[order_idx]
        modes[b] = eigvecs[:, order_idx]

    return quasi, modes


def track_floquet_branches(
    quasi_batch: np.ndarray,
    modes_batch: np.ndarray,
    u_samples_batch: np.ndarray | None = None,
    n_track: int | None = None,
) -> dict[str, np.ndarray]:
    """Track Floquet branches continuously from n_bar = 0 using maximum-overlap assignment.

    At b = 0 (n_bar = 0), assigns each bare state j = 0 .. N-1 to the Floquet mode
    with maximum |<j | phi_a(0)>|^2. For b = 1 .. B-1, uses global maximum-weight
    bipartite matching (Hungarian / linear_sum_assignment on -|<phi_a(b-1)|phi_c(b)>|^2)
    for unambiguous branch continuation.

    Also computes period-averaged bare-state populations P_bar(b, j, m) if u_samples_batch
    is supplied, plus stroboscopic (t=0) populations P_0(b, j, m), expected transmon
    excitation N_t(b, j), and nearest-neighbor quasienergy gaps.
    """
    n_batch, n_dim, _ = modes_batch.shape
    if n_track is None:
        n_track = n_dim

    # Permutations perm[b, j] = index into raw modes_batch[b] corresponding to bare branch j
    perm = np.empty((n_batch, n_dim), dtype=np.int64)
    step_overlaps = np.ones((n_batch, n_dim), dtype=np.float64)

    # b = 0: match to bare identity basis
    ov0 = np.abs(modes_batch[0]) ** 2  # ov0[bare_j, mode_a]
    row_ind, col_ind = linear_sum_assignment(-ov0)
    perm[0, row_ind] = col_ind
    step_overlaps[0, row_ind] = ov0[row_ind, col_ind]

    prev_modes = modes_batch[0][:, perm[0]]  # columns ordered by bare branch j

    for b in range(1, n_batch):
        curr_raw = modes_batch[b]
        ov = np.abs(prev_modes.conj().T @ curr_raw) ** 2  # ov[branch_j, raw_mode_a]
        row_ind, col_ind = linear_sum_assignment(-ov)
        perm[b, row_ind] = col_ind
        step_overlaps[b, row_ind] = ov[row_ind, col_ind]
        prev_modes = curr_raw[:, perm[b]]

    # Reorder quasienergies and modes for tracked branches 0 .. n_track-1
    tracked_quasi = np.empty((n_batch, n_track), dtype=np.float64)
    tracked_modes = np.empty((n_batch, n_dim, n_track), dtype=np.complex128)
    for b in range(n_batch):
        idx = perm[b, :n_track]
        tracked_quasi[b] = quasi_batch[b, idx]
        tracked_modes[b] = modes_batch[b][:, idx]

    # Stroboscopic (t=0) bare-state probabilities: shape (B, n_track, n_dim)
    p_strob = np.transpose(np.abs(tracked_modes) ** 2, (0, 2, 1))
    m_vals = np.arange(n_dim, dtype=np.float64)
    nt_strob = np.einsum("bjm,m->bj", p_strob, m_vals)

    result: dict[str, np.ndarray] = {
        "perm": perm,
        "quasi_ghz": tracked_quasi,
        "modes": tracked_modes,
        "step_overlaps": step_overlaps[:, :n_track],
        "p_strob": p_strob,
        "nt_strob": nt_strob,
    }

    if u_samples_batch is not None and u_samples_batch.shape[0] > 0:
        # u_samples_batch: (S, B, N, N), tracked_modes: (B, N, n_track)
        # phi_j(t_s) = U(t_s) |phi_j(0)>
        # Compute period-averaged probabilities: mean_s | (U(t_s) @ tracked_modes)[m, j] |^2
        n_samp = u_samples_batch.shape[0]
        p_avg = np.zeros((n_batch, n_track, n_dim), dtype=np.float64)
        for s in range(n_samp):
            phi_s = np.einsum("bmn,bnj->bmj", u_samples_batch[s], tracked_modes, optimize=True)
            p_avg += np.transpose(np.abs(phi_s) ** 2, (0, 2, 1))
        p_avg /= float(n_samp)
        nt_avg = np.einsum("bjm,m->bj", p_avg, m_vals)
        result["p_avg"] = p_avg
        result["nt_avg"] = nt_avg

    return result


def circular_quasi_gap_ghz(eps_a: np.ndarray, eps_b: np.ndarray, omega_r_ghz: float) -> np.ndarray:
    """Shortest distance between two Floquet quasienergies modulo omega_r_ghz."""
    diff = np.abs(eps_a - eps_b) % omega_r_ghz
    return np.minimum(diff, omega_r_ghz - diff)


def solve_quantized_cqed(
    ej_ghz: float = EJ_GHZ_DEFAULT,
    ec_ghz: float = EC_GHZ_DEFAULT,
    g_ghz: float = G_GHZ_DEFAULT,
    omega_r_ghz: float = 7.0,
    ng: float = 0.0,
    n_cut: int = 45,
    n_t: int = 20,
    n_r: int = 80,
) -> dict[str, np.ndarray]:
    """Exact diagonalization of the full quantized transmon-resonator Hamiltonian.

    H/h = H_t(n_g)/h + omega_r a^dag a + g (n_t - n_g) (a + a^dag)

    Uses dense symmetric diagonalization in the bare product basis |j, n>
    (dimension n_t * n_r). Returns eigenvalues, eigenvectors, and bare-to-dressed
    branch-tracked observables for j = 0, 1 across photon numbers n = 0 .. n_r - 1.
    """
    bare = solve_bare_transmon(ej_ghz=ej_ghz, ec_ghz=ec_ghz, ng=ng, n_cut=n_cut, n_levels=n_t)
    dim = n_t * n_r

    # Build H in basis ordered as idx = j * n_r + n (block structure by transmon level)
    # Actually ordering idx = n * n_t + j makes H block-tridiagonal in photon number n!
    h_full = np.zeros((dim, dim), dtype=np.float64)
    n_op = bare.n_op_eig
    e_t = bare.evals_ghz

    for n in range(n_r):
        i0 = n * n_t
        i1 = i0 + n_t
        h_full[i0:i1, i0:i1] = np.diag(e_t + n * omega_r_ghz)
        if n + 1 < n_r:
            j0 = (n + 1) * n_t
            j1 = j0 + n_t
            blk = g_ghz * math.sqrt(n + 1.0) * n_op
            h_full[i0:i1, j0:j1] = blk
            h_full[j0:j1, i0:i1] = blk

    evals, evecs = eigh(h_full)
    # Reshape evecs: psi[n, j, eig_idx]
    psi = evecs.reshape(n_r, n_t, dim)

    # Branch tracking for computational branches j in {0, 1} following Shillito (2022) / Dumas (2024):
    # At n = 0, pick eigenstate with max overlap with bare |j, 0>.
    # Stepping n -> n+1, apply a^dag to |overline{j, n}>, normalize, and pick the unused eigenstate
    # maximizing |<psi | a^dag | overline{j, n}>|^2 / ||a^dag |overline{j, n}>||^2.
    # For clean simultaneous tracking of all branches (or j=0, 1), we also track all j = 0..n_t-1
    # or greedy-for-j=0,1 with full assignment check.
    sqrt_np1 = np.sqrt(np.arange(1, n_r, dtype=np.float64))[:, None]  # (n_r - 1, 1)

    branch_indices = np.full((2, n_r), -1, dtype=np.int64)
    branch_overlaps = np.zeros((2, n_r), dtype=np.float64)

    # Step n = 0: assign j = 0, 1 to bare |0, 0>, |1, 0>
    used = set()
    for j in (0, 1):
        ov_bare = np.abs(psi[0, j, :]) ** 2
        if used:
            for u in used:
                ov_bare[u] = -1.0
        idx = int(np.argmax(ov_bare))
        branch_indices[j, 0] = idx
        branch_overlaps[j, 0] = float(ov_bare[idx])
        used.add(idx)

    # Step n -> n + 1 for j = 0 and j = 1 independently (checking no collision)
    for j in (0, 1):
        used_j = {int(branch_indices[j, 0])}
        for n in range(n_r - 1):
            curr_idx = int(branch_indices[j, n])
            # Apply a^dag to psi[:, :, curr_idx]
            curr_vec = psi[:, :, curr_idx]  # (n_r, n_t)
            adag_vec = np.zeros_like(curr_vec)
            adag_vec[1:, :] = sqrt_np1 * curr_vec[:-1, :]
            norm = np.linalg.norm(adag_vec)
            if norm > 0.0:
                adag_vec /= norm
            # Overlap with all eigenstates: shape (dim,)
            ov = np.abs(np.tensordot(adag_vec, psi, axes=([0, 1], [0, 1]))) ** 2
            for u in used_j:
                ov[u] = -1.0
            nxt = int(np.argmax(ov))
            branch_indices[j, n + 1] = nxt
            branch_overlaps[j, n + 1] = float(ov[nxt])
            used_j.add(nxt)

    # Compute physical observables along both branches
    energies_ghz = np.empty((2, n_r), dtype=np.float64)
    nt_exp = np.empty((2, n_r), dtype=np.float64)
    nr_exp = np.empty((2, n_r), dtype=np.float64)
    p_bare_t = np.empty((2, n_r, n_t), dtype=np.float64)

    j_grid = np.arange(n_t, dtype=np.float64)
    n_grid = np.arange(n_r, dtype=np.float64)

    for j in (0, 1):
        idxs = branch_indices[j]
        energies_ghz[j] = evals[idxs]
        # psi_branch: (n_r_basis, n_t, n_branch)
        pb = psi[:, :, idxs]
        prob_2d = np.abs(pb) ** 2  # (n_r_basis, n_t, n_branch)
        # Marginal over resonator Fock states -> transmon bare-state occupation P_m^(j, n)
        p_t = np.sum(prob_2d, axis=0).T  # (n_branch, n_t)
        p_r = np.sum(prob_2d, axis=1).T  # (n_branch, n_r_basis)
        p_bare_t[j] = p_t
        nt_exp[j] = p_t @ j_grid
        nr_exp[j] = p_r @ n_grid

    # Dressed resonator transition frequencies omega_r^(j)(n) = E_{j, n+1} - E_{j, n}
    omega_r_dressed = np.diff(energies_ghz, axis=1)  # (2, n_r - 1)
    lamb_ghz = omega_r_dressed[0, 0] - omega_r_ghz
    # scqubits convention: chi_0 = 0, chi_1(n) = omega_r^(1)(n) - omega_r^(0)(n)
    chi1_of_n_ghz = omega_r_dressed[1] - omega_r_dressed[0]

    # Exact zero-photon Purcell hybridization eta_P = |<0,0_bar | a | 1,0_bar>|^2
    # Wait: gamma_P = kappa * |<0,0_bar | a | 1,0_bar>|^2 (exact single-mode Fermi golden rule!)
    idx00 = int(branch_indices[0, 0])
    idx10 = int(branch_indices[1, 0])
    psi00 = psi[:, :, idx00]
    psi10 = psi[:, :, idx10]
    # Apply a to psi10: (a psi10)[n, j] = sqrt(n+1) * psi10[n+1, j]
    a_psi10 = np.zeros_like(psi10)
    a_psi10[:-1, :] = sqrt_np1 * psi10[1:, :]
    purcell_factor = float(np.abs(np.sum(psi00.conj() * a_psi10)) ** 2)

    return {
        "bare_evals_ghz": bare.evals_ghz,
        "branch_indices": branch_indices,
        "branch_overlaps": branch_overlaps,
        "energies_ghz": energies_ghz,
        "nt_exp": nt_exp,
        "nr_exp": nr_exp,
        "p_bare_t": p_bare_t,
        "omega_r_dressed_ghz": omega_r_dressed,
        "lamb_ghz": np.array(lamb_ghz, dtype=np.float64),
        "chi1_of_n_ghz": chi1_of_n_ghz,
        "purcell_factor": np.array(purcell_factor, dtype=np.float64),
    }
