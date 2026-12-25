"""Stage 2: Semiclassical Floquet analysis of driven cosine transmon vs driven Duffing oscillator.

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

Performs:
1. Independent Sambe vs Yoshida-4 Floquet propagator cross-check + low-nbar AC-Stark slope check.
2. Monotonic convergence ladders in transmon truncation N_t and time-step count N_steps.
3. Exact cosine transmon vs driven Duffing branch tracking at f_r = 7.0 GHz (above qubit,
   n_crit = 71.9) and f_r = 4.4 GHz (below qubit, red-detuned straddling cascade).
4. Dense continuous (nbar, ng) resonance-sheet mapping at f_r = 7.0 GHz (no ng suppression),
   plus precision minimum-gap bisection of dominant avoided crossings.
5. Slide-readable 2-panel Figure 2 with MHz avoided-crossing inset.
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
from scipy.optimize import minimize_scalar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_GHZ,
    coupling_calibration,
    floquet_propagator_and_states,
    floquet_sambe_spectrum,
    perturbation_dispersive_shifts,
    solve_bare_transmon,
    solve_duffing_model,
    track_floquet_branches,
)


def _worker_ng_slice(args: tuple) -> tuple[int, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute Floquet branch tracking for one ng value at fixed f_r."""
    idx, ng, fr_ghz, g_ch_ghz, nbar_grid, n_t, n_ch, n_steps = args
    ev, _, nop = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_ch=n_ch, n_levels=n_t)
    res = track_floquet_branches(
        ev, nop, g_ch_ghz, fr_ghz, nbar_grid, n_steps=n_steps, order=4, tracked_states=(0, 1)
    )
    pop = res["pop_avg"]  # (n_nbar, 2, n_t)
    # Computational-state bare infidelity: 1 - P_j^{(j)}
    infid = np.empty((len(nbar_grid), 2), dtype=np.float64)
    infid[:, 0] = 1.0 - pop[:, 0, 0]
    infid[:, 1] = 1.0 - pop[:, 1, 1]
    # High-level leakage P_{>=3} and above-barrier leakage P_{>=6}
    p_ge3 = np.sum(pop[:, :, 3:], axis=2)
    p_ge6 = np.sum(pop[:, :, 6:], axis=2)
    return idx, res["nt_avg"], infid, p_ge3, p_ge6, res["min_quasi_gap_ghz"]


def measure_avoided_crossing_gap(
    evals_ghz: np.ndarray,
    v_op: np.ndarray,
    g_ch_ghz: float,
    fr_ghz: float,
    nbar_bracket: tuple[float, float],
    branch_j: int,
    partner_k: int,
    nbar_ref_grid: np.ndarray,
    n_steps: int = 120,
) -> dict[str, float]:
    """Accurately bisect minimum quasienergy gap between two tracked Floquet branches."""
    # First track up to the left edge of the bracket to get reference eigenstates
    # Actually we can simply track along a dense local grid inside the bracket using
    # the full tracking from 0 to bracket[0] followed by fine sampling + minimize_scalar.
    # For reliability, locate the two eigenstates closest to the tracked pair at bracket midpoint
    # using a fine local tracking from nbar_ref_grid.
    res_coarse = track_floquet_branches(
        evals_ghz, v_op, g_ch_ghz, fr_ghz, nbar_ref_grid, n_steps=n_steps, order=4,
        tracked_states=(branch_j, partner_k)
    )
    # Find index just before bracket[0]
    mask = (nbar_ref_grid >= nbar_bracket[0]) & (nbar_ref_grid <= nbar_bracket[1])
    sub_nbar = nbar_ref_grid[mask]
    q_all = res_coarse["quasi_ghz"][mask]
    dq_coarse = np.abs(q_all[:, branch_j] - q_all[:, partner_k])
    dq_coarse = np.minimum(dq_coarse, fr_ghz - dq_coarse)
    i_min = int(np.argmin(dq_coarse))
    n_est = float(sub_nbar[i_min])

    # Build a very fine local grid around n_est +- 0.5 to track reliably and find exact minimum
    lo = max(0.05, n_est - 0.6)
    hi = n_est + 0.6
    # Track from 0 up to lo in steps of 0.25, then dense 121 points across [lo, hi]
    pre_grid = np.linspace(0.0, lo, max(10, int(np.ceil(lo / 0.25)) + 1))
    fine_grid = np.linspace(lo, hi, 121)
    comb_grid = np.concatenate([pre_grid[:-1], fine_grid])
    res_fine = track_floquet_branches(
        evals_ghz, v_op, g_ch_ghz, fr_ghz, comb_grid, n_steps=n_steps, order=4,
        tracked_states=(branch_j, partner_k)
    )
    q_fine = res_fine["quasi_ghz"][len(pre_grid) - 1 :]
    dq_fine = np.abs(q_fine[:, branch_j] - q_fine[:, partner_k])
    dq_fine = np.minimum(dq_fine, fr_ghz - dq_fine)
    k_min = int(np.argmin(dq_fine))
    n_best = float(fine_grid[k_min])

    # Refine further with bounded Brent search using direct quasienergy gap of the closest pair
    # anchored by the two-level subspace at n_best
    eps_best = 2.0 * g_ch_ghz * np.sqrt(n_best)
    q_b, modes_b, _ = floquet_propagator_and_states(evals_ghz, v_op, eps_best, fr_ghz, n_steps=n_steps, order=4, return_time_avg=False)
    # Match the two states of interest to modes_b via nearest quasienergy to q_fine[k_min, branch_j/partner_k]
    q_t1 = q_fine[k_min, branch_j]
    q_t2 = q_fine[k_min, partner_k]
    d1 = np.minimum(np.abs(q_b - q_t1), fr_ghz - np.abs(q_b - q_t1))
    i1 = int(np.argmin(d1))
    d2 = np.minimum(np.abs(q_b - q_t2), fr_ghz - np.abs(q_b - q_t2))
    d2[i1] = np.inf
    i2 = int(np.argmin(d2))
    ref_pair = modes_b[:, [i1, i2]]  # (N, 2)

    def gap_objective(nb: float) -> float:
        eps = 2.0 * g_ch_ghz * np.sqrt(max(nb, 0.0))
        q_cur, m_cur, _ = floquet_propagator_and_states(
            evals_ghz, v_op, eps, fr_ghz, n_steps=n_steps, order=4, return_time_avg=False
        )
        # Overlap with the 2D crossing subspace ref_pair
        sub_ov = np.sum(np.abs(ref_pair.conj().T @ m_cur) ** 2, axis=0)
        top2 = np.argsort(sub_ov)[-2:]
        dq = abs(q_cur[top2[0]] - q_cur[top2[1]])
        return float(min(dq, fr_ghz - dq))

    a_b = max(lo, n_best - 0.05)
    b_b = min(hi, n_best + 0.05)
    opt = minimize_scalar(gap_objective, bounds=(a_b, b_b), method="bounded", options={"xatol": 1e-5})
    return {
        "nbar_res": float(opt.x),
        "gap_ghz": float(opt.fun),
        "gap_mhz": float(opt.fun * 1e3),
        "branch_j": int(branch_j),
        "partner_k": int(partner_k),
    }


