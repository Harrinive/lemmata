"""Photon-addition branches of the static transmon and resonator (Dumas et al., Eq. 5)."""
from pathlib import Path
import sys

import numpy as np
from scipy.linalg import eigh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sources/method"))
from banded_quantized import build_dense_quantized_fast
from transmon_physics import resolve_charge_coupling_ghz

# ASSERT_CONVENTION(bare_to_dressed_rule == "max_overlap_branch_tracking")
# ASSERT_CONVENTION(hamiltonian_factor == "2*pi*f")
COUPLINGS = (0.1, resolve_charge_coupling_ghz(0.1, "transition_01")[0])


def ladder(fr, g, ng, levels=14, photons=74, steps=56):
    """Return N_t, N_r, energies and normalized addition strengths, indexed by seed and step."""
    h, _ = build_dense_quantized_fast(ng, fr, g, n_t=levels, n_phot=photons)
    energy, u = eigh(h, overwrite_a=True, driver="evd", check_finite=False)
    # Basis order is photon then transmon. Reserve each eigenstate across all rungs.
    raised = np.sqrt(np.arange(1, photons)).repeat(levels)
    addition = u[levels:].T @ (raised[:, None] * u[:-levels])
    addition **= 2
    indices = np.empty((levels, steps + 1), dtype=int)
    available = np.ones(len(u), dtype=bool)
    strength = np.empty_like(indices, dtype=float)
    for n in range(steps + 1):
        for j in range(levels):
            scores = u[j]**2 if n == 0 else addition[:, indices[j, n-1]]
            winner = np.argmax(np.where(available, scores, -1.))
            indices[j, n] = winner
            strength[j, n] = scores[winner] / scores.sum()
            available[winner] = False
    probabilities = (u[:, indices]**2).reshape(photons, levels, levels, steps + 1)
    nt = np.einsum("mkjn,k->jn", probabilities, np.arange(levels))
    nr = np.einsum("mkjn,m->jn", probabilities, np.arange(photons))
    return nt, nr, energy[indices], strength


def onset(nt, nr):
    """Minimum observed occupation above the excitation threshold on each logical branch."""
    hit = nt[:2] >= np.array([[2.], [3.]])
    return np.min(np.where(hit, nr[:2], np.inf), axis=1)
