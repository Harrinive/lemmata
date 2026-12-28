"""Offline unit tests for the unified zero-fork `hotic/acpira` schema-1 plugin (`plugins/lemmata`)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli import find_symlinks, install_acpira_plugins, validate_plugin_manifest
from lemmata_cli.workbench_service import (
    WorkbenchService,
    format_physics_key,
    format_regime_value,
    truncate_word_boundary,
)
from lemmata_core import (
    ArtifactRef,
    ClaimNode,
    EdgeKind,
    EpistemicStatus,
    HealthStatus,
    KnowledgeEdge,
    ParameterSplit,
    RegimeCoverage,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine
from lemmata_runs import LemmataRunStore

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGINS_DIR = REPO_ROOT / "plugins"
WORKBENCH_DIR = PLUGINS_DIR / "lemmata"
EXPECTED_PLUGINS = ("lemmata",)
PLUGIN_ID_RE = re.compile(r"^[a-z0-9-]+$")
PLUGIN_METHOD_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,47}$")


def _run_rpc_session(
    plugin_dir: Path,
    requests: list[dict[str, Any]],
    *,
    env: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Run a plugin's `runtime.py` as a subprocess sending ndjson JSON-RPC 2.0 requests."""
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run(
        [sys.executable, "runtime.py"],
        cwd=plugin_dir,
        input=payload,
        text=True,
        capture_output=True,
        timeout=15,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"{plugin_dir.name} stderr:\n{proc.stderr}"
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


@pytest.mark.unit
def test_unified_workbench_conforms_to_acpira_v222_schema_and_zero_symlinks() -> None:
    assert find_symlinks(PLUGINS_DIR) == []
    actual_dirs = sorted(
        p.name for p in PLUGINS_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")
    )
    assert actual_dirs == list(EXPECTED_PLUGINS)

    manifest = validate_plugin_manifest(WORKBENCH_DIR)
    assert manifest["schema"] == 1
    assert manifest["id"] == "lemmata"
    assert PLUGIN_ID_RE.match(manifest["id"])
    assert (WORKBENCH_DIR / "acpira_plugin.py").is_file()
    assert (WORKBENCH_DIR / "runtime.py").is_file()
    assert (WORKBENCH_DIR / "run_mcp.py").is_file()
    assert (WORKBENCH_DIR / "guard_hook.py").is_file()

    contributes = manifest["contributes"]
    runtime = contributes["runtime"]
    assert runtime["command"] == ["python3", "runtime.py"]
    assert "session.changed" not in runtime.get("events", [])
    assert "session.opened" in runtime.get("events", [])
    for method_name in runtime["methods"]:
        assert PLUGIN_METHOD_RE.match(method_name), f"Invalid method name: {method_name}"

    # Single lean MCP server
    assert list(contributes["mcp"].keys()) == ["lemmata"]
    srv = contributes["mcp"]["lemmata"]
    assert srv["command"] == "python3"
    assert srv["args"] == ["${ACPIRA_PLUGIN_DIR}/run_mcp.py", "lemmata-mcp"]

    # Hooks: turn-1 context file + silent beforeEdit binary guard
    hooks = contributes["hooks"]
    assert hooks["context"] == ["prompts/physics_context.md"]
    assert (WORKBENCH_DIR / "prompts" / "physics_context.md").is_file()
    assert isinstance(hooks["beforeEdit"], dict) and hooks["beforeEdit"]["run"]

    # Skills, style & commands (v0.3.0: retired sidechat-distill, /sidechat, /capture-claim)
    assert contributes["skills"] == "skills"
    assert (WORKBENCH_DIR / "skills" / "lemmata" / "SKILL.md").is_file()
    assert not (WORKBENCH_DIR / "skills" / "sidechat-distill").exists()
    assert contributes["style"] == "style.css"
    style_css_path = WORKBENCH_DIR / "style.css"
    assert style_css_path.is_file()
    style_css = style_css_path.read_text(encoding="utf-8")
    assert '[data-part="header"]' in style_css
    assert "container-type: inline-size" in style_css
    assert "@container" in style_css
    for launcher_id in ("vscode-launcher", "map-launcher", "compute-launcher"):
        assert f'[data-plugin-piece="lemmata/{launcher_id}"]' in style_css
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", style_css) is None
    assert len(contributes["commands"]) == 2

    ui_entries = contributes["ui"]
    slots = [u["slot"] for u in ui_entries]
    assert slots.count("panel.tab") == 2
    assert slots.count("statusbar") == 3
    assert slots.count("page") == 0
    assert slots.count("selection.actions") == 0
    assert slots.count("message.actions") == 0
    assert "kg.check_provenance" not in runtime["methods"]
    assert "kg.accept_claim" in runtime["methods"]

    statusbar_entries = {u["id"]: u for u in ui_entries if u["slot"] == "statusbar"}
    assert set(statusbar_entries) == {
        "vscode-launcher",
        "map-launcher",
        "compute-launcher",
    }
    assert statusbar_entries["vscode-launcher"]["entry"] == "ui/vscode_launcher.tsx"
    assert statusbar_entries["map-launcher"]["entry"] == "ui/map_launcher.tsx"
    assert statusbar_entries["compute-launcher"]["entry"] == "ui/compute_launcher.tsx"
    for statusbar_entry in statusbar_entries.values():
        for dim in ("width", "height"):
            val = statusbar_entry[dim]
            assert isinstance(val, int) and not isinstance(val, bool)
            assert 1 <= val <= 480

    shared_launcher_path = WORKBENCH_DIR / "ui" / "shared" / "statusbar_launcher.tsx"
    shared_launcher_tsx = shared_launcher_path.read_text(encoding="utf-8")
    for ui_entry in ui_entries:
        slot = ui_entry["slot"]
        if slot in {"panel.tab", "page", "statusbar"}:
            tsx_path = WORKBENCH_DIR / ui_entry["entry"]
            assert tsx_path.is_file()
            tsx = tsx_path.read_text(encoding="utf-8")
            combined_tsx = (
                tsx + "\n" + shared_launcher_tsx
                if "statusbar_launcher" in tsx
                else tsx
            )
            assert "@acpira/plugin-ui" in combined_tsx
            assert "call" in combined_tsx
            # Regression guards against v1 @acpira/plugin-ui mismatches
            assert not re.search(r"\]\s*=\s*useSessionState\s*[<(]", combined_tsx)
            assert not re.search(r"\brpc\s*[<(]", combined_tsx)
            assert "session?.cwd" not in combined_tsx
            assert "<Dot status=" not in combined_tsx
        else:
            method = ui_entry["method"]
            assert PLUGIN_METHOD_RE.match(method)
            assert method in runtime["methods"]


@pytest.mark.unit
def test_validate_manifest_rejects_camelcase_methods_and_array_hooks(tmp_path: Path) -> None:
    bad_method_dir = tmp_path / "bad-method"
    bad_method_dir.mkdir()
    (bad_method_dir / "plugin.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "id": "bad-method",
                "version": "0.1.0",
                "name": "Bad Method",
                "description": "CamelCase test",
                "contributes": {
                    "runtime": {
                        "command": ["python3", "runtime.py"],
                        "methods": ["camelCaseBad"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="lowercase"):
        validate_plugin_manifest(bad_method_dir)

    bad_hook_dir = tmp_path / "bad-hook"
    bad_hook_dir.mkdir()
    (bad_hook_dir / "plugin.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "id": "bad-hook",
                "version": "0.1.0",
                "name": "Bad Hook",
                "description": "List hook test",
                "contributes": {
                    "hooks": {
                        "beforeEdit": [{"command": ["python3", "x.py"]}],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="hook"):
        validate_plugin_manifest(bad_hook_dir)

    bad_style_missing = tmp_path / "bad-style-missing"
    bad_style_missing.mkdir()
    (bad_style_missing / "plugin.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "id": "bad-style-missing",
                "version": "0.1.0",
                "name": "Bad Style Missing",
                "description": "Missing style file test",
                "contributes": {"style": "missing.css"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="style"):
        validate_plugin_manifest(bad_style_missing)

    bad_style_escape = tmp_path / "bad-style-escape"
    bad_style_escape.mkdir()
    (bad_style_escape / "plugin.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "id": "bad-style-escape",
                "version": "0.1.0",
                "name": "Bad Style Escape",
                "description": "Path traversal style test",
                "contributes": {"style": "../escape.css"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="inside"):
        validate_plugin_manifest(bad_style_escape)


@pytest.mark.unit
def test_kg_parser_handles_column0_pyyaml_lists_and_edges(tmp_path: Path) -> None:
    """Regression test: column-0 YAML lists produced by PyYAML safe_dump MUST preserve edges, tags, and artifacts."""
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-BASE",
            title="Harmonic cutoff N_cut = 60 converges f01",
            statement="Truncation error stays below 5 kHz at half-flux.",
            status=EpistemicStatus.VERIFIED,
            cluster="Convergence",
            tags=["fluxonium", "convergence"],
            artifacts=[ArtifactRef(file="runs/conv.png"), ArtifactRef(arxiv_id="1906.04029")],
        ),
        actor="test",
    )
    eng.upsert_node(
        ClaimNode(
            id="C-DERIVED",
            title="Sweet-spot f01 = 0.418 GHz",
            statement="Verified across 36 sweep points.",
            status=EpistemicStatus.VERIFIED,
            cluster="Spectrum",
            tags=["spectrum"],
        ),
        actor="test",
    )
    eng.add_edge(KnowledgeEdge(source="C-BASE", target="C-DERIVED", kind=EdgeKind.SUPPORTS), actor="test")

    # Confirm the saved Markdown genuinely uses column-0 `- ` items under `edges:` / `artifacts:`
    raw_md = (tmp_path / "knowledge" / "claims" / "C-BASE.md").read_text(encoding="utf-8")
    assert "\nedges:\n- target: C-DERIVED" in raw_md
    assert "\nartifacts:\n- file: runs/conv.png" in raw_md

    # Query via real plugin runtime subprocess
    responses = _run_rpc_session(
        WORKBENCH_DIR,
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {"jsonrpc": "2.0", "id": 2, "method": "rpc/kg.feed", "params": {"params": {"cwd": str(tmp_path)}, "from": "page"}},
            {"jsonrpc": "2.0", "id": 3, "method": "rpc/kg.graph", "params": {"params": {"cwd": str(tmp_path)}, "from": "page"}},
            {"jsonrpc": "2.0", "id": 4, "method": "rpc/kg.frontier", "params": {"params": {"cwd": str(tmp_path)}, "from": "page"}},
            {"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": {}},
        ],
    )
    by_id = {r["id"]: r["result"] for r in responses}
    assert by_id[2]["counts"]["total"] == 2
    assert by_id[2]["counts"]["edges"] == 1
    assert "items" not in by_id[2]
    feed_items = [it for grp in by_id[2]["groups"] for it in grp["items"]]
    assert any(it["id"] == "C-BASE" for it in feed_items)
    base_graph_node = next(n for n in by_id[3]["nodes"] if n["id"] == "C-BASE")
    assert len(base_graph_node["artifacts"]) == 2
    assert len(by_id[3]["edges"]) == 1
    assert by_id[3]["edges"][0]["source"] == "C-BASE"
    assert by_id[3]["edges"][0]["target"] == "C-DERIVED"
    assert by_id[4]["lens_id"] == "auto"
    assert isinstance(by_id[4]["verify_queue"], list)
    assert isinstance(by_id[4]["explore_queue"], list)

    from lemmata_cli.view_server import dispatch_canvas_rpc

    http_frontier = dispatch_canvas_rpc(tmp_path, "kg.frontier", {})
    assert http_frontier["lens_id"] == "auto"
    assert http_frontier["event_seq"] == by_id[4]["event_seq"]


@pytest.mark.unit
def test_v030_open_vscode_format_physics_key_and_rows_set_quest_waiting(tmp_path: Path) -> None:
    assert "GHz" in format_physics_key("f01_GHz")
    assert "f01_GHz" not in format_physics_key("f01_GHz")
    assert "num." not in format_physics_key("num.N_cut_ladder")

    svc = WorkbenchService(tmp_path)
    vscode_res = svc.open_vscode(view="knowledge", launch=False)
    assert vscode_res["uri"].startswith("vscode://lemmata.lemmata/open?")
    assert "view=knowledge" in vscode_res["uri"]

    # Active pending Quest job emits tidy `Quest` title and Acpira CSS `waiting` ring state
    (tmp_path / "srunx.toml").write_text('[cluster]\nssh_alias = "quest"\n', encoding="utf-8")
    jobs_file = tmp_path / ".research" / "cluster_jobs.json"
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "job_id": "99100",
                        "cluster": "quest",
                        "name": "fluxonium_sweep",
                        "state": "pending",
                        "partition": "short",
                        "elapsed": "0:00",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    groups = svc.build_native_sidebar_groups()
    assert len(groups) == 1
    row = groups[0]["rows"][0]
    assert row["title"] == "Quest"
    assert row["state"] == "waiting"


@pytest.mark.unit
def test_studies_grouping_2d_heatmap_and_silent_binary_guard(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    for i, phi in enumerate((0.0, 0.25, 0.5)):
        for j, ej in enumerate((3.0, 5.0)):
            store.log_run(
                RunCard(
                    run_id=f"r-{i}-{j}",
                    name=f"sweep_{i}_{j}",
                    status=RunStatus.SUCCESS,
                    scientific_intent="2D fluxonium sweep",
                    logic_hash="hash_abc1234567",
                    parameters=ParameterSplit(
                        physical={"E_L": 0.5, "phi_ext": phi, "E_J": ej},
                        numerical={"n_cut": 60},
                    ),
                    observables={"f01_GHz": round(0.4 + 0.1 * ej * (0.5 - phi), 3)},
                    overall_health=HealthStatus.PASS,
                    hdf5_datasets=["runs/sweep.h5#/spectrum"],
                )
            )

    svc = WorkbenchService(tmp_path)
    listed = svc.list_studies(filter_mode="active")
    assert listed["counts"]["active"] == 1
    assert listed["counts"]["total_runs"] == 6
    study_id = listed["studies"][0]["study_id"]
    assert listed["studies"][0]["coverage_pct"] == 0.0
    assert listed["studies"][0]["converged_count"] == 0
    assert listed["studies"][0]["unchecked_count"] == 6

    detail = svc.get_study_detail(study_id)
    assert detail is not None
    assert detail["constant_params"]["E_L"] == 0.5
    assert set(detail["changed_columns"]["physical"]) == {"phi_ext", "E_J"}
    assert "heatmaps" not in detail
    assert len(detail["runs"]) == 6
    assert {ax["key"] for ax in detail["all_axes"]} == {"phi_ext", "E_J"}
    assert len(detail["h5web_targets"]) == 1

    # Silent binary guard: returns None on benign commands, denies rm -rf over gitignored .h5
    (tmp_path / "runs").mkdir(exist_ok=True)
    (tmp_path / "runs" / "sweep.h5").write_bytes(b"fake-hdf5")
    assert svc.check_permission_guard(tool_name="bash", raw_input={"command": "ls -la"}) is None
    blocked = svc.check_permission_guard(tool_name="bash", raw_input={"command": "rm -rf runs"})
    assert blocked is not None and blocked["decision"] == "deny"


@pytest.mark.unit
def test_study_coverage_uses_explicit_point_assessments(tmp_path: Path) -> None:
    store = LemmataRunStore(tmp_path)
    for run_id, bias, coverage in (
        ("unchecked", 0.0, None),
        ("partial", 0.25, RegimeCoverage(total_points=3, converged_points=2)),
        ("complete", 0.5, RegimeCoverage(total_points=3, converged_points=3)),
    ):
        store.log_run(
            RunCard(
                run_id=run_id,
                name=run_id,
                tags=["study:Scoped coverage"],
                parameters=ParameterSplit(
                    physical={"bias": bias}, numerical={"n_cut": 60}
                ),
                overall_health=HealthStatus.PASS,
                coverage=coverage,
            )
        )
    service = WorkbenchService(tmp_path)
    studies = service.list_studies(filter_mode="active")["studies"]
    assert len(studies) == 1
    assert studies[0]["run_count"] == 3
    assert studies[0]["converged_count"] == 1
    assert studies[0]["unchecked_count"] == 1
    assert studies[0]["coverage_pct"] == 33.3

    for card in store.list_runs():
        card.coverage = RegimeCoverage(total_points=3, converged_points=3)
        store.log_run(card)
    covered = service.list_studies(filter_mode="active")["studies"][0]
    assert covered["study_id"] == studies[0]["study_id"]
    assert covered["converged_count"] == 3
    assert covered["unchecked_count"] == 0
    assert covered["coverage_pct"] == 100.0


@pytest.mark.unit
def test_bidirectional_session_get_and_install_prune(tmp_path: Path) -> None:
    """Verify runtime resolves session->cwd over bidirectional stdin/stdout without deadlocking."""
    proj = tmp_path / "fluxonium-proj"
    proj.mkdir()
    eng = KnowledgeGraphEngine(proj)
    eng.upsert_node(
        ClaimNode(id="C-LIVE", title="Live Bidirectional Claim", status=EpistemicStatus.VERIFIED),
        actor="test",
    )

    proc = subprocess.Popen(
        [sys.executable, "runtime.py"],
        cwd=WORKBENCH_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "ACPIRA_HOME": str(tmp_path / "acpira-home-bidir")},
    )
    assert proc.stdin and proc.stdout
    replies: list[dict[str, Any]] = []
    got_reply_2 = threading.Event()

    def _reader() -> None:
        assert proc.stdout and proc.stdin
        for line in proc.stdout:
            msg = json.loads(line)
            if msg.get("method") == "session/get":
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg["id"],
                            "result": {"session": {"id": "sess-99", "cwd": str(proj)}},
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
            else:
                replies.append(msg)
                if msg.get("id") == 2:
                    got_reply_2.set()

    t = threading.Thread(target=_reader, daemon=True)
    t.start()

    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": 1, "plugin": {"id": "lemmata"}},
            }
        )
        + "\n"
    )
    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/kg.feed",
                "params": {"params": {"session": "sess-99"}, "from": "page"},
            }
        )
        + "\n"
    )
    proc.stdin.flush()
    assert got_reply_2.wait(timeout=8), "Timed out waiting for bidirectional rpc/kg.feed reply"
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 3, "method": "shutdown", "params": {}}) + "\n")
    proc.stdin.flush()
    proc.stdin.close()
    t.join(timeout=8)
    proc.wait(timeout=8)

    by_id = {r["id"]: r["result"] for r in replies if "id" in r}
    assert by_id[2]["counts"]["total"] == 1
    assert by_id[2]["groups"][0]["items"][0]["title"] == "Live Bidirectional Claim"

    # Also verify `install_acpira_plugins(..., prune=True)` removes legacy 5 v1 plugin dirs cleanly
    acpira_home = tmp_path / ".acpira"
    for old_id in ("phys-workbench", "phys-guard", "phys-runs", "phys-hpc", "phys-kg", "phys-sidechat"):
        (acpira_home / "plugins" / old_id).mkdir(parents=True)
        (acpira_home / "plugins" / old_id / "dummy.txt").write_text("old", encoding="utf-8")

    records = install_acpira_plugins(acpira_home, prune=True)
    assert [r.plugin_id for r in records] == ["lemmata"]
    installed_dirs = sorted(p.name for p in (acpira_home / "plugins").iterdir() if p.is_dir())
    assert installed_dirs == ["lemmata"]
    assert find_symlinks(acpira_home / "plugins") == []
    ws_bin = json.loads((acpira_home / "plugins" / "lemmata" / "workspace_bin.json").read_text(encoding="utf-8"))
    assert "lemmata-mcp" in ws_bin["executables"]
    assert os.path.basename(ws_bin["venv_python"]).startswith("python")
    assert Path(ws_bin["venv_python"]).parent == Path(ws_bin["venv_bin"])


