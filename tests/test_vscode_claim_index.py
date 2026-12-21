from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_SOURCE = REPO_ROOT / "vscode-extension" / "src" / "claimFileIndex.ts"
PACKAGE_JSON_PATH = REPO_ROOT / "vscode-extension" / "package.json"
ESBUILD_BIN = REPO_ROOT / "vscode-extension" / "node_modules" / ".bin" / "esbuild"

NODE_RUNNER_SCRIPT = """
const mod = require(process.argv[2]);

function main() {
  const workspaceRoot = process.argv[3];
  const lookupPaths = JSON.parse(process.argv[4]);
  const index = mod.buildClaimFileIndex(workspaceRoot);
  const lookups = {};
  for (const p of lookupPaths) {
    lookups[p] = mod.lookupClaimsForPath(index, p);
  }
    process.stdout.write(
      JSON.stringify({
        workspaceRoot: index.workspaceRoot,
        hasKnowledgeDir: index.hasKnowledgeDir,
        knowledgeDirPaths: index.knowledgeDirPaths,
        claimCount: index.claimCount,
        mappedPaths: index.mappedPaths,
        lookups,
      }) + '\\n',
    );
}

main();
""".lstrip()


@dataclass(frozen=True)
class IndexBundle:
    node_bin: str
    bundle_js: Path
    runner_js: Path


@pytest.fixture(scope="module")
def compiled_claim_index(tmp_path_factory: pytest.TempPathFactory) -> IndexBundle:
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node executable is required to run ClaimFileIndex tests")
    if not ESBUILD_BIN.is_file():
        pytest.skip(f"esbuild binary not found at {ESBUILD_BIN}")

    build_dir = tmp_path_factory.mktemp("vscode_claim_index_bundle")
    bundle_js = build_dir / "claimFileIndex.cjs"
    runner_js = build_dir / "runIndex.cjs"

    proc = subprocess.run(
        [
            str(ESBUILD_BIN),
            str(INDEX_SOURCE),
            "--bundle",
            "--platform=node",
            "--format=cjs",
            "--target=node18",
            f"--outfile={bundle_js}",
        ],
        cwd=REPO_ROOT / "vscode-extension",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"esbuild failed bundling {INDEX_SOURCE} (rc={proc.returncode}):\n{proc.stderr}"
        )

    runner_js.write_text(NODE_RUNNER_SCRIPT, encoding="utf-8")
    return IndexBundle(node_bin=node_bin, bundle_js=bundle_js, runner_js=runner_js)


