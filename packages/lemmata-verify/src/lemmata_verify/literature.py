"""Zero-hallucination literature grounding: read-only Zotero SQLite + arXiv + CrossRef."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import httpx
from lemmata_core.models import CitationRecord
from pydantic import BaseModel, Field

_GLOBAL_ARXIV_LOCK = threading.Lock()
_GLOBAL_LAST_ARXIV_REQUEST_AT: float | None = None

# Modern arXiv IDs: 2401.12345 or 2401.12345v2 (since April 2007)
_MODERN_ARXIV_RE = re.compile(r"^\d{4}\.\d{4,5}(?:v\d+)?$")
# Legacy pre-2007 physics/math arXiv IDs: quant-ph/0703002, cond-mat/0501234, cond-mat.mes-hall/0501234v1
_LEGACY_ARXIV_RE = re.compile(r"^[a-z-]+(?:\.[A-Za-z-]+)?/\d{7}(?:v\d+)?$")
_ARXIV_EXTRACT_RE = re.compile(
    r"(?:arXiv\s*:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Za-z-]+)?/\d{7}(?:v\d+)?)",
    re.IGNORECASE,
)
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")

_ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}

_LATEX_CITE_RE = re.compile(
    r"\\(?:no)?(?:foot|auto|paren|text|full|super|smart)?cite[a-zA-Z*]*"
    r"(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}"
)
_PANDOC_CITE_GROUP_RE = re.compile(r"\[([^\[\]]*@[A-Za-z0-9_.:+-]+[^\[\]]*)\]")
_PANDOC_CITE_KEY_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_][A-Za-z0-9_.:+-]*)")


class CitationAuditReport(BaseModel):
    """Result of auditing LaTeX/Markdown citation keys against known verified bibliography keys."""

    cited_keys: list[str] = Field(default_factory=list)
    verified_keys: list[str] = Field(default_factory=list)
    ungrounded_keys: list[str] = Field(default_factory=list)
    passed: bool = True


def normalize_arxiv_id(raw_id: str) -> str | None:
    """Normalize modern (`2401.12345`) and pre-2007 (`quant-ph/0703002`) arXiv IDs.

    Returns `None` if `raw_id` is not a valid arXiv identifier.
    """
    s = raw_id.strip()
    s = re.sub(r"^https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\.pdf$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^arXiv\s*:\s*", "", s, flags=re.IGNORECASE)
    s = s.strip()

    if _MODERN_ARXIV_RE.match(s):
        return s
    if _LEGACY_ARXIV_RE.match(s):
        return s
    return None


def normalize_doi(raw_doi: str) -> str | None:
    """Normalize a DOI string and verify basic `10.xxxx/...` structure."""
    s = raw_doi.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi\s*:\s*", "", s, flags=re.IGNORECASE)
    s = s.strip()
    if _DOI_RE.match(s):
        return s
    return None


def _make_citation_key(authors: list[str], year: int | None, fallback: str) -> str:
    """Build a readable BibTeX-style citation key from first author last name + year."""
    surname = ""
    if authors:
        first = authors[0].strip()
        if "," in first:
            surname = first.split(",", 1)[0].strip()
        else:
            parts = first.split()
            surname = parts[-1] if parts else ""
    surname_clean = re.sub(r"[^A-Za-z0-9]", "", surname)
    if surname_clean and year:
        return f"{surname_clean}{year}"
    if surname_clean:
        return surname_clean
    return re.sub(r"[^A-Za-z0-9_.:-]", "_", fallback)


def audit_citations_in_text(
    text: str,
    known_keys: Iterable[str],
) -> CitationAuditReport:
    """Extract LaTeX (`\\cite{...}`) and Pandoc (`[@key]`) citations and flag ungrounded keys."""
    known = {k.strip() for k in known_keys if k and k.strip()}
    seen: list[str] = []
    seen_set: set[str] = set()

    # Strip unescaped LaTeX `%` comments line-by-line before extracting citations.
    uncommented_lines: list[str] = []
    for line in text.splitlines():
        cut = len(line)
        for i, ch in enumerate(line):
            if ch == "%" and (i == 0 or line[i - 1] != "\\"):
                cut = i
                break
        uncommented_lines.append(line[:cut])
    clean_text = "\n".join(uncommented_lines)

    for match in _LATEX_CITE_RE.finditer(clean_text):
        for raw_key in match.group(1).split(","):
            key = raw_key.strip()
            if key and key not in seen_set:
                seen.append(key)
                seen_set.add(key)

    for grp in _PANDOC_CITE_GROUP_RE.finditer(clean_text):
        for km in _PANDOC_CITE_KEY_RE.finditer(grp.group(1)):
            key = km.group(1).strip()
            if key and key not in seen_set:
                seen.append(key)
                seen_set.add(key)

    verified = [k for k in seen if k in known]
    ungrounded = [k for k in seen if k not in known]
    return CitationAuditReport(
        cited_keys=seen,
        verified_keys=verified,
        ungrounded_keys=ungrounded,
        passed=len(ungrounded) == 0,
    )


class ZoteroArxivAdapter:
    """Zero-hallucination literature adapter implementing `LiteratureAdapter`.

    - Reads local Zotero SQLite strictly with `mode=ro&immutable=1` (never locks or corrupts).
    - Enforces >= 3.0s minimum spacing between arXiv API requests per arXiv policy.
    - Supports both modern (`2401.12345`) and pre-2007 (`quant-ph/0703002`, `cond-mat/0501234`) IDs.
    - Returns `None` on HTTP 404/error rather than hallucinating metadata.
    """

    adapter_id: str = "zotero-arxiv"

    def __init__(
        self,
        *,
        zotero_db_path: Path | None = None,
        http_client: httpx.Client | None = None,
        min_arxiv_interval: float = 3.0,
        time_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        user_agent: str = "lemmata/0.4.0 (+https://github.com/Harrinive/lemmata)",
        timeout: float = 15.0,
    ) -> None:
        env_zot = os.environ.get("LEMMATA_ZOTERO_DB")
        self.zotero_db_path = (
            zotero_db_path.expanduser()
            if zotero_db_path is not None
            else Path(env_zot or "~/Zotero/zotero.sqlite").expanduser()
        )
        self._external_client = http_client
        self._min_arxiv_interval = max(0.0, float(min_arxiv_interval))
        self._custom_clock = time_fn is not None or sleep_fn is not None
        self._time_fn = time_fn or time.monotonic
        self._sleep_fn = sleep_fn or time.sleep
        self._user_agent = user_agent
        self._timeout = timeout
        self._rate_lock = threading.Lock()
        self._last_arxiv_request_at: float | None = None

    def _wait_for_arxiv_slot(self) -> None:
        """Enforce arXiv's 3-second minimum spacing between consecutive API requests."""
        global _GLOBAL_LAST_ARXIV_REQUEST_AT
        if self._custom_clock:
            with self._rate_lock:
                now = self._time_fn()
                if self._last_arxiv_request_at is not None and self._min_arxiv_interval > 0:
                    elapsed = now - self._last_arxiv_request_at
                    remaining = self._min_arxiv_interval - elapsed
                    if remaining > 0:
                        self._sleep_fn(remaining)
                        now = self._time_fn()
                self._last_arxiv_request_at = now
            return

        with _GLOBAL_ARXIV_LOCK:
            now = self._time_fn()
            if _GLOBAL_LAST_ARXIV_REQUEST_AT is not None and self._min_arxiv_interval > 0:
                elapsed = now - _GLOBAL_LAST_ARXIV_REQUEST_AT
                remaining = self._min_arxiv_interval - elapsed
                if remaining > 0:
                    self._sleep_fn(remaining)
                    now = self._time_fn()
            _GLOBAL_LAST_ARXIV_REQUEST_AT = now
            self._last_arxiv_request_at = now

    def _http_get(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response | None:
        req_headers = {"User-Agent": self._user_agent}
        if headers:
            req_headers.update(headers)
        try:
            if self._external_client is not None:
                return self._external_client.get(url, params=params, headers=req_headers)
            with httpx.Client(timeout=self._timeout, follow_redirects=True) as client:
                return client.get(url, params=params, headers=req_headers)
        except httpx.HTTPError:
            return None

    def lookup_arxiv(self, arxiv_id: str) -> CitationRecord | None:
        """Look up a modern or pre-2007 arXiv paper via the arXiv Atom API."""
        canonical = normalize_arxiv_id(arxiv_id)
        if canonical is None:
            return None

        self._wait_for_arxiv_slot()
        resp = self._http_get(
            "https://export.arxiv.org/api/query",
            params={"id_list": canonical},
        )
        if resp is None or resp.status_code != 200:
            return None

        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError:
            return None

        entry = root.find("atom:entry", _ATOM_NS)
        if entry is None:
            return None

        title_el = entry.find("atom:title", _ATOM_NS)
        title = " ".join((title_el.text or "").split()) if title_el is not None else ""
        if not title or title.lower() == "error":
            return None

        authors: list[str] = []
        for author_el in entry.findall("atom:author", _ATOM_NS):
            name_el = author_el.find("atom:name", _ATOM_NS)
            if name_el is not None and name_el.text:
                name = " ".join(name_el.text.split())
                if name:
                    authors.append(name)

        published_el = entry.find("atom:published", _ATOM_NS)
        year: int | None = None
        if published_el is not None and published_el.text:
            ym = _YEAR_RE.search(published_el.text)
            if ym:
                year = int(ym.group(1))

        doi_el = entry.find("arxiv:doi", _ATOM_NS)
        doi = normalize_doi(doi_el.text) if doi_el is not None and doi_el.text else None

        summary_el = entry.find("atom:summary", _ATOM_NS)
        excerpt = (
            " ".join((summary_el.text or "").split())[:500]
            if summary_el is not None and summary_el.text
            else None
        )

        return CitationRecord(
            key=_make_citation_key(authors, year, canonical),
            title=title,
            authors=authors,
            year=year,
            doi=doi,
            arxiv_id=canonical,
            source="arxiv",
            verified=True,
            excerpt=excerpt,
        )

    def lookup_doi(self, doi: str) -> CitationRecord | None:
        """Resolve a DOI via CrossRef, returning `None` on 404 or error (never hallucinates)."""
        canonical = normalize_doi(doi)
        if canonical is None:
            return None

        encoded_doi = urllib.parse.quote(canonical, safe="")
        resp = self._http_get(
            f"https://api.crossref.org/works/{encoded_doi}",
            headers={"Accept": "application/json"},
        )
        if resp is None or resp.status_code != 200:
            return None

        try:
            payload: dict[str, Any] = resp.json()
        except ValueError:
            return None

        message = payload.get("message")
        if not isinstance(message, dict):
            return None

        titles = message.get("title")
        if isinstance(titles, list) and titles:
            title = " ".join(str(titles[0]).split())
        elif isinstance(titles, str):
            title = " ".join(titles.split())
        else:
            return None
        if not title:
            return None

        authors: list[str] = []
        raw_authors = message.get("author") or []
        if isinstance(raw_authors, list):
            for entry in raw_authors:
                if not isinstance(entry, dict):
                    continue
                given = str(entry.get("given", "")).strip()
                family = str(entry.get("family", "")).strip()
                full = f"{given} {family}".strip() if given else family
                if not full and entry.get("name"):
                    full = str(entry["name"]).strip()
                if full:
                    authors.append(full)

        year: int | None = None
        for date_field in ("published-print", "published-online", "issued", "created"):
            block = message.get(date_field)
            if isinstance(block, dict):
                parts = block.get("date-parts")
                if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                    try:
                        year = int(parts[0][0])
                        break
                    except (TypeError, ValueError):
                        pass

        abstract = message.get("abstract")
        excerpt = (
            re.sub(r"<[^>]+>", " ", str(abstract)).strip()[:500]
            if isinstance(abstract, str) and abstract.strip()
            else None
        )

        return CitationRecord(
            key=_make_citation_key(authors, year, canonical),
            title=title,
            authors=authors,
            year=year,
            doi=canonical,
            source="crossref",
            verified=True,
            excerpt=excerpt,
        )

    @staticmethod
    def _build_readonly_uri(db_path: Path) -> str:
        """Build an immutable read-only SQLite URI safe for live Zotero databases."""
        resolved = db_path.resolve()
        quoted = urllib.parse.quote(resolved.as_posix(), safe="/:")
        return f"file:{quoted}?mode=ro&immutable=1"

    def search_zotero(self, query: str, limit: int = 10) -> list[CitationRecord]:
        """Search a local Zotero SQLite library strictly read-only (`mode=ro&immutable=1`)."""
        if not query or not query.strip() or limit <= 0:
            return []
        if not self.zotero_db_path.is_file():
            return []

        uri = self._build_readonly_uri(self.zotero_db_path)
        like_pat = f"%{query.strip()}%"

        try:
            conn = sqlite3.connect(uri, uri=True)
        except sqlite3.Error:
            return []

        try:
            conn.row_factory = sqlite3.Row
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            required_tables = {"items", "itemData", "itemDataValues", "fields"}
            if not required_tables.issubset(tables):
                return []

            has_deleted = "deletedItems" in tables
            has_types = "itemTypes" in tables
            has_creators = {"itemCreators", "creators"}.issubset(tables)

            deleted_clause = (
                "AND i.itemID NOT IN (SELECT itemID FROM deletedItems)" if has_deleted else ""
            )
            type_join = (
                "LEFT JOIN itemTypes it ON it.itemTypeID = i.itemTypeID" if has_types else ""
            )
            type_clause = (
                "AND (it.typeName IS NULL OR it.typeName NOT IN ('attachment', 'note', 'annotation'))"
                if has_types
                else ""
            )
            creator_match_clause = (
                """
                OR EXISTS (
                    SELECT 1
                    FROM itemCreators ic
                    JOIN creators c ON c.creatorID = ic.creatorID
                    WHERE ic.itemID = i.itemID
                      AND (c.lastName LIKE ? COLLATE NOCASE
                           OR c.firstName LIKE ? COLLATE NOCASE)
                )
                """
                if has_creators
                else ""
            )

            sql = f"""
                SELECT DISTINCT i.itemID, i.key
                FROM items i
                {type_join}
                LEFT JOIN itemData id ON id.itemID = i.itemID
                LEFT JOIN itemDataValues idv ON idv.valueID = id.valueID
                WHERE (
                    i.key LIKE ? COLLATE NOCASE
                    OR idv.value LIKE ? COLLATE NOCASE
                    {creator_match_clause}
                )
                {deleted_clause}
                {type_clause}
                ORDER BY i.itemID DESC
                LIMIT ?
            """
            params: list[Any] = [like_pat, like_pat]
            if has_creators:
                params.extend([like_pat, like_pat])
            params.append(int(limit))

            item_rows = conn.execute(sql, params).fetchall()
            if not item_rows:
                return []

            records: list[CitationRecord] = []
            for row in item_rows:
                item_id = row["itemID"]
                z_key = str(row["key"])
                field_rows = conn.execute(
                    """
                    SELECT f.fieldName, idv.value
                    FROM itemData id
                    JOIN fields f ON f.fieldID = id.fieldID
                    JOIN itemDataValues idv ON idv.valueID = id.valueID
                    WHERE id.itemID = ?
                    """,
                    (item_id,),
                ).fetchall()
                fields_map = {str(r["fieldName"]): str(r["value"]) for r in field_rows}

                title = fields_map.get("title", "").strip()
                if not title:
                    continue

                authors: list[str] = []
                if has_creators:
                    c_rows = conn.execute(
                        """
                        SELECT c.firstName, c.lastName
                        FROM itemCreators ic
                        JOIN creators c ON c.creatorID = ic.creatorID
                        WHERE ic.itemID = ?
                        ORDER BY ic.orderIndex ASC
                        """,
                        (item_id,),
                    ).fetchall()
                    for c_row in c_rows:
                        first = str(c_row["firstName"] or "").strip()
                        last = str(c_row["lastName"] or "").strip()
                        full = f"{first} {last}".strip() if first else last
                        if full:
                            authors.append(full)

                year: int | None = None
                date_str = fields_map.get("date", "")
                ym = _YEAR_RE.search(date_str)
                if ym:
                    year = int(ym.group(1))

                doi = normalize_doi(fields_map.get("DOI", ""))

                arxiv_id: str | None = None
                for field_name in ("extra", "archiveLocation", "url"):
                    raw_val = fields_map.get(field_name, "")
                    if "arxiv" in raw_val.lower():
                        am = _ARXIV_EXTRACT_RE.search(raw_val)
                        if am:
                            arxiv_id = normalize_arxiv_id(am.group(1))
                            if arxiv_id:
                                break

                excerpt = fields_map.get("abstractNote", "").strip()[:500] or None

                records.append(
                    CitationRecord(
                        key=_make_citation_key(authors, year, z_key),
                        title=title,
                        authors=authors,
                        year=year,
                        doi=doi,
                        arxiv_id=arxiv_id,
                        zotero_key=z_key,
                        source="zotero",
                        verified=True,
                        excerpt=excerpt,
                    )
                )
            return records
        except sqlite3.Error:
            return []
        finally:
            conn.close()
