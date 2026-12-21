"""Offline unit tests for `lemmata-runs` (AST hashing, sillon guards, RunCard store, complex HDF5, MCP)."""

from __future__ import annotations

import asyncio
import math
import stat
import sys
import zipfile
from pathlib import Path
from typing import Any

import h5py
import httpx
import numpy as np
import pytest
from lemmata_core.protocols import Hdf5SliceAdapter, SimulationStoreAdapter
from lemmata_core.runs import (
    Hdf5SliceRequest,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    ToleranceCheck,
)
from lemmata_runs import (
    H5GroveClientAdapter,
    InvalidFilterKeyError,
    LemmataRunStore,
    LocalHdf5Adapter,
    ZipSlipError,
    build_mcp_server,
    canonical_array_sha256,
    canonical_value_sha256,
    check_safe_prune_targets,
    classify_code_change,
    enforce_sqlite_wal,
    hash_python_files,
    hash_python_source,
    safe_excepthook_scope,
    safe_extract_bundle_zip,
    sha256_file,
    validate_bundle_zip,
    validate_filter_key,
)


@pytest.mark.unit
def test_protocol_conformance(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    assert isinstance(store, SimulationStoreAdapter)
    assert isinstance(LocalHdf5Adapter(), Hdf5SliceAdapter)
    assert isinstance(H5GroveClientAdapter(), Hdf5SliceAdapter)


@pytest.mark.unit
def test_ast_three_tier_code_hashing_literal_normalization(tmp_path: Path) -> None:
    base = '''
def hamiltonian(EJ, EC, phi_ext):
    """Fluxonium Hamiltonian."""
    n_cut = 30
    scale = 1.0
    return -EJ * scale * phi_ext + 4.0 * EC * n_cut
'''
    cosmetic = '''
def hamiltonian(EJ, EC, phi_ext):
    """Fluxonium Hamiltonian."""
    # Added comment and changed spacing
    n_cut   =   30
    scale = 1.0
    return -EJ * scale * phi_ext + 4.0 * EC * n_cut
'''
    tuned_constants = '''
def hamiltonian(EJ, EC, phi_ext):
    """Updated docstring for sweep."""
    n_cut = 60
    scale = 2.5
    return -EJ * scale * phi_ext + 8.0 * EC * n_cut
'''
    sign_bug = '''
def hamiltonian(EJ, EC, phi_ext):
    """Fluxonium Hamiltonian."""
    n_cut = 30
    scale = 1.0
    return +EJ * scale * phi_ext - 4.0 * EC * n_cut
'''

    v_base = hash_python_source(base)
    v_cosmetic = hash_python_source(cosmetic)
    v_consts = hash_python_source(tuned_constants)
    v_bug = hash_python_source(sign_bug)

    assert classify_code_change(v_base, v_base) == "same"

    # Comments/formatting change source_hash only
    assert v_base.source_hash != v_cosmetic.source_hash
    assert v_base.ast_hash == v_cosmetic.ast_hash
    assert v_base.logic_hash == v_cosmetic.logic_hash
    assert classify_code_change(v_base, v_cosmetic) == "cosmetic"

    # Tuned constants & docstring edits change source + ast, keep logic_hash identical
    assert v_base.source_hash != v_consts.source_hash
    assert v_base.ast_hash != v_consts.ast_hash
    assert v_base.logic_hash == v_consts.logic_hash
    assert classify_code_change(v_base, v_consts) == "constants"

    # Sign / operator bug changes all three hashes including logic_hash
    assert v_base.logic_hash != v_bug.logic_hash
    assert classify_code_change(v_base, v_bug) == "logic_changed"

    # Multi-file aggregate hash is order-independent
    f1 = tmp_path / "a.py"
    f2 = tmp_path / "b.py"
    f1.write_text("x = 1\n", encoding="utf-8")
    f2.write_text("y = 2 + x\n", encoding="utf-8")
    m1 = hash_python_files([f1, f2], root=tmp_path)
    m2 = hash_python_files([f2, f1], root=tmp_path)
    assert m1.logic_hash == m2.logic_hash
    assert m1.ast_hash == m2.ast_hash

    with pytest.raises(ValueError, match="Failed to parse"):
        hash_python_source("def broken(:\n")


@pytest.mark.unit
def test_sillon_guard_zip_slip_rejection_and_safe_extract(tmp_path: Path) -> None:
    target = tmp_path / "extract_root"

    # 1. Valid bundle succeeds
    good_zip = tmp_path / "good.sillon"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("runs/abc/manifest.json", '{"ok": true}')
        zf.writestr("runs/abc/data/summary.txt", "42")

    members = validate_bundle_zip(good_zip, target)
    assert len(members) == 2
    extracted = safe_extract_bundle_zip(good_zip, target)
    assert len(extracted) == 2
    assert (target / "runs/abc/manifest.json").read_text(encoding="utf-8") == '{"ok": true}'

    # 2. Classic Zip-slip traversal rejected BEFORE writing anything
    evil_target = tmp_path / "evil_extract"
    traversal_zip = tmp_path / "traversal.sillon"
    with zipfile.ZipFile(traversal_zip, "w") as zf:
        zf.writestr("runs/ok.txt", "benign")
        zf.writestr("runs/uuid/artifact/../../../../escape.txt", "pwned")

    with pytest.raises(ZipSlipError):
        validate_bundle_zip(traversal_zip, evil_target)
    with pytest.raises(ZipSlipError):
        safe_extract_bundle_zip(traversal_zip, evil_target)
    assert not evil_target.exists()
    assert not (tmp_path / "escape.txt").exists()

    # 3. Absolute path rejected
    abs_zip = tmp_path / "abs.sillon"
    with zipfile.ZipFile(abs_zip, "w") as zf:
        zf.writestr("/etc/passwd", "nope")
    with pytest.raises(ZipSlipError):
        validate_bundle_zip(abs_zip, evil_target)

    # 4. Windows backslash traversal & drive letter rejected
    win_zip = tmp_path / "win.sillon"
    with zipfile.ZipFile(win_zip, "w") as zf:
        zf.writestr(r"runs\..\..\escape.txt", "nope")
    with pytest.raises(ZipSlipError):
        validate_bundle_zip(win_zip, evil_target)

    # 5. Symlink entry inside ZIP rejected
    sym_zip = tmp_path / "sym.sillon"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        info = zipfile.ZipInfo("runs/link")
        info.create_system = 3  # Unix
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(ZipSlipError, match="Symlink"):
        validate_bundle_zip(sym_zip, evil_target)


@pytest.mark.unit
def test_sillon_guard_sql_filter_key_validation(tmp_path: Path) -> None:
    assert validate_filter_key("E_J") == "E_J"
    assert validate_filter_key("physical.flux_ext") == "physical.flux_ext"
    assert validate_filter_key("numerical.N_cut") == "numerical.N_cut"

    malicious_keys = [
        "",
        "E_J' OR '1'='1",
        "E_J; DROP TABLE runs;--",
        "physical.E_J--comment",
        "physical.E_J /* block */",
        "123_starts_with_digit",
        "has space",
        "a..b",
        "a$(whoami)",
        "x" * 200,
    ]
    for bad in malicious_keys:
        with pytest.raises(InvalidFilterKeyError):
            validate_filter_key(bad)

    # Store must enforce filter validation on queries
    store = LemmataRunStore(tmp_path)
    with pytest.raises(InvalidFilterKeyError):
        store.list_runs(param_filters={"E_J' OR 1=1--": 10.0})


@pytest.mark.unit
def test_sillon_guard_wal_excepthook_prune_and_canonical_array_hash(tmp_path: Path) -> None:
    # Bug 3: Enforce WAL + busy_timeout=10000 + synchronous=NORMAL on custom storage_root
    custom_db = tmp_path / "custom_storage_root" / "database.sql"
    pragmas = enforce_sqlite_wal(custom_db)
    assert pragmas["journal_mode"] == "wal"
    assert pragmas["busy_timeout"] == 10000
    assert pragmas["synchronous"] == 1  # NORMAL
    assert pragmas["foreign_keys"] is True

    # Bug 4: 1,000-iteration sweep never leaks sys.excepthook chain
    original_hook = sys.excepthook
    for _ in range(1000):
        with safe_excepthook_scope():
            prev = sys.excepthook
            sys.excepthook = lambda et, ev, tb, p=prev: p(et, ev, tb)
    assert sys.excepthook is original_hook

    # Bug 5: Prune target guard blocks pinned and parent-referenced runs
    prune_check = check_safe_prune_targets(
        ["r1", "r2", "r3"],
        pinned_run_ids={"r1"},
        children_by_parent={"r2": ["r_child"]},
    )
    assert prune_check == {
        "eligible": ["r3"],
        "blocked_pinned": ["r1"],
        "blocked_lineage": ["r2"],
    }

    # Bug 6: Canonical streaming NumPy 1/2 safe SHA-256 (endianness + C/F order invariant)
    arr_le = np.array([[1.0 + 2.0j, 3.0 - 4.0j], [5.0 + 0.0j, -1.5j]], dtype="<c16")
    arr_be = arr_le.astype(">c16")
    arr_f = np.asfortranarray(arr_le)
    h_le = canonical_array_sha256(arr_le)
    assert h_le == canonical_array_sha256(arr_be)
    assert h_le == canonical_array_sha256(arr_f)
    assert h_le != canonical_array_sha256(arr_le.reshape(4))
    assert h_le != canonical_array_sha256(arr_le.astype(np.complex64))

    # 0-D scalar and empty arrays work cleanly
    assert len(canonical_array_sha256(np.array(3.14))) == 64
    assert len(canonical_array_sha256(np.array([], dtype=np.float64))) == 64

    # String parameter matching a file path on disk is NOT hashed as a file!
    decoy = tmp_path / "decoy.txt"
    decoy.write_text("file contents", encoding="utf-8")
    assert canonical_value_sha256(str(decoy)) != sha256_file(decoy)


@pytest.mark.unit
def test_store_run_cards_pinning_figure_trace_and_sweep_diffs(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    logic_v1 = hash_python_source("def f(x):\n    return x * 2.0\n").logic_hash
    logic_v2 = hash_python_source("def f(x):\n    return -x * 2.0\n").logic_hash

    runs = [
        RunCard(
            run_id="run-a1",
            name="sweep_a_ej10",
            status=RunStatus.SUCCESS,
            scientific_intent="Dispersive shift convergence at N_cut=30",
            logic_hash=logic_v1,
            parameters=ParameterSplit(
                physical={"E_J": 10.0, "E_C": 1.0},
                numerical={"N_cut": 30},
            ),
            observables={"chi_MHz": -1.250, "f01_GHz": 0.482},
            health_checks=[
                ToleranceCheck(name="hermiticity", value=1e-14, tolerance=1e-10, status=HealthStatus.PASS)
            ],
            overall_health=HealthStatus.PASS,
            tags=["sweep-a", "fluxonium"],
            hdf5_datasets=["data/sweep_a.h5::/psi"],
        ),
        RunCard(
            run_id="run-a2",
            name="sweep_a_ej15",
            status=RunStatus.SUCCESS,
            logic_hash=logic_v1,
            parameters=ParameterSplit(
                physical={"E_J": 15.0, "E_C": 1.0},
                numerical={"N_cut": 30},
            ),
            observables={"chi_MHz": -0.920, "f01_GHz": 0.310},
            overall_health=HealthStatus.PASS,
            tags=["sweep-a", "fluxonium"],
        ),
        RunCard(
            run_id="run-b2",
            name="sweep_b_ej15_ncut50",
            status=RunStatus.SUCCESS,
            logic_hash=logic_v1,
            parameters=ParameterSplit(
                physical={"E_J": 15.0, "E_C": 1.0},
                numerical={"N_cut": 50},
            ),
            observables={"chi_MHz": -0.922, "f01_GHz": 0.3105},
            overall_health=HealthStatus.PASS,
            tags=["sweep-b", "fluxonium"],
        ),
        RunCard(
            run_id="run-b3",
            name="sweep_b_ej20_buggy",
            status=RunStatus.SUCCESS,
            logic_hash=logic_v2,
            parameters=ParameterSplit(
                physical={"E_J": 20.0, "E_C": 1.0},
                numerical={"N_cut": 50},
            ),
            observables={"chi_MHz": 0.600, "f01_GHz": 0.215},
            overall_health=HealthStatus.WARN,
            tags=["sweep-b"],
        ),
    ]
    for card in runs:
        store.log_run(card)

    # JSONL mirror exists and contains all 4 runs
    jsonl_lines = store.jsonl_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(jsonl_lines) == 4

    # Parameterized queries by tag and validated param_filters
    assert len(store.list_runs(tag="sweep-a")) == 2
    ej15 = store.list_runs(param_filters={"physical.E_J": 15.0})
    assert {r.run_id for r in ej15} == {"run-a2", "run-b2"}
    ncut50 = store.list_runs(param_filters={"N_cut": 50})
    assert {r.run_id for r in ncut50} == {"run-b2", "run-b3"}

    # Pinning updates SQLite AND JSONL mirror (consumed by lemmata-gc)
    pinned = store.set_pinned("run-a2", True)
    assert pinned.pinned is True
    assert store.get_run("run-a2").pinned is True  # type: ignore[union-attr]
    assert [r.run_id for r in store.list_runs(pinned=True)] == ["run-a2"]
    assert '"pinned":true' in store.jsonl_path.read_text(encoding="utf-8")

    # Multi-run figure provenance sidecar + SHA-256 tracing even after file rename/copy
    orig_fig = tmp_path / "figs" / "chi_vs_ej.png"
    orig_fig.parent.mkdir(parents=True)
    orig_fig.write_bytes(b"\x89PNG\r\n\x1a\nFAKE_FLUXONIUM_PLOT_BYTES_12345")

    prov = store.register_figure(
        orig_fig,
        run_ids=["run-a1", "run-a2", "run-b2"],
        used_datasets=["/sweep/chi_MHz", "/sweep/psi"],
        caption="Dispersive shift convergence across E_J",
    )
    assert prov.run_ids == ["run-a1", "run-a2", "run-b2"]
    assert prov.used_datasets == ["/sweep/chi_MHz", "/sweep/psi"]
    assert "figs/chi_vs_ej.png" in (store.get_run("run-a2").figures)  # type: ignore[union-attr]

    # Copy figure into paper/ with a totally different filename — SHA-256 trace still finds all 3 runs!
    copied_fig = tmp_path / "paper" / "fig2_final.png"
    copied_fig.parent.mkdir(parents=True)
    copied_fig.write_bytes(orig_fig.read_bytes())
    traced = store.trace_figure(copied_fig)
    assert len(traced) == 1
    assert traced[0].run_ids == ["run-a1", "run-a2", "run-b2"]
    assert traced[0].caption == "Dispersive shift convergence across E_J"

    # N-way diff_sweep separates constant vs varying params and detects multiple logic hashes
    diff = store.diff_sweep(["run-a1", "run-a2", "run-b2", "run-b3"])
    assert diff.constant_params == {"physical.E_C": 1.0}
    assert diff.varying_params["physical.E_J"] == [10.0, 15.0, 15.0, 20.0]
    assert diff.varying_params["numerical.N_cut"] == [30, 30, 50, 50]
    assert diff.unique_logic_hashes == [logic_v1, logic_v2]

    # Intersection-only comparison between Sweep A and Sweep B matches ONLY (E_J=15, E_C=1)
    inter = store.compare_sweeps_intersection(["run-a1", "run-a2"], ["run-b2", "run-b3"])
    assert inter.only_in_a == ["run-a1"]
    assert inter.only_in_b == ["run-b3"]
    assert len(inter.matched) == 1
    m = inter.matched[0]
    assert m.physical_point == {"E_C": 1.0, "E_J": 15.0}
    assert m.run_a_id == "run-a2"
    assert m.run_b_id == "run-b2"
    assert m.logic_hash_same is True
    assert m.numerical_diff == {"N_cut": {"a": 30, "b": 50}}
    assert math.isclose(m.observable_deltas["chi_MHz"]["abs_diff"], 0.002, rel_tol=1e-9)


@pytest.mark.unit
def test_store_optional_sillon_sqlite_bridge(tmp_path: Path) -> None:
    import sqlite3

    sillon_dir = tmp_path / ".sillon"
    sillon_dir.mkdir()
    db_file = sillon_dir / "database.sql"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """
        CREATE TABLE simulationtable (
            uuid TEXT PRIMARY KEY,
            name TEXT,
            status TEXT,
            logic_version TEXT,
            parameters TEXT,
            results TEXT,
            tag TEXT,
            hostname TEXT,
            started_at TEXT,
            runtime REAL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO simulationtable VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "sillon-uuid-1",
            "legacy-flux-run",
            "SUCCESS",
            "abc123logic",
            '{"E_J": 8.5}',
            '{"gap_GHz": 0.42}',
            '["imported"]',
            "quest",
            "2026-12-01T10:00:00+00:00",
            12.5,
        ),
    )
    conn.commit()
    conn.close()

    store = LemmataRunStore(tmp_path)
    assert store.detect_sillon_project() == sillon_dir
    imported = store.import_from_sillon()
    assert len(imported) == 1
    assert imported[0].run_id == "sillon-uuid-1"
    assert imported[0].parameters.physical == {"E_J": 8.5}
    assert imported[0].observables == {"gap_GHz": 0.42}
    assert store.get_run("sillon-uuid-1") is not None

    # Malicious Zip-slip bundle passed to import_from_sillon must be rejected fail-closed
    evil_zip = tmp_path / "evil_bundle.sillon"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../../outside.txt", "pwned")
    with pytest.raises(ZipSlipError):
        store.import_from_sillon(bundle_zip=evil_zip)


@pytest.mark.unit
def test_local_hdf5_complex128_nan_inf_and_max_bytes(tmp_path: Path) -> None:
    h5_path = tmp_path / "quantum_state.h5"
    psi = np.array(
        [
            [3.0 + 4.0j, 0.0 + 1.0j, -2.0 + 0.0j],
            [1.0 - 1.0j, np.nan + 0.0j, 0.0 + np.inf * 1j],
        ],
        dtype=np.complex128,
    )
    large_wave = np.ones((100, 100), dtype=np.complex128)  # 160,000 bytes

    with h5py.File(h5_path, "w") as fh:
        grp = fh.create_group("eigenstates")
        ds = grp.create_dataset("psi", data=psi)
        ds.attrs["units"] = "dimensionless"
        ds.attrs["basis"] = "charge"
        fh.create_dataset("large_wave", data=large_wave)

    adapter = LocalHdf5Adapter()
    infos = adapter.list_datasets(str(h5_path))
    by_path = {info.path: info for info in infos}
    assert "/eigenstates/psi" in by_path
    assert by_path["/eigenstates/psi"].is_complex is True
    assert by_path["/eigenstates/psi"].dtype == "complex128"
    assert by_path["/eigenstates/psi"].shape == [2, 3]
    assert by_path["/eigenstates/psi"].attrs["units"] == "dimensionless"

    # Magnitude mode on row 0 (clean finite complex values: |3+4j|=5, |1j|=1, |-2|=2)
    res_mag = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection="0, :",
            complex_mode="magnitude",
        )
    )
    assert res_mag.is_complex is True
    assert res_mag.has_nan is False
    assert res_mag.has_inf is False
    assert math.isclose(res_mag.min_value or 0.0, 1.0)
    assert math.isclose(res_mag.max_value or 0.0, 5.0)
    assert math.isclose(res_mag.mean_value or 0.0, 8.0 / 3.0)
    assert res_mag.truncated is False

    # Phase, real, imag, and both modes
    res_phase = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection="0, 1",
            complex_mode="phase",
        )
    )
    assert math.isclose(res_phase.preview[0], math.pi / 2.0, rel_tol=1e-9)

    res_real = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection="0, 0",
            complex_mode="real",
        )
    )
    assert math.isclose(res_real.preview[0], 3.0)

    res_imag = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection="0, 0",
            complex_mode="imag",
        )
    )
    assert math.isclose(res_imag.preview[0], 4.0)

    res_both = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection="0, 0:2",
            complex_mode="both",
        )
    )
    assert res_both.preview[0]["real"] == 3.0
    assert res_both.preview[0]["imag"] == 4.0
    assert math.isclose(res_both.preview[0]["magnitude"], 5.0)

    # Full slice catches NaN in real part AND Inf in imaginary part
    res_all = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/eigenstates/psi",
            selection=":",
            complex_mode="magnitude",
        )
    )
    assert res_all.has_nan is True
    assert res_all.has_inf is True

    # Bounded max_bytes truncates cleanly without reading full 160 KB dataset
    res_bounded = adapter.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_path),
            dataset_path="/large_wave",
            selection=":",
            complex_mode="magnitude",
            max_bytes=1600,  # 100 complex128 elements max
        )
    )
    assert res_bounded.truncated is True
    assert math.prod(res_bounded.shape) * 16 <= 1600


@pytest.mark.unit
def test_h5grove_client_adapter_mocked_http() -> None:
    seen_data_selections: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = dict(request.url.params)
        if path.endswith("/meta/"):
            h5_path = params.get("path", "/")
            if h5_path == "/":
                return httpx.Response(
                    200,
                    json={
                        "type": "group",
                        "children": [
                            {"name": "rho", "type": "dataset", "shape": [2, 2], "dtype": "<c16"},
                            {"name": "huge", "type": "dataset", "shape": [1000, 1000], "dtype": "<c16"},
                        ],
                    },
                )
            if h5_path == "/rho":
                return httpx.Response(
                    200,
                    json={
                        "type": "dataset",
                        "shape": [2, 2],
                        "dtype": "<c16",
                        "attributes": {"trace": 1.0},
                    },
                )
            if h5_path == "/huge":
                return httpx.Response(
                    200,
                    json={"type": "dataset", "shape": [1000, 1000], "dtype": "<c16"},
                )
        if path.endswith("/attr/"):
            return httpx.Response(200, json={"trace": 1.0, "basis": "dressed"})
        if path.endswith("/data/"):
            seen_data_selections.append(params.get("selection", ""))
            if params.get("path") == "/rho":
                # h5grove JSON complex encoding: [real, imag] pairs
                return httpx.Response(
                    200,
                    json=[[[0.6, 0.0], [0.0, 0.3]], [[0.0, -0.3], [0.4, 0.0]]],
                )
            if params.get("path") == "/huge":
                return httpx.Response(200, json=[[[1.0, 0.0]]])
        return httpx.Response(404, json={"error": "not found"})

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    adapter = H5GroveClientAdapter("http://h5grove.local:8888", client=client)

    datasets = adapter.list_datasets("sim.h5")
    assert [d.path for d in datasets] == ["/huge", "/rho"]
    assert all(d.is_complex for d in datasets)
    assert adapter.get_attributes("sim.h5", "/rho")["basis"] == "dressed"

    res = adapter.read_slice(
        Hdf5SliceRequest(
            file_path="sim.h5",
            dataset_path="/rho",
            selection=":",
            complex_mode="both",
        )
    )
    assert res.is_complex is True
    assert res.shape == [2, 2]
    assert res.truncated is False
    assert math.isclose(res.max_value or 0.0, 0.6)
    assert res.preview[1]["imag"] == 0.3

    # max_bytes forces bounded selection before /data request is even sent!
    res_huge = adapter.read_slice(
        Hdf5SliceRequest(
            file_path="sim.h5",
            dataset_path="/huge",
            selection=":",
            max_bytes=1600,
        )
    )
    assert res_huge.truncated is True
    assert seen_data_selections[-1] != ":"

    # Also verify binary octet-stream complex64 response from h5grove
    bin_arr = np.array([3.0 + 4.0j, 0.0 - 2.0j], dtype=np.complex64)

    def _bin_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/meta/"):
            return httpx.Response(
                200,
                json={"type": "dataset", "shape": [2], "dtype": "<c8"},
            )
        return httpx.Response(
            200,
            content=bin_arr.tobytes(),
            headers={"content-type": "application/octet-stream"},
        )

    bin_adapter = H5GroveClientAdapter(
        "http://h5grove.local:8888",
        client=httpx.Client(transport=httpx.MockTransport(_bin_handler)),
    )
    bin_res = bin_adapter.read_slice(
        Hdf5SliceRequest(file_path="bin.h5", dataset_path="/vec", complex_mode="magnitude")
    )
    assert bin_res.is_complex is True
    assert bin_res.dtype == "complex64"
    assert math.isclose(bin_res.max_value or 0.0, 5.0, rel_tol=1e-6)


@pytest.mark.unit
def test_lemmata_runs_mcp_server_tools(tmp_path: Path) -> None:
    server = build_mcp_server(project_root=tmp_path)
    tools = asyncio.run(server.list_tools())
    tool_names = {t.name for t in tools}
    expected = {
        "list_runs",
        "get_run",
        "log_run",
        "diff_sweep",
        "pin_run",
        "register_figure",
        "trace_figure",
        "inspect_hdf5_datasets",
        "read_hdf5_slice",
        "validate_sillon_bundle",
    }
    assert expected.issubset(tool_names)

    # Exercise all 10 MCP tools end-to-end offline
    solver_py = tmp_path / "solver.py"
    solver_py.write_text("def energy(ej):\n    return -ej * 1.5\n", encoding="utf-8")
    fig_path = tmp_path / "plot.png"
    fig_path.write_bytes(b"\x89PNG\r\n\x1a\nTEST")
    h5_path = tmp_path / "mcp_data.h5"
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("amp", data=np.array([1.0 + 2.0j, 3.0 + 4.0j], dtype=np.complex128))
    bundle_zip = tmp_path / "clean.sillon"
    with zipfile.ZipFile(bundle_zip, "w") as zf:
        zf.writestr("runs/r1/info.json", "{}")

    async def _run_calls() -> dict[str, Any]:
        await server.call_tool(
            "log_run",
            {
                "run_id": "mcp-1",
                "name": "flux-1",
                "physical_params": {"E_J": 10.0},
                "numerical_params": {"N_cut": 30},
                "source_files": [str(solver_py)],
                "tags": ["mcp"],
            },
        )
        await server.call_tool(
            "log_run",
            {
                "run_id": "mcp-2",
                "name": "flux-2",
                "physical_params": {"E_J": 12.0},
                "numerical_params": {"N_cut": 30},
                "source_files": [str(solver_py)],
                "tags": ["mcp"],
            },
        )
        await server.call_tool("list_runs", {"tag": "mcp"})
        await server.call_tool("diff_sweep", {"run_ids": ["mcp-1", "mcp-2"]})
        await server.call_tool("pin_run", {"run_id": "mcp-1", "pinned": True})
        await server.call_tool(
            "register_figure",
            {"fig_path": str(fig_path), "run_ids": ["mcp-1", "mcp-2"], "caption": "Sweep"},
        )
        await server.call_tool("trace_figure", {"fig_path": str(fig_path)})
        await server.call_tool("inspect_hdf5_datasets", {"file_path": str(h5_path)})
        await server.call_tool(
            "read_hdf5_slice",
            {"file_path": str(h5_path), "dataset_path": "/amp", "complex_mode": "both"},
        )
        await server.call_tool(
            "validate_sillon_bundle",
            {"zip_path": str(bundle_zip), "target_root": str(tmp_path / "unzipped")},
        )
        return await server.call_tool("get_run", {"run_id": "mcp-1"})

    result = asyncio.run(_run_calls())
    assert result is not None
    # Verify underlying store persisted the AST hash and pin flag
    store = LemmataRunStore(tmp_path)
    saved = store.get_run("mcp-1")
    assert saved is not None
    assert saved.pinned is True
    assert saved.logic_hash is not None
