"""MCP server (`lemmata-hpc-mcp`) exposing Slurm linting, selective pull-back, circuit breaker, and job tools."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lemmata_core.mcp_compat import create_mcp_server
from lemmata_core.models import ClusterJobSpec
from lemmata_core.runs import ArtifactManifest

from lemmata_hpc.adapter import SrunxHpcAdapter
from lemmata_hpc.safety import validate_sbatch_script


def build_mcp_server(
    project_root: Path | str | None = None,
    *,
    adapter: SrunxHpcAdapter | None = None,
) -> Any:
    """Create and configure the `lemmata-hpc` MCP server with all 8 cluster safety and Slurm tools."""
    root = Path(project_root or os.environ.get("LEMMATA_PROJECT_ROOT", ".")).resolve()
    hpc = adapter or SrunxHpcAdapter(root)

    server = create_mcp_server(
        "lemmata-hpc",
        instructions=(
            "Modular physics HPC/Slurm bridge with sbatch pre-flight linting, Apptainer/Pyxis "
            "shell quoting, non-destructive selective artifact pull-back, and per-cluster SSH/MFA "
            "circuit breaker protection."
        ),
    )

    @server.tool()
    def validate_sbatch(script_text: str) -> dict[str, Any]:
        """Run the physics-aware pre-flight linter on a Slurm `sbatch` submission script."""
        report = validate_sbatch_script(script_text)
        return report.model_dump(mode="json")

    @server.tool()
    def plan_selective_pull(
        remote_dir: str,
        local_target_dir: str,
        pull_globs: list[str] | None = None,
        keep_remote_globs: list[str] | None = None,
        max_file_mb: float = 20.0,
        cluster: str | None = None,
        job_id: str | None = None,
        run_id: str | None = None,
        remote_files: list[dict[str, Any]] | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Plan selective artifact pull-back under `max_file_mb` outside synced mounts without `--delete`."""
        kwargs: dict[str, Any] = {
            "job_id": job_id,
            "run_id": run_id,
            "remote_dir": remote_dir,
            "local_target_dir": local_target_dir,
            "max_file_mb": max_file_mb,
        }
        if pull_globs is not None:
            kwargs["pull_globs"] = pull_globs
        if keep_remote_globs is not None:
            kwargs["keep_remote_globs"] = keep_remote_globs
        manifest = ArtifactManifest(**kwargs)
        return hpc.plan_selective_pull(
            manifest,
            cluster=cluster,
            remote_files=remote_files,
            dry_run=dry_run,
        )

    @server.tool()
    def check_circuit_breaker(cluster: str | None = None) -> dict[str, Any]:
        """Inspect SSH/MFA circuit breaker state for one cluster or all tracked clusters."""
        if cluster is not None:
            return hpc.circuit_breaker.check(cluster).model_dump(mode="json")
        return {
            name: res.model_dump(mode="json")
            for name, res in hpc.circuit_breaker.status_all().items()
        }

    @server.tool()
    def reset_circuit_breaker(cluster: str) -> dict[str, Any]:
        """Manually reset a cluster's auth circuit breaker after re-authenticating SSH/MFA."""
        state = hpc.circuit_breaker.reset(cluster)
        return state.model_dump(mode="json")

    @server.tool()
    def submit_job(
        name: str,
        script_path: str,
        work_dir: str,
        cluster: str = "slurm",
        account: str | None = None,
        partition: str | None = None,
        nodes: int | None = None,
        ntasks: int | None = None,
        cpus_per_task: int | None = None,
        mem: str | None = None,
        time_limit: str | None = None,
        gpus: str | None = None,
        container_image: str | None = None,
        container_mounts: list[str] | None = None,
        env: dict[str, str] | None = None,
        stage_files: list[str] | None = None,
        remote_output_dir: str | None = None,
        artifact_manifest_path: str | None = None,
    ) -> dict[str, Any]:
        """Submit a Slurm job guarded by circuit breaker, container quoting, and sbatch linting."""
        spec_kwargs: dict[str, Any] = {
            "cluster": cluster,
            "name": name,
            "script_path": script_path,
            "work_dir": work_dir,
        }
        if account is not None:
            spec_kwargs["account"] = account
        if partition is not None:
            spec_kwargs["partition"] = partition
        if nodes is not None:
            spec_kwargs["nodes"] = nodes
        if ntasks is not None:
            spec_kwargs["ntasks"] = ntasks
        if cpus_per_task is not None:
            spec_kwargs["cpus_per_task"] = cpus_per_task
        if mem is not None:
            spec_kwargs["mem"] = mem
        if time_limit is not None:
            spec_kwargs["time_limit"] = time_limit
        if gpus is not None:
            spec_kwargs["gpus"] = gpus
        if container_image is not None:
            spec_kwargs["container_image"] = container_image
        if container_mounts:
            spec_kwargs["container_mounts"] = list(container_mounts)
        if env:
            spec_kwargs["env"] = dict(env)
        if stage_files:
            spec_kwargs["stage_files"] = list(stage_files)
        if remote_output_dir is not None:
            spec_kwargs["remote_output_dir"] = remote_output_dir
        if artifact_manifest_path is not None:
            spec_kwargs["artifact_manifest_path"] = artifact_manifest_path

        spec = ClusterJobSpec(**spec_kwargs)
        status = hpc.submit(spec)
        return dict(status.model_dump(mode="json"))

    @server.tool()
    def job_status(job_ids: list[str], cluster: str = "slurm") -> list[dict[str, Any]]:
        """Query Slurm job states (`squeue`-first with `sacct` fallback and `.batch` MaxRSS)."""
        statuses = hpc.status(job_ids, cluster=cluster)
        return [s.model_dump(mode="json") for s in statuses]

    @server.tool()
    def cancel_job(job_id: str, cluster: str = "slurm") -> dict[str, Any]:
        """Cancel a Slurm job safely via validated job_id."""
        cancelled = hpc.cancel(job_id, cluster=cluster)
        return {"job_id": job_id, "cluster": cluster, "cancelled": cancelled}

    @server.tool()
    def list_cluster_profiles() -> list[dict[str, Any]]:
        """List configured cluster/host profiles using SSH config aliases."""
        return [prof.model_dump(mode="json") for prof in hpc.list_profiles()]

    return server


def main() -> None:
    """Entrypoint for the `lemmata-hpc-mcp` stdio MCP server."""
    server = build_mcp_server()
    server.run()


if __name__ == "__main__":
    main()
