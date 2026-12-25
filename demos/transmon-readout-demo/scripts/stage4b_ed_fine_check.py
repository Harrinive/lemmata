"""Stage 4b: Fine-n_g (101 points) quantized cQED validation & Floquet-vs-ED diagnostics.

Verifies the sharpened operating window cores:
  - Primary Window 1 core: 7.22, 7.24, 7.27, 7.30, 7.32 GHz
  - Secondary Window 2 core: 6.00, 6.06, 6.10, 6.14 GHz
  - Failure benchmark: 7.00 GHz
across 101 offset-charge points (dn_g = 0.005 across the full [0, 0.5] half-period)
in full quantized circuit-QED exact diagonalization, checking for any shifted
multiphoton resonances, extracting exact dressed bare-state infidelity breakdowns
(0<->1 mixing, P_2 dressing, P_{>=3} leakage), nonlinear chi_1(n) compression,
exact Purcell decay factors vs. (g_01/Delta)^2, and Floquet-vs-ED agreement.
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
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import numpy as np

from floquet_fast import diagonalize_and_track_fast, floquet_propagator_fast
from transmon_physics import (
    EC_GHZ_DEFAULT,
    EJ_GHZ_DEFAULT,
    G_GHZ_DEFAULT,
    solve_bare_transmon,
    solve_quantized_cqed,
)


def _ed_worker_full(args: tuple) -> dict:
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
    ov = res["branch_overlaps"][:, sl]

    infid = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p_comp = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p2 = np.empty((2, n_max_eval + 1), dtype=np.float64)
    p_high = np.empty((2, n_max_eval + 1), dtype=np.float64)
    dom_high_k = np.empty((2, n_max_eval + 1), dtype=np.int64)
    for j in (0, 1):
        infid[j] = 1.0 - p_t[j, :, j]
        p_comp[j] = p_t[j, :, 1 - j]
        p2[j] = p_t[j, :, 2]
        p_high[j] = np.sum(p_t[j, :, 3:], axis=1)
        dom_high_k[j] = 3 + np.argmax(p_t[j, :, 3:], axis=1)

    return {
        "ng": ng,
        "nt_exp": nt,
        "branch_overlaps": ov,
        "infid": infid,
        "p_comp": p_comp,
        "p2": p2,
        "p_high": p_high,
        "dom_high_k": dom_high_k,
        "chi1_of_n_ghz": res["chi1_of_n_ghz"][sl_chi],
        "lamb_ghz": float(res["lamb_ghz"]),
        "purcell_factor": float(res["purcell_factor"]),
    }


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_h5 = root / "runs" / "stage4b_ed_fine_check.h5"
    out_h5.parent.mkdir(parents=True, exist_ok=True)

    bare0 = solve_bare_transmon(EJ_GHZ_DEFAULT, EC_GHZ_DEFAULT, ng=0.0, n_cut=45, n_levels=24)
    w01 = float(bare0.evals_ghz[1] - bare0.evals_ghz[0])
    n01 = float(abs(bare0.n_op_eig[0, 1]))
    g01 = G_GHZ_DEFAULT * n01

    ng_fine = np.linspace(0.0, 0.5, 101)  # dn_g = 0.005 across full period
    configs = [
        # Primary Window 1 core (plus edges)
        (7.22, 20, 75, 45),
        (7.24, 20, 75, 45),
        (7.27, 20, 75, 45),
        (7.30, 20, 75, 45),
        (7.32, 20, 75, 45),
        # Secondary Window 2 core
        (6.00, 20, 65, 35),
        (6.06, 20, 65, 35),
        (6.10, 20, 65, 35),
        (6.14, 20, 65, 35),
        # Benchmark failure frequency
        (7.00, 20, 75, 45),
    ]

    n_workers = min(8, os.cpu_count() or 4)
    print("[1/3] Running 101-ng full-period quantized ED across 10 key frequencies...")
    ed_store = {}
    summary_rows = []

    for idx_c, (wr, nt, nr, nmax) in enumerate(configs):
        tasks = [(wr, float(ng), nt, nr, nmax) for ng in ng_fine]
        with ProcessPoolExecutor(max_workers=n_workers) as ex:
            rows = list(ex.map(_ed_worker_full, tasks))

        nt_arr = np.stack([r["nt_exp"] for r in rows], axis=0)
        ov_arr = np.stack([r["branch_overlaps"] for r in rows], axis=0)
        inf_arr = np.stack([r["infid"] for r in rows], axis=0)
        pcomp_arr = np.stack([r["p_comp"] for r in rows], axis=0)
        p2_arr = np.stack([r["p2"] for r in rows], axis=0)
        phigh_arr = np.stack([r["p_high"] for r in rows], axis=0)
        domk_arr = np.stack([r["dom_high_k"] for r in rows], axis=0)
        chi_arr = np.stack([r["chi1_of_n_ghz"] for r in rows], axis=0)
        lamb_arr = np.array([r["lamb_ghz"] for r in rows], dtype=np.float64)
        purc_arr = np.array([r["purcell_factor"] for r in rows], dtype=np.float64)

        # Compute worst-case thresholds and record exact culprit (ng, j, partner k)
        worst_p3_05 = nmax
        worst_p3_info = {}
        worst_p3_01 = nmax
        worst_sust_p3 = nmax
        worst_sust_info = {}
        worst_nt05 = nmax
        worst_nt05_info = {}
        worst_inf10 = nmax
        worst_inf20 = nmax

        n_ed_p3_05 = np.full((len(ng_fine), 2), nmax, dtype=np.int64)
        n_ed_sust_p3 = np.full((len(ng_fine), 2), nmax, dtype=np.int64)
        n_ed_nt05 = np.full((len(ng_fine), 2), nmax, dtype=np.int64)
        n_ed_inf10 = np.full((len(ng_fine), 2), nmax, dtype=np.int64)
        n_ed_inf20 = np.full((len(ng_fine), 2), nmax, dtype=np.int64)

        for i_ng in range(len(ng_fine)):
            for j in (0, 1):
                i_p3 = np.where(phigh_arr[i_ng, j] > 0.05)[0]
                if len(i_p3) > 0:
                    n0 = int(i_p3[0])
                    n_ed_p3_05[i_ng, j] = n0
                    if n0 < worst_p3_05:
                        worst_p3_05 = n0
                        worst_p3_info = {
                            "n": n0,
                            "ng": float(ng_fine[i_ng]),
                            "j": j,
                            "k": int(domk_arr[i_ng, j, n0]),
                            "p_high": float(phigh_arr[i_ng, j, n0]),
                            "nt": float(nt_arr[i_ng, j, n0]),
                        }
                i_p3_1 = np.where(phigh_arr[i_ng, j] > 0.01)[0]
                if len(i_p3_1) > 0 and int(i_p3_1[0]) < worst_p3_01:
                    worst_p3_01 = int(i_p3_1[0])

                run = 0
                for n_i, flag in enumerate(phigh_arr[i_ng, j] > 0.05):
                    run = run + 1 if flag else 0
                    if run >= 2:
                        ns = n_i - 1
                        n_ed_sust_p3[i_ng, j] = ns
                        if ns < worst_sust_p3:
                            worst_sust_p3 = ns
                            worst_sust_info = {
                                "n": ns,
                                "ng": float(ng_fine[i_ng]),
                                "j": j,
                                "k": int(domk_arr[i_ng, j, ns]),
                                "p_high": float(phigh_arr[i_ng, j, ns]),
                            }
                        break

                i_nt = np.where(nt_arr[i_ng, j] > j + 0.5)[0]
                if len(i_nt) > 0:
                    nn = int(i_nt[0])
                    n_ed_nt05[i_ng, j] = nn
                    if nn < worst_nt05:
                        worst_nt05 = nn
                        worst_nt05_info = {
                            "n": nn,
                            "ng": float(ng_fine[i_ng]),
                            "j": j,
                            "k": int(domk_arr[i_ng, j, nn]),
                            "nt": float(nt_arr[i_ng, j, nn]),
                        }

                i_10 = np.where(inf_arr[i_ng, j] > 0.10)[0]
                if len(i_10) > 0:
                    n_ed_inf10[i_ng, j] = int(i_10[0])
                    if int(i_10[0]) < worst_inf10:
                        worst_inf10 = int(i_10[0])
                i_20 = np.where(inf_arr[i_ng, j] > 0.20)[0]
                if len(i_20) > 0:
                    n_ed_inf20[i_ng, j] = int(i_20[0])
                    if int(i_20[0]) < worst_inf20:
                        worst_inf20 = int(i_20[0])

        # Also compute median bare-state infidelity breakdown at representative n
        n_rep = 20 if wr > 6.5 else 5
        med_inf0 = float(np.median(inf_arr[:, 0, n_rep]))
        med_inf1 = float(np.median(inf_arr[:, 1, n_rep]))
        med_p0_1 = float(np.median(pcomp_arr[:, 1, n_rep]))
        med_p2_1 = float(np.median(p2_arr[:, 1, n_rep]))
        med_ph_1 = float(np.median(phigh_arr[:, 1, n_rep]))

        delta = w01 - wr
        ncrit_01 = (delta ** 2) / (4.0 * g01 ** 2)
        purc_approx = (g01 / delta) ** 2
        purc_exact = float(np.mean(purc_arr))
        chi0_mhz = float(np.mean(chi_arr[:, 0]) * 1e3)
        chi_rep_mhz = float(np.median(chi_arr[:, n_rep]) * 1e3)
        lamb_mhz = float(np.mean(lamb_arr) * 1e3)

        # Matched-kappa = |chi_1(0)| unfiltered Purcell T_{1,P} (us) = 1 / (2*pi * eta_P * |chi_1(0)|)
        t1p_matched_us = 1.0 / (2.0 * math.pi * purc_exact * abs(chi0_mhz) * 1e-3) / 1e3

        row_info = {
            "wr_ghz": wr,
            "ncrit_01": round(ncrit_01, 2),
            "chi0_mhz": round(chi0_mhz, 3),
            f"chi_n{n_rep}_mhz": round(chi_rep_mhz, 3),
            "chi_compression_pct": round(100.0 * (1.0 - abs(chi_rep_mhz) / abs(chi0_mhz)), 2),
            "lamb_mhz": round(lamb_mhz, 3),
            "eta_P_exact": round(purc_exact, 6),
            "eta_P_approx": round(purc_approx, 6),
            "t1p_matched_kappa_us": round(t1p_matched_us, 2),
            "worst_p3_05": worst_p3_05,
            "worst_p3_01": worst_p3_01,
            "worst_sust_p3": worst_sust_p3,
            "worst_nt05": worst_nt05,
            "worst_inf10": worst_inf10,
            "worst_inf20": worst_inf20,
            "worst_p3_info": worst_p3_info,
            "worst_sust_info": worst_sust_info,
            "worst_nt05_info": worst_nt05_info,
            f"med_breakdown_n{n_rep}": {
                "infid_0": round(med_inf0, 5),
                "infid_1": round(med_inf1, 5),
                "p0_in_1": round(med_p0_1, 5),
                "p2_in_1": round(med_p2_1, 5),
                "p_ge3_in_1": round(med_ph_1, 5),
            },
        }
        summary_rows.append(row_info)
        ed_store[wr] = {
            "nt_exp": nt_arr,
            "branch_overlaps": ov_arr,
            "infid": inf_arr,
            "p_comp": pcomp_arr,
            "p2": p2_arr,
            "p_high": phigh_arr,
            "dom_high_k": domk_arr,
            "chi1_of_n_ghz": chi_arr,
            "lamb_ghz": lamb_arr,
            "purcell_factor": purc_arr,
            "n_ed_p3_05": n_ed_p3_05,
            "n_ed_sust_p3": n_ed_sust_p3,
            "n_ed_nt05": n_ed_nt05,
            "n_ed_inf10": n_ed_inf10,
            "n_ed_inf20": n_ed_inf20,
        }
        print(
            f"  [{idx_c+1}/{len(configs)}] wr={wr:.2f} GHz: chi0={chi0_mhz:+.3f} MHz, "
            f"eta_P={purc_exact:.5f} (approx {purc_approx:.5f}), T1P(k=|chi|)={t1p_matched_us:.1f} us | "
            f"ED worst: sust_p3={worst_sust_p3:2d}, p3_05={worst_p3_05:2d}, nt05={worst_nt05:2d}, "
            f"inf20={worst_inf20:2d}, inf10={worst_inf10:2d}"
        )
        if worst_p3_info:
            print(f"       p3_05 culprit: {worst_p3_info}")
        if worst_sust_info:
            print(f"       sust  culprit: {worst_sust_info}")

    print("[2/3] Direct Floquet vs. Quantized ED bare-state infidelity check (with +1/2 vacuum photon offset)...")
    # Compare Floquet at n_bar = n + 0.5 vs quantized ED at integer n for wr=7.24 GHz, ng=0.0
    b724 = solve_bare_transmon(EJ_GHZ_DEFAULT, EC_GHZ_DEFAULT, ng=0.0, n_cut=45, n_levels=24)
    n_ints = np.arange(0, 31, dtype=np.int64)
    nb_direct = n_ints.astype(np.float64)
    nb_vac = n_ints.astype(np.float64) + 0.5
    u_d, us_d = floquet_propagator_fast(b724.evals_ghz, b724.n_op_eig, 7.24, 2.0 * G_GHZ_DEFAULT * np.sqrt(nb_direct), n_steps=64, sample_stride=4)
    tr_d = diagonalize_and_track_fast(u_d, us_d, 7.24, n_track=14, n_eval_branches=2)
    u_v, us_v = floquet_propagator_fast(b724.evals_ghz, b724.n_op_eig, 7.24, 2.0 * G_GHZ_DEFAULT * np.sqrt(nb_vac), n_steps=64, sample_stride=4)
    tr_v = diagonalize_and_track_fast(u_v, us_v, 7.24, n_track=14, n_eval_branches=2)

    ed_inf1 = ed_store[7.24]["infid"][0, 1, :31]
    fl_inf1_direct = 1.0 - tr_d["p_avg"][:, 1, 1]
    fl_inf1_vac = 1.0 - tr_v["p_avg"][:, 1, 1]
    diff_direct = float(np.max(np.abs(ed_inf1 - fl_inf1_direct)))
    diff_vac = float(np.max(np.abs(ed_inf1 - fl_inf1_vac)))
    print(f"  wr=7.24 GHz, ng=0, n=0..30: max |ED_inf1(n) - Floq_inf1(n)| = {diff_direct:.5f}, vs Floq(n+0.5) = {diff_vac:.5f}")
    print(f"    At n=20: ED infid1={ed_inf1[20]:.5f}, Floq(20)={fl_inf1_direct[20]:.5f}, Floq(20.5)={fl_inf1_vac[20]:.5f}")

    print("[3/3] Persisting Stage 4b fine-ED dataset to HDF5...")
    with h5py.File(out_h5, "w") as f:
        f.attrs["ej_ghz"] = EJ_GHZ_DEFAULT
        f.attrs["ec_ghz"] = EC_GHZ_DEFAULT
        f.attrs["g_ghz"] = G_GHZ_DEFAULT
        f.attrs["summary_json"] = json.dumps(summary_rows)
        f.attrs["floq_ed_max_diff_direct"] = diff_direct
        f.attrs["floq_ed_max_diff_vac"] = diff_vac
        f.create_dataset("ng_grid", data=ng_fine)
        f.create_dataset("cmp_n_ints", data=n_ints)
        f.create_dataset("cmp_ed_inf1_724", data=ed_inf1)
        f.create_dataset("cmp_fl_inf1_724_direct", data=fl_inf1_direct)
        f.create_dataset("cmp_fl_inf1_724_vac", data=fl_inf1_vac)
        for wr, d in ed_store.items():
            gwr = f.create_group(f"wr_{wr:.2f}GHz")
            gwr.attrs["omega_r_ghz"] = wr
            for k, arr in d.items():
                gwr.create_dataset(k, data=arr)

    print(json.dumps(summary_rows, indent=2))


if __name__ == "__main__":
    main()