def _run_index(
    bundle: IndexBundle,
    workspace_root: Path,
    lookup_paths: list[Path | str] | None = None,
) -> dict[str, Any]:
    targets = [str(p) for p in (lookup_paths or [])]
    proc = subprocess.run(
        [
            bundle.node_bin,
            str(bundle.runner_js),
            str(bundle.bundle_js),
            str(workspace_root),
            json.dumps(targets),
        ],
        cwd=workspace_root,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Node runner exited with code {proc.returncode}.\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert len(lines) == 1, f"Unexpected runner output:\n{proc.stdout}"
    return json.loads(lines[0])


def _write_claim(workspace: Path, filename: str, content: str) -> Path:
    claims_dir = workspace / "knowledge" / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    path = claims_dir / filename
    path.write_text(content, encoding="utf-8")
    return path


def test_claim_file_and_artifacts_including_hdf5_fragments_are_indexed(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "research-ws"
    (ws / "notes").mkdir(parents=True)
    (ws / "data").mkdir(parents=True)
    note_file = ws / "notes" / "derivation.tex"
    note_file.write_text("% derivation\n", encoding="utf-8")
    h5_file = ws / "data" / "sweep.h5"
    h5_file.write_bytes(b"HDF5")
    unlinked_file = ws / "notes" / "scratch.md"
    unlinked_file.write_text("scratch\n", encoding="utf-8")

    claim_file = _write_claim(
        ws,
        "claim-alpha.md",
        "---\n"
        "id: claim-alpha\n"
        "title: Dispersive Shift Scales Inversely with Detuning\n"
        "priority: core\n"
        "spine_order: 1\n"
        "status: verified\n"
        "cluster: Readout Physics\n"
        "artifacts:\n"
        "  - file: notes/derivation.tex#sec-2\n"
        "    role: derivation\n"
        "  - hdf5_path: data/sweep.h5#runs/chi_01\n"
        "    role: dataset\n"
        "  - file: knowledge/claims/claim-alpha.md\n"
        "    role: self\n"
        "---\n\n"
        "Statement body.\n",
    )

    result = _run_index(
        compiled_claim_index,
        ws,
        [claim_file, note_file, h5_file, unlinked_file],
    )

    assert result["hasKnowledgeDir"] is True
    assert result["claimCount"] == 1

    claim_hits = result["lookups"][str(claim_file)]
    assert len(claim_hits) == 1
    assert claim_hits[0] == {
        "id": "claim-alpha",
        "title": "Dispersive Shift Scales Inversely with Detuning",
        "priority": "core",
        "spineOrder": 1,
        "status": "verified",
        "cluster": "Readout Physics",
        "role": "claim_file",
        "artifactRole": None,
    }

    note_hits = result["lookups"][str(note_file)]
    assert len(note_hits) == 1
    assert note_hits[0]["id"] == "claim-alpha"
    assert note_hits[0]["role"] == "artifact"
    assert note_hits[0]["artifactRole"] == "derivation"

    h5_hits = result["lookups"][str(h5_file)]
    assert len(h5_hits) == 1
    assert h5_hits[0]["id"] == "claim-alpha"
    assert h5_hits[0]["role"] == "artifact"
    assert h5_hits[0]["artifactRole"] == "dataset"

    assert result["lookups"][str(unlinked_file)] == []
    assert str(unlinked_file.resolve()) not in result["mappedPaths"]


def test_folded_multiline_pyyaml_artifact_paths_parse_cleanly(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "fluxonium-tree"
    folded_rel = (
        "Exploration/Potential applications of a fluxonium qubit in bosonic and "
        "surface QEC/file.tex"
    )
    target = ws / folded_rel
    target.parent.mkdir(parents=True)
    target.write_text("\\section{QEC}\n", encoding="utf-8")

    _write_claim(
        ws,
        "qec-application.md",
        "---\n"
        "id: qec-application\n"
        "title: Fluxonium QEC Embedding\n"
        "priority: supporting\n"
        "status: proposed\n"
        "artifacts:\n"
        "- file: Exploration/Potential applications of a fluxonium qubit in bosonic and surface\n"
        "    QEC/file.tex\n"
        "  role: note\n"
        "---\n",
    )

    result = _run_index(compiled_claim_index, ws, [target])

    hits = result["lookups"][str(target)]
    assert [h["id"] for h in hits] == ["qec-application"]
    assert hits[0]["role"] == "artifact"
    assert hits[0]["artifactRole"] == "note"
    assert str(target.resolve()) in result["mappedPaths"]


def test_multi_claim_file_sorts_by_priority_spine_order_and_title(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "multi-claim-ws"
    shared = ws / "src" / "hamiltonian.py"
    shared.parent.mkdir(parents=True)
    shared.write_text("def build_h(): pass\n", encoding="utf-8")

    claims_spec = [
        ("c-arch.md", "c-arch", "Archived Note", "archived", None),
        ("c-exp.md", "c-exp", "Exploratory Branch", "exploratory", None),
        ("c-sup-b.md", "c-sup-b", "Beta Supporting", "supporting", None),
        ("c-sup-a.md", "c-sup-a", "Alpha Supporting", "supporting", None),
        ("c-core-unranked.md", "c-core-unranked", "Core Unranked", "core", None),
        ("c-core-2.md", "c-core-2", "Second Spine Core", "core", 2),
        ("c-core-1.md", "c-core-1", "First Spine Core", "core", 1),
    ]
    for fname, cid, title, prio, spine in claims_spec:
        spine_line = f"spine_order: {spine}\n" if spine is not None else ""
        _write_claim(
            ws,
            fname,
            "---\n"
            f"id: {cid}\n"
            f"title: {title}\n"
            f"priority: {prio}\n"
            f"{spine_line}"
            "status: verified\n"
            "artifacts:\n"
            "  - file: src/hamiltonian.py\n"
            "---\n",
        )

    result = _run_index(compiled_claim_index, ws, [shared])
    assert [c["id"] for c in result["lookups"][str(shared)]] == [
        "c-core-1",
        "c-core-2",
        "c-core-unranked",
        "c-sup-a",
        "c-sup-b",
        "c-exp",
        "c-arch",
    ]


def test_path_traversal_and_external_symlinks_are_rejected(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_secret = outside_dir / "secret.txt"
    outside_secret.write_text("top secret\n", encoding="utf-8")

    ws = tmp_path / "confined-ws"
    (ws / "links").mkdir(parents=True)
    escape_link = ws / "links" / "secret_link.txt"
    escape_link.symlink_to(outside_secret)
    dangling_escape = ws / "links" / "dangling_escape.txt"
    dangling_escape.symlink_to(outside_dir / "future_secret.txt")

    valid_file = ws / "links" / "local.txt"
    valid_file.write_text("ok\n", encoding="utf-8")

    _write_claim(
        ws,
        "security-check.md",
        "---\n"
        "id: security-check\n"
        "title: Boundary Check\n"
        "artifacts:\n"
        "  - file: ../outside/secret.txt\n"
        f"  - file: {outside_secret}\n"
        "  - file: links/secret_link.txt\n"
        "  - file: links/dangling_escape.txt\n"
        "  - file: links/local.txt\n"
        "---\n",
    )

    result = _run_index(
        compiled_claim_index,
        ws,
        [outside_secret, escape_link, dangling_escape, valid_file],
    )

    assert result["lookups"][str(outside_secret)] == []
    assert result["lookups"][str(escape_link)] == []
    assert result["lookups"][str(dangling_escape)] == []
    assert [c["id"] for c in result["lookups"][str(valid_file)]] == ["security-check"]

    mapped = set(result["mappedPaths"])
    assert str(outside_secret) not in mapped
    assert str(outside_secret.resolve()) not in mapped
    assert str(escape_link) not in mapped
    assert str(dangling_escape) not in mapped
    assert str(valid_file.resolve()) in mapped


def test_symlinked_workspace_records_both_workspace_and_canonical_paths(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    real_ws = tmp_path / "real-ws"
    (real_ws / "plots").mkdir(parents=True)
    plot = real_ws / "plots" / "spectrum.png"
    plot.write_bytes(b"PNG")

    _write_claim(
        real_ws,
        "c-sym.md",
        "---\n"
        "id: c-sym\n"
        "title: Spectrum Peak\n"
        "artifacts:\n"
        "  - file: plots/spectrum.png\n"
        "---\n",
    )

    link_ws = tmp_path / "link-ws"
    link_ws.symlink_to(real_ws)

    result = _run_index(
        compiled_claim_index,
        link_ws,
        [link_ws / "plots" / "spectrum.png", real_ws / "plots" / "spectrum.png"],
    )

    expected_ws_path = os.path.abspath(link_ws / "plots" / "spectrum.png")
    expected_real_path = str(plot.resolve())
    assert expected_ws_path != expected_real_path
    assert expected_ws_path in result["mappedPaths"]
    assert expected_real_path in result["mappedPaths"]
    assert [c["id"] for c in result["lookups"][str(link_ws / "plots" / "spectrum.png")]] == [
        "c-sym"
    ]
    assert [c["id"] for c in result["lookups"][str(real_ws / "plots" / "spectrum.png")]] == [
        "c-sym"
    ]


def test_malformed_claim_files_are_skipped_without_breaking_valid_claims(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "mixed-ws"
    good_art = ws / "notes" / "good.md"
    good_art.parent.mkdir(parents=True)
    good_art.write_text("good\n", encoding="utf-8")

    _write_claim(ws, "no-frontmatter.md", "# Plain markdown without yaml\n")
    _write_claim(ws, "unterminated.md", "---\nid: broken\ntitle: Oops\n")
    _write_claim(ws, "bad-yaml.md", "---\nid: [\n---\n")
    _write_claim(ws, "scalar-yaml.md", "---\njust a string\n---\n")
    _write_claim(
        ws,
        "valid-claim.md",
        "---\n"
        "title: Valid Claim Using Filename Stem\n"
        "artifacts:\n"
        "  - file: notes/good.md\n"
        "---\n",
    )

    result = _run_index(compiled_claim_index, ws, [good_art])
    assert result["hasKnowledgeDir"] is True
    assert result["claimCount"] == 1
    hits = result["lookups"][str(good_art)]
    assert len(hits) == 1
    assert hits[0]["id"] == "valid-claim"
    assert hits[0]["title"] == "Valid Claim Using Filename Stem"
    assert hits[0]["priority"] == "supporting"
    assert hits[0]["status"] == "proposed"


def test_missing_knowledge_directory_returns_empty_index(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "plain-project"
    ws.mkdir()
    readme = ws / "README.md"
    readme.write_text("# Hello\n", encoding="utf-8")

    result = _run_index(compiled_claim_index, ws, [readme])
    assert result["hasKnowledgeDir"] is False
    assert result["knowledgeDirPaths"] == []
    assert result["claimCount"] == 0
    assert result["mappedPaths"] == []
    assert result["lookups"][str(readme)] == []


def test_boundary_rejects_symlink_loops_sibling_prefixes_invalid_ids_and_schemes(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "confined-ws"
    sibling_ws = tmp_path / "confined-ws-evil"
    sibling_ws.mkdir()
    sibling_secret = sibling_ws / "secret.txt"
    sibling_secret.write_text("sibling secret\n", encoding="utf-8")

    (ws / "links").mkdir(parents=True)
    loop_a = ws / "links" / "loop_a"
    loop_b = ws / "links" / "loop_b"
    loop_a.symlink_to(loop_b)
    loop_b.symlink_to(loop_a)

    dir_escape = ws / "links" / "dir_escape"
    dir_escape.symlink_to(sibling_ws)

    outside_claim = sibling_ws / "outside_claim.md"
    outside_claim.write_text(
        "---\nid: escaped-claim\ntitle: Escaped\n---\n",
        encoding="utf-8",
    )
    (ws / "knowledge" / "claims").mkdir(parents=True)
    (ws / "knowledge" / "claims" / "escaped.md").symlink_to(outside_claim)

    valid_file = ws / "links" / "ok.tex"
    valid_file.write_text("% ok\n", encoding="utf-8")

    _write_claim(
        ws,
        "invalid-id.md",
        "---\nid: ../bad-id\ntitle: Bad ID\nartifacts:\n  - file: links/ok.tex\n---\n",
    )
    _write_claim(
        ws,
        "edge-boundaries.md",
        "---\n"
        "id: edge-boundaries\n"
        "title: Edge Boundaries\n"
        "artifacts:\n"
        "  - file: ../confined-ws-evil/secret.txt\n"
        "  - file: links/loop_a\n"
        "  - file: links/dir_escape/missing_child.tex\n"
        "  - file: https://example.com/paper.pdf\n"
        "  - file: \"links/ok.tex\\0evil\"\n"
        "  - file: links/ok.tex\n"
        "---\n",
    )

    result = _run_index(
        compiled_claim_index,
        ws,
        [sibling_secret, loop_a, dir_escape / "missing_child.tex", valid_file],
    )

    assert result["claimCount"] == 1
    assert result["lookups"][str(sibling_secret)] == []
    assert result["lookups"][str(loop_a)] == []
    assert result["lookups"][str(dir_escape / "missing_child.tex")] == []
    assert [c["id"] for c in result["lookups"][str(valid_file)]] == ["edge-boundaries"]
    assert str((ws / "knowledge").resolve()) in result["knowledgeDirPaths"]


def test_case_insensitive_disk_casing_canonicalizes_to_real_path(
    compiled_claim_index: IndexBundle,
    tmp_path: Path,
) -> None:
    ws = tmp_path / "case-ws"
    (ws / "Notes").mkdir(parents=True)
    real_file = ws / "Notes" / "Derivation.tex"
    real_file.write_text("% math\n", encoding="utf-8")
    mismatched_exists = (ws / "notes" / "derivation.tex").exists()
    if not mismatched_exists:
        pytest.skip("Case-sensitive filesystem; disk-casing canonicalization applies to APFS/NTFS")

    _write_claim(
        ws,
        "case-claim.md",
        "---\n"
        "id: case-claim\n"
        "title: Case Canonicalization\n"
        "artifacts:\n"
        "  - file: notes/derivation.tex\n"
        "---\n",
    )

    result = _run_index(compiled_claim_index, ws, [real_file, ws / "notes" / "derivation.tex"])
    assert [c["id"] for c in result["lookups"][str(real_file)]] == ["case-claim"]
    assert [c["id"] for c in result["lookups"][str(ws / "notes" / "derivation.tex")]] == [
        "case-claim"
    ]
    assert str(real_file.resolve()) in result["mappedPaths"]


def test_vscode_manifest_contributes_map_and_reveal_entrypoints() -> None:
    manifest = json.loads(PACKAGE_JSON_PATH.read_text(encoding="utf-8"))

    activation_events = set(manifest["activationEvents"])
    assert "workspaceContains:knowledge" in activation_events
    assert "workspaceContains:knowledge/claims/*.md" in activation_events
    assert "onCommand:lemmata.openKnowledgeMap" in activation_events
    assert "onCommand:lemmata.openComputeMatrix" in activation_events
    assert "onCommand:lemmata.revealFileInKnowledgeMap" in activation_events
    assert "onUri" in activation_events

    contributes = manifest["contributes"]
    commands_by_id = {cmd["command"]: cmd for cmd in contributes["commands"]}
    assert "lemmata.openKnowledgeMap" in commands_by_id
    assert "lemmata.revealFileInKnowledgeMap" in commands_by_id
    assert commands_by_id["lemmata.revealFileInKnowledgeMap"].get("icon")

    keybindings = contributes["keybindings"]
    assert any(
        kb["command"] == "lemmata.openKnowledgeMap"
        and kb["key"] == "ctrl+alt+k"
        and kb["mac"] == "cmd+alt+k"
        and kb["when"] == "lemmata.hasKnowledgeGraph"
        for kb in keybindings
    )

    menus = contributes["menus"]
    assert any(
        item["command"] == "lemmata.revealFileInKnowledgeMap"
        and item["when"] == "resource in lemmata.mappedFileUris"
        for item in menus["editor/title"]
    )
    assert any(
        item["command"] == "lemmata.revealFileInKnowledgeMap"
        and item["when"] == "resource in lemmata.mappedFileUris"
        for item in menus["explorer/context"]
    )
    assert any(
        item["command"] == "lemmata.openKnowledgeMap"
        and item["when"] == "explorerResourceIsFolder && resource in lemmata.knowledgeDirUris"
        for item in menus["explorer/context"]
    )
    assert any(
        item["command"] == "lemmata.revealFileInKnowledgeMap"
        and item["when"] == "lemmata.hasKnowledgeGraph"
        for item in menus["commandPalette"]
    )
