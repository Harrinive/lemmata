"""Offline unit tests for lemmata-upstream (registry, checker, swap planner, dashboard, CLI)."""

from __future__ import annotations

import base64
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from lemmata_core import HealthLevel, RepoRole, UpstreamEntry
from lemmata_upstream import (
    KNOWN_CAPABILITIES,
    GhCliFetcher,
    OfflineFetcher,
    RepoSnapshot,
    UpstreamRegistry,
    app,
    build_status_report,
    build_swap_plan,
    check_all,
    check_entry,
    commits_match,
    evaluate_entry,
    filter_entries,
    infer_spdx_from_license_text,
    licenses_match,
    load_registry,
    load_status_report,
    normalize_spdx_license,
    render_dashboard,
    save_registry,
    save_status_report,
    sync_from_audit_index,
    write_dashboard,
)
from pydantic import ValidationError
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER = CliRunner()
FIXED_NOW = datetime(2026, 12, 19, 12, 0, 0, tzinfo=UTC)


class FakeFetcher:
    """Deterministic in-memory GitHubFetcher for offline tests."""

    def __init__(self, snapshots: dict[str, RepoSnapshot | Exception]) -> None:
        self._snapshots = snapshots

    def fetch(self, repo: str) -> RepoSnapshot:
        outcome = self._snapshots[repo]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _make_entry(**overrides: Any) -> UpstreamEntry:
    base: dict[str, Any] = {
        "repo": "hotic/acpira",
        "capability": "shell",
        "role": RepoRole.BACKBONE,
        "expected_license": "MIT",
        "audited_commit": "f0ed7d8",
        "pinned_version": "v2.2.2",
        "audit_doc": "docs/study/02-repo-audits/hotic--acpira.md",
        "stale_after_days": 90,
        "replacement_candidates": ["deepseek-ai/deepseek-harness", "spacering-net/codeg"],
        "swap_playbook": "upstream/swap-playbooks/shell-acpira-to-deepseek-harness.md",
    }
    base.update(overrides)
    return UpstreamEntry.model_validate(base)


# ---------------------------------------------------------------------------
# 1. Registry validation, persistence & audit index synchronization
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_workspace_registry_is_valid_complete_and_grounded() -> None:
    registry_path = REPO_ROOT / "upstream" / "registry.yaml"
    index_path = REPO_ROOT / "docs" / "study" / "02-repo-audits" / "_scores_index.json"

    reg = load_registry(registry_path)
    assert 25 <= len(reg.entries) <= 35

    caps = set(reg.capabilities())
    assert set(KNOWN_CAPABILITIES).issubset(caps)

    roles = {e.role for e in reg.entries}
    assert roles == {
        RepoRole.BACKBONE,
        RepoRole.PRIMARY,
        RepoRole.FALLBACK,
        RepoRole.BORROWED,
        RepoRole.WATCHLIST,
    }

    for entry in reg.entries:
        assert entry.audit_doc is not None
        assert (REPO_ROOT / entry.audit_doc).is_file(), f"Missing audit doc for {entry.repo}"
        if entry.swap_playbook:
            assert (REPO_ROOT / entry.swap_playbook).is_file(), (
                f"Missing swap playbook for {entry.repo}: {entry.swap_playbook}"
            )

    _, changes = sync_from_audit_index(reg, index_path=index_path)
    assert changes == [], f"Registry drifted from _scores_index.json: {changes}"


@pytest.mark.unit
def test_registry_validation_rejects_bad_entries() -> None:
    with pytest.raises(ValidationError, match="Duplicate repository"):
        UpstreamRegistry(entries=[_make_entry(repo="Owner/App"), _make_entry(repo="owner/app")])

    with pytest.raises(ValidationError, match="Invalid repo slug"):
        UpstreamRegistry(entries=[_make_entry(repo="not-a-valid-slug")])

    with pytest.raises(ValidationError, match="stale_after_days"):
        UpstreamRegistry(entries=[_make_entry(stale_after_days=0)])

    with pytest.raises(ValidationError, match="expected_license"):
        UpstreamRegistry(entries=[_make_entry(expected_license="   ")])

    with pytest.raises(ValidationError, match="invalid replacement candidate"):
        UpstreamRegistry(entries=[_make_entry(replacement_candidates=["bad_candidate"])])


