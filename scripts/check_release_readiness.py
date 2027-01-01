#!/usr/bin/env python3
"""Verify external-release readiness: licensing, hygiene, versions, assets, and wheel installs."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hardcoded_user_home_path", re.compile(r"(?<![A-Za-z0-9._-])/(?:Users|home)/[A-Za-z0-9._-]+/")),
    ("legacy_pkg_name", re.compile(r"\b(?:phys-harness|phys_contracts|phys-contracts|phys_cli|phys-cli)\b")),
)

USER_FACING_JARGON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ai_jargon_shorthand", re.compile(r"\bKG\b")),
)

USER_FACING_JARGON_EXACT: frozenset[str] = frozenset(
    {
        "README.md",
        "ARCHITECTURE.md",
        "ROADMAP.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "docs/install-agent.md",
        "docs/research-loop.md",
        "docs/verification-review.md",
        "demos/transmon-readout/README.md",
        "demos/transmon-readout/demo/README.md",
        "benchmarks/README.md",
        "vscode-extension/README.md",
        "vscode-extension/package.json",
        "vscode-extension/bridge/README.md",
        "vscode-extension/bridge/package.json",
        "evals/README.md",
    }
)

USER_FACING_JARGON_PREFIXES: tuple[str, ...] = (
    "templates/",
    "vscode-extension/src/",
    "vscode-extension/bridge/src/",
    "vscode-extension/webview/src/",
    "plugins/lemmata/ui/",
)

USER_FACING_JARGON_EXCLUDE: frozenset[str] = frozenset(
    {
        "plugins/lemmata/ui/shared/katex_mathml.js",
        "plugins/lemmata/ui/shared/katex_mathml.d.ts",
    }
)

SCAN_EXCLUDE_PREFIXES = (
    "docs/study/",
    "uv.lock",
    "vscode-extension/package-lock.json",
    "evals/vendor/",
    "vscode-extension/media/",
    "packages/lemmata-cli/src/lemmata_cli/assets/",
    "plugins/lemmata/ui/shared/katex_mathml.js",
)


def _load_extra_denylist() -> list[tuple[str, re.Pattern[str]]]:
    denylist_path = os.environ.get("LEMMATA_PRIVATE_DENYLIST", "").strip()
    if not denylist_path:
        return []
    path = Path(denylist_path).expanduser()
    if not path.is_file():
        return []
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for idx, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        entry = raw_line.strip()
        if not entry or entry.startswith("#"):
            continue
        patterns.append((f"private_denylist_{idx}", re.compile(entry, re.IGNORECASE)))
    return patterns


def _tracked_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [REPO_ROOT / line.strip() for line in proc.stdout.splitlines() if line.strip()]


def check_licensing() -> list[str]:
    errors: list[str] = []
    for req in (
        "LICENSE",
        "THIRD_PARTY_LICENSES.md",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "vscode-extension/bridge/LICENSE",
    ):
        if not (REPO_ROOT / req).is_file():
            errors.append(f"Missing required file: {req}")

    legal_files = (
        "vscode-extension/media/workbench.js.LEGAL.txt",
        "packages/lemmata-cli/src/lemmata_cli/assets/research_canvas.js.LEGAL.txt",
    )
    for rel in legal_files:
        p = REPO_ROOT / rel
        if not p.is_file():
            errors.append(f"Missing bundled legal-comments file: {rel}")
        else:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if "MIT" not in txt and "Copyright" not in txt:
                errors.append(f"Legal-comments file looks empty or missing notices: {rel}")

    katex_head = (
        REPO_ROOT / "plugins/lemmata/ui/shared/katex_mathml.js"
    ).read_text(encoding="utf-8", errors="ignore")[:600]
    if "Khan Academy" not in katex_head:
        errors.append("katex_mathml.js is missing Khan Academy copyright attribution")
    return errors


def check_versions_and_pyproject() -> list[str]:
    errors: list[str] = []
    stack = yaml.safe_load((REPO_ROOT / "stack.yaml").read_text(encoding="utf-8"))
    expected = str(stack["lemmata_version"])

    pyprojects = [REPO_ROOT / "pyproject.toml", *sorted((REPO_ROOT / "packages").glob("*/pyproject.toml"))]
    for pp in pyprojects:
        rel = pp.relative_to(REPO_ROOT)
        data = tomllib.loads(pp.read_text(encoding="utf-8"))
        proj = data.get("project", {})
        ver = str(proj.get("version", ""))
        if ver != expected:
            errors.append(f"{rel}: version={ver!r}, expected {expected!r}")
        lic = proj.get("license")
        if isinstance(lic, dict):
            errors.append(f"{rel}: deprecated TOML table license={lic!r}; use SPDX string 'MIT'")
        elif lic != "MIT":
            errors.append(f"{rel}: license={lic!r}, expected 'MIT'")

    plugin_json = json.loads(
        (REPO_ROOT / "plugins/lemmata/plugin.json").read_text(encoding="utf-8")
    )
    if plugin_json.get("version") != expected:
        errors.append(
            f"plugins/lemmata/plugin.json: version={plugin_json.get('version')!r}, expected {expected!r}"
        )

    vs_pkg = json.loads((REPO_ROOT / "vscode-extension/package.json").read_text(encoding="utf-8"))
    if vs_pkg.get("version") != expected:
        errors.append(
            f"vscode-extension/package.json: version={vs_pkg.get('version')!r}, expected {expected!r}"
        )

    bridge_pkg_path = REPO_ROOT / "vscode-extension/bridge/package.json"
    if not bridge_pkg_path.is_file():
        errors.append("Missing vscode-extension/bridge/package.json")
    else:
        bridge_pkg = json.loads(bridge_pkg_path.read_text(encoding="utf-8"))
        if bridge_pkg.get("version") != expected:
            errors.append(
                f"vscode-extension/bridge/package.json: version={bridge_pkg.get('version')!r}, expected {expected!r}"
            )
        if bridge_pkg.get("license") != "MIT":
            errors.append(
                f"vscode-extension/bridge/package.json: license={bridge_pkg.get('license')!r}, expected 'MIT'"
            )
        if bridge_pkg.get("extensionKind") != ["ui"]:
            errors.append(
                f"vscode-extension/bridge/package.json: extensionKind={bridge_pkg.get('extensionKind')!r}, expected ['ui']"
            )

    from lemmata_cli.lifecycle import StackManifest

    default_ver = StackManifest.model_fields["lemmata_version"].default
    if default_ver != expected:
        errors.append(
            f"StackManifest.lemmata_version default is {default_ver!r}, expected {expected!r}"
        )

    install_sh = (REPO_ROOT / "scripts/install_mac.sh").read_text(encoding="utf-8")
    pinned_shell = str(stack["shell"]["pinned_version"])
    if f'ACPIRA_TAG:-{pinned_shell}' not in install_sh:
        errors.append(
            f"scripts/install_mac.sh does not default ACPIRA_TAG to stack.yaml pinned_version {pinned_shell}"
        )
    return errors


def check_personal_leaks() -> list[str]:
    errors: list[str] = []
    patterns = [*FORBIDDEN_PATTERNS, *_load_extra_denylist()]
    for path in _tracked_files():
        rel = path.relative_to(REPO_ROOT).as_posix()
        if any(rel == ex or rel.startswith(ex) for ex in SCAN_EXCLUDE_PREFIXES):
            continue
        if rel == "scripts/check_release_readiness.py":
            continue
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pat in patterns:
                if pat.search(line):
                    errors.append(f"Leak [{label}] at {rel}:{lineno}: {line.strip()[:100]}")
    return errors


def _is_user_facing_jargon_target(rel: str) -> bool:
    if rel in USER_FACING_JARGON_EXCLUDE:
        return False
    if rel in USER_FACING_JARGON_EXACT:
        return True
    return any(rel.startswith(prefix) for prefix in USER_FACING_JARGON_PREFIXES)


def check_user_facing_jargon(
    repo_root: Path = REPO_ROOT,
    files: Sequence[Path] | None = None,
) -> list[str]:
    errors: list[str] = []
    candidates = list(files) if files is not None else _tracked_files()
    for path in candidates:
        if not path.is_file():
            continue
        try:
            rel = path.relative_to(repo_root).as_posix()
        except ValueError:
            continue
        if not _is_user_facing_jargon_target(rel):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pat in USER_FACING_JARGON_PATTERNS:
                if pat.search(line):
                    errors.append(f"Jargon [{label}] at {rel}:{lineno}: {line.strip()[:100]}")
    return errors


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _check_wheel_origins(py_bin: Path, wheels: list[Path], *, cwd: Path, env: dict[str, str]) -> list[str]:
    expected = {p.name.split("-")[0]: {"version": p.name.split("-")[1], "url": p.resolve().as_uri()} for p in wheels}
    script = """
