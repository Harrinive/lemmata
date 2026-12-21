"""Offline unit tests for `lemmata_verify` (invariants, anti-tamper gate, literature, MCP)."""

from __future__ import annotations

import asyncio
import math
import os
import sqlite3
from pathlib import Path

import httpx
import numpy as np
import pytest
from lemmata_core import (
    BacktrackEntry,
    ConventionLock,
    HealthStatus,
    LiteratureAdapter,
    VerificationContract,
    VerificationGateAdapter,
    append_backtrack,
    save_conventions,
)
from lemmata_verify import (
    PhysicsVerificationGate,
    ZoteroArxivAdapter,
    audit_citations_in_text,
    check_backtracks_preflight,
    check_branch_overlap,
    check_convergence_ladder,
    check_density_matrix,
    check_hermiticity,
    check_latex_hardcoded_numbers,
    check_no_nan_inf,
    check_scqubits_chi_pitfalls,
    check_unitarity,
    format_backtrack_warnings,
    load_receipt,
    normalize_arxiv_id,
    normalize_doi,
    verify_receipt_integrity,
)
from lemmata_verify import mcp_server as verify_mcp

# --- Part 1: Computational physics invariants ---


@pytest.mark.unit
def test_check_no_nan_inf_real_and_complex() -> None:
    clean = {
        "evals": np.array([0.0, 4.52, 8.91]),
        "psi": np.array([1.0 + 0.0j, 0.0 + 1.0j]) / np.sqrt(2.0),
        "nested": {"delta": 1e-6, "list": [1.0, 2.0]},
    }
    res = check_no_nan_inf(clean)
    assert res.passed is True
    assert res.status == HealthStatus.PASS
    assert res.measured == 0.0

    bad_complex = {"psi": np.array([1.0 + 0.0j, complex(0.0, math.nan), complex(math.inf, 0.0)])}
    res_bad = check_no_nan_inf(bad_complex)
    assert res_bad.passed is False
    assert res_bad.status == HealthStatus.FAIL
    assert res_bad.measured == 2.0
    assert "psi" in res_bad.message


@pytest.mark.unit
def test_check_hermiticity_and_unitarity() -> None:
    sigma_y = np.array([[0.0, -1.0j], [1.0j, 0.0]], dtype=np.complex128)
    assert check_hermiticity(sigma_y, atol=1e-12).passed is True
    assert check_unitarity(sigma_y, atol=1e-12).passed is True

    # Non-Hermitian Hamiltonian
    bad_h = np.array([[1.0, 0.2j], [0.2j, 2.0]], dtype=np.complex128)
    h_res = check_hermiticity(bad_h, atol=1e-10)
    assert h_res.passed is False
    assert h_res.measured is not None and h_res.measured == pytest.approx(0.4, abs=1e-12)

    # Non-unitary evolution operator
    bad_u = np.array([[1.0, 0.1], [0.0, 1.0]], dtype=np.float64)
    u_res = check_unitarity(bad_u, atol=1e-10)
    assert u_res.passed is False
    assert u_res.status == HealthStatus.FAIL

    # Non-square matrix rejected cleanly
    assert check_hermiticity(np.zeros((2, 3))).passed is False
    assert check_unitarity(np.zeros((2, 3))).passed is False


@pytest.mark.unit
def test_check_density_matrix() -> None:
    # Valid mixed qubit state
    rho_valid = np.array([[0.7, 0.2 - 0.1j], [0.2 + 0.1j, 0.3]], dtype=np.complex128)
    res_ok = check_density_matrix(rho_valid, atol=1e-10)
    assert res_ok.passed is True
    assert "purity=" in res_ok.message

    # Wrong trace
    rho_trace = np.array([[0.6, 0.0], [0.0, 0.6]], dtype=np.complex128)
    res_tr = check_density_matrix(rho_trace, atol=1e-10)
    assert res_tr.passed is False
    assert "Tr(rho)" in res_tr.message

    # Non-PSD (negative eigenvalue)
    rho_neg = np.array([[1.2, 0.0], [0.0, -0.2]], dtype=np.complex128)
    res_neg = check_density_matrix(rho_neg, atol=1e-10)
    assert res_neg.passed is False
    assert "negative eigenvalue" in res_neg.message

    # Non-Hermitian
    rho_nh = np.array([[0.5, 0.3], [0.0, 0.5]], dtype=np.complex128)
    assert check_density_matrix(rho_nh, atol=1e-10).passed is False


