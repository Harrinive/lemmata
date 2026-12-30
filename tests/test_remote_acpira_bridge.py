"""Unit and integration tests for Remote-SSH VS Code <-> local Acpira bridge & runtime."""

from __future__ import annotations

import importlib.util
import io
import json
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from lemmata_cli.acpira_bridge import (
    MAX_BRIDGE_BODY_BYTES,
    MAX_QUOTE_DRAFTS,
    MAX_QUOTE_DRAFTS_BYTES,
    AcpiraLocalBridge,
    send_quote_to_acpira,
    start_crosscheck_in_acpira,
    validate_quote_drafts,
)
from lemmata_cli.view_server import dispatch_canvas_rpc
from lemmata_cli.vscode_workspace import (
    RemoteSSHWorkspace,
    format_remote_ssh_uri,
    format_vscode_ssh_remote_authority,
    normalize_workspace_key,
    parse_remote_ssh_workspace,
    parse_vscode_ssh_remote_authority,
)
from lemmata_cli.workbench_service import WorkbenchService
from lemmata_core import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    EpistemicStatus,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
)
from lemmata_kg import KnowledgeGraphEngine, list_active_work
from lemmata_runs import LemmataRunStore
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKBENCH_DIR = REPO_ROOT / "plugins" / "lemmata"


def _load_runtime_module() -> Any:
    mod_name = "_lemmata_runtime_remote_bridge_test"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, WORKBENCH_DIR / "runtime.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_acpira_plugin_module() -> Any:
    mod_name = "_lemmata_acpira_plugin_remote_test"
    existing = sys.modules.get(mod_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(mod_name, WORKBENCH_DIR / "acpira_plugin.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _reset_runtime_state(rt: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ACPIRA_HOME", str(tmp_path / "acpira-home"))
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")
    monkeypatch.setattr(rt.plugin, "engine_connected", True)
    monkeypatch.setattr(rt.plugin, "ui_open", lambda sid: True)
    monkeypatch.setattr(rt.plugin, "ui_composer", lambda text, **kwargs: True)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.plugin, "ui_post", lambda *args, **kwargs: None)
    monkeypatch.setattr(rt.curator_scheduler, "schedule", lambda *args, **kwargs: None)
    with rt.plugin._cwd_lock:
        rt.plugin._session_cwd_cache.clear()
        rt.plugin._last_active_cwd = None
        rt.plugin._last_active_session_id = None
        rt.plugin._last_active_session_by_cwd.clear()
    with rt._pending_quotes_lock:
        rt._pending_quoted_claims.clear()
    with rt._tracked_workspaces_lock:
        rt._tracked_activity_workspaces.clear()
    with rt._SSH_G_CACHE_LOCK:
        rt._SSH_G_CACHE.clear()


def _write_connections_json(acpira_home: Path, hosts: list[dict[str, Any]]) -> Path:
    acpira_home.mkdir(parents=True, exist_ok=True)
    path = acpira_home / "connections.json"
    path.write_text(json.dumps({"hosts": hosts}, indent=2) + "\n", encoding="utf-8")
    return path


def _make_noisy_png(path: Path, width: int, height: int) -> None:
    """Write a deterministic high-entropy PNG so raw size is substantial and shrinks on downscale."""
    import numpy as np

    rng = np.random.default_rng(42)
    arr = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")


# ---------------------------------------------------------------------------
# 1. vscode_workspace.py: authority inverse, canonical SSH URI, workspace key, %XX safety
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_parse_vscode_ssh_remote_authority_roundtrips_all_variants() -> None:
    cases = [
        RemoteSSHWorkspace(host="danyang-wsl", remote_path="/home/dychen/projects/leviathan"),
        RemoteSSHWorkspace(host="Mononoke", remote_path="/home/danyang/Projects/Fluxonium-Tree"),
        RemoteSSHWorkspace(host="cluster", remote_path="/srv/runs", user="researcher", port=2222),
        RemoteSSHWorkspace(host="::1", remote_path="/srv/work"),
        RemoteSSHWorkspace(host="::1", remote_path="/srv/work", port=2222),
        RemoteSSHWorkspace(host="::1", remote_path="/srv/work", user="alice", port=2200),
        RemoteSSHWorkspace(host="cafe", remote_path="/srv/work"),  # even-length hex hostname
        RemoteSSHWorkspace(host="lab+gpu", remote_path="/srv/work"),
    ]
    for remote in cases:
        auth = format_vscode_ssh_remote_authority(remote)
        assert parse_vscode_ssh_remote_authority(auth) == (remote.host, remote.user, remote.port)

    # Plain [user@]host[:port] and IPv6 bracket variants (not hex-encoded)
    assert parse_vscode_ssh_remote_authority("ssh-remote+lab-box") == ("lab-box", None, None)
    assert parse_vscode_ssh_remote_authority("ssh-remote+alice@cluster:2222") == (
        "cluster",
        "alice",
        2222,
    )
    assert parse_vscode_ssh_remote_authority("ssh-remote+[::1]:2222") == ("::1", None, 2222)
    assert parse_vscode_ssh_remote_authority("ssh-remote+alice@[::1]:2222") == (
        "::1",
        "alice",
        2222,
    )
    assert parse_vscode_ssh_remote_authority("ssh-remote+[::1]") == ("::1", None, None)

    # Invalid authorities return None
    for bad in (
        "",
        "wsl+Ubuntu",
        "ssh-remote+",
        "ssh-remote+-oProxyCommand=bad",
        "ssh-remote+host:99999",
        "ssh-remote+::1",
        "ssh-remote+7b7d",  # hex JSON `{}` missing hostName
    ):
        assert parse_vscode_ssh_remote_authority(bad) is None


