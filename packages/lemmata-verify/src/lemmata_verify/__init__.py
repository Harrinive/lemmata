"""Independent computational physics verification gate, invariants, and literature grounding."""

from lemmata_verify.gate import (
    PhysicsVerificationGate,
    check_backtracks_preflight,
    check_conventions,
    format_backtrack_warnings,
    load_receipt,
    verify_receipt_integrity,
)
from lemmata_verify.invariants import (
    LatexNumberFinding,
    PitfallFinding,
    check_branch_overlap,
    check_convergence_ladder,
    check_density_matrix,
    check_hermiticity,
    check_latex_hardcoded_numbers,
    check_no_nan_inf,
    check_scqubits_chi_pitfalls,
    check_unitarity,
    match_branches,
)
from lemmata_verify.literature import (
    CitationAuditReport,
    LiteratureSource,
    ZoteroArxivAdapter,
    audit_citations_in_text,
    deduplicate_citations,
    normalize_arxiv_id,
    normalize_doi,
    parse_literature_source,
)
from lemmata_verify.plot_lint import (
    PlotLintCode,
    PlotLintFinding,
    lint_plotting_script,
    lint_workspace_figures,
)

__version__ = "0.9.0"

__all__ = [
    "CitationAuditReport",
    "LatexNumberFinding",
    "LiteratureSource",
    "PhysicsVerificationGate",
    "PitfallFinding",
    "PlotLintCode",
    "PlotLintFinding",
    "ZoteroArxivAdapter",
    "__version__",
    "audit_citations_in_text",
    "check_backtracks_preflight",
    "check_branch_overlap",
    "check_conventions",
    "check_convergence_ladder",
    "check_density_matrix",
    "check_hermiticity",
    "check_latex_hardcoded_numbers",
    "check_no_nan_inf",
    "check_scqubits_chi_pitfalls",
    "check_unitarity",
    "deduplicate_citations",
    "format_backtrack_warnings",
    "lint_plotting_script",
    "lint_workspace_figures",
    "load_receipt",
    "match_branches",
    "normalize_arxiv_id",
    "normalize_doi",
    "parse_literature_source",
    "verify_receipt_integrity",
]