@pytest.mark.unit
def test_installed_plugin_boots_under_system_python_and_sanitizes_nan(tmp_path: Path) -> None:
    """Prove installed runtime.py re-execs into workspace .venv from non-venv system Python."""
    acpira_home = tmp_path / ".acpira"
    install_acpira_plugins(acpira_home, prune=True)
    installed_dir = acpira_home / "plugins" / "lemmata"
    ws_bin = json.loads((installed_dir / "workspace_bin.json").read_text(encoding="utf-8"))
    assert Path(ws_bin["venv_python"]).parent == Path(ws_bin["venv_bin"])

    proj = tmp_path / "nan-proj"
    proj.mkdir()
    store = LemmataRunStore(proj)
    store.log_run(
        RunCard(
            run_id="r-nan-1",
            name="nan_sweep",
            status=RunStatus.SUCCESS,
            scientific_intent="Non-finite wire safety",
            parameters=ParameterSplit(physical={"phi_ext": 0.5}),
            observables={"f01_GHz": float("nan")},
        )
    )

    py_bin = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "LEMMATA_WORKBENCH_REEXEC"}
    }
    clean_env["ACPIRA_HOME"] = str(acpira_home)
    payload = "\n".join(
        json.dumps(r)
        for r in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/studies.list",
                "params": {"params": {"cwd": str(proj)}, "from": "page"},
            },
            {"jsonrpc": "2.0", "id": 3, "method": "shutdown", "params": {}},
        )
    ) + "\n"
    proc = subprocess.run(
        [py_bin, "runtime.py"],
        cwd=installed_dir,
        input=payload,
        text=True,
        capture_output=True,
        timeout=20,
        env=clean_env,
        check=False,
    )
    assert proc.returncode == 0, f"system-python boot failed:\n{proc.stderr}"
    assert "NaN" not in proc.stdout
    replies = {r["id"]: r["result"] for r in (json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip())}
    assert replies[1]["protocolVersion"] == 1
    assert replies[2]["counts"]["total_runs"] == 1


