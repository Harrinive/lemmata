"""Offline unit tests for `lemmata-hpc` (circuit breaker, container safety, sbatch linter, manifest, Slurm adapter, MCP)."""

from __future__ import annotations

import asyncio
import json
import os
import stat
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from lemmata_core.config import HostProfile
from lemmata_core.models import ClusterJobSpec, JobState
from lemmata_core.protocols import HpcRunnerAdapter
from lemmata_core.runs import ArtifactManifest
from lemmata_hpc import (
    DEFAULT_COOLDOWN_SECONDS,
    DEFAULT_HOST_PROFILES,
    AuthCircuitBreaker,
    CircuitBreakerOpenError,
    ClusterAuthError,
    CommandResult,
    ContainerValidationError,
    SbatchIndeterminateError,
    SbatchRejectedError,
    SlurmMcpFallbackAdapter,
    SrunxHpcAdapter,
    UnsafePullTargetError,
    assert_safe_rsync_argv,
    build_mcp_server,
    build_rsync_pull_command,
    default_subprocess_runner,
    format_remote_rsync_path,
    is_auth_or_mfa_error,
    load_artifact_manifest,
    plan_selective_pull,
    quote_remote_shell_path,
    record_pulled_checksums,
    save_artifact_manifest,
    validate_and_quote_container,
    validate_remote_path,
    validate_sbatch_script,
)


@pytest.mark.unit
def test_protocol_conformance_and_host_profiles(tmp_path: Path) -> None:
    srunx_adapter = SrunxHpcAdapter(tmp_path)
    fallback_adapter = SlurmMcpFallbackAdapter(tmp_path)
    assert isinstance(srunx_adapter, HpcRunnerAdapter)
    assert isinstance(fallback_adapter, HpcRunnerAdapter)

    assert DEFAULT_HOST_PROFILES == {}
    dyn = srunx_adapter.get_profile("my-cluster")
    assert dyn.ssh_alias == "my-cluster"
    assert dyn.scheduler == "slurm"


@pytest.mark.unit
def test_auth_circuit_breaker_trip_cooldown_and_reset(tmp_path: Path) -> None:
    clock = [1_700_000_000.0]
    breaker = AuthCircuitBreaker(tmp_path, now_fn=lambda: clock[0])

    assert breaker.check("quest").allowed is True
    assert is_auth_or_mfa_error("Permission denied (publickey,keyboard-interactive).") is True
    assert is_auth_or_mfa_error("Duo two-factor passcode required") is True
    assert is_auth_or_mfa_error("slurm_load_jobs error: Socket timed out") is False

    # Trips IMMEDIATELY on first auth/MFA failure with 15-minute cooldown
    state = breaker.record_auth_failure("quest", "Permission denied (publickey)")
    assert state.tripped is True
    assert state.trip_count == 1
    assert breaker.state_path == tmp_path / ".research" / "hpc_circuit.json"
    assert breaker.state_path.is_file()
    if os.name == "posix":
        mode = stat.S_IMODE(breaker.state_path.stat().st_mode)
        assert mode == 0o600

    # Blocked during cooldown, while other clusters stay unaffected
    check_quest = breaker.check("quest")
    assert check_quest.allowed is False
    assert check_quest.remaining_seconds == pytest.approx(DEFAULT_COOLDOWN_SECONDS)
    assert breaker.check("lab-server").allowed is True

    with pytest.raises(CircuitBreakerOpenError, match="prevent account lockout"):
        breaker.assert_allowed("quest")

    # Persists across fresh instances
    reloaded = AuthCircuitBreaker(tmp_path, now_fn=lambda: clock[0])
    assert reloaded.check("quest").allowed is False

    # Still blocked at 14m 59s, auto-closes after 15m 01s
    clock[0] += DEFAULT_COOLDOWN_SECONDS - 1
    assert reloaded.check("quest").allowed is False
    clock[0] += 2
    assert reloaded.check("quest").allowed is True

    # Manual reset immediately unblocks a tripped breaker
    reloaded.record_auth_failure("quest", "Duo MFA rejected")
    assert reloaded.check("quest").allowed is False
    reloaded.reset("quest")
    assert reloaded.check("quest").allowed is True


@pytest.mark.unit
def test_container_validation_quoting_and_injection_rejection() -> None:
    # Apptainer quoting with tricky env value containing spaces/quotes
    app_spec = validate_and_quote_container(
        "docker://ghcr.io/phys/solver:v1.2",
        mounts=["/scratch/user/data:/data:ro", "/tmp/work:/work:rw"],
        env={"OMP_NUM_THREADS": "4", "LABEL": "flux sweep 'A'"},
        runtime="apptainer",
        workdir="/work",
    )
    assert app_spec.runtime == "apptainer"
    assert "--bind" in app_spec.argv
    assert "'OMP_NUM_THREADS=4'" in app_spec.quoted_env["OMP_NUM_THREADS"] or "OMP_NUM_THREADS=4" in app_spec.quoted_env["OMP_NUM_THREADS"]
    assert "flux sweep" in app_spec.shell_command
    assert "'flux sweep '\"'\"'A'\"'\"''" in app_spec.shell_command or "LABEL=" in app_spec.shell_command

    # Pyxis spec
    pyxis_spec = validate_and_quote_container(
        "/projects/containers/scqubits.sqsh",
        mounts=["/scratch/data:/data:ro"],
        env={"JAX_PLATFORMS": "cpu"},
        runtime="pyxis",
    )
    assert pyxis_spec.argv[0] == "--container-image=/projects/containers/scqubits.sqsh"
    assert "--container-mounts=/scratch/data:/data:ro" in pyxis_spec.argv

    # Injection attempts MUST be rejected
    bad_images = [
        "img.sif; rm -rf /",
        "img.sif && whoami",
        "img$(id).sif",
        "img`id`.sif",
        "img.sif | cat /etc/passwd",
        "--bind=/etc:/etc",
        "has space.sif",
        "bad\nline.sif",
    ]
    for img in bad_images:
        with pytest.raises(ContainerValidationError):
            validate_and_quote_container(img)

    bad_mounts = [
        "/only_one_side",
        "/a:/b:invalidmode",
        "/a/../escape:/b:ro",
        "/a:/b;whoami:ro",
        "/a:/b,extra:/c",
        "--flag:/b",
    ]
    for mount in bad_mounts:
        with pytest.raises(ContainerValidationError):
            validate_and_quote_container("ok.sif", mounts=[mount])

    for bad_key in ["BAD-KEY", "1NUM", "A;B", ""]:
        with pytest.raises(ContainerValidationError):
            validate_and_quote_container("ok.sif", env={bad_key: "1"})

    with pytest.raises(ContainerValidationError):
        validate_and_quote_container("ok.sif", env={"OK_KEY": "bad\nvalue"})


