"""Swap planning: maps capabilities to adapter boundaries, impacted packages, and playbooks."""

from __future__ import annotations

from pathlib import Path

from lemmata_core import RepoRole, UpstreamEntry
from pydantic import BaseModel, Field

from lemmata_upstream.registry import UpstreamRegistry, find_repo_root


class CapabilityBoundary(BaseModel):
    """Architectural boundary isolating one swappable capability in lemmata."""

    capability: str
    protocol: str
    protocol_file: str
    config_key: str
    impacted_packages: list[str] = Field(default_factory=list)
    unaffected_state: list[str] = Field(default_factory=list)


CAPABILITY_BOUNDARIES: dict[str, CapabilityBoundary] = {
    "shell": CapabilityBoundary(
        capability="shell",
        protocol="Zero-fork Acpira Schema-1 Plugins + Standard MCP Servers (AdapterSelection.shell)",
        protocol_file="packages/lemmata-core/src/lemmata_core/config.py",
        config_key="adapters.shell",
        impacted_packages=[
            "plugins/lemmata",
            "packages/lemmata-cli (install-plugins / doctor)",
        ],
        unaffected_state=[
            "packages/lemmata-core, lemmata-runs, lemmata-verify, lemmata-gc, lemmata-hpc, lemmata-kg (MCP servers)",
            "conventions.yaml, lemmata.yaml, contracts/",
            "knowledge/claims/*.md, .research/events.jsonl, knowledge/BACKTRACKS.md",
            "runs/, .research/sillon.db, paper/*.tex",
        ],
    ),
    "sim_store": CapabilityBoundary(
        capability="sim_store",
        protocol="SimulationStoreAdapter (list_runs, get_run, log_run, diff_sweep, set_pinned)",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.sim_store",
        impacted_packages=[
            "packages/lemmata-runs (store backend implementation)",
            "plugins/lemmata (only if backend-specific metadata fields change)",
        ],
        unaffected_state=[
            "packages/lemmata-core (RunCard, ParameterSplit, SweepAxisSummary)",
            "packages/lemmata-verify, lemmata-gc, lemmata-hpc, lemmata-kg",
            "Raw HDF5 datasets & h5grove slice server",
            "knowledge/claims/*.md & paper/*.tex",
        ],
    ),
    "hpc_runner": CapabilityBoundary(
        capability="hpc_runner",
        protocol="HpcRunnerAdapter (submit, status, cancel, plan_selective_pull)",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.hpc_runner",
        impacted_packages=[
            "packages/lemmata-hpc (scheduler transport adapter)",
            "plugins/lemmata (MCP server command / env profile)",
            "templates/srunx_cluster.toml (cluster template)",
        ],
        unaffected_state=[
            "packages/lemmata-core (ClusterJobSpec, ClusterJobStatus, ArtifactManifest)",
            "packages/lemmata-runs, lemmata-verify, lemmata-gc, lemmata-kg",
            "~/.ssh/config aliases & remote scratch HDF5 datasets",
            "knowledge/ & paper/",
        ],
    ),
    "hdf5_viewer": CapabilityBoundary(
        capability="hdf5_viewer",
        protocol="Hdf5SliceAdapter (list_datasets, read_slice) + HTTP h5grove slice server",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.hdf5_viewer",
        impacted_packages=[
            "packages/lemmata-runs (HDF5 slice backend)",
            "packages/lemmata-cli (lemmata h5serve)",
            "VS Code extension recommendations",
        ],
        unaffected_state=[
            "Raw .h5 / .hdf5 / .zarr / .nc scientific data files",
            "packages/lemmata-verify, lemmata-gc, lemmata-hpc, lemmata-kg",
        ],
    ),
    "notebooks": CapabilityBoundary(
        capability="notebooks",
        protocol="Plain Git-tracked reactive .py notebooks (LayoutPaths.notebooks_dir)",
        protocol_file="packages/lemmata-core/src/lemmata_core/config.py",
        config_key="paths.notebooks_dir",
        impacted_packages=[
            "templates/notebook_starter.py",
            "VS Code notebook extension setup",
        ],
        unaffected_state=[
            "Solver packages, simulation stores, knowledge graph, and manuscripts",
        ],
    ),
    "manuscript": CapabilityBoundary(
        capability="manuscript",
        protocol="Plain LaTeX + calkit.yaml figure/value bindings (LayoutPaths.paper_dir)",
        protocol_file="packages/lemmata-core/src/lemmata_core/config.py",
        config_key="paths.paper_dir",
        impacted_packages=[
            "templates/calkit.yaml",
            "templates/paper_main.tex",
            "packages/lemmata-gc (manuscript reachability scanner)",
        ],
        unaffected_state=[
            "paper/*.tex source text, BibTeX, figures, and simulation provenance",
        ],
    ),
    "verification": CapabilityBoundary(
        capability="verification",
        protocol="VerificationGateAdapter (verify_contract) + read-only VerificationContract",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="paths.contracts_dir",
        impacted_packages=[
            "packages/lemmata-verify",
            "hooks/ (pre-commit / pre-tool convention & NaN checks)",
        ],
        unaffected_state=[
            "Caller-owned VerificationContract YAML & VerificationReceipt SHA-256 logs",
            "conventions.yaml & knowledge/BACKTRACKS.md",
        ],
    ),
    "knowledge_graph": CapabilityBoundary(
        capability="knowledge_graph",
        protocol="KnowledgeGraphAdapter (upsert_node, add_edge, propagate_staleness, propose_refactor, rebuild_index)",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.knowledge_graph",
        impacted_packages=[
            "packages/lemmata-kg (graph storage/projection backend)",
            "plugins/lemmata (UI panel query bridge if switching to external web UI)",
        ],
        unaffected_state=[
            "packages/lemmata-core (ClaimNode, KnowledgeEdge, StalenessReport, KnowledgePRProposal)",
            "Canonical Git-tracked knowledge/claims/*.md and local .research/events.jsonl",
            "packages/lemmata-runs, lemmata-verify, lemmata-gc, lemmata-hpc",
        ],
    ),
    "side_chat": CapabilityBoundary(
        capability="side_chat",
        protocol="Harness-owned side-chat tree storage + host-enforced read-only tool guard",
        protocol_file="packages/lemmata-core/src/lemmata_core/config.py",
        config_key="adapters.shell",
        impacted_packages=[
            "Side-chat UI plugin (Acpira or DeepSeek Harness slot)",
        ],
        unaffected_state=[
            "Main research sessions, knowledge/claims/*.md, simulation runs, and verification contracts",
        ],
    ),
    "literature": CapabilityBoundary(
        capability="literature",
        protocol="LiteratureAdapter (lookup_arxiv, lookup_doi, search_zotero)",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.literature",
        impacted_packages=[
            "packages/lemmata-verify (Zotero/arXiv/CrossRef lookup adapter)",
        ],
        unaffected_state=[
            "Local Zotero library (read-only), verified CitationRecord manifests, and BibTeX files",
        ],
    ),
    "cleanup": CapabilityBoundary(
        capability="cleanup",
        protocol="CleanupOracleAdapter (plan_cleanup, execute_cleanup, restore_trash)",
        protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
        config_key="adapters.cleanup_oracle",
        impacted_packages=[
            "packages/lemmata-gc",
            "hooks/guard_gitignored_binaries.py",
            "plugins/lemmata/guard_hook.py",
        ],
        unaffected_state=[
            "Protected scientific binaries (*.h5, *.npz, *.zarr, *.ckpt, *.jld2) & .research/trash/ quarantine",
        ],
    ),
    "canvas": CapabilityBoundary(
        capability="canvas",
        protocol="Open JSON Canvas / Git-diffable Markdown board files",
        protocol_file="packages/lemmata-core/src/lemmata_core/config.py",
        config_key="paths.knowledge_dir",
        impacted_packages=[
            "Canvas viewer extension / standalone board tab",
        ],
        unaffected_state=[
            "Canonical Markdown claims, solver code, and HDF5 datasets",
        ],
    ),
}


