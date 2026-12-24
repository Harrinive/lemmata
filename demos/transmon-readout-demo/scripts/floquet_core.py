"""Core Floquet, Duffing, time-domain ramp, and quantized cQED solvers for Q-01.

Implements:
- Exact bare transmon diagonalization in the charge basis
- Unitary 2nd-order Strang-split Floquet propagator in bare eigenbasis
- Period-averaged bare populations and average excitation number N_t
- Max-overlap branch tracking (Hungarian assignment) per conventions.yaml
- Matched-parameter Duffing/Kerr oscillator Floquet solver
- Time-domain readout ring-up propagator for physical Landau-Zener leakage checks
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

from dataclasses import dataclass

import numpy as np
from scipy.linalg import eig, eigh
from scipy.optimize import linear_sum_assignment

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10


@dataclass
class BareModel:
    """Truncated bare Hamiltonian and drive operator in the bare eigenbasis."""
    evals_ghz: np.ndarray        # (N_t,) bare energies in GHz
    op_mat: np.ndarray           # (N_t, N_t) Hermitian drive coupling matrix
    op_evals: np.ndarray         # (N_t,) eigenvalues of op_mat
    op_evecs: np.ndarray         # (N_t, N_t) eigenvectors of op_mat
    g_drive_ghz: float           # prefactor such that drive amplitude is 2 * g_drive_ghz * sqrt(n_bar)
    omega_01_ghz: float
    alpha_ghz: float
    name: str


def build_transmon_bare_model(
    n_levels: int = 24,
    n_cut: int = 45,
    ng: float = 0.0,
    ej: float = EJ_GHZ,
    ec: float = EC_GHZ,
    g01: float = G01_GHZ,
) -> BareModel:
    """Build exact truncated bare transmon model in its eigenbasis."""
    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    H = np.diag(4.0 * ec * (n_vals - ng) ** 2)
    off = -0.5 * ej * np.ones(len(n_vals) - 1, dtype=np.float64)
    H += np.diag(off, 1) + np.diag(off, -1)
    evals, evecs = eigh(H)
    for k in range(n_levels):
        idx = int(np.argmax(np.abs(evecs[:, k])))
        if evecs[idx, k] < 0:
            evecs[:, k] *= -1.0
    evecs_t = evecs[:, :n_levels]
    evals_t = evals[:n_levels]
    n_mat = evecs_t.T @ (n_vals[:, None] * evecs_t)
    # Reference n01 at ng=0 so g_tilde is a fixed physical hardware coupling independent of ng
    if ng == 0.0:
        n01_ref = float(abs(n_mat[0, 1]))
    else:
        H0 = np.diag(4.0 * ec * (n_vals ** 2)) + np.diag(off, 1) + np.diag(off, -1)
        _, ev0 = eigh(H0)
        n01_ref = float(abs(ev0[:, 0].T @ (n_vals * ev0[:, 1])))
    g_tilde = g01 / n01_ref
    op_evals, op_evecs = eigh(n_mat)
    w01 = float(evals_t[1] - evals_t[0])
    alpha = float((evals_t[2] - evals_t[1]) - w01)
    return BareModel(
        evals_ghz=evals_t,
        op_mat=n_mat,
        op_evals=op_evals,
        op_evecs=op_evecs,
        g_drive_ghz=g_tilde,
        omega_01_ghz=w01,
        alpha_ghz=alpha,
        name="full_cosine",
    )


def build_duffing_bare_model(
    n_levels: int = 12,
    omega_01_ghz: float | None = None,
    alpha_ghz: float | None = None,
    g01: float = G01_GHZ,
) -> BareModel:
    """Build Kerr/Duffing oscillator matched to exact bare transmon omega_01, alpha, g01."""
    if omega_01_ghz is None or alpha_ghz is None:
        ref = build_transmon_bare_model(n_levels=10, n_cut=45, ng=0.0, g01=g01)
        omega_01_ghz = ref.omega_01_ghz
        alpha_ghz = ref.alpha_ghz
    ks = np.arange(n_levels, dtype=np.float64)
    evals_t = ks * omega_01_ghz + 0.5 * alpha_ghz * ks * (ks - 1.0)
    # Coupling operator b + b^dagger so <0|op|1> = 1 and g_drive = g01
    off = np.sqrt(np.arange(1, n_levels, dtype=np.float64))
    op_mat = np.diag(off, 1) + np.diag(off, -1)
    op_evals, op_evecs = eigh(op_mat)
    return BareModel(
        evals_ghz=evals_t,
        op_mat=op_mat,
        op_evals=op_evals,
        op_evecs=op_evecs,
        g_drive_ghz=g01,
        omega_01_ghz=omega_01_ghz,
        alpha_ghz=alpha_ghz,
        name="duffing_kerr",
    )


def floquet_propagator_and_avg_pops(
    model: BareModel,
    f_d_ghz: float,
    n_bar: float,
    n_steps: int = 128,
    n_avg_samples: int = 32,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """Compute one-period Floquet propagator U(T), quasienergies, modes, and period-averaged pops.

    Uses 2nd-order Strang splitting in the bare eigenbasis:
      U_step = exp(-i*pi*E*dt) @ V @ exp(-i*2*pi*eps*cos(2*pi*f_d*t_m)*Lambda*dt) @ V^H @ exp(-i*pi*E*dt)
    with time origin shifted by T/4 so that at t=0 the drive cos(2*pi*f_d*t) = sin(2*pi*f_d*t') = 0
    (wait: we use standard cos(2*pi*f_d*t) from t=0 to T; the period-averaged populations are
    strictly independent of initial drive phase).

    Returns
    -------
    quasi_ghz : (N_t,) float64
        Floquet quasienergies folded into [-f_d/2, f_d/2) in GHz.
    modes : (N_t, N_t) complex128
        Stroboscopic Floquet modes at t = 0 (columns).
    avg_pops : (N_t, N_t) float64
        avg_pops[k, alpha] = (1/T) int_0^T |<k | phi_alpha(t)>|^2 dt.
    U : (N_t, N_t) complex128
        One-period unitary propagator U(T).
    unitarity_err : float
        Max elementwise |U^H U - I|.
    """
    N = len(model.evals_ghz)
    T = 1.0 / f_d_ghz
    dt = T / n_steps
    eps_t = 2.0 * model.g_drive_ghz * np.sqrt(max(n_bar, 0.0))

    # Shift bare energies by E_0 (global phase only) for better numerical conditioning
    e_rel = model.evals_ghz - model.evals_ghz[0]
    half_free = np.exp(-1j * np.pi * e_rel * dt)       # exp(-i * 2*pi * E * dt/2)
    full_free = np.exp(-2j * np.pi * e_rel * dt)

    V = model.op_evecs
    Vt = V.T.conj()
    lam = model.op_evals

    # Midpoint drive values cos(2*pi*f_d*t_m)
    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    drive_vals = eps_t * np.cos(2.0 * np.pi * f_d_ghz * t_mid)

    # Accumulate propagator U(t) and keep evenly spaced snapshots for period averaging
    stride = max(1, n_steps // n_avg_samples)
    snapshots = []
    U = np.eye(N, dtype=np.complex128)
    # Apply initial half free step lazily via Strang structure:
    # Step m: half_free * V * diag(drive_phase) * Vt * half_free
    for m in range(n_steps):
        if m % stride == 0:
            snapshots.append(U.copy())
        # Right-to-left: U <- half_free[:,None] * (V @ (phase[:,None] * (Vt @ (half_free[:,None] * U))))
        tmp = half_free[:, None] * U
        tmp = Vt @ tmp
        d_phase = np.exp(-2j * np.pi * drive_vals[m] * lam * dt)
        tmp = d_phase[:, None] * tmp
        tmp = V @ tmp
        U = half_free[:, None] * tmp

    unitarity_err = float(np.max(np.abs(U.T.conj() @ U - np.eye(N))))

    # Eigendecomposition of unitary U: U |phi> = exp(-i * 2*pi * quasi * T) |phi>
    w, vecs = eig(U)
    # Normalize columns
    norms = np.linalg.norm(vecs, axis=0)
    vecs = vecs / norms[None, :]
    # Quasienergy in GHz, folded to [-f_d/2, f_d/2)
    # w = exp(-i * 2*pi * q / f_d) => q = -angle(w) * f_d / (2*pi)
    quasi_ghz = -np.angle(w) * f_d_ghz / (2.0 * np.pi)

    # Period-averaged bare populations
    avg_pops = np.zeros((N, N), dtype=np.float64)
    for U_s in snapshots:
        psi_s = U_s @ vecs
        avg_pops += np.abs(psi_s) ** 2
    avg_pops /= len(snapshots)

    return quasi_ghz, vecs, avg_pops, U, unitarity_err


def track_floquet_branches(
    model: BareModel,
    f_d_ghz: float,
    n_bar_grid: np.ndarray,
    n_steps: int = 128,
    n_avg_samples: int = 32,
) -> dict[str, np.ndarray]:
    """Sweep n_bar from 0 upward and track all N_t Floquet branches via max overlap.

    Also records diabatic (largest bare-overlap) computational mode properties at each n_bar
    and exact Floquet quasienergies.
    """
    n_pts = len(n_bar_grid)
    N = len(model.evals_ghz)
    ks = np.arange(N, dtype=np.float64)

    quasi_tracked = np.zeros((n_pts, N), dtype=np.float64)
    nt_tracked = np.zeros((n_pts, N), dtype=np.float64)
    p0_tracked = np.zeros((n_pts, N), dtype=np.float64)
    p1_tracked = np.zeros((n_pts, N), dtype=np.float64)
    p_high_tracked = np.zeros((n_pts, N), dtype=np.float64)  # sum_{k>=5} P_k
    max_overlap_step = np.ones((n_pts, N), dtype=np.float64)
    modes_comp = np.zeros((n_pts, 2, N), dtype=np.complex128)  # complex Floquet modes for branches 0 & 1
    unitarity_errs = np.zeros(n_pts, dtype=np.float64)

    prev_modes = np.eye(N, dtype=np.complex128)  # bare eigenstates at n_bar = 0

    for i, n_bar in enumerate(n_bar_grid):
        if n_bar == 0.0:
            e_rel = model.evals_ghz - model.evals_ghz[0]
            q_raw = ((e_rel + 0.5 * f_d_ghz) % f_d_ghz) - 0.5 * f_d_ghz
            vecs = np.eye(N, dtype=np.complex128)
            avg_pops = np.eye(N, dtype=np.float64)
            u_err = 0.0
        else:
            q_raw, vecs, avg_pops, _, u_err = floquet_propagator_and_avg_pops(
                model, f_d_ghz, float(n_bar), n_steps=n_steps, n_avg_samples=n_avg_samples
            )
        unitarity_errs[i] = u_err

        # Max-overlap Hungarian assignment between prev_modes (rows) and vecs (cols)
        ov = np.abs(prev_modes.T.conj() @ vecs) ** 2
        row_ind, col_ind = linear_sum_assignment(-ov)
        # Reorder vecs, q_raw, avg_pops to match branch indices 0..N-1
        perm = np.zeros(N, dtype=int)
        perm[row_ind] = col_ind

        vecs_ord = vecs[:, perm]
        q_ord = q_raw[perm]
        pops_ord = avg_pops[:, perm]

        # Align global phase of each tracked mode with prev_modes for smooth visualization
        inner = np.sum(prev_modes.conj() * vecs_ord, axis=0)
        phases = np.where(np.abs(inner) > 1e-12, inner / np.abs(inner), 1.0)
        vecs_ord = vecs_ord * phases.conj()[None, :]

        quasi_tracked[i] = q_ord
        nt_tracked[i] = ks @ pops_ord
        p0_tracked[i] = pops_ord[0]
        p1_tracked[i] = pops_ord[1]
        p_high_tracked[i] = np.sum(pops_ord[5:], axis=0) if N > 5 else 0.0
        max_overlap_step[i] = ov[row_ind, col_ind]
        modes_comp[i, 0] = vecs_ord[:, 0]
        modes_comp[i, 1] = vecs_ord[:, 1]

        prev_modes = vecs_ord

    return {
        "n_bar": n_bar_grid,
        "quasi_ghz": quasi_tracked,
        "N_t": nt_tracked,
        "P0": p0_tracked,
        "P1": p1_tracked,
        "P_high": p_high_tracked,
        "step_overlap": max_overlap_step,
        "modes_comp": modes_comp,
        "unitarity_err": unitarity_errs,
    }


def extract_ionization_threshold(
    n_bar_grid: np.ndarray,
    nt_branch: np.ndarray,
    p_high_branch: np.ndarray,
    branch_idx: int,
    nt_jump: float = 1.5,
    p_high_thresh: float = 0.25,
) -> float:
    """Return the lowest n_bar where a computational branch ionizes / hybridizes strongly.

    Criterion: either period-averaged transmon level N_t exceeds branch_idx + nt_jump
    OR population in near-barrier/unconfined states (k >= 5) exceeds p_high_thresh.
    Returns np.nan if no ionization occurs within n_bar_grid.
    """
    mask = (nt_branch >= branch_idx + nt_jump) | (p_high_branch >= p_high_thresh)
    idxs = np.where(mask)[0]
    if len(idxs) == 0:
        return float("nan")
    return float(n_bar_grid[idxs[0]])


def simulate_readout_ringup_leakage(
    model: BareModel,
    f_d_ghz: float,
    n_bar_max: float,
    t_ramp_ns: float = 40.0,
    t_hold_ns: float = 20.0,
    steps_per_period: int = 32,
) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Direct time-domain Schrodinger evolution of |0> and |1> under a smooth cosine-squared ramp.

    Envelope: sqrt(n_bar(t)) = sqrt(n_bar_max) * sin(pi*t / (2*t_ramp)) for t <= t_ramp,
              then held at sqrt(n_bar_max) for t_hold, then ramped smoothly back down
              over t_ramp so final populations are measured cleanly in the bare eigenbasis!

    Returns
    -------
    leak_0 : float
        1 - |<0|psi_0(T_tot)>|^2 after ramp-up, hold, ramp-down.
    leak_1 : float
        1 - |<1|psi_1(T_tot)>|^2 after ramp-up, hold, ramp-down.
    final_pops_0 : (N_t,) float64
    final_pops_1 : (N_t,) float64
    """
    N = len(model.evals_ghz)
    T_d = 1.0 / f_d_ghz
    dt = T_d / steps_per_period
    t_tot = 2.0 * t_ramp_ns + t_hold_ns
    n_steps = int(np.ceil(t_tot / dt))
    dt = t_tot / n_steps

    e_rel = model.evals_ghz - model.evals_ghz[0]
    half_free = np.exp(-1j * np.pi * e_rel * dt)
    V = model.op_evecs
    Vt = V.T.conj()
    lam = model.op_evals

    eps_max = 2.0 * model.g_drive_ghz * np.sqrt(max(n_bar_max, 0.0))

    # Propagate |0> and |1> simultaneously as (N, 2) array
    psi = np.zeros((N, 2), dtype=np.complex128)
    psi[0, 0] = 1.0
    psi[1, 1] = 1.0

    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    env = np.ones_like(t_mid)
    up = t_mid < t_ramp_ns
    down = t_mid > (t_ramp_ns + t_hold_ns)
    env[up] = np.sin(0.5 * np.pi * t_mid[up] / t_ramp_ns)
    env[down] = np.sin(0.5 * np.pi * (t_tot - t_mid[down]) / t_ramp_ns)
    drive = eps_max * env * np.cos(2.0 * np.pi * f_d_ghz * t_mid)

    for m in range(n_steps):
        psi = half_free[:, None] * psi
        psi = Vt @ psi
        psi = np.exp(-2j * np.pi * drive[m] * lam * dt)[:, None] * psi
        psi = V @ psi
        psi = half_free[:, None] * psi

    final_pops_0 = np.abs(psi[:, 0]) ** 2
    final_pops_1 = np.abs(psi[:, 1]) ** 2
    leak_0 = float(1.0 - final_pops_0[0])
    leak_1 = float(1.0 - final_pops_1[1])
    return leak_0, leak_1, final_pops_0, final_pops_1


def track_floquet_branches_batched(
    model: BareModel,
    f_d_ghz: float,
    n_bar_grid: np.ndarray,
    n_steps: int = 128,
    n_avg_samples: int = 32,
) -> dict[str, np.ndarray]:
    """Vectorized Floquet propagator and max-overlap branch tracking over n_bar_grid.

    Mathematically identical to `track_floquet_branches` while accelerating 2D sweeps by ~10x.
    """
    B = len(n_bar_grid)
    N = len(model.evals_ghz)
    T = 1.0 / f_d_ghz
    dt = T / n_steps

    e_rel = model.evals_ghz - model.evals_ghz[0]
    half_free = np.exp(-1j * np.pi * e_rel * dt)
    V = model.op_evecs
    Vt = V.T.conj()
    lam = model.op_evals

    eps_t = 2.0 * model.g_drive_ghz * np.sqrt(np.maximum(n_bar_grid, 0.0))
    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    cos_t = np.cos(2.0 * np.pi * f_d_ghz * t_mid)

    stride = max(1, n_steps // n_avg_samples)
    U = np.broadcast_to(np.eye(N, dtype=np.complex128), (B, N, N)).copy()
    snaps = []

    for m in range(n_steps):
        if m % stride == 0:
            snaps.append(U.copy())
        tmp = half_free[None, :, None] * U
        tmp = Vt @ tmp
        d_phase = np.exp(-2j * np.pi * (eps_t[:, None] * cos_t[m]) * lam[None, :] * dt)
        tmp = d_phase[:, :, None] * tmp
        tmp = V @ tmp
        U = half_free[None, :, None] * tmp

    # Unitarity check on last (strongest drive) propagator
    u_err_max = float(np.max(np.abs(U[-1].T.conj() @ U[-1] - np.eye(N))))

    w, vecs = np.linalg.eig(U)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs = vecs / norms
    quasi_raw = -np.angle(w) * f_d_ghz / (2.0 * np.pi)

    avg_pops = np.zeros((B, N, N), dtype=np.float64)
    for U_s in snaps:
        psi_s = U_s @ vecs
        avg_pops += np.abs(psi_s) ** 2
    avg_pops /= len(snaps)

    ks = np.arange(N, dtype=np.float64)
    quasi_tr = np.zeros((B, N), dtype=np.float64)
    nt_tr = np.zeros((B, N), dtype=np.float64)
    p0_tr = np.zeros((B, N), dtype=np.float64)
    p1_tr = np.zeros((B, N), dtype=np.float64)
    p_high_tr = np.zeros((B, N), dtype=np.float64)
    step_ov_tr = np.ones((B, N), dtype=np.float64)
    modes_comp = np.zeros((B, 2, N), dtype=np.complex128)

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
            inner = np.sum(prev.conj() * vecs_ord, axis=0)
            phases = np.where(np.abs(inner) > 1e-12, inner / np.abs(inner), 1.0)
            vecs_ord = vecs_ord * phases.conj()[None, :]

        quasi_tr[b] = q_ord
        nt_tr[b] = ks @ pops_ord
        p0_tr[b] = pops_ord[0]
        p1_tr[b] = pops_ord[1]
        p_high_tr[b] = np.sum(pops_ord[5:], axis=0) if N > 5 else 0.0
        step_ov_tr[b] = step_ov
        modes_comp[b, 0] = vecs_ord[:, 0]
        modes_comp[b, 1] = vecs_ord[:, 1]
        prev = vecs_ord

    return {
        "n_bar": n_bar_grid,
        "quasi_ghz": quasi_tr,
        "N_t": nt_tr,
        "P0": p0_tr,
        "P1": p1_tr,
        "P_high": p_high_tr,
        "step_overlap": step_ov_tr,
        "modes_comp": modes_comp,
        "max_unitarity_err": u_err_max,
    }


def quantized_branch_analysis(
    model: BareModel,
    f_r_ghz: float,
    n_ph_max: int = 90,
    n_branches_track: int = 2,
) -> dict[str, np.ndarray]:
    """Full quantized transmon-resonator diagonalization & branch tracking (Shillito/Dumas).

    Builds H / (2*pi) = f_r * (a^dagger a) + H_t/(2*pi) + g_drive * op_mat * (a + a^dagger)
    in the tensor product basis |k_t, n_ph> (dim = N_t * N_ph) with N_ph = n_ph_max + 15 buffer.
    Tracks branches |k, n> recursively from n=0 via max overlap with a^dagger |k, n>.
    """
    N_t = len(model.evals_ghz)
    N_ph = n_ph_max + 15
    dim = N_t * N_ph

    # Construct dense symmetric Hamiltonian (for dim <= 2500 this takes ~1-2s in LAPACK)
    e_rel = model.evals_ghz - model.evals_ghz[0]
    n_ph_vals = np.arange(N_ph, dtype=np.float64)
    # Index layout: idx = k * N_ph + n
    diag = (e_rel[:, None] + f_r_ghz * n_ph_vals[None, :]).ravel()
    H = np.diag(diag)

    # Coupling term: g_drive * op_mat[k, k'] * sqrt(n+1) between (k, n) and (k', n+1)
    sqrt_n = np.sqrt(np.arange(1, N_ph, dtype=np.float64))
    g_op = model.g_drive_ghz * model.op_mat
    # Fill block-tridiagonal-in-n_ph blocks
    for k in range(N_t):
        for kp in range(N_t):
            val = g_op[k, kp]
            if abs(val) < 1e-14:
                continue
            r0 = k * N_ph
            c0 = kp * N_ph
            idx = np.arange(N_ph - 1)
            H[r0 + idx, c0 + idx + 1] += val * sqrt_n
            H[r0 + idx + 1, c0 + idx] += val * sqrt_n

    herm_err = float(np.max(np.abs(H - H.T)))
    assert herm_err < 1e-12, f"Quantized Hamiltonian not symmetric: {herm_err}"

    evals, evecs = eigh(H)  # evecs: (dim, dim)

    # Reshape evecs as (N_t, N_ph, dim) for fast expectation values and a^dagger application
    psi_3d = evecs.reshape(N_t, N_ph, dim)
    ks = np.arange(N_t, dtype=np.float64)[:, None]
    ns = np.arange(N_ph, dtype=np.float64)[None, :]

    # Precompute <N_t>, <n_ph>, <P_high> for every eigenstate
    pops_2d = np.abs(psi_3d) ** 2  # (N_t, N_ph, dim)
    nt_all = np.sum(ks[:, :, None] * pops_2d, axis=(0, 1))
    nph_all = np.sum(ns[:, :, None] * pops_2d, axis=(0, 1))
    phigh_all = np.sum(pops_2d[5:, :, :], axis=(0, 1)) if N_t > 5 else np.zeros(dim)

    # Recursive branch tracking from n = 0 up to n_ph_max for branches 0..n_branches_track-1
    n_steps = n_ph_max + 1
    branch_idx = np.full((n_branches_track, n_steps), -1, dtype=int)
    branch_nt = np.zeros((n_branches_track, n_steps), dtype=np.float64)
    branch_nph = np.zeros((n_branches_track, n_steps), dtype=np.float64)
    branch_phigh = np.zeros((n_branches_track, n_steps), dtype=np.float64)
    branch_evals = np.zeros((n_branches_track, n_steps), dtype=np.float64)

    used = np.zeros(dim, dtype=bool)
    # Initialize n = 0
    for k in range(n_branches_track):
        bare_pos = k * N_ph + 0
        ov = np.abs(evecs[bare_pos, :]) ** 2
        ov[used] = -1.0
        best = int(np.argmax(ov))
        used[best] = True
        branch_idx[k, 0] = best
        branch_nt[k, 0] = nt_all[best]
        branch_nph[k, 0] = nph_all[best]
        branch_phigh[k, 0] = phigh_all[best]
        branch_evals[k, 0] = evals[best]

    # Step n -> n+1 via normalized a^dagger |k, n>
    for n in range(n_ph_max):
        for k in range(n_branches_track):
            cur = branch_idx[k, n]
            cur_2d = psi_3d[:, :, cur]
            # Apply a^dagger: new[:, m+1] = sqrt(m+1) * cur[:, m]
            raised = np.zeros((N_t, N_ph), dtype=np.float64)
            raised[:, 1:] = cur_2d[:, :-1] * sqrt_n[None, :]
            norm = np.linalg.norm(raised)
            if norm > 0:
                raised /= norm
            ov = np.abs(raised.ravel() @ evecs) ** 2
            ov[used] = -1.0
            best = int(np.argmax(ov))
            used[best] = True
            branch_idx[k, n + 1] = best
            branch_nt[k, n + 1] = nt_all[best]
            branch_nph[k, n + 1] = nph_all[best]
            branch_phigh[k, n + 1] = phigh_all[best]
            branch_evals[k, n + 1] = evals[best]

    return {
        "n_step": np.arange(n_steps, dtype=np.float64),
        "N_t": branch_nt,
        "n_ph": branch_nph,
        "P_high": branch_phigh,
        "evals_ghz": branch_evals,
        "herm_err": herm_err,
    }
