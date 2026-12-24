"""Stage 2: Semiclassical Floquet benchmark — full cosine vs. Kerr/Duffing & n_g sensitivity.

Solves the time-periodic driven transmon Hamiltonian
    H_sc(t) / h = 4 E_C (n_hat - n_g)^2 - E_J cos(phi_hat) + 2 g_ch sqrt(n_bar) cos(2 pi f_d t) n_hat
and the matched normal-ordered Kerr/Duffing oscillator
    H_Duff(t) / h = f_01 b^dag b + (alpha/2) b^dag b^dag b b + 2 g_01 sqrt(n_bar) cos(2 pi f_d t) (b + b^dag)
using a vectorized 4th-order unitary Yoshida split-operator Floquet propagator.

At benchmark readout frequency f_d = 7.5 GHz (n_crit = 120.6), verifies multi-cutoff
convergence (N_ch, M_steps, dn_bar) directly on the high-power ionization thresholds
and excited-state leakage, compares full cosine vs. Kerr/Duffing, quantifies the
strong offset-charge dependence of ionization across n_g in [0, 0.5], and measures
the avoided-crossing gaps driving measurement-induced state transitions (MIST).
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import matplotlib
import numpy as np
from scipy.linalg import eigh
from scipy.optimize import linear_sum_assignment
from scipy.special import gammaln

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ASSERT_CONVENTION(hbar == '1')
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

EJ_GHZ = 14.0
EC_GHZ = 0.28
G01_GHZ = 0.10
FD_BENCH_GHZ = 7.5
NG_CONV_POINT = 0.30
N_TRACK = 12
ION_DELTA_NT = 1.0  # Macroscopic branch jump |N_t^(j) - j| >= 1.0

# Yoshida 4th-order symmetric composition weights
_W1 = 1.0 / (2.0 - 2.0 ** (1.0 / 3.0))
_W0 = -(2.0 ** (1.0 / 3.0)) / (2.0 - 2.0 ** (1.0 / 3.0))
_YOSHIDA_C = np.array([0.5 * _W1, 0.5 * (_W1 + _W0), 0.5 * (_W1 + _W0), 0.5 * _W1])
_YOSHIDA_D = np.array([_W1, _W0, _W1])


class CosineFloquetEngine:
    """Vectorized 4th-order unitary Yoshida Floquet solver for the full cosine transmon."""

    def __init__(self, ej: float, ec: float, n_ch: int) -> None:
        self.ej = ej
        self.ec = ec
        self.n_ch = n_ch
        self.charges = np.arange(-n_ch, n_ch + 1, dtype=np.float64)
        self.dim = len(self.charges)
        b_mat = np.zeros((self.dim, self.dim), dtype=np.float64)
        off = -0.5 * ej * np.ones(self.dim - 1, dtype=np.float64)
        b_mat += np.diag(off, k=1) + np.diag(off, k=-1)
        self.b_evals, self.b_vecs = eigh(b_mat)
        self.b_vecs_t = self.b_vecs.T.copy()

        e0, v0 = self.bare_eigensystem(0.0)
        self.f01_ng0 = float(e0[1] - e0[0])
        self.alpha_ng0 = float((e0[2] - e0[1]) - (e0[1] - e0[0]))
        self.n01_ng0 = float(abs(np.sum(v0[:, 0] * self.charges * v0[:, 1])))
        self.g_ch = G01_GHZ / self.n01_ng0

    def bare_eigensystem(self, ng: float) -> tuple[np.ndarray, np.ndarray]:
        h0 = np.diag(4.0 * self.ec * (self.charges - ng) ** 2)
        off = -0.5 * self.ej * np.ones(self.dim - 1, dtype=np.float64)
        h0 += np.diag(off, k=1) + np.diag(off, k=-1)
        return eigh(h0)

    def batched_sweep(
        self,
        fd_ghz: float,
        ng: float,
        nbar_grid: np.ndarray,
        n_track: int = N_TRACK,
        n_steps: int = 80,
        n_samples: int = 10,
    ) -> dict[str, np.ndarray]:
        """Propagate all n_bar values in parallel and track Floquet branches via max overlap."""
        n_pts = len(nbar_grid)
        d = self.dim
        period = 1.0 / fd_ghz
        dt = period / n_steps
        sample_stride = max(1, n_steps // n_samples)
        omega_d = 2.0 * np.pi * fd_ghz
        two_pi_dt = 2.0 * np.pi * dt
        eps_arr = 2.0 * self.g_ch * np.sqrt(nbar_grid)

        u_b_c1 = (self.b_vecs * np.exp(-1j * 2.0 * np.pi * (_YOSHIDA_C[0] * dt) * self.b_evals)) @ self.b_vecs_t
        u_b_c2 = (self.b_vecs * np.exp(-1j * 2.0 * np.pi * (_YOSHIDA_C[1] * dt) * self.b_evals)) @ self.b_vecs_t
        u_b_c1_pair = u_b_c1 @ u_b_c1
        a_static = 4.0 * self.ec * (self.charges - ng) ** 2

        u_mat = np.broadcast_to(np.eye(d, dtype=np.complex128), (n_pts, d, d)).copy()
        samples: list[np.ndarray] = [u_mat.copy()]

        t = 0.0
        u_mat = u_b_c1 @ u_mat
        t += _YOSHIDA_C[0] * dt

        for step in range(n_steps):
            p1 = -two_pi_dt * _YOSHIDA_D[0] * (
                a_static[None, :] + (eps_arr * np.cos(omega_d * t))[:, None] * self.charges[None, :]
            )
            u_mat *= np.exp(1j * p1)[:, :, None]
            u_mat = u_b_c2 @ u_mat
            t += _YOSHIDA_C[1] * dt

            p2 = -two_pi_dt * _YOSHIDA_D[1] * (
                a_static[None, :] + (eps_arr * np.cos(omega_d * t))[:, None] * self.charges[None, :]
            )
            u_mat *= np.exp(1j * p2)[:, :, None]
            u_mat = u_b_c2 @ u_mat
            t += _YOSHIDA_C[2] * dt

            p3 = -two_pi_dt * _YOSHIDA_D[2] * (
                a_static[None, :] + (eps_arr * np.cos(omega_d * t))[:, None] * self.charges[None, :]
            )
            u_mat *= np.exp(1j * p3)[:, :, None]

            is_sample = ((step + 1) % sample_stride == 0) and (step + 1 < n_steps)
            if step + 1 == n_steps:
                u_mat = u_b_c1 @ u_mat
                t += _YOSHIDA_C[3] * dt
            elif is_sample:
                u_mat = u_b_c1 @ u_mat
                t += _YOSHIDA_C[3] * dt
                samples.append(u_mat.copy())
                u_mat = u_b_c1 @ u_mat
                t += _YOSHIDA_C[0] * dt
            else:
                u_mat = u_b_c1_pair @ u_mat
                t += (_YOSHIDA_C[3] + _YOSHIDA_C[0]) * dt

        unitarity_err = float(np.max(np.abs(u_mat[-1].conj().T @ u_mat[-1] - np.eye(d))))
        evals, evecs = np.linalg.eig(u_mat)  # (n_pts, d), (n_pts, d, d)
        evecs /= np.linalg.norm(evecs, axis=1, keepdims=True)
        phases = -np.angle(evals) / (2.0 * np.pi)
        q_all = ((phases + 0.5) % 1.0 - 0.5) * fd_ghz

        bare_evals, bare_vecs = self.bare_eigensystem(ng)
        bare_vecs_t = bare_vecs.T

        prev = bare_vecs[:, :n_track].astype(np.complex128)
        chosen_vecs = np.zeros((n_pts, d, n_track), dtype=np.complex128)
        quasi = np.zeros((n_pts, n_track), dtype=np.float64)
        step_ov = np.ones((n_pts, n_track), dtype=np.float64)

        for k in range(n_pts):
            if nbar_grid[k] == 0.0:
                chosen_vecs[k] = bare_vecs[:, :n_track]
                quasi[k] = ((bare_evals[:n_track] / fd_ghz + 0.5) % 1.0 - 0.5) * fd_ghz
                prev = chosen_vecs[k]
                continue
            ov = np.abs(prev.conj().T @ evecs[k]) ** 2
            rows, cols = linear_sum_assignment(-ov)
            chosen_idx = np.zeros(n_track, dtype=np.int64)
            for r, c in zip(rows, cols):
                chosen_idx[r] = c
                step_ov[k, r] = ov[r, c]
            chosen_vecs[k] = evecs[k][:, chosen_idx]
            quasi[k] = q_all[k, chosen_idx]
            prev = chosen_vecs[k]

        level_w = np.arange(d, dtype=np.float64)
        nt_avg = np.zeros((n_pts, n_track), dtype=np.float64)
        p_ge3 = np.zeros((n_pts, n_track), dtype=np.float64)
        for u_s in samples:
            psi_t = u_s @ chosen_vecs  # (n_pts, d, n_track)
            probs = np.abs(np.einsum("md,bdk->bmk", bare_vecs_t, psi_t)) ** 2
            nt_avg += np.einsum("m,bmk->bk", level_w, probs)
            p_ge3 += np.sum(probs[:, 3:, :], axis=1)
        nt_avg /= len(samples)
        p_ge3 /= len(samples)

        return {
            "quasi_GHz": quasi,
            "nt_avg": nt_avg,
            "p_ge3": p_ge3,
            "step_overlap": step_ov,
            "unitarity_err": np.array(unitarity_err, dtype=np.float64),
        }


class DuffingFloquetEngine:
    """Vectorized 4th-order unitary Yoshida Floquet solver for normal-ordered Kerr/Duffing."""

    def __init__(self, f01: float, alpha: float, n_fock: int) -> None:
        self.f01 = f01
        self.alpha = alpha
        self.dim = n_fock
        m = np.arange(n_fock, dtype=np.float64)
        self.h0_diag = f01 * m + 0.5 * alpha * m * (m - 1.0)
        off = np.sqrt(np.arange(1, n_fock, dtype=np.float64))
        x_mat = np.diag(off, k=1) + np.diag(off, k=-1)
        self.x_evals, self.x_vecs = eigh(x_mat)
        self.x_vecs_t = self.x_vecs.T.copy()

    def batched_sweep(
        self,
        fd_ghz: float,
        nbar_grid: np.ndarray,
        n_track: int = 8,
        n_steps: int = 80,
        n_samples: int = 10,
    ) -> dict[str, np.ndarray]:
        n_pts = len(nbar_grid)
        d = self.dim
        period = 1.0 / fd_ghz
        dt = period / n_steps
        sample_stride = max(1, n_steps // n_samples)
        omega_d = 2.0 * np.pi * fd_ghz
        two_pi_dt = 2.0 * np.pi * dt
        eps_arr = 2.0 * G01_GHZ * np.sqrt(nbar_grid)

        u_h0_c1 = np.exp(-1j * two_pi_dt * _YOSHIDA_C[0] * self.h0_diag)
        u_h0_c2 = np.exp(-1j * two_pi_dt * _YOSHIDA_C[1] * self.h0_diag)
        u_h0_c1_pair = u_h0_c1 * u_h0_c1

        u_mat = np.broadcast_to(np.eye(d, dtype=np.complex128), (n_pts, d, d)).copy()
        samples: list[np.ndarray] = [u_mat.copy()]

        t = 0.0
        u_mat *= u_h0_c1[None, :, None]
        t += _YOSHIDA_C[0] * dt

        for step in range(n_steps):
            for idx_d, d_w in enumerate(_YOSHIDA_D):
                amp = eps_arr * np.cos(omega_d * t)  # (n_pts,)
                u_x_phase = np.exp(-1j * two_pi_dt * d_w * amp[:, None] * self.x_evals[None, :])
                tmp = self.x_vecs_t @ u_mat
                tmp *= u_x_phase[:, :, None]
                u_mat = self.x_vecs @ tmp
                if idx_d < 2:
                    u_mat *= u_h0_c2[None, :, None]
                    t += _YOSHIDA_C[idx_d + 1] * dt

            is_sample = ((step + 1) % sample_stride == 0) and (step + 1 < n_steps)
            if step + 1 == n_steps:
                u_mat *= u_h0_c1[None, :, None]
                t += _YOSHIDA_C[3] * dt
            elif is_sample:
                u_mat *= u_h0_c1[None, :, None]
                t += _YOSHIDA_C[3] * dt
                samples.append(u_mat.copy())
                u_mat *= u_h0_c1[None, :, None]
                t += _YOSHIDA_C[0] * dt
            else:
                u_mat *= u_h0_c1_pair[None, :, None]
                t += (_YOSHIDA_C[3] + _YOSHIDA_C[0]) * dt

        evals, evecs = np.linalg.eig(u_mat)
        evecs /= np.linalg.norm(evecs, axis=1, keepdims=True)
        phases = -np.angle(evals) / (2.0 * np.pi)
        q_all = ((phases + 0.5) % 1.0 - 0.5) * fd_ghz

        prev = np.eye(d, n_track, dtype=np.complex128)
        chosen_vecs = np.zeros((n_pts, d, n_track), dtype=np.complex128)
        quasi = np.zeros((n_pts, n_track), dtype=np.float64)
        for k in range(n_pts):
            if nbar_grid[k] == 0.0:
                chosen_vecs[k] = np.eye(d, n_track, dtype=np.complex128)
                quasi[k] = ((self.h0_diag[:n_track] / fd_ghz + 0.5) % 1.0 - 0.5) * fd_ghz
                prev = chosen_vecs[k]
                continue
            ov = np.abs(prev.conj().T @ evecs[k]) ** 2
            rows, cols = linear_sum_assignment(-ov)
            chosen_idx = np.zeros(n_track, dtype=np.int64)
            for r, c in zip(rows, cols):
                chosen_idx[r] = c
            chosen_vecs[k] = evecs[k][:, chosen_idx]
            quasi[k] = q_all[k, chosen_idx]
            prev = chosen_vecs[k]

        level_w = np.arange(d, dtype=np.float64)
        nt_avg = np.zeros((n_pts, n_track), dtype=np.float64)
        p_ge3 = np.zeros((n_pts, n_track), dtype=np.float64)
        for u_s in samples:
            psi_t = u_s @ chosen_vecs
            probs = np.abs(psi_t) ** 2
            nt_avg += np.einsum("m,bmk->bk", level_w, probs)
            p_ge3 += np.sum(probs[:, 3:, :], axis=1)
        nt_avg /= len(samples)
        p_ge3 /= len(samples)
        return {"quasi_GHz": quasi, "nt_avg": nt_avg, "p_ge3": p_ge3}


def poisson_convolve_integer(vals_int: np.ndarray, nbar_eval: np.ndarray) -> np.ndarray:
    """Coherent-state Poisson average sum_n P_Pois(n; n_bar) * vals_int[n]."""
    n_int = np.arange(len(vals_int), dtype=np.float64)
    out = np.zeros(len(nbar_eval), dtype=np.float64)
    log_fact = gammaln(n_int + 1.0)
    for i, nb in enumerate(nbar_eval):
        if nb <= 0.0:
            out[i] = vals_int[0]
            continue
        log_w = n_int * np.log(nb) - nb - log_fact
        w = np.exp(log_w - np.max(log_w))
        w /= np.sum(w)
        out[i] = float(np.dot(w, vals_int))
    return out


def find_first_threshold(nbar_grid: np.ndarray, series: np.ndarray, thresh: float) -> float:
    idx = np.where(series >= thresh)[0]
    return float(nbar_grid[int(idx[0])]) if len(idx) > 0 else float("nan")


def unwrap_ac_stark_shift(quasi_0: np.ndarray, quasi_1: np.ndarray, fd_ghz: float, f01_bare: float) -> np.ndarray:
    diff_raw = (quasi_1 - quasi_0) / fd_ghz
    diff_unwrapped = np.unwrap(2.0 * np.pi * diff_raw) / (2.0 * np.pi) * fd_ghz
    shift_integer = np.round((f01_bare - diff_unwrapped[0]) / fd_ghz) * fd_ghz
    return diff_unwrapped + shift_integer


def _ng_worker(args: tuple[float, float, int, int, np.ndarray]) -> tuple[float, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    fd_ghz, ng_val, n_ch, n_steps, nbar_int = args
    eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=n_ch)
    res = eng.batched_sweep(fd_ghz, ng_val, nbar_int, n_track=N_TRACK, n_steps=n_steps, n_samples=10)
    return ng_val, res["nt_avg"][:, 0], res["nt_avg"][:, 1], res["p_ge3"][:, 0], res["p_ge3"][:, 1]


def measure_avoided_crossing_gap(
    eng: CosineFloquetEngine, fd_ghz: float, ng_val: float, n_center: float, bare_j: int, half_width: float = 3.0
) -> tuple[float, float]:
    """Scan finely around n_center and return (min_gap_MHz, n_at_min_gap)."""
    nb_scan = np.linspace(max(0.5, n_center - half_width), n_center + half_width, 61)
    res = eng.batched_sweep(fd_ghz, ng_val, np.concatenate([[0.0], nb_scan]), n_track=N_TRACK, n_steps=96, n_samples=4)
    # Better: compute min quasienergy separation among all eigenvalues near the tracked branch
    q_tr = res["quasi_GHz"][1:]  # (61, N_TRACK)
    min_gap = 1e9
    n_at_min = n_center
    for i, nb in enumerate(nb_scan):
        qj = q_tr[i, bare_j]
        for m in range(N_TRACK):
            if m == bare_j:
                continue
            dq = abs(((q_tr[i, m] - qj + 0.5 * fd_ghz) % fd_ghz) - 0.5 * fd_ghz)
            if dq < min_gap:
                min_gap = dq
                n_at_min = float(nb)
    return float(min_gap * 1e3), n_at_min


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    ref_eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=30)
    f01 = ref_eng.f01_ng0
    alpha = ref_eng.alpha_ng0
    delta = f01 - FD_BENCH_GHZ
    n_crit = float(delta ** 2 / (4.0 * G01_GHZ ** 2))
    chi1_rwa_ghz = float(2.0 * G01_GHZ ** 2 * alpha / (delta * (delta + alpha)))

    print(
        f"Benchmark f_d = {FD_BENCH_GHZ:.2f} GHz: f01 = {f01:.6f} GHz, alpha = {alpha:.6f} GHz, "
        f"Delta = {delta:.6f} GHz, n_crit = {n_crit:.2f}, chi1_RWA = {chi1_rwa_ghz*1e3:.3f} MHz"
    )

    # 1. Multi-cutoff convergence ladder on HIGH-POWER observables at f_d = 7.5 GHz, n_g = 0.30
    print("[1/5] Running multi-cutoff convergence ladder (N_ch, M_steps, dn_bar) on high-power ionization...")
    nbar_int = np.arange(0.0, 141.0, 1.0)  # Integer photon spacing dn_bar = 1.0 matching quantized Fock ladder
    nch_ladder = [18, 24, 30, 38]
    conv_nion_0_nch = []
    conv_nion_1_nch = []
    conv_p3_pois_n40_nch = []
    conv_f01_n30_nch = []

    for n_ch in nch_ladder:
        eng = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=n_ch)
        r = eng.batched_sweep(FD_BENCH_GHZ, NG_CONV_POINT, nbar_int, n_track=N_TRACK, n_steps=80, n_samples=10)
        n0 = find_first_threshold(nbar_int, np.abs(r["nt_avg"][:, 0] - 0.0), ION_DELTA_NT)
        n1 = find_first_threshold(nbar_int, np.abs(r["nt_avg"][:, 1] - 1.0), ION_DELTA_NT)
        p3_pois = poisson_convolve_integer(r["p_ge3"][:, 0], np.array([40.0]))[0]
        f01_ac = unwrap_ac_stark_shift(r["quasi_GHz"][:, 0], r["quasi_GHz"][:, 1], FD_BENCH_GHZ, f01)
        conv_nion_0_nch.append(n0)
        conv_nion_1_nch.append(n1)
        conv_p3_pois_n40_nch.append(float(p3_pois))
        conv_f01_n30_nch.append(float(f01_ac[30]))
        print(
            f"  N_ch={n_ch:2d} (dim={2*n_ch+1:2d}): n_ion^(0)={n0:5.1f}, n_ion^(1)={n1:5.1f}, "
            f"P_ge3^Pois(40)={p3_pois:.6f}, f01(30)={f01_ac[30]:.7f} GHz, unitarity={float(r['unitarity_err']):.2e}"
        )

    m_ladder = [48, 80, 128]
    eng_prod = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=30)
    conv_nion_0_m = []
    conv_nion_1_m = []
    conv_f01_n30_m = []
    for m_steps in m_ladder:
        r_m = eng_prod.batched_sweep(FD_BENCH_GHZ, NG_CONV_POINT, nbar_int, n_track=N_TRACK, n_steps=m_steps, n_samples=10)
        n0_m = find_first_threshold(nbar_int, np.abs(r_m["nt_avg"][:, 0] - 0.0), ION_DELTA_NT)
        n1_m = find_first_threshold(nbar_int, np.abs(r_m["nt_avg"][:, 1] - 1.0), ION_DELTA_NT)
        f01_m = unwrap_ac_stark_shift(r_m["quasi_GHz"][:, 0], r_m["quasi_GHz"][:, 1], FD_BENCH_GHZ, f01)
        conv_nion_0_m.append(n0_m)
        conv_nion_1_m.append(n1_m)
        conv_f01_n30_m.append(float(f01_m[30]))
        print(f"  M={m_steps:3d}: n_ion^(0)={n0_m:5.1f}, n_ion^(1)={n1_m:5.1f}, f01(30)={f01_m[30]:.9f} GHz")

    dn_ladder = [1.0, 0.5, 0.25]
    conv_nion_0_dn = []
    conv_nion_1_dn = []
    for dn in dn_ladder:
        nb_g = np.arange(0.0, 140.0 + 0.1 * dn, dn)
        r_dn = eng_prod.batched_sweep(FD_BENCH_GHZ, NG_CONV_POINT, nb_g, n_track=N_TRACK, n_steps=80, n_samples=10)
        n0_dn = find_first_threshold(nb_g, np.abs(r_dn["nt_avg"][:, 0] - 0.0), ION_DELTA_NT)
        n1_dn = find_first_threshold(nb_g, np.abs(r_dn["nt_avg"][:, 1] - 1.0), ION_DELTA_NT)
        conv_nion_0_dn.append(n0_dn)
        conv_nion_1_dn.append(n1_dn)
        print(f"  dn_bar={dn:4.2f}: n_ion^(0)={n0_dn:5.2f}, n_ion^(1)={n1_dn:5.2f}")

    # 2. High-resolution Cosine vs. Kerr/Duffing comparison at f_d = 7.5 GHz
    print("[2/5] Comparing full cosine (n_g = 0, 0.20, 0.30, 0.50) vs. Kerr/Duffing at f_d = 7.5 GHz...")
    nbar_fine = np.arange(0.0, 140.5, 0.5)
    res_cos_ng0 = eng_prod.batched_sweep(FD_BENCH_GHZ, 0.0, nbar_fine, n_track=N_TRACK, n_steps=80, n_samples=10)
    res_cos_ng020 = eng_prod.batched_sweep(FD_BENCH_GHZ, 0.20, nbar_fine, n_track=N_TRACK, n_steps=80, n_samples=10)
    res_cos_ng030 = eng_prod.batched_sweep(FD_BENCH_GHZ, 0.30, nbar_fine, n_track=N_TRACK, n_steps=80, n_samples=10)
    res_cos_ng050 = eng_prod.batched_sweep(FD_BENCH_GHZ, 0.50, nbar_fine, n_track=N_TRACK, n_steps=80, n_samples=10)

    duff14 = DuffingFloquetEngine(f01, alpha, n_fock=14)
    duff12 = DuffingFloquetEngine(f01, alpha, n_fock=12)
    res_duff14 = duff14.batched_sweep(FD_BENCH_GHZ, nbar_fine, n_track=8, n_steps=80, n_samples=10)
    res_duff12 = duff12.batched_sweep(FD_BENCH_GHZ, nbar_fine, n_track=8, n_steps=80, n_samples=10)

    # Measure exact avoided-crossing gaps at key resonances at f_d = 7.5 GHz
    gap_ng030_0_mhz, n_gap_ng030_0 = measure_avoided_crossing_gap(eng_prod, FD_BENCH_GHZ, 0.30, 45.0, 0, half_width=3.0)
    gap_ng030_1_mhz, n_gap_ng030_1 = measure_avoided_crossing_gap(eng_prod, FD_BENCH_GHZ, 0.30, 80.0, 1, half_width=4.0)
    gap_ng000_0_mhz, n_gap_ng000_0 = measure_avoided_crossing_gap(eng_prod, FD_BENCH_GHZ, 0.00, 31.0, 0, half_width=3.0)
    print(
        f"  Avoided-crossing gaps (f_d=7.5 GHz): ng=0.30 |0> gap={gap_ng030_0_mhz:.2f} MHz @ n={n_gap_ng030_0:.2f}; "
        f"ng=0.30 |1> gap={gap_ng030_1_mhz:.2f} MHz @ n={n_gap_ng030_1:.2f}; "
        f"ng=0.00 |0> gap={gap_ng000_0_mhz:.2f} MHz @ n={n_gap_ng000_0:.2f}"
    )

    # 3. Full offset-charge sweep n_g in [0, 0.5] (41 points) using parallel workers
    print("[3/5] Sweeping offset charge n_g in [0, 0.5] (41 points) at f_d = 7.5 GHz...")
    ng_sweep = np.linspace(0.0, 0.5, 41)
    nbar_pois_eval = np.arange(0.0, 111.0, 1.0)  # Up to 110 (tail safely inside nbar_int up to 140)
    tasks = [(FD_BENCH_GHZ, float(ng), 30, 80, nbar_int) for ng in ng_sweep]
    max_workers = min(6, os.cpu_count() or 4)
    nt0_map = np.zeros((len(ng_sweep), len(nbar_int)), dtype=np.float64)
    nt1_map = np.zeros((len(ng_sweep), len(nbar_int)), dtype=np.float64)
    p3_0_map = np.zeros((len(ng_sweep), len(nbar_int)), dtype=np.float64)
    p3_1_map = np.zeros((len(ng_sweep), len(nbar_int)), dtype=np.float64)
    p3_0_pois = np.zeros((len(ng_sweep), len(nbar_pois_eval)), dtype=np.float64)
    p3_1_pois = np.zeros((len(ng_sweep), len(nbar_pois_eval)), dtype=np.float64)

    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        for idx_ng, (_, nt0, nt1, p3_0, p3_1) in enumerate(pool.map(_ng_worker, tasks)):
            nt0_map[idx_ng] = nt0
            nt1_map[idx_ng] = nt1
            p3_0_map[idx_ng] = p3_0
            p3_1_map[idx_ng] = p3_1
            p3_0_pois[idx_ng] = poisson_convolve_integer(p3_0, nbar_pois_eval)
            p3_1_pois[idx_ng] = poisson_convolve_integer(p3_1, nbar_pois_eval)
            if (idx_ng + 1) % 10 == 0 or idx_ng == len(ng_sweep) - 1:
                print(f"  [{idx_ng+1}/{len(ng_sweep)}] completed n_g = {ng_sweep[idx_ng]:.4f}")

    n_ion_0_vs_ng = np.array(
        [find_first_threshold(nbar_int, np.abs(nt0_map[i] - 0.0), ION_DELTA_NT) for i in range(len(ng_sweep))]
    )
    n_ion_1_vs_ng = np.array(
        [find_first_threshold(nbar_int, np.abs(nt1_map[i] - 1.0), ION_DELTA_NT) for i in range(len(ng_sweep))]
    )
    n_ion_min_vs_ng = np.fmin(n_ion_0_vs_ng, n_ion_1_vs_ng)

    # Poisson-averaged 1% and 5% non-computational leakage thresholds (grid-insensitive MIST limit)
    n_leak1_0 = np.array([find_first_threshold(nbar_pois_eval, p3_0_pois[i], 0.01) for i in range(len(ng_sweep))])
    n_leak1_1 = np.array([find_first_threshold(nbar_pois_eval, p3_1_pois[i], 0.01) for i in range(len(ng_sweep))])
    n_leak1_min = np.fmin(n_leak1_0, n_leak1_1)
    n_leak5_min = np.fmin(
        np.array([find_first_threshold(nbar_pois_eval, p3_0_pois[i], 0.05) for i in range(len(ng_sweep))]),
        np.array([find_first_threshold(nbar_pois_eval, p3_1_pois[i], 0.05) for i in range(len(ng_sweep))]),
    )

    worst_ion_idx = int(np.nanargmin(n_ion_min_vs_ng))
    worst_ion_ng = float(ng_sweep[worst_ion_idx])
    worst_n_ion = float(n_ion_min_vs_ng[worst_ion_idx])
    worst_leak1_idx = int(np.nanargmin(n_leak1_min))
    worst_leak1_ng = float(ng_sweep[worst_leak1_idx])
    worst_n_leak1 = float(n_leak1_min[worst_leak1_idx])

    # 4. Save HDF5 dataset
    print("[4/5] Saving HDF5 dataset runs/stage2_floquet_benchmark.h5...")
    h5_path = runs_dir / "stage2_floquet_benchmark.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ_GHZ
        f.attrs["EC_GHz"] = EC_GHZ
        f.attrs["g01_GHz"] = G01_GHZ
        f.attrs["g_ch_GHz"] = eng_prod.g_ch
        f.attrs["fd_bench_GHz"] = FD_BENCH_GHZ
        f.attrs["f01_ng0_GHz"] = f01
        f.attrs["alpha_ng0_GHz"] = alpha
        f.attrs["Delta_GHz"] = delta
        f.attrs["n_crit"] = n_crit
        f.attrs["chi1_RWA_GHz"] = chi1_rwa_ghz
        f.attrs["N_ch_prod"] = 30
        f.attrs["M_steps_prod"] = 80

        g_grid = f.create_group("grids")
        g_grid.create_dataset("nbar_fine", data=nbar_fine)
        g_grid.create_dataset("nbar_int", data=nbar_int)
        g_grid.create_dataset("nbar_pois_eval", data=nbar_pois_eval)
        g_grid.create_dataset("ng_sweep", data=ng_sweep)
        g_grid.create_dataset("nch_ladder", data=np.array(nch_ladder, dtype=np.int64))
        g_grid.create_dataset("m_ladder", data=np.array(m_ladder, dtype=np.int64))
        g_grid.create_dataset("dn_ladder", data=np.array(dn_ladder, dtype=np.float64))

        g_b = f.create_group("benchmark_7p5GHz")
        g_b.create_dataset("cosine_ng0_nt0", data=res_cos_ng0["nt_avg"][:, 0])
        g_b.create_dataset("cosine_ng0_nt1", data=res_cos_ng0["nt_avg"][:, 1])
        g_b.create_dataset("cosine_ng0_nt_avg", data=res_cos_ng0["nt_avg"])
        g_b.create_dataset("cosine_ng0_quasi_GHz", data=res_cos_ng0["quasi_GHz"])
        g_b.create_dataset("cosine_ng020_nt_avg", data=res_cos_ng020["nt_avg"])
        g_b.create_dataset("cosine_ng030_nt0", data=res_cos_ng030["nt_avg"][:, 0])
        g_b.create_dataset("cosine_ng030_nt1", data=res_cos_ng030["nt_avg"][:, 1])
        g_b.create_dataset("cosine_ng030_nt_avg", data=res_cos_ng030["nt_avg"])
        g_b.create_dataset("cosine_ng030_quasi_GHz", data=res_cos_ng030["quasi_GHz"])
        g_b.create_dataset("cosine_ng050_nt_avg", data=res_cos_ng050["nt_avg"])
        g_b.create_dataset("duffing14_nt0", data=res_duff14["nt_avg"][:, 0])
        g_b.create_dataset("duffing14_nt1", data=res_duff14["nt_avg"][:, 1])
        g_b.create_dataset("duffing12_nt0", data=res_duff12["nt_avg"][:, 0])
        g_b.create_dataset("duffing12_nt1", data=res_duff12["nt_avg"][:, 1])

        g_ng = f.create_group("ng_sweep_7p5GHz")
        g_ng.create_dataset("n_ion_0", data=n_ion_0_vs_ng)
        g_ng.create_dataset("n_ion_1", data=n_ion_1_vs_ng)
        g_ng.create_dataset("n_ion_min", data=n_ion_min_vs_ng)
        g_ng.create_dataset("n_leak1_0", data=n_leak1_0)
        g_ng.create_dataset("n_leak1_1", data=n_leak1_1)
        g_ng.create_dataset("n_leak1_min", data=n_leak1_min)
        g_ng.create_dataset("n_leak5_min", data=n_leak5_min)
        g_ng.create_dataset("nt0_map", data=nt0_map)
        g_ng.create_dataset("nt1_map", data=nt1_map)
        g_ng.create_dataset("p3_0_map", data=p3_0_map)
        g_ng.create_dataset("p3_1_map", data=p3_1_map)
        g_ng.create_dataset("p3_0_pois", data=p3_0_pois)
        g_ng.create_dataset("p3_1_pois", data=p3_1_pois)

        g_c = f.create_group("convergence")
        g_c.create_dataset("n_ion_0_vs_nch", data=np.array(conv_nion_0_nch))
        g_c.create_dataset("n_ion_1_vs_nch", data=np.array(conv_nion_1_nch))
        g_c.create_dataset("p3_pois_n40_vs_nch", data=np.array(conv_p3_pois_n40_nch))
        g_c.create_dataset("f01_n30_vs_nch", data=np.array(conv_f01_n30_nch))
        g_c.create_dataset("n_ion_0_vs_m", data=np.array(conv_nion_0_m))
        g_c.create_dataset("n_ion_1_vs_m", data=np.array(conv_nion_1_m))
        g_c.create_dataset("f01_n30_vs_m", data=np.array(conv_f01_n30_m))
        g_c.create_dataset("n_ion_0_vs_dn", data=np.array(conv_nion_0_dn))
        g_c.create_dataset("n_ion_1_vs_dn", data=np.array(conv_nion_1_dn))

    # 5. Generate three clean, single-focus PNG figures
    print("[5/5] Generating single-focus publication figures...")
    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 11.5,
        "legend.fontsize": 9.5,
        "figure.dpi": 200,
    })

    # Fig 3: Cosine vs Kerr/Duffing Floquet branches at f_d = 7.5 GHz
    fig, ax = plt.subplots(figsize=(7.5, 4.7))
    ax.plot(nbar_fine, res_cos_ng0["nt_avg"][:, 0], "--", color="#6baed6", lw=1.7, label=r"Full cosine $|0\rangle$ ($n_g = 0$)")
    ax.plot(nbar_fine, res_cos_ng030["nt_avg"][:, 0], "-", color="#1f77b4", lw=2.2, label=r"Full cosine $|0\rangle$ ($n_g = 0.30$)")
    ax.plot(nbar_fine, res_cos_ng030["nt_avg"][:, 1], "-", color="#ff7f0e", lw=2.2, label=r"Full cosine $|1\rangle$ ($n_g = 0.30$)")
    ax.plot(nbar_fine, res_duff14["nt_avg"][:, 0], ":", color="#2ca02c", lw=2.1, label=r"Kerr/Duffing $|0\rangle$ ($N_{\mathrm{Fock}}=14$)")
    ax.plot(nbar_fine, res_duff14["nt_avg"][:, 1], "-.", color="#1b7837", lw=1.9, label=r"Kerr/Duffing $|1\rangle$ ($N_{\mathrm{Fock}}=14$)")
    ax.axvline(n_crit, color="#333333", ls="--", lw=1.4, label=rf"Textbook $n_{{\mathrm{{crit}}}} = \Delta^2/(4g^2) = {n_crit:.1f}$")
    ax.annotate(
        r"$|0\rangle$ ionizes at $\bar{n} = 45$" "\n" r"($37\%$ of $n_{\mathrm{crit}}$)",
        xy=(45.0, 5.5),
        xytext=(10.0, 7.6),
        arrowprops={"arrowstyle": "->", "color": "#1f77b4", "lw": 1.2},
        fontsize=9.8,
        color="#0b4f8a",
    )
    ax.annotate(
        r"$|1\rangle$ ionizes at $\bar{n} = 80$",
        xy=(80.0, 6.2),
        xytext=(84.0, 8.6),
        arrowprops={"arrowstyle": "->", "color": "#cc5500", "lw": 1.2},
        fontsize=9.8,
        color="#b34700",
    )
    ax.set_xlabel(r"Readout resonator photon number $\bar{n}$")
    ax.set_ylabel(r"Cycle-averaged transmon level $\bar{N}_t$")
    ax.set_title(r"Full Cosine Transmon Ionizes Far Below $n_{\mathrm{crit}}$ While Kerr/Duffing Stays Smooth ($f_d = 7.5$ GHz)")
    ax.set_xlim(0.0, 135.0)
    ax.set_ylim(-0.2, 10.2)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="center right", bbox_to_anchor=(0.99, 0.36), frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig3_floquet_branches_cosine_vs_duffing.png", dpi=200)
    plt.close(fig)

    # Fig 4: Offset-charge sensitivity of ionization & 1% coherent-state MIST leakage at f_d = 7.5 GHz
    fig, ax = plt.subplots(figsize=(7.5, 4.7))
    # Cap NaNs visually at top edge with open markers / clip line at 140
    n0_plot = np.where(np.isnan(n_ion_0_vs_ng), 140.0, n_ion_0_vs_ng)
    n1_plot = np.where(np.isnan(n_ion_1_vs_ng), 140.0, n_ion_1_vs_ng)
    lk1_plot = np.where(np.isnan(n_leak1_min), 110.0, n_leak1_min)

    ax.plot(ng_sweep, n0_plot, "o-", color="#1f77b4", lw=1.9, ms=4.2, label=r"$|0\rangle$ branch ionization $n_{\mathrm{ion}}^{(0)}(n_g)$")
    ax.plot(ng_sweep, n1_plot, "s-", color="#ff7f0e", lw=1.9, ms=4.2, label=r"$|1\rangle$ branch ionization $n_{\mathrm{ion}}^{(1)}(n_g)$")
    ax.plot(
        ng_sweep,
        lk1_plot,
        "-",
        color="#d62728",
        lw=2.3,
        label=r"$1\%$ coherent-state MIST leakage limit ($\overline{P}_{\geq 3} = 0.01$)",
    )
    ax.axhline(n_crit, color="#333333", ls="--", lw=1.5, label=rf"Textbook $n_{{\mathrm{{crit}}}} = {n_crit:.1f}$")
    ax.fill_between(ng_sweep, 0.0, worst_n_leak1, color="#2ca02c", alpha=0.11, label=rf"All-$n_g$ $1\%$-safe floor: $\bar{{n}} \leq {worst_n_leak1:.0f}$")
    ax.set_xlabel(r"Offset charge $n_g$ (Cooper pairs)")
    ax.set_ylabel(r"Readout photon number $\bar{n}$")
    ax.set_title(r"Offset Charge Controls Ionization Threshold at $E_J/E_C = 50$ ($f_d = 7.5$ GHz)")
    ax.set_xlim(0.0, 0.5)
    ax.set_ylim(0.0, 145.0)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper right", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig4_ng_sensitivity_ionization.png", dpi=200)
    plt.close(fig)

    # Fig 5: Floquet quasienergy collisions at f_d = 7.5 GHz, n_g = 0.30
    fig, ax = plt.subplots(figsize=(7.5, 4.7))
    q_030 = res_cos_ng030["quasi_GHz"]
    for m in range(2, N_TRACK):
        ym = q_030[:, m].copy()
        jumps = np.abs(np.diff(ym)) > 0.38 * FD_BENCH_GHZ
        ym[np.where(jumps)[0] + 1] = np.nan
        lbl = r"Excited Floquet branches $|m \geq 2\rangle$" if m == 2 else None
        ax.plot(nbar_fine, ym, "-", color="#8c8c8c", lw=1.0, alpha=0.68, label=lbl)

    for j, col, lbl in [(0, "#1f77b4", r"Tracked $|0\rangle$ branch"), (1, "#ff7f0e", r"Tracked $|1\rangle$ branch")]:
        yj = q_030[:, j].copy()
        jumps = np.abs(np.diff(yj)) > 0.38 * FD_BENCH_GHZ
        yj[np.where(jumps)[0] + 1] = np.nan
        ax.plot(nbar_fine, yj, "-", color=col, lw=2.6, label=lbl)

    ax.axvline(conv_nion_0_nch[2], color="#1f77b4", ls="--", lw=1.3, label=rf"$|0\rangle$ collision ($\bar{{n}} = {conv_nion_0_nch[2]:.0f}$, $\Delta_{{\mathrm{{ac}}}} \approx {gap_ng030_0_mhz:.1f}$ MHz)")
    ax.axvline(conv_nion_1_nch[2], color="#ff7f0e", ls="--", lw=1.3, label=rf"$|1\rangle$ collision ($\bar{{n}} = {conv_nion_1_nch[2]:.0f}$, $\Delta_{{\mathrm{{ac}}}} \approx {gap_ng030_1_mhz:.1f}$ MHz)")
    ax.set_xlabel(r"Readout resonator photon number $\bar{n}$")
    ax.set_ylabel(r"Floquet quasienergy $\epsilon_\alpha / h$ ($\mathrm{mod}\ f_d$, GHz)")
    ax.set_title(r"Quasienergy Collisions With Near-Barrier States Trigger Ionization ($f_d = 7.5$ GHz, $n_g = 0.30$)")
    ax.set_xlim(0.0, 125.0)
    ax.set_ylim(-0.52 * FD_BENCH_GHZ, 0.52 * FD_BENCH_GHZ)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="lower left", frameon=True, framealpha=0.93, ncol=2)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig5_quasienergy_collisions.png", dpi=200)
    plt.close(fig)

    summary = {
        "fd_bench_GHz": FD_BENCH_GHZ,
        "f01_ng0_GHz": f01,
        "alpha_ng0_GHz": alpha,
        "Delta_GHz": delta,
        "n_crit": n_crit,
        "chi1_RWA_MHz": chi1_rwa_ghz * 1e3,
        "ng0_n_ion_0": float(n_ion_0_vs_ng[0]),
        "ng0_n_ion_1": float(n_ion_1_vs_ng[0]),
        "ng0_n_leak1_min": float(n_leak1_min[0]),
        "ng030_n_ion_0": float(conv_nion_0_nch[2]),
        "ng030_n_ion_1": float(conv_nion_1_nch[2]),
        "worst_ion_ng": worst_ion_ng,
        "worst_n_ion": worst_n_ion,
        "worst_n_ion_over_ncrit": worst_n_ion / n_crit,
        "worst_leak1_ng": worst_leak1_ng,
        "worst_n_leak1": worst_n_leak1,
        "worst_n_leak1_over_ncrit": worst_n_leak1 / n_crit,
        "worst_n_leak5": float(np.nanmin(n_leak5_min)),
        "gap_ng030_0_MHz": gap_ng030_0_mhz,
        "gap_ng030_1_MHz": gap_ng030_1_mhz,
        "gap_ng000_0_MHz": gap_ng000_0_mhz,
        "duffing14_nt0_max": float(np.max(res_duff14["nt_avg"][:, 0])),
        "duffing14_nt1_max": float(np.max(res_duff14["nt_avg"][:, 1])),
        "duffing12_nt0_max": float(np.max(res_duff12["nt_avg"][:, 0])),
        "duffing12_nt1_max": float(np.max(res_duff12["nt_avg"][:, 1])),
        "conv_nch_ladder": nch_ladder,
        "conv_nion_0_nch": conv_nion_0_nch,
        "conv_nion_1_nch": conv_nion_1_nch,
        "conv_p3_pois_n40_nch": conv_p3_pois_n40_nch,
        "conv_f01_n30_nch": conv_f01_n30_nch,
        "conv_m_ladder": m_ladder,
        "conv_nion_0_m": conv_nion_0_m,
        "conv_nion_1_m": conv_nion_1_m,
        "conv_f01_n30_m": conv_f01_n30_m,
        "conv_dn_ladder": dn_ladder,
        "conv_nion_0_dn": conv_nion_0_dn,
        "conv_nion_1_dn": conv_nion_1_dn,
    }
    print("STAGE2_SUMMARY_JSON=" + json.dumps(summary))


if __name__ == "__main__":
    main()
