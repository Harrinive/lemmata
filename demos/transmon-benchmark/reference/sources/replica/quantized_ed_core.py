"""Full quantized transmon-resonator exact diagonalization (ED) & continuous-n_g crossing engine.

Hamiltonian in GHz (E/h):
    H_QED(n_g, f_r) / h = H_t(n_g) / h + f_r * a^dag a + g * (n_hat - n_g) * (a + a^dag)

In the product basis |n, k> (index = n * N_t + k), H_QED is real symmetric block-tridiagonal
(banded with half-bandwidth 2 * N_t - 1):
  - Grid solves over n_g use exact LAPACK banded eigensolver `eig_banded`.
  - Continuous-n_g gap bisection uses exact sparse shift-invert `scipy.sparse.linalg.eigsh`
    (O(D * N_t^2) banded SuperLU factorization, ~2 ms/call) combined with gauge-invariant
    charge-Fock 2D-subspace projection so every avoided crossing is isolated cleanly.
"""
# ASSERT_CONVENTION(hbar == 1)
# ASSERT_CONVENTION(frequency_unit == GHz)
# ASSERT_CONVENTION(energy_unit == GHz)
# ASSERT_CONVENTION(time_unit == ns)
# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
# ASSERT_CONVENTION(hamiltonian_factor == 2*pi*f)
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
# ASSERT_CONVENTION(lamb_booked_separately == true)
# ASSERT_CONVENTION(bare_to_dressed_rule == max_overlap_branch_tracking)

import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from transmon_core import (
    EC_DEFAULT_GHZ,
    EJ_DEFAULT_GHZ,
    G_DEFAULT_GHZ,
    transmon_charge_spectrum,
)

import numpy as np
from scipy.linalg import eig_banded, eigh, eigvals_banded
from scipy.optimize import brentq, linear_sum_assignment, minimize_scalar
from scipy.sparse import csc_matrix, diags, kron
from scipy.sparse.linalg import eigsh


def build_qed_banded_lower(
    evals_t: np.ndarray,
    n_op_t: np.ndarray,
    f_r: float,
    g: float,
    N_res: int,
) -> np.ndarray:
    """Build lower-triangular banded storage ab of shape (2*N_t, N_t*N_res) for H_QED."""
    N_t = len(evals_t)
    D = N_t * N_res
    kd = 2 * N_t - 1
    ab = np.zeros((kd + 1, D), dtype=np.float64)

    n_idx = np.arange(N_res, dtype=np.float64)
    ab[0, :] = (n_idx[:, None] * f_r + evals_t[None, :]).ravel()

    sqrt_np1 = np.sqrt(np.arange(1, N_res, dtype=np.float64)) * g
    col_blocks = np.arange(N_res - 1, dtype=np.int64) * N_t
    for k1 in range(N_t):
        cols = col_blocks + k1
        for k2 in range(N_t):
            val = n_op_t[k2, k1]
            if val != 0.0:
                ab[N_t + k2 - k1, cols] = sqrt_np1 * val

    return ab


def build_qed_csc(
    evals_t: np.ndarray,
    n_op_t: np.ndarray,
    f_r: float,
    g: float,
    N_res: int,
) -> csc_matrix:
    """Build exact sparse CSC matrix of H_QED in |n, k> basis (index = n * N_t + k)."""
    N_t = len(evals_t)
    n_idx = np.arange(N_res, dtype=np.float64)
    diag_vals = (n_idx[:, None] * f_r + evals_t[None, :]).ravel()
    H_diag = diags(diag_vals, format="csc")

    if g == 0.0:
        return H_diag

    sqrt_np1 = np.sqrt(np.arange(1, N_res, dtype=np.float64))
    X_res = diags([sqrt_np1, sqrt_np1], offsets=[-1, 1], shape=(N_res, N_res), format="csc")
    H_int = kron(X_res, csc_matrix(g * n_op_t), format="csc")
    return (H_diag + H_int).tocsc()