@pytest.mark.unit
def test_registry_round_trip_and_numeric_sha_coercion(tmp_path: Path) -> None:
    raw_yaml = """
schema_version: 1
entries:
  - repo: ksterx/srunx
    capability: hpc_runner
    role: primary
    expected_license: Apache-2.0
    audited_commit: 7919701
    stale_after_days: 120
"""
    reg_file = tmp_path / "registry.yaml"
    reg_file.write_text(raw_yaml, encoding="utf-8")

    loaded = load_registry(reg_file)
    assert len(loaded.entries) == 1
    assert loaded.entries[0].audited_commit == "7919701"

    saved_path = tmp_path / "saved.yaml"
    save_registry(loaded, saved_path)
    reloaded = load_registry(saved_path)
    assert reloaded.entries == loaded.entries


@pytest.mark.unit
def test_sync_from_audit_index_updates_fields_and_normalizes_license(tmp_path: Path) -> None:
    index_data = {
        "balerat--sillon": {
            "repo": "balerat/sillon",
            "file_slug": "balerat--sillon",
            "commit_sha": "9c804b5",
            "verified_license": "Apache-2.0 (root LICENSE; skip LGPL [gui])",
        },
        "glotzerlab--row": {
            "repo": "glotzerlab/row",
            "file_slug": "glotzerlab--row",
            "commit_sha": "0109dfe",
            "verified_license": "BSD-3",
        },
    }
    index_file = tmp_path / "_scores_index.json"
    index_file.write_text(json.dumps(index_data), encoding="utf-8")

    reg = UpstreamRegistry(
        entries=[
            _make_entry(
                repo="balerat/sillon",
                capability="sim_store",
                role=RepoRole.PRIMARY,
                expected_license="MIT",
                audited_commit="0000000",
                audit_doc=None,
            ),
            _make_entry(
                repo="glotzerlab/row",
                capability="hpc_runner",
                role=RepoRole.FALLBACK,
                expected_license="MIT",
                audited_commit=None,
                audit_doc=None,
            ),
            _make_entry(
                repo="unknown/missing",
                capability="canvas",
                role=RepoRole.WATCHLIST,
                expected_license="MIT",
            ),
        ]
    )

    updated, changes = sync_from_audit_index(reg, index_path=index_file, overwrite_license=True)
    by_repo = updated.by_repo()

    assert by_repo["balerat/sillon"].audited_commit == "9c804b5"
    assert by_repo["balerat/sillon"].audit_doc == "docs/study/02-repo-audits/balerat--sillon.md"
    assert by_repo["balerat/sillon"].expected_license == "Apache-2.0"
    assert by_repo["glotzerlab/row"].expected_license == "BSD-3-Clause"
    assert any("MISS unknown/missing" in c for c in changes)
    assert normalize_spdx_license("Apache-2.0 (note)") == "Apache-2.0"
    assert normalize_spdx_license(None) == "NOASSERTION"


@pytest.mark.unit
def test_filter_entries_by_role_and_capability() -> None:
    reg = UpstreamRegistry(
        entries=[
            _make_entry(repo="a/one", capability="shell", role=RepoRole.BACKBONE),
            _make_entry(repo="b/two", capability="shell", role=RepoRole.FALLBACK),
            _make_entry(repo="c/three", capability="sim_store", role=RepoRole.PRIMARY),
        ]
    )
    assert [e.repo for e in filter_entries(reg, role=RepoRole.BACKBONE)] == ["a/one"]
    assert [e.repo for e in filter_entries(reg, capability="shell")] == ["a/one", "b/two"]
    assert [e.repo for e in filter_entries(reg, role="fallback", capability="shell")] == ["b/two"]


