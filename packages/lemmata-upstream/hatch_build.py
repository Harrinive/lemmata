from __future__ import annotations

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

_BUNDLED_ITEMS: tuple[tuple[str, str], ...] = (
    ("upstream/registry.yaml", "registry.yaml"),
    ("upstream/status.json", "status.json"),
    ("upstream/swap-playbooks", "upstream/swap-playbooks"),
    ("docs/study/02-repo-audits/_scores_index.json", "docs/study/02-repo-audits/_scores_index.json"),
)


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        pkg_root = Path(self.root).resolve()
        if (pkg_root / "src" / "lemmata_upstream" / "_bundled" / "registry.yaml").is_file():
            return
        repo_root = pkg_root.parent.parent
        if not (repo_root / "upstream" / "registry.yaml").is_file():
            return

        prefix = (
            "src/lemmata_upstream/_bundled"
            if self.target_name == "sdist"
            else "lemmata_upstream/_bundled"
        )
        force_include = build_data.setdefault("force_include", {})
        for src_rel, dest_rel in _BUNDLED_ITEMS:
            src = repo_root / src_rel
            if not src.exists():
                raise FileNotFoundError(f"Declared bundled asset missing: {src}")
            force_include[str(src)] = f"{prefix}/{dest_rel}"
