"""Year-wide DOI-deduplicated OA metadata indexing for AUORR.

Fetches all records the configured Scopus and Web of Science APIs make
available for the selected publication year, then stores only records with
a positive Unpaywall OA location. No PDF body is fetched or stored.
"""
from datetime import datetime, timezone
import re
import time
from email.utils import parsedate_to_datetime
import requests

from database import get_connection
from services.api_clients import _secret, _response_summary

SCOPUS_PAGE_SIZE = 200
WOS_PAGE_SIZE = 50
UNPAYWALL_URL = "https://api.unpaywall.org/v2/"


def _api_get(url, *, headers, params, provider, timeout=60, max_retries=5):
    """GET an API page with bounded handling for throttling and transient errors."""
    for attempt in range(max_retries + 1):
        response = requests.get(url, headers=headers, params=params, timeout=timeout)
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            reset_at = response.headers.get("X-RateLimit-Reset")
            delay = None
            if retry_after:
                try:
                    delay = max(1, int(float(retry_after)))
                except ValueError:
                    try:
                        delay = max(1, int((parsedate_to_datetime(retry_after) -
                                           datetime.now(timezone.utc)).total_seconds()))
                    except Exception:
                        delay = None
            if delay is None and reset_at:
                try:
                    delay = max(1, int(float(reset_at) - time.time()))
                except ValueError:
                    delay = None
            if delay is None:
                delay = min(120, 5 * (2 ** attempt))
            if attempt >= max_retries or delay > 300:
                reset_note = f" API quota reset in approximately {delay} seconds." if delay > 300 else ""
                raise RuntimeError(
                    f"{provider}: HTTP 429 rate/quota limit. Paused after {attempt + 1} attempts."
                    f"{reset_note} Wait until the provider quota reset window before retrying."
                )
            time.sleep(delay)
            continue
        if response.status_code in (500, 502, 503, 504) and attempt < max_retries:
            time.sleep(min(60, 2 ** attempt))
            continue
        response.raise_for_status()
        return response
    raise RuntimeError(f"{provider}: request retry limit reached.")


def _clean_doi(value):
    if not value:
        return None
    value = str(value).strip()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value, flags=re.I)
    return value.strip().rstrip(" .")