@pytest.mark.unit
def test_check_convergence_ladder_cutoff_and_timestep() -> None:
    # Increasing Hilbert-space cutoff N_cut
    ncut_pass = check_convergence_ladder({20: 1.5010, 30: 1.5001, 40: 1.50002}, tol=1e-4)
    assert ncut_pass.passed is True
    assert ncut_pass.measured == pytest.approx(8e-5, rel=1e-6)

    ncut_fail = check_convergence_ladder({20: 1.51, 30: 1.505, 40: 1.502}, tol=1e-4)
    assert ncut_fail.passed is False
    assert ncut_fail.measured == pytest.approx(3e-3, rel=1e-6)

    # Decreasing step size dt -> dt/2 (auto-detected monotonic decreasing order)
    dt_ladder = {0.1: 0.991, 0.05: 0.9985, 0.025: 0.99855}
    dt_res = check_convergence_ladder(dt_ladder, tol=1e-4, relative=True)
    assert dt_res.passed is True
    assert dt_res.measured is not None and dt_res.measured < 1e-4

    # Single-point ladder fails closed
    assert check_convergence_ladder({30: 1.5}, tol=1e-3).passed is False

    # NaN in ladder fails closed
    assert check_convergence_ladder({20: 1.5, 30: float("nan")}, tol=1e-3).passed is False


@pytest.mark.unit
def test_check_branch_overlap_detects_avoided_crossing_swap() -> None:
    # Smooth adiabatic step (small rotation angle -> high diagonal overlap)
    theta = 0.05
    eig_a = np.eye(3, dtype=np.complex128)
    eig_b_smooth = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, np.cos(theta), -np.sin(theta)],
            [0.0, np.sin(theta), np.cos(theta)],
        ],
        dtype=np.complex128,
    )
    res_smooth = check_branch_overlap(eig_a, eig_b_smooth, min_overlap=0.9)
    assert res_smooth.passed is True
    assert res_smooth.measured is not None and res_smooth.measured > 0.99

    # Avoided-crossing branch swap: naive energy ordering swaps columns 1 and 2
    eig_b_swapped = eig_b_smooth[:, [0, 2, 1]]
    res_swap = check_branch_overlap(eig_a, eig_b_swapped, min_overlap=0.9)
    assert res_swap.passed is False
    assert res_swap.status == HealthStatus.FAIL
    assert "branch swap" in res_swap.message.lower()
    assert "1->2" in res_swap.message

    # Strong hybridization (45-degree mixing, no swap if tie broken identically, overlap 0.5 < 0.9)
    c = 1.0 / np.sqrt(2.0)
    eig_b_hybrid = np.array([[1.0, 0.0], [0.0, 1.0]])
    eig_a_hybrid = np.array([[c, -c], [c, c]])
    res_hyb = check_branch_overlap(eig_a_hybrid, eig_b_hybrid, min_overlap=0.9)
    assert res_hyb.passed is False


@pytest.mark.unit
def test_check_scqubits_chi_pitfalls() -> None:
    bad_code = """
import scqubits as scq
# Mistake 1: treating chi[..., 0] as physical shift
shift_0 = ps["chi", 0, 1][..., 0]
# Mistake 2: summing single-qubit chis for |11>
chi_11 = chi_q1 + chi_q2
# Mistake 3: bare + chi without lamb
f_dressed = bare_freq + chi_01
"""
    findings = check_scqubits_chi_pitfalls(bad_code, file="sim.py")
    rule_ids = {f.rule_id for f in findings}
    assert "scqubits_chi_ground_zero" in rule_ids
    assert "scqubits_summed_single_qubit_chi" in rule_ids
    assert "scqubits_bare_dressed_missing_lamb" in rule_ids

    clean_code = """
# ASSERT_CONVENTION(chi_convention == scqubits_relative_to_ground_zero)
assert np.allclose(ps["chi", 0, 1][..., 0], 0.0)
chi_01 = ps["chi", 0, 1][..., 1]
lamb_0 = ps["lamb", 0, 1]
f_dressed_0 = bare_freq + lamb_0
f_11 = target_freq(init=(0, 0, 0), final=(1, 1, 0))
"""
    assert check_scqubits_chi_pitfalls(clean_code, file="clean.py") == []


