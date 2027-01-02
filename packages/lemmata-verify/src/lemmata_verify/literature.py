"""Zero-hallucination literature grounding: read-only Zotero SQLite + arXiv + CrossRef."""

from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import httpx
from lemmata_core.models import CitationRecord
from lemmata_core.protocols import LiteratureSource
from pydantic import BaseModel, Field

_GLOBAL_ARXIV_LOCK = threading.Lock()
_GLOBAL_LAST_ARXIV_REQUEST_AT: float | None = None

_VALID_LITERATURE_SOURCES: frozenset[str] = frozenset(
    {"auto", "all", "zotero", "arxiv", "crossref"}
)

# Modern arXiv IDs: 2401.12345 or 2401.12345v2 (since April 2007)
_MODERN_ARXIV_RE = re.compile(r"^\d{4}\.\d{4,5}(?:v\d+)?$")
# Legacy pre-2007 physics/math arXiv IDs: quant-ph/0703002, cond-mat/0501234, cond-mat.mes-hall/0501234v1
_LEGACY_ARXIV_RE = re.compile(r"^[a-z-]+(?:\.[A-Za-z-]+)?/\d{7}(?:v\d+)?$")
_ARXIV_EXTRACT_RE = re.compile(
    r"(?:arXiv\s*:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Za-z-]+)?/\d{7}(?:v\d+)?)",
    re.IGNORECASE,
)
_ARXIV_VERSION_SUFFIX_RE = re.compile(r"v\d+$", re.IGNORECASE)
_ARXIV_EXPLICIT_FIELD_RE = re.compile(r"(?:^|[\s(])(?:ti|au|abs|co|jr|cat|rn|id|all):")
_ARXIV_DATACITE_DOI_RE = re.compile(r"^10\.48550/arxiv\.(.+)$", re.IGNORECASE)
_QUERY_TOKEN_RE = re.compile(r'"([^"]+)"|(\S+)')
_ARXIV_LUCENE_UNSAFE_RE = re.compile(r'[()[\]{}^~*?:\\"]')
_ARXIV_SAFE_BARE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_]+$")
_ARXIV_BOOLEAN_OPS = frozenset({"AND", "OR", "NOT", "ANDNOT"})
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_MOJIBAKE_3BYTE_LEADS = frozenset("âãï")
_MOJIBAKE_2BYTE_LEADS = frozenset("ÂÃÄÅÆÈÎÏÐÑ")
_ANGSTROM_UNIT_SUFFIXES = frozenset("°±²³µ·¹")
_MOJIBAKE_LEAD_RE = re.compile(r"[ÂÃÄÅÆÈÎÏÐÑâãï]")
_MAX_QUERY_TOKENS = 20


def _cp1252_or_latin1_byte(ch: str) -> int | None:
    try:
        raw = ch.encode("cp1252")
    except UnicodeEncodeError:
        code = ord(ch)
        return code if 0x80 <= code <= 0xFF else None
    return raw[0] if len(raw) == 1 else None


def _repair_utf8_latin1_mojibake(text: str) -> str:
    if not text or not _MOJIBAKE_LEAD_RE.search(text):
        return text
    out: list[str] = []
    idx = 0
    length = len(text)
    while idx < length:
        ch0 = text[idx]
        if ch0 in _MOJIBAKE_3BYTE_LEADS and idx + 2 < length:
            b0 = _cp1252_or_latin1_byte(ch0)
            b1 = _cp1252_or_latin1_byte(text[idx + 1])
            b2 = _cp1252_or_latin1_byte(text[idx + 2])
            if (
                b0 is not None
                and b1 is not None
                and b2 is not None
                and 0x80 <= b1 <= 0xBF
                and 0x80 <= b2 <= 0xBF
            ):
                try:
                    decoded = bytes((b0, b1, b2)).decode("utf-8")
                except UnicodeDecodeError:
                    decoded = ""
                if len(decoded) == 1 and decoded != "\ufffd" and unicodedata.category(decoded) != "Cc":
                    out.append(decoded)
                    idx += 3
                    continue
        if ch0 in _MOJIBAKE_2BYTE_LEADS and idx + 1 < length:
            ch1 = text[idx + 1]
            if not (ch0 in {"Å", "Ä"} and ch1 in _ANGSTROM_UNIT_SUFFIXES):
                b0 = _cp1252_or_latin1_byte(ch0)
                b1 = _cp1252_or_latin1_byte(ch1)
                if (
                    b0 is not None
                    and b1 is not None
                    and 0x80 <= b1 <= 0xBF
                    and not (ch0 == "Â" and b1 < 0xA0)
                ):
                    try:
                        decoded = bytes((b0, b1)).decode("utf-8")
                    except UnicodeDecodeError:
                        decoded = ""
                    if (
                        len(decoded) == 1
                        and decoded != "\ufffd"
                        and unicodedata.category(decoded) != "Cc"
                    ):
                        out.append(decoded)
                        idx += 2
                        continue
        out.append(ch0)
        idx += 1
    return "".join(out)