@pytest.mark.unit
def test_format_remote_ssh_uri_normalize_workspace_key_and_percent_xx_safety(
    tmp_path: Path,
) -> None:
    assert (
        format_remote_ssh_uri(
            RemoteSSHWorkspace("Mononoke", "/home/danyang/Projects/Fluxonium-Tree/")
        )
        == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    )
    assert (
        format_remote_ssh_uri(RemoteSSHWorkspace("danyang-wsl", "/home/dychen/My Project/"))
        == "ssh://danyang-wsl/home/dychen/My Project"
    )
    assert format_remote_ssh_uri(RemoteSSHWorkspace("Mononoke", "/")) == "ssh://Mononoke/"
    assert (
        format_remote_ssh_uri(
            RemoteSSHWorkspace("cluster", "/srv//runs/./a/", user="researcher", port=2222)
        )
        == "ssh://researcher@cluster:2222/srv/runs/a"
    )
    assert (
        format_remote_ssh_uri(RemoteSSHWorkspace("::1", "/srv/work", port=2222))
        == "ssh://[::1]:2222/srv/work"
    )
    assert (
        format_remote_ssh_uri(RemoteSSHWorkspace("::1", "/srv/work"))
        == "ssh://[::1]/srv/work"
    )

    # Literal %XX in unencoded Acpira paths must NOT be corrupted
    p_pct25 = parse_remote_ssh_workspace("ssh://Mononoke/home/danyang/100%25_done")
    assert p_pct25 == RemoteSSHWorkspace("Mononoke", "/home/danyang/100%25_done")

    p_invalid_utf8 = parse_remote_ssh_workspace("ssh://Mononoke/home/danyang/run_%AB_test")
    assert p_invalid_utf8 == RemoteSSHWorkspace("Mononoke", "/home/danyang/run_%AB_test")

    p_mixed_space = parse_remote_ssh_workspace("ssh://Mononoke/home/danyang/My Project/50%20bar")
    assert p_mixed_space == RemoteSSHWorkspace("Mononoke", "/home/danyang/My Project/50%20bar")

    p_slash = parse_remote_ssh_workspace("ssh://Mononoke/home/danyang/a%2Fb")
    assert p_slash == RemoteSSHWorkspace("Mononoke", "/home/danyang/a%2Fb")

    p_nul = parse_remote_ssh_workspace("ssh://Mononoke/home/danyang/run_%00_test")
    assert p_nul == RemoteSSHWorkspace("Mononoke", "/home/danyang/run_%00_test")

    # Legacy percent-encoded spaces still decode cleanly
    p_legacy = parse_remote_ssh_workspace("ssh://lab-box/srv/workspaces/My%20Project/")
    assert p_legacy == RemoteSSHWorkspace("lab-box", "/srv/workspaces/My Project")

    # normalize_workspace_key handles both ssh:// URIs and local paths
    assert (
        normalize_workspace_key("SSH://Mononoke/home//danyang/./Projects/Fluxonium-Tree/")
        == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    )
    local_dir = tmp_path / "local_proj"
    local_dir.mkdir()
    assert normalize_workspace_key(str(local_dir)) == str(local_dir.resolve())
    assert normalize_workspace_key(None) is None
    assert normalize_workspace_key("   ") is None


