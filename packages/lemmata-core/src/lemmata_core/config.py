"""Project and harness configuration contracts (`lemmata.yaml`)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class HostProfile(BaseModel):
    """Connection metadata referencing an alias in `~/.ssh/config` (never stores secrets)."""

    name: str
    ssh_alias: str | None = None
    role: Literal["laptop", "agent_server", "compute_cluster", "hybrid"] = "hybrid"
    scheduler: Literal["none", "slurm"] = "none"
    work_root: str | None = None
    scratch_root: str | None = None
    default_account: str | None = None
    default_partition: str | None = None
    notes: str = ""


class AdapterSelection(BaseModel):
    """Maps each harness capability to an active adapter id and ordered fallback ids."""

    shell: str = "acpira"
    shell_fallbacks: list[str] = Field(
        default_factory=lambda: ["deepseek-harness", "codeg", "claw-orchestrator"]
    )
    sim_store: str = "sillon"
    sim_store_fallbacks: list[str] = Field(default_factory=lambda: ["trackio", "signac"])
    hpc_runner: str = "srunx"
    hpc_runner_fallbacks: list[str] = Field(
        default_factory=lambda: ["slurm-mcp-server", "row"]
    )
    hdf5_viewer: str = "h5grove"
    hdf5_viewer_fallbacks: list[str] = Field(
        default_factory=lambda: ["vscode-h5web", "rerun"]
    )
    knowledge_graph: str = "lemmata-kg"
    knowledge_graph_fallbacks: list[str] = Field(
        default_factory=lambda: ["trackinizer", "omnigraph"]
    )
    cleanup_oracle: str = "lemmata-gc"
    literature: str = "zotero-arxiv"


class SideChatShimFlags(BaseModel):
    """Feature flags for zero-fork Acpira side-chat shims tracked under hotic/acpira#19.

    Toggle individual shims off as native support lands upstream in hotic/acpira.
    """

    upstream_issue: str = "hotic/acpira#19"
    lineage_prompt_hook: bool = False
    nested_tree_panel: bool = False
    draft_to_parent: bool = False
    readonly_permission_guard: bool = False


class LayoutPaths(BaseModel):
    """Non-dogmatic project directory defaults configurable per physics repo."""

    conventions_file: str = "conventions.yaml"
    knowledge_dir: str = "knowledge"
    claims_dir: str = "knowledge/claims"
    events_log: str = "knowledge/events.jsonl"
    backtracks_file: str = "knowledge/BACKTRACKS.md"
    runs_dir: str = "runs"
    research_state_dir: str = ".research"
    trash_dir: str = ".research/trash"
    paper_dir: str = "paper"
    notebooks_dir: str = "notebooks"
    contracts_dir: str = "contracts"


class CuratorConfig(BaseModel):
    """Settings for the non-blocking background Knowledge Curator."""

    backend: Literal["auto", "acpira", "claude_cli", "codex_cli", "off"] = "auto"
    debounce_seconds: float = 12.0
    model: str | None = None


class LemmataConfig(BaseModel):
    """Top-level `lemmata.yaml` configuration for a physics research project."""

    schema_version: int = 1
    project_name: str = "physics-project"
    domain: str = "general-physics"
    adapters: AdapterSelection = Field(default_factory=AdapterSelection)
    sidechat_shims: SideChatShimFlags = Field(default_factory=SideChatShimFlags)
    curator: CuratorConfig = Field(default_factory=CuratorConfig)
    paths: LayoutPaths = Field(default_factory=LayoutPaths)
    hosts: dict[str, HostProfile] = Field(default_factory=dict)
    protected_binary_globs: list[str] = Field(
        default_factory=lambda: [
            "*.h5",
            "*.hdf5",
            "*.npz",
            "*.zarr",
            "*.ckpt",
            "*.jld2",
        ]
    )
    trash_retention_days: int = 14
    max_auto_pull_mb: float = 20.0


def load_lemmata_config(path: Path) -> LemmataConfig:
    """Load `lemmata.yaml`, returning defaults if missing."""
    if not path.exists():
        return LemmataConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return LemmataConfig.model_validate(data)


def save_lemmata_config(config: LemmataConfig, path: Path) -> None:
    """Write `lemmata.yaml` deterministically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