def run_simulation(h5_path: Path) -> None:
    cal = coupling_calibration(EJ_GHZ, EC_GHZ, G_GHZ, n_ch=50)
    g_ch = cal["g_ch_ghz"]
    f01 = cal["f01_ghz"]
    alpha = cal["alpha_ghz"]

    fr_above = 7.0
    fr_below = 4.4
    ncrit_above = ((fr_above - f01) ** 2) / (4.0 * G_GHZ**2)
    ncrit_below = ((fr_below - f01) ** 2) / (4.0 * G_GHZ**2)

    print("[1/6] Cross-checking Yoshida-4 propagator vs Sambe matrix and low-nbar AC-Stark slope")
    n_t_chk = 22
    ev_25, _, nop_25 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=45, n_levels=n_t_chk)
    eps_20 = 2.0 * g_ch * np.sqrt(20.0)
    q_prop, _, _ = floquet_propagator_and_states(ev_25, nop_25, eps_20, fr_above, n_steps=100, order=4, return_time_avg=False)
    q_sambe, _ = floquet_sambe_spectrum(ev_25, nop_25, eps_20, fr_above, m_harmonics=10)
    # Compare sorted quasienergies
    q_prop_s = np.sort(q_prop)
    q_sambe_s = np.sort(q_sambe)
    sambe_max_diff_ghz = float(np.max(np.abs(q_prop_s - q_sambe_s)))

    # Small-nbar AC-Stark shift check against exact Stage 1 PT chi1 at f_r = 7.0 GHz, ng = 0
    ev_0, _, nop_0 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_ch=45, n_levels=24)
    pt_7 = perturbation_dispersive_shifts(ev_0, nop_0, g_ch, np.array([fr_above]), include_counter_rotating=True)
    chi1_pt_7 = float(pt_7["chi1_ghz"][0])
    # Evaluate Floquet quasienergy difference (q1 - q0) at nbar = 0, 0.01, 0.02
    nbar_small = np.array([0.0, 0.005, 0.01], dtype=np.float64)
    res_small = track_floquet_branches(ev_0, nop_0, g_ch, fr_above, nbar_small, n_steps=100, order=4, tracked_states=(0, 1))
    # Unwrap periodic difference around bare f01
    def unwrap_diff(q1: float, q0: float, ref: float) -> float:
        d = (q1 - q0)
        # shift by integer multiple of fr_above closest to ref
        m_int = np.round((ref - d) / fr_above)
        return float(d + m_int * fr_above)
    w01_0 = unwrap_diff(res_small["quasi_ghz"][0, 1], res_small["quasi_ghz"][0, 0], f01)
    w01_s1 = unwrap_diff(res_small["quasi_ghz"][1, 1], res_small["quasi_ghz"][1, 0], f01)
    chi1_floquet_slope = (w01_s1 - w01_0) / float(nbar_small[1])
    ac_stark_rel_err = abs(chi1_floquet_slope - chi1_pt_7) / abs(chi1_pt_7)

    print(f"  Sambe vs Yoshida-4 max quasienergy diff (nbar=20, ng=0.25): {sambe_max_diff_ghz:.3e} GHz")
    print(f"  Low-nbar Floquet AC-Stark slope: {chi1_floquet_slope*1e3:+.5f} MHz/phot vs PT chi1: {chi1_pt_7*1e3:+.5f} MHz (rel err {ac_stark_rel_err:.3e})")

    print("[2/6] Convergence ladders in N_t = [12, 16, 20, 26] and N_steps = [30, 50, 80, 140]")
    nt_ladder = np.array([12, 16, 20, 26], dtype=np.int32)
    nsteps_ladder = np.array([30, 50, 80, 140], dtype=np.int32)
    nbar_conv = np.linspace(0.0, 40.0, 161, dtype=np.float64)
    conv_nt_vals = np.zeros(len(nt_ladder), dtype=np.float64)
    conv_nt_infid = np.zeros(len(nt_ladder), dtype=np.float64)
    for idx, nt in enumerate(nt_ladder):
        ev_c, _, nop_c = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=45, n_levels=int(nt))
        r_c = track_floquet_branches(ev_c, nop_c, g_ch, fr_above, nbar_conv, n_steps=100, order=4, tracked_states=(0, 1))
        # Track observable at nbar = 25 (high-power regime)
        i25 = int(np.argmin(np.abs(nbar_conv - 25.0)))
        conv_nt_vals[idx] = float(r_c["nt_avg"][i25, 1])
        conv_nt_infid[idx] = float(1.0 - r_c["pop_avg"][i25, 1, 1])

    conv_ns_vals = np.zeros(len(nsteps_ladder), dtype=np.float64)
    conv_ns_q1 = np.zeros(len(nsteps_ladder), dtype=np.float64)
    ev_22, _, nop_22 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=45, n_levels=22)
    for idx, ns in enumerate(nsteps_ladder):
        r_c = track_floquet_branches(ev_22, nop_22, g_ch, fr_above, nbar_conv, n_steps=int(ns), order=4, tracked_states=(0, 1))
        i25 = int(np.argmin(np.abs(nbar_conv - 25.0)))
        conv_ns_vals[idx] = float(r_c["nt_avg"][i25, 1])
        conv_ns_q1[idx] = float(r_c["quasi_ghz"][i25, 1])

    print("  N_t convergence at f_r=7.0 GHz, nbar=25, ng=0.25 (|1> branch N_t_avg):")
    for nt, v, inf in zip(nt_ladder, conv_nt_vals, conv_nt_infid):
        print(f"    N_t={nt:2d}: N_t_avg={v:.10f}, infid={inf:.10f}")
    print("  N_steps convergence at f_r=7.0 GHz, nbar=25, ng=0.25:")
    for ns, v, q1 in zip(nsteps_ladder, conv_ns_vals, conv_ns_q1):
        print(f"    N_steps={ns:3d}: N_t_avg={v:.12f}, q1={q1:.12f} GHz")

    print("[3/6] Comparing exact cosine transmon vs driven Duffing at f_r = 7.0 GHz (and 4.4 GHz)")
    n_t_prod = 22
    n_steps_prod = 80
    nbar_7 = np.linspace(0.0, 80.0, 321, dtype=np.float64)  # step 0.25
    duff_ev, duff_nop = solve_duffing_model(f01, alpha, n_levels=n_t_prod)
    # Note: Duffing uses n_eff with <0|n_eff|1> = 1, so coupling prefactor is G_GHZ directly!
    res_duff_7 = track_floquet_branches(
        duff_ev, duff_nop, G_GHZ, fr_above, nbar_7, n_steps=n_steps_prod, order=4, tracked_states=(0, 1)
    )

    ng_samples = np.array([0.0, 0.25, 0.42, 0.5], dtype=np.float64)
    cos7_nt = np.zeros((len(ng_samples), len(nbar_7), 2), dtype=np.float64)
    cos7_pop = np.zeros((len(ng_samples), len(nbar_7), 2, n_t_prod), dtype=np.float64)
    cos7_quasi = np.zeros((len(ng_samples), len(nbar_7), n_t_prod), dtype=np.float64)
    for idx, ng in enumerate(ng_samples):
        ev, _, nop = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_ch=45, n_levels=n_t_prod)
        r = track_floquet_branches(
            ev, nop, g_ch, fr_above, nbar_7, n_steps=n_steps_prod, order=4, tracked_states=(0, 1)
        )
        cos7_nt[idx] = r["nt_avg"]
        cos7_pop[idx] = r["pop_avg"]
        cos7_quasi[idx] = r["quasi_ghz"]

    # Also red-detuned benchmark at f_r = 4.4 GHz (n_crit = 20.4)
    nbar_44 = np.linspace(0.0, 30.0, 241, dtype=np.float64)  # step 0.125
    res_duff_44 = track_floquet_branches(
        duff_ev, duff_nop, G_GHZ, fr_below, nbar_44, n_steps=n_steps_prod, order=4, tracked_states=(0, 1)
    )
    ev44_0, _, nop44_0 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.0, n_ch=45, n_levels=n_t_prod)
    ev44_25, _, nop44_25 = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.25, n_ch=45, n_levels=n_t_prod)
    res_cos_44_ng0 = track_floquet_branches(
        ev44_0, nop44_0, g_ch, fr_below, nbar_44, n_steps=n_steps_prod, order=4, tracked_states=(0, 1)
    )
    res_cos_44_ng25 = track_floquet_branches(
        ev44_25, nop44_25, g_ch, fr_below, nbar_44, n_steps=n_steps_prod, order=4, tracked_states=(0, 1)
    )

    print("[4/6] Mapping full continuous (nbar, ng) resonance sheet at f_r = 7.0 GHz (101 ng x 321 nbar)")
    ng_dense = np.linspace(0.0, 0.5, 101, dtype=np.float64)
    sheet_nt = np.zeros((len(ng_dense), len(nbar_7), 2), dtype=np.float64)
    sheet_infid = np.zeros((len(ng_dense), len(nbar_7), 2), dtype=np.float64)
    sheet_pge3 = np.zeros((len(ng_dense), len(nbar_7), 2), dtype=np.float64)
    sheet_pge6 = np.zeros((len(ng_dense), len(nbar_7), 2), dtype=np.float64)
    sheet_mingap = np.zeros((len(ng_dense), len(nbar_7), 2), dtype=np.float64)

    tasks = [
        (i, float(ng), fr_above, g_ch, nbar_7, n_t_prod, 45, n_steps_prod)
        for i, ng in enumerate(ng_dense)
    ]
    with ProcessPoolExecutor(max_workers=8) as ex:
        for idx, nt_arr, inf_arr, pg3_arr, pg6_arr, mg_arr in ex.map(_worker_ng_slice, tasks):
            sheet_nt[idx] = nt_arr
            sheet_infid[idx] = inf_arr
            sheet_pge3[idx] = pg3_arr
            sheet_pge6[idx] = pg6_arr
            sheet_mingap[idx] = mg_arr

    print("[5/6] Identifying dominant multiphoton avoided crossings and measuring MHz gaps")
    # Identify first strong ionization jump (P_{>=3} > 0.10 or delta N_t > 0.5) for each ng sample
    def find_first_resonance_info(ng_val: float, branch_j: int, nbar_arr: np.ndarray, pop_arr: np.ndarray, nt_arr: np.ndarray) -> dict:
        # Look for first point where P_{>=3} > 0.05 (clear hybridization with higher state)
        pge3 = np.sum(pop_arr[:, 3:], axis=1)
        hits = np.where(pge3 > 0.05)[0]
        if len(hits) == 0:
            return {"found": False}
        i_hit = int(hits[0])
        # Dominant excited partner k >= 3 at the resonance peak (within +3 points)
        w_end = min(len(nbar_arr), i_hit + 5)
        sub_p = pop_arr[i_hit:w_end, 3:]
        i_rel, k_rel = np.unravel_index(int(np.argmax(sub_p)), sub_p.shape)
        partner_k = int(k_rel + 3)
        n_hit = float(nbar_arr[i_hit + i_rel])
        ev, _, nop = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=ng_val, n_ch=45, n_levels=n_t_prod)
        gap_info = measure_avoided_crossing_gap(
            ev, nop, g_ch, fr_above, (max(0.25, n_hit - 2.0), min(float(nbar_arr[-1]), n_hit + 2.0)),
            branch_j=branch_j, partner_k=partner_k, nbar_ref_grid=nbar_arr, n_steps=120
        )
        # Estimate multiphoton order m from bare energy difference (E_k - E_j) / f_r
        m_order = int(np.round((ev[partner_k] - ev[branch_j]) / fr_above))
        gap_info["found"] = True
        gap_info["ng"] = ng_val
        gap_info["m_order"] = m_order
        gap_info["bare_dE_ghz"] = float(ev[partner_k] - ev[branch_j])
        gap_info["nbar_first_pge3_05"] = float(nbar_arr[i_hit])
        return gap_info

    # Characterize prominent resonances at ng_samples plus ridge profile points
    res_catalog = []
    for idx_ng, ng_val in enumerate(ng_samples):
        for j in (0, 1):
            info = find_first_resonance_info(
                float(ng_val), j, nbar_7, cos7_pop[idx_ng, :, j, :], cos7_nt[idx_ng, :, j]
            )
            if info["found"]:
                res_catalog.append(info)

    # Trace exact avoided-crossing gaps along the two dominant continuous ridges at f_r = 7.0 GHz
    # Ridge A: 3-photon |1> <-> |6> for ng in [0.405, 0.42, 0.45, 0.50]
    # Ridge B: 4-photon |0> <-> |7> for ng in [0.25, 0.275, 0.295]
    # Also probe the thin needle at ng = 0.015 and dotted needle at ng = 0.345
    ridge_probes = [
        (0.405, 1, 6, (2.0, 9.0)),
        (0.420, 1, 6, (6.0, 18.0)),
        (0.450, 1, 6, (18.0, 32.0)),
        (0.500, 1, 6, (34.0, 41.0)),
        (0.250, 0, 7, (62.0, 70.0)),
        (0.275, 0, 7, (40.0, 56.0)),
        (0.295, 0, 7, (10.0, 28.0)),
        (0.015, 1, None, (22.0, 30.0)),
        (0.345, 0, None, (7.0, 14.0)),
    ]
    ridge_records = []
    for ng_p, j_p, k_hint, brk in ridge_probes:
        ev_p, _, nop_p = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=ng_p, n_ch=45, n_levels=n_t_prod)
        if k_hint is None:
            r_p = track_floquet_branches(ev_p, nop_p, g_ch, fr_above, nbar_7, n_steps=n_steps_prod, order=4, tracked_states=(0, 1))
            mask_b = (nbar_7 >= brk[0]) & (nbar_7 <= brk[1])
            sub_pop = r_p["pop_avg"][mask_b, j_p, 3:]
            _, k_rel = np.unravel_index(int(np.argmax(sub_pop)), sub_pop.shape)
            k_use = int(k_rel + 3)
        else:
            k_use = int(k_hint)
        g_inf = measure_avoided_crossing_gap(
            ev_p, nop_p, g_ch, fr_above, brk, branch_j=j_p, partner_k=k_use,
            nbar_ref_grid=nbar_7, n_steps=120,
        )
        g_inf["ng"] = float(ng_p)
        g_inf["m_order"] = int(np.round((ev_p[k_use] - ev_p[j_p]) / fr_above))
        ridge_records.append(g_inf)

    # Compute exact threshold photon numbers across dense ng grid at f_r = 7.0 GHz
    # Strict indexing: report BOTH last_safe (all nbar <= n_safe satisfy metric <= thresh)
    # and first_exceeding (first nbar where metric > thresh).
    def threshold_stats(metric_2d: np.ndarray, nbar_arr: np.ndarray, thresh: float) -> tuple[np.ndarray, np.ndarray]:
        n_ng = metric_2d.shape[0]
        last_safe = np.full(n_ng, float(nbar_arr[-1]), dtype=np.float64)
        first_exc = np.full(n_ng, np.nan, dtype=np.float64)
        for i in range(n_ng):
            bad = np.where(metric_2d[i] > thresh)[0]
            if len(bad) > 0:
                idx_b = int(bad[0])
                first_exc[i] = float(nbar_arr[idx_b])
                last_safe[i] = float(nbar_arr[max(0, idx_b - 1)])
        return last_safe, first_exc

    safe_pge3_01_j0, exc_pge3_01_j0 = threshold_stats(sheet_pge3[:, :, 0], nbar_7, 0.01)
    safe_pge3_01_j1, exc_pge3_01_j1 = threshold_stats(sheet_pge3[:, :, 1], nbar_7, 0.01)
    safe_pge3_05_j0, exc_pge3_05_j0 = threshold_stats(sheet_pge3[:, :, 0], nbar_7, 0.05)
    safe_pge3_05_j1, exc_pge3_05_j1 = threshold_stats(sheet_pge3[:, :, 1], nbar_7, 0.05)

    # Fine zoom around the prominent 3-photon |1> <-> |6> avoided crossing at ng = 0.50 (gap = 3.39 MHz)
    inset_info = next((r for r in res_catalog if abs(r["ng"] - 0.50) < 1e-9 and r["branch_j"] == 1), None)
    if inset_info is not None:
        ev_ins, _, nop_ins = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=0.50, n_ch=45, n_levels=n_t_prod)
        nb_c = inset_info["nbar_res"]
        zoom_pre = np.linspace(0.0, max(0.5, nb_c - 2.0), max(20, int(np.ceil(max(0.5, nb_c - 2.0) / 0.25)) + 1))
        zoom_win = np.linspace(max(0.5, nb_c - 2.0), min(80.0, nb_c + 2.0), 201)
        zoom_comb = np.concatenate([zoom_pre[:-1], zoom_win])
        res_zoom = track_floquet_branches(
            ev_ins, nop_ins, g_ch, fr_above, zoom_comb, n_steps=120, order=4,
            tracked_states=(1, inset_info["partner_k"])
        )
        zoom_q = res_zoom["quasi_ghz"][len(zoom_pre) - 1 :]
    else:
        zoom_win = np.array([0.0, 1.0])
        zoom_q = np.zeros((2, n_t_prod))

    print("[6/6] Saving float64 datasets to HDF5")
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as f:
        meta = f.create_group("params")
        for k, v in cal.items():
            meta.attrs[k] = float(v)
        meta.attrs["fr_above_ghz"] = fr_above
        meta.attrs["fr_below_ghz"] = fr_below
        meta.attrs["ncrit_above"] = ncrit_above
        meta.attrs["ncrit_below"] = ncrit_below
        meta.attrs["sambe_max_diff_ghz"] = sambe_max_diff_ghz
        meta.attrs["chi1_floquet_slope_ghz"] = chi1_floquet_slope
        meta.attrs["chi1_pt_7ghz"] = chi1_pt_7
        meta.attrs["ac_stark_rel_err"] = ac_stark_rel_err

        conv = f.create_group("convergence")
        conv.create_dataset("nt_ladder", data=nt_ladder)
        conv.create_dataset("nt_avg_at_n25_vs_nt", data=conv_nt_vals)
        conv.create_dataset("infid_at_n25_vs_nt", data=conv_nt_infid)
        conv.create_dataset("nsteps_ladder", data=nsteps_ladder)
        conv.create_dataset("nt_avg_at_n25_vs_nsteps", data=conv_ns_vals)
        conv.create_dataset("q1_at_n25_vs_nsteps", data=conv_ns_q1)

        c7 = f.create_group("fr_7ghz")
        c7.create_dataset("nbar_grid", data=nbar_7)
        c7.create_dataset("ng_samples", data=ng_samples)
        c7.create_dataset("duffing_nt_avg", data=res_duff_7["nt_avg"])
        c7.create_dataset("duffing_pop_avg", data=res_duff_7["pop_avg"])
        c7.create_dataset("cosine_samples_nt_avg", data=cos7_nt)
        c7.create_dataset("cosine_samples_pop_avg", data=cos7_pop)
        c7.create_dataset("cosine_samples_quasi_ghz", data=cos7_quasi)
        c7.create_dataset("ng_dense", data=ng_dense)
        c7.create_dataset("sheet_nt_avg", data=sheet_nt)
        c7.create_dataset("sheet_infid", data=sheet_infid)
        c7.create_dataset("sheet_pge3", data=sheet_pge3)
        c7.create_dataset("sheet_pge6", data=sheet_pge6)
        c7.create_dataset("sheet_mingap_ghz", data=sheet_mingap)
        c7.create_dataset("safe_pge3_01_j0", data=safe_pge3_01_j0)
        c7.create_dataset("safe_pge3_01_j1", data=safe_pge3_01_j1)
        c7.create_dataset("safe_pge3_05_j0", data=safe_pge3_05_j0)
        c7.create_dataset("safe_pge3_05_j1", data=safe_pge3_05_j1)
        c7.create_dataset("exc_pge3_05_j0", data=exc_pge3_05_j0)
        c7.create_dataset("exc_pge3_05_j1", data=exc_pge3_05_j1)

        if inset_info is not None:
            iz = c7.create_group("inset_crossing")
            for k, v in inset_info.items():
                if isinstance(v, (int, float, bool)):
                    iz.attrs[k] = v
            iz.create_dataset("nbar_zoom", data=zoom_win)
            iz.create_dataset("quasi_zoom_ghz", data=zoom_q)

        rg = c7.create_group("ridge_gaps")
        rg.create_dataset("ng", data=np.array([r["ng"] for r in ridge_records], dtype=np.float64))
        rg.create_dataset("branch_j", data=np.array([r["branch_j"] for r in ridge_records], dtype=np.int32))
        rg.create_dataset("partner_k", data=np.array([r["partner_k"] for r in ridge_records], dtype=np.int32))
        rg.create_dataset("m_order", data=np.array([r["m_order"] for r in ridge_records], dtype=np.int32))
        rg.create_dataset("nbar_res", data=np.array([r["nbar_res"] for r in ridge_records], dtype=np.float64))
        rg.create_dataset("gap_mhz", data=np.array([r["gap_mhz"] for r in ridge_records], dtype=np.float64))

        c44 = f.create_group("fr_44ghz")
        c44.create_dataset("nbar_grid", data=nbar_44)
        c44.create_dataset("duffing_nt_avg", data=res_duff_44["nt_avg"])
        c44.create_dataset("duffing_pop_avg", data=res_duff_44["pop_avg"])
        c44.create_dataset("cos_ng0_nt_avg", data=res_cos_44_ng0["nt_avg"])
        c44.create_dataset("cos_ng0_pop_avg", data=res_cos_44_ng0["pop_avg"])
        c44.create_dataset("cos_ng25_nt_avg", data=res_cos_44_ng25["nt_avg"])
        c44.create_dataset("cos_ng25_pop_avg", data=res_cos_44_ng25["pop_avg"])

    print("\n=== Stage 2 Summary (f_r = 7.0 GHz, n_crit = {:.2f}) ===".format(ncrit_above))
    duff_pge3_j1 = np.sum(res_duff_7["pop_avg"][:, 1, 3:], axis=1)
    duff_infid_j1 = 1.0 - res_duff_7["pop_avg"][:, 1, 1]
    print(f"Duffing @ nbar=50: N_t(|0>)={res_duff_7['nt_avg'][200,0]:.4f}, N_t(|1>)={res_duff_7['nt_avg'][200,1]:.4f}, P>=3(|1>)={duff_pge3_j1[200]:.4e}, 1-P1(|1>)={duff_infid_j1[200]:.4f}")
    print(f"Duffing @ nbar=70: N_t(|0>)={res_duff_7['nt_avg'][280,0]:.4f}, N_t(|1>)={res_duff_7['nt_avg'][280,1]:.4f}, P>=3(|1>)={duff_pge3_j1[280]:.4e}")
    print("\nCatalog of first strong multiphoton crossings (P>=3 > 0.05) at f_r = 7.0 GHz:")
    for r in res_catalog:
        print(
            f"  ng={r['ng']:.2f}, branch |{r['branch_j']}> <-> |{r['partner_k']}> "
            f"(m={r['m_order']} photons, bare dE={r['bare_dE_ghz']:.2f} GHz): "
            f"nbar_res={r['nbar_res']:.2f}, gap={r['gap_mhz']:.3f} MHz"
        )
    print("\nAvoided-crossing gap profile along continuous ridges at f_r = 7.0 GHz:")
    for r in ridge_records:
        print(
            f"  ng={r['ng']:.3f}, |{r['branch_j']}> <-> |{r['partner_k']}> ({r['m_order']}-phot): "
            f"nbar_res={r['nbar_res']:.2f}, gap={r['gap_mhz']:.4f} MHz"
        )
    # Report bare-state infidelity and intermediate-level dressing at representative safe photon numbers
    for n_chk in (10.0, 20.0, 35.0):
        i_c = int(np.argmin(np.abs(nbar_7 - n_chk)))
        p_j1 = cos7_pop[0, i_c, 1, :]  # ng=0 (no ionization)
        p_j0 = cos7_pop[0, i_c, 0, :]
        print(
            f"  Dressing @ nbar={n_chk:.0f} (ng=0): |0> infid={1-p_j0[0]:.4f} (P1={p_j0[1]:.4f}, P2={p_j0[2]:.4f}); "
            f"|1> infid={1-p_j1[1]:.4f} (P0={p_j1[0]:.4f}, P2={p_j1[2]:.4f}, P>=3={np.sum(p_j1[3:]):.4e})"
        )
    print("\nDense ng in [0, 0.5] safe upper bounds (P>=3 <= 0.05) at f_r = 7.0 GHz:")
    print(f"  |0> branch: min(ng)={np.min(safe_pge3_05_j0):.2f} (at ng={ng_dense[np.argmin(safe_pge3_05_j0)]:.3f}), median={np.median(safe_pge3_05_j0):.2f}, max={np.max(safe_pge3_05_j0):.2f} (ng=0: {safe_pge3_05_j0[0]:.2f})")
    print(f"  |1> branch: min(ng)={np.min(safe_pge3_05_j1):.2f} (at ng={ng_dense[np.argmin(safe_pge3_05_j1)]:.3f}), median={np.median(safe_pge3_05_j1):.2f}, max={np.max(safe_pge3_05_j1):.2f} (ng=0: {safe_pge3_05_j1[0]:.2f})")
    worst_both = np.minimum(safe_pge3_05_j0, safe_pge3_05_j1)
    print(f"  Combined |0>&|1> worst-case over all ng: nbar_safe = {np.min(worst_both):.2f} vs n_crit = {ncrit_above:.2f} (ratio = {np.min(worst_both)/ncrit_above:.3f})")

    # Red-detuned 4.4 GHz quick summary
    pge3_44_j1_ng0 = np.sum(res_cos_44_ng0["pop_avg"][:, 1, 3:], axis=1)
    pge3_44_j1_ng25 = np.sum(res_cos_44_ng25["pop_avg"][:, 1, 3:], axis=1)
    b0 = np.where(pge3_44_j1_ng0 > 0.05)[0]
    b25 = np.where(pge3_44_j1_ng25 > 0.05)[0]
    print(f"\nRed-detuned f_r = {fr_below:.1f} GHz (n_crit = {ncrit_below:.2f}):")
    print(f"  Cosine |1> first P>=3 > 0.05: ng=0 -> nbar={nbar_44[b0[0]] if len(b0) else np.nan:.2f}, ng=0.25 -> nbar={nbar_44[b25[0]] if len(b25) else np.nan:.2f}")
    pge3_44_duff = np.sum(res_duff_44["pop_avg"][:, 1, 3:], axis=1)
    bd = np.where(pge3_44_duff > 0.05)[0]
    print(f"  Duffing |1> first P>=3 > 0.05: nbar={nbar_44[bd[0]] if len(bd) else np.nan:.2f}")