@pytest.mark.unit
def test_audit_regressions_guard_proposals_breaker_distill_and_cleanup(tmp_path: Path) -> None:
    """Behavioral regression suite for audit P0/P1 boundary fixes."""
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    # 1. guard_hook.py blocks Acpira Delete `files[]` & `rm -f`, allows `rm -rf __pycache__`
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "sweep.h5").write_bytes(b"h5data")
    (tmp_path / "__pycache__").mkdir()

    def _run_hook(hook_payload: dict[str, Any]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(WORKBENCH_DIR / "guard_hook.py")],
            cwd=tmp_path,
            input=json.dumps(hook_payload),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    del_res = _run_hook({"cwd": str(tmp_path), "tool_name": "Delete", "files": ["runs/sweep.h5"]})
    assert del_res.returncode == 2
    assert "runs/sweep.h5" in del_res.stderr

    rm_file = _run_hook({"cwd": str(tmp_path), "command": "rm -f runs/sweep.h5"})
    assert rm_file.returncode == 2
    assert "runs/sweep.h5" in rm_file.stderr

    rm_cache = _run_hook({"cwd": str(tmp_path), "command": "rm -rf __pycache__"})
    assert rm_cache.returncode == 0, rm_cache.stderr

    # 2. Silent binary-loss permission guard blocks binary deletion without false positives
    svc = WorkbenchService(tmp_path)
    assert svc.check_permission_guard(
        tool_name="bash", raw_input={"command": "ls -la && rm -rf runs"}, session_id="normal-1"
    )["decision"] == "deny"  # type: ignore[index]
    assert svc.check_permission_guard(
        tool_name="bash", raw_input={"command": "ls -la"}, session_id="normal-1"
    ) is None
    # Benign bash command on normal session (even when runs/sweep.h5 exists) must not false-positive
    assert svc.check_permission_guard(
        tool_name="bash", raw_input={"command": "rm -rf __pycache__"}, session_id="normal-1"
    ) is None
    assert svc.check_permission_guard(
        tool_name="bash", raw_input={"command": "rm -rf runs"}, session_id="normal-1"
    )["decision"] == "deny"  # type: ignore[index]

    # 3. AuthCircuitBreaker uses workspace dir (never hpc_circuit.json as directory!)
    (tmp_path / "srunx.toml").write_text('[cluster]\nssh_alias = "quest"\n', encoding="utf-8")
    from lemmata_hpc import AuthCircuitBreaker

    breaker = AuthCircuitBreaker(tmp_path)
    breaker.record_auth_failure("quest", "Permission denied (publickey)")
    st = svc.get_cluster_status()
    assert st["configured"] is True
    quest_row = next(c for c in st["clusters"] if c["name"] == "quest")
    assert quest_row["auth_tripped"] is True
    breaker.reset("quest")
    st2 = svc.get_cluster_status()
    assert next(c for c in st2["clusters"] if c["name"] == "quest")["auth_tripped"] is False

    # 4. Knowledge PR proposal disappears immediately after apply_proposal()
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(ClaimNode(id="C1", title="Original", status=EpistemicStatus.PROPOSED), actor="t")
    pr = eng.propose_refactor(
        title="Recluster C1",
        rationale="Group under spectrum",
        operations=[{"op": "recluster", "node_ids": ["C1"], "cluster": "spectrum"}],
    )
    assert len(svc.list_knowledge_proposals()) == 1
    eng.apply_proposal(pr.proposal_id)
    assert svc.list_knowledge_proposals() == []

    # 5. safe_cleanup rejects path-traversal and replayed plan tokens
    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]
    bad_tok = tools["safe_cleanup"].fn(action="execute", plan_token="../escape", workspace=str(tmp_path))
    assert "error" in bad_tok
    # Plan and execute once, then confirm replaying the same token fails
    orphan = tmp_path / "runs" / "orphan.tmp"
    orphan.write_text("temp", encoding="utf-8")
    plan_res = tools["safe_cleanup"].fn(
        action="plan", target_paths=["runs/orphan.tmp"], workspace=str(tmp_path)
    )
    tok = plan_res["plan_token"]
    exec1 = tools["safe_cleanup"].fn(action="execute", plan_token=tok, workspace=str(tmp_path))
    assert "error" not in exec1
    exec2 = tools["safe_cleanup"].fn(action="execute", plan_token=tok, workspace=str(tmp_path))
    assert "error" in exec2

    # 6. Live runtime bidirectional wire check: workbench.open_vscode + turn.ended non-blocking curator
    (tmp_path / "lemmata.yaml").write_text(
        "schema_version: 1\ncurator:\n  backend: acpira\n  debounce_seconds: 0.05\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [sys.executable, "runtime.py"],
        cwd=WORKBENCH_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "ACPIRA_HOME": str(tmp_path / "acpira-home-audit")},
    )
    assert proc.stdin and proc.stdout
    replies: list[dict[str, Any]] = []
    model_gen_seen = threading.Event()
    done_ev = threading.Event()

    def _reader() -> None:
        assert proc.stdout and proc.stdin
        for line in proc.stdout:
            msg = json.loads(line)
            m = msg.get("method")
            if m == "session/get":
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg["id"],
                            "result": {
                                "session": {"id": "sess-1", "cwd": str(tmp_path), "title": "Fluxonium"},
                                "turns": [
                                    {
                                        "role": "agent",
                                        "blocks": [
                                            {
                                                "type": "text",
                                                "markdown": (
                                                    "Harmonic basis sweep at $N_{\\text{cut}} = 80$ yields "
                                                    "$f_{01} = 0.487\\,\\text{GHz}$ across $\\Phi_{\\text{ext}} = 0.5\\,\\Phi_0$ "
                                                    "with residual error $10^{-5}$ GHz."
                                                ),
                                            }
                                        ],
                                    },
                                ],
                            },
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
            elif m == "model/generate":
                model_gen_seen.set()
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg["id"],
                            "result": {
                                "text": json.dumps(
                                    {
                                        "new_claims": [
                                            {
                                                "id": "C-WIRE-01",
                                                "kind": "numeric",
                                                "title": "Fluxonium sweet spot $f_{01} = 0.487$ GHz",
                                                "statement": "Verified numerically at $N_{\\text{cut}} = 80$.",
                                                "status": "proposed",
                                            }
                                        ],
                                        "update_claims": [],
                                        "new_edges": [],
                                        "staleness_notes": [],
                                        "skip_reason": "",
                                    }
                                )
                            },
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
            elif m in {"ui/open", "ui/toast", "ui/post", "rows/set", "mentions/set"}:
                proc.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"ok": True}}) + "\n"
                )
                proc.stdin.flush()
            else:
                replies.append(msg)
                if msg.get("id") == 3:
                    done_ev.set()

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": 1, "plugin": {"id": "lemmata"}},
            }
        )
        + "\n"
    )
    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/workbench.open_vscode",
                "params": {"params": {"cwd": str(tmp_path), "view": "compute", "launch": False}, "from": "panel"},
            }
        )
        + "\n"
    )
    proc.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "event",
                "params": {"type": "turn.ended", "data": {"cwd": str(tmp_path), "session": "sess-1"}},
            }
        )
        + "\n"
    )
    proc.stdin.flush()
    assert done_ev.wait(timeout=8), "Timed out waiting for turn.ended"
    assert model_gen_seen.wait(timeout=8), "Background curator did not invoke Acpira model/generate"
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 4, "method": "shutdown", "params": {}}) + "\n")
    proc.stdin.flush()
    proc.stdin.close()
    t.join(timeout=8)
    proc.wait(timeout=8)

    by_id = {r["id"]: r["result"] for r in replies if "id" in r}
    assert "view=compute" in by_id[2]["uri"]
    assert by_id[3]["handled"] >= 1
    assert (tmp_path / "knowledge" / "claims" / "C-WIRE-01.md").is_file()


