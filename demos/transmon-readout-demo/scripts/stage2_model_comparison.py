"""Stage 2: Model comparison at representative readout frequency (omega_r/2pi = 7.20 GHz).

Compares four descriptions of dispersive transmon readout as photon number n increases:
  1. Textbook 2nd-order dispersive / critical photon number n_crit = Delta^2 / (4 g^2)
  2. Exact quantized coupled Duffing/Kerr oscillator + resonator (max-overlap branch tracking)
  3. Exact quantized full cosine transmon + resonator (max-overlap branch tracking, Shillito et al.)
  4. Semiclassical Floquet driven cosine transmon (Strang split-operator propagator)

Evaluates both n_g = 0.0 and n_g = 0.15 at omega_r/2pi = 7.20 GHz (n_crit = 89.9),
plus red-detuned benchmark omega_r/2pi = 4.50 GHz (n_crit = 16.1, n_g = 0.0),
with multi-cutoff convergence ladders for both quantized ED (N_t, N_r) and Floquet (N_t, M_steps).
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

import json
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import eigh


E_J_GHZ = 14.0
E_C_GHZ = 0.28
G_01_GHZ = 0.10
OMEGA_R_GHZ = 7.20
OMEGA_R_RED_GHZ = 4.50
NG_ZERO = 0.0
NG_ION = 0.15
N_CHARGE_CUT = 60
N_MAX_TRACK = 95

QUANTIZED_LADDER = [(16, 125), (20, 145), (24, 165)]
FLOQUET_LADDER = [(20, 192), (24, 256), (28, 384)]


def bare_transmon_eigensystem(
    e_j: float, e_c: float, n_g: float, n_t: int, n_cut: int = N_CHARGE_CUT
) -> tuple[np.ndarray, np.ndarray]:
    """Return lowest n_t bare eigenenergies (GHz, shifted so E_0=0) and charge matrix n_eig."""
    n_vals = np.arange(-n_cut, n_cut + 1, dtype=np.float64)
    dim = n_vals.size
    h_mat = np.diag(4.0 * e_c * (n_vals - n_g) ** 2)
    off = -0.5 * e_j * np.ones(dim - 1, dtype=np.float64)
    h_mat += np.diag(off, k=1) + np.diag(off, k=-1)
    evals, evecs = eigh(h_mat, subset_by_index=[0, n_t - 1])
    n_op = np.diag(n_vals)
    for k in range(n_t - 1):
        if float(evecs[:, k + 1].T @ (n_op @ evecs[:, k])) < 0:
            evecs[:, k + 1] *= -1.0
    n_eig = evecs.T @ n_op @ evecs
    return evals - evals[0], n_eig


def run_quantized_branch_analysis(
    e_q: np.ndarray,
    x_q: np.ndarray,
    omega_r: float,
    g_eff: float,
    n_r: int,
    n_max_track: int = N_MAX_TRACK,
    n_branches: int = 4,
) -> dict[str, np.ndarray | float]:
    """Exact diagonalization of H = H_q + omega_r a^dag a + g_eff x_q (a + a^dag)
    followed by Shillito et al. maximum-overlap branch tracking along a^dag."""
    n_t = e_q.size
    dim = n_t * n_r

    h_mat = np.zeros((dim, dim), dtype=np.float64)
    diag_q = np.repeat(e_q, n_r)
    diag_r = np.tile(omega_r * np.arange(n_r, dtype=np.float64), n_t)
    np.fill_diagonal(h_mat, diag_q + diag_r)

    sqrt_m = np.sqrt(np.arange(1, n_r, dtype=np.float64))
    gx = g_eff * x_q
    idx = np.arange(n_r - 1)
    for k1 in range(n_t):
        r1 = k1 * n_r
        for k2 in range(n_t):
            val = gx[k1, k2]
            if abs(val) < 1e-14:
                continue
            r2 = k2 * n_r
            h_mat[r1 + idx, r2 + idx + 1] += val * sqrt_m
            h_mat[r1 + idx + 1, r2 + idx] += val * sqrt_m

    herm_err = float(np.max(np.abs(h_mat - h_mat.T)))
    evals, evecs = eigh(h_mat)

    psi_3d = evecs.reshape(n_t, n_r, dim)
    probs_k = np.sum(psi_3d ** 2, axis=1)
    k_vec = np.arange(n_t, dtype=np.float64)
    nt_all = k_vec @ probs_k
    p_noncomp_all = 1.0 - (probs_k[0] + probs_k[1])
    p_high_all = np.sum(probs_k[5:], axis=0) if n_t > 5 else np.zeros(dim)
    n_phot_all = np.arange(n_r, dtype=np.float64) @ np.sum(psi_3d ** 2, axis=0)

    branch_idx = np.zeros((n_branches, n_max_track + 1), dtype=np.int64)
    branch_ov = np.zeros((n_branches, n_max_track + 1), dtype=np.float64)
    used = np.zeros(dim, dtype=bool)

    for b in range(n_branches):
        bare_pos = b * n_r + 0
        ov = evecs[bare_pos, :] ** 2
        ov_masked = np.where(used, -1.0, ov)
        best = int(np.argmax(ov_masked))
        branch_idx[b, 0] = best
        branch_ov[b, 0] = float(ov[best])
        used[best] = True

    sqrt_m_col = np.sqrt(np.arange(1, n_r, dtype=np.float64))[None, :]
    for n in range(n_max_track):
        for b in range(n_branches):
            prev_vec = evecs[:, branch_idx[b, n]].reshape(n_t, n_r)
            adag_vec = np.zeros((n_t, n_r), dtype=np.float64)
            adag_vec[:, 1:] = prev_vec[:, :-1] * sqrt_m_col
            norm = float(np.linalg.norm(adag_vec))
            if norm > 0:
                adag_vec /= norm
            ov = (evecs.T @ adag_vec.ravel()) ** 2
            ov_masked = np.where(used, -1.0, ov)
            best = int(np.argmax(ov_masked))
            branch_idx[b, n + 1] = best
            branch_ov[b, n + 1] = float(ov[best])
            used[best] = True

    energies = evals[branch_idx]
    nt_branch = nt_all[branch_idx]
    p_noncomp_branch = p_noncomp_all[branch_idx]
    p_high_branch = p_high_all[branch_idx]
    n_phot_branch = n_phot_all[branch_idx]
    wr_branch = np.diff(energies, axis=1)
    chi_01 = wr_branch[1] - wr_branch[0]
    lamb_0 = float(wr_branch[0, 0] - omega_r)

    return {
        "herm_err": herm_err,
        "energies": energies,
        "nt_branch": nt_branch,
        "p_noncomp_branch": p_noncomp_branch,
        "p_high_branch": p_high_branch,
        "n_phot_branch": n_phot_branch,
        "branch_ov": branch_ov,
        "wr_branch": wr_branch,
        "chi_01": chi_01,
        "lamb_0": lamb_0,
    }


def run_floquet_branch_analysis(
    e_q: np.ndarray,
    n_eig: np.ndarray,
    omega_r: float,
    g_charge: float,
    n_bar_grid: np.ndarray,
    m_steps: int = 256,
) -> dict[str, np.ndarray | float]:
    """Semiclassical Floquet analysis of H_sc(t) = H_t + 2 g_c sqrt(n_bar) n_hat cos(omega_r t)
    using batched Strang split-operator propagation and maximum-overlap branch tracking."""
    n_t = e_q.size
    n_pts = n_bar_grid.size
    period_ns = 1.0 / omega_r
    dt = period_ns / m_steps

    lam_n, v_mat = eigh(n_eig)
    v_t = v_mat.T

    u_half = np.exp(-1j * 2.0 * np.pi * e_q * (0.5 * dt))
    a_mat = u_half[:, None] * v_mat
    b_mat = v_t * u_half[None, :]

    eps_t = 2.0 * g_charge * np.sqrt(n_bar_grid)
    t_mid = (np.arange(m_steps, dtype=np.float64) + 0.5) * dt
    cos_vals = np.cos(2.0 * np.pi * omega_r * t_mid)

    u_prop = np.broadcast_to(np.eye(n_t, dtype=np.complex128), (n_pts, n_t, n_t)).copy()
    for step in range(m_steps):
        drive_phase = np.exp(
            -1j * 2.0 * np.pi * (eps_t[:, None] * cos_vals[step]) * lam_n[None, :] * dt
        )
        tmp = np.matmul(b_mat[None, :, :], u_prop)
        tmp *= drive_phase[:, :, None]
        u_prop = np.matmul(a_mat[None, :, :], tmp)

    eye_t = np.eye(n_t, dtype=np.complex128)[None, :, :]
    unitarity_err = float(
        np.max(np.abs(np.matmul(np.conj(np.swapaxes(u_prop, 1, 2)), u_prop) - eye_t))
    )

    eigvals = np.zeros((n_pts, n_t), dtype=np.complex128)
    eigvecs = np.zeros((n_pts, n_t, n_t), dtype=np.complex128)
    for idx in range(n_pts):
        w, v = np.linalg.eig(u_prop[idx])
        v /= np.linalg.norm(v, axis=0, keepdims=True)
        eigvals[idx] = w
        eigvecs[idx] = v

    tracked_vecs = np.zeros((2, n_pts, n_t), dtype=np.complex128)
    tracked_quasi_wrapped = np.zeros((2, n_pts), dtype=np.float64)
    tracked_quasi_unfolded = np.zeros((2, n_pts), dtype=np.float64)

    for b in (0, 1):
        ov0 = np.abs(eigvecs[0, b, :]) ** 2
        j0 = int(np.argmax(ov0))
        tracked_vecs[b, 0] = eigvecs[0, :, j0]
        q0 = -np.angle(eigvals[0, j0]) / (2.0 * np.pi * period_ns)
        tracked_quasi_wrapped[b, 0] = q0
        tracked_quasi_unfolded[b, 0] = e_q[b]

    for idx in range(1, n_pts):
        used_step: set[int] = set()
        for b in (0, 1):
            prev_v = tracked_vecs[b, idx - 1]
            ov = np.abs(np.conj(prev_v) @ eigvecs[idx]) ** 2
            for u in used_step:
                ov[u] = -1.0
            best = int(np.argmax(ov))
            used_step.add(best)
            tracked_vecs[b, idx] = eigvecs[idx, :, best]
            q_cur = -np.angle(eigvals[idx, best]) / (2.0 * np.pi * period_ns)
            tracked_quasi_wrapped[b, idx] = q_cur
            dq = q_cur - tracked_quasi_wrapped[b, idx - 1]
            dq = (dq + 0.5 * omega_r) % omega_r - 0.5 * omega_r
            tracked_quasi_unfolded[b, idx] = tracked_quasi_unfolded[b, idx - 1] + dq

    k_vec = np.arange(n_t, dtype=np.float64)
    nt_avg = np.zeros((2, n_pts), dtype=np.float64)
    p_noncomp_avg = np.zeros((2, n_pts), dtype=np.float64)
    p_high_avg = np.zeros((2, n_pts), dtype=np.float64)

    for b in (0, 1):
        psi = tracked_vecs[b].copy()
        acc_nt = np.zeros(n_pts, dtype=np.float64)
        acc_nc = np.zeros(n_pts, dtype=np.float64)
        acc_hi = np.zeros(n_pts, dtype=np.float64)
        for step in range(m_steps):
            probs = np.abs(psi) ** 2
            acc_nt += probs @ k_vec
            acc_nc += 1.0 - (probs[:, 0] + probs[:, 1])
            if n_t > 5:
                acc_hi += np.sum(probs[:, 5:], axis=1)
            drive_phase = np.exp(
                -1j * 2.0 * np.pi * (eps_t[:, None] * cos_vals[step]) * lam_n[None, :] * dt
            )
            tmp = psi @ b_mat.T
            tmp *= drive_phase
            psi = tmp @ a_mat.T
        nt_avg[b] = acc_nt / m_steps
        p_noncomp_avg[b] = acc_nc / m_steps
        p_high_avg[b] = acc_hi / m_steps

    diff_quasi = tracked_quasi_unfolded[1] - tracked_quasi_unfolded[0]
    chi_01_fl = np.gradient(diff_quasi, n_bar_grid)

    return {
        "unitarity_err": unitarity_err,
        "quasi_unfolded": tracked_quasi_unfolded,
        "nt_avg": nt_avg,
        "p_noncomp_avg": p_noncomp_avg,
        "p_high_avg": p_high_avg,
        "chi_01": chi_01_fl,
    }


def first_threshold_crossing(
    n_grid: np.ndarray, values: np.ndarray, threshold: float
) -> float:
    """Return first n where values >= threshold, or nan if never crossed."""
    hits = np.where(values >= threshold)[0]
    return float(n_grid[hits[0]]) if hits.size > 0 else float("nan")


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    e_ref, n_ref = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ZERO, 28)
    w01 = float(e_ref[1] - e_ref[0])
    alpha = float((e_ref[2] - e_ref[1]) - w01)
    n01 = float(abs(n_ref[1, 0]))
    n12 = float(abs(n_ref[2, 1]))
    ratio_n12_sq = float((n12 / n01) ** 2)
    g_charge = G_01_GHZ / n01
    delta = w01 - OMEGA_R_GHZ
    n_crit = float(delta ** 2 / (4.0 * G_01_GHZ ** 2))
    chi_rwa_duff = float(2.0 * (G_01_GHZ ** 2) * alpha / (delta * (delta + alpha)))
    chi_rwa_cos = float(
        2.0 * (G_01_GHZ ** 2) / delta - ratio_n12_sq * (G_01_GHZ ** 2) / (delta + alpha)
    )

    delta_red = w01 - OMEGA_R_RED_GHZ
    n_crit_red = float(delta_red ** 2 / (4.0 * G_01_GHZ ** 2))

    n_bar_fl = np.linspace(0.0, float(N_MAX_TRACK), 2 * N_MAX_TRACK + 1)
    total_steps = len(QUANTIZED_LADDER) * 2 + len(FLOQUET_LADDER) + 4
    step_i = 0
    max_herm_err = 0.0
    max_unitarity_err = 0.0

    # 1. Quantized cosine ED convergence ladder at omega_r = 7.20 GHz, n_g = 0.0
    q_ng0: dict[str, dict[str, np.ndarray | float]] = {}
    for n_t, n_r in QUANTIZED_LADDER:
        step_i += 1
        print(f"[{step_i}/{total_steps}] Quantized cosine ED (7.20 GHz, n_g=0.0) N_t={n_t}, N_r={n_r}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ZERO, n_t)
        res = run_quantized_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, n_r, N_MAX_TRACK)
        max_herm_err = max(max_herm_err, float(res["herm_err"]))
        q_ng0[f"{n_t}_{n_r}"] = res

    # 2. Quantized cosine ED convergence ladder at omega_r = 7.20 GHz, n_g = 0.15 (exhibits strong ionization!)
    q_ng15: dict[str, dict[str, np.ndarray | float]] = {}
    for n_t, n_r in QUANTIZED_LADDER:
        step_i += 1
        print(f"[{step_i}/{total_steps}] Quantized cosine ED (7.20 GHz, n_g=0.15) N_t={n_t}, N_r={n_r}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ION, n_t)
        res = run_quantized_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, n_r, N_MAX_TRACK)
        max_herm_err = max(max_herm_err, float(res["herm_err"]))
        q_ng15[f"{n_t}_{n_r}"] = res

    # 3. Quantized Duffing/Kerr ED at omega_r = 7.20 GHz (n_g-independent!)
    step_i += 1
    print(f"[{step_i}/{total_steps}] Quantized Duffing/Kerr ED (7.20 GHz, N_t=15, N_r=165)", flush=True)
    n_t_duff = 15
    k_duff = np.arange(n_t_duff, dtype=np.float64)
    e_duff = k_duff * w01 + 0.5 * k_duff * (k_duff - 1.0) * alpha
    b_op = np.diag(np.sqrt(np.arange(1, n_t_duff, dtype=np.float64)), k=1)
    x_duff = b_op + b_op.T
    duff_res = run_quantized_branch_analysis(e_duff, x_duff, OMEGA_R_GHZ, G_01_GHZ, 165, N_MAX_TRACK)
    max_herm_err = max(max_herm_err, float(duff_res["herm_err"]))

    # 4. Floquet convergence ladder at omega_r = 7.20 GHz, n_g = 0.15 (plus n_g = 0.0 reference)
    fl_ng15: dict[str, dict[str, np.ndarray | float]] = {}
    for n_t, m_steps in FLOQUET_LADDER:
        step_i += 1
        print(f"[{step_i}/{total_steps}] Floquet cosine (7.20 GHz, n_g=0.15) N_t={n_t}, M={m_steps}", flush=True)
        e_q, n_eig = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ION, n_t)
        res = run_floquet_branch_analysis(e_q, n_eig, OMEGA_R_GHZ, g_charge, n_bar_fl, m_steps)
        max_unitarity_err = max(max_unitarity_err, float(res["unitarity_err"]))
        fl_ng15[f"{n_t}_{m_steps}"] = res

    step_i += 1
    print(f"[{step_i}/{total_steps}] Floquet cosine (7.20 GHz, n_g=0.0) reference", flush=True)
    e_q0, n_eig0 = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ZERO, 28)
    fl_ng0 = run_floquet_branch_analysis(e_q0, n_eig0, OMEGA_R_GHZ, g_charge, n_bar_fl, 384)
    max_unitarity_err = max(max_unitarity_err, float(fl_ng0["unitarity_err"]))

    # 5. Red-detuned benchmark omega_r = 4.50 GHz, n_g = 0.0 (cosine vs Duffing)
    step_i += 1
    print(f"[{step_i}/{total_steps}] Red-detuned benchmark (4.50 GHz, n_g=0.0): Cosine vs Duffing", flush=True)
    n_max_red = 30
    e_qr, n_eigr = bare_transmon_eigensystem(E_J_GHZ, E_C_GHZ, NG_ZERO, 20)
    q_red_cos = run_quantized_branch_analysis(e_qr, n_eigr, OMEGA_R_RED_GHZ, g_charge, 90, n_max_red)
    q_red_duff = run_quantized_branch_analysis(e_duff, x_duff, OMEGA_R_RED_GHZ, G_01_GHZ, 90, n_max_red)
    max_herm_err = max(max_herm_err, float(q_red_cos["herm_err"]), float(q_red_duff["herm_err"]))

    step_i += 1
    print(f"[{step_i}/{total_steps}] Saving HDF5 datasets and 3-panel comparison figure", flush=True)

    ref_key = f"{QUANTIZED_LADDER[-1][0]}_{QUANTIZED_LADDER[-1][1]}"
    fl_key = f"{FLOQUET_LADDER[-1][0]}_{FLOQUET_LADDER[-1][1]}"
    q0_ref = q_ng0[ref_key]
    q15_ref = q_ng15[ref_key]
    fl15_ref = fl_ng15[fl_key]
    n_phot_grid = np.arange(N_MAX_TRACK + 1, dtype=np.float64)
    n_phot_red = np.arange(n_max_red + 1, dtype=np.float64)

    n_ion_q15_0 = first_threshold_crossing(n_phot_grid, q15_ref["nt_branch"][0], 1.0)
    n_ion_fl15_0 = first_threshold_crossing(n_bar_fl, fl15_ref["nt_avg"][0], 1.0)
    n_ion_red_cos_1 = first_threshold_crossing(n_phot_red, q_red_cos["nt_branch"][1] - 1.0, 1.0)
    n_ion_red_cos_0 = first_threshold_crossing(n_phot_red, q_red_cos["nt_branch"][0], 1.0)
    n_ion_red_duff_1 = first_threshold_crossing(n_phot_red, q_red_duff["nt_branch"][1] - 1.0, 1.0)

    # Convergence ladders
    conv_q_chi0 = [float(q_ng0[f"{nt}_{nr}"]["chi_01"][0]) for nt, nr in QUANTIZED_LADDER]
    conv_q_chi25 = [float(q_ng0[f"{nt}_{nr}"]["chi_01"][25]) for nt, nr in QUANTIZED_LADDER]
    conv_q15_nion0 = [
        first_threshold_crossing(n_phot_grid, q_ng15[f"{nt}_{nr}"]["nt_branch"][0], 1.0)
        for nt, nr in QUANTIZED_LADDER
    ]
    conv_q15_nt0_60 = [float(q_ng15[f"{nt}_{nr}"]["nt_branch"][0, 60]) for nt, nr in QUANTIZED_LADDER]
    conv_fl15_nion0 = [
        first_threshold_crossing(n_bar_fl, fl_ng15[f"{nt}_{ms}"]["nt_avg"][0], 1.0)
        for nt, ms in FLOQUET_LADDER
    ]

    # Save HDF5
    h5_path = runs_dir / "stage2_model_comparison.h5"
    with h5py.File(h5_path, "w") as hf:
        hf.attrs["omega_r_GHz"] = OMEGA_R_GHZ
        hf.attrs["omega_r_red_GHz"] = OMEGA_R_RED_GHZ
        hf.attrs["omega_01_GHz"] = w01
        hf.attrs["alpha_GHz"] = alpha
        hf.attrs["Delta_GHz"] = delta
        hf.attrs["n_crit"] = n_crit
        hf.attrs["n_crit_red"] = n_crit_red
        hf.attrs["ratio_n12_sq"] = ratio_n12_sq
        hf.create_dataset("n_phot_grid", data=n_phot_grid)
        hf.create_dataset("n_bar_floquet", data=n_bar_fl)
        hf.create_dataset("n_phot_red", data=n_phot_red)
        hf.create_dataset("quantized_ng0/nt_branch", data=q0_ref["nt_branch"])
        hf.create_dataset("quantized_ng0/chi_01_GHz", data=q0_ref["chi_01"])
        hf.create_dataset("quantized_ng15/nt_branch", data=q15_ref["nt_branch"])
        hf.create_dataset("quantized_ng15/chi_01_GHz", data=q15_ref["chi_01"])
        hf.create_dataset("quantized_duffing/nt_branch", data=duff_res["nt_branch"])
        hf.create_dataset("quantized_duffing/chi_01_GHz", data=duff_res["chi_01"])
        hf.create_dataset("floquet_ng0/nt_avg", data=fl_ng0["nt_avg"])
        hf.create_dataset("floquet_ng0/chi_01_GHz", data=fl_ng0["chi_01"])
        hf.create_dataset("floquet_ng15/nt_avg", data=fl15_ref["nt_avg"])
        hf.create_dataset("floquet_ng15/chi_01_GHz", data=fl15_ref["chi_01"])
        hf.create_dataset("red_4p5GHz/cosine_nt_branch", data=q_red_cos["nt_branch"])
        hf.create_dataset("red_4p5GHz/duffing_nt_branch", data=q_red_duff["nt_branch"])

    # 3-panel publication figure
    plt.rcParams.update({
        "font.size": 9.8,
        "axes.labelsize": 10.2,
        "axes.titlesize": 10.6,
        "legend.fontsize": 8.0,
    })
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.5), dpi=200)

    # Panel A: 7.20 GHz branch excitation N_t (Duffing vs Cosine ng=0 vs Cosine ng=0.15 vs Floquet)
    ax = axes[0]
    ax.plot(n_phot_grid, duff_res["nt_branch"][0], "--", color="#dc2626", lw=1.8, label=r"Duffing $|0\rangle$ (all $n_g$)")
    ax.plot(n_phot_grid, q0_ref["nt_branch"][0], ":", color="#64748b", lw=1.8, label=r"Cosine ED $|0\rangle$ ($n_g=0$)")
    ax.plot(n_phot_grid, q15_ref["nt_branch"][0], "o-", color="#1d4ed8", lw=1.7, ms=3.0, label=r"Cosine ED $|0\rangle$ ($n_g=0.15$)")
    ax.plot(n_bar_fl, fl15_ref["nt_avg"][0], "-", color="#06b6d4", lw=1.5, alpha=0.9, label=r"Floquet $|0\rangle$ ($n_g=0.15$)")
    ax.plot(n_phot_grid, q15_ref["nt_branch"][1], "s-", color="#0f766e", lw=1.4, ms=2.4, alpha=0.85, label=r"Cosine ED $|1\rangle$ ($n_g=0.15$)")
    ax.axvline(n_crit, color="#334155", ls="-.", lw=1.3, label=rf"$n_{{\mathrm{{crit}}}} = {n_crit:.1f}$")
    ax.axvline(n_ion_q15_0, color="#1d4ed8", ls=":", lw=1.3)
    ax.text(n_ion_q15_0 - 2.0, 6.2, rf"$n_{{\mathrm{{ion}}}}^{{(0)}} = {n_ion_q15_0:.0f}$", color="#1d4ed8", ha="right", fontsize=8.8, fontweight="bold")
    ax.set_xlabel(r"Resonator photon number $n$ (or $\bar{n}$)")
    ax.set_ylabel(r"Mean transmon excitation $\langle \hat{N}_t \rangle$")
    ax.set_title(r"(a) $\omega_r/2\pi = 7.20$ GHz: Ionization Below $n_{\mathrm{crit}}$")
    ax.set_xlim(0, N_MAX_TRACK)
    ax.set_ylim(-0.3, 8.2)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92)

    # Panel B: 7.20 GHz dispersive shift chi_01(n)
    ax2 = axes[1]
    n_chi = np.arange(N_MAX_TRACK, dtype=np.float64)
    ax2.axhline(chi_rwa_duff * 1e3, color="#64748b", ls=":", lw=1.6, label=rf"Textbook RWA ({chi_rwa_duff*1e3:.2f} MHz)")
    ax2.plot(n_chi, duff_res["chi_01"] * 1e3, "--", color="#dc2626", lw=1.8, label=rf"Duffing ED ({duff_res['chi_01'][0]*1e3:.2f} MHz)")
    ax2.plot(n_chi, q0_ref["chi_01"] * 1e3, "-", color="#475569", lw=1.7, label=rf"Cosine ED $n_g=0$ ({q0_ref['chi_01'][0]*1e3:.2f} MHz)")
    ax2.plot(n_chi, q15_ref["chi_01"] * 1e3, "o-", color="#1d4ed8", lw=1.4, ms=2.6, label=r"Cosine ED $n_g=0.15$")
    ax2.plot(n_bar_fl, fl15_ref["chi_01"] * 1e3, "-", color="#06b6d4", lw=1.2, alpha=0.85, label=r"Floquet $n_g=0.15$")
    ax2.axvline(n_crit, color="#334155", ls="-.", lw=1.3)
    ax2.set_xlabel(r"Resonator photon number $n$ (or $\bar{n}$)")
    ax2.set_ylabel(r"Dispersive shift $\chi_{01}(n)/2\pi$ (MHz)")
    ax2.set_title(r"(b) 23% $\chi_{01}(0)$ Offset & Ionization Collapse")
    ax2.set_xlim(0, N_MAX_TRACK)
    ax2.set_ylim(-3.2, 1.8)
    ax2.grid(True, alpha=0.28)
    ax2.legend(loc="upper left", frameon=True, framealpha=0.92)

    # Panel C: Red-detuned omega_r = 4.50 GHz (n_crit = 16.1), n_g = 0
    ax3 = axes[2]
    ax3.plot(n_phot_red, q_red_duff["nt_branch"][0], ":", color="#fca5a5", lw=1.8, label=r"Duffing $|0\rangle$")
    ax3.plot(n_phot_red, q_red_duff["nt_branch"][1], "--", color="#dc2626", lw=1.8, label=r"Duffing $|1\rangle$")
    ax3.plot(n_phot_red, q_red_cos["nt_branch"][0], "o-", color="#1d4ed8", lw=1.7, ms=3.5, label=r"Cosine ED $|0\rangle$ ($n_g=0$)")
    ax3.plot(n_phot_red, q_red_cos["nt_branch"][1], "s-", color="#0f766e", lw=1.7, ms=3.5, label=r"Cosine ED $|1\rangle$ ($n_g=0$)")
    ax3.axvline(n_crit_red, color="#334155", ls="-.", lw=1.3, label=rf"$n_{{\mathrm{{crit}}}} = {n_crit_red:.1f}$")
    if np.isfinite(n_ion_red_cos_1):
        ax3.axvline(n_ion_red_cos_1, color="#0f766e", ls=":", lw=1.3)
        ax3.text(n_ion_red_cos_1 - 0.5, 4.6, rf"$n_{{\mathrm{{ion}}}}^{{(1)}} = {n_ion_red_cos_1:.0f}$", color="#0f766e", ha="right", fontsize=8.8, fontweight="bold")
    ax3.set_xlabel(r"Resonator photon number $n$")
    ax3.set_ylabel(r"Mean transmon excitation $\langle \hat{N}_t \rangle$")
    ax3.set_title(r"(c) Red-Detuned $\omega_r/2\pi = 4.50$ GHz ($n_g = 0$)")
    ax3.set_xlim(0, n_max_red)
    ax3.set_ylim(-0.3, 6.2)
    ax3.grid(True, alpha=0.28)
    ax3.legend(loc="upper left", frameon=True, framealpha=0.92)

    fig.suptitle(
        r"Dispersive & Duffing Breakdown vs. Exact Cosine Transmon ($E_J/E_C = 50$, $g/2\pi = 0.10$ GHz)",
        fontsize=11.5, fontweight="bold", y=1.02
    )
    fig.tight_layout()
    fig_path = runs_dir / "fig2_model_comparison_branches.png"
    fig.savefig(fig_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    # Floquet vs Quantized agreement before ionization at n_g = 0.15 (n = 1..45)
    n_chk = np.arange(1, 46, dtype=int)
    max_fl_vs_q_chi_mhz = float(np.max(np.abs(fl15_ref["chi_01"][2 * n_chk] - q15_ref["chi_01"][n_chk])) * 1e3)
    max_fl_vs_q_nt0 = float(np.max(np.abs(fl15_ref["nt_avg"][0, 2 * n_chk] - q15_ref["nt_branch"][0, n_chk])))

    summary = {
        "omega_r_GHz": OMEGA_R_GHZ,
        "Delta_GHz": delta,
        "n_crit": n_crit,
        "ratio_n12_over_n01_sq": ratio_n12_sq,
        "chi_rwa_duffing_MHz": chi_rwa_duff * 1e3,
        "chi_rwa_cosine_MHz": chi_rwa_cos * 1e3,
        "chi_duff_n0_MHz": float(duff_res["chi_01"][0] * 1e3),
        "chi_cos_n0_MHz": float(q0_ref["chi_01"][0] * 1e3),
        "chi_cos_n90_ng0_MHz": float(q0_ref["chi_01"][90] * 1e3),
        "chi_duff_rel_err_at_n0": float(abs(duff_res["chi_01"][0] - q0_ref["chi_01"][0]) / abs(q0_ref["chi_01"][0])),
        "n_ion_q_7p2_ng15_b0": n_ion_q15_0,
        "n_ion_fl_7p2_ng15_b0": n_ion_fl15_0,
        "nt0_at_n60_ng15_q": float(q15_ref["nt_branch"][0, 60]),
        "n_crit_red_4p5": n_crit_red,
        "n_ion_red_cos_b1": n_ion_red_cos_1,
        "n_ion_red_cos_b0": n_ion_red_cos_0,
        "n_ion_red_duff_b1": n_ion_red_duff_1,
        "max_fl_vs_q_chi_n1_45_MHz": max_fl_vs_q_chi_mhz,
        "max_fl_vs_q_nt0_n1_45": max_fl_vs_q_nt0,
        "max_herm_err": max_herm_err,
        "max_unitarity_err": max_unitarity_err,
        "conv_q_chi0_GHz": conv_q_chi0,
        "conv_q_chi25_GHz": conv_q_chi25,
        "conv_q15_nion0": conv_q15_nion0,
        "conv_q15_nt0_60": conv_q15_nt0_60,
        "conv_fl15_nion0": conv_fl15_nion0,
    }
    (runs_dir / "stage2_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
