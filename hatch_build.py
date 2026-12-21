from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


def _load_bundled_items(hook_path: Path) -> tuple[tuple[str, str], ...]:
    spec = importlib.util.spec_from_file_location(f"_lemmata_hook_{hook_path.parent.name}", hook_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load bundled-asset manifest from {hook_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    items: tuple[tuple[str, str], ...] = module._BUNDLED_ITEMS
    return items


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel":
            return
        root = Path(self.root).resolve()
        force_include = build_data.setdefault("force_include", {})
        manifest_targets = (
            (root / "packages" / "lemmata-cli" / "hatch_build.py", "lemmata_cli/_bundled"),
            (root / "packages" / "lemmata-upstream" / "hatch_build.py", "lemmata_upstream/_bundled"),
        )
        for hook_path, dest_prefix in manifest_targets:
            for src_rel, dest_rel in _load_bundled_items(hook_path):
                src = root / src_rel
                if not src.exists():
                    raise FileNotFoundError(f"Declared bundled asset missing: {src}")
                force_include[str(src)] = f"{dest_prefix}/{dest_rel}"