@pytest.mark.unit
def test_workbench_mcp_round1_regressions(tmp_path: Path) -> None:
    """Regressions for Themes 1, 2, and 5 in `lemmata_cli.workbench_mcp`."""
    import asyncio

    from lemmata_cli.workbench_mcp import build_workbench_mcp_server
    from lemmata_core import ConventionLock, save_conventions
    from lemmata_verify import verify_receipt_integrity

    save_conventions(ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "conventions.yaml")
    solver = tmp_path / "solvers" / "flux.py"
    solver.parent.mkdir(parents=True, exist_ok=True)
    solver.write_text("# ASSERT_CONVENTION(hbar == 1)\nx = 1\n", encoding="utf-8")
    plot = tmp_path / "runs" / "spectrum.png"
    plot.parent.mkdir(parents=True, exist_ok=True)
    plot.write_bytes(b"\x89PNG\r\n\x1a\nplot")

    mcp_srv = build_workbench_mcp_server(tmp_path)
    tools = mcp_srv._tool_manager._tools  # type: ignore[attr-defined]

    # 0. Self-describing schema for propose_knowledge_refactor
    listed = asyncio.run(mcp_srv.list_tools())
    pr_tool = next(t for t in listed if t.name == "propose_knowledge_refactor")
    pr_doc = f"{pr_tool.description or ''} {json.dumps(pr_tool.input_schema if hasattr(pr_tool, 'input_schema') else {})}"
    for op_name in ("update_node", "add_edge", "remove_edge", "merge", "split", "supersede", "recluster"):
        assert op_name in pr_doc
    assert "append_statement" in pr_doc and "add_artifacts" in pr_doc

    # 1. verify_physics: list + cutoffs AND dict with array values produce ONE grounded passing receipt
    res_list = tools["verify_physics"].fn(
        workspace=str(tmp_path),
        convergence_values=[0.4875, 0.48705, 0.48701],
        convergence_cutoffs=[60, 80, 100],
        convergence_tol=1e-4,
        source_files=["solvers/flux.py"],
        run_id="run-conv-1",
    )
    assert res_list["receipt"]["passed"] is True
    assert res_list["convergence"]["passed"] is True
    assert any(r["name"] == "convergence_ladder" and r["passed"] for r in res_list["receipt"]["results"])
    from lemmata_core import VerificationReceipt

    assert verify_receipt_integrity(VerificationReceipt.model_validate(res_list["receipt"])) is True

    res_arr = tools["verify_physics"].fn(
        workspace=str(tmp_path),
        convergence_values={"60": [0.4875, 2.1310], "80": [0.48705, 2.13010], "100": [0.48701, 2.13002]},
        convergence_tol=1e-3,
    )
    assert res_arr["receipt"]["passed"] is True
    assert res_arr["convergence"]["passed"] is True

    # Single-point convergence fails closed (never vacuous pass!)
    res_single = tools["verify_physics"].fn(
        workspace=str(tmp_path),
        convergence_values=[0.4875],
        convergence_tol=1e-4,
    )
    assert res_single["receipt"]["passed"] is False

    # Length mismatch returns structured error + hint instead of crashing
    res_mismatch = tools["verify_physics"].fn(
        workspace=str(tmp_path),
        convergence_values=[0.4875, 0.48701],
        convergence_cutoffs=[60],
    )
    assert "error" in res_mismatch and "hint" in res_mismatch

    # 2. log_study_run records observables cleanly without removed primary_observable field
    run_logged = tools["log_study_run"].fn(
        name="obs_test",
        scientific_intent="Test lean log_study_run without primary_observable",
        observables={"f01_GHz_sweet_spot": 0.487, "abs_n_01_half": 0.04},
        workspace=str(tmp_path),
    )
    assert "error" not in run_logged
    assert run_logged["observables"]["f01_GHz_sweet_spot"] == 0.487

    # 3. record_claims: default proposed, artifact validation, receipt gating, & human-edit PR routing
    isolated_ws = tmp_path / "fresh_ws"
    isolated_ws.mkdir()
    save_conventions(ConventionLock(), isolated_ws / "conventions.yaml")
    real_f = isolated_ws / "runs" / "fig.png"
    real_f.parent.mkdir(parents=True)
    real_f.write_bytes(b"PNG")
    from lemmata_kg import KnowledgeGraphEngine

    iso_eng = KnowledgeGraphEngine(isolated_ws)

    # Default status is proposed; ungrounded & traversal artifacts stripped
    c_default = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-DEF",
                "title": "Preliminary sweep",
                "statement": "Single-cutoff value $f_{01} = 0.49$ GHz.",
                "artifacts": [
                    {"file": "runs/fig.png"},
                    {"file": "runs/missing.png"},
                    {"file": "../../etc/passwd"},
                ],
            }
        ],
        workspace=str(isolated_ws),
    )
    assert iso_eng.get_node("C-DEF").status == EpistemicStatus.PROPOSED
    assert set(c_default["stripped_artifacts"]) == {"runs/missing.png", "../../etc/passwd"}

    # Vacuous verify_physics() receipt does NOT unlock verified status
    vac = tools["verify_physics"].fn(workspace=str(isolated_ws))
    assert "warning" in vac
    c_downgraded = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-UNVER",
                "title": "Unverified claim",
                "statement": "Attempted verified without real checks.",
                "status": "verified",
            }
        ],
        workspace=str(isolated_ws),
    )
    assert iso_eng.get_node("C-UNVER").status == EpistemicStatus.PROPOSED
    assert any("downgraded" in w for w in c_downgraded["warnings"])

    real_ver = tools["verify_physics"].fn(
        workspace=str(isolated_ws),
        convergence_values=[0.4875, 0.48701],
        convergence_tol=1e-3,
        run_id="run-v1",
    )
    assert real_ver["receipt"]["passed"] is True
    c_verified = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-VER-01",
                "title": "Verified half-flux frequency",
                "statement": "Converged $f_{01} = 0.48701$ GHz.",
                "status": "verified",
                "artifacts": [{"file": "runs/fig.png"}],
                "receipt_id": real_ver["receipt"]["receipt_id"],
                "run_id": "run-v1",
            }
        ],
        workspace=str(isolated_ws),
    )
    assert c_verified["created"] == ["C-VER-01"]
    assert iso_eng.get_node("C-VER-01").status == EpistemicStatus.PROPOSED
    from lemmata_core import AgentInvocationResult, LoopConfig
    from lemmata_kg import run_single_cycle
    review = run_single_cycle(isolated_ws, LoopConfig(max_wall_seconds=30, cycle_timeout_seconds=15, max_cluster_jobs=0, target_id="C-VER-01"),
        runner=lambda *args: AgentInvocationResult(0, "No changes", "", 0),
        verifier_runner=lambda *args: AgentInvocationResult(0, json.dumps(dict(
            verdict="verified", rationale="Reviewed converged frequency in the stated regime",
            missing_checks=[])), "", 0), system_context="")
    assert review.verifier_verdict == "verified"
    assert KnowledgeGraphEngine(isolated_ws).get_node("C-VER-01").status.value == "verified"

    # Direct human edit + subsequent record_claims on existing ID routes to Knowledge PR (NEVER overwrites!)
    md_path = isolated_ws / "knowledge" / "claims" / "C-VER-01.md"
    md_path.write_text(
        md_path.read_text(encoding="utf-8") + "\nHuman researcher note: keep for Fig 2.\n",
        encoding="utf-8",
    )
    before_text = md_path.read_text(encoding="utf-8")

    routed = tools["record_claims"].fn(
        claims=[
            {
                "id": "C-VER-01",
                "title": "Verified half-flux frequency",
                "statement": "Additional sweep at $N_{\\mathrm{cut}} = 120$ confirms stability.",
                "status": "verified",
            }
        ],
        workspace=str(isolated_ws),
    )
    assert len(routed["routed_to_proposals"]) == 1
    pid = routed["routed_to_proposals"][0]["proposal_id"]
    assert pid.startswith("kpr-")
    prop_obj = KnowledgeGraphEngine(isolated_ws).load_proposal(pid)
    assert prop_obj is not None
    assert "Human researcher note: keep for Fig 2." in prop_obj.unified_diff
    assert "-Human researcher note" not in prop_obj.unified_diff
    assert md_path.read_text(encoding="utf-8") == before_text

    # 4. Actionable boundary errors (never raw crashes)
    bad_pr = tools["propose_knowledge_refactor"].fn(
        title="Bad PR",
        rationale="Test error boundary",
        operations=[{"op": "nonexistent_op"}],
        workspace=str(isolated_ws),
    )
    assert "error" in bad_pr and "hint" in bad_pr and "update_node" in bad_pr["hint"]

    bad_claim = tools["record_claims"].fn(
        claims=[{"title": "Bad kind", "statement": "Test", "kind": "not_a_kind"}],
        workspace=str(isolated_ws),
    )
    assert "error" in bad_claim and "hint" in bad_claim

    bad_refute = tools["query_knowledge"].fn(
        refute_claim_id="C-DOES-NOT-EXIST",
        workspace=str(isolated_ws),
    )
    assert "error" in bad_refute and "hint" in bad_refute

    # 5. Theme 5: Directory-partitioning safe_cleanup(action="plan"|"execute")
    clean_ws = tmp_path / "clean_ws"
    (clean_ws / "paper").mkdir(parents=True)
    (clean_ws / "outputs" / "sub").mkdir(parents=True)
    protected_h5 = clean_ws / "outputs" / "spectrum_fig1.h5"
    protected_h5.write_bytes(b"HDF5_PROTECTED")
    clutter_log = clean_ws / "outputs" / "old_debug.log"
    clutter_log.write_text("debug noise\n", encoding="utf-8")
    clutter_tmp = clean_ws / "outputs" / "sub" / "scratch.tmp"
    clutter_tmp.write_text("temp\n", encoding="utf-8")
    (clean_ws / "paper" / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "% Data source: outputs/spectrum_fig1.h5\n"
        "\\input{outputs/spectrum_fig1.h5}\n\\end{document}\n",
        encoding="utf-8",
    )

    dir_plan = tools["safe_cleanup"].fn(
        action="plan",
        target_paths=["outputs"],
        workspace=str(clean_ws),
    )
    blocked_paths = {c["path"] for c in dir_plan["blocked"]}
    eligible_paths = {c["path"] for c in dir_plan["eligible"]}
    assert "outputs/spectrum_fig1.h5" in blocked_paths
    assert eligible_paths == {"outputs/old_debug.log", "outputs/sub/scratch.tmp"}

    exec_res = tools["safe_cleanup"].fn(
        action="execute",
        plan_token=dir_plan["plan_token"],
        workspace=str(clean_ws),
    )
    assert len(exec_res["trashed"]) == 2
    assert protected_h5.is_file()
    assert not clutter_log.exists()
    assert not clutter_tmp.exists()


@pytest.mark.unit
def test_balanced_math_truncation_preserves_delimiters_and_currency() -> None:
    """Balanced delimiter scanner never slices mid-LaTeX or strips closing `$` when prose follows."""
    stmt = (
        "Away from $\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$ the even potential tilts into an "
        "asymmetric single well and enhances dipole matrix elements across the sweep."
    )

    # Budget inside math span -> cuts cleanly before opening `$` at word boundary
    cut_inside = truncate_word_boundary(stmt, max_chars=28)
    assert cut_inside == "Away from…"
    assert "$" not in cut_inside

    # Budget after math span with trailing backslash-free prose -> preserves BOTH `$` delimiters
    cut_after = truncate_word_boundary(stmt, max_chars=65)
    assert "$\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$" in cut_after
    assert cut_after.endswith("…")
    assert cut_after.count("$") == 2

    # Covers $$...$$, \[...\], \(...\), spaced `$ ... $`, escaped `\$`, and currency `$100`
    assert truncate_word_boundary("Intro $$H = 4 E_C n^2 - E_J \\cos(\\varphi)$$ trailing prose here.", max_chars=20) == "Intro…"
    assert truncate_word_boundary("Check \\[ E_0 = \\hbar \\omega / 2 \\] plus more prose afterwards.", max_chars=22) == "Check…"
    assert truncate_word_boundary("Use \\( \\alpha = -0.25 \\) across the full parameter range.", max_chars=18) == "Use…"
    assert truncate_word_boundary("Bias $ \\Phi_{\\mathrm{ext}} = 0.5\\Phi_0 $ stays balanced afterwards.", max_chars=22) == "Bias…"
    spaced_kept = truncate_word_boundary("Bias $ \\Phi_{\\mathrm{ext}} = 0.5\\Phi_0 $ stays balanced afterwards.", max_chars=56)
    assert "$ \\Phi_{\\mathrm{ext}} = 0.5\\Phi_0 $" in spaced_kept
    assert spaced_kept.count("$") == 2

    currency = truncate_word_boundary("Costs $100 for setup and $5 and $10 consumables during calibration.", max_chars=48)
    assert "$100" in currency and "$5" in currency and "$10" in currency
    escaped = truncate_word_boundary("Escaped \\$100 label with \\( x = 1 \\) and extra trailing notes.", max_chars=34)
    assert "\\$100" in escaped
    assert "\\(" not in escaped

    # Drops dangling trailing articles when enough leading prose remains
    no_dangling_the = truncate_word_boundary(
        "Report shifts relative to ground state, matching the scqubits convention.",
        max_chars=54,
    )
    assert no_dangling_the.endswith("…")
    assert not no_dangling_the.endswith(" the…")


