"""Swappable adapter Protocol interfaces so upstream repos can be replaced cleanly."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from lemmata_core.models import (
    CitationRecord,
    ClaimNode,
    CleanupPlan,
    ClusterJobSpec,
    ClusterJobStatus,
    KnowledgeEdge,
    KnowledgePRProposal,
    StalenessReport,
    TrashRecord,
    VerificationContract,
    VerificationReceipt,
)
from lemmata_core.runs import (
    ArtifactManifest,
    Hdf5DatasetInfo,
    Hdf5SliceRequest,
    Hdf5SliceResult,
    RunCard,
    SweepAxisSummary,
)


@runtime_checkable
class SimulationStoreAdapter(Protocol):
    """Adapter boundary over simulation trackers (`balerat/sillon`, `trackio`, `signac`)."""

    adapter_id: str

    def list_runs(
        self, *, tag: str | None = None, limit: int = 50
    ) -> list[RunCard]: ...

    def get_run(self, run_id: str) -> RunCard | None: ...

    def log_run(self, card: RunCard) -> RunCard: ...

    def diff_sweep(self, run_ids: list[str]) -> SweepAxisSummary: ...

    def set_pinned(self, run_id: str, pinned: bool) -> RunCard: ...


@runtime_checkable
class Hdf5SliceAdapter(Protocol):
    """Adapter boundary for bounded multi-GB HDF5 inspection (`h5grove` / local `h5py`)."""

    adapter_id: str

    def list_datasets(self, file_path: str) -> list[Hdf5DatasetInfo]: ...

    def read_slice(self, request: Hdf5SliceRequest) -> Hdf5SliceResult: ...


@runtime_checkable
class HpcRunnerAdapter(Protocol):
    """Adapter boundary over cluster schedulers (`ksterx/srunx`, `slurm-mcp-server`, `row`)."""

    adapter_id: str

    def submit(self, spec: ClusterJobSpec) -> ClusterJobStatus: ...

    def status(self, job_ids: list[str], cluster: str) -> list[ClusterJobStatus]: ...

    def cancel(self, job_id: str, cluster: str) -> bool: ...

    def plan_selective_pull(self, manifest: ArtifactManifest) -> dict[str, Any]: ...


@runtime_checkable
class VerificationGateAdapter(Protocol):
    """Caller-owned independent physics verification gate."""

    adapter_id: str

    def verify_contract(
        self,
        contract: VerificationContract,
        *,
        expected_contract_sha256: str | None = None,
        metrics: dict[str, Any] | None = None,
        source_files: list[Path] | None = None,
    ) -> VerificationReceipt: ...


@runtime_checkable
class KnowledgeGraphAdapter(Protocol):
    """Adapter boundary over living logical knowledge graphs (`lemmata-kg`, `trackinizer`, `omnigraph`)."""

    adapter_id: str

    def upsert_node(self, node: ClaimNode, *, actor: str = "agent") -> ClaimNode: ...

    def add_edge(self, edge: KnowledgeEdge, *, actor: str = "agent") -> KnowledgeEdge: ...

    def propagate_staleness(self, trigger_id: str, reason: str) -> StalenessReport: ...

    def propose_refactor(
        self, title: str, rationale: str, operations: list[dict[str, Any]]
    ) -> KnowledgePRProposal: ...

    def rebuild_index(self) -> int: ...


@runtime_checkable
class CleanupOracleAdapter(Protocol):
    """Reference-aware, two-phase, reversible workspace cleanup oracle."""

    adapter_id: str

    def plan_cleanup(self, candidate_paths: list[Path]) -> CleanupPlan: ...

    def execute_cleanup(self, plan: CleanupPlan, confirm_token: str) -> list[TrashRecord]: ...

    def restore_trash(self, trash_id: str) -> Path: ...


LiteratureSource = Literal["auto", "all", "zotero", "arxiv", "crossref"]


@runtime_checkable
class LiteratureAdapter(Protocol):
    """Zero-hallucination literature lookup (`Zotero` read-only SQLite + arXiv/CrossRef)."""

    adapter_id: str

    def lookup_arxiv(self, arxiv_id: str) -> CitationRecord | None: ...

    def lookup_doi(self, doi: str) -> CitationRecord | None: ...

    def search_zotero(self, query: str, limit: int = 10) -> list[CitationRecord]: ...

    def search_arxiv(self, query: str, limit: int = 8) -> list[CitationRecord]: ...

    def search_crossref(self, query: str, limit: int = 8) -> list[CitationRecord]: ...

    def search(
        self,
        query: str,
        *,
        source: LiteratureSource = "auto",
        limit: int = 8,
    ) -> list[CitationRecord]: ...
