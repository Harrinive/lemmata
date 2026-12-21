"""3-tier AST Python code versioning (source, AST, and literal-normalized logic hashes).

Inspired by `balerat/sillon`'s `codeversion.py` (Apache-2.0):
- `source_hash`: exact SHA-256 of UTF-8 source text (sensitive to comments and formatting).
- `ast_hash`: SHA-256 of canonical AST dump without line/col info (ignores comments/formatting,
  sensitive to literal values and structure).
- `logic_hash`: SHA-256 of literal-normalized AST (ignores comments, formatting, docstrings,
  and tuned numeric/string constants so equation/sign/formula bugs are isolated across sweeps).
"""

from __future__ import annotations

import ast
import copy
import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

_CONST_SENTINEL = "\x00const"


class CodeVersion(BaseModel):
    """Three-tier code fingerprint separating cosmetic, constant, and equation changes."""

    source_hash: str
    ast_hash: str
    logic_hash: str
    files: dict[str, dict[str, str]] = Field(default_factory=dict)


def _strip_docstrings(tree: ast.AST) -> ast.AST:
    """Remove leading docstring expression statements from modules, classes, and functions."""
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                node.body = node.body[1:]
    return tree


class _NormalizeLiterals(ast.NodeTransformer):
    """Replace all AST literal constants with a canonical sentinel while keeping operators."""

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        return ast.copy_location(ast.Constant(value=_CONST_SENTINEL), node)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_python_source(source: str, *, filename: str = "<string>") -> CodeVersion:
    """Compute 3-tier (`source_hash`, `ast_hash`, `logic_hash`) fingerprints for Python source."""
    normalized_source = source.replace("\r\n", "\n").replace("\r", "\n")
    source_hash = _sha256_text(normalized_source)

    try:
        tree = ast.parse(normalized_source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Failed to parse Python source {filename}: {exc}") from exc

    ast_dump = ast.dump(tree, include_attributes=False)
    ast_hash = _sha256_text(ast_dump)

    logic_tree = copy.deepcopy(tree)
    _strip_docstrings(logic_tree)
    logic_tree = _NormalizeLiterals().visit(logic_tree)
    ast.fix_missing_locations(logic_tree)
    logic_dump = ast.dump(logic_tree, include_attributes=False)
    logic_hash = _sha256_text(logic_dump)

    return CodeVersion(
        source_hash=source_hash,
        ast_hash=ast_hash,
        logic_hash=logic_hash,
        files={
            filename: {
                "source_hash": source_hash,
                "ast_hash": ast_hash,
                "logic_hash": logic_hash,
            }
        },
    )


def hash_python_file(path: Path) -> CodeVersion:
    """Compute 3-tier AST fingerprints for one Python file."""
    file_path = Path(path)
    source = file_path.read_text(encoding="utf-8")
    return hash_python_source(source, filename=file_path.name)


def hash_python_files(
    paths: Sequence[Path | str], *, root: Path | None = None
) -> CodeVersion:
    """Compute deterministic aggregate 3-tier hashes across multiple Python source files."""
    resolved_root = root.resolve() if root is not None else None
    per_file: dict[str, dict[str, str]] = {}

    for raw in paths:
        file_path = Path(raw)
        resolved = file_path.resolve()
        if resolved_root is not None and resolved.is_relative_to(resolved_root):
            key = resolved.relative_to(resolved_root).as_posix()
        else:
            key = file_path.as_posix()
        version = hash_python_source(file_path.read_text(encoding="utf-8"), filename=key)
        per_file[key] = {
            "source_hash": version.source_hash,
            "ast_hash": version.ast_hash,
            "logic_hash": version.logic_hash,
        }

    ordered_keys = sorted(per_file)
    source_agg = hashlib.sha256()
    ast_agg = hashlib.sha256()
    logic_agg = hashlib.sha256()

    for key in ordered_keys:
        entry = per_file[key]
        key_bytes = key.encode("utf-8")
        source_agg.update(key_bytes + b"\0" + entry["source_hash"].encode("ascii") + b"\n")
        ast_agg.update(key_bytes + b"\0" + entry["ast_hash"].encode("ascii") + b"\n")
        logic_agg.update(key_bytes + b"\0" + entry["logic_hash"].encode("ascii") + b"\n")

    return CodeVersion(
        source_hash=source_agg.hexdigest(),
        ast_hash=ast_agg.hexdigest(),
        logic_hash=logic_agg.hexdigest(),
        files={k: per_file[k] for k in ordered_keys},
    )


def classify_code_change(
    before: CodeVersion, after: CodeVersion
) -> Literal["same", "cosmetic", "constants", "logic_changed"]:
    """Classify the difference between two `CodeVersion` fingerprints."""
    if before.source_hash == after.source_hash:
        return "same"
    if before.ast_hash == after.ast_hash:
        return "cosmetic"
    if before.logic_hash == after.logic_hash:
        return "constants"
    return "logic_changed"
