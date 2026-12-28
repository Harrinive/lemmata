import hashlib
import json
import sys
from pathlib import Path

import h5py
import numpy as np
import yaml
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import load_workspace_receipts
from lemmata_kg import audit_graph_compact
from lemmata_runs.dataset_browser import inspect_data_file, slice_data_file
from lemmata_verify.gate import verify_receipt_integrity
from scipy.stats import beta, poisson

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
                q = slice_data_file(f, v.path, complex_mode=mode, max_grid_2d=4096)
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
# The 0.2 review packet stays frozen. Check this reference against its own
# primary data, model definitions and attached evidence.
claims = {}
for path in (d / "knowledge/claims").glob("*.md"):
    claim = yaml.safe_load(path.read_text().split("---", 2)[1])
    assert claim["id"] == path.stem
    claims[claim["id"]] = claim
    for artifact in claim["artifacts"]:
        if artifact.get("file"):
            assert (d / artifact["file"]).is_file(), artifact
        if artifact.get("hdf5_path"):
            with h5py.File(d / artifact["file"]) as data:
                assert artifact["hdf5_path"] in data
    if claim.get("priority") == "core":
        assert any(a.get("arxiv_id") for a in claim["artifacts"])
    if claim.get("kind") == "numeric":
        # An operator may already have accepted a claim in the live workspace.
        if path.stem == "C-07":
            assert claim["status"] == "superseded"
        elif claim["status"] == "verified":
            assert any(
                event["action"] == "accept_claim" and event["actor"] == "researcher"
                and event["payload"]["claim_id"] == path.stem
                for event in map(json.loads, (d / ".research/events.jsonl").read_text().splitlines())
            )
        else:
            assert claim["status"] == "proposed"
    if claim.get("kind") == "question":
        assert claim["status"] != "verified"
for source, kind, target in [
    ("C-03", "refutes", "H-01"),
    ("A-10", "refutes", "H-02"),
    ("A-09", "supersedes", "A-03"),
    ("A-12", "supersedes", "C-07"),
]:
    assert claims[target]["priority"] == "archived"
    assert claims[target]["status"] == ("refuted" if kind == "refutes" else "superseded")
    assert any(e["kind"] == kind and e["target"] == target for e in claims[source]["edges"])
g = audit_graph_compact(d)
assert g["total_claims"] == len(claims) == 29 and g["total_edges"] == 52 and g["cluster_count"] == 6
assert g["priority_counts"] == {"core": 8, "supporting": 14, "archived": 7}
assert g["core_subgraph_connected"] and not g["warnings"] and not g["has_cycles"]
assert claims["A-07"]["kind"] == "analytic"
assert claims["A-07"].get("priority") != "archived"
assert {"C-16", "C-15", "A-07"} <= {
    e["target"] for e in claims["A-12"]["edges"] if e["kind"] == "depends_on"
}
assert all(e["target"] in claims for c in claims.values() for e in c["edges"])
assert all(
    set(json.loads(line)["claim_ids"]) <= claims.keys()
    for line in (d / "runs/runs.jsonl").read_text().splitlines() if line.strip()
)
info["graph"] = g
recs = load_workspace_receipts(d)
runs = {
    json.loads(line)["run_id"]
    for line in (d / "runs/runs.jsonl").read_text().splitlines()
    if line.strip()
}
assert len(recs) == len(runs) == len(info["files"]) == 19 and {r.run_id for r in recs} == runs, (
    "Missing or invalid verification records"
)
assert all(
    r.passed and r.has_non_vacuous_pass() and r.is_current(d) and verify_receipt_integrity(r)
    for r in recs
)
figures = [json.loads(line) for line in (d / "runs/figures.jsonl").read_text().splitlines()]
assert len(figures) == len({f["fig_path"] for f in figures}) == 14
published = {f["fig_path"] for f in figures}
assert published == {
    a["file"] for c in claims.values() for a in c["artifacts"]
    if a["role"] == "figure" and a["file"].startswith("runs/")
}
assert published == {
    fig for line in (d / "runs/runs.jsonl").read_text().splitlines()
    for fig in json.loads(line)["figures"]
}
for fig in figures:
    assert hashlib.sha256((d / fig["fig_path"]).read_bytes()).hexdigest() == fig["sha256"]
    assert set(fig["run_ids"]) <= runs
