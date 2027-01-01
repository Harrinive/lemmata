"""Unit tests for lemmata_core models, conventions, backtracks, and protocols."""

from __future__ import annotations

from pathlib import Path

import pytest
from lemmata_core import (
    BacktrackEntry,
    ClaimNode,
    ConventionLock,
    HostProfile,
    LemmataConfig,
    VerificationContract,
    append_backtrack,
    check_convention_drift,
    create_mcp_server,
    find_matching_backtracks,
    load_backtracks,
    load_conventions,
    load_lemmata_config,
    parse_convention_assertions,
    save_conventions,
    save_lemmata_config,
)


@pytest.mark.unit
def test_harness_config_round_trip(tmp_path: Path) -> None:
    cfg = LemmataConfig(
        project_name="fluxonium-readout",
        hosts={
            "quest": HostProfile(
                name="quest",
                ssh_alias="quest",
                role="compute_cluster",
                scheduler="slurm",
            )
        },
    )
    target = tmp_path / "lemmata" / "config.yaml"
    save_lemmata_config(cfg, target)
    loaded = load_lemmata_config(target)
    assert loaded.schema_version == 2
    assert loaded.project_name == "fluxonium-readout"
    assert loaded.adapters.shell == "acpira"
    assert loaded.hosts["quest"].scheduler == "slurm"


@pytest.mark.unit
def test_conventions_parse_and_drift(tmp_path: Path) -> None:
    lock = ConventionLock(hbar="1", frequency_unit="GHz", fourier_sign="exp(-i*omega*t)")
    save_conventions(lock, tmp_path / "conventions.yaml")
    reloaded = load_conventions(tmp_path / "conventions.yaml")
    assert reloaded.canonical_sha256() == lock.canonical_sha256()
    # Display labels are cosmetic and must not alter canonical physics hash or flat_map assertions
    labeled = lock.model_copy(update={"labels": {"f01_GHz": "$f_{01}$ (GHz)"}})
    assert labeled.canonical_sha256() == lock.canonical_sha256()
    assert "labels" not in labeled.flat_map()

    src = """
    # ASSERT_CONVENTION(hbar == 1)
    # ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))
    # ASSERT_CONVENTION(fourier_sign == 'exp(+i*omega*t)')
    # ASSERT_CONVENTION(unknown_key == 42)
    """
    assertions = parse_convention_assertions(src, file="solver.py")
    assert len(assertions) == 4
    assert assertions[1].key == "fourier_sign"
    assert assertions[1].expected == "exp(-i*omega*t)"
    drifts = check_convention_drift(reloaded, assertions)
    assert len(drifts) == 2
    assert {d.key for d in drifts} == {"fourier_sign", "unknown_key"}


@pytest.mark.unit
def test_conventions_boolean_case_insensitive_drift(tmp_path: Path) -> None:
    lock = ConventionLock(
        frequency_unit="GHz",
        lamb_booked_separately=True,
        custom={"use_rwa": False, "solver_mode": "Exact"},
    )
    conv_path = tmp_path / "conventions.yaml"
    save_conventions(lock, conv_path)
    reloaded = load_conventions(conv_path)

    matching_src = """
    # ASSERT_CONVENTION(lamb_booked_separately == true)
    # ASSERT_CONVENTION(lamb_booked_separately == True)
    # ASSERT_CONVENTION(use_rwa == false)
    # ASSERT_CONVENTION(use_rwa == False)
    # ASSERT_CONVENTION(frequency_unit == GHz)
    # ASSERT_CONVENTION(solver_mode == Exact)
    """
    matching_assertions = parse_convention_assertions(matching_src, file="solver.py")
    assert check_convention_drift(reloaded, matching_assertions) == []

    drifting_src = """
    # ASSERT_CONVENTION(lamb_booked_separately == false)
    # ASSERT_CONVENTION(use_rwa == true)
    # ASSERT_CONVENTION(frequency_unit == ghz)
    # ASSERT_CONVENTION(solver_mode == exact)
    """
    drifting_assertions = parse_convention_assertions(drifting_src, file="solver.py")
    drifts = check_convention_drift(reloaded, drifting_assertions)
    assert [d.key for d in drifts] == [
        "lamb_booked_separately",
        "use_rwa",
        "frequency_unit",
        "solver_mode",
    ]


@pytest.mark.unit
def test_backtracks_round_trip_and_regime_match(tmp_path: Path) -> None:
    bt_path = tmp_path / "lemmata" / "BACKTRACKS.md"
    entry = BacktrackEntry(
        id="BT-001",
        title="RWA breaks at strong drive",
        regime={"omega_d_GHz": {"min": 0.4, "max": 2.0}, "model": "rwa"},
        reason_ruled_out="Counter-rotating Bloch-Siegert shift exceeds 5 MHz.",
        reconsider_when="Using full Floquet Hamiltonian without RWA.",
    )
    append_backtrack(bt_path, entry)
    entries = load_backtracks(bt_path)
    assert len(entries) == 1
    assert entries[0].id == "BT-001"

    hits = find_matching_backtracks(entries, {"omega_d_GHz": 0.8, "model": "rwa"})
    assert [h.id for h in hits] == ["BT-001"]
    assert find_matching_backtracks(entries, {"omega_d_GHz": 0.05, "model": "rwa"}) == []