def _scopus_records(year, limit=None):
    """Fetch Scopus OA records; use subject partitions if cursor access is denied."""
    key = _secret("SCOPUS_API_KEY")
    if not key:
        raise RuntimeError("SCOPUS_API_KEY is missing.")
    base_url = "https://api.elsevier.com/content/search/scopus"
    headers = {"X-ELS-APIKey": key, "Accept": "application/json"}
    base_query = f"PUBYEAR = {int(year)} AND OPENACCESS(1)"
    records, seen_dois, warnings = [], set(), []
    total_reported = None

    def add_entries(entries):
        for item in entries:
            doi = _clean_doi(item.get("prism:doi"))
            title = item.get("dc:title")
            if not doi or not title or doi.lower() in seen_dois:
                continue
            seen_dois.add(doi.lower())
            cover = item.get("prism:coverDate") or ""
            year_value = int(cover[:4]) if cover[:4].isdigit() else int(year)
            records.append({
                "doi": doi, "title": str(title).strip(), "year": year_value,
                "document_type": item.get("subtypeDescription") or item.get("subtype"),
                "journal": item.get("prism:publicationName"),
                "publisher": item.get("dc:publisher"),
                "authors": [item.get("dc:creator")] if item.get("dc:creator") else [],
                "source": "Scopus",
                "source_id": item.get("eid") or item.get("dc:identifier"),
                "landing": item.get("link", [{}])[0].get("@href")
                    if isinstance(item.get("link"), list) and item.get("link") else None,
            })

    def parse_page(response):
        data = _response_summary(response, "Scopus")
        root = data.get("search-results", {})
        entries = root.get("entry", []) or []
        if isinstance(entries, dict):
            entries = [entries]
        try:
            total = int(root.get("opensearch:totalResults", 0))
        except (TypeError, ValueError):
            total = None
        return root, entries, total

    cursor, cursor_ok = "*", True
    while cursor:
        try:
            response = _api_get(
                base_url, headers=headers,
                params={"query": base_query, "count": SCOPUS_PAGE_SIZE,
                        "cursor": cursor, "sort": "-coverDate", "view": "STANDARD"},
                provider="Scopus",
            )
        except requests.HTTPError as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (400, 403) and cursor == "*":
                cursor_ok = False
                warnings.append(
                    f"Scopus cursor pagination returned HTTP {status}; switched to "
                    "subject-area partitioning with offset pagination."
                )
                break
            raise
        root, entries, page_total = parse_page(response)
        if total_reported is None:
            total_reported = page_total
        add_entries(entries)
        cursor_data = root.get("cursor") or {}
        next_cursor = cursor_data.get("@next") if isinstance(cursor_data, dict) else None
        if not entries or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        time.sleep(0.25)

    if not cursor_ok:
        subject_areas = [
            "AGRI", "ARTS", "BIOC", "BUSI", "CENG", "CHEM", "COMP", "DECI",
            "DENT", "EART", "ECON", "ENER", "ENGI", "ENVI", "HEAL", "IMMU",
            "MATE", "MATH", "MEDI", "NEUR", "NURS", "PHAR", "PHYS", "PSYC",
            "SOCI", "VETE", "MULT",
        ]
        reported_totals = {}
        for subject in subject_areas:
            start, subject_total = 0, None
            while start < 5000:
                response = _api_get(
                    base_url, headers=headers,
                    params={"query": base_query, "subj": subject,
                            "count": SCOPUS_PAGE_SIZE, "start": start,
                            "sort": "-coverDate", "view": "STANDARD"},
                    provider=f"Scopus ({subject})",
                )
                _root, entries, page_total = parse_page(response)
                if subject_total is None:
                    subject_total = page_total
                    reported_totals[subject] = page_total
                if not entries:
                    break
                add_entries(entries)
                start += len(entries)
                if len(entries) < SCOPUS_PAGE_SIZE:
                    break
                time.sleep(0.2)
            if subject_total is not None and subject_total > 5000:
                warnings.append(
                    f"Scopus subject {subject} reports {subject_total} results; "
                    "offset pagination can retrieve only 5,000 for this partition. "
                    "Cursor-enabled API access or narrower query partitions are required."
                )
        total_reported = sum(v for v in reported_totals.values() if isinstance(v, int))

    return records, total_reported if total_reported is not None else "unknown", warnings

def _wos_records(year, limit=None):
    """Retrieve all API-returnable Web of Science Starter records in pages."""
    key = _secret("WOS_API_KEY")
    if not key:
        raise RuntimeError("WOS_API_KEY is missing.")
    records = []
    page = 1
    total = None
    while True:
        response = _api_get(
            "https://api.clarivate.com/apis/wos-starter/v1/documents",
            headers={"X-ApiKey": key, "Accept": "application/json"},
            params={"q": f"PY={int(year)}", "db": "WOS", "limit": WOS_PAGE_SIZE, "page": page},
            provider="Web of Science",
        )
        data = _response_summary(response, "Web of Science")
        hits = data.get("hits", []) or []
        if total is None:
            try:
                total = int(data.get("metadata", {}).get("total", 0))
            except (TypeError, ValueError):
                total = None
        if not hits:
            break
        for item in hits:
            doi_value = item.get("doi") or item.get("identifiers", {}).get("doi")
            doi = _clean_doi(doi_value)
            title_value = item.get("title") or item.get("titles")
            if isinstance(title_value, dict):
                title_value = title_value.get("value") or title_value.get("content")
            if isinstance(title_value, list):
                title_value = title_value[0].get("value") if title_value and isinstance(title_value[0], dict) else (title_value[0] if title_value else None)
            if not doi or not title_value:
                continue
            pub_year = item.get("year") or item.get("publicationYear") or year
            try:
                pub_year = int(str(pub_year)[:4])
            except (TypeError, ValueError):
                pub_year = int(year)
            source_id = item.get("uid") or item.get("id") or item.get("UT")
            authors_value = item.get("authors") or []
            if isinstance(authors_value, dict):
                authors_value = authors_value.get("authors", [])
            authors = []
            if isinstance(authors_value, list):
                for author in authors_value:
                    name = (author.get("displayName") or author.get("wosStandard") or author.get("name")) if isinstance(author, dict) else str(author)
                    if name:
                        authors.append(name)
            records.append({
                "doi": doi,
                "title": str(title_value).strip(),
                "year": pub_year,
                "document_type": item.get("documentType") or (item.get("types", [None])[0] if isinstance(item.get("types"), list) else None),
                "journal": item.get("source", {}).get("sourceTitle") if isinstance(item.get("source"), dict) else item.get("sourceTitle"),
                "publisher": item.get("publisher"),
                "authors": authors,
                "source": "Web of Science",
                "source_id": source_id,
                "landing": item.get("links", {}).get("record") if isinstance(item.get("links"), dict) else None,
            })
        if len(hits) < WOS_PAGE_SIZE or (total is not None and page * WOS_PAGE_SIZE >= total):
            break
        page += 1
        # Avoid exhausting the Starter API's request-rate allowance.
        time.sleep(0.5)
    return records, total if total is not None else "unknown"

