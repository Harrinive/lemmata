"""Bounded HDF5 slice adapters (`LocalHdf5Adapter` & `H5GroveClientAdapter`) with native complex128.

Avoids `clio-kit`'s complex-dtype crash and `vscode-h5web`'s 2 GB remote RAM limit by:
- Inspecting dataset metadata (`shape`, `dtype`) before transferring slices.
- Bounding slices to `max_bytes` cleanly (setting `truncated=True` instead of OOMing).
- Supporting `complex64`/`complex128` natively across `magnitude`, `phase`, `real`, `imag`, `both`.
- Detecting `NaN` and `Inf` across both real and imaginary components.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Literal

import h5py
import httpx
import numpy as np
from lemmata_core.runs import Hdf5DatasetInfo, Hdf5SliceRequest, Hdf5SliceResult

_PREVIEW_LIMIT = 64


def _json_safe_attr(value: Any) -> Any:
    """Convert HDF5 attribute values (including NumPy scalars/arrays/bytes/complex) to JSON-safe types."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, np.bytes_):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, np.complexfloating | complex):
        z = complex(value)
        return {"real": float(z.real), "imag": float(z.imag)}
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        val = float(value)
        return val if math.isfinite(val) else str(val)
    if isinstance(value, np.ndarray):
        if value.size > 32:
            return f"<ndarray shape={list(value.shape)} dtype={value.dtype}>"
        return [_json_safe_attr(v) for v in value.tolist()]
    if isinstance(value, list | tuple):
        return [_json_safe_attr(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe_attr(v) for k, v in value.items()}
    return value


def _safe_float(val: float) -> float | str:
    """Preserve finite floats and encode NaN/Inf cleanly as strings for strict JSON."""
    if math.isfinite(val):
        return float(val)
    return str(val)


def _parse_int_or_none(token: str) -> int | None:
    stripped = token.strip()
    if not stripped:
        return None
    try:
        return int(stripped)
    except ValueError as exc:
        raise ValueError(f"Invalid integer in HDF5 slice expression: {token!r}") from exc


def parse_hdf5_selection(selection: str, shape: tuple[int, ...]) -> tuple[int | slice, ...]:
    """Safely parse a NumPy/h5grove-style selection string (`:, 0:10, 2`) without `eval()`."""
    expr = selection.strip()
    if not shape:
        if expr in ("", ":", "..."):
            return ()
        raise ValueError(f"Cannot slice 0-D scalar dataset with selection {selection!r}")

    if expr in ("", ":", "..."):
        return tuple(slice(None) for _ in shape)

    raw_parts = [part.strip() for part in expr.split(",")]
    if "..." in raw_parts:
        if raw_parts.count("...") > 1:
            raise ValueError(f"Multiple ellipses not allowed in selection: {selection!r}")
        ell_idx = raw_parts.index("...")
        missing = len(shape) - (len(raw_parts) - 1)
        if missing < 0:
            raise ValueError(
                f"Selection {selection!r} has too many axes for shape {list(shape)}"
            )
        raw_parts = raw_parts[:ell_idx] + [":"] * missing + raw_parts[ell_idx + 1 :]

    if len(raw_parts) > len(shape):
        raise ValueError(f"Selection {selection!r} exceeds dataset rank {len(shape)}")

    parsed: list[int | slice] = []
    for axis_idx, token in enumerate(raw_parts):
        dim_len = shape[axis_idx]
        if ":" in token:
            pieces = token.split(":")
            if len(pieces) > 3:
                raise ValueError(f"Invalid slice token {token!r} in selection {selection!r}")
            start = _parse_int_or_none(pieces[0])
            stop = _parse_int_or_none(pieces[1])
            step = _parse_int_or_none(pieces[2]) if len(pieces) == 3 else None
            if step == 0:
                raise ValueError("Slice step cannot be zero")
            parsed.append(slice(start, stop, step))
        else:
            idx = _parse_int_or_none(token)
            assert idx is not None
            if idx < -dim_len or idx >= dim_len:
                raise IndexError(
                    f"Index {idx} out of bounds for axis {axis_idx} with size {dim_len}"
                )
            parsed.append(idx)

    while len(parsed) < len(shape):
        parsed.append(slice(None))

    return tuple(parsed)


def _selection_shape(indices: tuple[int | slice, ...], shape: tuple[int, ...]) -> tuple[int, ...]:
    """Compute the exact resulting shape of applying `indices` to `shape`."""
    out: list[int] = []
    for idx, dim_len in zip(indices, shape, strict=True):
        if isinstance(idx, slice):
            start, stop, step = idx.indices(dim_len)
            out.append(len(range(start, stop, step)))
    return tuple(out)


def _bound_selection_to_max_bytes(
    indices: tuple[int | slice, ...],
    shape: tuple[int, ...],
    itemsize: int,
    max_bytes: int,
) -> tuple[tuple[int | slice, ...], bool]:
    """Shrink slice ranges cleanly so the transferred slice never exceeds `max_bytes`."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    if itemsize <= 0:
        return indices, False

    max_elements = max_bytes // itemsize
    if max_elements < 1:
        raise ValueError(
            f"max_bytes ({max_bytes}) is smaller than one element ({itemsize} bytes)"
        )

    out_shape = _selection_shape(indices, shape)
    total_elements = math.prod(out_shape) if out_shape else 1
    if total_elements <= max_elements:
        return indices, False

    # Normalize each slice to concrete (start, count, step) and shrink axes starting from
    # the leading slice axis so the corner preview fits comfortably inside `max_elements`.
    mutable: list[int | slice] = list(indices)
    slice_axes: list[int] = [i for i, idx in enumerate(mutable) if isinstance(idx, slice)]

    # Recompute counts for each slice axis.
    axis_params: dict[int, tuple[int, int, int]] = {}
    for ax in slice_axes:
        sl = mutable[ax]
        assert isinstance(sl, slice)
        start, stop, step = sl.indices(shape[ax])
        count = len(range(start, stop, step))
        axis_params[ax] = (start, count, step)

    current_total = math.prod(p[1] for p in axis_params.values())
    # Shrink largest axes proportionally / greedily until product <= max_elements.
    for ax in slice_axes:
        if current_total <= max_elements:
            break
        start, count, step = axis_params[ax]
        if count <= 1:
            continue
        other_prod = max(1, current_total // count)
        allowed = max(1, max_elements // other_prod)
        new_count = min(count, allowed)
        new_stop = start + new_count * step
        if step < 0 and new_stop < 0:
            mutable[ax] = slice(start, None, step)
        else:
            mutable[ax] = slice(start, new_stop, step)
        axis_params[ax] = (start, new_count, step)
        current_total = new_count * other_prod

    return tuple(mutable), True


def format_hdf5_selection(indices: tuple[int | slice, ...]) -> str:
    """Serialize parsed slice indices back to a canonical h5grove `selection` query string."""
    if not indices:
        return ""
    tokens: list[str] = []
    for idx in indices:
        if isinstance(idx, int):
            tokens.append(str(idx))
        else:
            start = "" if idx.start is None else str(idx.start)
            stop = "" if idx.stop is None else str(idx.stop)
            if idx.step is None or idx.step == 1:
                tokens.append(f"{start}:{stop}")
            else:
                tokens.append(f"{start}:{stop}:{idx.step}")
    return ",".join(tokens)


def summarize_array_slice(
    arr: np.ndarray[Any, Any],
    *,
    file_path: str,
    dataset_path: str,
    complex_mode: Literal["magnitude", "phase", "real", "imag", "both"] = "magnitude",
    truncated: bool = False,
) -> Hdf5SliceResult:
    """Summarize a real or complex NumPy slice into a compact `Hdf5SliceResult`."""
    is_complex = bool(np.issubdtype(arr.dtype, np.complexfloating))
    flat = arr.ravel()

    has_nan = False
    has_inf = False
    min_value: float | None = None
    max_value: float | None = None
    mean_value: float | None = None
    preview: list[Any] = []

    if is_complex:
        has_nan = bool(np.isnan(arr.real).any() or np.isnan(arr.imag).any())
        has_inf = bool(np.isinf(arr.real).any() or np.isinf(arr.imag).any())

        if complex_mode == "magnitude":
            scalar_vals = np.abs(flat)
            preview = [_safe_float(float(v)) for v in scalar_vals[:_PREVIEW_LIMIT]]
        elif complex_mode == "phase":
            scalar_vals = np.angle(flat)
            preview = [_safe_float(float(v)) for v in scalar_vals[:_PREVIEW_LIMIT]]
        elif complex_mode == "real":
            scalar_vals = flat.real
            preview = [_safe_float(float(v)) for v in scalar_vals[:_PREVIEW_LIMIT]]
        elif complex_mode == "imag":
            scalar_vals = flat.imag
            preview = [_safe_float(float(v)) for v in scalar_vals[:_PREVIEW_LIMIT]]
        elif complex_mode == "both":
            scalar_vals = np.abs(flat)
            preview = [
                {
                    "real": _safe_float(float(z.real)),
                    "imag": _safe_float(float(z.imag)),
                    "magnitude": _safe_float(float(abs(z))),
                    "phase": _safe_float(float(np.angle(z))),
                }
                for z in flat[:_PREVIEW_LIMIT]
            ]
        else:
            raise ValueError(f"Unsupported complex_mode: {complex_mode!r}")

        finite = scalar_vals[np.isfinite(scalar_vals)]
        if finite.size > 0:
            min_value = float(np.min(finite))
            max_value = float(np.max(finite))
            mean_value = float(np.mean(finite))
    elif np.issubdtype(arr.dtype, np.floating):
        has_nan = bool(np.isnan(flat).any())
        has_inf = bool(np.isinf(flat).any())
        finite = flat[np.isfinite(flat)]
        if finite.size > 0:
            min_value = float(np.min(finite))
            max_value = float(np.max(finite))
            mean_value = float(np.mean(finite))
        preview = [_safe_float(float(v)) for v in flat[:_PREVIEW_LIMIT]]
    elif np.issubdtype(arr.dtype, np.integer) or np.issubdtype(arr.dtype, np.bool_):
        if flat.size > 0:
            min_value = float(np.min(flat))
            max_value = float(np.max(flat))
            mean_value = float(np.mean(flat))
        preview = [bool(v) if isinstance(v, np.bool_) else int(v) for v in flat[:_PREVIEW_LIMIT]]
    else:
        preview = [_json_safe_attr(v) for v in flat[:_PREVIEW_LIMIT]]

    return Hdf5SliceResult(
        file_path=file_path,
        dataset_path=dataset_path,
        shape=[int(d) for d in arr.shape],
        dtype=str(arr.dtype),
        is_complex=is_complex,
        has_nan=has_nan,
        has_inf=has_inf,
        min_value=min_value,
        max_value=max_value,
        mean_value=mean_value,
        preview=preview,
        truncated=truncated,
    )


def _open_h5_readonly(path: Path) -> h5py.File:
    """Open HDF5 read-only without blocking live simulation writers."""
    try:
        return h5py.File(path, "r", locking=False)
    except TypeError:
        return h5py.File(path, "r")


def _local_dataset(fh: h5py.File, path: str) -> h5py.Dataset:
    """Resolve each component before opening it, including intermediate groups."""
    obj = fh
    for part in path.strip("/").split("/"):
        if not isinstance(obj, h5py.Group) or not part or part in {".", ".."} or "\x00" in part:
            raise ValueError(f"Invalid dataset path {path!r}")
        link = obj.get(part, getlink=True)
        if link is None:
            raise KeyError(f"Dataset {path!r} not found in {fh.filename}")
        if not isinstance(link, h5py.HardLink):
            raise ValueError(f"Cannot follow a linked HDF5 path {path!r}")
        obj = obj[part]
    if not isinstance(obj, h5py.Dataset):
        raise TypeError(f"HDF5 object {path!r} is not a dataset")
    if obj.is_virtual or obj.external:
        raise ValueError(f"Cannot read external or virtual dataset {path!r}")
    return obj


_MAX_SAMPLE_BYTES = 512 * 1024


def _complete_samples(fh: h5py.File, path: str) -> np.ndarray[Any, Any]:
    ds = _local_dataset(fh, path)
    if (
        not ds.size or ds.dtype.kind not in "iuf" or ds.dtype.itemsize > 8
        or ds.nbytes > _MAX_SAMPLE_BYTES
        or (ds.chunks and math.prod(ds.chunks) * ds.dtype.itemsize > _MAX_SAMPLE_BYTES)
    ):
        raise ValueError("expected a nonempty real array within the sample budget")
    data = np.asarray(ds[()])
    if not np.isfinite(data).all():
        raise ValueError("nonfinite samples")
    return data


def sampled_range(
    path: Path, dataset: str, *, axis: str | None = None, interval: list[float] | None = None,
) -> dict[str, Any]:
    """Extrema over actual samples only. Never treat a truncated preview as the full array."""
    with _open_h5_readonly(path) as fh:
        values = _complete_samples(fh, dataset)
        coords = None
        if axis is not None or interval is not None:
            if not isinstance(axis, str) or not axis or not isinstance(interval, list) or (
                len(interval) != 2 or not all(type(v) in (float, int) and math.isfinite(v) for v in interval)
                or interval[0] > interval[1]
            ):
                raise ValueError("expected an axis and an ordered, finite interval")
            coords = _complete_samples(fh, axis)
            if coords.ndim != 1 or coords.shape != values.shape:
                raise ValueError("axis and values must be aligned 1D samples")
            keep = (coords >= interval[0]) & (coords <= interval[1])
            coords, values = coords[keep], values[keep]
            if not values.size:
                raise ValueError("no samples in the interval")

    result: dict[str, Any] = {"samples": values.size}
    if coords is not None:
        result.update(axis=axis, interval=interval)
    for name, pos in (("min", np.argmin(values)), ("max", np.argmax(values))):
        result[name] = values.item(pos)
        if coords is not None:
            result[name + "_at"] = coords.item(pos)
        else:
            result[name + "_index"] = [int(i) for i in np.unravel_index(pos, values.shape)]
    return result


class LocalHdf5Adapter:
    """Local bounded `h5py` adapter implementing `Hdf5SliceAdapter`."""

    adapter_id: str = "local-h5py"

    def list_datasets(self, file_path: str) -> list[Hdf5DatasetInfo]:
        """List all HDF5 datasets in `file_path` with shape, dtype, nbytes, and complex flag."""
        target = Path(file_path)
        if not target.is_file():
            raise FileNotFoundError(f"HDF5 file not found: {target}")

        datasets: list[Hdf5DatasetInfo] = []
        with _open_h5_readonly(target) as fh:

            def _visitor(name: str, obj: Any) -> None:
                if isinstance(obj, h5py.Dataset):
                    ds_path = "/" + name.lstrip("/")
                    dtype = obj.dtype
                    shape = [int(d) for d in obj.shape]
                    nbytes = int(math.prod(shape) * dtype.itemsize) if shape else int(dtype.itemsize)
                    attrs = {str(k): _json_safe_attr(v) for k, v in obj.attrs.items()}
                    datasets.append(
                        Hdf5DatasetInfo(
                            path=ds_path,
                            shape=shape,
                            dtype=str(dtype),
                            nbytes=nbytes,
                            is_complex=bool(np.issubdtype(dtype, np.complexfloating)),
                            attrs=attrs,
                        )
                    )

            fh.visititems(_visitor)

        datasets.sort(key=lambda item: item.path)
        return datasets

    def read_slice(self, request: Hdf5SliceRequest) -> Hdf5SliceResult:
        """Read a bounded slice from a local HDF5 dataset with native complex128 support."""
        target = Path(request.file_path)
        if not target.is_file():
            raise FileNotFoundError(f"HDF5 file not found: {target}")

        ds_path = "/" + request.dataset_path.lstrip("/")
        with _open_h5_readonly(target) as fh:
            ds = _local_dataset(fh, ds_path)

            shape = tuple(int(d) for d in ds.shape)
            indices = parse_hdf5_selection(request.selection, shape)
            bounded_indices, truncated = _bound_selection_to_max_bytes(
                indices, shape, ds.dtype.itemsize, request.max_bytes
            )
            data = np.asarray(ds[bounded_indices] if bounded_indices else ds[()])

        return summarize_array_slice(
            data,
            file_path=str(target),
            dataset_path=ds_path,
            complex_mode=request.complex_mode,
            truncated=truncated,
        )


def _dtype_from_h5grove_meta(meta: dict[str, Any]) -> np.dtype[Any]:
    """Extract a NumPy dtype from an h5grove `/meta` dataset payload."""
    raw_dtype = meta.get("dtype")
    if isinstance(raw_dtype, str):
        return np.dtype(raw_dtype)
    if isinstance(raw_dtype, dict):
        # h5grove sometimes returns structured dtype descriptions like {"class": "complex", "size": 16}
        # or {"real": "<f8", "imag": "<f8"}.
        dtype_class = str(raw_dtype.get("class", "")).lower()
        size = int(raw_dtype.get("size", 16))
        if dtype_class == "complex" or ("real" in raw_dtype and "imag" in raw_dtype):
            return np.dtype("complex64" if size <= 8 else "complex128")
        if dtype_class == "float":
            return np.dtype("float32" if size <= 4 else "float64")
        if dtype_class == "integer":
            return np.dtype("int32" if size <= 4 else "int64")
    return np.dtype("float64")


def _decode_h5grove_json_payload(payload: Any, dtype: np.dtype[Any]) -> np.ndarray[Any, Any]:
    """Convert an h5grove JSON `/data` response into a typed real or complex NumPy array."""
    if np.issubdtype(dtype, np.complexfloating):

        def _to_float_component(val: Any) -> float:
            if val is None:
                return float("nan")
            return float(val)

        def _convert_complex(obj: Any) -> Any:
            if isinstance(obj, dict) and "real" in obj and "imag" in obj:
                return complex(_to_float_component(obj["real"]), _to_float_component(obj["imag"]))
            if (
                isinstance(obj, list)
                and len(obj) == 2
                and all(x is None or isinstance(x, int | float | str) for x in obj)
            ):
                return complex(_to_float_component(obj[0]), _to_float_component(obj[1]))
            if isinstance(obj, str):
                return complex(obj)
            if isinstance(obj, list):
                return [_convert_complex(item) for item in obj]
            return complex(_to_float_component(obj))

        converted = _convert_complex(payload)
        return np.asarray(converted, dtype=dtype)

    return np.asarray(payload, dtype=dtype)


class H5GroveClientAdapter:
    """HTTP `h5grove` slice adapter (`/meta`, `/data`, `/attr`) implementing `Hdf5SliceAdapter`."""

    adapter_id: str = "h5grove"

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8888",
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._external_client = client
        self._timeout = timeout

    def _get(self, endpoint: str, params: dict[str, Any]) -> httpx.Response:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        if self._external_client is not None:
            resp = self._external_client.get(url, params=params)
        else:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp

    def get_metadata(self, file_path: str, path: str = "/") -> dict[str, Any]:
        """Fetch h5grove `/meta` metadata for a group or dataset."""
        resp = self._get("meta/", {"file": file_path, "path": path, "resolve_links": "only_valid"})
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError(f"Unexpected h5grove /meta response for {path!r}")
        return data

    def get_attributes(self, file_path: str, path: str = "/") -> dict[str, Any]:
        """Fetch h5grove `/attr` attributes for a group or dataset."""
        resp = self._get("attr/", {"file": file_path, "path": path})
        data = resp.json()
        return data if isinstance(data, dict) else {}

    def list_datasets(self, file_path: str) -> list[Hdf5DatasetInfo]:
        """Recursively traverse h5grove `/meta` groups to enumerate all datasets."""
        datasets: list[Hdf5DatasetInfo] = []

        def _walk(path: str) -> None:
            meta = self.get_metadata(file_path, path)
            kind = str(meta.get("type", "")).lower()
            if kind == "dataset":
                dtype = _dtype_from_h5grove_meta(meta)
                shape = [int(d) for d in meta.get("shape", [])]
                nbytes = int(math.prod(shape) * dtype.itemsize) if shape else int(dtype.itemsize)
                attrs_raw = meta.get("attributes")
                if isinstance(attrs_raw, dict):
                    attrs = {str(k): _json_safe_attr(v) for k, v in attrs_raw.items()}
                else:
                    attrs = {}
                datasets.append(
                    Hdf5DatasetInfo(
                        path="/" + path.lstrip("/"),
                        shape=shape,
                        dtype=str(dtype),
                        nbytes=nbytes,
                        is_complex=bool(np.issubdtype(dtype, np.complexfloating)),
                        attrs=attrs,
                    )
                )
            elif kind == "group":
                for child in meta.get("children", []):
                    child_name = child.get("name") if isinstance(child, dict) else str(child)
                    if not child_name:
                        continue
                    child_path = (
                        f"/{child_name.lstrip('/')}"
                        if path == "/"
                        else f"{path.rstrip('/')}/{child_name.lstrip('/')}"
                    )
                    if isinstance(child, dict) and str(child.get("type", "")).lower() == "dataset" and "shape" in child and "dtype" in child:
                        dtype = _dtype_from_h5grove_meta(child)
                        shape = [int(d) for d in child.get("shape", [])]
                        nbytes = int(math.prod(shape) * dtype.itemsize) if shape else int(dtype.itemsize)
                        raw_attrs = child.get("attributes")
                        attrs = (
                            {str(k): _json_safe_attr(v) for k, v in raw_attrs.items()}
                            if isinstance(raw_attrs, dict)
                            else {}
                        )
                        datasets.append(
                            Hdf5DatasetInfo(
                                path=child_path,
                                shape=shape,
                                dtype=str(dtype),
                                nbytes=nbytes,
                                is_complex=bool(np.issubdtype(dtype, np.complexfloating)),
                                attrs=attrs,
                            )
                        )
                    else:
                        _walk(child_path)

        _walk("/")
        datasets.sort(key=lambda item: item.path)
        return datasets

    def read_slice(self, request: Hdf5SliceRequest) -> Hdf5SliceResult:
        """Query `/meta` first to enforce `max_bytes`, then stream only the bounded `/data` slice."""
        ds_path = "/" + request.dataset_path.lstrip("/")
        meta = self.get_metadata(request.file_path, ds_path)
        if str(meta.get("type", "dataset")).lower() != "dataset":
            raise TypeError(f"Remote h5grove path {ds_path!r} is not a dataset")

        dtype = _dtype_from_h5grove_meta(meta)
        shape = tuple(int(d) for d in meta.get("shape", []))
        indices = parse_hdf5_selection(request.selection, shape)
        bounded_indices, truncated = _bound_selection_to_max_bytes(
            indices, shape, dtype.itemsize, request.max_bytes
        )
        bounded_shape = _selection_shape(bounded_indices, shape)
        selection_param = format_hdf5_selection(bounded_indices)

        params: dict[str, Any] = {
            "file": request.file_path,
            "path": ds_path,
            "format": "json",
        }
        if selection_param:
            params["selection"] = selection_param

        resp = self._get("data/", params)
        content_type = resp.headers.get("content-type", "")
        if "application/octet-stream" in content_type:
            arr = np.frombuffer(resp.content, dtype=dtype)
            if bounded_shape and arr.size == math.prod(bounded_shape):
                arr = arr.reshape(bounded_shape)
        else:
            arr = _decode_h5grove_json_payload(resp.json(), dtype)

        return summarize_array_slice(
            arr,
            file_path=request.file_path,
            dataset_path=ds_path,
            complex_mode=request.complex_mode,
            truncated=truncated,
        )
