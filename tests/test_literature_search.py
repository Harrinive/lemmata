"""Behavioral tests for online arXiv/CrossRef search, multi-word Zotero search, and MCP ground_citation."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest
from lemmata_core import CitationRecord, LiteratureAdapter
from lemmata_verify import ZoteroArxivAdapter, deduplicate_citations


def _create_multi_paper_zotero_db(db_path: Path) -> None:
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

        INSERT INTO itemTypes VALUES (1, 'journalArticle'), (2, 'attachment'), (3, 'note');
        INSERT INTO fields VALUES
            (1, 'title'), (2, 'date'), (3, 'DOI'), (4, 'extra'), (5, 'abstractNote');

        -- Item 1: Shillito et al. 2022
        INSERT INTO items VALUES (10, 1, 'SHILL22Z');
        INSERT INTO itemDataValues VALUES
            (101, 'Dynamics of Transmon Ionization'),
            (102, '2022-03-21'),
            (103, '10.1103/PhysRevApplied.18.034031'),
            (104, 'arXiv:2203.11235'),
            (105, 'Numerical study of readout-induced state transitions in transmon qubits.');
        INSERT INTO itemData VALUES
            (10, 1, 101), (10, 2, 102), (10, 3, 103), (10, 4, 104), (10, 5, 105);
        INSERT INTO creators VALUES (1, 'Ross', 'Shillito'), (2, 'Alexandru', 'Petrescu');
        INSERT INTO itemCreators VALUES (10, 1, 0), (10, 2, 1);

        -- Item 2: Dumas et al. 2024
        INSERT INTO items VALUES (20, 1, 'DUMAS24Z');
        INSERT INTO itemDataValues VALUES
            (201, 'Measurement-Induced Transmon Ionization'),
            (202, '2024-02-09'),
            (203, '10.1103/PhysRevX.14.041023'),
            (204, 'arXiv:2402.06615'),
            (205, 'Floquet-Markov analysis of measurement-induced transmon ionization.');
        INSERT INTO itemData VALUES
            (20, 1, 201), (20, 2, 202), (20, 3, 203), (20, 4, 204), (20, 5, 205);
        INSERT INTO creators VALUES (3, 'Marie Frederique', 'Dumas');
        INSERT INTO itemCreators VALUES (20, 3, 0);

        -- Item 3: Koch et al. 2007 (includes literal 100% for LIKE wildcard escape testing)
        INSERT INTO items VALUES (30, 1, 'KOCH07Z');
        INSERT INTO itemDataValues VALUES
            (301, 'Charge-insensitive qubit design derived from the Cooper pair box'),
            (302, '2007-10-12'),
            (303, '10.1103/PhysRevA.76.042319'),
            (304, 'arXiv:cond-mat/0703002'),
            (305, 'Achieves nearly 100% suppression of charge dispersion at large EJ/EC.');
        INSERT INTO itemData VALUES
            (30, 1, 301), (30, 2, 302), (30, 3, 303), (30, 4, 304), (30, 5, 305);
        INSERT INTO creators VALUES (4, 'Jens', 'Koch');
        INSERT INTO itemCreators VALUES (30, 4, 0);

        -- Item 4: Deleted Shillito draft (must be excluded)
        INSERT INTO items VALUES (40, 1, 'DELSHILL');
        INSERT INTO deletedItems VALUES (40);
        INSERT INTO itemDataValues VALUES (401, 'Deleted Shillito 2022 Draft'), (402, '2022');
        INSERT INTO itemData VALUES (40, 1, 401), (40, 2, 402);

        -- Item 5: Attachment (must be excluded)
        INSERT INTO items VALUES (50, 2, 'ATTSHILL');
        INSERT INTO itemDataValues VALUES (501, 'Shillito 2022 PDF Attachment'), (502, '2022');
        INSERT INTO itemData VALUES (50, 1, 501), (50, 2, 502);

        -- Item 6: Title-less item (must not consume LIMIT slots)
        INSERT INTO items VALUES (60, 1, 'NOTITLEZ');
        INSERT INTO itemDataValues VALUES (601, 'Shillito 2022 untitled stub');
        INSERT INTO itemData VALUES (60, 4, 601);
        """
    )
    conn.commit()
    conn.close()