def _clean_bibliographic_text(text: str) -> str:
    if not text:
        return ""
    cleaned = _repair_utf8_latin1_mojibake(text)
    cleaned = html.unescape(cleaned)
    cleaned = _repair_utf8_latin1_mojibake(cleaned)
    cleaned = unicodedata.normalize("NFC", cleaned)
    return " ".join(cleaned.split())


def _decode_http_bytes(content: bytes, declared_encoding: str | None = None) -> str:
    if not content:
        return ""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    if declared_encoding:
        enc = declared_encoding.strip().lower()
        if enc and enc not in {"utf-8", "utf8", "utf-8-sig"}:
            try:
                return content.decode(enc)
            except (LookupError, UnicodeDecodeError):
                pass
    try:
        return content.decode("cp1252")
    except UnicodeDecodeError:
        return content.decode("utf-8-sig", errors="replace")


def _parse_json_response(resp: httpx.Response) -> Any:
    raw = getattr(resp, "content", None)
    if isinstance(raw, (bytes, bytearray)) and raw:
        text = _decode_http_bytes(bytes(raw), getattr(resp, "encoding", None))
        return json.loads(text)
    return resp.json()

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


def parse_literature_source(source: str) -> LiteratureSource:
    """Validate and normalize a literature search source selector at a system boundary."""
    if not isinstance(source, str):
        raise ValueError(
            f"Invalid source={source!r}. Valid options: auto, all, zotero, arxiv, crossref."
        )
    cleaned = source.strip().lower()
    if cleaned not in _VALID_LITERATURE_SOURCES:
        raise ValueError(
            f"Invalid source={source!r}. Valid options: auto, all, zotero, arxiv, crossref."
        )
    return cleaned  # type: ignore[return-value]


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


def _canonical_arxiv_dedup_key(arxiv_id: str | None) -> str | None:
    if not arxiv_id:
        return None
    normalized = normalize_arxiv_id(arxiv_id)
    if normalized is None:
        return None
    return _ARXIV_VERSION_SUFFIX_RE.sub("", normalized).lower()


def _canonical_doi_dedup_key(doi: str | None) -> str | None:
    if not doi:
        return None
    normalized = normalize_doi(doi)
    return normalized.lower() if normalized is not None else None


def _canonical_title_dedup_key(title: str | None) -> str | None:
    if not title:
        return None
    decomposed = unicodedata.normalize("NFKD", title)
    ascii_folded = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = _NON_ALNUM_RE.sub(" ", ascii_folded.casefold()).strip()
    return cleaned or None


def deduplicate_citations(
    records: Iterable[CitationRecord],
    *,
    limit: int | None = None,
) -> list[CitationRecord]:
    """Deduplicate citations by version-stripped arXiv ID, lowercase DOI, or normalized title."""
    if limit is not None and limit <= 0:
        return []

    kept: list[CitationRecord] = []
    seen_arxiv: set[str] = set()
    seen_dois: set[str] = set()
    seen_titles: set[str] = set()

    for rec in records:
        arxiv_key = _canonical_arxiv_dedup_key(rec.arxiv_id)
        doi_key = _canonical_doi_dedup_key(rec.doi)
        title_key = _canonical_title_dedup_key(rec.title)

        is_dup = (
            (arxiv_key is not None and arxiv_key in seen_arxiv)
            or (doi_key is not None and doi_key in seen_dois)
            or (title_key is not None and title_key in seen_titles)
        )
        if arxiv_key is not None:
            seen_arxiv.add(arxiv_key)
        if doi_key is not None:
            seen_dois.add(doi_key)
        if title_key is not None:
            seen_titles.add(title_key)

        if is_dup:
            continue

        kept.append(rec)
        if limit is not None and len(kept) >= limit:
            break

    return kept


