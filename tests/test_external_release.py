from __future__ import annotations

import importlib.util
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

import httpx
import pytest
from lemmata_cli import run_doctor
from lemmata_cli.scaffolder import init_physics_project
from lemmata_cli.view_server import create_view_server, resolve_workspace_file
from lemmata_cli.workbench_service import WorkbenchService, format_physics_key
from lemmata_core import ClusterJobSpec, ConventionLock, save_conventions
from lemmata_core.conventions import superconducting_qubit_conventions
from lemmata_gc import ReferenceAwareSweeper
from lemmata_hpc import CommandResult, SlurmMcpFallbackAdapter, SrunxHpcAdapter, validate_ssh_target
from lemmata_kg.synthesizer import build_agent_command
from lemmata_verify import ZoteroArxivAdapter
from lemmata_verify.mcp_server import check_conventions

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.unit
def test_general_physics_check_conventions_has_no_scqubits_false_positives(tmp_path: Path) -> None:
    save_conventions(ConventionLock(hbar="1", energy_unit="eV", time_unit="s"), tmp_path / "conventions.yaml")
    solver = tmp_path / "susceptibility.py"
    solver.write_text(
        "# ASSERT_CONVENTION(hbar == 1)\n"
        "chi = [0.1, 0.2]\n"
        "chi_1, chi_2 = 0.3, 0.4\n"
        "total = chi[0] + chi_1 + chi_2\n",
        encoding="utf-8",
    )

    res = check_conventions(["susceptibility.py"], workspace_root=str(tmp_path))
    assert res["passed"] is True
    assert res["scqubits_pitfalls"] == []

    save_conventions(superconducting_qubit_conventions(), tmp_path / "conventions.yaml")
    res_qubit = check_conventions(["susceptibility.py"], workspace_root=str(tmp_path))
    assert res_qubit["passed"] is False
    assert len(res_qubit["scqubits_pitfalls"]) >= 1


@pytest.mark.unit
def test_physics_key_formatter_does_not_corrupt_general_half_or_zero_keys() -> None:
    for key in ("t_half", "spin_half", "energy_zero", "width_half"):
        label = format_physics_key(key)
        assert "half-flux" not in label.lower()
        assert "Phi" not in label
    assert "half-flux" in format_physics_key("f01_half_flux_GHz").lower()


@pytest.mark.unit
def test_clean_home_doctor_has_no_personal_ssh_warnings_or_red_zotero(tmp_path: Path) -> None:
    checks = run_doctor(
        acpira_home=tmp_path / ".acpira",
        ssh_config_path=tmp_path / "nonexistent_ssh_config",
        zotero_db_path=tmp_path / "nonexistent_zotero.sqlite",
        vscode_extensions_dir=tmp_path / "nonexistent_vscode",
    )
    ssh_checks = [c for c in checks if c.category == "ssh"]
    assert ssh_checks == []
    zot = next(c for c in checks if c.name == "Zotero SQLite")
    assert zot.status == "warn"


@pytest.mark.unit
def test_init_general_default_and_superconducting_qubit_opt_in(tmp_path: Path) -> None:
    gen_dir = tmp_path / "condensed-matter"
    init_physics_project(gen_dir, init_git=False)
    gen_conv = (gen_dir / "conventions.yaml").read_text(encoding="utf-8")
    assert "scqubits_relative_to_ground_zero" not in gen_conv
    assert "energy_unit: eV" in gen_conv

    qubit_dir = tmp_path / "qubit-project"
    init_physics_project(qubit_dir, domain="superconducting-qubits", init_git=False)
    qubit_conv = (qubit_dir / "conventions.yaml").read_text(encoding="utf-8")
    assert "chi_convention: scqubits_relative_to_ground_zero" in qubit_conv