def _unpaywall(doi):
    email = _secret("UNPAYWALL_EMAIL")
    if not email:
        raise RuntimeError("UNPAYWALL_EMAIL is missing.")
    response = requests.get(
        UNPAYWALL_URL + requests.utils.quote(doi, safe=""),
        params={"email": email},
        headers={"Accept": "application/json"},
        timeout=30,
    )
    data = _response_summary(response, "Unpaywall")
    status = (data.get("oa_status") or "").lower()
    locations = data.get("oa_locations") or []
    best = data.get("best_oa_location") or (locations[0] if locations else None)
    if status == "closed" or not best:
        return None
    landing = best.get("url")
    pdf = best.get("url_for_pdf")
    license_value = best.get("license")
    version = best.get("version")
    return {
        "status": status,
        "landing": landing,
        "pdf": pdf,
        "license": license_value,
        "version": version,
        "host_type": best.get("host_type"),
    }


def _verify_pdf_url(url):
    """Verify direct HTTPS PDF links with headers only; never fetch PDF content."""
    if not url or not str(url).lower().startswith("https://"):
        return False
    try:
        response = requests.head(url, allow_redirects=True, timeout=15,
            headers={"User-Agent": "AUORR-OA-link-check/1.0"})
        return response.status_code == 200 and "application/pdf" in response.headers.get("Content-Type", "").lower()
    except requests.RequestException:
        return False


def _save_record(record, oa):
    pdf_verified = _verify_pdf_url(oa.get("pdf"))
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO articles
                    (doi,title,publication_year,document_type,journal,publisher,
                     oa_status,oa_license,landing_page_url,pdf_url,pdf_url_verified)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (doi) DO UPDATE SET
                    title=EXCLUDED.title,
                    publication_year=COALESCE(EXCLUDED.publication_year,articles.publication_year),
                    document_type=COALESCE(EXCLUDED.document_type,articles.document_type),
                    journal=COALESCE(EXCLUDED.journal,articles.journal),
                    publisher=COALESCE(EXCLUDED.publisher,articles.publisher),
                    oa_status=EXCLUDED.oa_status,
                    oa_license=EXCLUDED.oa_license,
                    landing_page_url=COALESCE(EXCLUDED.landing_page_url,articles.landing_page_url),
                    pdf_url=COALESCE(EXCLUDED.pdf_url,articles.pdf_url),
                    pdf_url_verified=(articles.pdf_url_verified OR EXCLUDED.pdf_url_verified),
                    updated_at=NOW()
                RETURNING id
                """,
                (record["doi"],record["title"],record["year"],record.get("document_type"),
                 record.get("journal"),record.get("publisher"),oa["status"],oa.get("license"),
                 oa.get("landing") or record.get("landing"),oa.get("pdf"),pdf_verified),
            )
            article_id = cur.fetchone()["id"]
            cur.execute(
                """
                INSERT INTO article_indexing
                    (article_id,database_name,source_record_id,verification_source)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING
                """,
                (article_id,record["source"],record.get("source_id") or record["doi"],
                 "Direct authorised API record"),
            )
            for position, name in enumerate(record.get("authors") or [], start=1):
                if not name or not str(name).strip():
                    continue
                clean_name = str(name).strip()
                cur.execute("SELECT id FROM authors WHERE lower(display_name)=lower(%s) LIMIT 1", (clean_name,))
                author_row = cur.fetchone()
                if author_row:
                    author_id = author_row["id"]
                else:
                    cur.execute("INSERT INTO authors(display_name) VALUES (%s) RETURNING id", (clean_name,))
                    author_id = cur.fetchone()["id"]
                cur.execute(
                    """INSERT INTO article_authors(article_id,author_id,author_position)
                       VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (article_id,author_id,position),
                )
            for url, is_pdf in ((oa.get("landing"),False),(oa.get("pdf"),True)):
                if not url:
                    continue
                cur.execute("SELECT 1 FROM oa_locations WHERE article_id=%s AND url=%s LIMIT 1",(article_id,url))
                if not cur.fetchone():
                    cur.execute(
                        """INSERT INTO oa_locations
                           (article_id,host_type,version,url,is_pdf,license,evidence_source)
                           VALUES (%s,%s,%s,%s,%s,%s,'Unpaywall')""",
                        (article_id,oa.get("host_type"),oa.get("version"),url,is_pdf,oa.get("license")),
                    )
    return article_id