@pytest.mark.unit
def test_sbatch_pre_flight_linter() -> None:
    clean_script = """#!/bin/bash
#SBATCH --job-name=fluxonium_sweep
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/%x-%j.out

set -euo pipefail
export XDG_CACHE_HOME="$SCRATCH/.cache"
export MPLCONFIGDIR="$TMPDIR/mpl"
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK"

cd "$SCRATCH/project"
python3 run_sweep.py --config "$SCRATCH/config.yaml"
"""
    clean_report = validate_sbatch_script(clean_script)
    assert clean_report.passed is True
    assert clean_report.errors == []
    assert clean_report.warnings == []
    assert clean_report.parsed_directives["--time"] == "04:00:00"
    assert clean_report.parsed_directives["--mem"] == "16G"

    broken_script = """# missing shebang and directives
cd $SCRATCH
#SBATCH --time=01:00:00
python3 run_sweep.py $CONFIG
rm -rf $SCRATCH
rm -rf checkpoints/*.h5
"""
    bad_report = validate_sbatch_script(broken_script)
    assert bad_report.passed is False
    error_rules = {f.rule for f in bad_report.errors}
    warning_rules = {f.rule for f in bad_report.warnings}

    assert "missing_shebang" in error_rules
    assert "late_sbatch_directive" in error_rules
    assert "missing_mem" in error_rules
    assert "missing_job_name" in error_rules
    assert "dangerous_rm_rf" in error_rules
    assert "unquoted_variable" in warning_rules
    assert "home_cache_redirect" in warning_rules

    # Short-flag directives (-t, -J, --mem-per-cpu) are recognized cleanly
    short_flag_script = """#!/bin/bash
#SBATCH -J short_test
#SBATCH -t 02:30:00
#SBATCH --mem-per-cpu=4G
set -euo pipefail
echo "ready"
"""
    short_report = validate_sbatch_script(short_flag_script)
    assert short_report.passed is True
    assert short_report.errors == []