# ---------------------------------------------------------------------------
# 2. service_mentions.py: portable mode, 16-item cap, 3.5 MB budget, downscaling
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_build_quote_drafts_portable_figures_budget_cap_and_downscaling(tmp_path: Path) -> None:
    ws = tmp_path / "proj"
    ws.mkdir()
    (ws / "figs").mkdir()

    # Small PNG + PDF + SVG figures
    small_png = ws / "figs" / "small.png"
    Image.new("RGB", (64, 48), color=(30, 80, 140)).save(small_png)
    pdf_fig = ws / "figs" / "spectrum.pdf"
    pdf_fig.write_bytes(b"%PDF-1.4\n%%EOF\n")
    svg_fig = ws / "figs" / "diagram.svg"
    svg_fig.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>", encoding="utf-8")

    # Seed study & claim metadata for figure enrichment
    store = LemmataRunStore(ws)
    store.log_run(
        RunCard(
            run_id="r1",
            name="flux_run",
            status=RunStatus.SUCCESS,
            overall_health=HealthStatus.PASS,
            parameters=ParameterSplit(physical={"phi_ext": 0.5}),
            tags=["study:Flux Sweep"],
            figures=["figs/small.png", "figs/spectrum.pdf"],
        )
    )
    eng = KnowledgeGraphEngine(ws)
    for i in range(20):
        eng.upsert_node(
            ClaimNode(
                id=f"C-{i:02d}",
                kind=ClaimKind.ANALYTIC,
                status=EpistemicStatus.ACCEPTED,
                title=f"Claim {i:02d}",
                statement=f"Statement for claim {i:02d}.",
                artifacts=[ArtifactRef(file="figs/diagram.svg", anchor="Circuit schematic")]
                if i == 0
                else [],
            ),
            actor="agent",
        )

    svc = WorkbenchService(ws)

    # Local mode (portable=False) preserves kind="file" for PDF
    local_pdf = svc.build_quote_drafts(
        'Figure "Spectrum" (figs/spectrum.pdf)',
        quote={"kind": "figure", "path": "figs/spectrum.pdf", "title": "Spectrum"},
        portable=False,
    )
    assert len(local_pdf) == 1
    assert local_pdf[0]["kind"] == "file"
    assert local_pdf[0]["uri"].startswith("file://")

    # Portable mode (portable=True) NEVER emits kind="file" with file:// URIs
    remote_pdf = svc.build_quote_drafts(
        'Figure "Spectrum" (figs/spectrum.pdf) from study "Flux Sweep"',
        quote={
            "kind": "figure",
            "path": "figs/spectrum.pdf",
            "title": "Spectrum",
            "caption": "Eigenenergies vs external flux.",
        },
        portable=True,
    )
    assert len(remote_pdf) == 1
    assert remote_pdf[0]["kind"] == "text"
    assert remote_pdf[0]["context"]["sourceId"] == "plugin:lemmata:figures"
    assert remote_pdf[0]["context"]["sourceName"] == "Lemmata · Figure"
    assert remote_pdf[0]["context"]["uri"] == "figs/spectrum.pdf"
    assert remote_pdf[0]["context"]["comment"] == "Spectrum"
    assert "Spectrum" in remote_pdf[0]["text"]
    assert "figs/spectrum.pdf" in remote_pdf[0]["text"]
    assert "Flux Sweep" in remote_pdf[0]["text"]
    assert "Eigenenergies vs external flux." in remote_pdf[0]["text"]

    # Portable mode enriches SVG from claim metadata too
    remote_svg = svc.build_quote_drafts(
        'Figure "Circuit" (figs/diagram.svg)',
        quote={"kind": "figure", "path": "figs/diagram.svg"},
        portable=True,
    )
    assert remote_svg[0]["kind"] == "text"
    assert remote_svg[0]["context"]["uri"] == "figs/diagram.svg"
    assert "file://" not in json.dumps(remote_svg)

    # Portable mode still inlines small raster PNG as kind="image"
    remote_png = svc.build_quote_drafts(
        'Figure "Small" (figs/small.png)',
        quote={"kind": "figure", "path": "figs/small.png"},
        portable=True,
    )
    assert remote_png[0]["kind"] == "image"
    assert remote_png[0]["mimeType"] == "image/png"

    # Large raster exceeding remaining budget is downscaled first, or falls back to portable text
    large_png = ws / "figs" / "large_hi_res.png"
    _make_noisy_png(large_png, 1800, 1200)
    raw_size = large_png.stat().st_size
    assert raw_size > 1_000_000

    # Set budget tighter than raw base64 (~raw_size * 4/3) but large enough for 800px downscale
    # Compute expected 800px size to choose a deterministic mid-range budget.
    with Image.open(large_png) as im:
        buf = io.BytesIO()
        im.resize((800, round(1200 * 800 / 1800)), Image.Resampling.LANCZOS).save(
            buf, format="PNG", optimize=True
        )
        downscaled_800_b64 = len(buf.getvalue()) * 4 // 3
    mid_budget = downscaled_800_b64 + 60_000
    assert mid_budget < raw_size * 4 // 3

    downscaled_drafts = svc.build_quote_drafts(
        'Figure "HiRes" (figs/large_hi_res.png)',
        quote={"kind": "figure", "path": "figs/large_hi_res.png", "title": "HiRes"},
        portable=True,
        max_inline_total_bytes=mid_budget,
    )
    assert len(downscaled_drafts) == 1
    assert downscaled_drafts[0]["kind"] == "image"
    assert (
        len(json.dumps(downscaled_drafts, separators=(",", ":")).encode("utf-8")) <= mid_budget
    )

    # When budget is too tight even after downscaling, portable=True emits rich text (not file://)
    tight_drafts = svc.build_quote_drafts(
        'Figure "HiRes" (figs/large_hi_res.png)',
        quote={"kind": "figure", "path": "figs/large_hi_res.png", "title": "HiRes"},
        portable=True,
        max_inline_total_bytes=5_000,
    )
    assert len(tight_drafts) == 1
    assert tight_drafts[0]["kind"] == "text"
    assert tight_drafts[0]["context"]["uri"] == "figs/large_hi_res.png"
    assert "file://" not in json.dumps(tight_drafts)

    # Enforce max_drafts=16 cap on 20 claims
    many_claims = svc.build_quote_drafts(
        "Batch 20 claims",
        claim_ids=[f"C-{i:02d}" for i in range(20)],
        portable=True,
        max_drafts=16,
    )
    assert len(many_claims) == 16

    # Cumulative batch budget across multiple figures keeps total <= max_inline_total_bytes
    second_large = ws / "figs" / "large_hi_res_2.png"
    _make_noisy_png(second_large, 1800, 1200)
    batch_budget = downscaled_800_b64 + 50_000  # enough for 1 downscaled PNG + text fallbacks, NOT 2 PNGs
    multi_fig_drafts = svc.build_quote_drafts(
        "Figures (3)",
        quote={
            "kind": "figures",
            "paths": [
                "figs/large_hi_res.png",
                "figs/large_hi_res_2.png",
                "figs/spectrum.pdf",
            ],
        },
        portable=True,
        max_drafts=16,
        max_inline_total_bytes=batch_budget,
    )
    assert len(multi_fig_drafts) == 3
    assert multi_fig_drafts[0]["kind"] == "image"
    assert multi_fig_drafts[1]["kind"] == "text"
    assert multi_fig_drafts[2]["kind"] == "text"
    assert "file://" not in json.dumps(multi_fig_drafts)
    assert (
        len(json.dumps(multi_fig_drafts, separators=(",", ":")).encode("utf-8")) <= batch_budget
    )