# ---------------------------------------------------------------------------
# 2. Health classification, license drift, staleness & swap recommendations
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_evaluate_healthy_repo() -> None:
    entry = _make_entry()
    snap = RepoSnapshot(
        repo=entry.repo,
        archived=False,
        disabled=False,
        default_branch="main",
        latest_commit="f0ed7d8482f63ab876dcc0702b6d03bea8816712",
        latest_commit_date="2026-12-17T13:47:53Z",
        latest_release="v2.2.2",
        latest_release_date="2026-12-16T23:18:56Z",
        live_license="MIT",
        stars=28,
        open_issues=1,
    )
    res = evaluate_entry(entry, snap, now=FIXED_NOW)
    assert res.health == HealthLevel.HEALTHY
    assert res.days_since_commit == 1
    assert res.alerts == []
    assert res.suggested_swaps == []
    assert res.stars == 28
    assert res.open_issues == 1


@pytest.mark.unit
def test_evaluate_update_available_by_commit_and_by_release() -> None:
    entry = _make_entry(audited_commit="f0ed7d8", pinned_version="v2.2.2")

    # Newer commit SHA
    snap_commit = RepoSnapshot(
        repo=entry.repo,
        latest_commit="deadbeef1234567890",
        latest_commit_date="2026-12-19T06:00:00Z",
        latest_release="v2.2.2",
        live_license="MIT",
    )
    res_commit = evaluate_entry(entry, snap_commit, now=FIXED_NOW)
    assert res_commit.health == HealthLevel.UPDATE_AVAILABLE
    assert any("New upstream commits" in a for a in res_commit.alerts)
    assert res_commit.suggested_swaps == []

    # Same commit, newer release tag
    snap_release = RepoSnapshot(
        repo=entry.repo,
        latest_commit="f0ed7d8482f63ab",
        latest_commit_date="2026-12-18T12:00:00Z",
        latest_release="v2.3.0",
        live_license="MIT",
    )
    res_release = evaluate_entry(entry, snap_release, now=FIXED_NOW)
    assert res_release.health == HealthLevel.UPDATE_AVAILABLE
    assert any("New release v2.3.0" in a for a in res_release.alerts)
    assert res_release.suggested_swaps == []


@pytest.mark.unit
def test_evaluate_stale_repo_emits_swaps_and_playbook() -> None:
    entry = _make_entry(stale_after_days=90)
    snap = RepoSnapshot(
        repo=entry.repo,
        latest_commit="f0ed7d8",
        latest_commit_date="2026-06-01T00:00:00Z",
        latest_release="v2.2.2",
        live_license="MIT",
    )
    res = evaluate_entry(entry, snap, now=FIXED_NOW)
    assert res.health == HealthLevel.STALE
    assert res.days_since_commit == 201
    assert res.suggested_swaps == ["deepseek-ai/deepseek-harness", "spacering-net/codeg"]
    assert any("Stale repository" in a for a in res.alerts)
    assert any("Swap playbook available" in a for a in res.alerts)


@pytest.mark.unit
def test_evaluate_archived_and_disabled_repos() -> None:
    entry = _make_entry()
    snap_archived = RepoSnapshot(
        repo=entry.repo,
        archived=True,
        latest_commit="f0ed7d8",
        latest_commit_date="2026-12-18T00:00:00Z",
        live_license="GPL-3.0",  # Also license drifted -> ARCHIVED takes priority, both alerted
    )
    res_arch = evaluate_entry(entry, snap_archived, now=FIXED_NOW)
    assert res_arch.health == HealthLevel.ARCHIVED
    assert res_arch.archived is True
    assert any("archived" in a.lower() for a in res_arch.alerts)
    assert any("License drift" in a for a in res_arch.alerts)
    assert res_arch.suggested_swaps == ["deepseek-ai/deepseek-harness", "spacering-net/codeg"]

    snap_disabled = RepoSnapshot(
        repo=entry.repo,
        archived=False,
        disabled=True,
        latest_commit="f0ed7d8",
        latest_commit_date="2026-12-18T00:00:00Z",
        live_license="MIT",
    )
    res_dis = evaluate_entry(entry, snap_disabled, now=FIXED_NOW)
    assert res_dis.health == HealthLevel.ARCHIVED
    assert res_dis.archived is True
    assert any("disabled" in a.lower() for a in res_dis.alerts)


