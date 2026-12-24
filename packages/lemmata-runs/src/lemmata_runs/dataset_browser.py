"""Unified read-only dataset browser for HDF5, NPZ/NPY, CSV/TSV, and JSON physics outputs."""

from __future__ import annotations

import ast
import csv
import json
import math
import struct
import zipfile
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
_VALID_COMPLEX_MODES: frozenset[str] = frozenset({"magnitude", "phase", "real", "imag", "both"})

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
    attrs: dict[str, Any] | None = None,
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
        attrs=attrs or {},
    )


def _resolve_array_selection(
    selection: str,
    shape: tuple[int, ...],
) -> tuple[tuple[int | slice, ...], str]:
    expr = selection.strip()
    if len(shape) > 2 and expr in ("", ":", "..."):
        indices: tuple[int | slice, ...] = tuple(
            0 if dim > 0 else slice(None) for dim in shape[:-2]
        ) + (slice(None), slice(None))
        return indices, format_hdf5_selection(indices)

    indices = parse_hdf5_selection(selection, shape)
    slice_axes = [i for i, idx in enumerate(indices) if isinstance(idx, slice)]
    if len(slice_axes) > 2:
        mutable = list(indices)
        for ax in slice_axes[:-2]:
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
) -> list[list[float]]:
    coords: list[list[float]] = []
    for idx, dim_len in zip(indices, full_shape, strict=True):
        if isinstance(idx, slice):
            start, stop, step = idx.indices(dim_len)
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
    attrs: dict[str, Any] | None = None,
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
            attrs=attrs or {},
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
            attrs=attrs or {},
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
            attrs=attrs or {},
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
        view_kind="2d",
        grid_2d=grid_2d,
        x_coords_2d=x_coords_2d,
        y_coords_2d=y_coords_2d,
        attrs=attrs or {},
    )


def _inspect_hdf5(target: Path, display: str, size_bytes: int) -> DataFileInspection:
    entries: list[DataEntryInfo] = []
    try:
        with _open_h5_readonly(target) as fh:

            def _visitor(name: str, obj: Any) -> None:
                if isinstance(obj, h5py.Dataset):
                    ds_path = "/" + name.lstrip("/")
                    attrs = {str(k): _json_safe_value(v) for k, v in obj.attrs.items()}
                    entries.append(
                        _entry_from_array_meta(
                            ds_path,
                            tuple(int(d) for d in obj.shape),
                            obj.dtype,
                            attrs=attrs,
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

    entries.sort(key=lambda item: item.path)
    return DataFileInspection(
        file_path=display,
        name=target.name,
        format="hdf5",
        size_bytes=size_bytes,
        entries=entries,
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
) -> DatasetSlicePayload:
    with _open_h5_readonly(target) as fh:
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
        indices, effective_selection = _resolve_array_selection(selection, shape)
        bounded_indices, truncated = _bound_selection_to_max_bytes(
            indices, shape, ds.dtype.itemsize, _DEFAULT_MAX_BYTES
        )
        if truncated:
            effective_selection = format_hdf5_selection(bounded_indices) or ":"
        axis_coords = _axis_coords_from_selection(bounded_indices, shape)
        data = np.asarray(ds[bounded_indices] if bounded_indices else ds[()])
        attrs = {str(k): _json_safe_value(v) for k, v in ds.attrs.items()}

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
        attrs=attrs,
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
    max_grid_2d: int = 64,
    max_table_rows: int = 200,
    display_path: str | None = None,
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
