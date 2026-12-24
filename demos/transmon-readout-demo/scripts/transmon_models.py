"""Shared superconducting-qubit Hamiltonian, Floquet, and circuit-QED solvers.

All frequencies and energies are in GHz (hbar = 1, H = 2*pi*f in angular units,
time in ns, Fourier phase exp(-i*omega*t)).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.linalg import eig_banded, eigh, expm
from scipy.optimize import minimize_scalar

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

# Default device parameters from Q-01
DEFAULT_EJ_GHZ: float = 14.0
DEFAULT_EC_GHZ: float = 0.28
DEFAULT_G_GHZ: float = 0.10


@dataclass(frozen=True)
class TransmonSpectrum:
    """Bare transmon eigensystem in GHz (H_t / h)."""

    ej_ghz: float
    ec_ghz: float
    ng: float
    n_cut: int
    evals_ghz: np.ndarray  # shape (n_levels,), E_k / h relative to E_0 = 0
    evals_raw_ghz: np.ndarray  # shape (n_levels,), unshifted E_k / h
    evecs: np.ndarray  # shape (2*n_cut+1, n_levels), columns are bare eigenstates
    n_op: np.ndarray  # shape (n_levels, n_levels), real symmetric <i|n_t|j>
    n_eigvals: np.ndarray  # eigenvalues of n_op in truncated bare basis
    n_eigvecs: np.ndarray  # eigenvectors V of n_op: n_op = V @ diag(n_eigvals) @ V.T
    cos_phi_op: np.ndarray  # shape (n_levels, n_levels), <i|cos(phi)|j>


def solve_transmon(
    ej_ghz: float = DEFAULT_EJ_GHZ,
    ec_ghz: float = DEFAULT_EC_GHZ,
    ng: float = 0.0,
    n_cut: int = 40,
    n_levels: int = 24,
) -> TransmonSpectrum:
    """Diagonalize H_t / h = 4 E_C (n_t - n_g)^2 - E_J cos(phi) in the charge basis."""
    dim = 2 * n_cut + 1
    if n_levels > dim:
        raise ValueError(f"n_levels={n_levels} exceeds charge-basis dimension {dim}")

    charges = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    diag = 4.0 * ec_ghz * (charges - ng) ** 2
    off = np.full(dim - 1, -0.5 * ej_ghz, dtype=np.float64)

    # Tridiagonal real symmetric matrix -> exact O(dim^2) diagonalization
    h_mat = np.diag(diag) + np.diag(off, 1) + np.diag(off, -1)
    evals_all, evecs_all = eigh(h_mat)

    evals_raw = evals_all[:n_levels].copy()
    evecs = evecs_all[:, :n_levels].copy()

    # Deterministic gauge: make the largest-magnitude component of each eigenstate positive,
    # then fix sequential signs so <k|n_t|k+1> >= 0 when nonzero.
    for k in range(n_levels):
        idx = int(np.argmax(np.abs(evecs[:, k])))
        if evecs[idx, k] < 0.0:
            evecs[:, k] *= -1.0

    n_op = evecs.T @ (charges[:, None] * evecs)
    for k in range(n_levels - 1):
        if n_op[k, k + 1] < -1e-12:
            evecs[:, k + 1] *= -1.0
            n_op[:, k + 1] *= -1.0
            n_op[k + 1, :] *= -1.0

    # Symmetrize numerically
    n_op = 0.5 * (n_op + n_op.T)
    n_eigvals, n_eigvecs = eigh(n_op)

    cos_charge = np.diag(np.full(dim - 1, 0.5, dtype=np.float64), 1)
    cos_charge = cos_charge + cos_charge.T
    cos_phi_op = evecs.T @ (cos_charge @ evecs)
    cos_phi_op = 0.5 * (cos_phi_op + cos_phi_op.T)

    return TransmonSpectrum(
        ej_ghz=ej_ghz,
        ec_ghz=ec_ghz,
        ng=ng,
        n_cut=n_cut,
        evals_ghz=evals_raw - evals_raw[0],
        evals_raw_ghz=evals_raw,
        evecs=evecs,
        n_op=n_op,
        n_eigvals=n_eigvals,
        n_eigvecs=n_eigvecs,
        cos_phi_op=cos_phi_op,
    )


def compute_g_charge(
    g_ghz: float = DEFAULT_G_GHZ,
    ej_ghz: float = DEFAULT_EJ_GHZ,
    ec_ghz: float = DEFAULT_EC_GHZ,
    n_cut: int = 50,
) -> tuple[float, float]:
    """Return (g_ch_ghz, n01) so that g_ch * |<1|n_t|0>|_{ng=0} == g_ghz."""
    spec0 = solve_transmon(ej_ghz=ej_ghz, ec_ghz=ec_ghz, ng=0.0, n_cut=n_cut, n_levels=4)
    n01 = float(abs(spec0.n_op[0, 1]))
    return g_ghz / n01, n01


@dataclass(frozen=True)
class KerrDuffingModel:
    """Matched RWA Kerr/Duffing oscillator H_Kerr/h = w01 b^dag b + (alpha/2) b^dag b^dag b b."""

    w01_ghz: float
    alpha_ghz: float
    n01: float
    evals_ghz: np.ndarray
    n_op: np.ndarray
    n_eigvals: np.ndarray
    n_eigvecs: np.ndarray


def build_kerr_duffing(
    w01_ghz: float,
    alpha_ghz: float,
    n01: float,
    n_levels: int = 24,
) -> KerrDuffingModel:
    """Construct the matched Duffing/Kerr oscillator with dipole operator n = n01*(b + b^dag).

    Note: rotating b -> i b maps i*n01*(b^dag - b) to n01*(b + b^dag) while keeping H_Kerr invariant,
    producing an exact real-symmetric operator for direct comparison with the cosine transmon.
    """
    k = np.arange(n_levels, dtype=np.float64)
    evals = k * w01_ghz + 0.5 * alpha_ghz * k * (k - 1.0)
    off = n01 * np.sqrt(np.arange(1, n_levels, dtype=np.float64))
    n_op = np.diag(off, 1) + np.diag(off, -1)
    n_eigvals, n_eigvecs = eigh(n_op)
    return KerrDuffingModel(
        w01_ghz=w01_ghz,
        alpha_ghz=alpha_ghz,
        n01=n01,
        evals_ghz=evals,
        n_op=n_op,
        n_eigvals=n_eigvals,
        n_eigvecs=n_eigvecs,
    )


def build_quartic_duffing_in_fock(
    ej_ghz: float = DEFAULT_EJ_GHZ,
    ec_ghz: float = DEFAULT_EC_GHZ,
    n_fock: int = 30,
) -> tuple[np.ndarray, np.ndarray]:
    """Build raw quartic Taylor expansion of -E_J cos(phi) = E_J(-1 + phi^2/2 - phi^4/24).

    Returns (evals_ghz, n_op) in harmonic-oscillator basis; useful to illustrate the
    unbounded-potential instability of raw Taylor truncation at large n_fock.
    """
    wp = math.sqrt(8.0 * ej_ghz * ec_ghz)
    phi_zpf = (2.0 * ec_ghz / ej_ghz) ** 0.25
    n_zpf = (ej_ghz / (32.0 * ec_ghz)) ** 0.25

    sq = np.sqrt(np.arange(1, n_fock, dtype=np.float64))
    a = np.diag(sq, 1)
    ad = a.T
    phi = phi_zpf * (a + ad)
    n_op_fock = 1j * n_zpf * (ad - a)  # Hermitian; spectrum identical if realified via b->ib

    phi2 = phi @ phi
    phi4 = phi2 @ phi2
    h_harm = np.diag(wp * (np.arange(n_fock, dtype=np.float64) + 0.5))
    h_quartic = h_harm - (ej_ghz / 24.0) * phi4 - ej_ghz * np.eye(n_fock)
    h_quartic = 0.5 * (h_quartic + h_quartic.T)
    evals, evecs = eigh(h_quartic)
    n_op = evecs.conj().T @ n_op_fock @ evecs
    return evals, np.abs(n_op)


def floquet_propagator_batch(
    evals_ghz: np.ndarray,
    n_eigvals: np.ndarray,
    n_eigvecs: np.ndarray,
    omega_r_ghz: float,
    eps_d_ghz: np.ndarray,
    n_steps: int = 128,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute Floquet operator U(T), quasienergies (GHz), and stroboscopic modes for a batch of drives.

    Solves H(t) = 2*pi * [diag(evals_ghz) + eps_d * cos(2*pi*omega_r_ghz*t) * n_op] over one period
    T = 1 / omega_r_ghz using symmetric Strang splitting + exact time-reversal U(T) = U(T/2)^T U(T/2).

    Parameters
    ----------
    evals_ghz : (N,) array
        Bare energies E_k / h in GHz.
    n_eigvals, n_eigvecs : (N,), (N, N) arrays
        Eigendecomposition of real symmetric charge operator n_op = V diag(lam) V^T.
    omega_r_ghz : float
        Drive / resonator frequency f_r in GHz.
    eps_d_ghz : (B,) array
        Drive amplitude eps_d / h = 2 * g_ch * sqrt(n_bar) in GHz.
    n_steps : int
        Even number of Strang steps per full drive period T.

    Returns
    -------
    quasi_ghz : (B, N) array
        Quasienergies in (-omega_r_ghz/2, omega_r_ghz/2] in GHz, matching exp(-i*2*pi*eps*T).
    modes0 : (B, N, N) complex128 array
        Stroboscopic Floquet modes |phi_alpha(0)> as columns modes0[b, :, alpha].
    u_full : (B, N, N) complex128 array
        Floquet one-period unitary U(T).
    """
    if n_steps % 2 != 0 or n_steps < 8:
        raise ValueError("n_steps must be an even integer >= 8")

    eps_arr = np.atleast_1d(np.asarray(eps_d_ghz, dtype=np.float64))
    nb = eps_arr.shape[0]
    nt = evals_ghz.shape[0]

    half_steps = n_steps // 2
    t_period = 1.0 / omega_r_ghz  # ns
    dt = t_period / n_steps  # ns

    # Phase factors for free evolution half-step: exp(-i * 2*pi * E * dt / 2)
    phase_half = np.exp(-1j * math.pi * evals_ghz * dt)  # (N,)
    phase_full = phase_half * phase_half  # (N,)

    # Midpoint times for the first half-period [0, T/2]: t_m = (m + 0.5) * dt
    t_mids = (np.arange(half_steps, dtype=np.float64) + 0.5) * dt
    cos_vals = np.cos(2.0 * math.pi * omega_r_ghz * t_mids)  # (half_steps,)

    v_mat = n_eigvecs  # (N, N), real orthogonal
    vt_mat = v_mat.T  # (N, N)

    # Precompute folded free-evolution sandwich: A = diag(phase_full) @ V, B = V^T
    # Start with U_half = diag(phase_half) @ (product of steps) @ diag(phase_half)^{-1} ...
    # Simpler and exact:
    # Step m is D_{1/2} @ V @ exp(-i * 2*pi * eps * cos(w t_m) * lam * dt) @ V^T @ D_{1/2}.
    # Merging adjacent D_{1/2} factors:
    # U(T/2) = D_{1/2} @ [ V E_{M/2-1} V^T D_1 V E_{M/2-2} V^T D_1 ... V E_0 V^T ] @ D_{1/2}.
    u_half = np.broadcast_to(vt_mat * phase_half[None, :], (nb, nt, nt)).copy()
    v_left = phase_full[:, None] * v_mat  # D_1 @ V for interior steps
    v_last = phase_half[:, None] * v_mat  # D_{1/2} @ V for final step

    factor = -2.0j * math.pi * dt
    for m in range(half_steps):
        # Diagonal phase in charge-eigenbasis: exp(-i * 2*pi * eps * cos_m * lam * dt)
        e_diag = np.exp((factor * cos_vals[m]) * eps_arr[:, None] * n_eigvals[None, :])  # (B, N)
        # Apply E_m in-place on rows of u_half
        u_half *= e_diag[:, :, None]
        if m < half_steps - 1:
            # Multiply on left by V^T @ D_1 @ V
            # Notice we can precompute M_step = V^T @ diag(phase_full) @ V once!
            if m == 0:
                m_step = vt_mat @ v_left  # (N, N) complex
            u_half = m_step[None, :, :] @ u_half
        else:
            u_half = v_last[None, :, :] @ u_half

    # Exact time-reversal symmetry for real symmetric H(T-t) = H(t): U(T) = U(T/2)^T @ U(T/2)
    u_full = np.swapaxes(u_half, -1, -2) @ u_half

    # Diagonalize unitary U(T) via eig (eigenvectors of unitary matrix are orthogonal for distinct evals;
    # re-orthonormalize any near-degenerate pair via QR/SVD if needed).
    quasi_ghz = np.empty((nb, nt), dtype=np.float64)
    modes0 = np.empty((nb, nt, nt), dtype=np.complex128)
    for b in range(nb):
        lam, vec = np.linalg.eig(u_full[b])
        # Quasienergy from lambda = exp(-i * 2*pi * eps * T) => eps = -angle(lambda) / (2*pi*T)
        # Since T = 1/omega_r_ghz, eps_ghz = -angle(lambda) * omega_r_ghz / (2*pi)
        ang = np.angle(lam)
        eps_b = -ang * omega_r_ghz / (2.0 * math.pi)
        # Normalize columns cleanly
        norms = np.linalg.norm(vec, axis=0, keepdims=True)
        vec = vec / np.where(norms > 0.0, norms, 1.0)
        order = np.argsort(eps_b)
        quasi_ghz[b] = eps_b[order]
        modes0[b] = vec[:, order]

    return quasi_ghz, modes0, u_full