@pytest.mark.unit
def test_evaluate_license_changed_takes_priority_over_stale() -> None:
    entry = _make_entry(expected_license="MIT", stale_after_days=60)
    for bad_license in ("AGPL-3.0", "BSL-1.1", "NOASSERTION", None):
        snap = RepoSnapshot(
            repo=entry.repo,
            latest_commit="f0ed7d8",
            latest_commit_date="2026-01-01T00:00:00Z",
            live_license=bad_license,
        )
        res = evaluate_entry(entry, snap, now=FIXED_NOW)
        assert res.health == HealthLevel.LICENSE_CHANGED
        assert any("License drift" in a for a in res.alerts)
        assert any("Stale repository" in a for a in res.alerts)
        assert res.suggested_swaps == ["deepseek-ai/deepseek-harness", "spacering-net/codeg"]

    assert licenses_match("MIT OR Apache-2.0", "Apache-2.0") is True
    assert licenses_match("MIT/Apache-2.0", "MIT") is True
    assert licenses_match("MIT", "GPL-3.0") is False
    assert commits_match("f0ed7d8", "f0ed7d8482f63ab") is True
    assert commits_match("f0ed7d8", "aaaaaaa482f63ab") is False


@pytest.mark.unit
def test_check_entry_and_check_all_handle_unreachable_and_exceptions() -> None:
    e1 = _make_entry(repo="ok/repo")
    e2 = _make_entry(repo="err/repo", replacement_candidates=["fallback/repo"])
    e3 = _make_entry(repo="boom/repo", replacement_candidates=["fallback/two"])

    fetcher = FakeFetcher(
        {
            "ok/repo": RepoSnapshot(
                repo="ok/repo",
                latest_commit="f0ed7d8",
                latest_commit_date="2026-12-18T00:00:00Z",
                latest_release="v2.2.2",
                live_license="MIT",
            ),
            "err/repo": RepoSnapshot(repo="err/repo", error="HTTP 404 Not Found"),
            "boom/repo": RuntimeError("network timeout"),
        }
    )
    reg = UpstreamRegistry(entries=[e1, e2, e3])
    results = check_all(reg, fetcher=fetcher, max_workers=2, now=FIXED_NOW)

    assert [r.repo for r in results] == ["ok/repo", "err/repo", "boom/repo"]
    assert results[0].health == HealthLevel.HEALTHY
    assert results[1].health == HealthLevel.UNREACHABLE
    assert results[1].suggested_swaps == ["fallback/repo"]
    assert results[2].health == HealthLevel.UNREACHABLE
    assert "network timeout" in results[2].alerts[0]
    assert results[2].suggested_swaps == ["fallback/two"]

    single = check_entry(e3, fetcher, now=FIXED_NOW)
    assert single.health == HealthLevel.UNREACHABLE


# ---------------------------------------------------------------------------
# 3. GhCliFetcher mocked subprocess tests & SPDX text inference
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_gh_cli_fetcher_parses_live_json_and_handles_missing_release() -> None:
    apache_text = (
        "Apache License\nVersion 2.0, January 2004\n"
        "http://www.apache.org/licenses/LICENSE-2.0\n"
    )
    encoded_apache = base64.b64encode(apache_text.encode("utf-8")).decode("ascii")

    responses: dict[str, tuple[int, str, str]] = {
        "repos/psi-oss/get-physics-done": (
            0,
            json.dumps(
                {
                    "archived": False,
                    "disabled": False,
                    "default_branch": "main",
                    "pushed_at": "2026-07-23T09:43:48Z",
                    "stargazers_count": 990,
                    "open_issues_count": 46,
                    "license": {"spdx_id": "NOASSERTION"},
                }
            ),
            "",
        ),
        "repos/psi-oss/get-physics-done/license": (
            0,
            json.dumps({"content": encoded_apache}),
            "",
        ),
        "repos/psi-oss/get-physics-done/commits/main": (
            0,
            json.dumps(
                {
                    "sha": "0f41769abcdef123456",
                    "commit": {"committer": {"date": "2026-05-28T12:00:00Z"}},
                }
            ),
            "",
        ),
        "repos/psi-oss/get-physics-done/releases/latest": (
            1,
            "",
            "gh: Not Found (HTTP 404)",
        ),
    }

    def fake_runner(cmd: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        endpoint = cmd[2]
        rc, out, err = responses[endpoint]
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr=err)

    fetcher = GhCliFetcher(runner=fake_runner)
    snap = fetcher.fetch("psi-oss/get-physics-done")

    assert snap.error is None
    assert snap.live_license == "Apache-2.0"
    assert snap.latest_commit == "0f41769abcdef123456"
    assert snap.latest_commit_date == "2026-05-28T12:00:00Z"
    assert snap.latest_release is None
    assert snap.stars == 990
    assert snap.open_issues == 46


