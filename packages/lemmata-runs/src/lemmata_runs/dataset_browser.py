"""Unified read-only dataset browser for HDF5, NPZ/NPY, CSV/TSV, and JSON physics outputs."""

from __future__ import annotations

import ast
import csv
import json
import math
import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h5py
import numpy as np
from lemmata_core.runs import (
    ComplexMode,
    DataEntryInfo,
    DataFileFormat,
    DataFileInspection,
    DatasetSlicePayload,
)

from lemmata_runs.hdf5 import (
    _bound_selection_to_max_bytes,
    _open_h5_readonly,
    format_hdf5_selection,
    parse_hdf5_selection,
)

_DEFAULT_MAX_BYTES = 8 * 1024 * 1024
_DEFAULT_MAX_GRID_2D = 256
_MAX_COORD_LEN = 1_000_000
_VALID_COMPLEX_MODES: frozenset[str] = frozenset({"magnitude", "phase", "real", "imag", "both"})

_NON_COORD_TOKENS: frozenset[str] = frozenset(
    {
        "map",
        "mat",
        "matrix",
        "err",
        "error",
        "opt",
        "safe",
        "ion",
        "ion0",
        "ion1",
        "hyb",
        "worst",
        "cap",
        "crit",
        "eff",
        "branch",
        "avg",
        "evals",
        "eval",
        "chi",
        "chi0",
        "dispersion",
        "transition",
        "prob",
        "rate",
        "fidelity",
        "loss",
        "spectrum",
        "psi",
        "rho",
        "wavefunction",
        "signal",
        "observable",
        "count",
        "counts",
        "mask",
        "flag",
        "flags",
    }
)
_EXPLICIT_COORD_TOKENS: frozenset[str] = frozenset(
    {"grid", "axis", "axes", "coord", "coords", "mesh", "ladder", "zoom", "sweep"}
)
_STRICT_NON_COORD_TOKENS: frozenset[str] = frozenset(
    {
        "map",
        "mat",
        "matrix",
        "err",
        "error",
        "loss",
        "prob",
        "rate",
        "fidelity",
        "mask",
        "flag",
        "flags",
    }
)
_COORD_SUFFIX_RE = re.compile(
    r"(?:_grid|_axis|_axes|_coord|_coords|_sweep|_mesh|_ticks|_pts|_points|_ladder|_zoom|_index|_idx|_cut|_ints|_nbars|_all(?:_[a-z0-9]+)?)$",
    re.IGNORECASE,
)
_COORD_PREFIX_RE = re.compile(
    r"^(?:ng|n_g|n_mid|n_phot|n_bar|nbar|nphot|snap_|wr|w_r|omega_r|omega_d|omega_q|"
    r"f_r|f_d|fd|fr|freq|freqs|flux|phi_ext|phi|varphi|time|times|"
    r"detuning|delta|epsilon|amp|drive|power|temp|temperature|theta|kx|ky|kz)(?:$|_.*)",
    re.IGNORECASE,
)
_CONVERGENCE_GROUP_TOKENS: frozenset[str] = frozenset(
    {"convergence", "conv", "refinement", "ladder"}
)
_DIAGNOSTIC_GROUP_TOKENS: frozenset[str] = frozenset(
    {
        "convergence",
        "conv",
        "refinement",
        "verification",
        "diagnostic",
        "diagnostics",
        "benchmark",
        "benchmarks",
    }
)
_DIAGNOSTIC_NAME_RE = re.compile(
    r"(?:^|_)(?:conv(?:$|_|ergence)|edge_prob|step_ov|overlap_min|residual|residuals|err|error|diag(?:$|_|nostic))",
    re.IGNORECASE,
)
_SECONDARY_GROUP_TOKENS: frozenset[str] = frozenset(
    {"secondary", "aux", "auxiliary", "fallback", "backup", "alt", "benchmark", "benchmarks"}
)
_PRIMARY_COORD_TOKENS: frozenset[str] = frozenset(
    {
        "fr",
        "f_r",
        "wr",
        "w_r",
        "fd",
        "f_d",
        "wd",
        "w_d",
        "fq",
        "f_q",
        "wq",
        "w_q",
        "freq",
        "freqs",
        "frequency",
        "omega",
        "omega_r",
        "omega_d",
        "omega_q",
        "phi",
        "phi_ext",
        "varphi",
        "flux",
        "ng",
        "n_g",
        "nbar",
        "n_bar",
        "nphot",
        "n_phot",
        "time",
        "times",
        "t",
        "x",
        "y",
        "z",
        "k",
        "kx",
        "ky",
        "kz",
        "q",
        "temp",
        "temperature",
        "theta",
        "amp",
        "drive",
        "power",
        "epsilon",
    }
)
_DERIVED_COORD_TOKENS: frozenset[str] = frozenset(
    {"delta", "detuning", "shift", "ratio", "diff", "offset"}
)
_COUPLED_LADDER_SUFFIX_RE = re.compile(r"(?:_ladder|_cut)$", re.IGNORECASE)
_SHORT_COORD_EXACT: frozenset[str] = frozenset({"x", "y", "z", "t", "k", "q", "f"})
_COORD_GROUP_NAMES: frozenset[str] = frozenset(
    {"grids", "grid", "axes", "axis", "coords", "coordinates"}
)
_COORD_CORE_STRIP_TOKENS: frozenset[str] = frozenset(
    {
        "grid",
        "axis",
        "axes",
        "coord",
        "coords",
        "sweep",
        "mesh",
        "ticks",
        "pts",
        "points",
        "ladder",
        "index",
        "idx",
        "all",
        "eval",
        "zoom",
        "fine",
        "int",
        "ghz",
        "mhz",
        "khz",
        "hz",
    }
)
_VS_TOKEN_RE = re.compile(r"(?:^|_)vs_([a-z0-9]+(?:_[a-z0-9]+)?)$", re.IGNORECASE)
_UNIT_TAIL_RE = re.compile(r"_(?:ghz|mhz|khz|hz|ns|us|ms|s|rad|deg)$", re.IGNORECASE)


@dataclass
class _AxisMeta:
    name: str = ""
    label: str = ""
    values: np.ndarray[Any, Any] | None = None
    inferred: bool = False


def _is_real_numeric_dtype(dtype: np.dtype[Any]) -> bool:
    return not bool(np.issubdtype(dtype, np.bool_)) and bool(
        np.issubdtype(dtype, np.floating) or np.issubdtype(dtype, np.integer)
    )


def _looks_like_coord_name(ds_path: str) -> bool:
    base = ds_path.rsplit("/", 1)[-1].strip().lower()
    if not base:
        return False
    tokens = [tok for tok in base.split("_") if tok]
    if any(tok in _EXPLICIT_COORD_TOKENS for tok in tokens):
        return not any(tok in _STRICT_NON_COORD_TOKENS for tok in tokens)
    if any(tok in _NON_COORD_TOKENS for tok in tokens):
        return False
    if base in _SHORT_COORD_EXACT:
        return True
    if _COORD_SUFFIX_RE.search(base):
        return True
    return bool(_COORD_PREFIX_RE.match(base))


def _is_in_coord_group(ds_path: str) -> bool:
    parent = _parent_group_path(ds_path)
    if parent == "/":
        return False
    grp_name = parent.rsplit("/", 1)[-1].strip().lower()
    return grp_name in _COORD_GROUP_NAMES


def _coord_core_tokens(ds_path: str) -> tuple[str, set[str]]:
    base = ds_path.rsplit("/", 1)[-1].strip().lower()
    tokens = [tok for tok in base.split("_") if tok]
    stripped = [tok for tok in tokens if tok not in _COORD_CORE_STRIP_TOKENS]
    core_stem = "_".join(stripped) if stripped else base
    return core_stem, set(tokens)


def _coord_search_scopes(
    parent: str,
    coord_index: dict[str, list[tuple[str, int, h5py.Dataset]]],
) -> list[str]:
    """Build ordered candidate scopes: same group -> local coord sub-groups -> ancestor coord sub-groups -> ancestors."""
    scopes: list[str] = []
    seen: set[str] = set()

    def _add(scope: str) -> None:
        if scope not in seen and scope in coord_index:
            seen.add(scope)
            scopes.append(scope)

    def _add_coord_children(group: str) -> None:
        prefix = "" if group == "/" else group.rstrip("/")
        for cname in sorted(_COORD_GROUP_NAMES):
            _add(f"{prefix}/{cname}")

    ancestors = _ancestor_groups(parent)
    # 1. Same group and its direct coordinate sub-groups (e.g., `/above_qubit`, `/above_qubit/grids`)
    _add(parent)
    _add_coord_children(parent)
    # 2. Each ancestor's coordinate sub-groups (e.g., sibling `/grids`) then the ancestor itself (e.g., `/`)
    for anc in ancestors[1:]:
        _add_coord_children(anc)
        _add(anc)
    return scopes


def _is_primary_coord(core: str, toks: set[str]) -> bool:
    return core in _PRIMARY_COORD_TOKENS or bool(toks & _PRIMARY_COORD_TOKENS)


def _is_derived_coord(core: str, toks: set[str]) -> bool:
    return core in _DERIVED_COORD_TOKENS or bool(toks & _DERIVED_COORD_TOKENS)