def floquet_period_averaged_populations(
    evals_ghz: np.ndarray,
    n_eigvals: np.ndarray,
    n_eigvecs: np.ndarray,
    omega_r_ghz: float,
    eps_d_ghz: np.ndarray,
    modes0: np.ndarray,
    n_steps: int = 128,
    sample_stride: int = 2,
) -> np.ndarray:
    """Compute period-averaged bare-state populations P_bar[b, alpha, k] = (1/T) int_0^T |<k|phi_alpha(t)>|^2 dt.

    By time-reversal symmetry of H(T-t) = H(t) (real symmetric), |<k|phi_alpha(T-t)>|^2 == |<k|phi_alpha(t)>|^2
    for non-degenerate modes; to be completely general even at exact degeneracy, we integrate over the
    full period [0, T) using midpoint sampling.
    """
    eps_arr = np.atleast_1d(np.asarray(eps_d_ghz, dtype=np.float64))
    nb, nt, _ = modes0.shape
    t_period = 1.0 / omega_r_ghz
    dt = t_period / n_steps

    phase_half = np.exp(-1j * math.pi * evals_ghz * dt)
    phase_full = phase_half * phase_half
    v_mat = n_eigvecs
    vt_mat = v_mat.T

    # Propagate psi(t) starting from psi(0) = modes0 (columns are Floquet modes alpha)
    # Accumulate |psi(t)|^2 over all sampled time slices
    t_mids = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    cos_vals = np.cos(2.0 * math.pi * omega_r_ghz * t_mids)

    # Start in bare basis
    psi = modes0.copy()  # (B, k, alpha)
    p_acc = np.zeros((nb, nt, nt), dtype=np.float64)
    n_samples = 0

    m_in = vt_mat * phase_half[None, :]  # V^T @ D_{1/2}
    m_out = phase_half[:, None] * v_mat  # D_{1/2} @ V
    factor = -2.0j * math.pi * dt

    for m in range(n_steps):
        if m % sample_stride == 0:
            # psi is currently at t = m * dt in bare basis
            p_acc += (psi.real * psi.real + psi.imag * psi.imag)
            n_samples += 1
        # Advance one Strang step
        psi_n = m_in[None, :, :] @ psi
        e_diag = np.exp((factor * cos_vals[m]) * eps_arr[:, None] * n_eigvals[None, :])
        psi_n *= e_diag[:, :, None]
        psi = m_out[None, :, :] @ psi_n

    p_avg = p_acc / float(n_samples)  # shape (B, k, alpha)
    # Transpose to (B, alpha, k) so p_avg[b, alpha, k] is population of bare state k in mode alpha
    return np.swapaxes(p_avg, 1, 2)


