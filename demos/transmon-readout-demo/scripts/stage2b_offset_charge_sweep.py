"""Stage 2B: High-resolution offset-charge (n_g, n_bar) Floquet sweep at E_J/E_C = 50.

Resolves how high-lying level charge dispersion modulates multiphoton MIST/ionization
thresholds across the full irreducible Brillouin zone n_g in [0, 0.5], verifies
continuous n_g-mesh convergence (N_ng in {26, 51, 101, 201}) against steep rotor slopes
|dE_k/dn_g|, separates MHz-scale physical crossings from sub-100 kHz diabatic needles,
and compares naive n_g = 0 estimates against worst-case n_g in [0, 0.5].
"""

from __future__ import annotations

import json
from pathlib import Path

import h5py
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

from transmon_models import (
    DEFAULT_EC_GHZ,
    DEFAULT_EJ_GHZ,
    DEFAULT_G_GHZ,
    compute_g_charge,
    dispersive_textbook_quantities,
    find_avoided_crossings,
    floquet_period_averaged_populations,
    floquet_propagator_batch,
    solve_transmon,
    track_floquet_branches,
)

# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def _sweep_ng_at_wr(
    wr_ghz: float,
    ng_grid: np.ndarray,
    n_bar_grid: np.ndarray,
    g_ch_ghz: float,
    ej: float = DEFAULT_EJ_GHZ,
    ec: float = DEFAULT_EC_GHZ,
    n_cut: int = 50,
    nt: int = 24,
    n_steps: int = 128,
    label_prefix: str = "",
) -> dict[str, np.ndarray]:
    """Sweep (n_g, n_bar) at fixed resonator frequency wr_ghz."""
    n_ng = len(ng_grid)
    n_nb = len(n_bar_grid)
    eps_d = 2.0 * g_ch_ghz * np.sqrt(n_bar_grid)
    rows = np.arange(n_nb)
    k_arr = np.arange(nt, dtype=np.float64)

    infid0 = np.zeros((n_ng, n_nb), dtype=np.float64)
    infid1 = np.zeros((n_ng, n_nb), dtype=np.float64)
    pge3_0 = np.zeros((n_ng, n_nb), dtype=np.float64)
    pge3_1 = np.zeros((n_ng, n_nb), dtype=np.float64)
    p2_1 = np.zeros((n_ng, n_nb), dtype=np.float64)
    nt_br0 = np.zeros((n_ng, n_nb), dtype=np.float64)
    nt_br1 = np.zeros((n_ng, n_nb), dtype=np.float64)

    n_cap = float(n_bar_grid[-1])
    n_thr_0p1_0 = np.full(n_ng, n_cap, dtype=np.float64)
    n_thr_0p1_1 = np.full(n_ng, n_cap, dtype=np.float64)
    n_thr_1_0 = np.full(n_ng, n_cap, dtype=np.float64)
    n_thr_1_1 = np.full(n_ng, n_cap, dtype=np.float64)
    n_thr_5_0 = np.full(n_ng, n_cap, dtype=np.float64)
    n_thr_5_1 = np.full(n_ng, n_cap, dtype=np.float64)
    gap_at_1_0 = np.zeros(n_ng, dtype=np.float64)
    gap_at_1_1 = np.zeros(n_ng, dtype=np.float64)
    partner_at_1_0 = np.full(n_ng, -1, dtype=np.int64)
    partner_at_1_1 = np.full(n_ng, -1, dtype=np.int64)

    for i, ng in enumerate(ng_grid):
        sp = solve_transmon(ej, ec, ng=float(ng), n_cut=n_cut, n_levels=nt)
        quasi, modes0, _ = floquet_propagator_batch(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, n_steps=n_steps
        )
        p_avg = floquet_period_averaged_populations(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps_d, modes0, n_steps=n_steps, sample_stride=4
        )
        tracked = track_floquet_branches(quasi, modes0, wr_ghz, sp.evals_ghz)
        b_idx = tracked["branch_idx"]

        best0 = np.argmax(p_avg[:, :, 0], axis=1)
        best1 = np.argmax(p_avg[:, :, 1], axis=1)
        p_c0 = p_avg[rows, best0, :]
        p_c1 = p_avg[rows, best1, :]
        p_b0 = p_avg[rows, b_idx[:, 0], :]
        p_b1 = p_avg[rows, b_idx[:, 1], :]

        infid0[i] = 1.0 - p_c0[:, 0]
        infid1[i] = 1.0 - p_c1[:, 1]
        pge3_0[i] = np.sum(p_c0[:, 3:], axis=1)
        pge3_1[i] = np.sum(p_c1[:, 3:], axis=1)
        p2_1[i] = p_c1[:, 2]
        nt_br0[i] = p_b0 @ k_arr
        nt_br1[i] = p_b1 @ k_arr

        c0 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, quasi, modes0, p_avg, tracked, target_branch=0, n_steps=n_steps,
            min_gap_report_mhz=0.05,
        )
        c1 = find_avoided_crossings(
            sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
            n_bar_grid, quasi, modes0, p_avg, tracked, target_branch=1, n_steps=n_steps,
            min_gap_report_mhz=0.05,
        )

        for thresh, arr_0, arr_1 in (
            (0.1, n_thr_0p1_0, n_thr_0p1_1),
            (1.0, n_thr_1_0, n_thr_1_1),
            (5.0, n_thr_5_0, n_thr_5_1),
        ):
            h0 = [c for c in c0 if float(c["gap_mhz"]) >= thresh]
            if h0:
                first0 = min(h0, key=lambda c: float(c["n_c"]))
                arr_0[i] = float(first0["n_c"])
                if thresh == 1.0:
                    gap_at_1_0[i] = float(first0["gap_mhz"])
                    partner_at_1_0[i] = int(first0["partner_k"])
            h1 = [c for c in c1 if float(c["gap_mhz"]) >= thresh]
            if h1:
                first1 = min(h1, key=lambda c: float(c["n_c"]))
                arr_1[i] = float(first1["n_c"])
                if thresh == 1.0:
                    gap_at_1_1[i] = float(first1["gap_mhz"])
                    partner_at_1_1[i] = int(first1["partner_k"])

        if (i + 1) % 25 == 0 or (i + 1) == n_ng:
            print(f"  [{i + 1}/{n_ng}] {label_prefix} wr={wr_ghz:.2f} GHz (ng={ng:.4f})")

    return {
        "ng_grid": ng_grid,
        "n_bar_grid": n_bar_grid,
        "infid0": infid0,
        "infid1": infid1,
        "pge3_0": pge3_0,
        "pge3_1": pge3_1,
        "p2_1": p2_1,
        "nt_br0": nt_br0,
        "nt_br1": nt_br1,
        "n_thr_0p1_0": n_thr_0p1_0,
        "n_thr_0p1_1": n_thr_0p1_1,
        "n_thr_1_0": n_thr_1_0,
        "n_thr_1_1": n_thr_1_1,
        "n_thr_5_0": n_thr_5_0,
        "n_thr_5_1": n_thr_5_1,
        "gap_at_1_0": gap_at_1_0,
        "gap_at_1_1": gap_at_1_1,
        "partner_at_1_0": partner_at_1_0,
        "partner_at_1_1": partner_at_1_1,
    }


