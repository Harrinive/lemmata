"""Stage 1: Bare transmon spectrum, charge dispersion, barrier structure, and truncation convergence.

Computes exact charge-basis eigenstates of the E_J/E_C = 50 transmon
(E_J/h = 14.0 GHz, E_C/h = 0.28 GHz) across offset charge n_g in [0, 0.5],
verifies monotonic convergence across charge cutoffs n_cut in {20, 30, 45, 60},
compares exact charge dispersion against Koch et al. (2007) Eq. (2.5), and
quantifies beyond-Duffing matrix elements and above-barrier free-rotor dispersion.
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
from pathlib import Path

import h5py
import numpy as np

from transmon_physics import (
    EC_GHZ_DEFAULT,
    EJ_GHZ_DEFAULT,
    G_GHZ_DEFAULT,
    koch_charge_dispersion_ghz,
    solve_bare_transmon,
)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_h5 = root / "runs" / "stage1_bare_transmon.h5"
    out_h5.parent.mkdir(parents=True, exist_ok=True)

    ej = EJ_GHZ_DEFAULT
    ec = EC_GHZ_DEFAULT
    g = G_GHZ_DEFAULT
    n_levels = 25

    print("[1/3] Checking charge-basis truncation convergence ladder...")
    cutoffs = [20, 30, 45, 60]
    conv_evals_ng0 = []
    conv_evals_ng05 = []
    for nc in cutoffs:
        b0 = solve_bare_transmon(ej, ec, ng=0.0, n_cut=nc, n_levels=n_levels)
        b5 = solve_bare_transmon(ej, ec, ng=0.5, n_cut=nc, n_levels=n_levels)
        conv_evals_ng0.append(b0.evals_ghz)
        conv_evals_ng05.append(b5.evals_ghz)
    conv_evals_ng0 = np.asarray(conv_evals_ng0)
    conv_evals_ng05 = np.asarray(conv_evals_ng05)

    # Max absolute error across lowest 20 levels vs highest cutoff n_cut=60
    max_err_20lev = [
        float(
            max(
                np.max(np.abs(conv_evals_ng0[i, :20] - conv_evals_ng0[-1, :20])),
                np.max(np.abs(conv_evals_ng05[i, :20] - conv_evals_ng05[-1, :20])),
            )
        )
        for i in range(len(cutoffs))
    ]
    step_deltas_20lev = [
        float(
            max(
                np.max(np.abs(conv_evals_ng0[i + 1, :20] - conv_evals_ng0[i, :20])),
                np.max(np.abs(conv_evals_ng05[i + 1, :20] - conv_evals_ng05[i, :20])),
            )
        )
        for i in range(len(cutoffs) - 1)
    ]
    print(f"  cutoffs={cutoffs}, max_err_vs_60 (GHz)={max_err_20lev}, step_deltas={step_deltas_20lev}")

    print("[2/3] Sweeping bare spectrum across offset charge n_g in [0, 0.5]...")
    n_cut_prod = 45
    ng_grid = np.linspace(0.0, 0.5, 101)
    evals_vs_ng = np.empty((len(ng_grid), n_levels), dtype=np.float64)
    n_op_ng0 = None
    for idx, ng in enumerate(ng_grid):
        b = solve_bare_transmon(ej, ec, ng=float(ng), n_cut=n_cut_prod, n_levels=n_levels)
        evals_vs_ng[idx] = b.evals_ghz
        if idx == 0:
            n_op_ng0 = b.n_op_eig

    # Compute energy referenced to E_0(ng=0) and relative to cosine barrier top (+E_J)
    e0_ref = float(evals_vs_ng[0, 0])
    evals_rel_e0 = evals_vs_ng - e0_ref
    barrier_top_rel_e0 = ej - e0_ref  # +E_J - E_0

    # Peak-to-peak charge dispersion across n_g in [0, 0.5]
    # Note: transition dispersion delta_w01 and single-level dispersion delta_Ej
    level_disp_ghz = np.max(evals_vs_ng, axis=0) - np.min(evals_vs_ng, axis=0)
    trans_01_vs_ng = evals_vs_ng[:, 1] - evals_vs_ng[:, 0]
    trans_12_vs_ng = evals_vs_ng[:, 2] - evals_vs_ng[:, 1]
    w01_mean_ghz = float(np.mean(trans_01_vs_ng))
    w01_ng0_ghz = float(trans_01_vs_ng[0])
    w12_ng0_ghz = float(trans_12_vs_ng[0])
    alpha_ghz = w12_ng0_ghz - w01_ng0_ghz
    delta_w01_ghz = float(np.max(trans_01_vs_ng) - np.min(trans_01_vs_ng))
    delta_w12_ghz = float(np.max(trans_12_vs_ng) - np.min(trans_12_vs_ng))

    # Koch asymptotic formula check for m = 0..6
    koch_disp_ghz = np.array([koch_charge_dispersion_ghz(ej, ec, m) for m in range(7)], dtype=np.float64)
    exact_disp_low = level_disp_ghz[:7]
    koch_ratio = exact_disp_low / koch_disp_ghz

    # Matrix elements at n_g = 0
    assert n_op_ng0 is not None
    n_abs = np.abs(n_op_ng0)
    n01_abs = float(n_abs[0, 1])
    n_zpf_harm = (ej / (32.0 * ec)) ** 0.25
    g01_ghz = g * n01_abs
    g_ratio_sq = n01_abs ** 2

    # Nearest-neighbor vs beyond-nearest-neighbor charge matrix elements
    nn_elements = np.array([n_abs[j, j + 1] for j in range(15)], dtype=np.float64)
    nn_harm = np.array([n01_abs * math.sqrt(j + 1.0) for j in range(15)], dtype=np.float64)
    # 3-step (Delta j = 3) matrix elements forbidden in harmonic/Duffing linear coupling
    step3_elements = np.array([n_abs[j, j + 3] for j in range(12)], dtype=np.float64)

    # Number of levels strictly below cosine barrier top (+E_J) at n_g = 0 and n_g = 0.5
    n_bound_ng0 = int(np.sum(evals_vs_ng[0] < ej))
    n_bound_ng05 = int(np.sum(evals_vs_ng[-1] < ej))
    # Steepest charge dispersion slope |dE_m/dn_g| for m = 0..14 (GHz per unit n_g)
    dE_dng = np.gradient(evals_vs_ng, ng_grid, axis=0)
    max_slope_ghz = np.max(np.abs(dE_dng[:, :15]), axis=0)

    print("[3/3] Persisting Stage 1 results to HDF5...")
    with h5py.File(out_h5, "w") as f:
        f.attrs["ej_ghz"] = ej
        f.attrs["ec_ghz"] = ec
        f.attrs["ej_over_ec"] = ej / ec
        f.attrs["g_ghz"] = g
        f.attrs["g01_ghz"] = g01_ghz
        f.attrs["n01_abs"] = n01_abs
        f.attrs["n_zpf_harm"] = n_zpf_harm
        f.attrs["n01_sq_convention_factor"] = g_ratio_sq
        f.attrs["w01_ng0_ghz"] = w01_ng0_ghz
        f.attrs["w12_ng0_ghz"] = w12_ng0_ghz
        f.attrs["alpha_ghz"] = alpha_ghz
        f.attrs["e0_abs_ghz"] = e0_ref
        f.attrs["barrier_top_rel_e0_ghz"] = barrier_top_rel_e0
        f.attrs["n_bound_ng0"] = n_bound_ng0
        f.attrs["n_bound_ng05"] = n_bound_ng05
        f.attrs["delta_w01_ghz"] = delta_w01_ghz
        f.attrs["delta_w12_ghz"] = delta_w12_ghz
        f.attrs["n_cut_prod"] = n_cut_prod

        grp_conv = f.create_group("convergence")
        grp_conv.create_dataset("n_cut", data=np.array(cutoffs, dtype=np.int64))
        grp_conv.create_dataset("evals_ng0_ghz", data=conv_evals_ng0)
        grp_conv.create_dataset("evals_ng05_ghz", data=conv_evals_ng05)
        grp_conv.create_dataset("max_err_20lev_ghz", data=np.array(max_err_20lev))
        grp_conv.create_dataset("step_deltas_20lev_ghz", data=np.array(step_deltas_20lev))

        grp_spec = f.create_group("spectrum")
        grp_spec.create_dataset("ng_grid", data=ng_grid)
        grp_spec.create_dataset("evals_abs_ghz", data=evals_vs_ng)
        grp_spec.create_dataset("evals_rel_e0_ghz", data=evals_rel_e0)
        grp_spec.create_dataset("level_disp_ghz", data=level_disp_ghz)
        grp_spec.create_dataset("koch_disp_m0_6_ghz", data=koch_disp_ghz)
        grp_spec.create_dataset("koch_ratio_m0_6", data=koch_ratio)
        grp_spec.create_dataset("max_slope_dE_dng_ghz", data=max_slope_ghz)
        grp_spec.create_dataset("n_op_abs_ng0", data=n_abs)
        grp_spec.create_dataset("nn_elements", data=nn_elements)
        grp_spec.create_dataset("nn_harm", data=nn_harm)
        grp_spec.create_dataset("step3_elements", data=step3_elements)

    summary = {
        "w01_ng0_ghz": round(w01_ng0_ghz, 6),
        "w12_ng0_ghz": round(w12_ng0_ghz, 6),
        "alpha_ghz": round(alpha_ghz, 6),
        "n01_abs": round(n01_abs, 6),
        "n_zpf_harm": round(n_zpf_harm, 6),
        "g01_ghz": round(g01_ghz, 6),
        "n01_sq_factor": round(g_ratio_sq, 6),
        "barrier_top_rel_e0_ghz": round(barrier_top_rel_e0, 6),
        "n_bound_ng0": n_bound_ng0,
        "n_bound_ng05": n_bound_ng05,
        "delta_w01_khz": round(delta_w01_ghz * 1e6, 3),
        "delta_w12_khz": round(delta_w12_ghz * 1e6, 3),
        "level_disp_ghz_0_to_10": [round(float(x), 7) for x in level_disp_ghz[:11]],
        "koch_ratio_m0_to_4": [round(float(x), 4) for x in koch_ratio[:5]],
        "max_slope_dE_dng_ghz_0_to_12": [round(float(x), 4) for x in max_slope_ghz[:13]],
        "conv_w01_by_ncut": [float(conv_evals_ng0[i, 1] - conv_evals_ng0[i, 0]) for i in range(len(cutoffs))],
        "conv_E10_ng05_by_ncut": [float(conv_evals_ng05[i, 10] - conv_evals_ng05[i, 0]) for i in range(len(cutoffs))],
        "step_deltas_20lev_ghz": step_deltas_20lev,
        "evals_rel_e0_ng0_0_to_11": [round(float(x), 4) for x in evals_rel_e0[0, :12]],
        "evals_rel_e0_ng05_0_to_11": [round(float(x), 4) for x in evals_rel_e0[-1, :12]],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
