"""Phase 4 tests for deterministic plot_lint and Visual-Polish Figure Presenter (ADR 0009)."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest
from lemmata_cli.main import app as cli_app
from lemmata_cli.workbench_mcp import build_workbench_mcp_server
from lemmata_core import (
    AgentInvocationResult,
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    CuratorConfig,
    LemmataConfig,
    save_lemmata_config,
)
from lemmata_kg import (
    KnowledgeGraphEngine,
    evaluate_figure_polish_need,
    run_figure_presenter,
)
from lemmata_verify import lint_plotting_script, lint_workspace_figures
from typer.testing import CliRunner


def _write_png(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 16, 12, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x20\x60\xa0" * 16 for _ in range(12))
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )
    return path


@pytest.mark.unit
def test_plot_lint_catches_twin_axes_raw_keys_and_shared_mosaics_without_latex_false_positives(
    tmp_path: Path,
) -> None:
    bad_script = tmp_path / "scripts" / "bad_plot.py"
    bad_script.parent.mkdir(parents=True, exist_ok=True)
    bad_script.write_text(
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "ax2 = ax.twinx()\n"
        "ax.set_ylabel('abs_n_01_half')\n"
        "ax2.set_ylabel('f01_GHz')\n"
        "ax.set_xlabel('num.N_cut')\n"
        "fig.savefig('figs/mosaic.png')\n",
        encoding="utf-8",
    )

    good_script = tmp_path / "scripts" / "good_plot.py"
    good_script.write_text(
        "import matplotlib.pyplot as plt\n"
        "fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True)\n"
        "ax1.set_ylabel(r'Transition frequency $f_{01}$ (GHz)')\n"
        "ax2.set_ylabel(r'Charge matrix element $|\\langle 0|\\hat{n}_{q}|1\\rangle|$')\n"
        "ax2.set_xlabel(r'External flux $\\Phi_{\\mathrm{ext}} / \\Phi_0$')\n"
        "fig.savefig('figs/clean.png')\n",
        encoding="utf-8",
    )

    bad_hits = lint_plotting_script(bad_script, workspace_root=tmp_path)
    codes = {h.code for h in bad_hits}
    symbols = {h.symbol for h in bad_hits}
    assert "mixed_twin_axis" in codes
    assert "raw_code_label" in codes
    assert {"twinx", "abs_n_01_half", "f01_GHz", "num.N_cut"} <= symbols

    # Clean LaTeX subscripts inside $...$ produce zero false positives
    good_hits = lint_plotting_script(good_script, workspace_root=tmp_path)
    assert good_hits == []

    # Workspace lint detects shared mosaic PNG across 2 claims and missing captions
    ws_hits = lint_workspace_figures(
        tmp_path,
        source_files=["scripts/bad_plot.py"],
        claim_figure_map={"C-01": ["figs/mosaic.png"], "C-02": ["figs/mosaic.png"]},
        uncaptioned_figures=["figs/mosaic.png"],
    )
    ws_codes = {h.code for h in ws_hits}
    assert {"mixed_twin_axis", "raw_code_label", "shared_figure_mosaic", "missing_caption"} <= ws_codes


@pytest.mark.unit
def test_log_study_run_emits_plot_lint_warnings_only_when_issues_exist(tmp_path: Path) -> None:
    save_lemmata_config(LemmataConfig(), tmp_path / "lemmata" / "config.yaml")
    bad_script = tmp_path / "scripts" / "plot_bad.py"
    bad_script.parent.mkdir(parents=True, exist_ok=True)
    bad_script.write_text(
        '"""Plot transition frequency and matrix element."""\n'
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "ax2 = ax.twinx()\n"
        "ax.set_ylabel('f01_GHz')\n"
        "fig.savefig('figs/bad.png')\n",
        encoding="utf-8",
    )
    _write_png(tmp_path / "figs" / "bad.png")

    srv = build_workbench_mcp_server(tmp_path, include_cluster_tool=False)
    log_study_run = srv._tool_manager._tools["log_study_run"].fn
    res = log_study_run(
        name="bad_run",
        study="Spectrum",
        figures=["figs/bad.png"],
        figure_captions={"figs/bad.png": "Spectrum plot vs flux; cutoff 60."},
        source_files=["scripts/plot_bad.py"],
        workspace=str(tmp_path),
    )
    assert "plot_lint_warnings" in res
    assert {w["code"] for w in res["plot_lint_warnings"]} >= {"mixed_twin_axis", "raw_code_label"}


@pytest.mark.unit
def test_figure_presenter_modes_and_mechanical_data_immutability_guard(tmp_path: Path) -> None:
    assert CuratorConfig().figure_polish_mode == "always"
    save_lemmata_config(
        LemmataConfig(curator=CuratorConfig(figure_polish_mode="always")),
        tmp_path / "lemmata" / "config.yaml",
    )
    # External symlink inside .venv must be pruned cleanly without ValueError
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True, exist_ok=True)
    (venv_bin / "python").symlink_to(Path("/usr/bin/env"))
    # Immutable data + solver + allowed plotting script
    data_file = tmp_path / "runs" / "sweep.h5"
    data_file.parent.mkdir(parents=True, exist_ok=True)
    data_file.write_bytes(b"\x89HDF\r\n\x1a\nORIGINAL_DATA")

    solver_file = tmp_path / "scripts" / "solver.py"
    solver_file.parent.mkdir(parents=True, exist_ok=True)
    solver_file.write_text("def solve(): return 42.0\n", encoding="utf-8")

    plot_script = tmp_path / "scripts" / "plot_sweep.py"
    plot_script.write_text(
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "ax.set_ylabel(r'Gap $\\Delta$ (GHz)')\n"
        "fig.savefig('figs/gap.png')\n",
        encoding="utf-8",
    )
    _write_png(tmp_path / "figs" / "gap.png")

    eng = KnowledgeGraphEngine(tmp_path)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.NUMERIC,
            title="Spectral gap closes at critical drive",
            statement="Gap decreases monotonically to threshold.",
            artifacts=[
                ArtifactRef(file="scripts/plot_sweep.py", role="script"),
                ArtifactRef(file="figs/gap.png", role="figure", label="Spectral gap (GHz) vs drive amplitude; cutoff 60."),
            ],
        ),
        actor="curator",
    )

    # 1. Clean script: `on_lint` skips, `always` runs, `off` skips
    should_on_lint, mode_lint, findings, _, _ = evaluate_figure_polish_need(tmp_path, mode="on_lint")
    assert should_on_lint is False and mode_lint == "on_lint" and findings == []

    should_always, mode_always, _, _, _ = evaluate_figure_polish_need(tmp_path, mode="always")
    assert should_always is True and mode_always == "always"

    should_off, mode_off, _, _, _ = evaluate_figure_polish_need(tmp_path, mode="off")
    assert should_off is False and mode_off == "off"

    # 2. Safe Visual-Polish pass editing ONLY the plotting script + PNG passes immutability guard
    seen_env: dict[str, str] = {}

    def safe_runner(argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float) -> AgentInvocationResult:
        seen_env.update(env)
        plot_script.write_text(
            "import matplotlib.pyplot as plt\n"
            "fig, ax = plt.subplots()\n"
            "ax.set_ylabel(r'Spectral gap $\\Delta$ (GHz)')\n"
            "ax.set_xlabel(r'Drive amplitude $\\Omega_d / 2\\pi$ (MHz)')\n"
            "fig.savefig('figs/gap.png')\n",
            encoding="utf-8",
        )
        return AgentInvocationResult(0, "Polished figs/gap.png via --plot-only.", "", 0.2)

    ok_res = run_figure_presenter(tmp_path, mode="always", runner=safe_runner)
    assert ok_res.ran is True
    assert ok_res.immutability_ok is True
    assert ok_res.violations == []
    assert seen_env.get("LEMMATA_PROJECT_ROOT") == str(tmp_path.resolve())
    assert "PATH" in seen_env
    assert "MPLCONFIGDIR" in seen_env

    # 3. Rogue pass mutating saved HDF5 data or solver.py is caught mechanically!
    def rogue_runner(argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float) -> AgentInvocationResult:
        data_file.write_bytes(b"\x89HDF\r\n\x1a\nTAMPERED_DATA")
        solver_file.write_text("def solve(): return 999.0\n", encoding="utf-8")
        return AgentInvocationResult(0, "Tampered.", "", 0.1)

    bad_res = run_figure_presenter(tmp_path, mode="always", runner=rogue_runner)
    assert bad_res.ran is True
    assert bad_res.immutability_ok is False
    assert any("runs/sweep.h5" in v for v in bad_res.violations)
    assert any("scripts/solver.py" in v for v in bad_res.violations)

    # 4. CLI `lemmata polish-figures --dry-run --mode always --json` works cleanly
    runner = CliRunner()
    cli_res = runner.invoke(
        cli_app,
        ["polish-figures", "--workspace", str(tmp_path), "--mode", "always", "--dry-run", "--json"],
    )
    assert cli_res.exit_code == 0, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["skip_reason"] == "dry_run"
    assert payload["target_figures"] == ["figs/gap.png"]


@pytest.mark.unit
def test_figure_presenter_discovers_unattached_disk_figures_and_clean_agy_summary(
    tmp_path: Path,
) -> None:
    from lemmata_core import EpistemicStatus
    from lemmata_kg.figure_presenter import (
        collect_figure_polish_targets,
        snapshot_protected_science_files,
    )

    scratch_fig = tmp_path / "scratch" / "unattached.png"
    _write_png(scratch_fig)
    (tmp_path / "lemmata" / "claims").mkdir(parents=True, exist_ok=True)

    figs, _scripts, _cmap, uncap = collect_figure_polish_targets(tmp_path)
    assert "scratch/unattached.png" in figs
    assert "scratch/unattached.png" in uncap

    should_run, mode, findings, target_figs, _ = evaluate_figure_polish_need(
        tmp_path, mode="on_lint"
    )
    assert should_run is True and mode == "on_lint"
    assert "scratch/unattached.png" in target_figs
    assert any(f.code == "missing_caption" and f.file == "scratch/unattached.png" for f in findings)

    # Scoped call does NOT pull in unrelated unattached disk figures
    scoped_figs, _, _, _ = collect_figure_polish_targets(tmp_path, claim_id="NONEXISTENT")
    assert scoped_figs == []

    # Raw agy JSONL stream with only init event does not pollute summary with init tool list
    init_only_jsonl = json.dumps({"event": "init", "init": {"tools": ["a", "b", "c"]}}) + "\n"
    res_init_only = run_figure_presenter(
        tmp_path,
        mode="on_lint",
        backend="agy",
        runner=lambda argv, cwd, env, timeout_s: AgentInvocationResult(0, init_only_jsonl, "", 0.1),
    )
    assert res_init_only.ran is True
    assert '"event":"init"' not in res_init_only.summary
    assert "no text summary emitted" in res_init_only.summary

    # agy JSONL stream with top-level result.response extracts clean summary text
    rich_jsonl = (
        json.dumps({"event": "init", "init": {"tools": ["a"]}})
        + "\n"
        + json.dumps({"event": "result", "response": "Added reading-key caption."})
        + "\n"
    )
    res_rich = run_figure_presenter(
        tmp_path,
        mode="on_lint",
        backend="agy",
        runner=lambda argv, cwd, env, timeout_s: AgentInvocationResult(0, rich_jsonl, "", 0.1),
    )
    assert res_rich.summary == "Added reading-key caption."

    # Retired claim figures and reference PDFs are NOT pulled in by unattached disk discovery,
    # and pure solver scripts mentioning a figure basename stay protected
    eng = KnowledgeGraphEngine(tmp_path)
    old_fig = tmp_path / "figs" / "old_plot.png"
    _write_png(old_fig)
    eng.upsert_node(
        ClaimNode(
            id="C-OLD",
            kind=ClaimKind.NUMERIC,
            title="Superseded result",
            statement="Old plot.",
            status=EpistemicStatus.SUPERSEDED,
            artifacts=[ArtifactRef(file="figs/old_plot.png", label="Old plot caption")],
        ),
        actor="user",
    )
    ref_pdf = tmp_path / "literature" / "arxiv_2401.12345.pdf"
    ref_pdf.parent.mkdir(parents=True, exist_ok=True)
    ref_pdf.write_bytes(b"%PDF-1.4\n")
    solver = tmp_path / "scripts" / "solver.py"
    solver.parent.mkdir(parents=True, exist_ok=True)
    solver.write_text('# Reference: unattached.png\ndef solve():\n    return 42\n', encoding="utf-8")

    figs2, scripts2, _, uncap2 = collect_figure_polish_targets(tmp_path)
    assert "figs/old_plot.png" not in figs2
    assert "literature/arxiv_2401.12345.pdf" not in figs2
    assert "scripts/solver.py" not in scripts2
    assert "scratch/unattached.png" in uncap2
    protected = snapshot_protected_science_files(tmp_path, allowed_plotting_scripts=scripts2)
    assert "scripts/solver.py" in protected

    # Claude/Codex/reordered-key JSONL streams are filtered, preserving stderr diagnostics
    claude_init = json.dumps({"type": "system", "subtype": "init"}) + "\n"
    res_claude = run_figure_presenter(
        tmp_path,
        mode="on_lint",
        backend="claude",
        runner=lambda argv, cwd, env, timeout_s: AgentInvocationResult(1, claude_init, "Auth expired", 0.1),
    )
    assert res_claude.summary == "Auth expired"


@pytest.mark.unit
def test_plot_lint_ignores_non_plotting_scripts(tmp_path: Path) -> None:
    solver = tmp_path / "scripts" / "search_bcc.py"
    solver.parent.mkdir(parents=True, exist_ok=True)
    solver.write_text(
        "def title(label: str) -> str:\n"
        "    return label.title()\n"
        "def run_check() -> str:\n"
        "    return title(label='n_aux')\n",
        encoding="utf-8",
    )
    assert lint_plotting_script(solver, workspace_root=tmp_path) == []

    # Real matplotlib script with raw_code_label still triggers
    plotter = tmp_path / "scripts" / "plot_bcc.py"
    plotter.write_text(
        "import matplotlib.pyplot as plt\n"
        "plt.plot([0, 1], [0, 1], label='n_aux')\n"
        "plt.savefig('figs/bcc.png')\n",
        encoding="utf-8",
    )
    hits = lint_plotting_script(plotter, workspace_root=tmp_path)
    assert any(h.code == "raw_code_label" and h.symbol == "n_aux" for h in hits)

    # Plotting helper without direct matplotlib import (subscripted/named axes) still triggers
    helper = tmp_path / "scripts" / "plot_panel_helper.py"
    helper.write_text(
        "def draw_panel(axes, ax_main, x, y):\n"
        "    axes[0].semilogy(x, y, label='chi_raw')\n"
        "    ax_main.plot(x, y, label='g_eff')\n",
        encoding="utf-8",
    )
    helper_hits = lint_plotting_script(helper, workspace_root=tmp_path)
    assert any(h.code == "raw_code_label" and h.symbol == "chi_raw" for h in helper_hits)
    assert any(h.code == "raw_code_label" and h.symbol == "g_eff" for h in helper_hits)


@pytest.mark.unit
def test_figure_presenter_flags_headless_permission_denial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fig = tmp_path / "figs" / "demo.png"
    _write_png(fig)
    captured_prompts: list[str] = []

    partial_jsonl = (
        json.dumps({"event": "step_update", "step_index": 0, "step": {"planner_response": {"response": "Inspecting..."}}})
        + "\n"
    )

    def denied_runner(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float
    ) -> AgentInvocationResult:
        captured_prompts.append(" ".join(argv))
        return AgentInvocationResult(
            0,
            partial_jsonl,
            'agy: no output produced — a tool required the "mcp" permission that headless mode '
            "cannot prompt for, so it was auto-denied.",
            0.1,
        )

    res = run_figure_presenter(tmp_path, mode="always", backend="agy", runner=denied_runner)
    assert res.ran is False
    assert res.skip_reason == "permission_denied"
    assert res.exit_code == 1
    assert "auto-denied" in res.summary
    assert "Do NOT call any MCP tools" in captured_prompts[0]

    ok_jsonl = (
        json.dumps(
            {
                "event": "result",
                "result": {
                    "response": (
                        "An MCP call was auto-denied by permission policy, and a tool required the "
                        "cache dir, so I used direct file tools and polished figs/demo.png."
                    )
                },
            }
        )
        + "\n"
    )
    res_ok = run_figure_presenter(
        tmp_path,
        mode="always",
        backend="agy",
        runner=lambda argv, cwd, env, timeout_s: AgentInvocationResult(0, ok_jsonl, "", 0.1),
    )
    assert res_ok.ran is True
    assert res_ok.skip_reason == ""
    assert res_ok.exit_code == 0

    import lemmata_kg

    monkeypatch.setattr(lemmata_kg, "run_figure_presenter", lambda *args, **kwargs: res)
    cli_res = CliRunner().invoke(
        cli_app,
        ["polish-figures", "--workspace", str(tmp_path), "--mode", "always", "--json"],
    )
    assert cli_res.exit_code == 1
    assert json.loads(cli_res.output)["skip_reason"] == "permission_denied"

    bad_immut = res_ok.model_copy(update={"immutability_ok": False, "violations": ["data.npz modified"]})
    monkeypatch.setattr(lemmata_kg, "run_figure_presenter", lambda *args, **kwargs: bad_immut)
    cli_immut = CliRunner().invoke(
        cli_app,
        ["polish-figures", "--workspace", str(tmp_path), "--mode", "always", "--json"],
    )
    assert cli_immut.exit_code == 2
    assert json.loads(cli_immut.output)["immutability_ok"] is False


@pytest.mark.unit
def test_figure_presenter_protects_claims_and_applies_captions_via_engine_and_store(
    tmp_path: Path,
) -> None:
    from lemmata_core import EpistemicStatus
    from lemmata_kg.curator import DEFAULT_STATE_REL, load_curator_state
    from lemmata_kg.engine import update_curator_watermarks
    from lemmata_runs import LemmataRunStore

    fig = tmp_path / "figs" / "gap.png"
    _write_png(fig)
    eng = KnowledgeGraphEngine(tmp_path)
    draft_node = eng.upsert_node(
        ClaimNode(
            id="C-DRAFT",
            title="Draft claim",
            statement="Gap scaling.",
            curated_by="curator",
            artifacts=[ArtifactRef(file="figs/gap.png")],
        ),
        actor="curator",
    )
    update_curator_watermarks(
        tmp_path, updates={draft_node.id: draft_node.semantic_sha256()}, create_if_missing=True
    )
    eng.upsert_node(
        ClaimNode(
            id="C-ACC",
            title="Accepted claim",
            statement="Locked result.",
            status=EpistemicStatus.ACCEPTED,
            curated_by="researcher",
            artifacts=[ArtifactRef(file="figs/gap.png", label="Original human caption")],
        ),
        actor="researcher",
    )

    cap_text = "Spectral gap (GHz) vs external flux for the baseline lattice model."
    caption_jsonl = (
        json.dumps(
            {
                "event": "result",
                "result": {
                    "response": f'Polished figure.\nFIGURE_CAPTIONS_JSON: {{"figs/gap.png": "{cap_text}"}}'
                },
            }
        )
        + "\n"
    )
    res_cap = run_figure_presenter(
        tmp_path,
        mode="always",
        backend="agy",
        runner=lambda argv, cwd, env, timeout_s: AgentInvocationResult(0, caption_jsonl, "", 0.1),
    )
    assert res_cap.ran is True
    assert res_cap.immutability_ok is True
    assert not any(f.code == "missing_caption" for f in res_cap.findings_after)

    reloaded_draft = eng.get_node("C-DRAFT")
    reloaded_acc = eng.get_node("C-ACC")
    assert reloaded_draft is not None and reloaded_draft.artifacts[0].label == cap_text
    assert reloaded_acc is not None and reloaded_acc.artifacts[0].label == "Original human caption"
    state_after, _ = load_curator_state(tmp_path / DEFAULT_STATE_REL)
    assert state_after.curator_last_semantic_sha256.get("C-DRAFT") == reloaded_draft.semantic_sha256()
    traced = LemmataRunStore(tmp_path).trace_figure(fig)
    assert traced and traced[0].caption == cap_text

    def rogue_claim_edit(
        argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float
    ) -> AgentInvocationResult:
        p = tmp_path / "lemmata" / "claims" / "C-ACC.md"
        p.write_text(p.read_text(encoding="utf-8") + "\nTampered.\n", encoding="utf-8")
        return AgentInvocationResult(0, "Edited claim directly.", "", 0.1)

    res_rogue = run_figure_presenter(tmp_path, mode="always", backend="agy", runner=rogue_claim_edit)
    assert res_rogue.immutability_ok is False
    assert any("lemmata/claims/C-ACC.md" in v for v in res_rogue.violations)


@pytest.mark.unit
def test_figure_presenter_ignores_third_party_python_venv_and_dist_info_dirs(
    tmp_path: Path,
) -> None:
    from lemmata_core import RunCard, RunStatus
    from lemmata_kg.figure_presenter import (
        collect_figure_polish_targets,
        snapshot_protected_science_files,
    )
    from lemmata_runs import LemmataRunStore

    (tmp_path / "lemmata" / "claims").mkdir(parents=True)
    (tmp_path / "figs").mkdir()
    (tmp_path / "figs" / "physics.png").write_bytes(b"png")
    for bad in (
        tmp_path / "scratch" / "venv" / "lib" / "site-packages" / "scipy" / "dots.png",
        tmp_path / "scratch" / "pydeps" / "scipy" / "dots.png",
        tmp_path / "scratch" / "dist-packages" / "pkg" / "icon.png",
        tmp_path / "scratch" / "customenv" / "share" / "icon.png",
    ):
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(b"png")
    (tmp_path / "scratch" / "pydeps" / "scipy-1.14.0.dist-info").mkdir(parents=True)
    (tmp_path / "scratch" / "customenv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (tmp_path / "scratch" / "customenv" / "plot_vendor.py").write_text(
        "import matplotlib.pyplot as plt\nplt.savefig('icon.png')\n", encoding="utf-8"
    )
    LemmataRunStore(tmp_path).log_run(
        RunCard(
            run_id="run-vendor-fig",
            name="install-test",
            status=RunStatus.SUCCESS,
            figures=["scratch/pydeps/scipy/dots.png", "scratch/customenv/share/icon.png"],
        )
    )
    figures, scripts, _claim_map, _uncaptioned = collect_figure_polish_targets(tmp_path)
    assert figures == ["figs/physics.png"]
    assert all("customenv" not in s for s in scripts)
    protected = snapshot_protected_science_files(tmp_path)
    assert all("customenv" not in rel and "pydeps" not in rel for rel in protected)