@pytest.mark.unit
def test_check_latex_hardcoded_numbers() -> None:
    tex = r"""
\documentclass{revtex4-2}
\begin{document}
% Comment with 99.99 should be ignored
\includegraphics[width=0.85\linewidth]{figs/sweep.pdf}
We obtain a dispersive shift of \ckvalue{chi_MHz} MHz and fidelity 0.9992 [run:sim-042#fidelity].
However, the leakage drops to 0.0014 and the drive is \SI{4.32}{GHz} in this regime.
\end{document}
"""
    findings = check_latex_hardcoded_numbers(tex, bound_values={"leakage": 0.0014, "chi_MHz": 1.25})
    values = {f.value for f in findings}
    assert "0.0014" in values
    assert "4.32" in values
    assert "0.9992" not in values
    assert "0.85" not in values
    matched = [f for f in findings if f.value == "0.0014"]
    assert matched[0].matched_bound_key == "leakage"

    grounded_tex = r"""
\begin{document}
The measured shift is \ckvalue{chi_MHz} MHz (see Fig.~\ref{fig:1}, \cite{Koch2007}).
Fidelity reaches 99.95\% [run:run-100#F].
\end{document}
"""
    assert check_latex_hardcoded_numbers(grounded_tex, bound_values={"chi_MHz": 1.25}) == []


# --- Part 2: Anti-tamper PhysicsVerificationGate & receipts ---


@pytest.mark.unit
def test_verification_gate_anti_tamper_and_receipt_persistence(tmp_path: Path) -> None:
    save_conventions(ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "conventions.yaml")
    solver = tmp_path / "solver.py"
    solver.write_text(
        "# ASSERT_CONVENTION(hbar == 1)\n"
        "# ASSERT_CONVENTION(frequency_unit == GHz)\n"
        "# ASSERT_CONVENTION(fourier_sign == exp(-i*omega*t))\n"
        "def run(): return 0.005\n",
        encoding="utf-8",
    )

    gate = PhysicsVerificationGate(workspace_root=tmp_path)
    assert isinstance(gate, VerificationGateAdapter)

    contract = VerificationContract(
        contract_id="fluxonium-conv-01",
        title="Fluxonium readout convergence",
        required_invariants=["no_nan_inf", "conventions_match", "hermiticity"],
        tolerances={"delta_chi_MHz": 0.01, "N_cut": 1e-4, "hermiticity": 1e-10},
        convergence_axes=["N_cut"],
        forbidden_proxies=["unconverged_proxy"],
    )
    expected_sha = contract.contract_sha256()

    # 1. Legitimate pass -> persisted tamper-evident receipt
    H = np.array([[4.5, 0.05j], [-0.05j, 5.1]], dtype=np.complex128)
    receipt = gate.verify_contract(
        contract,
        expected_contract_sha256=expected_sha,
        metrics={
            "delta_chi_MHz": 0.003,
            "hamiltonian": H,
            "convergence": {"N_cut": {20: 1.201, 30: 1.20005, 40: 1.20001}},
        },
        source_files=[solver],
        run_id="run-001",
    )
    assert receipt.passed is True
    assert verify_receipt_integrity(receipt) is True

    receipt_file = tmp_path / ".research" / "receipts" / f"{receipt.receipt_id}.json"
    assert receipt_file.is_file()
    reloaded = load_receipt(receipt_file)
    assert verify_receipt_integrity(reloaded) is True

    # Tampering with persisted receipt breaks digest check
    tampered_receipt = reloaded.model_copy(update={"passed": False})
    assert verify_receipt_integrity(tampered_receipt) is False

    # 2. Optimizer agent weakens contract threshold -> immediate anti-tamper FAIL!
    weakened_contract = contract.model_copy(update={"tolerances": {"delta_chi_MHz": 10.0}})
    tamper_rcpt = gate.verify_contract(
        weakened_contract,
        expected_contract_sha256=expected_sha,
        metrics={"delta_chi_MHz": 0.001},
        source_files=[solver],
    )
    assert tamper_rcpt.passed is False
    assert tamper_rcpt.results[0].name == "contract_integrity"
    assert "tamper" in tamper_rcpt.results[0].message.lower()
    assert verify_receipt_integrity(tamper_rcpt) is True

    # 3. Forbidden proxy usage fails closed
    bad_solver = tmp_path / "bad_solver.py"
    bad_solver.write_text(
        "# ASSERT_CONVENTION(hbar == 1)\nmetric = unconverged_proxy(x)\n",
        encoding="utf-8",
    )
    proxy_rcpt = gate.verify_contract(
        contract,
        expected_contract_sha256=expected_sha,
        metrics={
            "delta_chi_MHz": 0.003,
            "hamiltonian": H,
            "convergence": {"N_cut": {20: 1.201, 30: 1.20001}},
        },
        source_files=[bad_solver],
    )
    assert proxy_rcpt.passed is False
    assert any(r.name == "forbidden_proxies" and not r.passed for r in proxy_rcpt.results)


