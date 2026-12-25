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

    # Backend no longer precomputes dead `heatmaps` / `stepper_axes`; frontend builds from `runs` + `all_axes`
    assert "heatmaps" not in detail
    assert "stepper_axes" not in detail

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
    (tmp_path / ".lemmata" / "views").mkdir(parents=True)
    (tmp_path / ".lemmata" / "views" / "run-linked-view.yaml").write_text(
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
            "study": "mcp_phase2",
            "scientific_intent": "Verify MCP data_files and inspect_studies slicing",
            "physical_params": {"phi_ext": 0.5},
            "observables": {"f01_GHz": 0.487},
            "data_files": ["runs/arrays.npz"],
            "workspace": str(tmp_path),
        },
    )
    assert logged["data_files"] == ["runs/arrays.npz"]

    # Human-pinned views are saved via WorkbenchService / UI RPC (not MCP inspect_studies.save_view)
    svc = WorkbenchService(tmp_path)
    saved = svc.save_custom_view(
        {
            "id": "mcp-dispersion",
            "title": "MCP Dispersion",
            "kind": "curve",
            "x": "phi_ext",
            "y": ["f01_GHz"],
        }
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


@pytest.mark.unit
def test_hdf5_backed_declarative_views_resolution_and_confinement(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    h5_path = ws / "runs" / "sweep.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    ng = np.linspace(0.0, 0.5, 11, dtype=np.float64)
    n_phot = np.linspace(0.0, 50.0, 51, dtype=np.float64)
    nt_map = np.zeros((2, 11, 51), dtype=np.float64)
    nt_map[0] = np.outer(ng, n_phot) * 0.1
    nt_map[1] = np.outer(ng, n_phot) * 0.2 + 5.0
    curve_a = np.linspace(1.0, 4.0, 51, dtype=np.float64)
    curve_b = np.linspace(1.5, 6.0, 51, dtype=np.float64)
    with h5py.File(h5_path, "w") as fh:
        fh.attrs["n_crit"] = 40.0
        fh.create_dataset("ng_q_grid", data=ng)
        fh.create_dataset("n_phot_grid", data=n_phot)
        fh.create_dataset("nt_q_map", data=nt_map)
        fh.create_dataset("cosine_nt", data=curve_a)
        fh.create_dataset("duffing_nt", data=curve_b)

    store = LemmataRunStore(ws)
    store.log_run(
        RunCard(
            run_id="run-h5-1",
            name="Single-run HDF5 sweep",
            data_files=["runs/sweep.h5"],
            tags=["study:HDF5 Sweep"],
        )
    )
    svc = WorkbenchService(ws)
    sid = svc.list_studies()["studies"][0]["study_id"]

    # Auto-discovered HDF5 entries and datasets appear on get_study_detail even when hdf5_datasets=[].
    detail = svc.get_study_detail(sid, include_thumbnails=False)
    assert detail is not None
    df = detail["data_files"][0]
    assert df["path"] == "runs/sweep.h5"
    assert "/nt_q_map" in df["datasets"]
    entries_by_path = {e["path"]: e for e in df["entries"]}
    assert entries_by_path["/nt_q_map"]["axis_labels"] == ["", "ng_q_grid", "n_phot_grid"]
    assert df["root_attrs"]["n_crit"] == pytest.approx(40.0)

    # Save 1D multi-dataset overlay view with reference line.
    saved_overlay = svc.save_custom_view(
        {
            "id": "cosine-vs-duffing",
            "title": "Cosine vs Duffing branch",
            "kind": "curve",
            "study_match": sid,
            "series_sources": [
                {"path": "runs/sweep.h5", "dataset": "/cosine_nt", "label": "Cosine"},
                {"path": "runs/sweep.h5", "dataset": "/duffing_nt", "label": "Duffing"},
            ],
            "reference_lines": [{"axis": "x", "value": 40.0, "label": "n_crit"}],
        }
    )
    assert saved_overlay["saved"] is True
    resolved_1d = svc.resolve_study_view(saved_overlay["view"])
    assert resolved_1d["view_kind"] == "1d"
    assert [s["label"] for s in resolved_1d["series"]] == ["Cosine", "Duffing"]
    assert resolved_1d["series"][0]["x"][-1] == pytest.approx(50.0)
    assert resolved_1d["series"][1]["y"][-1] == pytest.approx(6.0)
    assert resolved_1d["x_label"] == "n_phot_grid"
    assert resolved_1d["reference_lines"][0]["value"] == pytest.approx(40.0)

    # Save 3D HDF5 heatmap view with interactive slice_axes=[0] and verify slice_overrides.
    saved_3d = svc.save_custom_view(
        {
            "id": "nt-map-3d",
            "title": "Transmon population map",
            "kind": "heatmap",
            "study_match": sid,
            "data_source": {
                "path": "runs/sweep.h5",
                "dataset": "/nt_q_map",
                "selection": "0, :, :",
                "slice_axes": [0],
                "slice_axis_labels": {"0": ["|0> branch", "|1> branch"]},
            },
        }
    )
    res_b0 = svc.resolve_study_view(saved_3d["view"])
    assert res_b0["view_kind"] == "2d"
    assert res_b0["y_values"][-1] == pytest.approx(0.5)
    assert res_b0["x_values"][-1] == pytest.approx(50.0)
    assert res_b0["grid"][-1][-1] == pytest.approx(0.5 * 50.0 * 0.1)

    res_b1 = svc.resolve_study_view(saved_3d["view"], slice_overrides={0: 1})
    assert res_b1["selection"] == "1,:,:"
    assert res_b1["grid"][-1][-1] == pytest.approx(0.5 * 50.0 * 0.2 + 5.0)

    # Path traversal in HDF5 view source must be rejected.
    with pytest.raises(ValueError, match="Forbidden"):
        svc.save_custom_view(
            {
                "id": "escape-view",
                "title": "Escape",
                "kind": "curve",
                "data_source": {"path": "../secret.h5", "dataset": "/x"},
            }
        )


@pytest.mark.unit
def test_mcp_typed_save_view_schema_and_fused_log_study_run_verify_views(tmp_path: Path) -> None:
    h5_path = tmp_path / "runs" / "stage4.h5"
    h5_path.parent.mkdir(parents=True, exist_ok=True)
    wr = np.linspace(3.2, 8.4, 33, dtype=np.float64)
    ng = np.linspace(0.0, 0.5, 9, dtype=np.float64)
    with h5py.File(h5_path, "w") as fh:
        fh.create_dataset("wr_all_GHz", data=wr)
        fh.create_dataset("ng_sweep_grid", data=ng)
        fh.create_dataset("gamma_opt_safe_MHz", data=np.linspace(38.0, 20.0, 33))
        fh.create_dataset("n_safe_mat", data=np.full((33, 9), 30.0))

    script = tmp_path / "scripts" / "stage4.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("# ASSERT_CONVENTION: units=GHz\nx = 1\n", encoding="utf-8")

    mcp_srv = build_workbench_mcp_server(tmp_path)

    # 1. Verify lean typed JSON Schema: save_view/views removed from MCP; verify kept on log_study_run.
    tools = {t.name: t for t in asyncio.run(mcp_srv.list_tools())}
    inspect_schema = json.dumps(tools["inspect_studies"].input_schema)
    assert "save_view" not in inspect_schema
    assert "data_path" in inspect_schema
    assert "complex_mode" in inspect_schema

    log_schema = json.dumps(tools["log_study_run"].input_schema)
    assert "verify" in log_schema
    assert "convergence_values" in log_schema
    assert '"views"' not in log_schema
    assert '"primary_observable"' not in log_schema

    def _call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = asyncio.run(mcp_srv.call_tool(name, arguments))
        payload = getattr(result, "structured_content", None)
        assert isinstance(payload, dict)
        return payload

    # 2. Fused log_study_run: verify + auto-discover HDF5 in 1 call!
    fused = _call(
        "log_study_run",
        {
            "name": "stage4_operating_window",
            "study": "Operating Window Map",
            "scientific_intent": "Map safe photon number and readout rate vs resonator frequency",
            "physical_params": {"E_J_GHz": 14.0, "E_C_GHz": 0.28},
            "observables": {"gamma_opt_safe_MHz": 38.0},
            "data_files": ["runs/stage4.h5"],
            "source_files": ["scripts/stage4.py"],
            "verify": {
                "metrics": {"gamma_opt_safe_MHz": 38.0, "n_safe_worst": 30.0},
                "convergence_values": [37.95, 37.999, 38.0],
                "convergence_cutoffs": [16, 20, 24],
                "convergence_tol": 1e-2,
            },
            "workspace": str(tmp_path),
        },
    )
    assert "error" not in fused
    assert fused["overall_health"] == "pass"
    assert fused["verification"]["receipt"]["passed"] is True
    assert fused["verification"]["receipt"]["run_id"] == fused["run_id"]
    assert len(fused["health_checks"]) >= 2
    assert any(hc["name"].startswith("convergence") for hc in fused["health_checks"])
    assert "runs/stage4.h5#/n_safe_mat" in fused["hdf5_datasets"]
    assert "runs/stage4.h5#/gamma_opt_safe_MHz" in fused["hdf5_datasets"]

    # Confirm get_study_detail shows converged=1 and health_checks immediately.
    detail = _call(
        "inspect_studies",
        {"workspace": str(tmp_path), "study_id": fused["study_id"]},
    )
    assert detail["converged_count"] == 1
    assert len(detail["runs"][0]["health_checks"]) >= 2

    # 4. Separate verify_physics followed by log_study_run auto-attaches receipt health_checks.
    separate_id = "run-sep-verify"
    v_res = _call(
        "verify_physics",
        {
            "workspace": str(tmp_path),
            "metrics": {"gap_GHz": 5.3},
            "convergence_values": [5.3001, 5.30001],
            "convergence_cutoffs": [20, 30],
            "convergence_tol": 1e-3,
            "run_id": separate_id,
        },
    )
    assert v_res["receipt"]["passed"] is True

    logged_sep = _call(
        "log_study_run",
        {
            "run_id": separate_id,
            "name": "separate_verify_run",
            "study": "Separate Verify",
            "observables": {"gap_GHz": 5.3},
            "workspace": str(tmp_path),
        },
    )
    assert len(logged_sep["health_checks"]) >= 2
    assert any(hc["name"].startswith("convergence") for hc in logged_sep["health_checks"])


@pytest.mark.unit
def test_study_aggregation_isolates_superseded_failed_runs_and_slugifies_view_ids(
    tmp_path: Path,
) -> None:
    """Superseded failed runs do not poison intent, constant_params, unchecked_count, coverage_pct, or health."""
    from lemmata_core import InvariantResult, VerificationReceipt

    store = LemmataRunStore(tmp_path)
    # Study 1 (Trial 4 Floquet Benchmark pattern): 2 failed crashes with empty params + 1 later passing run
    store.log_run(
        RunCard(
            run_id="run-fail-1",
            name="stage2-err-1",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            scientific_intent="Failed on matplotlib mathtext \\pmod typo in fig5.",
            started_at="2026-12-24T18:28:13+00:00",
            tags=["study:Floquet Benchmark"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-fail-2",
            name="stage2-err-2",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            scientific_intent="Failed on matplotlib mathtext \\ge typo in fig4.",
            started_at="2026-12-24T18:40:24+00:00",
            tags=["study:Floquet Benchmark"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-pass-3",
            name="stage2-clean",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            scientific_intent="Clean semiclassical Floquet benchmark at f_d = 7.5 GHz.",
            started_at="2026-12-24T18:42:15+00:00",
            parameters=ParameterSplit(
                physical={"EJ_GHz": 14.0, "EC_GHz": 0.28},
                numerical={"N_ch": 30},
            ),
            observables={"n_ion_0": 46.0},
            tags=["study:Floquet Benchmark"],
        )
    )
    rcpt = VerificationReceipt(
        receipt_id="rcpt-pass-3",
        contract_id="default-physics-check",
        contract_sha256="a" * 64,
        run_id="run-pass-3",
        passed=True,
        created_at="2026-12-24T18:43:00+00:00",
        results=[
            InvariantResult(
                name="convergence:n_ion_0",
                passed=True,
                status=HealthStatus.PASS,
                measured=0.0,
                tolerance=1e-4,
                message="Converged.",
                observations=3,
            )
        ],
    )
    rcpt = rcpt.model_copy(update={"receipt_sha256": rcpt.compute_digest()})
    rcpt_dir = tmp_path / ".research" / "receipts"
    rcpt_dir.mkdir(parents=True, exist_ok=True)
    (rcpt_dir / "rcpt-pass-3.json").write_text(rcpt.model_dump_json(indent=2), encoding="utf-8")

    # Study 2: all runs failed -> fallback to latest run's intent, health='fail', unchecked=0
    store.log_run(
        RunCard(
            run_id="run-allfail-1",
            name="broken-1",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            scientific_intent="Old crash",
            started_at="2026-12-24T18:00:00+00:00",
            tags=["study:All Failed"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-allfail-2",
            name="broken-2",
            status=RunStatus.CRASHED,
            overall_health=HealthStatus.FAIL,
            scientific_intent="Latest crash",
            started_at="2026-12-24T18:05:00+00:00",
            tags=["study:All Failed"],
        )
    )

    # Study 3: unsuperseded failed sweep point (different parameter) -> stays 'warn' and reduces coverage_pct
    store.log_run(
        RunCard(
            run_id="run-sw-1",
            name="sw-1",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            started_at="2026-12-24T18:00:00+00:00",
            parameters=ParameterSplit(physical={"phi": 0.0}),
            coverage=RegimeCoverage(total_points=1, converged_points=1),
            tags=["study:Partial Sweep"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-sw-2",
            name="sw-2",
            status=RunStatus.FAILED,
            overall_health=HealthStatus.FAIL,
            started_at="2026-12-24T18:01:00+00:00",
            parameters=ParameterSplit(physical={"phi": 0.25}),
            tags=["study:Partial Sweep"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-sw-3",
            name="sw-3",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            started_at="2026-12-24T18:02:00+00:00",
            parameters=ParameterSplit(physical={"phi": 0.5}),
            coverage=RegimeCoverage(total_points=1, converged_points=1),
            tags=["study:Partial Sweep"],
        )
    )

    svc = WorkbenchService(tmp_path)
    by_title = {
        s["title"]: s
        for s in svc.list_studies(include_thumbnails=False)["studies"]
    }

    floq = by_title["Floquet Benchmark"]
    assert floq["scientific_intent"] == "Clean semiclassical Floquet benchmark at f_d = 7.5 GHz."
    assert floq["failed_count"] == 2
    assert floq["superseded_failed_count"] == 2
    assert floq["unchecked_count"] == 0
    assert floq["converged_count"] == 1
    assert floq["coverage_pct"] == 100.0
    assert floq["overall_health"] == "pass"
    assert floq["constant_params"] == {"EJ_GHz": 14.0, "EC_GHz": 0.28, "num.N_ch": 30}

    all_fail = by_title["All Failed"]
    assert all_fail["scientific_intent"] == "Latest crash"
    assert all_fail["failed_count"] == 2
    assert all_fail["unchecked_count"] == 0
    assert all_fail["overall_health"] == "fail"
    assert all_fail["coverage_pct"] == 0.0

    partial = by_title["Partial Sweep"]
    assert partial["failed_count"] == 1
    assert partial["superseded_failed_count"] == 0
    assert partial["unchecked_count"] == 0
    assert partial["overall_health"] == "warn"
    assert partial["coverage_pct"] == pytest.approx(66.7, abs=0.1)

    # View filename slugifier collapses consecutive hyphens from LaTeX/symbol sanitization.
    saved = svc.save_custom_view(
        {
            "title": "Fine-grid zoom: high-$|\\chi|$ operating window B (5.92-6.24 GHz)",
            "kind": "curve",
            "x": "fr_GHz",
            "y": ["n_safe"],
        }
    )
    assert "--" not in saved["view"]["id"]
    assert saved["view"]["id"] == "fine-grid-zoom-high-chi-operating-window-b-5.92-6.24-ghz"


@pytest.mark.unit
def test_inline_health_checks_and_linked_run_regime_inheritance(tmp_path: Path) -> None:
    """Verify inline passing health_checks resolve unchecked=0 and linked runs auto-inherit physical regime."""
    from lemmata_core import ArtifactRef, ClaimKind, ClaimNode, EpistemicStatus, ToleranceCheck
    from lemmata_kg import KnowledgeGraphEngine

    store = LemmataRunStore(tmp_path)
    store.log_run(
        RunCard(
            run_id="run-inline-1",
            name="stage1_sweep_a",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(
                physical={"E_J_GHz": 14.0, "n_g": 0.0},
                numerical={"N_cut": 40},
            ),
            observables={"omega_01_GHz": 5.30},
            health_checks=[
                ToleranceCheck(name="convergence:N_cut", status=HealthStatus.PASS, value=1e-7, tolerance=1e-5)
            ],
            tags=["study:Inline Checks"],
        )
    )
    store.log_run(
        RunCard(
            run_id="run-inline-2",
            name="stage1_sweep_b",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(
                physical={"E_J_GHz": 14.0, "n_g": 0.5},
                numerical={"N_cut": 40},
            ),
            observables={"omega_01_GHz": 5.31},
            health_checks=[
                ToleranceCheck(name="no_nan_inf", status=HealthStatus.PASS, value=0.0, tolerance=0.0)
            ],
            tags=["study:Inline Checks"],
        )
    )

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-INHERIT",
            kind=ClaimKind.NUMERIC,
            title="Inherited physical bounds",
            statement="Spectrum checked over charge dispersion.",
            status=EpistemicStatus.PROPOSED,
            regime={"custom_note": "explicit"},
            artifacts=[
                ArtifactRef(run_id="run-inline-1"),
                ArtifactRef(run_id="run-inline-2"),
            ],
        ),
        actor="agent",
    )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies(include_thumbnails=False)
    study = listed["studies"][0]
    assert study["unchecked_count"] == 0
    assert study["inline_checked_count"] == 2
    assert study["receipt_verified_count"] == 0

    detail = svc.get_study_detail(study["study_id"], include_thumbnails=False)
    assert detail is not None
    assert all(r["verification_source"] == "inline_checks" for r in detail["runs"])

    graph = svc.get_knowledge_graph()
    c_node = next(n for n in graph["nodes"] if n["id"] == "C-INHERIT")
    # Explicit key preserved; linked-run physical params inherited as scalar & [min, max] range; numerical excluded
    assert c_node["regime"]["custom_note"] == "explicit"
    assert c_node["regime"]["E_J_GHz"] == 14.0
    assert c_node["regime"]["n_g"] == [0.0, 0.5]
    assert "N_cut" not in c_node["regime"]
