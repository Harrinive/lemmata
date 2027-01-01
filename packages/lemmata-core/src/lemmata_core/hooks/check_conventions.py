"""Stage-0 safety hook: check ASSERT_CONVENTION drift and NaN/Inf in JSON/CSV outputs.

Pure Python stdlib (optional PyYAML). Invoked via `lemmata hook after-turn`,
`lemmata hook check-conventions`, `lemmata hook before-edit`, Acpira plugin hooks,
and `lemmata_kg.terminal_checks`.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_CONVENTIONS_REL = "lemmata/conventions.yaml"

ASSERT_CONVENTION_START_RE = re.compile(r"ASSERT_CONVENTION\s*\(")

DEFAULT_CONVENTIONS: dict[str, str] = {
    "hbar": "1",
    "fourier_sign": "exp(-i*omega*t)",
}

_NONFINITE_TOKENS = frozenset(
    {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}
)

_CONVENTION_EXTS = frozenset({".py", ".tex", ".md"})
_SUMMARY_EXTS = frozenset({".json", ".csv"})


def is_lemmata_research_workspace(cwd: Path) -> bool:
    """Return True iff `cwd` contains tracked Lemmata project markers under `lemmata/`."""
    lemmata_dir = cwd / "lemmata"
    if not lemmata_dir.is_dir():
        return False
    return (
        (lemmata_dir / "config.yaml").is_file()
        or (lemmata_dir / "conventions.yaml").is_file()
        or (lemmata_dir / "claims").is_dir()
        or (lemmata_dir / "BACKTRACKS.md").is_file()
        or (lemmata_dir / "runs.jsonl").is_file()
        or (lemmata_dir / "figures.jsonl").is_file()
        or (lemmata_dir / "contracts").is_dir()
    )


def _strip_quotes(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in {"'", '"'}:
        return s[1:-1]
    return s


def load_locked_conventions(conv_path: Path) -> dict[str, str]:
    """Load `lemmata/conventions.yaml` into a flat string map (stdlib fallback if PyYAML unavailable)."""
    locked = dict(DEFAULT_CONVENTIONS)
    if not conv_path.is_file():
        return locked

    text = conv_path.read_text(encoding="utf-8")
    try:
        import yaml

        data = yaml.safe_load(text) or {}
        if isinstance(data, dict):
            for k, v in data.items():
                if k == "schema_version":
                    continue
                if k == "custom" and isinstance(v, dict):
                    for ck, cv in v.items():
                        locked[str(ck)] = str(cv)
                elif v is not None:
                    locked[str(k)] = str(v)
        return locked
    except ImportError:
        pass

    in_custom = False
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line.strip() == "custom:":
            in_custom = True
            continue
        if not raw_line.startswith((" ", "\t")):
            in_custom = False
        if ":" not in line:
            continue
        key_raw, val_raw = line.split(":", 1)
        key = key_raw.strip()
        val = _strip_quotes(val_raw.strip())
        if not key or key == "schema_version" or val in {"", "null", "~", "None", "{}"}:
            continue
        if val.lower() == "true":
            val = "True"
        elif val.lower() == "false":
            val = "False"
        if in_custom or key:
            locked[key] = val
    return locked


def _extract_assertions_from_line(line: str) -> list[tuple[str, str]]:
    """Extract `(key, expected)` pairs from `ASSERT_CONVENTION(...)` supporting nested parens."""
    out: list[tuple[str, str]] = []
    pos = 0
    while True:
        match = ASSERT_CONVENTION_START_RE.search(line, pos)
        if not match:
            break
        start = match.end()
        depth = 1
        idx = start
        while idx < len(line) and depth > 0:
            if line[idx] == "(":
                depth += 1
            elif line[idx] == ")":
                depth -= 1
            idx += 1
        if depth != 0:
            pos = start
            continue
        inner = line[start : idx - 1]
        if "==" in inner:
            key_raw, val_raw = inner.split("==", 1)
            key = key_raw.strip()
            expected = _strip_quotes(val_raw)
            if key and re.fullmatch(r"[A-Za-z0-9_.-]+", key):
                out.append((key, expected))
        pos = idx
    return out


def check_conventions_text(
    text: str,
    locked: dict[str, str],
    label: str,
) -> list[str]:
    """Return drift messages for any mismatched `ASSERT_CONVENTION` lines."""
    errors: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for key, expected in _extract_assertions_from_line(line):
            if key not in locked:
                errors.append(
                    f"{label}:{lineno}: ASSERT_CONVENTION key '{key}' is not declared in {DEFAULT_CONVENTIONS_REL}"
                )
            elif locked[key] != expected:
                errors.append(
                    f"{label}:{lineno}: Convention drift for '{key}': "
                    f"source asserts '{expected}', locked is '{locked[key]}'"
                )
    return errors


def _scan_json_obj(obj: Any, path_str: str, hits: list[str]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            hits.append(f"{path_str}={obj}")
        return
    if isinstance(obj, str):
        if obj.strip().lower() in _NONFINITE_TOKENS:
            hits.append(f"{path_str}={obj!r}")
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{path_str}.{k}" if path_str else str(k)
            _scan_json_obj(v, sub, hits)
        return
    if isinstance(obj, list):
        for idx, item in enumerate(obj):
            _scan_json_obj(item, f"{path_str}[{idx}]", hits)


def check_json_nonfinite(text: str, label: str) -> list[str]:
    """Scan JSON content for NaN/Inf floats or string tokens."""
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        return [f"{label}: invalid JSON (fail-closed): {exc}"]
    hits: list[str] = []
    _scan_json_obj(parsed, "$", hits)
    if hits:
        return [f"{label}: unexpected NaN/Inf detected at {', '.join(hits[:10])}"]
    return []


def check_csv_nonfinite(text: str, label: str) -> list[str]:
    """Scan CSV cells for NaN/Inf tokens."""
    hits: list[str] = []
    reader = csv.reader(text.splitlines())
    for row_idx, row in enumerate(reader, start=1):
        for col_idx, cell in enumerate(row, start=1):
            token = cell.strip().lower()
            if token in _NONFINITE_TOKENS:
                hits.append(f"row {row_idx} col {col_idx} ({cell.strip()!r})")
    if hits:
        return [f"{label}: unexpected NaN/Inf in CSV at {', '.join(hits[:10])}"]
    return []


def _git_modified_files(cwd: Path, *, staged_only: bool = False) -> list[Path]:
    args = (
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
        if staged_only
        else ["git", "status", "--porcelain"]
    )
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return []
    out: list[Path] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        if staged_only:
            rel = line.strip()
        else:
            if len(line) < 4 or line[:2] == "!!":
                continue
            rel = line[3:].strip().strip('"')
            if " -> " in rel:
                rel = rel.split(" -> ", 1)[1].strip()
        cand = cwd / rel
        if cand.is_file():
            out.append(cand)
    return out


def _read_stdin_payload(stdin_text: str | None = None) -> dict[str, Any] | None:
    if stdin_text is not None:
        raw = stdin_text.strip()
    else:
        if sys.stdin.isatty():
            return None
        raw = sys.stdin.read().strip()
    if not raw:
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def main(argv: list[str] | None = None, *, stdin_text: str | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            f"Check ASSERT_CONVENTION drift against {DEFAULT_CONVENTIONS_REL} "
            "and NaN/Inf in JSON/CSV."
        )
    )
    parser.add_argument("files", nargs="*", help="Explicit file paths to check.")
    parser.add_argument("--cwd", help="Workspace root directory.")
    parser.add_argument("--conventions", help=f"Path to {DEFAULT_CONVENTIONS_REL}.")
    parser.add_argument("--staged", action="store_true", help="Inspect git staged files.")
    args = parser.parse_args(argv)

    payload: dict[str, Any] | None = None
    if not args.files and not args.staged:
        try:
            payload = _read_stdin_payload(stdin_text)
        except ValueError as exc:
            print(
                f"[lemmata-check] BLOCKED (fail-closed): malformed JSON hook payload: {exc}",
                file=sys.stderr,
            )
            return 2

    cwd_raw = args.cwd or (payload.get("cwd") if isinstance(payload, dict) else None)
    cwd = Path(cwd_raw).expanduser() if cwd_raw else Path.cwd()
    if not cwd.exists():
        print(
            f"[lemmata-check] BLOCKED (fail-closed): working directory does not exist: {cwd}",
            file=sys.stderr,
        )
        return 2

    explicit_invocation = bool(args.files or args.staged or args.conventions)
    if not explicit_invocation and not is_lemmata_research_workspace(cwd):
        return 0

    conv_path = (
        Path(args.conventions).expanduser()
        if args.conventions
        else (cwd / DEFAULT_CONVENTIONS_REL)
    )
    locked = load_locked_conventions(conv_path)

    errors: list[str] = []
    checked_inline_paths: set[Path] = set()
    file_targets: list[Path] = []

    for raw_f in args.files:
        p = Path(raw_f).expanduser()
        file_targets.append(p if p.is_absolute() else (cwd / p))

    if isinstance(payload, dict):
        tool_input = payload.get("tool_input")
        if isinstance(tool_input, dict):
            fp = tool_input.get("file_path") or tool_input.get("path")
            proposed = tool_input.get("content") or tool_input.get("new_string")
            if isinstance(fp, str):
                p = Path(fp).expanduser()
                resolved = p if p.is_absolute() else (cwd / p)
                suffix = resolved.suffix.lower()
                if isinstance(proposed, str):
                    checked_inline_paths.add(resolved)
                    if suffix in _CONVENTION_EXTS:
                        errors.extend(check_conventions_text(proposed, locked, str(resolved)))
                    elif suffix == ".json":
                        errors.extend(check_json_nonfinite(proposed, str(resolved)))
                    elif suffix == ".csv":
                        errors.extend(check_csv_nonfinite(proposed, str(resolved)))
                elif resolved.is_file():
                    file_targets.append(resolved)

        for key in ("files", "changed_files", "edited_files"):
            vals = payload.get(key)
            if isinstance(vals, list):
                for item in vals:
                    if isinstance(item, str):
                        p = Path(item).expanduser()
                        file_targets.append(p if p.is_absolute() else (cwd / p))

    if args.staged:
        file_targets.extend(_git_modified_files(cwd, staged_only=True))
    elif not file_targets and not checked_inline_paths:
        file_targets.extend(_git_modified_files(cwd, staged_only=False))

    seen: set[Path] = set(checked_inline_paths)
    for target in file_targets:
        if target in seen or not target.is_file():
            continue
        seen.add(target)
        suffix = target.suffix.lower()
        if suffix not in _CONVENTION_EXTS and suffix not in _SUMMARY_EXTS:
            continue
        try:
            text = target.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{target}: unable to read file: {exc}")
            continue
        if suffix in _CONVENTION_EXTS:
            errors.extend(check_conventions_text(text, locked, str(target)))
        elif suffix == ".json":
            errors.extend(check_json_nonfinite(text, str(target)))
        elif suffix == ".csv":
            errors.extend(check_csv_nonfinite(text, str(target)))

    if errors:
        for err in errors:
            print(f"[lemmata-check] {err}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
