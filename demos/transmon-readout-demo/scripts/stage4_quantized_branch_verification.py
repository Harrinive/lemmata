"""Stage 4: Full quantized transmon-resonator branch-analysis verification.

Exact diagonalization of the full coupled quantum Hamiltonian
    H_full(n_g) / h = 4 E_C (n_hat - n_g)^2 - E_J cos(phi_hat)
                      + f_r a^dag a + g_ch n_hat (a + a^dag)
and the matched quantized normal-ordered Kerr/Duffing-resonator Hamiltonian
    H_Duff_q / h = f_01 b^dag b + (alpha/2) b^dag b^dag b b
                   + f_r a^dag a + g_01 (b + b^dag) (a + a^dag)
using max-overlap branch tracking (Shillito et al. 2022; Dumas et al. 2024):
    |j, n+1>_dressed = argmax_k |<psi_k | a^dag | j, n>_dressed|^2.

Verifies:
  1. Multi-cutoff convergence in both transmon cutoff N_t in {12, 16, 20} and
     resonator Fock cutoff N_r in {130, 160, 190} on high-power quantized
     ionization thresholds and high-power dispersive shift chi_10(n).
  2. Quantitative agreement between semiclassical Floquet (Stage 2) and full
     quantized branch analysis at f_r = 7.5 GHz (n_g = 0 and n_g = 0.30) and
     below-qubit f_r = 4.6 GHz.
  3. Safety across endpoints and interior center of the Stage 3 recommended
     operating window (at n_g = 0, 0.25, 0.50, and Stage 3's worst-case n_g*),
     including exact Lamb shift Delta_Lamb, scqubits-convention chi_10(n) =
     f_r^(1)(n) - f_r^(0)(n) (chi_0 = 0), and dispersive-shift compression vs.
     Kerr/Duffing and textbook RWA approximations.
"""

from __future__ import annotations

import json
from pathlib import Path

import h5py
import matplotlib
import numpy as np
from scipy.linalg import eigh
from scipy.optimize import linear_sum_assignment

from stage2_floquet_benchmark import (
    EC_GHZ,
    EJ_GHZ,
    G01_GHZ,
    ION_DELTA_NT,
    N_TRACK,
    CosineFloquetEngine,
    find_first_threshold,
    poisson_convolve_integer,
    unwrap_ac_stark_shift,
)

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

N_CH_BARE = 30
N_TRACK_Q = 10


def _bare_transmon_basis(ng: float, n_t: int) -> tuple[np.ndarray, np.ndarray, float, float, float]:
    """Return (E_bare[:n_t]-E0, n_t_mat[:n_t,:n_t], g_ch, f01_ng0, alpha_ng0)."""
    charges = np.arange(-N_CH_BARE, N_CH_BARE + 1, dtype=np.float64)
    off = -0.5 * EJ_GHZ * np.ones(len(charges) - 1, dtype=np.float64)

    # Reference ng = 0 for g_ch normalization
    h0 = np.diag(4.0 * EC_GHZ * charges ** 2) + np.diag(off, 1) + np.diag(off, -1)
    e0, v0 = eigh(h0)
    f01_ng0 = float(e0[1] - e0[0])
    alpha_ng0 = float((e0[2] - e0[1]) - (e0[1] - e0[0]))
    n01 = float(abs(np.sum(v0[:, 0] * charges * v0[:, 1])))
    g_ch = G01_GHZ / n01

    ht = np.diag(4.0 * EC_GHZ * (charges - ng) ** 2) + np.diag(off, 1) + np.diag(off, -1)
    et, vt = eigh(ht)
    et_trunc = et[:n_t] - et[0]
    vt_trunc = vt[:, :n_t]
    n_op = vt_trunc.T @ np.diag(charges) @ vt_trunc
    return et_trunc, n_op, g_ch, f01_ng0, alpha_ng0