info["receipts"] = len(recs)
studies = WorkbenchService(d).list_studies(include_thumbnails=False)["studies"]
info["health"] = {s["title"]: s["overall_health"] for s in studies}
assert len(studies) == 13 and set(info["health"].values()) == {"pass"}
records = {}
for folder in ("run-stdout", "run-metrics"):
    captures = [json.loads(p.read_text()) for p in (d / ".research" / folder).glob("*.json")]
    records[folder] = {r["run_id"]: r for r in captures}
    assert len(captures) == len(runs) and set(records[folder]) == runs
for rid, capture in records["run-stdout"].items():
    assert not capture["truncated"] and capture["exit_code"] == 0
    (measured,) = [
        json.loads(line[13:])
        for line in capture["stdout"].splitlines()
        if line.startswith("METRICS_JSON:")
    ]
    saved = records["run-metrics"][rid]
    assert measured == saved["metrics"]
    for file, digest in saved["input_sha256"].items():
        assert hashlib.sha256((d / file).read_bytes()).hexdigest() == digest


def arrays(name):
    with h5py.File(d / "runs" / (name + ".h5")) as h:
        return {k: a[:] for k, a in h["results"].items()}


# The coherent-state illustration uses a Fock count, independently of the branch step.
assert round(100 * poisson.pmf(10, 10), 1) == 12.5
assert round(100 * poisson.sf(10, 10), 1) == 41.7
with h5py.File(d / "runs/07_tail.h5") as h:
    counts = h["axes/cutoff"][:]
    means = h["axes/mean_photons"][:]
    np.testing.assert_allclose(h["results/tail_probability"][:], poisson.sf(counts[:, None], means))

# The integer survey and the close-up follow a moving three-photon resonance.
trace = arrays("17_refinement")
qstar = trace["resonant_charge"]
gaps = trace["minimum_splitting"]
assert np.all(np.diff(qstar, axis=1) > 0)
assert np.max(abs(qstar[-1] - qstar[-2])) < 1e-7
assert np.max(abs(gaps[-1] - gaps[-2])) < 1e-5
assert gaps[-1, 10] < .5 < gaps[-1, 15] < gaps[-1, 20]
np.testing.assert_allclose(qstar[-1, [15, 20]], [.406595, .407699], rtol=0, atol=5e-7)
with h5py.File(d / "runs/11_modes.h5") as closeup:
    assert abs(closeup.attrs["reference_charge"] - qstar[-1, 15]) < 1e-7
    assert abs(closeup["results/gap_convergence"][-1] - gaps[-1, 15]) < 1e-5

# Check the state labels on both sides of the two avoided crossings.
cross = arrays("04_crossing")
for key, mask in (("endpoint_overlap_0_21", np.eye(2)), ("endpoint_overlap_7_17", 1 - np.eye(2))):
    assert np.array_equal(cross[key] > 0.5, mask.astype(bool))
assert np.array_equal(
    arrays("11_modes")["level_one"][[0, -1]] > 0.5, [[False, True], [True, False]]
)

