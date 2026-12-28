"""Independent anti-tamper Physics Verification Gate and tamper-evident receipts."""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import os
import re
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from lemmata_core.backtracks import BacktrackEntry, find_matching_backtracks, load_backtracks
from lemmata_core.config import CONVENTIONS_REL, LOCAL_RECEIPTS_REL
from lemmata_core.conventions import (
    ConventionAssertion,
    check_convention_drift,
    load_conventions,
)
from lemmata_core.models import (
    InvariantResult,
    VerificationContract,
    VerificationReceipt,
)
from lemmata_core.runs import HealthStatus

from lemmata_verify.invariants import (
    check_branch_overlap,
    check_convergence_ladder,
    check_density_matrix,
    check_hermiticity,
    check_latex_hardcoded_numbers,
    check_no_nan_inf,
    check_scqubits_chi_pitfalls,
    check_unitarity,
    is_paired_ladder_dict,
)

_META_TOLERANCE_KEYS = frozenset(
    {
        "hermiticity",
        "unitarity",
        "density_matrix",
        "min_overlap",
        "branch_overlap",
        "convergence",
    }
)

_STRUCTURED_METRIC_KEYS = frozenset(
    {
        "hermitian_matrices",
        "hamiltonian",
        "H",
        "unitary_matrices",
        "unitary",
        "U",
        "density_matrices",
        "rho",
        "convergence",
        "convergence_ladders",
        "branch_overlaps",
        "bound_values",
    }
)


def _atomic_write_json(path: Path, payload: str) -> None:
    """Atomically write UTF-8 text via a sibling temporary file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def verify_receipt_integrity(receipt: VerificationReceipt) -> bool:
    """Verify that a `VerificationReceipt`'s digest matches its current contents."""
    if not receipt.receipt_sha256:
        return False
    expected = receipt.compute_digest()
    return hmac.compare_digest(receipt.receipt_sha256, expected)