# ---------------------------------------------------------------------------
# 3. acpira_bridge.py: 6 MB limit, ssh:// cwd preservation, validation, 200 delivered=False
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_acpira_bridge_ssh_cwd_draft_validation_and_200_delivered_false(tmp_path: Path) -> None:
    assert MAX_BRIDGE_BODY_BYTES == 6 * 1024 * 1024
    assert MAX_QUOTE_DRAFTS == 16
    assert MAX_QUOTE_DRAFTS_BYTES == 4 * 1024 * 1024

    captured_quotes: list[dict[str, Any]] = []
    captured_verifies: list[dict[str, Any]] = []

    def _on_quote(
        text: str,
        cwd: str | None,
        claim_ids: list[str] | None = None,
        *,
        quote: dict[str, Any] | None = None,
        drafts: list[dict[str, Any]] | None = None,
        session_id: str | None = None,
        require_session: bool = False,
    ) -> dict[str, Any]:
        captured_quotes.append(
            {
                "text": text,
                "cwd": cwd,
                "claim_ids": claim_ids,
                "quote": quote,
                "drafts": drafts,
                "session_id": session_id,
                "require_session": require_session,
            }
        )
        if require_session and session_id is None:
            return {
                "delivered": False,
                "via": "clipboard_fallback",
                "session": None,
                "reason": "No matching Acpira session for workspace",
            }
        return {"session": session_id or "sess-remote-1"}

    def _on_verify(
        prompt: str,
        cwd: str,
        claim_id: str | None,
        *,
        claim_ids: list[str] | None = None,
        claim_title: str | None = None,
    ) -> dict[str, Any]:
        captured_verifies.append(
            {
                "prompt": prompt,
                "cwd": cwd,
                "claim_id": claim_id,
                "claim_ids": claim_ids,
                "claim_title": claim_title,
            }
        )
        return {"session": "sess-cc-1", "canonical_cwd": cwd}

    state_path = tmp_path / "bridge.json"
    bridge = AcpiraLocalBridge(
        on_quote=_on_quote,
        on_verify=_on_verify,
        state_path=state_path,
    )
    port, token = bridge.start()
    try:
        # 1. Remote ssh:// cwd is preserved and normalized (NOT mangled by Path.resolve())
        res_ok = send_quote_to_acpira(
            "Check [C-01]",
            cwd="ssh://Mononoke/home/danyang//Projects/Fluxonium-Tree/",
            claim_ids=["C-01"],
            drafts=[
                {
                    "kind": "text",
                    "name": "C-01",
                    "text": "[C-01] Parity splitting vanishes",
                    "context": {
                        "sourceId": "plugin:lemmata:claims",
                        "sourceName": "Lemmata · Claim",
                        "uri": "lemmata/claims/C-01.md",
                    },
                }
            ],
            session="sess-remote-42",
            require_session=True,
            state_path=state_path,
        )
        assert res_ok["delivered"] is True
        assert res_ok["session"] == "sess-remote-42"
        assert captured_quotes[-1]["cwd"] == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
        assert captured_quotes[-1]["session_id"] == "sess-remote-42"
        assert captured_quotes[-1]["require_session"] is True
        assert len(captured_quotes[-1]["drafts"]) == 1

        # 2. _post_bridge respects delivered=False inside an HTTP 200 JSON body
        res_miss = send_quote_to_acpira(
            "Check [C-01]",
            cwd="ssh://Mononoke/home/danyang/Projects/Unmatched",
            require_session=True,
            state_path=state_path,
        )
        assert res_miss["delivered"] is False
        assert res_miss["via"] == "clipboard_fallback"
        assert res_miss["session"] is None
        assert "No matching Acpira session" in res_miss["reason"]

        # 3. start_crosscheck_in_acpira preserves ssh:// cwd and forwards claim_title
        cc_res = start_crosscheck_in_acpira(
            "Cross-check [C-01]",
            cwd="ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree/",
            claim_id="C-01",
            claim_title="Half-flux parity splitting vanishes",
            state_path=state_path,
        )
        assert cc_res["delivered"] is True
        assert captured_verifies[-1]["cwd"] == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
        assert captured_verifies[-1]["claim_title"] == "Half-flux parity splitting vanishes"

        # 4. Boundary validation rejects invalid drafts with HTTP 400
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def _raw_post(body_obj: dict[str, Any]) -> int:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/quote",
                data=json.dumps(body_obj).encode("utf-8"),
                method="POST",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": f"127.0.0.1:{port}",
                },
            )
            try:
                with opener.open(req, timeout=3) as resp:
                    return int(resp.status)
            except urllib.error.HTTPError as exc:
                return int(exc.code)

        # Reject kind="file" on remote ssh:// cwd
        assert (
            _raw_post(
                {
                    "text": "fig",
                    "cwd": "ssh://Mononoke/home/danyang/proj",
                    "drafts": [{"kind": "file", "uri": "file:///home/danyang/a.pdf", "name": "a.pdf"}],
                }
            )
            == 400
        )
        # Allow kind="file" on local cwd
        assert (
            _raw_post(
                {
                    "text": "fig",
                    "cwd": str(tmp_path),
                    "drafts": [{"kind": "file", "uri": "file:///tmp/a.pdf", "name": "a.pdf"}],
                }
            )
            == 200
        )
        # Reject > 16 drafts
        assert (
            _raw_post(
                {
                    "text": "many",
                    "cwd": str(tmp_path),
                    "drafts": [{"kind": "text", "name": f"n{i}", "text": "x"} for i in range(17)],
                }
            )
            == 400
        )
        # Reject > 4 MB serialized drafts (within 6 MB HTTP body cap)
        assert (
            _raw_post(
                {
                    "text": "huge",
                    "cwd": "ssh://Mononoke/home/danyang/proj",
                    "drafts": [
                        {
                            "kind": "image",
                            "mimeType": "image/png",
                            "data": "A" * (4 * 1024 * 1024 + 100),
                            "name": "huge.png",
                        }
                    ],
                }
            )
            == 400
        )
        # Reject bad kind / non-list drafts
        assert _raw_post({"text": "bad", "drafts": "not-a-list"}) == 400
        assert _raw_post({"text": "bad", "drafts": [{"kind": "evil", "text": "x"}]}) == 400
        assert _raw_post({"text": "bad", "drafts": [{"kind": "text", "name": "", "text": "x"}]}) == 400

        # Direct validate_quote_drafts accepts a valid 2.5 MB image draft (proving >256 KB works over HTTP too!)
        big_ok_draft = {
            "kind": "image",
            "mimeType": "image/png",
            "data": "A" * (1_500_000),
            "name": "plot.png",
        }
        assert len(validate_quote_drafts([big_ok_draft], cwd="ssh://Mononoke/home/danyang/proj")) == 1
        assert (
            _raw_post(
                {
                    "text": "plot",
                    "cwd": "ssh://Mononoke/home/danyang/proj",
                    "drafts": [big_ok_draft],
                }
            )
            == 200
        )
    finally:
        bridge.stop()

    # 5. Backward compatibility with legacy 3-arg mock handlers
    legacy_q: list[tuple[str, str | None, list[str] | None]] = []
    legacy_v: list[tuple[str, str, str | None]] = []

    def _legacy_on_quote(
        text: str, cwd: str | None, claim_ids: list[str] | None
    ) -> dict[str, Any]:
        legacy_q.append((text, cwd, claim_ids))
        return {}

    def _legacy_on_verify(
        prompt: str, cwd: str, claim_id: str | None
    ) -> dict[str, Any]:
        legacy_v.append((prompt, cwd, claim_id))
        return {}

    legacy_bridge = AcpiraLocalBridge(
        on_quote=_legacy_on_quote,
        on_verify=_legacy_on_verify,
        state_path=tmp_path / "legacy-bridge.json",
    )
    legacy_bridge.start()
    try:
        r1 = send_quote_to_acpira(
            "hi",
            cwd="ssh://Mononoke/home/danyang/proj",
            claim_ids=["C-01"],
            drafts=[{"kind": "text", "name": "C-01", "text": "body"}],
            session="s1",
            require_session=True,
            state_path=tmp_path / "legacy-bridge.json",
        )
        assert r1["delivered"] is True
        assert legacy_q == [("hi", "ssh://Mononoke/home/danyang/proj", ["C-01"])]

        r2 = start_crosscheck_in_acpira(
            "check",
            cwd="ssh://Mononoke/home/danyang/proj",
            claim_id="C-01",
            claim_title="Title",
            state_path=tmp_path / "legacy-bridge.json",
        )
        assert r2["delivered"] is True
        assert legacy_v == [("check", "ssh://Mononoke/home/danyang/proj", "C-01")]
    finally:
        legacy_bridge.stop()


