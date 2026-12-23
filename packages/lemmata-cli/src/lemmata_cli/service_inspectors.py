"""Tier 1 data inspection, Tier 2 declarative custom views, and Tier 3 Python/Marimo inspectors."""

from __future__ import annotations

import ast
import contextlib
import fnmatch
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

import yaml
from lemmata_core import (
    ComplexMode,
    InspectorCard,
    InspectorParamSpec,
    InspectorRunResult,
    StudyInspectorSpec,
    StudyViewSpec,
)
from lemmata_runs import inspect_data_file, slice_data_file
from pydantic import ValidationError

from lemmata_cli.service_base import _ServiceBase

_SENSITIVE_FILENAMES = frozenset({".env", ".npmrc", ".netrc", ".pypirc", "id_rsa", "id_ed25519"})
_SENSITIVE_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx"})
_SAFE_VIEW_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_VALID_COMPLEX_MODES = frozenset({"magnitude", "phase", "real", "imag", "both"})
_VIEW_SUFFIXES = frozenset({".yaml", ".yml", ".json"})
_SAFE_SUBPROCESS_ENV_KEYS = frozenset(
    {
        "PATH",
        "PYTHONPATH",
        "HOME",
        "USER",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TMPDIR",
        "TEMP",
        "TMP",
        "VIRTUAL_ENV",
    }
)
_MAX_STDERR_CHARS = 1500

_INSPECTOR_RUNNER_CODE = """
import contextlib
import importlib.util
import json
import math
import sys
from pathlib import Path


def _sanitize(val):
    if val is None or isinstance(val, bool | int | str):
        return val
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, dict):
        return {str(k): _sanitize(v) for k, v in val.items()}
    if isinstance(val, list | tuple):
        return [_sanitize(v) for v in val]
    if hasattr(val, "item") and callable(val.item):
        try:
            return _sanitize(val.item())
        except Exception:
            pass
    if hasattr(val, "tolist") and callable(val.tolist):
        try:
            return _sanitize(val.tolist())
        except Exception:
            pass
    return str(val)


def _main() -> int:
    script_path = Path(sys.argv[1]).resolve()
    raw_in = sys.stdin.read()
    ctx = json.loads(raw_in) if raw_in.strip() else {}
    real_stdout = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        spec = importlib.util.spec_from_file_location("lemmata_user_inspector", str(script_path))
        if spec is None or spec.loader is None:
            sys.stderr.write(f"Could not load inspector module: {script_path}\\n")
            return 1
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        inspect_fn = getattr(mod, "inspect", None)
        if not callable(inspect_fn):
            sys.stderr.write(f"Inspector module does not define callable inspect(ctx): {script_path}\\n")
            return 1
        result = inspect_fn(ctx)

    if isinstance(result, list):
        payload = {"cards": result}
    elif isinstance(result, dict):
        payload = result
    else:
        sys.stderr.write(f"inspect(ctx) must return a dict or list of cards, got {type(result).__name__}\\n")
        return 1

    clean = _sanitize(payload)
    real_stdout.write(json.dumps(clean, ensure_ascii=False, allow_nan=False))
    real_stdout.flush()
    return 0


raise SystemExit(_main())
""".strip()


def _resolve_confined_file(workspace: Path, raw_path: str) -> tuple[Path, str]:
    cleaned = raw_path.strip()
    if not cleaned or "\x00" in cleaned:
        raise ValueError("Invalid or empty file path")

    root_resolved = workspace.expanduser().resolve()
    p = Path(cleaned)
    try:
        candidate = p.resolve() if p.is_absolute() else (root_resolved / p).resolve()
    except OSError as exc:
        raise ValueError(f"Unable to resolve path {raw_path!r}: {exc}") from exc

    if not candidate.is_relative_to(root_resolved):
        raise ValueError(f"Forbidden path escapes workspace: {raw_path!r}")

    rel = candidate.relative_to(root_resolved)
    if any(part == ".git" for part in rel.parts):
        raise ValueError(f"Forbidden access to .git path: {raw_path!r}")

    name_low = candidate.name.lower()
    if (
        name_low in _SENSITIVE_FILENAMES
        or name_low.startswith(".env.")
        or candidate.suffix.lower() in _SENSITIVE_SUFFIXES
    ):
        raise ValueError(f"Forbidden access to sensitive file: {raw_path!r}")

    return candidate, rel.as_posix()


