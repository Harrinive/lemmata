"""MCP server (`lemmata-runs-mcp`) exposing simulation provenance, figure tracing, and HDF5 tools."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.runs import (
    Hdf5SliceRequest,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    ToleranceCheck,
)

from lemmata_runs.codehash import hash_python_files
from lemmata_runs.hdf5 import H5GroveClientAdapter, LocalHdf5Adapter
from lemmata_runs.sillon_guard import validate_bundle_zip
from lemmata_runs.store import LemmataRunStore


def build_mcp_server(
    project_root: Path | str | None = None,
    *,
    h5grove_url: str | None = None,
    store: LemmataRunStore | None = None,
    local_hdf5: LocalHdf5Adapter | None = None,
    h5grove_client: H5GroveClientAdapter | None = None,
) -> Any:
    """Create and configure the `lemmata-runs` MCP server with all 10 provenance and HDF5 tools."""
    resolved_root = Path(
        project_root
        or os.environ.get("LEMMATA_PROJECT_ROOT")
        or os.environ.get("ACPIRA_WORKSPACE")
        or "."
    ).resolve()
    store_cache: LemmataRunStore | None = store

    def _get_store() -> LemmataRunStore:
        nonlocal store_cache
        if store_cache is None:
            store_cache = LemmataRunStore(resolved_root)
        return store_cache

    hdf5_local = local_hdf5 or LocalHdf5Adapter()
    resolved_h5grove_url = h5grove_url or os.environ.get("H5GROVE_URL", "http://127.0.0.1:8888")
    hdf5_remote = h5grove_client or H5GroveClientAdapter(base_url=resolved_h5grove_url)

    server = create_mcp_server(
        "lemmata-runs",
        instructions=(
            "Physics simulation provenance, Run Cards, multi-run figure SHA-256 tracing, "
            "guarded sillon bundle validation, and complex128-safe bounded HDF5 slice inspection."
        ),
    )

    @server.tool()
    def list_runs(
        tag: str | None = None,
        limit: int = 50,
        pinned: bool | None = None,
        logic_hash: str | None = None,
        param_filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """List physics Run Cards filtered by tag, pin status, logic_hash, or validated parameter keys."""
        cards = _get_store().list_runs(
            tag=tag,
            limit=limit,
            pinned=pinned,
            logic_hash=logic_hash,
            param_filters=param_filters,
        )
        return [card.model_dump(mode="json") for card in cards]

    @server.tool()
    def get_run(run_id: str) -> dict[str, Any] | None:
        """Retrieve a single physics Run Card by run_id."""
        card = _get_store().get_run(run_id)
        return card.model_dump(mode="json") if card is not None else None

    @server.tool()
    def log_run(
        run_id: str,
        name: str,
        physical_params: dict[str, Any] | None = None,
        numerical_params: dict[str, Any] | None = None,
        observables: dict[str, Any] | None = None,
        scientific_intent: str = "",
        status: str = "success",
        overall_health: str = "unverified",
        health_checks: list[dict[str, Any]] | None = None,
        claim_ids: list[str] | None = None,
        tags: list[str] | None = None,
        figures: list[str] | None = None,
        hdf5_datasets: list[str] | None = None,
        pinned: bool = False,
        host: str | None = None,
        runtime_seconds: float | None = None,
        source_files: list[str] | None = None,
        logic_hash: str | None = None,
        ast_hash: str | None = None,
        source_hash: str | None = None,
        conventions_sha256: str | None = None,
    ) -> dict[str, Any]:
        """Log or update a physics Run Card with explicit physical/numerical parameter split and optional AST hashing."""
        computed_logic = logic_hash
        computed_ast = ast_hash
        computed_source = source_hash
        if source_files:
            code_ver = hash_python_files([Path(p) for p in source_files], root=resolved_root)
            computed_logic = computed_logic or code_ver.logic_hash
            computed_ast = computed_ast or code_ver.ast_hash
            computed_source = computed_source or code_ver.source_hash

        checks = [ToleranceCheck.model_validate(item) for item in (health_checks or [])]
        card = RunCard(
            run_id=run_id,
            name=name,
            status=RunStatus(status),
            scientific_intent=scientific_intent,
            claim_ids=list(claim_ids or []),
            logic_hash=computed_logic,
            ast_hash=computed_ast,
            source_hash=computed_source,
            conventions_sha256=conventions_sha256,
            parameters=ParameterSplit(
                physical=dict(physical_params or {}),
                numerical=dict(numerical_params or {}),
            ),
            observables=dict(observables or {}),
            health_checks=checks,
            overall_health=HealthStatus(overall_health),
            figures=list(figures or []),
            hdf5_datasets=list(hdf5_datasets or []),
            pinned=pinned,
            tags=list(tags or []),
            host=host,
            runtime_seconds=runtime_seconds,
        )
        saved = _get_store().log_run(card)
        return dict(saved.model_dump(mode="json"))

    @server.tool()
    def diff_sweep(run_ids: list[str]) -> dict[str, Any]:
        """Decompose N sweep runs into constant vs varying physical/numerical params and unique logic hashes."""
        summary = _get_store().diff_sweep(run_ids)
        return dict(summary.model_dump(mode="json"))

    @server.tool()
    def pin_run(run_id: str, pinned: bool = True) -> dict[str, Any]:
        """Pin or unpin a run so `lemmata-gc` protects its figures and datasets from cleanup."""
        updated = _get_store().set_pinned(run_id, pinned)
        return dict(updated.model_dump(mode="json"))

    @server.tool()
    def register_figure(
        fig_path: str,
        run_ids: list[str],
        used_datasets: list[str] | None = None,
        caption: str = "",
    ) -> dict[str, Any]:
        """Bind a figure file (by SHA-256) to one or more contributing simulation runs and datasets."""
        record = _get_store().register_figure(
            fig_path=fig_path,
            run_ids=run_ids,
            used_datasets=used_datasets,
            caption=caption,
        )
        return record.model_dump(mode="json")

    @server.tool()
    def trace_figure(fig_path: str) -> list[dict[str, Any]]:
        """Trace a figure on disk back to its contributing runs and datasets via file SHA-256."""
        matches = _get_store().trace_figure(fig_path)
        return [m.model_dump(mode="json") for m in matches]

    @server.tool()
    def inspect_hdf5_datasets(
        file_path: str, use_h5grove: bool = False
    ) -> list[dict[str, Any]]:
        """Inspect all datasets in an HDF5 file (local h5py or remote h5grove) without loading arrays."""
        adapter = hdf5_remote if use_h5grove else hdf5_local
        infos = adapter.list_datasets(file_path)
        return [info.model_dump(mode="json") for info in infos]

    @server.tool()
    def read_hdf5_slice(
        file_path: str,
        dataset_path: str,
        selection: str = ":",
        complex_mode: Literal["magnitude", "phase", "real", "imag", "both"] = "magnitude",
        max_bytes: int = 8 * 1024 * 1024,
        use_h5grove: bool = False,
    ) -> dict[str, Any]:
        """Read a bounded HDF5 slice with native complex64/complex128 support and NaN/Inf detection."""
        adapter = hdf5_remote if use_h5grove else hdf5_local
        req = Hdf5SliceRequest(
            file_path=file_path,
            dataset_path=dataset_path,
            selection=selection,
            complex_mode=complex_mode,
            max_bytes=max_bytes,
        )
        result = adapter.read_slice(req)
        return dict(result.model_dump(mode="json"))

    @server.tool()
    def validate_sillon_bundle(zip_path: str, target_root: str) -> dict[str, Any]:
        """Validate a `.sillon` ZIP archive against Zip-slip path traversal and symlink escapes."""
        members = validate_bundle_zip(Path(zip_path), Path(target_root))
        return {
            "valid": True,
            "zip_path": zip_path,
            "target_root": target_root,
            "member_count": len(members),
            "members": members,
        }

    return server


def main() -> None:
    """Entrypoint for the `lemmata-runs-mcp` stdio MCP server."""
    server = build_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