def _extract_query_terms(query: str) -> list[tuple[str, bool]]:
    """Extract `(term, is_quoted)` pairs preserving quoted phrases."""
    terms: list[tuple[str, bool]] = []
    for match in _QUERY_TOKEN_RE.finditer(query.strip()):
        quoted, bare = match.groups()
        if quoted is not None:
            cleaned = " ".join(quoted.split())
            if cleaned:
                terms.append((cleaned, True))
        elif bare is not None:
            terms.append((bare, False))
    return terms


def _tokenize_zotero_query(query: str) -> list[str]:
    """Split a free-text query into deduplicated tokens for multi-column Zotero matching."""
    stripped = query.strip()
    if not stripped:
        return []

    tokens: list[str] = []
    seen: set[str] = set()
    for term, is_quoted in _extract_query_terms(stripped):
        cleaned = term if is_quoted else term.strip(",;()[]{}<>\"'")
        if not cleaned:
            continue
        folded = cleaned.casefold()
        if folded not in seen:
            seen.add(folded)
            tokens.append(cleaned)
            if len(tokens) >= _MAX_QUERY_TOKENS:
                break

    return tokens if tokens else [stripped]


def _escape_like_pattern(token: str) -> str:
    """Escape SQLite `LIKE` wildcards (`\\`, `%`, `_`) for use with `ESCAPE '\\'`."""
    return token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_arxiv_search_query(query: str) -> str:
    """Convert a free-text query into an arXiv API `search_query` string.

    Preserves explicit arXiv field expressions (`ti:`, `au:`, `cat:`, `all:`, etc.).
    """
    cleaned = query.strip()
    if not cleaned:
        return ""
    if _ARXIV_EXPLICIT_FIELD_RE.search(cleaned):
        return cleaned

    clauses: list[str] = []
    seen: set[str] = set()
    for term, is_quoted in _extract_query_terms(cleaned):
        sanitized = _ARXIV_LUCENE_UNSAFE_RE.sub("", term)
        sanitized = " ".join(sanitized.split()) if is_quoted else sanitized.strip(",;'")
        if not sanitized:
            continue
        if not is_quoted and sanitized in _ARXIV_BOOLEAN_OPS:
            continue
        folded = sanitized.casefold()
        if folded in seen:
            continue
        seen.add(folded)

        if is_quoted or not _ARXIV_SAFE_BARE_TOKEN_RE.match(sanitized):
            clauses.append(f'all:"{sanitized}"')
        else:
            clauses.append(f"all:{sanitized}")
        if len(clauses) >= _MAX_QUERY_TOKENS:
            break

    return " AND ".join(clauses)


def _extract_arxiv_id_from_entry(entry: ET.Element) -> str | None:
    id_el = entry.find("atom:id", _ATOM_NS)
    if id_el is not None and id_el.text:
        parsed = normalize_arxiv_id(id_el.text)
        if parsed is not None:
            return parsed

    for link_el in entry.findall("atom:link", _ATOM_NS):
        href = link_el.attrib.get("href", "")
        if "arxiv.org" in href.lower():
            parsed = normalize_arxiv_id(href)
            if parsed is not None:
                return parsed
    return None


