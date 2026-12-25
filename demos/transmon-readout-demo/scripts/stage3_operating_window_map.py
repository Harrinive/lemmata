"""Stage 3: Global readout-frequency and offset-charge operating-window map.

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

Pass A scans both below-qubit (3.5-4.8 GHz) and above-qubit (5.8-9.2 GHz) readout
frequencies across a continuous 51-point offset-charge grid ng in [0, 0.5] (no
neighborhood suppression), using a vectorized batched Yoshida-4 Floquet solver
cross-checked to machine precision against `transmon_core.floquet_propagator_and_states`.

Reports:
- Strict and sustained (physical branch-swap) worst-ng ionization ceilings for |0> and |1>,
- Computational bare-state dressing ceilings (1 - P_j <= 0.10, 0.15) and P_2 admixture,
- Exact dispersive shift |chi_1|, matched-linewidth readout rate Gamma_m^{max} = n_safe |chi_1|,
- Unfiltered Purcell trade-off T_{1,P} and Gamma_m^{max} / gamma_P,
- Top candidate operating windows for dense Pass B interior certification and Stage 4 ED.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import eigh
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_GHZ,
    coupling_calibration,
    floquet_propagator_and_states,
    perturbation_dispersive_shifts,
    solve_bare_transmon,
)


def track_floquet_branches_batched(
    evals_ghz: np.ndarray,
    v_op: np.ndarray,
    g_ch_ghz: float,
    fr_ghz: float,
    nbar_grid: np.ndarray,
    n_steps: int = 64,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized batched Yoshida-4 Floquet propagator and Hungarian branch tracker.

    Computes all B = len(nbar_grid) propagators in parallel via batched BLAS matmul,
    yielding >15x speedup while remaining mathematically identical to
    `transmon_core.floquet_propagator_and_states(..., order=4)`.

    Returns:
        nt_avg: shape (B, 2), period-averaged <N_t> for tracked branches |0>, |1>.
        infid: shape (B, 2), bare-state infidelity 1 - P_j^{(j)} for |0>, |1>.
        p2_adj: shape (B, 2), intermediate-level population P_2^{(j)} for |0>, |1>.
        p_ge3: shape (B, 2), high-level leakage P_{>=3}^{(j)} for |0>, |1>.
    """
    n_dim = len(evals_ghz)
    nbar = np.asarray(nbar_grid, dtype=np.float64)
    b_tot = len(nbar)

    # Separate nbar == 0 if present (exact analytic)
    nz_mask = nbar > 0.0
    nbar_nz = nbar[nz_mask]
    b_nz = len(nbar_nz)

    t_period = 1.0 / fr_ghz
    dt = t_period / n_steps
    w_r = 2.0 * np.pi * fr_ghz
    e_rad = 2.0 * np.pi * evals_ghz
    eps_rad_nz = 2.0 * np.pi * (2.0 * g_ch_ghz * np.sqrt(nbar_nz))  # shape (b_nz,)

    v_evals, v_vecs = eigh(v_op)
    v_vecs_t = v_vecs.T

    cbrt2 = 2.0 ** (1.0 / 3.0)
    w1 = 1.0 / (2.0 - cbrt2)
    w0 = -cbrt2 * w1
    c_coeffs = (0.5 * w1, 0.5 * (w1 + w0), 0.5 * (w1 + w0), 0.5 * w1)
    d_coeffs = (w1, w0, w1)
    p_c = [np.exp(-1j * c * dt * e_rad) for c in c_coeffs]
    t_kicks = (0.5 * w1 * dt, (w1 + 0.5 * w0) * dt, (1.0 - 0.5 * w1) * dt)

    # Batched propagator u_cur: shape (b_nz, n_dim, n_dim)
    u_cur = np.broadcast_to(np.eye(n_dim, dtype=np.complex128), (b_nz, n_dim, n_dim)).copy()
    u_traj = np.empty((n_steps, b_nz, n_dim, n_dim), dtype=np.complex128)

    for s in range(n_steps):
        u_traj[s] = u_cur
        t0 = s * dt
        u_cur *= p_c[0][None, :, None]
        for k_idx in range(3):
            cos_val = np.cos(w_r * (t0 + t_kicks[k_idx]))
            # phase shape (b_nz, n_dim)
            phase = -1j * d_coeffs[k_idx] * dt * cos_val * (eps_rad_nz[:, None] * v_evals[None, :])
            kick = np.exp(phase)
            tmp = v_vecs_t @ u_cur  # (b_nz, n_dim, n_dim)
            tmp *= kick[:, :, None]
            u_cur = v_vecs @ tmp
            u_cur *= p_c[k_idx + 1][None, :, None]

    # Batched eigendecomposition of unitary Floquet operators
    _, eigvecs_nz = np.linalg.eig(u_cur)  # (b_nz, n_dim, n_dim)
    eigvecs_nz /= np.linalg.norm(eigvecs_nz, axis=1, keepdims=True)

    # Assemble full mode sequence and run sequential Hungarian branch tracking
    nt_avg = np.zeros((b_tot, 2), dtype=np.float64)
    infid = np.zeros((b_tot, 2), dtype=np.float64)
    p2_adj = np.zeros((b_tot, 2), dtype=np.float64)
    p_ge3 = np.zeros((b_tot, 2), dtype=np.float64)
    k_idx_arr = np.arange(n_dim, dtype=np.float64)

    # Store chosen eigenvector columns for branches 0 and 1 across all b_nz
    chosen_vecs_nz = np.empty((b_nz, n_dim, 2), dtype=np.complex128)
    prev_modes = np.eye(n_dim, dtype=np.complex128)
    nz_ptr = 0
    for i in range(b_tot):
        if not nz_mask[i]:
            modes = np.eye(n_dim, dtype=np.complex128)
            nt_avg[i, 0] = 0.0
            nt_avg[i, 1] = 1.0
            infid[i, :] = 0.0
            p2_adj[i, :] = 0.0
            p_ge3[i, :] = 0.0
            prev_modes = modes
        else:
            modes = eigvecs_nz[nz_ptr]
            ov_sq = np.abs(prev_modes.conj().T @ modes) ** 2
            row_ind, col_ind = linear_sum_assignment(-ov_sq)
            perm = np.empty(n_dim, dtype=np.int64)
            perm[row_ind] = col_ind
            modes_ord = modes[:, perm]
            chosen_vecs_nz[nz_ptr, :, 0] = modes_ord[:, 0]
            chosen_vecs_nz[nz_ptr, :, 1] = modes_ord[:, 1]
            prev_modes = modes_ord
            nz_ptr += 1

    # Compute period-averaged bare populations ONLY for the 2 tracked branches (huge speedup!)
    # u_traj: (n_steps, b_nz, n_dim, n_dim), chosen_vecs_nz: (b_nz, n_dim, 2)
    pop_avg_nz = np.zeros((b_nz, n_dim, 2), dtype=np.float64)
    for s in range(n_steps):
        psi_s = u_traj[s] @ chosen_vecs_nz  # (b_nz, n_dim, 2)
        pop_avg_nz += np.abs(psi_s) ** 2
    pop_avg_nz /= float(n_steps)

    # Fill outputs for non-zero nbar entries
    nz_indices = np.where(nz_mask)[0]
    nt_avg[nz_indices, 0] = pop_avg_nz[:, :, 0] @ k_idx_arr
    nt_avg[nz_indices, 1] = pop_avg_nz[:, :, 1] @ k_idx_arr
    infid[nz_indices, 0] = 1.0 - pop_avg_nz[:, 0, 0]
    infid[nz_indices, 1] = 1.0 - pop_avg_nz[:, 1, 1]
    p2_adj[nz_indices, 0] = pop_avg_nz[:, 2, 0]
    p2_adj[nz_indices, 1] = pop_avg_nz[:, 2, 1]
    p_ge3[nz_indices, 0] = np.sum(pop_avg_nz[:, 3:, 0], axis=1)
    p_ge3[nz_indices, 1] = np.sum(pop_avg_nz[:, 3:, 1], axis=1)
    return nt_avg, infid, p2_adj, p_ge3


