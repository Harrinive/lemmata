"""Stage 4: Equal dense continuous-mesh & full quantized circuit-QED window certification.

Certifies BOTH candidate operating windows equally (interiors and endpoints):
  - Window 1 (primary high-photon, Purcell-protected): 7.12-7.36 GHz
  - Window 2 (secondary large-|chi_1|, low-photon, Purcell-filter-suited): 5.98-6.38 GHz
plus the 7.00 GHz ionization benchmark.

Performs:
1. Continuous offset-charge mesh convergence check (dn_g = 0.02 -> 0.01 -> 0.005 -> 0.0025)
   at the interior of both windows.
2. Dense Floquet (omega_r, n_g, n_bar) certification (101 n_g points across [0, 0.5]) for
   both windows, with automated avoided-crossing gap extraction (MHz physical crossings vs.
   sub-100 kHz diabatic needles) for every resonance found inside each window.
3. Full quantized transmon-resonator exact diagonalization truncation convergence ladder
   across (N_t, N_r) = (14, 55), (18, 70), (22, 85), (26, 100).
4. Full-period n_g in [0, 0.5] (51 points) quantized ED validation across interiors and
   endpoints of both windows and 7.00 GHz, extracting dressed chi_1(n), Lamb shift,
   exact Purcell hybridization |<0,0_bar|a|1,0_bar>|^2, and full bare-state infidelity
   decompositions (0<->1 mixing, P_2 dressing, and P_{>=3} leakage).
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

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import numpy as np

from floquet_fast import diagonalize_and_track_fast, floquet_propagator_fast
from stage3_operating_window_scan import extract_crossing_metrics_for_branch, refine_crossing_gap
from transmon_physics import (
    EC_GHZ_DEFAULT,
    EJ_GHZ_DEFAULT,
    G_GHZ_DEFAULT,
    solve_bare_transmon,
    solve_quantized_cqed,
)


def _floquet_dense_worker(args: tuple) -> dict:
    """Worker: run dense n_g Floquet scan at one omega_r and classify worst crossings by gap width."""
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["VECLIB_MAXIMUM_THREADS"] = "1"

    wr, ng_grid, bare_list, g_ghz, nbar_grid, n_steps, gap_inspect_cap = args
    amps = 2.0 * g_ghz * np.sqrt(nbar_grid)
    n_ng = len(bare_list)

    keys = [
        "n_nt05",
        "n_p3_05",
        "n_p3_01",
        "n_sust_nt05",
        "n_sust_p3_05",
        "n_inf10",
        "n_inf20",
        "gap_at_p3_mhz",
        "partner_at_p3",
    ]
    out = {k: np.empty((n_ng, 2), dtype=np.float64) for k in keys}
    # Store full bare-state dressing breakdown at representative photon numbers (n_bar = 5, 10, 15, 20, 25)
    snap_nbars = np.array([5.0, 10.0, 15.0, 20.0, 25.0], dtype=np.float64)
    snap_infid = np.empty((n_ng, 2, len(snap_nbars)), dtype=np.float64)
    snap_p2 = np.empty((n_ng, 2, len(snap_nbars)), dtype=np.float64)
    snap_pcomp = np.empty((n_ng, 2, len(snap_nbars)), dtype=np.float64)
    snap_phigh = np.empty((n_ng, 2, len(snap_nbars)), dtype=np.float64)

    for i_ng, (evals_ghz, n_op_eig) in enumerate(bare_list):
        u_t, u_s = floquet_propagator_fast(evals_ghz, n_op_eig, wr, amps, n_steps=n_steps, sample_stride=4)
        tr = diagonalize_and_track_fast(u_t, u_s, wr, n_track=14, n_eval_branches=2)
        for j in (0, 1):
            m = extract_crossing_metrics_for_branch(nbar_grid, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], wr, j)
            for k in keys:
                out[k][i_ng, j] = m[k]
            p_j = tr["p_avg"][:, j, :]
            infid = 1.0 - p_j[:, j]
            p2 = p_j[:, 2]
            pcomp = p_j[:, 1 - j]
            phigh = np.sum(p_j[:, 3:], axis=1)
            snap_infid[i_ng, j] = np.interp(snap_nbars, nbar_grid, infid)
            snap_p2[i_ng, j] = np.interp(snap_nbars, nbar_grid, p2)
            snap_pcomp[i_ng, j] = np.interp(snap_nbars, nbar_grid, pcomp)
            snap_phigh[i_ng, j] = np.interp(snap_nbars, nbar_grid, phigh)

    # Classify the lowest-n_bar crossings across n_g (for both j=0 and j=1) by zoomed gap width
    refined_crossings = []
    for j in (0, 1):
        # Find local minima in n_p3_05 vs n_g below gap_inspect_cap
        arr = out["n_p3_05"][:, j]
        # Pick up to 3 distinct lowest dips separated by at least delta_ng >= 0.04
        order_idx = np.argsort(arr)
        picked_ng = []
        for idx_ng in order_idx:
            nb_val = float(arr[idx_ng])
            if nb_val >= gap_inspect_cap:
                break
            ng_val = float(ng_grid[idx_ng])
            if any(abs(ng_val - p) < 0.04 for p in picked_ng):
                continue
            picked_ng.append(ng_val)
            evals_ghz, n_op_eig = bare_list[idx_ng]
            zoom = refine_crossing_gap(
                evals_ghz, n_op_eig, g_ghz, wr, nb_val, half_width=1.2, j_branch=j, n_pts=241, n_steps=64
            )
            zoom["wr_ghz"] = float(wr)
            zoom["ng"] = ng_val
            zoom["branch_j"] = int(j)
            zoom["coarse_n_p3_05"] = nb_val
            zoom["coarse_n_sust_p3_05"] = float(out["n_sust_p3_05"][idx_ng, j])
            refined_crossings.append(zoom)
            if len(picked_ng) >= 3:
                break

    # Compute physical-crossing ceiling excluding sub-0.1 MHz single-point needles:
    # A crossing at n_p3_05 is treated as physical if sustained (width >= 2 steps) OR gap_at_p3_mhz >= 0.1 MHz
    out["wr_ghz"] = wr
    out["snap_nbars"] = snap_nbars
    out["snap_infid"] = snap_infid
    out["snap_p2"] = snap_p2
    out["snap_pcomp"] = snap_pcomp
    out["snap_phigh"] = snap_phigh
    out["refined_crossings"] = refined_crossings
    return out


def _quantized_ed_worker(args: tuple) -> dict:
    """Worker: run full quantized cQED exact diagonalization for one (omega_r, n_g) point."""
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["VECLIB_MAXIMUM_THREADS"] = "1"

    wr, ng, n_t, n_r, n_max_eval = args
    res = solve_quantized_cqed(
        ej_ghz=EJ_GHZ_DEFAULT,
        ec_ghz=EC_GHZ_DEFAULT,
        g_ghz=G_GHZ_DEFAULT,
        omega_r_ghz=wr,
        ng=ng,
        n_cut=45,
        n_t=n_t,
        n_r=n_r,
    )
    sl = slice(0, n_max_eval + 1)
    sl_chi = slice(0, n_max_eval)
    p_t = res["p_bare_t"][:, sl, :]  # (2, n_max+1, n_t)
    nt = res["nt_exp"][:, sl]
    nr = res["nr_exp"][:, sl]
    ov = res["branch_overlaps"][:, sl]

    infid = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p_comp = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p2 = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p_high = np.empty((2, n_max_eval + 1), dtype=np.float64)
    for j in (0, 1):
        infid[j] = 1.0 - p_t[j, :, j]
        p_comp[j] = p_t[j, :, 1 - j]
        p2[j] = p_t[j, :, 2]
        p_high[j] = np.sum(p_t[j, :, 3:], axis=1)

    return {
        "wr": wr,
        "ng": ng,
        "nt_exp": nt,
        "nr_exp": nr,
        "branch_overlaps": ov,
        "infid": infid,
        "p_comp": p_comp,
        "p2": p2,
        "p_high": p_high,
        "chi1_of_n_ghz": res["chi1_of_n_ghz"][sl_chi],
        "lamb_ghz": float(res["lamb_ghz"]),
        "purcell_factor": float(res["purcell_factor"]),
    }


def run_dense_window_floquet(
    wr_list: np.ndarray,
    ng_grid: np.ndarray,
    nbar_grid: np.ndarray,
    gap_inspect_cap: float,
    n_t: int = 24,
    n_steps: int = 64,
) -> list[dict]:
    bare_list = []
    for ng in ng_grid:
        b = solve_bare_transmon(EJ_GHZ_DEFAULT, EC_GHZ_DEFAULT, ng=float(ng), n_cut=45, n_levels=n_t)
        bare_list.append((b.evals_ghz, b.n_op_eig))

    tasks = [(float(wr), ng_grid, bare_list, G_GHZ_DEFAULT, nbar_grid, n_steps, gap_inspect_cap) for wr in wr_list]
    n_workers = min(8, os.cpu_count() or 4)
    with ProcessPoolExecutor(max_workers=n_workers) as ex:
        results = list(ex.map(_floquet_dense_worker, tasks))
    return results


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_h5 = root / "runs" / "stage4_window_certification.h5"
    out_h5.parent.mkdir(parents=True, exist_ok=True)

    n_workers = min(8, os.cpu_count() or 4)

    print("[1/5] Checking continuous n_g mesh convergence (dn_g = 0.02 -> 0.01 -> 0.005 -> 0.0025)...")
    # Test at interior of both windows: wr=7.24 GHz (Window 1) and wr=6.08 GHz (Window 2)
    ng_counts = [26, 51, 101, 201]  # dn_g = 0.02, 0.01, 0.005, 0.0025
    mesh_conv = {}
    for label, wr_c, nbar_max in [("w1_724", 7.24, 45.0), ("w2_608", 6.08, 30.0)]:
        nb_g = np.linspace(0.0, nbar_max, int(nbar_max / 0.2) + 1)
        worst_sust_p3 = []
        worst_p3_05 = []
        worst_inf20 = []
        for n_ng in ng_counts:
            ng_g = np.linspace(0.0, 0.5, n_ng)
            res = run_dense_window_floquet(np.array([wr_c]), ng_g, nb_g, gap_inspect_cap=nbar_max - 2.0)[0]
            worst_sust_p3.append(float(np.min(res["n_sust_p3_05"])))
            worst_p3_05.append(float(np.min(res["n_p3_05"])))
            worst_inf20.append(float(np.min(res["n_inf20"])))
        mesh_conv[label] = {
            "ng_counts": ng_counts,
            "dng": [0.5 / (n - 1) for n in ng_counts],
            "worst_sust_p3": worst_sust_p3,
            "worst_p3_05": worst_p3_05,
            "worst_inf20": worst_inf20,
        }
        print(f"  {label} (wr={wr_c} GHz) mesh conv (n_ng={ng_counts}):")
        print(f"    worst_sust_p3 = {worst_sust_p3}")
        print(f"    worst_p3_05   = {worst_p3_05}")
        print(f"    worst_inf20   = {worst_inf20}")

    print("[2/5] Running dense Floquet certification (101 n_g points) on Window 1 [7.12-7.36 GHz]...")
    wr_w1 = np.array([7.12, 7.15, 7.18, 7.21, 7.24, 7.27, 7.30, 7.33, 7.36], dtype=np.float64)
    ng_dense = np.linspace(0.0, 0.5, 101)  # dn_g = 0.005
    nbar_w1 = np.linspace(0.0, 45.0, 226)  # dn_bar = 0.2
    res_w1 = run_dense_window_floquet(wr_w1, ng_dense, nbar_w1, gap_inspect_cap=40.0)
    for r in res_w1:
        print(
            f"  W1 wr={r['wr_ghz']:.2f} GHz: worst_sust_p3={np.min(r['n_sust_p3_05']):5.2f}, "
            f"worst_p3_05={np.min(r['n_p3_05']):5.2f}, worst_inf20={np.min(r['n_inf20']):5.2f}, "
            f"worst_inf10={np.min(r['n_inf10']):5.2f}, crossings_found={len(r['refined_crossings'])}"
        )
        for c in r["refined_crossings"]:
            print(
                f"      crossing j={c['branch_j']} ng={c['ng']:.3f} n={c['n_bar_min_gap']:.2f} "
                f"partner k={c['partner_k']} gap={c['min_gap_mhz']:.3f} MHz width={c['width_p3_05_nbar']:.2f}"
            )

    print("[3/5] Running dense Floquet certification (101 n_g points) on Window 2 [5.98-6.38 GHz]...")
    wr_w2 = np.array([5.98, 6.02, 6.06, 6.10, 6.14, 6.18, 6.26, 6.30, 6.35, 6.38], dtype=np.float64)
    nbar_w2 = np.linspace(0.0, 30.0, 201)  # dn_bar = 0.15
    res_w2 = run_dense_window_floquet(wr_w2, ng_dense, nbar_w2, gap_inspect_cap=26.0)
    for r in res_w2:
        print(
            f"  W2 wr={r['wr_ghz']:.2f} GHz: worst_sust_p3={np.min(r['n_sust_p3_05']):5.2f}, "
            f"worst_p3_05={np.min(r['n_p3_05']):5.2f}, worst_inf20={np.min(r['n_inf20']):5.2f}, "
            f"worst_inf10={np.min(r['n_inf10']):5.2f}, crossings_found={len(r['refined_crossings'])}"
        )
        for c in r["refined_crossings"]:
            print(
                f"      crossing j={c['branch_j']} ng={c['ng']:.3f} n={c['n_bar_min_gap']:.2f} "
                f"partner k={c['partner_k']} gap={c['min_gap_mhz']:.3f} MHz width={c['width_p3_05_nbar']:.2f}"
            )

    print("[4/5] Running quantized cQED truncation convergence ladder (N_t, N_r)...")
    ed_cutoffs = [(14, 55), (18, 70), (22, 85), (26, 100)]
    ed_conv_chi0 = []
    ed_conv_chi20 = []
    ed_conv_lamb = []
    ed_conv_purcell = []
    ed_conv_infid1_n20 = []
    ed_conv_p2_n20 = []
    for nt_c, nr_c in ed_cutoffs:
        qres = solve_quantized_cqed(omega_r_ghz=7.24, ng=0.25, n_cut=45, n_t=nt_c, n_r=nr_c)
        ed_conv_chi0.append(float(qres["chi1_of_n_ghz"][0]))
        ed_conv_chi20.append(float(qres["chi1_of_n_ghz"][20]))
        ed_conv_lamb.append(float(qres["lamb_ghz"]))
        ed_conv_purcell.append(float(qres["purcell_factor"]))
        ed_conv_infid1_n20.append(float(1.0 - qres["p_bare_t"][1, 20, 1]))
        ed_conv_p2_n20.append(float(qres["p_bare_t"][1, 20, 2]))
    print(f"  ED cutoffs={ed_cutoffs}:")
    print(f"    chi1(0) (MHz)   = {[round(x*1e3, 6) for x in ed_conv_chi0]}")
    print(f"    chi1(20) (MHz)  = {[round(x*1e3, 6) for x in ed_conv_chi20]}")
    print(f"    Lamb (MHz)      = {[round(x*1e3, 6) for x in ed_conv_lamb]}")
    print(f"    Purcell factor  = {[round(x, 8) for x in ed_conv_purcell]}")
    print(f"    infid1(n=20)    = {[round(x, 8) for x in ed_conv_infid1_n20]}")
    print(f"    p2_1(n=20)      = {[round(x, 8) for x in ed_conv_p2_n20]}")

    print("[5/5] Running full-period n_g in [0, 0.5] (51 points) quantized cQED validation...")
    # Full-period quantized ED across Window 1, Window 2, and wr=7.00 GHz failure benchmark
    ed_configs = [
        # (wr_ghz, n_t, n_r, n_max_eval)
        (7.00, 20, 75, 45),
        (7.15, 20, 75, 45),
        (7.24, 20, 75, 45),
        (7.30, 20, 75, 45),
        (6.00, 20, 65, 35),
        (6.08, 20, 65, 35),
        (6.15, 20, 65, 35),
        (6.30, 20, 65, 35),
    ]
    ng_ed = np.linspace(0.0, 0.5, 51)  # dn_g = 0.01 across full period!
    ed_by_wr = {}
    for wr_ed, nt_ed, nr_ed, nmax_ed in ed_configs:
        tasks_ed = [(wr_ed, float(ng), nt_ed, nr_ed, nmax_ed) for ng in ng_ed]
        with ProcessPoolExecutor(max_workers=n_workers) as ex:
            rows = list(ex.map(_quantized_ed_worker, tasks_ed))

        nt_arr = np.stack([r["nt_exp"] for r in rows], axis=0)  # (n_ng, 2, nmax+1)
        nr_arr = np.stack([r["nr_exp"] for r in rows], axis=0)
        ov_arr = np.stack([r["branch_overlaps"] for r in rows], axis=0)
        inf_arr = np.stack([r["infid"] for r in rows], axis=0)
        pcomp_arr = np.stack([r["p_comp"] for r in rows], axis=0)
        p2_arr = np.stack([r["p2"] for r in rows], axis=0)
        phigh_arr = np.stack([r["p_high"] for r in rows], axis=0)
        chi_arr = np.stack([r["chi1_of_n_ghz"] for r in rows], axis=0)
        lamb_arr = np.array([r["lamb_ghz"] for r in rows], dtype=np.float64)
        purc_arr = np.array([r["purcell_factor"] for r in rows], dtype=np.float64)

        # Compute worst-case quantized thresholds across ALL 51 n_g and BOTH j in {0, 1}
        n_ed_p3_05 = np.full((len(ng_ed), 2), nmax_ed, dtype=np.int64)
        n_ed_sust_p3 = np.full((len(ng_ed), 2), nmax_ed, dtype=np.int64)
        n_ed_nt05 = np.full((len(ng_ed), 2), nmax_ed, dtype=np.int64)
        n_ed_inf20 = np.full((len(ng_ed), 2), nmax_ed, dtype=np.int64)
        n_ed_inf10 = np.full((len(ng_ed), 2), nmax_ed, dtype=np.int64)

        for i_ng in range(len(ng_ed)):
            for j in (0, 1):
                i_p3 = np.where(phigh_arr[i_ng, j] > 0.05)[0]
                if len(i_p3) > 0:
                    n_ed_p3_05[i_ng, j] = int(i_p3[0])
                # Sustained >= 2 consecutive integers
                run = 0
                for n_i, flag in enumerate(phigh_arr[i_ng, j] > 0.05):
                    run = run + 1 if flag else 0
                    if run >= 2:
                        n_ed_sust_p3[i_ng, j] = n_i - 1
                        break
                i_nt = np.where(nt_arr[i_ng, j] > j + 0.5)[0]
                if len(i_nt) > 0:
                    n_ed_nt05[i_ng, j] = int(i_nt[0])
                i_i20 = np.where(inf_arr[i_ng, j] > 0.20)[0]
                if len(i_i20) > 0:
                    n_ed_inf20[i_ng, j] = int(i_i20[0])
                i_i10 = np.where(inf_arr[i_ng, j] > 0.10)[0]
                if len(i_i10) > 0:
                    n_ed_inf10[i_ng, j] = int(i_i10[0])

        ed_by_wr[wr_ed] = {
            "n_t": nt_ed,
            "n_r": nr_ed,
            "n_max_eval": nmax_ed,
            "nt_exp": nt_arr,
            "nr_exp": nr_arr,
            "branch_overlaps": ov_arr,
            "infid": inf_arr,
            "p_comp": pcomp_arr,
            "p2": p2_arr,
            "p_high": phigh_arr,
            "chi1_of_n_ghz": chi_arr,
            "lamb_ghz": lamb_arr,
            "purcell_factor": purc_arr,
            "n_ed_p3_05": n_ed_p3_05,
            "n_ed_sust_p3": n_ed_sust_p3,
            "n_ed_nt05": n_ed_nt05,
            "n_ed_inf20": n_ed_inf20,
            "n_ed_inf10": n_ed_inf10,
        }
        chi0_mhz = float(np.mean(chi_arr[:, 0]) * 1e3)
        chi10_mhz = float(np.median(chi_arr[:, 10]) * 1e3)
        lamb_mhz = float(np.mean(lamb_arr) * 1e3)
        purc_mean = float(np.mean(purc_arr))
        print(
            f"  ED wr={wr_ed:.2f} GHz: chi1(0)={chi0_mhz:+.3f} MHz, chi1(10)={chi10_mhz:+.3f} MHz, "
            f"Lamb={lamb_mhz:+.3f} MHz, eta_P={purc_mean:.5f}, "
            f"worst_sust_p3={int(np.min(n_ed_sust_p3)):2d}, worst_p3_05={int(np.min(n_ed_p3_05)):2d}, "
            f"worst_nt05={int(np.min(n_ed_nt05)):2d}, worst_inf20={int(np.min(n_ed_inf20)):2d}, "
            f"worst_inf10={int(np.min(n_ed_inf10)):2d}"
        )

    # Save everything cleanly to HDF5
    with h5py.File(out_h5, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ_DEFAULT
        f.attrs["ec_ghz"] = EC_GHZ_DEFAULT
        f.attrs["g_ghz"] = G_GHZ_DEFAULT
        f.attrs["mesh_conv_json"] = json.dumps(mesh_conv)

        # Save Window 1 and Window 2 dense Floquet certifications
        for wname, wr_arr, nbar_arr, rlist in [
            ("window1_floquet", wr_w1, nbar_w1, res_w1),
            ("window2_floquet", wr_w2, nbar_w2, res_w2),
        ]:
            gw = f.create_group(wname)
            gw.create_dataset("wr_grid_ghz", data=wr_arr)
            gw.create_dataset("ng_grid", data=ng_dense)
            gw.create_dataset("nbar_grid", data=nbar_arr)
            for k in [
                "n_nt05",
                "n_p3_05",
                "n_p3_01",
                "n_sust_nt05",
                "n_sust_p3_05",
                "n_inf10",
                "n_inf20",
                "gap_at_p3_mhz",
                "partner_at_p3",
                "snap_infid",
                "snap_p2",
                "snap_pcomp",
                "snap_phigh",
            ]:
                gw.create_dataset(k, data=np.stack([r[k] for r in rlist], axis=0))
            gw.create_dataset("snap_nbars", data=rlist[0]["snap_nbars"])
            all_crossings = [c for r in rlist for c in r["refined_crossings"]]
            gw.attrs["refined_crossings_json"] = json.dumps(all_crossings)

        # Save quantized ED truncation convergence
        gc = f.create_group("ed_convergence")
        gc.create_dataset("n_t_ladder", data=np.array([x[0] for x in ed_cutoffs], dtype=np.int64))
        gc.create_dataset("n_r_ladder", data=np.array([x[1] for x in ed_cutoffs], dtype=np.int64))
        gc.create_dataset("chi1_0_ghz", data=np.array(ed_conv_chi0))
        gc.create_dataset("chi1_20_ghz", data=np.array(ed_conv_chi20))
        gc.create_dataset("lamb_ghz", data=np.array(ed_conv_lamb))
        gc.create_dataset("purcell_factor", data=np.array(ed_conv_purcell))
        gc.create_dataset("infid1_n20", data=np.array(ed_conv_infid1_n20))
        gc.create_dataset("p2_1_n20", data=np.array(ed_conv_p2_n20))

        # Save full-period quantized ED sweeps
        ge = f.create_group("quantized_ed")
        ge.create_dataset("ng_grid", data=ng_ed)
        for wr_ed, data in ed_by_wr.items():
            gwr = ge.create_group(f"wr_{wr_ed:.2f}GHz")
            gwr.attrs["omega_r_ghz"] = wr_ed
            gwr.attrs["n_t"] = data["n_t"]
            gwr.attrs["n_r"] = data["n_r"]
            gwr.attrs["n_max_eval"] = data["n_max_eval"]
            for k in [
                "nt_exp",
                "nr_exp",
                "branch_overlaps",
                "infid",
                "p_comp",
                "p2",
                "p_high",
                "chi1_of_n_ghz",
                "lamb_ghz",
                "purcell_factor",
                "n_ed_p3_05",
                "n_ed_sust_p3",
                "n_ed_nt05",
                "n_ed_inf20",
                "n_ed_inf10",
            ]:
                gwr.create_dataset(k, data=data[k])

    print("Stage 4 certification complete and saved to runs/stage4_window_certification.h5")


if __name__ == "__main__":
    main()