class SwapPlan(BaseModel):
    """Concrete swap execution summary for one capability."""

    capability: str
    current_entries: list[UpstreamEntry] = Field(default_factory=list)
    fallback_entries: list[UpstreamEntry] = Field(default_factory=list)
    target_repo: str | None = None
    boundary: CapabilityBoundary
    playbook_path: str | None = None
    playbook_content: str | None = None


def _find_playbook(
    entries: list[UpstreamEntry],
    capability: str,
    target_repo: str | None,
    repo_root: Path,
) -> tuple[str | None, str | None]:
    # 1. Exact match on entries' declared swap_playbook
    candidates: list[str] = []
    target_slug = target_repo.split("/")[-1].lower() if target_repo else ""

    for entry in entries:
        if entry.swap_playbook and entry.swap_playbook not in candidates:
            candidates.append(entry.swap_playbook)

    # Prefer playbook whose filename mentions the requested target repo
    if target_slug:
        for rel in candidates:
            if target_slug in Path(rel).name.lower():
                abs_path = repo_root / rel
                if abs_path.exists():
                    return rel, abs_path.read_text(encoding="utf-8")

    # Fallback: scan upstream/swap-playbooks/ for matching target or capability prefix
    playbooks_dir = repo_root / "upstream" / "swap-playbooks"
    if playbooks_dir.exists() and target_slug:
        for path in sorted(playbooks_dir.glob("*.md")):
            if target_slug in path.name.lower():
                rel = str(path.relative_to(repo_root))
                return rel, path.read_text(encoding="utf-8")

    # Otherwise return the first existing declared playbook for this capability
    for rel in candidates:
        abs_path = repo_root / rel
        if abs_path.exists():
            return rel, abs_path.read_text(encoding="utf-8")

    return (candidates[0] if candidates else None), None