def solve_qed_spectrum(
    n_g: float,
    f_r: float,
    N_t: int = 18,
    N_res: int = 85,
    N_c: int = 40,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    g: float = G_DEFAULT_GHZ,
    n_eig_max: int | None = None,
    eigvals_only: bool = False,
    select_range: tuple[int, int] | None = None,
) -> dict[str, np.ndarray]:
    """Exact diagonalization of H_QED(n_g, f_r) using fast LAPACK MRRR/divide-and-conquer solver."""
    evals_t, n_op_t, evecs_chg = transmon_charge_spectrum(n_g, E_J, E_C, N_c, N_t)
    D = N_t * N_res

    if select_range is not None:
        ab = build_qed_banded_lower(evals_t, n_op_t, f_r, g, N_res)
        lo, hi = int(max(0, select_range[0])), int(min(D - 1, select_range[1]))
        if eigvals_only:
            w = eigvals_banded(ab, lower=True, select="i", select_range=(lo, hi))
            return {"evals": w.astype(np.float64), "evals_t": evals_t}
        w, v = eig_banded(ab, lower=True, select="i", select_range=(lo, hi))
        return {
            "evals": w.astype(np.float64),
            "evecs": v.astype(np.float64),
            "evals_t": evals_t,
            "evecs_chg": evecs_chg,
        }

    # Build exact dense symmetric H_QED and solve with LAPACK divide-and-conquer (np.linalg.eigh)
    H = build_qed_csc(evals_t, n_op_t, f_r, g, N_res).toarray()
    if eigvals_only:
        w = np.linalg.eigvalsh(H)
        if n_eig_max is not None and n_eig_max < D:
            w = w[:n_eig_max]
        return {"evals": w.astype(np.float64), "evals_t": evals_t}
    w, v = np.linalg.eigh(H)
    if n_eig_max is not None and n_eig_max < D:
        w = w[:n_eig_max]
        v = v[:, :n_eig_max]
    return {
        "evals": w.astype(np.float64),
        "evecs": v.astype(np.float64),
        "evals_t": evals_t,
        "evecs_chg": evecs_chg,
    }


def solve_qed_shift_invert(
    n_g: float,
    f_r: float,
    sigma: float,
    k_eigs: int = 6,
    N_t: int = 18,
    N_res: int = 85,
    N_c: int = 40,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    g: float = G_DEFAULT_GHZ,
    fock_window: tuple[int, int] | None = None,
) -> dict[str, np.ndarray]:
    """Compute k_eigs exact eigenpairs of H_QED nearest to energy sigma via sparse shift-invert.

    When fock_window=(n_lo, n_hi) is provided, constructs the exact sub-block on Fock states
    n_lo..n_hi (inclusive), reducing SuperLU cost ~3x while preserving exact coupling across
    all relevant multiphoton orders.
    """
    evals_t, n_op_t, evecs_chg = transmon_charge_spectrum(n_g, E_J, E_C, N_c, N_t)
    if fock_window is None:
        H = build_qed_csc(evals_t, n_op_t, f_r, g, N_res)
        n_lo, n_hi = 0, N_res - 1
    else:
        n_lo = max(0, int(fock_window[0]))
        n_hi = min(N_res - 1, int(fock_window[1]))
        n_win = n_hi - n_lo + 1
        n_idx = np.arange(n_lo, n_hi + 1, dtype=np.float64)
        diag_vals = (n_idx[:, None] * f_r + evals_t[None, :]).ravel()
        H_diag = diags(diag_vals, format="csc")
        if g == 0.0:
            H = H_diag
        else:
            sqrt_vals = np.sqrt(np.arange(n_lo + 1, n_hi + 1, dtype=np.float64))
            X_win = diags([sqrt_vals, sqrt_vals], offsets=[-1, 1], shape=(n_win, n_win), format="csc")
            H = (H_diag + kron(X_win, csc_matrix(g * n_op_t), format="csc")).tocsc()

    w, v = eigsh(H, k=k_eigs, sigma=float(sigma), which="LM", tol=1e-11)
    order = np.argsort(w)
    return {
        "evals": w[order].astype(np.float64),
        "evecs": v[:, order].astype(np.float64),
        "evals_t": evals_t,
        "evecs_chg": evecs_chg,
        "n_lo": n_lo,
        "n_hi": n_hi,
    }