def _compute_thresholds_for_trace(
    nbar_grid: np.ndarray,
    nt_avg: np.ndarray,
    infid: np.ndarray,
    p_ge3: np.ndarray,
) -> dict[str, float]:
    """Compute strict and sustained ionization thresholds + dressing thresholds for one (fr, ng)."""
    n_max = float(nbar_grid[-1])
    out: dict[str, float] = {}
    for j, tag in ((0, "j0"), (1, "j1")):
        # Strict: first index where P_{>=3} > 0.05 (last safe = prev index)
        bad_s = np.where(p_ge3[:, j] > 0.05)[0]
        out[f"strict_{tag}"] = float(nbar_grid[max(0, int(bad_s[0]) - 1)]) if len(bad_s) else n_max

        # Sustained physical ionization (filters out 1-2 point diabatic needles):
        # P_{>=3} > 0.05 for >= 3 consecutive nbar points OR |N_t - j| > 0.50 for >= 2 consecutive points
        high_p = (p_ge3[:, j] > 0.05).astype(np.int32)
        run3 = np.convolve(high_p, np.ones(3, dtype=np.int32), mode="valid")
        jump_nt = (np.abs(nt_avg[:, j] - float(j)) > 0.50).astype(np.int32)
        run2 = np.convolve(jump_nt, np.ones(2, dtype=np.int32), mode="valid")
        idx_cands = []
        h3 = np.where(run3 == 3)[0]
        if len(h3):
            idx_cands.append(int(h3[0]))
        h2 = np.where(run2 == 2)[0]
        if len(h2):
            idx_cands.append(int(h2[0]))
        if idx_cands:
            first_i = min(idx_cands)
            out[f"phys_{tag}"] = float(nbar_grid[max(0, first_i - 1)])
        else:
            out[f"phys_{tag}"] = n_max

        # Bare-state dressing ceilings: 1 - P_j^{(j)} <= 0.10 and <= 0.15
        b10 = np.where(infid[:, j] > 0.10)[0]
        out[f"dress10_{tag}"] = float(nbar_grid[max(0, int(b10[0]) - 1)]) if len(b10) else n_max
        b15 = np.where(infid[:, j] > 0.15)[0]
        out[f"dress15_{tag}"] = float(nbar_grid[max(0, int(b15[0]) - 1)]) if len(b15) else n_max
    return out