def _slugify_view_id(raw: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", raw.strip().lower()).strip("._-")
    if not slug or not slug[0].isalnum():
        slug = f"view-{slug}" if slug else "view"
    slug = slug.replace("..", "-")[:64].rstrip("._-")
    return slug or "view"


def _validate_safe_view_id(view_id: str) -> str:
    cleaned = view_id.strip()
    if not cleaned or ".." in cleaned or not _SAFE_VIEW_ID_RE.match(cleaned):
        raise ValueError(
            f"Invalid view id {view_id!r}; must match ^[A-Za-z0-9][A-Za-z0-9._-]{{0,63}}$"
        )
    return cleaned


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def _sanitize_json_value(val: Any) -> Any:
    if val is None or isinstance(val, bool | int | str):
        return val
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, Path):
        return str(val)
    if isinstance(val, dict):
        return {str(k): _sanitize_json_value(v) for k, v in val.items()}
    if isinstance(val, list | tuple):
        return [_sanitize_json_value(v) for v in val]
    return str(val)


def _matches_study(
    study_match: str | None,
    study_id: str,
    study_title: str,
    study_tags: list[str],
    *,
    explicit_run_ref: bool = False,
) -> bool:
    if explicit_run_ref:
        return True
    if study_match is None:
        return True
    pattern = study_match.strip()
    if not pattern or pattern == "*":
        return True
    if pattern == study_id or pattern in study_tags:
        return True
    pat_low = pattern.lower()
    if fnmatch.fnmatch(study_id.lower(), pat_low):
        return True
    return fnmatch.fnmatch(study_title.lower(), pat_low)


def _ast_has_top_level_inspect(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.FunctionDef) and node.name == "inspect"
        for node in tree.body
    )


def _ast_imports_marimo(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "marimo" or alias.name.startswith("marimo."):
                    return True
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "marimo" or mod.startswith("marimo."):
                return True
    return False


def _ast_extract_inspector_meta(tree: ast.Module) -> dict[str, Any] | None:
    for node in tree.body:
        value_node: ast.expr | None = None
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "LEMMATA_INSPECTOR" for t in node.targets):
                value_node = node.value
        elif isinstance(node, ast.AnnAssign) and (
            isinstance(node.target, ast.Name) and node.target.id == "LEMMATA_INSPECTOR"
        ):
            value_node = node.value
        if value_node is not None:
            try:
                parsed = ast.literal_eval(value_node)
            except (ValueError, SyntaxError, TypeError):
                return None
            return parsed if isinstance(parsed, dict) else None
    return None


def _script_has_inspect_fn(path: Path) -> bool:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return False
    return _ast_has_top_level_inspect(tree)