def _parse_arxiv_entry(
    entry: ET.Element,
    *,
    fallback_arxiv_id: str | None = None,
) -> CitationRecord | None:
    """Parse one arXiv Atom `<entry>` into a verified `CitationRecord`, or `None` if invalid."""
    id_el = entry.find("atom:id", _ATOM_NS)
    raw_id = (id_el.text or "").strip() if id_el is not None else ""
    if "/api/errors" in raw_id.lower():
        return None

    title_el = entry.find("atom:title", _ATOM_NS)
    title = _clean_bibliographic_text(title_el.text or "") if title_el is not None else ""
    if not title or title.lower() == "error":
        return None

    parsed_id = _extract_arxiv_id_from_entry(entry)
    arxiv_id = fallback_arxiv_id or parsed_id

    authors: list[str] = []
    for author_el in entry.findall("atom:author", _ATOM_NS):
        name_el = author_el.find("atom:name", _ATOM_NS)
        if name_el is not None and name_el.text:
            name = _clean_bibliographic_text(name_el.text)
            if name:
                authors.append(name)

    year: int | None = None
    for date_tag in ("atom:published", "atom:updated"):
        date_el = entry.find(date_tag, _ATOM_NS)
        if date_el is not None and date_el.text:
            ym = _YEAR_RE.search(date_el.text)
            if ym:
                year = int(ym.group(1))
                break

    doi_el = entry.find("arxiv:doi", _ATOM_NS)
    doi = normalize_doi(doi_el.text) if doi_el is not None and doi_el.text else None
    if doi is None:
        for link_el in entry.findall("atom:link", _ATOM_NS):
            if link_el.attrib.get("title", "").lower() == "doi":
                href = link_el.attrib.get("href", "")
                doi = normalize_doi(href)
                if doi is not None:
                    break

    summary_el = entry.find("atom:summary", _ATOM_NS)
    excerpt = (
        _clean_bibliographic_text(summary_el.text)[:500] or None
        if summary_el is not None and summary_el.text
        else None
    )

    return CitationRecord(
        key=_make_citation_key(authors, year, arxiv_id or title),
        title=title,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        source="arxiv",
        verified=True,
        excerpt=excerpt,
    )