@pytest.mark.unit
def test_ssh_option_injection_blocked_across_hpc_and_workbench(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unsafe SSH target"):
        validate_ssh_target("-oProxyCommand=id")
    with pytest.raises(ValueError, match="Unsafe SSH target"):
        validate_ssh_target("host;rm -rf /")

    seen_argv: list[list[str]] = []

    def runner(argv: Sequence[str], timeout: int = 10) -> CommandResult:
        seen_argv.append(list(argv))
        return CommandResult(returncode=0, stdout="", stderr="")

    adapter = SrunxHpcAdapter(tmp_path, runner=runner)
    with pytest.raises(ValueError, match="Unsafe SSH target"):
        adapter.status(["12345"], cluster="-oProxyCommand=id")
    assert seen_argv == []

    adapter.status(["12345"], cluster="my-cluster")
    assert "--" in seen_argv[0]
    assert seen_argv[0][seen_argv[0].index("--") + 1] == "my-cluster"

    fallback = SlurmMcpFallbackAdapter(tmp_path, runner=runner)
    with pytest.raises(ValueError, match="Unsafe SSH target"):
        fallback.check_control_master("-oProxyCommand=id")


@pytest.mark.unit
def test_view_server_csp_sandbox_sensitive_files_host_rebinding_and_remote_gate(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text("<html><script>alert(1)</script></html>", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=123\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")

    assert resolve_workspace_file(tmp_path, ".env") is None
    assert resolve_workspace_file(tmp_path, ".git/config") is None

    with pytest.raises(ValueError, match="non-loopback"):
        create_view_server(tmp_path, host="0.0.0.0", port=0)

    server = create_view_server(tmp_path, host="127.0.0.1", port=0)
    port = int(server.server_address[1])
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/file?path=page.html", timeout=5) as resp:
            csp = resp.headers.get("Content-Security-Policy", "")
            assert "sandbox" in csp
            assert "default-src 'none'" in csp

        with pytest.raises(urllib.error.HTTPError) as env_err:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/file?path=.env", timeout=5)
        assert env_err.value.code == 403

        rebind_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/health",
            headers={"Host": "evil.example:8765"},
        )
        with pytest.raises(urllib.error.HTTPError) as rebind_err:
            urllib.request.urlopen(rebind_req, timeout=5)
        assert rebind_err.value.code == 403
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_restore_trash_rejects_original_path_outside_workspace(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    outside = tmp_path / "outside.txt"
    ws.mkdir()
    outside.write_text("important", encoding="utf-8")

    sweeper = ReferenceAwareSweeper(ws)
    payload_file = sweeper.trash_dir / "slot1" / "dummy.txt"
    payload_file.parent.mkdir(parents=True, exist_ok=True)
    payload_file.write_text("payload", encoding="utf-8")
    index_path = sweeper.trash_dir / "index.json"
    index_path.write_text(
        json.dumps(
            [
                {
                    "trash_id": "t-escape",
                    "original_path": str(outside),
                    "trash_path": str(payload_file),
                    "sha256": "0" * 64,
                    "size_bytes": 7,
                    "deleted_at": "2026-01-01T00:00:00+00:00",
                    "expires_at": "2026-01-15T00:00:00+00:00",
                    "reason": "test",
                }
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="escapes workspace root"):
        sweeper.restore_trash("t-escape", overwrite=True)
    assert outside.read_text(encoding="utf-8") == "important"


@pytest.mark.unit
def test_binary_guards_block_newline_pipe_wrappers_and_find_delete(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "sweep.h5").write_bytes(b"HDF5")
    svc = WorkbenchService(tmp_path)

    spec = importlib.util.spec_from_file_location(
        "guard_hook_mod", REPO_ROOT / "plugins" / "lemmata" / "guard_hook.py"
    )
    assert spec and spec.loader
    guard_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard_mod)

    bypass_cmds = [
        "echo ok\nrm -rf runs",
        "echo runs | xargs rm -rf runs",
        "env rm -f runs/sweep.h5",
        "/bin/rm -rf runs",
        "find runs -name '*.h5' -delete",
    ]
    for cmd in bypass_cmds:
        res = svc.check_permission_guard(tool_name="Bash", raw_input={"command": cmd})
        assert res is not None and res["decision"] == "deny", f"WorkbenchService missed: {cmd}"
        allowed, _, _ = guard_mod.evaluate_request({"cwd": str(tmp_path), "command": cmd})
        assert allowed is False, f"guard_hook missed: {cmd}"


@pytest.mark.unit
def test_synthesizer_defaults_avoid_unsafe_permission_and_sandbox_bypass(tmp_path: Path) -> None:
    claude_argv = build_agent_command(
        "claude", "audit", workspace_root=tmp_path, model="sonnet", with_mcp=True
    )
    assert "bypassPermissions" not in claude_argv
    assert "--allowedTools" in claude_argv

    codex_argv = build_agent_command(
        "codex", "audit", workspace_root=tmp_path, model="", with_mcp=False
    )
    assert "--dangerously-bypass-approvals-and-sandbox" not in codex_argv
    assert "--sandbox" in codex_argv
    assert "-m" not in codex_argv


@pytest.mark.unit
def test_arxiv_rate_limit_persists_across_adapter_instances(monkeypatch: pytest.MonkeyPatch) -> None:
    import lemmata_verify.literature as lit_mod

    clock = [100.0]
    sleeps: list[float] = []

    def fake_mono() -> float:
        return clock[0]

    def fake_sleep(secs: float) -> None:
        sleeps.append(secs)
        clock[0] += secs

    monkeypatch.setattr(lit_mod.time, "monotonic", fake_mono)
    monkeypatch.setattr(lit_mod.time, "sleep", fake_sleep)
    monkeypatch.setattr(lit_mod, "_GLOBAL_LAST_ARXIV_REQUEST_AT", None)

    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            text='<feed xmlns="http://www.w3.org/2005/Atom"></feed>',
        )
    )
    with httpx.Client(transport=transport) as client:
        a1 = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=3.0)
        a2 = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=3.0)
        a1.lookup_arxiv("2401.12345")
        clock[0] += 1.0
        a2.lookup_arxiv("2401.12345")

    assert sleeps == [pytest.approx(2.0)]


@pytest.mark.unit
def test_cluster_job_spec_defaults_to_generic_slurm() -> None:
    spec = ClusterJobSpec(name="sweep", script_path="run.sbatch", work_dir="$SCRATCH/work")
    assert spec.cluster == "slurm"