def floquet_propagator_reference_expm(
    evals_ghz: np.ndarray,
    n_op: np.ndarray,
    omega_r_ghz: float,
    eps_d_ghz: float,
    n_steps: int = 256,
) -> tuple[np.ndarray, np.ndarray]:
    """Independent reference Floquet solver using exact scipy.linalg.expm midpoint product."""
    t_period = 1.0 / omega_r_ghz
    dt = t_period / n_steps
    h0 = np.diag(evals_ghz)
    u = np.eye(len(evals_ghz), dtype=np.complex128)
    for m in range(n_steps):
        t_mid = (m + 0.5) * dt
        ht = h0 + eps_d_ghz * math.cos(2.0 * math.pi * omega_r_ghz * t_mid) * n_op
        u = expm(-1j * 2.0 * math.pi * ht * dt) @ u
    lam, vec = np.linalg.eig(u)
    eps = -np.angle(lam) * omega_r_ghz / (2.0 * math.pi)
    order = np.argsort(eps)
    return eps[order], u


def wrap_quasienergy_diff(diff_ghz: np.ndarray | float, omega_r_ghz: float) -> np.ndarray | float:
    """Wrap quasienergy difference into (-omega_r_ghz/2, omega_r_ghz/2]."""
    half = 0.5 * omega_r_ghz
    return ((diff_ghz + half) % omega_r_ghz) - half