def _worker_fr_scan(args: tuple) -> tuple:
    """Scan all ng points for a single readout frequency f_r."""
    idx_fr, fr_ghz, g_ch_ghz, ng_grid, nbar_grid, bare_bank, n_steps = args
    n_ng = len(ng_grid)
    strict_j0 = np.empty(n_ng, dtype=np.float64)
    strict_j1 = np.empty(n_ng, dtype=np.float64)
    phys_j0 = np.empty(n_ng, dtype=np.float64)
    phys_j1 = np.empty(n_ng, dtype=np.float64)
    dress10_j0 = np.empty(n_ng, dtype=np.float64)
    dress10_j1 = np.empty(n_ng, dtype=np.float64)
    dress15_j0 = np.empty(n_ng, dtype=np.float64)
    dress15_j1 = np.empty(n_ng, dtype=np.float64)
    # Also store max(P_2) at nbar = phys_safe for diagnostic tracking
    p2_at_safe = np.zeros(n_ng, dtype=np.float64)
    infid_at_safe = np.zeros(n_ng, dtype=np.float64)

    for i_ng in range(n_ng):
        ev, nop = bare_bank[i_ng]
        nt_avg, infid, p2_adj, p_ge3 = track_floquet_branches_batched(
            ev, nop, g_ch_ghz, fr_ghz, nbar_grid, n_steps=n_steps
        )
        th = _compute_thresholds_for_trace(nbar_grid, nt_avg, infid, p_ge3)
        strict_j0[i_ng] = th["strict_j0"]
        strict_j1[i_ng] = th["strict_j1"]
        phys_j0[i_ng] = th["phys_j0"]
        phys_j1[i_ng] = th["phys_j1"]
        dress10_j0[i_ng] = th["dress10_j0"]
        dress10_j1[i_ng] = th["dress10_j1"]
        dress15_j0[i_ng] = th["dress15_j0"]
        dress15_j1[i_ng] = th["dress15_j1"]
        n_s = min(th["phys_j0"], th["phys_j1"])
        i_s = int(np.argmin(np.abs(nbar_grid - n_s)))
        p2_at_safe[i_ng] = float(p2_adj[i_s, 1])
        infid_at_safe[i_ng] = float(max(infid[i_s, 0], infid[i_s, 1]))

    return (
        idx_fr,
        strict_j0,
        strict_j1,
        phys_j0,
        phys_j1,
        dress10_j0,
        dress10_j1,
        dress15_j0,
        dress15_j1,
        p2_at_safe,
        infid_at_safe,
    )