def _parse_arxiv_feed(
    xml_text: str,
    *,
    fallback_arxiv_id: str | None = None,
) -> list[CitationRecord]:
    """Parse an arXiv Atom XML response into verified `CitationRecord` entries."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    records: list[CitationRecord] = []
    for entry in root.findall("atom:entry", _ATOM_NS):
        rec = _parse_arxiv_entry(entry, fallback_arxiv_id=fallback_arxiv_id)
        if rec is not None:
            records.append(rec)
    return records


def _parse_crossref_work(
    message: dict[str, Any],
    *,
    fallback_doi: str | None = None,
) -> CitationRecord | None:
    """Parse one CrossRef work JSON object into a verified `CitationRecord`, or `None` if invalid."""
    titles = message.get("title")
    title = ""
    if isinstance(titles, list):
        for candidate in titles:
            if isinstance(candidate, str) and candidate.strip():
                title = _clean_bibliographic_text(candidate)
                break
    elif isinstance(titles, str):
        title = _clean_bibliographic_text(titles)
    if not title:
        return None

    raw_doi = message.get("DOI") or message.get("doi")
    parsed_doi = normalize_doi(str(raw_doi)) if isinstance(raw_doi, str) else None
    doi = fallback_doi or parsed_doi

    arxiv_id: str | None = None
    if doi is not None:
        am = _ARXIV_DATACITE_DOI_RE.match(doi)
        if am:
            arxiv_id = normalize_arxiv_id(am.group(1))

    authors: list[str] = []
    raw_authors = message.get("author") or []
    if isinstance(raw_authors, list):
        for entry in raw_authors:
            if not isinstance(entry, dict):
                continue
            given = _clean_bibliographic_text(str(entry.get("given", "")))
            family = _clean_bibliographic_text(str(entry.get("family", "")))
            full = f"{given} {family}".strip() if given else family
            if not full and entry.get("name"):
                full = _clean_bibliographic_text(str(entry["name"]))
            if full:
                authors.append(full)

    year: int | None = None
    for date_field in ("published-print", "published-online", "published", "issued", "created"):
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
        _clean_bibliographic_text(re.sub(r"<[^>]+>", " ", str(abstract)))[:500] or None
        if isinstance(abstract, str) and abstract.strip()
        else None
    )

    return CitationRecord(
        key=_make_citation_key(authors, year, doi or title),
        title=title,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        source="crossref",
        verified=True,
        excerpt=excerpt,
    )


def _parse_crossref_search(payload: Any) -> list[CitationRecord]:
    """Parse a CrossRef `/works?query=...` JSON response into verified `CitationRecord` entries."""
    if not isinstance(payload, dict):
        return []
    message = payload.get("message")
    if not isinstance(message, dict):
        return []
    items = message.get("items")
    if not isinstance(items, list):
        return []

    records: list[CitationRecord] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rec = _parse_crossref_work(item)
        if rec is not None:
            records.append(rec)
    return records


def _merge_all_sources(
    zotero_hits: list[CitationRecord],
    arxiv_hits: list[CitationRecord],
    crossref_hits: list[CitationRecord],
    *,
    limit: int,
) -> list[CitationRecord]:
    """Merge Zotero, arXiv, and CrossRef hits without starving CrossRef or inverting source priority."""
    zotero_unique = deduplicate_citations(zotero_hits)
    if len(zotero_unique) >= limit:
        return zotero_unique[:limit]

    zotero_plus_arxiv = deduplicate_citations([*zotero_unique, *arxiv_hits])
    arxiv_unique = zotero_plus_arxiv[len(zotero_unique) :]

    all_unique = deduplicate_citations([*zotero_plus_arxiv, *crossref_hits])
    crossref_unique = all_unique[len(zotero_plus_arxiv) :]

    merged: list[CitationRecord] = list(zotero_unique)
    idx = 0
    while len(merged) < limit and (idx < len(arxiv_unique) or idx < len(crossref_unique)):
        if idx < len(arxiv_unique):
            merged.append(arxiv_unique[idx])
            if len(merged) >= limit:
                break
        if idx < len(crossref_unique):
            merged.append(crossref_unique[idx])
        idx += 1

    return merged[:limit]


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
    folded = "".join(
        ch for ch in unicodedata.normalize("NFKD", surname) if not unicodedata.combining(ch)
    )
    surname_clean = re.sub(r"[^A-Za-z0-9]", "", folded)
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
        user_agent: str = "lemmata/0.9.0 (+https://github.com/Harrinive/lemmata)",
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

        raw_xml = getattr(resp, "content", None)
        xml_text = (
            _decode_http_bytes(bytes(raw_xml), getattr(resp, "encoding", None))
            if isinstance(raw_xml, (bytes, bytearray)) and raw_xml
            else resp.text
        )
        records = _parse_arxiv_feed(xml_text, fallback_arxiv_id=canonical)
        return records[0] if records else None

    def search_arxiv(self, query: str, limit: int = 8) -> list[CitationRecord]:
        """Search arXiv online via `https://export.arxiv.org/api/query` with 3s rate limiting."""
        if not query or not query.strip() or limit <= 0:
            return []

        if normalize_arxiv_id(query) is not None:
            rec = self.lookup_arxiv(query)
            return [rec] if rec is not None else []

        search_query = _build_arxiv_search_query(query)
        if not search_query:
            return []

        cap = int(limit)
        self._wait_for_arxiv_slot()
        resp = self._http_get(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": search_query,
                "start": "0",
                "max_results": str(cap),
            },
        )
        if resp is None or resp.status_code != 200:
            return []

        raw_xml = getattr(resp, "content", None)
        xml_text = (
            _decode_http_bytes(bytes(raw_xml), getattr(resp, "encoding", None))
            if isinstance(raw_xml, (bytes, bytearray)) and raw_xml
            else resp.text
        )
        return _parse_arxiv_feed(xml_text)[:cap]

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
            payload: dict[str, Any] = _parse_json_response(resp)
        except ValueError:
            return None

        message = payload.get("message")
        if not isinstance(message, dict):
            return None

        return _parse_crossref_work(message, fallback_doi=canonical)

    def search_crossref(self, query: str, limit: int = 8) -> list[CitationRecord]:
        """Search CrossRef online via `https://api.crossref.org/works`, returning `[]` on errors."""
        if not query or not query.strip() or limit <= 0:
            return []

        if normalize_doi(query) is not None:
            rec = self.lookup_doi(query)
            return [rec] if rec is not None else []

        cap = int(limit)
        resp = self._http_get(
            "https://api.crossref.org/works",
            params={"query": query.strip(), "rows": str(cap)},
            headers={"Accept": "application/json"},
        )
        if resp is None or resp.status_code != 200:
            return []

        try:
            payload: Any = _parse_json_response(resp)
        except ValueError:
            return []

        return _parse_crossref_search(payload)[:cap]

    def search(
        self,
        query: str,
        *,
        source: LiteratureSource = "auto",
        limit: int = 8,
    ) -> list[CitationRecord]:
        """Search literature across optional local Zotero and online arXiv/CrossRef with deduplication."""
        normalized_source = parse_literature_source(source)
        if not query or not query.strip() or limit <= 0:
            return []

        cap = int(limit)
        if normalized_source == "zotero":
            return deduplicate_citations(self.search_zotero(query, limit=cap), limit=cap)
        if normalized_source == "arxiv":
            return deduplicate_citations(self.search_arxiv(query, limit=cap), limit=cap)
        if normalized_source == "crossref":
            return deduplicate_citations(self.search_crossref(query, limit=cap), limit=cap)
        if normalized_source == "all":
            return _merge_all_sources(
                self.search_zotero(query, limit=cap),
                self.search_arxiv(query, limit=cap),
                self.search_crossref(query, limit=cap),
                limit=cap,
            )

        results = deduplicate_citations(self.search_zotero(query, limit=cap), limit=cap)
        if len(results) < cap:
            arxiv_hits = self.search_arxiv(query, limit=cap)
            results = deduplicate_citations([*results, *arxiv_hits], limit=cap)
        if not results:
            crossref_hits = self.search_crossref(query, limit=cap)
            results = deduplicate_citations(crossref_hits, limit=cap)
        return results

    @staticmethod
    def _build_readonly_uri(db_path: Path) -> str:
        """Build an immutable read-only SQLite URI safe for live Zotero databases."""
        resolved = db_path.resolve()
        quoted = urllib.parse.quote(resolved.as_posix(), safe="/:")
        return f"file:{quoted}?mode=ro&immutable=1"

    def search_zotero(self, query: str, limit: int = 10) -> list[CitationRecord]:
        """Search a local Zotero SQLite library strictly read-only (`mode=ro&immutable=1`).

        Multi-word queries are split into tokens and every token must match across item key,
        metadata fields (title, date, DOI, extra, abstract, etc.), or creators.
        """
        tokens = _tokenize_zotero_query(query)
        if not tokens or limit <= 0:
            return []
        if not self.zotero_db_path.is_file():
            return []

        uri = self._build_readonly_uri(self.zotero_db_path)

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

            token_clauses: list[str] = []
            params: list[Any] = []
            for token in tokens:
                like_pat = f"%{_escape_like_pattern(token)}%"
                if has_creators:
                    token_clauses.append(
                        """(
                            i.key LIKE ? ESCAPE '\\' COLLATE NOCASE
                            OR EXISTS (
                                SELECT 1
                                FROM itemData id
                                JOIN itemDataValues idv ON idv.valueID = id.valueID
                                WHERE id.itemID = i.itemID
                                  AND idv.value LIKE ? ESCAPE '\\' COLLATE NOCASE
                            )
                            OR EXISTS (
                                SELECT 1
                                FROM itemCreators ic
                                JOIN creators c ON c.creatorID = ic.creatorID
                                WHERE ic.itemID = i.itemID
                                  AND (
                                      c.lastName LIKE ? ESCAPE '\\' COLLATE NOCASE
                                      OR c.firstName LIKE ? ESCAPE '\\' COLLATE NOCASE
                                      OR (COALESCE(c.firstName, '') || ' ' || COALESCE(c.lastName, ''))
                                          LIKE ? ESCAPE '\\' COLLATE NOCASE
                                  )
                            )
                        )"""
                    )
                    params.extend([like_pat, like_pat, like_pat, like_pat, like_pat])
                else:
                    token_clauses.append(
                        """(
                            i.key LIKE ? ESCAPE '\\' COLLATE NOCASE
                            OR EXISTS (
                                SELECT 1
                                FROM itemData id
                                JOIN itemDataValues idv ON idv.valueID = id.valueID
                                WHERE id.itemID = i.itemID
                                  AND idv.value LIKE ? ESCAPE '\\' COLLATE NOCASE
                            )
                        )"""
                    )
                    params.extend([like_pat, like_pat])

            sql = f"""
                SELECT i.itemID, i.key
                FROM items i
                {type_join}
                WHERE {' AND '.join(token_clauses)}
                  AND EXISTS (
                      SELECT 1
                      FROM itemData idt
                      JOIN fields ft ON ft.fieldID = idt.fieldID
                      JOIN itemDataValues idvt ON idvt.valueID = idt.valueID
                      WHERE idt.itemID = i.itemID
                        AND ft.fieldName = 'title'
                        AND TRIM(idvt.value) != ''
                  )
                {deleted_clause}
                {type_clause}
                ORDER BY i.itemID DESC
                LIMIT ?
            """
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
