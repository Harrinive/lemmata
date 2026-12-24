"""Stage 2A: Semiclassical Floquet analysis of high-power readout (Cosine vs. Kerr/Duffing vs. Dispersive).

Sweeps photon number n_bar in [0, 100] at representative dispersive resonator frequencies
(7.00, 7.50, 6.20, 4.20 GHz) for the E_J/E_C = 50 transmon (g/2pi = 0.10 GHz),
compares exact cosine-transmon Floquet branches against matched Kerr/Duffing and
textbook dispersive predictions, catalogs exact avoided-crossing locations and gap widths,
reports full computational-state infidelities (1 - P_0^(0), 1 - P_1^(1), P_2, P_>=3),
and verifies truncation convergence in both N_t and N_steps.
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
from mpl_toolkits.axes_grid1.inset_locator import inset_axes

from transmon_models import (
    DEFAULT_EC_GHZ,
    DEFAULT_EJ_GHZ,
    DEFAULT_G_GHZ,
    build_kerr_duffing,
    compute_g_charge,
    dispersive_textbook_quantities,
    find_avoided_crossings,
    floquet_period_averaged_populations,
    floquet_propagator_batch,
    solve_transmon,
    track_floquet_branches,
    wrap_quasienergy_diff,
)

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == True)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def _analyze_drive_sweep(
    evals_ghz: np.ndarray,
    n_eigvals: np.ndarray,
    n_eigvecs: np.ndarray,
    omega_r_ghz: float,
    g_ch_ghz: float,
    n_bar_grid: np.ndarray,
    n_steps: int = 128,
) -> dict[str, object]:
    """Run Floquet sweep, branch tracking, period-averaged populations, and crossing catalog."""
    eps_d = 2.0 * g_ch_ghz * np.sqrt(n_bar_grid)
    quasi, modes0, _ = floquet_propagator_batch(
        evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, eps_d, n_steps=n_steps
    )
    p_avg = floquet_period_averaged_populations(
        evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, eps_d, modes0, n_steps=n_steps, sample_stride=2
    )
    tracked = track_floquet_branches(quasi, modes0, omega_r_ghz, evals_ghz)

    nb, nt = quasi.shape
    rows = np.arange(nb)
    k_arr = np.arange(nt, dtype=np.float64)

    # Tracked-branch observables (adiabatic/step-overlap tracked)
    b_idx = tracked["branch_idx"]
    p_br0 = p_avg[rows, b_idx[:, 0], :]  # (B, nt)
    p_br1 = p_avg[rows, b_idx[:, 1], :]  # (B, nt)

    # Also compute "best computational-character mode" observables at each n_bar
    # (gives smooth upper envelope of bare-state fidelity and sharp resonance dips)
    best0_m = np.argmax(p_avg[:, :, 0], axis=1)
    best1_m = np.argmax(p_avg[:, :, 1], axis=1)
    p_comp0 = p_avg[rows, best0_m, :]
    p_comp1 = p_avg[rows, best1_m, :]

    # Exact crossing catalogs for |0> and |1>
    cross0 = find_avoided_crossings(
        evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, g_ch_ghz,
        n_bar_grid, quasi, modes0, p_avg, tracked, target_branch=0, n_steps=n_steps,
        min_gap_report_mhz=0.01,
    )
    cross1 = find_avoided_crossings(
        evals_ghz, n_eigvals, n_eigvecs, omega_r_ghz, g_ch_ghz,
        n_bar_grid, quasi, modes0, p_avg, tracked, target_branch=1, n_steps=n_steps,
        min_gap_report_mhz=0.01,
    )

    # Unwrapped AC-Stark shift on computational-character mode (avoids jump when adiabatic branch swaps)
    q_comp0 = quasi[rows, best0_m]
    q_comp1 = quasi[rows, best1_m]
    # Unwrap q_comp0 and q_comp1 starting from E_0 and E_1
    u0 = np.empty(nb, dtype=np.float64)
    u1 = np.empty(nb, dtype=np.float64)
    u0[0] = evals_ghz[0] + wrap_quasienergy_diff(q_comp0[0] - evals_ghz[0], omega_r_ghz)
    u1[0] = evals_ghz[1] + wrap_quasienergy_diff(q_comp1[0] - evals_ghz[1], omega_r_ghz)
    for b in range(1, nb):
        u0[b] = u0[b - 1] + wrap_quasienergy_diff(q_comp0[b] - q_comp0[b - 1], omega_r_ghz)
        u1[b] = u1[b - 1] + wrap_quasienergy_diff(q_comp1[b] - q_comp1[b - 1], omega_r_ghz)

    ac_stark_ghz = (u1 - u0) - (evals_ghz[1] - evals_ghz[0])
    chi1_floquet_ghz = np.gradient(u1 - u0, n_bar_grid)

    def _first_crossing(crossings: list[dict[str, float | int]], min_gap_mhz: float) -> float:
        hits = [float(c["n_c"]) for c in crossings if float(c["gap_mhz"]) >= min_gap_mhz]
        return min(hits) if hits else float(n_bar_grid[-1])

    return {
        "quasi_ghz": quasi,
        "branch_idx": b_idx,
        "branch_quasi_ghz": tracked["branch_quasi"],
        "p_br0": p_br0,
        "p_br1": p_br1,
        "p_comp0": p_comp0,
        "p_comp1": p_comp1,
        "infid0_br": 1.0 - p_br0[:, 0],
        "infid1_br": 1.0 - p_br1[:, 1],
        "infid0_comp": 1.0 - p_comp0[:, 0],
        "infid1_comp": 1.0 - p_comp1[:, 1],
        "p2_br0": p_br0[:, 2],
        "p2_br1": p_br1[:, 2],
        "p1_br0": p_br0[:, 1],
        "p0_br1": p_br1[:, 0],
        "pge3_br0": np.sum(p_br0[:, 3:], axis=1),
        "pge3_br1": np.sum(p_br1[:, 3:], axis=1),
        "pge3_comp0": np.sum(p_comp0[:, 3:], axis=1),
        "pge3_comp1": np.sum(p_comp1[:, 3:], axis=1),
        "nt_br0": p_br0 @ k_arr,
        "nt_br1": p_br1 @ k_arr,
        "nt_comp0": p_comp0 @ k_arr,
        "nt_comp1": p_comp1 @ k_arr,
        "ac_stark_ghz": ac_stark_ghz,
        "chi1_floquet_ghz": chi1_floquet_ghz,
        "crossings_0": cross0,
        "crossings_1": cross1,
        "n_first_1mhz_0": _first_crossing(cross0, 1.0),
        "n_first_1mhz_1": _first_crossing(cross1, 1.0),
        "n_first_0p1mhz_0": _first_crossing(cross0, 0.1),
        "n_first_0p1mhz_1": _first_crossing(cross1, 0.1),
    }


def run_stage2a() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    n_cut = 50
    nt_prod = 26
    n_steps_prod = 128

    g_ch_ghz, n01 = compute_g_charge(g_ghz, ej, ec, n_cut=n_cut)
    spec0 = solve_transmon(ej, ec, ng=0.0, n_cut=n_cut, n_levels=nt_prod)
    w01_ghz = float(spec0.evals_ghz[1])
    alpha_ghz = float((spec0.evals_ghz[2] - spec0.evals_ghz[1]) - w01_ghz)

    n_bar_grid = np.linspace(0.0, 100.0, 401)  # delta n_bar = 0.25 photons
    benchmarks_ghz = [7.00, 7.50, 6.20, 4.20]
    ng_samples = [0.0, 0.25, 0.5]

    print("[1/5] Running truncation convergence ladder (N_t in {16, 20, 24, 26, 32} and N_steps in {64, 128, 256}) at wr=7.00 GHz, ng=0.50")
    nt_ladder = [16, 20, 24, 26, 32]
    conv_nc_1mhz: list[float] = []
    conv_gap_1mhz: list[float] = []
    conv_infid1_n20: list[float] = []
    conv_stark_n20: list[float] = []
    n_grid_conv = np.linspace(0.0, 60.0, 241)
    idx_n20 = int(np.argmin(np.abs(n_grid_conv - 20.0)))

    for nt_c in nt_ladder:
        sp = solve_transmon(ej, ec, ng=0.50, n_cut=n_cut, n_levels=nt_c)
        res = _analyze_drive_sweep(sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, 7.00, g_ch_ghz, n_grid_conv, n_steps=128)
        hits1 = [c for c in res["crossings_1"] if float(c["gap_mhz"]) >= 1.0]  # type: ignore[index]
        hits0 = [c for c in res["crossings_0"] if float(c["gap_mhz"]) >= 1.0]  # type: ignore[index]
        all_hits = sorted(hits0 + hits1, key=lambda c: float(c["n_c"]))
        first_c = all_hits[0] if all_hits else {"n_c": 60.0, "gap_mhz": 0.0}
        conv_nc_1mhz.append(float(first_c["n_c"]))
        conv_gap_1mhz.append(float(first_c["gap_mhz"]))
        conv_infid1_n20.append(float(res["infid1_comp"][idx_n20]))  # type: ignore[index]
        conv_stark_n20.append(float(res["ac_stark_ghz"][idx_n20]))  # type: ignore[index]

    # Time-step ladder at N_t = 26, ng = 0.50
    nsteps_ladder = [64, 128, 256]
    conv_nc_steps: list[float] = []
    conv_gap_steps: list[float] = []
    sp26_ng50 = solve_transmon(ej, ec, ng=0.50, n_cut=n_cut, n_levels=nt_prod)
    sp26 = solve_transmon(ej, ec, ng=0.25, n_cut=n_cut, n_levels=nt_prod)
    for nst in nsteps_ladder:
        res = _analyze_drive_sweep(sp26_ng50.evals_ghz, sp26_ng50.n_eigvals, sp26_ng50.n_eigvecs, 7.00, g_ch_ghz, n_grid_conv, n_steps=nst)
        hits = sorted(
            [c for c in (res["crossings_0"] + res["crossings_1"]) if float(c["gap_mhz"]) >= 1.0],  # type: ignore[operator]
            key=lambda c: float(c["n_c"]),
        )
        conv_nc_steps.append(float(hits[0]["n_c"]) if hits else 60.0)
        conv_gap_steps.append(float(hits[0]["gap_mhz"]) if hits else 0.0)

    print("[2/5] Running exact cosine-transmon Floquet sweeps across benchmark frequencies and n_g")
    specs_by_ng = {ng: solve_transmon(ej, ec, ng=ng, n_cut=n_cut, n_levels=nt_prod) for ng in ng_samples}
    kerr = build_kerr_duffing(w01_ghz, alpha_ghz, n01, n_levels=nt_prod)

    results_cos: dict[tuple[float, float], dict[str, object]] = {}
    results_kerr: dict[float, dict[str, object]] = {}
    textbook_by_wr: dict[float, dict[str, float]] = {}

    total_runs = len(benchmarks_ghz) * (len(ng_samples) + 1)
    done_runs = 0
    for wr in benchmarks_ghz:
        textbook_by_wr[wr] = dispersive_textbook_quantities(w01_ghz, alpha_ghz, wr, g_ghz=g_ghz)
        for ng in ng_samples:
            sp = specs_by_ng[ng]
            results_cos[(wr, ng)] = _analyze_drive_sweep(
                sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr, g_ch_ghz, n_bar_grid, n_steps=n_steps_prod
            )
            done_runs += 1
            print(f"  ({done_runs}/{total_runs}) Cosine wr={wr:.2f} GHz, ng={ng:.2f} done")

        results_kerr[wr] = _analyze_drive_sweep(
            kerr.evals_ghz, kerr.n_eigvals, kerr.n_eigvecs, wr, g_ch_ghz, n_bar_grid, n_steps=n_steps_prod
        )
        done_runs += 1
        print(f"  ({done_runs}/{total_runs}) Kerr/Duffing wr={wr:.2f} GHz done")

    print("[3/5] Computing fine zoomed quasienergy spectrum around the primary wr=7.00 GHz, ng=0.25 crossing")
    primary_res = results_cos[(7.00, 0.25)]
    primary_hits = sorted(
        [
            {"branch": 0, **c} for c in primary_res["crossings_0"] if float(c["gap_mhz"]) >= 1.0  # type: ignore[union-attr]
        ]
        + [
            {"branch": 1, **c} for c in primary_res["crossings_1"] if float(c["gap_mhz"]) >= 1.0  # type: ignore[union-attr]
        ],
        key=lambda c: float(c["n_c"]),
    )
    zoom_center = float(primary_hits[0]["n_c"]) if primary_hits else 20.0
    zoom_half = 2.0
    n_zoom = np.linspace(max(0.0, zoom_center - zoom_half), zoom_center + zoom_half, 161)
    eps_zoom = 2.0 * g_ch_ghz * np.sqrt(n_zoom)
    q_zoom, m_zoom, _ = floquet_propagator_batch(
        sp26.evals_ghz, sp26.n_eigvals, sp26.n_eigvecs, 7.00, eps_zoom, n_steps=n_steps_prod
    )
    p_zoom = floquet_period_averaged_populations(
        sp26.evals_ghz, sp26.n_eigvals, sp26.n_eigvecs, 7.00, eps_zoom, m_zoom, n_steps=n_steps_prod, sample_stride=2
    )

    print("[4/5] Writing HDF5 dataset runs/stage2a_floquet_models.h5")
    h5_path = RUNS_DIR / "stage2a_floquet_models.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["g_ch_ghz"] = g_ch_ghz
        fh.attrs["w01_ghz"] = w01_ghz
        fh.attrs["alpha_ghz"] = alpha_ghz
        fh.attrs["nt_prod"] = nt_prod
        fh.attrs["n_steps_prod"] = n_steps_prod

        fh.create_dataset("n_bar_grid", data=n_bar_grid)
        fh["n_bar_grid"].attrs["label"] = "Readout photon number n_bar"
        fh.create_dataset("benchmarks_ghz", data=np.asarray(benchmarks_ghz))
        fh.create_dataset("ng_samples", data=np.asarray(ng_samples))

        # Convergence group
        cg = fh.create_group("convergence")
        cg.create_dataset("nt_ladder", data=np.asarray(nt_ladder, dtype=np.int64))
        cg.create_dataset("conv_nc_1mhz", data=np.asarray(conv_nc_1mhz))
        cg.create_dataset("conv_gap_1mhz", data=np.asarray(conv_gap_1mhz))
        cg.create_dataset("conv_infid1_n20", data=np.asarray(conv_infid1_n20))
        cg.create_dataset("conv_stark_n20", data=np.asarray(conv_stark_n20))
        cg.create_dataset("nsteps_ladder", data=np.asarray(nsteps_ladder, dtype=np.int64))
        cg.create_dataset("conv_nc_steps", data=np.asarray(conv_nc_steps))
        cg.create_dataset("conv_gap_steps", data=np.asarray(conv_gap_steps))

        # Store per-benchmark datasets
        for wr in benchmarks_ghz:
            wr_tag = f"wr_{wr:.2f}".replace(".", "p")
            wg = fh.create_group(wr_tag)
            for k_tb, v_tb in textbook_by_wr[wr].items():
                wg.attrs[k_tb] = v_tb

            for ng in ng_samples:
                ng_tag = f"cos_ng_{ng:.2f}".replace(".", "p")
                gg = wg.create_group(ng_tag)
                res = results_cos[(wr, ng)]
                for key in (
                    "quasi_ghz",
                    "branch_quasi_ghz",
                    "infid0_br",
                    "infid1_br",
                    "infid0_comp",
                    "infid1_comp",
                    "p2_br0",
                    "p2_br1",
                    "p1_br0",
                    "p0_br1",
                    "pge3_br0",
                    "pge3_br1",
                    "pge3_comp0",
                    "pge3_comp1",
                    "nt_br0",
                    "nt_br1",
                    "nt_comp0",
                    "nt_comp1",
                    "ac_stark_ghz",
                    "chi1_floquet_ghz",
                ):
                    gg.create_dataset(key, data=res[key])
                gg.attrs["n_first_1mhz_0"] = float(res["n_first_1mhz_0"])
                gg.attrs["n_first_1mhz_1"] = float(res["n_first_1mhz_1"])
                gg.attrs["crossings_0_json"] = json.dumps(res["crossings_0"])
                gg.attrs["crossings_1_json"] = json.dumps(res["crossings_1"])

            kg = wg.create_group("kerr")
            res_k = results_kerr[wr]
            for key in (
                "quasi_ghz",
                "infid0_br",
                "infid1_br",
                "infid0_comp",
                "infid1_comp",
                "p2_br0",
                "p2_br1",
                "pge3_br0",
                "pge3_br1",
                "nt_br0",
                "nt_br1",
                "nt_comp0",
                "nt_comp1",
                "ac_stark_ghz",
                "chi1_floquet_ghz",
            ):
                kg.create_dataset(key, data=res_k[key])
            kg.attrs["n_first_1mhz_0"] = float(res_k["n_first_1mhz_0"])
            kg.attrs["n_first_1mhz_1"] = float(res_k["n_first_1mhz_1"])
            kg.attrs["crossings_0_json"] = json.dumps(res_k["crossings_0"])
            kg.attrs["crossings_1_json"] = json.dumps(res_k["crossings_1"])

        zg = fh.create_group("zoom_wr7p00_ng0p25")
        zg.create_dataset("n_zoom", data=n_zoom)
        zg.create_dataset("quasi_ghz", data=q_zoom)
        zg.create_dataset("p_avg", data=p_zoom)

    print("[5/5] Generating Stage 2A figures")
    # Figure 2A: Cosine vs Kerr/Duffing vs Textbook n_crit at wr = 7.00 GHz (average excitation N_t and AC-Stark shift)
    fig2a_path = RUNS_DIR / "fig2a_cosine_vs_duffing_wr7p0.png"
    tb7 = textbook_by_wr[7.00]
    n_crit_7 = tb7["n_crit"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.5), dpi=180)

    r_cos0 = results_cos[(7.00, 0.0)]
    r_cos25 = results_cos[(7.00, 0.25)]
    r_cos50 = results_cos[(7.00, 0.5)]
    r_kerr7 = results_kerr[7.00]

    ax1.plot(n_bar_grid, r_cos50["nt_br1"], color="#d62728", lw=2.0, label="Cosine $|1\\rangle$ ($n_g=0.50$, jumps at $\\bar{n}=37.5$)")
    ax1.plot(n_bar_grid, r_cos25["nt_br0"], color="#1f77b4", lw=2.0, label="Cosine $|0\\rangle$ ($n_g=0.25$, jumps at $\\bar{n}=65.8$)")
    ax1.plot(n_bar_grid, r_cos0["nt_br1"], color="#ff7f0e", lw=1.4, ls="-.", label="Cosine $|1\\rangle$ ($n_g=0$)")
    ax1.plot(n_bar_grid, r_kerr7["nt_br0"], color="#444444", lw=1.4, ls="--", label="Kerr/Duffing $|0\\rangle$ (misses ionization)")
    ax1.plot(n_bar_grid, r_kerr7["nt_br1"], color="#888888", lw=1.4, ls=":", label="Kerr/Duffing $|1\\rangle$ (misses ionization)")
    ax1.axvline(n_crit_7, color="#2ca02c", ls="--", lw=1.6, label=f"$n_{{\\mathrm{{crit}}}} = \\Delta^2/(4g^2) = {n_crit_7:.1f}$")
    ax1.set_xlim(0.0, 100.0)
    ax1.set_ylim(-0.2, 10.5)
    ax1.set_xlabel("Readout photon number $\\bar{n}$ (scan cap $\\bar{n}=100$)")
    ax1.set_ylabel("Tracked branch average excitation $\\langle \\hat{N}_t \\rangle$")
    ax1.set_title("Branch Ionization Below $n_{\\mathrm{crit}}$ ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax1.legend(loc="upper left", fontsize=7.3, framealpha=0.93)
    ax1.grid(True, alpha=0.25)

    # Panel 2: Full bare-state infidelity 1 - P_j^(j) and components (P_2, P_>=3) for |1> at wr=7.00, ng=0.25
    ax2.semilogy(n_bar_grid[1:], np.maximum(r_cos25["infid1_comp"][1:], 1e-6), color="#d62728", lw=2.0, label="Cosine $|1\\rangle$: $1 - \\bar{P}_1^{(1)}$ (total)")
    ax2.semilogy(n_bar_grid[1:], np.maximum(r_cos25["p2_br1"][1:], 1e-6), color="#9467bd", lw=1.5, ls="--", label="Cosine $|1\\rangle$: $\\bar{P}_2$ (intermediate)")
    ax2.semilogy(n_bar_grid[1:], np.maximum(r_cos25["pge3_comp1"][1:], 1e-6), color="#ff7f0e", lw=1.5, ls="-.", label="Cosine $|1\\rangle$: $\\bar{P}_{\\geq 3}$ (high-level)")
    ax2.semilogy(n_bar_grid[1:], np.maximum(r_cos25["infid0_comp"][1:], 1e-6), color="#1f77b4", lw=1.6, label="Cosine $|0\\rangle$: $1 - \\bar{P}_0^{(0)}$ (total)")
    ax2.semilogy(n_bar_grid[1:], np.maximum(r_kerr7["infid1_comp"][1:], 1e-6), color="#555555", lw=1.3, ls=":", label="Kerr/Duffing $|1\\rangle$: $1 - \\bar{P}_1^{(1)}$")
    ax2.axvline(n_crit_7, color="#2ca02c", ls="--", lw=1.5)
    ax2.axhline(0.05, color="#888888", ls=":", lw=1.0)
    ax2.text(2.0, 0.06, "5% bare-state mixing", fontsize=7.5, color="#555555")
    ax2.set_xlim(0.0, 100.0)
    ax2.set_ylim(1e-5, 1.3)
    ax2.set_xlabel("Readout photon number $\\bar{n}$")
    ax2.set_ylabel("Period-averaged bare-state infidelity / population")
    ax2.set_title("Full State Mixing vs. High-Level Leakage ($n_g = 0.25$)")
    ax2.legend(loc="lower right", fontsize=7.4, framealpha=0.92)
    ax2.grid(True, which="both", alpha=0.25)

    fig.tight_layout()
    fig.savefig(fig2a_path, dpi=180)
    plt.close(fig)

    # Figure 2B: Floquet quasienergy spectrum at wr=7.00, ng=0.25 with zoomed inset of first MHz avoided crossing
    fig2b_path = RUNS_DIR / "fig2b_floquet_quasienergies_inset.png"
    fig, ax = plt.subplots(figsize=(8.0, 5.0), dpi=180)
    q_all = r_cos25["quasi_ghz"]
    # Plot background levels lightly
    for m in range(nt_prod):
        ax.scatter(n_bar_grid, q_all[:, m], s=1.2, color="#bbbbbb", alpha=0.55, rasterized=True)
    # Highlight tracked |0> and |1> computational-character modes
    b0_q = q_all[np.arange(len(n_bar_grid)), np.argmax(results_cos[(7.00, 0.25)]["p_comp0"], axis=1) * 0]
    # Better: directly use branch_quasi_ghz for tracked 0 and 1
    bq = r_cos25["branch_quasi_ghz"]
    ax.plot(n_bar_grid, bq[:, 0], ".", ms=2.4, color="#1f77b4", label="Tracked $|0\\rangle$ branch")
    ax.plot(n_bar_grid, bq[:, 1], ".", ms=2.4, color="#d62728", label="Tracked $|1\\rangle$ branch")
    ax.axvline(n_crit_7, color="#2ca02c", ls="--", lw=1.4, label=f"$n_{{\\mathrm{{crit}}}} = {n_crit_7:.1f}$")

    if primary_hits:
        h0 = primary_hits[0]
        nc0 = float(h0["n_c"])
        gap0 = float(h0["gap_mhz"])
        br0 = int(h0["branch"])
        pk0 = int(h0["partner_k"])
        # Find quasienergy at zoom_center for the crossing
        mid_i = len(n_zoom) // 2
        p_mid = p_zoom[mid_i]
        m_main = int(np.argmax(p_mid[:, br0]))
        q_mid = float(q_zoom[mid_i, m_main])
        ax.axvline(nc0, color="#9467bd", ls=":", lw=1.4, label=f"1st $\\geq 1$ MHz crossing ($|{br0}\\rangle\\leftrightarrow|{pk0}\\rangle$, $\\bar{{n}}={nc0:.1f}$)")

        axins = ax.inset_axes([0.11, 0.11, 0.40, 0.37])
        for m in range(nt_prod):
            # Only plot points near q_mid
            mask = np.abs(q_zoom[:, m] - q_mid) < 0.08
            if np.any(mask):
                axins.plot(n_zoom[mask], (q_zoom[mask, m] - q_mid) * 1e3, ".", ms=2.2, color="#333333")
        axins.axvline(nc0, color="#9467bd", ls=":", lw=1.1)
        axins.set_xlim(nc0 - 1.5, nc0 + 1.5)
        axins.set_ylim(-60.0, 60.0)
        axins.set_xlabel("$\\bar{n}$", fontsize=7.5)
        axins.set_ylabel("$\\Delta\\epsilon/h$ (MHz)", fontsize=7.5)
        axins.set_title(f"Gap = {gap0:.1f} MHz ($|{br0}\\rangle\\leftrightarrow|{pk0}\\rangle$)", fontsize=7.8)
        axins.tick_params(labelsize=7.0)
        axins.grid(True, alpha=0.3)

    ax.set_xlim(0.0, 80.0)
    ax.set_ylim(-3.6, 3.6)
    ax.set_xlabel("Readout photon number $\\bar{n}$")
    ax.set_ylabel("Floquet quasienergy $\\epsilon/h$ (mod $\\omega_r/2\\pi$, GHz)")
    ax.set_title("Floquet Quasienergy Spectrum & Avoided Crossing ($\\omega_r/2\\pi = 7.00$ GHz, $n_g = 0.25$)")
    ax.legend(loc="upper right", fontsize=7.8, framealpha=0.93)
    ax.grid(True, alpha=0.2)
    fig.subplots_adjust(left=0.10, right=0.97, bottom=0.12, top=0.91)
    fig.savefig(fig2b_path, dpi=180)
    plt.close(fig)

    # Summarize all benchmarks cleanly
    bench_summary = {}
    for wr in benchmarks_ghz:
        tb = textbook_by_wr[wr]
        entry: dict[str, object] = {
            "delta_ghz": tb["delta_ghz"],
            "n_crit_textbook": tb["n_crit"],
            "chi1_rwa_mhz": tb["chi1_rwa_ghz"] * 1e3,
            "kerr_n_first_1mhz_0": float(results_kerr[wr]["n_first_1mhz_0"]),
            "kerr_n_first_1mhz_1": float(results_kerr[wr]["n_first_1mhz_1"]),
            "kerr_crossings_0_ge1mhz": [c for c in results_kerr[wr]["crossings_0"] if float(c["gap_mhz"]) >= 1.0][:5],  # type: ignore[union-attr]
            "kerr_crossings_1_ge1mhz": [c for c in results_kerr[wr]["crossings_1"] if float(c["gap_mhz"]) >= 1.0][:5],  # type: ignore[union-attr]
            "cosine_by_ng": {},
        }
        for ng in ng_samples:
            rc = results_cos[(wr, ng)]
            idx_20 = int(np.argmin(np.abs(n_bar_grid - 20.0)))
            entry["cosine_by_ng"][f"{ng:.2f}"] = {  # type: ignore[index]
                "n_first_1mhz_0": float(rc["n_first_1mhz_0"]),
                "n_first_1mhz_1": float(rc["n_first_1mhz_1"]),
                "n_first_0p1mhz_0": float(rc["n_first_0p1mhz_0"]),
                "n_first_0p1mhz_1": float(rc["n_first_0p1mhz_1"]),
                "infid0_at_n20": float(rc["infid0_comp"][idx_20]),
                "infid1_at_n20": float(rc["infid1_comp"][idx_20]),
                "p2_br1_at_n20": float(rc["p2_br1"][idx_20]),
                "pge3_comp1_at_n20": float(rc["pge3_comp1"][idx_20]),
                "crossings_0_ge1mhz": [c for c in rc["crossings_0"] if float(c["gap_mhz"]) >= 1.0][:5],  # type: ignore[union-attr]
                "crossings_1_ge1mhz": [c for c in rc["crossings_1"] if float(c["gap_mhz"]) >= 1.0][:5],  # type: ignore[union-attr]
                "crossings_0_needles_0p05_1mhz": [
                    c for c in rc["crossings_0"] if 0.05 <= float(c["gap_mhz"]) < 1.0  # type: ignore[union-attr]
                ][:4],
                "crossings_1_needles_0p05_1mhz": [
                    c for c in rc["crossings_1"] if 0.05 <= float(c["gap_mhz"]) < 1.0  # type: ignore[union-attr]
                ][:4],
            }
        bench_summary[f"{wr:.2f}"] = entry

    out = {
        "convergence": {
            "nt_ladder": nt_ladder,
            "conv_nc_1mhz": conv_nc_1mhz,
            "conv_gap_1mhz": conv_gap_1mhz,
            "conv_infid1_n20": conv_infid1_n20,
            "conv_stark_n20": conv_stark_n20,
            "nsteps_ladder": nsteps_ladder,
            "conv_nc_steps": conv_nc_steps,
            "conv_gap_steps": conv_gap_steps,
        },
        "benchmarks": bench_summary,
    }
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    run_stage2a()