def track_floquet_branches(
    quasi_ghz: np.ndarray,
    modes0: np.ndarray,
    omega_r_ghz: float,
    evals_ghz: np.ndarray,
) -> dict[str, np.ndarray]:
    """Track all Floquet branches from n_bar=0 using greedy maximum stroboscopic overlap.

    Returns:
      - branch_idx: (B, N) index into modes0[b] assigned to branch alpha
      - branch_quasi: (B, N) wrapped quasienergies (GHz)
      - branch_quasi_unwrapped: (B, N) continuous unwrapped quasienergies (GHz) starting from E_k
      - step_overlap: (B, N) step-to-step overlap |<phi(b-1)|phi(b)>|^2
    """
    nb, nt = quasi_ghz.shape
    branch_idx = np.zeros((nb, nt), dtype=np.int64)
    step_overlap = np.ones((nb, nt), dtype=np.float64)

    # At b=0 (expected n_bar = 0 or smallest drive), match to bare basis |k>
    ov0 = np.abs(modes0[0]) ** 2  # ov0[k, m] = |<k | phi_m(0)>|^2
    used = set()
    # Greedy matching prioritized by lowest bare levels first (0, 1, 2, ...)
    for k in range(nt):
        order = np.argsort(-ov0[k])
        for m in order:
            mi = int(m)
            if mi not in used:
                used.add(mi)
                branch_idx[0, k] = mi
                step_overlap[0, k] = float(ov0[k, mi])
                break

    for b in range(1, nb):
        prev_vecs = modes0[b - 1][:, branch_idx[b - 1]]  # (N, N), col k is branch k
        curr_vecs = modes0[b]  # (N, N)
        ov = np.abs(prev_vecs.conj().T @ curr_vecs) ** 2  # (N_branch, N_curr)
        # Global greedy assignment by highest overlap (prevents premature stealing at crossings)
        flat_order = np.argsort(-ov.ravel())
        assigned_b = np.full(nt, -1, dtype=np.int64)
        used_curr = np.zeros(nt, dtype=bool)
        n_done = 0
        for flat_i in flat_order:
            k = int(flat_i // nt)
            m = int(flat_i % nt)
            if assigned_b[k] == -1 and not used_curr[m]:
                assigned_b[k] = m
                used_curr[m] = True
                step_overlap[b, k] = float(ov[k, m])
                n_done += 1
                if n_done == nt:
                    break
        branch_idx[b] = assigned_b

    rows = np.arange(nb)[:, None]
    branch_quasi = quasi_ghz[rows, branch_idx]

    # Unwrap continuously starting from bare energy E_k at b=0
    unwrapped = np.empty_like(branch_quasi)
    # Initial offset so unwrapped[0, k] matches E_k + small shift from b=0
    init_diff = wrap_quasienergy_diff(branch_quasi[0] - evals_ghz, omega_r_ghz)
    unwrapped[0] = evals_ghz + init_diff
    for b in range(1, nb):
        step_d = wrap_quasienergy_diff(branch_quasi[b] - branch_quasi[b - 1], omega_r_ghz)
        unwrapped[b] = unwrapped[b - 1] + step_d

    return {
        "branch_idx": branch_idx,
        "branch_quasi": branch_quasi,
        "branch_quasi_unwrapped": unwrapped,
        "step_overlap": step_overlap,
    }


def find_avoided_crossings(
    evals_ghz: np.ndarray,
    n_eigvals: np.ndarray,
    n_eigvecs: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_bar_grid: np.ndarray,
    quasi_ghz: np.ndarray,
    modes0: np.ndarray,
    p_avg: np.ndarray,
    tracked: dict[str, np.ndarray],
    target_branch: int = 0,
    n_steps: int = 128,
    min_gap_report_mhz: float = 0.01,
) -> list[dict[str, float | int]]:
    """Locate avoided crossings of target_branch (0 or 1) across n_bar_grid and refine gap widths.

    Detects BOTH:
      1. Diabatic crossings where wrapped quasienergy difference between tracked branch `target_branch`
         and any other branch `other` changes sign across 0 (not across the +-omega_r/2 branch cut).
      2. Broad/adiabatic crossings where `target_branch` has a local minimum in bare fidelity P_target
         or step-overlap drop, or swaps character with another branch.

    For each candidate bracket [n_lo, n_hi], refines the minimum quasienergy gap via bounded
    scalar minimization on the exact Floquet operator.
    """
    nb, nt = quasi_ghz.shape
    branch_idx = tracked["branch_idx"]
    branch_quasi = tracked["branch_quasi"]
    rows = np.arange(nb)[:, None]
    # Tracked branch populations: p_branch[b, branch_k, bare_l]
    p_branch = p_avg[rows, branch_idx]

    # Follow the "computational-character" mode at each b: mode with maximum bare |target_branch> overlap
    comp_mode = np.argmax(p_avg[:, :, target_branch], axis=1)  # (B,)
    comp_quasi = quasi_ghz[np.arange(nb), comp_mode]

    # Collect candidate brackets (b_lo, b_hi, other_branch_hint)
    candidate_intervals: list[tuple[int, int]] = []

    # Detector A: sign changes in wrapped quasienergy difference between tracked branches
    # Note: because greedy overlap tracking may jump diabatically OR follow adiabatically,
    # check sign changes against the computational-character mode's quasienergy for all tracked branches
    # AND check sign changes between tracked[target_branch] and all other tracked branches.
    q_ref = comp_quasi
    for other in range(nt):
        q_oth = branch_quasi[:, other]
        diff = wrap_quasienergy_diff(q_oth - q_ref, omega_r_ghz)
        for b in range(nb - 1):
            d0, d1 = float(diff[b]), float(diff[b + 1])
            # Ignore when `other` IS the computational mode itself
            if branch_idx[b, other] == comp_mode[b] or branch_idx[b + 1, other] == comp_mode[b + 1]:
                continue
            # True crossing across 0 (not across +-omega_r/2 branch cut)
            if (d0 * d1 <= 0.0) and (abs(d1 - d0) < 0.25 * omega_r_ghz):
                candidate_intervals.append((b, b + 1))
            # Also catch narrow near-miss local minima where |diff| dips below 0.04 GHz
            if b > 0:
                dm = float(abs(diff[b - 1]))
                dc = abs(d0)
                dp = abs(d1)
                if dc <= dm and dc <= dp and dc < 0.04:
                    candidate_intervals.append((b - 1, b + 1))

    # Detector B: hybridization dips in max_alpha P_avg[b, alpha, target_branch]
    max_p_target = np.max(p_avg[:, :, target_branch], axis=1)
    for b in range(1, nb - 1):
        if max_p_target[b] <= max_p_target[b - 1] and max_p_target[b] <= max_p_target[b + 1]:
            if max_p_target[b] < 0.90:
                candidate_intervals.append((max(0, b - 1), min(nb - 1, b + 1)))

    # Merge overlapping intervals
    if not candidate_intervals:
        return []
    candidate_intervals.sort()
    merged: list[tuple[int, int]] = [candidate_intervals[0]]
    for lo, hi in candidate_intervals[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))

    crossings: list[dict[str, float | int]] = []
    for b_lo, b_hi in merged:
        n_lo = float(n_bar_grid[b_lo])
        n_hi = float(n_bar_grid[b_hi])
        if n_hi <= n_lo or n_hi <= 1e-9:
            continue

        # Refine the minimum quasienergy gap between the two modes carrying the largest bare |target_branch> weight
        def gap_objective(n_val: float) -> float:
            eps_val = np.array([2.0 * g_ch_ghz * math.sqrt(max(n_val, 0.0))], dtype=np.float64)
            q_loc, m_loc, _ = floquet_propagator_batch(
                evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, eps_val, n_steps=n_steps
            )
            # Identify the mode closest to target_branch via stroboscopic bare overlap
            ov_t = np.abs(m_loc[0, target_branch, :]) ** 2
            top2 = np.argsort(-ov_t)[:2]
            i0 = int(top2[0])
            # Distance from i0 to nearest other quasienergy (circular)
            dists = np.abs(wrap_quasienergy_diff(q_loc[0] - q_loc[0, i0], omega_r_ghz))
            dists[i0] = np.inf
            return float(np.min(dists))

        res = minimize_scalar(gap_objective, bounds=(n_lo, n_hi), method="bounded", options={"xatol": 1e-5, "maxiter": 45})
        n_c = float(res.x)
        gap_ghz = float(res.fun)
        gap_mhz = gap_ghz * 1000.0
        if gap_mhz < min_gap_report_mhz:
            continue

        # Characterize the two hybridizing modes at n_c using period-averaged populations
        def _eval_pair_at(n_val: float) -> tuple[float, float, float, int, float, float]:
            eps_v = np.array([2.0 * g_ch_ghz * math.sqrt(max(n_val, 0.0))], dtype=np.float64)
            q_v, m_v, _ = floquet_propagator_batch(
                evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, eps_v, n_steps=n_steps
            )
            p_v = floquet_period_averaged_populations(
                evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, eps_v, m_v, n_steps=n_steps, sample_stride=2
            )[0]
            i0_v = int(np.argmax(p_v[:, target_branch]))
            ds_v = np.abs(wrap_quasienergy_diff(q_v[0] - q_v[0, i0_v], omega_r_ghz))
            ds_v[i0_v] = np.inf
            i1_v = int(np.argmin(ds_v))
            g_v_mhz = float(ds_v[i1_v]) * 1000.0
            p0_v = float(p_v[i0_v, target_branch])
            p1_v = float(p_v[i1_v, target_branch])
            pw = p_v[i1_v].copy()
            pw[target_branch] = -1.0
            pk_v = int(np.argmax(pw))
            nt0_v = float(np.sum(np.arange(nt) * p_v[i0_v]))
            nt1_v = float(np.sum(np.arange(nt) * p_v[i1_v]))
            return g_v_mhz, p0_v, p1_v, pk_v, nt0_v, nt1_v

        gap_mhz, p0_t, p1_t, partner_k, nt_avg_0, nt_avg_1 = _eval_pair_at(n_c)

        # If hybridization is tiny (p1_t < 0.02), zoom tightly around n_c to distinguish an ultra-narrow
        # sub-kHz needle (where xatol=1e-5 stopped slightly off the degeneracy) from a real crossing.
        if p1_t < 0.02 and n_c > 1e-3:
            dn_tight = min(5e-3, 0.25 * (n_hi - n_lo))
            res2 = minimize_scalar(
                gap_objective,
                bounds=(max(n_lo, n_c - dn_tight), min(n_hi, n_c + dn_tight)),
                method="bounded",
                options={"xatol": 1e-8, "maxiter": 50},
            )
            n_c = float(res2.x)
            gap_mhz, p0_t, p1_t, partner_k, nt_avg_0, nt_avg_1 = _eval_pair_at(n_c)

        if gap_mhz < min_gap_report_mhz:
            continue

        # Reject non-hybridizing artifacts (boundary non-crossings or sub-kHz needles with zero mixing)
        if p1_t < 0.01:
            continue

        # Deduplicate close crossings
        if crossings and abs(n_c - float(crossings[-1]["n_c"])) < 0.25:
            if gap_mhz > float(crossings[-1]["gap_mhz"]):
                crossings[-1] = {
                    "n_c": n_c,
                    "gap_mhz": gap_mhz,
                    "partner_k": partner_k,
                    "p_target_mode0": p0_t,
                    "p_target_mode1": p1_t,
                    "nt_avg_mode0": nt_avg_0,
                    "nt_avg_mode1": nt_avg_1,
                }
            continue

        crossings.append(
            {
                "n_c": n_c,
                "gap_mhz": gap_mhz,
                "partner_k": partner_k,
                "p_target_mode0": p0_t,
                "p_target_mode1": p1_t,
                "nt_avg_mode0": nt_avg_0,
                "nt_avg_mode1": nt_avg_1,
            }
        )

    return crossings


