"""Stage 2: Semiclassical Floquet analysis — full cosine transmon vs. Duffing and dispersive models.

Verifies the time-domain Floquet propagator against an independent ODE solver (DOP853),
checks truncation (N_t), time-step (n_steps), and photon-step (dn_bar) convergence,
validates the low-power AC-Stark slope against exact non-RWA 2nd-order perturbation theory,
and demonstrates the physical breakdown mechanism (multiphoton hybridization / transmon
ionization into near- and above-barrier charge-dispersive states) compared directly against
the matched Duffing oscillator and dispersive approximations.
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
from scipy.integrate import solve_ivp

from transmon_physics import (
    EC_GHZ_DEFAULT,
    EJ_GHZ_DEFAULT,
    G_GHZ_DEFAULT,
    TWO_PI,
    build_duffing_model,
    circular_quasi_gap_ghz,
    diagonalize_floquet_batch,
    floquet_propagator_batch,
    solve_bare_transmon,
    track_floquet_branches,
)


def exact_nonrwa_chi1_pt_ghz(evals_ghz: np.ndarray, n_op: np.ndarray, g_ghz: float, omega_r_ghz: float) -> float:
    """Exact second-order non-RWA (RWA + Bloch-Siegert) differential AC Stark shift per photon."""
    n_dim = evals_ghz.shape[0]
    shifts = np.zeros(2, dtype=np.float64)
    for j in (0, 1):
        acc = 0.0
        for k in range(n_dim):
            if k == j:
                continue
            mat_sq = float(n_op[j, k] ** 2)
            de = float(evals_ghz[j] - evals_ghz[k])
            acc += mat_sq * (1.0 / (de - omega_r_ghz) + 1.0 / (de + omega_r_ghz))
        shifts[j] = (g_ghz ** 2) * acc
    return float(shifts[1] - shifts[0])


def ode_reference_propagator(
    evals_ghz: np.ndarray,
    n_op: np.ndarray,
    omega_r_ghz: float,
    drive_amp_ghz: float,
) -> np.ndarray:
    """Independent DOP853 ODE reference solver for U(T) to cross-check Yoshida splitting."""
    n_dim = evals_ghz.shape[0]
    e0 = float(evals_ghz[0])
    e_rel = evals_ghz - e0
    period_ns = 1.0 / omega_r_ghz

    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        u = y.reshape(n_dim, n_dim)
        cos_val = math.cos(TWO_PI * omega_r_ghz * t)
        du = -1j * TWO_PI * (e_rel[:, None] * u + (drive_amp_ghz * cos_val) * (n_op @ u))
        return du.ravel()

    y0 = np.eye(n_dim, dtype=np.complex128).ravel()
    sol = solve_ivp(rhs, (0.0, period_ns), y0, method="DOP853", rtol=1e-11, atol=1e-13)
    u_t = sol.y[:, -1].reshape(n_dim, n_dim)
    u_t *= np.exp(-1j * TWO_PI * e0 * period_ns)
    return u_t


def detect_branch_crossings(
    nbar_grid: np.ndarray,
    quasi_ghz: np.ndarray,
    p_avg: np.ndarray,
    nt_avg: np.ndarray,
    omega_r_ghz: float,
    branch_j: int,
    bare_evals_ghz: np.ndarray,
    nt_jump_thresh: float = 0.5,
    p_high_thresh: float = 0.05,
) -> dict:
    """Identify first resonance/ionization onset and avoided-crossing gaps for branch j.

    Uses TWO complementary diagnostics:
    1. Ionization jump: first n_bar where N_t^(j) > j + nt_jump_thresh (or P_{>=3} > p_high_thresh).
    2. Local avoided-crossing gap extraction: searches all other tracked branches k != j for
       local minima of circular quasienergy distance |eps_j - eps_k| (mod omega_r) where
       significant hybridization (P_{>=2} bump or overlap drop) or gap crossing occurs.
    """
    n_b, n_track = quasi_ghz.shape
    p_j = p_avg[:, branch_j, :]  # (B, N)
    p_self = p_j[:, branch_j]
    infid = 1.0 - p_self
    p_high = np.sum(p_j[:, 3:], axis=1)
    nt_j = nt_avg[:, branch_j]

    # Ionization threshold via N_t jump
    idx_nt = np.where(nt_j > branch_j + nt_jump_thresh)[0]
    n_ion_nt = float(nbar_grid[idx_nt[0]]) if len(idx_nt) > 0 else float(nbar_grid[-1])
    hit_nt = len(idx_nt) > 0

    # Leakage threshold via P_{>=3} > p_high_thresh
    idx_p3 = np.where(p_high > p_high_thresh)[0]
    n_ion_p3 = float(nbar_grid[idx_p3[0]]) if len(idx_p3) > 0 else float(nbar_grid[-1])
    hit_p3 = len(idx_p3) > 0

    # Find distinct avoided crossings with partner branches k != j
    crossings = []
    for k in range(n_track):
        if k == branch_j:
            continue
        gaps = circular_quasi_gap_ghz(quasi_ghz[:, branch_j], quasi_ghz[:, k], omega_r_ghz)
        # Local minima in interior
        for i in range(1, n_b - 1):
            if gaps[i] <= gaps[i - 1] and gaps[i] <= gaps[i + 1] and gaps[i] < 0.08:
                # Check if partner k actually hybridizes with branch j near index i
                # (check window [i-2, i+2] for bare population of k or >=3)
                lo = max(0, i - 3)
                hi = min(n_b, i + 4)
                max_pk = float(np.max(p_j[lo:hi, k]))
                max_p_other = float(np.max(p_high[lo:hi]))
                # Estimate multiphoton order m_ph = round((E_k - E_j) / omega_r)
                m_ph = int(round((bare_evals_ghz[k] - bare_evals_ghz[branch_j]) / omega_r_ghz))
                crossings.append(
                    {
                        "n_bar": float(nbar_grid[i]),
                        "partner_k": int(k),
                        "multiphoton_order": m_ph,
                        "gap_mhz": float(gaps[i] * 1e3),
                        "max_p_partner_local": max_pk,
                        "max_p_high_local": max_p_other,
                    }
                )
    crossings.sort(key=lambda c: c["n_bar"])
    # Deduplicate crossings within 0.4 photons with same partner
    dedup = []
    for c in crossings:
        if dedup and abs(c["n_bar"] - dedup[-1]["n_bar"]) < 0.4 and c["partner_k"] == dedup[-1]["partner_k"]:
            if c["gap_mhz"] < dedup[-1]["gap_mhz"]:
                dedup[-1] = c
        else:
            dedup.append(c)

    return {
        "n_ion_nt": n_ion_nt,
        "hit_nt": hit_nt,
        "n_ion_p3": n_ion_p3,
        "hit_p3": hit_p3,
        "crossings": dedup[:12],
    }


def run_floquet_sweep(
    evals_ghz: np.ndarray,
    n_op: np.ndarray,
    g_ghz: float,
    omega_r_ghz: float,
    nbar_grid: np.ndarray,
    n_steps: int = 128,
    order: int = 4,
    sample_stride: int = 4,
    n_track: int = 16,
) -> dict[str, np.ndarray]:
    """Run vectorized Floquet sweep across nbar_grid and track branches."""
    amps = 2.0 * g_ghz * np.sqrt(nbar_grid)
    u_t, u_samp = floquet_propagator_batch(
        evals_ghz, n_op, omega_r_ghz, amps, n_steps=n_steps, order=order, sample_stride=sample_stride
    )
    quasi, modes = diagonalize_floquet_batch(u_t, omega_r_ghz)
    tracked = track_floquet_branches(quasi, modes, u_samples_batch=u_samp, n_track=min(n_track, len(evals_ghz)))
    return tracked


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_h5 = root / "runs" / "stage2_floquet_analysis.h5"
    out_h5.parent.mkdir(parents=True, exist_ok=True)

    ej = EJ_GHZ_DEFAULT
    ec = EC_GHZ_DEFAULT
    g = G_GHZ_DEFAULT
    n_cut = 45

    print("[1/5] Verifying Yoshida Floquet propagator against independent DOP853 ODE & low-power PT...")
    bare_check = solve_bare_transmon(ej, ec, ng=0.25, n_cut=n_cut, n_levels=24)
    w_check = 7.0
    nbar_check = 30.0
    amp_check = 2.0 * g * math.sqrt(nbar_check)
    u_ode = ode_reference_propagator(bare_check.evals_ghz, bare_check.n_op_eig, w_check, amp_check)
    q_ode, _ = diagonalize_floquet_batch(u_ode[None, :, :], w_check)

    step_ladder = [32, 64, 128, 256]
    step_u_errs = []
    step_q_errs = []
    for ns in step_ladder:
        u_y, _ = floquet_propagator_batch(
            bare_check.evals_ghz, bare_check.n_op_eig, w_check, np.array([amp_check]), n_steps=ns, order=4, sample_stride=0
        )
        q_y, _ = diagonalize_floquet_batch(u_y, w_check)
        step_u_errs.append(float(np.max(np.abs(u_y[0] - u_ode))))
        step_q_errs.append(float(np.max(circular_quasi_gap_ghz(q_y[0], q_ode[0], w_check))))
    print(f"  Yoshida vs DOP853 at wr=7.0, nbar=30, ng=0.25: steps={step_ladder}")
    print(f"    max |U - U_ode| = {step_u_errs}")
    print(f"    max |eps - eps_ode| (GHz) = {step_q_errs}")

    # Low-power non-RWA AC Stark shift verification at wr=7.0 GHz, ng=0.0
    bare0 = solve_bare_transmon(ej, ec, ng=0.0, n_cut=n_cut, n_levels=30)
    chi_pt_full = exact_nonrwa_chi1_pt_ghz(bare0.evals_ghz, bare0.n_op_eig, g, 7.0)
    nbar_tiny = np.array([0.0, 1e-4, 2e-4])
    tr_tiny = run_floquet_sweep(bare0.evals_ghz, bare0.n_op_eig, g, 7.0, nbar_tiny, n_steps=128, sample_stride=0, n_track=4)
    # Unwrap quasienergy difference near nbar=0
    dq = (tr_tiny["quasi_ghz"][1, 1] - tr_tiny["quasi_ghz"][1, 0]) - (tr_tiny["quasi_ghz"][0, 1] - tr_tiny["quasi_ghz"][0, 0])
    # Wrap dq to [-w/2, w/2)
    dq = ((dq + 3.5) % 7.0) - 3.5
    chi_floq_slope = dq / 1e-4
    chi_pt_rel_err = abs(chi_floq_slope - chi_pt_full) / abs(chi_pt_full)
    # Also compute textbook RWA chi_1 for comparison
    w01 = float(bare0.evals_ghz[1] - bare0.evals_ghz[0])
    w12 = float(bare0.evals_ghz[2] - bare0.evals_ghz[1])
    alpha = w12 - w01
    n01 = float(abs(bare0.n_op_eig[0, 1]))
    g01 = g * n01
    delta_7 = w01 - 7.0
    chi_rwa_7 = 2.0 * (g01 ** 2) * alpha / (delta_7 * (delta_7 + alpha))
    print(
        f"  Low-power AC Stark check (wr=7.0 GHz): Floquet={chi_floq_slope*1e3:.6f} MHz, "
        f"non-RWA PT={chi_pt_full*1e3:.6f} MHz (rel err={chi_pt_rel_err:.2e}), RWA={chi_rwa_7*1e3:.6f} MHz"
    )

    print("[2/5] Running Hilbert-space truncation (N_t) and photon-step (dn_bar) convergence ladders...")
    nt_ladder = [14, 20, 26, 32]
    nbar_conv = np.linspace(0.0, 40.0, 201)  # dn_bar = 0.2
    conv_nt_ion1 = []
    conv_infid1_at_10 = []
    conv_nt1_at_20 = []
    for nt in nt_ladder:
        b = solve_bare_transmon(ej, ec, ng=0.25, n_cut=n_cut, n_levels=nt)
        tr = run_floquet_sweep(b.evals_ghz, b.n_op_eig, g, 7.0, nbar_conv, n_steps=128, sample_stride=4, n_track=min(14, nt))
        det = detect_branch_crossings(nbar_conv, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 1, b.evals_ghz)
        conv_nt_ion1.append(det["n_ion_nt"])
        # Index for nbar=10.0 is 50, nbar=20.0 is 100
        conv_infid1_at_10.append(float(1.0 - tr["p_avg"][50, 1, 1]))
        conv_nt1_at_20.append(float(tr["nt_avg"][100, 1]))
    print(f"  N_t ladder={nt_ladder}: n_ion(1)={conv_nt_ion1}, infid1(n=10)={conv_infid1_at_10}, Nt1(n=20)={conv_nt1_at_20}")

    # Photon-step dn_bar convergence at wr=7.0, ng=0.25, N_t=26
    b_prod_25 = solve_bare_transmon(ej, ec, ng=0.25, n_cut=n_cut, n_levels=26)
    dn_ladder = [0.5, 0.2, 0.1, 0.05]
    dn_ion1 = []
    for dn in dn_ladder:
        nb_g = np.arange(0.0, 40.0 + 1e-9, dn)
        tr = run_floquet_sweep(b_prod_25.evals_ghz, b_prod_25.n_op_eig, g, 7.0, nb_g, n_steps=128, sample_stride=4, n_track=14)
        det = detect_branch_crossings(nb_g, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 1, b_prod_25.evals_ghz)
        dn_ion1.append(det["n_ion_nt"])
    print(f"  dn_bar ladder={dn_ladder}: n_ion(1)={dn_ion1}")

    print("[3/5] Comparing Full Cosine vs. Matched Duffing at wr = 7.0, 6.4, and 4.3 GHz...")
    n_t_prod = 26
    nbar_grid = np.linspace(0.0, 80.0, 801)  # dn_bar = 0.1
    evals_duff, n_op_duff = build_duffing_model(w01, alpha, n01, n_levels=n_t_prod)

    case_freqs = [7.0, 6.4, 4.3]
    case_ngs = [0.0, 0.25, 0.5]
    case_results = {}

    for wr in case_freqs:
        delta = w01 - wr
        ncrit_bare = (delta ** 2) / (4.0 * g ** 2)
        ncrit_01 = (delta ** 2) / (4.0 * g01 ** 2)
        tr_duff = run_floquet_sweep(evals_duff, n_op_duff, g, wr, nbar_grid, n_steps=128, sample_stride=4, n_track=14)
        det_duff_0 = detect_branch_crossings(nbar_grid, tr_duff["quasi_ghz"], tr_duff["p_avg"], tr_duff["nt_avg"], wr, 0, evals_duff)
        det_duff_1 = detect_branch_crossings(nbar_grid, tr_duff["quasi_ghz"], tr_duff["p_avg"], tr_duff["nt_avg"], wr, 1, evals_duff)

        cos_by_ng = {}
        for ng in case_ngs:
            b = solve_bare_transmon(ej, ec, ng=ng, n_cut=n_cut, n_levels=n_t_prod)
            tr_c = run_floquet_sweep(b.evals_ghz, b.n_op_eig, g, wr, nbar_grid, n_steps=128, sample_stride=4, n_track=16)
            det_0 = detect_branch_crossings(nbar_grid, tr_c["quasi_ghz"], tr_c["p_avg"], tr_c["nt_avg"], wr, 0, b.evals_ghz)
            det_1 = detect_branch_crossings(nbar_grid, tr_c["quasi_ghz"], tr_c["p_avg"], tr_c["nt_avg"], wr, 1, b.evals_ghz)
            cos_by_ng[ng] = {"tracked": tr_c, "det0": det_0, "det1": det_1, "bare_evals": b.evals_ghz}
            print(
                f"  wr={wr:.1f} GHz (ncrit_01={ncrit_01:.1f}, ncrit_g={ncrit_bare:.1f}), ng={ng:.2f}: "
                f"Cosine n_ion(0)={det_0['n_ion_nt']:.1f} (hit={det_0['hit_nt']}), "
                f"n_ion(1)={det_1['n_ion_nt']:.1f} (hit={det_1['hit_nt']})"
            )
        print(
            f"  wr={wr:.1f} GHz Duffing: n_ion(0)={det_duff_0['n_ion_nt']:.1f} (hit={det_duff_0['hit_nt']}), "
            f"n_ion(1)={det_duff_1['n_ion_nt']:.1f} (hit={det_duff_1['hit_nt']})"
        )
        case_results[wr] = {
            "ncrit_bare": ncrit_bare,
            "ncrit_01": ncrit_01,
            "duffing": {"tracked": tr_duff, "det0": det_duff_0, "det1": det_duff_1},
            "cosine": cos_by_ng,
        }

    print("[4/5] Sweeping full offset-charge dependence n_g in [0, 0.5] at wr = 7.0 GHz (51 n_g points)...")
    ng_dense_7 = np.linspace(0.0, 0.5, 51)
    nbar_7_dense = np.linspace(0.0, 65.0, 326)  # dn_bar = 0.2
    n_ion_0_vs_ng = np.empty(len(ng_dense_7), dtype=np.float64)
    n_ion_1_vs_ng = np.empty(len(ng_dense_7), dtype=np.float64)
    n_p3_0_vs_ng = np.empty(len(ng_dense_7), dtype=np.float64)
    n_p3_1_vs_ng = np.empty(len(ng_dense_7), dtype=np.float64)
    nt0_map_7 = np.empty((len(ng_dense_7), len(nbar_7_dense)), dtype=np.float64)
    nt1_map_7 = np.empty((len(ng_dense_7), len(nbar_7_dense)), dtype=np.float64)
    infid0_map_7 = np.empty((len(ng_dense_7), len(nbar_7_dense)), dtype=np.float64)
    infid1_map_7 = np.empty((len(ng_dense_7), len(nbar_7_dense)), dtype=np.float64)

    for i_ng, ng in enumerate(ng_dense_7):
        b = solve_bare_transmon(ej, ec, ng=float(ng), n_cut=n_cut, n_levels=n_t_prod)
        tr = run_floquet_sweep(b.evals_ghz, b.n_op_eig, g, 7.0, nbar_7_dense, n_steps=128, sample_stride=4, n_track=14)
        det0 = detect_branch_crossings(nbar_7_dense, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 0, b.evals_ghz)
        det1 = detect_branch_crossings(nbar_7_dense, tr["quasi_ghz"], tr["p_avg"], tr["nt_avg"], 7.0, 1, b.evals_ghz)
        n_ion_0_vs_ng[i_ng] = det0["n_ion_nt"]
        n_ion_1_vs_ng[i_ng] = det1["n_ion_nt"]
        n_p3_0_vs_ng[i_ng] = det0["n_ion_p3"]
        n_p3_1_vs_ng[i_ng] = det1["n_ion_p3"]
        nt0_map_7[i_ng] = tr["nt_avg"][:, 0]
        nt1_map_7[i_ng] = tr["nt_avg"][:, 1]
        infid0_map_7[i_ng] = 1.0 - tr["p_avg"][:, 0, 0]
        infid1_map_7[i_ng] = 1.0 - tr["p_avg"][:, 1, 1]

    print(
        f"  wr=7.0 GHz across n_g in [0, 0.5]: "
        f"n_ion(0) in [{np.min(n_ion_0_vs_ng):.1f}, {np.max(n_ion_0_vs_ng):.1f}], "
        f"n_ion(1) in [{np.min(n_ion_1_vs_ng):.1f}, {np.max(n_ion_1_vs_ng):.1f}]"
    )

    print("[5/5] Persisting Stage 2 results to HDF5...")
    with h5py.File(out_h5, "w") as f:
        f.attrs["ej_ghz"] = ej
        f.attrs["ec_ghz"] = ec
        f.attrs["g_ghz"] = g
        f.attrs["g01_ghz"] = g01
        f.attrs["w01_ghz"] = w01
        f.attrs["alpha_ghz"] = alpha
        f.attrs["n_cut"] = n_cut
        f.attrs["n_t_prod"] = n_t_prod
        f.attrs["chi_pt_full_7ghz_ghz"] = chi_pt_full
        f.attrs["chi_floquet_slope_7ghz_ghz"] = chi_floq_slope
        f.attrs["chi_pt_rel_err"] = chi_pt_rel_err
        f.attrs["chi_rwa_7ghz_ghz"] = chi_rwa_7

        grp_v = f.create_group("verification")
        grp_v.create_dataset("step_ladder", data=np.array(step_ladder, dtype=np.int64))
        grp_v.create_dataset("step_u_errs_vs_ode", data=np.array(step_u_errs))
        grp_v.create_dataset("step_quasi_errs_vs_ode_ghz", data=np.array(step_q_errs))
        grp_v.create_dataset("nt_ladder", data=np.array(nt_ladder, dtype=np.int64))
        grp_v.create_dataset("conv_nt_ion1", data=np.array(conv_nt_ion1))
        grp_v.create_dataset("conv_infid1_at_10", data=np.array(conv_infid1_at_10))
        grp_v.create_dataset("conv_nt1_at_20", data=np.array(conv_nt1_at_20))
        grp_v.create_dataset("dn_ladder", data=np.array(dn_ladder))
        grp_v.create_dataset("dn_ion1", data=np.array(dn_ion1))

        grp_c = f.create_group("cases")
        grp_c.create_dataset("nbar_grid", data=nbar_grid)
        for wr, cres in case_results.items():
            g_wr = grp_c.create_group(f"wr_{wr:.1f}GHz")
            g_wr.attrs["omega_r_ghz"] = wr
            g_wr.attrs["ncrit_bare"] = cres["ncrit_bare"]
            g_wr.attrs["ncrit_01"] = cres["ncrit_01"]

            gd = g_wr.create_group("duffing")
            gd.create_dataset("quasi_ghz", data=cres["duffing"]["tracked"]["quasi_ghz"])
            gd.create_dataset("nt_avg", data=cres["duffing"]["tracked"]["nt_avg"])
            gd.create_dataset("p_avg_01", data=cres["duffing"]["tracked"]["p_avg"][:, :2, :])
            gd.attrs["n_ion_0"] = cres["duffing"]["det0"]["n_ion_nt"]
            gd.attrs["n_ion_1"] = cres["duffing"]["det1"]["n_ion_nt"]

            for ng, cng in cres["cosine"].items():
                gn = g_wr.create_group(f"cosine_ng_{ng:.2f}")
                gn.attrs["ng"] = ng
                gn.attrs["n_ion_0"] = cng["det0"]["n_ion_nt"]
                gn.attrs["n_ion_1"] = cng["det1"]["n_ion_nt"]
                gn.attrs["n_p3_0"] = cng["det0"]["n_ion_p3"]
                gn.attrs["n_p3_1"] = cng["det1"]["n_ion_p3"]
                gn.attrs["crossings_0_json"] = json.dumps(cng["det0"]["crossings"])
                gn.attrs["crossings_1_json"] = json.dumps(cng["det1"]["crossings"])
                gn.create_dataset("quasi_ghz", data=cng["tracked"]["quasi_ghz"])
                gn.create_dataset("nt_avg", data=cng["tracked"]["nt_avg"])
                gn.create_dataset("p_avg_01", data=cng["tracked"]["p_avg"][:, :2, :])

        grp_ng = f.create_group("wr7_ng_sweep")
        grp_ng.create_dataset("ng_grid", data=ng_dense_7)
        grp_ng.create_dataset("nbar_grid", data=nbar_7_dense)
        grp_ng.create_dataset("n_ion_0", data=n_ion_0_vs_ng)
        grp_ng.create_dataset("n_ion_1", data=n_ion_1_vs_ng)
        grp_ng.create_dataset("n_p3_0", data=n_p3_0_vs_ng)
        grp_ng.create_dataset("n_p3_1", data=n_p3_1_vs_ng)
        grp_ng.create_dataset("nt0_map", data=nt0_map_7)
        grp_ng.create_dataset("nt1_map", data=nt1_map_7)
        grp_ng.create_dataset("infid0_map", data=infid0_map_7)
        grp_ng.create_dataset("infid1_map", data=infid1_map_7)

    # Print compact diagnostic summary of crossings for wr=7.0, 6.4, 4.3
    out_summary = {
        "ode_max_q_err_128_ghz": step_q_errs[2],
        "chi_pt_rel_err": chi_pt_rel_err,
        "conv_nt_ion1": conv_nt_ion1,
        "conv_infid1_at_10": conv_infid1_at_10,
        "dn_ion1": dn_ion1,
        "wr7_ng_range_n_ion_0": [float(np.min(n_ion_0_vs_ng)), float(np.max(n_ion_0_vs_ng))],
        "wr7_ng_range_n_ion_1": [float(np.min(n_ion_1_vs_ng)), float(np.max(n_ion_1_vs_ng))],
        "wr7_ng_worst_ng_1": float(ng_dense_7[int(np.argmin(n_ion_1_vs_ng))]),
        "wr7_ng_worst_ng_0": float(ng_dense_7[int(np.argmin(n_ion_0_vs_ng))]),
        "wr7_ng0_crossings_1": case_results[7.0]["cosine"][0.0]["det1"]["crossings"][:5],
        "wr7_ng025_crossings_1": case_results[7.0]["cosine"][0.25]["det1"]["crossings"][:5],
        "wr7_ng05_crossings_1": case_results[7.0]["cosine"][0.5]["det1"]["crossings"][:5],
        "wr64_ng0_crossings_1": case_results[6.4]["cosine"][0.0]["det1"]["crossings"][:5],
        "wr43_ng0_crossings_1": case_results[4.3]["cosine"][0.0]["det1"]["crossings"][:5],
    }
    print(json.dumps(out_summary, indent=2))


if __name__ == "__main__":
    main()