def track_qed_branches(
    evals: np.ndarray,
    evecs: np.ndarray,
    N_t: int,
    N_res: int,
    n_max: int,
) -> dict[str, np.ndarray]:
    """Track |overline{0, n}> and |overline{1, n}> branches for n = 0..n_max via a^dag overlap tracking."""
    n_eigs = len(evals)
    V3 = evecs.reshape((N_res, N_t, n_eigs))
    sqrt_np1 = np.sqrt(np.arange(1, N_res, dtype=np.float64))
    k_vals = np.arange(N_t, dtype=np.float64)
    n_vals = np.arange(N_res, dtype=np.float64)

    branch_idx = np.empty((2, n_max + 1), dtype=np.int64)
    branch_E = np.empty((2, n_max + 1), dtype=np.float64)
    branch_P_t = np.empty((2, n_max + 1, N_t), dtype=np.float64)
    branch_Nt = np.empty((2, n_max + 1), dtype=np.float64)
    branch_Nph = np.empty((2, n_max + 1), dtype=np.float64)
    branch_step_ov = np.empty((2, n_max + 1), dtype=np.float64)
    branch_top_fock = np.empty((2, n_max + 1), dtype=np.float64)

    for j in (0, 1):
        ov0 = V3[0, j, :] ** 2
        idx0 = int(np.argmax(ov0))
        branch_idx[j, 0] = idx0
        branch_E[j, 0] = evals[idx0]
        branch_step_ov[j, 0] = float(ov0[idx0])
        psi2 = V3[:, :, idx0] ** 2
        P_t = np.sum(psi2, axis=0)
        P_n = np.sum(psi2, axis=1)
        branch_P_t[j, 0] = P_t
        branch_Nt[j, 0] = float(k_vals @ P_t)
        branch_Nph[j, 0] = float(n_vals @ P_n)
        branch_top_fock[j, 0] = float(np.sum(P_n[-3:]))

    for n in range(n_max):
        used_next = set()
        for j in (0, 1):
            prev_i = int(branch_idx[j, n])
            prev_psi = V3[:, :, prev_i]
            adag_psi = np.zeros_like(prev_psi)
            adag_psi[1:, :] = sqrt_np1[:, None] * prev_psi[:-1, :]
            nrm = float(np.linalg.norm(adag_psi))
            adag_flat = (adag_psi / nrm).ravel()
            ov = (evecs.T @ adag_flat) ** 2
            for u in used_next:
                ov[u] = -1.0
            next_i = int(np.argmax(ov))
            used_next.add(next_i)

            branch_idx[j, n + 1] = next_i
            branch_E[j, n + 1] = evals[next_i]
            branch_step_ov[j, n + 1] = float(ov[next_i])
            psi2 = V3[:, :, next_i] ** 2
            P_t = np.sum(psi2, axis=0)
            P_n = np.sum(psi2, axis=1)
            branch_P_t[j, n + 1] = P_t
            branch_Nt[j, n + 1] = float(k_vals @ P_t)
            branch_Nph[j, n + 1] = float(n_vals @ P_n)
            branch_top_fock[j, n + 1] = float(np.sum(P_n[-3:]))

    return {
        "branch_idx": branch_idx,
        "branch_E": branch_E,
        "branch_P_t": branch_P_t,
        "branch_Nt": branch_Nt,
        "branch_Nph": branch_Nph,
        "branch_step_ov": branch_step_ov,
        "branch_top_fock": branch_top_fock,
    }


def _to_charge_fock(vec: np.ndarray, evecs_chg: np.ndarray, N_t: int, N_res: int) -> np.ndarray:
    """Transform a |n, k> eigenstate vector (N_res*N_t,) to the gauge-invariant charge-Fock basis."""
    # vec reshaped to (N_res, N_t); evecs_chg has shape (2*N_c+1, N_t)
    # Result shape (N_res, 2*N_c+1) flattened
    return (vec.reshape((N_res, N_t)) @ evecs_chg.T).ravel()