# Ground and excited hits are a union. An unresolved onset has sentinel -1.
small, large = arrays("09_survey"), arrays("12_basis")
centers, order = arrays("10_charges"), arrays("14_order")
for i, mode in enumerate(("charge_", "transition_")):
    for data in (small, large):
        for suffix in ("", "higher_", "lower_") if data is small else ("",):
            onset = np.stack(
                [data[mode + suffix + branch + "_onset"] for branch in ("ground", "excited")]
            )
            assert np.all((onset == -1) | (onset >= 0))
            first = np.where(onset < 0, np.inf, onset).min(axis=0)
            hits = first[:, :, None] <= np.arange(41)
            frac = data[mode + suffix + ("threshold_" if suffix else "") + "fraction"]
            np.testing.assert_array_equal(hits.mean(axis=1), frac)
            if data is small and not suffix:
                for b in (10, 20, 30, 40):
                    mesh = [hits[:, ::stride, b].mean(axis=1) for stride in (8, 4, 2, 1)]
                    np.testing.assert_array_equal(mesh, data[mode + "mesh_at_" + str(b)])
        assert np.all(small[mode + "lower_threshold_fraction"] >= small[mode + "fraction"])
        assert np.all(small[mode + "higher_threshold_fraction"] <= small[mode + "fraction"])
    maxima = np.rint(401 * large[mode + "fraction"][1:, 10::10].max(axis=0)).astype(int)
    np.testing.assert_array_equal(maxima, ([1, 1, 5, 9], [0, 3, 5, 7])[i])
    assert np.all(centers[mode + "center_excitation"] > 3.4)
    assert np.all(centers[mode + "nearest_excitation"] < 0.26)
    assert np.all(centers[mode + "gap"] < 0.1)
    for label in ("lower_0_10", "upper_0_10", "lower_7_6", "upper_7_6"):
        assert np.all(centers[mode + label] > 0.45)
    assert np.all(centers[mode + "gap_discrepancy"] < 1e-5)
    rows = slice(2 + 9 * i, 11 + 9 * i)
    np.testing.assert_array_equal(centers[mode + "center"], order["charge"][rows])
    np.testing.assert_allclose(
        centers[mode + "onset"][:, -1], order["parallel_minimum"][rows], atol=1e-6
    )
    np.testing.assert_allclose(
        np.median(small[mode + "frequency_difference_at_10"][3]), (-2.23, -1.89)[i], atol=0.005
    )
assert small["charge_excited_onset"][3, 108] > 0 > large["charge_excited_onset"][3, 108]
assert 3.5 < arrays("13_zoom")["width"][-1] < 3.7
for variant in ("parallel_", "priority_"):
    hits = order[variant + "excitation"] >= 2 + order["seed"][:, None]
    assert hits.any(axis=1).all()
    np.testing.assert_array_equal(hits.argmax(axis=1), [21, 7] + [10] * 18)
    np.testing.assert_array_equal(hits.argmax(axis=1), order[variant + "first_step"])
    occupations = order[variant + "occupation"]
    np.testing.assert_array_equal(
        np.where(hits, occupations, np.inf).min(axis=1), order[variant + "minimum"]
    )
    np.testing.assert_array_equal(
        occupations[np.arange(20), hits.argmax(axis=1)], order[variant + "first_occupation"]
    )
np.testing.assert_allclose(
    order["parallel_first_occupation"], order["priority_first_occupation"], atol=1e-5
)
assert order["priority_excitation"][0, 22] < 0.1 and order["parallel_excitation"][0, 22] > 6
np.testing.assert_allclose(
    arrays("08_exchange")["transmon_excitation"][0], order["parallel_excitation"][0], atol=1e-5
)
# Reconstruct all plotted medians, including the paired differences at 7.26 GHz.
separation = arrays("15_contrast")
info["frequency_difference_MHz"] = {}
for device in ("charge", "transition"):
    samples = small[device + "_frequency_difference_at_10"][1:]
    expected = np.array([np.median(samples[:, ::k], axis=1) for k in (8, 4, 2, 1)])
    np.testing.assert_allclose(separation[device + "_median"], expected, atol=1.0e-10, rtol=0)
    info["frequency_difference_MHz"][device] = expected[-1].tolist()
info["excited_branch_minima"] = [order[rule + "_minimum"][1] for rule in ("parallel", "priority")]
np.testing.assert_allclose(info["excited_branch_minima"], [4.07622, 5.2371], atol=0.0001)
# Reconstruct the frequency decision from individual charges, including the three
# basis sizes. Only the main, unweighted 25-addition test gets confidence bars.
window = arrays("16_window")
with h5py.File(d / "runs/16_window.h5") as h:
    freq = h["axes/frequency"][:]
    q = {k: h[f"axes/charge_{k}"][:] for k in (14, 16, 18)}
    steps = h["axes/additions"][:]
    sizes = h["axes/samples"][:].astype(int)
    assert h.attrs["absent"] == 26
    for n in q:
        draws = np.random.default_rng(int(h.attrs["seed"])).uniform(0, .5, len(q[n]))
        np.testing.assert_array_equal(q[n], np.sort(draws))
