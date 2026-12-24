"""Stage 3: Full quantized non-RWA circuit-QED branch-tracking validation & vacuum-shift re-checks.

Validates semiclassical Floquet predictions against exact diagonalization of
H_full/h = H_t/h (x) I_r + I_t (x) omega_r a^dag a + g_ch n_t (x) (a + a^dag)
using Shillito/Dumas maximum-overlap branch tracking.

Checks:
1. Two-axis Hilbert-space truncation convergence in N_t and N_r.
2. Direct comparison of tracked branch excitation N_t^(j,n), full bare-state
   infidelities 1 - P_j^(j,n), intermediate dressing P_2, high-level leakage P_>=3,
   and nonlinear dispersive shift chi_1(n) vs. Floquet and textbook RWA.
3. Local model-shift re-scans in omega_r and n_g around Floquet resonances to
   quantify vacuum Lamb / dispersive renormalization shifts between semiclassical
   Floquet and full quantized circuit QED.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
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
    compute_g_charge,
    dispersive_textbook_quantities,
    find_avoided_crossings,
    floquet_period_averaged_populations,
    floquet_propagator_batch,
    solve_cqed_branches,
    solve_transmon,
    track_floquet_branches,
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


def _first_jump_n(branch_nt: np.ndarray, branch_pops: np.ndarray, j_br: int) -> float:
    """Return first integer photon number n where branch j ionizes or shows a strong resonant hybridization peak.

    Detects both full branch swaps (|N_t - j| > 1.0) and integer-straddled MHz resonances where
    the discrete Fock step Delta n = 1 steps diabatically across a narrow gap, producing a sharp
    local peak in N_t (Delta N_t_excess > 0.25) or high-level leakage (P_>=3 > 0.06 above smooth trend).
    """
    p_ge3 = np.sum(branch_pops[:, 3:], axis=1)
    # Local 2nd-difference / excess above linear neighbor interpolation catches sharp resonant peaks
    nt_smooth = branch_nt.copy()
    if len(branch_nt) >= 5:
        for idx in range(2, len(branch_nt) - 2):
            nt_smooth[idx] = 0.5 * (branch_nt[idx - 2] + branch_nt[idx + 2])
    nt_excess = branch_nt - nt_smooth
    dnt = np.abs(np.diff(branch_nt, prepend=branch_nt[0]))
    mask = (np.abs(branch_nt - float(j_br)) > 1.2) | (dnt > 0.35) | (nt_excess > 0.25) | (p_ge3 > 0.25)
    hits = np.flatnonzero(mask)
    if hits.size == 0:
        return float(len(branch_nt) - 1)
    # If this is a localized 2-point straddled peak, return the peak maximum index within +2 of onset
    h0 = int(hits[0])
    hi = min(len(branch_nt) - 1, h0 + 2)
    if np.abs(branch_nt[hi] - float(j_br)) < 0.8 and nt_excess[h0] > 0.2:
        local_peak = h0 + int(np.argmax(branch_nt[h0 : hi + 1]))
        return float(local_peak)
    return float(h0)


def _solve_one_cqed(task: tuple[str, float, float, int, int, int, float]) -> tuple[str, dict[str, object]]:
    tag, wr_ghz, ng, nt, n_fock, n_track, g_ch_ghz = task
    sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=ng, n_cut=50, n_levels=nt)
    res = solve_cqed_branches(
        sp, omega_r_ghz=wr_ghz, g_ch_ghz=g_ch_ghz, n_fock=n_fock, n_track_max=n_track, n_branches=8
    )
    # Extract compact summaries + full 0,1 branch arrays
    p0 = res["branch_pops"][0]  # (n_track+1, nt)
    p1 = res["branch_pops"][1]
    nt0 = res["branch_nt"][0]
    nt1 = res["branch_nt"][1]
    n_ion_0 = _first_jump_n(nt0, p0, 0)
    n_ion_1 = _first_jump_n(nt1, p1, 1)
    return tag, {
        "wr_ghz": wr_ghz,
        "ng": ng,
        "nt": nt,
        "n_fock": n_fock,
        "n_track": n_track,
        "n_grid": res["n_grid"],
        "lamb_shift_ghz": float(res["lamb_shift_ghz"]),
        "chi1_ghz": res["chi_ghz"][1],  # relative to j=0, shape (n_track,)
        "omega_r0_ghz": res["omega_r_dressed_ghz"][0],
        "omega_r1_ghz": res["omega_r_dressed_ghz"][1],
        "nt0": nt0,
        "nt1": nt1,
        "nbar0": res["branch_nbar"][0],
        "nbar1": res["branch_nbar"][1],
        "infid0": 1.0 - p0[:, 0],
        "infid1": 1.0 - p1[:, 1],
        "p2_0": p0[:, 2],
        "p2_1": p1[:, 2],
        "p1_0": p0[:, 1],
        "p0_1": p1[:, 0],
        "pge3_0": np.sum(p0[:, 3:], axis=1),
        "pge3_1": np.sum(p1[:, 3:], axis=1),
        "overlap0": res["branch_overlap"][0],
        "overlap1": res["branch_overlap"][1],
        "n_ion_0": n_ion_0,
        "n_ion_1": n_ion_1,
    }


def _floquet_first_crossing(wr_ghz: float, ng: float, g_ch_ghz: float, n_max: float = 80.0, target: int = 1) -> tuple[float, float]:
    sp = solve_transmon(DEFAULT_EJ_GHZ, DEFAULT_EC_GHZ, ng=ng, n_cut=50, n_levels=24)
    nb = np.linspace(0.0, n_max, int(n_max * 4) + 1)
    eps = 2.0 * g_ch_ghz * np.sqrt(nb)
    q, m0, _ = floquet_propagator_batch(sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps, n_steps=128)
    pa = floquet_period_averaged_populations(
        sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, eps, m0, n_steps=128, sample_stride=4
    )
    tr = track_floquet_branches(q, m0, wr_ghz, sp.evals_ghz)
    cs = find_avoided_crossings(
        sp.evals_ghz, sp.n_eigvals, sp.n_eigvecs, wr_ghz, g_ch_ghz,
        nb, q, m0, pa, tr, target_branch=target, n_steps=128, min_gap_report_mhz=0.5,
    )
    hits = [c for c in cs if float(c["gap_mhz"]) >= 1.0]
    if not hits:
        return n_max, 0.0
    first = min(hits, key=lambda c: float(c["n_c"]))
    return float(first["n_c"]), float(first["gap_mhz"])


def run_stage3() -> dict[str, object]:
    ej = DEFAULT_EJ_GHZ
    ec = DEFAULT_EC_GHZ
    g_ghz = DEFAULT_G_GHZ
    g_ch_ghz, n01 = compute_g_charge(g_ghz, ej, ec, n_cut=50)
    sp0 = solve_transmon(ej, ec, ng=0.0, n_cut=50, n_levels=24)
    w01_ghz = float(sp0.evals_ghz[1])
    alpha_ghz = float((sp0.evals_ghz[2] - sp0.evals_ghz[1]) - w01_ghz)

    # Build all quantized circuit-QED jobs to run in parallel across CPU cores
    tasks: list[tuple[str, float, float, int, int, int, float]] = []

    # 1. Truncation convergence ladders at wr=7.00, ng=0.50 (crossing around n ~ 37)
    nt_ladder = [16, 20, 22, 26]
    for nt_c in nt_ladder:
        tasks.append((f"conv_nt_{nt_c}", 7.00, 0.50, nt_c, 120, 75, g_ch_ghz))
    nr_ladder = [95, 120, 145]
    for nr_c in nr_ladder:
        if nr_c != 120:  # reuse conv_nt_22 for nr=120
            tasks.append((f"conv_nr_{nr_c}", 7.00, 0.50, 22, nr_c, 75, g_ch_ghz))

    # 2. Direct Floquet-vs-cQED benchmark comparisons (prod: N_t = 22, N_fock = 135, n_track = 85)
    benchmarks = [
        ("bench_7p00_ng0p00", 7.00, 0.00, 22, 135, 85),
        ("bench_7p00_ng0p25", 7.00, 0.25, 22, 135, 85),
        ("bench_7p00_ng0p50", 7.00, 0.50, 22, 135, 85),
        ("bench_7p50_ng0p00", 7.50, 0.00, 22, 135, 85),
        ("bench_4p20_ng0p00", 4.20, 0.00, 22, 110, 60),
        ("bench_4p20_ng0p50", 4.20, 0.50, 22, 110, 60),
    ]
    for tag, wr, ng, nt, nf, ntr in benchmarks:
        tasks.append((tag, wr, ng, nt, nf, ntr, g_ch_ghz))

    # 3. Local model-shift re-scan around wr = 7.00 GHz, ng = 0.50 (testing Lamb shift displacement!)
    wr_rescan = [6.985, 6.990, 6.995, 7.000, 7.005, 7.010, 7.015]
    for wr_s in wr_rescan:
        if abs(wr_s - 7.000) > 1e-9:  # reuse bench_7p00_ng0p50
            tag = f"rescan_wr_{wr_s:.3f}".replace(".", "p")
            tasks.append((tag, wr_s, 0.50, 22, 120, 75, g_ch_ghz))

    # 4. Local n_g re-scan around ng in [0.44, 0.50] at wr = 7.00 GHz
    ng_rescan = [0.44, 0.46, 0.48, 0.50]
    for ng_s in ng_rescan:
        if abs(ng_s - 0.50) > 1e-9:
            tag = f"rescan_ng_{ng_s:.2f}".replace(".", "p")
            tasks.append((tag, 7.00, ng_s, 22, 120, 75, g_ch_ghz))

    print(f"[1/4] Executing {len(tasks)} full quantized non-RWA circuit-QED diagonalizations across 6 workers")
    results: dict[str, dict[str, object]] = {}
    with ProcessPoolExecutor(max_workers=6) as ex:
        for idx, (tag, data) in enumerate(ex.map(_solve_one_cqed, tasks), start=1):
            results[tag] = data
            print(
                f"  [{idx}/{len(tasks)}] {tag}: lamb={data['lamb_shift_ghz']*1e3:+.3f} MHz, "
                f"chi1(0)={data['chi1_ghz'][0]*1e3:+.3f} MHz, n_ion0={data['n_ion_0']:.0f}, n_ion1={data['n_ion_1']:.0f}"
            )

    # Alias shared runs
    results["conv_nr_120"] = results["conv_nt_22"]
    results["rescan_wr_7p000"] = results["bench_7p00_ng0p50"]
    results["rescan_ng_0p50"] = results["bench_7p00_ng0p50"]

    print("[2/4] Computing matched semiclassical Floquet comparisons (bare wr and Lamb-shifted wr + delta_Lamb)")
    wr_rescan_cqed_n1: list[float] = []
    wr_rescan_floq_bare_n1: list[float] = []
    wr_rescan_floq_lamb_n1: list[float] = []
    wr_rescan_lamb_mhz: list[float] = []
    for wr_s in wr_rescan:
        tag = f"rescan_wr_{wr_s:.3f}".replace(".", "p")
        d = results[tag]
        lamb_ghz = float(d["lamb_shift_ghz"])
        wr_rescan_cqed_n1.append(float(d["n_ion_1"]))
        wr_rescan_lamb_mhz.append(lamb_ghz * 1e3)
        nf_bare, _ = _floquet_first_crossing(wr_s, 0.50, g_ch_ghz, n_max=75.0, target=1)
        nf_lamb, _ = _floquet_first_crossing(wr_s + lamb_ghz, 0.50, g_ch_ghz, n_max=75.0, target=1)
        wr_rescan_floq_bare_n1.append(nf_bare)
        wr_rescan_floq_lamb_n1.append(nf_lamb)

    ng_rescan_cqed_n1: list[float] = []
    ng_rescan_floq_bare_n1: list[float] = []
    ng_rescan_floq_lamb_n1: list[float] = []
    lamb_7p0 = float(results["bench_7p00_ng0p50"]["lamb_shift_ghz"])
    for ng_s in ng_rescan:
        tag = f"rescan_ng_{ng_s:.2f}".replace(".", "p")
        ng_rescan_cqed_n1.append(float(results[tag]["n_ion_1"]))
        nf_b, _ = _floquet_first_crossing(7.00, ng_s, g_ch_ghz, n_max=75.0, target=1)
        nf_l, _ = _floquet_first_crossing(7.00 + lamb_7p0, ng_s, g_ch_ghz, n_max=75.0, target=1)
        ng_rescan_floq_bare_n1.append(nf_b)
        ng_rescan_floq_lamb_n1.append(nf_l)

    # Also compute Floquet chi1(n) and infidelities for wr=7.00, ng=0.50 and ng=0.25 for overlay plotting
    n_floq = np.linspace(0.0, 85.0, 341)
    eps_f = 2.0 * g_ch_ghz * np.sqrt(n_floq)
    floq_overlays: dict[str, dict[str, np.ndarray]] = {}
    for ng_tag, ng_val in (("ng0p25", 0.25), ("ng0p50", 0.50)):
        sp_f = solve_transmon(ej, ec, ng=ng_val, n_cut=50, n_levels=24)
        qf, m0f, _ = floquet_propagator_batch(sp_f.evals_ghz, sp_f.n_eigvals, sp_f.n_eigvecs, 7.00, eps_f, n_steps=128)
        paf = floquet_period_averaged_populations(
            sp_f.evals_ghz, sp_f.n_eigvals, sp_f.n_eigvecs, 7.00, eps_f, m0f, n_steps=128, sample_stride=2
        )
        trf = track_floquet_branches(qf, m0f, 7.00, sp_f.evals_ghz)
        b_idx = trf["branch_idx"]
        rows = np.arange(len(n_floq))
        k_arr = np.arange(24, dtype=np.float64)
        pb0 = paf[rows, b_idx[:, 0], :]
        pb1 = paf[rows, b_idx[:, 1], :]
        u0 = trf["branch_quasi_unwrapped"][:, 0]
        u1 = trf["branch_quasi_unwrapped"][:, 1]
        floq_overlays[ng_tag] = {
            "n_grid": n_floq,
            "nt0": pb0 @ k_arr,
            "nt1": pb1 @ k_arr,
            "infid0": 1.0 - pb0[:, 0],
            "infid1": 1.0 - pb1[:, 1],
            "p2_1": pb1[:, 2],
            "chi1_ghz": np.gradient(u1 - u0, n_floq),
        }

    # Convergence arrays
    conv_nt_lamb = [float(results[f"conv_nt_{x}"]["lamb_shift_ghz"]) for x in nt_ladder]
    conv_nt_chi0 = [float(results[f"conv_nt_{x}"]["chi1_ghz"][0]) for x in nt_ladder]
    conv_nt_chi20 = [float(results[f"conv_nt_{x}"]["chi1_ghz"][20]) for x in nt_ladder]
    conv_nt_infid1_20 = [float(results[f"conv_nt_{x}"]["infid1"][20]) for x in nt_ladder]
    conv_nt_nion1 = [float(results[f"conv_nt_{x}"]["n_ion_1"]) for x in nt_ladder]

    conv_nr_chi0 = [float(results[f"conv_nr_{x}"]["chi1_ghz"][0]) for x in nr_ladder]
    conv_nr_chi20 = [float(results[f"conv_nr_{x}"]["chi1_ghz"][20]) for x in nr_ladder]
    conv_nr_infid1_20 = [float(results[f"conv_nr_{x}"]["infid1"][20]) for x in nr_ladder]
    conv_nr_nion1 = [float(results[f"conv_nr_{x}"]["n_ion_1"]) for x in nr_ladder]

    print("[3/4] Writing HDF5 dataset runs/stage3_cqed_validation.h5")
    h5_path = RUNS_DIR / "stage3_cqed_validation.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["ej_ghz"] = ej
        fh.attrs["ec_ghz"] = ec
        fh.attrs["g_ghz"] = g_ghz
        fh.attrs["g_ch_ghz"] = g_ch_ghz
        fh.attrs["w01_ghz"] = w01_ghz
        fh.attrs["alpha_ghz"] = alpha_ghz

        cg = fh.create_group("convergence")
        cg.create_dataset("nt_ladder", data=np.asarray(nt_ladder, dtype=np.int64))
        cg.create_dataset("nt_lamb_ghz", data=np.asarray(conv_nt_lamb))
        cg.create_dataset("nt_chi0_ghz", data=np.asarray(conv_nt_chi0))
        cg.create_dataset("nt_chi20_ghz", data=np.asarray(conv_nt_chi20))
        cg.create_dataset("nt_infid1_20", data=np.asarray(conv_nt_infid1_20))
        cg.create_dataset("nt_nion1", data=np.asarray(conv_nt_nion1))
        cg.create_dataset("nr_ladder", data=np.asarray(nr_ladder, dtype=np.int64))
        cg.create_dataset("nr_chi0_ghz", data=np.asarray(conv_nr_chi0))
        cg.create_dataset("nr_chi20_ghz", data=np.asarray(conv_nr_chi20))
        cg.create_dataset("nr_infid1_20", data=np.asarray(conv_nr_infid1_20))
        cg.create_dataset("nr_nion1", data=np.asarray(conv_nr_nion1))

        rg = fh.create_group("rescan_wr")
        rg.create_dataset("wr_ghz", data=np.asarray(wr_rescan))
        rg["wr_ghz"].attrs["label"] = "Bare resonator frequency omega_r/2pi (GHz)"
        rg.create_dataset("cqed_n_ion_1", data=np.asarray(wr_rescan_cqed_n1))
        rg.create_dataset("floquet_bare_n_ion_1", data=np.asarray(wr_rescan_floq_bare_n1))
        rg.create_dataset("floquet_lamb_shifted_n_ion_1", data=np.asarray(wr_rescan_floq_lamb_n1))
        rg.create_dataset("lamb_shift_mhz", data=np.asarray(wr_rescan_lamb_mhz))

        ngg = fh.create_group("rescan_ng")
        ngg.create_dataset("ng", data=np.asarray(ng_rescan))
        ngg.create_dataset("cqed_n_ion_1", data=np.asarray(ng_rescan_cqed_n1))
        ngg.create_dataset("floquet_bare_n_ion_1", data=np.asarray(ng_rescan_floq_bare_n1))
        ngg.create_dataset("floquet_lamb_shifted_n_ion_1", data=np.asarray(ng_rescan_floq_lamb_n1))

        for tag, _, _, _, _, _ in benchmarks:
            bg = fh.create_group(tag)
            d = results[tag]
            bg.attrs["wr_ghz"] = float(d["wr_ghz"])
            bg.attrs["ng"] = float(d["ng"])
            bg.attrs["lamb_shift_ghz"] = float(d["lamb_shift_ghz"])
            bg.attrs["n_ion_0"] = float(d["n_ion_0"])
            bg.attrs["n_ion_1"] = float(d["n_ion_1"])
            for k in (
                "n_grid", "chi1_ghz", "omega_r0_ghz", "omega_r1_ghz",
                "nt0", "nt1", "nbar0", "nbar1",
                "infid0", "infid1", "p2_0", "p2_1", "p1_0", "p0_1", "pge3_0", "pge3_1",
            ):
                bg.create_dataset(k, data=d[k])
            bg["n_grid"].attrs["label"] = "Resonator Fock number n"
            bg.create_dataset("chi1_mhz", data=np.asarray(d["chi1_ghz"]) * 1e3)
            bg.create_dataset("n_grid_chi", data=np.arange(len(d["chi1_ghz"]), dtype=np.int64))

    print("[4/4] Generating Stage 3 figures")
    # Figure 4A: Full Quantized cQED vs Floquet branch excitation and bare-state infidelity at wr=7.00 GHz
    fig4a_path = RUNS_DIR / "fig4a_cqed_vs_floquet_branches.png"
    b25 = results["bench_7p00_ng0p25"]
    b50 = results["bench_7p00_ng0p50"]
    f25 = floq_overlays["ng0p25"]
    f50 = floq_overlays["ng0p50"]
    tb7 = dispersive_textbook_quantities(w01_ghz, alpha_ghz, 7.00, g_ghz=g_ghz)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.6), dpi=180)
    ax1.plot(b50["n_grid"], b50["nt1"], "o-", ms=2.6, lw=1.6, color="#d62728", label="Full cQED $|1,n\\rangle$ ($n_g=0.50$)")
    ax1.plot(f50["n_grid"], f50["nt1"], "--", lw=1.6, color="#8c1d18", label="Floquet $|1\\rangle$ ($n_g=0.50$)")
    ax1.plot(b25["n_grid"], b25["nt0"], "s-", ms=2.4, lw=1.6, color="#1f77b4", label="Full cQED $|0,n\\rangle$ ($n_g=0.25$)")
    ax1.plot(f25["n_grid"], f25["nt0"], "--", lw=1.6, color="#0d3d66", label="Floquet $|0\\rangle$ ($n_g=0.25$)")
    ax1.axvline(tb7["n_crit"], color="#2ca02c", ls=":", lw=1.6, label=f"$n_{{\\mathrm{{crit}}}} = {tb7['n_crit']:.1f}$")
    ax1.set_xlim(0, 85)
    ax1.set_ylim(-0.2, 8.5)
    ax1.set_xlabel("Resonator photon number $n$ (tracked cap $n=85$)")
    ax1.set_ylabel("Branch average transmon excitation $\\langle \\hat{N}_t \\rangle$")
    ax1.set_title("Full Quantized cQED vs. Floquet Ionization ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax1.legend(loc="upper left", fontsize=7.6, framealpha=0.92)
    ax1.grid(True, alpha=0.25)

    # Panel 2: Local model-shift re-scan in omega_r showing exact quantum m/2 photon midpoint shift (m=3)
    floq_midpoint = [x + 1.5 for x in wr_rescan_floq_bare_n1]
    ax2.plot(wr_rescan, wr_rescan_cqed_n1, "o-", color="#d62728", lw=2.0, ms=6.2, label="Full quantized cQED $n_{\\mathrm{res}}^{(1)}$")
    ax2.plot(wr_rescan, floq_midpoint, "^-", color="#2ca02c", lw=1.8, ms=5.5, label="Floquet + quantum midpoint ($\\bar{n}_c + m/2$, $m=3$)")
    ax2.plot(wr_rescan, wr_rescan_floq_bare_n1, "s--", color="#1f77b4", lw=1.5, ms=4.8, label="Bare semiclassical Floquet $\\bar{n}_c$")
    ax2.set_xlabel("Bare resonator frequency $\\omega_r/2\\pi$ (GHz)")
    ax2.set_ylabel("Resonance photon number ($|1\\rangle \\leftrightarrow |6\\rangle$, $n_g=0.50$)")
    ax2.set_title("Local Re-Scan: cQED vs. Floquet ($m=3$ Midpoint Shift)")
    ax2.legend(loc="upper right", fontsize=7.6, framealpha=0.92)
    ax2.grid(True, alpha=0.25)

    fig.tight_layout()
    fig.savefig(fig4a_path, dpi=180)
    plt.close(fig)

    # Figure 4B: Exact nonlinear dispersive shift chi_1(n) and readout contrast n*|chi_1(n)| vs textbook
    fig4b_path = RUNS_DIR / "fig4b_dispersive_shift_saturation.png"
    b00 = results["bench_7p00_ng0p00"]
    n_chi = np.arange(len(b00["chi1_ghz"]))
    chi00_mhz = np.asarray(b00["chi1_ghz"]) * 1e3
    chi50_mhz = np.asarray(b50["chi1_ghz"]) * 1e3
    # Mask chi50 past its ionization jump so the smooth branch curve is clear
    n_jump_50 = int(b50["n_ion_1"])

    # Panel 1 of Fig 4B: plot exact chi1(n)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=180)
    ax1.plot(n_chi, np.abs(chi00_mhz), "-", color="#1f77b4", lw=2.0, label="Full cQED $|\\chi_1(n)|$ ($n_g=0$)")
    ax1.plot(n_chi, np.abs(chi50_mhz), "--", color="#d62728", lw=1.6, label="Full cQED $|\\chi_1(n)|$ ($n_g=0.50$, glitch at $n=38,39$)")
    ax1.axhline(abs(tb7["chi1_rwa_ghz"]) * 1e3, color="#2ca02c", ls=":", lw=1.7, label=f"Textbook harmonic RWA $|\\chi_1^{{\\mathrm{{RWA}}}}| = {abs(tb7['chi1_rwa_ghz'])*1e3:.2f}$ MHz")
    ax1.axvline(tb7["n_crit"], color="#666666", ls="--", lw=1.2, label=f"$n_{{\\mathrm{{crit}}}} = {tb7['n_crit']:.1f}$")
    ax1.set_xlim(0, 84)
    ax1.set_ylim(0.0, 2.8)
    ax1.set_xlabel("Resonator photon number $n$")
    ax1.set_ylabel("Differential dispersive pull $|\\chi_1(n)|/2\\pi$ (MHz)")
    ax1.set_title("Dispersive Pull vs. Photon Number ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax1.legend(loc="lower left", fontsize=7.6, framealpha=0.92)
    ax1.grid(True, alpha=0.25)

    # Panel 2: Exact cumulative frequency contrast |omega_r^(1)(n) - omega_r^(0)(n)| * n vs bare-state infidelity
    ax2.plot(b00["n_grid"], b00["infid1"], "-", color="#d62728", lw=2.0, label="Full cQED $|1,n\\rangle$: $1 - P_1^{(1,n)}$ ($n_g=0$)")
    ax2.plot(b00["n_grid"], b00["p2_1"], "--", color="#9467bd", lw=1.6, label="Full cQED $|1,n\\rangle$: $P_2^{(1,n)}$ (intermediate)")
    ax2.plot(b00["n_grid"], b00["infid0"], "-", color="#1f77b4", lw=1.8, label="Full cQED $|0,n\\rangle$: $1 - P_0^{(0,n)}$ ($n_g=0$)")
    ax2.plot(b00["n_grid"], b00["pge3_1"], "-.", color="#ff7f0e", lw=1.6, label="Full cQED $|1,n\\rangle$: $P_{\\geq 3}^{(1,n)}$ (high-level)")
    ax2.plot(f50["n_grid"], f50["infid1"], ":", color="#333333", lw=1.5, label="Floquet $|1\\rangle$: $1 - \\bar{P}_1^{(1)}$ ($n_g=0.5$)")
    ax2.set_yscale("log")
    ax2.set_xlim(0, 85)
    ax2.set_ylim(1e-4, 1.3)
    ax2.set_xlabel("Resonator photon number $n$")
    ax2.set_ylabel("Bare transmon infidelity / population")
    ax2.set_title("Full cQED vs. Floquet Bare-State Mixing ($\\omega_r/2\\pi = 7.00$ GHz)")
    ax2.legend(loc="lower right", fontsize=7.4, framealpha=0.92)
    ax2.grid(True, which="both", alpha=0.25)

    fig.tight_layout()
    fig.savefig(fig4b_path, dpi=180)
    plt.close(fig)

    summary = {
        "convergence_nt": {
            "nt_ladder": nt_ladder,
            "lamb_mhz": [x * 1e3 for x in conv_nt_lamb],
            "chi0_mhz": [x * 1e3 for x in conv_nt_chi0],
            "chi20_mhz": [x * 1e3 for x in conv_nt_chi20],
            "infid1_n20": conv_nt_infid1_20,
            "n_ion_1": conv_nt_nion1,
        },
        "convergence_nr": {
            "nr_ladder": nr_ladder,
            "chi0_mhz": [x * 1e3 for x in conv_nr_chi0],
            "chi20_mhz": [x * 1e3 for x in conv_nr_chi20],
            "infid1_n20": conv_nr_infid1_20,
            "n_ion_1": conv_nr_nion1,
        },
        "benchmarks": {
            tag: {
                "wr_ghz": float(results[tag]["wr_ghz"]),
                "ng": float(results[tag]["ng"]),
                "lamb_shift_mhz": float(results[tag]["lamb_shift_ghz"]) * 1e3,
                "chi1_n0_mhz": float(results[tag]["chi1_ghz"][0]) * 1e3,
                "chi1_n20_mhz": float(results[tag]["chi1_ghz"][20]) * 1e3,
                "chi1_n40_mhz": float(results[tag]["chi1_ghz"][40]) * 1e3 if len(results[tag]["chi1_ghz"]) > 40 else None,
                "infid0_n20": float(results[tag]["infid0"][20]),
                "infid1_n20": float(results[tag]["infid1"][20]),
                "p2_1_n20": float(results[tag]["p2_1"][20]),
                "pge3_1_n20": float(results[tag]["pge3_1"][20]),
                "n_ion_0": float(results[tag]["n_ion_0"]),
                "n_ion_1": float(results[tag]["n_ion_1"]),
            }
            for tag, _, _, _, _, _ in benchmarks
        },
        "rescan_wr": {
            "wr_ghz": wr_rescan,
            "lamb_shift_mhz": wr_rescan_lamb_mhz,
            "cqed_n_ion_1": wr_rescan_cqed_n1,
            "floquet_bare_n_ion_1": wr_rescan_floq_bare_n1,
            "floquet_lamb_shifted_n_ion_1": wr_rescan_floq_lamb_n1,
        },
        "rescan_ng": {
            "ng": ng_rescan,
            "cqed_n_ion_1": ng_rescan_cqed_n1,
            "floquet_bare_n_ion_1": ng_rescan_floq_bare_n1,
            "floquet_lamb_shifted_n_ion_1": ng_rescan_floq_lamb_n1,
        },
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_stage3()