@pytest.mark.unit
def test_claim_node_visual_edit_isolation() -> None:
    c1 = ClaimNode(id="C1", title="Dispersive shift converges", statement="N_cut >= 30 suffices")
    c2 = c1.model_copy(
        update={
            "layout_x": 420.0,
            "layout_y": -110.0,
            "color": "#ff0000",
            "cluster": "readout",
            "curated_by": "curator",
            "user_locked": True,
        }
    )
    assert c1.semantic_sha256() == c2.semantic_sha256()

    c3 = c1.model_copy(update={"statement": "N_cut >= 50 suffices"})
    assert c1.semantic_sha256() != c3.semantic_sha256()

    from lemmata_core import ClaimPriority

    c4 = c1.model_copy(update={"priority": ClaimPriority.CORE, "spine_order": 1})
    assert c1.semantic_sha256() != c4.semantic_sha256()


@pytest.mark.unit
def test_verification_contract_tamper_hash_changes() -> None:
    v1 = VerificationContract(
        contract_id="conv-01",
        title="Cutoff convergence",
        tolerances={"delta_chi_MHz": 0.01},
    )
    v2 = v1.model_copy(update={"tolerances": {"delta_chi_MHz": 1.0}})
    assert v1.contract_sha256() != v2.contract_sha256()


@pytest.mark.unit
def test_create_mcp_server_compat() -> None:
    server = create_mcp_server("test-server", instructions="test")
    assert server is not None


@pytest.mark.unit
def test_write_guard_blocks_contracts_and_scientific_binaries(tmp_path: Path) -> None:
    from lemmata_core import (
        compute_python_logic_hash,
        evaluate_write_request,
        resolve_workspace_file,
    )

    (tmp_path / "lemmata" / "contracts").mkdir(parents=True)
    (tmp_path / "lemmata" / "contracts" / "default.yaml").write_text(
        "contract_id: default\n", encoding="utf-8"
    )
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "sweep.h5").write_bytes(b"H5")
    solver = tmp_path / "solver.py"
    solver.write_text("def f(x):\n    return x + 1\n", encoding="utf-8")

    assert resolve_workspace_file(tmp_path, "solver.py") == "solver.py"
    assert resolve_workspace_file(tmp_path, "../outside.py") is None
    assert resolve_workspace_file(tmp_path, "missing.py") is None
    assert compute_python_logic_hash(solver) is not None

    contract_edit = evaluate_write_request(
        {"tool_name": "Edit", "tool_input": {"file_path": "lemmata/contracts/default.yaml"}},
        workspace_root=tmp_path,
    )
    assert contract_edit.allowed is False
    assert "lemmata/contracts/" in contract_edit.reason

    shell_contract = evaluate_write_request(
        {"command": "echo hacked > lemmata/contracts/default.yaml"},
        workspace_root=tmp_path,
    )
    assert shell_contract.allowed is False

    binary_rm = evaluate_write_request(
        {"command": "rm -rf runs"},
        workspace_root=tmp_path,
    )
    assert binary_rm.allowed is False

    normal_edit = evaluate_write_request(
        {"tool_name": "Edit", "tool_input": {"file_path": "solver.py"}},
        workspace_root=tmp_path,
    )
    assert normal_edit.allowed is True


@pytest.mark.unit
def test_load_backtracks_prose_fallback_and_ignores_comments(tmp_path: Path) -> None:
    bt_path = tmp_path / "lemmata" / "BACKTRACKS.md"
    bt_path.parent.mkdir(parents=True, exist_ok=True)
    bt_path.write_text(
        "# Backtracks\n\n"
        "<!--\n"
        "## [BT-000] Commented template example\n"
        "- **Ruled out:** Should be ignored.\n"
        "```yaml backtrack\n"
        "id: BT-000\n"
        "title: Ignored\n"
        "reason_ruled_out: Ignored\n"
        "```\n"
        "-->\n\n"
        "## [BT-001] Dense Lanczos diverged\n\n"
        "- **Ruled out:** Memory blew up past 64 GB at N=24.\n"
        "```markdown\n"
        "## [BT-999] Fenced code example must be ignored\n"
        "- **Ruled out:** Not a real backtrack.\n"
        "```\n"
        "- **Reconsider when:** Using distributed matrix-free matvec.\n\n"
        "## [EXP-01] Non-BT structured section\n\n"
        "```yaml backtrack\n"
        "id: EXP-01\n"
        "title: Non-BT entry\n"
        "reason_ruled_out: Unstable <!-- keep literal comment --> inline.\n"
        "```\n\n"
        "## [BT-002] Structured YAML entry\n\n"
        "- **Ruled out:** Wrong symmetry sector.\n\n"
        "```yaml backtrack\n"
        "id: bt-002\n"
        "title: Structured YAML entry\n"
        "regime:\n"
        "  sector: odd\n"
        "reason_ruled_out: Wrong symmetry sector.\n"
        "```\n\n"
        "## BT-003:\n"
        "- **Ruled out:** Bare colon heading falls back to ID title.\n",
        encoding="utf-8",
    )
    entries = load_backtracks(bt_path)
    assert [e.id for e in entries] == ["EXP-01", "bt-002", "BT-001", "BT-003"]
    exp = next(e for e in entries if e.id == "EXP-01")
    assert "<!-- keep literal comment -->" in exp.reason_ruled_out
    prose = next(e for e in entries if e.id == "BT-001")
    assert prose.title == "Dense Lanczos diverged"
    assert "Memory blew up" in prose.reason_ruled_out
    assert "matrix-free" in prose.reconsider_when
    bt3 = next(e for e in entries if e.id == "BT-003")
    assert bt3.title == "BT-003"