@pytest.mark.unit
def test_check_backtracks_preflight(tmp_path: Path) -> None:
    bt_path = tmp_path / "knowledge" / "BACKTRACKS.md"
    append_backtrack(
        bt_path,
        BacktrackEntry(
            id="BT-007",
            title="RWA fails under strong drive",
            regime={"omega_d_GHz": {"min": 0.5, "max": 2.5}, "model": "rwa"},
            reason_ruled_out="Bloch-Siegert shift exceeds 10 MHz.",
            reconsider_when="Using full Floquet Hamiltonian.",
        ),
    )

    hits = check_backtracks_preflight(bt_path, {"omega_d_GHz": 1.2, "model": "rwa"})
    assert [h.id for h in hits] == ["BT-007"]
    warnings = format_backtrack_warnings(hits)
    assert len(warnings) == 1
    assert "BT-007" in warnings[0]
    assert "Floquet" in warnings[0]

    assert check_backtracks_preflight(bt_path, {"omega_d_GHz": 0.1, "model": "rwa"}) == []


# --- Part 3: Literature adapter (read-only Zotero + offline mocked arXiv/CrossRef) ---


def _create_mock_zotero_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE itemTypes (itemTypeID INTEGER PRIMARY KEY, typeName TEXT);
        CREATE TABLE items (itemID INTEGER PRIMARY KEY, itemTypeID INTEGER, key TEXT);
        CREATE TABLE deletedItems (itemID INTEGER PRIMARY KEY);
        CREATE TABLE fields (fieldID INTEGER PRIMARY KEY, fieldName TEXT);
        CREATE TABLE itemDataValues (valueID INTEGER PRIMARY KEY, value TEXT);
        CREATE TABLE itemData (itemID INTEGER, fieldID INTEGER, valueID INTEGER);
        CREATE TABLE creators (creatorID INTEGER PRIMARY KEY, firstName TEXT, lastName TEXT);
        CREATE TABLE itemCreators (itemID INTEGER, creatorID INTEGER, orderIndex INTEGER);

        INSERT INTO itemTypes VALUES (1, 'journalArticle'), (2, 'attachment');
        INSERT INTO fields VALUES
            (1, 'title'), (2, 'date'), (3, 'DOI'), (4, 'extra'), (5, 'abstractNote');

        -- Item 1: Koch et al. 2007 Transmon paper
        INSERT INTO items VALUES (10, 1, 'KOCH2007Z');
        INSERT INTO itemDataValues VALUES
            (101, 'Charge-insensitive qubit design derived from the Cooper pair box'),
            (102, '2007-10-12'),
            (103, '10.1103/PhysRevA.76.042319'),
            (104, 'arXiv:cond-mat/0703002'),
            (105, 'Transmon qubit suppresses charge dispersion exponentially.');
        INSERT INTO itemData VALUES
            (10, 1, 101), (10, 2, 102), (10, 3, 103), (10, 4, 104), (10, 5, 105);
        INSERT INTO creators VALUES (1, 'Jens', 'Koch'), (2, 'Terri M.', 'Yu');
        INSERT INTO itemCreators VALUES (10, 1, 0), (10, 2, 1);

        -- Item 2: Deleted item (must be excluded)
        INSERT INTO items VALUES (20, 1, 'DELITEM99');
        INSERT INTO deletedItems VALUES (20);
        INSERT INTO itemDataValues VALUES (201, 'Deleted transmon draft');
        INSERT INTO itemData VALUES (20, 1, 201);

        -- Item 3: Attachment (must be excluded)
        INSERT INTO items VALUES (30, 2, 'ATTITEM99');
        INSERT INTO itemDataValues VALUES (301, 'Transmon PDF attachment');
        INSERT INTO itemData VALUES (30, 1, 301);
        """
    )
    conn.commit()
    conn.close()


@pytest.mark.unit
def test_zotero_readonly_sqlite_search(tmp_path: Path) -> None:
    # Include spaces in directory name to verify URI quoting with `mode=ro&immutable=1`.
    db_path = tmp_path / "My Zotero Library" / "zotero.sqlite"
    _create_mock_zotero_db(db_path)
    # Lock permissions to read-only to prove zero write/WAL attempts!
    os.chmod(db_path, 0o444)

    try:
        adapter = ZoteroArxivAdapter(zotero_db_path=db_path)
        assert isinstance(adapter, LiteratureAdapter)

        hits = adapter.search_zotero("Cooper pair box")
        assert len(hits) == 1
        rec = hits[0]
        assert rec.zotero_key == "KOCH2007Z"
        assert rec.year == 2007
        assert rec.doi == "10.1103/PhysRevA.76.042319"
        assert rec.arxiv_id == "cond-mat/0703002"
        assert rec.authors == ["Jens Koch", "Terri M. Yu"]
        assert rec.source == "zotero"

        # Deleted & attachment items must not appear
        assert len(adapter.search_zotero("transmon")) == 1
        assert adapter.search_zotero("Deleted") == []

        # Confirm immutable read-only created no WAL/SHM sidecar files
        assert not db_path.with_name("zotero.sqlite-wal").exists()
        assert not db_path.with_name("zotero.sqlite-shm").exists()

        # Missing Zotero DB returns [] cleanly without creating any file
        missing = tmp_path / "nonexistent" / "zotero.sqlite"
        assert ZoteroArxivAdapter(zotero_db_path=missing).search_zotero("fluxonium") == []
        assert not missing.exists()
    finally:
        os.chmod(db_path, 0o644)


@pytest.mark.unit
def test_arxiv_modern_legacy_ids_and_rate_limiter() -> None:
    assert normalize_arxiv_id("arXiv:2401.12345v2") == "2401.12345v2"
    assert normalize_arxiv_id("https://arxiv.org/abs/quant-ph/0703002") == "quant-ph/0703002"
    assert normalize_arxiv_id("cond-mat/0501234") == "cond-mat/0501234"
    assert normalize_arxiv_id("not-an-id") is None

    seen_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        id_list = request.url.params.get("id_list", "")
        seen_ids.append(id_list)
        if id_list == "2401.12345":
            xml = """<?xml version="1.0" encoding="UTF-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
              <entry>
                <title>High-Fidelity Fluxonium Readout</title>
                <published>2024-01-22T18:00:00Z</published>
                <summary>Dispersive readout with minimal leakage.</summary>
                <author><name>Alice Physicist</name></author>
                <arxiv:doi>10.1103/PRXQuantum.5.010301</arxiv:doi>
              </entry>
            </feed>"""
            return httpx.Response(200, text=xml)
        if id_list in {"quant-ph/0703002", "cond-mat/0501234"}:
            xml = f"""<?xml version="1.0" encoding="UTF-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom">
              <entry>
                <title>Classic Circuit QED Paper ({id_list})</title>
                <published>2007-03-01T00:00:00Z</published>
                <author><name>Jens Koch</name></author>
              </entry>
            </feed>"""
            return httpx.Response(200, text=xml)
        return httpx.Response(404, text="not found")

    now = [100.0]
    sleeps: list[float] = []

    def fake_time() -> float:
        return now[0]

    def fake_sleep(dt: float) -> None:
        sleeps.append(dt)
        now[0] += dt

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ZoteroArxivAdapter(
        http_client=client,
        min_arxiv_interval=3.0,
        time_fn=fake_time,
        sleep_fn=fake_sleep,
    )

    rec1 = adapter.lookup_arxiv("2401.12345")
    assert rec1 is not None
    assert rec1.title == "High-Fidelity Fluxonium Readout"
    assert rec1.year == 2024
    assert rec1.doi == "10.1103/PRXQuantum.5.010301"
    assert sleeps == []

    # Second call 0.5s later must sleep 2.5s to enforce 3.0s spacing
    now[0] += 0.5
    rec2 = adapter.lookup_arxiv("quant-ph/0703002")
    assert rec2 is not None
    assert rec2.arxiv_id == "quant-ph/0703002"
    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(2.5)

    # Pre-2007 cond-mat ID also supported
    now[0] += 5.0
    rec3 = adapter.lookup_arxiv("cond-mat/0501234")
    assert rec3 is not None
    assert rec3.arxiv_id == "cond-mat/0501234"
    assert len(sleeps) == 1  # > 3s elapsed, no extra sleep needed

    # 404 returns None rather than hallucinating
    now[0] += 5.0
    assert adapter.lookup_arxiv("2499.99999") is None
    assert seen_ids == ["2401.12345", "quant-ph/0703002", "cond-mat/0501234", "2499.99999"]


@pytest.mark.unit
def test_crossref_doi_lookup_and_citation_audit() -> None:
    assert normalize_doi("https://doi.org/10.1103/PhysRevA.76.042319") == "10.1103/PhysRevA.76.042319"
    assert normalize_doi("bad-doi") is None

    def handler(request: httpx.Request) -> httpx.Response:
        if "PhysRevA.76.042319" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "message": {
                        "title": ["Charge-insensitive qubit design derived from the Cooper pair box"],
                        "author": [{"given": "Jens", "family": "Koch"}],
                        "published-print": {"date-parts": [[2007, 10, 12]]},
                    }
                },
            )
        return httpx.Response(404, json={"status": "failed"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ZoteroArxivAdapter(http_client=client)

    rec = adapter.lookup_doi("10.1103/PhysRevA.76.042319")
    assert rec is not None
    assert rec.source == "crossref"
    assert rec.year == 2007
    assert rec.authors == ["Jens Koch"]

    # 404 must return None, never hallucinate
    assert adapter.lookup_doi("10.1103/DoesNotExist.999") is None

    # Citation audit across LaTeX & Pandoc
    prose = r"""
    As shown in \cite{Koch2007, Blais2021} and \citep[Sec.~2]{Phantom2029},
    see also [@Manucharyan2009; @Hallucinated2030].
    % \cite{CommentedOut2099}
    """
    audit = audit_citations_in_text(prose, known_keys=["Koch2007", "Blais2021", "Manucharyan2009"])
    assert audit.passed is False
    assert audit.ungrounded_keys == ["Phantom2029", "Hallucinated2030"]
    assert "CommentedOut2099" not in audit.cited_keys


# --- Part 4: MCP server tool registration & calls ---


@pytest.mark.unit
def test_lemmata_verify_mcp_tools(tmp_path: Path) -> None:
    tools = asyncio.run(verify_mcp.mcp.list_tools())
    tool_names = {t.name for t in tools}
    expected = {
        "verify_contract",
        "check_conventions",
        "check_matrix_invariants",
        "check_convergence",
        "check_backtracks",
        "lookup_arxiv",
        "lookup_doi",
        "search_zotero",
        "audit_latex_provenance",
    }
    assert expected.issubset(tool_names)

    # Test matrix invariants tool with complex representation
    mat_res = verify_mcp.check_matrix_invariants(
        matrix=[[0.0, 0.0], [0.0, 0.0]],
        matrix_imag=[[0.0, -1.0], [1.0, 0.0]],
        checks=["no_nan_inf", "hermiticity", "unitarity"],
    )
    assert mat_res["passed"] is True

    # Test convergence tool
    conv_res = verify_mcp.check_convergence(
        values_by_param={"20": 1.01, "30": 1.0001, "40": 1.00001},
        tol=1e-3,
    )
    assert conv_res["passed"] is True

    # Test LaTeX provenance audit tool
    tex_res = verify_mcp.audit_latex_provenance(
        tex_text=r"Shift is \ckvalue{chi} MHz \cite{Koch2007}.",
        known_citation_keys=["Koch2007"],
    )
    assert tex_res["passed"] is True


@pytest.mark.unit
def test_gate_convergence_accepts_sequence_pairs_and_array_values(tmp_path: Path) -> None:
    """Regression: verify_contract accepts Sequence[(cutoff, scalar|array)] and Mapping[cutoff, array]."""
    save_conventions(ConventionLock(hbar="1", frequency_unit="GHz"), tmp_path / "conventions.yaml")
    gate = PhysicsVerificationGate(workspace_root=tmp_path)
    contract = VerificationContract(
        contract_id="conv-shapes",
        title="Convergence shape regressions",
        required_invariants=["no_nan_inf", "conventions_match", "convergence"],
        tolerances={"convergence": 1e-3},
    )

    # 1. Sequence of (cutoff, scalar) tuples
    rcpt_seq_scalar = gate.verify_contract(
        contract,
        metrics={"convergence": [(60, 0.4875), (80, 0.48705), (100, 0.48701)]},
    )
    assert rcpt_seq_scalar.passed is True
    conv_res = next(r for r in rcpt_seq_scalar.results if r.name == "convergence_ladder")
    assert conv_res.passed is True
    assert conv_res.measured == pytest.approx(4e-5, abs=1e-9)

    # 2. Sequence of (cutoff, vector/array) tuples — computes max(abs(a - b)) cleanly
    rcpt_seq_vec = gate.verify_contract(
        contract,
        metrics={
            "convergence": [
                (60, [0.4875, 2.1310]),
                (80, [0.48705, 2.13010]),
                (100, [0.48701, 2.13002]),
            ]
        },
    )
    assert rcpt_seq_vec.passed is True
    vec_res = next(r for r in rcpt_seq_vec.results if r.name == "convergence_ladder")
    assert vec_res.passed is True
    assert vec_res.measured == pytest.approx(8e-5, abs=1e-9)

    # 3. Mapping with numeric string cutoffs -> list[float] values (MUST NOT treat cutoffs as nested axes!)
    rcpt_map_vec = gate.verify_contract(
        contract,
        metrics={
            "convergence": {
                "60": [0.4875, 2.1310],
                "80": [0.48705, 2.13010],
                "100": [0.48701, 2.13002],
            }
        },
    )
    assert rcpt_map_vec.passed is True
    map_vec_res = next(r for r in rcpt_map_vec.results if r.name == "convergence_ladder")
    assert map_vec_res.passed is True
    assert map_vec_res.measured == pytest.approx(8e-5, abs=1e-9)

    # 4. Nested per-observable convergence traces
    rcpt_nested = gate.verify_contract(
        contract,
        metrics={
            "convergence": {
                "f01_GHz": [0.4875, 0.48705, 0.48701],
                "f02_GHz": [2.1310, 2.13010, 2.13002],
            }
        },
    )
    assert rcpt_nested.passed is True
    conv_names = {r.name for r in rcpt_nested.results if r.name.startswith("convergence:")}
    assert conv_names == {"convergence:f01_GHz", "convergence:f02_GHz"}

    # 5. Single-point ladder and empty/jagged arrays fail closed without TypeError/ValueError
    assert gate.verify_contract(contract, metrics={"convergence": [(60, 0.4875)]}).passed is False
    assert check_convergence_ladder({60: [], 80: []}, tol=1e-3).passed is False
    assert check_convergence_ladder({60: [[1.0, 2.0], [3.0]], 80: [[1.0, 2.0], [3.0]]}, tol=1e-3).passed is False
