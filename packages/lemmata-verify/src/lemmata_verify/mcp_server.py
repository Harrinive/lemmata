"""MCP server (`lemmata-verify-mcp`) exposing independent physics verification and literature tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from lemmata_core.conventions import (
    check_convention_drift,
    load_conventions,
)
from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.models import VerificationContract

from lemmata_verify.gate import (
    PhysicsVerificationGate,
    check_backtracks_preflight,
    format_backtrack_warnings,
    parse_balanced_convention_assertions,
)
from lemmata_verify.invariants import (
    check_branch_overlap,
    check_convergence_ladder,
    check_density_matrix,
    check_hermiticity,
    check_latex_hardcoded_numbers,
    check_no_nan_inf,
    check_scqubits_chi_pitfalls,
    check_unitarity,
)
from lemmata_verify.literature import ZoteroArxivAdapter, audit_citations_in_text

mcp = create_mcp_server(
    "lemmata-verify",
    instructions=(
        "Independent computational physics verification gate, convention checker, "
        "backtrack preflight, and zero-hallucination Zotero/arXiv/CrossRef lookup."
    ),
)


def _decode_matrix(
    matrix: list[list[Any]],
    matrix_imag: list[list[float]] | None = None,
) -> np.ndarray:
    """Decode JSON-friendly real or complex matrix into a NumPy ndarray."""
    if matrix_imag is not None:
        arr: np.ndarray = np.asarray(matrix, dtype=np.float64) + 1j * np.asarray(
            matrix_imag, dtype=np.float64
        )
        return arr

    def _convert(val: Any) -> Any:
        if isinstance(val, dict) and ("real" in val or "imag" in val):
            return complex(float(val.get("real", 0.0)), float(val.get("imag", 0.0)))
        if isinstance(val, str):
            return complex(val.replace(" ", ""))
        return val

    converted = [[_convert(cell) for cell in row] for row in matrix]
    return np.asarray(converted)


@mcp.tool()
def verify_contract(
    contract: dict[str, Any],
    expected_contract_sha256: str | None = None,
    metrics: dict[str, Any] | None = None,
    source_files: list[str] | None = None,
    workspace_root: str = ".",
    run_id: str | None = None,
) -> dict[str, Any]:
    """Run independent verification against a `VerificationContract` and persist a signed receipt."""
    root = Path(workspace_root).expanduser().resolve()
    parsed = VerificationContract.model_validate(contract)
    gate = PhysicsVerificationGate(workspace_root=root)
    files = [Path(p) for p in source_files] if source_files else None
    receipt = gate.verify_contract(
        parsed,
        expected_contract_sha256=expected_contract_sha256,
        metrics=metrics,
        source_files=files,
        run_id=run_id,
    )
    return dict(receipt.model_dump(mode="json"))


@mcp.tool()
def check_conventions(
    source_files: list[str],
    conventions_file: str = "conventions.yaml",
    workspace_root: str = ".",
    check_scqubits_pitfalls: bool | None = None,
) -> dict[str, Any]:
    """Check `ASSERT_CONVENTION(...)` lines against `conventions.yaml` and optional scqubits pitfalls."""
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

    assertions = []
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


@mcp.tool()
def check_matrix_invariants(
    matrix: list[list[Any]],
    checks: list[str] | None = None,
    atol: float = 1e-10,
    matrix_imag: list[list[float]] | None = None,
    compare_matrix: list[list[Any]] | None = None,
    compare_matrix_imag: list[list[float]] | None = None,
    min_overlap: float = 0.9,
) -> dict[str, Any]:
    """Check matrix invariants: `no_nan_inf`, `hermiticity`, `unitarity`, `density_matrix`, `branch_overlap`."""
    arr = _decode_matrix(matrix, matrix_imag)
    requested = checks or ["no_nan_inf", "hermiticity"]
    out = []

    for chk in requested:
        if chk == "no_nan_inf":
            out.append(check_no_nan_inf(arr))
        elif chk == "hermiticity":
            out.append(check_hermiticity(arr, atol=atol))
        elif chk == "unitarity":
            out.append(check_unitarity(arr, atol=atol))
        elif chk == "density_matrix":
            out.append(check_density_matrix(arr, atol=atol))
        elif chk == "branch_overlap":
            if compare_matrix is None:
                raise ValueError("`compare_matrix` is required when `branch_overlap` is requested.")
            arr_b = _decode_matrix(compare_matrix, compare_matrix_imag)
            out.append(check_branch_overlap(arr, arr_b, min_overlap=min_overlap))
        else:
            raise ValueError(f"Unsupported matrix invariant check: {chk!r}")

    return {
        "passed": all(r.passed for r in out),
        "results": [r.model_dump(mode="json") for r in out],
    }


@mcp.tool()
def check_convergence(
    values_by_param: dict[str, Any],
    tol: float,
    relative: bool = False,
    decreasing_step: bool | None = None,
) -> dict[str, Any]:
    """Check convergence ladder across cutoff (`N_cut`) or step size (`dt -> dt/2`) values."""
    res = check_convergence_ladder(
        values_by_param,
        tol=tol,
        relative=relative,
        decreasing_step=decreasing_step,
    )
    return dict(res.model_dump(mode="json"))


@mcp.tool()
def check_backtracks(
    candidate_params: dict[str, Any],
    backtracks_path: str = "knowledge/BACKTRACKS.md",
    workspace_root: str = ".",
) -> dict[str, Any]:
    """Preflight check against `knowledge/BACKTRACKS.md` before running parameter sweeps."""
    root = Path(workspace_root).expanduser().resolve()
    bt = Path(backtracks_path)
    if not bt.is_absolute():
        bt = root / bt
    hits = check_backtracks_preflight(bt, candidate_params)
    return {
        "matched_count": len(hits),
        "warnings": format_backtrack_warnings(hits),
        "matches": [h.model_dump(mode="json") for h in hits],
    }


@mcp.tool()
def lookup_arxiv(arxiv_id: str) -> dict[str, Any] | None:
    """Resolve a modern (`2401.12345`) or pre-2007 (`quant-ph/0703002`) arXiv ID (rate-limited)."""
    adapter = ZoteroArxivAdapter()
    rec = adapter.lookup_arxiv(arxiv_id)
    return rec.model_dump(mode="json") if rec is not None else None


@mcp.tool()
def lookup_doi(doi: str) -> dict[str, Any] | None:
    """Resolve a DOI via CrossRef, returning `None` on 404 or network failure."""
    adapter = ZoteroArxivAdapter()
    rec = adapter.lookup_doi(doi)
    return rec.model_dump(mode="json") if rec is not None else None


@mcp.tool()
def search_zotero(
    query: str,
    limit: int = 10,
    zotero_db_path: str | None = None,
) -> list[dict[str, Any]]:
    """Search the local Zotero SQLite database strictly read-only (`mode=ro&immutable=1`)."""
    db_path = Path(zotero_db_path).expanduser() if zotero_db_path else None
    adapter = ZoteroArxivAdapter(zotero_db_path=db_path)
    return [rec.model_dump(mode="json") for rec in adapter.search_zotero(query, limit=limit)]


@mcp.tool()
def audit_latex_provenance(
    tex_text: str | None = None,
    tex_path: str | None = None,
    bound_values: dict[str, float] | None = None,
    known_citation_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Audit LaTeX prose for hardcoded ungrounded numbers and ungrounded citation keys."""
    if tex_text is None:
        if tex_path is None:
            raise ValueError("Provide either `tex_text` or `tex_path`.")
        tex_text = Path(tex_path).expanduser().read_text(encoding="utf-8")

    num_findings = check_latex_hardcoded_numbers(tex_text, bound_values=bound_values)
    cite_report = (
        audit_citations_in_text(tex_text, known_citation_keys)
        if known_citation_keys is not None
        else None
    )
    passed = len(num_findings) == 0 and (cite_report.passed if cite_report is not None else True)
    return {
        "passed": passed,
        "hardcoded_numbers": [f.model_dump(mode="json") for f in num_findings],
        "citation_audit": cite_report.model_dump(mode="json") if cite_report is not None else None,
    }


def main() -> None:
    """Run the `lemmata-verify-mcp` server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