@pytest.mark.unit
def test_selective_artifact_manifest_pull_and_mount_guard(tmp_path: Path) -> None:
    synced_code_mount = tmp_path / "code_mount"
    synced_code_mount.mkdir()
    output_dir = tmp_path / "pulled_outputs" / "job_101"

    manifest = ArtifactManifest(
        job_id="101",
        run_id="run-101",
        remote_dir="/scratch/user/job_101",
        local_target_dir=str(output_dir),
        max_file_mb=20.0,
    )

    remote_files = [
        {"path": "metrics.json", "size_bytes": 4_096},
        {"path": "plots/dispersion.png", "size_bytes": 250_000},
        {"path": "summary_chi.h5", "size_bytes": 5 * 1024 * 1024},
        {"path": "summary_huge.h5", "size_bytes": 45 * 1024 * 1024},  # exceeds 20 MB
        {"path": "state_checkpoint_01.h5", "size_bytes": 2 * 1024 * 1024},  # matches keep_remote
        {"path": "full_state_dump.h5", "size_bytes": 800 * 1024 * 1024},  # matches keep_remote
        {"path": "raw_blob.bin", "size_bytes": 1024},  # no matching pull glob
    ]

    plan = plan_selective_pull(
        manifest,
        remote_files=remote_files,
        ssh_alias="quest",
        synced_mounts=[synced_code_mount],
    )

    included_paths = [f.path for f in plan.included_files]
    assert included_paths == ["metrics.json", "plots/dispersion.png", "summary_chi.h5"]

    skipped_reasons = {f.path: f.reason for f in plan.skipped_files}
    assert skipped_reasons["summary_huge.h5"].startswith("exceeds_max_file_mb")
    assert skipped_reasons["state_checkpoint_01.h5"].startswith("matches_keep_remote_glob")
    assert skipped_reasons["full_state_dump.h5"].startswith("matches_keep_remote_glob")
    assert skipped_reasons["raw_blob.bin"] == "no_matching_pull_glob"

    # Rsync command enforces allowlist, max-size, and NEVER passes --delete!
    cmd = plan.rsync_command
    assert cmd[0] == "rsync"
    assert not any(tok.startswith("--delete") for tok in cmd)
    assert "--remove-source-files" not in cmd
    assert "--max-size=20480K" in cmd
    assert "--exclude=*checkpoint*.h5" in cmd
    assert "--include=*.json" in cmd
    assert "--exclude=*" in cmd
    assert cmd[-2] == "quest:/scratch/user/job_101/"

    # Pulling into a synced code mount OR a dir with `.srunx-manifest.json` MUST fail!
    bad_manifest = manifest.model_copy(update={"local_target_dir": str(synced_code_mount / "sub")})
    with pytest.raises(UnsafePullTargetError):
        build_rsync_pull_command(bad_manifest, synced_mounts=[synced_code_mount])

    contaminated_dir = tmp_path / "has_srunx_manifest"
    contaminated_dir.mkdir()
    (contaminated_dir / ".srunx-manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(UnsafePullTargetError):
        build_rsync_pull_command(
            manifest.model_copy(update={"local_target_dir": str(contaminated_dir)})
        )

    # Record SHA-256 checksums of pulled artifacts & YAML round-trip
    output_dir.mkdir(parents=True)
    (output_dir / "metrics.json").write_text('{"chi_MHz": -1.2}\n', encoding="utf-8")
    updated = record_pulled_checksums(manifest, output_dir)
    assert "metrics.json" in updated.recorded_checksums
    assert len(updated.recorded_checksums["metrics.json"]) == 64

    yaml_path = tmp_path / "artifact_manifest.yaml"
    save_artifact_manifest(updated, yaml_path)
    reloaded = load_artifact_manifest(yaml_path)
    assert reloaded.recorded_checksums == updated.recorded_checksums


@pytest.mark.unit
def test_srunx_adapter_mocked_submit_status_cancel_and_auth_trip(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def _fake_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        cmd = list(argv)
        calls.append(cmd)
        remote = cmd[-1]
        if "sbatch" in remote:
            # Extract generated bracket markers so we mirror real shell output cleanly
            begin_marker = remote.split("printf '", 1)[1].split("\\n'", 1)[0]
            end_marker = remote.split("printf '\\n", 1)[1].split(":%d", 1)[0]
            return CommandResult(
                returncode=0,
                stdout=f"{begin_marker}\nSubmitted batch job 98765_0\n{end_marker}:0\n",
            )
        if "squeue" in remote:
            return CommandResult(
                returncode=0,
                stdout="98765_0|flux_sweep|RUNNING|short|00:12:34\n",
            )
        if "sacct" in remote:
            return CommandResult(
                returncode=0,
                stdout=(
                    "11111|done_job|COMPLETED|normal|01:02:03||0:0\n"
                    "11111.batch|batch|COMPLETED||01:02:03|2097152K|0:0\n"
                ),
            )
        if "scancel" in remote:
            return CommandResult(returncode=0, stdout="")
        return CommandResult(returncode=1, stderr="unexpected command")

    script_file = tmp_path / "run.sbatch"
    script_file.write_text(
        "#!/bin/bash\n#SBATCH --job-name=flux\n#SBATCH --time=01:00:00\n#SBATCH --mem=4G\n"
        "export TMPDIR=\"$SCRATCH/tmp\"\npython3 sim.py\n",
        encoding="utf-8",
    )

    adapter = SrunxHpcAdapter(tmp_path, runner=_fake_runner)

    # 1. Submit job + verify active lease written for lemmata-gc
    spec = ClusterJobSpec(
        cluster="quest",
        name="flux_sweep",
        script_path=str(script_file),
        work_dir="/scratch/user/run1",
        partition="short",
        container_image="/projects/img.sqsh",
        container_mounts=["/scratch/data:/data:ro"],
        env={"OMP_NUM_THREADS": "2"},
    )
    submitted = adapter.submit(spec)
    assert submitted.job_id == "98765_0"
    assert submitted.state == JobState.PENDING
    assert calls[-1][0] == "ssh"
    assert "quest" in calls[-1]
    assert "--container-image=/projects/img.sqsh" in calls[-1][-1]

    leases_file = tmp_path / ".research" / "cluster_leases.json"
    leases_data = json.loads(leases_file.read_text(encoding="utf-8"))
    assert leases_data["leases"][0]["job_id"] == "98765_0"
    assert leases_data["leases"][0]["active"] is True

    # 2. Status queries squeue first, then sacct for missing IDs + aggregates .batch MaxRSS
    statuses = adapter.status(["98765_0", "11111"], cluster="quest")
    assert statuses[0].job_id == "98765_0"
    assert statuses[0].state == JobState.RUNNING
    assert statuses[1].job_id == "11111"
    assert statuses[1].state == JobState.COMPLETED
    assert statuses[1].max_rss_mb == pytest.approx(2048.0)

    # 3. Cancel job + reject injection job_id
    assert adapter.cancel("98765_0", cluster="quest") is True
    with pytest.raises(ValueError, match="Invalid Slurm job_id"):
        adapter.cancel("98765; rm -rf /", cluster="quest")

    # 4. Bad local sbatch script fails pre-flight before SSH
    bad_script = tmp_path / "bad.sbatch"
    bad_script.write_text("#!/bin/bash\nrm -rf /\n", encoding="utf-8")
    with pytest.raises(SbatchRejectedError, match="Pre-flight sbatch lint failed"):
        adapter.submit(spec.model_copy(update={"script_path": str(bad_script)}))

    # 5. Unbracketed lost sbatch reply raises SbatchIndeterminateError (no auto-retry)
    lost_adapter = SrunxHpcAdapter(
        tmp_path,
        runner=lambda argv, timeout: CommandResult(returncode=255, stderr="Connection reset by peer"),
    )
    with pytest.raises(SbatchIndeterminateError):
        lost_adapter.submit(spec)

    # 6. Auth/MFA failure trips circuit breaker immediately so subsequent calls never hit SSH
    auth_calls = 0

    def _auth_fail_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        nonlocal auth_calls
        auth_calls += 1
        return CommandResult(returncode=255, stderr="Permission denied (publickey,keyboard-interactive).")

    auth_adapter = SrunxHpcAdapter(tmp_path / "auth_proj", runner=_auth_fail_runner)
    with pytest.raises(ClusterAuthError):
        auth_adapter.status(["12345"], cluster="quest")
    assert auth_calls == 1

    with pytest.raises(CircuitBreakerOpenError):
        auth_adapter.status(["12345"], cluster="quest")
    assert auth_calls == 1  # Zero retry storm!

    # 7. Wrapping `srunx` CLI mode via injectable runner
    srunx_cli_calls: list[list[str]] = []

    def _srunx_cli_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        cmd = list(argv)
        srunx_cli_calls.append(cmd)
        if cmd[:2] == ["srunx", "sbatch"]:
            return CommandResult(returncode=0, stdout="Submitted batch job 42424\n")
        if cmd[:2] == ["srunx", "scancel"]:
            return CommandResult(returncode=0, stdout="")
        return CommandResult(returncode=1, stderr="unexpected")

    cli_adapter = SrunxHpcAdapter(
        tmp_path / "srunx_cli_proj",
        runner=_srunx_cli_runner,
        prefer_srunx_cli=True,
    )
    cli_sub = cli_adapter.submit(spec)
    assert cli_sub.job_id == "42424"
    assert cli_adapter.cancel("42424", cluster="quest") is True
    assert srunx_cli_calls[0][:2] == ["srunx", "sbatch"]
    assert srunx_cli_calls[1][:2] == ["srunx", "scancel"]


@pytest.mark.unit
def test_slurm_mcp_fallback_adapter_control_master_and_delegation(tmp_path: Path) -> None:
    # When ControlMaster check fails, trips circuit breaker without calling MCP tool
    dead_cm = SlurmMcpFallbackAdapter(
        tmp_path / "dead_cm",
        runner=lambda argv, timeout: CommandResult(returncode=255, stderr="No ControlMaster"),
        mcp_invoker=lambda tool, args: {"job_id": "999"},
    )
    with pytest.raises(ClusterAuthError, match="ControlMaster"):
        dead_cm.submit(
            ClusterJobSpec(cluster="quest", name="j", script_path="a.sh", work_dir="/scratch")
        )
    assert dead_cm.circuit_breaker.check("quest").allowed is False

    # When ControlMaster is live, delegates cleanly to slurm-mcp-server invoker
    invoked: list[tuple[str, dict[str, Any]]] = []

    def _fake_mcp(tool: str, payload: dict[str, Any]) -> dict[str, Any]:
        invoked.append((tool, payload))
        if tool == "submit_job":
            return {"job_id": "55555"}
        if tool == "get_job_status":
            return {"jobs": [{"job_id": "55555", "state": "RUNNING", "partition": "short"}]}
        if tool == "cancel_job":
            return {"cancelled": True}
        return {}

    live_cm = SlurmMcpFallbackAdapter(
        tmp_path / "live_cm",
        runner=lambda argv, timeout: CommandResult(returncode=0, stdout="Master running"),
        mcp_invoker=_fake_mcp,
    )
    sub = live_cm.submit(
        ClusterJobSpec(cluster="quest", name="j", script_path="a.sh", work_dir="/scratch")
    )
    assert sub.job_id == "55555"
    st = live_cm.status(["55555"], cluster="quest")
    assert st[0].state == JobState.RUNNING
    assert live_cm.cancel("55555", cluster="quest") is True
    assert [name for name, _ in invoked] == ["submit_job", "get_job_status", "cancel_job"]


@pytest.mark.unit
def test_lemmata_hpc_mcp_server_tools(tmp_path: Path) -> None:
    def _mock_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        remote = argv[-1]
        if "sbatch" in remote:
            begin = remote.split("printf '", 1)[1].split("\\n'", 1)[0]
            end = remote.split("printf '\\n", 1)[1].split(":%d", 1)[0]
            return CommandResult(returncode=0, stdout=f"{begin}\nSubmitted batch job 77777\n{end}:0\n")
        if "squeue" in remote:
            return CommandResult(returncode=0, stdout="77777|mcp_job|PENDING|short|00:00:05\n")
        if "scancel" in remote:
            return CommandResult(returncode=0, stdout="")
        return CommandResult(returncode=0, stdout="")

    adapter = SrunxHpcAdapter(tmp_path, runner=_mock_runner)
    server = build_mcp_server(project_root=tmp_path, adapter=adapter)

    tools = asyncio.run(server.list_tools())
    tool_names = {t.name for t in tools}
    expected = {
        "validate_sbatch",
        "plan_selective_pull",
        "check_circuit_breaker",
        "reset_circuit_breaker",
        "submit_job",
        "job_status",
        "cancel_job",
        "list_cluster_profiles",
    }
    assert expected.issubset(tool_names)

    async def _exercise() -> None:
        await server.call_tool("list_cluster_profiles", {})
        await server.call_tool(
            "validate_sbatch",
            {
                "script_text": "#!/bin/bash\n#SBATCH --job-name=t\n#SBATCH --time=00:10:00\n#SBATCH --mem=1G\necho ok\n"
            },
        )
        await server.call_tool(
            "plan_selective_pull",
            {
                "remote_dir": "/scratch/user/job",
                "local_target_dir": str(tmp_path / "out"),
                "cluster": "quest",
            },
        )
        await server.call_tool(
            "submit_job",
            {
                "name": "mcp_job",
                "script_path": "/scratch/user/run.sbatch",
                "work_dir": "/scratch/user",
                "cluster": "quest",
            },
        )
        await server.call_tool("job_status", {"job_ids": ["77777"], "cluster": "quest"})
        await server.call_tool("cancel_job", {"job_id": "77777", "cluster": "quest"})
        await server.call_tool("check_circuit_breaker", {"cluster": "quest"})
        await server.call_tool("reset_circuit_breaker", {"cluster": "quest"})

    asyncio.run(_exercise())


def _extract_bracket_reply(remote_cmd: str, payload: str, rc: int = 0) -> CommandResult:
    begin_marker = remote_cmd.split("printf '", 1)[1].split("\\n'", 1)[0]
    end_marker = remote_cmd.split("printf '\\n", 1)[1].split(":%d", 1)[0]
    return CommandResult(
        returncode=rc,
        stdout=f"{begin_marker}\n{payload}\n{end_marker}:{rc}\n",
    )


@pytest.mark.unit
def test_default_subprocess_runner_supports_optional_stdin_text() -> None:
    res_plain = default_subprocess_runner([sys.executable, "-c", "print('ok')"], timeout=10)
    assert res_plain.returncode == 0
    assert res_plain.stdout.strip() == "ok"

    res_stdin = default_subprocess_runner(
        [sys.executable, "-c", "import sys; print(sys.stdin.read().upper(), end='')"],
        timeout=10,
        stdin_text="#!/bin/bash\necho fluxonium\n",
    )
    assert res_stdin.returncode == 0
    assert res_stdin.stdout == "#!/BIN/BASH\nECHO FLUXONIUM\n"


@pytest.mark.unit
def test_submit_1rtt_openssh_stdin_piping_and_2arg_compat(tmp_path: Path) -> None:
    script_dir = tmp_path / "scripts"
    script_dir.mkdir()
    script_text = (
        "#!/bin/bash\n"
        "#SBATCH --job-name=flux_stdin\n"
        "#SBATCH --time=02:00:00\n"
        "#SBATCH --mem=8G\n"
        "set -euo pipefail\n"
        'export TMPDIR="$SCRATCH/tmp"\n'
        "python3 solve.py\n"
    )
    (script_dir / "flux.sbatch").write_text(script_text, encoding="utf-8")

    recorded: list[tuple[list[str], int, str | None]] = []

    def _stdin_runner(
        argv: Sequence[str], timeout: int, *, stdin_text: str | None = None
    ) -> CommandResult:
        recorded.append((list(argv), timeout, stdin_text))
        return _extract_bracket_reply(argv[-1], "Submitted batch job 314159")

    adapter = SrunxHpcAdapter(tmp_path, runner=_stdin_runner)
    assert adapter.workspace_root == tmp_path
    assert adapter.runner is _stdin_runner

    # Resolve relative script_path against workspace_root, pipe over stdin in 1 SSH RTT
    spec = ClusterJobSpec(
        cluster="quest",
        name="flux_stdin",
        script_path="scripts/flux.sbatch",
        work_dir="$HOME/projects/flux_run",
        remote_output_dir="$SCRATCH/flux_out",
    )
    submitted = adapter.submit(spec)
    assert submitted.job_id == "314159"
    assert submitted.state == JobState.PENDING
    assert submitted.name == "flux_stdin"
    assert len(recorded) == 1

    argv, _timeout, piped = recorded[0]
    assert argv[0] == "ssh"
    assert piped == script_text
    remote_cmd = argv[-1]
    assert 'mkdir -p "$HOME/projects/flux_run" "$SCRATCH/flux_out"' in remote_cmd
    assert 'cd "$HOME/projects/flux_run" && sbatch' in remote_cmd
    # Local Mac path MUST NEVER be passed as a positional argument to remote sbatch
    assert "scripts/flux.sbatch" not in remote_cmd
    assert str(tmp_path) not in remote_cmd

    # Parsable job ID format (`<id>;<cluster>`) also parses deterministically
    parsable_adapter = SrunxHpcAdapter(
        tmp_path,
        runner=lambda argv, timeout: _extract_bracket_reply(argv[-1], "654321;quest"),
    )
    parsed = parsable_adapter.submit(spec)
    assert parsed.job_id == "654321"

    # Legacy 2-arg mock runner still works cleanly without TypeError
    legacy_calls: list[list[str]] = []

    def _legacy_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        legacy_calls.append(list(argv))
        return _extract_bracket_reply(argv[-1], "Submitted batch job 271828")

    legacy_adapter = SrunxHpcAdapter(tmp_path, runner=_legacy_runner)
    legacy_res = legacy_adapter.submit(spec)
    assert legacy_res.job_id == "271828"
    assert len(legacy_calls) == 1

    # Invalid local script is rejected by pre-flight lint BEFORE any SSH call
    bad_calls: list[list[str]] = []

    def _bad_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        bad_calls.append(list(argv))
        return CommandResult(returncode=0, stdout="")

    (script_dir / "bad.sbatch").write_text("#!/bin/bash\nrm -rf $SCRATCH\n", encoding="utf-8")
    bad_adapter = SrunxHpcAdapter(tmp_path, runner=_bad_runner)
    with pytest.raises(SbatchRejectedError, match="Pre-flight sbatch lint failed"):
        bad_adapter.submit(spec.model_copy(update={"script_path": "scripts/bad.sbatch"}))
    assert bad_calls == []


@pytest.mark.unit
def test_submit_preserves_sbatch_directives_and_applies_explicit_overrides(tmp_path: Path) -> None:
    script = tmp_path / "full.sbatch"
    script.write_text(
        "#!/bin/bash\n"
        "#SBATCH --job-name=fluxonium_2d\n"
        "#SBATCH --account=p31234\n"
        "#SBATCH --partition=long\n"
        "#SBATCH --nodes=2\n"
        "#SBATCH --ntasks=8\n"
        "#SBATCH --cpus-per-task=4\n"
        "#SBATCH --mem=32G\n"
        "#SBATCH --time=06:00:00\n"
        "#SBATCH --gres=gpu:a100:1\n"
        "set -euo pipefail\n"
        'export TMPDIR="$SCRATCH/tmp"\n'
        "python3 sweep.py\n",
        encoding="utf-8",
    )

    remote_cmds: list[str] = []

    def _capture_runner(
        argv: Sequence[str], timeout: int, *, stdin_text: str | None = None
    ) -> CommandResult:
        remote_cmds.append(argv[-1])
        return _extract_bracket_reply(argv[-1], "Submitted batch job 50505")

    adapter = SrunxHpcAdapter(tmp_path, runner=_capture_runner)

    # 1. Default Pydantic fields MUST NOT clobber `#SBATCH` headers (nor placeholder `lemmata-job`)
    preserved_spec = ClusterJobSpec(
        cluster="quest",
        name="lemmata-job",
        script_path="full.sbatch",
        work_dir="$SCRATCH/flux",
    )
    status = adapter.submit(preserved_spec)
    assert status.name == "fluxonium_2d"
    assert status.partition == "long"
    cmd_preserved = remote_cmds[-1]
    for forbidden_flag in (
        "--job-name=",
        "--account=",
        "--partition=",
        "--nodes=",
        "--ntasks=",
        "--cpus-per-task=",
        "--mem=",
        "--time=",
        "--gres=",
        "--gpus=",
        "--chdir=",
    ):
        assert forbidden_flag not in cmd_preserved

    # 2. Short-flag `#SBATCH` headers (-J, -t, -p, -A, --mem-per-cpu) are also preserved
    short_script = tmp_path / "short.sbatch"
    short_script.write_text(
        "#!/bin/bash\n"
        "#SBATCH -J short_flux\n"
        "#SBATCH -A p99999\n"
        "#SBATCH -p short\n"
        "#SBATCH -t 03:30:00\n"
        "#SBATCH --mem-per-cpu=8G\n"
        "set -euo pipefail\n"
        "echo run\n",
        encoding="utf-8",
    )
    short_status = adapter.submit(
        ClusterJobSpec(
            cluster="quest",
            name="short_flux",
            script_path="short.sbatch",
            work_dir="$HOME/short",
        )
    )
    assert short_status.name == "short_flux"
    assert short_status.partition == "short"
    for flag in ("--job-name=", "--account=", "--partition=", "--mem=", "--time="):
        assert flag not in remote_cmds[-1]

    # 3. Explicitly set fields in `spec.model_fields_set` DO emit CLI override flags
    override_spec = ClusterJobSpec(
        cluster="quest",
        name="override_flux",
        script_path="full.sbatch",
        work_dir="$SCRATCH/flux",
        account="p88888",
        partition="gengpu",
        nodes=4,
        ntasks=16,
        cpus_per_task=8,
        mem="64G",
        time_limit="12:00:00",
        gpus="a100:2",
    )
    override_status = adapter.submit(override_spec)
    assert override_status.name == "override_flux"
    assert override_status.partition == "gengpu"
    cmd_override = remote_cmds[-1]
    for expected_flag in (
        "--job-name=override_flux",
        "--account=p88888",
        "--partition=gengpu",
        "--nodes=4",
        "--ntasks=16",
        "--cpus-per-task=8",
        "--mem=64G",
        "--time=12:00:00",
        "--gres=gpu:a100:2",
    ):
        assert expected_flag in cmd_override

    # 4. When lint is disabled and script omits `--mem`/`--time`, safe fallbacks ARE emitted
    minimal = tmp_path / "minimal.sbatch"
    minimal.write_text("#!/bin/bash\necho hi\n", encoding="utf-8")
    nolint_adapter = SrunxHpcAdapter(tmp_path, runner=_capture_runner, enforce_sbatch_lint=False)
    nolint_adapter.submit(
        ClusterJobSpec(
            cluster="quest",
            name="minimal_job",
            script_path="minimal.sbatch",
            work_dir="$SCRATCH/min",
        )
    )
    assert "--job-name=minimal_job" in remote_cmds[-1]
    assert "--mem=4G" in remote_cmds[-1]
    assert "--time=01:00:00" in remote_cmds[-1]

    # 5. MCP `submit_job` omits resource overrides unless caller explicitly supplies them
    server = build_mcp_server(project_root=tmp_path, adapter=adapter)
    asyncio.run(
        server.call_tool(
            "submit_job",
            {
                "name": "lemmata-job",
                "script_path": str(script),
                "work_dir": "$SCRATCH/mcp",
                "cluster": "quest",
            },
        )
    )
    assert "--mem=" not in remote_cmds[-1]
    assert "--time=" not in remote_cmds[-1]
    assert "--nodes=" not in remote_cmds[-1]


@pytest.mark.unit
def test_safe_remote_path_expansion_and_metacharacter_rejection(tmp_path: Path) -> None:
    # Allowlisted env vars expand cleanly in double-quoted POSIX shell expressions
    assert quote_remote_shell_path("$HOME/projects/flux") == '"$HOME/projects/flux"'
    assert quote_remote_shell_path("${HOME}/projects/${USER}") == '"${HOME}/projects/${USER}"'
    assert quote_remote_shell_path("/scratch/$USER/run1") == '"/scratch/$USER/run1"'
    assert quote_remote_shell_path("$SCRATCH/flux") == '"$SCRATCH/flux"'
    assert quote_remote_shell_path("${SCRATCH}/flux") == '"${SCRATCH}/flux"'
    assert quote_remote_shell_path("~/projects/flux") == '"$HOME/projects/flux"'

    # Non-allowlisted `$` expressions are escaped so they remain inert literals
    escaped_evil = quote_remote_shell_path("/scratch/$EVIL_VAR/${IFS}/run")
    assert escaped_evil == r'"/scratch/\$EVIL_VAR/\${IFS}/run"'
    if os.name == "posix":
        probe = subprocess.run(
            ["/bin/sh", "-c", f"printf '%s' {escaped_evil}"],
            env={"HOME": "/fake/home", "USER": "alice", "SCRATCH": "/fake/scratch", "EVIL_VAR": "PWNED"},
            capture_output=True,
            text=True,
            check=True,
        )
        assert probe.stdout == "/scratch/$EVIL_VAR/${IFS}/run"

        ok_expr = quote_remote_shell_path("$HOME/$USER/${SCRATCH}/work")
        probe_ok = subprocess.run(
            ["/bin/sh", "-c", f"printf '%s' {ok_expr}"],
            env={"HOME": "/fake/home", "USER": "alice", "SCRATCH": "sdir"},
            capture_output=True,
            text=True,
            check=True,
        )
        assert probe_ok.stdout == "/fake/home/alice/sdir/work"

    assert format_remote_rsync_path("$SCRATCH/job_1") == "$SCRATCH/job_1"
    assert format_remote_rsync_path("${HOME}/my run") == r"${HOME}/my\ run"
    assert format_remote_rsync_path("/scratch/$EVIL/job") == r"/scratch/\$EVIL/job"

    # Metacharacter injection attempts MUST be rejected before any SSH/rsync call
    bad_paths = [
        "",
        "   ",
        "-rf",
        "$HOME/work; rm -rf /",
        "$HOME/work | cat /etc/passwd",
        "$HOME/work && whoami",
        "$HOME/`id`",
        "$HOME/$(whoami)",
        "$HOME/work > /tmp/pwn",
        "$HOME/work < /etc/passwd",
        "$HOME/work\nwhoami",
        "$HOME/work\rwhoami",
        '$HOME/"quoted"',
        "$HOME/'quoted'",
        r"$HOME\evil",
    ]
    for bad in bad_paths:
        with pytest.raises(ValueError):
            validate_remote_path(bad)
        with pytest.raises(ValueError):
            quote_remote_shell_path(bad)
        with pytest.raises(ValueError):
            format_remote_rsync_path(bad)

    script = tmp_path / "run.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=ok\n#SBATCH --time=00:10:00\n#SBATCH --mem=2G\necho ok\n",
        encoding="utf-8",
    )
    ssh_calls: list[list[str]] = []

    def _recording_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        ssh_calls.append(list(argv))
        return CommandResult(returncode=0, stdout="")

    adapter = SrunxHpcAdapter(tmp_path, runner=_recording_runner)

    for bad_work in ("$HOME/a; id", "$SCRATCH/$(id)", "$HOME/`id`", '$HOME/"x"'):
        with pytest.raises(ValueError):
            adapter.submit(
                ClusterJobSpec(cluster="quest", name="ok", script_path=str(script), work_dir=bad_work)
            )
    with pytest.raises(ValueError):
        adapter.submit(
            ClusterJobSpec(
                cluster="quest",
                name="ok",
                script_path=str(script),
                work_dir="$HOME/ok",
                remote_output_dir="$SCRATCH/out && id",
            )
        )
    assert ssh_calls == []


@pytest.mark.unit
def test_submit_stage_files_targeted_rsync_no_delete_and_breaker(tmp_path: Path) -> None:
    (tmp_path / "sim.py").write_text("print('fluxonium')\n", encoding="utf-8")
    cfg_dir = tmp_path / "configs"
    cfg_dir.mkdir()
    (cfg_dir / "params.yaml").write_text("E_J: 4.0\n", encoding="utf-8")
    (tmp_path / "untracked_huge.bin").write_bytes(b"\x00" * 64)
    script = tmp_path / "run.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=stage_test\n#SBATCH --time=00:30:00\n#SBATCH --mem=4G\n"
        'export TMPDIR="$SCRATCH/tmp"\npython3 sim.py\n',
        encoding="utf-8",
    )

    calls: list[tuple[list[str], str | None]] = []

    def _runner(
        argv: Sequence[str], timeout: int, *, stdin_text: str | None = None
    ) -> CommandResult:
        cmd = list(argv)
        calls.append((cmd, stdin_text))
        if cmd[0] == "rsync":
            return CommandResult(returncode=0, stdout="")
        return _extract_bracket_reply(cmd[-1], "Submitted batch job 88888")

    adapter = SrunxHpcAdapter(tmp_path, runner=_runner)
    spec = ClusterJobSpec(
        cluster="quest",
        name="stage_test",
        script_path="run.sbatch",
        work_dir="$SCRATCH/flux_stage",
        stage_files=["sim.py", "configs/params.yaml"],
    )
    res = adapter.submit(spec)
    assert res.job_id == "88888"
    assert len(calls) == 2

    rsync_cmd, rsync_stdin = calls[0]
    assert rsync_stdin is None
    assert rsync_cmd[:3] == ["rsync", "-az", "--timeout=30"]
    assert not any(tok.startswith("--delete") or tok in ("--del", "--remove-source-files") for tok in rsync_cmd)
    assert any("BatchMode=yes" in tok for tok in rsync_cmd)
    assert str((tmp_path / "sim.py").resolve()) in rsync_cmd
    assert str((cfg_dir / "params.yaml").resolve()) in rsync_cmd
    assert not any("untracked_huge.bin" in tok for tok in rsync_cmd)
    assert rsync_cmd[-1] == "quest:$SCRATCH/flux_stage/"

    ssh_cmd, ssh_stdin = calls[1]
    assert ssh_cmd[0] == "ssh"
    assert ssh_stdin is not None and "#SBATCH --job-name=stage_test" in ssh_stdin

    # Unsafe or missing stage_files fail BEFORE any rsync/SSH call
    calls.clear()
    with pytest.raises(FileNotFoundError):
        adapter.submit(spec.model_copy(update={"stage_files": ["does_not_exist.py"]}))
    with pytest.raises(ValueError, match="Parent traversal"):
        adapter.submit(spec.model_copy(update={"stage_files": ["../escape.py"]}))
    with pytest.raises(ValueError, match="option injection"):
        adapter.submit(spec.model_copy(update={"stage_files": ["--delete"]}))
    assert calls == []

    # Auth failure during stage_files rsync trips AuthCircuitBreaker before sbatch runs
    auth_calls: list[list[str]] = []

    def _auth_fail_rsync(argv: Sequence[str], timeout: int) -> CommandResult:
        auth_calls.append(list(argv))
        return CommandResult(returncode=255, stderr="Permission denied (publickey).")

    auth_adapter = SrunxHpcAdapter(tmp_path / "stage_auth", runner=_auth_fail_rsync)
    (tmp_path / "stage_auth").mkdir()
    (tmp_path / "stage_auth" / "sim.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "stage_auth" / "run.sbatch").write_text(script.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(ClusterAuthError):
        auth_adapter.submit(
            ClusterJobSpec(
                cluster="quest",
                name="stage_test",
                script_path="run.sbatch",
                work_dir="$SCRATCH/flux",
                stage_files=["sim.py"],
            )
        )
    assert len(auth_calls) == 1
    assert auth_calls[0][0] == "rsync"
    with pytest.raises(CircuitBreakerOpenError):
        auth_adapter.submit(
            ClusterJobSpec(
                cluster="quest",
                name="stage_test",
                script_path="run.sbatch",
                work_dir="$SCRATCH/flux",
                stage_files=["sim.py"],
            )
        )
    assert len(auth_calls) == 1


@pytest.mark.unit
def test_project_profile_loading_from_harness_yaml_and_srunx_toml(tmp_path: Path) -> None:
    # 1. Standalone lemmata.yaml loads custom cluster profile + applies defaults if missing from script
    yaml_proj = tmp_path / "yaml_proj"
    yaml_proj.mkdir()
    (yaml_proj / "lemmata.yaml").write_text(
        "schema_version: 1\n"
        "hosts:\n"
        "  quest:\n"
        "    name: Quest\n"
        "    ssh_alias: quest-yaml\n"
        "    role: compute_cluster\n"
        "    scheduler: slurm\n"
        '    work_root: "$HOME/yaml_work"\n'
        '    scratch_root: "$SCRATCH/yaml_out"\n'
        "    default_account: p31234\n"
        "    default_partition: short\n",
        encoding="utf-8",
    )
    script = yaml_proj / "run.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=prof_job\n#SBATCH --time=01:00:00\n#SBATCH --mem=4G\necho ok\n",
        encoding="utf-8",
    )
    seen_argv: list[list[str]] = []

    def _prof_runner(
        argv: Sequence[str], timeout: int, *, stdin_text: str | None = None
    ) -> CommandResult:
        seen_argv.append(list(argv))
        return _extract_bracket_reply(argv[-1], "Submitted batch job 12121")

    adapter_yaml = SrunxHpcAdapter(yaml_proj, runner=_prof_runner)
    prof = adapter_yaml.get_profile("quest")
    assert prof.ssh_alias == "quest-yaml"
    assert prof.default_account == "p31234"
    assert prof.default_partition == "short"

    st = adapter_yaml.submit(
        ClusterJobSpec(cluster="quest", name="prof_job", script_path="run.sbatch", work_dir="$HOME/w")
    )
    assert st.partition == "short"
    assert "quest-yaml" in seen_argv[-1]
    assert "--account=p31234" in seen_argv[-1][-1]
    assert "--partition=short" in seen_argv[-1][-1]

    # 2. srunx.toml with placeholder account does NOT clobber concrete lemmata.yaml account,
    #    while concrete srunx.toml paths merge cleanly
    (yaml_proj / "srunx.toml").write_text(
        '[cluster]\nname = "quest"\nssh_alias = "quest-yaml"\naccount = "${QUEST_ACCOUNT}"\n'
        'partition = "normal"\n\n[paths]\nremote_work_dir = "$SCRATCH/toml_work"\n',
        encoding="utf-8",
    )
    adapter_merged = SrunxHpcAdapter(yaml_proj)
    merged_prof = adapter_merged.get_profile("quest")
    assert merged_prof.default_account == "p31234"
    assert merged_prof.default_partition == "normal"
    assert merged_prof.work_root == "$SCRATCH/toml_work"

    # 3. Standalone srunx.toml without lemmata.yaml
    toml_proj = tmp_path / "toml_proj"
    toml_proj.mkdir()
    (toml_proj / "srunx.toml").write_text(
        '[cluster]\nname = "quest"\nssh_alias = "quest-toml"\nscheduler = "slurm"\n'
        'account = "p77777"\npartition = "short"\n\n'
        '[paths]\nremote_work_dir = "$HOME/toml_runs"\nremote_scratch_dir = "$SCRATCH/toml_data"\n',
        encoding="utf-8",
    )
    toml_prof = SrunxHpcAdapter(toml_proj).get_profile("quest")
    assert toml_prof.ssh_alias == "quest-toml"
    assert toml_prof.default_account == "p77777"
    assert toml_prof.work_root == "$HOME/toml_runs"
    assert toml_prof.scratch_root == "$SCRATCH/toml_data"

    # 4. Explicit `profiles=` argument takes precedence and does not auto-load project files
    explicit = {
        "quest": HostProfile(name="Quest", ssh_alias="quest-explicit", scheduler="slurm")
    }
    assert SrunxHpcAdapter(toml_proj, profiles=explicit).get_profile("quest").ssh_alias == "quest-explicit"


