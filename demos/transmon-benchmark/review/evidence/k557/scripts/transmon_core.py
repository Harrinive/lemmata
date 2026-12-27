"""Core physics routines for fixed-frequency transmon dispersive readout.

All energies and frequencies are in GHz (i.e. E/h and f = omega/(2*pi)),
times in ns, and hbar = 1 with H_rad = 2*pi * H_GHz.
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

import os
from typing import Any

# Enforce single-threaded BLAS before numerical work when imported cleanly.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import h5py
import numpy as np
from scipy.linalg import eigh, eigh_tridiagonal

# Canonical Q-01 device parameters (GHz)
EJ_GHZ: float = 14.0
EC_GHZ: float = 0.28
G_01_GHZ: float = 0.10
TWO_PI: float = 2.0 * np.pi


def get_worker_count(max_workers: int | None = None) -> int:
    """Return usable CPU count respecting assigned CPU affinity."""
    try:
        avail = len(os.sched_getaffinity(0))
    except AttributeError:
        avail = os.cpu_count() or 1
    if max_workers is not None:
        return max(1, min(avail, int(max_workers)))
    return max(1, avail)


def bare_transmon_eigensystem(
    ng: float,
    ej: float = EJ_GHZ,
    ec: float = EC_GHZ,
    n_cut: int = 35,
    n_levels: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Diagonalize bare cosine transmon Hamiltonian H_t(n_g)/h in the charge basis.

    H_t(n_g)/h = 4 E_C (n_t - n_g)^2 - E_J cos(phi).

    Returns
    -------
    evals : (N_out,) float64
        Bare eigenenergies E_j / h in GHz, shifted so E_0(ng=0) is NOT subtracted
        (raw eigenvalues of H_t/h).
    evecs : (2*n_cut+1, N_out) float64
        Real orthonormal eigenvectors in the charge basis {-n_cut, ..., n_cut}.
    n_op_eig : (N_out, N_out) float64
        Matrix of (n_t - n_g) in the bare eigenbasis.
    """
    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    diag = 4.0 * ec * (n_vals - float(ng)) ** 2
    off = np.full(2 * n_cut, -0.5 * ej, dtype=np.float64)
    evals, evecs = eigh_tridiagonal(diag, off)
    if n_levels is not None:
        evals = evals[:n_levels]
        evecs = evecs[:, :n_levels]
    # Deterministic phase convention: largest-magnitude entry positive
    idx_max = np.argmax(np.abs(evecs), axis=0)
    signs = np.sign(evecs[idx_max, np.arange(evecs.shape[1])])
    signs[signs == 0.0] = 1.0
    evecs = evecs * signs[None, :]
    n_shifted = n_vals - float(ng)
    n_op_eig = evecs.T @ (n_shifted[:, None] * evecs)
    # Enforce exact symmetry
    n_op_eig = 0.5 * (n_op_eig + n_op_eig.T)
    return evals.astype(np.float64), evecs.astype(np.float64), n_op_eig.astype(np.float64)


def reference_coupling_scale(
    ej: float = EJ_GHZ,
    ec: float = EC_GHZ,
    g01: float = G_01_GHZ,
    n_cut: int = 45,
) -> tuple[float, float, float, float]:
    """Compute reference bare transmon scales at n_g = 0.

    Returns (f01_ghz, alpha_ghz, n01_abs, g_charge_ghz) where:
    g_charge = g01 / |<0|n_t|1>|_{n_g=0} so that the 0<->1 coupling matrix
    element of H_int = h * g_charge * (n_t - n_g) * (a + a^dag) is exactly g01.
    """
    evals, _, n_op = bare_transmon_eigensystem(0.0, ej=ej, ec=ec, n_cut=n_cut, n_levels=6)
    f01 = float(evals[1] - evals[0])
    f12 = float(evals[2] - evals[1])
    alpha = float(f12 - f01)
    n01 = float(abs(n_op[0, 1]))
    g_charge = float(g01 / n01)
    return f01, alpha, n01, g_charge