def solve_cqed_branches(
    spec: TransmonSpectrum,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_fock: int = 160,
    n_track_max: int = 100,
    n_branches: int = 8,
) -> dict[str, np.ndarray | float]:
    """Exact diagonalization and Shillito/Dumas maximum-overlap branch tracking of full non-RWA circuit QED.

    H_full / h = H_t/h (x) I_r + I_t (x) omega_r a^dag a + g_ch n_t (x) (a + a^dag).

    Uses real-symmetric banded storage (bandwidth 2*N_t - 1) and scipy.linalg.eig_banded.
    Tracks dressed branches |j, n>_bar by maximizing |<psi_mu | a^dag |j, n-1>_bar|^2.
    """
    nt = spec.evals_ghz.shape[0]
    dim = nt * n_fock
    if n_track_max >= n_fock - 15:
        raise ValueError(f"n_track_max={n_track_max} too close to n_fock={n_fock}; leave >=15 Fock buffer")

    # Build lower-triangular banded matrix ab of shape (2*nt, dim) for eig_banded(..., lower=True).
    # In lower banded format, ab[i - j, j] = H[i, j] for i >= j, 0 <= i - j <= 2*nt - 1.
    ab = np.zeros((2 * nt, dim), dtype=np.float64)

    # Diagonal entries (i == j): E_k + n * omega_r
    for n in range(n_fock):
        base = n * nt
        ab[0, base : base + nt] = spec.evals_ghz + n * omega_r_ghz

    # Lower off-diagonal blocks: coupling between block n (cols j = n*nt + l)
    # and block n+1 (rows i = (n+1)*nt + k), so i - j = nt + k - l in [1, 2*nt - 1].
    n_op = spec.n_op
    for n in range(n_fock - 1):
        coeff = g_ch_ghz * math.sqrt(n + 1.0)
        block = coeff * n_op  # block[k, l] = H[(n+1)*nt + k, n*nt + l]
        col_base = n * nt
        for l_idx in range(nt):
            j = col_base + l_idx
            # row i = (n+1)*nt + k => offset = i - j = nt + k - l_idx
            for k_idx in range(nt):
                offset = nt + k_idx - l_idx
                ab[offset, j] = block[k_idx, l_idx]

    evals, evecs = eig_banded(ab, lower=True)  # evals: (dim,), evecs: (dim, dim)

    # Reshape view for fast a^dag action: evecs_3d[n, k, mu]
    # Note: a^dag |n, k> = sqrt(n+1) |n+1, k>
    n_br = min(n_branches, nt)
    branch_eig_idx = np.full((n_br, n_track_max + 1), -1, dtype=np.int64)
    branch_energy = np.full((n_br, n_track_max + 1), np.nan, dtype=np.float64)
    branch_overlap = np.zeros((n_br, n_track_max + 1), dtype=np.float64)
    branch_pops = np.zeros((n_br, n_track_max + 1, nt), dtype=np.float64)
    branch_nt = np.zeros((n_br, n_track_max + 1), dtype=np.float64)
    branch_nbar = np.zeros((n_br, n_track_max + 1), dtype=np.float64)

    assigned = np.zeros(dim, dtype=bool)

    # n = 0 initialization: identify dressed |j, 0>_bar by maximum overlap with bare |j, 0>
    for j in range(n_br):
        bare_row = j  # (n=0, k=j)
        ovs = evecs[bare_row, :] ** 2
        ovs_masked = np.where(assigned, -1.0, ovs)
        mu = int(np.argmax(ovs_masked))
        assigned[mu] = True
        branch_eig_idx[j, 0] = mu
        branch_energy[j, 0] = float(evals[mu])
        branch_overlap[j, 0] = float(ovs[mu])

    # Helper to compute bare transmon populations and <a^dag a> for eigenstate mu
    k_arr = np.arange(nt, dtype=np.float64)
    n_arr = np.arange(n_fock, dtype=np.float64)
    sqrt_n_plus_1 = np.sqrt(np.arange(1, n_fock, dtype=np.float64))  # shape (n_fock - 1,)

    def _record_obs(j_br: int, n_step: int, mu_idx: int) -> None:
        v = evecs[:, mu_idx].reshape(n_fock, nt)
        prob = v * v
        p_t = np.sum(prob, axis=0)  # sum over resonator Fock states -> (nt,)
        p_r = np.sum(prob, axis=1)  # sum over transmon states -> (n_fock,)
        branch_pops[j_br, n_step] = p_t
        branch_nt[j_br, n_step] = float(np.dot(k_arr, p_t))
        branch_nbar[j_br, n_step] = float(np.dot(n_arr, p_r))

    for j in range(n_br):
        _record_obs(j, 0, int(branch_eig_idx[j, 0]))

    # Step n = 0 -> n_track_max - 1 using a^dag projection + global greedy overlap assignment
    # across all tracked branches at each n (prevents branch stealing at crossings).
    for n in range(n_track_max):
        # Build normalized trial vectors psi_trial[j] = a^dag |j, n>_bar / ||...||
        trials = np.zeros((dim, n_br), dtype=np.float64)
        for j in range(n_br):
            mu_prev = int(branch_eig_idx[j, n])
            v_prev = evecs[:, mu_prev].reshape(n_fock, nt)
            v_next = np.zeros_like(v_prev)
            v_next[1:, :] = sqrt_n_plus_1[:, None] * v_prev[:-1, :]
            norm = float(np.linalg.norm(v_next))
            if norm > 0.0:
                trials[:, j] = (v_next / norm).ravel()

        # Restrict candidate eigenstates to an energy window around expected E + omega_r for speed & sanity,
        # OR compute exact overlap with all unassigned eigenstates (dim <= ~5000 -> fast BLAS gemm!).
        ov_mat = (trials.T @ evecs) ** 2  # shape (n_br, dim)
        ov_mat[:, assigned] = -1.0

        # Prioritize branches by descending maximum overlap so clean branches never lose their eigenstate
        # to a crossing branch (standard Shillito/Dumas greedy ordering).
        used_br = np.zeros(n_br, dtype=bool)
        for _ in range(n_br):
            best_j = -1
            best_mu = -1
            best_val = -2.0
            for j in range(n_br):
                if used_br[j]:
                    continue
                mu_cand = int(np.argmax(ov_mat[j]))
                val = float(ov_mat[j, mu_cand])
                if val > best_val:
                    best_val = val
                    best_j = j
                    best_mu = mu_cand
            used_br[best_j] = True
            assigned[best_mu] = True
            ov_mat[:, best_mu] = -1.0
            branch_eig_idx[best_j, n + 1] = best_mu
            branch_energy[best_j, n + 1] = float(evals[best_mu])
            branch_overlap[best_j, n + 1] = best_val
            _record_obs(best_j, n + 1, best_mu)

    # Dressed resonator transition frequencies omega_r^(j)(n) = E_{j, n+1} - E_{j, n}
    omega_r_dressed = np.diff(branch_energy, axis=1)  # shape (n_br, n_track_max)
    # Zero-photon Lamb shift (booked separately from chi, relative to bare omega_r)
    lamb_shift_ghz = float(omega_r_dressed[0, 0] - omega_r_ghz)
    # Dispersive shift chi_j(n) relative to ground state j=0 (chi_0 == 0 by scqubits convention)
    chi_ghz = omega_r_dressed - omega_r_dressed[0:1, :]  # shape (n_br, n_track_max)

    return {
        "n_grid": np.arange(n_track_max + 1, dtype=np.int64),
        "branch_energy_ghz": branch_energy,
        "branch_overlap": branch_overlap,
        "branch_pops": branch_pops,
        "branch_nt": branch_nt,
        "branch_nbar": branch_nbar,
        "omega_r_dressed_ghz": omega_r_dressed,
        "lamb_shift_ghz": lamb_shift_ghz,
        "chi_ghz": chi_ghz,
    }


