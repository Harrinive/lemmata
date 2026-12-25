"""Stage 4: Full quantized transmon-resonator ED validation across continuous ng in [0, 0.5].

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

Cross-checks semiclassical Floquet predictions against full quantized circuit-resonator
exact diagonalization H_full(n_g) = H_t(n_g) + f_r a^dag a + g_ch n (a + a^dag) across
the ENTIRE continuous offset-charge period ng in [0, 0.5] (N_ng = 101, Delta ng = 0.005)
for:
  1. Primary certified operating point:   f_r = 7.355 GHz (n = 0..45)
  2. Secondary certified operating point: f_r = 6.120 GHz (n = 0..25)
  3. High-end secondary check point:      f_r = 6.320 GHz (n = 0..25)
  4. Breakdown benchmark:                 f_r = 7.000 GHz (n = 0..55)

Verifies 2D Hilbert-space convergence in both N_t = [14, 18, 22] and N_r = [60, 75, 95],
extracts exact nonlinear dispersive pull chi_1(n) = f_r^{(1)}(n) - f_r^{(0)}(n), bare-state
infidelity 1 - P_j^{(j)}(n), intermediate P_2 admixture, and strict integer last-safe /
first-exceeding bounds, and produces slide-readable 2-panel Figure 5.
"""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# Prevent BLAS thread oversubscription across ProcessPoolExecutor workers
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from transmon_core import (
    EC_GHZ,
    EJ_GHZ,
    G_GHZ,
    coupling_calibration,
    solve_bare_transmon,
    solve_quantized_transmon_resonator,
)
from stage3b_window_certification import track_floquet_fast_batched


def _worker_ed_ng(args: tuple) -> tuple:
    idx, fr_ghz, ng, g_ch, n_t, n_r, n_ch, n_max = args
    res = solve_quantized_transmon_resonator(
        EJ_GHZ, EC_GHZ, g_ch, fr_ghz, ng=float(ng),
        n_t=n_t, n_r=n_r, n_ch=n_ch, n_max_track=n_max, tracked_states=(0, 1)
    )
    pop = res["branch_pop_t"]  # (2, n_max+1, n_t)
    infid = np.empty((2, n_max + 1), dtype=np.float64)
    infid[0] = 1.0 - pop[0, :, 0]
    infid[1] = 1.0 - pop[1, :, 1]
    p2 = pop[:, :, 2]
    p_ge3 = np.sum(pop[:, :, 3:], axis=2)
    p_ge6 = np.sum(pop[:, :, 6:], axis=2)
    # Cross-talk mixing P_1^{(0)} and P_0^{(1)}
    mix_01 = np.vstack([pop[0, :, 1], pop[1, :, 0]])
    return (
        idx,
        res["branch_nt"],
        res["branch_nr"],
        infid,
        p2,
        mix_01,
        p_ge3,
        p_ge6,
        res["fr_dressed_ghz"],
        res["branch_edge_prob"],
        res["branch_step_ov"],
    )


def _worker_floq_ng(args: tuple) -> tuple:
    idx, fr_ghz, ng, g_ch, n_phot_float, n_t, n_ch = args
    ev, _, nop = solve_bare_transmon(EJ_GHZ, EC_GHZ, ng=float(ng), n_ch=n_ch, n_levels=n_t)
    nt, infid, p2, pge3 = track_floquet_fast_batched(ev, nop, g_ch, fr_ghz, n_phot_float, n_steps=48, avg_stride=2)
    return idx, nt.T, infid.T, p2.T, pge3.T  # transpose to (2, n_pts)