# ---------------------------------------------------------------------------
# 4. view_server.py: remote helper RPCs + require_session passthrough
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_view_server_remote_helper_rpcs_and_require_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "remote_ws"
    ws.mkdir()
    (ws / "figs").mkdir()
    (ws / "figs" / "spec.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")

    eng = KnowledgeGraphEngine(ws)
    eng.upsert_node(
        ClaimNode(
            id="C-01",
            kind=ClaimKind.ANALYTIC,
            status=EpistemicStatus.ACCEPTED,
            title="Half-flux parity splitting vanishes",
            statement="Exact symmetry at half flux quantum.",
        ),
        actor="agent",
    )

    # 1. acpira.prepare_quote returns portable drafts (no file:// URIs)
    pq = dispatch_canvas_rpc(
        ws,
        "acpira.prepare_quote",
        {
            "text": 'Figure "Spec" (figs/spec.pdf)',
            "quote": {"kind": "figure", "path": "figs/spec.pdf", "title": "Spec"},
        },
    )
    assert pq["text"] == 'Figure "Spec" (figs/spec.pdf)'
    assert pq["claim_ids"] == []
    assert len(pq["drafts"]) == 1
    assert pq["drafts"][0]["kind"] == "text"
    assert pq["drafts"][0]["context"]["uri"] == "figs/spec.pdf"
    assert "file://" not in json.dumps(pq["drafts"])

    # 2. acpira.prepare_crosscheck resolves claim_title from lemmata/claims/<id>.md
    pc = dispatch_canvas_rpc(
        ws,
        "acpira.prepare_crosscheck",
        {"prompt": "Cross-check [C-01]", "claim_id": "C-01"},
    )
    assert pc == {
        "prompt": "Cross-check [C-01]",
        "claim_id": "C-01",
        "claim_ids": ["C-01"],
        "claim_title": "Half-flux parity splitting vanishes",
    }

    # 3. acpira.record_remote_crosscheck writes active session + activity to workspace .lemmata/
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", "none")
    rec = dispatch_canvas_rpc(
        ws,
        "acpira.record_remote_crosscheck",
        {"session_id": "sess-remote-cc", "claim_id": "C-01"},
    )
    assert rec == {"recorded": True, "session_id": "sess-remote-cc"}
    active = list_active_work(ws)
    assert len(active) == 1
    assert active[0].id == "sess-remote-cc"
    assert active[0].role == "verify"
    assert active[0].state == "running"
    assert active[0].claim_ids == ["C-01"]
    assert "Half-flux parity splitting vanishes" in active[0].title
    active_sessions = json.loads((ws / ".lemmata" / "active_sessions.json").read_text("utf-8"))
    assert "sess-remote-cc" in active_sessions["sessions"]

    # 4. acpira.quote passes require_session through to send_quote_to_acpira
    seen_calls: list[dict[str, Any]] = []

    def _fake_send_quote(text: str, **kwargs: Any) -> dict[str, Any]:
        seen_calls.append({"text": text, **kwargs})
        return {"delivered": False, "via": "clipboard_fallback", "session": None}

    monkeypatch.setattr("lemmata_cli.view_server.send_quote_to_acpira", _fake_send_quote)
    q_res = dispatch_canvas_rpc(
        ws,
        "acpira.quote",
        {"text": "Quote [C-01]", "claim_ids": ["C-01"], "require_session": True},
    )
    assert q_res["delivered"] is False
    assert seen_calls[-1]["require_session"] is True


# ---------------------------------------------------------------------------
# 5. acpira_plugin.py: _normalize_cwd_key for ssh:// & session_start timeout=10.0
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_acpira_plugin_normalize_ssh_cwd_key_and_session_start_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mod = _load_acpira_plugin_module()
    p = mod.Plugin("lemmata")

    assert (
        p._normalize_cwd_key("ssh://Mononoke/home/danyang//Projects/./Fluxonium-Tree/")
        == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    )
    assert (
        p._normalize_cwd_key("SSH://danyang-wsl/home/dychen/My Project/")
        == "ssh://danyang-wsl/home/dychen/My Project"
    )
    assert p._normalize_cwd_key("ssh://Mononoke/") == "ssh://Mononoke/"
    assert p._normalize_cwd_key("ssh://Mononoke/home/danyang/100%25_done/") == (
        "ssh://Mononoke/home/danyang/100%25_done"
    )

    # note_active_session + get_last_active_session match regardless of trailing slash / `//`
    p.note_active_session("sess-1", "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree/")
    assert (
        p.get_last_active_session("ssh://Mononoke/home//danyang/./Projects/Fluxonium-Tree")
        == "sess-1"
    )

    # session_start uses timeout=10.0
    p.engine_connected = True
    seen_timeouts: list[float] = []

    def _fake_request(method: str, params: dict[str, Any] | None = None, *, timeout: float = 5.0) -> Any:
        seen_timeouts.append(timeout)
        return {"session": "sess-started"}

    monkeypatch.setattr(p, "request", _fake_request)
    sid = p.session_start(cwd="ssh://Mononoke/home/danyang/proj", prompt="Verify")
    assert sid == "sess-started"
    assert seen_timeouts == [10.0]