def _disambiguate_coord_matches(
    ds_path: str,
    ndim: int,
    axis_hint: str,
    matches: list[tuple[str, h5py.Dataset]],
    *,
    used_coord_paths: set[str] | None = None,
) -> tuple[str, h5py.Dataset] | None:
    """Resolve multiple same-length coordinate candidates ONLY when an unambiguous semantic hint matches."""
    if len(matches) <= 1:
        return matches[0] if matches else None

    if used_coord_paths:
        unused = [(p, ds_obj) for p, ds_obj in matches if p not in used_coord_paths]
        if len(unused) == 1:
            return unused[0]
        if 1 < len(unused) < len(matches):
            matches = unused

    cand_info = [
        (cand_path, cand_ds, *_coord_core_tokens(cand_path))
        for cand_path, cand_ds in matches
    ]

    # Hint 1: Explicit axis name/label hint from dims/attrs on this axis
    hint_clean = axis_hint.strip().lower()
    if hint_clean:
        hint_tokens = {tok for tok in re.split(r"[^a-z0-9]+", hint_clean) if tok}
        hint_hits = [
            (p, ds_obj)
            for p, ds_obj, core, toks in cand_info
            if core == hint_clean
            or p.rsplit("/", 1)[-1].lower() == hint_clean
            or (core and core in hint_tokens)
            or any(
                t in hint_tokens and len(t) >= 2 and t not in _COORD_CORE_STRIP_TOKENS
                for t in toks
            )
        ]
        if len(hint_hits) == 1:
            return hint_hits[0]

    # Hint 2: 1D dataset naming convention `*_vs_<coord>` (e.g. `n_ion_0_vs_dn`, `chi35_7p5_vs_nr`)
    ds_base = ds_path.rsplit("/", 1)[-1].strip().lower()
    if ndim == 1:
        base_no_unit = _UNIT_TAIL_RE.sub("", ds_base)
        m_vs = _VS_TOKEN_RE.search(base_no_unit)
        if m_vs:
            vs_var = m_vs.group(1).lower()
            vs_compact = vs_var.replace("_", "")
            vs_hits = [
                (p, ds_obj)
                for p, ds_obj, core, toks in cand_info
                if core == vs_var
                or core.replace("_", "") == vs_compact
                or p.rsplit("/", 1)[-1].lower() == vs_var
                or vs_var in toks
            ]
            if len(vs_hits) == 1:
                return vs_hits[0]

    # Hint 3: Distinguishing qualifier shared uniquely with dataset/parent group (len >= 2)
    parent = _parent_group_path(ds_path)
    raw_context_tokens = [
        tok
        for tok in re.split(r"[^a-z0-9]+", f"{parent}/{ds_base}".lower())
        if len(tok) >= 2 and tok not in _COORD_CORE_STRIP_TOKENS and tok not in _COORD_GROUP_NAMES
    ]
    context_tokens = set(raw_context_tokens)
    for tok in raw_context_tokens:
        stem = re.sub(r"\d+$", "", tok)
        if len(stem) >= 2 and stem not in _COORD_CORE_STRIP_TOKENS and stem not in _COORD_GROUP_NAMES:
            context_tokens.add(stem)
    if context_tokens:
        # Tokens appearing in ONLY ONE candidate's name
        token_counts: dict[str, int] = {}
        for _, _, _, toks in cand_info:
            for t in toks:
                if len(t) >= 2 and t not in _COORD_CORE_STRIP_TOKENS:
                    token_counts[t] = token_counts.get(t, 0) + 1
        qual_hits = [
            (p, ds_obj)
            for p, ds_obj, _, toks in cand_info
            if any(
                t in context_tokens and token_counts.get(t, 0) == 1
                for t in toks
            )
        ]
        if len(qual_hits) == 1:
            return qual_hits[0]

    # Hint 4: Primary independent sweep coordinate beats co-saved derived coordinate (e.g. fr_ghz vs delta_ghz)
    primary_hits = [
        (p, ds_obj)
        for p, ds_obj, core, toks in cand_info
        if _is_primary_coord(core, toks) and not _is_derived_coord(core, toks)
    ]
    derived_hits = [
        (p, ds_obj)
        for p, ds_obj, core, toks in cand_info
        if _is_derived_coord(core, toks)
    ]
    if len(primary_hits) == 1 and len(derived_hits) >= 1 and len(primary_hits) + len(derived_hits) == len(cand_info):
        return primary_hits[0]

    return None


def _disambiguate_via_sibling_group(
    fh: h5py.File,
    ds_path: str,
    ndim: int,
    ax: int,
    matches: list[tuple[str, h5py.Dataset]],
    *,
    coord_index: dict[str, list[tuple[str, int, h5py.Dataset]]],
    coord_values: dict[str, np.ndarray[Any, Any] | None],
) -> tuple[str, h5py.Dataset] | None:
    """Transfer an unambiguous axis match from a sibling HDF5 group sharing the same dataset basename."""
    parent = _parent_group_path(ds_path)
    if parent == "/":
        return None
    grandparent = _parent_group_path(parent)
    ds_base = ds_path.rsplit("/", 1)[-1]
    if not ds_base:
        return None

    sibling_groups = [
        grp
        for grp in coord_index
        if grp != parent and grp != "/" and _parent_group_path(grp) == grandparent
    ]
    if not sibling_groups:
        return None

    inferred_basenames: set[str] = set()
    inferred_cores: set[str] = set()
    for sib_grp in sibling_groups:
        sib_ds_path = f"{sib_grp.rstrip('/')}/{ds_base}"
        if sib_ds_path not in fh:
            continue
        sib_obj = fh[sib_ds_path]
        if not isinstance(sib_obj, h5py.Dataset) or sib_obj.ndim != ndim:
            continue
        sib_axes = _resolve_hdf5_axes(
            fh,
            sib_obj,
            sib_ds_path,
            coord_index=coord_index,
            coord_values=coord_values,
            load_values=False,
            allow_sibling_transfer=False,
        )
        if ax < len(sib_axes) and sib_axes[ax].name.startswith("/"):
            sib_coord_path = sib_axes[ax].name
            inferred_basenames.add(sib_coord_path.rsplit("/", 1)[-1].lower())
            inferred_cores.add(_coord_core_tokens(sib_coord_path)[0])

    if len(inferred_basenames) == 1:
        target_base = next(iter(inferred_basenames))
        exact_hits = [
            (p, ds_obj)
            for p, ds_obj in matches
            if p.rsplit("/", 1)[-1].lower() == target_base
        ]
        if len(exact_hits) == 1:
            return exact_hits[0]

    if len(inferred_cores) == 1:
        target_core = next(iter(inferred_cores))
        core_hits = [
            (p, ds_obj)
            for p, ds_obj in matches
            if _coord_core_tokens(p)[0] == target_core
        ]
        if len(core_hits) == 1:
            return core_hits[0]

    return None


def _is_h5_dim_scale(ds: h5py.Dataset) -> bool:
    try:
        cls_attr = ds.attrs.get("CLASS")
        if isinstance(cls_attr, bytes | np.bytes_):
            return bytes(cls_attr).decode("utf-8", errors="ignore").strip() == "DIMENSION_SCALE"
        if isinstance(cls_attr, str):
            return cls_attr.strip() == "DIMENSION_SCALE"
    except Exception:
        return False
    return False