def build_swap_plan(
    registry: UpstreamRegistry,
    capability: str,
    *,
    target_repo: str | None = None,
    repo_root: Path | None = None,
) -> SwapPlan:
    """Build a concrete swap plan for `capability`, resolving target repo and swap playbook."""
    cap_key = capability.strip().lower()
    cap_entries = [e for e in registry.entries if e.capability.lower() == cap_key]
    if not cap_entries and cap_key not in CAPABILITY_BOUNDARIES:
        available = ", ".join(registry.capabilities())
        raise ValueError(f"Unknown capability '{capability}'. Available capabilities: {available}")

    current = [
        e for e in cap_entries if e.role in {RepoRole.BACKBONE, RepoRole.PRIMARY, RepoRole.BORROWED}
    ]
    fallbacks = [e for e in cap_entries if e.role in {RepoRole.FALLBACK, RepoRole.WATCHLIST}]

    resolved_target = target_repo
    if resolved_target is None:
        for entry in current:
            if entry.replacement_candidates:
                resolved_target = entry.replacement_candidates[0]
                break
    if resolved_target is None and fallbacks:
        resolved_target = fallbacks[0].repo

    boundary = CAPABILITY_BOUNDARIES.get(
        cap_key,
        CapabilityBoundary(
            capability=cap_key,
            protocol="Adapter boundary defined in lemmata-core",
            protocol_file="packages/lemmata-core/src/lemmata_core/protocols.py",
            config_key=f"adapters.{cap_key}",
            impacted_packages=[],
            unaffected_state=["Git-tracked project truth (conventions, knowledge, paper, runs)"],
        ),
    )

    root = repo_root or find_repo_root()
    playbook_path, playbook_content = _find_playbook(cap_entries, cap_key, resolved_target, root)

    return SwapPlan(
        capability=cap_key,
        current_entries=current,
        fallback_entries=fallbacks,
        target_repo=resolved_target,
        boundary=boundary,
        playbook_path=playbook_path,
        playbook_content=playbook_content,
    )
