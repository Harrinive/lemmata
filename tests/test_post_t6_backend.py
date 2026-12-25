"""Unit tests for ADR 0004 & ADR 0005 backend capabilities (KG accept, takeaway, study provenance, dataset ranking, VS Code/Acpira launch)."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any
from unittest.mock import patch

import h5py
import numpy as np
import pytest
from lemmata_cli.service_knowledge import _derive_takeaway
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.vscode_workspace import (
    VSCodeWorkspaceTarget,
    launch_vscode_uri,
    pending_vscode_view_path,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClaimPriority,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore, inspect_data_file

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKBENCH_DIR = REPO_ROOT / "plugins" / "lemmata"
DEMO_DIR = REPO_ROOT / "demos" / "transmon-readout-demo"


def _write_test_png(path: Path, width: int = 320, height: int = 200) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")


def _load_plugin_module(name: str, rel_file: str) -> Any:
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, WORKBENCH_DIR / rel_file)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# 1. 1-Click Researcher Accept RPC (kg.accept_claim)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_accept_claim_engine_rpc_preserves_fields_reverts_and_rejects_questions(
    tmp_path: Path,
) -> None:
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-DEP",
            kind=ClaimKind.ASSUMPTION,
            title="Closed-system Hamiltonian assumption",
            statement="Neglects external bath dissipation during drive pulse.",
            status=EpistemicStatus.PROPOSED,
            user_locked=True,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-NUM",
            kind=ClaimKind.NUMERIC,
            title="Dispersive breakdown threshold",
            summary="Ionization begins near 18 photons.",
            statement="Floquet diagonalization locates the onset at n_bar = 18.",
            status=EpistemicStatus.PROPOSED,
            priority=ClaimPriority.CORE,
            regime={"coupling_ghz": 0.1},
            artifacts=[ArtifactRef(file="runs/sweep.h5", role="data")],
            user_locked=False,
        ),
        edges=[KnowledgeEdge(source="C-NUM", target="C-DEP", kind=EdgeKind.ASSUMES)],
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-ANA",
            kind=ClaimKind.ANALYTIC,
            title="Perturbative scaling law",
            statement="Leading dispersive shift scales inversely with detuning.",
            status=EpistemicStatus.STALE,
        ),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(
            id="Q-OPEN",
            kind=ClaimKind.QUESTION,
            title="Open research question",
            statement="What sets the upper operating ceiling?",
            status=EpistemicStatus.PROPOSED,
        ),
        actor="agent",
    )

    # Missing claim raises ValueError
    with pytest.raises(ValueError, match="does not exist"):
        eng.accept_claim("C-MISSING")

    # Question claim cannot be accepted as verified
    with pytest.raises(ValueError, match="Question claims cannot be accepted as verified"):
        eng.accept_claim("Q-OPEN")
    with pytest.raises(ValueError, match="Question claims cannot be accepted as verified"):
        dispatch_canvas_rpc(tmp_path, "kg.accept_claim", {"claim_id": "Q-OPEN"})

    # Accept numeric claim via view_server RPC
    res_num = dispatch_canvas_rpc(tmp_path, "kg.accept_claim", {"claim_id": "C-NUM"})
    assert res_num["claim_id"] == "C-NUM"
    assert res_num["status"] == "verified"
    assert isinstance(res_num["change_id"], str) and res_num["change_id"].startswith("chg-")

    loaded_num = eng.store.read_claim("C-NUM")
    assert loaded_num is not None
    node_num, edges_num = loaded_num
    assert node_num.status == EpistemicStatus.VERIFIED
    assert node_num.statement == "Floquet diagonalization locates the onset at n_bar = 18."
    assert node_num.regime == {"coupling_ghz": 0.1}
    assert len(node_num.artifacts) == 1 and node_num.artifacts[0].file == "runs/sweep.h5"
    assert node_num.user_locked is False
    assert len(edges_num) == 1 and edges_num[0].target == "C-DEP"

    # Reversible via revert_change
    eng.revert_change(res_num["change_id"], actor="researcher")
    reverted_num = eng.get_node("C-NUM")
    assert reverted_num is not None
    assert reverted_num.status == EpistemicStatus.PROPOSED

    # Accept analytic and assumption (preserving user_locked=True)
    res_ana = eng.accept_claim("C-ANA", actor="researcher")
    assert res_ana["status"] == "verified"
    res_dep = eng.accept_claim("C-DEP", actor="researcher")
    assert res_dep["status"] == "verified"
    dep_after = eng.get_node("C-DEP")
    assert dep_after is not None and dep_after.user_locked is True

    # Acpira runtime RPC exposes kg.accept_claim
    payload = "\n".join(
        json.dumps(r)
        for r in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/kg.accept_claim",
                "params": {"params": {"cwd": str(tmp_path), "claim_id": "C-NUM"}, "from": "panel"},
            },
            {"jsonrpc": "2.0", "id": 3, "method": "shutdown", "params": {}},
        ]
    ) + "\n"
    proc = subprocess.run(
        [sys.executable, "runtime.py"],
        cwd=WORKBENCH_DIR,
        input=payload,
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    by_id = {r["id"]: r["result"] for r in (json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip())}
    assert by_id[2]["claim_id"] == "C-NUM"
    assert by_id[2]["status"] == "verified"


# ---------------------------------------------------------------------------
# 2. Knowledge Map Slide Takeaway Preservation
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_takeaway_preserves_concise_explicit_summary_and_clean_sentence_fallback() -> None:
    # 275-char explicit summary (> 240, <= 320) is preserved verbatim with zero ellipsis clipping
    concise_summary = (
        "Drive-induced multiphoton resonances open a sharp ionization ceiling across detunings, "
        "shifting the certified operating window to high-photon stability where branch tracking "
        "remains adiabatic and dispersive readout infidelity stays well below threshold."
    )
    assert 240 < len(concise_summary) <= 320
    got = _derive_takeaway(
        "Much longer technical derivation body with many equations and checks.",
        concise_summary,
    )
    assert got == concise_summary
    assert "…" not in got and "..." not in got

    # Statement fallback prefers clean sentence-boundary truncation even for short first sentence
    short_first_long_second = (
        "Duffing fails above 4 GHz. "
        + "Extended secondary technical commentary "
        + ("without any period delimiter across many extra words " * 5)
        + "finally ending here."
    )
    fallback = _derive_takeaway(short_first_long_second, "")
    assert fallback == "Duffing fails above 4 GHz."
    assert not fallback.endswith("…")

    # Two concise sentences within 240 chars are both preserved cleanly without clipping
    two_sentences = (
        "Duffing fails above 4 GHz. "
        "Floquet tracking captures the exact multiphoton threshold. "
        + ("Additional derivation details extending far beyond the takeaway cap. " * 4)
    )
    fallback2 = _derive_takeaway(two_sentences, "")
    assert fallback2 == (
        "Duffing fails above 4 GHz. Floquet tracking captures the exact multiphoton threshold."
    )
    assert not fallback2.endswith("…")


# ---------------------------------------------------------------------------
# 3. Study Figure Provenance Cross-Linking & Hiding Redundant Plotting Studies
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_study_figure_cross_linking_and_plotting_study_suppression(tmp_path: Path) -> None:
    _write_test_png(tmp_path / "runs" / "figs" / "fig_spectrum.png", width=640, height=400)
    _write_test_png(tmp_path / "runs" / "figs" / "fig_floquet.png", width=800, height=500)
    _write_test_png(tmp_path / "runs" / "figs" / "fig_unlinked_sketch.png", width=400, height=300)

    store = LemmataRunStore(tmp_path)
    # Simulation study 1 owns spectrum.h5
    store.log_run(
        RunCard(
            run_id="run-s1",
            name="spectrum_sim",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            data_files=["runs/spectrum.h5"],
            tags=["study:Stage 1: Bare Spectrum"],
            started_at="2026-12-25T10:00:00+00:00",
        )
    )
    # Simulation study 2 owns floquet.h5
    store.log_run(
        RunCard(
            run_id="run-s2",
            name="floquet_sim",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            data_files=["runs/floquet.h5"],
            tags=["study:Stage 2: Floquet Scan"],
            started_at="2026-12-25T10:10:00+00:00",
        )
    )
    # Redundant plotting-only study whose figures all cross-link to Stage 1 & Stage 2
    store.log_run(
        RunCard(
            run_id="run-plot-all",
            name="make_figures",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            figures=[
                "runs/figs/fig_spectrum.png",
                "runs/figs/fig_floquet.png",
            ],
            tags=["study:Make Figures"],
            started_at="2026-12-25T10:20:00+00:00",
        )
    )
    # Unlinked figure-only study (must NOT be suppressed!)
    store.log_run(
        RunCard(
            run_id="run-unlinked",
            name="manual_schematic",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            figures=["runs/figs/fig_unlinked_sketch.png"],
            tags=["study:Circuit Schematic"],
            started_at="2026-12-25T10:25:00+00:00",
        )
    )

    fig_log = tmp_path / "runs" / "figures.jsonl"
    fig_log.parent.mkdir(parents=True, exist_ok=True)
    fig_log.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "fig_path": "runs/figs/fig_spectrum.png",
                        "title": "Bare Energy Levels",
                        "caption": "Charge dispersion across offset charge.",
                        "used_datasets": ["runs/spectrum.h5#/energies"],
                        "run_ids": ["run-plot-all"],
                    }
                ),
                json.dumps(
                    {
                        "fig_path": "runs/figs/fig_floquet.png",
                        "title": "Floquet Ionization Map",
                        "caption": "Safe photon number across drive frequency.",
                        "source_h5": "runs/floquet.h5",
                        "run_ids": ["run-plot-all"],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies(filter_mode="active", include_thumbnails=False)
    titles = [s["title"] for s in listed["studies"]]
    assert "Stage 1: Bare Spectrum" in titles
    assert "Stage 2: Floquet Scan" in titles
    assert "Circuit Schematic" in titles
    # Redundant plotting-only wrapper is suppressed from default active list
    assert "Make Figures" not in titles
    assert listed["counts"]["active"] == 3
    assert listed["counts"]["all"] == 4

    by_title = {s["title"]: s for s in listed["studies"]}
    s1 = by_title["Stage 1: Bare Spectrum"]
    assert s1["figure_count"] == 1
    assert s1["representative_figure"] == "runs/figs/fig_spectrum.png"
    assert len(s1["figure_items"]) == 1
    f1 = s1["figure_items"][0]
    assert f1["path"] == "runs/figs/fig_spectrum.png"
    assert f1["title"] == "Bare Energy Levels"
    assert f1["caption"] == "Charge dispersion across offset charge."
    assert f1["width"] == 640 and f1["height"] == 400
    assert f1["cross_linked"] is True
    assert f1["preview_url"].startswith("/api/file?path=")
    assert f1["full_url"].startswith("/api/file?path=")
    assert isinstance(f1["source_study_id"], str)

    s2_det = svc.get_study_detail(by_title["Stage 2: Floquet Scan"]["study_id"], include_thumbnails=False)
    assert s2_det is not None
    assert s2_det["figure_count"] == 1
    assert s2_det["figure_items"][0]["path"] == "runs/figs/fig_floquet.png"
    assert s2_det["figure_items"][0]["title"] == "Floquet Ionization Map"
    assert s2_det["figure_items"][0]["cross_linked"] is True

    # Under filter="all", Make Figures remains inspectable
    listed_all = svc.list_studies(filter_mode="all", include_thumbnails=False)
    assert any(s["title"] == "Make Figures" for s in listed_all["studies"])


# ---------------------------------------------------------------------------
# 4. Programmatic Dataset Ranking (HDF5 & NPZ)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_dataset_browser_programmatic_ranking_hdf5_and_npz(tmp_path: Path) -> None:
    h5_path = tmp_path / "ranked.h5"
    with h5py.File(h5_path, "w") as fh:
        # Alphabetically first: 3-point convergence diagnostic & coordinate vector
        g_conv = fh.create_group("active_convergence")
        g_conv.create_dataset("conv_gap_by_nsteps", data=np.array([1.1, 1.01, 1.001]))
        g_conv.create_dataset("nsteps_ladder", data=np.array([20, 40, 80], dtype=np.int64))
        fh.create_dataset("a_freq_grid", data=np.linspace(4.0, 8.0, 50))
        fh.create_dataset("meta_scalar", data=np.float64(3.14))
        # Physical 1D observable
        fh.create_dataset("z_chi_1d", data=np.linspace(-2.0, 2.0, 50))
        fh.create_dataset("tiny_obs_1d", data=np.array([0.1, 0.2, 0.3]))
        # Physical 2D and 3D observables (alphabetically later)
        fh.create_dataset("z_map_2d", data=np.zeros((50, 20), dtype=np.float64))
        fh.create_dataset("z_tensor_3d", data=np.zeros((50, 20, 4), dtype=np.float64))

    insp = inspect_data_file(h5_path)
    paths = [e.path for e in insp.entries]
    # Tier 0: largest 2D/3D+ physical arrays first
    assert paths[:2] == ["/z_tensor_3d", "/z_map_2d"]
    # Tier 1: 1D physical observables (size > 4 before tiny)
    assert paths.index("/z_chi_1d") < paths.index("/tiny_obs_1d")
    assert paths.index("/tiny_obs_1d") < paths.index("/active_convergence/conv_gap_by_nsteps")
    # Tier 2 (convergence) ahead of Tier 3 (coords & scalars)
    assert paths.index("/active_convergence/conv_gap_by_nsteps") < paths.index("/a_freq_grid")
    assert paths.index("/active_convergence/conv_gap_by_nsteps") < paths.index("/meta_scalar")

    npz_path = tmp_path / "ranked.npz"
    np.savez(
        npz_path,
        a_conv_err=np.array([1e-3, 1e-5, 1e-7]),
        b_ng_grid=np.linspace(0.0, 0.5, 25),
        z_spectrum_2d=np.zeros((25, 10), dtype=np.float64),
        m_trace_1d=np.linspace(0.0, 1.0, 25),
    )
    npz_insp = inspect_data_file(npz_path)
    assert [e.path for e in npz_insp.entries] == [
        "/z_spectrum_2d",
        "/m_trace_1d",
        "/a_conv_err",
        "/b_ng_grid",
    ]


@pytest.mark.unit
@pytest.mark.skipif(not DEMO_DIR.is_dir(), reason="Demo workspace not present")
def test_demo_read_only_h5_ranking_and_study_cross_linking() -> None:
    for h5 in sorted((DEMO_DIR / "runs").glob("*.h5")):
        insp = inspect_data_file(h5, display_path=f"runs/{h5.name}")
        assert insp.entries
        first = insp.entries[0]
        assert first.ndim >= 2, f"Expected 2D/3D+ observable first for {h5.name}, got {first.path}"
        assert not first.is_coordinate
        assert "convergence" not in first.path.lower()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_thumbs = Path(tmpdir)
        with patch.object(WorkbenchService, "_thumbs_dir", property(lambda self: tmp_thumbs)):
            svc = WorkbenchService(DEMO_DIR)
            sl = svc.list_studies(include_thumbnails=False)
            assert len(sl["studies"]) == 5
            assert all("Stage 5" not in s["title"] for s in sl["studies"])
            all_figs = {
                f["path"] for s in sl["studies"] for f in s["figure_items"]
            }
            for idx in range(1, 6):
                assert any(f"fig{idx}_" in p for p in all_figs)


# ---------------------------------------------------------------------------
# 5. VS Code Token + URI Dispatch & Exact Acpira Session Resolution + Quote
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_launch_vscode_uri_and_open_vscode_token_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = (tmp_path / "physics-ws").resolve()
    ws.mkdir()

    spawned: list[list[str]] = []

    def _fake_popen(cmd: list[str], **_kwargs: Any) -> Any:
        spawned.append(cmd)
        return object()

    monkeypatch.setenv("LEMMATA_NO_LAUNCH_VSCODE", "1")
    assert launch_vscode_uri("vscode://lemmata.lemmata/open?view=knowledge") is False

    monkeypatch.delenv("LEMMATA_NO_LAUNCH_VSCODE", raising=False)
    monkeypatch.setattr("lemmata_cli.vscode_workspace.sys.platform", "darwin")
    monkeypatch.setattr(
        "lemmata_cli.vscode_workspace.shutil.which",
        lambda name: "/usr/bin/open" if name == "open" else None,
    )
    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    assert launch_vscode_uri("vscode://lemmata.lemmata/open?view=compute&token=abc") is True
    assert spawned[-1] == ["/usr/bin/open", "vscode://lemmata.lemmata/open?view=compute&token=abc"]

    # open_vscode calls BOTH launch_vscode_target and launch_vscode_uri with shared token
    targets_called: list[VSCodeWorkspaceTarget] = []
    uris_called: list[str] = []
    monkeypatch.setattr(
        "lemmata_cli.service_cluster.launch_vscode_target",
        lambda tgt: (targets_called.append(tgt) or True),
    )
    monkeypatch.setattr(
        "lemmata_cli.service_cluster.launch_vscode_uri",
        lambda u: (uris_called.append(u) or True),
    )

    svc = WorkbenchService(ws)
    res = svc.open_vscode(view="compute", window="main", launch=True)
    assert res["ok"] is True
    assert res["launched"] is True
    assert isinstance(res["token"], str) and len(res["token"]) >= 16
    pending = json.loads(pending_vscode_view_path(ws).read_text(encoding="utf-8"))
    assert pending["token"] == res["token"]
    parsed_qs = urllib.parse.parse_qs(urllib.parse.urlparse(res["uri"]).query)
    assert parsed_qs["token"] == [res["token"]]
    assert parsed_qs["view"] == ["compute"]
    assert parsed_qs["window"] == ["main"]
    assert len(targets_called) == 1
    assert uris_called == [res["uri"]]


@pytest.mark.unit
def test_acpira_exact_session_resolution_and_study_figure_quote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    acpira_mod = _load_plugin_module("_test_acpira_plugin_mod", "acpira_plugin.py")
    rt_mod = _load_plugin_module("_test_lemmata_runtime_mod", "runtime.py")

    proj_a = (tmp_path / "project-a").resolve()
    proj_b = (tmp_path / "project-b").resolve()
    proj_c = (tmp_path / "project-c").resolve()
    for p in (proj_a, proj_b, proj_c):
        p.mkdir()

    # Seed an Acpira SQLite sessions DB with both `session(id, summary)` and `sessions(id, cwd)` rows
    db_path = tmp_path / "sessions.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("CREATE TABLE session (id TEXT PRIMARY KEY, summary TEXT NOT NULL)")
        conn.execute(
            "INSERT INTO session (id, summary) VALUES (?, ?)",
            ("sess-db-summary", json.dumps({"id": "sess-db-summary", "cwd": str(proj_b)})),
        )
        conn.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, cwd TEXT)")
        conn.execute(
            "INSERT INTO sessions (id, cwd) VALUES (?, ?)",
            ("sess-db-col", str(proj_c)),
        )
        conn.commit()
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))

    p = acpira_mod.Plugin("test")
    p.engine_connected = True
    p.set_last_active_cwd(str(proj_a))
    p.session_get = lambda sid, turns=0: (
        {"id": sid, "cwd": str(proj_b)} if sid == "sess-get" else None
    )
    p.session_list = lambda cwd=None: [{"id": "sess-list", "cwd": str(proj_c)}]

    assert p.resolve_cwd_raw({"cwd": str(proj_a)}) == str(proj_a)
    assert p.resolve_cwd_raw({"session": "sess-get"}) == str(proj_b)
    assert p.resolve_cwd_raw({"session": "sess-list"}) == str(proj_c)
    assert p.resolve_cwd_raw({"session": "sess-db-summary"}) == str(proj_b)
    assert p.resolve_cwd_raw({"session": "sess-db-col"}) == str(proj_c)

    # Unknown session with strict_session=True MUST NOT fall back to unrelated cached proj_a!
    p.set_last_active_cwd(str(proj_a))
    assert p.resolve_cwd_raw({"session": "sess-nonexistent"}, strict_session=True) == ""
    # Without strict_session, legacy fallback still works
    assert p.resolve_cwd_raw({"session": "sess-nonexistent"}, strict_session=False) == str(proj_a)

    # rpc_open_vscode rejects unresolvable explicit session instead of silently opening proj_a
    monkeypatch.setattr(rt_mod.plugin, "engine_connected", True)
    monkeypatch.setattr(rt_mod.plugin, "session_get", lambda sid, turns=0: None)
    monkeypatch.setattr(rt_mod.plugin, "session_list", lambda cwd=None: [])
    rt_mod.plugin.set_last_active_cwd(str(proj_a))
    res_bad = rt_mod.rpc_open_vscode({"session": "sess-missing-xyz", "view": "knowledge", "launch": False})
    assert res_bad == {"ok": False, "error": "Could not resolve workspace for active session"}

    # rpc_open_vscode without explicit session still falls back cleanly to last_active_cwd
    res_ok = rt_mod.rpc_open_vscode({"view": "knowledge", "launch": False})
    assert res_ok["ok"] is True
    assert urllib.parse.parse_qs(urllib.parse.urlparse(res_ok["uri"]).query)["workspace"] == [
        str(proj_a)
    ]

    # Quoting a Study or Figure with empty/omitted claim_ids works cleanly
    composer_calls: list[tuple[str, str | None]] = []
    monkeypatch.setattr(
        rt_mod.plugin,
        "ui_composer",
        lambda text, session=None, replace=False: (composer_calls.append((text, session)) or True),
    )
    monkeypatch.setattr(rt_mod.plugin, "ui_toast", lambda *args, **kwargs: None)
    q_study = rt_mod.rpc_acpira_quote(
        {"cwd": str(proj_a), "session": "sess-study", "text": "Zoom Stage 2 plot around 7.2 GHz"}
    )
    assert q_study["delivered"] is True
    assert q_study["session"] == "sess-study"
    q_fig = rt_mod.rpc_acpira_quote(
        {"cwd": str(proj_a), "text": "Annotate Fig. 2 critical threshold", "claim_ids": []}
    )
    assert q_fig["delivered"] is True
    assert len(composer_calls) == 2
