"""End-to-end computational physics integration workflow (`@pytest.mark.integration`).

Exercises the entire `lemmata` stack in one cohesive superconducting fluxonium qubit
research workflow inside `tmp_path`:
1. `lemmata init` repository scaffolding + Git initialization.
2. Fluxonium cutoff convergence sweep (`N_cut = 15, 30, 50`) saving real `complex128`
   eigenstates, unitary propagators, and dispersive shift arrays to gitignored `.h5` files,
   logged via `LemmataRunStore` (`physical` vs `numerical` `ParameterSplit`), multi-run figure
   provenance cited in `paper/main.tex`, and `complex128`-safe `LocalHdf5Adapter` +
   `scripts/h5grove_server.py` / `H5GroveClientAdapter` verification.
3. `PhysicsVerificationGate`: convergence ladder, Hermiticity, unitarity, density matrix,
   `ASSERT_CONVENTION` verification, fail-closed anti-tamper contract check when tolerances
   are loosened, and `BACKTRACKS.md` strong-drive RWA pre-flight warning.
4. `ReferenceAwareSweeper` (`lemmata-gc`) + `hooks/run_before_edit.py`: blocks deletion of
   LaTeX-cited figures and pinned `.h5` runs, fails closed with exit code 2 on
   `git worktree remove` and `rm -rf` over gitignored `.h5` files, rejects mismatched
   SHA-256 confirmation tokens, soft-trashes an unreferenced scratch file, and restores it.
5. `KnowledgeGraphEngine` (`lemmata-kg`): `Assumption -> Lemma -> Claim -> Figure` referencing
   `paper/main.tex`, zero-staleness visual layout move, transitive staleness on Assumption
   refutation flagging Lemma/Claim/Figure/`paper/main.tex`, Knowledge PR unified diff
   proposal + apply, and SHA-256 hash-chained `events.jsonl` tamper detection.
6. `SrunxHpcAdapter` + `AuthCircuitBreaker` + `plan_selective_pull` (`lemmata-hpc`):
   15-minute SSH/MFA auth cooldown circuit breaker, container shell-injection rejection and
   safe quoting, and non-destructive selective pull-back leaving multi-GB checkpoints on scratch.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import h5py
import httpx
import numpy as np
import pytest
from lemmata_core.backtracks import BacktrackEntry, append_backtrack
from lemmata_core.conventions import load_conventions
from lemmata_core.models import (
    ArtifactRef,
    ClaimKind,
    ClaimNode,
    ClusterJobSpec,
    EdgeKind,
    EpistemicStatus,
    KnowledgeEdge,
    ProtectedRootKind,
    VerificationContract,
)
from lemmata_core.runs import (
    ArtifactManifest,
    Hdf5SliceRequest,
    HealthStatus,
    ParameterSplit,
    RunCard,
    RunStatus,
    ToleranceCheck,
)
from lemmata_core.sidechat import ContextMode, SideChatTurn
from lemmata_gc.sweeper import ReferenceAwareSweeper
from lemmata_hpc.adapter import ClusterAuthError, CommandResult, SrunxHpcAdapter
from lemmata_hpc.circuit_breaker import AuthCircuitBreaker, CircuitBreakerOpenError
from lemmata_hpc.manifest import UnsafePullTargetError
from lemmata_hpc.safety import ContainerValidationError, validate_and_quote_container
from lemmata_kg.engine import KnowledgeGraphEngine
from lemmata_runs.codehash import hash_python_files
from lemmata_runs.hdf5 import H5GroveClientAdapter, LocalHdf5Adapter, parse_hdf5_selection
from lemmata_runs.store import LemmataRunStore
from lemmata_sidechat.tree import SideChatTreeStore, parse_artifact_anchor
from lemmata_verify.gate import (
    PhysicsVerificationGate,
    format_backtrack_warnings,
    verify_receipt_integrity,
)
from scipy.linalg import eigh, expm

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]


def _resolve_cli_executable(name: str) -> str:
    candidate = Path(sys.executable).resolve().parent / name
    if candidate.is_file():
        return str(candidate)
    found = shutil.which(name)
    assert found is not None, f"CLI executable {name!r} not found"
    return found


def _solve_fluxonium_ho(
    n_cut: int,
    *,
    e_c: float = 1.0,
    e_j: float = 4.0,
    e_l: float = 0.8,
    phi_ext: float = 0.25,
    omega_r: float = 7.2,
    g: float = 0.08,
    t_ns: float = 0.2,
) -> dict[str, Any]:
    """Solve superconducting fluxonium in the harmonic-oscillator basis.

    Returns exact Hermitian Hamiltonian `H` (GHz), eigenvalues, complex128 time-evolved
    eigenstates `psi_t`, complex128 unitary propagator `U(t)`, mixed density matrix `rho`,
    ground-state Lamb shift `lamb_0_GHz`, and relative dispersive shifts `chi_rel_GHz`
    satisfying `chi_rel_GHz[0] == 0.0` (`scqubits_relative_to_ground_zero`).
    """
    phi_osc = (8.0 * e_c / e_l) ** 0.25
    a = np.diag(np.sqrt(np.arange(1, n_cut, dtype=np.float64)), 1)
    adag = a.T
    phi = (phi_osc / np.sqrt(2.0)) * (a + adag)
    n_op = (-1j / (np.sqrt(2.0) * phi_osc)) * (a - adag)

    h_ho = np.sqrt(8.0 * e_c * e_l) * (adag @ a + 0.5 * np.eye(n_cut))
    exp_iphi = expm(1j * (phi + 2.0 * np.pi * phi_ext * np.eye(n_cut)))
    cos_phi = 0.5 * (exp_iphi + exp_iphi.conj().T)
    hamiltonian = np.asarray(h_ho - e_j * cos_phi, dtype=np.complex128)
    hamiltonian = 0.5 * (hamiltonian + hamiltonian.conj().T)

    evals, evecs = eigh(hamiltonian)
    unitary = np.asarray(expm(-1j * 2.0 * np.pi * hamiltonian * t_ns), dtype=np.complex128)
    phases = np.exp(-1j * 2.0 * np.pi * evals * t_ns)
    psi_t = np.asarray(evecs * phases[np.newaxis, :], dtype=np.complex128)

    # Pure coherent superposition + excited mixture -> complex128 physical density matrix
    psi_plus = (psi_t[:, 0] + 1j * psi_t[:, 1]) / np.sqrt(2.0)
    psi_1 = psi_t[:, 1]
    rho = 0.7 * np.outer(psi_plus, psi_plus.conj()) + 0.3 * np.outer(psi_1, psi_1.conj())
    rho = np.asarray(0.5 * (rho + rho.conj().T), dtype=np.complex128)

    # Second-order dispersive shifts via charge operator coupling to readout resonator
    n_mat = evecs.conj().T @ n_op @ evecs
    n_sq = np.abs(n_mat) ** 2
    n_levels = 4
    chi_raw = np.zeros(n_levels, dtype=np.float64)
    n_sum = min(n_cut, 12)
    for k in range(n_levels):
        for ell in range(n_sum):
            if ell == k:
                continue
            w_lk = evals[ell] - evals[k]
            chi_raw[k] += (g**2) * n_sq[k, ell] * (1.0 / (w_lk - omega_r) - 1.0 / (w_lk + omega_r))
    lamb_0 = float(chi_raw[0])
    chi_rel = chi_raw - chi_raw[0]

    return {
        "H": hamiltonian,
        "evals_GHz": evals,
        "f01_GHz": float(evals[1] - evals[0]),
        "psi_t": psi_t,
        "U": unitary,
        "rho": rho,
        "lamb_0_GHz": lamb_0,
        "chi_rel_GHz": chi_rel,
        "chi_01_MHz": float(chi_rel[1] * 1e3),
    }


def _build_local_h5grove_mock_client(base_dir: Path) -> httpx.Client:
    """In-process h5grove-compatible httpx transport backed by real h5py files."""

    def _handler(request: httpx.Request) -> httpx.Response:
        file_rel = request.url.params.get("file", "")
        h5_path = (base_dir / file_rel).resolve()
        if not h5_path.is_file():
            return httpx.Response(404, json={"message": f"Missing file {file_rel}"})
        ds_path = request.url.params.get("path", "/")

        with h5py.File(h5_path, "r") as fh:
            if request.url.path.endswith("/meta/"):
                obj = fh[ds_path]
                if isinstance(obj, h5py.Group):
                    children = []
                    for name, child in obj.items():
                        if isinstance(child, h5py.Dataset):
                            children.append(
                                {
                                    "name": name,
                                    "type": "dataset",
                                    "shape": list(child.shape),
                                    "dtype": str(child.dtype),
                                }
                            )
                        else:
                            children.append({"name": name, "type": "group"})
                    return httpx.Response(200, json={"type": "group", "children": children})
                assert isinstance(obj, h5py.Dataset)
                return httpx.Response(
                    200,
                    json={
                        "type": "dataset",
                        "shape": list(obj.shape),
                        "dtype": str(obj.dtype),
                    },
                )

            if request.url.path.endswith("/data/"):
                ds = fh[ds_path]
                assert isinstance(ds, h5py.Dataset)
                sel = request.url.params.get("selection", ":")
                idx = parse_hdf5_selection(sel, tuple(ds.shape))
                arr = np.asarray(ds[idx] if idx else ds[()])
                if np.issubdtype(arr.dtype, np.complexfloating):

                    def _encode(val: Any) -> Any:
                        if isinstance(val, np.ndarray):
                            return [_encode(x) for x in val]
                        z = complex(val)
                        return [float(z.real), float(z.imag)]

                    return httpx.Response(200, json=_encode(arr))
                return httpx.Response(200, json=arr.tolist())

        return httpx.Response(404, json={"message": "Unknown h5grove endpoint"})

    return httpx.Client(transport=httpx.MockTransport(_handler))


def test_fluxonium_e2e_research_workflow(tmp_path: Path) -> None:
    """Run the full fluxonium qubit research lifecycle across all lemmata packages."""
    repo = tmp_path / "fluxonium_study"

    # =========================================================================
    # 1. Scaffold fresh Git repo via real `lemmata init` CLI
    # =========================================================================
    lemmata_exe = _resolve_cli_executable("lemmata")
    init_proc = subprocess.run(
        [
            lemmata_exe,
            "init",
            str(repo),
            "--name",
            "fluxonium-sweet-spot",
            "--domain",
            "superconducting-qubits",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert init_proc.returncode == 0, f"lemmata init failed: {init_proc.stderr}\n{init_proc.stdout}"
    assert (repo / ".git").is_dir()
    assert (repo / "pyproject.toml").is_file()
    assert (repo / "AGENTS.md").is_file()
    assert (repo / "conventions.yaml").is_file()
    assert (repo / "knowledge" / "BACKTRACKS.md").is_file()
    assert not (repo / "calkit.yaml").exists()
    assert not (repo / "paper" / "main.tex").exists()
    assert (repo / "hooks" / "run_before_edit.py").is_file()
    assert (repo / ".agents" / "hooks.json").is_file()

    # Opt-in publication layer via `lemmata publish init`
    pub_proc = subprocess.run(
        [lemmata_exe, "publish", "init", str(repo)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert pub_proc.returncode == 0, f"lemmata publish init failed: {pub_proc.stderr}\n{pub_proc.stdout}"
    assert (repo / "calkit.yaml").is_file()
    assert (repo / "paper" / "main.tex").is_file()

    # Configure git author and make an initial commit so gitignored-binary guards operate cleanly
    subprocess.run(["git", "config", "user.email", "qa@fluxonium.org"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Fluxonium QA"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "initial scaffold"], cwd=repo, check=True)

    conv_lock = load_conventions(repo / "conventions.yaml")
    conv_sha = conv_lock.canonical_sha256()

    # Write a clean fluxonium solver source file with matching ASSERT_CONVENTION headers
    solver_path = repo / "sim" / "fluxonium_solver.py"
    solver_path.parent.mkdir(parents=True, exist_ok=True)
    solver_path.write_text(
        "# ASSERT_CONVENTION(hbar == 1)\n"
        "# ASSERT_CONVENTION(frequency_unit == GHz)\n"
        "# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))\n"
        "# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)\n"
        "def compute_dressed_spectrum(e_c: float, e_j: float, e_l: float, n_cut: int) -> float:\n"
        "    # Book ground-state Lamb shift separately (`lamb_0`) and use chi[..., 1] for |1>.\n"
        "    lamb_0 = -1.125e-3\n"
        "    return e_c + e_j + e_l + lamb_0 + 0.0 * n_cut\n",
        encoding="utf-8",
    )
    code_ver = hash_python_files([solver_path], root=repo)

    # =========================================================================
    # 2. Fluxonium cutoff convergence sweep (N_cut = 15, 30, 50) + HDF5 + RunStore
    # =========================================================================
    store = LemmataRunStore(repo)
    physical_params = {
        "E_C_GHz": 1.0,
        "E_J_GHz": 4.0,
        "E_L_GHz": 0.8,
        "phi_ext": 0.25,
        "omega_r_GHz": 7.2,
        "g_GHz": 0.08,
    }

    sweep_outputs: dict[int, dict[str, Any]] = {}
    run_ids: list[str] = []
    h5_paths: dict[int, Path] = {}

    for n_cut in (15, 30, 50):
        sol = _solve_fluxonium_ho(n_cut)
        sweep_outputs[n_cut] = sol

        h5_rel = f"runs/fluxonium_ncut_{n_cut}.h5"
        h5_file = repo / h5_rel
        h5_paths[n_cut] = h5_file
        with h5py.File(h5_file, "w") as fh:
            grp = fh.create_group("spectrum")
            ds_psi = grp.create_dataset("eigenstates", data=sol["psi_t"])
            ds_psi.attrs["units"] = "dimensionless"
            ds_psi.attrs["n_cut"] = n_cut
            grp.create_dataset("propagator_U", data=sol["U"])
            grp.create_dataset("evals_GHz", data=sol["evals_GHz"])
            grp.create_dataset("chi_rel_GHz", data=sol["chi_rel_GHz"])

        run_id = f"flux-ncut-{n_cut}"
        run_ids.append(run_id)
        card = RunCard(
            run_id=run_id,
            name=f"Fluxonium cutoff sweep N_cut={n_cut}",
            status=RunStatus.SUCCESS,
            scientific_intent="Verify harmonic-oscillator cutoff convergence of f01 and chi01",
            claim_ids=["C-sweet-spot-readout"],
            logic_hash=code_ver.logic_hash,
            ast_hash=code_ver.ast_hash,
            source_hash=code_ver.source_hash,
            conventions_sha256=conv_sha,
            parameters=ParameterSplit(
                physical=physical_params,
                numerical={"N_cut": n_cut, "basis": "harmonic_oscillator"},
            ),
            observables={
                "f01_GHz": sol["f01_GHz"],
                "lamb_0_MHz": sol["lamb_0_GHz"] * 1e3,
                "chi_01_MHz": sol["chi_01_MHz"],
            },
            health_checks=[
                ToleranceCheck(
                    name="chi_ground_zero",
                    value=float(abs(sol["chi_rel_GHz"][0])),
                    tolerance=1e-12,
                    status=HealthStatus.PASS,
                )
            ],
            overall_health=HealthStatus.PASS,
            hdf5_datasets=[f"{h5_rel}#/spectrum/eigenstates", f"{h5_rel}#/spectrum/chi_rel_GHz"],
            pinned=(n_cut == 50),
            tags=["fluxonium", "cutoff-sweep"],
        )
        store.log_run(card)

    # Verify N-way sweep diff isolates `numerical.N_cut` as varying and `physical.*` as constant
    diff = store.diff_sweep(run_ids)
    assert diff.varying_params == {"numerical.N_cut": [15, 30, 50]}
    assert diff.constant_params["physical.E_J_GHz"] == 4.0
    assert diff.constant_params["numerical.basis"] == "harmonic_oscillator"
    assert diff.unique_logic_hashes == [code_ver.logic_hash]

    # Create a multi-run convergence figure, cite it in paper/main.tex, and register provenance
    fig_path = repo / "paper" / "figs" / "fluxonium_convergence.pdf"
    fig_path.write_bytes(b"%PDF-1.4\n% Fluxonium N_cut=15,30,50 convergence figure\n%%EOF\n")
    paper_tex = repo / "paper" / "main.tex"
    paper_tex.write_text(
        paper_tex.read_text(encoding="utf-8").replace(
            "figs/spectrum.pdf", "figs/fluxonium_convergence.pdf"
        ),
        encoding="utf-8",
    )

    fig_prov = store.register_figure(
        fig_path,
        run_ids=run_ids,
        used_datasets=[f"runs/fluxonium_ncut_{n}.h5#/spectrum/chi_rel_GHz" for n in (15, 30, 50)],
        caption="Fluxonium transition frequency and dispersive shift convergence vs N_cut.",
    )
    traced = store.trace_figure(fig_path)
    assert len(traced) == 1
    assert traced[0].sha256 == fig_prov.sha256
    assert traced[0].run_ids == run_ids

    # Verify LocalHdf5Adapter handles complex128 cleanly across all modes + bounded max_bytes
    local_h5 = LocalHdf5Adapter()
    h5_50 = h5_paths[50]
    datasets = local_h5.list_datasets(str(h5_50))
    by_path = {d.path: d for d in datasets}
    assert "/spectrum/eigenstates" in by_path
    assert by_path["/spectrum/eigenstates"].is_complex is True
    assert by_path["/spectrum/eigenstates"].dtype == "complex128"
    assert by_path["/spectrum/eigenstates"].shape == [50, 50]

    for mode in ("magnitude", "phase", "real", "imag", "both"):
        sl = local_h5.read_slice(
            Hdf5SliceRequest(
                file_path=str(h5_50),
                dataset_path="/spectrum/eigenstates",
                selection="0:8, 0:4",
                complex_mode=mode,  # type: ignore[arg-type]
            )
        )
        assert sl.is_complex is True
        assert sl.has_nan is False
        assert sl.has_inf is False
        assert sl.shape == [8, 4]
        assert sl.truncated is False

    # Verify bounded max_bytes truncation on complex128 (50x50x16B = 40,000B > 1024B)
    bounded = local_h5.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_50),
            dataset_path="/spectrum/eigenstates",
            selection=":",
            complex_mode="magnitude",
            max_bytes=1024,
        )
    )
    assert bounded.truncated is True
    assert bounded.shape[0] * bounded.shape[1] * 16 <= 1024

    # Verify scripts/h5grove_server.py loads cleanly and complex128 works over HTTP/h5grove
    h5grove_script = REPO_ROOT / "scripts" / "h5grove_server.py"
    spec = importlib.util.spec_from_file_location("h5grove_server_mod", h5grove_script)
    assert spec is not None and spec.loader is not None
    h5grove_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h5grove_mod)
    assert callable(h5grove_mod.build_app)

    if (
        importlib.util.find_spec("fastapi") is not None
        and importlib.util.find_spec("h5grove") is not None
    ):
        from fastapi.testclient import TestClient  # type: ignore[import-not-found]

        test_client = TestClient(h5grove_mod.build_app(repo / "runs"))
        health_resp = test_client.get("/health")
        assert health_resp.status_code == 200
        grove_client = H5GroveClientAdapter(base_url="http://testserver", client=test_client)
    else:
        grove_client = H5GroveClientAdapter(
            base_url="http://127.0.0.1:8888",
            client=_build_local_h5grove_mock_client(repo / "runs"),
        )

    grove_slice = grove_client.read_slice(
        Hdf5SliceRequest(
            file_path="fluxonium_ncut_50.h5",
            dataset_path="/spectrum/eigenstates",
            selection="0:8, 0:4",
            complex_mode="both",
        )
    )
    local_both = local_h5.read_slice(
        Hdf5SliceRequest(
            file_path=str(h5_50),
            dataset_path="/spectrum/eigenstates",
            selection="0:8, 0:4",
            complex_mode="both",
        )
    )
    assert grove_slice.is_complex is True
    assert grove_slice.has_nan is False
    assert grove_slice.shape == local_both.shape
    assert grove_slice.mean_value == pytest.approx(local_both.mean_value, rel=1e-12)

    # =========================================================================
    # 3. PhysicsVerificationGate: invariants, anti-tamper, BACKTRACKS pre-flight
    # =========================================================================
    gate = PhysicsVerificationGate(workspace_root=repo)
    sol50 = sweep_outputs[50]

    contract = VerificationContract(
        contract_id="fluxonium-sweet-spot-v1",
        title="Fluxonium spectrum & dispersive readout verification",
        conventions_file="conventions.yaml",
        required_invariants=[
            "no_nan_inf",
            "conventions_match",
            "hermiticity",
            "unitarity",
            "density_matrix",
            "convergence",
            "scqubits_chi_pitfalls",
        ],
        tolerances={
            "hermiticity": 1e-10,
            "unitarity": 1e-10,
            "density_matrix": 1e-10,
            "N_cut": 1e-4,
        },
        convergence_axes=["N_cut"],
        forbidden_proxies=["unconverged_rwa_shortcut"],
    )
    expected_contract_sha = contract.contract_sha256()

    metrics = {
        "H": sol50["H"],
        "U": sol50["U"],
        "rho": sol50["rho"],
        "convergence": {
            "N_cut": {
                15: sweep_outputs[15]["f01_GHz"],
                30: sweep_outputs[30]["f01_GHz"],
                50: sweep_outputs[50]["f01_GHz"],
            }
        },
    }
    receipt = gate.verify_contract(
        contract,
        expected_contract_sha256=expected_contract_sha,
        metrics=metrics,
        source_files=[solver_path, paper_tex],
        run_id="flux-ncut-50",
    )
    assert receipt.passed is True, [r.model_dump() for r in receipt.results if not r.passed]
    assert verify_receipt_integrity(receipt) is True
    assert (repo / ".research" / "receipts" / f"{receipt.receipt_id}.json").is_file()
    result_names = {r.name for r in receipt.results}
    assert {
        "contract_integrity",
        "conventions_match",
        "no_nan_inf",
        "hermiticity:H",
        "unitarity:U",
        "density_matrix:rho",
        "convergence:N_cut",
        "scqubits_chi_pitfalls",
    }.issubset(result_names)

    # Anti-tamper check MUST FAIL when someone loosens a tolerance
    loosened_contract = contract.model_copy(
        update={"tolerances": {**contract.tolerances, "N_cut": 0.5}}
    )
    tamper_receipt = gate.verify_contract(
        loosened_contract,
        expected_contract_sha256=expected_contract_sha,
        metrics=metrics,
        source_files=[solver_path],
        run_id="flux-ncut-50",
    )
    assert tamper_receipt.passed is False
    assert tamper_receipt.results[0].name == "contract_integrity"
    assert "tamper" in tamper_receipt.results[0].message.lower()

    # BACKTRACKS.md pre-flight catches a ruled-out strong-drive RWA regime
    backtracks_file = repo / "knowledge" / "BACKTRACKS.md"
    append_backtrack(
        backtracks_file,
        BacktrackEntry(
            id="BT-RWA-01",
            title="Strong-drive RWA breakdown on fluxonium",
            regime={
                "approximation": "RWA",
                "drive_ratio_Omega_over_omega01": {"min": 0.1},
            },
            hypothesis="Standard RWA remains valid at Omega / omega_01 >= 0.1.",
            reason_ruled_out="Bloch-Siegert shift exceeds 15 MHz and breaks dispersive readout fidelity.",
            evidence_refs=["runs/fluxonium_ncut_50.h5#/spectrum/evals_GHz"],
            reconsider_when="Using full time-periodic Floquet Hamiltonian without RWA.",
        ),
    )
    hits = gate.check_backtracks_preflight(
        backtracks_file,
        {"approximation": "RWA", "drive_ratio_Omega_over_omega01": 0.25},
    )
    assert len(hits) == 1
    assert hits[0].id == "BT-RWA-01"
    warnings = format_backtrack_warnings(hits)
    assert any("BT-RWA-01" in w and "Bloch-Siegert" in w for w in warnings)

    # Weak-drive regime outside the ruled-out interval must NOT trigger a false alarm
    weak_hits = gate.check_backtracks_preflight(
        backtracks_file,
        {"approximation": "RWA", "drive_ratio_Omega_over_omega01": 0.02},
    )
    assert weak_hits == []

    # =========================================================================
    # 4. ReferenceAwareSweeper (lemmata-gc) + hooks/run_before_edit.py
    # =========================================================================
    scratch_file = repo / "scratch" / "unreferenced_notes.tmp"
    scratch_file.parent.mkdir(parents=True, exist_ok=True)
    scratch_payload = "temporary fluxonium scratch pad\n"
    scratch_file.write_text(scratch_payload, encoding="utf-8")

    sweeper = ReferenceAwareSweeper(repo)
    plan = sweeper.plan_cleanup([fig_path, h5_50, scratch_file])
    blocked_paths = {c.path for c in plan.blocked}
    eligible_paths = {c.path for c in plan.eligible}
    assert "paper/figs/fluxonium_convergence.pdf" in blocked_paths
    assert "runs/fluxonium_ncut_50.h5" in blocked_paths
    assert "scratch/unreferenced_notes.tmp" in eligible_paths

    # hooks/run_before_edit.py MUST exit with code 2 on git worktree remove & rm -rf over .h5
    before_edit_hook = repo / "hooks" / "run_before_edit.py"
    for destructive_cmd in (
        f"git worktree remove --force {repo}",
        "rm -rf runs",
    ):
        hook_payload = json.dumps(
            {
                "cwd": str(repo),
                "tool_input": {"command": destructive_cmd},
            }
        )
        hook_proc = subprocess.run(
            [sys.executable, str(before_edit_hook)],
            input=hook_payload,
            capture_output=True,
            text=True,
            check=False,
        )
        assert hook_proc.returncode == 2, (
            f"Expected exit code 2 for `{destructive_cmd}`, got {hook_proc.returncode}; "
            f"stderr={hook_proc.stderr!r}"
        )
        assert "lemmata-guard" in hook_proc.stderr

    # Two-phase SHA-256 confirmation token MUST fail closed on wrong token
    with pytest.raises(ValueError, match="mismatch|tampered"):
        sweeper.execute_cleanup(plan, confirm_token="0" * 64)
    assert scratch_file.is_file()

    # Valid token moves unreferenced scratch file into .research/trash/ while keeping protected files
    trashed = sweeper.execute_cleanup(plan, confirm_token=plan.plan_token)
    assert len(trashed) == 1
    assert not scratch_file.exists()
    assert Path(trashed[0].trash_path).is_file()
    assert fig_path.is_file()
    assert h5_50.is_file()

    # Restore cleanly from .research/trash/
    restored_path = sweeper.restore_trash(trashed[0].trash_id)
    assert restored_path == scratch_file.resolve()
    assert scratch_file.read_text(encoding="utf-8") == scratch_payload

    # =========================================================================
    # 5. KnowledgeGraphEngine (lemmata-kg): visual isolation, staleness, PRs, log chain
    # =========================================================================
    kg = KnowledgeGraphEngine(repo)
    kg.upsert_node(
        ClaimNode(
            id="A-rwa-weak-drive",
            kind=ClaimKind.ASSUMPTION,
            title="Weak-drive rotating-wave approximation",
            statement="Drive amplitude satisfies Omega / omega_01 << 0.1 so counter-rotating terms vanish.",
            status=EpistemicStatus.VERIFIED,
            conventions_sha256=conv_sha,
        )
    )
    kg.upsert_node(
        ClaimNode(
            id="L-dispersive-chi",
            kind=ClaimKind.LEMMA,
            title="Second-order dispersive shift formula",
            statement="chi_01 = -3.204 MHz relative to |0> with Lamb shift booked separately.",
            status=EpistemicStatus.VERIFIED,
            artifacts=[
                ArtifactRef(
                    file="runs/fluxonium_ncut_50.h5",
                    hdf5_path="runs/fluxonium_ncut_50.h5#/spectrum/chi_rel_GHz",
                    run_id="flux-ncut-50",
                    logic_hash=code_ver.logic_hash,
                )
            ],
            conventions_sha256=conv_sha,
        )
    )
    kg.upsert_node(
        ClaimNode(
            id="C-sweet-spot-readout",
            kind=ClaimKind.CLAIM,
            title="High-contrast dispersive readout at phi_ext=0.25",
            statement="Readout contrast exceeds threshold under converged N_cut=50 fluxonium spectrum.",
            status=EpistemicStatus.VERIFIED,
            artifacts=[ArtifactRef(file="paper/main.tex", line_start=36, line_end=48)],
            conventions_sha256=conv_sha,
        )
    )
    kg.upsert_node(
        ClaimNode(
            id="F-convergence-fig",
            kind=ClaimKind.FIGURE,
            title="Fluxonium cutoff convergence figure",
            statement="Shows f01 and chi01 convergence across N_cut = 15, 30, 50.",
            status=EpistemicStatus.VERIFIED,
            artifacts=[
                ArtifactRef(file="paper/figs/fluxonium_convergence.pdf", sha256=fig_prov.sha256),
                ArtifactRef(file="paper/main.tex", line_start=45, line_end=50),
            ],
        )
    )

    kg.add_edge(KnowledgeEdge(source="L-dispersive-chi", target="A-rwa-weak-drive", kind=EdgeKind.ASSUMES))
    kg.add_edge(KnowledgeEdge(source="C-sweet-spot-readout", target="L-dispersive-chi", kind=EdgeKind.DEPENDS_ON))
    kg.add_edge(KnowledgeEdge(source="F-convergence-fig", target="C-sweet-spot-readout", kind=EdgeKind.VISUALIZES))

    # Visual layout move MUST trigger 0 staleness and preserve semantic_sha256
    assumption_before = kg.get_node("A-rwa-weak-drive")
    assert assumption_before is not None
    sem_hash_before = assumption_before.semantic_sha256()
    moved = kg.update_visual_layout(
        "A-rwa-weak-drive",
        layout_x=320.0,
        layout_y=140.0,
        cluster="readout",
        color="#2563eb",
        pinned_layout=True,
    )
    assert moved.semantic_sha256() == sem_hash_before
    for cid in ("L-dispersive-chi", "C-sweet-spot-readout", "F-convergence-fig"):
        node = kg.get_node(cid)
        assert node is not None and node.status == EpistemicStatus.VERIFIED

    # Refuting Assumption MUST transitively mark Lemma, Claim, Figure STALE and flag paper/main.tex
    refute_report = kg.refute_claim(
        "A-rwa-weak-drive",
        "Strong readout drive Omega/omega_01 = 0.25 violates RWA (BT-RWA-01)",
    )
    assert set(refute_report.transitively_affected) == {
        "L-dispersive-chi",
        "C-sweet-spot-readout",
        "F-convergence-fig",
    }
    assert "paper/main.tex" in refute_report.affected_manuscript_files
    for cid in ("L-dispersive-chi", "C-sweet-spot-readout", "F-convergence-fig"):
        stale_node = kg.get_node(cid)
        assert stale_node is not None and stale_node.status == EpistemicStatus.STALE

    # Propose + apply Knowledge PR unified diff superseding RWA with Floquet exact assumption
    proposal = kg.propose_refactor(
        title="Replace RWA assumption with full Floquet treatment",
        rationale="Accounts for Bloch-Siegert shifts at strong readout drive.",
        operations=[
            {
                "op": "supersede",
                "old_id": "A-rwa-weak-drive",
                "new_id": "A-floquet-exact",
                "note": "Supersedes weak-drive RWA with full Floquet quasienergy formalism",
                "new_node": {
                    "kind": "assumption",
                    "title": "Time-periodic Floquet quasienergy formalism",
                    "statement": "Retains counter-rotating drive terms exactly in extended Sambe space.",
                    "status": "proposed",
                },
            }
        ],
    )
    assert "--- a/knowledge/claims/A-rwa-weak-drive.md" in proposal.unified_diff
    assert "+++ b/knowledge/claims/A-floquet-exact.md" in proposal.unified_diff
    # Proposal preview must NOT mutate canonical disk files prior to apply_proposal
    assert not (repo / "knowledge" / "claims" / "A-floquet-exact.md").exists()

    applied_ids = kg.apply_proposal(proposal.proposal_id, actor="researcher")
    assert {"A-rwa-weak-drive", "A-floquet-exact"}.issubset(set(applied_ids))
    floquet_node = kg.get_node("A-floquet-exact")
    old_assumption = kg.get_node("A-rwa-weak-drive")
    assert floquet_node is not None
    assert old_assumption is not None and old_assumption.status == EpistemicStatus.SUPERSEDED

    # Hash-chained events.jsonl MUST verify clean before tampering, and FAIL after tampering
    clean_chain = kg.verify_event_log()
    assert clean_chain.valid is True
    assert clean_chain.event_count >= 6

    events_file = repo / "knowledge" / "events.jsonl"
    raw_lines = events_file.read_text(encoding="utf-8").splitlines()
    tampered_event = json.loads(raw_lines[0])
    tampered_event["actor"] = "unauthorized-editor"
    raw_lines[0] = json.dumps(tampered_event, sort_keys=True)
    events_file.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")

    tampered_chain = kg.verify_event_log()
    assert tampered_chain.valid is False

    # =========================================================================
    # 6. SrunxHpcAdapter + AuthCircuitBreaker + plan_selective_pull (lemmata-hpc)
    # =========================================================================
    fake_now = [1_700_000_000.0]
    breaker = AuthCircuitBreaker(repo, now_fn=lambda: fake_now[0])
    ssh_calls: list[list[str]] = []

    def _failing_auth_runner(argv: Sequence[str], _timeout: int) -> CommandResult:
        ssh_calls.append(list(argv))
        return CommandResult(
            returncode=255,
            stderr="Permission denied (publickey,keyboard-interactive). Duo two-factor required.",
        )

    hpc = SrunxHpcAdapter(
        repo,
        circuit_breaker=breaker,
        runner=_failing_auth_runner,
        synced_mounts=[repo / "sim"],
        enforce_sbatch_lint=False,
    )

    # Container shell injection MUST be rejected before any SSH call; valid container safely quoted
    with pytest.raises(ContainerValidationError):
        validate_and_quote_container("fluxonium.sif; rm -rf /")
    with pytest.raises(ContainerValidationError):
        hpc.submit(
            ClusterJobSpec(
                cluster="quest",
                name="flux-inject",
                script_path="scripts/run.sbatch",
                work_dir="/scratch/user/flux",
                container_image="flux.sif $(whoami)",
            )
        )
    assert len(ssh_calls) == 0

    quoted = validate_and_quote_container(
        "/opt/containers/fluxonium_v2.sif",
        mounts=["/scratch/user/runs:/work/runs:rw"],
        env={"OMP_NUM_THREADS": "4"},
        runtime="apptainer",
    )
    assert quoted.argv[0] == "apptainer"
    assert "/opt/containers/fluxonium_v2.sif" in quoted.shell_command

    # Auth error MUST trip 15-minute (900s) cooldown circuit breaker and block immediate retries
    with pytest.raises(ClusterAuthError):
        hpc.status(["123456"], cluster="quest")
    assert len(ssh_calls) == 1

    cb_check = breaker.check("quest")
    assert cb_check.allowed is False
    assert cb_check.state.tripped is True
    assert cb_check.remaining_seconds == pytest.approx(900.0)

    with pytest.raises(CircuitBreakerOpenError):
        hpc.status(["123456"], cluster="quest")
    assert len(ssh_calls) == 1  # No second SSH call while breaker is open!

    # Selective pull MUST reject synced code mounts, NEVER include `--delete`, and leave checkpoints on scratch
    unsafe_manifest = ArtifactManifest(
        job_id="123456",
        run_id="flux-ncut-50",
        remote_dir="/scratch/user/fluxonium_job_123456",
        local_target_dir=str(repo / "sim"),
    )
    with pytest.raises(UnsafePullTargetError):
        hpc.plan_selective_pull(unsafe_manifest, cluster="quest")

    safe_manifest = ArtifactManifest(
        job_id="123456",
        run_id="flux-ncut-50",
        remote_dir="/scratch/user/fluxonium_job_123456",
        local_target_dir=str(repo / "pulled_outputs" / "job_123456"),
        max_file_mb=20.0,
    )
    pull_plan = hpc.plan_selective_pull(
        safe_manifest,
        cluster="quest",
        remote_files=[
            {"path": "summary_fluxonium.h5", "size_bytes": 2 * 1024 * 1024},
            {"path": "convergence.json", "size_bytes": 42_000},
            {"path": "figs/fluxonium_convergence.pdf", "size_bytes": 1_200_000},
            {"path": "fluxonium_checkpoint_step500.h5", "size_bytes": 4_500_000_000},
            {"path": "full_state_trajectory.h5", "size_bytes": 3_200_000_000},
            {"path": "oversized_raster.png", "size_bytes": 50 * 1024 * 1024},
        ],
    )
    rsync_cmd = pull_plan["rsync_command"]
    assert not any(flag.startswith("--delete") or flag == "--remove-source-files" for flag in rsync_cmd)
    included = {f["path"] for f in pull_plan["included_files"]}
    skipped = {f["path"]: f["reason"] for f in pull_plan["skipped_files"]}
    assert included == {
        "summary_fluxonium.h5",
        "convergence.json",
        "figs/fluxonium_convergence.pdf",
    }
    assert "fluxonium_checkpoint_step500.h5" in skipped
    assert "full_state_trajectory.h5" in skipped
    assert skipped["fluxonium_checkpoint_step500.h5"].startswith("matches_keep_remote_glob:")
    assert skipped["full_state_trajectory.h5"].startswith("matches_keep_remote_glob:")
    assert skipped["oversized_raster.png"].startswith("exceeds_max_file_mb:")


def test_sidechat_to_kg_and_gc_integration(tmp_path: Path) -> None:
    """Verify cross-package integration across `lemmata-sidechat`, `lemmata-kg`, and `lemmata-gc`."""
    repo = tmp_path / "sidechat_kg_gc"
    repo.mkdir()
    h5_file = repo / "runs" / "floquet_scan.h5"
    h5_file.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5_file, "w") as fh:
        fh.create_dataset("quasienergies", data=np.array([0.0, 4.74335], dtype=np.float64))

    sidechat = SideChatTreeStore(repo)
    kg = KnowledgeGraphEngine(repo)

    system_prompt = "You are a computational physics assistant inspecting fluxonium readout."
    root = sidechat.create_root(
        "Floquet readout investigation",
        initial_turns=[
            SideChatTurn(turn_index=0, role="user", content="Check Bloch-Siegert shift at Omega=0.25*w01."),
            SideChatTurn(turn_index=1, role="assistant", content="Comparing RWA vs Floquet quasienergies."),
        ],
        tree_id="flux-floquet-tree",
    )
    root_assembled = sidechat.assemble_prompt_prefix(root.id, static_system_prompt=system_prompt)

    anchor = parse_artifact_anchor(
        "runs/floquet_scan.h5#/quasienergies",
        excerpt="Floquet quasienergy splitting at strong drive",
    )
    branch = sidechat.spawn_branch(
        root.id,
        "Verify Floquet quasienergy dataset",
        parent_turn_index=1,
        anchor=anchor,
        context_mode=ContextMode.PREFIX_FORK,
    )
    branch_assembled = sidechat.assemble_prompt_prefix(branch.id, static_system_prompt=system_prompt)
    # KV-cache invariant: child prefix SHA-256 matches parent byte-identically
    assert branch_assembled["cache_prefix_sha256"] == root_assembled["cache_prefix_sha256"]

    # Host read-only guard blocks mutating tools without altering prefix
    blocked_decision = sidechat.enforce_tool_access(branch.id, "write_file", is_mutating=True)
    assert blocked_decision.allowed is False

    # Draft-only distillation must NEVER mutate parent turns
    draft = sidechat.distill_to_draft(
        branch.id,
        ["Floquet quasienergy resolves the 15 MHz Bloch-Siegert shift cleanly."],
    )
    assert draft.draft_only is True
    assert "<sidechat_distill" in draft.quoted_markdown
    root_after = sidechat.get_node(root.id)
    assert root_after is not None and len(root_after.turns) == 2

    # Promote takeaway into lemmata-kg -> lemmata-gc must now protect runs/floquet_scan.h5!
    promoted = sidechat.promote_to_claim(
        branch.id,
        kg,
        "Floquet quasienergies recover strong-drive dispersive shift",
        ["Verified against runs/floquet_scan.h5#/quasienergies."],
        claim_id="C-floquet-dispersive",
    )
    assert promoted.id == "C-floquet-dispersive"
    assert kg.get_node("C-floquet-dispersive") is not None

    sweeper = ReferenceAwareSweeper(repo)
    plan = sweeper.plan_cleanup([h5_file])
    assert len(plan.eligible) == 0
    assert len(plan.blocked) == 1
    assert any(
        ref.root_kind == ProtectedRootKind.KNOWLEDGE_GRAPH for ref in plan.blocked[0].protected_by
    )