def run_simulation(h5_path: Path) -> None:
    cal = coupling_calibration(EJ_GHZ, EC_GHZ, G_GHZ, n_ch=50)
    g_ch = cal["g_ch_ghz"]
    f01 = cal["f01_ghz"]

    print("[1/5] Cross-checking batched Yoshida-4 solver against single-point reference")
    n_t = 20
    n_ch = 45
    n_steps = 64
    ev_chk, _, nop_chk = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=n_ch, n_levels=n_t)
    nb_chk = np.array([0.0, 5.0, 15.0, 30.0], dtype=np.float64)
    nt_b, inf_b, p2_b, pg3_b = track_floquet_branches_batched(ev_chk, nop_chk, g_ch, 7.0, nb_chk, n_steps=n_steps)
    # Reference single-point
    max_batch_err = 0.0
    for idx_b, nb in enumerate(nb_chk):
        if nb == 0.0:
            continue
        eps = 2.0 * g_ch * np.sqrt(nb)
        _, _, pop_ref = floquet_propagator_and_states(ev_chk, nop_chk, eps, 7.0, n_steps=n_steps, order=4, return_time_avg=True)
        # Match branch 0 and 1 by max overlap with bare |0>, |1> (smooth here)
        c0 = int(np.argmax(pop_ref[0, :]))
        c1 = int(np.argmax(pop_ref[1, :]))
        k_arr = np.arange(n_t, dtype=np.float64)
        err0 = abs(nt_b[idx_b, 0] - float(np.dot(k_arr, pop_ref[:, c0])))
        err1 = abs(nt_b[idx_b, 1] - float(np.dot(k_arr, pop_ref[:, c1])))
        max_batch_err = max(max_batch_err, err0, err1)
    print(f"  Batched vs reference max N_t diff: {max_batch_err:.3e}")
    assert max_batch_err < 1e-11, f"Batched solver mismatch: {max_batch_err}"

    print("[2/5] Precomputing bare transmon eigen-bank across continuous ng in [0, 0.5] (51 pts)")
    ng_grid = np.linspace(0.0, 0.5, 51, dtype=np.float64)
    bare_bank = []
    for ng in ng_grid:
        ev, _, nop = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_ch=n_ch, n_levels=n_t)
        bare_bank.append((ev, nop))

    # Global readout frequency grid:
    # Below qubit: 3.50 to 4.80 GHz in 50 MHz steps (27 pts)
    # Above qubit: 5.80 to 9.20 GHz in 40 MHz steps (86 pts)
    fr_below = np.round(np.arange(3.50, 4.801, 0.05), 4)
    fr_above = np.round(np.arange(5.80, 9.201, 0.04), 4)
    fr_all = np.concatenate([fr_below, fr_above])
    n_fr = len(fr_all)

    # Photon number grid: 0 to 100 in steps of 0.5 (201 pts; covers well past typical readout)
    nbar_grid = np.linspace(0.0, 100.0, 201, dtype=np.float64)
    nbar_cap = float(nbar_grid[-1])

    print(f"[3/5] Running Pass A global scan ({n_fr} frequencies x {len(ng_grid)} ng x {len(nbar_grid)} nbar)")
    strict_j0 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    strict_j1 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    phys_j0 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    phys_j1 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    dress10_j0 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    dress10_j1 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    dress15_j0 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    dress15_j1 = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    p2_at_safe = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)
    infid_at_safe = np.zeros((n_fr, len(ng_grid)), dtype=np.float64)

    tasks = [
        (i, float(fr), g_ch, ng_grid, nbar_grid, bare_bank, n_steps)
        for i, fr in enumerate(fr_all)
    ]
    with ProcessPoolExecutor(max_workers=8) as ex:
        done_cnt = 0
        for res in ex.map(_worker_fr_scan, tasks):
            (
                i_fr,
                s0,
                s1,
                p0,
                p1,
                d10_0,
                d10_1,
                d15_0,
                d15_1,
                p2s,
                infs,
            ) = res
            strict_j0[i_fr] = s0
            strict_j1[i_fr] = s1
            phys_j0[i_fr] = p0
            phys_j1[i_fr] = p1
            dress10_j0[i_fr] = d10_0
            dress10_j1[i_fr] = d10_1
            dress15_j0[i_fr] = d15_0
            dress15_j1[i_fr] = d15_1
            p2_at_safe[i_fr] = p2s
            infid_at_safe[i_fr] = infs
            done_cnt += 1
            if done_cnt % 25 == 0 or done_cnt == n_fr:
                print(f"  [{done_cnt}/{n_fr}] frequencies completed")

    print("[4/5] Computing exact dispersive shift, readout speed Gamma_m^{max}, and Purcell trade-offs")
    ev0, _, nop0 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_ch=n_ch, n_levels=24)
    pt = perturbation_dispersive_shifts(ev0, nop0, g_ch, fr_all, include_counter_rotating=True)
    chi1_ghz = pt["chi1_ghz"]
    lamb_ghz = pt["lamb_ghz"]
    delta_ghz = fr_all - f01
    ncrit = (delta_ghz**2) / (4.0 * G_GHZ**2)
    purcell_ratio = (G_GHZ / delta_ghz) ** 2

    # Worst-case over all ng in [0, 0.5] and both |0> and |1>
    strict_both = np.minimum(strict_j0, strict_j1)
    phys_both = np.minimum(phys_j0, phys_j1)
    dress10_both = np.minimum(dress10_j0, dress10_j1)
    dress15_both = np.minimum(dress15_j0, dress15_j1)

    n_strict_worst = np.min(strict_both, axis=1)
    n_phys_worst = np.min(phys_both, axis=1)
    n_phys_ng0 = phys_both[:, 0]
    n_phys_median = np.median(phys_both, axis=1)
    n_dress10_worst = np.min(dress10_both, axis=1)
    n_dress15_worst = np.min(dress15_both, axis=1)

    # Combined conservative safe ceiling: no sustained ionization AND bare-state infidelity <= 15%
    n_combined_worst = np.minimum(n_phys_worst, n_dress15_worst)

    # Readout speed proxy at matched linewidth kappa = |chi_1| (exact Lorentzian factor included:
    # Gamma_m = 2 kappa chi^2 nbar / (kappa^2 + chi^2) -> nbar * |chi_1| at kappa = |chi_1|).
    # In MHz (= Gamma_m / (2*pi)): n_safe * |chi_1_ghz| * 1e3
    gamma_m_phys_mhz = n_phys_worst * np.abs(chi1_ghz) * 1e3
    gamma_m_comb_mhz = n_combined_worst * np.abs(chi1_ghz) * 1e3
    gamma_m_ng0_mhz = n_phys_ng0 * np.abs(chi1_ghz) * 1e3

    # Unfiltered Purcell T1 at kappa = |chi_1|:
    # gamma_P = (g/Delta)^2 * (2*pi*|chi_1|) [rad/ns] -> T_{1,P} [us] = 1e-3 / gamma_P
    gamma_p_rad_per_ns = purcell_ratio * (2.0 * np.pi * np.abs(chi1_ghz))
    t1_purcell_us = 1e-3 / gamma_p_rad_per_ns
    # Dimensionless ratio Gamma_m^{max} / gamma_P = n_safe * (Delta / g)^2
    snr_to_purcell = n_combined_worst / purcell_ratio

    print("[5/5] Checking ng-mesh convergence at representative window frequencies & saving HDF5")
    # Pick best above-qubit window frequencies automatically for quick ng-resolution check
    above_idx = np.where(fr_all >= 5.80)[0]
    top_order = above_idx[np.argsort(-gamma_m_comb_mhz[above_idx])]
    # Select 2 distinct candidate bands (separated by >= 0.6 GHz) for ng-mesh ladder check
    cand_freqs = []
    for ii in top_order:
        f_c = float(fr_all[ii])
        if all(abs(f_c - fc0) >= 0.6 for fc0 in cand_freqs):
            cand_freqs.append(f_c)
        if len(cand_freqs) == 2:
            break

    # Run ng-mesh refinement ladder N_ng = [21, 51, 101, 201] at primary candidate frequency
    f_check = cand_freqs[0]
    ng_mesh_ladder = np.array([21, 51, 101, 201], dtype=np.int32)
    mesh_phys_worst = np.zeros(len(ng_mesh_ladder), dtype=np.float64)
    mesh_strict_worst = np.zeros(len(ng_mesh_ladder), dtype=np.float64)
    mesh_max_pge3_at_n20 = np.zeros(len(ng_mesh_ladder), dtype=np.float64)
    for idx_m, n_m in enumerate(ng_mesh_ladder):
        ng_m = np.linspace(0.0, 0.5, int(n_m), dtype=np.float64)
        bank_m = [solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(x), n_ch=n_ch, n_levels=n_t)[0::2] for x in ng_m]
        _, s0, s1, p0, p1, *_ = _worker_fr_scan((0, f_check, g_ch, ng_m, nbar_grid, bank_m, n_steps))
        mesh_phys_worst[idx_m] = float(np.min(np.minimum(p0, p1)))
        mesh_strict_worst[idx_m] = float(np.min(np.minimum(s0, s1)))
        # Continuous observable at fixed nbar = 20: max_{ng} P_{>=3}
        max_p = 0.0
        for ev_m, nop_m in bank_m:
            _, _, _, pg3_m = track_floquet_branches_batched(ev_m, nop_m, g_ch, f_check, np.array([0.0, 20.0]), n_steps=n_steps)
            max_p = max(max_p, float(np.max(pg3_m[1])))
        mesh_max_pge3_at_n20[idx_m] = max_p

    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as f:
        meta = f.create_group("params")
        for k, v in cal.items():
            meta.attrs[k] = float(v)
        meta.attrs["n_t"] = n_t
        meta.attrs["n_ch"] = n_ch
        meta.attrs["n_steps"] = n_steps
        meta.attrs["nbar_cap"] = nbar_cap
        meta.attrs["max_batch_err"] = max_batch_err
        meta.attrs["primary_cand_fr_ghz"] = cand_freqs[0]
        meta.attrs["secondary_cand_fr_ghz"] = cand_freqs[1]

        g = f.create_group("global_scan")
        g.create_dataset("fr_ghz", data=fr_all)
        g.create_dataset("delta_ghz", data=delta_ghz)
        g.create_dataset("ng_grid", data=ng_grid)
        g.create_dataset("nbar_grid", data=nbar_grid)
        g.create_dataset("chi1_ghz", data=chi1_ghz)
        g.create_dataset("lamb_ghz", data=lamb_ghz)
        g.create_dataset("ncrit", data=ncrit)
        g.create_dataset("purcell_ratio", data=purcell_ratio)
        g.create_dataset("strict_j0", data=strict_j0)
        g.create_dataset("strict_j1", data=strict_j1)
        g.create_dataset("phys_j0", data=phys_j0)
        g.create_dataset("phys_j1", data=phys_j1)
        g.create_dataset("dress10_j0", data=dress10_j0)
        g.create_dataset("dress10_j1", data=dress10_j1)
        g.create_dataset("dress15_j0", data=dress15_j0)
        g.create_dataset("dress15_j1", data=dress15_j1)
        g.create_dataset("p2_at_safe", data=p2_at_safe)
        g.create_dataset("infid_at_safe", data=infid_at_safe)
        g.create_dataset("n_strict_worst", data=n_strict_worst)
        g.create_dataset("n_phys_worst", data=n_phys_worst)
        g.create_dataset("n_phys_ng0", data=n_phys_ng0)
        g.create_dataset("n_phys_median", data=n_phys_median)
        g.create_dataset("n_dress10_worst", data=n_dress10_worst)
        g.create_dataset("n_dress15_worst", data=n_dress15_worst)
        g.create_dataset("n_combined_worst", data=n_combined_worst)
        g.create_dataset("gamma_m_phys_mhz", data=gamma_m_phys_mhz)
        g.create_dataset("gamma_m_comb_mhz", data=gamma_m_comb_mhz)
        g.create_dataset("gamma_m_ng0_mhz", data=gamma_m_ng0_mhz)
        g.create_dataset("t1_purcell_us", data=t1_purcell_us)
        g.create_dataset("snr_to_purcell", data=snr_to_purcell)

        cv = f.create_group("ng_mesh_convergence")
        cv.attrs["fr_check_ghz"] = f_check
        cv.create_dataset("n_ng_ladder", data=ng_mesh_ladder)
        cv.create_dataset("phys_worst", data=mesh_phys_worst)
        cv.create_dataset("strict_worst", data=mesh_strict_worst)
        cv.create_dataset("max_pge3_at_n20", data=mesh_max_pge3_at_n20)

    print("\n=== Stage 3 Pass A Summary ===")
    print("Below-qubit band (3.50-4.80 GHz):")
    b_mask = fr_all < f01
    print(
        f"  Max worst-ng phys safe nbar = {np.max(n_phys_worst[b_mask]):.1f} "
        f"(at f_r={fr_all[b_mask][np.argmax(n_phys_worst[b_mask])]:.2f} GHz), "
        f"median = {np.median(n_phys_worst[b_mask]):.1f}, "
        f"max Gamma_m_comb/2pi = {np.max(gamma_m_comb_mhz[b_mask]):.2f} MHz"
    )
    print("\nTop 20 above-qubit frequencies ranked by combined speed Gamma_m^{max}/2pi = n_comb * |chi_1|:")
    print("  f_r[GHz] | Delta | n_crit | n_ng0 | n_phys | n_str | n_dr15 | n_comb | |chi|[MHz] | Gm/2pi[MHz] | T1,P[us] | Gm/gP")
    for ii in top_order[:20]:
        print(
            f"  {fr_all[ii]:7.2f}  | {delta_ghz[ii]:+5.2f} | {ncrit[ii]:6.1f} | {n_phys_ng0[ii]:5.1f} | "
            f"{n_phys_worst[ii]:6.1f} | {n_strict_worst[ii]:5.1f} | {n_dress15_worst[ii]:6.1f} | "
            f"{n_combined_worst[ii]:6.1f} | {abs(chi1_ghz[ii])*1e3:10.3f} | {gamma_m_comb_mhz[ii]:11.2f} | "
            f"{t1_purcell_us[ii]:8.2f} | {snr_to_purcell[ii]:6.0f}"
        )

    print("\nFull above-qubit profile (every 0.12 GHz):")
    for ii in above_idx[::3]:
        print(
            f"  {fr_all[ii]:6.2f} GHz: n_crit={ncrit[ii]:5.1f}, n_ng0={n_phys_ng0[ii]:5.1f}, "
            f"n_phys={n_phys_worst[ii]:5.1f}, n_str={n_strict_worst[ii]:5.1f}, "
            f"n_dr15={n_dress15_worst[ii]:5.1f}, |chi|={abs(chi1_ghz[ii])*1e3:5.2f} MHz, "
            f"Gm={gamma_m_comb_mhz[ii]:6.1f} MHz, T1P={t1_purcell_us[ii]:6.1f} us"
        )
    print(f"\nng-mesh check at f_r = {f_check:.2f} GHz:")
    for nm, pw, sw, mp in zip(ng_mesh_ladder, mesh_phys_worst, mesh_strict_worst, mesh_max_pge3_at_n20):
        print(f"  N_ng={nm:3d}: n_phys_worst={pw:5.1f}, n_strict_worst={sw:5.1f}, max_P>=3(n=20)={mp:.6e}")