def run_pilot(year=2025, limit=None):
    """Index all API-returnable records for the selected year.

    The optional limit argument is retained for backwards compatibility;
    normal admin runs leave it unset and therefore have no AUORR record cap.
    """
    year = int(year)
    summary = {
        "year": year, "record_limit_per_database": "all available API records" if limit is None else int(limit),
        "Scopus": {"seen": 0, "oa_confirmed": 0, "saved": 0, "errors": []},
        "Web of Science": {"seen": 0, "oa_confirmed": 0, "saved": 0, "errors": []},
        "duplicates_or_missing_doi": 0,
    }

    for provider, fetcher in (("Scopus", _scopus_records), ("Web of Science", _wos_records)):
        log_id = None
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO sync_logs(source_name,status,message) VALUES (%s,'started',%s) RETURNING id",
                        (provider, f"AUORR year-wide indexing for publication year {year}; all API-returnable records"),
                    )
                    log_id = cur.fetchone()["id"]
            fetched = fetcher(year, limit)
            records, total = fetched[0], fetched[1]
            fetch_warnings = fetched[2] if len(fetched) > 2 else []
            summary[provider]["seen"] = len(records)
            summary[provider]["api_total"] = total
            if fetch_warnings:
                summary[provider]["errors"].extend(fetch_warnings)
            added = 0
            for record in records:
                try:
                    oa = _unpaywall(record["doi"])
                    if not oa:
                        continue
                    summary[provider]["oa_confirmed"] += 1
                    _save_record(record, oa)
                    added += 1
                except Exception as exc:
                    summary[provider]["errors"].append(f"{record.get('doi')}: {exc}")
            summary[provider]["saved"] = added
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE sync_logs SET finished_at=NOW(),records_seen=%s,
                            records_added=%s,status=%s,message=%s WHERE id=%s
                        """,
                        (len(records),added,"partial" if fetch_warnings else "completed",
                         (f"API total: {total}; partial harvest warnings: " + " | ".join(fetch_warnings))[:2000]
                         if fetch_warnings else
                         f"API total: {total}; OA-confirmed records saved/updated: {added}",log_id),
                    )
        except Exception as exc:
            summary[provider]["errors"].append(str(exc))
            if log_id:
                with get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE sync_logs SET finished_at=NOW(),status='failed',message=%s WHERE id=%s",
                            (str(exc)[:2000],log_id),
                        )
    summary["note"] = ("No fixed 25-record AUORR cap. Retrieval is paginated; actual coverage remains subject to "
                       "the provider API subscription, result-window rules, rate limits and daily quotas. "
                       "Only Unpaywall-confirmed open-access records are saved.")
    return summary