# ---------------------------------------------------------------------------
# 6. runtime.py: SSH host canonicalization, remote session matching, quote/verify/focus/prompt/RPCs
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_runtime_ssh_host_resolver_three_tiers_and_ttl_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = _load_runtime_module()
    _reset_runtime_state(rt, monkeypatch, tmp_path)
    acpira_home = tmp_path / "acpira-home"
    _write_connections_json(
        acpira_home,
        [
            {"alias": "Mononoke", "machineId": "m1"},
            {"alias": "danyang-wsl", "machineId": "m2"},
            {"alias": "disabled-box", "machineId": "m3", "enabled": False},
        ],
    )

    ssh_g_calls: list[list[str]] = []

    def _fake_run(cmd: list[str], **kwargs: Any) -> Any:
        ssh_g_calls.append(cmd)
        target = cmd[-1]
        port_override = cmd[cmd.index("-p") + 1] if "-p" in cmd else "22"
        if target == "Mononoke":
            stdout = "user danyang\nhostname mononoke.phys.northwestern.edu\nport 22\n"
        elif target in {
            "mononoke.phys.northwestern.edu",
            "danyang@mononoke.phys.northwestern.edu",
            "alt-mono",
        }:
            user = "danyang"
            stdout = f"user {user}\nhostname MONONOKE.PHYS.NORTHWESTERN.EDU\nport {port_override}\n"
        elif target == "other@mononoke.phys.northwestern.edu":
            stdout = f"user other\nhostname mononoke.phys.northwestern.edu\nport {port_override}\n"
        elif target == "danyang-wsl":
            stdout = "user dychen\nhostname 10.0.0.5\nport 22\n"
        else:
            return subprocess.CompletedProcess(cmd, 255, stdout="", stderr="err")
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(rt.subprocess, "run", _fake_run)

    # Tier 1: exact alias (no ssh -G needed)
    c1 = rt._canonicalize_remote_ssh_workspace(RemoteSSHWorkspace("Mononoke", "/home/danyang/p"))
    assert c1 == RemoteSSHWorkspace("Mononoke", "/home/danyang/p")
    assert ssh_g_calls == []

    # Tier 2: unambiguous case-insensitive alias (no ssh -G needed)
    c2 = rt._canonicalize_remote_ssh_workspace(RemoteSSHWorkspace("mononoke", "/home/danyang/p"))
    assert c2 == RemoteSSHWorkspace("Mononoke", "/home/danyang/p")
    assert ssh_g_calls == []

    # Disabled host is ignored
    assert "disabled-box" not in rt._load_acpira_connection_hosts()

    # Tier 3: FQDN -> alias via local ssh -G on (hostname.lower(), port) + compatible user
    c3 = rt._canonicalize_remote_ssh_workspace(
        RemoteSSHWorkspace("mononoke.phys.northwestern.edu", "/home/danyang/p", user="danyang", port=22)
    )
    assert c3 == RemoteSSHWorkspace("Mononoke", "/home/danyang/p")
    calls_after_first = len(ssh_g_calls)
    assert calls_after_first > 0

    # TTL cache prevents redundant ssh -G invocations within 60 s
    c3_again = rt._canonicalize_remote_ssh_workspace(
        RemoteSSHWorkspace("mononoke.phys.northwestern.edu", "/home/danyang/p", user="danyang", port=22)
    )
    assert c3_again == RemoteSSHWorkspace("Mononoke", "/home/danyang/p")
    assert len(ssh_g_calls) == calls_after_first

    # Incompatible user does NOT match Mononoke
    c_bad_user = rt._canonicalize_remote_ssh_workspace(
        RemoteSSHWorkspace("mononoke.phys.northwestern.edu", "/home/danyang/p", user="other", port=22)
    )
    assert c_bad_user.host == "mononoke.phys.northwestern.edu"
    assert c_bad_user.user == "other"

    # Incompatible port does NOT match Mononoke
    c_bad_port = rt._canonicalize_remote_ssh_workspace(
        RemoteSSHWorkspace("mononoke.phys.northwestern.edu", "/home/danyang/p", user="danyang", port=2222)
    )
    assert c_bad_port.port == 2222

    # Graceful skip when ssh -G errors / times out
    with rt._SSH_G_CACHE_LOCK:
        rt._SSH_G_CACHE.clear()

    def _timeout_run(cmd: list[str], **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=1.5)

    monkeypatch.setattr(rt.subprocess, "run", _timeout_run)
    c_timeout = rt._canonicalize_remote_ssh_workspace(
        RemoteSSHWorkspace("unknown-host.example.com", "/srv/proj")
    )
    assert c_timeout == RemoteSSHWorkspace("unknown-host.example.com", "/srv/proj")


@pytest.mark.unit
def test_runtime_find_matching_session_id_remote_exact_nested_and_trivial_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = _load_runtime_module()
    _reset_runtime_state(rt, monkeypatch, tmp_path)
    _write_connections_json(
        tmp_path / "acpira-home",
        [{"alias": "Mononoke", "machineId": "m1"}],
    )

    all_sessions = [
        {
            "id": "sess-root",
            "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree",
            "updatedAt": "2026-12-30T10:00:00Z",
        },
        {
            "id": "sess-home",
            "cwd": "ssh://Mononoke/home/danyang",
            "updatedAt": "2026-12-30T11:00:00Z",
        },
        {
            "id": "sess-srv-root",
            "cwd": "ssh://Mononoke/srv",
            "updatedAt": "2026-12-30T11:00:00Z",
        },
        {
            "id": "sess-other-host",
            "cwd": "ssh://OtherBox/home/danyang/Projects/Fluxonium-Tree",
            "updatedAt": "2026-12-30T12:00:00Z",
        },
    ]

    # Mimic real Acpira strict byte-for-byte memcmp in session_list(cwd=...)
    def _strict_session_list(cwd: str | None = None) -> list[dict[str, Any]]:
        if cwd is None:
            return list(all_sessions)
        return [s for s in all_sessions if s["cwd"] == cwd]

    monkeypatch.setattr(rt.plugin, "session_list", _strict_session_list)
    monkeypatch.setattr(rt, "_query_ssh_g_endpoint", lambda *args, **kwargs: None)

    # Exact match with case mismatch + trailing slash
    assert (
        rt._find_matching_session_id("ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/")
        == "sess-root"
    )

    # Tier 2 nested subfolder match (VS Code on subfolder, Acpira on project root)
    assert (
        rt._find_matching_session_id(
            "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree/benchmarks/sweep"
        )
        == "sess-root"
    )

    # Trivial roots (/home/<user>, /srv, /, /Users/<user>, /tmp, /var, /opt, /root) must NOT match nested subpaths
    assert (
        rt._find_matching_session_id("ssh://Mononoke/home/danyang/UnrelatedRepo")
        is None
    )
    assert rt._find_matching_session_id("ssh://Mononoke/srv/other-project") is None

    for trivial in (
        "/",
        "/home",
        "/Users",
        "/root",
        "/tmp",
        "/srv",
        "/var",
        "/opt",
        "/home/danyang",
        "/Users/harry",
    ):
        assert rt._is_non_trivial_remote_root(rt.PurePosixPath(trivial)) is False

    for valid_root in ("/home/danyang/Projects", "/Users/harry/work", "/srv/projects"):
        assert rt._is_non_trivial_remote_root(rt.PurePosixPath(valid_root)) is True


