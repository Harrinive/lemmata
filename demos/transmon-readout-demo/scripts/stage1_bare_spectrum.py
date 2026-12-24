"""Stage 1: Bare transmon spectrum, charge dispersion across levels, and Duffing breakdown.

Computes exact charge-basis transmon energies and matrix elements across n_g in [0, 0.5]
for E_J/h = 14.0 GHz, E_C/h = 0.28 GHz (E_J/E_C = 50), verifies truncation convergence
in n_cut, compares against the matched RWA Kerr/Duffing model and raw quartic expansion,
saves HDF5 outputs first, and plots diagnostic figures.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from transmon_models import (
    DEFAULT_EC_GHZ,
    DEFAULT_EJ_GHZ,
    DEFAULT_G_GHZ,
    build_kerr_duffing,
    build_quartic_duffing_in_fock,
    compute_g_charge,
    floquet_propagator_batch,
    floquet_propagator_reference_expm,
    solve_transmon,
)

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def run_stage1() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    n_levels = 16
    n_cut_prod = 50
    ng_grid = np.linspace(0.0, 0.5, 101)

    print("[1/5] Checking charge-basis truncation convergence (n_cut = 20, 30, 40, 50, 65)")
    n_cut_ladder = [20, 30, 40, 50, 65]
    conv_e01: list[float] = []
    conv_e10_ng025: list[float] = []
    conv_disp_k6: list[float] = []
    for nc in n_cut_ladder:
        s0 = solve_transmon(ej, ec, ng=0.0, n_cut=nc, n_levels=n_levels)
        s25 = solve_transmon(ej, ec, ng=0.25, n_cut=nc, n_levels=n_levels)
        s50 = solve_transmon(ej, ec, ng=0.5, n_cut=nc, n_levels=n_levels)
        conv_e01.append(float(s0.evals_ghz[1]))
        conv_e10_ng025.append(float(s25.evals_ghz[10]))
        conv_disp_k6.append(float(abs(s50.evals_ghz[6] - s0.evals_ghz[6])))

    max_rel_diff_40_50 = max(
        abs(conv_e01[3] - conv_e01[2]) / abs(conv_e01[3]),
        abs(conv_e10_ng025[3] - conv_e10_ng025[2]) / abs(conv_e10_ng025[3]),
        abs(conv_disp_k6[3] - conv_disp_k6[2]) / max(abs(conv_disp_k6[3]), 1e-12),
    )

    print("[2/5] Sweeping exact cosine-transmon spectrum across n_g in [0, 0.5]")
    evals_ng = np.zeros((len(ng_grid), n_levels), dtype=np.float64)
    evals_raw_ng = np.zeros((len(ng_grid), n_levels), dtype=np.float64)
    n_mat_ng0 = None
    n_mat_ng025 = None
    for i, ng in enumerate(ng_grid):
        spec = solve_transmon(ej, ec, ng=float(ng), n_cut=n_cut_prod, n_levels=n_levels)
        evals_ng[i] = spec.evals_ghz
        evals_raw_ng[i] = spec.evals_raw_ghz
        if i == 0:
            n_mat_ng0 = spec.n_op.copy()
        if abs(ng - 0.25) < 1e-9:
            n_mat_ng025 = spec.n_op.copy()

    assert n_mat_ng0 is not None and n_mat_ng025 is not None
    w01_ng0 = float(evals_ng[0, 1])
    w12_ng0 = float(evals_ng[0, 2] - evals_ng[0, 1])
    alpha_ng0 = float(w12_ng0 - w01_ng0)
    g_ch_ghz, n01 = compute_g_charge(g_ghz, ej, ec, n_cut=n_cut_prod)

    # Peak-to-peak charge dispersion of E_k - E_0 across n_g in [0, 0.5]
    # Note: because E_k(n_g) is monotonic between n_g=0 and n_g=0.5 (Mathieu characteristic values),
    # max - min equals |E_k(0.5) - E_k(0)|; compute exact max - min across grid to be safe.
    disp_ek_ghz = np.max(evals_ng, axis=0) - np.min(evals_ng, axis=0)
    # Transition dispersion delta(w_{k-1, k})
    trans_ng = np.diff(evals_ng, axis=1)  # (N_ng, n_levels - 1)
    disp_trans_ghz = np.max(trans_ng, axis=0) - np.min(trans_ng, axis=0)
    # Steepest slope |dE_k / dn_g| across n_g (in GHz per unit charge)
    de_dng = np.gradient(evals_ng, ng_grid, axis=0)
    max_slope_ghz_per_ng = np.max(np.abs(de_dng), axis=0)

    # Cosine potential barrier top is at E_raw = +E_J (potential -E_J cos(phi) spans [-E_J, +E_J], depth 2 E_J = 28.0 GHz).
    barrier_rel_e0_ghz = float(ej - evals_raw_ng[0, 0])
    levels_inside_well = int(np.sum(evals_raw_ng[0] < ej))

    print("[3/5] Computing matched RWA Kerr/Duffing and raw quartic-expansion benchmarks")
    kerr = build_kerr_duffing(w01_ng0, alpha_ng0, n01, n_levels=n_levels)
    evals_kerr = kerr.evals_ghz
    duffing_err_ghz = evals_kerr - evals_ng[0]

    # Also spot-check Koch et al. (2007) asymptotic charge dispersion formula for low levels:
    # eps_m ~= (-1)^m E_C (2^{4m+5}/m!) * sqrt(2/pi) * (E_J/(2 E_C))^{m/2 + 3/4} * exp(-sqrt(8 E_J/E_C))
    koch_asymp_ghz = np.zeros(5, dtype=np.float64)
    ratio = ej / ec
    for m in range(5):
        pref = (2.0 ** (4 * m + 5)) / math.factorial(m)
        koch_asymp_ghz[m] = (
            ec * pref * math.sqrt(2.0 / math.pi) * ((ratio / 2.0) ** (0.5 * m + 0.75)) * math.exp(-math.sqrt(8.0 * ratio))
        )

    # Raw quartic expansion instability check (illustrates why bare -E_J phi^4/24 diverges with n_fock)
    q_evals_15, _ = build_quartic_duffing_in_fock(ej, ec, n_fock=15)
    q_evals_30, _ = build_quartic_duffing_in_fock(ej, ec, n_fock=30)

    print("[4/5] Verifying Strang-split Floquet propagator against scipy.linalg.expm and unitarity")
    spec_test = solve_transmon(ej, ec, ng=0.25, n_cut=n_cut_prod, n_levels=24)
    eps_test = 2.0 * g_ch_ghz * math.sqrt(30.0)
    q_ref, u_ref = floquet_propagator_reference_expm(
        spec_test.evals_ghz, spec_test.n_op, omega_r_ghz=7.0, eps_d_ghz=eps_test, n_steps=512
    )
    floquet_step_ladder = [32, 64, 128, 256]
    floquet_err_ghz: list[float] = []
    floquet_unitarity_err: list[float] = []
    for nst in floquet_step_ladder:
        q_st, _, u_st = floquet_propagator_batch(
            spec_test.evals_ghz,
            spec_test.n_eigvals,
            spec_test.n_eigvecs,
            omega_r_ghz=7.0,
            eps_d_ghz=np.array([eps_test]),
            n_steps=nst,
        )
        # Compare wrapped quasienergies modulo omega_r
        err = float(np.max(np.abs(((q_st[0] - q_ref + 3.5) % 7.0) - 3.5)))
        u_err = float(np.max(np.abs(u_st[0].conj().T @ u_st[0] - np.eye(24))))
        floquet_err_ghz.append(err)
        floquet_unitarity_err.append(u_err)

    print("[5/5] Writing HDF5 dataset and generating figures")
    h5_path = RUNS_DIR / "stage1_bare_spectrum.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["ej_over_ec"] = ej / ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["g_ch_ghz"] = g_ch_ghz
        fh.attrs["n01_ng0"] = n01
        fh.attrs["w01_ng0_ghz"] = w01_ng0
        fh.attrs["w12_ng0_ghz"] = w12_ng0
        fh.attrs["alpha_ng0_ghz"] = alpha_ng0
        fh.attrs["barrier_rel_e0_ghz"] = barrier_rel_e0_ghz
        fh.attrs["levels_inside_well"] = levels_inside_well
        fh.attrs["n_cut_prod"] = n_cut_prod

        fh.create_dataset("ng_grid", data=ng_grid)
        fh["ng_grid"].attrs["label"] = "Offset charge n_g (2e)"
        fh.create_dataset("level_idx", data=np.arange(n_levels, dtype=np.int64))
        fh["level_idx"].attrs["label"] = "Transmon level k"

        fh.create_dataset("evals_ng_ghz", data=evals_ng)
        fh["evals_ng_ghz"].attrs["units"] = "GHz"
        fh.create_dataset("evals_raw_ng_ghz", data=evals_raw_ng)
        fh.create_dataset("evals_kerr_ghz", data=evals_kerr)
        fh.create_dataset("duffing_err_ghz", data=duffing_err_ghz)
        fh.create_dataset("disp_ek_ghz", data=disp_ek_ghz)
        fh.create_dataset("disp_ek_mhz", data=disp_ek_ghz * 1e3)
        fh.create_dataset("disp_trans_ghz", data=disp_trans_ghz)
        fh.create_dataset("max_slope_ghz_per_ng", data=max_slope_ghz_per_ng)
        fh.create_dataset("koch_asymp_ghz", data=koch_asymp_ghz)
        fh.create_dataset("n_mat_ng0", data=n_mat_ng0)
        fh.create_dataset("n_mat_ng025", data=n_mat_ng025)
        fh.create_dataset("n_cut_ladder", data=np.asarray(n_cut_ladder, dtype=np.int64))
        fh.create_dataset("conv_e01_ghz", data=np.asarray(conv_e01))
        fh.create_dataset("conv_e10_ng025_ghz", data=np.asarray(conv_e10_ng025))
        fh.create_dataset("floquet_step_ladder", data=np.asarray(floquet_step_ladder, dtype=np.int64))
        fh.create_dataset("floquet_err_ghz", data=np.asarray(floquet_err_ghz))

    # Plot Figure 1A: Exact cosine spectrum vs n_g and Kerr/Duffing divergence + cosine barrier
    fig1_path = RUNS_DIR / "fig1a_bare_spectrum_vs_duffing.png"
    fig, ax = plt.subplots(figsize=(7.6, 5.0), dpi=180)
    k_show = 11
    for k in range(k_show):
        color = "#1f77b4" if k < levels_inside_well else "#d62728"
        lw = 2.0 if k in (0, 1) else 1.4
        lbl = None
        if k == 0:
            lbl = "Exact cosine (inside well, $E_k < +E_J$)"
        elif k == levels_inside_well:
            lbl = "Exact cosine (near/above barrier)"
        ax.plot(ng_grid, evals_ng[:, k], color=color, lw=lw, label=lbl)

    # Non-overlapping right-side level annotations at n_g = 0.5
    label_specs = [
        (0, "$|0\\rangle$", "#1f77b4", 0.0),
        (1, "$|1\\rangle$", "#1f77b4", 0.0),
        (2, "$|2\\rangle$", "#1f77b4", 0.0),
        (3, "$|3\\rangle$", "#1f77b4", 0.0),
        (4, "$|4\\rangle$", "#1f77b4", 0.0),
        (5, "$|5\\rangle$", "#1f77b4", 0.0),
        (6, "$|6\\rangle$", "#1f77b4", -0.55),
        (7, "$|7\\rangle$", "#d62728", +0.55),
        (8, "$|8\\rangle, |9\\rangle$", "#d62728", 0.0),
        (10, "$|10\\rangle$", "#d62728", 0.0),
    ]
    for k_idx, txt, col, dy in label_specs:
        ax.text(0.508, float(evals_ng[-1, k_idx]) + dy, txt, va="center", ha="left", fontsize=8.5, color=col)

    # Overlay matched Kerr/Duffing levels as dashed lines
    for k in range(k_show):
        lbl = "Matched Kerr/Duffing ($n_g$-independent)" if k == 2 else None
        ax.hlines(evals_kerr[k], 0.0, 0.5, colors="#444444", linestyles="--", lw=1.0, alpha=0.75, label=lbl)

    ax.axhline(
        barrier_rel_e0_ghz,
        color="#2ca02c",
        ls=":",
        lw=1.8,
        label=f"Cosine barrier top ($E_J - E_0 = {barrier_rel_e0_ghz:.2f}$ GHz)",
    )
    ax.set_xlim(0.0, 0.575)
    ax.set_ylim(-1.2, float(evals_ng[:, k_show - 1].max()) + 6.5)
    ax.set_xlabel("Offset charge $n_g$ (Cooper pairs)")
    ax.set_ylabel("Bare energy $(E_k - E_0)/h$ (GHz)")
    ax.set_title("Bare Transmon Levels vs. Matched Kerr/Duffing ($E_J/E_C = 50$)")
    ax.legend(loc="upper left", ncol=2, fontsize=7.6, framealpha=0.95)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(fig1_path, dpi=180)
    plt.close(fig)

    # Plot Figure 1B: Charge dispersion explosion by level k + Duffing level error
    fig2_path = RUNS_DIR / "fig1b_charge_dispersion_and_duffing_error.png"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=180)
    ks = np.arange(1, 13)
    disp_mhz = disp_ek_ghz[ks] * 1e3
    ax1.semilogy(ks, disp_mhz, "o-", color="#d62728", lw=1.8, ms=5.5, label="Exact charge dispersion $\\delta E_k/h$")
    ax1.semilogy(np.arange(1, 5), koch_asymp_ghz[1:5] * 1e3, "s--", color="#1f77b4", lw=1.3, ms=4.5, label="Koch et al. (2007) asymptotic")
    ax1.axvline(levels_inside_well - 0.5, color="#2ca02c", ls=":", lw=1.6, label="Cosine barrier top")
    ax1.axhline(1.0, color="#666666", ls="--", lw=0.9, alpha=0.7)
    ax1.text(1.2, 1.35, "1 MHz", fontsize=8, color="#555555")
    ax1.set_xlabel("Transmon level $k$")
    ax1.set_ylabel("Peak-to-peak charge dispersion $\\delta E_k/h$ (MHz)")
    ax1.set_title("Exponential Blow-Up of High-Level Charge Dispersion")
    ax1.set_xticks(ks)
    ax1.grid(True, which="both", alpha=0.25)
    ax1.legend(loc="lower right", fontsize=8.0, framealpha=0.92)

    err_abs = np.abs(duffing_err_ghz[ks])
    ax2.plot(ks, duffing_err_ghz[ks], "o-", color="#333333", lw=1.8, ms=5.5, label="$E_k^{\\mathrm{Kerr}} - E_k^{\\mathrm{cos}}$ ($n_g=0$)")
    ax2.axvline(levels_inside_well - 0.5, color="#2ca02c", ls=":", lw=1.6, label="Cosine barrier top")
    ax2.axhline(0.0, color="#888888", lw=0.9)
    ax2.set_xlabel("Transmon level $k$")
    ax2.set_ylabel("Kerr/Duffing energy error (GHz)")
    ax2.set_title("Failure of Matched Kerr/Duffing Above $k \\approx 4$")
    ax2.set_xticks(ks)
    ax2.grid(True, alpha=0.25)
    ax2.legend(loc="lower left", fontsize=8.0, framealpha=0.92)

    fig.tight_layout()
    fig.savefig(fig2_path, dpi=180)
    plt.close(fig)

    summary = {
        "w01_ng0_ghz": w01_ng0,
        "w12_ng0_ghz": w12_ng0,
        "alpha_ng0_ghz": alpha_ng0,
        "n01_ng0": n01,
        "g_ch_ghz": g_ch_ghz,
        "barrier_rel_e0_ghz": barrier_rel_e0_ghz,
        "levels_inside_well": levels_inside_well,
        "disp_e01_khz": float(disp_ek_ghz[1] * 1e6),
        "disp_e12_khz": float(disp_trans_ghz[1] * 1e6),
        "disp_k4_mhz": float(disp_ek_ghz[4] * 1e3),
        "disp_k5_mhz": float(disp_ek_ghz[5] * 1e3),
        "disp_k6_mhz": float(disp_ek_ghz[6] * 1e3),
        "disp_k7_ghz": float(disp_ek_ghz[7]),
        "disp_k8_ghz": float(disp_ek_ghz[8]),
        "duffing_err_k3_mhz": float(duffing_err_ghz[3] * 1e3),
        "duffing_err_k5_mhz": float(duffing_err_ghz[5] * 1e3),
        "duffing_err_k6_ghz": float(duffing_err_ghz[6]),
        "duffing_err_k8_ghz": float(duffing_err_ghz[8]),
        "max_slope_k6_ghz_per_ng": float(max_slope_ghz_per_ng[6]),
        "max_slope_k8_ghz_per_ng": float(max_slope_ghz_per_ng[8]),
        "n_mat_ng0_02_parity": float(abs(n_mat_ng0[0, 2])),
        "n_mat_ng025_02_broken_parity": float(abs(n_mat_ng025[0, 2])),
        "n_mat_ng025_15_broken_parity": float(abs(n_mat_ng025[1, 5])),
        "n_mat_ng0_03_beyond_kerr": float(abs(n_mat_ng0[0, 3])),
        "quartic_raw_ground_n15_ghz": float(q_evals_15[0]),
        "quartic_raw_ground_n30_ghz": float(q_evals_30[0]),
        "n_cut_conv_rel_40_50": float(max_rel_diff_40_50),
        "conv_e01_ladder": conv_e01,
        "conv_e10_ng025_ladder": conv_e10_ng025,
        "floquet_step_ladder": floquet_step_ladder,
        "floquet_expm_err_ghz": floquet_err_ghz,
        "floquet_unitarity_err": floquet_unitarity_err,
        "evals_ng0_first12_ghz": [float(x) for x in evals_ng[0, :12]],
        "evals_ng05_first12_ghz": [float(x) for x in evals_ng[-1, :12]],
        "evals_kerr_first12_ghz": [float(x) for x in evals_kerr[:12]],
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_stage1()