def run_ed_frequency_sweep(
    label: str,
    fr_ghz: float,
    ng_grid: np.ndarray,
    g_ch: float,
    n_t: int,
    n_r: int,
    n_ch: int,
    n_max: int,
) -> dict[str, np.ndarray]:
    n_ng = len(ng_grid)
    nt = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    nr = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    infid = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    p2 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    mix01 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    pge3 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    pge6 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    fr_dr = np.zeros((n_ng, 2, n_max), dtype=np.float64)
    edge = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    step_ov = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)

    tasks = [(i, fr_ghz, float(ng), g_ch, n_t, n_r, n_ch, n_max) for i, ng in enumerate(ng_grid)]
    with ProcessPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_worker_ed_ng, tasks):
            i, nt_i, nr_i, inf_i, p2_i, mx_i, pg3_i, pg6_i, frd_i, edg_i, sov_i = res
            nt[i] = nt_i
            nr[i] = nr_i
            infid[i] = inf_i
            p2[i] = p2_i
            mix01[i] = mx_i
            pge3[i] = pg3_i
            pge6[i] = pg6_i
            fr_dr[i] = frd_i
            edge[i] = edg_i
            step_ov[i] = sov_i

    # Matched semiclassical Floquet on exact integer photon grid + same ng_grid for direct comparison
    n_phot_float = np.arange(n_max + 1, dtype=np.float64)
    fl_nt = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    fl_infid = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    fl_p2 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    fl_pge3 = np.zeros((n_ng, 2, n_max + 1), dtype=np.float64)
    ftasks = [(i, fr_ghz, float(ng), g_ch, n_phot_float, 20, n_ch) for i, ng in enumerate(ng_grid)]
    with ProcessPoolExecutor(max_workers=8) as ex:
        for i, fnt, finf, fp2, fpg3 in ex.map(_worker_floq_ng, ftasks):
            fl_nt[i] = fnt
            fl_infid[i] = finf
            fl_p2[i] = fp2
            fl_pge3[i] = fpg3

    chi1_n = fr_dr[:, 1, :] - fr_dr[:, 0, :]  # (n_ng, n_max), scqubits relative to |0>
    lamb_n0 = fr_dr[:, 0, 0] - fr_ghz

    # Strict integer threshold indexing (last safe n where all m <= n satisfy metric <= thresh,
    # and first exceeding n_exc = n_safe + 1; NaN if never exceeded within scan cap)
    def integer_bounds(arr_ng_j_n: np.ndarray, thresh: float, sustained_len: int = 1) -> tuple[int, int, float]:
        # Worst across ng and j in {0, 1}
        n_ng_loc, _, n_pts = arr_ng_j_n.shape
        first_exc_per_ng = np.full(n_ng_loc, n_pts, dtype=np.int32)
        for i in range(n_ng_loc):
            for j in (0, 1):
                mask = (arr_ng_j_n[i, j] > thresh).astype(np.int32)
                if sustained_len > 1:
                    run = np.convolve(mask, np.ones(sustained_len, dtype=np.int32), mode="valid")
                    hits = np.where(run == sustained_len)[0]
                else:
                    hits = np.where(mask == 1)[0]
                if len(hits):
                    first_exc_per_ng[i] = min(first_exc_per_ng[i], int(hits[0]))
        i_worst = int(np.argmin(first_exc_per_ng))
        n_exc = int(first_exc_per_ng[i_worst])
        if n_exc >= n_pts:
            return n_pts - 1, -1, float(ng_grid[i_worst])
        return max(0, n_exc - 1), n_exc, float(ng_grid[i_worst])

    s_safe, s_exc, s_ng = integer_bounds(pge3, 0.05, sustained_len=1)
    p_safe, p_exc, p_ng = integer_bounds(pge3, 0.05, sustained_len=2)
    d15_safe, d15_exc, d15_ng = integer_bounds(infid, 0.15, sustained_len=2)
    d10_safe, d10_exc, d10_ng = integer_bounds(infid, 0.10, sustained_len=2)
    fl_s_safe, fl_s_exc, fl_s_ng = integer_bounds(fl_pge3, 0.05, sustained_len=1)
    fl_p_safe, fl_p_exc, fl_p_ng = integer_bounds(fl_pge3, 0.05, sustained_len=2)

    print(f"\n  [{label}] f_r = {fr_ghz:.3f} GHz (n_max={n_max}, N_t={n_t}, N_r={n_r}, N_ng={n_ng}):")
    print(f"    Max Fock edge prob at n_max (safe branches): {np.max(edge[:, :, :min(n_max, p_safe+1)]):.3e}")
    print(f"    ED low-n Lamb={np.mean(lamb_n0)*1e3:+.4f} MHz, chi1(n=0)={np.mean(chi1_n[:, 0])*1e3:+.4f} MHz")
    print(f"    ED worst-ng strict (P>=3 <= 0.05):    last_safe={s_safe:2d}, first_exc={s_exc:2d} (ng={s_ng:.3f})")
    print(f"    ED worst-ng sustained (2-pt P>=3):    last_safe={p_safe:2d}, first_exc={p_exc:2d} (ng={p_ng:.3f})")
    print(f"    Floquet worst-ng strict (int n):      last_safe={fl_s_safe:2d}, first_exc={fl_s_exc:2d} (ng={fl_s_ng:.3f})")
    print(f"    Floquet worst-ng sustained (2-pt):    last_safe={fl_p_safe:2d}, first_exc={fl_p_exc:2d} (ng={fl_p_ng:.3f})")
    print(f"    ED bare-state dressing <=10%:         last_safe={d10_safe:2d}, first_exc={d10_exc:2d}")
    print(f"    ED bare-state dressing <=15%:         last_safe={d15_safe:2d}, first_exc={d15_exc:2d}")
    # Report chi1(n) compression and full dressing breakdown at key safe n
    n_rep = min(d15_safe, p_safe)
    chi_rep = float(np.median(chi1_n[:, max(0, n_rep - 1)]))
    chi_0 = float(np.median(chi1_n[:, 0]))
    print(
        f"    At certified n={n_rep}: median chi1(n)={chi_rep*1e3:+.4f} MHz "
        f"({abs(chi_rep)/abs(chi_0)*100:.1f}% of chi1(0)), "
        f"median |0> infid={np.median(infid[:, 0, n_rep]):.4f} (P1={np.median(mix01[:, 0, n_rep]):.4f}), "
        f"median |1> infid={np.median(infid[:, 1, n_rep]):.4f} (P0={np.median(mix01[:, 1, n_rep]):.4f}, "
        f"P2={np.median(p2[:, 1, n_rep]):.4f}, max_ng P>=3={np.max(pge3[:, :, n_rep]):.4e})"
    )

    return {
        "fr_ghz": np.array(fr_ghz, dtype=np.float64),
        "ng_grid": ng_grid,
        "n_phot": np.arange(n_max + 1, dtype=np.int32),
        "ed_nt": nt,
        "ed_nr": nr,
        "ed_infid": infid,
        "ed_p2": p2,
        "ed_mix01": mix01,
        "ed_pge3": pge3,
        "ed_pge6": pge6,
        "ed_fr_dressed_ghz": fr_dr,
        "ed_chi1_ghz": chi1_n,
        "ed_edge_prob": edge,
        "ed_step_ov": step_ov,
        "fl_nt": fl_nt,
        "fl_infid": fl_infid,
        "fl_p2": fl_p2,
        "fl_pge3": fl_pge3,
        "summary_bounds": np.array(
            [s_safe, s_exc, p_safe, p_exc, d10_safe, d10_exc, d15_safe, d15_exc, fl_s_safe, fl_p_safe],
            dtype=np.int32,
        ),
        "summary_ngs": np.array([s_ng, p_ng, d10_ng, d15_ng, fl_s_ng, fl_p_ng], dtype=np.float64),
    }