@pytest.mark.unit
def test_runtime_quote_require_session_prebuilt_drafts_and_no_pending_remote_claims(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = _load_runtime_module()
    _reset_runtime_state(rt, monkeypatch, tmp_path)

    composer_calls: list[dict[str, Any]] = []
    toasts: list[str] = []

    def _record_composer(text: str | None, **kwargs: Any) -> bool:
        composer_calls.append({"text": text, **kwargs})
        return True

    monkeypatch.setattr(rt.plugin, "ui_composer", _record_composer)
    monkeypatch.setattr(rt.plugin, "ui_toast", lambda text, **kwargs: toasts.append(text))
    monkeypatch.setattr(rt.plugin, "session_list", lambda cwd=None: [])

    # 1. require_session=True + no matching session -> NO ui_composer call, NO toast, clipboard_fallback
    res_miss = rt._handle_bridge_quote(
        "Check [C-01]",
        "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree",
        claim_ids=["C-01"],
        require_session=True,
    )
    assert res_miss == {
        "delivered": False,
        "via": "clipboard_fallback",
        "session": None,
        "reason": "No matching Acpira session for workspace",
    }
    assert composer_calls == []
    assert toasts == []
    assert rt._snapshot_tracked_workspaces() == []

    # 2. Matching remote session + prebuilt drafts -> uses drafts, skips _pending_quoted_claims
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [
            {"id": "sess-mono-1", "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"}
        ],
    )
    prebuilt = [
        {
            "kind": "text",
            "name": "C-01",
            "text": "[C-01] Rich remote claim body",
            "context": {
                "sourceId": "plugin:lemmata:claims",
                "sourceName": "Lemmata · Claim",
                "uri": "lemmata/claims/C-01.md",
            },
        }
    ]
    res_hit = rt._handle_bridge_quote(
        "Check [C-01]",
        "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree",
        claim_ids=["C-01"],
        drafts=prebuilt,
        require_session=True,
    )
    assert res_hit == {"session": "sess-mono-1"}
    assert len(composer_calls) == 1
    assert composer_calls[0]["session"] == "sess-mono-1"
    assert composer_calls[0]["attachments"] == prebuilt
    assert toasts == ["Quoted in composer"]
    assert rt._snapshot_tracked_workspaces() == []
    with rt._pending_quotes_lock:
        assert "sess-mono-1" not in rt._pending_quoted_claims


@pytest.mark.unit
def test_runtime_verify_focus_prompt_and_rpcs_for_remote_ssh_workspaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = _load_runtime_module()
    _reset_runtime_state(rt, monkeypatch, tmp_path)
    _write_connections_json(
        tmp_path / "acpira-home",
        [{"alias": "Mononoke", "machineId": "m1"}],
    )

    # 1. _handle_bridge_verify canonicalizes remote cwd, never mangles ssh:// via Path, returns canonical_cwd
    started_calls: list[dict[str, Any]] = []

    def _record_session_start(**kwargs: Any) -> str:
        started_calls.append(kwargs)
        return "sess-remote-verify"

    monkeypatch.setattr(rt.plugin, "session_start", _record_session_start)
    v_res = rt._handle_bridge_verify(
        "Cross-check [C-01]",
        "ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/",
        "C-01",
        claim_title="Half-flux parity splitting vanishes",
    )
    assert v_res == {
        "session": "sess-remote-verify",
        "claim_id": "C-01",
        "claim_ids": ["C-01"],
        "opened": True,
        "canonical_cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree",
    }
    assert started_calls[-1]["cwd"] == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    assert (
        rt.plugin.get_cached_session_cwd("sess-remote-verify")
        == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    )
    assert (
        rt.plugin.get_last_active_session("ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree")
        == "sess-remote-verify"
    )
    assert rt._snapshot_tracked_workspaces() == []

    # 2. _handle_bridge_focus resolves real cwd via cache -> session_get -> sessions.db (NEVER get_last_active_cwd!)
    rt.plugin.set_last_active_cwd("/some/unrelated/local/project")
    monkeypatch.setattr(rt.plugin, "session_get", lambda sid, turns=0: None)

    # Uncached unknown session must NOT poison _session_cwd_cache or _last_active_session_by_cwd
    rt._handle_bridge_focus("sess-unknown")
    assert rt.plugin.get_cached_session_cwd("sess-unknown") is None
    assert rt.plugin.get_last_active_session("/some/unrelated/local/project") is None

    # Resolve via session_get when uncached
    monkeypatch.setattr(
        rt.plugin,
        "session_get",
        lambda sid, turns=0: {"id": sid, "cwd": "ssh://Mononoke/home/danyang/Projects/Two"}
        if sid == "sess-from-engine"
        else None,
    )
    rt._handle_bridge_focus("sess-from-engine")
    assert (
        rt.plugin.get_cached_session_cwd("sess-from-engine")
        == "ssh://Mononoke/home/danyang/Projects/Two"
    )
    assert (
        rt.plugin.get_last_active_session("ssh://Mononoke/home/danyang/Projects/Two")
        == "sess-from-engine"
    )

    # Resolve via SQLite sessions.db when session_get returns None
    db_path = tmp_path / "sessions.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE session (id TEXT PRIMARY KEY NOT NULL, summary TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO session (id, summary) VALUES (?, ?)",
            (
                "sess-from-db",
                json.dumps({"id": "sess-from-db", "cwd": "ssh://Mononoke/home/danyang/FromDB"}),
            ),
        )
        conn.commit()
    monkeypatch.setenv("LEMMATA_ACPIRA_SESSIONS_DB", str(db_path))
    rt._handle_bridge_focus("sess-from-db")
    assert (
        rt.plugin.get_cached_session_cwd("sess-from-db")
        == "ssh://Mononoke/home/danyang/FromDB"
    )
    assert (
        rt.plugin.get_last_active_session("ssh://Mononoke/home/danyang/FromDB")
        == "sess-from-db"
    )

    # 3. on_prompt updates active session tracking and pops pending quotes for RemoteSSHWorkspace
    with rt._pending_quotes_lock:
        rt._pending_quoted_claims["sess-remote-B"] = (time.monotonic(), ["C-01"])
    prompt_out = rt.on_prompt(
        {
            "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree/",
            "session": "sess-remote-B",
            "text": "Run convergence sweep",
        }
    )
    assert prompt_out is None
    assert (
        rt.plugin.get_cached_session_cwd("sess-remote-B")
        == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    )
    assert (
        rt.plugin.get_last_active_session("ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree")
        == "sess-remote-B"
    )
    with rt._pending_quotes_lock:
        assert "sess-remote-B" not in rt._pending_quoted_claims

    # 4. rpc_acpira_quote, rpc_acpira_crosscheck, rpc_acpira_focus preserve ssh:// via resolve_cwd_raw
    monkeypatch.setattr(
        rt.plugin,
        "session_list",
        lambda cwd=None: [
            {"id": "sess-remote-B", "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"}
        ],
    )
    rpc_q = rt.rpc_acpira_quote(
        {
            "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree/",
            "text": "Quote via RPC",
            "require_session": True,
        }
    )
    assert rpc_q["delivered"] is True
    assert rpc_q["session"] == "sess-remote-B"

    rpc_cc = rt.rpc_acpira_crosscheck(
        {
            "cwd": "ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/",
            "prompt": "Cross-check via RPC",
            "claim_id": "C-01",
            "claim_title": "Parity symmetry",
        }
    )
    assert rpc_cc["delivered"] is True
    assert rpc_cc["canonical_cwd"] == "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"

    rpc_f = rt.rpc_acpira_focus(
        {
            "cwd": "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree",
            "session_id": "sess-remote-B",
        }
    )
    assert rpc_f == {"delivered": True, "via": "acpira", "session_id": "sess-remote-B"}