def dispersive_textbook_quantities(
    w01_ghz: float,
    alpha_ghz: float,
    omega_r_ghz: float,
    g_ghz: float = DEFAULT_G_GHZ,
    kappa_ghz: float = 0.010,
) -> dict[str, float]:
    """Return textbook dispersive quantities (RWA 2-level & transmon 3-level formulas).

    Conventions:
      Delta = w01 - omega_r (negative when omega_r > w01)
      n_crit = Delta^2 / (4 g^2)
      chi_1_rwa = 2 g^2 alpha / (Delta * (Delta + alpha))   [full pull w_r^(1) - w_r^(0), scqubits chi_1]
      gamma_purcell = (g / Delta)^2 * kappa                  [single-mode unfiltered resonator]
    """
    delta = w01_ghz - omega_r_ghz
    n_crit = (delta * delta) / (4.0 * g_ghz * g_ghz)
    chi1_rwa = (2.0 * g_ghz * g_ghz * alpha_ghz) / (delta * (delta + alpha_ghz))
    # Include counter-rotating Bloch-Siegert correction to 2nd order in g (harmonic g_12 = sqrt(2) g):
    # delta_wr^(0) = -g^2/Delta - g^2/Sigma
    # delta_wr^(1) = +g^2/Delta + g^2/Sigma - 2*g^2/(Delta+alpha) - 2*g^2/(Sigma+alpha)
    # => chi_1 = 2*g^2*alpha / (Delta*(Delta+alpha)) + 2*g^2*alpha / (Sigma*(Sigma+alpha))
    sigma = w01_ghz + omega_r_ghz
    chi1_full2nd = (
        (2.0 * g_ghz * g_ghz * alpha_ghz) / (delta * (delta + alpha_ghz))
        + (2.0 * g_ghz * g_ghz * alpha_ghz) / (sigma * (sigma + alpha_ghz))
    )
    purcell_ratio = (g_ghz / delta) ** 2  # gamma_P / kappa
    gamma_p_ghz = purcell_ratio * kappa_ghz
    # T1_P in microseconds: 1 / (2*pi * gamma_p_ghz) ns * 1e-3 us/ns
    t1_p_us = (1.0 / (2.0 * math.pi * gamma_p_ghz)) * 1e-3 if gamma_p_ghz > 0 else float("inf")
    return {
        "delta_ghz": delta,
        "n_crit": n_crit,
        "chi1_rwa_ghz": chi1_rwa,
        "chi1_2nd_nonrwa_ghz": chi1_full2nd,
        "purcell_ratio_gamma_over_kappa": purcell_ratio,
        "gamma_p_ghz_at_ref_kappa": gamma_p_ghz,
        "t1_p_us_at_ref_kappa": t1_p_us,
    }