def run_simulation(h5_path: Path) -> None:
    cal = coupling_calibration(EJ_GHZ, EC_GHZ, G_GHZ, n_ch=50)
    g_ch = cal["g_ch_ghz"]
    n_ch = 45

    print("[1/5] Running 2D Hilbert-space convergence ladders in N_t=[8, 10, 14, 18, 22] and N_r=[30, 40, 55, 75, 90]")
    fr_conv = 7.355
    ng_conv = 0.25
    n_eval = 25
    nt_ladder = np.array([8, 10, 14, 18, 22], dtype=np.int32)
    nr_ladder = np.array([30, 40, 55, 75, 90], dtype=np.int32)

    conv_nt_chi25 = np.zeros(len(nt_ladder), dtype=np.float64)
    conv_nt_inf25 = np.zeros(len(nt_ladder), dtype=np.float64)
    for idx, nt_v in enumerate(nt_ladder):
        r = solve_quantized_transmon_resonator(
            EJ_GHZ, EC_GHZ, g_ch, fr_conv, ng=ng_conv,
            n_t=int(nt_v), n_r=80, n_ch=n_ch, n_max_track=30, tracked_states=(0, 1)
        )
        conv_nt_chi25[idx] = float(r["fr_dressed_ghz"][1, n_eval] - r["fr_dressed_ghz"][0, n_eval])
        conv_nt_inf25[idx] = float(1.0 - r["branch_pop_t"][1, n_eval, 1])

    conv_nr_chi25 = np.zeros(len(nr_ladder), dtype=np.float64)
    conv_nr_inf25 = np.zeros(len(nr_ladder), dtype=np.float64)
    conv_nr_edge30 = np.zeros(len(nr_ladder), dtype=np.float64)
    for idx, nr_v in enumerate(nr_ladder):
        n_trk_loc = min(30, int(nr_v) - 2)
        r = solve_quantized_transmon_resonator(
            EJ_GHZ, EC_GHZ, g_ch, fr_conv, ng=ng_conv,
            n_t=18, n_r=int(nr_v), n_ch=n_ch, n_max_track=n_trk_loc, tracked_states=(0, 1)
        )
        conv_nr_chi25[idx] = float(r["fr_dressed_ghz"][1, n_eval] - r["fr_dressed_ghz"][0, n_eval])
        conv_nr_inf25[idx] = float(1.0 - r["branch_pop_t"][1, n_eval, 1])
        conv_nr_edge30[idx] = float(np.max(r["branch_edge_prob"][:, n_eval]))

    print("  N_t convergence at f_r=7.355 GHz, ng=0.25, n=25:")
    for nt_v, c_v, inf_v in zip(nt_ladder, conv_nt_chi25, conv_nt_inf25):
        print(f"    N_t={nt_v:2d}: chi1(25)={c_v*1e3:+.10f} MHz, infid_1(25)={inf_v:.12f}")
    print("  N_r convergence at f_r=7.355 GHz, ng=0.25, n=25:")
    for nr_v, c_v, inf_v, ed_v in zip(nr_ladder, conv_nr_chi25, conv_nr_inf25, conv_nr_edge30):
        print(f"    N_r={nr_v:2d}: chi1(25)={c_v*1e3:+.10f} MHz, infid_1(25)={inf_v:.12f}, edge(30)={ed_v:.3e}")

    ng_dense = np.linspace(0.0, 0.5, 101, dtype=np.float64)

    print("[2/5] Full quantized ED sweep across continuous ng (101 pts): Primary 7.355 GHz")
    res_prim = run_ed_frequency_sweep("Primary", 7.355, ng_dense, g_ch, n_t=18, n_r=75, n_ch=n_ch, n_max=45)

    print("[3/5] Full quantized ED sweep across continuous ng (101 pts): Secondary 6.120 GHz & 6.320 GHz")
    res_sec1 = run_ed_frequency_sweep("Secondary-6.12", 6.120, ng_dense, g_ch, n_t=18, n_r=60, n_ch=n_ch, n_max=25)
    res_sec2 = run_ed_frequency_sweep("Secondary-6.32", 6.320, ng_dense, g_ch, n_t=18, n_r=60, n_ch=n_ch, n_max=25)

    print("[4/5] Full quantized ED sweep across continuous ng (101 pts): Breakdown benchmark 7.000 GHz")
    res_brk = run_ed_frequency_sweep("Benchmark-7.00", 7.000, ng_dense, g_ch, n_t=18, n_r=85, n_ch=n_ch, n_max=55)

    print("[5/5] Saving float64 quantized ED validation datasets to HDF5")
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_path, "w") as f:
        meta = f.create_group("params")
        for k, v in cal.items():
            meta.attrs[k] = float(v)
        meta.attrs["n_ng"] = len(ng_dense)
        meta.attrs["n_ch"] = n_ch

        cv = f.create_group("convergence")
        cv.create_dataset("nt_ladder", data=nt_ladder)
        cv.create_dataset("nt_chi25_ghz", data=conv_nt_chi25)
        cv.create_dataset("nt_inf25", data=conv_nt_inf25)
        cv.create_dataset("nr_ladder", data=nr_ladder)
        cv.create_dataset("nr_chi25_ghz", data=conv_nr_chi25)
        cv.create_dataset("nr_inf25", data=conv_nr_inf25)
        cv.create_dataset("nr_edge30", data=conv_nr_edge30)

        for gname, d in (
            ("primary_7355", res_prim),
            ("secondary_6120", res_sec1),
            ("secondary_6320", res_sec2),
            ("benchmark_7000", res_brk),
        ):
            grp = f.create_group(gname)
            for k, v in d.items():
                grp.create_dataset(k, data=v)