def make_figure(h5_path: Path, fig_path: Path) -> None:
    with h5py.File(h5_path, "r") as f:
        fr = f["global_scan/fr_ghz"][:]
        ncrit = f["global_scan/ncrit"][:]
        n_phys = f["global_scan/n_phys_worst"][:]
        n_strict = f["global_scan/n_strict_worst"][:]
        n_ng0 = f["global_scan/n_phys_ng0"][:]
        n_dr15 = f["global_scan/n_dress15_worst"][:]
        n_comb = f["global_scan/n_combined_worst"][:]
        gm_comb = f["global_scan/gamma_m_comb_mhz"][:]
        gm_ng0 = f["global_scan/gamma_m_ng0_mhz"][:]
        t1p = f["global_scan/t1_purcell_us"][:]
        f01 = float(f["params"].attrs["f01_ghz"])
        nbar_cap = float(f["params"].attrs["nbar_cap"])

    b_mask = fr < f01
    a_mask = fr > f01

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11.5,
        "axes.titlesize": 12.0,
        "legend.fontsize": 8.8,
        "xtick.labelsize": 10.0,
        "ytick.labelsize": 10.0,
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.1), dpi=200)

    # Panel (a): Safe photon ceiling vs readout frequency (below & above f01)
    for m, lbl_once in ((b_mask, False), (a_mask, True)):
        ax1.plot(fr[m], np.minimum(ncrit[m], nbar_cap * 1.15), color="#777777", ls=":", lw=1.6,
                 label="$n_{\\mathrm{crit}} = \\Delta^2/(4g^2)$" if lbl_once else None)
        ax1.plot(fr[m], n_ng0[m], color="#9ecae1", lw=1.5, ls="--",
                 label="$n_g = 0$ only (misleading)" if lbl_once else None)
        ax1.plot(fr[m], n_dr15[m], color="#2ca02c", lw=1.7, ls="-.",
                 label="Dressing limit ($1-\\bar{P}_j \\leq 15\\%$)" if lbl_once else None)
        ax1.plot(fr[m], n_phys[m], color="#1f77b4", lw=2.1,
                 label="Worst-$n_g$ sustained ionization" if lbl_once else None)
        ax1.plot(fr[m], n_strict[m], color="#d62728", lw=1.2, alpha=0.75,
                 label="Worst-$n_g$ strict (incl. needles)" if lbl_once else None)

    ax1.axvspan(4.80, 5.80, color="#eeeeee", alpha=0.8, zorder=0)
    ax1.axvline(f01, color="#333333", ls="-", lw=1.2)
    ax1.text(f01, 52.0, "$\\omega_{01}/2\\pi$\n$5.30$ GHz", ha="center", va="center",
             fontsize=8.5, color="#333333", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#bbbbbb"))
    ax1.axhline(nbar_cap, color="#888888", ls=(0, (2, 2)), lw=1.0)
    ax1.text(3.55, nbar_cap - 2.5, f"Scan ceiling $\\bar{{n}}_{{\\max}} = {nbar_cap:.0f}$",
             fontsize=8.3, color="#555555", va="top")

    ax1.set_xlim(3.5, 9.25)
    ax1.set_ylim(0.0, 106.0)
    ax1.set_xlabel("Readout resonator frequency $\\omega_r / 2\\pi$ [GHz]")
    ax1.set_ylabel("Safe photon number $\\bar{n}_{\\mathrm{safe}}$")
    ax1.set_title("(a) Safe photon ceiling: textbook $n_{\\mathrm{crit}}$ vs. worst-$n_g$ Floquet")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(True, ls=":", alpha=0.35)
    ax1.legend(loc="upper left", frameon=True, framealpha=0.94, fontsize=8.3)

    # Panel (b): Readout speed Gamma_m^{max}/2pi = n_comb * |chi_1| and unfiltered Purcell T_{1,P}
    for m, lbl_once in ((b_mask, False), (a_mask, True)):
        ax2.plot(fr[m], gm_ng0[m], color="#aec7e8", lw=1.4, ls="--",
                 label="$n_g=0$ speed proxy" if lbl_once else None)
        ax2.plot(fr[m], gm_comb[m], color="#1f77b4", lw=2.2,
                 label="Worst-$n_g$ safe $\\Gamma_m^{\\max}/2\\pi = \\bar{n}_{\\mathrm{safe}}|\\chi_1|/2\\pi$" if lbl_once else None)

    ax2.axvspan(4.80, 5.80, color="#eeeeee", alpha=0.8, zorder=0)
    ax2.axvline(f01, color="#333333", ls="-", lw=1.2)
    ax2.set_xlim(3.5, 9.25)
    ax2.set_ylim(0.0, max(120.0, float(np.max(gm_comb)) * 1.35))
    ax2.set_xlabel("Readout resonator frequency $\\omega_r / 2\\pi$ [GHz]")
    ax2.set_ylabel("Matched readout rate $\\Gamma_m^{\\max}/2\\pi$ [MHz]", color="#1f77b4")
    ax2.tick_params(axis="y", labelcolor="#1f77b4")
    ax2.set_title("(b) Readout speed vs. unfiltered Purcell $T_{1,P}$ (at $\\kappa = |\\chi_1|$)")
    ax2.grid(True, ls=":", alpha=0.35)

    ax2r = ax2.twinx()
    for m, lbl_once in ((b_mask, False), (a_mask, True)):
        ax2r.semilogy(fr[m], t1p[m], color="#d95f02", lw=1.8, ls="-.",
                      label="Unfiltered Purcell $T_{1,P}$ [$\\mu$s]" if lbl_once else None)
    ax2r.set_ylabel("Unfiltered Purcell $T_{1,P}$ [$\\mu$s]", color="#d95f02")
    ax2r.tick_params(axis="y", labelcolor="#d95f02")
    ax2r.set_ylim(1.0, 2e3)
    ax2.spines["top"].set_visible(False)
    ax2r.spines["top"].set_visible(False)

    # Combined legend on Panel (b)
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper left", frameon=True, framealpha=0.94, fontsize=8.2)

    fig.suptitle(
        "Global High-Power Dispersive Readout Landscape Across Frequency and Offset Charge ($E_J/E_C=50$, $g_{01}/2\\pi=0.10$ GHz)",
        fontsize=12.0, y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path, dpi=200)
    plt.close(fig)
    print(f"Saved figure to {fig_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()

    h5_path = ROOT / "runs" / "stage3_global_landscape.h5"
    fig_path = ROOT / "figs" / "fig3_global_operating_landscape.png"

    if not args.plot_only:
        run_simulation(h5_path)
    make_figure(h5_path, fig_path)


if __name__ == "__main__":
    main()
