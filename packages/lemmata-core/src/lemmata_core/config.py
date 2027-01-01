"""Project and workbench configuration contracts (`lemmata/config.yaml`)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

LEMMATA_DIR = "lemmata"
LOCAL_STATE_DIR = ".lemmata"

CONFIG_REL = "lemmata/config.yaml"
CONVENTIONS_REL = "lemmata/conventions.yaml"
BACKTRACKS_REL = "lemmata/BACKTRACKS.md"
CLAIMS_REL = "lemmata/claims"
NOTES_REL = "lemmata/notes"
LENSES_REL = "lemmata/lenses"
TRACKED_RECEIPTS_REL = "lemmata/receipts"
VIEWS_REL = "lemmata/views"
CONTRACTS_REL = "lemmata/contracts"
RUNS_JSONL_REL = "lemmata/runs.jsonl"
FIGURES_JSONL_REL = "lemmata/figures.jsonl"

LOCAL_RECEIPTS_REL = ".lemmata/receipts"
DEFAULT_EVENTS_REL = ".lemmata/events.jsonl"
DEFAULT_CURATOR_STATE_REL = ".lemmata/kg_curator_state.json"
RUNS_DB_REL = ".lemmata/runs.sqlite"
KG_DB_REL = ".lemmata/kg.sqlite"
TRASH_REL = ".lemmata/trash"


def workspace_config_path(root: Path | str) -> Path:
    """Return the canonical `lemmata/config.yaml` path for a project workspace."""
    return Path(root) / CONFIG_REL


def is_initialized_workspace(root: Path | str) -> bool:
    """Return True iff `root` has tracked Lemmata project markers or local Lemmata state."""
    ws = Path(root)
    if not ws.is_dir():
        return False
    return (
        (ws / CONFIG_REL).is_file()
        or (ws / CONVENTIONS_REL).is_file()
        or (ws / CLAIMS_REL).is_dir()
        or (ws / NOTES_REL).is_dir()
        or (ws / BACKTRACKS_REL).is_file()
        or (ws / RUNS_JSONL_REL).is_file()
        or (ws / FIGURES_JSONL_REL).is_file()
        or (ws / RUNS_DB_REL).is_file()
        or (ws / LOCAL_STATE_DIR / "change_history.json").is_file()
        or (ws / LOCAL_STATE_DIR / "activity.json").is_file()
    )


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
    """Maps each workbench capability to an active adapter id and ordered fallback ids."""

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


class LayoutPaths(BaseModel):
    """Canonical runtime paths plus configurable publication layout metadata."""

    conventions_file: str = CONVENTIONS_REL
    knowledge_dir: str = LEMMATA_DIR
    claims_dir: str = CLAIMS_REL
    notes_dir: str = NOTES_REL
    lenses_dir: str = LENSES_REL
    receipts_dir: str = TRACKED_RECEIPTS_REL
    local_receipts_dir: str = LOCAL_RECEIPTS_REL
    views_dir: str = VIEWS_REL
    runs_jsonl: str = RUNS_JSONL_REL
    figures_jsonl: str = FIGURES_JSONL_REL
    events_log: str = DEFAULT_EVENTS_REL
    backtracks_file: str = BACKTRACKS_REL
    runs_dir: str = "runs"
    research_state_dir: str = LOCAL_STATE_DIR
    trash_dir: str = TRASH_REL
    paper_dir: str = "paper"
    notebooks_dir: str = "notebooks"
    contracts_dir: str = CONTRACTS_REL

    @model_validator(mode="after")
    def supported_runtime_paths(self) -> LayoutPaths:
        for name in (
            "conventions_file",
            "knowledge_dir",
            "claims_dir",
            "notes_dir",
            "lenses_dir",
            "receipts_dir",
            "local_receipts_dir",
            "views_dir",
            "runs_jsonl",
            "figures_jsonl",
            "events_log",
            "backtracks_file",
            "runs_dir",
            "research_state_dir",
            "trash_dir",
        ):
            expected = type(self).model_fields[name].default
            if getattr(self, name) != expected:
                raise ValueError(
                    f"Unsupported paths.{name} override; expected {expected!r}. "
                    "Existing files have not been migrated or rewritten."
                )
        return self


class CuratorConfig(BaseModel):
    """Settings for the non-blocking background Knowledge Curator and Figure Presenter."""

    backend: Literal["auto", "acpira", "agy_cli", "claude_cli", "codex_cli", "off"] = "auto"
    debounce_seconds: float = 12.0
    model: str | None = None
    reasoning_effort: Literal["low", "medium", "high"] = "medium"
    max_output_tokens: int = 8192
    trigger_on_milestones: bool = True
    figure_polish_mode: Literal["off", "on_lint", "always"] = "always"


class LemmataConfig(BaseModel):
    """Top-level `lemmata/config.yaml` configuration for a physics research project."""

    schema_version: int = 2
    project_name: str = "physics-project"
    domain: str = "general-physics"
    adapters: AdapterSelection = Field(default_factory=AdapterSelection)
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
    vscode_workspace: str | None = None


def load_lemmata_config(path: Path) -> LemmataConfig:
    """Load `lemmata/config.yaml`, returning defaults if missing."""
    if not path.exists():
        return LemmataConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return LemmataConfig.model_validate(data)


def save_lemmata_config(config: LemmataConfig, path: Path) -> None:
    """Write `lemmata/config.yaml` deterministically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