def run_quantized_branch_analysis(
    fr_ghz: float,
    ng: float,
    n_t: int = 16,
    n_r: int = 160,
    n_max_track: int = 110,
    model: str = "cosine",
) -> dict[str, np.ndarray | float]:
    """Exact diagonalization and a^dag max-overlap branch tracking of H_full."""
    et, n_op, g_ch, f01_ng0, alpha_ng0 = _bare_transmon_basis(ng, n_t)
    if model == "duffing":
        m = np.arange(n_t, dtype=np.float64)
        et = f01_ng0 * m + 0.5 * alpha_ng0 * m * (m - 1.0)
        off_x = np.sqrt(np.arange(1, n_t, dtype=np.float64))
        n_op = np.diag(off_x, 1) + np.diag(off_x, -1)
        g_eff = G01_GHZ
    else:
        g_eff = g_ch

    dim = n_t * n_r
    h_mat = np.zeros((dim, dim), dtype=np.float64)
    for n in range(n_r):
        i0 = n * n_t
        h_mat[i0 : i0 + n_t, i0 : i0 + n_t] = np.diag(et + n * fr_ghz)
        if n + 1 < n_r:
            j0 = (n + 1) * n_t
            coup = g_eff * np.sqrt(n + 1.0) * n_op
            h_mat[i0 : i0 + n_t, j0 : j0 + n_t] = coup
            h_mat[j0 : j0 + n_t, i0 : i0 + n_t] = coup

    evals, evecs = eigh(h_mat)
    psi = evecs.reshape(n_r, n_t, dim)

    n_tr = min(N_TRACK_Q, n_t)
    bare_n0 = np.zeros((n_r, n_t, n_tr), dtype=np.float64)
    for j in range(n_tr):
        bare_n0[0, j, j] = 1.0
    ov0 = np.abs(np.tensordot(bare_n0, psi, axes=([0, 1], [0, 1]))) ** 2
    _, cur = linear_sum_assignment(-ov0)

    m_w = np.arange(n_t, dtype=np.float64)
    r_w = np.arange(n_r, dtype=np.float64)
    sqrt_np1 = np.sqrt(np.arange(1, n_r, dtype=np.float64))[:, None, None]

    nt_hist = np.zeros((n_max_track + 1, n_tr), dtype=np.float64)
    nr_hist = np.zeros((n_max_track + 1, n_tr), dtype=np.float64)
    p_ge3_hist = np.zeros((n_max_track + 1, n_tr), dtype=np.float64)
    branch_evals = np.zeros((n_max_track + 1, n_tr), dtype=np.float64)

    for n in range(n_max_track + 1):
        branch_evals[n] = evals[cur]
        cur_psi = psi[:, :, cur]  # (n_r, n_t, n_tr)
        probs_m = np.sum(cur_psi ** 2, axis=0)  # (n_t, n_tr)
        probs_r = np.sum(cur_psi ** 2, axis=1)  # (n_r, n_tr)
        nt_hist[n] = m_w @ probs_m
        nr_hist[n] = r_w @ probs_r
        p_ge3_hist[n] = np.sum(probs_m[3:, :], axis=0)

        if n < n_max_track:
            adag_psi = np.zeros_like(cur_psi)
            adag_psi[1:, :, :] = sqrt_np1 * cur_psi[:-1, :, :]
            adag_flat = adag_psi.reshape(-1, n_tr)
            norms = np.linalg.norm(adag_flat, axis=0, keepdims=True)
            ov = np.abs((adag_flat / norms).T @ evecs) ** 2
            _, cur = linear_sum_assignment(-ov)

    # Dressed resonator transition frequencies f_r^(j)(n) = E_{|j, n+1>} - E_{|j, n>}
    fr_dressed_0 = np.diff(branch_evals[:, 0])
    fr_dressed_1 = np.diff(branch_evals[:, 1])
    # scqubits convention: lamb booked separately at |0>, chi_0 = 0, chi_1(n) = f_r^(1)(n) - f_r^(0)(n)
    lamb_shift_mhz = float((fr_dressed_0[0] - fr_ghz) * 1e3)
    chi10_mhz = (fr_dressed_1 - fr_dressed_0) * 1e3
    f01_dressed_n = branch_evals[:, 1] - branch_evals[:, 0]

    # Second-order perturbative analytical benchmarks (RWA and full non-RWA with exact g_12)
    delta = f01_ng0 - fr_ghz
    sigma = f01_ng0 + fr_ghz
    g12 = float(g_eff * abs(n_op[1, 2])) if model == "cosine" else float(G01_GHZ * np.sqrt(2.0))
    chi1_rwa_harm_mhz = float(2.0 * G01_GHZ ** 2 * alpha_ng0 / (delta * (delta + alpha_ng0)) * 1e3)
    chi1_rwa_exact_g12_mhz = float((2.0 * G01_GHZ ** 2 / delta - g12 ** 2 / (delta + alpha_ng0)) * 1e3)
    chi1_full_pt2_mhz = float(
        (
            2.0 * G01_GHZ ** 2 / delta
            - g12 ** 2 / (delta + alpha_ng0)
            + 2.0 * G01_GHZ ** 2 / sigma
            - g12 ** 2 / (sigma + alpha_ng0)
        )
        * 1e3
    )

    return {
        "n_grid": np.arange(n_max_track + 1, dtype=np.int64),
        "n_mid": np.arange(n_max_track, dtype=np.int64),
        "nt_hist": nt_hist,
        "nr_hist": nr_hist,
        "p_ge3_hist": p_ge3_hist,
        "branch_evals_GHz": branch_evals,
        "fr_dressed_0_GHz": fr_dressed_0,
        "fr_dressed_1_GHz": fr_dressed_1,
        "lamb_shift_MHz": lamb_shift_mhz,
        "chi10_MHz": chi10_mhz,
        "f01_dressed_GHz": f01_dressed_n,
        "chi1_rwa_harm_MHz": chi1_rwa_harm_mhz,
        "chi1_rwa_exact_g12_MHz": chi1_rwa_exact_g12_mhz,
        "chi1_full_pt2_MHz": chi1_full_pt2_mhz,
    }