@pytest.mark.unit
def test_infer_spdx_rejects_restrictive_or_copyleft_text() -> None:
    bsl_text = "Business Source License 1.1\nNot Apache License Version 2.0"
    assert infer_spdx_from_license_text(bsl_text) is None

    agpl_text = "GNU AFFERO GENERAL PUBLIC LICENSE Version 3"
    assert infer_spdx_from_license_text(agpl_text) is None

    mit_text = (
        "MIT License\nPermission is hereby granted, free of charge, to any person...\n"
        'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.'
    )
    assert infer_spdx_from_license_text(mit_text) == "MIT"


@pytest.mark.unit
def test_gh_cli_fetcher_handles_missing_binary() -> None:
    def missing_runner(cmd: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("gh not installed")

    snap = GhCliFetcher(runner=missing_runner).fetch("hotic/acpira")
    assert snap.error is not None
    assert "not found" in snap.error


# ---------------------------------------------------------------------------
# 4. Swap planning & dashboard rendering
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_swap_plan_resolves_boundaries_and_playbooks() -> None:
    reg = load_registry(REPO_ROOT / "upstream" / "registry.yaml")

    for cap, expected_proto, expected_playbook in [
        ("shell", "AdapterSelection.shell", "shell-acpira-to-deepseek-harness.md"),
        ("hpc_runner", "HpcRunnerAdapter", "hpc-srunx-to-slurm-mcp-server.md"),
        ("sim_store", "SimulationStoreAdapter", "sim-sillon-to-trackio.md"),
        ("knowledge_graph", "KnowledgeGraphAdapter", "kg-lemmata-kg-to-trackinizer.md"),
    ]:
        plan = build_swap_plan(reg, cap, repo_root=REPO_ROOT)
        assert expected_proto in plan.boundary.protocol
        assert plan.playbook_path is not None
        assert expected_playbook in plan.playbook_path
        assert plan.playbook_content is not None
        assert "rollback" in plan.playbook_content.lower()

    override_plan = build_swap_plan(
        reg, "shell", target_repo="spacering-net/codeg", repo_root=REPO_ROOT
    )
    assert override_plan.target_repo == "spacering-net/codeg"

    with pytest.raises(ValueError, match="Unknown capability"):
        build_swap_plan(reg, "nonexistent_capability", repo_root=REPO_ROOT)


@pytest.mark.unit
def test_dashboard_rendering_covers_alerts_updates_and_capabilities(tmp_path: Path) -> None:
    entries = [
        _make_entry(repo="hotic/acpira", capability="shell", role=RepoRole.BACKBONE),
        _make_entry(
            repo="balerat/sillon",
            capability="sim_store",
            role=RepoRole.PRIMARY,
            expected_license="Apache-2.0",
            audited_commit="9c804b5",
            pinned_version=None,
            audit_doc="docs/study/02-repo-audits/balerat--sillon.md",
            replacement_candidates=["gradio-app/trackio"],
            swap_playbook="upstream/swap-playbooks/sim-sillon-to-trackio.md",
        ),
        _make_entry(
            repo="ksterx/srunx",
            capability="hpc_runner",
            role=RepoRole.PRIMARY,
            expected_license="Apache-2.0",
            audited_commit="7919701",
            pinned_version=None,
            audit_doc="docs/study/02-repo-audits/ksterx--srunx.md",
            replacement_candidates=["Charlie-Z-work/slurm-mcp-server"],
            swap_playbook="upstream/swap-playbooks/hpc-srunx-to-slurm-mcp-server.md",
        ),
        _make_entry(
            repo="marimo-team/marimo",
            capability="notebooks",
            role=RepoRole.PRIMARY,
            expected_license="Apache-2.0",
            audited_commit="461f02e",
            pinned_version=None,
            audit_doc="docs/study/02-repo-audits/marimo-team--marimo.md",
            replacement_candidates=[],
            swap_playbook=None,
        ),
    ]
    reg = UpstreamRegistry(entries=entries)
    fetcher = FakeFetcher(
        {
            "hotic/acpira": RepoSnapshot(
                repo="hotic/acpira",
                latest_commit="f0ed7d8",
                latest_commit_date="2026-12-18T00:00:00Z",
                latest_release="v2.2.2",
                live_license="MIT",
                stars=28,
                open_issues=1,
            ),
            "balerat/sillon": RepoSnapshot(
                repo="balerat/sillon",
                archived=True,
                latest_commit="9c804b5",
                latest_commit_date="2026-12-05T00:00:00Z",
                live_license="Apache-2.0",
                stars=1,
                open_issues=0,
            ),
            "ksterx/srunx": RepoSnapshot(
                repo="ksterx/srunx",
                latest_commit="7919701",
                latest_commit_date="2026-12-11T00:00:00Z",
                live_license="AGPL-3.0",
                stars=23,
                open_issues=7,
            ),
            "marimo-team/marimo": RepoSnapshot(
                repo="marimo-team/marimo",
                latest_commit="fffffff9999999",
                latest_commit_date="2026-12-19T05:00:00Z",
                latest_release="0.27.0",
                live_license="Apache-2.0",
                stars=24000,
                open_issues=500,
            ),
        }
    )
    results = check_all(reg, fetcher=fetcher, max_workers=1, now=FIXED_NOW)
    report = build_status_report(results, offline=False, now=FIXED_NOW)

    md = render_dashboard(report, registry=reg)
    assert "# Upstream Repo Radar Dashboard" in md
    assert "## Urgent Alerts & Swap Recommendations" in md
    assert "## Pending Upstream Updates" in md
    assert "balerat/sillon" in md
    assert "🗄️ archived" in md
    assert "🚨 `AGPL-3.0` (exp `Apache-2.0`)" in md
    assert "gradio-app/trackio" in md
    assert "Charlie-Z-work/slurm-mcp-server" in md
    assert "`461f02e` → `fffffff`" in md
    assert "../docs/study/02-repo-audits/hotic--acpira.md" in md
    assert "swap-playbooks/sim-sillon-to-trackio.md" in md

    status_file = tmp_path / "status.json"
    save_status_report(report, status_file)
    reloaded = load_status_report(status_file)
    assert reloaded.summary["archived"] == 1
    assert reloaded.summary["license_changed"] == 1
    assert reloaded.summary["update_available"] == 1
    assert reloaded.summary["healthy"] == 1

    out_md = tmp_path / "UPSTREAM_DASHBOARD.md"
    write_dashboard(reloaded, out_path=out_md, registry=reg)
    assert out_md.is_file()
    assert "# Upstream Repo Radar Dashboard" in out_md.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 5. CLI commands (100% offline) & LaunchAgent template validation
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_cli_list_check_offline_dashboard_and_swap_plan(tmp_path: Path) -> None:
    reg_path = REPO_ROOT / "upstream" / "registry.yaml"

    # list --role backbone --json
    res_list = RUNNER.invoke(
        app, ["list", "--registry", str(reg_path), "--role", "backbone", "--json"]
    )
    assert res_list.exit_code == 0, res_list.output
    data = json.loads(res_list.output)
    assert len(data) == 1
    assert data[0]["repo"] == "hotic/acpira"

    # check --offline --write-dashboard --json-out
    status_out = tmp_path / "status.json"
    dash_out = tmp_path / "DASHBOARD.md"
    res_check = RUNNER.invoke(
        app,
        [
            "check",
            "--registry",
            str(reg_path),
            "--offline",
            "--json-out",
            str(status_out),
            "--dashboard-out",
            str(dash_out),
        ],
    )
    assert res_check.exit_code == 0, res_check.output
    assert status_out.is_file()
    assert dash_out.is_file()
    status_payload = json.loads(status_out.read_text(encoding="utf-8"))
    assert status_payload["offline"] is True
    assert status_payload["summary"]["total"] == 35

    # dashboard subcommand from saved status JSON
    dash_rebuilt = tmp_path / "REBUILT.md"
    res_dash = RUNNER.invoke(
        app,
        [
            "dashboard",
            "--status",
            str(status_out),
            "--registry",
            str(reg_path),
            "--out",
            str(dash_rebuilt),
        ],
    )
    assert res_dash.exit_code == 0, res_dash.output
    assert "# Upstream Repo Radar Dashboard" in dash_rebuilt.read_text(encoding="utf-8")

    # swap-plan valid & invalid capability
    res_swap = RUNNER.invoke(
        app, ["swap-plan", "hpc_runner", "--registry", str(reg_path)]
    )
    assert res_swap.exit_code == 0, res_swap.output
    assert "HpcRunnerAdapter" in res_swap.output
    assert "Charlie-Z-work/slurm-mcp-server" in res_swap.output

    res_bad = RUNNER.invoke(
        app, ["swap-plan", "does_not_exist", "--registry", str(reg_path)]
    )
    assert res_bad.exit_code == 2


@pytest.mark.unit
def test_cli_check_fail_on_urgent_with_mocked_fetcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg_file = tmp_path / "registry.yaml"
    save_registry(UpstreamRegistry(entries=[_make_entry(repo="dead/repo")]), reg_file)

    class DeadFetcher:
        def fetch(self, repo: str) -> RepoSnapshot:
            return RepoSnapshot(
                repo=repo,
                archived=True,
                latest_commit="f0ed7d8",
                latest_commit_date="2026-12-01T00:00:00Z",
                live_license="MIT",
            )

    monkeypatch.setattr("lemmata_upstream.cli.GhCliFetcher", DeadFetcher)
    res = RUNNER.invoke(
        app,
        ["check", "--registry", str(reg_file), "--fail-on-urgent"],
    )
    assert res.exit_code == 2
    assert "Urgent Upstream Alerts" in res.output


@pytest.mark.unit
def test_offline_fetcher_uses_audit_commit_dates() -> None:
    reg = load_registry(REPO_ROOT / "upstream" / "registry.yaml")
    index_path = REPO_ROOT / "docs" / "study" / "02-repo-audits" / "_scores_index.json"
    fetcher = OfflineFetcher(reg, audit_index_path=index_path)

    snap = fetcher.fetch("hotic/acpira")
    assert snap.latest_commit == "f0ed7d8"
    assert snap.latest_commit_date == "2026-12-17T00:00:00Z"
    assert snap.live_license == "MIT"

    missing = fetcher.fetch("unknown/nope")
    assert missing.error is not None


@pytest.mark.unit
def test_launchd_template_and_installer_dry_run() -> None:
    tmpl = REPO_ROOT / "upstream" / "launchd" / "com.lemmata.upstream-check.plist.tmpl"
    installer = REPO_ROOT / "upstream" / "launchd" / "install-launchd.sh"
    assert tmpl.is_file()
    assert installer.is_file()
    assert os.access(installer, os.X_OK), "install-launchd.sh must be executable"

    proc = subprocess.run(
        [str(installer), "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "com.lemmata.upstream-check" in proc.stdout
    assert "lemmata-upstream" in proc.stdout
    assert "__REPO_ROOT__" not in proc.stdout
    assert "__UV_BIN__" not in proc.stdout
    assert "__ENV_PATH__" not in proc.stdout