@pytest.mark.unit
def test_claim_priority_capture_feed_and_graph_ordering(tmp_path: Path) -> None:
    """Verify 3-tier ClaimPriority, legacy exploratory normalization, auto-derived core_order, and core-first ordering."""
    svc = WorkbenchService(tmp_path)

    with pytest.raises(ValueError, match="Invalid priority"):
        svc.capture_claim(title="Invalid", statement="Test", priority="critical")

    long_stmt = (
        "Away from $\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$ the even potential tilts into an "
        "asymmetric single well and lifts parity protection, causing $\\langle 0|\\hat{n}|1\\rangle$ "
        "to grow linearly across the detuning window with residual error below $10^{-5}$ GHz."
    )

    svc.capture_claim(
        claim_id="C-ARCH",
        title="Archived initial ansatz",
        statement="Superseded by exact diagonalization.",
        status="superseded",
        priority="archived",
        priority_rationale="Replaced by converged harmonic basis.",
        cluster="Archive",
    )
    # Legacy "exploratory" normalizes silently to "supporting"
    svc.capture_claim(
        claim_id="C-EXPL",
        title="Exploratory multi-mode coupling",
        statement="Preliminary check of spurious array modes.",
        status="proposed",
        priority="exploratory",
        cluster="Spectrum",
    )
    svc.capture_claim(
        claim_id="C-SUPP",
        title="Supporting cutoff convergence check",
        statement=long_stmt,
        status="verified",
        priority="supporting",
        cluster="Spectrum",
    )
    svc.capture_claim(
        claim_id="C-CORE-2",
        title="Core sweet-spot parity protection",
        statement=long_stmt,
        status="verified",
        priority="core",
        priority_rationale="Main paper result for Fig. 2.",
        cluster="Protection",
    )
    svc.capture_claim(
        claim_id="C-CORE-1",
        title="Core fluxonium Hamiltonian model",
        statement="Exact circuit quantization at $\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$.",
        status="verified",
        priority="core",
        priority_rationale="Foundational model anchoring the paper spine.",
        cluster="Model",
    )
    KnowledgeGraphEngine(tmp_path).add_edge(
        KnowledgeEdge(source="C-CORE-2", target="C-CORE-1", kind=EdgeKind.DEPENDS_ON),
        actor="test",
    )

    expected_prio_counts = {"core": 2, "supporting": 2, "archived": 1}

    feed = svc.get_knowledge_feed()
    assert feed["counts"]["priority_counts"] == expected_prio_counts
    assert "items" not in feed
    feed_items = [it for grp in feed["groups"] for it in grp["items"]]
    feed_ids = [it["id"] for it in feed_items]
    assert feed_ids[:2] == ["C-CORE-1", "C-CORE-2"]
    assert set(feed_ids[2:4]) == {"C-EXPL", "C-SUPP"}
    assert feed_ids[4] == "C-ARCH"
    assert [g["label"] for g in feed["groups"][:2]] == ["Model", "Protection"]

    core1_feed = feed_items[0]
    assert core1_feed["priority"] == "core"
    assert core1_feed["priority_rationale"] == "Foundational model anchoring the paper spine."
    assert core1_feed["core_order"] == 1

    supp_feed = next(it for it in feed_items if it["id"] == "C-SUPP")
    assert "$\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$" in supp_feed["takeaway"]
    assert supp_feed["takeaway"].count("$") % 2 == 0
    assert not supp_feed["takeaway"].endswith("…")
    assert supp_feed["takeaway"] == long_stmt

    graph = svc.get_knowledge_graph()
    assert graph["counts"]["priority_counts"] == expected_prio_counts
    graph_ids = [n["id"] for n in graph["nodes"]]
    assert graph_ids[:2] == ["C-CORE-1", "C-CORE-2"]
    assert graph_ids[-1] == "C-ARCH"
    core1_graph = next(n for n in graph["nodes"] if n["id"] == "C-CORE-1")
    core2_graph = next(n for n in graph["nodes"] if n["id"] == "C-CORE-2")
    assert core1_graph["core_order"] == 1
    assert core2_graph["core_order"] == 2
    assert core2_graph["priority"] == "core"
    assert core2_graph["priority_rationale"] == "Main paper result for Fig. 2."
    assert "$\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$" in core2_graph["takeaway"]
    assert core2_graph["takeaway"].count("$") % 2 == 0
    assert not core2_graph["takeaway"].endswith("…")
    assert core2_graph["takeaway"] == long_stmt


@pytest.mark.unit
def test_physics_key_greek_acronym_guard_regime_values_and_backticks(tmp_path: Path) -> None:
    prose_and_acronym_keys = [
        ("psi_parameter", "Psi parameter"),
        ("PSI_parameter", "PSI parameter"),
        ("PSI_regime", "PSI regime"),
        ("PSI", "PSI"),
        ("ETA", "ETA"),
        ("DELTA", "DELTA"),
        ("chi_regime", "Chi regime"),
        ("alpha_model", "Alpha model"),
        ("delta_scheme", "Delta scheme"),
        ("gamma_coupling", "Gamma coupling"),
        ("lambda_method", "Lambda method"),
        ("kappa_framework", "Kappa framework"),
        ("beta_ratio", "Beta ratio"),
        ("sigma_metric", "Sigma metric"),
        ("tau_study", "Tau study"),
        ("omega_limit", "Omega limit"),
        ("phi_applications", "Phi applications"),
        ("theta_hamiltonian", "Theta hamiltonian"),
    ]
    for raw_key, expected in prose_and_acronym_keys:
        rendered = format_physics_key(raw_key)
        assert rendered == expected, f"format_physics_key({raw_key!r}) -> {rendered!r}, expected {expected!r}"
        assert "\\psi" not in rendered and "ψ" not in rendered and "$" not in rendered

    assert format_physics_key("g01_ghz") == format_physics_key("g_01_ghz") == "$g_{01}$ (GHz)"
    assert format_physics_key("J12_MHz") == "$J_{12}$ (MHz)"
    assert format_physics_key("H5") == "H5"
    assert format_physics_key("Phi_ext") == r"$\Phi_{\text{ext}}$"
    assert format_physics_key("chi_01_MHz") == r"$\chi_{01}$ (MHz)"
    assert format_physics_key("chi_01_2pi_MHz") == r"$\chi_{01}/2\pi$ (MHz)"
    assert (
        format_physics_key("chi_01_MHz", convention_labels={"chi_01_MHz": r"$\chi_{01}/2\pi$ (MHz)"})
        == r"$\chi_{01}/2\pi$ (MHz)"
    )
    assert format_physics_key("omega_r") == r"$\omega_r$"
    assert format_physics_key("alpha_MHz") == r"$\alpha$ (MHz)"
    assert format_physics_key("Delta_qr") == r"$\Delta_{\text{qr}}$"
    assert format_physics_key("Omega_d_over_f01") == r"$\Omega_d / f_{01}$"

    assert format_regime_value("incoherent_2pi_jumps") == "incoherent 2π jumps"
    assert format_regime_value("strong_coupling") == "strong coupling"
    assert format_regime_value("PSI_regime") == "PSI regime"
    assert format_regime_value("foo_bar.py") == "foo_bar.py"
    assert format_regime_value("runs/my_solver.h5") == "runs/my_solver.h5"
    assert format_regime_value(r"$2\pi$ phase slip") == r"$2\pi$ phase slip"
    assert format_regime_value({"min": 0.25}) == "≥ 0.25"

    backtick_stmt = (
        "Connectivity matrix verified in `desired-connectivity.tex` using `python -m evals.ui_hillclimb` "
        "across all flux bias points."
    )
    truncated = truncate_word_boundary(backtick_stmt, max_chars=74)
    assert "`desired-connectivity.tex`" in truncated
    assert truncated.count("`") % 2 == 0

    svc = WorkbenchService(tmp_path)
    svc.capture_claim(
        claim_id="C-PSI-01",
        title="PSI coupling stays perturbative in `desired-connectivity.tex`",
        summary=(
            "Measured in `desired-connectivity.tex` at $\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$ "
            "with $\\chi_{01}/2\\pi = -2.4$ MHz."
        ),
        statement=(
            "Measured in `desired-connectivity.tex` at $\\Phi_{\\mathrm{ext}} = 0.5\\Phi_0$ "
            "with $\\chi_{01}/2\\pi = -2.4$ MHz."
        ),
        status="proposed",
        regime={
            "psi_parameter": "incoherent_2pi_jumps",
            "PSI_regime": "foo_bar.py",
            "Phi_ext": 0.5,
            "chi_01_MHz": -2.4,
            "phase_jump": r"$2\pi$",
        },
    )
    graph = svc.get_knowledge_graph()
    node = graph["nodes"][0]
    assert node["regime_labels"]["psi_parameter"] == "Psi parameter"
    assert node["regime_labels"]["PSI_regime"] == "PSI regime"
    assert r"\Phi_{\text{ext}}" in node["regime_labels"]["Phi_ext"]
    assert r"\chi_{01}" in node["regime_labels"]["chi_01_MHz"]
    chips_joined = " | ".join(node["regime_chips"])
    assert "Psi parameter = incoherent 2π jumps" in chips_joined
    assert "PSI regime = foo_bar.py" in chips_joined
    assert r"Phase jump = $2\pi$" in chips_joined
    assert "\\psi" not in chips_joined and "ψ" not in chips_joined
    assert "`desired-connectivity.tex`" in node["takeaway"]