def duffing_system(
    f01: float,
    alpha: float,
    n01: float,
    n_levels: int = 14,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct normal-ordered Duffing/Kerr transmon energies and dipole matrix.

    E_k / h = k * f01 + 0.5 * alpha * k * (k - 1),
    N_duff = n01 * (b + b^dag), so g_charge * N_duff = g01 * (b + b^dag).
    """
    k = np.arange(n_levels, dtype=np.float64)
    evals = k * f01 + 0.5 * alpha * k * (k - 1.0)
    n_op = np.zeros((n_levels, n_levels), dtype=np.float64)
    for m in range(n_levels - 1):
        val = n01 * np.sqrt(m + 1.0)
        n_op[m, m + 1] = val
        n_op[m + 1, m] = val
    return evals, n_op


def dispersive_perturbation_exact(
    evals: np.ndarray,
    n_op: np.ndarray,
    g_charge: float,
    f_r: float,
    include_counter_rotating: bool = True,
) -> dict[str, Any]:
    """Second-order dispersive shifts chi_j, Lamb shifts, and chi = chi_1 - chi_0.

    Matches H = H_t + f_r a^dag a + g_charge (n_t - n_g) (a + a^dag) in GHz.
    With chi_convention = scqubits_relative_to_ground_zero:
      chi_j = d(E_{j,n}^{(2)}) / dn   (resonator pull in state j)
      chi_full = chi_1 - chi_0 = f_r^{(1)} - f_r^{(0)}  (full dispersive separation).
    """
    n_lev = len(evals)
    chi_j = np.zeros(n_lev, dtype=np.float64)
    lamb_j = np.zeros(n_lev, dtype=np.float64)
    g2_mat = (g_charge * n_op) ** 2
    for j in range(n_lev):
        for k in range(n_lev):
            if k == j:
                continue
            g2 = g2_mat[j, k]
            if g2 == 0.0:
                continue
            de = evals[j] - evals[k]
            # |j, n> -> |k, n-1>: factor n, denom de + f_r
            # |j, n> -> |k, n+1>: factor n+1, denom de - f_r
            if include_counter_rotating:
                chi_j[j] += g2 * (1.0 / (de + f_r) + 1.0 / (de - f_r))
                lamb_j[j] += g2 / (de - f_r)
            else:
                # RWA retains only excitation-number conserving transitions:
                # k > j uses |j, n> -> |k, n-1> (denom de + f_r, factor n)
                # k < j uses |j, n> -> |k, n+1> (denom de - f_r, factor n+1)
                if k > j:
                    chi_j[j] += g2 / (de + f_r)
                else:
                    chi_j[j] += g2 / (de - f_r)
                    lamb_j[j] += g2 / (de - f_r)
    return {
        "chi_j": chi_j,
        "lamb_j": lamb_j,
        "chi_full": float(chi_j[1] - chi_j[0]),
        "lamb_01": float(lamb_j[1] - lamb_j[0]),
    }


def measurement_rate_and_purcell(
    chi_full_ghz: float | np.ndarray,
    n_bar: float | np.ndarray,
    delta_ghz: float | np.ndarray,
    kappa_ghz: float | np.ndarray,
    g01_ghz: float = G_01_GHZ,
    f01_ghz: float | None = None,
    f_r_ghz: float | None = None,
) -> dict[str, Any]:
    """Compute exact dispersive measurement rate and Purcell decay rate (without filter).

    Conventions (full dispersive pull chi = f_r^{(1)} - f_r^{(0)} in GHz):
      Gamma_m / (2*pi) = 2 * kappa * chi^2 * n_bar / (kappa^2 + chi^2)  [GHz]
      Gamma_m (rad/ns) = 2*pi * Gamma_m_GHz.
      gamma_P_rwa / (2*pi) = (g01 / Delta)^2 * kappa  [GHz]
      T_{1,P} (ns) = 1 / (2*pi * gamma_P_GHz).
    When f01_ghz and f_r_ghz are provided, also computes the counter-rotating
    corrected Purcell factor (g01/(f01 - f_r) + g01/(f01 + f_r))^2 * (f01/f_r) * kappa
    WAIT: in standard capacitive coupling at f_01, single-mode Purcell with RWA + CR
    scales with |<0,1|H_int|1,0>|^2; here we provide standard single-mode RWA Purcell
    (g/Delta)^2 * kappa and the beyond-RWA dispersive dressing sum P_cav^{(1)}.
    """
    chi = np.asarray(chi_full_ghz, dtype=np.float64)
    nb = np.asarray(n_bar, dtype=np.float64)
    delta = np.asarray(delta_ghz, dtype=np.float64)
    kap = np.asarray(kappa_ghz, dtype=np.float64)

    gamma_m_ghz = 2.0 * kap * (chi ** 2) * nb / (kap ** 2 + chi ** 2)
    gamma_p_rwa_ghz = ((g01_ghz / delta) ** 2) * kap
    ratio = gamma_m_ghz / gamma_p_rwa_ghz
    # Convert to physical rates (1/us) and times (us)
    # Rate in rad/ns = 2*pi * f_GHz, so 1/us = 1000 * 2*pi * f_GHz
    t1_purcell_us = 1.0 / (TWO_PI * gamma_p_rwa_ghz * 1e3)
    tau_m_ns = 1.0 / (TWO_PI * np.maximum(gamma_m_ghz, 1e-30))
    out: dict[str, Any] = {
        "gamma_m_ghz": gamma_m_ghz,
        "gamma_p_rwa_ghz": gamma_p_rwa_ghz,
        "gamma_m_over_gamma_p": ratio,
        "t1_purcell_us": t1_purcell_us,
        "tau_m_ns": tau_m_ns,
    }
    if f01_ghz is not None and f_r_ghz is not None:
        f01 = np.asarray(f01_ghz, dtype=np.float64)
        fr = np.asarray(f_r_ghz, dtype=np.float64)
        # Single-mode non-RWA qubit hybridization weight with resonator:
        # (g/(f01-fr))^2 + (g/(f01+fr))^2 (sum of co- and counter-rotating photon weights)
        # Note: for capacitive bath spectral density at f01, Lorentzian resonator mode gives
        # gamma_P = kappa * (g/(f01-fr))^2 * (f01/fr) in circuit models; report standard RWA
        # and explicit Bloch-Siegert correction separately.
        out["p_cav_bs_correction"] = (g01_ghz / (f01 + fr)) ** 2
    return out


def floquet_propagator_and_populations(
    evals_ghz: np.ndarray,
    n_op_eig: np.ndarray,
    g_charge_ghz: float,
    f_r_ghz: float,
    n_bar: float,
    n_steps: int = 128,
    compute_avg_pops: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Compute one-period Floquet operator U(T) for driven transmon.

    Hamiltonian (in GHz, H_rad = 2*pi * H_GHz):
      H(t)/h = diag(evals_ghz) + 2 * g_charge * sqrt(n_bar) * cos(2*pi * f_r * t) * n_op_eig

    Uses 2nd-order symmetric Strang splitting with pre-diagonalized n_op_eig so that
    every step is strictly unitary (exact to ~1e-14) and O(dt^2) accurate.
    Using cosine sampled at midpoints t_m = (m + 0.5)*T / n_steps achieves high accuracy
    and exact time-reversal symmetry U(T)^T = U(T) when H(T-t) = H(t).

    Returns
    -------
    quasi_ghz : (N,) float64
        Floquet quasienergies in [-f_r/2, f_r/2) (GHz), sorted by eigenmode index.
    modes_t0 : (N, N) complex128
        Floquet eigenstates |phi_a(0)> in the bare eigenbasis (columns).
    avg_pops : (N, N) float64
        Period-averaged bare-state populations avg_pops[k, a] = (1/T) int_0^T |<k|phi_a(t)>|^2 dt.
        (Equals |modes_t0|^2 if compute_avg_pops is False.)
    unitarity_err : float
        Frobenius norm ||U^dag U - I||_F.
    """
    n_lev = len(evals_ghz)
    if n_bar <= 0.0:
        # Exact zero-drive analytical Floquet states
        quasi = ((evals_ghz + 0.5 * f_r_ghz) % f_r_ghz) - 0.5 * f_r_ghz
        modes = np.eye(n_lev, dtype=np.complex128)
        avg_pops = np.eye(n_lev, dtype=np.float64)
        return quasi.astype(np.float64), modes, avg_pops, 0.0

    # Diagonalize static bare dipole operator once: n_op_eig = Q @ diag(lam) @ Q^T
    lam, q_mat = eigh(n_op_eig)
    q_mat_t = q_mat.T

    period_ns = 1.0 / f_r_ghz
    dt = period_ns / n_steps
    # Half-step bare evolution phases: exp(-i * 2*pi * E_k * dt/2)
    # Shift energies by E_0 to avoid large global phase wrapping
    e_shift = evals_ghz - evals_ghz[0]
    half_phase = np.exp(-1j * TWO_PI * e_shift * (0.5 * dt))
    full_phase = half_phase * half_phase

    # Midpoint times t_m = (m + 0.5) * dt
    t_mid = (np.arange(n_steps, dtype=np.float64) + 0.5) * dt
    drive_amp = 2.0 * g_charge_ghz * np.sqrt(n_bar)
    cos_vals = np.cos(TWO_PI * f_r_ghz * t_mid)

    # Accumulate U(T) and optionally store U(t_m) for period-averaged populations.
    # For Strang splitting: U(dt) = D_half @ Q @ exp(-i * 2*pi * drive_amp * cos(w*t_mid) * dt * lam) @ Q^T @ D_half
    u_cur = np.eye(n_lev, dtype=np.complex128)
    if compute_avg_pops:
        u_hist = np.empty((n_steps, n_lev, n_lev), dtype=np.complex128)
    else:
        u_hist = None

    # First half step
    u_cur = half_phase[:, None] * u_cur
    for m in range(n_steps):
        if compute_avg_pops:
            # Record state at step boundary before drive kick (or after first half step)
            # Better: record exact integer step t = m*dt (before half_phase) -> let's do exact integer steps
            pass
        kick = np.exp(-1j * TWO_PI * drive_amp * cos_vals[m] * dt * lam)
        # Apply Q @ diag(kick) @ Q^T to u_cur
        tmp = q_mat_t @ u_cur
        tmp *= kick[:, None]
        u_cur = q_mat @ tmp
        if m < n_steps - 1:
            u_cur *= full_phase[:, None]
            if compute_avg_pops:
                # State at t = (m+1)*dt is half_phase^{-1} * u_cur
                u_hist[m] = np.conj(half_phase)[:, None] * u_cur
        else:
            u_cur *= half_phase[:, None]
            if compute_avg_pops:
                u_hist[m] = u_cur

    unitarity_err = float(np.linalg.norm(u_cur.conj().T @ u_cur - np.eye(n_lev), ord="fro"))

    # Diagonalize unitary U(T) via eig (for unitary matrix, eigenvectors are orthogonal
    # except inside exact degeneracies; enforce orthonormalization via QR/SVD if needed,
    # or use Schur decomposition!). Schur decomposition of a unitary matrix is guaranteed
    # strictly unitary even at exact degeneracies!
    # Actually scipy.linalg.schur(u_cur, output='complex') gives strictly unitary Z and
    # diagonal T for normal matrices!
    from scipy.linalg import schur
    t_mat, modes = schur(u_cur, output="complex")
    eigs = np.diag(t_mat)
    # Verify normality (off-diagonal of T should be ~1e-14)
    # Quasienergy: U(T) |phi> = exp(-i * 2*pi * eps * T) |phi>
    # => eps = -angle(eig) / (2*pi * T) = -angle(eig) * f_r / (2*pi)
    # Undo E_0 shift modulo f_r so quasienergies match bare E_k mod f_r
    angles = np.angle(eigs)
    quasi_shifted = -angles * (f_r_ghz / TWO_PI)
    quasi_raw = quasi_shifted + evals_ghz[0]
    quasi = ((quasi_raw + 0.5 * f_r_ghz) % f_r_ghz) - 0.5 * f_r_ghz

    if compute_avg_pops:
        # For each time t_m (m=1..n_steps, uniform grid over [0, T]),
        # |phi_a(t_m)> = U(t_m) |phi_a(0)> (up to phase exp(+i eps t_m) which drops out of |.|^2)
        # Note u_hist[m] is U((m+1)*dt) for m=0..n_steps-1, covering the full period uniformly.
        # Compute mean_m |U(t_m) @ modes|^2 using batched matmul: (n_steps, N, N) @ (N, N)
        psi_hist = u_hist @ modes
        avg_pops = np.mean(psi_hist.real ** 2 + psi_hist.imag ** 2, axis=0)
    else:
        avg_pops = modes.real ** 2 + modes.imag ** 2

    return quasi.astype(np.float64), modes, avg_pops.astype(np.float64), unitarity_err


def save_h5_with_scales(
    path: str,
    datasets: dict[str, tuple[np.ndarray, list[str]]],
    axes: dict[str, tuple[np.ndarray, str]],
    attrs: dict[str, Any] | None = None,
) -> None:
    """Save float64 HDF5 file with proper dimension scales and axis_datasets paths.

    Parameters
    ----------
    path : str
        Destination HDF5 file path.
    datasets : dict[str, (array, [axis_name, ...])]
        Mapping from dataset path (e.g. 'results/evals') to (data, axis_names).
    axes : dict[str, (array, label)]
        Mapping from axis name (stored at '/axes/<name>') to (1D array, label).
    attrs : dict
        Root-level scalar/string metadata attributes.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with h5py.File(path, "w") as f:
        if attrs:
            for k, v in attrs.items():
                f.attrs[k] = v
        ax_grp = f.create_group("axes")
        ax_dsets: dict[str, h5py.Dataset] = {}
        ax_paths: dict[str, str] = {}
        for name, (arr, label) in axes.items():
            arr_f64 = np.asarray(arr, dtype=np.float64)
            ds = ax_grp.create_dataset(name, data=arr_f64, dtype=np.float64)
            ds.make_scale(label)
            ds.attrs["label"] = label
            ax_dsets[name] = ds
            ax_paths[name] = f"/axes/{name}"

        for ds_path, (data, ax_names) in datasets.items():
            arr = np.asarray(data, dtype=np.float64)
            ds = f.create_dataset(ds_path, data=arr, dtype=np.float64)
            if len(ax_names) != arr.ndim:
                raise ValueError(
                    f"Dataset {ds_path} has ndim={arr.ndim} but {len(ax_names)} axes: {ax_names}"
                )
            ordered_paths = []
            for dim_idx, ax_name in enumerate(ax_names):
                ax_ds = ax_dsets[ax_name]
                if ax_ds.shape[0] != arr.shape[dim_idx]:
                    raise ValueError(
                        f"Axis {ax_name} length {ax_ds.shape[0]} != {ds_path}.shape[{dim_idx}]={arr.shape[dim_idx]}"
                    )
                ds.dims[dim_idx].attach_scale(ax_ds)
                ordered_paths.append(ax_paths[ax_name])
            ds.attrs["axis_datasets"] = np.array(ordered_paths, dtype=h5py.string_dtype())