def make_figure(h5_path: Path, fig_path: Path) -> None:
    with h5py.File(h5_path, "r") as f:
        ncrit = float(f["params"].attrs["ncrit_above"])
        fr = float(f["params"].attrs["fr_above_ghz"])
        nbar = f["fr_7ghz/nbar_grid"][:]
        ng_samples = f["fr_7ghz/ng_samples"][:]
        duff_nt = f["fr_7ghz/duffing_nt_avg"][:]
        cos_nt = f["fr_7ghz/cosine_samples_nt_avg"][:]
        ng_dense = f["fr_7ghz/ng_dense"][:]
        sheet_pge3 = f["fr_7ghz/sheet_pge3"][:]
        safe_j0 = f["fr_7ghz/safe_pge3_05_j0"][:]
        safe_j1 = f["fr_7ghz/safe_pge3_05_j1"][:]

        has_inset = "inset_crossing" in f["fr_7ghz"]
        if has_inset:
            iz = f["fr_7ghz/inset_crossing"]
            z_nbar = iz["nbar_zoom"][:]
            z_q = iz["quasi_zoom_ghz"][:]
            z_j = int(iz.attrs["branch_j"])
            z_k = int(iz.attrs["partner_k"])
            z_gap_mhz = float(iz.attrs["gap_mhz"])
            z_nres = float(iz.attrs["nbar_res"])
            z_m = int(iz.attrs["m_order"])

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11.5,
        "axes.titlesize": 12.0,
        "legend.fontsize": 8.8,
        "xtick.labelsize": 10.0,
        "ytick.labelsize": 10.0,
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.0), dpi=200)

    # Panel (a): Branch average transmon excitation N_t(nbar) — Duffing vs Exact Cosine at several ng
    ax1.plot(nbar, duff_nt[:, 1], "--", color="#222222", lw=2.0, label="Driven Duffing $|1\\rangle$ (no ionization)")
    ax1.plot(nbar, duff_nt[:, 0], ":", color="#555555", lw=1.7, label="Driven Duffing $|0\\rangle$")

    # Plot exact cosine |1> for ng = 0.0, 0.42, 0.50 and |0> for ng = 0.25
    idx0 = int(np.argmin(np.abs(ng_samples - 0.0)))
    idx25 = int(np.argmin(np.abs(ng_samples - 0.25)))
    idx42 = int(np.argmin(np.abs(ng_samples - 0.42)))
    idx50 = int(np.argmin(np.abs(ng_samples - 0.5)))

    ax1.plot(nbar, cos_nt[idx0, :, 1], color="#1f77b4", lw=1.9, label="Exact cosine $|1\\rangle$, $n_g = 0$")
    ax1.plot(nbar, cos_nt[idx42, :, 1], color="#d62728", lw=2.1, label="Exact cosine $|1\\rangle$, $n_g = 0.42$")
    ax1.plot(nbar, cos_nt[idx50, :, 1], color="#ff7f0e", lw=1.9, alpha=0.95, label="Exact cosine $|1\\rangle$, $n_g = 0.50$")
    ax1.plot(nbar, cos_nt[idx25, :, 0], color="#2ca02c", lw=1.8, alpha=0.9, label="Exact cosine $|0\\rangle$, $n_g = 0.25$")

    ax1.axvline(ncrit, color="#666666", ls="-.", lw=1.4)
    ax1.text(ncrit - 1.2, 9.2, f"$n_{{\\mathrm{{crit}}}} = {ncrit:.1f}$", ha="right", va="top",
             fontsize=9.5, color="#444444", fontweight="bold")

    ax1.set_xlim(0.0, 80.0)
    ax1.set_ylim(-0.3, 9.6)
    ax1.set_xlabel("Readout photon number $\\bar{n}$")
    ax1.set_ylabel("Floquet-averaged transmon level $\\bar{N}_t$")
    ax1.set_title(f"(a) Transmon ionization vs. Duffing ($\\omega_r/2\\pi = {fr:.1f}$ GHz)")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(True, ls=":", alpha=0.35)
    ax1.legend(loc="upper left", frameon=True, framealpha=0.94, ncol=1, fontsize=8.5)

    # Inset showing the MHz avoided crossing in quasienergy for |1> <-> |6> at ng = 0.50
    if has_inset:
        ax_in = ax1.inset_axes([0.50, 0.21, 0.46, 0.27])
        q1_z = z_q[:, z_j]
        qk_z = z_q[:, z_k]
        mid = len(z_nbar) // 2
        shift_m = np.round((q1_z[mid] - qk_z[mid]) / fr) * fr
        qk_al = qk_z + shift_m
        q_mid = 0.5 * (q1_z[mid] + qk_al[mid])
        ax_in.plot(z_nbar, (q1_z - q_mid) * 1e3, color="#ff7f0e", lw=1.8)
        ax_in.plot(z_nbar, (qk_al - q_mid) * 1e3, color="#6a3d9a", lw=1.6, ls="--")
        ax_in.set_xlabel("$\\bar{n}$", fontsize=8.0, labelpad=1)
        ax_in.set_ylabel("$\\Delta\\epsilon/h$ [MHz]", fontsize=8.0, labelpad=1)
        ax_in.set_title(
            f"$n_g=0.5$: $|{z_j}\\rangle\\!\\leftrightarrow\\!|{z_k}\\rangle$, $\\Delta_{{\\min}}/h={z_gap_mhz:.2f}$ MHz",
            fontsize=7.9, pad=2,
        )
        ax_in.tick_params(labelsize=7.5)
        ax_in.set_xlim(z_nres - 1.5, z_nres + 1.5)
        span = max(16.0, 4.0 * z_gap_mhz)
        ax_in.set_ylim(-span, span)
        ax_in.grid(True, ls=":", alpha=0.35)
        ax_in.patch.set_alpha(0.97)

    # Panel (b): Continuous 2D map of max(|0>, |1>) high-level leakage P_{>=3}(nbar, ng)
    pge3_worst = np.maximum(sheet_pge3[:, :, 0], sheet_pge3[:, :, 1])
    # Log10 color map clipped at [1e-4, 1.0]
    log_p = np.log10(np.clip(pge3_worst, 1e-4, 1.0))
    im = ax2.pcolormesh(
        nbar, ng_dense, log_p, shading="auto", cmap="inferno", vmin=-4.0, vmax=0.0
    )
    cbar = fig.colorbar(im, ax=ax2, pad=0.02)
    cbar.set_label(r"$\log_{10}\max_{j\in\{0,1\}}\,\bar{P}_{\geq 3}^{(j)}$")

    # Overlay worst-case threshold curves and n_crit
    worst_safe = np.minimum(safe_j0, safe_j1)
    n_safe_min = float(np.min(worst_safe))
    ax2.axvline(ncrit, color="#00e5ff", ls="-.", lw=1.5, label=f"$n_{{\\mathrm{{crit}}}} = {ncrit:.1f}$")
    ax2.axvline(n_safe_min, color="#76ff03", ls="--", lw=1.8,
                label=f"Worst-$n_g$ onset ($\\bar{{n}}={n_safe_min:.1f}$)")
    ax2.text(53.0, 0.455, "3-phot $|1\\rangle\\!\\leftrightarrow\\!|6\\rangle$\n($\\Delta_{\\min}/h = 0.5$–$3.4$ MHz)",
             ha="center", va="center", fontsize=8.5, color="#1a1a1a", fontweight="bold")
    ax2.text(59.0, 0.285, "4-phot $|0\\rangle\\!\\leftrightarrow\\!|7\\rangle$",
             ha="center", va="center", fontsize=8.3, color="#1a1a1a", fontweight="bold")

    ax2.set_xlim(0.0, 80.0)
    ax2.set_ylim(0.0, 0.5)
    ax2.set_xlabel("Readout photon number $\\bar{n}$")
    ax2.set_ylabel("Offset charge $n_g$")
    ax2.set_title("(b) Continuous multiphoton ionization ridges vs. $n_g$")
    ax2.legend(loc="lower right", frameon=True, framealpha=0.90, facecolor="white")

    fig.suptitle(
        f"Semiclassical Floquet Readout Breakdown ($\\omega_r/2\\pi = {fr:.1f}$ GHz, $\\Delta/2\\pi = +1.70$ GHz, $g_{{01}}/2\\pi = 0.10$ GHz)",
        fontsize=12.2, y=0.99,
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

    h5_path = ROOT / "runs" / "stage2_floquet_driven.h5"
    fig_path = ROOT / "figs" / "fig2_floquet_vs_duffing_7ghz.png"

    if not args.plot_only:
        run_simulation(h5_path)
    make_figure(h5_path, fig_path)


if __name__ == "__main__":
    main()
