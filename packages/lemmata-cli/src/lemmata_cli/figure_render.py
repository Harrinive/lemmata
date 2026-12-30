"""On-the-fly rendering and workspace-local caching for standalone TeX/TikZ and single-page PDF figures."""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lemmata_core import LOCAL_STATE_DIR, file_lock, is_standalone_tex_figure

RENDERED_FIGURES_SUBDIR = "rendered_figures"
_EXTRA_BIN_DIRS = ("/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin")
_TEX_DEP_RE = re.compile(
    r"\\(?:input|include|includegraphics)(?:\s*\[[^\]]*\])?\s*\{\s*([^}]+?)\s*\}"
)
_TEX_COMMENT_RE = re.compile(r"(?<!\\)%[^\n]*")
_PDF_PAGES_RE = re.compile(r"^Pages:\s*(\d+)\s*$", re.MULTILINE)
_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_DEP_FILES = 24
_COMPILE_TIMEOUT_S = 25
_RASTER_TIMEOUT_S = 15
_RENDER_DPI = 220


def _augmented_path(base_path: str | None = None) -> str:
    current = base_path if base_path is not None else os.environ.get("PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    for extra in _EXTRA_BIN_DIRS:
        if extra not in parts and Path(extra).is_dir():
            parts.append(extra)
    return os.pathsep.join(parts)


def _find_tool(name: str) -> str | None:
    return shutil.which(name, path=_augmented_path())


def _safe_slug(rel_path: str) -> str:
    stem = Path(rel_path).stem or "figure"
    cleaned = _SLUG_RE.sub("_", stem).strip("._-") or "figure"
    path_tag = hashlib.sha256(rel_path.encode("utf-8")).hexdigest()[:8]
    return f"{cleaned[:40]}_{path_tag}"


def _collect_tex_dependency_stats(
    workspace_resolved: Path, target: Path
) -> tuple[int, list[tuple[str, int, int]]]:
    """Collect `(rel_posix, mtime_ns, size)` for `target` and local `\\input`/`\\includegraphics` deps."""
    entries: list[tuple[str, int, int]] = []
    seen: set[Path] = set()
    queue: list[tuple[Path, int]] = [(target, 0)]
    max_mtime_ns = 0

    while queue and len(entries) < _MAX_DEP_FILES:
        curr, depth = queue.pop(0)
        if curr in seen or not curr.is_file():
            continue
        seen.add(curr)
        try:
            st = curr.stat()
            rel = curr.relative_to(workspace_resolved).as_posix()
        except (OSError, ValueError):
            continue
        entries.append((rel, st.st_mtime_ns, st.st_size))
        if st.st_mtime_ns > max_mtime_ns:
            max_mtime_ns = st.st_mtime_ns

        if depth >= 2 or curr.suffix.lower() != ".tex":
            continue
        try:
            text = curr.read_text(encoding="utf-8", errors="ignore")[:131_072]
        except OSError:
            continue
        stripped = _TEX_COMMENT_RE.sub("", text)
        for raw_ref in _TEX_DEP_RE.findall(stripped):
            ref = raw_ref.strip()
            if not ref or ref.startswith("/") or "\\" in ref or "#" in ref:
                continue
            candidates = [curr.parent / ref]
            if not Path(ref).suffix:
                candidates.append(curr.parent / f"{ref}.tex")
            for cand in candidates:
                try:
                    resolved_cand = cand.resolve()
                except OSError:
                    continue
                if (
                    resolved_cand.is_relative_to(workspace_resolved)
                    and resolved_cand.is_file()
                    and resolved_cand not in seen
                ):
                    queue.append((resolved_cand, depth + 1))
                    break

    entries.sort()
    return max_mtime_ns, entries


def _fingerprint_entries(entries: list[tuple[str, int, int]]) -> str:
    h = hashlib.sha256()
    for rel, mtime_ns, size in entries:
        h.update(f"{rel}|{mtime_ns}|{size}\n".encode())
    return h.hexdigest()[:16]


def _find_fresh_sibling_png(target: Path, *, min_mtime_ns: int) -> Path | None:
    stem = target.stem
    parent = target.parent
    candidates = (
        parent / ".latex-out" / f"{stem}.png",
        parent / f"{stem}.png",
        parent / "output" / f"{stem}.png",
        parent / "manuscript_panels" / f"{stem}.png",
    )
    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                st = cand.stat()
                if st.st_size > 0 and st.st_mtime_ns >= min_mtime_ns:
                    return cand
        except OSError:
            continue
    return None


def _find_fresh_sibling_pdf(target: Path, *, min_mtime_ns: int) -> Path | None:
    stem = target.stem
    parent = target.parent
    candidates = (
        parent / ".latex-out" / f"{stem}.pdf",
        parent / f"{stem}.pdf",
    )
    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                st = cand.stat()
                if st.st_size > 0 and st.st_mtime_ns >= min_mtime_ns:
                    return cand
        except OSError:
            continue
    return None


def _pdf_page_count(pdf_path: Path) -> int | None:
    """Return page count for `pdf_path` via `pdfinfo`, or `None` if unavailable."""
    pdfinfo = _find_tool("pdfinfo")
    if pdfinfo:
        try:
            proc = subprocess.run(
                [pdfinfo, str(pdf_path)],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if proc.returncode == 0:
                m = _PDF_PAGES_RE.search(proc.stdout)
                if m:
                    return int(m.group(1))
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    # Lightweight fallback: inspect /Type /Page tokens on small single-page figure PDFs (<= 5 MB)
    try:
        if pdf_path.stat().st_size <= 5 * 1024 * 1024:
            raw = pdf_path.read_bytes()
            page_hits = len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", raw))
            if page_hits >= 1:
                return page_hits
    except OSError:
        pass
    return None


def _rasterize_pdf_page1(pdf_path: Path, out_png: Path, *, dpi: int = _RENDER_DPI) -> bool:
    """Rasterize page 1 of `pdf_path` into `out_png` using installed PDF rasterizer tools."""
    env = dict(os.environ)
    env["PATH"] = _augmented_path(env.get("PATH"))

    pdftoppm = _find_tool("pdftoppm")
    if pdftoppm:
        prefix = out_png.with_suffix("")
        try:
            proc = subprocess.run(
                [
                    pdftoppm,
                    "-png",
                    "-r",
                    str(dpi),
                    "-singlefile",
                    "-f",
                    "1",
                    "-l",
                    "1",
                    str(pdf_path),
                    str(prefix),
                ],
                env=env,
                capture_output=True,
                timeout=_RASTER_TIMEOUT_S,
                check=False,
            )
            if proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass

    gs = _find_tool("gs")
    if gs:
        try:
            proc = subprocess.run(
                [
                    gs,
                    "-dSAFER",
                    "-dBATCH",
                    "-dNOPAUSE",
                    "-sDEVICE=png16m",
                    f"-r{dpi}",
                    "-dFirstPage=1",
                    "-dLastPage=1",
                    f"-sOutputFile={out_png}",
                    str(pdf_path),
                ],
                env=env,
                capture_output=True,
                timeout=_RASTER_TIMEOUT_S,
                check=False,
            )
            if proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass

    sips = _find_tool("sips")
    if sips:
        try:
            proc = subprocess.run(
                [sips, "-s", "format", "png", str(pdf_path), "--out", str(out_png)],
                env=env,
                capture_output=True,
                timeout=_RASTER_TIMEOUT_S,
                check=False,
            )
            if proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass

    return False


def _compile_standalone_tex_to_png(target: Path, out_png: Path) -> tuple[bool, str]:
    """Compile standalone `.tex` figure with `pdflatex -no-shell-escape` and rasterize page 1."""
    pdflatex = _find_tool("pdflatex")
    if not pdflatex:
        return False, "pdflatex not found on PATH"

    env = dict(os.environ)
    env["PATH"] = _augmented_path(env.get("PATH"))
    with tempfile.TemporaryDirectory(prefix="lemmata-texfig-") as tmp_str:
        tmp_dir = Path(tmp_str)
        try:
            proc = subprocess.run(
                [
                    pdflatex,
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    f"-output-directory={tmp_dir}",
                    target.name,
                ],
                cwd=target.parent,
                env=env,
                capture_output=True,
                text=True,
                timeout=_COMPILE_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return False, f"pdflatex error: {exc}"

        pdf_out = tmp_dir / f"{target.stem}.pdf"
        if proc.returncode != 0 or not pdf_out.is_file() or pdf_out.stat().st_size == 0:
            tail = (proc.stdout or proc.stderr or "")[-600:]
            return False, f"pdflatex exited {proc.returncode}: {tail}"

        tmp_png = tmp_dir / "render.png"
        if not _rasterize_pdf_page1(pdf_out, tmp_png):
            return False, "PDF rasterizer (pdftoppm/gs/sips) failed"

        out_png.parent.mkdir(parents=True, exist_ok=True)
        stage_png = out_png.parent / f".{out_png.name}.{os.getpid()}.tmp"
        try:
            shutil.copyfile(tmp_png, stage_png)
            os.replace(stage_png, out_png)
        except OSError as exc:
            with contextlib.suppress(OSError):
                stage_png.unlink()
            return False, f"cache write failed: {exc}"
        return True, ""


def _prune_stale_cache_entries(cache_dir: Path, slug_prefix: str, keep_stem: str) -> None:
    if not cache_dir.is_dir():
        return
    for entry in cache_dir.iterdir():
        if not entry.is_file():
            continue
        name = entry.name
        if not name.startswith(slug_prefix):
            continue
        if name.startswith(keep_stem):
            continue
        if entry.suffix in {".png", ".failed", ".lock"}:
            with contextlib.suppress(OSError):
                entry.unlink()


def resolve_rendered_figure_path(
    workspace: Path,
    rel_path: str,
    *,
    allow_compile: bool = True,
) -> Path | None:
    """Resolve a standalone `.tex`/TikZ or single-page `.pdf` figure to a workspace-confined `.png`.

    Resolution order:
    1. Cached render in `.lemmata/rendered_figures/<slug>_<hash>.png` (invalidated automatically when
       the source `.tex`/`.pdf` or any local `\\input`/`\\includegraphics` dependency changes).
    2. Fresh pre-compiled sibling `.png` (e.g. `.latex-out/<stem>.png`) when newer than source deps.
    3. On-the-fly rasterization (from a fresh sibling `.pdf`, or direct single-page `.pdf`) or
       `pdflatex -no-shell-escape` compilation + rasterization into `.lemmata/rendered_figures/`.
    """
    ws_resolved = workspace.expanduser().resolve()
    cleaned = rel_path.strip().replace("\\", "/")
    if not cleaned or "\x00" in cleaned or ".." in Path(cleaned).parts:
        return None
    try:
        target = (ws_resolved / cleaned).resolve()
    except OSError:
        return None
    if not target.is_relative_to(ws_resolved) or not target.is_file():
        return None

    suffix = target.suffix.lower()
    if suffix not in {".tex", ".pdf"}:
        return None

    cache_dir = ws_resolved / LOCAL_STATE_DIR / RENDERED_FIGURES_SUBDIR
    slug = _safe_slug(cleaned)
    slug_prefix = f"{slug}_"

    if suffix == ".tex":
        if not is_standalone_tex_figure(target):
            return None
        max_mtime_ns, dep_entries = _collect_tex_dependency_stats(ws_resolved, target)
        if not dep_entries:
            return None
        digest = _fingerprint_entries(dep_entries)
        cache_stem = f"{slug}_{digest}"
        cache_png = cache_dir / f"{cache_stem}.png"
        cache_fail = cache_dir / f"{cache_stem}.failed"

        # 1. Cache hit
        try:
            if cache_png.is_file() and cache_png.stat().st_size > 0:
                return cache_png
            if cache_fail.is_file():
                return _find_fresh_sibling_png(target, min_mtime_ns=0)
        except OSError:
            pass

        # 2. Fresh pre-compiled sibling PNG (zero compile cost)
        sibling_png = _find_fresh_sibling_png(target, min_mtime_ns=max_mtime_ns)
        if sibling_png is not None:
            return sibling_png

        if not allow_compile:
            return _find_fresh_sibling_png(target, min_mtime_ns=0)

        # 3. Fresh sibling PDF -> rasterize only; else pdflatex + rasterize into cache
        sibling_pdf = _find_fresh_sibling_pdf(target, min_mtime_ns=max_mtime_ns)
        if sibling_pdf is None and not _find_tool("pdflatex"):
            return _find_fresh_sibling_png(target, min_mtime_ns=0)

        cache_dir.mkdir(parents=True, exist_ok=True)
        with file_lock(cache_png):
            if cache_png.is_file() and cache_png.stat().st_size > 0:
                return cache_png
            if cache_fail.is_file():
                return _find_fresh_sibling_png(target, min_mtime_ns=0)

            if sibling_pdf is not None:
                with tempfile.TemporaryDirectory(prefix="lemmata-pdffig-") as tmp_str:
                    tmp_png = Path(tmp_str) / "render.png"
                    if _rasterize_pdf_page1(sibling_pdf, tmp_png):
                        stage_png = cache_dir / f".{cache_png.name}.{os.getpid()}.tmp"
                        try:
                            shutil.copyfile(tmp_png, stage_png)
                            os.replace(stage_png, cache_png)
                            _prune_stale_cache_entries(cache_dir, slug_prefix, cache_stem)
                            return cache_png
                        except OSError:
                            with contextlib.suppress(OSError):
                                stage_png.unlink()

            ok, err = _compile_standalone_tex_to_png(target, cache_png)
            if ok and cache_png.is_file():
                _prune_stale_cache_entries(cache_dir, slug_prefix, cache_stem)
                return cache_png
            if _find_tool("pdflatex"):
                with contextlib.suppress(OSError):
                    cache_fail.write_text(err[:1000], encoding="utf-8")
            return _find_fresh_sibling_png(target, min_mtime_ns=0)

    # Single-page `.pdf` figure
    try:
        st = target.stat()
    except OSError:
        return None
    sibling_png = _find_fresh_sibling_png(target, min_mtime_ns=st.st_mtime_ns)
    if sibling_png is not None:
        return sibling_png

    pages = _pdf_page_count(target)
    if pages != 1:
        return None

    digest = _fingerprint_entries([(cleaned, st.st_mtime_ns, st.st_size)])
    cache_stem = f"{slug}_{digest}"
    cache_png = cache_dir / f"{cache_stem}.png"
    cache_fail = cache_dir / f"{cache_stem}.failed"
    try:
        if cache_png.is_file() and cache_png.stat().st_size > 0:
            return cache_png
        if cache_fail.is_file():
            return None
    except OSError:
        pass

    if not allow_compile:
        return None
    if not (_find_tool("pdftoppm") or _find_tool("gs") or _find_tool("sips")):
        return None

    cache_dir.mkdir(parents=True, exist_ok=True)
    with file_lock(cache_png):
        if cache_png.is_file() and cache_png.stat().st_size > 0:
            return cache_png
        if cache_fail.is_file():
            return None
        with tempfile.TemporaryDirectory(prefix="lemmata-pdffig-") as tmp_str:
            tmp_png = Path(tmp_str) / "render.png"
            if _rasterize_pdf_page1(target, tmp_png):
                stage_png = cache_dir / f".{cache_png.name}.{os.getpid()}.tmp"
                try:
                    shutil.copyfile(tmp_png, stage_png)
                    os.replace(stage_png, cache_png)
                    _prune_stale_cache_entries(cache_dir, slug_prefix, cache_stem)
                    return cache_png
                except OSError:
                    with contextlib.suppress(OSError):
                        stage_png.unlink()
        with contextlib.suppress(OSError):
            cache_fail.write_text("pdf rasterization failed", encoding="utf-8")
        return None


def warm_rendered_figures(
    workspace: Path,
    rel_paths: Iterable[str],
    *,
    max_workers: int = 4,
) -> None:
    """Pre-render unique `.tex`/`.pdf` figure artifacts in parallel before building graph payloads."""
    unique: list[str] = []
    seen: set[str] = set()
    for p in rel_paths:
        cleaned = p.strip().replace("\\", "/")
        if not cleaned or cleaned in seen:
            continue
        if Path(cleaned).suffix.lower() not in {".tex", ".pdf"}:
            continue
        seen.add(cleaned)
        unique.append(cleaned)
    if len(unique) <= 1:
        for p in unique:
            resolve_rendered_figure_path(workspace, p, allow_compile=True)
        return
    workers = max(1, min(max_workers, len(unique)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda rel: resolve_rendered_figure_path(workspace, rel, allow_compile=True), unique))