def main() -> None:
    runs_dir = Path("runs")
    runs_dir.mkdir(parents=True, exist_ok=True)

    # Read Stage 3b verified operating windows directly from stored HDF5
    s3b_path = runs_dir / "stage3b_window_zoom.h5"
    with h5py.File(s3b_path, "r") as s3b:
        win_lo = float(s3b.attrs["win_a_lo_GHz"])
        win_mid = float(s3b.attrs["win_a_mid_GHz"])
        win_hi = float(s3b.attrs["win_a_hi_GHz"])
        win_min_nsafe = float(s3b.attrs["win_a_min_n_safe"])
        win_b_lo = float(s3b.attrs["win_b_lo_GHz"])
        win_b_mid = float(s3b.attrs["win_b_mid_GHz"])
        win_b_hi = float(s3b.attrs["win_b_hi_GHz"])
        win_b_min_nsafe = float(s3b.attrs["win_b_min_n_safe"])
        za = s3b["window_a_zoom"]
        a0, a1 = int(za.attrs["clean_idx_start"]), int(za.attrs["clean_idx_end"])
        fr_zoom = za["fr_GHz"][a0 : a1 + 1]
        z_worst_ng = za["worst_ng"][a0 : a1 + 1]
        z_nsafe = za["n_safe"][a0 : a1 + 1]
        zb = s3b["window_b_zoom"]
        b0, b1 = int(zb.attrs["clean_idx_start"]), int(zb.attrs["clean_idx_end"])
        fr_zoom_b = zb["fr_GHz"][b0 : b1 + 1]
        z_worst_ng_b = zb["worst_ng"][b0 : b1 + 1]
        z_nsafe_b = zb["n_safe"][b0 : b1 + 1]

    ng_worst_lo = float(z_worst_ng[0])
    ng_worst_mid = float(z_worst_ng[len(fr_zoom) // 2])
    ng_worst_hi = float(z_worst_ng[-1])
    nsafe_mid = int(round(float(z_nsafe[len(fr_zoom) // 2])))
    ng_worst_b_mid = float(z_worst_ng_b[len(fr_zoom_b) // 2])
    nsafe_b_mid = int(round(float(z_nsafe_b[len(fr_zoom_b) // 2])))

    print(
        f"Loaded Stage 3b Window A [{win_lo:.2f}, {win_hi:.2f}] GHz (center {win_mid:.2f} GHz, min n_safe={win_min_nsafe:.0f}) "
        f"& Window B [{win_b_lo:.2f}, {win_b_hi:.2f}] GHz (center {win_b_mid:.2f} GHz, min n_safe={win_b_min_nsafe:.0f})"
    )

    # 1. Multi-cutoff convergence ladder in N_t and N_r on high-power observables
    print("[1/5] Running multi-cutoff convergence ladder (N_t and N_r) on high-power quantized observables...")
    nt_ladder = [12, 16, 20]
    nr_ladder = [130, 160, 190]
    conv_7p5_n0_nt = []
    conv_7p5_n1_nt = []
    conv_mid_chi_nsafe_nt = []
    conv_mid_p3_nsafe_nt = []

    for n_t in nt_ladder:
        r75 = run_quantized_branch_analysis(7.50, 0.30, n_t=n_t, n_r=160, n_max_track=110, model="cosine")
        n0_q = find_first_threshold(r75["n_grid"], np.abs(r75["nt_hist"][:, 0] - 0.0), ION_DELTA_NT)
        n1_q = find_first_threshold(r75["n_grid"], np.abs(r75["nt_hist"][:, 1] - 1.0), ION_DELTA_NT)
        rmid = run_quantized_branch_analysis(win_mid, ng_worst_mid, n_t=n_t, n_r=130, n_max_track=85, model="cosine")
        chi_ns = float(rmid["chi10_MHz"][min(nsafe_mid, len(rmid["chi10_MHz"]) - 1)])
        p3_ns = float(
            max(
                poisson_convolve_integer(rmid["p_ge3_hist"][:, 0], np.array([float(nsafe_mid)]))[0],
                poisson_convolve_integer(rmid["p_ge3_hist"][:, 1], np.array([float(nsafe_mid)]))[0],
            )
        )
        conv_7p5_n0_nt.append(n0_q)
        conv_7p5_n1_nt.append(n1_q)
        conv_mid_chi_nsafe_nt.append(chi_ns)
        conv_mid_p3_nsafe_nt.append(p3_ns)
        print(
            f"  N_t={n_t:2d} (N_r=160/130): 7.5 GHz n_ion=({n0_q:.0f}, {n1_q:.0f}); "
            f"{win_mid:.2f} GHz chi10({nsafe_mid})={chi_ns:.5f} MHz, P_ge3^Pois({nsafe_mid})={p3_ns:.6f}"
        )

    conv_7p5_n0_nr = []
    conv_7p5_n1_nr = []
    conv_7p5_chi40_nr = []
    for n_r in nr_ladder:
        r75r = run_quantized_branch_analysis(7.50, 0.30, n_t=16, n_r=n_r, n_max_track=110, model="cosine")
        n0_r = find_first_threshold(r75r["n_grid"], np.abs(r75r["nt_hist"][:, 0] - 0.0), ION_DELTA_NT)
        n1_r = find_first_threshold(r75r["n_grid"], np.abs(r75r["nt_hist"][:, 1] - 1.0), ION_DELTA_NT)
        chi40 = float(r75r["chi10_MHz"][35])
        conv_7p5_n0_nr.append(n0_r)
        conv_7p5_n1_nr.append(n1_r)
        conv_7p5_chi40_nr.append(chi40)
        print(f"  N_r={n_r:3d} (N_t=16): 7.5 GHz n_ion=({n0_r:.0f}, {n1_r:.0f}), chi10(35)={chi40:.6f} MHz")

    # 2. Benchmark verification at f_r = 7.50 GHz (n_g = 0, 0.30) & below-qubit f_r = 4.60 GHz
    print("[2/5] Running full quantized branch analysis at 7.50 GHz (Cosine & Duffing) and 4.60 GHz...")
    q_7p5_ng0 = run_quantized_branch_analysis(7.50, 0.00, n_t=18, n_r=165, n_max_track=115, model="cosine")
    q_7p5_ng030 = run_quantized_branch_analysis(7.50, 0.30, n_t=18, n_r=165, n_max_track=115, model="cosine")
    q_7p5_duff = run_quantized_branch_analysis(7.50, 0.00, n_t=14, n_r=165, n_max_track=115, model="duffing")
    q_4p6_ng0 = run_quantized_branch_analysis(4.60, 0.00, n_t=16, n_r=110, n_max_track=60, model="cosine")
    q_4p6_ng025 = run_quantized_branch_analysis(4.60, 0.25, n_t=16, n_r=110, n_max_track=60, model="cosine")

    # Floquet comparison curves at 7.50 GHz (ng=0.30) and win_mid (ng=ng_worst_mid)
    eng_fl = CosineFloquetEngine(EJ_GHZ, EC_GHZ, n_ch=30)
    nb_115 = np.arange(0.0, 116.0, 1.0)
    fl_7p5_ng030 = eng_fl.batched_sweep(7.50, 0.30, nb_115, n_track=N_TRACK, n_steps=80, n_samples=10)
    fl_mid_worst = eng_fl.batched_sweep(win_mid, ng_worst_mid, np.arange(0.0, 91.0, 1.0), n_track=N_TRACK, n_steps=80, n_samples=10)
    f01_fl_mid = unwrap_ac_stark_shift(fl_mid_worst["quasi_GHz"][:, 0], fl_mid_worst["quasi_GHz"][:, 1], win_mid, eng_fl.f01_ng0)
    chi10_fl_mid_mhz = np.diff(f01_fl_mid) * 1e3

    # 3. Operating-window endpoint & interior quantized verification (lo, mid, hi) across n_g
    print("[3/5] Verifying Stage 3 operating window endpoints and interior center in full quantized ED...")
    window_checks: list[dict[str, float | str]] = []
    q_mid_ng0: dict[str, np.ndarray | float] = {}
    q_mid_worst: dict[str, np.ndarray | float] = {}
    q_mid_duff = run_quantized_branch_analysis(win_mid, 0.0, n_t=14, n_r=135, n_max_track=90, model="duffing")

    check_specs = [
        ("winA_lo", win_lo, win_min_nsafe, [0.0, 0.25, 0.5, ng_worst_lo]),
        ("winA_mid", win_mid, win_min_nsafe, [0.0, 0.25, 0.5, ng_worst_mid]),
        ("winA_hi", win_hi, win_min_nsafe, [0.0, 0.25, 0.5, ng_worst_hi]),
        ("winB_mid", win_b_mid, win_b_min_nsafe, [0.0, 0.25, 0.5, ng_worst_b_mid]),
    ]
    n_pois_eval = np.arange(0.0, 66.0, 1.0)
    for label, fr_val, win_ceil, ng_list in check_specs:
        # Deduplicate n_g list while preserving order
        uniq_ngs: list[float] = []
        for g in ng_list:
            if not any(abs(g - u) < 1e-4 for u in uniq_ngs):
                uniq_ngs.append(g)
        for ng_val in uniq_ngs:
            rq = run_quantized_branch_analysis(fr_val, ng_val, n_t=18, n_r=135, n_max_track=90, model="cosine")
            if label == "winA_mid" and abs(ng_val) < 1e-6:
                q_mid_ng0 = rq
            if label == "winA_mid" and abs(ng_val - ng_worst_mid) < 1e-4:
                q_mid_worst = rq
            n0_q = find_first_threshold(rq["n_grid"], np.abs(rq["nt_hist"][:, 0] - 0.0), ION_DELTA_NT)
            n1_q = find_first_threshold(rq["n_grid"], np.abs(rq["nt_hist"][:, 1] - 1.0), ION_DELTA_NT)
            p3_0_p = poisson_convolve_integer(rq["p_ge3_hist"][:, 0], n_pois_eval)
            p3_1_p = poisson_convolve_integer(rq["p_ge3_hist"][:, 1], n_pois_eval)
            p3_max_p = np.maximum(p3_0_p, p3_1_p)
            n_lk1_q = find_first_threshold(n_pois_eval, p3_max_p, 0.01)
            safe_idx = int(min(round(win_ceil), len(p3_max_p) - 1))
            rec = {
                "point": label,
                "fr_GHz": fr_val,
                "ng": ng_val,
                "n_ion_0": n0_q,
                "n_ion_1": n1_q,
                "n_leak1_pois": n_lk1_q,
                "window_ceiling_n": float(win_ceil),
                "p3_pois_at_window_ceiling": float(p3_max_p[safe_idx]),
                "nt0_at_window_ceiling": float(rq["nt_hist"][safe_idx, 0]),
                "lamb_shift_MHz": float(rq["lamb_shift_MHz"]),
                "chi10_n0_MHz": float(rq["chi10_MHz"][0]),
                "chi10_at_ceiling_MHz": float(rq["chi10_MHz"][safe_idx]),
                "chi1_rwa_harm_MHz": float(rq["chi1_rwa_harm_MHz"]),
                "chi1_full_pt2_MHz": float(rq["chi1_full_pt2_MHz"]),
            }
            window_checks.append(rec)
            print(
                f"  {label:10s} f_r={fr_val:.2f} GHz, n_g={ng_val:.3f}: n_ion=({n0_q:5.1f},{n1_q:5.1f}), "
                f"n_lk1={n_lk1_q:4.1f}, P_ge3({safe_idx})={rec['p3_pois_at_window_ceiling']:.5f}, "
                f"Lamb={rec['lamb_shift_MHz']:+.3f} MHz, chi10(0)={rec['chi10_n0_MHz']:+.3f} MHz, "
                f"chi10({safe_idx})={rec['chi10_at_ceiling_MHz']:+.3f} MHz"
            )

    if not q_mid_worst:
        q_mid_worst = q_mid_ng0

    # 4. Save HDF5 dataset
    print("[4/5] Saving HDF5 runs/stage4_quantized_branch_verification.h5...")
    h5_path = runs_dir / "stage4_quantized_branch_verification.h5"
    with h5py.File(h5_path, "w") as f:
        f.attrs["EJ_GHz"] = EJ_GHZ
        f.attrs["EC_GHz"] = EC_GHZ
        f.attrs["g01_GHz"] = G01_GHZ
        f.attrs["win_lo_GHz"] = win_lo
        f.attrs["win_mid_GHz"] = win_mid
        f.attrs["win_hi_GHz"] = win_hi
        f.attrs["win_min_nsafe"] = win_min_nsafe
        f.attrs["ng_worst_mid"] = ng_worst_mid

        g75 = f.create_group("bench_7p5GHz")
        g75.create_dataset("n_grid", data=q_7p5_ng030["n_grid"])
        g75.create_dataset("n_mid", data=q_7p5_ng030["n_mid"])
        g75.create_dataset("quant_ng0_nt0", data=q_7p5_ng0["nt_hist"][:, 0])
        g75.create_dataset("quant_ng0_nt1", data=q_7p5_ng0["nt_hist"][:, 1])
        g75.create_dataset("quant_ng030_nt0", data=q_7p5_ng030["nt_hist"][:, 0])
        g75.create_dataset("quant_ng030_nt1", data=q_7p5_ng030["nt_hist"][:, 1])
        g75.create_dataset("quant_ng030_chi10_MHz", data=q_7p5_ng030["chi10_MHz"])
        g75.create_dataset("quant_duff_nt0", data=q_7p5_duff["nt_hist"][:, 0])
        g75.create_dataset("quant_duff_nt1", data=q_7p5_duff["nt_hist"][:, 1])
        g75.create_dataset("floq_ng030_nt0", data=fl_7p5_ng030["nt_avg"][:, 0])
        g75.create_dataset("floq_ng030_nt1", data=fl_7p5_ng030["nt_avg"][:, 1])

        g46 = f.create_group("below_4p6GHz")
        g46.create_dataset("n_grid", data=q_4p6_ng0["n_grid"])
        g46.create_dataset("quant_ng0_nt0", data=q_4p6_ng0["nt_hist"][:, 0])
        g46.create_dataset("quant_ng0_nt1", data=q_4p6_ng0["nt_hist"][:, 1])
        g46.create_dataset("quant_ng025_nt0", data=q_4p6_ng025["nt_hist"][:, 0])
        g46.create_dataset("quant_ng025_nt1", data=q_4p6_ng025["nt_hist"][:, 1])

        gm = f.create_group("window_mid")
        gm.create_dataset("n_grid", data=q_mid_worst["n_grid"])
        gm.create_dataset("n_mid", data=q_mid_worst["n_mid"])
        gm.create_dataset("quant_worst_nt0", data=q_mid_worst["nt_hist"][:, 0])
        gm.create_dataset("quant_worst_nt1", data=q_mid_worst["nt_hist"][:, 1])
        gm.create_dataset("quant_ng0_nt0", data=q_mid_ng0["nt_hist"][:, 0])
        gm.create_dataset("quant_ng0_nt1", data=q_mid_ng0["nt_hist"][:, 1])
        gm.create_dataset("floq_worst_nt0", data=fl_mid_worst["nt_avg"][:, 0])
        gm.create_dataset("floq_worst_nt1", data=fl_mid_worst["nt_avg"][:, 1])
        gm.create_dataset("quant_cosine_chi10_MHz", data=q_mid_ng0["chi10_MHz"])
        gm.create_dataset("quant_cosine_abs_chi10_MHz", data=np.abs(q_mid_ng0["chi10_MHz"]))
        gm.create_dataset("quant_duff_chi10_MHz", data=q_mid_duff["chi10_MHz"])
        gm.create_dataset("quant_duff_abs_chi10_MHz", data=np.abs(q_mid_duff["chi10_MHz"]))
        gm.create_dataset("floq_abs_chi10_MHz", data=np.abs(chi10_fl_mid_mhz))
        gm.create_dataset(
            "rwa_harm_abs_chi10_MHz",
            data=np.full(len(q_mid_ng0["n_mid"]), abs(float(q_mid_ng0["chi1_rwa_harm_MHz"]))),
        )

        gc = f.create_group("convergence")
        gc.create_dataset("nt_ladder", data=np.array(nt_ladder, dtype=np.int64))
        gc.create_dataset("nr_ladder", data=np.array(nr_ladder, dtype=np.int64))
        gc.create_dataset("n0_7p5_vs_nt", data=np.array(conv_7p5_n0_nt))
        gc.create_dataset("n1_7p5_vs_nt", data=np.array(conv_7p5_n1_nt))
        gc.create_dataset("chi_mid_nsafe_vs_nt", data=np.array(conv_mid_chi_nsafe_nt))
        gc.create_dataset("p3_mid_nsafe_vs_nt", data=np.array(conv_mid_p3_nsafe_nt))
        gc.create_dataset("n0_7p5_vs_nr", data=np.array(conv_7p5_n0_nr))
        gc.create_dataset("n1_7p5_vs_nr", data=np.array(conv_7p5_n1_nr))
        gc.create_dataset("chi35_7p5_vs_nr", data=np.array(conv_7p5_chi40_nr))

    # 5. Generate two clean, single-focus figures
    print("[5/5] Generating single-focus publication figures...")
    plt.rcParams.update({
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 11.5,
        "legend.fontsize": 9.3,
        "figure.dpi": 200,
    })

    # Fig 8: Quantized ED vs Semiclassical Floquet branch populations (7.5 GHz ionizing vs window center clean)
    fig, ax = plt.subplots(figsize=(7.6, 4.8))
    n_q75 = q_7p5_ng030["n_grid"]
    n_qm = q_mid_worst["n_grid"]
    ax.plot(n_q75, q_7p5_ng030["nt_hist"][:, 0], "o", color="#1f77b4", ms=3.8, alpha=0.85, label=r"Quantized ED $|0\rangle$ ($7.50$ GHz, $n_g=0.30$)")
    ax.plot(n_q75, fl_7p5_ng030["nt_avg"][:, 0], "-", color="#0b4f8a", lw=1.8, label=r"Floquet $|0\rangle$ ($7.50$ GHz, $n_g=0.30$)")
    ax.plot(n_q75, q_7p5_ng030["nt_hist"][:, 1], "s", color="#ff7f0e", ms=3.5, alpha=0.85, label=r"Quantized ED $|1\rangle$ ($7.50$ GHz, $n_g=0.30$)")
    ax.plot(n_q75, fl_7p5_ng030["nt_avg"][:, 1], "-", color="#cc5500", lw=1.8, label=r"Floquet $|1\rangle$ ($7.50$ GHz, $n_g=0.30$)")

    ax.plot(
        n_qm,
        q_mid_worst["nt_hist"][:, 0],
        "^",
        color="#2ca02c",
        ms=3.6,
        markevery=2,
        label=rf"Quantized ED $|0\rangle$ (window {win_mid:.2f} GHz, worst $n_g={ng_worst_mid:.2f}$)",
    )
    ax.plot(
        n_qm,
        q_mid_worst["nt_hist"][:, 1],
        "v",
        color="#1b7837",
        ms=3.6,
        markevery=2,
        label=rf"Quantized ED $|1\rangle$ (window {win_mid:.2f} GHz, worst $n_g={ng_worst_mid:.2f}$)",
    )
    ax.axvspan(0.0, win_min_nsafe, color="#2ca02c", alpha=0.10, label=rf"Verified window ceiling ($\bar{{n}} \leq {win_min_nsafe:.0f}$)")
    ax.set_xlabel(r"Resonator photon number $n$ (or $\bar{n}$)")
    ax.set_ylabel(r"Branch transmon excitation $N_t$")
    ax.set_title(r"Full Quantized Branch Analysis Confirms Floquet Ionization and Window Stability")
    ax.set_xlim(0.0, 112.0)
    ax.set_ylim(-0.2, 8.8)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper left", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig8_quantized_branch_population.png", dpi=200)
    plt.close(fig)

    # Fig 9: Exact photon-number-dependent dispersive shift |chi_10(n)| at operating-window center
    fig, ax = plt.subplots(figsize=(7.6, 4.7))
    nm = q_mid_ng0["n_mid"]
    max_plot_n = min(int(round(win_min_nsafe * 1.8)), len(nm) - 1, 70)
    sl = slice(0, max_plot_n + 1)

    ax.plot(nm[sl], np.abs(q_mid_ng0["chi10_MHz"][sl]), "o-", color="#1f77b4", lw=2.1, ms=4.2, label=r"Full quantized cosine $|\chi_{10}(n)|$")
    ax.plot(nm[sl], np.abs(chi10_fl_mid_mhz[sl]), "--", color="#0b4f8a", lw=1.8, label=r"Semiclassical Floquet $|d\tilde{f}_{01}/d\bar{n}|$")
    ax.plot(nm[sl], np.abs(q_mid_duff["chi10_MHz"][sl]), "-.", color="#ff7f0e", lw=2.0, label=r"Quantized Kerr/Duffing $|\chi_{10}(n)|$")
    ax.axhline(
        abs(float(q_mid_ng0["chi1_rwa_harm_MHz"])),
        color="#d62728",
        ls=":",
        lw=1.9,
        label=rf"Textbook RWA $|2 g^2 \alpha / [\Delta(\Delta+\alpha)]| = {abs(float(q_mid_ng0['chi1_rwa_harm_MHz'])):.2f}$ MHz",
    )
    ax.axvline(
        win_min_nsafe,
        color="#2ca02c",
        ls="--",
        lw=1.7,
        label=rf"All-$n_g$ window ceiling $\bar{{n}}_{{\mathrm{{safe}}}} = {win_min_nsafe:.0f}$",
    )
    ax.axvspan(0.0, win_min_nsafe, color="#2ca02c", alpha=0.09)
    ax.set_xlabel(r"Resonator photon number $n$")
    ax.set_ylabel(r"State-dependent dispersive shift $|\chi_{10}(n)| / 2\pi$ (MHz)")
    ax.set_title(rf"Exact Dispersive Shift vs. Photon Number at Window Center ($f_r = {win_mid:.2f}$ GHz)")
    ax.set_xlim(0.0, float(max_plot_n))
    ax.set_ylim(0.0, float(np.max(np.abs(q_mid_ng0["chi10_MHz"][sl]))) * 1.25)
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper right", frameon=True, framealpha=0.93)
    fig.tight_layout()
    fig.savefig(runs_dir / "fig9_dispersive_shift_vs_n.png", dpi=200)
    plt.close(fig)

    q75_n0 = find_first_threshold(q_7p5_ng030["n_grid"], np.abs(q_7p5_ng030["nt_hist"][:, 0] - 0.0), ION_DELTA_NT)
    q75_n1 = find_first_threshold(q_7p5_ng030["n_grid"], np.abs(q_7p5_ng030["nt_hist"][:, 1] - 1.0), ION_DELTA_NT)
    fl75_n0 = find_first_threshold(nb_115, np.abs(fl_7p5_ng030["nt_avg"][:, 0] - 0.0), ION_DELTA_NT)
    fl75_n1 = find_first_threshold(nb_115, np.abs(fl_7p5_ng030["nt_avg"][:, 1] - 1.0), ION_DELTA_NT)
    q46_n0 = find_first_threshold(q_4p6_ng0["n_grid"], np.abs(q_4p6_ng0["nt_hist"][:, 0] - 0.0), ION_DELTA_NT)
    q46_n1 = find_first_threshold(q_4p6_ng0["n_grid"], np.abs(q_4p6_ng0["nt_hist"][:, 1] - 1.0), ION_DELTA_NT)

    summary = {
        "q75_ng030_n_ion_0": q75_n0,
        "q75_ng030_n_ion_1": q75_n1,
        "fl75_ng030_n_ion_0": fl75_n0,
        "fl75_ng030_n_ion_1": fl75_n1,
        "q46_ng0_n_ion_0": q46_n0,
        "q46_ng0_n_ion_1": q46_n1,
        "win_lo_GHz": win_lo,
        "win_mid_GHz": win_mid,
        "win_hi_GHz": win_hi,
        "win_min_nsafe": win_min_nsafe,
        "mid_lamb_shift_MHz": float(q_mid_ng0["lamb_shift_MHz"]),
        "mid_chi10_n0_MHz": float(q_mid_ng0["chi10_MHz"][0]),
        "mid_chi10_nsafe_MHz": float(q_mid_ng0["chi10_MHz"][min(nsafe_mid, len(q_mid_ng0["chi10_MHz"]) - 1)]),
        "mid_chi1_rwa_harm_MHz": float(q_mid_ng0["chi1_rwa_harm_MHz"]),
        "mid_chi1_full_pt2_MHz": float(q_mid_ng0["chi1_full_pt2_MHz"]),
        "mid_duff_chi10_n0_MHz": float(q_mid_duff["chi10_MHz"][0]),
        "max_window_p3_at_ceiling": float(max(r["p3_pois_at_window_ceiling"] for r in window_checks)),
        "window_checks": window_checks,
        "conv_nt_ladder": nt_ladder,
        "conv_7p5_n0_nt": conv_7p5_n0_nt,
        "conv_7p5_n1_nt": conv_7p5_n1_nt,
        "conv_mid_chi_nsafe_nt": conv_mid_chi_nsafe_nt,
        "conv_mid_p3_nsafe_nt": conv_mid_p3_nsafe_nt,
        "conv_nr_ladder": nr_ladder,
        "conv_7p5_n0_nr": conv_7p5_n0_nr,
        "conv_7p5_n1_nr": conv_7p5_n1_nr,
        "conv_7p5_chi35_nr": conv_7p5_chi40_nr,
    }
    print("STAGE4_SUMMARY_JSON=" + json.dumps(summary))


if __name__ == "__main__":
    main()