def _attr_to_str(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace").strip()
    if isinstance(raw, np.bytes_):
        return bytes(raw).decode("utf-8", errors="replace").strip()
    if isinstance(raw, np.ndarray) and raw.ndim == 0:
        return _attr_to_str(raw.item())
    return str(raw).strip()


def _coerce_str_sequence(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, bytes | np.bytes_ | str):
        text = _attr_to_str(raw)
        if not text:
            return []
        if text.startswith("[") and text.endswith("]"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return [_attr_to_str(x) for x in parsed]
            except json.JSONDecodeError:
                pass
        return [part.strip() for part in text.split(",")]
    if isinstance(raw, np.ndarray):
        if raw.ndim == 0:
            return _coerce_str_sequence(raw.item())
        return [_attr_to_str(x) for x in raw.tolist()]
    if isinstance(raw, list | tuple):
        return [_attr_to_str(x) for x in raw]
    return []


def _label_for_coord_dataset(scale_ds: h5py.Dataset, explicit_label: str = "") -> str:
    label = explicit_label.strip()
    if not label:
        label = _attr_to_str(scale_ds.attrs.get("label")) or _attr_to_str(
            scale_ds.attrs.get("long_name")
        )
    if not label:
        label = str(scale_ds.name).rsplit("/", 1)[-1].strip()
    units = _attr_to_str(scale_ds.attrs.get("units"))
    if units and label and units.lower() not in label.lower():
        label = f"{label} ({units})"
    return label


def _explicit_label_from_attrs(attrs: Any) -> str:
    """Build a display label from HDF5 `attrs['label']` / `attrs['long_name']` and `attrs['units']`."""
    label = _attr_to_str(attrs.get("label")) or _attr_to_str(attrs.get("long_name"))
    units = _attr_to_str(attrs.get("units"))
    if label and units and units.lower() not in label.lower():
        return f"{label} ({units})"
    return label


def extract_hdf5_dataset_labels(file_path: Path | str) -> dict[str, str]:
    """Extract explicit human labels from HDF5 dataset `attrs['label']`/`attrs['long_name']` + `attrs['units']`.

    Maps both full dataset paths (`/group/name`) and unambiguous basenames (`name`) to
    formatted display labels. Silently returns `{}` on unreadable or non-HDF5 files.
    """
    target = Path(file_path)
    if not target.is_file() or target.suffix.lower() not in {".h5", ".hdf5"}:
        return {}
    by_path: dict[str, str] = {}
    by_stem_candidates: dict[str, set[str]] = {}
    try:
        with _open_h5_readonly(target) as fh:
            def _visitor(name: str, obj: Any) -> None:
                if not isinstance(obj, h5py.Dataset):
                    return
                ds_path = "/" + name.lstrip("/")
                lbl = _explicit_label_from_attrs(obj.attrs)
                if not lbl:
                    return
                by_path[ds_path] = lbl
                stem = ds_path.rsplit("/", 1)[-1].strip()
                if stem:
                    by_stem_candidates.setdefault(stem, set()).add(lbl)

            fh.visititems(_visitor)
    except (OSError, ValueError):
        return {}

    labels = dict(by_path)
    for stem, vals in by_stem_candidates.items():
        if len(vals) == 1:
            labels.setdefault(stem, next(iter(vals)))
    return labels


def extract_hdf5_dataset_units(file_path: Path | str) -> dict[str, str]:
    """Extract dataset `attrs['units']` from an HDF5 file (by full path and unambiguous basename)."""
    target = Path(file_path)
    if not target.is_file() or target.suffix.lower() not in {".h5", ".hdf5"}:
        return {}
    by_path: dict[str, str] = {}
    by_stem_candidates: dict[str, set[str]] = {}
    try:
        with _open_h5_readonly(target) as fh:
            def _visitor(name: str, obj: Any) -> None:
                if not isinstance(obj, h5py.Dataset):
                    return
                units = _attr_to_str(obj.attrs.get("units"))
                if not units:
                    return
                ds_path = "/" + name.lstrip("/")
                by_path[ds_path] = units
                stem = ds_path.rsplit("/", 1)[-1].strip()
                if stem:
                    by_stem_candidates.setdefault(stem, set()).add(units)

            fh.visititems(_visitor)
    except (OSError, ValueError):
        return {}

    out = dict(by_path)
    for stem, vals in by_stem_candidates.items():
        if len(vals) == 1:
            out.setdefault(stem, next(iter(vals)))
    return out


def _read_1d_coord_values(
    ds: h5py.Dataset,
    expected_len: int,
    *,
    require_monotonic: bool,
) -> np.ndarray[Any, Any] | None:
    if ds.ndim != 1 or int(ds.shape[0]) != expected_len:
        return None
    if expected_len <= 0 or expected_len > _MAX_COORD_LEN:
        return None
    if not _is_real_numeric_dtype(ds.dtype):
        return None
    try:
        arr = np.asarray(ds[()], dtype=np.float64)
    except Exception:
        return None
    if arr.ndim != 1 or arr.shape[0] != expected_len or not bool(np.isfinite(arr).all()):
        return None
    if require_monotonic:
        if expected_len < 2:
            return None
        diffs = np.diff(arr)
        if not (bool(np.all(diffs > 0)) or bool(np.all(diffs < 0))):
            return None
    return arr


def _resolve_h5_dataset_ref(
    fh: h5py.File,
    parent_group: str,
    ref: str,
) -> tuple[str, h5py.Dataset] | None:
    cleaned = ref.strip()
    if not cleaned:
        return None
    candidates: list[str] = []
    if cleaned.startswith("/"):
        candidates.append("/" + cleaned.lstrip("/"))
    else:
        if parent_group and parent_group != "/":
            candidates.append(f"{parent_group.rstrip('/')}/{cleaned}")
        candidates.append("/" + cleaned.lstrip("/"))
    for cand_path in candidates:
        if cand_path in fh:
            obj = fh[cand_path]
            if isinstance(obj, h5py.Dataset):
                return cand_path, obj
    return None


def _parent_group_path(ds_path: str) -> str:
    norm = "/" + ds_path.lstrip("/")
    if "/" not in norm[1:]:
        return "/"
    return norm.rsplit("/", 1)[0] or "/"


def _ancestor_groups(group_path: str) -> list[str]:
    norm = "/" + group_path.strip("/") if group_path.strip("/") else "/"
    groups: list[str] = [norm]
    cur = norm
    while cur != "/":
        cur = cur.rsplit("/", 1)[0] or "/"
        groups.append(cur)
    return groups


def _build_h5_coord_index(
    fh: h5py.File,
) -> tuple[dict[str, list[tuple[str, int, h5py.Dataset]]], dict[str, np.ndarray[Any, Any] | None]]:
    """Index 1D monotonic coordinate candidate datasets grouped by parent HDF5 group."""
    by_group: dict[str, list[tuple[str, int, h5py.Dataset]]] = {}
    values_cache: dict[str, np.ndarray[Any, Any] | None] = {}

    def _visitor(name: str, obj: Any) -> None:
        if not isinstance(obj, h5py.Dataset):
            return
        if obj.ndim != 1 or int(obj.shape[0]) < 2 or not _is_real_numeric_dtype(obj.dtype):
            return
        ds_path = "/" + name.lstrip("/")
        if not (_is_h5_dim_scale(obj) or _looks_like_coord_name(ds_path) or _is_in_coord_group(ds_path)):
            return
        arr = _read_1d_coord_values(obj, int(obj.shape[0]), require_monotonic=True)
        values_cache[ds_path] = arr
        if arr is None:
            return
        parent = _parent_group_path(ds_path)
        by_group.setdefault(parent, []).append((ds_path, int(obj.shape[0]), obj))

    fh.visititems(_visitor)
    for grp_items in by_group.values():
        grp_items.sort(key=lambda item: item[0])
    return by_group, values_cache


def _resolve_hdf5_axes(
    fh: h5py.File,
    ds: h5py.Dataset,
    ds_path: str,
    *,
    coord_index: dict[str, list[tuple[str, int, h5py.Dataset]]],
    coord_values: dict[str, np.ndarray[Any, Any] | None],
    load_values: bool = True,
    allow_sibling_transfer: bool = True,
) -> list[_AxisMeta]:
    """Resolve physical per-axis coordinates and labels via (1) dims, (2) attrs, (3) sibling matching."""
    ndim = ds.ndim
    shape = tuple(int(d) for d in ds.shape)
    if ndim == 0:
        return []

    parent = _parent_group_path(ds_path)
    axes_meta = [_AxisMeta() for _ in range(ndim)]

    # Priority 1: HDF5 Dimension Scales (ds.dims)
    for ax in range(ndim):
        dim_len = shape[ax]
        try:
            dim = ds.dims[ax]
            dim_label = _attr_to_str(getattr(dim, "label", ""))
            if dim_label:
                axes_meta[ax].label = dim_label
                axes_meta[ax].name = dim_label
            for scale in dim.values():
                if not isinstance(scale, h5py.Dataset):
                    continue
                if scale.ndim != 1 or int(scale.shape[0]) != dim_len:
                    continue
                if not _is_real_numeric_dtype(scale.dtype):
                    continue
                scale_path = "/" + str(scale.name).lstrip("/")
                vals = (
                    _read_1d_coord_values(scale, dim_len, require_monotonic=False)
                    if load_values
                    else None
                )
                if load_values and vals is None:
                    continue
                axes_meta[ax].name = scale_path
                axes_meta[ax].label = _label_for_coord_dataset(scale, dim_label)
                axes_meta[ax].values = vals
                axes_meta[ax].inferred = False
                break
        except Exception:
            continue

    # Priority 2: Explicit dataset attrs (axis_datasets, x_dataset, y_dataset, axis_labels, axis_names)
    attr_datasets = _coerce_str_sequence(ds.attrs.get("axis_datasets"))
    if not attr_datasets:
        x_attr = _attr_to_str(ds.attrs.get("x_dataset"))
        y_attr = _attr_to_str(ds.attrs.get("y_dataset"))
        if ndim == 1 and x_attr:
            attr_datasets = [x_attr]
        elif ndim == 2 and (x_attr or y_attr):
            attr_datasets = [y_attr, x_attr]

    for ax in range(min(ndim, len(attr_datasets))):
        ref = attr_datasets[ax]
        if not ref:
            continue
        if axes_meta[ax].values is not None or (not load_values and axes_meta[ax].name.startswith("/")):
            continue
        resolved = _resolve_h5_dataset_ref(fh, parent, ref)
        if resolved is None:
            continue
        cand_path, cand_ds = resolved
        dim_len = shape[ax]
        if cand_ds.ndim != 1 or int(cand_ds.shape[0]) != dim_len or not _is_real_numeric_dtype(cand_ds.dtype):
            continue
        vals = (
            _read_1d_coord_values(cand_ds, dim_len, require_monotonic=False)
            if load_values
            else None
        )
        if load_values and vals is None:
            continue
        axes_meta[ax].name = cand_path
        if not axes_meta[ax].label:
            axes_meta[ax].label = _label_for_coord_dataset(cand_ds)
        axes_meta[ax].values = vals
        axes_meta[ax].inferred = False

    attr_labels = _coerce_str_sequence(ds.attrs.get("axis_labels"))
    for ax in range(min(ndim, len(attr_labels))):
        if attr_labels[ax]:
            axes_meta[ax].label = attr_labels[ax]

    attr_names = _coerce_str_sequence(ds.attrs.get("axis_names"))
    for ax in range(min(ndim, len(attr_names))):
        if attr_names[ax] and not axes_meta[ax].name:
            axes_meta[ax].name = attr_names[ax]

    # Priority 3: Conservative unique-length same-group / `/grids/` / ancestor coordinate matching
    # Never infer an unrelated sibling coordinate as the axis of a coordinate dataset itself.
    is_self_coord = _is_h5_dim_scale(ds) or (coord_values.get(ds_path) is not None)
    if is_self_coord:
        return axes_meta

    scopes = _coord_search_scopes(parent, coord_index)
    used_coord_paths: set[str] = {
        m.name for m in axes_meta if m.name.startswith("/")
    }
    for ax in range(ndim):
        has_coord = axes_meta[ax].values is not None or (
            not load_values and axes_meta[ax].name.startswith("/")
        )
        dim_len = shape[ax]
        if has_coord or dim_len < 2:
            continue
        axis_hint = axes_meta[ax].name or axes_meta[ax].label
        for scope in scopes:
            matches = [
                (cand_path, cand_ds)
                for cand_path, cand_len, cand_ds in coord_index.get(scope, ())
                if cand_len == dim_len and cand_path != ds_path
            ]
            if not matches:
                continue
            chosen = (
                matches[0]
                if len(matches) == 1
                else _disambiguate_coord_matches(
                    ds_path,
                    ndim,
                    axis_hint,
                    matches,
                    used_coord_paths=used_coord_paths,
                )
            )
            if chosen is None and allow_sibling_transfer and scope == parent and len(matches) >= 2:
                chosen = _disambiguate_via_sibling_group(
                    fh,
                    ds_path,
                    ndim,
                    ax,
                    matches,
                    coord_index=coord_index,
                    coord_values=coord_values,
                )
            composite_label = ""
            if chosen is None and scope == parent and len(matches) >= 2:
                grp_tokens = {
                    tok
                    for tok in re.split(r"[^a-z0-9]+", parent.rsplit("/", 1)[-1].lower())
                    if tok
                }
                if (grp_tokens & _CONVERGENCE_GROUP_TOKENS) and all(
                    _COUPLED_LADDER_SUFFIX_RE.search(p.rsplit("/", 1)[-1])
                    for p, _ in matches
                ):
                    chosen = matches[0]
                    composite_label = ", ".join(
                        _label_for_coord_dataset(cds) for _, cds in matches
                    )
            if chosen is None:
                # Ambiguous candidate lengths in this scope with no semantic match: stay conservative.
                break
            cand_path, cand_ds = chosen
            vals = coord_values.get(cand_path) if load_values else None
            if load_values and vals is None:
                vals = _read_1d_coord_values(cand_ds, dim_len, require_monotonic=True)
            if load_values and vals is None:
                break
            axes_meta[ax].name = cand_path
            used_coord_paths.add(cand_path)
            if not axes_meta[ax].label:
                axes_meta[ax].label = composite_label or _label_for_coord_dataset(cand_ds)
            axes_meta[ax].values = vals
            axes_meta[ax].inferred = True
            break

    return axes_meta

_FORMAT_BY_SUFFIX: dict[str, DataFileFormat] = {
    ".h5": "hdf5",
    ".hdf5": "hdf5",
    ".npz": "npz",
    ".npy": "npy",
    ".csv": "csv",
    ".tsv": "csv",
    ".json": "json",
}


def _detect_format(path: Path) -> DataFileFormat:
    fmt = _FORMAT_BY_SUFFIX.get(path.suffix.lower())
    if fmt is None:
        raise ValueError(f"Unsupported data file format: {path.suffix or path.name!r}")
    return fmt


def _finite_or_none(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _json_safe_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, np.bytes_):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, complex | np.complexfloating):
        z = complex(value)
        return {"real": _finite_or_none(z.real), "imag": _finite_or_none(z.imag)}
    if isinstance(value, int | np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        return _finite_or_none(float(value))
    if isinstance(value, np.ndarray):
        if value.size > 32:
            return f"<ndarray shape={list(value.shape)} dtype={value.dtype}>"
        return [_json_safe_value(v) for v in value.tolist()]
    if isinstance(value, list | tuple):
        return [_json_safe_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe_value(v) for k, v in value.items()}
    return str(value)


def _bound_json_value(value: Any, max_items: int, *, _depth: int = 0) -> tuple[Any, bool]:
    if _depth >= 6:
        return _json_safe_value(value) if not isinstance(value, dict | list) else "<nested>", isinstance(
            value, dict | list
        )
    if isinstance(value, list):
        truncated = len(value) > max_items
        out_list: list[Any] = []
        for item in value[:max_items]:
            bounded_item, child_trunc = _bound_json_value(item, max_items, _depth=_depth + 1)
            out_list.append(bounded_item)
            truncated = truncated or child_trunc
        return out_list, truncated
    if isinstance(value, dict):
        items = list(value.items())
        truncated = len(items) > max_items
        out_dict: dict[str, Any] = {}
        for k, v in items[:max_items]:
            bounded_v, child_trunc = _bound_json_value(v, max_items, _depth=_depth + 1)
            out_dict[str(k)] = bounded_v
            truncated = truncated or child_trunc
        return out_dict, truncated
    return _json_safe_value(value), False


def _entry_from_array_meta(
    path: str,
    shape: tuple[int, ...],
    dtype: np.dtype[Any],
    *,
    label: str = "",
    attrs: dict[str, Any] | None = None,
    axis_labels: list[str] | None = None,
    axis_names: list[str] | None = None,
    coords_inferred: bool = False,
    is_coordinate: bool = False,
) -> DataEntryInfo:
    shape_list = [int(d) for d in shape]
    nbytes = int(math.prod(shape_list) * dtype.itemsize) if shape_list else int(dtype.itemsize)
    if dtype.names:
        kind: Any = "table"
        columns = list(dtype.names)
    elif len(shape_list) == 0:
        kind = "scalar"
        columns = []
    else:
        kind = "array"
        columns = []
    return DataEntryInfo(
        path=path,
        shape=shape_list,
        dtype=str(dtype),
        nbytes=nbytes,
        is_complex=bool(np.issubdtype(dtype, np.complexfloating)),
        ndim=len(shape_list),
        kind=kind,
        columns=columns,
        label=label,
        attrs=attrs or {},
        axis_labels=list(axis_labels or []),
        axis_names=list(axis_names or []),
        coords_inferred=coords_inferred,
        is_coordinate=is_coordinate,
    )


def _pick_default_display_axes(
    shape: tuple[int, ...],
    candidate_axes: list[int],
    axes_meta: list[_AxisMeta] | None = None,
) -> set[int]:
    """Pick the two most informative axes to display (`:`) while pinning small branch/categorical axes."""

    def _axis_priority(ax: int) -> tuple[int, int, int, int, int]:
        dim = shape[ax]
        has_coord = bool(
            axes_meta
            and ax < len(axes_meta)
            and (
                axes_meta[ax].values is not None
                or bool(axes_meta[ax].name)
                or bool(axes_meta[ax].label)
            )
        )
        return (
            1 if dim > 4 else 0,
            1 if has_coord else 0,
            1 if dim > 1 else 0,
            dim,
            ax,
        )

    ranked = sorted(candidate_axes, key=_axis_priority, reverse=True)
    return set(ranked[:2])


def _resolve_array_selection(
    selection: str,
    shape: tuple[int, ...],
    *,
    axes_meta: list[_AxisMeta] | None = None,
) -> tuple[tuple[int | slice, ...], str]:
    expr = selection.strip()
    if len(shape) > 2 and expr in ("", ":", "..."):
        display_axes = _pick_default_display_axes(shape, list(range(len(shape))), axes_meta)
        indices: tuple[int | slice, ...] = tuple(
            slice(None) if (ax in display_axes or dim == 0) else 0
            for ax, dim in enumerate(shape)
        )
        return indices, format_hdf5_selection(indices)

    indices = parse_hdf5_selection(selection, shape)
    slice_axes = [i for i, idx in enumerate(indices) if isinstance(idx, slice)]
    if len(slice_axes) > 2:
        display_axes = _pick_default_display_axes(shape, slice_axes, axes_meta)
        mutable = list(indices)
        for ax in slice_axes:
            if ax in display_axes:
                continue
            sl = mutable[ax]
            assert isinstance(sl, slice)
            start, stop, step = sl.indices(shape[ax])
            if len(range(start, stop, step)) > 0:
                mutable[ax] = start
        indices = tuple(mutable)

    effective = format_hdf5_selection(indices) if indices else ":"
    return indices, effective


def _axis_coords_from_selection(
    indices: tuple[int | slice, ...],
    full_shape: tuple[int, ...],
    *,
    axes_meta: list[_AxisMeta] | None = None,
) -> list[list[float]]:
    coords: list[list[float]] = []
    for ax_idx, (idx, dim_len) in enumerate(zip(indices, full_shape, strict=True)):
        if isinstance(idx, slice):
            start, stop, step = idx.indices(dim_len)
            meta = axes_meta[ax_idx] if axes_meta and ax_idx < len(axes_meta) else None
            if meta is not None and meta.values is not None and len(meta.values) == dim_len:
                sliced_vals = meta.values[idx]
                coords.append([float(v) for v in sliced_vals])
            else:
                coords.append([float(i) for i in range(start, stop, step)])
    return coords


def _project_complex(arr: np.ndarray[Any, Any], complex_mode: ComplexMode) -> np.ndarray[Any, Any]:
    if complex_mode in ("magnitude", "both"):
        return np.asarray(np.abs(arr))
    if complex_mode == "phase":
        return np.asarray(np.angle(arr))
    if complex_mode == "real":
        return np.asarray(arr.real)
    if complex_mode == "imag":
        return np.asarray(arr.imag)
    raise ValueError(f"Unsupported complex_mode: {complex_mode!r}")


class _TransposableSlicePayload(DatasetSlicePayload):
    """DatasetSlicePayload carrying an explicit `transposed` flag for auto-transposed 2D slices."""

    transposed: bool = False


def _build_array_slice_payload(
    arr: np.ndarray[Any, Any],
    *,
    file_path: str,
    dataset_path: str,
    fmt: str,
    selection: str,
    full_shape: tuple[int, ...],
    axis_coords: list[list[float]],
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
    truncated: bool = False,
    label: str = "",
    attrs: dict[str, Any] | None = None,
    axis_labels: list[str] | None = None,
    axis_names: list[str] | None = None,
    full_axis_labels: list[str] | None = None,
    full_axis_names: list[str] | None = None,
    coords_inferred: bool = False,
    root_attrs: dict[str, Any] | None = None,
    transposed: bool = False,
) -> DatasetSlicePayload:
    dtype = arr.dtype
    is_complex = bool(np.issubdtype(dtype, np.complexfloating))
    sliced_shape = [int(d) for d in arr.shape]
    full_shape_list = [int(d) for d in full_shape]

    if dtype.names:
        columns = list(dtype.names)
        flat = arr.ravel()
        row_truncated = truncated or len(flat) > max_table_rows
        rows = [
            {col: _json_safe_value(rec[col]) for col in columns}
            for rec in flat[:max_table_rows]
        ]
        return DatasetSlicePayload(
            file_path=file_path,
            dataset_path=dataset_path,
            format=fmt,
            selection=selection,
            shape=full_shape_list,
            sliced_shape=sliced_shape,
            dtype=str(dtype),
            is_complex=False,
            complex_mode=complex_mode,
            truncated=row_truncated,
            view_kind="table",
            table_columns=columns,
            table_rows=rows,
            label=label,
            attrs=attrs or {},
            root_attrs=root_attrs or {},
        )

    is_numeric = is_complex or bool(
        np.issubdtype(dtype, np.floating)
        or np.issubdtype(dtype, np.integer)
        or np.issubdtype(dtype, np.bool_)
    )
    if not is_numeric:
        if arr.ndim == 0:
            return DatasetSlicePayload(
                file_path=file_path,
                dataset_path=dataset_path,
                format=fmt,
                selection=selection,
                shape=full_shape_list,
                sliced_shape=sliced_shape,
                dtype=str(dtype),
                complex_mode=complex_mode,
                truncated=truncated,
                view_kind="scalar",
                scalar_value=_json_safe_value(arr.item()),
                label=label,
                attrs=attrs or {},
            )
        bounded, json_trunc = _bound_json_value(arr.tolist(), max_table_rows)
        return DatasetSlicePayload(
            file_path=file_path,
            dataset_path=dataset_path,
            format=fmt,
            selection=selection,
            shape=full_shape_list,
            sliced_shape=sliced_shape,
            dtype=str(dtype),
            complex_mode=complex_mode,
            truncated=truncated or json_trunc,
            view_kind="json",
            scalar_value=bounded,
            label=label,
            attrs=attrs or {},
        )

    if is_complex:
        has_nan = bool(np.isnan(arr.real).any() or np.isnan(arr.imag).any())
        has_inf = bool(np.isinf(arr.real).any() or np.isinf(arr.imag).any())
        projected = np.asarray(_project_complex(arr, complex_mode), dtype=np.float64)
    else:
        projected = np.asarray(arr, dtype=np.float64)
        has_nan = bool(np.isnan(projected).any())
        has_inf = bool(np.isinf(projected).any())

    finite = projected[np.isfinite(projected)]
    min_value = float(np.min(finite)) if finite.size > 0 else None
    max_value = float(np.max(finite)) if finite.size > 0 else None
    mean_value = float(np.mean(finite)) if finite.size > 0 else None

    if projected.ndim == 0:
        if is_complex and complex_mode == "both":
            z = complex(arr.item())
            scalar_value: Any = {
                "real": _finite_or_none(z.real),
                "imag": _finite_or_none(z.imag),
                "magnitude": _finite_or_none(abs(z)),
                "phase": _finite_or_none(float(np.angle(z))),
            }
        else:
            scalar_value = _finite_or_none(float(projected.item()))
        return DatasetSlicePayload(
            file_path=file_path,
            dataset_path=dataset_path,
            format=fmt,
            selection=selection,
            shape=full_shape_list,
            sliced_shape=sliced_shape,
            dtype=str(dtype),
            is_complex=is_complex,
            complex_mode=complex_mode,
            has_nan=has_nan,
            has_inf=has_inf,
            min_value=min_value,
            max_value=max_value,
            mean_value=mean_value,
            truncated=truncated,
            view_kind="scalar",
            scalar_value=scalar_value,
            full_axis_labels=list(full_axis_labels or []),
            full_axis_names=list(full_axis_names or []),
            label=label,
            attrs=attrs or {},
            root_attrs=root_attrs or {},
        )

    if projected.ndim == 1:
        n = projected.shape[0]
        coords = axis_coords[0] if axis_coords and len(axis_coords[0]) == n else [float(i) for i in range(n)]
        if n > max_points_1d:
            stride = math.ceil(n / max_points_1d)
            sampled = projected[::stride]
            coords_1d = coords[::stride]
            downsampled = True
        else:
            sampled = projected
            coords_1d = coords
            downsampled = False
        values_1d = [_finite_or_none(float(v)) for v in sampled]
        return DatasetSlicePayload(
            file_path=file_path,
            dataset_path=dataset_path,
            format=fmt,
            selection=selection,
            shape=full_shape_list,
            sliced_shape=sliced_shape,
            dtype=str(dtype),
            is_complex=is_complex,
            complex_mode=complex_mode,
            has_nan=has_nan,
            has_inf=has_inf,
            min_value=min_value,
            max_value=max_value,
            mean_value=mean_value,
            truncated=truncated,
            downsampled=downsampled,
            view_kind="1d",
            values_1d=values_1d,
            coords_1d=coords_1d,
            axis_labels=list(axis_labels or []),
            axis_names=list(axis_names or []),
            full_axis_labels=list(full_axis_labels or []),
            full_axis_names=list(full_axis_names or []),
            coords_inferred=coords_inferred,
            label=label,
            attrs=attrs or {},
            root_attrs=root_attrs or {},
        )

    nrows, ncols = projected.shape[0], projected.shape[1]
    y_all = (
        axis_coords[0]
        if len(axis_coords) >= 1 and len(axis_coords[0]) == nrows
        else [float(i) for i in range(nrows)]
    )
    x_all = (
        axis_coords[1]
        if len(axis_coords) >= 2 and len(axis_coords[1]) == ncols
        else [float(i) for i in range(ncols)]
    )
    row_stride = math.ceil(nrows / max_grid_2d) if nrows > max_grid_2d else 1
    col_stride = math.ceil(ncols / max_grid_2d) if ncols > max_grid_2d else 1
    downsampled = row_stride > 1 or col_stride > 1
    sampled_2d = projected[::row_stride, ::col_stride]
    y_coords_2d = y_all[::row_stride]
    x_coords_2d = x_all[::col_stride]
    grid_2d = [[_finite_or_none(float(v)) for v in row] for row in sampled_2d]

    payload_cls: type[DatasetSlicePayload] = (
        _TransposableSlicePayload if transposed else DatasetSlicePayload
    )
    payload_kwargs: dict[str, Any] = {
        "file_path": file_path,
        "dataset_path": dataset_path,
        "format": fmt,
        "selection": selection,
        "shape": full_shape_list,
        "sliced_shape": sliced_shape,
        "dtype": str(dtype),
        "is_complex": is_complex,
        "complex_mode": complex_mode,
        "has_nan": has_nan,
        "has_inf": has_inf,
        "min_value": min_value,
        "max_value": max_value,
        "mean_value": mean_value,
        "truncated": truncated,
        "downsampled": downsampled,
        "view_kind": "2d",
        "grid_2d": grid_2d,
        "x_coords_2d": x_coords_2d,
        "y_coords_2d": y_coords_2d,
        "axis_labels": list(axis_labels or []),
        "axis_names": list(axis_names or []),
        "full_axis_labels": list(full_axis_labels or []),
        "full_axis_names": list(full_axis_names or []),
        "coords_inferred": coords_inferred,
        "label": label,
        "attrs": attrs or {},
        "root_attrs": root_attrs or {},
    }
    if transposed:
        payload_kwargs["transposed"] = True
    return payload_cls(**payload_kwargs)


def _is_diagnostic_dataset_path(ds_path: str) -> bool:
    norm = ds_path.strip("/")
    if not norm:
        return False
    parts = [p.lower() for p in norm.split("/") if p]
    for seg in parts[:-1]:
        tokens = {tok for tok in re.split(r"[^a-z0-9]+", seg) if tok}
        if tokens & _DIAGNOSTIC_GROUP_TOKENS:
            return True
    base = parts[-1]
    return bool(_DIAGNOSTIC_NAME_RE.search(base))


def _is_secondary_group_path(ds_path: str) -> bool:
    norm = ds_path.strip("/")
    if not norm or "/" not in norm:
        return False
    parts = [p.lower() for p in norm.split("/") if p]
    for seg in parts[:-1]:
        tokens = {tok for tok in re.split(r"[^a-z0-9]+", seg) if tok}
        if tokens & _SECONDARY_GROUP_TOKENS:
            return True
    return False


def _dataset_rank_key(entry: DataEntryInfo) -> tuple[int, int, int, int, int, str]:
    """Rank datasets so rich 2D/3D+ physical observables precede 1D observables, diagnostics, and coords."""
    size = math.prod(entry.shape) if entry.shape else 0
    dtype_low = entry.dtype.lower()
    is_numeric = entry.is_complex or any(
        tok in dtype_low for tok in ("float", "int", "uint", "complex")
    )
    is_float_or_complex = entry.is_complex or "float" in dtype_low or "complex" in dtype_low
    has_resolved_coords = bool(
        entry.coords_inferred
        or any(bool(a) for a in entry.axis_names)
        or any(bool(a) for a in entry.axis_labels)
    )
    group_priority = 1 if _is_secondary_group_path(entry.path) else 0

    # Tier 3: Scalars, 0D/empty/non-numeric metadata, or 1D coordinate/grid/axis vectors
    if entry.kind == "scalar" or entry.ndim == 0 or size <= 1 or not is_numeric:
        return (3, 1, 0, 0, -size, entry.path)
    if entry.ndim == 1 and (
        entry.is_coordinate
        or _looks_like_coord_name(entry.path)
        or _is_in_coord_group(entry.path)
    ):
        return (3, 0, 0, 0, -size, entry.path)

    # Tier 2: Convergence / verification / diagnostic arrays
    if _is_diagnostic_dataset_path(entry.path):
        return (2, 0 if entry.ndim >= 2 else 1, group_priority, 0 if is_float_or_complex else 1, -size, entry.path)

    # Tier 0: Non-convergence, non-coordinate 2D/3D+ physical observable arrays
    if entry.ndim >= 2 and (size > 4 or entry.ndim == 2):
        return (
            0,
            0 if has_resolved_coords else 1,
            group_priority,
            0 if is_float_or_complex else 1,
            -size,
            entry.path,
        )

    # Tier 1: Non-convergence, non-coordinate 1D physical observable arrays (size > 4 first)
    return (
        1,
        0 if size > 4 else 1,
        group_priority,
        0 if is_float_or_complex else 1,
        -size,
        entry.path,
    )


def _inspect_hdf5(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    entries: list[DataEntryInfo] = []
    root_attrs: dict[str, Any] = {}
    try:
        with _open_h5_readonly(target) as fh:
            root_attrs = {str(k): _json_safe_value(v) for k, v in fh.attrs.items()}
            coord_index, coord_values = _build_h5_coord_index(fh)
            coord_paths = {p for p, vals in coord_values.items() if vals is not None}

            def _visitor(name: str, obj: Any) -> None:
                if isinstance(obj, h5py.Dataset):
                    ds_path = "/" + name.lstrip("/")
                    attrs = {str(k): _json_safe_value(v) for k, v in obj.attrs.items()}
                    ds_label = _explicit_label_from_attrs(obj.attrs)
                    axes_meta = _resolve_hdf5_axes(
                        fh,
                        obj,
                        ds_path,
                        coord_index=coord_index,
                        coord_values=coord_values,
                        load_values=False,
                    )
                    entries.append(
                        _entry_from_array_meta(
                            ds_path,
                            tuple(int(d) for d in obj.shape),
                            obj.dtype,
                            label=ds_label,
                            attrs=attrs,
                            axis_labels=[m.label for m in axes_meta],
                            axis_names=[m.name for m in axes_meta],
                            coords_inferred=any(m.inferred for m in axes_meta),
                            is_coordinate=(ds_path in coord_paths or _is_h5_dim_scale(obj)),
                        )
                    )

            fh.visititems(_visitor)
    except (OSError, ValueError) as exc:
        return DataFileInspection(
            file_path=display,
            name=target.name,
            format="hdf5",
            size_bytes=size_bytes,
            error=str(exc),
        )

    entries.sort(key=_dataset_rank_key)
    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="hdf5",
        size_bytes=size_bytes,
        entries=entries,
        root_attrs=root_attrs,
    )


def _npy_metadata(stream: Any) -> tuple[tuple[int, ...], np.dtype]:
    version = np.lib.format.read_magic(stream)
    if version == (1, 0):
        shape, _, dtype = np.lib.format.read_array_header_1_0(stream)
    elif version == (2, 0):
        shape, _, dtype = np.lib.format.read_array_header_2_0(stream)
    elif version == (3, 0):
        try:
            size_bytes = stream.read(4)
            if len(size_bytes) != 4:
                raise ValueError("Truncated NPY header length")
            size = struct.unpack("<I", size_bytes)[0]
            if size > 10000:
                raise ValueError("NPY header exceeds the 10000 byte safety limit")
            raw_header = stream.read(size)
            if len(raw_header) != size:
                raise ValueError("Truncated NPY header")
            header = ast.literal_eval(raw_header.decode("utf-8"))
            if not isinstance(header, dict) or set(header) != {"shape", "descr", "fortran_order"}:
                raise ValueError("NPY header requires shape, descr, and fortran_order fields")
            shape = header["shape"]
            if not isinstance(shape, tuple) or any(type(d) is not int or d < 0 for d in shape):
                raise ValueError("NPY shape must be a tuple of nonnegative integers")
            if type(header["fortran_order"]) is not bool:
                raise ValueError("NPY fortran_order must be a boolean")
            dtype = np.lib.format.descr_to_dtype(header["descr"])
        except (SyntaxError, TypeError, KeyError, ValueError) as exc:
            raise ValueError(f"Invalid NPY v3 header: {exc}") from exc
    else:
        raise ValueError(f"Unsupported NPY header version {version}")
    if dtype.hasobject:
        raise ValueError("Object arrays cannot be loaded when allow_pickle=False")
    return shape, dtype


def _inspect_npz(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    entries: list[DataEntryInfo] = []
    errors: list[str] = []
    try:
        with zipfile.ZipFile(target) as archive:
            for key in sorted(archive.namelist()):
                if not key.endswith(".npy"):
                    continue
                try:
                    with archive.open(key) as member:
                        shape, dtype = _npy_metadata(member)
                    entries.append(_entry_from_array_meta("/" + key[:-4].lstrip("/"), shape, dtype))
                except (ValueError, OSError) as exc:
                    errors.append(f"{key}: {exc}")
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        return DataFileInspection(
            file_path=display,
            name=target.name,
            format="npz",
            size_bytes=size_bytes,
            error=str(exc),
        )

    entries.sort(key=_dataset_rank_key)
    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="npz",
        size_bytes=size_bytes,
        entries=entries,
        error="; ".join(errors) if errors else None,
    )


def _inspect_npy(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    try:
        with target.open("rb") as stream:
            shape, dtype = _npy_metadata(stream)
    except (OSError, ValueError) as exc:
        return DataFileInspection(
            file_path=display,
            name=target.name,
            format="npy",
            size_bytes=size_bytes,
            error=str(exc),
        )

    entry = _entry_from_array_meta(
        "/array",
        shape,
        dtype,
    )
    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="npy",
        size_bytes=size_bytes,
        entries=[entry],
    )


def _csv_delimiter(target: Path) -> str:
    return "\t" if target.suffix.lower() == ".tsv" else ","


def _inspect_csv(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    delimiter = _csv_delimiter(target)
    try:
        with target.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh, delimiter=delimiter)
            header = next(reader, None)
            columns = list(header) if header is not None else []
            row_count = sum(1 for _ in reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        return DataFileInspection(
            file_path=display,
            name=target.name,
            format="csv",
            size_bytes=size_bytes,
            error=str(exc),
        )

    entry = DataEntryInfo(
        path="/table",
        shape=[row_count, len(columns)],
        dtype="table",
        nbytes=size_bytes,
        is_complex=False,
        ndim=2,
        kind="table",
        columns=columns,
        attrs={"delimiter": delimiter, "row_count": row_count},
    )
    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="csv",
        size_bytes=size_bytes,
        entries=[entry],
    )


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_numeric_1d_list(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    has_num = False
    for item in value:
        if item is None:
            continue
        if _is_number(item):
            has_num = True
            continue
        return False
    return has_num


def _is_numeric_2d_list(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    first = value[0]
    if not isinstance(first, list) or not first:
        return False
    width = len(first)
    return all(isinstance(row, list) and len(row) == width and _is_numeric_1d_list(row) for row in value)


def _is_table_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(row, dict) for row in value)


def _ordered_dict_columns(rows: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, None] = {}
    for row in rows:
        for key in row:
            seen.setdefault(str(key), None)
    return list(seen.keys())


def _entry_from_json_value(path: str, value: Any) -> DataEntryInfo:
    if _is_table_list(value):
        columns = _ordered_dict_columns(value)
        return DataEntryInfo(
            path=path,
            shape=[len(value), len(columns)],
            dtype="table",
            nbytes=len(json.dumps(value, default=str).encode("utf-8")),
            ndim=2,
            kind="table",
            columns=columns,
        )
    if _is_numeric_1d_list(value):
        return DataEntryInfo(
            path=path,
            shape=[len(value)],
            dtype="float64",
            nbytes=len(value) * 8,
            ndim=1,
            kind="array",
        )
    if _is_numeric_2d_list(value):
        nrows = len(value)
        ncols = len(value[0])
        return DataEntryInfo(
            path=path,
            shape=[nrows, ncols],
            dtype="float64",
            nbytes=nrows * ncols * 8,
            ndim=2,
            kind="array",
        )
    if isinstance(value, dict):
        return DataEntryInfo(
            path=path,
            shape=[len(value)],
            dtype="json",
            nbytes=len(json.dumps(value, default=str).encode("utf-8")),
            ndim=0,
            kind="json",
            columns=[str(k) for k in value],
        )
    if isinstance(value, list):
        return DataEntryInfo(
            path=path,
            shape=[len(value)],
            dtype="json",
            nbytes=len(json.dumps(value, default=str).encode("utf-8")),
            ndim=1,
            kind="json",
        )
    return DataEntryInfo(
        path=path,
        shape=[],
        dtype=type(value).__name__,
        nbytes=len(json.dumps(value, default=str).encode("utf-8")),
        ndim=0,
        kind="scalar",
    )


def _inspect_json(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return DataFileInspection(
            file_path=display,
            name=target.name,
            format="json",
            size_bytes=size_bytes,
            error=str(exc),
        )

    entries: list[DataEntryInfo] = []
    if isinstance(data, dict) and data:
        for key, value in data.items():
            entries.append(_entry_from_json_value(f"/{key}", value))
    else:
        entries.append(_entry_from_json_value("/", data))

    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="json",
        size_bytes=size_bytes,
        entries=entries,
    )


def inspect_data_file(
    file_path: Path | str,
    *,
    display_path: str | None = None,
) -> DataFileInspection:
    """Inspect an HDF5, NPZ/NPY, CSV/TSV, or JSON file and list its browsable entries."""
    target = Path(file_path)
    if not target.is_file():
        raise FileNotFoundError(f"Data file not found: {target}")

    fmt = _detect_format(target)
    display = display_path if display_path is not None else str(target)
    size_bytes = target.stat().st_size

    if fmt == "hdf5":
        return _inspect_hdf5(target, display, size_bytes)
    if fmt == "npz":
        return _inspect_npz(target, display, size_bytes)
    if fmt == "npy":
        return _inspect_npy(target, display, size_bytes)
    if fmt == "csv":
        return _inspect_csv(target, display, size_bytes)
    return _inspect_json(target, display, size_bytes)


def _slice_hdf5(
    target: Path,
    display: str,
    dataset: str,
    *,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
    x_dataset: str | None = None,
    y_dataset: str | None = None,
) -> DatasetSlicePayload:
    with _open_h5_readonly(target) as fh:
        root_attrs = {str(k): _json_safe_value(v) for k, v in fh.attrs.items()}
        if dataset.strip():
            ds_path = "/" + dataset.lstrip("/")
        else:
            found: list[str] = []

            def _collect(name: str, obj: Any) -> None:
                if isinstance(obj, h5py.Dataset):
                    found.append("/" + name.lstrip("/"))

            fh.visititems(_collect)
            if not found:
                raise KeyError(f"No datasets found in HDF5 file: {target}")
            found.sort()
            ds_path = found[0]

        if ds_path not in fh:
            raise KeyError(f"Dataset {ds_path!r} not found in {target}")
        ds = fh[ds_path]
        if not isinstance(ds, h5py.Dataset):
            raise TypeError(f"HDF5 object {ds_path!r} is not a dataset")

        shape = tuple(int(d) for d in ds.shape)
        coord_index, coord_values = _build_h5_coord_index(fh)
        axes_meta = _resolve_hdf5_axes(
            fh,
            ds,
            ds_path,
            coord_index=coord_index,
            coord_values=coord_values,
            load_values=True,
        )
        indices, effective_selection = _resolve_array_selection(
            selection, shape, axes_meta=axes_meta
        )
        bounded_indices, truncated = _bound_selection_to_max_bytes(
            indices, shape, ds.dtype.itemsize, _DEFAULT_MAX_BYTES
        )
        if truncated:
            effective_selection = format_hdf5_selection(bounded_indices) or ":"
        sliced_axis_indices = [i for i, idx in enumerate(bounded_indices) if isinstance(idx, slice)]
        parent = _parent_group_path(ds_path)

        # Apply explicit x_dataset / y_dataset overrides when provided by caller/view.
        override_coords: dict[int, list[float]] = {}
        transposed = False

        def _match_coord_to_axis(
            cand_ds: h5py.Dataset, ax: int
        ) -> tuple[np.ndarray[Any, Any] | None, list[float] | None] | None:
            sl = bounded_indices[ax]
            assert isinstance(sl, slice)
            sliced_len = len(range(*sl.indices(shape[ax])))
            full_vals = _read_1d_coord_values(cand_ds, shape[ax], require_monotonic=False)
            if full_vals is not None:
                return full_vals, None
            sliced_vals = _read_1d_coord_values(cand_ds, sliced_len, require_monotonic=False)
            if sliced_vals is not None:
                return None, [float(v) for v in sliced_vals]
            return None

        def _apply_axis_override(slice_pos: int, ref_name: str) -> None:
            if slice_pos >= len(sliced_axis_indices):
                return
            ax = sliced_axis_indices[slice_pos]
            resolved = _resolve_h5_dataset_ref(fh, parent, ref_name)
            if resolved is None:
                raise KeyError(f"Coordinate dataset {ref_name!r} not found in {target}")
            cand_path, cand_ds = resolved
            sl = bounded_indices[ax]
            assert isinstance(sl, slice)
            sliced_len = len(range(*sl.indices(shape[ax])))
            matched = _match_coord_to_axis(cand_ds, ax)
            if matched is not None:
                full_vals, custom_vals = matched
                axes_meta[ax] = _AxisMeta(
                    name=cand_path,
                    label=_label_for_coord_dataset(cand_ds),
                    values=full_vals,
                    inferred=False,
                )
                if custom_vals is not None:
                    override_coords[slice_pos] = custom_vals
                return
            raise ValueError(
                f"Coordinate dataset {cand_path!r} shape {list(cand_ds.shape)} does not match "
                f"axis {ax} length {shape[ax]} (sliced {sliced_len})"
            )

        if len(sliced_axis_indices) == 1:
            if x_dataset and x_dataset.strip():
                _apply_axis_override(0, x_dataset)
        elif len(sliced_axis_indices) == 2:
            has_x = bool(x_dataset and x_dataset.strip())
            has_y = bool(y_dataset and y_dataset.strip())
            if has_x and has_y:
                assert x_dataset is not None and y_dataset is not None
                x_res = _resolve_h5_dataset_ref(fh, parent, x_dataset)
                if x_res is None:
                    raise KeyError(f"Coordinate dataset {x_dataset!r} not found in {target}")
                y_res = _resolve_h5_dataset_ref(fh, parent, y_dataset)
                if y_res is None:
                    raise KeyError(f"Coordinate dataset {y_dataset!r} not found in {target}")
                x_path, x_ds = x_res
                y_path, y_ds = y_res
                ax0, ax1 = sliced_axis_indices[0], sliced_axis_indices[1]

                y_direct = _match_coord_to_axis(y_ds, ax0)
                x_direct = _match_coord_to_axis(x_ds, ax1)
                if y_direct is not None and x_direct is not None:
                    _apply_axis_override(0, y_dataset)
                    _apply_axis_override(1, x_dataset)
                else:
                    x_trans = _match_coord_to_axis(x_ds, ax0)
                    y_trans = _match_coord_to_axis(y_ds, ax1)
                    if x_trans is not None and y_trans is not None:
                        transposed = True
                        x_full, x_custom = x_trans
                        y_full, y_custom = y_trans
                        axes_meta[ax0] = _AxisMeta(
                            name=x_path,
                            label=_label_for_coord_dataset(x_ds),
                            values=x_full,
                            inferred=False,
                        )
                        axes_meta[ax1] = _AxisMeta(
                            name=y_path,
                            label=_label_for_coord_dataset(y_ds),
                            values=y_full,
                            inferred=False,
                        )
                        if x_custom is not None:
                            override_coords[0] = x_custom
                        if y_custom is not None:
                            override_coords[1] = y_custom
                    else:
                        _apply_axis_override(0, y_dataset)
                        _apply_axis_override(1, x_dataset)
            else:
                if has_y:
                    assert y_dataset is not None
                    _apply_axis_override(0, y_dataset)
                if has_x:
                    assert x_dataset is not None
                    _apply_axis_override(1, x_dataset)

        axis_coords = _axis_coords_from_selection(bounded_indices, shape, axes_meta=axes_meta)
        for slice_pos, custom_vals in override_coords.items():
            if slice_pos < len(axis_coords):
                axis_coords[slice_pos] = custom_vals

        sliced_axis_labels = [axes_meta[ax].label for ax in sliced_axis_indices]
        sliced_axis_names = [axes_meta[ax].name for ax in sliced_axis_indices]
        full_axis_labels = [m.label for m in axes_meta]
        full_axis_names = [m.name for m in axes_meta]
        coords_inferred = any(axes_meta[ax].inferred for ax in sliced_axis_indices)

        data = np.asarray(ds[bounded_indices] if bounded_indices else ds[()])
        if transposed and data.ndim == 2:
            data = np.asarray(data.T)
            axis_coords = [axis_coords[1], axis_coords[0]]
            sliced_axis_labels = [sliced_axis_labels[1], sliced_axis_labels[0]]
            sliced_axis_names = [sliced_axis_names[1], sliced_axis_names[0]]
        attrs = {str(k): _json_safe_value(v) for k, v in ds.attrs.items()}
        ds_label = _explicit_label_from_attrs(ds.attrs)

    return _build_array_slice_payload(
        data,
        file_path=display,
        dataset_path=ds_path,
        fmt="hdf5",
        selection=effective_selection,
        full_shape=shape,
        axis_coords=axis_coords,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
        truncated=truncated,
        label=ds_label,
        attrs=attrs,
        axis_labels=sliced_axis_labels,
        axis_names=sliced_axis_names,
        full_axis_labels=full_axis_labels,
        full_axis_names=full_axis_names,
        coords_inferred=coords_inferred,
        root_attrs=root_attrs,
        transposed=transposed,
    )


def _slice_numpy_array(
    arr: np.ndarray[Any, Any],
    *,
    display: str,
    dataset_path: str,
    fmt: str,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
) -> DatasetSlicePayload:
    shape = tuple(int(d) for d in arr.shape)
    indices, effective_selection = _resolve_array_selection(selection, shape)
    bounded_indices, truncated = _bound_selection_to_max_bytes(
        indices, shape, arr.dtype.itemsize, _DEFAULT_MAX_BYTES
    )
    if truncated:
        effective_selection = format_hdf5_selection(bounded_indices) or ":"
    axis_coords = _axis_coords_from_selection(bounded_indices, shape)
    sliced = np.asarray(arr[bounded_indices] if bounded_indices else arr[()])
    return _build_array_slice_payload(
        sliced,
        file_path=display,
        dataset_path=dataset_path,
        fmt=fmt,
        selection=effective_selection,
        full_shape=shape,
        axis_coords=axis_coords,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
        truncated=truncated,
    )


def _slice_npz(
    target: Path,
    display: str,
    dataset: str,
    *,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
) -> DatasetSlicePayload:
    with np.load(target, allow_pickle=False) as archive:
        keys = list(archive.files)
        if not keys:
            raise KeyError(f"No arrays found in NPZ archive: {target}")
        if not dataset.strip():
            selected_key = sorted(keys)[0]
        elif dataset in keys:
            selected_key = dataset
        elif dataset.lstrip("/") in keys:
            selected_key = dataset.lstrip("/")
        else:
            raise KeyError(f"Dataset {dataset!r} not found in {target}")
        with zipfile.ZipFile(target) as zipped:
            member_name = selected_key + ".npy"
            info = zipped.getinfo(member_name)
            with zipped.open(info) as member:
                shape, dtype = _npy_metadata(member)
            if info.file_size > _DEFAULT_MAX_BYTES or math.prod(shape) * dtype.itemsize > _DEFAULT_MAX_BYTES:
                raise ValueError(f"NPZ member exceeds preview decode limit ({_DEFAULT_MAX_BYTES} bytes); export it as NPY or HDF5 for bounded slices")
        arr = np.asarray(archive[selected_key])

    return _slice_numpy_array(
        arr,
        display=display,
        dataset_path="/" + selected_key.lstrip("/"),
        fmt="npz",
        selection=selection,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
    )


def _slice_npy(
    target: Path,
    display: str,
    dataset: str,
    *,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
) -> DatasetSlicePayload:
    normalized = dataset.strip()
    if normalized not in ("", "array", "/array"):
        raise KeyError(f"Dataset {dataset!r} not found in {target}")
    with target.open("rb") as stream:
        _npy_metadata(stream)
    arr = np.load(target, allow_pickle=False, mmap_mode="r")
    return _slice_numpy_array(
        arr,
        display=display,
        dataset_path="/array",
        fmt="npy",
        selection=selection,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
    )


def _parse_csv_cell(raw: str) -> float | str | None:
    stripped = raw.strip()
    if stripped == "":
        return None
    try:
        val = float(stripped)
    except ValueError:
        return raw
    return val if math.isfinite(val) else raw


def _slice_csv(
    target: Path,
    display: str,
    dataset: str,
    *,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
) -> DatasetSlicePayload:
    delimiter = _csv_delimiter(target)
    with target.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        header = next(reader, None)
        columns = list(header) if header is not None else []
        raw_rows = list(reader)

    normalized = dataset.strip()
    if normalized in ("", "table", "/table"):
        total_rows = len(raw_rows)
        truncated = total_rows > max_table_rows
        table_rows: list[dict[str, Any]] = []
        for raw_row in raw_rows[:max_table_rows]:
            row_dict: dict[str, Any] = {}
            for idx, col in enumerate(columns):
                cell = raw_row[idx] if idx < len(raw_row) else ""
                row_dict[col] = _parse_csv_cell(cell)
            table_rows.append(row_dict)
        return DatasetSlicePayload(
            file_path=display,
            dataset_path="/table",
            format="csv",
            selection=selection,
            shape=[total_rows, len(columns)],
            sliced_shape=[len(table_rows), len(columns)],
            dtype="table",
            complex_mode=complex_mode,
            truncated=truncated,
            view_kind="table",
            table_columns=columns,
            table_rows=table_rows,
            attrs={"delimiter": delimiter},
        )

    col_name = normalized if normalized in columns else normalized.lstrip("/")
    if col_name not in columns:
        raise KeyError(f"Column {dataset!r} not found in {target}")
    col_idx = columns.index(col_name)

    parsed_floats: list[float] = []
    numeric_count = 0
    for raw_row in raw_rows:
        cell = raw_row[col_idx].strip() if col_idx < len(raw_row) else ""
        if cell == "":
            parsed_floats.append(float("nan"))
            continue
        try:
            val = float(cell)
            parsed_floats.append(val)
            numeric_count += 1
        except ValueError:
            parsed_floats.append(float("nan"))

    if raw_rows and numeric_count == 0:
        raise ValueError(f"Column {col_name!r} in {target} is not numeric")

    arr = np.asarray(parsed_floats, dtype=np.float64)
    return _slice_numpy_array(
        arr,
        display=display,
        dataset_path=f"/{col_name}",
        fmt="csv",
        selection=selection,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
    )


def _resolve_json_target(data: Any, dataset: str) -> tuple[Any, str]:
    normalized = dataset.strip()
    if normalized in ("", "/"):
        return data, "/"

    segments = [seg for seg in normalized.split("/") if seg]
    current = data
    for seg in segments:
        if isinstance(current, dict) and seg in current:
            current = current[seg]
        else:
            raise KeyError(f"JSON path {dataset!r} not found")
    return current, "/" + "/".join(segments)


def _slice_json(
    target: Path,
    display: str,
    dataset: str,
    *,
    selection: str,
    complex_mode: ComplexMode,
    max_points_1d: int,
    max_grid_2d: int,
    max_table_rows: int,
) -> DatasetSlicePayload:
    data = json.loads(target.read_text(encoding="utf-8"))
    value, ds_path = _resolve_json_target(data, dataset)

    if _is_table_list(value):
        columns = _ordered_dict_columns(value)
        truncated = len(value) > max_table_rows
        rows = [
            {str(k): _json_safe_value(v) for k, v in row.items()}
            for row in value[:max_table_rows]
        ]
        return DatasetSlicePayload(
            file_path=display,
            dataset_path=ds_path,
            format="json",
            selection=selection,
            shape=[len(value), len(columns)],
            sliced_shape=[len(rows), len(columns)],
            dtype="table",
            complex_mode=complex_mode,
            truncated=truncated,
            view_kind="table",
            table_columns=columns,
            table_rows=rows,
        )

    if _is_numeric_1d_list(value):
        arr_1d = np.asarray(
            [float("nan") if v is None else float(v) for v in value],
            dtype=np.float64,
        )
        return _slice_numpy_array(
            arr_1d,
            display=display,
            dataset_path=ds_path,
            fmt="json",
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
        )

    if _is_numeric_2d_list(value):
        arr_2d = np.asarray(
            [[float("nan") if v is None else float(v) for v in row] for row in value],
            dtype=np.float64,
        )
        return _slice_numpy_array(
            arr_2d,
            display=display,
            dataset_path=ds_path,
            fmt="json",
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
        )

    if not isinstance(value, dict | list):
        return DatasetSlicePayload(
            file_path=display,
            dataset_path=ds_path,
            format="json",
            selection=selection,
            shape=[],
            sliced_shape=[],
            dtype=type(value).__name__,
            complex_mode=complex_mode,
            view_kind="scalar",
            scalar_value=_json_safe_value(value),
        )

    bounded, truncated = _bound_json_value(value, max_table_rows)
    length = len(value)
    bounded_len = len(bounded) if isinstance(bounded, dict | list) else 0
    return DatasetSlicePayload(
        file_path=display,
        dataset_path=ds_path,
        format="json",
        selection=selection,
        shape=[length],
        sliced_shape=[bounded_len],
        dtype="json",
        complex_mode=complex_mode,
        truncated=truncated,
        view_kind="json",
        scalar_value=bounded,
    )


def slice_data_file(
    file_path: Path | str,
    dataset: str = "",
    *,
    selection: str = ":",
    complex_mode: ComplexMode = "magnitude",
    max_points_1d: int = 512,
    max_grid_2d: int = _DEFAULT_MAX_GRID_2D,
    max_table_rows: int = 200,
    display_path: str | None = None,
    x_dataset: str | None = None,
    y_dataset: str | None = None,
) -> DatasetSlicePayload:
    """Read a bounded, JSON-safe slice preview from an HDF5, NPZ/NPY, CSV/TSV, or JSON file."""
    target = Path(file_path)
    if not target.is_file():
        raise FileNotFoundError(f"Data file not found: {target}")
    if complex_mode not in _VALID_COMPLEX_MODES:
        raise ValueError(f"Unsupported complex_mode: {complex_mode!r}")
    if max_points_1d < 1:
        raise ValueError("max_points_1d must be >= 1")
    if max_grid_2d < 1:
        raise ValueError("max_grid_2d must be >= 1")
    if max_table_rows < 1:
        raise ValueError("max_table_rows must be >= 1")

    fmt = _detect_format(target)
    display = display_path if display_path is not None else str(target)

    if fmt == "hdf5":
        return _slice_hdf5(
            target,
            display,
            dataset,
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
            x_dataset=x_dataset,
            y_dataset=y_dataset,
        )
    if fmt == "npz":
        return _slice_npz(
            target,
            display,
            dataset,
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
        )
    if fmt == "npy":
        return _slice_npy(
            target,
            display,
            dataset,
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
        )
    if fmt == "csv":
        return _slice_csv(
            target,
            display,
            dataset,
            selection=selection,
            complex_mode=complex_mode,
            max_points_1d=max_points_1d,
            max_grid_2d=max_grid_2d,
            max_table_rows=max_table_rows,
        )
    return _slice_json(
        target,
        display,
        dataset,
        selection=selection,
        complex_mode=complex_mode,
        max_points_1d=max_points_1d,
        max_grid_2d=max_grid_2d,
        max_table_rows=max_table_rows,
    )
