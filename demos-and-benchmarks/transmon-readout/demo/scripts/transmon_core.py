"""Core numerical routines for fixed-frequency transmon dispersive readout analysis.

Conventions follow ``lemmata/conventions.yaml`` (hbar = 1, frequencies/energies in GHz,
time in ns, Fourier sign exp(-i*omega*t), angular frequency 2*pi*f).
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

from __future__ import annotations

import numpy as np
from scipy import linalg, optimize, sparse
from scipy.sparse.linalg import eigsh

TWO_PI = 2.0 * np.pi
# Suzuki 4th-order symmetric composition factor for time-dependent Hamiltonians.
SUZUKI_P4 = 1.0 / (2.0 - 2.0 ** (1.0 / 3.0))


def solve_bare_transmon(
    ej_ghz: float,
    ec_ghz: float,
    ng: float,
    n_charge: int = 35,
    n_levels: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Diagonalize H_t / h = 4 E_C (n - n_g)^2 - E_J cos(phi) in the charge basis.

    Returns
    -------
    evals : (n_levels,) float64
        Bare eigenenergies in GHz.
    evecs : (2*n_charge+1, n_levels) float64
        Eigenvectors in the charge basis m = -n_charge .. +n_charge.
    n_mat : (n_levels, n_levels) float64
        Charge operator matrix <j| n |k> in the bare eigenbasis.
    n_eff_mat : (n_levels, n_levels) float64
        Gauge-invariant displaced charge operator <j| (n - n_g) |k>.
    """
    m = np.arange(-n_charge, n_charge + 1, dtype=np.float64)
    dim = m.size
    diag = 4.0 * ec_ghz * (m - ng) ** 2
    off = np.full(dim - 1, -0.5 * ej_ghz, dtype=np.float64)

    evals_all, evecs_all = linalg.eigh_tridiagonal(diag, off)
    if n_levels is None:
        n_levels = dim
    evals = evals_all[:n_levels].astype(np.float64, copy=True)
    evecs = evecs_all[:, :n_levels].astype(np.float64, copy=True)

    # Deterministic phase (sign) convention: largest-magnitude component positive.
    idx_max = np.argmax(np.abs(evecs), axis=0)
    signs = np.sign(evecs[idx_max, np.arange(n_levels)])
    signs[signs == 0.0] = 1.0
    evecs *= signs[None, :]

    n_mat = evecs.T @ (m[:, None] * evecs)
    n_mat = 0.5 * (n_mat + n_mat.T)
    n_eff_mat = n_mat - ng * np.eye(n_levels, dtype=np.float64)
    return evals, evecs, n_mat, n_eff_mat


def coupling_charge_coeff(
    ej_ghz: float,
    ec_ghz: float,
    g01_ghz: float,
    n_charge: int = 40,
) -> tuple[float, float, float, float]:
    """Return (g_ch_ghz, n01, omega01_ghz, alpha_ghz) normalized so g_ch * |<0|n|1>| = g01."""
    evals, _, n_mat, _ = solve_bare_transmon(ej_ghz, ec_ghz, ng=0.0, n_charge=n_charge, n_levels=5)
    n01 = float(abs(n_mat[0, 1]))
    g_ch_ghz = float(g01_ghz / n01)
    omega01_ghz = float(evals[1] - evals[0])
    alpha_ghz = float((evals[2] - evals[1]) - (evals[1] - evals[0]))
    return g_ch_ghz, n01, omega01_ghz, alpha_ghz


