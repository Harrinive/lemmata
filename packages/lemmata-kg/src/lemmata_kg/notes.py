"""Tracked research Lab Notes (`lemmata/notes/*.md`) discovery and helpers (ADR 0009)."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from pathlib import Path

from lemmata_core.config import NOTES_REL
from pydantic import BaseModel, Field

from lemmata_kg.markdown_store import _atomic_write_text

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_SLUG_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class LabNoteSummary(BaseModel):
    """Structured snapshot of one tracked Lab Note under `lemmata/notes/`."""

    path: str
    sha256: str
    title: str = ""
    headings: list[str] = Field(default_factory=list)
    excerpt: str = ""
    mtime: float = 0.0
    byte_size: int = 0


def is_lab_note_path(rel_path: str | Path) -> bool:
    """Return True if `rel_path` points to a Markdown Lab Note under `lemmata/notes/`."""
    normalized = str(rel_path).strip().replace("\\", "/").lstrip("./")
    if not normalized.startswith(f"{NOTES_REL}/"):
        return False
    p = Path(normalized)
    if p.suffix.lower() != ".md":
        return False
    return not any(part.startswith(".") for part in p.parts[2:])


def _parse_note_headings(text: str) -> tuple[str, list[str]]:
    title = ""
    headings: list[str] = []
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(stripped)
        if not match:
            continue
        level = len(match.group(1))
        heading_text = match.group(2).strip()
        if not heading_text:
            continue
        if level == 1 and not title:
            title = heading_text
        headings.append(heading_text)
    return title, headings[:20]


def _bound_excerpt(text: str, max_chars: int) -> str:
    cleaned = text.strip()
    if max_chars <= 0 or len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 32:
        return cleaned[:max_chars]
    # Keep head (setup/equations) and tail (observations/conclusions) when truncating long notes.
    head_budget = int(max_chars * 0.65)
    tail_budget = max_chars - head_budget - len("\n\n[... truncated ...]\n\n")
    if tail_budget <= 40:
        return cleaned[: max_chars - 1].rstrip() + "…"
    return (
        cleaned[:head_budget].rstrip()
        + "\n\n[... truncated ...]\n\n"
        + cleaned[-tail_budget:].lstrip()
    )


def discover_lab_notes(
    project_root: Path | str,
    *,
    max_excerpt_chars: int = 4000,
    max_notes: int = 32,
) -> list[LabNoteSummary]:
    """Scan Git-tracked Markdown Lab Notes under `lemmata/notes/` safely within workspace root."""
    root = Path(project_root).expanduser().resolve()
    notes_dir = root / NOTES_REL
    if not notes_dir.is_dir():
        return []

    found: list[LabNoteSummary] = []
    for path in sorted(notes_dir.rglob("*.md")):
        try:
            resolved = path.resolve()
            if not resolved.is_file() or not resolved.is_relative_to(root):
                continue
            rel = resolved.relative_to(root).as_posix()
        except OSError:
            continue
        if not is_lab_note_path(rel):
            continue
        try:
            raw_bytes = resolved.read_bytes()
            stat = resolved.stat()
            text = raw_bytes.decode("utf-8", errors="replace")
        except OSError:
            continue
        if not text.strip():
            continue
        digest = hashlib.sha256(raw_bytes).hexdigest()
        title, headings = _parse_note_headings(text)
        found.append(
            LabNoteSummary(
                path=rel,
                sha256=digest,
                title=title or resolved.stem.replace("-", " ").replace("_", " ").strip(),
                headings=headings,
                excerpt=_bound_excerpt(text, max_excerpt_chars),
                mtime=stat.st_mtime,
                byte_size=len(raw_bytes),
            )
        )

    found.sort(key=lambda item: (-item.mtime, item.path))
    return found[:max_notes] if max_notes > 0 else found


def detect_changed_lab_notes(
    project_root: Path | str,
    last_note_sha256: Mapping[str, str],
    *,
    max_excerpt_chars: int = 4000,
    max_notes: int = 32,
) -> tuple[list[LabNoteSummary], dict[str, str]]:
    """Return `(changed_or_new_notes, observed_sha256_map)` compared against curator watermarks."""
    notes = discover_lab_notes(
        project_root,
        max_excerpt_chars=max_excerpt_chars,
        max_notes=max_notes,
    )
    observed = {note.path: note.sha256 for note in notes}
    changed = [note for note in notes if last_note_sha256.get(note.path) != note.sha256]
    return changed, observed


_SPLIT_BRAIN_SKIP_DIRS = frozenset(
    {".git", ".obsidian", ".venv", "node_modules", "__pycache__", ".lemmata"}
)


def _is_nonblank_file(path: Path) -> bool:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
            return False
        return bool(path.read_text(encoding="utf-8", errors="ignore").strip())
    except OSError:
        return False


def detect_split_brain_notes(project_root: Path | str, *, max_hits: int = 50) -> list[str]:
    """Detect ad-hoc note or backtrack files written at workspace root outside `lemmata/`."""
    root = Path(project_root).expanduser().resolve()
    lemmata_dir = (root / "lemmata").resolve()
    hits: list[str] = []
    for name in ("progress.md", "notes.md", "BACKTRACKS.md"):
        cand = root / name
        if not _is_nonblank_file(cand):
            continue
        try:
            resolved = cand.resolve()
            if not resolved.is_relative_to(root) or resolved.is_relative_to(lemmata_dir):
                continue
            hits.append(resolved.relative_to(root).as_posix())
        except OSError:
            continue
    root_notes = root / "notes"
    if root_notes.is_dir() and not root_notes.is_symlink():
        for dirpath, dirnames, filenames in os.walk(root_notes, followlinks=False):
            dirnames[:] = sorted(
                d for d in dirnames if d not in _SPLIT_BRAIN_SKIP_DIRS and not d.startswith(".")
            )
            for fname in sorted(filenames):
                if len(hits) >= max_hits:
                    break
                if (
                    not fname.lower().endswith(".md")
                    or fname.startswith(".")
                    or fname.lower() == "readme.md"
                ):
                    continue
                path = Path(dirpath) / fname
                if not _is_nonblank_file(path):
                    continue
                try:
                    resolved = path.resolve()
                    if resolved.is_relative_to(root) and not resolved.is_relative_to(lemmata_dir):
                        hits.append(resolved.relative_to(root).as_posix())
                except OSError:
                    continue
            if len(hits) >= max_hits:
                break
    return sorted(dict.fromkeys(hits))


_MAX_SPLIT_BRAIN_TEXT_BYTES = 2 * 1024 * 1024


def discover_split_brain_note_summaries(
    project_root: Path | str,
    *,
    max_excerpt_chars: int = 4000,
    max_notes: int = 12,
) -> list[LabNoteSummary]:
    """Read root-level split-brain notes (`progress.md`, `notes.md`, `notes/*.md`) as fallback summaries."""
    root = Path(project_root).expanduser().resolve()
    candidates = detect_split_brain_notes(root, max_hits=max(max_notes * 10, 200))
    found: list[LabNoteSummary] = []
    for rel in candidates:
        if Path(rel).name.lower() == "backtracks.md":
            continue
        raw_path = root / rel
        try:
            if raw_path.is_symlink():
                continue
            resolved = raw_path.resolve()
            if not resolved.is_file() or not resolved.is_relative_to(root):
                continue
            stat = resolved.stat()
            digest_obj = hashlib.sha256()
            head_chunks: list[bytes] = []
            head_remaining = _MAX_SPLIT_BRAIN_TEXT_BYTES
            with resolved.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    digest_obj.update(chunk)
                    if head_remaining > 0:
                        head_chunks.append(chunk[:head_remaining])
                        head_remaining -= min(len(chunk), head_remaining)
            text = b"".join(head_chunks).decode("utf-8", errors="replace")
        except OSError:
            continue
        if not text.strip():
            continue
        digest = digest_obj.hexdigest()
        title, headings = _parse_note_headings(text)
        found.append(
            LabNoteSummary(
                path=rel,
                sha256=digest,
                title=title or resolved.stem.replace("-", " ").replace("_", " ").strip(),
                headings=headings,
                excerpt=_bound_excerpt(text, max_excerpt_chars),
                mtime=stat.st_mtime,
                byte_size=stat.st_size,
            )
        )
    found.sort(key=lambda item: (-item.mtime, item.path))
    return found[:max_notes] if max_notes > 0 else found


def write_lab_note(
    project_root: Path | str,
    *,
    slug: str,
    title: str,
    body: str,
    overwrite: bool = False,
) -> Path:
    """Atomically write a Markdown Lab Note under `lemmata/notes/<slug>.md`."""
    root = Path(project_root).expanduser().resolve()
    raw_slug = slug.strip()
    if not raw_slug:
        raise ValueError("Lab note slug must contain at least one alphanumeric character.")
    if ".." in raw_slug or "/" in raw_slug or "\\" in raw_slug:
        raise ValueError(
            f"Lab note slug must be a flat filename without path separators or '..': {slug!r}"
        )
    if raw_slug.lower().endswith(".md"):
        raw_slug = raw_slug[:-3]
    safe_slug = _SLUG_SAFE_RE.sub("-", raw_slug).strip("._-")
    if not safe_slug:
        raise ValueError("Lab note slug must contain at least one alphanumeric character.")
    notes_root: Path = (root / NOTES_REL).resolve()
    if not notes_root.is_relative_to(root):
        raise ValueError(f"Lab note directory escapes workspace root: {NOTES_REL}/")
    target: Path = (notes_root / f"{safe_slug}.md").resolve()
    if not target.is_relative_to(notes_root):
        raise ValueError(f"Lab note path escapes {NOTES_REL}/: {slug!r}")
    if target.exists() and not overwrite:
        raise FileExistsError(f"Lab note already exists: {target.relative_to(root).as_posix()}")

    clean_title = re.sub(r"\s+", " ", title).strip()
    clean_body = body.strip()
    if clean_title and not clean_body.startswith("# "):
        content = f"# {clean_title}\n\n{clean_body}\n" if clean_body else f"# {clean_title}\n"
    else:
        content = f"{clean_body}\n" if clean_body else f"# {clean_title or safe_slug}\n"
    _atomic_write_text(target, content)
    return target