@pytest.mark.unit
def test_submit_upserts_cluster_jobs_json_and_preserves_existing_jobs(tmp_path: Path) -> None:
    research_dir = tmp_path / ".research"
    research_dir.mkdir()
    jobs_file = research_dir / "cluster_jobs.json"
    jobs_file.write_text(
        json.dumps(
            {
                "updated_at": "2026-12-20T00:00:00+00:00",
                "jobs": [
                    {
                        "job_id": "10001",
                        "cluster": "quest",
                        "name": "existing_running_job",
                        "state": "running",
                        "partition": "normal",
                        "elapsed": "00:15:00",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    script = tmp_path / "job.sbatch"
    script.write_text(
        "#!/bin/bash\n#SBATCH --job-name=new_flux\n#SBATCH --partition=short\n"
        "#SBATCH --time=01:00:00\n#SBATCH --mem=8G\necho hi\n",
        encoding="utf-8",
    )

    def _runner(
        argv: Sequence[str], timeout: int, *, stdin_text: str | None = None
    ) -> CommandResult:
        if "scancel" in argv[-1]:
            return CommandResult(returncode=0, stdout="")
        return _extract_bracket_reply(argv[-1], "Submitted batch job 20002")

    adapter = SrunxHpcAdapter(tmp_path, runner=_runner)
    spec = ClusterJobSpec(
        cluster="quest",
        name="lemmata-job",
        script_path="job.sbatch",
        work_dir="$SCRATCH/new_flux",
    )
    adapter.submit(spec)

    data = json.loads(jobs_file.read_text(encoding="utf-8"))
    by_id = {j["job_id"]: j for j in data["jobs"]}
    assert set(by_id.keys()) == {"10001", "20002"}
    assert by_id["10001"]["state"] == "running"
    assert by_id["20002"]["state"] == "pending"
    assert by_id["20002"]["name"] == "new_flux"
    assert by_id["20002"]["partition"] == "short"
    assert by_id["20002"]["work_dir"] == "$SCRATCH/new_flux"

    # Re-submitting same ID deduplicates cleanly without creating duplicate entries
    adapter.submit(spec)
    data_dedup = json.loads(jobs_file.read_text(encoding="utf-8"))
    assert len(data_dedup["jobs"]) == 2

    # Cancelling updates the tracked job state while preserving other jobs
    assert adapter.cancel("20002", cluster="quest") is True
    data_cancelled = json.loads(jobs_file.read_text(encoding="utf-8"))
    by_id_after = {j["job_id"]: j for j in data_cancelled["jobs"]}
    assert by_id_after["10001"]["state"] == "running"
    assert by_id_after["20002"]["state"] == "cancelled"


@pytest.mark.unit
def test_execute_selective_pull_safety_checksums_and_fallback(tmp_path: Path) -> None:
    synced_mount = tmp_path / "code_mount"
    synced_mount.mkdir()
    pull_calls: list[list[str]] = []

    def _pull_runner(argv: Sequence[str], timeout: int) -> CommandResult:
        cmd = list(argv)
        pull_calls.append(cmd)
        target_dir = Path(cmd[-1])
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "metrics.json").write_text('{"f01_GHz": 0.42}\n', encoding="utf-8")
        plots = target_dir / "plots"
        plots.mkdir(exist_ok=True)
        (plots / "spectrum.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x01" * 128)
        return CommandResult(returncode=0, stdout="metrics.json\nplots/spectrum.png\n")

    adapter = SrunxHpcAdapter(
        tmp_path,
        runner=_pull_runner,
        synced_mounts=[synced_mount],
    )
    manifest = ArtifactManifest(
        job_id="42",
        run_id="run-42",
        remote_dir="$SCRATCH/flux/job_42",
        local_target_dir="runs/cluster_outputs/job_42",
        max_file_mb=15.0,
    )

    result = adapter.execute_selective_pull(manifest, cluster="quest")
    assert result["ok"] is True
    assert result["skipped_reason"] is None
    assert result["pulled_files"] == ["metrics.json", "plots/spectrum.png"]
    assert result["bytes_pulled"] > 0
    assert set(result["checksums"].keys()) == {"metrics.json", "plots/spectrum.png"}
    assert all(len(digest) == 64 for digest in result["checksums"].values())
    assert Path(result["local_target_dir"]) == (tmp_path / "runs" / "cluster_outputs" / "job_42").resolve()

    # Verify rsync args: safe allowlist, max-size, BatchMode, `$SCRATCH` preserved, NEVER `--delete`
    cmd = pull_calls[-1]
    assert cmd[0] == "rsync"
    assert not any(tok.startswith("--delete") or tok in ("--del", "--remove-source-files") for tok in cmd)
    assert "--max-size=15360K" in cmd
    assert "--exclude=*checkpoint*.h5" in cmd
    assert "--include=*.json" in cmd
    assert "--exclude=*" in cmd
    assert any("BatchMode=yes" in tok for tok in cmd)
    assert cmd[-2] == "quest:$SCRATCH/flux/job_42/"

    # Forbidden rsync flags rejected explicitly
    for bad_flag in ("--delete", "--delete-after", "--del", "--remove-source-files"):
        with pytest.raises(ValueError, match="Forbidden destructive rsync flag"):
            assert_safe_rsync_argv(["rsync", "-avz", bad_flag, "src/", "dst/"])

    # Synced code mount target MUST raise UnsafePullTargetError with ZERO rsync calls
    before = len(pull_calls)
    with pytest.raises(UnsafePullTargetError):
        adapter.execute_selective_pull(
            manifest.model_copy(update={"local_target_dir": str(synced_mount / "out")}),
            cluster="quest",
        )
    assert len(pull_calls) == before

    # Remote path metacharacter injection MUST raise ValueError with ZERO rsync calls
    with pytest.raises(ValueError):
        adapter.execute_selective_pull(
            manifest.model_copy(update={"remote_dir": "$SCRATCH/job; rm -rf /"}),
            cluster="quest",
        )
    assert len(pull_calls) == before

    # Non-auth rsync failure returns structured ok=False without tripping auth breaker
    fail_adapter = SrunxHpcAdapter(
        tmp_path / "fail_pull",
        runner=lambda argv, timeout: CommandResult(returncode=23, stderr="rsync: No such file or directory"),
    )
    fail_res = fail_adapter.execute_selective_pull(manifest, cluster="quest")
    assert fail_res["ok"] is False
    assert fail_res["pulled_files"] == []
    assert fail_res["bytes_pulled"] == 0
    assert fail_res["checksums"] == {}
    assert "No such file or directory" in fail_res["skipped_reason"]
    assert fail_adapter.circuit_breaker.check("quest").allowed is True

    # Auth failure during pull trips AuthCircuitBreaker and blocks subsequent pulls
    auth_pull_calls = 0

    def _auth_fail_pull(argv: Sequence[str], timeout: int) -> CommandResult:
        nonlocal auth_pull_calls
        auth_pull_calls += 1
        return CommandResult(returncode=255, stderr="Permission denied (publickey,keyboard-interactive).")

    auth_pull_adapter = SrunxHpcAdapter(tmp_path / "auth_pull", runner=_auth_fail_pull)
    with pytest.raises(ClusterAuthError):
        auth_pull_adapter.execute_selective_pull(manifest, cluster="quest")
    assert auth_pull_calls == 1
    with pytest.raises(CircuitBreakerOpenError):
        auth_pull_adapter.execute_selective_pull(manifest, cluster="quest")
    assert auth_pull_calls == 1

    # SlurmMcpFallbackAdapter forwards execute_selective_pull cleanly
    fallback_proj = tmp_path / "fallback_pull"
    fallback_proj.mkdir()
    fallback = SlurmMcpFallbackAdapter(fallback_proj, runner=_pull_runner)
    fb_res = fallback.execute_selective_pull(manifest, cluster="quest")
    assert fb_res["ok"] is True
    assert fb_res["pulled_files"] == ["metrics.json", "plots/spectrum.png"]
    assert len(fb_res["checksums"]["metrics.json"]) == 64