class _InspectorsMixin(_ServiceBase):
    if TYPE_CHECKING:
        def get_study_detail(
            self,
            study_id: str,
            *,
            include_thumbnails: bool = True,
        ) -> dict[str, Any] | None: ...

    def inspect_workspace_data_file(self, rel_path: str) -> dict[str, Any]:
        """Inspect a workspace-confined scientific data file (.h5, .npz, .npy, .csv, .tsv, .json)."""
        target, norm_rel = _resolve_confined_file(self.workspace, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"Data file not found: {norm_rel}")
        inspection = inspect_data_file(target, display_path=norm_rel)
        return dict(inspection.model_dump(mode="json"))

    def slice_workspace_data_file(
        self,
        rel_path: str,
        *,
        dataset: str = "",
        selection: str = ":",
        complex_mode: str = "magnitude",
        max_points_1d: int = 512,
        max_grid_2d: int = 64,
    ) -> dict[str, Any]:
        """Slice a workspace-confined scientific data file into a bounded JSON-safe payload."""
        target, norm_rel = _resolve_confined_file(self.workspace, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"Data file not found: {norm_rel}")
        mode_clean = complex_mode.strip().lower()
        if mode_clean not in _VALID_COMPLEX_MODES:
            raise ValueError(
                f"Unsupported complex_mode {complex_mode!r}; expected one of {sorted(_VALID_COMPLEX_MODES)}"
            )
        payload = slice_data_file(
            target,
            dataset=dataset,
            selection=selection,
            complex_mode=cast(ComplexMode, mode_clean),
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            display_path=norm_rel,
        )
        return dict(payload.model_dump(mode="json"))

    def _discover_custom_views(
        self,
        study_id: str,
        study_title: str,
        study_tags: list[str],
        run_view_paths: list[str],
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        candidates: list[tuple[Path, str, bool]] = []
        seen_paths: set[Path] = set()
        warnings: list[dict[str, str]] = []

        for rel_dir in (".lemmata/views", "studies/views"):
            base_dir = self.workspace / rel_dir
            if not base_dir.is_dir():
                continue
            for item in sorted(base_dir.iterdir(), key=lambda p: p.name):
                if not item.is_file() or item.suffix.lower() not in _VIEW_SUFFIXES:
                    continue
                try:
                    resolved, rel_posix = _resolve_confined_file(self.workspace, str(item))
                except ValueError as exc:
                    warnings.append({"path": str(item.name), "error": str(exc)})
                    continue
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    candidates.append((resolved, rel_posix, False))

        explicit_resolved: set[Path] = set()
        for raw_p in run_view_paths:
            if not raw_p or not str(raw_p).strip():
                continue
            try:
                resolved, rel_posix = _resolve_confined_file(self.workspace, str(raw_p))
            except ValueError as exc:
                warnings.append({"path": str(raw_p), "error": str(exc)})
                continue
            if not resolved.is_file():
                warnings.append({"path": rel_posix, "error": f"View file not found: {rel_posix}"})
                continue
            explicit_resolved.add(resolved)
            if resolved not in seen_paths:
                seen_paths.add(resolved)
                candidates.append((resolved, rel_posix, True))

        views: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for file_path, rel_path, explicit_flag in candidates:
            is_explicit = explicit_flag or (file_path in explicit_resolved)
            try:
                text = file_path.read_text(encoding="utf-8")
                if file_path.suffix.lower() == ".json":
                    parsed = json.loads(text)
                else:
                    parsed = yaml.safe_load(text)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, yaml.YAMLError) as exc:
                warnings.append({"path": rel_path, "error": str(exc)})
                continue

            if parsed is None:
                warnings.append({"path": rel_path, "error": "Empty view file"})
                continue

            raw_items: list[Any]
            if isinstance(parsed, dict) and isinstance(parsed.get("views"), list):
                raw_items = list(parsed["views"])
            elif isinstance(parsed, dict):
                raw_items = [parsed]
            elif isinstance(parsed, list):
                raw_items = list(parsed)
            else:
                warnings.append(
                    {
                        "path": rel_path,
                        "error": f"Expected view mapping or list under 'views', got {type(parsed).__name__}",
                    }
                )
                continue

            for idx, raw_item in enumerate(raw_items):
                if not isinstance(raw_item, dict):
                    warnings.append(
                        {
                            "path": rel_path,
                            "error": f"View entry #{idx + 1} must be a mapping, got {type(raw_item).__name__}",
                        }
                    )
                    continue
                item_data = dict(raw_item)
                if not str(item_data.get("id") or "").strip():
                    stem = file_path.stem
                    item_data["id"] = stem if len(raw_items) == 1 else f"{stem}-{idx + 1}"
                item_data["source_path"] = rel_path
                try:
                    spec = StudyViewSpec.model_validate(item_data)
                except (ValidationError, ValueError, TypeError) as exc:
                    warnings.append({"path": rel_path, "error": str(exc)})
                    continue

                if not _matches_study(
                    spec.study_match,
                    study_id,
                    study_title,
                    study_tags,
                    explicit_run_ref=is_explicit,
                ):
                    continue
                if spec.id in seen_ids:
                    continue
                seen_ids.add(spec.id)
                views.append(dict(spec.model_dump(mode="json")))

        return views, warnings

    def save_custom_view(self, view_payload: dict[str, Any]) -> dict[str, Any]:
        """Validate and atomically persist a Tier 2 `StudyViewSpec` into `.lemmata/views/<id>.yaml`."""
        if not isinstance(view_payload, dict):
            raise ValueError("view_payload must be a dictionary")

        data = dict(view_payload)
        raw_id = data.get("id")
        if raw_id is not None and str(raw_id).strip():
            safe_id = _validate_safe_view_id(str(raw_id))
        else:
            title = str(data.get("title") or "").strip()
            safe_id = _validate_safe_view_id(_slugify_view_id(title or "custom-view"))

        data["id"] = safe_id
        rel_path = f".lemmata/views/{safe_id}.yaml"
        data["source_path"] = rel_path

        spec = StudyViewSpec.model_validate(data)
        views_dir = (self.workspace / ".lemmata" / "views").resolve()
        target = (views_dir / f"{spec.id}.yaml").resolve()
        if not target.is_relative_to(views_dir):
            raise ValueError(f"Refusing to write view outside .lemmata/views: {spec.id!r}")

        to_dump = spec.model_dump(mode="json", exclude_none=True)
        to_dump.pop("source_path", None)
        yaml_text = yaml.safe_dump(to_dump, sort_keys=False, allow_unicode=True)
        _atomic_write_text(target, yaml_text)

        return {
            "saved": True,
            "path": rel_path,
            "view": dict(spec.model_dump(mode="json")),
        }

    def delete_custom_view(self, view_id: str) -> dict[str, Any]:
        """Delete a persisted view strictly confined to `.lemmata/views/<safe_id>.{yaml,yml,json}`."""
        safe_id = _validate_safe_view_id(view_id)
        views_dir = (self.workspace / ".lemmata" / "views").resolve()
        deleted = False
        if views_dir.is_dir():
            for ext in (".yaml", ".yml", ".json"):
                candidate = views_dir / f"{safe_id}{ext}"
                if not candidate.exists() and not candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
                if not resolved.is_relative_to(views_dir):
                    raise ValueError(f"Refusing to delete view escaping .lemmata/views: {view_id!r}")
                if candidate.is_file():
                    candidate.unlink()
                    deleted = True
        return {"deleted": deleted, "view_id": safe_id}

    def _parse_inspector_ast(self, path: Path, rel_path: str) -> StudyInspectorSpec | None:
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (OSError, UnicodeDecodeError, SyntaxError):
            return None

        is_marimo = _ast_imports_marimo(tree)
        kind: Literal["python", "marimo"] = "marimo" if is_marimo else "python"
        has_inspect = _ast_has_top_level_inspect(tree)
        meta = _ast_extract_inspector_meta(tree)

        if kind == "python" and meta is None and not has_inspect:
            return None

        meta_dict = meta or {}
        docstring = (ast.get_docstring(tree) or "").strip()

        raw_id = str(meta_dict.get("id") or path.stem).strip() or path.stem
        default_name = path.stem.replace("_", " ").replace("-", " ").strip().title() or raw_id
        name = str(meta_dict.get("name") or default_name).strip() or default_name
        description = (
            str(meta_dict["description"]).strip()
            if meta_dict.get("description") is not None
            else docstring
        )
        raw_match = meta_dict.get("study_match")
        study_match = str(raw_match).strip() if raw_match is not None and str(raw_match).strip() else None

        params: list[InspectorParamSpec] = []
        raw_params = meta_dict.get("params")
        if isinstance(raw_params, list):
            for entry in raw_params:
                if isinstance(entry, dict):
                    with contextlib.suppress(ValidationError, ValueError, TypeError):
                        params.append(InspectorParamSpec.model_validate(entry))

        return StudyInspectorSpec(
            id=raw_id,
            name=name,
            path=rel_path,
            kind=kind,
            description=description,
            study_match=study_match,
            params=params,
        )

    def _discover_inspectors(
        self,
        study_id: str,
        study_title: str,
        study_tags: list[str],
        run_inspector_paths: list[str],
    ) -> list[dict[str, Any]]:
        candidates: list[tuple[Path, str, bool]] = []
        seen_paths: set[Path] = set()

        inspectors_dir = self.workspace / "inspectors"
        if inspectors_dir.is_dir():
            for item in sorted(inspectors_dir.glob("*.py"), key=lambda p: p.name):
                if not item.is_file() or item.name == "__init__.py":
                    continue
                try:
                    resolved, rel_posix = _resolve_confined_file(self.workspace, str(item))
                except ValueError:
                    continue
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    candidates.append((resolved, rel_posix, False))

        explicit_resolved: set[Path] = set()
        for raw_p in run_inspector_paths:
            if not raw_p or not str(raw_p).strip():
                continue
            try:
                resolved, rel_posix = _resolve_confined_file(self.workspace, str(raw_p))
            except ValueError:
                continue
            if not resolved.is_file() or resolved.suffix.lower() != ".py":
                continue
            explicit_resolved.add(resolved)
            if resolved not in seen_paths:
                seen_paths.add(resolved)
                candidates.append((resolved, rel_posix, True))

        discovered: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for file_path, rel_path, explicit_flag in candidates:
            is_explicit = explicit_flag or (file_path in explicit_resolved)
            spec = self._parse_inspector_ast(file_path, rel_path)
            if spec is None:
                continue
            if not _matches_study(
                spec.study_match,
                study_id,
                study_title,
                study_tags,
                explicit_run_ref=is_explicit,
            ):
                continue
            if spec.id in seen_ids:
                continue
            seen_ids.add(spec.id)
            discovered.append(dict(spec.model_dump(mode="json")))

        return discovered

    def run_study_inspector(
        self,
        study_id: str,
        inspector_id: str,
        *,
        params: dict[str, Any] | None = None,
        timeout_s: float = 20.0,
    ) -> dict[str, Any]:
        """Run a registered Tier 3 inspector in a bounded, shell-free subprocess."""
        sid = study_id.strip()
        iid = inspector_id.strip()
        if not sid:
            raise ValueError("Missing study_id")
        if not iid:
            raise ValueError("Missing inspector_id")
        if "/" in iid or "\\" in iid or ".." in iid:
            raise ValueError(f"Invalid inspector_id (path traversal rejected): {inspector_id!r}")

        bounded_timeout = max(0.1, min(300.0, float(timeout_s)))

        detail = self.get_study_detail(sid, include_thumbnails=False)
        if detail is None:
            raise KeyError(f"Study not found: {sid}")

        inspectors_raw = detail.get("inspectors") or []
        spec = next(
            (item for item in inspectors_raw if isinstance(item, dict) and item.get("id") == iid),
            None,
        )
        if spec is None:
            raise KeyError(f"Inspector not found for study {sid}: {iid}")

        abs_script, rel_script = _resolve_confined_file(self.workspace, str(spec["path"]))
        if not abs_script.is_file():
            raise FileNotFoundError(f"Inspector script not found: {rel_script}")

        title = str(spec.get("name") or iid)

        if spec.get("kind") == "marimo" and not _script_has_inspect_fn(abs_script):
            marimo_md = (
                f"This inspector is an interactive Marimo notebook (`{rel_script}`).\n\n"
                f"Launch it locally from your workspace:\n\n"
                f"```bash\nuv run marimo edit {rel_script}\n```\n\n"
                f"Or run as an interactive app:\n\n"
                f"```bash\nuv run marimo run {rel_script}\n```"
            )
            return dict(
                InspectorRunResult(
                    ok=True,
                    inspector_id=iid,
                    title=title,
                    cards=[
                        InspectorCard(
                            kind="markdown",
                            title="Marimo Interactive App",
                            markdown=marimo_md,
                        )
                    ],
                ).model_dump(mode="json")
            )

        ctx = _sanitize_json_value(
            {
                "study_id": sid,
                "workspace": str(self.workspace),
                "title": detail.get("title", ""),
                "constant_params": detail.get("constant_params", {}),
                "varying_params": detail.get("varying_params", {}),
                "runs": detail.get("runs", []),
                "hdf5_files": detail.get("hdf5_files", []),
                "data_files": detail.get("data_files", []),
                "params": dict(params or {}),
            }
        )
        ctx_json = json.dumps(ctx, ensure_ascii=False, allow_nan=False)

        safe_env = {k: v for k, v in os.environ.items() if k in _SAFE_SUBPROCESS_ENV_KEYS}
        safe_env["MPLBACKEND"] = "Agg"

        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-c", _INSPECTOR_RUNNER_CODE, str(abs_script)],
                input=ctx_json,
                text=True,
                capture_output=True,
                cwd=str(self.workspace),
                timeout=bounded_timeout,
                env=safe_env,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
            raw_err = exc.stderr
            stderr_text = (
                raw_err.decode("utf-8", errors="replace")
                if isinstance(raw_err, bytes)
                else str(raw_err or "")
            )
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error=f"Inspector timed out after {bounded_timeout:g}s",
                    stderr_excerpt=stderr_text[-_MAX_STDERR_CHARS:],
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        duration_ms = round((time.monotonic() - t0) * 1000.0, 2)
        stderr_excerpt = (proc.stderr or "")[-_MAX_STDERR_CHARS:]

        if proc.returncode != 0:
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error=f"Inspector exited with code {proc.returncode}",
                    stderr_excerpt=stderr_excerpt,
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        try:
            parsed_out = json.loads(proc.stdout or "")
        except json.JSONDecodeError as exc:
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error=f"Inspector returned invalid JSON: {exc}",
                    stderr_excerpt=stderr_excerpt,
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        if not isinstance(parsed_out, dict):
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error=f"Inspector output must be a JSON object, got {type(parsed_out).__name__}",
                    stderr_excerpt=stderr_excerpt,
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        raw_cards = parsed_out.get("cards", [])
        if not isinstance(raw_cards, list):
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error="Inspector output 'cards' must be a list",
                    stderr_excerpt=stderr_excerpt,
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        try:
            validated_cards: list[InspectorCard] = []
            for raw_card in raw_cards:
                card = InspectorCard.model_validate(raw_card)
                if card.kind == "figure" and card.figure_path:
                    try:
                        fig_abs, fig_rel = _resolve_confined_file(self.workspace, card.figure_path)
                    except ValueError:
                        card = card.model_copy(
                            update={"figure_path": None, "figure_url": None, "figure_data_uri": None}
                        )
                    else:
                        if fig_abs.is_file():
                            card = card.model_copy(
                                update={
                                    "figure_path": fig_rel,
                                    "figure_url": self._api_file_url(fig_rel),
                                    "figure_data_uri": self._cached_thumbnail_data_uri(fig_rel),
                                }
                            )
                validated_cards.append(card)

            envelope = InspectorRunResult(
                ok=bool(parsed_out.get("ok", True)),
                inspector_id=iid,
                title=str(parsed_out.get("title") or title),
                cards=validated_cards,
                error=str(parsed_out["error"]) if parsed_out.get("error") is not None else None,
                stderr_excerpt=stderr_excerpt,
                duration_ms=duration_ms,
            )
        except (ValidationError, ValueError, TypeError) as exc:
            return dict(
                InspectorRunResult(
                    ok=False,
                    inspector_id=iid,
                    title=title,
                    error=f"Inspector output failed schema validation: {exc}",
                    stderr_excerpt=stderr_excerpt,
                    duration_ms=duration_ms,
                ).model_dump(mode="json")
            )

        return dict(envelope.model_dump(mode="json"))
