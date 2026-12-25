"""Pure, high-precision computational physics verification invariants.

Tailored for quantum circuits and superconducting-qubit simulations (transmon,
fluxonium, coupled resonators, Floquet-Lindblad dynamics, dispersive readout).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

import numpy as np
from lemmata_core.models import InvariantResult
from lemmata_core.runs import HealthStatus
from pydantic import BaseModel
from scipy.linalg import eigvalsh
from scipy.optimize import linear_sum_assignment


class PitfallFinding(BaseModel):
    """One static diagnostic for a known superconducting-qubit / scqubits pitfall."""

    rule_id: str
    severity: Literal["error", "warning"] = "error"
    file: str | None = None
    line: int | None = None
    snippet: str = ""
    message: str
    suggestion: str = ""


class LatexNumberFinding(BaseModel):
    """One suspicious hardcoded number in LaTeX prose lacking provenance."""

    value: str
    numeric_value: float | None = None
    line: int
    context: str
    matched_bound_key: str | None = None
    message: str


def _iter_numeric_arrays(obj: Any, prefix: str = "value") -> list[tuple[str, np.ndarray]]:
    """Recursively extract numeric numpy arrays/scalars from nested containers."""
    extracted: list[tuple[str, np.ndarray]] = []
    if obj is None or isinstance(obj, (str, bytes, bool)):
        return extracted
    if isinstance(obj, np.ndarray):
        if np.issubdtype(obj.dtype, np.number):
            extracted.append((prefix, obj))
        return extracted
    if isinstance(obj, (int, float, complex, np.number)):
        extracted.append((prefix, np.asarray(obj)))
        return extracted
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            label = f"{prefix}.{k}" if prefix else str(k)
            extracted.extend(_iter_numeric_arrays(v, label))
        return extracted
    if isinstance(obj, Sequence):
        # Try converting homogeneous numeric sequence directly first.
        try:
            arr = np.asarray(obj)
            if arr.dtype != object and np.issubdtype(arr.dtype, np.number):
                extracted.append((prefix, arr))
                return extracted
        except (TypeError, ValueError):
            pass
        for idx, item in enumerate(obj):
            extracted.extend(_iter_numeric_arrays(item, f"{prefix}[{idx}]"))
        return extracted
    return extracted


def check_no_nan_inf(
    arrays: Mapping[str, Any] | Sequence[Any] | np.ndarray | float | complex,
    *,
    name: str = "no_nan_inf",
) -> InvariantResult:
    """Verify that no array or scalar contains NaN or Inf (handles complex arrays)."""
    extracted = _iter_numeric_arrays(arrays, prefix="" if isinstance(arrays, Mapping) else "array")
    total_bad = 0
    offenders: list[str] = []

    for label, arr in extracted:
        nan_count = int(np.sum(np.isnan(arr)))
        inf_count = int(np.sum(np.isinf(arr)))
        bad = nan_count + inf_count
        if bad > 0:
            total_bad += bad
            offenders.append(f"{label or 'array'} (nan={nan_count}, inf={inf_count})")

    passed = total_bad == 0
    if passed:
        msg = f"All {len(extracted)} numeric array(s)/value(s) are finite."
    else:
        msg = f"Detected {total_bad} non-finite entries in: {', '.join(offenders)}."
    return InvariantResult(
        name=name,
        passed=passed,
        status=HealthStatus.PASS if passed else HealthStatus.FAIL,
        measured=float(total_bad),
        tolerance=0.0,
        observations=sum(int(arr.size) for _, arr in extracted),
        message=msg,
    )


def _as_square_matrix(
    matrix: np.ndarray | Sequence[Sequence[Any]],
) -> tuple[np.ndarray | None, str | None]:
    """Validate and coerce input into a finite 2D square complex/float numpy matrix."""
    arr = np.asarray(matrix)
    if arr.ndim != 2 or arr.shape[0] != arr.shape[1] or arr.shape[0] == 0:
        return None, f"Expected non-empty square 2D matrix, got shape {arr.shape}."
    if not np.issubdtype(arr.dtype, np.number):
        return None, f"Expected numeric matrix dtype, got {arr.dtype}."
    if np.any(np.isnan(arr)) or np.any(np.isinf(arr)):
        return None, "Matrix contains NaN or Inf values."
    return arr, None


def check_hermiticity(
    matrix: np.ndarray | Sequence[Sequence[Any]],
    atol: float = 1e-10,
    *,
    name: str = "hermiticity",
) -> InvariantResult:
    """Verify Hermiticity: max(|H - H^dagger|) <= atol."""
    arr, err = _as_square_matrix(matrix)
    if err is not None or arr is None:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=None,
            tolerance=atol,
            message=err or "Invalid matrix.",
        )
    diff = float(np.max(np.abs(arr - arr.conj().T)))
    passed = diff <= atol
    return InvariantResult(
        name=name,
        passed=passed,
        status=HealthStatus.PASS if passed else HealthStatus.FAIL,
        measured=diff,
        observations=int(arr.size),
        tolerance=atol,
        message=(
            f"max|H - H†| = {diff:.3e} <= {atol:.3e}"
            if passed
            else f"Hermiticity violated: max|H - H†| = {diff:.3e} > {atol:.3e}"
        ),
    )


def check_unitarity(
    matrix: np.ndarray | Sequence[Sequence[Any]],
    atol: float = 1e-10,
    *,
    name: str = "unitarity",
) -> InvariantResult:
    """Verify unitarity: max(|U^dagger U - I|, |U U^dagger - I|) <= atol."""
    arr, err = _as_square_matrix(matrix)
    if err is not None or arr is None:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=None,
            tolerance=atol,
            message=err or "Invalid matrix.",
        )
    eye = np.eye(arr.shape[0], dtype=arr.dtype)
    left_err = float(np.max(np.abs(arr.conj().T @ arr - eye)))
    right_err = float(np.max(np.abs(arr @ arr.conj().T - eye)))
    max_err = max(left_err, right_err)
    passed = max_err <= atol
    return InvariantResult(
        name=name,
        passed=passed,
        status=HealthStatus.PASS if passed else HealthStatus.FAIL,
        measured=max_err,
        observations=int(arr.size),
        tolerance=atol,
        message=(
            f"max(|U†U - I|, |UU† - I|) = {max_err:.3e} <= {atol:.3e}"
            if passed
            else f"Unitarity violated: max(|U†U - I|, |UU† - I|) = {max_err:.3e} > {atol:.3e}"
        ),
    )


def check_density_matrix(
    rho: np.ndarray | Sequence[Sequence[Any]],
    atol: float = 1e-10,
    *,
    name: str = "density_matrix",
) -> InvariantResult:
    """Verify physical density matrix: Hermitian, Tr(rho) == 1, PSD (min eig >= -atol)."""
    arr, err = _as_square_matrix(rho)
    if err is not None or arr is None:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=None,
            tolerance=atol,
            message=err or "Invalid density matrix.",
        )

    herm_err = float(np.max(np.abs(arr - arr.conj().T)))
    trace_val = complex(np.trace(arr))
    trace_err = float(abs(trace_val - 1.0))

    rho_herm = 0.5 * (arr + arr.conj().T)
    eigs = eigvalsh(rho_herm)
    min_eig = float(np.min(eigs))
    neg_violation = max(0.0, -min_eig)
    purity = float(np.real(np.trace(rho_herm @ rho_herm)))

    failures: list[str] = []
    if herm_err > atol:
        failures.append(f"non-Hermitian (max|rho - rho†|={herm_err:.3e})")
    if trace_err > atol:
        failures.append(f"|Tr(rho) - 1|={trace_err:.3e} (Tr={trace_val:.6g})")
    if min_eig < -atol:
        failures.append(f"negative eigenvalue min_eig={min_eig:.3e} < -{atol:.3e}")

    worst = max(herm_err, trace_err, neg_violation)
    passed = len(failures) == 0
    if passed:
        msg = (
            f"Valid density matrix (herm_err={herm_err:.2e}, |Tr-1|={trace_err:.2e}, "
            f"min_eig={min_eig:.2e}, purity={purity:.6f})."
        )
    else:
        msg = f"Invalid density matrix: {'; '.join(failures)}."
    return InvariantResult(
        name=name,
        passed=passed,
        status=HealthStatus.PASS if passed else HealthStatus.FAIL,
        measured=worst,
        observations=int(arr.size),
        tolerance=atol,
        message=msg,
    )


_LABELED_PARAM_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)$"
)
_PAIRED_LADDER_CUTOFF_KEYS = frozenset(
    {"cutoffs", "cutoff", "params", "resolutions", "grid", "steps", "levels"}
)


def is_paired_ladder_dict(obj: Any) -> bool:
    """Return True iff `obj` is a 2-key paired-list convergence dict like `{'cutoffs': [...], 'values': [...]}`."""
    if not isinstance(obj, Mapping) or len(obj) != 2:
        return False
    lowered = {str(k).strip().lower(): k for k in obj}
    if "values" not in lowered:
        return False
    other_keys = [k for k in lowered if k != "values"]
    return len(other_keys) == 1 and other_keys[0] in _PAIRED_LADDER_CUTOFF_KEYS


def _extract_paired_ladder_items(
    obj: Mapping[Any, Any],
) -> tuple[list[tuple[Any, Any]] | None, str | None]:
    """Normalize `{'cutoffs': [c1, c2, ...], 'values': [v1, v2, ...]}` into `[(c1, v1), ...]`."""
    lowered = {str(k).strip().lower(): k for k in obj}
    values_key = lowered["values"]
    cutoff_key_norm = next(k for k in lowered if k != "values")
    cutoff_key = lowered[cutoff_key_norm]
    raw_cutoffs = obj[cutoff_key]
    raw_values = obj[values_key]

    if isinstance(raw_cutoffs, (str, bytes)) or isinstance(raw_values, (str, bytes)):
        return None, (
            f"Convergence ladder dict with '{cutoff_key}'/'{values_key}' requires numeric sequences, "
            "not strings."
        )
    if not isinstance(raw_cutoffs, (Sequence, np.ndarray)) or not isinstance(
        raw_values, (Sequence, np.ndarray)
    ):
        return None, (
            f"Convergence ladder dict with '{cutoff_key}'/'{values_key}' requires equal-length "
            "sequences of length >= 2 (e.g. {cutoff: value} or {'cutoffs': [c1, c2], 'values': [v1, v2]})."
        )
    cutoffs_list = list(raw_cutoffs)
    values_list = list(raw_values)
    if len(cutoffs_list) != len(values_list) or len(cutoffs_list) < 2:
        return None, (
            f"Convergence ladder dict with '{cutoff_key}'/'{values_key}' requires equal-length "
            f"sequences of length >= 2 (got len({cutoff_key})={len(cutoffs_list)}, "
            f"len({values_key})={len(values_list)})."
        )
    return list(zip(cutoffs_list, values_list, strict=True)), None


def _is_ladder_pair(elem: Any) -> bool:
    """Return True when `elem` represents a `(param, value)` pair (tuple or JSON 2-list)."""
    if isinstance(elem, tuple) and len(elem) == 2:
        return True
    if isinstance(elem, list) and len(elem) == 2:
        key, val = elem
        if isinstance(key, str):
            return True
        if isinstance(key, (int, float, np.number)) and not isinstance(key, bool):
            return isinstance(
                val, (int, float, complex, np.number, list, tuple, np.ndarray)
            ) and not isinstance(val, bool)
    return False


def _extract_numeric_ladder_keys(keys: Sequence[Any]) -> list[float] | None:
    """Extract numeric sort keys from raw numbers, numeric strings, or uniform `name=num` keys."""
    numeric_keys: list[float] = []
    all_plain_numeric = True
    for k in keys:
        if isinstance(k, bool):
            all_plain_numeric = False
            break
        try:
            numeric_keys.append(float(k))
        except (TypeError, ValueError):
            all_plain_numeric = False
            break
    if all_plain_numeric:
        return numeric_keys

    # Support uniform labeled cutoff keys such as `N_cut=60`, `N_cut=80`.
    prefixes: set[str] = set()
    labeled_nums: list[float] = []
    for k in keys:
        if not isinstance(k, str):
            return None
        match = _LABELED_PARAM_RE.match(k.strip())
        if not match:
            return None
        prefixes.add(match.group(1))
        labeled_nums.append(float(match.group(2)))
    if len(prefixes) == 1 and labeled_nums:
        return labeled_nums
    return None


def _order_ladder_points(
    values_by_param: Mapping[Any, Any] | Sequence[Any] | np.ndarray,
    *,
    decreasing_step: bool | None = None,
) -> list[tuple[Any, Any]]:
    """Order convergence ladder points from coarsest to finest."""
    if isinstance(values_by_param, Mapping):
        items = list(values_by_param.items())
    elif isinstance(values_by_param, (str, bytes)):
        return []
    elif isinstance(values_by_param, np.ndarray):
        if values_by_param.ndim == 0:
            return []
        items = [(idx, val) for idx, val in enumerate(values_by_param)]
    else:
        raw_seq = list(values_by_param)
        if raw_seq and all(_is_ladder_pair(elem) for elem in raw_seq):
            items = [(elem[0], elem[1]) for elem in raw_seq]
        else:
            items = [(idx, val) for idx, val in enumerate(raw_seq)]

    if len(items) < 2:
        return items

    # Attempt numeric key extraction for smart coarse->fine ordering.
    numeric_keys = _extract_numeric_ladder_keys([k for k, _ in items])
    if numeric_keys is None:
        return items

    if decreasing_step is True:
        return [pair for _, pair in sorted(zip(numeric_keys, items, strict=True), key=lambda t: -t[0])]
    if decreasing_step is False:
        return [pair for _, pair in sorted(zip(numeric_keys, items, strict=True), key=lambda t: t[0])]

    # Auto mode: preserve strictly monotonic insertion order (supports both N_cut increasing
    # and dt -> dt/2 decreasing naturally); sort ascending if unordered.
    strictly_inc = all(numeric_keys[i] < numeric_keys[i + 1] for i in range(len(numeric_keys) - 1))
    strictly_dec = all(numeric_keys[i] > numeric_keys[i + 1] for i in range(len(numeric_keys) - 1))
    if strictly_inc or strictly_dec:
        return items
    return [pair for _, pair in sorted(zip(numeric_keys, items, strict=True), key=lambda t: t[0])]


def check_convergence_ladder(
    values_by_param: Mapping[Any, Any] | Sequence[Any] | np.ndarray,
    tol: float,
    relative: bool = False,
    *,
    decreasing_step: bool | None = None,
    name: str = "convergence_ladder",
) -> InvariantResult:
    """Check convergence across a parameter ladder (e.g. N_cut or dt -> dt/2).

    Measures the delta between the two finest points on the actual figure of merit
    (supports real/complex scalars and NumPy arrays). Also accepts paired-list dicts
    `{"cutoffs": [c1, c2, ...], "values": [v1, v2, ...]}` and normalizes them into
    `{cutoff: value}` pairs.
    """
    if is_paired_ladder_dict(values_by_param):
        assert isinstance(values_by_param, Mapping)
        paired_items, schema_err = _extract_paired_ladder_items(values_by_param)
        if schema_err is not None or paired_items is None:
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=schema_err or "Invalid paired convergence ladder dict.",
            )
        values_by_param = paired_items

    ordered = _order_ladder_points(values_by_param, decreasing_step=decreasing_step)
    numeric_keys = _extract_numeric_ladder_keys([key for key, _ in ordered])
    keys = numeric_keys if numeric_keys is not None else [str(key) for key, _ in ordered]
    if len(set(keys)) != len(keys):
        return InvariantResult(name=name, passed=False, status=HealthStatus.FAIL,
                               tolerance=tol, message="Convergence requires distinct effective resolutions.")
    if len(ordered) < 2:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=None,
            tolerance=tol,
            message="Convergence ladder requires at least 2 parameter points.",
        )

    arrays: list[tuple[Any, np.ndarray]] = []
    for param, val in ordered:
        try:
            arr = np.asarray(val)
        except (TypeError, ValueError) as exc:
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=f"Invalid numeric value at ladder parameter {param!r}: {exc}",
            )
        if arr.size == 0:
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=f"Empty array at ladder parameter {param!r}.",
            )
        if not np.issubdtype(arr.dtype, np.number):
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=f"Non-numeric value at ladder parameter {param!r}.",
            )
        arr = arr.astype(
            np.complex128 if np.issubdtype(arr.dtype, np.complexfloating) else np.float64,
            copy=False,
        )
        if np.any(np.isnan(arr)) or np.any(np.isinf(arr)):
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=f"NaN/Inf encountered at ladder parameter {param!r}.",
            )
        arrays.append((param, arr))

    step_deltas: list[float] = []
    for i in range(len(arrays) - 1):
        _, a_prev = arrays[i]
        _, a_curr = arrays[i + 1]
        if a_prev.shape != a_curr.shape:
            return InvariantResult(
                name=name,
                passed=False,
                status=HealthStatus.FAIL,
                measured=None,
                tolerance=tol,
                message=f"Shape mismatch across ladder steps: {a_prev.shape} vs {a_curr.shape}.",
            )
        raw_delta = float(np.max(np.abs(a_curr - a_prev)))
        if relative:
            denom = float(np.max(np.abs(a_curr)))
            delta = raw_delta / max(denom, 1e-15)
        else:
            delta = raw_delta
        step_deltas.append(delta)

    measured = step_deltas[-1]
    p_prev, p_fine = arrays[-2][0], arrays[-1][0]
    mode = "rel" if relative else "abs"
    passed = measured <= tol
    delta_trace = ", ".join(f"{d:.3e}" for d in step_deltas)
    msg = (
        f"Converged ({mode} delta {p_prev} -> {p_fine} = {measured:.3e} <= {tol:.3e}; "
        f"step deltas=[{delta_trace}])."
        if passed
        else f"Not converged ({mode} delta {p_prev} -> {p_fine} = {measured:.3e} > {tol:.3e}; "
        f"step deltas=[{delta_trace}])."
    )
    return InvariantResult(
        name=name,
        passed=passed,
        status=HealthStatus.PASS if passed else HealthStatus.FAIL,
        measured=measured,
        tolerance=tol,
        observations=len(arrays),
        message=msg,
    )


def match_branches(
    eigvecs_a: np.ndarray | Sequence[Sequence[Any]],
    eigvecs_b: np.ndarray | Sequence[Sequence[Any]],
) -> dict[str, Any]:
    """Compute squared-overlap matrix |<psi_a_i | psi_b_j>|^2 and optimal branch assignment.

    Eigenvectors are expected as columns (standard `numpy.linalg.eigh` / `scipy.linalg.eigh`
    convention): shape `(dim, n_states)`.
    """
    a = np.asarray(eigvecs_a, dtype=np.complex128)
    b = np.asarray(eigvecs_b, dtype=np.complex128)
    if a.ndim == 1:
        a = a[:, np.newaxis]
    if b.ndim == 1:
        b = b[:, np.newaxis]
    if a.ndim != 2 or b.ndim != 2 or a.shape != b.shape or a.shape[0] == 0:
        raise ValueError(f"Expected matching 2D eigenvector matrices, got {a.shape} and {b.shape}.")
    if np.any(~np.isfinite(a)) or np.any(~np.isfinite(b)):
        raise ValueError("Eigenvector matrices contain NaN or Inf values.")

    norms_a = np.linalg.norm(a, axis=0)
    norms_b = np.linalg.norm(b, axis=0)
    if np.any(norms_a == 0.0) or np.any(norms_b == 0.0):
        raise ValueError("Zero-norm eigenvector encountered.")
    a_unit = a / norms_a[np.newaxis, :]
    b_unit = b / norms_b[np.newaxis, :]

    overlap = np.abs(a_unit.conj().T @ b_unit) ** 2
    row_ind, col_ind = linear_sum_assignment(-overlap)
    permutation = [int(c) for c in col_ind]
    swaps = [
        (int(r), int(c), float(overlap[r, c]))
        for r, c in zip(row_ind, col_ind, strict=True)
        if r != c
    ]
    diag_overlaps = [float(overlap[i, i]) for i in range(overlap.shape[0])]
    matched_overlaps = [float(overlap[r, c]) for r, c in zip(row_ind, col_ind, strict=True)]
    return {
        "overlap_matrix": overlap,
        "permutation": permutation,
        "swaps": swaps,
        "diag_overlaps": diag_overlaps,
        "matched_overlaps": matched_overlaps,
    }


def check_branch_overlap(
    eigvecs_a: np.ndarray | Sequence[Sequence[Any]],
    eigvecs_b: np.ndarray | Sequence[Sequence[Any]],
    min_overlap: float = 0.9,
    *,
    name: str = "branch_overlap",
) -> InvariantResult:
    """Flag avoided-crossing branch swaps or low state overlap across parameter steps.

    Columns of `eigvecs_a` and `eigvecs_b` represent eigenstates ordered by naive energy
    at adjacent parameter points. Fails if optimal overlap matching detects branch swaps
    (indicating naive energy ordering crossed an avoided crossing) or if any diagonal
    overlap falls below `min_overlap`.
    """
    try:
        info = match_branches(eigvecs_a, eigvecs_b)
    except ValueError as exc:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=None,
            tolerance=min_overlap,
            message=str(exc),
        )

    swaps: list[tuple[int, int, float]] = info["swaps"]
    min_diag = min(info["diag_overlaps"])
    min_matched = min(info["matched_overlaps"])

    if swaps:
        swap_desc = ", ".join(f"{r}->{c} (|<a|b>|^2={ov:.4f})" for r, c, ov in swaps)
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=min_diag,
            observations=len(info["diag_overlaps"]),
            tolerance=min_overlap,
            message=(
                f"Avoided-crossing branch swap detected under naive energy ordering: "
                f"{swap_desc}; min_diag_overlap={min_diag:.4f}, "
                f"min_matched_overlap={min_matched:.4f}. Use overlap-based branch tracking."
            ),
        )

    if min_diag < min_overlap:
        return InvariantResult(
            name=name,
            passed=False,
            status=HealthStatus.FAIL,
            measured=min_diag,
            observations=len(info["diag_overlaps"]),
            tolerance=min_overlap,
            message=(
                f"Low eigenstate overlap without swap: min_diag_overlap={min_diag:.4f} "
                f"< min_overlap={min_overlap:.4f} (possible strong hybridization or step too coarse)."
            ),
        )

    return InvariantResult(
        name=name,
        passed=True,
        status=HealthStatus.PASS,
        measured=min_diag,
        observations=len(info["diag_overlaps"]),
        tolerance=min_overlap,
        message=f"Branch ordering consistent: min_diag_overlap={min_diag:.4f} >= {min_overlap:.4f}.",
    )


# --- Static physics pitfall detectors ---

_CHI_GROUND_INDEX_RE = re.compile(
    r"""
    (?:
        \bchi(?:_[A-Za-z0-9]+)?
        | \[\s*['"]chi['"][^\]]*\]
    )
    \s*\[[^\]]*(?:,\s*|\.\.\.\s*,\s*|^)0\s*\]
    """,
    re.VERBOSE,
)

_CHI_ZERO_ASSERT_RE = re.compile(
    r"(?:==\s*0(?:\.0)?\b|(?:all|is)close\s*\([^)]*,\s*0(?:\.0)?|ASSERT_CONVENTION)",
    re.IGNORECASE,
)

_SUMMED_SINGLE_QUBIT_CHI_RE = re.compile(
    r"""
    (?:
        \bchi(?:_[A-Za-z0-9]+|\d+)\b\s*\+\s*\bchi(?:_[A-Za-z0-9]+|\d+)\b
        | \[\s*['"]chi['"][^\]]*\](?:\[[^\]]*\])?\s*\+\s*(?:[A-Za-z_]\w*\s*)?\[\s*['"]chi['"][^\]]*\]
    )
    """,
    re.VERBOSE,
)

_BARE_PLUS_CHI_RE = re.compile(
    r"\b(?:f_?r?_?bare|bare_?freq|omega_?r?_?bare|bare_?evals)\b[^#\n]*\+\s*[^#\n]*\bchi(?:_[A-Za-z0-9]+|\d+)?\b",
    re.IGNORECASE,
)


def check_scqubits_chi_pitfalls(
    source_text: str,
    *,
    file: str | None = None,
) -> list[PitfallFinding]:
    """Detect common scqubits dispersive-shift and Lamb-shift pitfalls in Python source.

    Checks:
    1. Treating `chi[..., 0]` as a physical dispersive shift (in scqubits, `chi[..., 0] == 0`
       by definition; the ground-state Lamb shift is booked separately in `lamb`).
    2. Summing single-qubit `chi_1 + chi_2` for multi-qubit `|11>` targets instead of using
       dressed `target_freq` directly.
    3. Adding `chi` to a bare resonator frequency without accounting for `lamb`.
    """
    findings: list[PitfallFinding] = []
    code_only_text = "\n".join(line.split("#", 1)[0] for line in source_text.splitlines())
    has_lamb_anywhere = bool(re.search(r"\blamb(?:_[A-Za-z0-9]+|\d+)?\b", code_only_text))

    for lineno, raw_line in enumerate(source_text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        code_part = raw_line.split("#", 1)[0]

        if _CHI_GROUND_INDEX_RE.search(code_part) and not _CHI_ZERO_ASSERT_RE.search(code_part):
            findings.append(
                PitfallFinding(
                    rule_id="scqubits_chi_ground_zero",
                    severity="error",
                    file=file,
                    line=lineno,
                    snippet=stripped,
                    message=(
                        "Indexed `chi[..., 0]` as a physical shift: in scqubits, "
                        "`chi[..., 0] == 0` by definition (dispersive shift is relative to |0>)."
                    ),
                    suggestion=(
                        "Use `chi[..., 1]` (or higher state index) for state-dependent dispersive "
                        "shift and `ps['lamb', q, r]` for the ground-state Lamb shift."
                    ),
                )
            )

        if _SUMMED_SINGLE_QUBIT_CHI_RE.search(code_part):
            findings.append(
                PitfallFinding(
                    rule_id="scqubits_summed_single_qubit_chi",
                    severity="error",
                    file=file,
                    line=lineno,
                    snippet=stripped,
                    message=(
                        "Summing single-qubit dispersive shifts (`chi_1 + chi_2`) does not "
                        "capture multi-qubit ZZ/hybridization for `|11>` targets."
                    ),
                    suggestion=(
                        "Compute the dressed multi-qubit transition frequency directly via "
                        "`target_freq` for the exact `(init, final)` bare state tuple."
                    ),
                )
            )

        if (
            _BARE_PLUS_CHI_RE.search(code_part)
            and not re.search(r"\blamb\b", code_part)
            and not has_lamb_anywhere
        ):
            findings.append(
                PitfallFinding(
                    rule_id="scqubits_bare_dressed_missing_lamb",
                    severity="warning",
                    file=file,
                    line=lineno,
                    snippet=stripped,
                    message=(
                        "Adding `chi` to a bare resonator frequency without `lamb` misses the "
                        "ground-state Lamb shift."
                    ),
                    suggestion=(
                        "Include `ps['lamb', q, r]` when comparing dressed vs. bare resonator "
                        "frequencies."
                    ),
                )
            )

    return findings


# --- LaTeX provenance / hardcoded number audit ---

_LATEX_SAFE_MACROS_RE = re.compile(
    r"\\(?:ckvalue|ckfigure|cktable|label|ref|eqref|pageref|cite[a-z]*|autocite|parencite|"
    r"textcite|includegraphics|input|include|begin|end|vspace|hspace|setcounter|addtocounter|"
    r"documentclass|usepackage|color|definecolor|bibliographystyle|bibliography|addbibresource|"
    r"url|href)\s*(?:\[[^\]]*\])?\s*\{[^}]*\}"
)

_LATEX_LAYOUT_ARG_RE = re.compile(
    r"\b(?:width|height|scale|angle|trim|margin|left|right|top|bottom|linewidth|textwidth|"
    r"columnwidth|baselineskip)\s*=\s*[-+]?\d+(?:\.\d+)?(?:\s*(?:\\[A-Za-z]+|pt|mm|cm|in|em|ex|bp))?",
    re.IGNORECASE,
)

_LATEX_DIMEN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:pt|mm|cm|in|em|ex|bp|sp|px)\b")

_LATEX_EQUATION_EXP_OR_SUB_RE = re.compile(r"[_^]\s*(?:\{[^{}]*\}|[0-9])")

_PROVENANCE_TAG_RE = re.compile(r"\[run:[A-Za-z0-9_.:/#-]+\]")

_SCIENTIFIC_NUMBER_RE = re.compile(
    r"""
    (?<![A-Za-z0-9_\\])
    (
        # Decimal or scientific notation (e.g. 4.32, 0.9985, 1.2e-4, 3.5 \times 10^{-3})
        [-+]?\d+\.\d+(?:[eE][-+]?\d+)?(?:\s*\\times\s*10\^\{?[-+]?\d+\}?)?
        | [-+]?\d+[eE][-+]?\d+
        | [-+]?\d+\s*\\times\s*10\^\{?[-+]?\d+\}?
        # Integer immediately paired with percentage or physics units
        | [-+]?\d+\s*(?:\\%|%(?!\S)|~?(?:THz|GHz|MHz|kHz|Hz|TeV|GeV|MeV|keV|meV|ueV|eV|fs|ps|ns|us|ms|s|mK|K|mT|T|Pa|J|W|mV|V|mA|A|dBm|dB|rad|deg)\b)
    )
    """,
    re.VERBOSE,
)

_SI_MACRO_NUMBER_RE = re.compile(
    r"\\(?:SI|qty|num)\s*(?:\[[^\]]*\])?\s*\{\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*\}"
)


def _strip_latex_comment(line: str) -> str:
    """Remove unescaped LaTeX `%` comments from a line."""
    i = 0
    while i < len(line):
        if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
            return line[:i]
        i += 1
    return line


def _parse_latex_numeric(raw: str) -> float | None:
    """Parse a matched LaTeX numeric literal into a Python float."""
    cleaned = raw.strip()
    cleaned = re.sub(
        r"\s*(?:\\%|%|~?(?:THz|GHz|MHz|kHz|Hz|TeV|GeV|MeV|keV|meV|ueV|eV|fs|ps|ns|us|ms|s|mK|K|mT|T|Pa|J|W|mV|V|mA|A|dBm|dB|rad|deg))$",
        "",
        cleaned,
    )
    times_match = re.match(
        r"^([-+]?\d+(?:\.\d+)?)\s*\\times\s*10\^\{?([-+]?\d+)\}?$",
        cleaned,
    )
    if times_match:
        return float(times_match.group(1)) * (10.0 ** int(times_match.group(2)))
    try:
        return float(cleaned)
    except ValueError:
        return None


def _match_bound_value(
    val: float | None,
    raw: str,
    bound_values: Mapping[str, float] | None,
    rtol: float,
) -> str | None:
    """Check whether a hardcoded LaTeX number matches a bound simulation output."""
    if val is None or not bound_values:
        return None
    # Estimate rounding precision from displayed decimal digits.
    dec_match = re.search(r"\.(\d+)", raw)
    rounding_tol = 0.5 * (10.0 ** (-len(dec_match.group(1)))) if dec_match else 0.0
    for key, target in bound_values.items():
        try:
            t_float = float(target)
        except (TypeError, ValueError):
            continue
        tol = max(rtol * max(abs(t_float), 1.0), rounding_tol + 1e-12)
        if math.isclose(val, t_float, rel_tol=rtol, abs_tol=tol):
            return key
    return None


def check_latex_hardcoded_numbers(
    tex_text: str,
    bound_values: Mapping[str, float] | None = None,
    *,
    rtol: float = 1e-3,
) -> list[LatexNumberFinding]:
    """Flag ungrounded hardcoded numbers in LaTeX prose lacking `\\ckvalue` or `[run:...]` provenance."""
    findings: list[LatexNumberFinding] = []
    lines = tex_text.splitlines()
    has_begin_doc = any("\\begin{document}" in ln for ln in lines)
    in_body = not has_begin_doc

    for lineno, raw_line in enumerate(lines, start=1):
        if not in_body:
            if "\\begin{document}" in raw_line:
                in_body = True
            continue
        if "\\end{document}" in raw_line:
            break

        # A provenance comment (`% [run:...]`) or inline `[run:...]` grounds values on that line.
        if _PROVENANCE_TAG_RE.search(raw_line):
            continue

        line = _strip_latex_comment(raw_line)
        if not line.strip():
            continue

        # Strip safe macros (`\ckvalue{...}`, `\cite{...}`, `\label{...}`, layout dimensions).
        scrubbed = _LATEX_SAFE_MACROS_RE.sub(" ", line)
        scrubbed = _LATEX_LAYOUT_ARG_RE.sub(" ", scrubbed)
        scrubbed = _LATEX_DIMEN_RE.sub(" ", scrubbed)

        seen_spans: list[tuple[int, int]] = []

        # First check `\SI{...}{...}`, `\qty{...}{...}`, `\num{...}` with literal numbers.
        for m in _SI_MACRO_NUMBER_RE.finditer(scrubbed):
            raw_num = m.group(1)
            val = _parse_latex_numeric(raw_num)
            bound_key = _match_bound_value(val, raw_num, bound_values, rtol)
            seen_spans.append(m.span())
            if bound_key is not None:
                msg = (
                    f"Hardcoded number `{raw_num}` in SI/qty macro matches bound value "
                    f"`{bound_key}`={bound_values[bound_key]!r}; bind with `\\ckvalue{{{bound_key}}}`."
                    if bound_values is not None
                    else f"Hardcoded number `{raw_num}` lacks provenance."
                )
            else:
                msg = (
                    f"Hardcoded number `{raw_num}` in SI/qty macro lacks `\\ckvalue` "
                    f"or `[run:...]` provenance."
                )
            findings.append(
                LatexNumberFinding(
                    value=raw_num,
                    numeric_value=val,
                    line=lineno,
                    context=raw_line.strip(),
                    matched_bound_key=bound_key,
                    message=msg,
                )
            )

        # Remove already-inspected SI/qty/num macros before general scan.
        scrubbed_general = _SI_MACRO_NUMBER_RE.sub(" ", scrubbed)
        # Remove simple math subscripts/superscripts like `|1>`, `\Phi_0`, `T_1`, `10^3`?
        # Keep `10^{-3}` inside `\times 10^{-3}`, strip standalone `_0` / `^2` labels.
        for m in _SCIENTIFIC_NUMBER_RE.finditer(scrubbed_general):
            raw_num = m.group(1).strip()
            val = _parse_latex_numeric(raw_num)
            bound_key = _match_bound_value(val, raw_num, bound_values, rtol)
            if bound_key is not None and bound_values is not None:
                msg = (
                    f"Hardcoded number `{raw_num}` matches bound simulation value "
                    f"`{bound_key}`={bound_values[bound_key]!r}; replace with "
                    f"`\\ckvalue{{{bound_key}}}`."
                )
            else:
                msg = (
                    f"Ungrounded hardcoded number `{raw_num}` in LaTeX prose lacks "
                    f"`\\ckvalue` or `[run:...]` provenance."
                )
            findings.append(
                LatexNumberFinding(
                    value=raw_num,
                    numeric_value=val,
                    line=lineno,
                    context=raw_line.strip(),
                    matched_bound_key=bound_key,
                    message=msg,
                )
            )

    return findings
