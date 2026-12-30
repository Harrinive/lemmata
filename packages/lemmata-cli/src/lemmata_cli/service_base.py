"""Shared workspace path and thumbnail helpers for `WorkbenchService` mixins."""

from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import Any

from lemmata_core import (
    CONVENTIONS_REL,
    LOCAL_STATE_DIR,
    RUNS_DB_REL,
    RUNS_JSONL_REL,
    RunCard,
    load_conventions,
    load_lemmata_config,
    workspace_config_path,
)
from lemmata_runs import LemmataRunStore

from lemmata_cli.service_formatting import (
    THUMBNAIL_MAX_WIDTH,
    _read_json_safe,
    _write_json_safe,
    encode_image_data_uri,
)


class _ServiceBase:
    workspace: Path
    _norm_path_cache: dict[str, str | None]

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.expanduser().resolve()
        self._norm_path_cache = {}
        load_lemmata_config(workspace_config_path(self.workspace))

    @property
    def _study_state_path(self) -> Path:
        return self.workspace / LOCAL_STATE_DIR / "study_state.json"

    @property
    def _thumbs_dir(self) -> Path:
        return self.workspace / LOCAL_STATE_DIR / "thumbs"

    def _load_study_state(self) -> dict[str, Any]:
        raw = _read_json_safe(self._study_state_path, {})
        return raw if isinstance(raw, dict) else {}

    def _save_study_state(self, data: dict[str, Any]) -> None:
        _write_json_safe(self._study_state_path, data)

    def _load_convention_labels(self) -> dict[str, str]:
        conv_path = self.workspace / CONVENTIONS_REL
        if not conv_path.is_file():
            return {}
        try:
            conv = load_conventions(conv_path)
            return dict(conv.labels)
        except Exception:
            return {}

    def _normalize_rel_path(self, rel_or_abs: str | Path) -> str | None:
        key = str(rel_or_abs)
        cache = self._norm_path_cache
        if key in cache:
            return cache[key]
        try:
            p = Path(rel_or_abs)
            full = p.expanduser().resolve() if p.is_absolute() else (self.workspace / p).resolve()
            result = (
                full.relative_to(self.workspace).as_posix()
                if full.is_relative_to(self.workspace)
                else None
            )
        except OSError:
            result = None
        if len(cache) >= 4096:
            cache.clear()
        cache[key] = result
        return result

    @staticmethod
    def _api_file_url(rel_path: str, *, width: int | None = None) -> str:
        base = f"/api/file?path={urllib.parse.quote(rel_path, safe='/')}"
        if width is not None and width > 0:
            return f"{base}&w={width}"
        return base

    def _cached_thumbnail_data_uri(
        self, rel_or_abs: str | Path, *, max_width: int = THUMBNAIL_MAX_WIDTH
    ) -> str | None:
        p = Path(rel_or_abs)
        abs_p = p if p.is_absolute() else (self.workspace / p)
        return encode_image_data_uri(
            abs_p,
            workspace=self.workspace,
            max_width=max_width,
            cache_dir=self._thumbs_dir,
        )

    def _load_run_cards(self) -> list[RunCard]:
        sqlite_path = self.workspace / RUNS_DB_REL
        jsonl_path = self.workspace / RUNS_JSONL_REL
        if sqlite_path.is_file():
            try:
                store = LemmataRunStore(self.workspace)
                cards = list(store.list_runs(limit=2500))
                if cards or not jsonl_path.is_file():
                    return cards
            except Exception:
                pass
        if jsonl_path.is_file():
            cards_by_id: dict[str, RunCard] = {}
            for line in jsonl_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    card = RunCard.model_validate_json(line)
                    cards_by_id[card.run_id] = card
                except Exception:
                    continue
            return list(cards_by_id.values())
        return []

