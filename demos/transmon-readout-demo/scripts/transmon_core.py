"""Core physics solvers for fixed-frequency transmon dispersive readout.

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

All internal Hamiltonians passed to time evolution use angular frequencies
omega = 2*pi*f (rad/ns = 2*pi*GHz), while returned spectra and shifts are
reported in ordinary frequency units (GHz = E/h) unless explicitly suffixed
with `_rad`.
"""

from __future__ import annotations

import numpy as np
from scipy.linalg import eigh
from scipy.optimize import linear_sum_assignment


# Nominal device parameters (GHz = E/h or omega/(2*pi))
EJ_GHZ = 14.0
EC_GHZ = 0.28
G_GHZ = 0.10


def solve_bare_transmon(
    ej_ghz: float = EJ_GHZ,
    ec_ghz: float = EC_GHZ,
    ng: float = 0.0,
    n_ch: int = 35,
    n_levels: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Diagonalize H_t(n_g)/h = 4 E_C (n - n_g)^2 - E_J cos(phi) in charge basis.

    Returns:
        evals_ghz: shape (n_levels,), eigenenergies in GHz (shifted so E_0(ng=0)
            is NOT subtracted here; raw eigenvalues of H_t/h).
        evecs: shape (2*n_ch+1, n_levels), eigenvectors in charge basis.
        n_op_eig: shape (n_levels, n_levels), charge operator n in eigenbasis
            (note: n - n_g differs by constant identity which commutes with H_t
            and drops out of off-diagonal matrix elements; we return bare n
            centered by subtracting ng so parity symmetry at ng=0, 0.5 is exact
            and diagonal shift is minimal).
    """
    dim = 2 * n_ch + 1
    k = np.arange(-n_ch, n_ch + 1, dtype=np.float64)
    diag = 4.0 * ec_ghz * (k - ng) ** 2
    off = np.full(dim - 1, -0.5 * ej_ghz, dtype=np.float64)

    # Tridiagonal real symmetric diagonalization (exact, fast)
    evals, evecs = eigh(
        np.diag(diag) + np.diag(off, 1) + np.diag(off, -1)
    )
    if n_levels is not None:
        evals = evals[:n_levels]
        evecs = evecs[:, :n_levels]

    # Fix deterministic eigenvector phase sign (largest-magnitude entry positive)
    idx_max = np.argmax(np.abs(evecs), axis=0)
    signs = np.sign(evecs[idx_max, np.arange(evecs.shape[1])])
    signs[signs == 0.0] = 1.0
    evecs = evecs * signs[None, :]

    # Charge operator (n - ng) in the transmon eigenbasis
    # Note: shifting n -> n - ng adds only a c-number -g_ch*ng*(a+a^dag),
    # which is a static resonator displacement that cancels in drive/coupling
    # physics; physically capacitive gate coupling couples to (n - ng) or n.
    # For periodic drive eps_d * n * cos(omega_r t), a constant offset c*cos(wt)
    # is a pure global phase with zero effect on Floquet quasienergies/states.
    n_shifted = k - ng
    n_op_eig = (evecs.T * n_shifted[None, :]) @ evecs
    # Enforce exact Hermiticity
    n_op_eig = 0.5 * (n_op_eig + n_op_eig.T)
    return evals, evecs, n_op_eig


def coupling_calibration(
    ej_ghz: float = EJ_GHZ,
    ec_ghz: float = EC_GHZ,
    g_ghz: float = G_GHZ,
    n_ch: int = 45,
) -> dict[str, float]:
    """Compute exact 0-1 charge matrix element and g_ch calibration.

    Primary convention: g_01 = g_ch * |<0|n|1>|_{ng=0} == g_ghz so that
    textbook dispersive/Duffing formulas chi_RWA = 2 g^2 alpha / (Delta(Delta-alpha))
    and n_crit = Delta^2 / (4 g^2) match the exact Hamiltonian with identical g_01.
    Also reports the conversion factor n_01^2 to raw H_int = g * n (a + a^dag).
    """
    evals, _, n_op = solve_bare_transmon(ej_ghz, ec_ghz, ng=0.0, n_ch=n_ch, n_levels=10)
    n01 = float(np.abs(n_op[0, 1]))
    n_zpf_harm = float((ej_ghz / (32.0 * ec_ghz)) ** 0.25)
    f01 = float(evals[1] - evals[0])
    f12 = float(evals[2] - evals[1])
    alpha = f12 - f01
    g_ch = g_ghz / n01
    return {
        "f01_ghz": f01,
        "f12_ghz": f12,
        "alpha_ghz": alpha,
        "n01_exact": n01,
        "n_zpf_harmonic": n_zpf_harm,
        "g_ghz": g_ghz,
        "g_ch_ghz": g_ch,
        "raw_nbar_scale_factor": n01**2,
    }


def solve_duffing_model(
    f01_ghz: float,
    alpha_ghz: float,
    n_levels: int = 24,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct Duffing oscillator Hamiltonian H_D/h = f01 b^dag b + (alpha/2) b^dag b^dag b b.

    Charge-like operator scaled to match exact |<0|n|1>| = 1 so coupling prefactor
    is g_ghz directly: n_eff = (b + b^dag) (note i(b^dag - b) is unitarily equivalent
    by phase rotation b -> i b; for cos(omega t) drive and a+a^dag coupling, real
    symmetric (b + b^dag) gives identical spectrum and Floquet physics).
    """
    m = np.arange(n_levels, dtype=np.float64)
    evals_ghz = f01_ghz * m + 0.5 * alpha_ghz * m * (m - 1.0)
    n_eff = np.zeros((n_levels, n_levels), dtype=np.float64)
    for k in range(n_levels - 1):
        val = np.sqrt(k + 1.0)
        n_eff[k, k + 1] = val
        n_eff[k + 1, k] = val
    return evals_ghz, n_eff


def perturbation_dispersive_shifts(
    evals_ghz: np.ndarray,
    n_op: np.ndarray,
    g_ch_ghz: float,
    fr_ghz: np.ndarray,
    include_counter_rotating: bool = True,
) -> dict[str, np.ndarray]:
    """Compute exact 2nd-order perturbation resonator shifts delta f_r^{(j)}, lamb, chi_1.

    Uses scqubits convention:
      lamb = delta f_r^{(0)}  (booked separately)
      chi_1 = delta f_r^{(1)} - delta f_r^{(0)}  (full dispersive pull, chi_0 = 0)
    """
    fr = np.atleast_1d(np.asarray(fr_ghz, dtype=np.float64))
    n_lev = len(evals_ghz)
    n_sq = np.abs(n_op) ** 2

    def shift_for_state(j: int) -> np.ndarray:
        out = np.zeros_like(fr)
        for k in range(n_lev):
            if k == j or n_sq[j, k] == 0.0:
                continue
            ekj = evals_ghz[k] - evals_ghz[j]
            coeff = (g_ch_ghz**2) * n_sq[j, k]
            if include_counter_rotating:
                out += coeff * (1.0 / (fr - ekj) - 1.0 / (fr + ekj))
            else:
                # RWA keeps only excitation-number-conserving denominators
                if k > j:
                    out += coeff / (fr - ekj)
                else:
                    out -= coeff / (fr + ekj)
        return out

    df0 = shift_for_state(0)
    df1 = shift_for_state(1)
    df2 = shift_for_state(2)
    return {
        "lamb_ghz": df0,
        "chi1_ghz": df1 - df0,
        "chi2_ghz": df2 - df0,
        "df0_ghz": df0,
        "df1_ghz": df1,
    }


def floquet_propagator_and_states(
    evals_ghz: np.ndarray,
    v_op: np.ndarray,
    eps_ghz: float,
    fr_ghz: float,
    n_steps: int = 80,
    order: int = 4,
    return_time_avg: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """Compute one-period Floquet propagator U(T, 0) for H(t) = 2*pi*(diag(E) + eps*V*cos(2*pi*f_r*t)).

    Uses pre-diagonalized V = Q diag(lam) Q^T with unitary Yoshida 4th-order (or Strang 2nd-order)
    splitting, ensuring exact machine-precision unitarity and sub-ms runtime.

    Returns:
        quasi_ghz: shape (N,), Floquet quasienergies in (-f_r/2, f_r/2] (GHz).
        modes0: shape (N, N), Floquet eigenstates at t=0 (columns).
        pop_avg: shape (N, N) if return_time_avg else None, where pop_avg[k, alpha]
            is the period-averaged bare-state probability (1/T) int_0^T |<k|phi_alpha(t)>|^2 dt.
    """
    n_dim = len(evals_ghz)
    t_period = 1.0 / fr_ghz  # ns
    dt = t_period / n_steps
    w_r = 2.0 * np.pi * fr_ghz
    e_rad = 2.0 * np.pi * evals_ghz
    eps_rad = 2.0 * np.pi * eps_ghz

    # Pre-diagonalize V once
    v_evals, v_vecs = eigh(v_op)
    v_vecs_t = v_vecs.T

    if order == 4:
        # Yoshida 4th-order symmetric symplectic splitting coefficients
        cbrt2 = 2.0 ** (1.0 / 3.0)
        w1 = 1.0 / (2.0 - cbrt2)
        w0 = -cbrt2 * w1
        c_coeffs = (0.5 * w1, 0.5 * (w1 + w0), 0.5 * (w1 + w0), 0.5 * w1)
        d_coeffs = (w1, w0, w1)
        # Precompute static drift phase factors
        p_c = [np.exp(-1j * c * dt * e_rad) for c in c_coeffs]
        # Relative times of the 3 kicks within each step
        t_kicks = (0.5 * w1 * dt, (w1 + 0.5 * w0) * dt, (1.0 - 0.5 * w1) * dt)
    else:
        p_half = np.exp(-0.5j * dt * e_rad)

    u_cur = np.eye(n_dim, dtype=np.complex128)
    u_traj = np.empty((n_steps, n_dim, n_dim), dtype=np.complex128) if return_time_avg else None

    for s in range(n_steps):
        if return_time_avg:
            u_traj[s] = u_cur
        t0 = s * dt
        if order == 4:
            # 4th-order symmetric split step: exp(-i c0 dt H0) exp(-i d0 dt V(t_k0)) ...
            u_cur = p_c[0][:, None] * u_cur
            for k_idx in range(3):
                f_val = eps_rad * np.cos(w_r * (t0 + t_kicks[k_idx]))
                kick = np.exp(-1j * d_coeffs[k_idx] * dt * f_val * v_evals)
                u_cur = v_vecs @ (kick[:, None] * (v_vecs_t @ u_cur))
                u_cur = p_c[k_idx + 1][:, None] * u_cur
        else:
            t_mid = t0 + 0.5 * dt
            f_val = eps_rad * np.cos(w_r * t_mid)
            kick = np.exp(-1j * dt * f_val * v_evals)
            u_cur = p_half[:, None] * u_cur
            u_cur = v_vecs @ (kick[:, None] * (v_vecs_t @ u_cur))
            u_cur = p_half[:, None] * u_cur

    # Diagonalize unitary Floquet operator U(T, 0) = sum exp(-i 2*pi*eps_alpha*T) |phi><phi|
    # Note: U is unitary to ~1e-14; Schur/eig gives orthonormal eigenvectors.
    eigvals, eigvecs = np.linalg.eig(u_cur)
    # Re-orthonormalize columns in case of near-degeneracy via QR only if needed,
    # or check orthogonality; eigvecs of unitary matrices with distinct phases are orthogonal.
    # Normalize columns
    eigvecs = eigvecs / np.linalg.norm(eigvecs, axis=0, keepdims=True)
    # Quasienergy: exp(-i * 2*pi * eps_ghz * T) = eigval -> eps_ghz = -angle(eigval) / (2*pi*T)
    # Since T = 1/fr_ghz, eps_ghz = -angle(eigval) * fr_ghz / (2*pi) in (-fr/2, fr/2]
    angles = np.angle(eigvals)
    quasi_ghz = -angles * fr_ghz / (2.0 * np.pi)

    if not return_time_avg:
        return quasi_ghz, eigvecs, None

    # Compute period-averaged bare-state probabilities:
    # |phi_alpha(t_s)> = U(t_s, 0) |phi_alpha(0)> (modulo micromotion phase e^{+i eps t_s},
    # which drops out of |<k|phi_alpha(t_s)>|^2!)
    # Trapezoidal / midpoint uniform average over s=0..n_steps-1 is spectrally accurate for periodic functions!
    pop_avg = np.zeros((n_dim, n_dim), dtype=np.float64)
    for s in range(n_steps):
        psi_s = u_traj[s] @ eigvecs
        pop_avg += np.abs(psi_s) ** 2
    pop_avg /= float(n_steps)
    return quasi_ghz, eigvecs, pop_avg


def floquet_sambe_spectrum(
    evals_ghz: np.ndarray,
    v_op: np.ndarray,
    eps_ghz: float,
    fr_ghz: float,
    m_harmonics: int = 8,
) -> tuple[np.ndarray, np.ndarray]:
    """Independent frequency-domain Sambe Floquet solver for cross-checking U(T,0).

    Constructs the Hermitian extended Hamiltonian H_F over enough Fourier harmonics
    [m_min, m_max] to fold all bare levels into the central Brillouin zone (-fr/2, fr/2]
    with at least `m_harmonics` sidebands padding above and below every level:
      (H_F)_{m, m} = diag(evals_ghz) + m * fr_ghz * I
      (H_F)_{m, m+-1} = (eps_ghz / 2) * v_op
    """
    n_dim = len(evals_ghz)
    m_min = -int(np.ceil(np.max(evals_ghz) / fr_ghz)) - m_harmonics
    m_max = -int(np.floor(np.min(evals_ghz) / fr_ghz)) + m_harmonics
    m_vals = list(range(m_min, m_max + 1))
    n_harm = len(m_vals)
    tot = n_dim * n_harm
    hf = np.zeros((tot, tot), dtype=np.float64)
    half_v = 0.5 * eps_ghz * v_op

    for idx_m, m in enumerate(m_vals):
        sl = slice(idx_m * n_dim, (idx_m + 1) * n_dim)
        hf[sl, sl] = np.diag(evals_ghz + m * fr_ghz)
        if idx_m + 1 < n_harm:
            sl_next = slice((idx_m + 1) * n_dim, (idx_m + 2) * n_dim)
            hf[sl, sl_next] = half_v
            hf[sl_next, sl] = half_v

    vals, vecs = eigh(hf)
    # Extract modes in central Brillouin zone (-fr/2, fr/2]
    mask = (vals > -0.5 * fr_ghz) & (vals <= 0.5 * fr_ghz)
    q_bz = vals[mask]
    v_bz = vecs[:, mask]
    # Reconstruct t=0 states |phi_alpha(0)> = sum_m |phi_alpha^{(m)}>
    modes0 = np.zeros((n_dim, v_bz.shape[1]), dtype=np.complex128)
    for idx_m in range(n_harm):
        modes0 += v_bz[idx_m * n_dim : (idx_m + 1) * n_dim, :]
    modes0 /= np.linalg.norm(modes0, axis=0, keepdims=True)
    return q_bz, modes0


def track_floquet_branches(
    evals_ghz: np.ndarray,
    v_op: np.ndarray,
    g_ch_ghz: float,
    fr_ghz: float,
    nbar_grid: np.ndarray,
    n_steps: int = 80,
    order: int = 4,
    tracked_states: tuple[int, ...] = (0, 1),
    n_track_all: int | None = None,
) -> dict[str, np.ndarray]:
    """Track Floquet branches adiabatically along nbar_grid via maximum-overlap assignment.

    Uses Hungarian assignment (global maximum sum of |<phi_prev|phi_cur>|^2) at every
    nbar step, following Dumas et al. (PRX 2024) and `bare_to_dressed_rule=max_overlap_branch_tracking`.
    Also records full quasienergy spectrum (all branches) and time-averaged bare populations
    for the requested `tracked_states`.
    """
    n_dim = len(evals_ghz)
    n_pts = len(nbar_grid)
    if n_track_all is None:
        n_track_all = n_dim

    quasi_tracked = np.zeros((n_pts, n_dim), dtype=np.float64)
    pop_avg_tracked = np.zeros((n_pts, len(tracked_states), n_dim), dtype=np.float64)
    nt_avg_tracked = np.zeros((n_pts, len(tracked_states)), dtype=np.float64)
    step_overlap = np.ones((n_pts, len(tracked_states)), dtype=np.float64)
    min_quasi_gap = np.full((n_pts, len(tracked_states)), np.inf, dtype=np.float64)
    closest_partner = np.full((n_pts, len(tracked_states)), -1, dtype=np.int32)

    k_idx = np.arange(n_dim, dtype=np.float64)
    prev_modes = np.eye(n_dim, dtype=np.complex128)

    for i, nbar in enumerate(nbar_grid):
        eps_ghz = 2.0 * g_ch_ghz * np.sqrt(max(float(nbar), 0.0))
        if nbar == 0.0:
            # Exact analytical Floquet states at zero drive
            # Quasienergy folded into (-fr/2, fr/2]
            q_raw = ((evals_ghz + 0.5 * fr_ghz) % fr_ghz) - 0.5 * fr_ghz
            modes = np.eye(n_dim, dtype=np.complex128)
            pop_avg = np.eye(n_dim, dtype=np.float64)
        else:
            q_raw, modes, pop_avg = floquet_propagator_and_states(
                evals_ghz, v_op, eps_ghz, fr_ghz, n_steps=n_steps, order=order, return_time_avg=True
            )

        # Hungarian max-overlap matching from prev_modes -> modes
        ov_sq = np.abs(prev_modes.conj().T @ modes) ** 2
        row_ind, col_ind = linear_sum_assignment(-ov_sq)
        # Reorder so branch b corresponds to column col_ind[b]
        perm = np.empty(n_dim, dtype=np.int64)
        perm[row_ind] = col_ind

        q_ord = q_raw[perm]
        modes_ord = modes[:, perm]
        pop_ord = pop_avg[:, perm]

        quasi_tracked[i] = q_ord
        for idx_s, s in enumerate(tracked_states):
            pop_avg_tracked[i, idx_s] = pop_ord[:, s]
            nt_avg_tracked[i, idx_s] = float(np.dot(k_idx, pop_ord[:, s]))
            step_overlap[i, idx_s] = float(ov_sq[s, perm[s]])

            # Periodic distance in Brillouin zone (-fr/2, fr/2] to all other branches
            dq = np.abs(q_ord - q_ord[s])
            dq = np.minimum(dq, fr_ghz - dq)
            dq[s] = np.inf
            p_near = int(np.argmin(dq))
            min_quasi_gap[i, idx_s] = float(dq[p_near])
            closest_partner[i, idx_s] = p_near

        prev_modes = modes_ord

    return {
        "nbar_grid": np.asarray(nbar_grid, dtype=np.float64),
        "quasi_ghz": quasi_tracked,
        "pop_avg": pop_avg_tracked,
        "nt_avg": nt_avg_tracked,
        "step_overlap": step_overlap,
        "min_quasi_gap_ghz": min_quasi_gap,
        "closest_partner": closest_partner,
    }


def solve_quantized_transmon_resonator(
    ej_ghz: float,
    ec_ghz: float,
    g_ch_ghz: float,
    fr_ghz: float,
    ng: float,
    n_t: int = 20,
    n_r: int = 90,
    n_ch: int = 40,
    n_max_track: int = 60,
    tracked_states: tuple[int, ...] = (0, 1),
) -> dict[str, np.ndarray]:
    """Exact diagonalization and ladder-operator branch analysis of H_full(n_g).

    H_full / h = H_t(n_g)/h + f_r a^dag a + g_ch n (a + a^dag).

    Branch tracking (Dumas et al. PRX 2024):
      1. Identify |overline{j, 0}> by maximum overlap with bare |j, 0>.
      2. For n = 0 .. n_max_track - 1, construct normalized target
         a^dag |overline{j, n}> / ||a^dag |overline{j, n}>|| and match all
         tracked branches (or full set) by maximum overlap with eigenstates.
    """
    evals_t, _, n_op_t = solve_bare_transmon(ej_ghz, ec_ghz, ng=ng, n_ch=n_ch, n_levels=n_t)

    # Build sparse-structured dense Hamiltonian in product basis |k, m> (index = k * n_r + m)
    dim = n_t * n_r
    h_mat = np.zeros((dim, dim), dtype=np.float64)

    # Diagonal: E_k + m * f_r
    m_arr = np.arange(n_r, dtype=np.float64)
    diag = (evals_t[:, None] + fr_ghz * m_arr[None, :]).ravel()
    np.fill_diagonal(h_mat, diag)

    # Off-diagonal coupling: g_ch * n_{k, k'} * sqrt(m+1) between |k, m> and |k', m+1>
    sqrt_m = np.sqrt(np.arange(1, n_r, dtype=np.float64))
    g_n = g_ch_ghz * n_op_t
    # Vectorized fill of block-tridiagonal-like coupling
    for k1 in range(n_t):
        r0 = k1 * n_r
        for k2 in range(k1, n_t):
            val = g_n[k1, k2]
            if abs(val) < 1e-15:
                continue
            c0 = k2 * n_r
            # <k1, m | H | k2, m+1> = val * sqrt(m+1)
            # <k1, m+1 | H | k2, m> = val * sqrt(m+1)
            idx_m = np.arange(n_r - 1)
            coup = val * sqrt_m
            h_mat[r0 + idx_m, c0 + idx_m + 1] = coup
            h_mat[r0 + idx_m + 1, c0 + idx_m] = coup
            if k2 != k1:
                h_mat[c0 + idx_m + 1, r0 + idx_m] = coup
                h_mat[c0 + idx_m, r0 + idx_m + 1] = coup

    evals, evecs = eigh(h_mat)
    # Reshape evecs to (n_t, n_r, dim) for fast a^dag action and transmon marginal probs
    evecs_3d = evecs.reshape(n_t, n_r, dim)

    n_track = len(tracked_states)
    n_phot_grid = np.arange(n_max_track + 1, dtype=np.int32)
    branch_idx = np.zeros((n_track, n_max_track + 1), dtype=np.int32)
    branch_e = np.zeros((n_track, n_max_track + 1), dtype=np.float64)
    branch_nt = np.zeros((n_track, n_max_track + 1), dtype=np.float64)
    branch_nr = np.zeros((n_track, n_max_track + 1), dtype=np.float64)
    branch_pop_t = np.zeros((n_track, n_max_track + 1, n_t), dtype=np.float64)
    branch_step_ov = np.ones((n_track, n_max_track + 1), dtype=np.float64)
    branch_edge_prob = np.zeros((n_track, n_max_track + 1), dtype=np.float64)

    k_arr = np.arange(n_t, dtype=np.float64)

    # Track each requested bare qubit branch j via Dumas et al. ladder-operator tracking
    # To prevent two branches jumping onto the same eigenstate, track jointly for tracked_states
    used_at_n0: set[int] = set()
    for idx_s, j in enumerate(tracked_states):
        # Overlap with bare |j, 0>
        ov0 = np.abs(evecs_3d[j, 0, :]) ** 2
        if used_at_n0:
            ov0 = ov0.copy()
            for u in used_at_n0:
                ov0[u] = -1.0
        best = int(np.argmax(ov0))
        used_at_n0.add(best)
        branch_idx[idx_s, 0] = best
        branch_step_ov[idx_s, 0] = float(ov0[best])

    for n in range(n_max_track + 1):
        for idx_s in range(n_track):
            eig_i = branch_idx[idx_s, n]
            psi = evecs_3d[:, :, eig_i]
            prob = psi**2
            pop_t = np.sum(prob, axis=1)
            pop_r = np.sum(prob, axis=0)
            branch_e[idx_s, n] = float(evals[eig_i])
            branch_pop_t[idx_s, n] = pop_t
            branch_nt[idx_s, n] = float(np.dot(k_arr, pop_t))
            branch_nr[idx_s, n] = float(np.dot(m_arr, pop_r))
            # Check Fock boundary leakage (top 5 Fock states)
            branch_edge_prob[idx_s, n] = float(np.sum(pop_r[-5:]))

        if n == n_max_track:
            break

        # Advance n -> n + 1 via normalized a^dag |psi>
        targets = np.zeros((n_track, dim), dtype=np.float64)
        for idx_s in range(n_track):
            psi = evecs_3d[:, :, branch_idx[idx_s, n]]
            adag_psi = np.zeros_like(psi)
            adag_psi[:, 1:] = psi[:, :-1] * sqrt_m[None, :]
            norm = np.linalg.norm(adag_psi)
            targets[idx_s] = (adag_psi / norm).ravel()

        ov_mat = (targets @ evecs) ** 2  # shape (n_track, dim)
        # Disallow selecting same state as n or colliding between tracked branches
        for idx_s in range(n_track):
            ov_mat[idx_s, branch_idx[idx_s, n]] = -1.0
        row_ind, col_ind = linear_sum_assignment(-ov_mat)
        for r, c in zip(row_ind, col_ind):
            branch_idx[r, n + 1] = int(c)
            branch_step_ov[r, n + 1] = float(ov_mat[r, c])

    # Dressed resonator transition frequencies f_r^{(j)}(n) = E_{j, n+1} - E_{j, n}
    fr_dressed = np.diff(branch_e, axis=1)  # shape (n_track, n_max_track)

    return {
        "n_phot": n_phot_grid,
        "branch_e_ghz": branch_e,
        "branch_nt": branch_nt,
        "branch_nr": branch_nr,
        "branch_pop_t": branch_pop_t,
        "branch_step_ov": branch_step_ov,
        "branch_edge_prob": branch_edge_prob,
        "fr_dressed_ghz": fr_dressed,
        "evals_t_ghz": evals_t,
    }