def plot_stage2b_from_h5(h5_path: Path) -> None:
    """Generate Stage 2B figures strictly from the saved HDF5 dataset."""
    with h5py.File(h5_path, "r") as fh:
        ej = float(fh.attrs["ej_ghz"])
        ec = float(fh.attrs["ec_ghz"])
        g_ghz = float(fh.attrs["g_ghz"])
        sp0 = solve_transmon(ej, ec, ng=0.0, n_cut=50, n_levels=4)
        w01_ghz = float(sp0.evals_ghz[1])
        alpha_ghz = float((sp0.evals_ghz[2] - sp0.evals_ghz[1]) - w01_ghz)

        def _load(tag: str) -> dict[str, np.ndarray]:
            grp = fh[tag]
            return {k: grp[k][()] for k in grp.keys()}

        res_7p0 = _load("wr_7p00")
        res_7p5 = _load("wr_7p50")
        res_4p2 = _load("wr_4p20")

    ng_201 = res_7p0["ng_grid"]
    nb_80 = res_7p0["n_bar_grid"]

    # Figure 3A: 2D (n_g, n_bar) high-level leakage heatmap at wr=7.00 GHz with explicit colorbar axis
    fig3a_path = RUNS_DIR / "fig3a_ng_nbar_map_wr7p0.png"
    tb7 = dispersive_textbook_quantities(w01_ghz, alpha_ghz, 7.00, g_ghz=g_ghz)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.7), dpi=180, sharey=True)

    z0 = np.clip(res_7p0["pge3_0"].T, 1e-5, 1.0)
    ax1.pcolormesh(
        ng_201, nb_80, z0,
        norm=LogNorm(vmin=1e-4, vmax=0.8),
        cmap="inferno", shading="auto", rasterized=True,
    )
    ax1.plot(ng_201, res_7p0["n_thr_1_0"], color="#00e5ff", lw=1.5, label="1st $\\geq 1$ MHz crossing ($|0\\rangle$)")
    ax1.axhline(tb7["n_crit"], color="#76ff03", ls="--", lw=1.4, label=f"$n_{{\\mathrm{{crit}}}} = {tb7['n_crit']:.1f}$")
    ax1.set_xlim(0.0, 0.5)
    ax1.set_ylim(0.0, 80.0)
    ax1.set_xlabel("Offset charge $n_g$ (Cooper pairs)")
    ax1.set_ylabel("Readout photon number $\\bar{n}$ (scan cap 80)")
    ax1.set_title("$|0\\rangle$ High-Level Leakage $\\bar{P}_{\\geq 3}^{(0)}$ ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax1.legend(loc="lower left", fontsize=7.8, framealpha=0.92)

    z1 = np.clip(res_7p0["pge3_1"].T, 1e-5, 1.0)
    im1 = ax2.pcolormesh(
        ng_201, nb_80, z1,
        norm=LogNorm(vmin=1e-4, vmax=0.8),
        cmap="inferno", shading="auto", rasterized=True,
    )
    ax2.plot(ng_201, res_7p0["n_thr_1_1"], color="#00e5ff", lw=1.5, label="1st $\\geq 1$ MHz crossing ($|1\\rangle$)")
    ax2.axhline(tb7["n_crit"], color="#76ff03", ls="--", lw=1.4, label=f"$n_{{\\mathrm{{crit}}}} = {tb7['n_crit']:.1f}$")
    ax2.set_xlim(0.0, 0.5)
    ax2.set_xlabel("Offset charge $n_g$ (Cooper pairs)")
    ax2.set_title("$|1\\rangle$ High-Level Leakage $\\bar{P}_{\\geq 3}^{(1)}$ ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax2.legend(loc="lower left", fontsize=7.8, framealpha=0.92)

    fig.subplots_adjust(left=0.065, right=0.88, bottom=0.13, top=0.90, wspace=0.08)
    cax = fig.add_axes([0.895, 0.13, 0.02, 0.77])
    cbar = fig.colorbar(im1, cax=cax)
    cbar.set_label("Period-averaged leakage $\\bar{P}_{\\geq 3}$")
    fig.savefig(fig3a_path, dpi=180)
    plt.close(fig)

    # Figure 3B: Threshold photon number vs n_g across gap cutoffs with non-occluding shared legend above
    fig3b_path = RUNS_DIR / "fig3b_ng_thresholds_gap_classes.png"
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.4), dpi=180)
    panels = [
        (axes[0], res_7p0, 7.00, 80.0),
        (axes[1], res_7p5, 7.50, 100.0),
        (axes[2], res_4p2, 4.20, 60.0),
    ]
    for idx_p, (ax, r_data, wr_v, cap_v) in enumerate(panels):
        ng_v = r_data["ng_grid"]
        tb = dispersive_textbook_quantities(w01_ghz, alpha_ghz, wr_v, g_ghz=g_ghz)
        s0p1 = np.minimum(r_data["n_thr_0p1_0"], r_data["n_thr_0p1_1"])
        s1 = np.minimum(r_data["n_thr_1_0"], r_data["n_thr_1_1"])
        s5 = np.minimum(r_data["n_thr_5_0"], r_data["n_thr_5_1"])
        ax.plot(ng_v, s5, color="#1f77b4", lw=1.8, label="$\\Delta_{\\mathrm{gap}}/2\\pi \\geq 5$ MHz")
        ax.plot(ng_v, s1, color="#d62728", lw=1.8, label="$\\Delta_{\\mathrm{gap}}/2\\pi \\geq 1$ MHz")
        ax.plot(ng_v, s0p1, color="#ff7f0e", lw=1.1, alpha=0.85, ls="--", label="$\\geq 0.1$ MHz (incl. needles)")
        if tb["n_crit"] <= cap_v * 1.15:
            ax.axhline(tb["n_crit"], color="#2ca02c", ls=":", lw=1.6, label="Textbook $n_{\\mathrm{crit}}$")
            ax.text(0.02, tb["n_crit"] + cap_v * 0.025, f"$n_{{\\mathrm{{crit}}}}={tb['n_crit']:.1f}$", fontsize=7.6, color="#2ca02c")
        else:
            ax.text(0.02, cap_v * 0.91, f"$n_{{\\mathrm{{crit}}}}={tb['n_crit']:.1f}$ (off scale)", fontsize=7.6, color="#2ca02c")
        ax.set_xlim(0.0, 0.5)
        ax.set_ylim(0.0, cap_v * 1.04)
        ax.set_xlabel("Offset charge $n_g$")
        ax.set_title(f"$\\omega_r/2\\pi = {wr_v:.2f}$ GHz (scan cap {int(cap_v)})")
        ax.grid(True, alpha=0.25)
    axes[0].set_ylabel("First avoided-crossing $\\bar{n}_c$ (min over $|0\\rangle, |1\\rangle$)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, fontsize=8.4, framealpha=0.95, bbox_to_anchor=(0.5, 0.995))
    fig.subplots_adjust(left=0.06, right=0.985, bottom=0.13, top=0.82, wspace=0.18)
    fig.savefig(fig3b_path, dpi=180)
    plt.close(fig)


def run_stage2b() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    n_cut = 50
    nt = 24
    n_steps = 128

    g_ch_ghz, _ = compute_g_charge(g_ghz, ej, ec, n_cut=n_cut)
    spec0 = solve_transmon(ej, ec, ng=0.0, n_cut=n_cut, n_levels=nt)
    w01_ghz = float(spec0.evals_ghz[1])
    alpha_ghz = float((spec0.evals_ghz[2] - spec0.evals_ghz[1]) - w01_ghz)

    print("[1/4] Running high-resolution (n_g, n_bar) sweep at wr = 7.00 GHz (N_ng = 201)")
    ng_201 = np.linspace(0.0, 0.5, 201)
    nb_80 = np.linspace(0.0, 80.0, 321)  # delta n_bar = 0.25
    res_7p0 = _sweep_ng_at_wr(7.00, ng_201, nb_80, g_ch_ghz, nt=nt, n_steps=n_steps, label_prefix="Fine")

    # Continuous n_g mesh convergence check via nested subsampling (26, 51, 101, 201)
    # on exact worst-case ceiling min_{n_g} min(n_thr_1_0, n_thr_1_1)
    mesh_ladder = [26, 51, 101, 201]
    strides = [8, 4, 2, 1]
    n_safe_1mhz_7p0 = np.minimum(res_7p0["n_thr_1_0"], res_7p0["n_thr_1_1"])
    n_safe_5mhz_7p0 = np.minimum(res_7p0["n_thr_5_0"], res_7p0["n_thr_5_1"])
    n_safe_0p1mhz_7p0 = np.minimum(res_7p0["n_thr_0p1_0"], res_7p0["n_thr_0p1_1"])
    mesh_worst_1mhz = [float(np.min(n_safe_1mhz_7p0[::s])) for s in strides]
    mesh_median_1mhz = [float(np.median(n_safe_1mhz_7p0[::s])) for s in strides]
    mesh_worst_5mhz = [float(np.min(n_safe_5mhz_7p0[::s])) for s in strides]

    print("[2/4] Running (n_g, n_bar) sweeps at wr = 7.50 GHz and wr = 4.20 GHz (N_ng = 101)")
    ng_101 = np.linspace(0.0, 0.5, 101)
    nb_100 = np.linspace(0.0, 100.0, 401)
    nb_60 = np.linspace(0.0, 60.0, 241)
    res_7p5 = _sweep_ng_at_wr(7.50, ng_101, nb_100, g_ch_ghz, nt=nt, n_steps=n_steps, label_prefix="Far-above")
    res_4p2 = _sweep_ng_at_wr(4.20, ng_101, nb_60, g_ch_ghz, nt=nt, n_steps=n_steps, label_prefix="Below-qubit")

    print("[3/4] Writing HDF5 dataset runs/stage2b_offset_charge_sweep.h5")
    h5_path = RUNS_DIR / "stage2b_offset_charge_sweep.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["g_ch_ghz"] = g_ch_ghz
        fh.attrs["nt"] = nt
        fh.attrs["n_steps"] = n_steps

        mc = fh.create_group("mesh_convergence_wr7p0")
        mc.create_dataset("n_ng_ladder", data=np.asarray(mesh_ladder, dtype=np.int64))
        mc.create_dataset("worst_1mhz", data=np.asarray(mesh_worst_1mhz))
        mc.create_dataset("median_1mhz", data=np.asarray(mesh_median_1mhz))
        mc.create_dataset("worst_5mhz", data=np.asarray(mesh_worst_5mhz))

        for tag, wr_val, res in (("wr_7p00", 7.00, res_7p0), ("wr_7p50", 7.50, res_7p5), ("wr_4p20", 4.20, res_4p2)):
            grp = fh.create_group(tag)
            tb = dispersive_textbook_quantities(w01_ghz, alpha_ghz, wr_val, g_ghz=g_ghz)
            grp.attrs["wr_ghz"] = wr_val
            grp.attrs["n_crit_textbook"] = tb["n_crit"]
            grp.attrs["chi1_rwa_mhz"] = tb["chi1_rwa_ghz"] * 1e3
            for k, v in res.items():
                grp.create_dataset(k, data=v)
            grp["ng_grid"].attrs["label"] = "Offset charge n_g (Cooper pairs)"
            grp["n_bar_grid"].attrs["label"] = "Readout photon number n_bar"
            grp.create_dataset("n_safe_1mhz", data=np.minimum(res["n_thr_1_0"], res["n_thr_1_1"]))
            grp.create_dataset("n_safe_5mhz", data=np.minimum(res["n_thr_5_0"], res["n_thr_5_1"]))
            grp.create_dataset("n_safe_0p1mhz", data=np.minimum(res["n_thr_0p1_0"], res["n_thr_0p1_1"]))
            grp.create_dataset("max_pge3", data=np.maximum(res["pge3_0"], res["pge3_1"]))
            grp.create_dataset("max_infid", data=np.maximum(res["infid0"], res["infid1"]))

    print("[4/4] Generating Stage 2B figures")
    plot_stage2b_from_h5(h5_path)

    def _stats(r_data: dict[str, np.ndarray], wr_v: float) -> dict[str, object]:
        tb = dispersive_textbook_quantities(w01_ghz, alpha_ghz, wr_v, g_ghz=g_ghz)
        s0p1 = np.minimum(r_data["n_thr_0p1_0"], r_data["n_thr_0p1_1"])
        s1 = np.minimum(r_data["n_thr_1_0"], r_data["n_thr_1_1"])
        s5 = np.minimum(r_data["n_thr_5_0"], r_data["n_thr_5_1"])
        i_worst = int(np.argmin(s1))
        i_best = int(np.argmax(s1))
        return {
            "n_crit_textbook": tb["n_crit"],
            "at_ng0_1mhz": float(s1[0]),
            "at_ng05_1mhz": float(s1[-1]),
            "worst_ng_1mhz": float(r_data["ng_grid"][i_worst]),
            "worst_n_1mhz": float(s1[i_worst]),
            "best_ng_1mhz": float(r_data["ng_grid"][i_best]),
            "best_n_1mhz": float(s1[i_best]),
            "median_n_1mhz": float(np.median(s1)),
            "p10_n_1mhz": float(np.percentile(s1, 10)),
            "worst_n_5mhz": float(np.min(s5)),
            "median_n_5mhz": float(np.median(s5)),
            "worst_n_0p1mhz": float(np.min(s0p1)),
            "median_n_0p1mhz": float(np.median(s0p1)),
            "ratio_ng0_over_worst_1mhz": float(s1[0] / max(s1[i_worst], 1e-9)),
            "worst_1mhz_partner_0": int(r_data["partner_at_1_0"][i_worst]),
            "worst_1mhz_partner_1": int(r_data["partner_at_1_1"][i_worst]),
            "worst_1mhz_gap0_mhz": float(r_data["gap_at_1_0"][i_worst]),
            "worst_1mhz_gap1_mhz": float(r_data["gap_at_1_1"][i_worst]),
        }

    summary = {
        "mesh_convergence_wr7p0": {
            "n_ng_ladder": mesh_ladder,
            "worst_1mhz": mesh_worst_1mhz,
            "median_1mhz": mesh_median_1mhz,
            "worst_5mhz": mesh_worst_5mhz,
        },
        "wr_7p00": _stats(res_7p0, 7.00),
        "wr_7p50": _stats(res_7p5, 7.50),
        "wr_4p20": _stats(res_4p2, 4.20),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    import sys

    if "--plot-only" in sys.argv:
        plot_stage2b_from_h5(RUNS_DIR / "stage2b_offset_charge_sweep.h5")
    else:
        run_stage2b()