import importlib, json, sys
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import unquote, urlparse
for name, expected in json.loads(sys.argv[1]).items():
    dist = distribution(name)
    assert dist.version == expected['version'], (name, dist.version, expected)
    origin = json.loads(dist.read_text('direct_url.json') or '{}')
    actual_url = urlparse(origin.get('url', ''))
    expected_url = urlparse(expected['url'])
    assert actual_url.scheme == 'file' and Path(unquote(actual_url.path)).resolve() == Path(unquote(expected_url.path)).resolve(), (name, origin, expected)
for name in ('lemmata_cli', 'lemmata_core', 'lemmata_upstream', 'lemmata_kg'):
    module = importlib.import_module(name)
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), module.__file__
from lemmata_upstream.registry import load_registry, load_audit_index
from lemmata_upstream.swap import build_swap_plan
from lemmata_upstream.cli import app
from typer.testing import CliRunner
registry = load_registry()
assert load_audit_index(Path(registry.audit_index))
assert build_swap_plan(registry, 'knowledge_graph').playbook_content
result = CliRunner().invoke(app, ['dashboard', '--out', 'wheel-dashboard.md'])
assert result.exit_code == 0, (result.output, result.exception)
"""
    result = _run([str(py_bin), "-c", script, json.dumps(expected)], cwd=cwd, env=env)
    return [] if result.returncode == 0 else [f"Installed wheel provenance check failed: {result.stderr}"]


def check_wheel_installs() -> list[str]:
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lemmata_release_check_") as tmp:
        tmp_path = Path(tmp)
        wheels = tmp_path / "wheels"
        venv_dir = tmp_path / "venv"
        fake_home = tmp_path / "home"
        proj_gen = tmp_path / "proj_general"
        proj_qubit = tmp_path / "proj_qubit"
        fake_acpira = fake_home / ".acpira"
        fake_home.mkdir(parents=True)

        b = _run(["uv", "build", "--all-packages", "--out-dir", str(wheels)], cwd=REPO_ROOT)
        if b.returncode != 0:
            return [f"uv build --all-packages failed:\n{b.stderr}\n{b.stdout}"]

        root_wheels = tmp_path / "root_wheels"
        rb = _run(["uv", "build", "--out-dir", str(root_wheels)], cwd=REPO_ROOT)
        if rb.returncode != 0:
            errors.append(f"Root `uv build` failed:\n{rb.stderr}\n{rb.stdout}")

        v = _run(["uv", "venv", str(venv_dir)], cwd=tmp_path)
        if v.returncode != 0:
            return [f"uv venv failed: {v.stderr}"]
        py_bin = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        lemmata_bin = venv_dir / ("Scripts/lemmata.exe" if os.name == "nt" else "bin/lemmata")

        modular_wheels = sorted(wheels.glob("lemmata_*.whl"))
        if len(modular_wheels) != 8:
            return [f"Expected eight locally built modular wheels, found {modular_wheels}"]
        inst = _run(
            ["uv", "pip", "install", "--python", str(py_bin), *map(str, modular_wheels)],
            cwd=tmp_path,
        )
        if inst.returncode != 0:
            return [f"Isolated wheel install failed:\n{inst.stderr}"]

        env = {**os.environ, "HOME": str(fake_home), "USERPROFILE": str(fake_home)}
        env.pop("LEMMATA_ROOT", None)
        env.pop("PYTHONPATH", None)
        errors.extend(_check_wheel_origins(py_bin, modular_wheels, cwd=tmp_path, env=env))

        r_init = _run([str(lemmata_bin), "init", str(proj_gen), "--with-hpc"], cwd=tmp_path, env=env)
        if r_init.returncode != 0:
            errors.append(f"Wheel `lemmata init` failed: {r_init.stderr}\n{r_init.stdout}")
        else:
            for expected_rel in (
                "pyproject.toml",
                ".gitignore",
                "lemmata/config.yaml",
                "lemmata/conventions.yaml",
                "lemmata/BACKTRACKS.md",
                "notebooks/inspect_sweep.py",
                ".lemmata/events.jsonl",
                "srunx.toml",
            ):
                if not (proj_gen / expected_rel).is_file():
                    errors.append(f"Wheel `lemmata init` missing scaffolded file: {expected_rel}")
            for forbidden_rel in ("AGENTS.md", ".agents", "hooks"):
                if (proj_gen / forbidden_rel).exists():
                    errors.append(
                        f"Wheel `lemmata init` unexpectedly created legacy path: {forbidden_rel}"
                    )
            hcfg = yaml.safe_load((proj_gen / "lemmata" / "config.yaml").read_text(encoding="utf-8"))
            if hcfg.get("domain") != "general-physics":
                errors.append(f"Wheel `lemmata init` default domain is {hcfg.get('domain')!r}, expected 'general-physics'")

        r_pub = _run([str(lemmata_bin), "publish", "init", str(proj_gen)], cwd=tmp_path, env=env)
        if r_pub.returncode != 0:
            errors.append(f"Wheel `lemmata publish init` failed: {r_pub.stderr}")
        else:
            for expected_rel in ("calkit.yaml", "paper/main.tex"):
                if not (proj_gen / expected_rel).is_file():
                    errors.append(f"Wheel `lemmata publish init` missing file: {expected_rel}")

        r_q = _run(
            [str(lemmata_bin), "init", str(proj_qubit), "--domain", "superconducting-qubits"],
            cwd=tmp_path,
            env=env,
        )
        if r_q.returncode != 0:
            errors.append(f"Wheel `lemmata init --domain superconducting-qubits` failed: {r_q.stderr}")
        else:
            qconv_path = proj_qubit / "lemmata" / "conventions.yaml"
            if not qconv_path.is_file():
                errors.append("Opt-in superconducting-qubits init did not create lemmata/conventions.yaml")
            else:
                qconv = yaml.safe_load(qconv_path.read_text(encoding="utf-8"))
                if qconv.get("chi_convention") != "scqubits_relative_to_ground_zero":
                    errors.append("Opt-in superconducting-qubits preset missing scqubits chi_convention")

        r_pl = _run(
            [str(lemmata_bin), "install-plugins", "--acpira-home", str(fake_acpira)],
            cwd=tmp_path,
            env=env,
        )
        if r_pl.returncode != 0:
            errors.append(f"Wheel `lemmata install-plugins` failed:\n{r_pl.stderr}\n{r_pl.stdout}")
        elif not (fake_acpira / "plugins" / "lemmata" / "plugin.json").is_file():
            errors.append("Wheel `lemmata install-plugins` did not install lemmata/plugin.json")

        r_up = _run([str(lemmata_bin), "upstream", "list", "--json"], cwd=tmp_path, env=env)
        if r_up.returncode != 0:
            errors.append(f"Wheel `lemmata upstream list` failed:\n{r_up.stderr}\n{r_up.stdout}")

        r_gc = _run([str(lemmata_bin), "gc", "--help"], cwd=tmp_path, env=env)
        if r_gc.returncode != 0:
            errors.append(f"Wheel `lemmata gc --help` failed:\n{r_gc.stderr}\n{r_gc.stdout}")

        r_st = _run([str(lemmata_bin), "status", "--json"], cwd=tmp_path, env=env)
        if r_st.returncode != 0:
            errors.append(f"Wheel `lemmata status --json` failed:\n{r_st.stderr}")
        else:
            st_data = json.loads(r_st.stdout)
            stack_ver = str(
                yaml.safe_load((REPO_ROOT / "stack.yaml").read_text(encoding="utf-8"))["lemmata_version"]
            )
            if st_data.get("lemmata_version") != stack_ver:
                errors.append(
                    f"Wheel `lemmata status` reported lemmata_version={st_data.get('lemmata_version')!r}, expected {stack_ver!r}"
                )
            for chk in st_data.get("checks", []):
                if chk.get("category") == "ssh" and chk.get("status") != "ok":
                    errors.append(f"Clean-HOME `lemmata doctor` emitted unconfigured SSH warning: {chk}")
                if chk.get("name") == "Zotero SQLite" and chk.get("status") == "missing":
                    errors.append(f"Clean-HOME `lemmata doctor` marked optional Zotero as missing: {chk}")

        r_setup = _run(
            [str(lemmata_bin), "setup", "--profile", "core", "--client", "antigravity", "--dry-run", "--json"],
            cwd=tmp_path,
            env=env,
        )
        if r_setup.returncode != 0:
            errors.append(f"Wheel `lemmata setup --profile core --dry-run --json` failed:\n{r_setup.stderr}\n{r_setup.stdout}")
        else:
            setup_data = json.loads(r_setup.stdout)
            if setup_data.get("install_source") != "wheel":
                errors.append(
                    f"Wheel `lemmata setup` reported install_source={setup_data.get('install_source')!r}, expected 'wheel'"
                )
            if any(a.get("command", [])[:2] == ["uv", "sync"] for a in setup_data.get("actions", [])):
                errors.append("Wheel `lemmata setup` unexpectedly planned repo-local `uv sync`")

        r_mcp_inst = _run(
            [str(lemmata_bin), "mcp-install", "--client", "antigravity", "--dry-run", "--json"],
            cwd=tmp_path,
            env=env,
        )
        if r_mcp_inst.returncode != 0:
            errors.append(f"Wheel `lemmata mcp-install --dry-run --json` failed:\n{r_mcp_inst.stderr}\n{r_mcp_inst.stdout}")

        root_venv_dir = tmp_path / "root_venv"
        rv = _run(["uv", "venv", str(root_venv_dir)], cwd=tmp_path)
        if rv.returncode != 0:
            errors.append(f"Root wheel uv venv failed: {rv.stderr}")
        else:
            rpy_bin = root_venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            rlemmata_bin = root_venv_dir / ("Scripts/lemmata.exe" if os.name == "nt" else "bin/lemmata")
            exact_root_wheels = sorted(root_wheels.glob("lemmata-*.whl"))
            if len(exact_root_wheels) != 1:
                return [*errors, f"Expected one locally built unified wheel, found {exact_root_wheels}"]
            rinst = _run(
                ["uv", "pip", "install", "--python", str(rpy_bin), str(exact_root_wheels[0])],
                cwd=tmp_path,
            )
            if rinst.returncode != 0:
                errors.append(f"Root unified `lemmata` wheel install failed:\n{rinst.stderr}")
            else:
                errors.extend(_check_wheel_origins(rpy_bin, exact_root_wheels, cwd=tmp_path, env=env))
                rroot_proj = tmp_path / "proj_from_root_wheel"
                rr_init = _run([str(rlemmata_bin), "init", str(rroot_proj)], cwd=tmp_path, env=env)
                if rr_init.returncode != 0:
                    errors.append(f"Root wheel `lemmata init` failed:\n{rr_init.stderr}\n{rr_init.stdout}")
                rr_gc = _run([str(rlemmata_bin), "gc", "--help"], cwd=tmp_path, env=env)
                if rr_gc.returncode != 0:
                    errors.append(f"Root wheel `lemmata gc --help` failed:\n{rr_gc.stderr}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-wheels",
        action="store_true",
        help="Build wheels and verify isolated-venv installation outside the repo checkout.",
    )
    args = parser.parse_args()

    failures: list[str] = []
    failures.extend(check_licensing())
    failures.extend(check_versions_and_pyproject())
    failures.extend(check_personal_leaks())
    failures.extend(check_user_facing_jargon())
    if args.verify_wheels:
        failures.extend(check_wheel_installs())

    if failures:
        print(f"Release readiness check FAILED ({len(failures)} issues):")
        for item in failures:
            print(f"  - {item}")
        return 1

    mode = "static + wheel install" if args.verify_wheels else "static"
    print(f"Release readiness check PASSED ({mode}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
