"""Core transmon, Floquet, and quantized circuit-QED physics kernels.

All energies and frequencies are in GHz (E/h, f = omega/(2*pi)); time is in ns.
Angular frequencies satisfy omega = 2*pi*f with hbar = 1.
"""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == true)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

import numpy as np
from scipy.linalg import eigh, eigh_tridiagonal
from scipy.optimize import linear_sum_assignment

# Default physical parameters from Q-01
EJ_DEFAULT_GHZ = 14.0
EC_DEFAULT_GHZ = 0.28
G_DEFAULT_GHZ = 0.10


def available_cpus() -> int:
    """Return the number of CPUs permitted by process affinity."""
    return len(os.sched_getaffinity(0))


def transmon_charge_spectrum(
    n_g: float,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    N_c: int = 40,
    n_levels: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Diagonalize the transmon Hamiltonian in the charge basis.

    H_t / h = 4 E_C (n_hat - n_g)^2 - E_J cos(phi_hat)

    Returns
    -------
    evals : (n_levels,) float64 array
        Eigenenergies E_k / h in GHz, ascending.
    n_op_eig : (n_levels, n_levels) float64 array
        Matrix elements <j | (n_hat - n_g) | k> in the transmon eigenbasis.
        Using (n_hat - n_g) preserves exact gauge periodicity n_g -> n_g + 1
        and reflection symmetry n_g -> -n_g in the coupled circuit Hamiltonian.
        Off-diagonal elements equal <j | n_hat | k>; diagonal elements equal
        (1 / (8 E_C)) * dE_k / dn_g by the Hellmann-Feynman theorem.
    evecs : (2*N_c + 1, n_levels) float64 array
        Charge-basis eigenvectors with deterministic sign convention.
    """
    n_vals = np.arange(-N_c, N_c + 1, dtype=np.float64)
    diag = 4.0 * E_C * (n_vals - n_g) ** 2
    off_diag = np.full(2 * N_c, -0.5 * E_J, dtype=np.float64)

    dim = 2 * N_c + 1
    if n_levels is None or n_levels >= dim:
        evals, evecs = eigh_tridiagonal(diag, off_diag)
        n_levels = dim
    else:
        evals, evecs = eigh_tridiagonal(
            diag, off_diag, select="i", select_range=(0, n_levels - 1)
        )

    # Deterministic phase fix: largest-magnitude component is positive
    idx_max = np.argmax(np.abs(evecs), axis=0)
    signs = np.sign(evecs[idx_max, np.arange(n_levels)])
    signs[signs == 0.0] = 1.0
    evecs = evecs * signs[None, :]

    # Matrix elements of (n_hat - n_g) in eigenbasis
    n_shifted = n_vals - n_g
    n_op_eig = evecs.T @ (n_shifted[:, None] * evecs)
    # Enforce exact symmetry numerically
    n_op_eig = 0.5 * (n_op_eig + n_op_eig.T)
    return evals.astype(np.float64), n_op_eig.astype(np.float64), evecs.astype(np.float64)


def duffing_spectrum(
    f01: float,
    alpha: float,
    n01_abs: float,
    n_levels: int = 35,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct Duffing oscillator Hamiltonian and dipole operator in Fock basis.

    H_Duff / h = f01 * b^dag b + (alpha / 2) * b^dag b^dag b b
    Dipole operator matched to transmon 0-1 matrix element:
    n_Duff = n01_abs * (b + b^dag)
    so g * n_Duff = g01 * (b + b^dag) with g01 = g * n01_abs.
    """
    k = np.arange(n_levels, dtype=np.float64)
    evals = f01 * k + 0.5 * alpha * k * (k - 1.0)
    n_op = np.zeros((n_levels, n_levels), dtype=np.float64)
    sq = np.sqrt(np.arange(1, n_levels, dtype=np.float64)) * n01_abs
    idx = np.arange(n_levels - 1)
    n_op[idx, idx + 1] = sq
    n_op[idx + 1, idx] = sq
    return evals, n_op


def dispersive_shift_perturbative(
    evals: np.ndarray,
    n_op: np.ndarray,
    f_r: float,
    g: float = G_DEFAULT_GHZ,
    include_counter_rotating: bool = True,
) -> tuple[float, float, float]:
    """Compute second-order perturbative resonator shifts chi_0, chi_1, and chi_01 = chi_1 - chi_0.

    Returns (chi_0, chi_1, chi_01) in GHz under scqubits_relative_to_ground_zero
    (chi_01 = f_r^{(1)} - f_r^{(0)}).
    Uses exact second-order Rayleigh-Schrodinger perturbation theory for
    H_int = g * (n_hat - n_g) * (a + a^dag):
      delta_f_r(i) = sum_{j != i} g^2 |n_{ij}|^2 * [ 1/(f_r - f_{ji}) - 1/(f_r + f_{ji}) ]  (if CR included)
    Wait: let's verify sign!
      E^{(2)}_{i, n} = sum_{j != i} g^2 |n_{ij}|^2 * [ n / (E_i - E_j + f_r) + (n+1) / (E_i - E_j - f_r) ]
      So E^{(2)}_{i, n+1} - E^{(2)}_{i, n}
        = sum_{j != i} g^2 |n_{ij}|^2 * [ 1 / (f_r - f_{ji}) - 1 / (f_r + f_{ji}) ]
      where f_{ji} = E_j - E_i.
      Check two-level limit (i=0, j=1, f_{10} = f01, RWA only):
        chi_0 = g01^2 / (f_r - f01) = -g01^2 / (f01 - f_r) = -g01^2 / Delta_01.
      Check i=1, j=0 (f_{01} = -f01):
        RWA term comes from -1/(f_r + f_{01}) = -1/(f_r - f01) = +g01^2 / Delta_01.
        Wait: both terms contribute! Specifically, for i=1, j=0, f_{01} = -f_q:
          1/(f_r - (-f_q)) = 1/(f_r + f_q)  [counter-rotating!]
          -1/(f_r + (-f_q)) = -1/(f_r - f_q) = +1/(f_q - f_r)  [RWA!]
      And for i=1, j=2, f_{21} = f12:
          1/(f_r - f12) = -1/Delta_12 [RWA!]
          -1/(f_r + f12) [counter-rotating!]
      So the single expression 1/(f_r - f_{ji}) - 1/(f_r + f_{ji}) automatically handles
      both RWA and counter-rotating terms cleanly!
    """
    n_lev = len(evals)
    chi_state = np.zeros(2, dtype=np.float64)
    for i in (0, 1):
        total = 0.0
        for j in range(n_lev):
            if j == i:
                continue
            f_ji = evals[j] - evals[i]
            mat2 = (g * n_op[i, j]) ** 2
            if include_counter_rotating:
                total += mat2 * (1.0 / (f_r - f_ji) - 1.0 / (f_r + f_ji))
            else:
                # RWA keeps only the resonant denominator where |f_r - |f_ji|| is small
                if f_ji > 0:
                    total += mat2 / (f_r - f_ji)
                else:
                    total -= mat2 / (f_r + f_ji)
        chi_state[i] = total
    return float(chi_state[0]), float(chi_state[1]), float(chi_state[1] - chi_state[0])


def floquet_propagator_and_modes(
    evals: np.ndarray,
    n_op: np.ndarray,
    f_r: float,
    n_bar: float,
    g: float = G_DEFAULT_GHZ,
    N_t: int = 200,
    return_time_averaged_pops: bool = True,
) -> dict[str, np.ndarray | float]:
    """Compute one-period Floquet propagator U(T), quasienergies, and time-averaged populations.

    Driven Hamiltonian:
      H_Fl(t) / h = diag(evals) + eps_t * cos(2*pi*f_r*t) * n_op
    with eps_t = 2 * g * sqrt(n_bar) (GHz) and period T = 1 / f_r (ns).
    Propagation uses 2nd-order symmetric Strang splitting on N_t uniform slices
    in the diagonalized n_op eigenbasis (1 matmul per slice), and exploits exact
    time-reversal symmetry U(T) = U(T/2)^T U(T/2) when N_t is even and
    return_time_averaged_pops is False (exact 4x matmul reduction).
    """
    n_lev = len(evals)
    T = 1.0 / f_r  # ns
    dt = T / N_t
    eps_t = 2.0 * g * np.sqrt(max(n_bar, 0.0))

    # Diagonalize n_op once: n_op = V @ diag(lam_n) @ V^T
    lam_n, V = eigh(n_op)
    Vt = V.T

    half_bare = np.exp(-1j * np.pi * dt * evals)
    full_bare = half_bare * half_bare
    # Constant bare propagation matrix in n_op eigenbasis: B = V^T @ diag(full_bare) @ V
    B = Vt @ (full_bare[:, None] * V)

    t_mid = (np.arange(N_t, dtype=np.float64) + 0.5) * dt
    drive_vals = eps_t * np.cos(2.0 * np.pi * f_r * t_mid)

    if not return_time_averaged_pops and (N_t % 2 == 0):
        # Exact half-period propagation + time-reversal symmetry: U(T) = U_half^T @ U_half
        n_half = N_t // 2
        W = Vt * half_bare[None, :]
        for m in range(n_half - 1):
            drive_phase = np.exp(-1j * 2.0 * np.pi * dt * drive_vals[m] * lam_n)
            W = B @ (drive_phase[:, None] * W)
        drive_phase_last = np.exp(-1j * 2.0 * np.pi * dt * drive_vals[n_half - 1] * lam_n)
        W = drive_phase_last[:, None] * W
        U_half = half_bare[:, None] * (V @ W)
        U = U_half.T @ U_half
        W_hist = None
    else:
        W = Vt * half_bare[None, :]
        W_hist = np.empty((N_t, n_lev, n_lev), dtype=np.complex128) if return_time_averaged_pops else None
        for m in range(N_t):
            drive_phase = np.exp(-1j * 2.0 * np.pi * dt * drive_vals[m] * lam_n)
            W_after = drive_phase[:, None] * W
            if W_hist is not None:
                W_hist[m] = W_after
            if m < N_t - 1:
                W = B @ W_after
            else:
                W = W_after
        U = half_bare[:, None] * (V @ W)

    eigvals, eigvecs = np.linalg.eig(U)
    norms = np.linalg.norm(eigvecs, axis=0)
    eigvecs = eigvecs / norms[None, :]

    quasi_E = -np.angle(eigvals) * (f_r / (2.0 * np.pi))
    order = np.argsort(quasi_E)
    quasi_E = quasi_E[order]
    eigvecs = eigvecs[:, order]

    unitarity_err = float(np.linalg.norm(U.conj().T @ U - np.eye(n_lev), ord=np.inf))

    res: dict[str, np.ndarray | float] = {
        "quasi_E": quasi_E.astype(np.float64),
        "modes_t0": eigvecs.astype(np.complex128),
        "unitarity_err": unitarity_err,
    }

    if W_hist is not None:
        # At slice m, U(t_{m+1}) = diag(half_bare) @ V @ W_hist[m]
        # Since |half_bare| == 1, |U(t_{m+1}) @ eigvecs|^2 == |V @ (W_hist[m] @ eigvecs)|^2
        P_avg = np.zeros((n_lev, n_lev), dtype=np.float64)
        for m in range(N_t):
            psi_m = V @ (W_hist[m] @ eigvecs)
            P_avg += psi_m.real ** 2 + psi_m.imag ** 2
        P_avg /= N_t
        res["P_avg"] = P_avg
        k_idx = np.arange(n_lev, dtype=np.float64)
        res["N_t_avg"] = k_idx @ P_avg

    return res


def track_floquet_branches(
    evals: np.ndarray,
    n_op: np.ndarray,
    f_r: float,
    n_bar_grid: np.ndarray,
    g: float = G_DEFAULT_GHZ,
    N_t: int = 200,
    track_states: tuple[int, ...] = (0, 1),
) -> dict[str, np.ndarray]:
    """Track Floquet branches continuously from n_bar = 0 using max-overlap assignment."""
    n_lev = len(evals)
    n_steps = len(n_bar_grid)
    n_track = len(track_states)

    lam_n, V = eigh(n_op)
    Vt = V.T
    T = 1.0 / f_r
    dt = T / N_t
    half_bare = np.exp(-1j * np.pi * dt * evals)
    full_bare = half_bare * half_bare
    B = Vt @ (full_bare[:, None] * V)
    W0 = Vt * half_bare[None, :]

    t_mid = (np.arange(N_t, dtype=np.float64) + 0.5) * dt
    cos_vals = np.cos(2.0 * np.pi * f_r * t_mid)

    all_quasi_E = np.empty((n_steps, n_lev), dtype=np.float64)
    tracked_quasi_E = np.empty((n_steps, n_track), dtype=np.float64)
    tracked_P_avg = np.empty((n_steps, n_track, n_lev), dtype=np.float64)
    tracked_Nt = np.empty((n_steps, n_track), dtype=np.float64)
    tracked_overlap = np.empty((n_steps, n_track), dtype=np.float64)
    tracked_idx = np.empty((n_steps, n_track), dtype=np.int64)
    max_unitarity_err = 0.0

    prev_modes = np.eye(n_lev, dtype=np.complex128)
    k_idx = np.arange(n_lev, dtype=np.float64)

    for s_idx, n_bar in enumerate(n_bar_grid):
        eps_t = 2.0 * g * np.sqrt(max(float(n_bar), 0.0))
        W = W0.copy()
        W_hist = np.empty((N_t, n_lev, n_lev), dtype=np.complex128)
        for m in range(N_t):
            drive_phase = np.exp(-1j * 2.0 * np.pi * dt * (eps_t * cos_vals[m]) * lam_n)
            W_after = drive_phase[:, None] * W
            W_hist[m] = W_after
            if m < N_t - 1:
                W = B @ W_after
            else:
                W = W_after
        U = half_bare[:, None] * (V @ W)

        u_err = float(np.linalg.norm(U.conj().T @ U - np.eye(n_lev), ord=np.inf))
        if u_err > max_unitarity_err:
            max_unitarity_err = u_err

        eigvals, eigvecs = np.linalg.eig(U)
        eigvecs = eigvecs / np.linalg.norm(eigvecs, axis=0)[None, :]
        quasi_E = -np.angle(eigvals) * (f_r / (2.0 * np.pi))
        order = np.argsort(quasi_E)
        quasi_E = quasi_E[order]
        eigvecs = eigvecs[:, order]
        all_quasi_E[s_idx] = quasi_E

        ov = np.abs(prev_modes.conj().T @ eigvecs) ** 2
        row_ind, col_ind = linear_sum_assignment(-ov)
        matched_modes = eigvecs[:, col_ind]
        matched_quasi_E = quasi_E[col_ind]
        matched_ov = ov[row_ind, col_ind]

        sub_modes = matched_modes[:, list(track_states)]
        P_sub = np.zeros((n_lev, n_track), dtype=np.float64)
        for m in range(N_t):
            psi_m = V @ (W_hist[m] @ sub_modes)
            P_sub += psi_m.real ** 2 + psi_m.imag ** 2
        P_sub /= N_t

        for ti, st in enumerate(track_states):
            tracked_quasi_E[s_idx, ti] = matched_quasi_E[st]
            tracked_P_avg[s_idx, ti, :] = P_sub[:, ti]
            tracked_Nt[s_idx, ti] = float(k_idx @ P_sub[:, ti])
            tracked_overlap[s_idx, ti] = float(matched_ov[st])
            tracked_idx[s_idx, ti] = int(col_ind[st])

        prev_modes = matched_modes

    return {
        "all_quasi_E": all_quasi_E,
        "tracked_quasi_E": tracked_quasi_E,
        "tracked_P_avg": tracked_P_avg,
        "tracked_Nt": tracked_Nt,
        "tracked_overlap": tracked_overlap,
        "tracked_idx": tracked_idx,
        "max_unitarity_err": np.array([max_unitarity_err], dtype=np.float64),
    }


def _wrap_quasi_diff(diff: np.ndarray | float, f_r: float) -> np.ndarray | float:
    """Wrap quasienergy difference into [-f_r/2, f_r/2)."""
    return ((diff + 0.5 * f_r) % f_r) - 0.5 * f_r


def _floquet_at_ng(
    n_g: float,
    f_r: float,
    n_bar: float,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    g: float = G_DEFAULT_GHZ,
    N_c: int = 35,
    N_lev: int = 24,
    N_t: int = 200,
    compute_P_avg: bool = False,
) -> dict[str, np.ndarray]:
    """Compute Floquet quasienergies and charge-basis modes at a single (n_g, f_r, n_bar)."""
    evals, n_op, evecs_chg = transmon_charge_spectrum(n_g, E_J, E_C, N_c, N_lev)
    res = floquet_propagator_and_modes(
        evals, n_op, f_r, n_bar, g=g, N_t=N_t, return_time_averaged_pops=compute_P_avg
    )
    modes_chg = evecs_chg @ res["modes_t0"]
    out: dict[str, np.ndarray] = {
        "evals": evals,
        "quasi_E": res["quasi_E"],
        "modes_t0": res["modes_t0"],
        "modes_chg": modes_chg,
    }
    if compute_P_avg:
        out["P_avg"] = res["P_avg"]
        out["N_t_avg"] = res["N_t_avg"]
    return out


def detect_floquet_crossings_ng(
    f_r: float,
    n_bar: float,
    n_g_grid: np.ndarray,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    g: float = G_DEFAULT_GHZ,
    N_c: int = 35,
    N_lev: int = 24,
    N_t: int = 200,
    eval_pops_gap_threshold_MHz: float = 0.05,
) -> dict[str, object]:
    """Deterministically detect and bisect ALL Floquet avoided crossings for j in {0, 1} on n_g in [0, 0.5].

    Uses local bare-state weights |<j(n_g)|phi_alpha(0)>|^2 (exact zero n_g-gauge drift)
    to identify the |0> and |1> branches at every n_g, and gauge-invariant charge-basis overlaps
    between adjacent n_g steps for global Hungarian mode matching.
    Detects:
      1. Every diabatic sign change of wrapped (eps_beta - eps_j) across zero on [g_m, g_{m+1}].
      2. Every adiabatic branch swap where the dominant |j> mode switches across [g_m, g_{m+1}].
      3. Every broad interior dip where max_alpha |<j(n_g)|phi_alpha(0)>|^2 < 0.85 * median.
    Refines each bracket via bounded Brent minimization on the 2D-subspace projected gap.
    """
    from scipy.optimize import minimize_scalar

    M = len(n_g_grid)
    states = [
        _floquet_at_ng(float(ng), f_r, n_bar, E_J, E_C, g, N_c, N_lev, N_t, compute_P_avg=False)
        for ng in n_g_grid
    ]

    # Identify computational branches j in {0, 1} at every grid point using local bare weights
    # |<j(n_g)|phi_alpha(0)>|^2 (zero charge-displacement drift across n_g in [0, 0.5]!).
    p_bare = np.empty((M, 2, N_lev), dtype=np.float64)
    comp_idx = np.empty((M, 2), dtype=np.int64)
    p_comp_max = np.empty((M, 2), dtype=np.float64)
    for m in range(M):
        m0 = states[m]["modes_t0"]
        p0 = m0[0].real ** 2 + m0[0].imag ** 2
        p1 = m0[1].real ** 2 + m0[1].imag ** 2
        p_bare[m, 0] = p0
        p_bare[m, 1] = p1
        i0 = int(np.argmax(p0))
        p1_masked = p1.copy()
        p1_masked[i0] = -1.0
        i1 = int(np.argmax(p1_masked))
        comp_idx[m, 0] = i0
        comp_idx[m, 1] = i1
        p_comp_max[m, 0] = float(p0[i0])
        p_comp_max[m, 1] = float(p1[i1])

    p_base = np.median(p_comp_max, axis=0)  # off-resonant bare-|j> weight at this (f_r, n_bar)

    brackets: list[tuple[int, float, float, np.ndarray, np.ndarray]] = []

    for m in range(M - 1):
        ov_step = np.abs(states[m]["modes_chg"].conj().T @ states[m + 1]["modes_chg"]) ** 2
        _, col_match = linear_sum_assignment(-ov_step)

        qE_m = states[m]["quasi_E"]
        qE_mp1 = states[m + 1]["quasi_E"]

        for j in (0, 1):
            a_j = int(comp_idx[m, j])
            b_j = int(col_match[a_j])

            # Trigger 1: Diabatic sign change of wrapped (eps_beta - eps_j) across zero
            for a_intr in range(N_lev):
                if a_intr == a_j:
                    continue
                b_intr = int(col_match[a_intr])
                d0 = float(_wrap_quasi_diff(qE_m[a_intr] - qE_m[a_j], f_r))
                d1 = float(_wrap_quasi_diff(qE_mp1[b_intr] - qE_mp1[b_j], f_r))
                if d0 * d1 <= 0.0 and abs(d0) < 0.25 * f_r and abs(d1) < 0.25 * f_r:
                    vec_j = states[m]["modes_chg"][:, a_j]
                    vec_intr = states[m]["modes_chg"][:, a_intr]
                    brackets.append((j, float(n_g_grid[m]), float(n_g_grid[m + 1]), vec_j, vec_intr))

            # Trigger 2: Adiabatic swap of dominant |j> mode across the step
            a_j_next = int(comp_idx[m + 1, j])
            if a_j_next != b_j:
                inv_match = int(np.where(col_match == a_j_next)[0][0])
                vec_j = states[m]["modes_chg"][:, a_j]
                vec_intr = states[m]["modes_chg"][:, inv_match]
                ng_lo = float(n_g_grid[max(0, m - 1)])
                ng_hi = float(n_g_grid[min(M - 1, m + 2)])
                brackets.append((j, ng_lo, ng_hi, vec_j, vec_intr))

    # Trigger 3: Broad interior/boundary hybridization dip (p_comp_max < 0.85 * p_base)
    for j in (0, 1):
        for m in range(M):
            if p_comp_max[m, j] < 0.85 * p_base[j]:
                is_local_min = True
                if m > 0 and p_comp_max[m - 1, j] < p_comp_max[m, j]:
                    is_local_min = False
                if m < M - 1 and p_comp_max[m + 1, j] < p_comp_max[m, j]:
                    is_local_min = False
                if is_local_min:
                    top2 = np.argsort(p_bare[m, j])[-2:]
                    vec_j = states[m]["modes_chg"][:, int(top2[1])]
                    vec_intr = states[m]["modes_chg"][:, int(top2[0])]
                    ng_lo = float(n_g_grid[max(0, m - 1)])
                    ng_hi = float(n_g_grid[min(M - 1, m + 1)])
                    brackets.append((j, ng_lo, ng_hi, vec_j, vec_intr))

    # Refine each bracket via bounded Brent minimization on the 2D-subspace projected gap
    raw_hits: list[dict[str, object]] = []
    for j, ng_lo, ng_hi, vec_j, vec_intr in brackets:
        q1 = vec_j / np.linalg.norm(vec_j)
        q2 = vec_intr - np.vdot(q1, vec_intr) * q1
        nrm2 = np.linalg.norm(q2)
        if nrm2 < 1e-10:
            continue
        q2 = q2 / nrm2
        Q = np.column_stack([q1, q2])

        def gap_objective(ng_val: float) -> float:
            st = _floquet_at_ng(float(ng_val), f_r, n_bar, E_J, E_C, g, N_c, N_lev, N_t, compute_P_avg=False)
            proj = np.sum(np.abs(Q.conj().T @ st["modes_chg"]) ** 2, axis=0)
            top2 = np.argpartition(proj, -2)[-2:]
            return abs(float(_wrap_quasi_diff(st["quasi_E"][top2[0]] - st["quasi_E"][top2[1]], f_r)))

        opt = minimize_scalar(
            gap_objective,
            bounds=(ng_lo, ng_hi),
            method="bounded",
            options={"xatol": 1e-8, "maxiter": 25},
        )
        ng_star = float(opt.x)
        gap_GHz = float(opt.fun)

        # Deduplicate hits for same branch within 2e-4 in n_g before computing period-averaged pops
        merged = False
        for h in raw_hits:
            if h["branch"] == j and abs(h["n_g_star"] - ng_star) < 2e-4:
                if gap_GHz < h["gap_GHz"]:
                    h["n_g_star"] = ng_star
                    h["gap_GHz"] = gap_GHz
                    h["Q"] = Q
                merged = True
                break
        if not merged:
            raw_hits.append({"branch": int(j), "n_g_star": ng_star, "gap_GHz": gap_GHz, "Q": Q})

    # Sort hits by branch and gap descending; evaluate period-averaged populations for all
    # hits with gap >= eval_pops_gap_threshold_MHz OR top-2 hits per branch (even sub-threshold!)
    raw_hits.sort(key=lambda h: (h["branch"], -h["gap_GHz"]))
    crossings: list[dict[str, float | int]] = []
    counts_by_branch = {0: 0, 1: 0}

    for h in raw_hits:
        j = int(h["branch"])
        ng_star = float(h["n_g_star"])
        gap_GHz = float(h["gap_GHz"])
        gap_MHz = gap_GHz * 1e3
        Q = h["Q"]

        need_pops = (gap_MHz >= eval_pops_gap_threshold_MHz) or (counts_by_branch[j] < 2)
        if need_pops:
            st_star = _floquet_at_ng(ng_star, f_r, n_bar, E_J, E_C, g, N_c, N_lev, N_t, compute_P_avg=True)
            proj = np.sum(np.abs(Q.conj().T @ st_star["modes_chg"]) ** 2, axis=0)
            top2 = np.argpartition(proj, -2)[-2:]
            a0, a1 = int(top2[0]), int(top2[1])
            P_a0 = st_star["P_avg"][:, a0]
            P_a1 = st_star["P_avg"][:, a1]
            if P_a0[j] >= P_a1[j]:
                P_comp, P_intr = P_a0, P_a1
                Nt_comp, Nt_intr = float(st_star["N_t_avg"][a0]), float(st_star["N_t_avg"][a1])
            else:
                P_comp, P_intr = P_a1, P_a0
                Nt_comp, Nt_intr = float(st_star["N_t_avg"][a1]), float(st_star["N_t_avg"][a0])

            # Reject spurious non-crossing huge-gap candidates (where doublet never hybridized)
            if gap_GHz > 0.30 and P_intr[j] < 0.15 * P_comp[j]:
                continue

            P_intr_ex = P_intr.copy()
            P_intr_ex[j] = 0.0
            k_dom = int(np.argmax(P_intr_ex))
            counts_by_branch[j] += 1
            crossings.append(
                {
                    "branch": j,
                    "n_g_star": ng_star,
                    "gap_GHz": gap_GHz,
                    "gap_MHz": gap_MHz,
                    "k_dom": k_dom,
                    "Nt_comp": Nt_comp,
                    "Nt_intr": Nt_intr,
                    "P_j_comp": float(P_comp[j]),
                    "P_j_intr": float(P_intr[j]),
                    "Pge3_comp": float(np.sum(P_comp[3:])),
                    "Pge3_intr": float(np.sum(P_intr[3:])),
                    "infid_comp": float(1.0 - P_comp[j]),
                }
            )
        else:
            crossings.append(
                {
                    "branch": j,
                    "n_g_star": ng_star,
                    "gap_GHz": gap_GHz,
                    "gap_MHz": gap_MHz,
                    "k_dom": -1,
                    "Nt_comp": float("nan"),
                    "Nt_intr": float("nan"),
                    "P_j_comp": float("nan"),
                    "P_j_intr": float("nan"),
                    "Pge3_comp": float("nan"),
                    "Pge3_intr": float("nan"),
                    "infid_comp": float("nan"),
                }
            )

    crossings.sort(key=lambda c: (c["branch"], -c["gap_MHz"]))
    return {
        "f_r": float(f_r),
        "n_bar": float(n_bar),
        "crossings": crossings,
        "min_bare_weight_0": float(np.min(p_comp_max[:, 0])),
        "min_bare_weight_1": float(np.min(p_comp_max[:, 1])),
        "median_bare_weight_0": float(p_base[0]),
        "median_bare_weight_1": float(p_base[1]),
    }


def save_hdf5_with_scales(
    path: str,
    axes: dict[str, np.ndarray],
    datasets: dict[str, tuple[np.ndarray, list[str]]],
    attrs: dict[str, object] | None = None,
) -> None:
    """Save float64 HDF5 file with explicit dimension scales AND axis_datasets metadata."""
    import h5py

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with h5py.File(path, "w") as f:
        if attrs:
            for k, v in attrs.items():
                f.attrs[k] = v
        ax_grp = f.create_group("axes")
        scale_handles = {}
        for name, arr in axes.items():
            arr64 = np.asarray(arr, dtype=np.float64)
            ds = ax_grp.create_dataset(name, data=arr64)
            ds.make_scale(name)
            scale_handles[name] = ds

        res_grp = f.create_group("results")
        for name, (arr, ax_names) in datasets.items():
            arr_np = np.asarray(arr)
            if np.issubdtype(arr_np.dtype, np.floating):
                arr_np = arr_np.astype(np.float64)
            elif np.issubdtype(arr_np.dtype, np.integer):
                arr_np = arr_np.astype(np.int64)
            ds = res_grp.create_dataset(name, data=arr_np)
            ds.attrs["axis_datasets"] = [f"axes/{a}" for a in ax_names]
            for dim_i, ax_name in enumerate(ax_names):
                ds.dims[dim_i].label = ax_name
                ds.dims[dim_i].attach_scale(scale_handles[ax_name])