def load_receipt(path: Path) -> VerificationReceipt:
    """Load a persisted `VerificationReceipt` from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return VerificationReceipt.model_validate(data)


def check_backtracks_preflight(
    backtracks_path: Path,
    candidate_params: Mapping[str, Any],
) -> list[BacktrackEntry]:
    """Return prior negative-result entries matching `candidate_params` before launching sweeps."""
    entries = load_backtracks(backtracks_path)
    return list(find_matching_backtracks(entries, dict(candidate_params)))


def format_backtrack_warnings(hits: Sequence[BacktrackEntry]) -> list[str]:
    """Format matched `BacktrackEntry` items into concise human/agent preflight warnings."""
    warnings: list[str] = []
    for entry in hits:
        tail = f" Reconsider when: {entry.reconsider_when}" if entry.reconsider_when else ""
        warnings.append(
            f"[{entry.id}] {entry.title}: ruled out because {entry.reason_ruled_out}{tail}"
        )
    return warnings


_ASSERT_CONVENTION_START_RE = re.compile(r"ASSERT_CONVENTION\s*\(")


def parse_balanced_convention_assertions(
    text: str,
    file: str | None = None,
) -> list[ConventionAssertion]:
    """Parse `ASSERT_CONVENTION(key == value)` supporting balanced parentheses like `exp(-i*omega*t)`."""
    results: list[ConventionAssertion] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        pos = 0
        while True:
            match = _ASSERT_CONVENTION_START_RE.search(line, pos)
            if not match:
                break
            start = match.end()
            depth = 1
            idx = start
            while idx < len(line) and depth > 0:
                if line[idx] == "(":
                    depth += 1
                elif line[idx] == ")":
                    depth -= 1
                idx += 1
            if depth != 0:
                pos = start
                continue
            inner = line[start : idx - 1]
            if "==" in inner:
                key_raw, val_raw = inner.split("==", 1)
                key = key_raw.strip()
                val = val_raw.strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
                    val = val[1:-1]
                if key and re.fullmatch(r"[A-Za-z0-9_.-]+", key):
                    results.append(
                        ConventionAssertion(key=key, expected=val, file=file, line=lineno)
                    )
            pos = idx
    return results


def _strip_code_comments(source: str, suffix: str) -> str:
    """Strip line comments for proxy scanning while preserving code tokens."""
    out_lines: list[str] = []
    comment_char = "%" if suffix == ".tex" else "#"
    for line in source.splitlines():
        idx = line.find(comment_char)
        out_lines.append(line[:idx] if idx >= 0 else line)
    return "\n".join(out_lines)


_LABELED_CUTOFF_KEY_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$"
)


def _is_numeric_key(key: Any) -> bool:
    """Return True if `key` is a numeric cutoff (int, float, or numeric string)."""
    if isinstance(key, bool):
        return False
    if isinstance(key, (int, float, np.number)):
        return True
    if isinstance(key, str):
        try:
            float(key.strip())
            return True
        except ValueError:
            return False
    return False


def _has_uniform_labeled_cutoff_keys(keys: Sequence[Any]) -> bool:
    """Return True when all keys follow a shared `param=number` cutoff pattern (e.g. `N_cut=60`)."""
    if len(keys) < 2:
        return False
    prefixes: set[str] = set()
    for k in keys:
        if not isinstance(k, str):
            return False
        m = _LABELED_CUTOFF_KEY_RE.match(k.strip())
        if not m:
            return False
        prefixes.add(m.group(1))
    return len(prefixes) == 1


def _is_nested_convergence_mapping(
    conv_payload: Mapping[Any, Any],
    required_axes: Sequence[str],
) -> bool:
    """Distinguish `{axis: ladder}` from a direct single ladder `{cutoff: scalar_or_array}`."""
    if not conv_payload:
        return False
    if is_paired_ladder_dict(conv_payload):
        return False
    values = list(conv_payload.values())
    if all(isinstance(v, Mapping) for v in values):
        return True
    if not all(isinstance(v, (Mapping, list, tuple, np.ndarray)) for v in values):
        return False
    if any(isinstance(v, Mapping) for v in values):
        return True

    keys = list(conv_payload.keys())
    required_set = set(required_axes)
    if any(str(k) in required_set for k in keys):
        return True
    # Numeric cutoff keys (`60`, `"80"`) or uniform `N_cut=60` keys mapping to arrays/lists
    # represent ONE ladder whose values are vectors/arrays at each cutoff, NOT separate axes;
    # non-numeric keys (`"N_cut"`, `"f01_GHz"`, `"dt"`) mapping to sequences represent per-axis ladders.
    return not (all(_is_numeric_key(k) for k in keys) or _has_uniform_labeled_cutoff_keys(keys))


def _proxy_pattern(proxy: str) -> re.Pattern[str]:
    """Compile a word-boundary regex for identifier proxies or literal fallback."""
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", proxy):
        return re.compile(rf"\b{re.escape(proxy)}\b")
    return re.compile(re.escape(proxy))


class PhysicsVerificationGate:
    """Caller-owned independent physics verification gate implementing `VerificationGateAdapter`."""

    adapter_id: str = "lemmata-verify"

    def __init__(
        self,
        workspace_root: Path | None = None,
        receipts_dir: Path | None = None,
    ) -> None:
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.receipts_dir = (
            receipts_dir.resolve()
            if receipts_dir is not None
            else self.workspace_root / LOCAL_RECEIPTS_REL
        )

    def _persist_receipt(self, receipt: VerificationReceipt) -> VerificationReceipt:
        receipt.receipt_sha256 = receipt.compute_digest()
        target = self.receipts_dir / f"{receipt.receipt_id}.json"
        _atomic_write_json(target, receipt.model_dump_json(indent=2) + "\n")
        return receipt

    def check_backtracks_preflight(
        self,
        backtracks_path: Path,
        candidate_params: Mapping[str, Any],
    ) -> list[BacktrackEntry]:
        """Instance convenience wrapper around `check_backtracks_preflight`."""
        resolved = (
            backtracks_path
            if backtracks_path.is_absolute()
            else self.workspace_root / backtracks_path
        )
        return check_backtracks_preflight(resolved, candidate_params)

    def verify_contract(
        self,
        contract: VerificationContract,
        *,
        expected_contract_sha256: str | None = None,
        metrics: dict[str, Any] | None = None,
        source_files: list[Path] | None = None,
        run_id: str | None = None,
        bound_values: Mapping[str, float] | None = None,
    ) -> VerificationReceipt:
        """Verify a physics contract, enforce anti-tamper & conventions, and emit a signed receipt."""
        contract = contract.model_copy(deep=True)
        metrics = copy.deepcopy(metrics)
        bound_values = copy.deepcopy(bound_values)
        def metric_json(value: Any) -> Any:
            if isinstance(value, np.ndarray):
                return value.tolist()
            if isinstance(value, np.generic):
                return value.item()
            if isinstance(value, complex):
                return {"real": value.real, "imag": value.imag}
            raise TypeError(f"Unsupported verification metric type: {type(value).__name__}")
        metrics_sha256 = hashlib.sha256(json.dumps(
            {"metrics": metrics, "bound_values": bound_values}, sort_keys=True,
            separators=(",", ":"), default=metric_json).encode()).hexdigest()
        live_sha = contract.contract_sha256()
        receipt_id = f"rcpt-{uuid.uuid4().hex[:12]}"
        results: list[InvariantResult] = []

        # 1. Anti-tamper contract integrity check (fail-closed immediately on tampering!)
        if expected_contract_sha256 is not None:
            if not hmac.compare_digest(live_sha, expected_contract_sha256):
                results.append(
                    InvariantResult(
                        name="contract_integrity",
                        passed=False,
                        status=HealthStatus.FAIL,
                        message=(
                            f"Contract tamper detected for '{contract.contract_id}': "
                            f"expected sha256={expected_contract_sha256}, live={live_sha}."
                        ),
                    )
                )
                receipt = VerificationReceipt(
                    receipt_id=receipt_id,
                    contract_id=contract.contract_id,
                    contract_sha256=live_sha,
                    conventions_sha256=None,
                    run_id=run_id,
                    passed=False,
                    results=results,
                )
                return self._persist_receipt(receipt)
            results.append(
                InvariantResult(
                    name="contract_integrity",
                    passed=True,
                    status=HealthStatus.PASS,
                    message="Contract SHA-256 matches caller-supplied expected digest.",
                )
            )

        # 2. Load conventions lock
        conv_path = Path(contract.conventions_file)
        if not conv_path.is_absolute():
            conv_path = self.workspace_root / conv_path
        lock = load_conventions(conv_path)
        conventions_sha256 = lock.canonical_sha256()

        metrics_dict: dict[str, Any] = dict(metrics or {})
        files: list[Path] = list(source_files or [])
        required = set(contract.required_invariants)

        # 3. Scan source files for ASSERT_CONVENTION, forbidden_proxies, scqubits & LaTeX audits
        all_assertions = []
        source_texts: list[tuple[Path, str]] = []
        source_hashes: dict[str, str] = {}
        missing_files: list[str] = []
        for raw_path in files:
            resolved_path = (
                raw_path if raw_path.is_absolute() else self.workspace_root / raw_path
            )
            if not resolved_path.exists():
                missing_files.append(str(raw_path))
                continue
            source_bytes = resolved_path.read_bytes()
            text = source_bytes.decode("utf-8")
            source_hashes[str(resolved_path.relative_to(self.workspace_root))] = hashlib.sha256(source_bytes).hexdigest()
            source_texts.append((resolved_path, text))
            all_assertions.extend(parse_balanced_convention_assertions(text, file=str(raw_path)))

        if missing_files:
            results.append(
                InvariantResult(
                    name="source_files_exist",
                    passed=False,
                    status=HealthStatus.FAIL,
                    message=f"Missing source file(s): {', '.join(missing_files)}",
                )
            )

        if "conventions_match" in required or all_assertions:
            drifts = check_convention_drift(lock, all_assertions)
            if drifts:
                detail = "; ".join(
                    f"{d.file or '<src>'}:{d.line or '?'} {d.reason}" for d in drifts
                )
                results.append(
                    InvariantResult(
                        name="conventions_match",
                        observations=len(all_assertions),
                        passed=False,
                        status=HealthStatus.FAIL,
                        measured=float(len(drifts)),
                        tolerance=0.0,
                        message=f"Found {len(drifts)} convention drift(s): {detail}",
                    )
                )
            else:
                results.append(
                    InvariantResult(
                        name="conventions_match",
                        observations=len(all_assertions),
                        passed=True,
                        status=HealthStatus.PASS,
                        measured=0.0,
                        tolerance=0.0,
                        message=(
                            f"All {len(all_assertions)} ASSERT_CONVENTION statement(s) "
                            f"match {CONVENTIONS_REL}."
                        ),
                    )
                )

        if contract.forbidden_proxies:
            proxy_hits: list[str] = []
            for proxy in contract.forbidden_proxies:
                pat = _proxy_pattern(proxy)
                if proxy in metrics_dict:
                    proxy_hits.append(f"metrics['{proxy}']")
                for path_obj, text in source_texts:
                    code_only = _strip_code_comments(text, path_obj.suffix.lower())
                    if pat.search(code_only):
                        proxy_hits.append(f"{path_obj.name}:{proxy}")
            passed_proxies = len(proxy_hits) == 0
            results.append(
                InvariantResult(
                    name="forbidden_proxies",
                    passed=passed_proxies,
                    status=HealthStatus.PASS if passed_proxies else HealthStatus.FAIL,
                    measured=float(len(proxy_hits)),
                    tolerance=0.0,
                    message=(
                        "No forbidden proxies detected."
                        if passed_proxies
                        else f"Forbidden proxy usage detected: {', '.join(proxy_hits)}"
                    ),
                )
            )

        if "scqubits_chi_pitfalls" in required:
            pitfall_hits = []
            for path_obj, text in source_texts:
                if path_obj.suffix.lower() == ".py":
                    pitfall_hits.extend(check_scqubits_chi_pitfalls(text, file=str(path_obj)))
            error_hits = [p for p in pitfall_hits if p.severity == "error"]
            passed_pitfalls = len(error_hits) == 0
            results.append(
                InvariantResult(
                    name="scqubits_chi_pitfalls",
                    observations=sum(p.suffix.lower() == ".py" for p, _ in source_texts),
                    passed=passed_pitfalls,
                    status=(
                        HealthStatus.PASS
                        if not pitfall_hits
                        else (HealthStatus.WARN if passed_pitfalls else HealthStatus.FAIL)
                    ),
                    measured=float(len(pitfall_hits)),
                    tolerance=0.0,
                    message=(
                        "No scqubits chi/Lamb pitfalls detected."
                        if not pitfall_hits
                        else "; ".join(
                            f"{p.file or '<src>'}:{p.line} [{p.rule_id}] {p.message}"
                            for p in pitfall_hits
                        )
                    ),
                )
            )

        if "latex_provenance" in required:
            effective_bounds = bound_values or metrics_dict.get("bound_values")
            latex_hits = []
            for path_obj, text in source_texts:
                if path_obj.suffix.lower() == ".tex":
                    latex_hits.extend(
                        check_latex_hardcoded_numbers(text, bound_values=effective_bounds)
                    )
            passed_latex = len(latex_hits) == 0
            results.append(
                InvariantResult(
                    name="latex_provenance",
                    observations=sum(p.suffix.lower() == ".tex" for p, _ in source_texts),
                    passed=passed_latex,
                    status=HealthStatus.PASS if passed_latex else HealthStatus.FAIL,
                    measured=float(len(latex_hits)),
                    tolerance=0.0,
                    message=(
                        "All LaTeX reported values have provenance."
                        if passed_latex
                        else "; ".join(f"L{h.line}: {h.message}" for h in latex_hits)
                    ),
                )
            )

        # 4. Numeric invariants
        if "no_nan_inf" in required or metrics_dict:
            results.append(check_no_nan_inf(metrics_dict, name="no_nan_inf"))

        # Hermiticity
        herm_inputs = self._extract_named_matrices(
            metrics_dict, ("hermitian_matrices", "hamiltonian", "H")
        )
        herm_atol = contract.tolerances.get("hermiticity", 1e-10)
        if herm_inputs:
            for label, mat in herm_inputs:
                results.append(
                    check_hermiticity(mat, atol=herm_atol, name=f"hermiticity:{label}")
                )
        elif "hermiticity" in required:
            results.append(
                InvariantResult(
                    name="hermiticity",
                    passed=False,
                    status=HealthStatus.FAIL,
                    tolerance=herm_atol,
                    message="Required invariant 'hermiticity' missing matrix input in metrics.",
                )
            )

        # Unitarity
        unitary_inputs = self._extract_named_matrices(
            metrics_dict, ("unitary_matrices", "unitary", "U")
        )
        unitary_atol = contract.tolerances.get("unitarity", 1e-10)
        if unitary_inputs:
            for label, mat in unitary_inputs:
                results.append(
                    check_unitarity(mat, atol=unitary_atol, name=f"unitarity:{label}")
                )
        elif "unitarity" in required:
            results.append(
                InvariantResult(
                    name="unitarity",
                    passed=False,
                    status=HealthStatus.FAIL,
                    tolerance=unitary_atol,
                    message="Required invariant 'unitarity' missing matrix input in metrics.",
                )
            )

        # Density matrix
        rho_inputs = self._extract_named_matrices(metrics_dict, ("density_matrices", "rho"))
        rho_atol = contract.tolerances.get("density_matrix", 1e-10)
        if rho_inputs:
            for label, mat in rho_inputs:
                results.append(
                    check_density_matrix(mat, atol=rho_atol, name=f"density_matrix:{label}")
                )
        elif "density_matrix" in required:
            results.append(
                InvariantResult(
                    name="density_matrix",
                    passed=False,
                    status=HealthStatus.FAIL,
                    tolerance=rho_atol,
                    message="Required invariant 'density_matrix' missing density matrix input in metrics.",
                )
            )

        # Convergence ladders (accepts Mapping or Sequence of (cutoff, scalar_or_array) pairs)
        conv_payload = metrics_dict.get("convergence")
        if conv_payload is None:
            conv_payload = metrics_dict.get("convergence_ladders")
        checked_axes: set[str] = set()
        if isinstance(conv_payload, Mapping):
            # Support `{axis: ladder}` AND direct single ladder `{cutoff: scalar_or_array}`.
            if _is_nested_convergence_mapping(conv_payload, contract.convergence_axes):
                for axis, ladder in conv_payload.items():
                    axis_str = str(axis)
                    checked_axes.add(axis_str)
                    tol = contract.tolerances.get(
                        axis_str, contract.tolerances.get("convergence", 1e-6)
                    )
                    results.append(
                        check_convergence_ladder(
                            ladder,
                            tol=tol,
                            name=f"convergence:{axis_str}",
                        )
                    )
            else:
                tol = contract.tolerances.get("convergence", 1e-6)
                results.append(
                    check_convergence_ladder(conv_payload, tol=tol, name="convergence_ladder")
                )
                checked_axes.add("default")
        elif isinstance(conv_payload, (Sequence, np.ndarray)) and not isinstance(
            conv_payload, (str, bytes)
        ):
            tol = contract.tolerances.get("convergence", 1e-6)
            results.append(
                check_convergence_ladder(conv_payload, tol=tol, name="convergence_ladder")
            )
            checked_axes.add("default")
        elif "convergence" in required or "convergence_ladder" in required:
            results.append(
                InvariantResult(
                    name="convergence_ladder",
                    passed=False,
                    status=HealthStatus.FAIL,
                    tolerance=contract.tolerances.get("convergence"),
                    message="Required convergence ladder missing from metrics['convergence'].",
                )
            )

        for req_axis in contract.convergence_axes:
            if req_axis not in checked_axes:
                results.append(
                    InvariantResult(
                        name=f"convergence:{req_axis}",
                        passed=False,
                        status=HealthStatus.FAIL,
                        tolerance=contract.tolerances.get(req_axis),
                        message=(
                            f"Required convergence axis '{req_axis}' missing from "
                            f"metrics['convergence']."
                        ),
                    )
                )

        # Branch overlap
        branch_payload = metrics_dict.get("branch_overlaps")
        min_ov = contract.tolerances.get(
            "min_overlap", contract.tolerances.get("branch_overlap", 0.9)
        )
        if branch_payload is not None:
            if isinstance(branch_payload, Mapping):
                for label, pair in branch_payload.items():
                    eig_a, eig_b = pair
                    results.append(
                        check_branch_overlap(
                            eig_a, eig_b, min_overlap=min_ov, name=f"branch_overlap:{label}"
                        )
                    )
            else:
                eig_a, eig_b = branch_payload
                results.append(
                    check_branch_overlap(eig_a, eig_b, min_overlap=min_ov, name="branch_overlap")
                )
        elif "branch_overlap" in required:
            results.append(
                InvariantResult(
                    name="branch_overlap",
                    passed=False,
                    status=HealthStatus.FAIL,
                    tolerance=min_ov,
                    message="Required invariant 'branch_overlap' missing from metrics['branch_overlaps'].",
                )
            )

        # 5. Scalar tolerances declared in contract.tolerances
        for key, tol in contract.tolerances.items():
            if key in _META_TOLERANCE_KEYS and key not in metrics_dict:
                continue
            if key in checked_axes or key in _STRUCTURED_METRIC_KEYS:
                continue
            if key not in metrics_dict:
                continue
            raw_val = metrics_dict[key]
            try:
                val = abs(float(raw_val))
            except (TypeError, ValueError):
                results.append(
                    InvariantResult(
                        name=f"tolerance:{key}",
                        passed=False,
                        status=HealthStatus.FAIL,
                        tolerance=tol,
                        message=f"Metric '{key}' is not scalar-numeric: {raw_val!r}",
                    )
                )
                continue
            is_finite = math.isfinite(val)
            passed_tol = is_finite and val <= tol
            results.append(
                InvariantResult(
                    name=f"tolerance:{key}",
                    passed=passed_tol,
                    status=HealthStatus.PASS if passed_tol else HealthStatus.FAIL,
                    measured=val if is_finite else None,
                    tolerance=tol,
                    message=(
                        f"|{key}| = {val:.3e} <= {tol:.3e}"
                        if passed_tol
                        else f"Tolerance violated for '{key}': |{val}| > {tol:.3e}"
                    ),
                )
            )

        overall_passed = all(r.passed for r in results) if results else True
        resolved_root = self.workspace_root.resolve()
        resolved_conv = conv_path.resolve()
        stored_conventions_file = (
            resolved_conv.relative_to(resolved_root).as_posix()
            if resolved_conv.is_relative_to(resolved_root)
            else str(conv_path)
        )
        receipt = VerificationReceipt(
            receipt_id=receipt_id,
            contract_id=contract.contract_id,
            contract_sha256=live_sha,
            conventions_sha256=conventions_sha256,
            run_id=run_id,
            source_sha256=source_hashes,
            metrics_sha256=metrics_sha256,
            conventions_file=stored_conventions_file,
            passed=overall_passed,
            results=results,
        )
        return self._persist_receipt(receipt)

    @staticmethod
    def _extract_named_matrices(
        metrics_dict: Mapping[str, Any], keys: tuple[str, ...]
    ) -> list[tuple[str, Any]]:
        out: list[tuple[str, Any]] = []
        for k in keys:
            if k not in metrics_dict:
                continue
            val = metrics_dict[k]
            if isinstance(val, Mapping):
                for sub_k, mat in val.items():
                    out.append((str(sub_k), mat))
            else:
                out.append((k, val))
        return out


def check_conventions(
    source_files: Sequence[str],
    conventions_file: str = CONVENTIONS_REL,
    workspace_root: str | Path = ".",
    check_scqubits_pitfalls: bool | None = None,
) -> dict[str, Any]:
    """Check `ASSERT_CONVENTION(...)` lines against `lemmata/conventions.yaml` and optional scqubits pitfalls."""
    root = Path(workspace_root).expanduser().resolve()
    conv_path = Path(conventions_file)
    if not conv_path.is_absolute():
        conv_path = root / conv_path
    lock = load_conventions(conv_path)

    run_scqubits_check = (
        check_scqubits_pitfalls
        if check_scqubits_pitfalls is not None
        else bool(lock.chi_convention and "scqubits" in lock.chi_convention.lower())
    )

    assertions: list[ConventionAssertion] = []
    pitfalls = []
    missing: list[str] = []
    for raw in source_files:
        p = Path(raw)
        if not p.is_absolute():
            p = root / p
        if not p.exists():
            missing.append(raw)
            continue
        text = p.read_text(encoding="utf-8")
        assertions.extend(parse_balanced_convention_assertions(text, file=str(raw)))
        if run_scqubits_check and p.suffix.lower() == ".py":
            pitfalls.extend(check_scqubits_chi_pitfalls(text, file=str(raw)))

    drifts = check_convention_drift(lock, assertions)
    passed = not missing and not drifts and not any(f.severity == "error" for f in pitfalls)
    return {
        "passed": passed,
        "conventions_sha256": lock.canonical_sha256(),
        "assertions_checked": len(assertions),
        "missing_files": missing,
        "drifts": [d.model_dump(mode="json") for d in drifts],
        "scqubits_pitfalls": [f.model_dump(mode="json") for f in pitfalls],
    }