@pytest.mark.unit
def test_end_to_end_remote_http_bridge_to_runtime_quote_crosscheck_focus_and_prompt_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lemmata_cli.acpira_bridge import focus_session_in_acpira

    rt = _load_runtime_module()
    _reset_runtime_state(rt, monkeypatch, tmp_path)
    _write_connections_json(
        tmp_path / "acpira-home",
        [{"alias": "Mononoke", "machineId": "m1"}],
    )

    remote_cwd = "ssh://Mononoke/home/danyang/Projects/Fluxonium-Tree"
    sessions_state: list[dict[str, Any]] = []
    composer_calls: list[dict[str, Any]] = []
    started_calls: list[dict[str, Any]] = []
    opened_sids: list[str] = []

    def _session_list(cwd: str | None = None) -> list[dict[str, Any]]:
        if cwd is None:
            return list(sessions_state)
        return [s for s in sessions_state if s["cwd"] == cwd]

    def _ui_composer(text: str | None, **kwargs: Any) -> bool:
        composer_calls.append({"text": text, **kwargs})
        return True

    def _session_start(**kwargs: Any) -> str:
        started_calls.append(kwargs)
        return "sess-remote-cc-9"

    def _ui_open(sid: str) -> bool:
        opened_sids.append(sid)
        return True

    monkeypatch.setattr(rt.plugin, "session_list", _session_list)
    monkeypatch.setattr(rt.plugin, "ui_composer", _ui_composer)
    monkeypatch.setattr(rt.plugin, "session_start", _session_start)
    monkeypatch.setattr(rt.plugin, "ui_open", _ui_open)
    monkeypatch.setattr(rt.plugin, "session_get", lambda sid, turns=0: None)

    state_file = tmp_path / "bridge.json"
    bridge = AcpiraLocalBridge(
        on_quote=rt._handle_bridge_quote,
        on_verify=rt._handle_bridge_verify,
        on_focus=rt._handle_bridge_focus,
        state_path=state_file,
    )
    bridge.start()
    try:
        # 1. No live session + require_session=True -> HTTP 200 with delivered=False (no unfocused drop)
        miss = send_quote_to_acpira(
            "Quote [C-01]",
            cwd="ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/",
            require_session=True,
            state_path=state_file,
        )
        assert miss["delivered"] is False
        assert miss["via"] == "clipboard_fallback"
        assert miss["session"] is None
        assert composer_calls == []

        # 2. Two remote sessions exist; on_prompt on sess-B routes the next quote to sess-B (not stale sess-A)
        sessions_state.extend(
            [
                {"id": "sess-A", "cwd": remote_cwd, "updatedAt": "2026-12-30T10:00:00Z"},
                {"id": "sess-B", "cwd": remote_cwd, "updatedAt": "2026-12-30T09:00:00Z"},
            ]
        )
        rt.on_prompt({"cwd": f"{remote_cwd}/", "session": "sess-B", "text": "Hello"})
        hit = send_quote_to_acpira(
            "Quote [C-01]",
            cwd="ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/benchmarks/",
            claim_ids=["C-01"],
            drafts=[{"kind": "text", "name": "C-01", "text": "[C-01] Body"}],
            require_session=True,
            state_path=state_file,
        )
        assert hit["delivered"] is True
        assert hit["via"] == "acpira"
        assert hit["session"] == "sess-B"
        assert composer_calls[-1]["session"] == "sess-B"
        assert composer_calls[-1]["attachments"] == [
            {"kind": "text", "name": "C-01", "text": "[C-01] Body"}
        ]

        # 3. Cross-check canonicalizes remote host alias and returns canonical_cwd
        cc = start_crosscheck_in_acpira(
            "Cross-check [C-01]",
            cwd="ssh://mononoke/home/danyang/Projects/Fluxonium-Tree/",
            claim_id="C-01",
            claim_title="Parity symmetry",
            state_path=state_file,
        )
        assert cc["delivered"] is True
        assert cc["session"] == "sess-remote-cc-9"
        assert cc["canonical_cwd"] == remote_cwd
        assert started_calls[-1]["cwd"] == remote_cwd

        # 4. Focus opens session cleanly
        foc = focus_session_in_acpira("sess-remote-cc-9", state_path=state_file)
        assert foc["delivered"] is True
        assert foc["session_id"] == "sess-remote-cc-9"
        assert opened_sids[-1] == "sess-remote-cc-9"
    finally:
        bridge.stop()