_SAMPLE_ARXIV_SEARCH_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2402.06615v2</id>
    <updated>2024-10-01T00:00:00Z</updated>
    <published>2024-02-09T18:00:00Z</published>
    <title>Measurement-Induced
      Transmon Ionization</title>
    <summary>  Floquet analysis of dispersive readout
      causing multi-photon ionization in transmons.  </summary>
    <author><name>Marie Frederique Dumas</name></author>
    <author><name>Benjamin Groleau-Pare</name></author>
    <arxiv:doi>10.1103/PhysRevX.14.041023</arxiv:doi>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/quant-ph/0703002v1</id>
    <published>2007-03-01T00:00:00Z</published>
    <title>Charge-insensitive qubit design derived from the Cooper pair box</title>
    <summary>Original transmon proposal.</summary>
    <author><name>Mathieu Féchant</name></author>
    <link title="doi" href="http://dx.doi.org/10.1103/PhysRevA.76.042319" rel="related"/>
  </entry>
  <entry>
    <id>http://arxiv.org/api/errors#incorrect_id_format</id>
    <title>Error</title>
    <summary>Should be skipped</summary>
  </entry>
</feed>
"""


_SAMPLE_CROSSREF_SEARCH_JSON: dict[str, Any] = {
    "status": "ok",
    "message": {
        "items": [
            {
                "DOI": "10.1103/physrevapplied.18.034031",
                "title": ["Dynamics of Transmon Ionization"],
                "author": [
                    {"given": "Ross", "family": "Shillito"},
                    {"given": "Alexandru", "family": "Petrescu"},
                ],
                "published-print": {"date-parts": [[2022, 9, 15]]},
                "abstract": "<jats:p>Numerical study of <jats:italic>transmon</jats:italic> ionization.</jats:p>",
            },
            {
                "DOI": "10.48550/arXiv.2402.06615",
                "title": ["Measurement-Induced Transmon Ionization"],
                "author": [{"name": "Sherbrooke Circuit QED Group"}],
                "published-online": {"date-parts": [[2024, 2, 9]]},
            },
            {
                "DOI": "10.1103/NoTitle.000",
                "title": [],
            },
        ]
    },
}


@pytest.mark.unit
def test_search_arxiv_parses_multiple_entries_and_encodes_query() -> None:
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.params.get("id_list") == "2402.06615":
            return httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML)
        return httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=0.0)
    assert isinstance(adapter, LiteratureAdapter)

    hits = adapter.search_arxiv("measurement-induced transmon ionization", limit=5)
    assert len(hits) == 2
    assert len(seen_requests) == 1
    assert seen_requests[0].url.host == "export.arxiv.org"
    assert seen_requests[0].url.path == "/api/query"
    assert (
        seen_requests[0].url.params["search_query"]
        == 'all:"measurement-induced" AND all:transmon AND all:ionization'
    )
    assert seen_requests[0].url.params["max_results"] == "5"
    assert seen_requests[0].url.params["start"] == "0"

    first, second = hits
    assert first.verified is True
    assert first.source == "arxiv"
    assert first.arxiv_id == "2402.06615v2"
    assert first.doi == "10.1103/PhysRevX.14.041023"
    assert first.title == "Measurement-Induced Transmon Ionization"
    assert first.authors == ["Marie Frederique Dumas", "Benjamin Groleau-Pare"]
    assert first.year == 2024
    assert first.key == "Dumas2024"
    assert first.excerpt == "Floquet analysis of dispersive readout causing multi-photon ionization in transmons."

    # Legacy pre-2007 ID + link-derived DOI + ASCII-folded accented surname key + error entry skipped
    assert second.arxiv_id == "quant-ph/0703002v1"
    assert second.doi == "10.1103/PhysRevA.76.042319"
    assert second.year == 2007
    assert second.key == "Fechant2007"

    # Explicit arXiv field syntax passes through verbatim
    adapter.search_arxiv("ti:transmon AND au:Dumas", limit=3)
    assert seen_requests[-1].url.params["search_query"] == "ti:transmon AND au:Dumas"

    # Exact arXiv ID resolves cleanly via id_list
    id_hits = adapter.search_arxiv("2402.06615", limit=3)
    assert len(id_hits) == 1
    assert seen_requests[-1].url.params["id_list"] == "2402.06615"

    # Empty, punctuation-only, or non-positive limit make zero HTTP calls
    before = len(seen_requests)
    assert adapter.search_arxiv("", limit=5) == []
    assert adapter.search_arxiv("   ", limit=5) == []
    assert adapter.search_arxiv("() [] :", limit=5) == []
    assert adapter.search_arxiv("transmon", limit=0) == []
    assert len(seen_requests) == before


@pytest.mark.unit
def test_search_arxiv_enforces_rate_limiter_across_instances(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import lemmata_verify.literature as lit_mod

    clock = [200.0]
    sleeps: list[float] = []

    def fake_mono() -> float:
        return clock[0]

    def fake_sleep(dt: float) -> None:
        sleeps.append(dt)
        clock[0] += dt

    monkeypatch.setattr(lit_mod.time, "monotonic", fake_mono)
    monkeypatch.setattr(lit_mod.time, "sleep", fake_sleep)
    monkeypatch.setattr(lit_mod, "_GLOBAL_LAST_ARXIV_REQUEST_AT", None)

    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML))
    with httpx.Client(transport=transport) as client:
        a1 = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=3.0)
        a2 = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=3.0)
        assert len(a1.search_arxiv("transmon ionization", limit=2)) == 2
        clock[0] += 0.75
        assert len(a2.search_arxiv("fluxonium readout", limit=2)) == 2
        clock[0] += 1.0
        assert a1.lookup_arxiv("2402.06615") is not None

    assert sleeps == [pytest.approx(2.25), pytest.approx(2.0)]


@pytest.mark.unit
def test_search_crossref_parses_works_and_handles_http_errors() -> None:
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path == "/works" and request.url.params.get("query") == "transmon ionization":
            return httpx.Response(200, json=_SAMPLE_CROSSREF_SEARCH_JSON)
        if request.url.path.startswith("/works/10.1103/"):
            return httpx.Response(
                200,
                json={"message": _SAMPLE_CROSSREF_SEARCH_JSON["message"]["items"][0]},
            )
        if request.url.params.get("query") == "http_500":
            return httpx.Response(500, text="internal server error")
        if request.url.params.get("query") == "bad_json":
            return httpx.Response(200, text="{not valid json")
        if request.url.params.get("query") == "network_down":
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json={"message": {"items": []}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=0.0)

    hits = adapter.search_crossref("transmon ionization", limit=4)
    assert len(hits) == 2
    assert seen_requests[0].url.host == "api.crossref.org"
    assert seen_requests[0].url.path == "/works"
    assert seen_requests[0].url.params["query"] == "transmon ionization"
    assert seen_requests[0].url.params["rows"] == "4"

    first, second = hits
    assert first.verified is True
    assert first.source == "crossref"
    assert first.doi == "10.1103/physrevapplied.18.034031"
    assert first.title == "Dynamics of Transmon Ionization"
    assert first.authors == ["Ross Shillito", "Alexandru Petrescu"]
    assert first.year == 2022
    assert first.key == "Shillito2022"
    assert first.excerpt == "Numerical study of transmon ionization."

    # Collaboration name + arXiv DataCite DOI extraction
    assert second.authors == ["Sherbrooke Circuit QED Group"]
    assert second.year == 2024
    assert second.arxiv_id == "2402.06615"

    # Exact DOI passed to search_crossref resolves directly
    doi_hits = adapter.search_crossref("10.1103/PhysRevApplied.18.034031")
    assert len(doi_hits) == 1
    assert doi_hits[0].title == "Dynamics of Transmon Ionization"

    # Graceful empty list on server errors, bad JSON, network failures, empty query
    assert adapter.search_crossref("http_500") == []
    assert adapter.search_crossref("bad_json") == []
    assert adapter.search_crossref("network_down") == []
    assert adapter.search_crossref("") == []
    assert adapter.search_crossref("transmon ionization", limit=0) == []


@pytest.mark.unit
def test_search_arxiv_handles_network_http_and_xml_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        q = request.url.params.get("search_query", "")
        if "timeout" in q:
            raise httpx.ReadTimeout("timed out", request=request)
        if "serverfail" in q:
            return httpx.Response(503, text="service unavailable")
        if "badxml" in q:
            return httpx.Response(200, text="<feed><entry><title>broken")
        return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"></feed>')

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=0.0)

    assert adapter.search_arxiv("timeout") == []
    assert adapter.search_arxiv("serverfail") == []
    assert adapter.search_arxiv("badxml") == []
    assert adapter.search_arxiv("emptyfeed") == []


@pytest.mark.unit
def test_search_zotero_multi_word_across_columns_and_like_escape(tmp_path: Path) -> None:
    db_path = tmp_path / "Zotero Dir" / "zotero.sqlite"
    _create_multi_paper_zotero_db(db_path)
    os.chmod(db_path, 0o444)

    try:
        adapter = ZoteroArxivAdapter(zotero_db_path=db_path)

        # Author lastName + year across separate columns
        shillito_hits = adapter.search_zotero("Shillito 2022")
        assert [r.zotero_key for r in shillito_hits] == ["SHILL22Z"]

        # All tokens must match the same item (wrong year must return 0)
        assert adapter.search_zotero("Shillito 2024") == []

        # First name + last name + title word
        assert [r.zotero_key for r in adapter.search_zotero("Ross Shillito ionization")] == ["SHILL22Z"]

        # Quoted full creator name + year
        assert [r.zotero_key for r in adapter.search_zotero('"Ross Shillito" 2022')] == ["SHILL22Z"]

        # Author + arXiv ID stored in extra column
        assert [r.zotero_key for r in adapter.search_zotero("Dumas 2402.06615")] == ["DUMAS24Z"]

        # Zotero key + title token
        assert [r.zotero_key for r in adapter.search_zotero("SHILL22Z transmon")] == ["SHILL22Z"]

        # Trailing punctuation stripped cleanly
        assert [r.zotero_key for r in adapter.search_zotero("Koch, 2007")] == ["KOCH07Z"]

        # SQL LIKE wildcard '%' must match literally, not every row
        assert [r.zotero_key for r in adapter.search_zotero("100%")] == ["KOCH07Z"]

        # Read-only immutable open never creates sidecar files
        assert not db_path.with_name("zotero.sqlite-wal").exists()
        assert not db_path.with_name("zotero.sqlite-shm").exists()
    finally:
        os.chmod(db_path, 0o644)


@pytest.mark.unit
def test_deduplicate_citations_arxiv_doi_title_and_transitive() -> None:
    zotero_rec = CitationRecord(
        key="Dumas2024",
        title="Measurement-Induced Transmon Ionization",
        authors=["Marie Frederique Dumas"],
        year=2024,
        arxiv_id="2402.06615",
        zotero_key="DUMAS24Z",
        source="zotero",
    )
    arxiv_dup_version = CitationRecord(
        key="Dumas2024",
        title="Measurement-Induced Transmon Ionization",
        authors=["Marie Frederique Dumas"],
        year=2024,
        arxiv_id="2402.06615v2",
        doi="10.1103/PhysRevX.14.041023",
        source="arxiv",
    )
    crossref_transitive_doi = CitationRecord(
        key="Dumas2024",
        title="Measurement-Induced Transmon Ionization (PRX Final)",
        authors=["Marie Frederique Dumas"],
        year=2024,
        doi="10.1103/physrevx.14.041023",
        source="crossref",
    )
    crossref_title_variant = CitationRecord(
        key="Dumas2024b",
        title="Measurement\u2013induced transmon ionization.",
        authors=["Marie Frederique Dumas"],
        year=2024,
        source="crossref",
    )
    distinct_rec = CitationRecord(
        key="Shillito2022",
        title="Dynamics of Transmon Ionization",
        authors=["Ross Shillito"],
        year=2022,
        doi="10.1103/PhysRevApplied.18.034031",
        source="arxiv",
    )

    deduped = deduplicate_citations(
        [
            zotero_rec,
            arxiv_dup_version,
            crossref_transitive_doi,
            crossref_title_variant,
            distinct_rec,
        ]
    )
    assert [r.key for r in deduped] == ["Dumas2024", "Shillito2022"]
    assert deduped[0].source == "zotero"


@pytest.mark.unit
def test_adapter_search_modes_auto_fallback_and_deduplication(tmp_path: Path) -> None:
    missing_db = tmp_path / "no_zotero.sqlite"
    zotero_db = tmp_path / "zotero.sqlite"
    _create_multi_paper_zotero_db(zotero_db)

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "export.arxiv.org":
            calls.append("arxiv")
            sq = request.url.params.get("search_query", "")
            if "onlycrossref" in sq or "arxivdown" in sq:
                if "arxivdown" in sq:
                    return httpx.Response(503, text="down")
                return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"></feed>')
            return httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML)
        if request.url.host == "api.crossref.org":
            calls.append("crossref")
            return httpx.Response(200, json=_SAMPLE_CROSSREF_SEARCH_JSON)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))

    # 1. Zotero absent: auto mode searches arXiv online without requiring Zotero
    no_zot_adapter = ZoteroArxivAdapter(
        zotero_db_path=missing_db, http_client=client, min_arxiv_interval=0.0
    )
    hits = no_zot_adapter.search("transmon ionization", source="auto", limit=8)
    assert [h.arxiv_id for h in hits] == ["2402.06615v2", "quant-ph/0703002v1"]
    assert calls == ["arxiv"]

    # 2. Zotero absent + arXiv empty -> falls back automatically to CrossRef
    calls.clear()
    cr_fallback = no_zot_adapter.search("onlycrossref", source="auto", limit=8)
    assert [h.source for h in cr_fallback] == ["crossref", "crossref"]
    assert calls == ["arxiv", "crossref"]

    # 3. Zotero absent + arXiv HTTP 503 -> falls back automatically to CrossRef
    calls.clear()
    cr_outage_fallback = no_zot_adapter.search("arxivdown", source="auto", limit=8)
    assert len(cr_outage_fallback) == 2
    assert calls == ["arxiv", "crossref"]

    # 4. Zotero has 1 matching paper (< limit=4) -> supplements with arXiv & deduplicates Dumas2024
    calls.clear()
    with_zot_adapter = ZoteroArxivAdapter(
        zotero_db_path=zotero_db, http_client=client, min_arxiv_interval=0.0
    )
    merged = with_zot_adapter.search("Dumas 2024", source="auto", limit=4)
    assert len(merged) == 2
    assert merged[0].source == "zotero"
    assert merged[0].zotero_key == "DUMAS24Z"
    assert merged[1].source == "arxiv"
    assert merged[1].arxiv_id == "quant-ph/0703002v1"
    assert calls == ["arxiv"]

    # 5. Zotero already satisfies limit=2 -> zero online calls
    calls.clear()
    local_full = with_zot_adapter.search("ionization", source="auto", limit=2)
    assert len(local_full) == 2
    assert all(r.source == "zotero" for r in local_full)
    assert calls == []

    # 6. source="all" merges Zotero + arXiv + CrossRef without starving CrossRef or inverting priority
    calls.clear()
    all_hits = no_zot_adapter.search("transmon ionization", source="all", limit=3)
    assert calls == ["arxiv", "crossref"]
    # Dumas 2024 appears in both arXiv and CrossRef -> arXiv wins; Shillito 2022 from CrossRef is included
    assert len(all_hits) == 3
    sources = {r.source for r in all_hits}
    assert sources == {"arxiv", "crossref"}
    dumas_hits = [r for r in all_hits if "Measurement-Induced Transmon Ionization" in r.title]
    assert len(dumas_hits) == 1
    assert dumas_hits[0].source == "arxiv"

    # 7. Explicit source filters & invalid source validation
    calls.clear()
    assert no_zot_adapter.search("transmon", source="zotero", limit=5) == []
    assert calls == []

    cr_only = no_zot_adapter.search("transmon ionization", source="crossref", limit=5)
    assert len(cr_only) == 2
    assert calls == ["crossref"]

    with pytest.raises(ValueError):
        no_zot_adapter.search("transmon", source="invalid")  # type: ignore[arg-type]


@pytest.mark.unit
def test_mcp_ground_citation_tool_online_fallback_schema_and_dedup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lemmata_cli.mcp_verify as mcp_verify_mod
    from lemmata_cli.workbench_mcp import build_workbench_mcp_server

    missing_db = tmp_path / "missing_zotero.sqlite"
    zotero_db = tmp_path / "local_zotero.sqlite"
    _create_multi_paper_zotero_db(zotero_db)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "export.arxiv.org":
            if request.url.params.get("id_list") == "2402.06615":
                return httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML)
            sq = request.url.params.get("search_query", "")
            if "crossrefonly" in sq:
                return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"></feed>')
            return httpx.Response(200, text=_SAMPLE_ARXIV_SEARCH_XML)
        if request.url.host == "api.crossref.org":
            if request.url.path.startswith("/works/10.1103/"):
                return httpx.Response(
                    200,
                    json={"message": _SAMPLE_CROSSREF_SEARCH_JSON["message"]["items"][0]},
                )
            return httpx.Response(200, json=_SAMPLE_CROSSREF_SEARCH_JSON)
        return httpx.Response(404)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))

    class _TestAdapter(ZoteroArxivAdapter):
        def __init__(self, *, zotero_db_path: Path | None = None, **kwargs: Any) -> None:
            super().__init__(
                zotero_db_path=zotero_db_path,
                http_client=mock_client,
                min_arxiv_interval=0.0,
                **kwargs,
            )

    monkeypatch.setattr(mcp_verify_mod, "ZoteroArxivAdapter", _TestAdapter)

    server = build_workbench_mcp_server(tmp_path)

    # 1. Inspect advertised MCP schema & description
    tools = asyncio.run(server.list_tools())
    ground_tool = next(t for t in tools if t.name == "ground_citation")
    assert ground_tool.description is not None
    assert "arXiv" in ground_tool.description
    assert "CrossRef" in ground_tool.description
    schema = getattr(ground_tool, "inputSchema", getattr(ground_tool, "input_schema", None))
    assert isinstance(schema, dict)
    props = schema["properties"]
    assert {"query", "arxiv_id", "doi", "zotero_db_path", "source", "limit"}.issubset(props.keys())

    def _call(args: dict[str, Any]) -> dict[str, Any]:
        result: Any = asyncio.run(server.call_tool("ground_citation", args))
        if hasattr(result, "structured_content") and isinstance(result.structured_content, dict):
            return dict(result.structured_content)
        if hasattr(result, "content"):
            if getattr(result, "is_error", False):
                raise ValueError(result.content[0].text)
            return json.loads(result.content[0].text)
        if isinstance(result, tuple):
            _, structured = result
            if isinstance(structured, dict):
                return structured
            result = result[0]
        if isinstance(result, list):
            return json.loads(result[0].text)
        raise AssertionError(f"Unexpected call_tool payload: {result!r}")

    try:
        # 2. Query without local Zotero searches online arXiv automatically
        res_online = _call(
            {
                "query": "measurement-induced transmon ionization",
                "zotero_db_path": str(missing_db),
            }
        )
        assert res_online["count"] == 2
        assert res_online["citations"][0]["source"] == "arxiv"
        assert res_online["citations"][0]["arxiv_id"] == "2402.06615v2"

        # 3. Query with arXiv empty falls back to CrossRef
        res_cr = _call(
            {
                "query": "crossrefonly",
                "zotero_db_path": str(missing_db),
            }
        )
        assert res_cr["count"] == 2
        assert all(c["source"] == "crossref" for c in res_cr["citations"])

        # 4. Multi-word Zotero-only search works offline
        res_zot = _call(
            {
                "query": "Shillito 2022",
                "zotero_db_path": str(zotero_db),
                "source": "zotero",
            }
        )
        assert res_zot["count"] == 1
        assert res_zot["citations"][0]["zotero_key"] == "SHILL22Z"

        # 5. Exact arxiv_id + overlapping query deduplicates cleanly
        res_combo = _call(
            {
                "arxiv_id": "2402.06615",
                "query": "transmon ionization",
                "zotero_db_path": str(missing_db),
                "limit": 5,
            }
        )
        assert res_combo["count"] == 2
        titles = [c["title"] for c in res_combo["citations"]]
        assert titles.count("Measurement-Induced Transmon Ionization") == 1

        # 6. Backwards-compatible exact DOI lookup and empty call
        res_doi = _call({"doi": "10.1103/PhysRevApplied.18.034031"})
        assert res_doi["count"] == 1
        assert res_doi["citations"][0]["source"] == "crossref"

        res_empty = _call({})
        assert res_empty == {"count": 0, "citations": []}

        # 7. source="all" through MCP merges Zotero + arXiv + CrossRef with deduplication
        res_all = _call(
            {
                "query": "transmon ionization",
                "zotero_db_path": str(zotero_db),
                "source": "all",
                "limit": 5,
            }
        )
        assert res_all["count"] == 3
        assert {c["source"] for c in res_all["citations"]} == {"zotero", "arxiv"}
        assert any(c["zotero_key"] == "DUMAS24Z" for c in res_all["citations"])
        assert any(c["zotero_key"] == "SHILL22Z" for c in res_all["citations"])
        assert any(c["arxiv_id"] == "quant-ph/0703002v1" for c in res_all["citations"])

        # 8. Invalid source or limit fails cleanly at the MCP boundary
        from mcp.server.mcpserver.exceptions import ToolError

        with pytest.raises(ToolError):
            _call({"query": "transmon", "source": "invalid_source"})
        with pytest.raises(ToolError):
            _call({"query": "transmon", "limit": 0})

        # Direct boundary invocation returns structured boundary error dicts
        captured: dict[str, Any] = {}

        class _CaptureMcp:
            def tool(self) -> Any:
                def _dec(fn: Any) -> Any:
                    captured[fn.__name__] = fn
                    return fn

                return _dec

        mcp_verify_mod.register_verify_tools(_CaptureMcp(), tmp_path)
        bad_source = captured["ground_citation"](query="transmon", source="invalid_source")
        assert bad_source["error_type"] == "ValueError"
        assert "hint" in bad_source
        bad_limit = captured["ground_citation"](query="transmon", limit=0)
        assert bad_limit["error_type"] == "ValueError"
    finally:
        mock_client.close()


@pytest.mark.unit
def test_pr13_crossref_and_arxiv_utf8_decoding_html_entities_and_mojibake_repair() -> None:
    from lemmata_verify.literature import _clean_bibliographic_text

    utf8_json = (
        b"\xef\xbb\xbf"
        + json.dumps(
            {
                "message": {
                    "DOI": "10.1234/example.1999",
                    "title": ["SchrÃ¶dingerâ€”Pauli &amp; oscillator bounds"],
                    "author": [
                        {"given": "LÃ¡szlÃ³", "family": "KovÃ¡cs"},
                        {"given": "Paul", "family": "ErdÅ‘s"},
                    ],
                    "published-print": {"date-parts": [[1999]]},
                    "abstract": (
                        "<jats:p>Force constant 1.2 eV/&Aring;&sup2; for 1/r&sup2; potentials "
                        "by LÃ¡szlÃ³ KovÃ¡cs.</jats:p>"
                    ),
                }
            },
            ensure_ascii=False,
        ).encode("utf-8")
    )
    arxiv_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        "<entry>"
        "<id>http://arxiv.org/abs/2401.12345v1</id>"
        "<title>Surface tension 1.2 eV/Å² and volume 15.4 Å³</title>"
        "<summary>Diameter Ø±0.1 mm, Weiß¹ and Gauß², SchrÃ¶dinger—Pauli.</summary>"
        "<author><name>Ã‰tienne MÃ¼ller</name></author>"
        "<published>2024-01-10T00:00:00Z</published>"
        "</entry>"
        "</feed>"
    ).encode()

    def handler(request: httpx.Request) -> httpx.Response:
        if "api.crossref.org" in str(request.url):
            return httpx.Response(
                200,
                content=utf8_json,
                headers={"content-type": "application/json"},
            )
        if "export.arxiv.org" in str(request.url):
            return httpx.Response(
                200,
                content=arxiv_xml,
                headers={"content-type": "application/atom+xml"},
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    try:
        adapter = ZoteroArxivAdapter(http_client=client, min_arxiv_interval=0.0)
        rec = adapter.lookup_doi("10.1234/example.1999")
        assert rec is not None
        assert rec.authors == ["László Kovács", "Paul Erdős"]
        assert rec.key == "Kovacs1999"
        assert rec.title == "Schrödinger—Pauli & oscillator bounds"
        assert rec.excerpt is not None
        assert "1.2 eV/Å²" in rec.excerpt
        assert "1/r²" in rec.excerpt
        assert "László Kovács" in rec.excerpt

        arxiv_rec = adapter.lookup_arxiv("2401.12345")
        assert arxiv_rec is not None
        assert arxiv_rec.title == "Surface tension 1.2 eV/Å² and volume 15.4 Å³"
        assert arxiv_rec.authors == ["Étienne Müller"]
        assert arxiv_rec.excerpt == "Diameter Ø±0.1 mm, Weiß¹ and Gauß², Schrödinger—Pauli."
    finally:
        client.close()

    assert _clean_bibliographic_text("3.5 Å±0.02 and 1.2 Å·K") == "3.5 Å±0.02 and 1.2 Å·K"
    assert _clean_bibliographic_text("Upstream B\ufffdlint") == "Upstream B\ufffdlint"