assert len(freq) == 30 and np.array_equal(steps, np.arange(26))
band = (freq >= 7.24) & (freq <= 7.32)
controls = np.isin(freq, [7., 7.5])
np.testing.assert_allclose(freq[band], np.arange(7240,7321,5)/1000)
info["window"] = {}
for tag in ("charge", "transition"):
    w = {k.removeprefix(tag+"_"): v for k,v in window.items() if k.startswith(tag+"_")}
    def hits(n, w=w):
        return np.minimum(w[f"first_ground_{n}"], w[f"first_excited_{n}"])
    first = hits(14)
    cumulative = (first[:, :, None] <= steps).mean(axis=1)
    np.testing.assert_array_equal(w["cumulative"], cumulative)
    np.testing.assert_array_equal(w["fraction"], cumulative[:, -1])
    if tag == "transition":
        np.testing.assert_array_equal((first[freq == 7.26] <= 10).sum(), 2)
        np.testing.assert_array_equal((first[freq == 7.00] <= 10).sum(), 1)
    event = first <= 25
    np.testing.assert_array_equal(w["median_separation"], np.median(w["separation_14"], axis=1))
    # The frequency tradeoff uses the same 17 samples and controls as the charge fractions.
    separation = np.abs(w["median_separation"])
    assert separation[freq == 7.0].item() > separation[band].max()
    assert separation[band].min() > separation[freq == 7.5].item()
    assert np.all(np.diff(separation[band]) < 0)
    np.testing.assert_array_equal(w["by_occupation_20"], (w["onset_14"] <= 20).mean(axis=1))
    for a,b in (("low","lower"),("high","higher")):
        np.testing.assert_array_equal(w[a+"_threshold"], (w[b+"_14"] <= 25).mean(axis=1))
    for name, sign in (("weight_zero",1),("weight_half",-1)):
        values = np.average(event, axis=1, weights=1+sign*np.cos(2*np.pi*q[14]))
        np.testing.assert_allclose(w[name], values, atol=1e-14)
    for k in ("fraction","low_threshold","high_threshold","weight_zero","weight_half","by_occupation_20"):
        assert w[k][band].max() < w[k][controls].min()
    k = event.sum(axis=1)
    tail = .025 / (2*len(freq))
    np.testing.assert_allclose(w["lower_bound"], beta.ppf(tail, k, 4097-k), atol=1e-13)
    np.testing.assert_allclose(w["upper_bound"], beta.ppf(1-tail, k+1, 4096-k), atol=1e-13)
    assert w["upper_bound"][band].max() < w["lower_bound"][controls].min()
    matched = []
    for n in (14,16,18):
        index = np.searchsorted(q[n], q[18])
        np.testing.assert_array_equal(q[n][index], q[18])
        m = hits(n)[:, index] <= 25
        matched.append(m)
        counts = (hits(n) <= 25).sum(axis=1)
        assert counts[band].max() < counts[controls].min()
    np.testing.assert_array_equal(matched[1], matched[2])
    np.testing.assert_array_equal(w["matched"], np.mean(matched,axis=2))
    order = np.argsort(np.random.default_rng(124807).uniform(0,.5,4096)).argsort()
    nested = np.array([event[:,order[:n]].mean(axis=1) for n in sizes])
    np.testing.assert_array_equal(w["nested"], nested)
    info["window"][tag] = {"counts": k[band].tolist(), "controls": k[controls].tolist(),
                               "upper_bound": w["upper_bound"][band].max()}

# Reconstruct the three representative Floquet gap curves under both calibrations.
drive = arrays("18_drive")
with h5py.File(d / "runs/18_drive.h5") as h:
    np.testing.assert_array_equal(h["axes/frequency"][:], freq[band | controls])
    np.testing.assert_array_equal(h["axes/mean_photons"][:], np.arange(4.,26.))
for name in ("charge_", "transition_"):
    gap = drive[name+"gap"]
    assert np.all(np.diff(gap, axis=1) > 0)
    assert np.all(gap[1:-1].max(axis=0) < gap[[0,-1]].min(axis=0))
    assert drive[name+"gap_drift"][-2].max() < 1e-4
    assert drive[name+"charge_drift"][-2].max() < 1e-6
    assert np.all(np.diff(drive[name+"resonant_charge"][1:-1], axis=1) < 0)
np.testing.assert_allclose(drive["charge_resonant_charge"][9,[0,-1]], [.193,.150], atol=.0005)
print(json.dumps(info, indent=2))
