"""Behavioral tests for Lemmata Phase 2 backend: 3-tier physics data inspection, comparisons, views, and inspectors."""

from __future__ import annotations

import asyncio
import json
import urllib.request
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest
from lemmata_cli.view_server import create_view_server, dispatch_canvas_rpc
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    HealthStatus,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
    ToleranceCheck,
)
from lemmata_runs import LemmataRunStore
from PIL import Image


def _make_png(path: Path, size: tuple[int, int] = (64, 48)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color=(40, 120, 200))
    img.save(path, format="PNG")
    return path


def _make_sample_h5(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as fh:
        fh.create_dataset("spectrum", data=np.linspace(0.4, 1.2, 16, dtype=np.float64))
        psi = np.exp(1j * np.linspace(0.0, np.pi, 12)).reshape(3, 4)
        fh.create_dataset("wavefunction", data=psi)
    return path


def _make_sample_npz(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        flux=np.array([0.0, 0.25, 0.5], dtype=np.float64),
        energies=np.array([[0.1, 0.5], [0.2, 0.6], [0.3, 0.7]], dtype=np.float64),
    )
    return path


def _populate_3d_sweep(workspace: Path) -> str:
    store = LemmataRunStore(workspace)
    _make_sample_h5(workspace / "runs" / "sweep.h5")
    _make_sample_npz(workspace / "runs" / "results.npz")
    (workspace / "solvers").mkdir(parents=True, exist_ok=True)
    (workspace / "solvers" / "flux.py").write_text("x = 1\n", encoding="utf-8")

    idx = 0
    for method in ("diag", "perturb"):
        for n_cut in (30, 50):
            for phi in (0.0, 0.25, 0.5):
                idx += 1
                f01 = 0.45 + 0.1 * phi + (0.002 if n_cut == 30 else 0.0) + (0.01 if method == "perturb" else 0.0)
                store.log_run(
                    RunCard(
                        run_id=f"run-3d-{idx:02d}",
                        name=f"flux_sweep_{idx:02d}",
                        status=RunStatus.SUCCESS,
                        scientific_intent="3D fluxonium convergence & method sweep",
                        claim_ids=["C-01"],
                        logic_hash="logic3d_abcdef1234",
                        parameters=ParameterSplit(
                            physical={"E_L": 0.5, "phi_ext": phi, "method": method},
                            numerical={"N_cut": n_cut, "tol": 1e-8},
                        ),
                        observables={"f01_GHz": round(f01, 6), "chi_01_MHz": round(-1.2 - phi, 4)},
                        source_files=["solvers/flux.py"],
                        health_checks=[
                            ToleranceCheck(
                                name="truncation_err",
                                value=1e-5 if n_cut == 50 else 2e-3,
                                tolerance=1e-4,
                                status=HealthStatus.PASS if n_cut == 50 else HealthStatus.WARN,
                                detail="Tail weight check",
                            )
                        ],
                        overall_health=HealthStatus.PASS if n_cut == 50 else HealthStatus.WARN,
                        coverage=RegimeCoverage(total_points=12, converged_points=12),
                        hdf5_datasets=["runs/sweep.h5#/spectrum"],
                        data_files=["runs/results.npz", "runs/sweep.h5"],
                        tags=["study:fluxonium_3d", "fluxonium"],
                        host="quest-login",
                        runtime_seconds=1.25,
                    )
                )
    svc = WorkbenchService(workspace)
    studies = svc.list_studies(filter_mode="active")["studies"]
    assert len(studies) == 1
    return str(studies[0]["study_id"])


@pytest.mark.unit
def test_study_detail_all_axes_enriched_runs_and_unified_data_files(tmp_path: Path) -> None:
    study_id = _populate_3d_sweep(tmp_path)
    svc = WorkbenchService(tmp_path)

    listed = svc.list_studies(filter_mode="active")
    summary = listed["studies"][0]
    summary_data_paths = {d["path"]: d["format"] for d in summary["data_files"]}
    assert summary_data_paths == {"runs/sweep.h5": "hdf5", "runs/results.npz": "npz"}

    detail = svc.get_study_detail(study_id)
    assert detail is not None

    axes_by_key = {ax["key"]: ax for ax in detail["all_axes"]}
    assert set(axes_by_key) == {"phi_ext", "method", "num.N_cut"}

    assert axes_by_key["phi_ext"]["source"] == "physical"
    assert axes_by_key["phi_ext"]["is_numeric"] is True
    assert axes_by_key["phi_ext"]["values"] == [0.0, 0.25, 0.5]

    assert axes_by_key["method"]["source"] == "physical"
    assert axes_by_key["method"]["is_numeric"] is False
    assert set(axes_by_key["method"]["values"]) == {"diag", "perturb"}

    assert axes_by_key["num.N_cut"]["source"] == "numerical"
    assert axes_by_key["num.N_cut"]["clean_key"] == "N_cut"
    assert axes_by_key["num.N_cut"]["is_numeric"] is True
    assert axes_by_key["num.N_cut"]["values"] == [30, 50]

    assert len(detail["heatmaps"]) >= 1

    df_by_path = {d["path"]: d for d in detail["data_files"]}
    assert set(df_by_path) == {"runs/sweep.h5", "runs/results.npz"}
    assert df_by_path["runs/sweep.h5"]["format"] == "hdf5"
    assert df_by_path["runs/sweep.h5"]["datasets"] == ["/spectrum"]
    assert df_by_path["runs/results.npz"]["format"] == "npz"

    assert len(detail["runs"]) == 12
    row = detail["runs"][0]
    assert row["all_params"]["E_L"] == 0.5
    assert row["all_numerical"]["tol"] == 1e-8
    assert "f01_GHz" in row["all_observables"]
    assert len(row["health_checks"]) == 1
    assert row["health_checks"][0]["name"] == "truncation_err"
    assert row["coverage"]["total_points"] == 12
    assert row["claim_ids"] == ["C-01"]
    assert row["source_files"] == ["solvers/flux.py"]
    assert set(row["data_files"]) == {"runs/results.npz", "runs/sweep.h5"}
    assert "fluxonium" in row["tags"]
    assert row["scientific_intent"] == "3D fluxonium convergence & method sweep"
    assert row["host"] == "quest-login"
    assert row["started_at"] is not None
    assert row["runtime_seconds"] == 1.25
    assert row["logic_hash"] == "logic3d_abcdef1234"


@pytest.mark.unit
def test_studies_compare_slice_and_studies_modes_sqlite_and_jsonl(tmp_path: Path) -> None:
    study_id = _populate_3d_sweep(tmp_path)

    cmp_num = dispatch_canvas_rpc(
        tmp_path,
        "studies.compare",
        {
            "mode": "slice",
            "study_id": study_id,
            "axis": "num.N_cut",
            "value_a": 30,
            "value_b": 50,
        },
    )
    assert cmp_num["mode"] == "slice"
    assert len(cmp_num["matched"]) == 6
    assert set(cmp_num["match_keys"]) == {"E_L", "method", "phi_ext"}
    for pt in cmp_num["matched"]:
        assert pt["numerical_diff"]["N_cut"] == {"a": 30, "b": 50}
        delta_info = pt["observable_deltas"]["f01_GHz"]
        assert pytest.approx(delta_info["delta"], abs=1e-9) == -0.002
        assert pytest.approx(delta_info["abs_diff"], abs=1e-9) == 0.002
        assert delta_info["rel_diff"] is not None and delta_info["rel_diff"] > 0
    assert cmp_num["observable_labels"]["f01_GHz"] != "f01_GHz"
    assert cmp_num["match_key_labels"]["phi_ext"] != "phi_ext"
    assert "N_cut" not in cmp_num["axis_label"]

    cmp_cat = dispatch_canvas_rpc(
        tmp_path,
        "studies.compare",
        {
            "mode": "slice",
            "study_id": study_id,
            "axis": "method",
            "value_a": "diag",
            "value_b": "perturb",
        },
    )
    assert "method" not in cmp_cat["match_keys"]
    assert cmp_cat["matched"] == []
    assert len(cmp_cat["ambiguous"]) == 3
    assert sum(len(p["run_a_ids"]) + len(p["run_b_ids"]) for p in cmp_cat["ambiguous"]) == 12
    cmp_cat = dispatch_canvas_rpc(tmp_path, "studies.compare", {
        "mode": "slice", "study_id": study_id, "axis": "method",
        "value_a": "diag", "value_b": "perturb", "match_keys": ["phi_ext", "num.N_cut"],
    })
    assert len(cmp_cat["matched"]) == 6
    for pt in cmp_cat["matched"]:
        assert pytest.approx(pt["observable_deltas"]["f01_GHz"]["delta"], abs=1e-4) == 0.01

    ws_two = tmp_path / "two_studies"
    ws_two.mkdir()
    store2 = LemmataRunStore(ws_two)
    for phi in (0.0, 0.25, 0.5):
        store2.log_run(
            RunCard(
                run_id=f"a-{phi}",
                name=f"method_a_{phi}",
                logic_hash="hash_method_a",
                parameters=ParameterSplit(physical={"phi_ext": phi}, numerical={"N_cut": 40}),
                observables={"f01_GHz": 0.4 + 0.1 * phi},
                tags=["study:Method A"],
            )
        )
    for phi in (0.25, 0.5, 0.75):
        store2.log_run(
            RunCard(
                run_id=f"b-{phi}",
                name=f"method_b_{phi}",
                logic_hash="hash_method_b",
                parameters=ParameterSplit(physical={"phi_ext": phi}, numerical={"N_cut": 80}),
                observables={"f01_GHz": 0.405 + 0.1 * phi},
                tags=["study:Method B"],
            )
        )
    listed2 = WorkbenchService(ws_two).list_studies(filter_mode="active")["studies"]
    by_title = {s["title"]: s["study_id"] for s in listed2}
    cmp_studies = dispatch_canvas_rpc(
        ws_two,
        "studies.compare",
        {
            "mode": "studies",
            "study_a_id": by_title["Method A"],
            "study_b_id": by_title["Method B"],
        },
    )
    assert cmp_studies["mode"] == "studies"
    assert len(cmp_studies["matched"]) == 2
    assert len(cmp_studies["only_in_a"]) == 1
    assert len(cmp_studies["only_in_b"]) == 1
    assert cmp_studies["matched"][0]["logic_hash_same"] is False
    assert pytest.approx(cmp_studies["matched"][0]["observable_deltas"]["f01_GHz"]["delta"], abs=1e-9) == 0.005

    ws_jsonl = tmp_path / "jsonl_only"
    (ws_jsonl / "runs").mkdir(parents=True)
    jsonl_src = (ws_two / "runs" / "runs.jsonl").read_text(encoding="utf-8")
    (ws_jsonl / "runs" / "runs.jsonl").write_text(jsonl_src, encoding="utf-8")
    assert not (ws_jsonl / ".research" / "runs.sqlite").exists()

    cmp_jsonl = dispatch_canvas_rpc(
        ws_jsonl,
        "studies.compare",
        {
            "mode": "studies",
            "study_a_id": by_title["Method A"],
            "study_b_id": by_title["Method B"],
        },
    )
    assert len(cmp_jsonl["matched"]) == 2
    assert cmp_jsonl["only_in_a"] == cmp_studies["only_in_a"]
    assert cmp_jsonl["only_in_b"] == cmp_studies["only_in_b"]
    assert pytest.approx(cmp_jsonl["matched"][0]["observable_deltas"]["f01_GHz"]["delta"], abs=1e-9) == 0.005


@pytest.mark.unit
def test_data_inspect_and_slice_rpc_and_workspace_confinement(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    _make_sample_h5(ws / "runs" / "sweep.h5")
    _make_sample_npz(ws / "runs" / "results.npz")
    np.save(ws / "runs" / "vec.npy", np.arange(10, dtype=np.float64))
    (ws / "runs" / "table.tsv").write_text("phi\tf01\n0.0\t0.45\n0.5\t0.50\n", encoding="utf-8")
    (ws / "runs" / "meta.json").write_text(json.dumps({"vals": [1.0, 2.0, 3.0]}), encoding="utf-8")

    outside = tmp_path / "secret.h5"
    _make_sample_h5(outside)
    (ws / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (ws / "private.pem").write_text("KEY", encoding="utf-8")
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("[core]\n", encoding="utf-8")

    insp_h5 = dispatch_canvas_rpc(ws, "data.inspect_file", {"path": "runs/sweep.h5"})
    assert insp_h5["format"] == "hdf5"
    assert insp_h5["file_path"] == "runs/sweep.h5"
    entry_paths = [e["path"] for e in insp_h5["entries"]]
    assert entry_paths == ["/spectrum", "/wavefunction"]

    sl_complex = dispatch_canvas_rpc(
        ws,
        "data.slice",
        {
            "path": "runs/sweep.h5",
            "dataset": "/wavefunction",
            "selection": ":",
            "complex_mode": "phase",
        },
    )
    assert sl_complex["is_complex"] is True
    assert sl_complex["complex_mode"] == "phase"
    assert sl_complex["view_kind"] == "2d"
    assert len(sl_complex["grid_2d"]) == 3

    insp_npz = dispatch_canvas_rpc(ws, "data.inspect_file", {"path": "runs/results.npz"})
    assert insp_npz["format"] == "npz"
    assert {e["path"] for e in insp_npz["entries"]} == {"/energies", "/flux"}
    sl_npz = dispatch_canvas_rpc(ws, "data.slice", {"path": "runs/results.npz", "dataset": "/flux"})
    assert sl_npz["view_kind"] == "1d"
    assert sl_npz["values_1d"] == [0.0, 0.25, 0.5]

    sl_npy = dispatch_canvas_rpc(ws, "data.slice", {"path": "runs/vec.npy", "selection": "0:4"})
    assert sl_npy["values_1d"] == [0.0, 1.0, 2.0, 3.0]

    sl_tsv = dispatch_canvas_rpc(ws, "data.slice", {"path": "runs/table.tsv"})
    assert sl_tsv["view_kind"] == "table"
    assert sl_tsv["table_columns"] == ["phi", "f01"]
    assert len(sl_tsv["table_rows"]) == 2

    sl_json = dispatch_canvas_rpc(ws, "data.slice", {"path": "runs/meta.json", "dataset": "/vals"})
    assert sl_json["values_1d"] == [1.0, 2.0, 3.0]

    for bad_path in ("../secret.h5", str(outside), ".env", "private.pem", ".git/config"):
        with pytest.raises(ValueError, match="Forbidden"):
            dispatch_canvas_rpc(ws, "data.inspect_file", {"path": bad_path})
        with pytest.raises(ValueError, match="Forbidden"):
            dispatch_canvas_rpc(ws, "data.slice", {"path": bad_path})

    srv = create_view_server(ws, host="127.0.0.1", port=0)
    port = srv.server_address[1]
    import threading

    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        for rel, expected_prefix in (
            ("runs/results.npz", "application/octet-stream"),
            ("runs/vec.npy", "application/octet-stream"),
            ("runs/table.tsv", "text/tab-separated-values"),
        ):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/file?path={rel}", timeout=5) as resp:
                assert resp.status == 200
                assert resp.headers["Content-Type"].startswith(expected_prefix)
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.unit
def test_tier2_custom_views_discovery_save_delete_and_malformed_warnings(tmp_path: Path) -> None:
    study_id = _populate_3d_sweep(tmp_path)

    views_dir = tmp_path / ".lemmata" / "views"
    views_dir.mkdir(parents=True)
    (views_dir / "bad_syntax.yaml").write_text("title: [unclosed\n", encoding="utf-8")
    (views_dir / "bad_schema.yaml").write_text("title: Missing Kind\n", encoding="utf-8")
    (views_dir / "other_study.yaml").write_text(
        "id: only-other\ntitle: Other Study Curve\nkind: curve\nstudy_match: unrelated-*\n",
        encoding="utf-8",
    )

    studies_views = tmp_path / "studies" / "views"
    studies_views.mkdir(parents=True)
    (studies_views / "bundle.json").write_text(
        json.dumps(
            {
                "views": [
                    {
                        "title": "Matched By Tag",
                        "kind": "curve",
                        "study_match": "fluxonium",
                        "x": "phi_ext",
                        "y": ["f01_GHz"],
                    },
                    {
                        "id": "matched-by-glob",
                        "title": "Matched By Title Glob",
                        "kind": "heatmap",
                        "study_match": "*3d*",
                        "x": "phi_ext",
                        "y": ["num.N_cut"],
                        "z": "f01_GHz",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    saved = dispatch_canvas_rpc(
        tmp_path,
        "studies.save_view",
        {
            "view": {
                "title": "Sweet Spot Dispersion!",
                "kind": "curve",
                "x": "phi_ext",
                "y": ["f01_GHz"],
                "reference_lines": [{"axis": "y", "value": 0.5, "label": "Target"}],
            }
        },
    )
    assert saved["saved"] is True
    assert saved["path"] == ".lemmata/views/sweet-spot-dispersion.yaml"
    assert (tmp_path / ".lemmata" / "views" / "sweet-spot-dispersion.yaml").is_file()

    with pytest.raises(ValueError, match="Invalid view id"):
        dispatch_canvas_rpc(
            tmp_path,
            "studies.save_view",
            {"id": "../evil", "title": "Evil", "kind": "curve"},
        )
    with pytest.raises(ValueError, match="Invalid view id"):
        dispatch_canvas_rpc(tmp_path, "studies.delete_view", {"view_id": "../evil"})

    detail = dispatch_canvas_rpc(tmp_path, "studies.detail", {"study_id": study_id})
    view_ids = {v["id"] for v in detail["custom_views"]}
    assert "sweet-spot-dispersion" in view_ids
    assert "bundle-1" in view_ids
    assert "matched-by-glob" in view_ids
    assert "only-other" not in view_ids

    warn_paths = {w["path"] for w in detail["custom_view_warnings"]}
    assert ".lemmata/views/bad_syntax.yaml" in warn_paths
    assert ".lemmata/views/bad_schema.yaml" in warn_paths

    del_res = dispatch_canvas_rpc(
        tmp_path, "studies.delete_view", {"view_id": "sweet-spot-dispersion"}
    )
    assert del_res == {"deleted": True, "view_id": "sweet-spot-dispersion"}
    assert not (tmp_path / ".lemmata" / "views" / "sweet-spot-dispersion.yaml").exists()

    del_again = dispatch_canvas_rpc(
        tmp_path, "studies.delete_view", {"view_id": "sweet-spot-dispersion"}
    )
    assert del_again["deleted"] is False


@pytest.mark.unit
def test_tier3_inspectors_ast_only_discovery_marimo_execution_errors_and_confinement(
    tmp_path: Path,
) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    study_id = _populate_3d_sweep(ws)
    _make_png(ws / "runs" / "insp_plot.png")
    outside_png = _make_png(tmp_path / "outside.png")

    insp_dir = ws / "inspectors"
    insp_dir.mkdir()

    sentinel = ws / "DISCOVERY_RAN.txt"
    (insp_dir / "rich_inspector.py").write_text(
        f'''"""Compute custom fluxonium diagnostics."""
from pathlib import Path

Path({str(sentinel)!r}).write_text("EXECUTED", encoding="utf-8")

LEMMATA_INSPECTOR = {{
    "id": "rich-diag",
    "name": "Rich Diagnostics",
    "study_match": "*3d*",
    "params": [
        {{"name": "scale", "label": "Scale", "kind": "number", "default": 2.0}},
    ],
}}


def inspect(ctx):
    print("noisy stdout should not break JSON")
    scale = float(ctx["params"].get("scale", 1.0))
    runs = ctx["runs"]
    return {{
        "title": f"Diagnostics ({{len(runs)}} runs)",
        "cards": [
            {{"kind": "markdown", "title": "Summary", "markdown": "All checks **complete**."}},
            {{"kind": "metrics", "title": "Key Stats", "metrics": {{"run_count": len(runs), "scale": scale}}}},
            {{
                "kind": "curve",
                "title": "Scaled Dispersion",
                "x_label": "$\\\\Phi_{{\\\\text{{ext}}}}$",
                "y_label": "$f_{{01}}$",
                "series": [{{"label": "scaled", "x": [0.0, 0.5], "y": [0.45 * scale, 0.5 * scale]}}],
            }},
            {{
                "kind": "heatmap",
                "title": "Mini Grid",
                "x_values": [0.0, 1.0],
                "y_values": [0.0, 1.0],
                "grid": [[1.0, 2.0], [3.0, 4.0]],
            }},
            {{"kind": "figure", "title": "Confined Plot", "figure_path": "runs/insp_plot.png"}},
            {{"kind": "figure", "title": "Escaping Plot", "figure_path": {str(outside_png)!r}}},
        ],
    }}
''',
        encoding="utf-8",
    )

    (insp_dir / "helper_utils.py").write_text("def helper():\n    return 42\n", encoding="utf-8")

    (insp_dir / "explore_nb.py").write_text(
        '"""Interactive Marimo fluxonium explorer."""\nimport marimo as mo\napp = mo.App()\n',
        encoding="utf-8",
    )

    (insp_dir / "broken.py").write_text(
        'def inspect(ctx):\n    raise RuntimeError("boom-diagnostics")\n',
        encoding="utf-8",
    )
    (insp_dir / "slow.py").write_text(
        'import time\ndef inspect(ctx):\n    time.sleep(5.0)\n    return {"cards": []}\n',
        encoding="utf-8",
    )

    detail = dispatch_canvas_rpc(ws, "studies.detail", {"study_id": study_id})
    assert not sentinel.exists(), "AST-only discovery must NEVER execute inspector code!"

    insp_by_id = {i["id"]: i for i in detail["inspectors"]}
    assert set(insp_by_id) == {"rich-diag", "explore_nb", "broken", "slow"}
    assert "helper_utils" not in insp_by_id
    assert insp_by_id["rich-diag"]["kind"] == "python"
    assert insp_by_id["rich-diag"]["description"] == "Compute custom fluxonium diagnostics."
    assert insp_by_id["rich-diag"]["params"][0]["name"] == "scale"
    assert insp_by_id["explore_nb"]["kind"] == "marimo"

    run_res = dispatch_canvas_rpc(
        ws,
        "studies.run_inspector",
        {"study_id": study_id, "inspector_id": "rich-diag", "params": {"scale": 3.0}},
    )
    assert sentinel.exists(), "Explicit run should execute the inspector"
    assert run_res["ok"] is True
    assert run_res["inspector_id"] == "rich-diag"
    assert run_res["duration_ms"] >= 0
    cards_by_title = {c["title"]: c for c in run_res["cards"]}
    assert cards_by_title["Key Stats"]["metrics"] == {"run_count": 12, "scale": 3.0}
    assert cards_by_title["Scaled Dispersion"]["series"][0]["y"] == [pytest.approx(1.35), pytest.approx(1.5)]
    assert cards_by_title["Mini Grid"]["grid"] == [[1.0, 2.0], [3.0, 4.0]]

    fig_card = cards_by_title["Confined Plot"]
    assert fig_card["figure_path"] == "runs/insp_plot.png"
    assert fig_card["figure_url"] == "/api/file?path=runs/insp_plot.png"
    assert fig_card["figure_data_uri"] and fig_card["figure_data_uri"].startswith("data:image/")

    esc_card = cards_by_title["Escaping Plot"]
    assert esc_card["figure_path"] is None
    assert esc_card["figure_url"] is None
    assert esc_card["figure_data_uri"] is None

    marimo_res = dispatch_canvas_rpc(
        ws,
        "studies.run_inspector",
        {"study_id": study_id, "inspector_id": "explore_nb"},
    )
    assert marimo_res["ok"] is True
    assert len(marimo_res["cards"]) == 1
    assert marimo_res["cards"][0]["kind"] == "markdown"
    assert "uv run marimo edit inspectors/explore_nb.py" in marimo_res["cards"][0]["markdown"]

    broken_res = dispatch_canvas_rpc(
        ws,
        "studies.run_inspector",
        {"study_id": study_id, "inspector_id": "broken"},
    )
    assert broken_res["ok"] is False
    assert "exited with code" in (broken_res["error"] or "")
    assert "boom-diagnostics" in broken_res["stderr_excerpt"]

    slow_res = dispatch_canvas_rpc(
        ws,
        "studies.run_inspector",
        {"study_id": study_id, "inspector_id": "slow", "timeout_s": 0.3},
    )
    assert slow_res["ok"] is False
    assert "timed out" in (slow_res["error"] or "").lower()

    with pytest.raises(ValueError, match="path traversal"):
        dispatch_canvas_rpc(
            ws,
            "studies.run_inspector",
            {"study_id": study_id, "inspector_id": "../outside.py"},
        )

    outside_insp = tmp_path / "escape_insp.py"
    outside_insp.write_text('def inspect(ctx):\n    return {"cards": []}\n', encoding="utf-8")
    store = LemmataRunStore(ws)
    store.log_run(
        RunCard(
            run_id="run-escape-ref",
            name="escape_ref",
            tags=["study:fluxonium_3d"],
            inspectors=["../escape_insp.py"],
        )
    )
    detail2 = dispatch_canvas_rpc(ws, "studies.detail", {"study_id": study_id})
    assert "escape_insp" not in {i["id"] for i in detail2["inspectors"]}


@pytest.mark.unit
def test_mcp_compute_log_study_run_and_inspect_studies_extensions(tmp_path: Path) -> None:
    _make_sample_npz(tmp_path / "runs" / "arrays.npz")
    (tmp_path / "studies" / "views").mkdir(parents=True)
    (tmp_path / "studies" / "views" / "custom.yaml").write_text(
        "id: run-linked-view\ntitle: Run Linked View\nkind: table\n",
        encoding="utf-8",
    )
    (tmp_path / "inspectors").mkdir(parents=True)
    (tmp_path / "inspectors" / "check_spec.py").write_text(
        'def inspect(ctx):\n    return {"cards": [{"kind": "markdown", "markdown": "ok"}]}\n',
        encoding="utf-8",
    )

    mcp_srv = build_workbench_mcp_server(tmp_path)

    def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = asyncio.run(mcp_srv.call_tool(name, arguments))
        payload = getattr(result, "structured_content", None)
        assert isinstance(payload, dict)
        return payload

    logged = _call_tool(
        "log_study_run",
        {
            "name": "flux_mcp_1",
            "scientific_intent": "Verify MCP data_files, custom_views, inspectors wiring",
            "physical_params": {"phi_ext": 0.5},
            "observables": {"f01_GHz": 0.487},
            "data_files": ["runs/arrays.npz"],
            "custom_views": ["studies/views/custom.yaml"],
            "inspectors": ["inspectors/check_spec.py"],
            "tags": ["study:mcp_phase2"],
            "workspace": str(tmp_path),
        },
    )
    assert logged["data_files"] == ["runs/arrays.npz"]
    assert logged["custom_views"] == ["studies/views/custom.yaml"]
    assert logged["inspectors"] == ["inspectors/check_spec.py"]

    saved = _call_tool(
        "inspect_studies",
        {
            "workspace": str(tmp_path),
            "save_view": {
                "id": "mcp-dispersion",
                "title": "MCP Dispersion",
                "kind": "curve",
                "x": "phi_ext",
                "y": ["f01_GHz"],
            },
        },
    )
    assert saved["saved"] is True
    assert saved["path"] == ".lemmata/views/mcp-dispersion.yaml"

    insp = _call_tool(
        "inspect_studies",
        {"workspace": str(tmp_path), "data_path": "runs/arrays.npz"},
    )
    assert insp["format"] == "npz"
    assert {e["path"] for e in insp["entries"]} == {"/energies", "/flux"}

    sliced = _call_tool(
        "inspect_studies",
        {
            "workspace": str(tmp_path),
            "data_path": "runs/arrays.npz",
            "dataset": "/flux",
            "selection": "0:2",
        },
    )
    assert sliced["view_kind"] == "1d"
    assert sliced["values_1d"] == [0.0, 0.25]

    listed = _call_tool("inspect_studies", {"workspace": str(tmp_path)})
    assert listed["counts"]["active"] == 1
    sid = listed["studies"][0]["study_id"]
    detail = _call_tool("inspect_studies", {"workspace": str(tmp_path), "study_id": sid})
    assert {"mcp-dispersion", "run-linked-view"} <= {v["id"] for v in detail["custom_views"]}
    assert "check_spec" in {i["id"] for i in detail["inspectors"]}