@pytest.mark.unit
def test_frontend_physics_format_and_mathtext_inline_code_rendering(tmp_path: Path) -> None:
    node_bin = shutil.which("node")
    esbuild_bin = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"
    if not node_bin or not esbuild_bin.is_file():
        pytest.skip("node and vscode-extension esbuild are required for frontend TS rendering checks")

    for panel_rel in (
        "ui/compute_panel.tsx",
        "ui/knowledge_panel.tsx",
        "ui/vscode_launcher.tsx",
        "ui/map_launcher.tsx",
        "ui/compute_launcher.tsx",
    ):
        panel_out = tmp_path / f"{Path(panel_rel).stem}.mjs"
        comp = subprocess.run(
            [
                str(esbuild_bin),
                str(WORKBENCH_DIR / panel_rel),
                "--bundle",
                "--format=esm",
                "--jsx=automatic",
                "--external:react",
                "--external:react-dom",
                "--external:@acpira/plugin-ui",
                f"--outfile={panel_out}",
            ],
            cwd=REPO_ROOT / "vscode-extension",
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        assert comp.returncode == 0, f"Acpira panel {panel_rel} failed to compile:\n{comp.stderr}"

    harness_tsx = tmp_path / "verify_frontend.tsx"
    harness_tsx.write_text(
        "\n".join(
            [
                "import React from 'react';",
                "import { renderToStaticMarkup } from 'react-dom/server';",
                f"import {{ humanizePhysicsKey, formatRegimeBadge, humanizeRegimeValue, formatNumber, formatInlineClaimQuote, formatInlineSectionQuote, formatInlineEdgeQuote }} from {json.dumps(str(REPO_ROOT / 'vscode-extension' / 'webview' / 'src' / 'physicsFormat.ts'))};",
                f"import {{ MathText as WebviewMathText, stripLatexToAccessibleText as webviewStrip }} from {json.dumps(str(REPO_ROOT / 'vscode-extension' / 'webview' / 'src' / 'components' / 'MathText.tsx'))};",
                f"import {{ MathText as AcpiraMathText, stripLatexToAccessibleText as acpiraStrip }} from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'shared' / 'math_text.tsx'))};",
                "const sample = 'See `desired-connectivity.tex` and `$HOME` / `$PATH` at $\\\\Phi_{\\\\mathrm{ext}} = 0.5\\\\Phi_0$ with `foo_bar.py` and $\\\\chi_{01}/2\\\\pi$ (MHz).';",
                "const mathWithTick = 'Quoted $\\\\text{`a\\'}$ beside `solver.py`.';",
                "const payload = {",
                "  keys: {",
                "    psi_parameter: humanizePhysicsKey('psi_parameter'),",
                "    PSI_parameter: humanizePhysicsKey('PSI_parameter'),",
                "    PSI_regime: humanizePhysicsKey('PSI_regime'),",
                "    PSI: humanizePhysicsKey('PSI'),",
                "    chi_regime: humanizePhysicsKey('chi_regime'),",
                "    alpha_model: humanizePhysicsKey('alpha_model'),",
                "    Phi_ext: humanizePhysicsKey('Phi_ext'),",
                "    chi_01_MHz: humanizePhysicsKey('chi_01_MHz'),",
                "    chi_01_2pi_MHz: humanizePhysicsKey('chi_01_2pi_MHz'),",
                "    omega_r: humanizePhysicsKey('omega_r'),",
                "    alpha_MHz: humanizePhysicsKey('alpha_MHz'),",
                "    Delta_qr: humanizePhysicsKey('Delta_qr'),",
                "  },",
                "  values: {",
                "    jumps: humanizeRegimeValue('incoherent_2pi_jumps'),",
                "    pyfile: humanizeRegimeValue('foo_bar.py'),",
                "    latex: humanizeRegimeValue('$2\\\\pi$ jumps'),",
                "    rangeObj: formatNumber({ min: 0.25 }),",
                "    badge: formatRegimeBadge('psi_parameter', 'incoherent_2pi_jumps'),",
                "  },",
                "  webviewHtml: renderToStaticMarkup(React.createElement(WebviewMathText, { text: sample })),",
                "  acpiraHtml: renderToStaticMarkup(React.createElement(AcpiraMathText, { text: sample })),",
                "  webviewTickHtml: renderToStaticMarkup(React.createElement(WebviewMathText, { text: mathWithTick })),",
                "  acpiraTickHtml: renderToStaticMarkup(React.createElement(AcpiraMathText, { text: mathWithTick })),",
                "  webviewPlainCodeHtml: renderToStaticMarkup(React.createElement(WebviewMathText, { text: 'Open `desired-connectivity.tex`.' })),",
                "  webviewAccessible: webviewStrip(sample),",
                "  acpiraAccessible: acpiraStrip(sample),",
                "  quotes: {",
                "    claimShort: formatInlineClaimQuote({ id: 'C-01', title: 'Fluxonium parity splitting' }),",
                "    claimLong: formatInlineClaimQuote({ id: 'C-02', title: 'Dispersive readout shift suppression across the half-flux sweet spot at $\\\\Phi_{\\\\mathrm{ext}} = 0.5\\\\Phi_0$' }),",
                "    claimBlank: formatInlineClaimQuote({ id: 'C-03', title: '' }),",
                "    claimSameAsId: formatInlineClaimQuote({ id: 'C-04', title: 'C-04' }),",
                "    section: formatInlineSectionQuote('Dispersive readout & Purcell decay', 2),",
                "    sectionLong: formatInlineSectionQuote('Very long section title covering superconducting qubit readout and calibration sweeps', 3),",
                "    edge: formatInlineEdgeQuote('C-01', 'C-02', 'supports'),",
                "    edgeNoRel: formatInlineEdgeQuote('C-01', 'C-02', ''),",
                "  },",
                "};",
                "console.log(JSON.stringify(payload));",
            ]
        ),
        encoding="utf-8",
    )
    bundle_cjs = tmp_path / "verify_frontend.cjs"
    node_env = {**os.environ, "NODE_PATH": str(REPO_ROOT / "vscode-extension" / "node_modules")}
    build = subprocess.run(
        [
            str(esbuild_bin),
            str(harness_tsx),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--jsx=automatic",
            "--target=node18",
            f"--outfile={bundle_cjs}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        env=node_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert build.returncode == 0, f"Frontend harness build failed:\n{build.stderr}"

    run = subprocess.run(
        [node_bin, str(bundle_cjs)],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert run.returncode == 0, f"Frontend harness run failed:\n{run.stderr}"
    data = json.loads(run.stdout.strip())

    assert data["keys"]["psi_parameter"] == "Psi parameter"
    assert data["keys"]["PSI_parameter"] == "PSI parameter"
    assert data["keys"]["PSI_regime"] == "PSI regime"
    assert data["keys"]["PSI"] == "PSI"
    assert data["keys"]["chi_regime"] == "Chi regime"
    assert data["keys"]["alpha_model"] == "Alpha model"
    assert r"\Phi_{\text{ext}}" in data["keys"]["Phi_ext"]
    assert data["keys"]["chi_01_MHz"] == r"$\chi_{01}$ (MHz)"
    assert data["keys"]["chi_01_2pi_MHz"] == r"$\chi_{01}/2\pi$ (MHz)"
    assert data["keys"]["omega_r"] == r"$\omega_r$"
    assert data["keys"]["alpha_MHz"] == r"$\alpha$ (MHz)"
    assert data["keys"]["Delta_qr"] == r"$\Delta_{\text{qr}}$"

    assert data["values"]["jumps"] == "incoherent 2π jumps"
    assert data["values"]["pyfile"] == "foo_bar.py"
    assert data["values"]["latex"] == r"$2\pi$ jumps"
    assert data["values"]["rangeObj"] == "≥ 0.25"
    assert data["values"]["badge"] == "Psi parameter = incoherent 2π jumps"

    for html_key in ("webviewHtml", "acpiraHtml"):
        html = data[html_key]
        assert 'class="wb-inline-code"' in html
        assert ">desired-connectivity.tex</code>" in html
        assert ">$HOME</code>" in html
        assert ">$PATH</code>" in html
        assert ">foo_bar.py</code>" in html
        assert "`" not in html
        assert 'data-math-rendered="true"' in html
        assert r"\Phi_{\mathrm{ext}}" not in re.sub(r"<annotation[^>]*>.*?</annotation>", "", html)

    for tick_key in ("webviewTickHtml", "acpiraTickHtml"):
        tick_html = data[tick_key]
        assert ">solver.py</code>" in tick_html
        assert 'data-math-rendered="true"' in tick_html

    quotes = data["quotes"]
    assert quotes["claimShort"] == "(Fluxonium parity splitting [C-01])"
    assert "\n" not in quotes["claimLong"]
    assert quotes["claimLong"].startswith("(")
    assert quotes["claimLong"].endswith("… [C-02])")
    assert len(quotes["claimLong"]) < 70
    assert quotes["claimBlank"] == "([C-03])"
    assert quotes["claimSameAsId"] == "([C-04])"
    assert quotes["section"] == "(§2: Dispersive readout & Purcell decay)"
    assert "\n" not in quotes["sectionLong"]
    assert quotes["sectionLong"].startswith("(§3: ")
    assert quotes["sectionLong"].endswith("…)")
    assert quotes["edge"] == "(C-01 → C-02, supports)"
    assert quotes["edgeNoRel"] == "(C-01 → C-02)"

    assert ">desired-connectivity.tex</code>" in data["webviewPlainCodeHtml"]
    assert 'data-math-rendered="true"' not in data["webviewPlainCodeHtml"]

    assert "`" not in data["webviewAccessible"]
    assert "desired-connectivity.tex" in data["webviewAccessible"]
    assert "`" not in data["acpiraAccessible"]
    assert "desired-connectivity.tex" in data["acpiraAccessible"]


@pytest.mark.unit
def test_acpira_workbench_launcher_renders_and_formats_tooltips(tmp_path: Path) -> None:
    node_bin = shutil.which("node")
    esbuild_bin = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"
    if not node_bin or not esbuild_bin.is_file():
        pytest.skip("node and vscode-extension esbuild are required for workbench_launcher behavior check")

    stub_pkg = tmp_path / "node_modules" / "@acpira" / "plugin-ui"
    stub_pkg.mkdir(parents=True)
    (stub_pkg / "package.json").write_text(
        json.dumps({"name": "@acpira/plugin-ui", "main": "index.js"}),
        encoding="utf-8",
    )
    (stub_pkg / "index.js").write_text(
        "const calls = [];\n"
        "exports.__calls = calls;\n"
        "exports.call = (method, params) => { calls.push({ method, params }); return Promise.resolve({}); };\n"
        "exports.useSession = () => ({ session: 's-1' });\n"
        "exports.useMessage = () => null;\n",
        encoding="utf-8",
    )

    runner_tsx = tmp_path / "verify_workbench_launcher.tsx"
    runner_tsx.write_text(
        "\n".join(
            [
                "import React from 'react';",
                "import { renderToStaticMarkup } from 'react-dom/server';",
                f"import WorkbenchLauncher, {{ parseWorkbenchOverview, getWorkbenchStatusTone, resolveWorkbenchView, formatWorkbenchTooltip }} from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'workbench_launcher.tsx'))};",
                "const html = renderToStaticMarkup(React.createElement(WorkbenchLauncher));",
                "const empty = parseWorkbenchOverview(null);",
                "const ready = parseWorkbenchOverview({ project_name: '  fluxonium-2026  ', claims_count: 5, stale_claims: 0, studies_count: 2, runs_count: 14, active_jobs_count: 0 });",
                "const warn = parseWorkbenchOverview({ claims_count: 5, stale_claims: 2, studies_count: 1, runs_count: 3, active_jobs_count: 0 });",
                "const active = parseWorkbenchOverview({ claims_count: 0, stale_claims: 0, studies_count: 2, runs_count: 6, active_jobs_count: 1 });",
                "console.log(JSON.stringify({",
                "  parsed: [empty, ready],",
                "  tones: [getWorkbenchStatusTone(empty), getWorkbenchStatusTone(ready), getWorkbenchStatusTone(warn), getWorkbenchStatusTone(active)],",
                "  views: [resolveWorkbenchView(empty), resolveWorkbenchView(ready), resolveWorkbenchView(active)],",
                "  tooltips: [formatWorkbenchTooltip(empty), formatWorkbenchTooltip(ready), formatWorkbenchTooltip(warn), formatWorkbenchTooltip(active)],",
                "  html,",
                "}));",
            ]
        ),
        encoding="utf-8",
    )

    bundle_cjs = tmp_path / "verify_workbench_launcher.cjs"
    node_path = os.pathsep.join(
        [str(tmp_path / "node_modules"), str(REPO_ROOT / "vscode-extension" / "node_modules")]
    )
    node_env = {**os.environ, "NODE_PATH": node_path}
    build = subprocess.run(
        [
            str(esbuild_bin),
            str(runner_tsx),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--jsx=automatic",
            "--target=node18",
            f"--outfile={bundle_cjs}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        env=node_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert build.returncode == 0, f"workbench_launcher test bundle failed:\n{build.stderr}"

    run = subprocess.run(
        [node_bin, str(bundle_cjs)],
        env=node_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert run.returncode == 0, f"workbench_launcher test run failed:\n{run.stderr}"
    payload = json.loads(run.stdout.strip())

    assert payload["parsed"][0] == {
        "projectName": None,
        "claimsCount": 0,
        "staleClaims": 0,
        "studiesCount": 0,
        "runsCount": 0,
        "activeJobsCount": 0,
    }
    assert payload["parsed"][1]["projectName"] == "fluxonium-2026"
    assert payload["tones"] == ["idle", "ready", "warn", "active"]
    assert payload["views"] == ["knowledge", "knowledge", "compute"]
    assert payload["tooltips"] == [
        "Open Lemmata Workbench",
        "Open fluxonium-2026 Workbench (5 claims, 2 studies)",
        "Open Lemmata Workbench (5 claims, 2 stale, 1 study)",
        "Open Lemmata Workbench (2 studies, 1 active job)",
    ]
    assert 'class="lemmata-workbench-launcher"' in payload["html"]
    assert payload["html"].count("<button") == 1
    assert ">Workbench</span>" in payload["html"]
    assert "overflow: hidden" in payload["html"]
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", payload["html"]) is None

    # Exercise click handler against stubbed @acpira/plugin-ui call()
    click_dir = tmp_path / "click_workbench"
    react_stub = click_dir / "node_modules" / "react"
    react_stub.mkdir(parents=True)
    (react_stub / "package.json").write_text(
        json.dumps({"name": "react", "main": "index.js"}),
        encoding="utf-8",
    )
    (react_stub / "index.js").write_text(
        "exports.Fragment = Symbol.for('react.fragment');\n"
        "exports.useState = (init) => [typeof init === 'function' ? init() : init, () => {}];\n"
        "exports.useRef = (init) => ({ current: init });\n"
        "exports.useEffect = () => {};\n"
        "exports.useCallback = (fn) => fn;\n",
        encoding="utf-8",
    )
    (react_stub / "jsx-runtime.js").write_text(
        "exports.Fragment = Symbol.for('react.fragment');\n"
        "exports.jsx = (type, props) => ({ type, props: props || {} });\n"
        "exports.jsxs = (type, props) => ({ type, props: props || {} });\n",
        encoding="utf-8",
    )
    click_runner = click_dir / "click_workbench.tsx"
    click_runner.write_text(
        "\n".join(
            [
                "import * as pluginUi from '@acpira/plugin-ui';",
                f"import WorkbenchLauncher from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'workbench_launcher.tsx'))};",
                "function collectButtons(node: any, out: any[] = []): any[] {",
                "  if (!node || typeof node !== 'object') return out;",
                "  if (Array.isArray(node)) { for (const n of node) collectButtons(n, out); return out; }",
                "  if (node.type === 'button') out.push(node);",
                "  if (node.props && node.props.children) collectButtons(node.props.children, out);",
                "  return out;",
                "}",
                "(async () => {",
                "  const tree = WorkbenchLauncher();",
                "  const buttons = collectButtons(tree);",
                "  buttons[0].props.onClick();",
                "  await Promise.resolve();",
                "  await Promise.resolve();",
                "  console.log(JSON.stringify({ buttonCount: buttons.length, calls: (pluginUi as any).__calls }));",
                "})();",
            ]
        ),
        encoding="utf-8",
    )
    click_bundle = click_dir / "click_workbench.cjs"
    click_node_path = os.pathsep.join(
        [str(click_dir / "node_modules"), str(tmp_path / "node_modules")]
    )
    click_env = {**os.environ, "NODE_PATH": click_node_path}
    click_build = subprocess.run(
        [
            str(esbuild_bin),
            str(click_runner),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--jsx=automatic",
            "--target=node18",
            f"--outfile={click_bundle}",
        ],
        cwd=click_dir,
        env=click_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert click_build.returncode == 0, f"workbench_launcher click bundle failed:\n{click_build.stderr}"
    click_run = subprocess.run(
        [node_bin, str(click_bundle)],
        env=click_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert click_run.returncode == 0, f"workbench_launcher click run failed:\n{click_run.stderr}"
    click_payload = json.loads(click_run.stdout.strip())
    assert click_payload["buttonCount"] == 1
    assert click_payload["calls"] == [
        {
            "method": "workbench.open_vscode",
            "params": {"session": "s-1", "view": "knowledge", "window": "main"},
        }
    ]


@pytest.mark.unit
def test_rpc_open_vscode_forwards_window_placement(tmp_path: Path) -> None:
    responses = _run_rpc_session(
        WORKBENCH_DIR,
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "rpc/workbench.open_vscode",
                "params": {"params": {"cwd": str(tmp_path), "view": "knowledge", "launch": False}, "from": "statusbar"},
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "rpc/workbench.open_vscode",
                "params": {
                    "params": {
                        "cwd": str(tmp_path),
                        "view": "knowledge",
                        "window": "new_window",
                        "launch": False,
                    },
                    "from": "statusbar",
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "rpc/workbench.open_vscode",
                "params": {
                    "params": {
                        "cwd": str(tmp_path),
                        "view": "compute",
                        "window": "standalone",
                        "launch": False,
                    },
                    "from": "statusbar",
                },
            },
            {"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": {}},
        ],
    )
    by_id = {r["id"]: r["result"] for r in responses}
    assert by_id[2]["window"] == "main"
    assert "window=main" in by_id[2]["uri"]
    assert by_id[3]["window"] == "new_window"
    assert "window=new_window" in by_id[3]["uri"]
    assert by_id[4]["view"] == "compute"
    assert by_id[4]["window"] == "new_window"
    assert "window=new_window" in by_id[4]["uri"]


@pytest.mark.unit
def test_rpc_open_vscode_and_overview_handle_remote_ssh_sessions() -> None:
    remote_cwd = "ssh://LabHost/srv/projects/oscillator-study"
    expected_authority = "ssh-remote+7b22686f73744e616d65223a224c6162486f7374227d"
    responses = _run_rpc_session(
        WORKBENCH_DIR,
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "event",
                "params": {
                    "type": "session.created",
                    "data": {"session": "ssh-sess-1", "cwd": remote_cwd},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "rpc/workbench.overview",
                "params": {"params": {"session": "ssh-sess-1"}, "from": "statusbar"},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "rpc/workbench.open_vscode",
                "params": {
                    "params": {"session": "ssh-sess-1", "view": "workspace", "launch": False},
                    "from": "statusbar",
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "rpc/workbench.open_vscode",
                "params": {
                    "params": {
                        "cwd": "ssh://lab-box/srv/sim",
                        "path": "run.py",
                        "line": 18,
                        "view": "knowledge",
                        "launch": False,
                    },
                    "from": "panel",
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "hook/prompt",
                "params": {
                    "session": "ssh-sess-1",
                    "cwd": remote_cwd,
                    "text": "check oscillator spectrum",
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "schedule/slurm-poll",
                "params": {"session": "ssh-sess-1"},
            },
            {"jsonrpc": "2.0", "id": 8, "method": "shutdown", "params": {}},
        ],
    )
    by_id = {r["id"]: r["result"] for r in responses}
    assert by_id[3]["project_name"] == "oscillator-study (LabHost)"
    assert by_id[3]["remote_host"] == "LabHost"
    assert by_id[3]["remote_path"] == "/srv/projects/oscillator-study"
    assert by_id[4]["ok"] is True
    assert by_id[4]["target_kind"] == "remote_folder"
    assert by_id[4]["target_source"] == "ssh_remote"
    assert by_id[4]["remote_host"] == "LabHost"
    assert by_id[4]["remote_authority"] == expected_authority
    assert (
        by_id[4]["uri"]
        == f"vscode-remote://{expected_authority}/srv/projects/oscillator-study"
    )
    assert by_id[5]["ok"] is True
    assert by_id[5]["path"] == "run.py"
    assert by_id[5]["remote_host"] == "lab-box"
    assert by_id[5]["uri"] == "vscode-remote://ssh-remote+lab-box/srv/sim/run.py"
    assert by_id[6] is None
    assert not (WORKBENCH_DIR / "ssh:").exists()
    assert by_id[7] == {"skipped": True, "reason": "remote_workspace"}


@pytest.mark.unit
def test_plugin_runtime_proposal_refresh_dismiss_apply_and_undo(tmp_path: Path) -> None:
    """Plugin runtime exposes kg.refresh_proposal and returns reversible change_id for proposal rulings."""
    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(id="C-03", title="Charge Sensitivity", statement="Initial C-03."),
        actor="agent",
    )
    eng.upsert_node(
        ClaimNode(id="H-02", title="Negligible ng", statement="Hypothesis."),
        actor="agent",
    )
    pr = eng.propose_refactor(
        "Link C-03 refutes H-02",
        "Connect refutation edge",
        [{"op": "add_edge", "source": "C-03", "target": "H-02", "kind": "refutes"}],
    )
    eng.upsert_node(
        eng.get_node("C-03").model_copy(update={"statement": "Updated C-03."}),  # type: ignore[union-attr]
        actor="agent",
    )

    def _call_plugin_rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
        responses = _run_rpc_session(
            WORKBENCH_DIR,
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": f"rpc/{method}",
                    "params": {"params": {"cwd": str(tmp_path), **params}, "from": "panel"},
                },
                {"jsonrpc": "2.0", "id": 3, "method": "shutdown", "params": {}},
            ],
        )
        by_id = {r["id"]: r["result"] for r in responses if "id" in r}
        res: dict[str, Any] = by_id[2]
        return res

    listed_pr = _call_plugin_rpc("kg.proposals", {})["proposals"][0]
    assert listed_pr["concurrency_conflict"] is True
    assert listed_pr["stale_claims"] == ["C-03"]
    assert "C-03" in listed_pr["stale_reason"]

    refreshed = _call_plugin_rpc("kg.refresh_proposal", {"proposal_id": pr.proposal_id})
    assert refreshed["status"] == "refreshed"
    assert refreshed["proposal"]["concurrency_conflict"] is False

    dismissed = _call_plugin_rpc("kg.dismiss_proposal", {"proposal_id": pr.proposal_id})
    dismiss_chg = dismissed["change_id"]
    assert dismissed["dismissed"] is True
    assert isinstance(dismiss_chg, str) and dismiss_chg

    reverted = _call_plugin_rpc("kg.revert_change", {"change_id": dismiss_chg})
    assert reverted["reverted_change_id"] == dismiss_chg

    applied = _call_plugin_rpc("kg.apply_proposal", {"proposal_id": pr.proposal_id})
    assert applied["applied_ids"] == ["C-03"]
    apply_chg = applied["change_id"]
    assert isinstance(apply_chg, str) and apply_chg
    assert any(
        e.source == "C-03" and e.target == "H-02" and e.kind == EdgeKind.REFUTES
        for e in eng.list_edges(node_id="C-03")
    )


@pytest.mark.unit
def test_live_session_stays_active_during_running_compute_revives_on_permission_and_merges_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sessions stay running across turn boundaries during active runs, revive on tool permission, and merge progress."""
    import importlib.util
    import os
    from datetime import UTC, datetime

    from lemmata_cli.view_server import dispatch_canvas_rpc
    from lemmata_core import ClaimKind, ClaimNode, RunCard, RunStatus
    from lemmata_kg import KnowledgeGraphEngine, list_active_work
    from lemmata_runs import LemmataRunStore

    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(id="C-03", kind=ClaimKind.NUMERIC, title="Floquet ionization benchmark"),
        actor="agent",
    )

    spec = importlib.util.spec_from_file_location("_test_rt_live_session", WORKBENCH_DIR / "runtime.py")
    assert spec is not None and spec.loader is not None
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)

    monkeypatch.setattr(rt.plugin, "engine_connected", False)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)

    # 1. Prompt starts session linked to C-03
    rt.on_prompt({"cwd": str(tmp_path), "session": "sess-trial4", "text": "Investigate [C-03]."})
    assert [a.id for a in list_active_work(tmp_path)] == ["sess-trial4"]

    # 2. Launch a tracked local run with live progress JSON
    store = LemmataRunStore(tmp_path)
    now_iso = datetime.now(UTC).isoformat(timespec="seconds")
    store.log_run(
        RunCard(
            run_id="run-live-99",
            name="stage2-floquet",
            status=RunStatus.RUNNING,
            claim_ids=["C-03"],
            started_at=now_iso,
        )
    )
    prog_dir = tmp_path / ".research" / "progress"
    prog_dir.mkdir(parents=True, exist_ok=True)
    (prog_dir / "run-live-99.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "run_id": "run-live-99",
                "state": "running",
                "completed": 2,
                "total": 5,
                "pct": 40.0,
                "stage": "Running fine zoom...",
                "elapsed_seconds": 37.2,
                "pid": os.getpid(),
                "exit_code": None,
                "started_at": now_iso,
                "updated_at": now_iso,
            }
        ),
        encoding="utf-8",
    )

    # 3. `activity.list` merges live progress dict onto the running run item and populates empty summary
    rpc_out = dispatch_canvas_rpc(tmp_path, "activity.list", {})
    by_id = {item["id"]: item for item in rpc_out["activities"]}
    assert "run:run-live-99" in by_id
    run_act = by_id["run:run-live-99"]
    assert run_act["summary"] == "Running fine zoom..."
    assert run_act["progress"]["pct"] == 40.0
    assert run_act["progress"]["current"] == 2
    assert run_act["progress"]["total"] == 5
    assert run_act["progress"]["stage"] == "Running fine zoom..."
    assert isinstance(run_act["progress"]["elapsed_s"], float)

    # 4. `on_turn_ended` firing while local compute is still running keeps session active!
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-trial4", "cwd": str(tmp_path)}})
    active_ids = {a.id for a in list_active_work(tmp_path)}
    assert "sess-trial4" in active_ids
    active_sessions = json.loads((tmp_path / ".research" / "active_sessions.json").read_text(encoding="utf-8"))
    assert "sess-trial4" in active_sessions["sessions"]

    # 5. Once the run completes, `on_turn_ended` marks the session done cleanly
    store.log_run(
        RunCard(
            run_id="run-live-99",
            name="stage2-floquet",
            status=RunStatus.SUCCESS,
            claim_ids=["C-03"],
            started_at=now_iso,
        )
    )
    (prog_dir / "run-live-99.json").unlink()
    rt.on_turn_ended({"type": "turn.ended", "data": {"session": "sess-trial4", "cwd": str(tmp_path)}})
    assert list_active_work(tmp_path) == []

    # 6. Tool execution after reactive wakeup (`on_permission`) revives session immediately!
    rt.on_permission(
        {
            "cwd": str(tmp_path),
            "session": "sess-trial4",
            "toolCall": {"name": "bash", "kind": "execute", "rawInput": {"command": "echo hi"}},
        }
    )
    revived = list_active_work(tmp_path)
    assert len(revived) == 1
    assert revived[0].id == "sess-trial4"
    assert revived[0].state == "running"
    active_sessions_after = json.loads(
        (tmp_path / ".research" / "active_sessions.json").read_text(encoding="utf-8")
    )
    assert "sess-trial4" in active_sessions_after["sessions"]


@pytest.mark.unit
def test_acpira_statusbar_launchers_collapse_to_icon_only_when_header_narrow(
    tmp_path: Path,
) -> None:
    """Verify all three Acpira statusbar launchers render compact icon-only buttons when the header is narrow."""
    node_bin = shutil.which("node")
    esbuild_bin = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"
    if not node_bin or not esbuild_bin.is_file():
        pytest.skip("node and vscode-extension esbuild are required for statusbar launcher checks")

    stub_pkg = tmp_path / "node_modules" / "@acpira" / "plugin-ui"
    stub_pkg.mkdir(parents=True)
    (stub_pkg / "package.json").write_text(
        json.dumps({"name": "@acpira/plugin-ui", "main": "index.js"}),
        encoding="utf-8",
    )
    (stub_pkg / "index.js").write_text(
        "exports.call = () => Promise.resolve({});\n"
        "exports.useSession = () => ({ session: 's-narrow' });\n"
        "exports.useMessage = () => null;\n",
        encoding="utf-8",
    )

    runner_tsx = tmp_path / "render_launchers.tsx"
    runner_tsx.write_text(
        "\n".join(
            [
                "import React from 'react';",
                "import { renderToStaticMarkup } from 'react-dom/server';",
                f"import VSCodeLauncher from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'vscode_launcher.tsx'))};",
                f"import MapLauncher from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'map_launcher.tsx'))};",
                f"import ComputeLauncher from {json.dumps(str(WORKBENCH_DIR / 'ui' / 'compute_launcher.tsx'))};",
                "console.log(JSON.stringify({",
                "  vscode: renderToStaticMarkup(React.createElement(VSCodeLauncher)),",
                "  map: renderToStaticMarkup(React.createElement(MapLauncher)),",
                "  compute: renderToStaticMarkup(React.createElement(ComputeLauncher)),",
                "}));",
            ]
        ),
        encoding="utf-8",
    )

    bundle_cjs = tmp_path / "render_launchers.cjs"
    node_path = os.pathsep.join(
        [str(tmp_path / "node_modules"), str(REPO_ROOT / "vscode-extension" / "node_modules")]
    )
    node_env = {**os.environ, "NODE_PATH": node_path}
    build = subprocess.run(
        [
            str(esbuild_bin),
            str(runner_tsx),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--jsx=automatic",
            "--target=node18",
            f"--outfile={bundle_cjs}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        env=node_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert build.returncode == 0, f"statusbar launcher bundle failed:\n{build.stderr}"
    run = subprocess.run(
        [node_bin, str(bundle_cjs)],
        env=node_env,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert run.returncode == 0, f"statusbar launcher render failed:\n{run.stderr}"
    rendered = json.loads(run.stdout.strip())

    for key, label in (
        ("vscode", "VS Code"),
        ("map", "Knowledge Map"),
        ("compute", "Compute Matrix"),
    ):
        html = rendered[key]
        assert f">{label}</span>" in html
        assert "@media (max-width: 56px)" in html
        assert ".lemmata-sb-label" in html
        assert re.search(r"#[0-9a-fA-F]{3,8}\b", html) is None

    # Exercise real browser container-query + iframe media-query geometry using Acpira's exact Header/Pieces DOM
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        pytest.skip("playwright is not available for browser geometry check")

    manifest = json.loads((WORKBENCH_DIR / "plugin.json").read_text(encoding="utf-8"))
    sb_widths = {
        u["id"]: (u["width"], u["height"])
        for u in manifest["contributes"]["ui"]
        if u["slot"] == "statusbar"
    }
    style_css = (WORKBENCH_DIR / "style.css").read_text(encoding="utf-8")

    def _iframe_doc(body_html: str, dot_tone: str | None = None) -> str:
        if dot_tone:
            body_html = body_html.replace(
                "</button>",
                f'<span class="lemmata-sb-dot" data-tone="{dot_tone}" aria-hidden="true"></span></button>',
            )
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<style>:root{--fg-1:#222;--fg-2:#555;--brand:#2563eb;--ok:#16a34a;--warn:#d97706;--r-sm:6px;--font:system-ui,sans-serif;}</style>"
            f"</head><body>{body_html}</body></html>"
        )

    pieces_spec = [
        ("lemmata/vscode-launcher", sb_widths["vscode-launcher"], _iframe_doc(rendered["vscode"])),
        ("lemmata/map-launcher", sb_widths["map-launcher"], _iframe_doc(rendered["map"], "warn")),
        ("lemmata/compute-launcher", sb_widths["compute-launcher"], _iframe_doc(rendered["compute"], "active")),
    ]

    host_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #fff; }}
  [data-sheet] {{ display: flex; flex-direction: column; width: 100%; }}
  [data-part="header"] {{
    display: flex;
    height: 40px;
    align-items: center;
    gap: 8px;
    padding: 0 16px;
    border-bottom: 1px solid #e5e7eb;
  }}
  .title-wrap {{ display: flex; min-width: 0; flex: 1; align-items: center; gap: 8px; }}
  .chat-title {{ min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; font-weight: 500; }}
  .proj-name {{ flex-shrink: 0; font-size: 13px; color: #666; white-space: nowrap; }}
  .actions {{ display: flex; flex-shrink: 0; align-items: center; gap: 2px; }}
  [data-plugin-slot="statusbar"] {{ display: flex; align-items: center; gap: 4px; margin-right: 4px; }}
  [data-plugin-piece] {{ position: relative; flex-shrink: 0; }}
  [data-plugin-piece] iframe {{ display: block; width: 100%; height: 100%; border: 0; }}
  .native-btn {{ width: 28px; height: 28px; flex-shrink: 0; border-radius: 6px; border: 0; background: transparent; }}
  {style_css}
</style>
</head>
<body>
  <div data-sheet>
    <div data-part="header">
      <span class="title-wrap">
        <span class="chat-title">Explore readout dispersive shift</span>
        <span class="proj-name">Auto Research</span>
      </span>
      <div class="actions">
        <div data-plugin-slot="statusbar">
          {''.join(
              f'<div data-plugin-piece="{pid}" style="width:{w}px;height:{h}px;">'
              f'<iframe title="{pid}"></iframe></div>'
              for pid, (w, h), _ in pieces_spec
          )}
        </div>
        <button class="native-btn" aria-label="Account"></button>
        <button class="native-btn" aria-label="More"></button>
      </div>
    </div>
  </div>
</body>
</html>"""

    chrome_bin = os.environ.get("LEMMATA_CHROME_BIN")
    mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if not chrome_bin and mac_chrome.is_file():
        chrome_bin = str(mac_chrome)

    try:
        with sync_playwright() as p:
            launch_kwargs: dict[str, Any] = {}
            if chrome_bin:
                launch_kwargs["executable_path"] = chrome_bin
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": 920, "height": 120})
            page.set_content(host_html)
            for idx, (_, _, srcdoc) in enumerate(pieces_spec):
                page.locator("iframe").nth(idx).evaluate(
                    "(el, doc) => { el.srcdoc = doc; }", srcdoc
                )
            page.wait_for_timeout(150)

            def _measure() -> dict[str, Any]:
                proj_box = page.locator(".proj-name").bounding_box()
                slot_box = page.locator('[data-plugin-slot="statusbar"]').bounding_box()
                items = []
                for idx, (pid, _, _) in enumerate(pieces_spec):
                    piece_box = page.locator(f'[data-plugin-piece="{pid}"]').bounding_box()
                    frame = page.frame_locator("iframe").nth(idx)
                    label_display = frame.locator(".lemmata-sb-label").evaluate(
                        "el => getComputedStyle(el).display"
                    )
                    icon_box = frame.locator(".lemmata-sb-icon").bounding_box()
                    dot_loc = frame.locator(".lemmata-sb-dot")
                    dot_box = dot_loc.bounding_box() if dot_loc.count() > 0 else None
                    items.append(
                        {
                            "id": pid,
                            "piece": piece_box,
                            "label_display": label_display,
                            "icon": icon_box,
                            "dot": dot_box,
                        }
                    )
                return {"proj": proj_box, "slot": slot_box, "items": items}

            wide = _measure()
            assert [round(it["piece"]["width"]) for it in wide["items"]] == [
                sb_widths["vscode-launcher"][0],
                sb_widths["map-launcher"][0],
                sb_widths["compute-launcher"][0],
            ]
            assert all(it["label_display"] != "none" for it in wide["items"])
            assert wide["proj"]["x"] + wide["proj"]["width"] < wide["slot"]["x"]

            # Narrow header (459 px matches the crowded top-bar screenshot width)
            page.set_viewport_size({"width": 459, "height": 120})
            page.wait_for_timeout(100)
            narrow = _measure()
            assert [round(it["piece"]["width"]) for it in narrow["items"]] == [28, 28, 28]
            assert all(it["label_display"] == "none" for it in narrow["items"])
            assert narrow["proj"]["x"] + narrow["proj"]["width"] < narrow["slot"]["x"]
            for it in narrow["items"]:
                assert it["icon"] is not None
                assert round(it["icon"]["width"]) == 15
                assert round(it["icon"]["height"]) == 15
                if it["dot"] is not None:
                    # Corner status dot stays inside the 28x26 button without overlapping the centered icon
                    assert it["dot"]["x"] >= it["icon"]["x"] + it["icon"]["width"] - 0.5
                    assert it["dot"]["x"] + it["dot"]["width"] <= it["piece"]["x"] + it["piece"]["width"]
            browser.close()
    except Exception as exc:
        if "Executable doesn't exist" in str(exc):
            pytest.skip(f"playwright chromium binary not installed: {exc}")
        raise