def make_figure(h5_path: Path, fig_path: Path) -> None:
    with h5py.File(h5_path, "r") as f:
        def load_g(name: str) -> dict[str, np.ndarray]:
            return {
                k: (f[f"{name}/{k}"][()] if f[f"{name}/{k}"].ndim == 0 else f[f"{name}/{k}"][:])
                for k in f[name].keys()
            }
        p = load_g("primary_7355")
        s1 = load_g("secondary_6120")
        b = load_g("benchmark_7000")

    plt.rcParams.update({
        "font.size": 10.5,
        "axes.labelsize": 11.5,
        "axes.titlesize": 11.8,
        "legend.fontsize": 8.4,
        "xtick.labelsize": 10.0,
        "ytick.labelsize": 10.0,
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), dpi=200)

    # Panel (a): Worst-ng high-level leakage max_{ng, j} P_{>=3}(n) — Quantized ED vs Floquet
    def worst_pge3(arr: np.ndarray) -> np.ndarray:
        return np.max(arr, axis=(0, 1))

    # Plot benchmark 7.00 GHz, Primary 7.355 GHz, Secondary 6.120 GHz
    n_b = b["n_phot"]
    n_p = p["n_phot"]
    n_s = s1["n_phot"]

    ax1.semilogy(n_b, np.clip(worst_pge3(b["ed_pge3"]), 1e-6, 1.0), "o-", color="#d62728", lw=1.9, ms=3.5,
                 label="7.000 GHz (breakdown): Quantized ED")
    ax1.semilogy(n_b, np.clip(worst_pge3(b["fl_pge3"]), 1e-6, 1.0), "--", color="#d62728", lw=1.4, alpha=0.75,
                 label="7.000 GHz: Semiclassical Floquet")

    ax1.semilogy(n_p, np.clip(worst_pge3(p["ed_pge3"]), 1e-6, 1.0), "s-", color="#1f77b4", lw=2.0, ms=3.8,
                 label="7.355 GHz (primary): Quantized ED")
    ax1.semilogy(n_p, np.clip(worst_pge3(p["fl_pge3"]), 1e-6, 1.0), "--", color="#1f77b4", lw=1.4, alpha=0.75,
                 label="7.355 GHz: Semiclassical Floquet")

    ax1.semilogy(n_s, np.clip(worst_pge3(s1["ed_pge3"]), 1e-6, 1.0), "^-", color="#2ca02c", lw=2.0, ms=4.2,
                 label="6.120 GHz (secondary): Quantized ED")
    ax1.semilogy(n_s, np.clip(worst_pge3(s1["fl_pge3"]), 1e-6, 1.0), "--", color="#2ca02c", lw=1.4, alpha=0.75,
                 label="6.120 GHz: Semiclassical Floquet")

    ax1.axhline(0.05, color="#333333", ls=":", lw=1.4)
    ax1.text(0.8, 0.062, "5% leakage threshold", ha="left", va="bottom", fontsize=8.6, color="#333333",
             bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.82))

    ax1.set_xlim(0, 45)
    ax1.set_ylim(2e-5, 1.4)
    ax1.set_xlabel("Resonator photon number $n$")
    ax1.set_ylabel(r"Worst-$n_g$ leakage $\max_{n_g, j}\, P_{\geq 3}^{(j)}(n)$")
    ax1.set_title("(a) Quantized ED vs. Floquet across full $n_g \\in [0, 0.5]$")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(True, which="major", ls=":", alpha=0.35)
    ax1.legend(loc="lower right", frameon=True, framealpha=0.94, fontsize=8.0)

    # Panel (b): Exact nonlinear dispersive pull |chi_1(n)| and matched rate n*|chi_1(n)| vs n
    # Use median across ng (excluding resonant spikes) up to certified sustained ED ceiling
    p_n_max_plot = int(min(p["summary_bounds"][2], 32))  # up to ED sustained safe bound
    s_n_max_plot = int(min(s1["summary_bounds"][2], 18))

    n_p_c = np.arange(1, p_n_max_plot + 1)
    chi_p_mhz = np.median(np.abs(p["ed_chi1_ghz"][:, :p_n_max_plot]), axis=0) * 1e3
    gm_p_mhz = n_p_c * chi_p_mhz
    gm_p_lin = n_p_c * chi_p_mhz[0]

    n_s_c = np.arange(1, s_n_max_plot + 1)
    chi_s_mhz = np.median(np.abs(s1["ed_chi1_ghz"][:, :s_n_max_plot]), axis=0) * 1e3
    gm_s_mhz = n_s_c * chi_s_mhz
    gm_s_lin = n_s_c * chi_s_mhz[0]

    ax2.plot(n_p_c, gm_p_mhz, "s-", color="#1f77b4", lw=2.1, ms=4.0,
             label="7.355 GHz: exact $n|\\chi_1(n)|/2\\pi$ ($T_{1,P}\\!=\\!37\\,\\mu$s)")
    ax2.plot(n_p_c, gm_p_lin, ":", color="#1f77b4", lw=1.4, alpha=0.75,
             label="7.355 GHz: linear $n|\\chi_1(0)|/2\\pi$")
    ax2.plot(n_s_c, gm_s_mhz, "^-", color="#2ca02c", lw=2.1, ms=4.5,
             label="6.120 GHz: exact $n|\\chi_1(n)|/2\\pi$ ($T_{1,P}\\!=\\!1.3\\,\\mu$s)")
    ax2.plot(n_s_c, gm_s_lin, ":", color="#2ca02c", lw=1.4, alpha=0.75,
             label="6.120 GHz: linear $n|\\chi_1(0)|/2\\pi$")

    # Mark 10% and 15% bare-state dressing limits cleanly on each exact curve
    p_d10 = int(p["summary_bounds"][4])
    p_d15 = int(p["summary_bounds"][6])
    s_d10 = int(s1["summary_bounds"][4])
    s_d15 = int(s1["summary_bounds"][6])
    if 1 <= p_d10 <= p_n_max_plot:
        ax2.plot(p_d10, gm_p_mhz[p_d10 - 1], "o", color="#9467bd", ms=8.5, mec="black", mew=1.0, zorder=6,
                 label="10% bare-state dressing ceiling")
    if 1 <= p_d15 <= p_n_max_plot:
        ax2.plot(p_d15, gm_p_mhz[p_d15 - 1], "D", color="#ff7f0e", ms=8.0, mec="black", mew=1.0, zorder=6,
                 label="15% bare-state dressing ceiling")
    if 1 <= s_d10 <= s_n_max_plot:
        ax2.plot(s_d10, gm_s_mhz[s_d10 - 1], "o", color="#9467bd", ms=8.5, mec="black", mew=1.0, zorder=6)
    if 1 <= s_d15 <= s_n_max_plot:
        ax2.plot(s_d15, gm_s_mhz[s_d15 - 1], "D", color="#ff7f0e", ms=8.0, mec="black", mew=1.0, zorder=6)

    if 1 <= p_d15 <= p_n_max_plot:
        ax2.annotate(
            f"{gm_p_mhz[p_d15 - 1]:.1f} MHz\n($n={p_d15}$)",
            xy=(p_d15, gm_p_mhz[p_d15 - 1]), xytext=(p_d15 - 4.5, gm_p_mhz[p_d15 - 1] + 15.0),
            arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=1.1),
            fontsize=8.6, color="#1f77b4", fontweight="bold", ha="center",
        )
    if 1 <= s_d15 <= s_n_max_plot:
        ax2.annotate(
            f"{gm_s_mhz[s_d15 - 1]:.1f} MHz\n($n={s_d15}$)",
            xy=(s_d15, gm_s_mhz[s_d15 - 1]), xytext=(s_d15 + 4.8, gm_s_mhz[s_d15 - 1] - 4.0),
            arrowprops=dict(arrowstyle="->", color="#2ca02c", lw=1.1),
            fontsize=8.6, color="#2ca02c", fontweight="bold", ha="center",
        )

    ax2.set_xlim(0, max(p_n_max_plot, 28) + 2)
    ax2.set_ylim(0, max(float(np.max(gm_s_lin)), float(np.max(gm_p_lin))) * 0.94)
    ax2.set_xlabel("Resonator photon number $n$")
    ax2.set_ylabel("Nonlinear matched rate $n|\\chi_1(n)|/2\\pi$ [MHz]")
    ax2.set_title("(b) Dispersive pull saturation & dressing ceilings in ED")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(True, ls=":", alpha=0.35)
    ax2.legend(loc="upper right", frameon=True, framealpha=0.95, fontsize=7.9)

    fig.suptitle(
        "Full Quantized Transmon–Resonator ED Validation Across Continuous Offset Charge ($N_{n_g} = 101$)",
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

    h5_path = ROOT / "runs" / "stage4_quantized_ed.h5"
    fig_path = ROOT / "figs" / "fig5_quantized_ed_validation.png"

    if not args.plot_only:
        run_simulation(h5_path)
    make_figure(h5_path, fig_path)


if __name__ == "__main__":
    main()
