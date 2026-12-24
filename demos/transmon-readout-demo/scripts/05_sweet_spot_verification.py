"""Stage 5: High-resolution verification of the [7.15, 7.35] GHz sweet-spot operating window
and analytical 3-photon unconfined-band-gap derivation.

Checks:
1. Exact analytical 3-photon & 4-photon unconfined-band frequency ranges for |0> and |1>
2. Ultra-fine n_g resolution (101 points, dng = 0.005) at f_d = 7.15, 7.20, 7.25, 7.30 GHz
3. Ramp-time sensitivity (t_ramp = 20, 40, 80 ns) and Hilbert-space cutoff convergence (N_t = 16, 22, 26, 30)
   at f_d = 7.15 GHz and n_bar = 20, 25 photons (inside the recommended window)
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

import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"

from concurrent.futures import ProcessPoolExecutor
import json
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import h5py
import numpy as np

from floquet_core import build_transmon_bare_model
from importlib import import_module

mod04 = import_module("04_operating_window_map")
ringup_leakage_batched_nbar = mod04.ringup_leakage_batched_nbar


def _eval_ng_batch(args):
    f_d, ng_chunk, n_bar_vals, n_levels, t_ramp = args
    max_l0 = np.zeros(len(n_bar_vals))
    max_l1 = np.zeros(len(n_bar_vals))
    worst_ng0 = np.zeros(len(n_bar_vals))
    worst_ng1 = np.zeros(len(n_bar_vals))
    for ng in ng_chunk:
        mod = build_transmon_bare_model(n_levels=n_levels, n_cut=50, ng=float(ng))
        l0, l1 = ringup_leakage_batched_nbar(mod, f_d, n_bar_vals, t_ramp_ns=t_ramp, t_hold_ns=20.0, steps_per_period=28)
        m0 = l0 > max_l0
        m1 = l1 > max_l1
        max_l0[m0] = l0[m0]
        worst_ng0[m0] = ng
        max_l1[m1] = l1[m1]
        worst_ng1[m1] = ng
    return max_l0, max_l1, worst_ng0, worst_ng1


def sweep_fine_ng(f_d: float, n_bar_vals: np.ndarray, n_ng: int = 101, n_levels: int = 22, t_ramp: float = 40.0):
    ng_grid = np.linspace(0.0, 0.5, n_ng)
    chunks = np.array_split(ng_grid, 6)
    tasks = [(f_d, c, n_bar_vals, n_levels, t_ramp) for c in chunks]
    with ProcessPoolExecutor(max_workers=6) as ex:
        outs = list(ex.map(_eval_ng_batch, tasks))
    max_l0 = np.zeros(len(n_bar_vals))
    max_l1 = np.zeros(len(n_bar_vals))
    worst_ng0 = np.zeros(len(n_bar_vals))
    worst_ng1 = np.zeros(len(n_bar_vals))
    for l0, l1, w0, w1 in outs:
        m0 = l0 > max_l0
        m1 = l1 > max_l1
        max_l0[m0] = l0[m0]
        worst_ng0[m0] = w0[m0]
        max_l1[m1] = l1[m1]
        worst_ng1[m1] = w1[m1]
    return max_l0, max_l1, worst_ng0, worst_ng1


def main() -> None:
    t0 = time.time()
    out_dir = Path("runs/05_sweet_spot_verification")
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Exact analytical 3-photon and 4-photon unconfined band ranges
    ev_ng0 = build_transmon_bare_model(n_levels=14, n_cut=50, ng=0.0).evals_ghz
    ev_ng5 = build_transmon_bare_model(n_levels=14, n_cut=50, ng=0.5).evals_ghz

    bands_3ph_from_1 = {}
    bands_4ph_from_0 = {}
    for k in range(5, 11):
        d1_0 = float(ev_ng0[k] - ev_ng0[1])
        d1_5 = float(ev_ng5[k] - ev_ng5[1])
        bands_3ph_from_1[f"k={k}"] = [min(d1_0, d1_5) / 3.0, max(d1_0, d1_5) / 3.0]
        d0_0 = float(ev_ng0[k] - ev_ng0[0])
        d0_5 = float(ev_ng5[k] - ev_ng5[0])
        bands_4ph_from_0[f"k={k}"] = [min(d0_0, d0_5) / 4.0, max(d0_0, d0_5) / 4.0]

    gap_3ph_6_to_7 = [bands_3ph_from_1["k=6"][1], bands_3ph_from_1["k=7"][0]]

    # 2. Fine n_g = 101 check at f_d = 7.15, 7.20, 7.25, 7.30 GHz (40 ns ramp)
    n_bar_test = np.array([10.0, 15.0, 20.0, 24.0, 28.0, 32.0, 36.0], dtype=np.float64)
    fine_results = {}
    for fd in [7.15, 7.20, 7.25, 7.30]:
        l0, l1, w0, w1 = sweep_fine_ng(fd, n_bar_test, n_ng=101, n_levels=22, t_ramp=40.0)
        lmax = np.maximum(l0, l1)
        fine_results[f"{fd:.2f}_GHz"] = {
            "n_bar": n_bar_test.tolist(),
            "max_leak_all": lmax.tolist(),
            "max_leak_0": l0.tolist(),
            "max_leak_1": l1.tolist(),
            "worst_ng_1": w1.tolist(),
        }

    # 3. Ramp-time sensitivity at f_d = 7.15 GHz and 7.20 GHz (t_ramp = 20, 40, 80 ns, fine 101 ng)
    ramp_sens = {}
    for fd in [7.15, 7.20]:
        ramp_sens[f"{fd:.2f}_GHz"] = {}
        for tr in [20.0, 40.0, 80.0]:
            l0, l1, _, _ = sweep_fine_ng(fd, np.array([15.0, 20.0, 25.0, 30.0]), n_ng=101, n_levels=22, t_ramp=tr)
            ramp_sens[f"{fd:.2f}_GHz"][f"{tr:.0f}ns"] = np.maximum(l0, l1).tolist()

    # 4. Hilbert-space cutoff convergence at f_d = 7.15 GHz, n_bar = 25, worst-case ng
    worst_ng_715 = float(fine_results["7.15_GHz"]["worst_ng_1"][3])  # at n_bar=24
    cutoff_conv_715 = {}
    for nl in [12, 16, 22, 26, 30]:
        mod = build_transmon_bare_model(n_levels=nl, n_cut=50, ng=worst_ng_715)
        l0, l1 = ringup_leakage_batched_nbar(mod, 7.15, np.array([20.0, 24.0]), t_ramp_ns=40.0, t_hold_ns=20.0, steps_per_period=28)
        cutoff_conv_715[str(nl)] = {"leak1_n20": float(l1[0]), "leak1_n24": float(l1[1])}

    with h5py.File(out_dir / "sweet_spot_verification.h5", "w") as f:
        f.attrs["gap_3ph_low_GHz"] = gap_3ph_6_to_7[0]
        f.attrs["gap_3ph_high_GHz"] = gap_3ph_6_to_7[1]
        f.create_dataset("n_bar_test", data=n_bar_test)
        for k_f, v_f in fine_results.items():
            f.create_dataset(f"fine_ng101/{k_f}/max_leak_all", data=np.array(v_f["max_leak_all"]))

    summary = {
        "bands_3ph_from_1_GHz": bands_3ph_from_1,
        "bands_4ph_from_0_GHz": bands_4ph_from_0,
        "analytical_3ph_band_gap_6_to_7_GHz": gap_3ph_6_to_7,
        "fine_ng101_results": fine_results,
        "ramp_sensitivity_n15_20_25_30": ramp_sens,
        "cutoff_conv_715_worst_ng": {"worst_ng": worst_ng_715, "levels": cutoff_conv_715},
        "elapsed_s": time.time() - t0,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