def solve_duffing_bare(
    omega01_ghz: float,
    alpha_ghz: float,
    n_levels: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return bare Duffing energies (GHz) and coupling operator (b + b^dagger)."""
    j = np.arange(n_levels, dtype=np.float64)
    evals = j * omega01_ghz + 0.5 * alpha_ghz * j * (j - 1.0)
    off = np.sqrt(np.arange(1, n_levels, dtype=np.float64))
    x_mat = np.diag(off, 1) + np.diag(off, -1)
    return evals, x_mat


def exact_second_order_shifts(
    evals_ghz: np.ndarray,
    n_eff_mat: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
) -> dict[str, float]:
    """Compute exact 2nd-order Lamb shift and dispersive shift chi(0) with and without RWA.

    Under chi_convention = scqubits_relative_to_ground_zero:
      chi_full = (E_{1,1} - E_{1,0}) - (E_{0,1} - E_{0,0})
      lamb_0   = (E_{0,1} - E_{0,0}) - omega_r
    """
    n_lev = evals_ghz.size

    def shift_rwa(j: int) -> tuple[float, float]:
        # Returns (coefficient of n in delta E_{j,n}, n=0 vacuum term delta E_{j,0})
        # E_{j,n} - E_{k,n-1} = E_j - E_k + omega_r  (absorption: k connected with factor n)
        # E_{j,n} - E_{k,n+1} = E_j - E_k - omega_r  (emission: k connected with factor n+1)
        slope = 0.0
        vac = 0.0
        for k in range(n_lev):
            if k == j:
                continue
            g2 = (g_ch_ghz * n_eff_mat[j, k]) ** 2
            ejk = evals_ghz[j] - evals_ghz[k]
            if k > j:
                # |j, n> <-> |k, n-1> is RWA (energy diff ejk + omega_r)
                slope += g2 / (ejk + omega_r_ghz)
            else:
                # |j, n> <-> |k, n+1> is RWA (energy diff ejk - omega_r)
                slope += g2 / (ejk - omega_r_ghz)
                vac += g2 / (ejk - omega_r_ghz)
        return slope, vac

    def shift_full(j: int) -> tuple[float, float]:
        # Full Rabi coupling includes both RWA and counter-rotating terms
        slope = 0.0
        vac = 0.0
        for k in range(n_lev):
            if k == j:
                continue
            g2 = (g_ch_ghz * n_eff_mat[j, k]) ** 2
            ejk = evals_ghz[j] - evals_ghz[k]
            # |j,n> <-> |k, n-1> (factor n)
            slope += g2 / (ejk + omega_r_ghz)
            # |j,n> <-> |k, n+1> (factor n+1)
            slope += g2 / (ejk - omega_r_ghz)
            vac += g2 / (ejk - omega_r_ghz)
        return slope, vac

    s0_rwa, _ = shift_rwa(0)
    s1_rwa, _ = shift_rwa(1)
    s0_full, _ = shift_full(0)
    s1_full, _ = shift_full(1)

    return {
        "lamb_rwa_ghz": float(s0_rwa),
        "chi_rwa_multilevel_ghz": float(s1_rwa - s0_rwa),
        "lamb_full_ghz": float(s0_full),
        "chi_full_multilevel_ghz": float(s1_full - s0_full),
    }


def floquet_propagators_batch(
    evals_ghz: np.ndarray,
    op_mat: np.ndarray,
    omega_r_ghz: float,
    eps_ghz_list: np.ndarray,
    n_steps: int = 128,
    order: int = 4,
    return_modes_and_avg: bool = True,
    compute_avg: bool = True,
) -> dict[str, np.ndarray]:
    """Compute Floquet one-period propagators for H(t)/h = diag(E) + eps*cos(2*pi*f_r*t)*op.

    Uses exact unitary Strang (order=2) or Suzuki 4th-order time-dependent splitting (order=4).
    All energies and eps are in GHz; time is in ns with H_ang = 2*pi*H_ghz.
    """
    eps_arr = np.atleast_1d(np.asarray(eps_ghz_list, dtype=np.float64))
    n_batch = eps_arr.size
    n_t = evals_ghz.size
    period_ns = 1.0 / omega_r_ghz
    dt = period_ns / n_steps

    # Diagonalize the Hermitian drive operator once: op_mat = V diag(lam) V^T
    lam, v_mat = linalg.eigh(op_mat)
    vt_mat = v_mat.T

    # Shift bare energies by E_0 (adds global phase only; preserves quasienergy differences
    # modulo omega_r and keeps rotation angles smaller for high numerical accuracy).
    e0 = float(evals_ghz[0])
    e_rel = evals_ghz - e0

    if order == 2:
        # Strang splitting: exp(-i D dt/2) V exp(-i f(t_mid) lam dt) V^T exp(-i D dt/2)
        d_half = np.exp(-1j * TWO_PI * e_rel * (0.5 * dt))
        d_full = np.exp(-1j * TWO_PI * e_rel * dt)
        a_mat = vt_mat @ (d_full[:, None] * v_mat)  # V^T exp(-i D dt) V
        t_mids = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
        cos_vals = np.cos(TWO_PI * omega_r_ghz * t_mids)

        # Propagate in V-basis, then conjugate back at edges.
        u_v = np.broadcast_to(np.eye(n_t, dtype=np.complex128), (n_batch, n_t, n_t)).copy()
        for k in range(n_steps):
            phases = np.exp(-1j * TWO_PI * (eps_arr[:, None] * cos_vals[k] * dt) * lam[None, :])
            if k == 0:
                u_v = phases[:, :, None] * u_v
            else:
                u_v = phases[:, :, None] * np.matmul(a_mat[None, :, :], u_v)
        # Apply edge half-steps: exp(-i D dt/2) V u_v V^T exp(-i D dt/2)
        left = d_half[:, None] * v_mat
        right = vt_mat * d_half[None, :]
        u_batch = np.matmul(left[None, :, :], np.matmul(u_v, right[None, :, :]))
    elif order == 4:
        p = SUZUKI_P4
        q = 1.0 - 2.0 * p
        sub_h = (p * dt, q * dt, p * dt)
        sub_offsets = (0.5 * p * dt, 0.5 * dt, (1.0 - 0.5 * p) * dt)

        # Precompute static half-step and merged-step propagators in V-basis
        d_p_half = np.exp(-1j * TWO_PI * e_rel * (0.5 * p * dt))
        d_pq = np.exp(-1j * TWO_PI * e_rel * (0.5 * (p + q) * dt))
        d_pp = np.exp(-1j * TWO_PI * e_rel * (p * dt))

        a_pq = vt_mat @ (d_pq[:, None] * v_mat)
        a_pp = vt_mat @ (d_pp[:, None] * v_mat)

        t_starts = np.arange(n_steps, dtype=np.float64) * dt
        u_v = np.broadcast_to(np.eye(n_t, dtype=np.complex128), (n_batch, n_t, n_t)).copy()

        for k in range(n_steps):
            t0 = t_starts[k]
            c0 = np.cos(TWO_PI * omega_r_ghz * (t0 + sub_offsets[0]))
            c1 = np.cos(TWO_PI * omega_r_ghz * (t0 + sub_offsets[1]))
            c2 = np.cos(TWO_PI * omega_r_ghz * (t0 + sub_offsets[2]))

            ph0 = np.exp(-1j * TWO_PI * (eps_arr[:, None] * c0 * sub_h[0]) * lam[None, :])
            ph1 = np.exp(-1j * TWO_PI * (eps_arr[:, None] * c1 * sub_h[1]) * lam[None, :])
            ph2 = np.exp(-1j * TWO_PI * (eps_arr[:, None] * c2 * sub_h[2]) * lam[None, :])

            if k == 0:
                u_v = ph0[:, :, None] * u_v
            else:
                u_v = ph0[:, :, None] * np.matmul(a_pp[None, :, :], u_v)
            u_v = ph1[:, :, None] * np.matmul(a_pq[None, :, :], u_v)
            u_v = ph2[:, :, None] * np.matmul(a_pq[None, :, :], u_v)

        left = d_p_half[:, None] * v_mat
        right = vt_mat * d_p_half[None, :]
        u_batch = np.matmul(left[None, :, :], np.matmul(u_v, right[None, :, :]))
    else:
        raise ValueError(f"Unsupported splitting order: {order}")

    # Verify unitarity max deviation across batch
    ident = np.eye(n_t, dtype=np.complex128)[None, :, :]
    unitarity_err = float(
        np.max(np.abs(np.matmul(np.conj(np.swapaxes(u_batch, -1, -2)), u_batch) - ident))
    )

    out: dict[str, np.ndarray | float] = {
        "U": u_batch,
        "unitarity_err": unitarity_err,
    }
    if not return_modes_and_avg:
        return out

    # Eigendecompose each unitary U(T, 0): eigenvalue = exp(-i * 2*pi * eps_q * T)
    # Since T = 1/omega_r, -angle(eig)/(2*pi) * omega_r in (-omega_r/2, omega_r/2].
    quasienergies = np.empty((n_batch, n_t), dtype=np.float64)
    modes = np.empty((n_batch, n_t, n_t), dtype=np.complex128)
    for b in range(n_batch):
        w, vecs = linalg.eig(u_batch[b])
        # Orthonormalize degenerate/nearly-degenerate eigenvectors cleanly via polar/QR if needed
        # For distinct eigenvalues of a unitary matrix, eigenvectors are already orthogonal.
        # Sort by quasienergy in (-omega_r/2, omega_r/2].
        q_en = -np.angle(w) / TWO_PI * omega_r_ghz
        order_idx = np.argsort(q_en)
        quasienergies[b] = q_en[order_idx]
        v_sorted = vecs[:, order_idx]
        # Normalize columns
        norms = np.linalg.norm(v_sorted, axis=0, keepdims=True)
        modes[b] = v_sorted / norms

    out["quasienergies"] = quasienergies
    out["modes"] = modes
    if not compute_avg:
        return out

    # Compute period-averaged bare populations by propagating Floquet modes through 1 period
    # using Strang substeps (32-64 samples per period gives <1e-6 accuracy on smooth averages).
    n_avg = min(n_steps, 64)
    dt_avg = period_ns / n_avg
    d_avg_half = np.exp(-1j * TWO_PI * e_rel * (0.5 * dt_avg))
    t_avg_mids = (np.arange(n_avg, dtype=np.float64) + 0.5) * dt_avg
    cos_avg = np.cos(TWO_PI * omega_r_ghz * t_avg_mids)

    psi = modes.copy()  # (n_batch, n_t_bare, n_modes)
    avg_pop = np.zeros((n_batch, n_t, n_t), dtype=np.float64)
    for k in range(n_avg):
        # Sample at step start and midpoint via half-step propagation
        avg_pop += np.abs(psi) ** 2
        psi = d_avg_half[None, :, None] * psi
        psi_v = np.matmul(vt_mat[None, :, :], psi)
        ph = np.exp(-1j * TWO_PI * (eps_arr[:, None] * cos_avg[k] * dt_avg) * lam[None, :])
        psi_v = ph[:, :, None] * psi_v
        psi = d_avg_half[None, :, None] * np.matmul(v_mat[None, :, :], psi_v)
    avg_pop /= float(n_avg)

    out["avg_pop"] = avg_pop  # shape (n_batch, bare_j, mode_alpha)
    return out


def wrap_quasienergy_diff(diff_ghz: np.ndarray | float, omega_r_ghz: float) -> np.ndarray | float:
    """Wrap quasienergy difference into (-omega_r/2, +omega_r/2]."""
    return (diff_ghz + 0.5 * omega_r_ghz) % omega_r_ghz - 0.5 * omega_r_ghz


def match_floquet_step(
    modes_prev: np.ndarray,
    modes_next: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Match Floquet modes across a parameter step via max-overlap Hungarian assignment.

    Returns (perm, overlaps) where perm[a] is the index in modes_next matched to mode a
    in modes_prev, and overlaps[a] = |<modes_prev[:,a] | modes_next[:,perm[a]]>|^2.
    """
    ov_sq = np.abs(modes_prev.conj().T @ modes_next) ** 2
    row_ind, col_ind = optimize.linear_sum_assignment(-ov_sq)
    perm = np.empty(modes_prev.shape[1], dtype=np.int64)
    perm[row_ind] = col_ind
    overlaps = ov_sq[row_ind, col_ind]
    return perm, overlaps


def track_floquet_sweep(
    quasienergies: np.ndarray,
    modes: np.ndarray,
    avg_pop: np.ndarray,
    omega_r_ghz: float,
    init_bare_indices: tuple[int, ...] = (0, 1),
) -> dict[str, np.ndarray]:
    """Track all Floquet branches continuously from step 0 (assumed bare/ordered) across a sweep.

    At step 0, branch j is assigned to the Floquet mode with maximal bare overlap |<j|phi>|^2.
    For k >= 1, all branches are tracked diabatically by max-overlap Hungarian matching.
    """
    n_pts, n_t = quasienergies.shape
    # Step 0 assignment: match bare basis states to Floquet modes
    ov0 = np.abs(modes[0]) ** 2  # (bare_j, mode_idx)
    r0, c0 = optimize.linear_sum_assignment(-ov0)
    idx_map = np.empty((n_pts, n_t), dtype=np.int64)
    idx_map[0, r0] = c0
    step_overlaps = np.ones((n_pts, n_t), dtype=np.float64)
    step_overlaps[0] = ov0[r0, c0]

    for k in range(1, n_pts):
        prev_modes_ordered = modes[k - 1][:, idx_map[k - 1]]
        perm, ov = match_floquet_step(prev_modes_ordered, modes[k])
        idx_map[k] = perm
        step_overlaps[k] = ov

    # Reorder quasienergies and avg_pop along tracked branch labels
    q_tracked = np.take_along_axis(quasienergies, idx_map, axis=1)
    avg_pop_tracked = np.empty_like(avg_pop)
    for k in range(n_pts):
        avg_pop_tracked[k] = avg_pop[k][:, idx_map[k]]

    # Expected bare excitation number N_t = sum_j j * avg_pop[j, branch]
    j_vec = np.arange(n_t, dtype=np.float64)[:, None]
    n_t_avg = np.sum(avg_pop_tracked * j_vec[None, :, :], axis=1)

    return {
        "idx_map": idx_map,
        "quasienergies": q_tracked,
        "avg_pop": avg_pop_tracked,
        "n_t_avg": n_t_avg,
        "step_overlaps": step_overlaps,
    }


def build_cqed_banded_and_sparse(
    evals_ghz: np.ndarray,
    n_eff_mat: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_r: int,
) -> tuple[np.ndarray, sparse.csc_matrix]:
    """Build real symmetric cQED Hamiltonian H/h = H_t + omega_r a^dag a + g_ch (n - n_g)(a + a^dag).

    Basis ordering: index = r * n_t + j, where r in [0, n_r-1] and j in [0, n_t-1].
    Half-bandwidth is 2*n_t - 1. Returns (ab_upper, H_csc) where ab_upper is compatible
    with scipy.linalg.eig_banded(..., lower=False).
    """
    n_t = evals_ghz.size
    dim = n_t * n_r
    bw = 2 * n_t - 1
    ab = np.zeros((bw + 1, dim), dtype=np.float64)

    # Diagonal blocks: r * omega_r + evals_ghz[j]
    r_idx = np.arange(n_r, dtype=np.float64)
    diag_vals = (r_idx[:, None] * omega_r_ghz + evals_ghz[None, :]).ravel()
    ab[bw, :] = diag_vals

    # Off-diagonal coupling blocks between r and r+1: g_ch * sqrt(r+1) * n_eff_mat[j, k]
    # In upper banded storage: ab[bw + row - col, col] = H[row, col] for row <= col.
    # Here row = r*n_t + j, col = (r+1)*n_t + k, so col - row = n_t + k - j in [1, 2*n_t - 1].
    sqrt_rp1 = np.sqrt(np.arange(1, n_r, dtype=np.float64)) * g_ch_ghz
    # Vectorized fill of ab
    j_grid, k_grid = np.meshgrid(np.arange(n_t), np.arange(n_t), indexing="ij")
    offsets = n_t + k_grid - j_grid  # col - row, positive in [1, 2*n_t - 1]
    band_rows = bw - offsets  # in [0, bw - 1]

    for j in range(n_t):
        for k in range(n_t):
            val_jk = n_eff_mat[j, k]
            if val_jk == 0.0:
                continue
            b_row = bw - (n_t + k - j)
            cols = np.arange(1, n_r) * n_t + k
            ab[b_row, cols] = sqrt_rp1 * val_jk

    # Also construct exact sparse CSC matrix for fast shift-invert eigsh bisection
    # Build via Kronecker products: I_r x diag(E) + diag(r*w_r) x I_t + (a+a^dag) x (g_ch * n_eff)
    h_diag = sparse.diags(diag_vals, 0, format="csc")
    a_off = np.sqrt(np.arange(1, n_r, dtype=np.float64))
    x_r = sparse.diags([a_off, a_off], [-1, 1], shape=(n_r, n_r), format="csc")
    h_int = sparse.kron(x_r, sparse.csc_matrix(g_ch_ghz * n_eff_mat), format="csc")
    h_csc = (h_diag + h_int).tocsc()
    return ab, h_csc


def solve_cqed_full(
    evals_ghz: np.ndarray,
    n_eff_mat: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_r: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Full exact diagonalization of H_cQED via banded symmetric solver."""
    ab, _ = build_cqed_banded_and_sparse(evals_ghz, n_eff_mat, omega_r_ghz, g_ch_ghz, n_r)
    evals, evecs = linalg.eig_banded(ab, lower=False)
    return evals.astype(np.float64), evecs.astype(np.float64)


def track_cqed_branches(
    evals: np.ndarray,
    evecs: np.ndarray,
    n_t: int,
    n_r: int,
    n_max_track: int,
    branches_to_track: tuple[int, ...] = (0, 1, 2),
) -> dict[str, np.ndarray]:
    """Track dressed branches |bar{j, n}> from n=0..n_max_track via a^dag max-overlap (Dumas 2024).

    Also computes partial-traced bare transmon populations P_k^{(j)}(n), average bare
    transmon level <N_t>, average photon number <a^dag a>, dressed resonator frequencies,
    Lamb shift (booked separately), and dispersive shift chi(n) = w_r^{(1)}(n) - w_r^{(0)}(n)
    at exact 0-based Fock index n.
    """
    n_b = len(branches_to_track)
    n_pts = n_max_track + 1

    # Reshape eigenvectors conceptually as (n_r, n_t, dim) for fast a^dag action
    # Apply a^dag to a vector v of shape (n_r, n_t): out[r+1, :] = sqrt(r+1) * v[r, :]
    sqrt_rp1 = np.sqrt(np.arange(1, n_r, dtype=np.float64))[:, None]
    r_vec = np.arange(n_r, dtype=np.float64)[:, None]
    j_vec = np.arange(n_t, dtype=np.float64)

    branch_eig_idx = np.full((n_b, n_pts), -1, dtype=np.int64)
    branch_evals = np.empty((n_b, n_pts), dtype=np.float64)
    branch_overlaps = np.empty((n_b, n_pts), dtype=np.float64)
    bare_pops = np.empty((n_b, n_pts, n_t), dtype=np.float64)
    n_t_avg = np.empty((n_b, n_pts), dtype=np.float64)
    n_r_avg = np.empty((n_b, n_pts), dtype=np.float64)

    used_indices: set[int] = set()

    # Step n = 0: assign to eigenstate with maximal overlap with bare |j, 0>
    for bi, j_bare in enumerate(branches_to_track):
        ov_sq = evecs[j_bare, :] ** 2
        if used_indices:
            ov_sq = ov_sq.copy()
            for u in used_indices:
                ov_sq[u] = -1.0
        idx = int(np.argmax(ov_sq))
        used_indices.add(idx)
        branch_eig_idx[bi, 0] = idx
        branch_evals[bi, 0] = evals[idx]
        branch_overlaps[bi, 0] = float(evecs[j_bare, idx] ** 2)

        psi_rt = evecs[:, idx].reshape(n_r, n_t)
        p_j = np.sum(psi_rt ** 2, axis=0)
        bare_pops[bi, 0] = p_j
        n_t_avg[bi, 0] = float(np.dot(p_j, j_vec))
        n_r_avg[bi, 0] = float(np.sum((psi_rt ** 2) * r_vec))

    # Step n -> n+1 sequentially using a^dag |bar{j, n}>
    for n in range(n_max_track):
        # Compute candidate overlaps for each tracked branch
        for bi in range(n_b):
            prev_idx = branch_eig_idx[bi, n]
            psi_prev = evecs[:, prev_idx].reshape(n_r, n_t)
            cand = np.zeros_like(psi_prev)
            cand[1:, :] = sqrt_rp1 * psi_prev[:-1, :]
            norm = np.linalg.norm(cand)
            if norm > 0.0:
                cand /= norm
            ov = cand.ravel() @ evecs
            ov_sq = ov ** 2
            # Do not reuse an eigenstate already assigned at this or earlier n for another branch
            if used_indices:
                for u in used_indices:
                    ov_sq[u] = -1.0
            idx = int(np.argmax(ov_sq))
            used_indices.add(idx)
            branch_eig_idx[bi, n + 1] = idx
            branch_evals[bi, n + 1] = evals[idx]
            branch_overlaps[bi, n + 1] = float(ov_sq[idx])

            psi_rt = evecs[:, idx].reshape(n_r, n_t)
            p_j = np.sum(psi_rt ** 2, axis=0)
            bare_pops[bi, n + 1] = p_j
            n_t_avg[bi, n + 1] = float(np.dot(p_j, j_vec))
            n_r_avg[bi, n + 1] = float(np.sum((psi_rt ** 2) * r_vec))

    # Dressed resonator transition frequencies omega_r^{(j)}(n) = E_{j, n+1} - E_{j, n}
    # Indexed at 0-based n = 0 .. n_max_track - 1.
    w_r_dressed = np.diff(branch_evals, axis=1)  # shape (n_b, n_max_track)

    result = {
        "branches": np.asarray(branches_to_track, dtype=np.int64),
        "eig_idx": branch_eig_idx,
        "evals": branch_evals,
        "step_overlaps": branch_overlaps,
        "bare_pops": bare_pops,
        "n_t_avg": n_t_avg,
        "n_r_avg": n_r_avg,
        "w_r_dressed": w_r_dressed,
    }
    if 0 in branches_to_track and 1 in branches_to_track:
        i0 = branches_to_track.index(0)
        i1 = branches_to_track.index(1)
        # chi(n) at exact 0-based index n: (E_{1,n+1}-E_{1,n}) - (E_{0,n+1}-E_{0,n})
        result["chi_n"] = w_r_dressed[i1] - w_r_dressed[i0]
    return result
