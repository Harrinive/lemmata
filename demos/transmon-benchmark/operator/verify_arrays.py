import json
import sys
from pathlib import Path

import h5py
import numpy as np
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import load_workspace_receipts
from lemmata_kg import audit_graph_compact
from lemmata_runs.dataset_browser import inspect_data_file, slice_data_file
from lemmata_verify.gate import verify_receipt_integrity

if not __debug__:
    raise RuntimeError("Run without -O so all checks are active")
d = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "reference"
)
info = {"datasets": 0, "arrays": 0, "dimension_scales": 0, "complex": [], "files": {}}
for f in sorted((d / "runs").glob("*.h5")):
    ent = inspect_data_file(f).entries
    info["files"][f.name] = len(ent)
    with h5py.File(f, "r", locking=False) as h:
        for v in ent:
            info["datasets"] += 1
            if h[v.path].is_scale:
                info["dimension_scales"] += 1
                continue
            info["arrays"] += 1
            dataset = h[v.path]
            paths = list(dataset.attrs["axis_datasets"])
            assert len(paths) == dataset.ndim and paths == v.axis_names
            for j, path in enumerate(paths):
                assert dataset.dims[j][0].name == path
                assert dataset.shape[j] == len(h[path]) and np.all(np.diff(h[path][:]) > 0)
            modes = [("magnitude", lambda x: x)]
            if dataset.dtype == "complex128":
                modes = [
                    ("magnitude", np.abs),
                    ("phase", np.angle),
                    ("real", np.real),
                    ("imag", np.imag),
                ]
                info["complex"].append([f.name, v.path])
            for mode, fn in modes:
                q = slice_data_file(f, v.path, complex_mode=mode, max_grid_2d=500)
                json.dumps(q.model_dump(mode="python"), allow_nan=False)
                if v.ndim == 1:
                    values = q.values_1d
                    coords = [q.coords_1d]
                else:
                    values = q.grid_2d
                    coords = [q.y_coords_2d, q.x_coords_2d]
                assert not q.truncated and not q.downsampled
                for j, path in enumerate(paths):
                    assert np.allclose(coords[j], h[path][:], atol=1e-13, rtol=1e-13), (
                        v.path,
                        path,
                    )
                assert np.allclose(values, fn(dataset[:]), atol=2e-13, rtol=2e-13), (v.path, mode)
expected = json.loads(
    (Path(__file__).resolve().parents[1] / "review/records/checks.json").read_text()
)
# The historical browser classified tail_at_cutoff as an axis by its name.
# Use the HDF5 dimension scales so this result also gets checked.
assert (info["arrays"], info["dimension_scales"]) == (79, 27)
for key in ("datasets", "files", "complex"):
    assert info[key] == expected[key], (key, info[key], expected[key])
g = audit_graph_compact(d)
for key in ("total_claims", "total_edges", "cluster_count", "priority_counts"):
    assert g[key] == expected["graph"][key], (key, g[key], expected["graph"][key])
assert g["core_subgraph_connected"] and not g["warnings"] and not g["has_cycles"]
info["graph"] = g
recs = load_workspace_receipts(d)
runs = {
    json.loads(line)["run_id"]
    for line in (d / "runs/runs.jsonl").read_text().splitlines()
    if line.strip()
}
assert len(recs) == len(runs) == expected["receipts"] and {r.run_id for r in recs} == runs, (
    "Missing or invalid verification records"
)
assert all(
    r.passed and r.has_non_vacuous_pass() and r.is_current(d) and verify_receipt_integrity(r)
    for r in recs
)
info["receipts"] = len(recs)
studies = WorkbenchService(d).list_studies(include_thumbnails=False)["studies"]
info["health"] = {s["title"]: s["overall_health"] for s in studies}
assert (
    len(studies) == 7
    and info["health"] == expected["health"]
    and set(info["health"].values()) == {"pass"}
)
print(json.dumps(info, indent=2))