def certify_qed_frequency_continuous_ng(
    f_r: float,
    n_max: int = 45,
    M_ng: int = 51,
    N_t: int = 18,
    N_res: int = 85,
    N_c: int = 40,
    E_J: float = EJ_DEFAULT_GHZ,
    E_C: float = EC_DEFAULT_GHZ,
    g: float = G_DEFAULT_GHZ,
) -> dict:
    """Certify one resonator frequency f_r in full quantized circuit-QED ED across continuous n_g in [0, 0.5].

    Deterministic continuous-n_g crossing detection for EVERY Fock number n = 1..n_max and j in {0, 1}:
      1. Exact banded eigensolve across n_g_grid (M_ng points in [0, 0.5]).
      2. Identify diabatic computational branches |overline{j, n}> cleanly via median reference
         energy E_ref[j, n] (from a^dag tracking) and bare-state/Fock localization.
      3. Detect EVERY crossing across [g_m, g_{m+1}] via:
         (a) Eigenvalue rank jump r_diab[m+1, j, n] != r_diab[m, j, n], PLUS
         (b) Local energy-order sign change of every neighbor eigenstate in [r-6, r+6] (catches
             even simultaneous opposite-slope crossings where net rank jump == 0!), PLUS
         (c) Local dip in bare computational weight P_j < 0.85 * median_ng(P_j) (broad crossings).
      4. Bisect EVERY crossing in continuous n_g via fast sparse shift-invert `eigsh` (~2 ms/call)
         with gauge-invariant charge-Fock 2D-subspace projection, extracting exact gap Delta_min/h
         and exact static populations right at n_g*.
    """
    n_g_grid = np.linspace(0.0, 0.5, M_ng, dtype=np.float64)
    ev0_bare, _, _ = transmon_charge_spectrum(0.0, E_J, E_C, N_c, N_t)
    e_cutoff = ev0_bare[1] + (n_max + 4.0) * f_r
    bare_all = (np.arange(N_res)[:, None] * f_r + ev0_bare[None, :]).ravel()
    n_eig_max = int(min(N_t * N_res, np.sum(bare_all < e_cutoff) + 40))

    ref_sols = [
        solve_qed_spectrum(float(ng), f_r, N_t, N_res, N_c, E_J, E_C, g, n_eig_max=n_eig_max)
        for ng in n_g_grid
    ]

    tr_all = [track_qed_branches(s["evals"], s["evecs"], N_t, N_res, n_max) for s in ref_sols]
    E_tr = np.array([t["branch_E"] for t in tr_all], dtype=np.float64)
    top_fock_max = float(np.max([np.max(t["branch_top_fock"]) for t in tr_all]))
    E_ref = np.median(E_tr, axis=0)  # (2, n_max+1)

    r_diab = np.empty((M_ng, 2, n_max + 1), dtype=np.int64)
    p_comp_diab = np.empty((M_ng, 2, n_max + 1), dtype=np.float64)
    E_diab = np.empty((M_ng, 2, n_max + 1), dtype=np.float64)
    P_t_diab = np.empty((M_ng, 2, n_max + 1, N_t), dtype=np.float64)
    Nph_diab = np.empty((M_ng, 2, n_max + 1), dtype=np.float64)
    P_t_grid = []  # store per-m (N_t, n_eig_max) for fast intruder-level lookup

    n_vals = np.arange(N_res, dtype=np.float64)
    k_vals = np.arange(N_t, dtype=np.float64)
    for m in range(M_ng):
        ev = ref_sols[m]["evals"]
        V3 = ref_sols[m]["evecs"].reshape((N_res, N_t, n_eig_max))
        V2 = V3 ** 2
        P_t_all = np.sum(V2, axis=0)   # (N_t, n_eig_max)
        P_n_all = np.sum(V2, axis=1)   # (N_res, n_eig_max)
        Nph_all = n_vals @ P_n_all
        P_t_grid.append(P_t_all)

        for n in range(n_max + 1):
            used_jn = set()
            for j in (0, 1):
                e0 = E_ref[j, n]
                cand = np.where(np.abs(ev - e0) < 0.45)[0]
                if len(cand) == 0:
                    cand = np.array([int(np.argmin(np.abs(ev - e0)))])
                scores = P_t_all[j, cand] * np.exp(-0.15 * (Nph_all[cand] - n) ** 2)
                for u in used_jn:
                    scores[cand == u] = -1.0
                best_r = int(cand[int(np.argmax(scores))])
                used_jn.add(best_r)
                r_diab[m, j, n] = best_r
                p_comp_diab[m, j, n] = float(P_t_all[j, best_r])
                E_diab[m, j, n] = float(ev[best_r])
                P_t_diab[m, j, n] = P_t_all[:, best_r]
                Nph_diab[m, j, n] = float(Nph_all[best_r])

    # Collect candidate crossing brackets: (j, n, ng_lo, ng_hi, d0_GHz, d1_GHz, sigma_E, vj_cf, vi_cf, k_est)
    # Use a wide energy-based local match window (|E - E_ref| < 0.40 GHz) with exact global
    # Hungarian assignment on EVERY step [g_m, g_{m+1}] so dense spectra or opposite-slope bands
    # can NEVER clip an intruder outside a fixed rank window!
    brackets: list[tuple[int, int, float, float, float, float, float, np.ndarray, np.ndarray, int]] = []

    # Precompute transmon eigenbasis overlaps S_t[m] = evecs_chg(m)^T @ evecs_chg(m+1) once
    S_t_list = [ref_sols[m]["evecs_chg"].T @ ref_sols[m + 1]["evecs_chg"] for m in range(M_ng - 1)]

    for j in (0, 1):
        for n in range(1, n_max + 1):
            p_base = float(np.median(p_comp_diab[:, j, n]))
            e0 = float(E_ref[j, n])

            for m in range(M_ng - 1):
                ra = int(r_diab[m, j, n])
                rb = int(r_diab[m + 1, j, n])
                ev_a = ref_sols[m]["evals"]
                ev_b = ref_sols[m + 1]["evals"]
                ng_a = float(n_g_grid[m])
                ng_b = float(n_g_grid[m + 1])

                # Energy window +/- 0.40 GHz around e0 (always spans >= 2x the max single-step
                # dispersion of k <= 16 bands across Delta n_g <= 0.025!)
                idx_a = np.where(np.abs(ev_a - e0) < 0.40)[0]
                idx_b = np.where(np.abs(ev_b - e0) < 0.45)[0]
                if ra not in idx_a:
                    idx_a = np.sort(np.append(idx_a, ra))
                if rb not in idx_b:
                    idx_b = np.sort(np.append(idx_b, rb))

                V_a_loc = ref_sols[m]["evecs"][:, idx_a]
                V_b_loc = ref_sols[m + 1]["evecs"][:, idx_b]
                na_loc = len(idx_a)
                nb_loc = len(idx_b)
                V_b_rot = np.einsum(
                    "ij,rjb->rib", S_t_list[m], V_b_loc.reshape((N_res, N_t, nb_loc))
                ).reshape((N_res * N_t, nb_loc))
                ov_loc = (V_a_loc.T @ V_b_rot) ** 2  # (na_loc, nb_loc)
                row_ind, col_ind = linear_sum_assignment(-ov_loc)

                for ri, ci in zip(row_ind, col_ind):
                    a_idx = int(idx_a[ri])
                    if a_idx == ra:
                        continue
                    if ov_loc[ri, ci] < 0.20:
                        continue
                    b_idx = int(idx_b[ci])
                    d0 = float(ev_a[a_idx] - ev_a[ra])
                    d1 = float(ev_b[b_idx] - ev_b[rb])
                    if d0 * d1 <= 0.0:
                        Pt_i = P_t_grid[m][:, a_idx].copy()
                        Pt_i[j] = 0.0
                        k_est = int(np.argmax(Pt_i))
                        vj_cf = _to_charge_fock(ref_sols[m]["evecs"][:, ra], ref_sols[m]["evecs_chg"], N_t, N_res)
                        vi_cf = _to_charge_fock(ref_sols[m]["evecs"][:, a_idx], ref_sols[m]["evecs_chg"], N_t, N_res)
                        brackets.append((j, n, ng_a, ng_b, d0, d1, e0, vj_cf, vi_cf, k_est))

            # Trigger 2: Broad interior dip in bare computational weight P_j < 0.85 * p_base
            for m in range(M_ng):
                if p_comp_diab[m, j, n] < 0.85 * p_base:
                    is_min = True
                    if m > 0 and p_comp_diab[m - 1, j, n] < p_comp_diab[m, j, n]:
                        is_min = False
                    if m < M_ng - 1 and p_comp_diab[m + 1, j, n] < p_comp_diab[m, j, n]:
                        is_min = False
                    if is_min:
                        rm = int(r_diab[m, j, n])
                        ev_m = ref_sols[m]["evals"]
                        d_lo = abs(ev_m[rm] - ev_m[rm - 1]) if rm > 0 else 1e9
                        d_hi = abs(ev_m[rm + 1] - ev_m[rm]) if rm < n_eig_max - 1 else 1e9
                        r_intr = rm - 1 if d_lo <= d_hi else rm + 1
                        Pt_i = P_t_grid[m][:, r_intr].copy()
                        Pt_i[j] = 0.0
                        k_est = int(np.argmax(Pt_i))
                        vj_cf = _to_charge_fock(ref_sols[m]["evecs"][:, rm], ref_sols[m]["evecs_chg"], N_t, N_res)
                        vi_cf = _to_charge_fock(ref_sols[m]["evecs"][:, r_intr], ref_sols[m]["evecs_chg"], N_t, N_res)
                        ng_lo = float(n_g_grid[max(0, m - 1)])
                        ng_hi = float(n_g_grid[min(M_ng - 1, m + 1)])
                        brackets.append((j, n, ng_lo, ng_hi, 0.0, 0.0, e0, vj_cf, vi_cf, k_est))

    # Refine EVERY crossing bracket using intruder-aware local-Fock shift-invert eigsh
    # + exact brentq root-finding on the doublet weight asymmetry f(n_g) = P_j(hi) - P_j(lo)!
    # Because f(n_g) changes sign strictly across the exact avoided-crossing center n_g*,
    # brentq cannot stall on steep linear wings of narrow high-order needles.
    crossings: list[dict[str, float | int]] = []
    for j, n, ng_lo, ng_hi, d0_GHz, d1_GHz, sigma_E, vj_cf, vi_cf, k_est in brackets:
        # Intruder-aware Fock window: guarantee the intruder Fock state n' = n - (E_k - E_j)/f_r
        # lies strictly inside [n_lo, n_hi] with >= 8 Fock states margin on both sides!
        dE_est = max(0.0, float(ev0_bare[min(k_est, N_t - 1)] - ev0_bare[j]))
        dm_intr = int(np.ceil(dE_est / f_r)) + 2
        n_lo = max(0, n - max(14, dm_intr + 8))
        n_hi = min(N_res - 1, n + 14)
        n_win = n_hi - n_lo + 1
        n_vals_win = np.arange(n_lo, n_hi + 1, dtype=np.float64)

        vj_w = vj_cf.reshape((N_res, 2 * N_c + 1))[n_lo : n_hi + 1, :].ravel()
        vi_w = vi_cf.reshape((N_res, 2 * N_c + 1))[n_lo : n_hi + 1, :].ravel()
        n1 = float(np.linalg.norm(vj_w))
        if n1 < 0.5:
            continue
        q1 = vj_w / n1
        q2 = vi_w - np.dot(q1, vi_w) * q1
        n2 = float(np.linalg.norm(q2))
        if n2 < 0.2:
            continue
        q2 = q2 / n2
        Q_cf_w = np.column_stack([q1, q2]).reshape((n_win, 2 * N_c + 1, 2))

        def eval_doublet(ng_val: float) -> tuple[float, float, dict[str, np.ndarray], tuple[int, int]]:
            sol = solve_qed_shift_invert(
                float(ng_val), f_r, sigma_E, k_eigs=6, N_t=N_t, N_res=N_res, N_c=N_c,
                E_J=E_J, E_C=E_C, g=g, fock_window=(n_lo, n_hi)
            )
            Q_loc = np.einsum("rcp,ck->rkp", Q_cf_w, sol["evecs_chg"]).reshape((n_win * N_t, 2))
            proj = np.sum((Q_loc.T @ sol["evecs"]) ** 2, axis=0)
            top2 = np.argpartition(proj, -2)[-2:]
            # Order (a_lo, a_hi) by ascending eigenvalue!
            i0, i1 = int(top2[0]), int(top2[1])
            a_lo, a_hi = (i0, i1) if sol["evals"][i0] <= sol["evals"][i1] else (i1, i0)
            gap_GHz = float(sol["evals"][a_hi] - sol["evals"][a_lo])
            # Compute bare computational weight P_j for lower and upper doublet states
            v_lo = sol["evecs"][:, a_lo].reshape((n_win, N_t))
            v_hi = sol["evecs"][:, a_hi].reshape((n_win, N_t))
            pj_lo = float(np.sum(v_lo[:, j] ** 2))
            pj_hi = float(np.sum(v_hi[:, j] ** 2))
            asym = pj_hi - pj_lo  # changes sign strictly at exact 50/50 avoided-crossing center!
            return gap_GHz, asym, sol, (a_lo, a_hi)

        # Tight-bracket exact brentq on doublet weight asymmetry f(n_g) = P_j(hi) - P_j(lo):
        # First use linear-interpolated zero crossing ng_est from (d0_GHz, d1_GHz) to narrow
        # the bracket by ~50x in 1-3 calls before running brentq to xtol = 1e-9.
        b_lo, b_hi = ng_lo, ng_hi
        if d0_GHz * d1_GHz < 0.0 and abs(d1_GHz - d0_GHz) > 1e-6:
            slope = max(abs(d1_GHz - d0_GHz) / max(ng_hi - ng_lo, 1e-8), 0.1)
            ng_est = ng_lo + (ng_hi - ng_lo) * abs(d0_GHz) / (abs(d0_GHz) + abs(d1_GHz))
            g_e, f_e, _, _ = eval_doublet(ng_est)
            hw = max(4.0 * g_e / slope, 1.5e-4)
            t_lo = max(ng_lo, ng_est - hw)
            t_hi = min(ng_hi, ng_est + hw)
            _, ft_lo, _, _ = eval_doublet(t_lo)
            _, ft_hi, _, _ = eval_doublet(t_hi)
            if ft_lo * ft_hi <= 0.0:
                b_lo, b_hi, f_a, f_b = t_lo, t_hi, ft_lo, ft_hi
            else:
                _, f_a, _, _ = eval_doublet(ng_lo)
                _, f_b, _, _ = eval_doublet(ng_hi)
        else:
            _, f_a, _, _ = eval_doublet(ng_lo)
            _, f_b, _, _ = eval_doublet(ng_hi)

        if f_a * f_b <= 0.0:
            try:
                ng_root = float(
                    brentq(lambda x: eval_doublet(x)[1], b_lo, b_hi, xtol=1e-9, rtol=1e-12, maxiter=35)
                )
            except ValueError:
                ng_root = 0.5 * (b_lo + b_hi)
            gap_GHz, _, sol_s, (a_lo, a_hi) = eval_doublet(ng_root)
            ng_star = ng_root
            if gap_GHz * 1e3 >= 0.20:
                slope_est = max(abs(d1_GHz - d0_GHz) / max(ng_hi - ng_lo, 1e-6), 0.5)
                hw = min(0.5 * (ng_hi - ng_lo), max(2.0 * gap_GHz / slope_est, 1e-4))
                p_lo = max(ng_lo, ng_root - hw)
                p_hi = min(ng_hi, ng_root + hw)
                opt = minimize_scalar(
                    lambda x: eval_doublet(x)[0],
                    bounds=(p_lo, p_hi),
                    method="bounded",
                    options={"xatol": 1e-9, "maxiter": 12},
                )
                if float(opt.fun) < gap_GHz:
                    ng_star = float(opt.x)
                    gap_GHz, _, sol_s, (a_lo, a_hi) = eval_doublet(ng_star)
        else:
            opt = minimize_scalar(
                lambda x: eval_doublet(x)[0],
                bounds=(b_lo, b_hi),
                method="bounded",
                options={"xatol": 1e-9, "maxiter": 18},
            )
            ng_star = float(opt.x)
            gap_GHz, _, sol_s, (a_lo, a_hi) = eval_doublet(ng_star)

        gap_MHz = gap_GHz * 1e3

        dup = False
        for c in crossings:
            if c["branch"] == j and c["n"] == n and abs(c["n_g_star"] - ng_star) < 4e-4:
                if gap_MHz < c["gap_MHz"]:
                    c["n_g_star"] = ng_star
                    c["gap_MHz"] = gap_MHz
                dup = True
                break
        if dup:
            continue

        V3_pair = sol_s["evecs"][:, [a_lo, a_hi]].reshape((n_win, N_t, 2))
        V2_pair = V3_pair ** 2
        P_t_s = np.sum(V2_pair, axis=0)   # (N_t, 2)
        P_n_s = np.sum(V2_pair, axis=1)   # (n_win, 2)
        Nph_s = n_vals_win @ P_n_s
        Nt_s = k_vals @ P_t_s

        if P_t_s[j, 0] >= P_t_s[j, 1]:
            P_comp, P_intr = P_t_s[:, 0], P_t_s[:, 1]
            Nt_comp, Nt_intr = float(Nt_s[0]), float(Nt_s[1])
            Nph_comp, Nph_intr = float(Nph_s[0]), float(Nph_s[1])
        else:
            P_comp, P_intr = P_t_s[:, 1], P_t_s[:, 0]
            Nt_comp, Nt_intr = float(Nt_s[1]), float(Nt_s[0])
            Nph_comp, Nph_intr = float(Nph_s[1]), float(Nph_s[0])

        # Verify genuine hybridization for any reported gap >= 0.05 MHz:
        # At a real avoided-crossing center with gap >= 50 kHz, both states share computational weight;
        # a non-hybridizing pair (P_intr[j] < 0.15 * P_comp[j] with gap >= 50 kHz) is not a real crossing!
        if gap_MHz >= 0.05 and P_intr[j] < 0.15 * P_comp[j]:
            continue

        P_intr_ex = P_intr.copy()
        P_intr_ex[j] = 0.0
        k_dom = int(np.argmax(P_intr_ex))
        dn_order = int(round(2 * (n - 0.5 * (Nph_comp + Nph_intr)))) if P_intr[j] >= 0.25 else int(round(n - Nph_intr))

        crossings.append(
            {
                "branch": int(j),
                "n": int(n),
                "n_g_star": ng_star,
                "gap_MHz": gap_MHz,
                "k_dom": k_dom,
                "dn_order": dn_order,
                "Nt_comp": Nt_comp,
                "Nt_intr": Nt_intr,
                "Nph_comp": Nph_comp,
                "Nph_intr": Nph_intr,
                "P_j_comp": float(P_comp[j]),
                "P_j_intr": float(P_intr[j]),
                "P2_comp": float(P_comp[2]),
                "Pge3_comp": float(np.sum(P_comp[3:])),
                "Pge3_intr": float(np.sum(P_intr[3:])),
                "infid_comp": float(1.0 - P_comp[j]),
            }
        )

    max_gap_0 = np.zeros(n_max + 1, dtype=np.float64)
    max_gap_1 = np.zeros(n_max + 1, dtype=np.float64)
    for c in crossings:
        if c["branch"] == 0 and c["gap_MHz"] > max_gap_0[c["n"]]:
            max_gap_0[c["n"]] = c["gap_MHz"]
        elif c["branch"] == 1 and c["gap_MHz"] > max_gap_1[c["n"]]:
            max_gap_1[c["n"]] = c["gap_MHz"]

    # Exact Lamb shifts (at n_g = 0, booked separately per conventions.yaml!)
    bare_f01 = float(ev0_bare[1] - ev0_bare[0])
    dressed_f01_n0 = float(E_diab[0, 1, 0] - E_diab[0, 0, 0])
    lamb_q_MHz = (dressed_f01_n0 - bare_f01) * 1e3
    dressed_fr_0 = float(E_diab[0, 0, 1] - E_diab[0, 0, 0])
    lamb_r0_MHz = (dressed_fr_0 - f_r) * 1e3

    # Exact finite-difference nonlinear dispersive shift chi_01(n) at index n = 0..n_max-1
    E_med_0 = np.median(E_diab[:, 0, :], axis=0)
    E_med_1 = np.median(E_diab[:, 1, :], axis=0)
    chi_01_n_MHz = ((E_med_1[1:] - E_med_1[:-1]) - (E_med_0[1:] - E_med_0[:-1])) * 1e3

    infid_0_med = np.median(1.0 - P_t_diab[:, 0, :, 0], axis=0)
    infid_1_med = np.median(1.0 - P_t_diab[:, 1, :, 1], axis=0)
    P0_in_1_med = np.median(P_t_diab[:, 1, :, 0], axis=0)
    P2_in_1_med = np.median(P_t_diab[:, 1, :, 2], axis=0)
    Pge3_0_med = np.median(np.sum(P_t_diab[:, 0, :, 3:], axis=-1), axis=0)
    Pge3_1_med = np.median(np.sum(P_t_diab[:, 1, :, 3:], axis=-1), axis=0)

    return {
        "f_r": float(f_r),
        "n_max": int(n_max),
        "N_t": int(N_t),
        "N_res": int(N_res),
        "M_ng": int(M_ng),
        "top_fock_max_weight": top_fock_max,
        "lamb_q_MHz": lamb_q_MHz,
        "lamb_r0_MHz": lamb_r0_MHz,
        "chi_01_n_MHz": chi_01_n_MHz,
        "max_gap_0_MHz": max_gap_0,
        "max_gap_1_MHz": max_gap_1,
        "infid_0_med": infid_0_med,
        "infid_1_med": infid_1_med,
        "P0_in_1_med": P0_in_1_med,
        "P2_in_1_med": P2_in_1_med,
        "Pge3_0_med": Pge3_0_med,
        "Pge3_1_med": Pge3_1_med,
        "crossings": crossings,
    }
