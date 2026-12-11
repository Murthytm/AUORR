"""Year-wide DOI-deduplicated OA metadata indexing for AUORR.

Fetches all records the configured Scopus and Web of Science APIs make
available for the selected publication year, then stores only records with
a positive OA location from Unpaywall, OpenAlex or DOAJ. No PDF body is fetched or stored.
"""
from datetime import datetime, timezone
import re
import time
from email.utils import parsedate_to_datetime
import requests

from database import get_connection
from services.api_clients import _secret, _response_summary

SCOPUS_PAGE_SIZE = 25
WOS_PAGE_SIZE = 25
UNPAYWALL_URL = "https://api.unpaywall.org/v2/"
OPENALEX_URL = "https://api.openalex.org/works/https://doi.org/"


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
        if response.status_code == 401:
            if provider == "Scopus":
                raise RuntimeError(
                    "Scopus authentication failed (HTTP 401). AUORR sent the SCOPUS_API_KEY "
                    "configured in Streamlit Secrets, but Elsevier rejected it. Check that "
                    "SCOPUS_API_KEY contains an active Elsevier Developer Portal API key "
                    "(not a Clarivate/Web of Science key), with no surrounding quotes or spaces. "
                    "If the key was regenerated, replace the old secret and redeploy. "
                    "Do not share the key in chat or in a URL."
                )
            if provider == "Web of Science":
                raise RuntimeError(
                    "Web of Science authentication failed (HTTP 401). Clarivate rejected "
                    "the WOS_API_KEY configured in Streamlit Secrets. Verify the active "
                    "Clarivate key and update the secret if it was regenerated."
                )
            raise RuntimeError(f"{provider}: authentication failed (HTTP 401); check the configured API key.")
        if response.status_code == 403:
            raise RuntimeError(
                f"{provider}: access denied (HTTP 403). The API key may be valid, but the "
                "API product, institutional subscription, IP-based access, or institutional "
                "token entitlement may not permit this request. Contact the provider/API "
                "administrator; changing the page size will not fix an entitlement denial."
            )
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


def _as_text(value):
    """Flatten common API text/list structures without inventing values."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("value", "content", "text", "displayName", "authname", "surname"):
            if value.get(key):
                return _as_text(value[key])
        return None
    if isinstance(value, list):
        parts = [_as_text(v) for v in value]
        parts = [v for v in parts if v]
        return "; ".join(dict.fromkeys(parts)) or None
    return str(value).strip() or None


def _scopus_records(year, limit=None, page_size=25):
    """Fetch Alliance University Scopus records in 25-result pages.

    COMPLETE view supplies abstract text and author keywords when permitted
    by the Scopus API entitlement. The provider's own result-window limit is
    respected and reported; AUORR does not impose a 25-record total cap.
    """
    key = _secret("SCOPUS_API_KEY")
    if not key:
        raise RuntimeError("SCOPUS_API_KEY is missing.")
    inst_token = _secret("SCOPUS_INST_TOKEN")
    headers = {"X-ELS-APIKey": key, "Accept": "application/json"}
    if inst_token:
        headers["X-ELS-Insttoken"] = inst_token

    # Alliance University Scopus Affiliation ID; do not broaden to all Scopus.
    query = f"AF-ID(60268758) AND PUBYEAR = {int(year)}"
    records, warnings, seen_dois = [], [], set()
    start_at, total = 0, None
    while True:
        try:
            response = _api_get(
                "https://api.elsevier.com/content/search/scopus",
                headers=headers,
                params={
                    "query": query,
                    "view": "COMPLETE",
                    "count": int(page_size),
                    "start": start_at,
                },
                provider="Scopus",
                timeout=90,
            )
        except requests.HTTPError as exc:
            status = getattr(exc.response, "status_code", None)
            if status == 400 and start_at > 0:
                warnings.append(
                    f"Scopus stopped at offset {start_at}: the API result-window limit "
                    "was reached. Remaining records require an authorised Scopus "
                    "retrieval route or a narrower supported query."
                )
                break
            raise
        data = _response_summary(response, "Scopus")
        search_data = data.get("search-results", {})
        entries = search_data.get("entry", []) or []
        if isinstance(entries, dict):
            entries = [entries]
        if total is None:
            try:
                total = int(search_data.get("opensearch:totalResults", 0))
            except (TypeError, ValueError):
                total = None
        if not entries:
            break

        for item in entries:
            doi = _clean_doi(item.get("prism:doi") or item.get("doi"))
            title = _as_text(item.get("dc:title") or item.get("title"))
            if not doi or not title or doi.lower() in seen_dois:
                continue
            seen_dois.add(doi.lower())
            cover = item.get("prism:coverDate") or item.get("coverDate") or ""
            year_value = int(str(cover)[:4]) if str(cover)[:4].isdigit() else int(year)

            author_values = item.get("author") or item.get("authors") or []
            if isinstance(author_values, dict):
                author_values = author_values.get("author") or [author_values]
            authors = []
            if isinstance(author_values, list):
                for author in author_values:
                    name = _as_text(author.get("authname") or author.get("ce:indexed-name")
                                    or author.get("given-name") or author.get("surname")
                                    if isinstance(author, dict) else author)
                    if name:
                        authors.append(name)
            if not authors and item.get("dc:creator"):
                authors = [_as_text(item.get("dc:creator"))]

            links = item.get("link") or []
            landing = None
            if isinstance(links, list):
                for link in links:
                    if isinstance(link, dict) and link.get("@ref") in ("scopus", "self"):
                        landing = link.get("@href")
                        if link.get("@ref") == "scopus":
                            break

            keyword_value = item.get("authkeywords") or item.get("author-keywords")
            if isinstance(keyword_value, dict):
                keyword_value = keyword_value.get("author-keyword") or keyword_value.get("author_keywords")
            keywords = _as_text(keyword_value)
            abstract = _as_text(item.get("dc:description") or item.get("description")
                                or item.get("abstract") or item.get("prism:teaser"))

            records.append({
                "doi": doi, "title": title, "year": year_value,
                "document_type": item.get("subtypeDescription") or item.get("subtype"),
                "journal": item.get("prism:publicationName"),
                "publisher": item.get("dc:publisher"),
                "authors": authors, "abstract": abstract, "keywords": keywords,
                "source": "Scopus",
                "source_id": item.get("eid") or item.get("dc:identifier"),
                "landing": landing,
            })

        start_at += len(entries)
        if len(entries) < int(page_size) or (total is not None and start_at >= total):
            break
        time.sleep(0.25)

    return records, total if total is not None else len(records), warnings


def _wos_records(year, limit=None, page_size=25):
    """Retrieve Alliance University Web of Science Starter records in 25-hit pages.

    Starter returns author keywords but its published Document model does not
    define an abstract field. We retain an abstract if Clarivate happens to
    include one, but do not fabricate one when the Starter entitlement omits it.
    """
    key = _secret("WOS_API_KEY")
    if not key:
        raise RuntimeError("WOS_API_KEY is missing.")
    records, page, total = [], 1, None
    seen_dois = set()
    while True:
        response = _api_get(
            "https://api.clarivate.com/apis/wos-starter/v1/documents",
            headers={"X-ApiKey": key, "Accept": "application/json"},
            params={
                "q": f'OG=("Alliance University") AND PY={int(year)}',
                "db": "WOS", "limit": int(page_size), "page": page,
            },
            provider="Web of Science",
        )
        data = _response_summary(response, "Web of Science")
        hits = data.get("hits", []) or []
        if not isinstance(hits, list):
            hits = [hits]
        metadata = data.get("metadata") or {}
        if total is None:
            try:
                total = int(metadata.get("total", 0))
            except (TypeError, ValueError):
                total = None
        if not hits:
            break

        for item in hits:
            identifiers = item.get("identifiers") or {}
            doi = _clean_doi(item.get("doi") or identifiers.get("doi") or identifiers.get("DOI"))
            title = _as_text(item.get("title"))
            if not doi or not title or doi.lower() in seen_dois:
                continue
            seen_dois.add(doi.lower())

            names = item.get("names") or {}
            author_values = item.get("authors") or names.get("authors") or []
            if isinstance(author_values, dict):
                author_values = author_values.get("authors") or [author_values]
            authors = []
            if isinstance(author_values, list):
                for author in author_values:
                    name = _as_text(
                        (author.get("display_name") or author.get("wos_standard")
                         or author.get("displayName") or author.get("wosStandard")
                         or author.get("full_name") or author.get("name"))
                        if isinstance(author, dict) else author
                    )
                    if name:
                        authors.append(name)

            keyword_block = item.get("keywords") or {}
            keyword_values = (keyword_block.get("author_keywords")
                              or keyword_block.get("authorKeywords")
                              if isinstance(keyword_block, dict) else keyword_block)
            abstract = _as_text(item.get("abstract") or item.get("abstracts"))
            source = item.get("source") or {}
            source_title = (source.get("source_title") or source.get("sourceTitle")
                            if isinstance(source, dict) else source)
            links = item.get("links") or {}
            landing = (links.get("record") or links.get("self")
                       if isinstance(links, dict) else None)
            publication_date = item.get("publication_date") or item.get("publicationDate")
            year_value = item.get("year") or item.get("publicationYear") or publication_date or year
            try:
                year_value = int(str(year_value)[:4])
            except (TypeError, ValueError):
                year_value = int(year)

            records.append({
                "doi": doi, "title": title, "year": year_value,
                "document_type": _as_text(item.get("types") or item.get("documentType")),
                "journal": _as_text(source_title),
                "publisher": _as_text(item.get("publisher")),
                "authors": authors, "abstract": abstract,
                "keywords": _as_text(keyword_values),
                "source": "Web of Science",
                "source_id": item.get("uid") or item.get("id") or item.get("UT"),
                "landing": landing,
            })

        if len(hits) < int(page_size) or (total is not None and page * int(page_size) >= total):
            break
        page += 1
        time.sleep(0.5)
    return records, total if total is not None else len(records), []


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
        "source": "Unpaywall",
    }



def _openalex(doi):
    """Find an OA location using OpenAlex when Unpaywall has no OA result."""
    key = _secret("OPENALEX_API_KEY")
    if not key:
        return None
    response = requests.get(
        OPENALEX_URL + requests.utils.quote(doi, safe=""),
        params={"api_key": key},
        headers={"Accept": "application/json"},
        timeout=30,
    )
    data = _response_summary(response, "OpenAlex")
    if not data.get("open_access", {}).get("is_oa"):
        return None
    locations = data.get("locations") or []
    preferred = data.get("best_oa_location")
    for location in ([preferred] if preferred else []) + locations:
        if not location:
            continue
        landing = location.get("landing_page_url")
        pdf = location.get("pdf_url")
        if landing or pdf:
            source = location.get("source") or {}
            return {
                "status": "open",
                "landing": landing or pdf,
                "pdf": pdf,
                "license": location.get("license"),
                "version": location.get("version"),
                "host_type": source.get("type") or "repository",
                "source": "OpenAlex",
            }
    return None



def _doaj_metadata(doi):
    """Retrieve a matching DOAJ article record through its public, keyless API."""
    # DOAJ documents a limit of two requests per second.
    time.sleep(0.55)
    url = "https://doaj.org/api/v4/search/articles/" + requests.utils.quote("doi:" + doi, safe=":")
    response = requests.get(
        url, headers={"Accept": "application/json", "User-Agent": "AUORR/1.0"},
        timeout=30,
    )
    data = _response_summary(response, "DOAJ")
    results = data.get("results") or []
    if not results:
        return None
    bib = results[0].get("bibjson") or {}
    identifiers = bib.get("identifier") or []
    returned_doi = next((x.get("id") for x in identifiers
                         if str(x.get("type", "")).lower() == "doi"), None)
    if returned_doi and _clean_doi(returned_doi).lower() != doi.lower():
        return None
    journal = bib.get("journal") or {}
    publisher = journal.get("publisher") or {}
    authors = []
    for author in bib.get("author") or []:
        name = _as_text(author.get("name") if isinstance(author, dict) else author)
        if name:
            authors.append(name)
    keywords = _as_text(bib.get("keywords"))
    links = bib.get("link") or []
    fulltext = next((x.get("url") for x in links
                     if isinstance(x, dict) and x.get("url")), None)
    return {
        "authors": authors,
        "abstract": _as_text(bib.get("abstract")),
        "keywords": keywords,
        "journal": _as_text(journal.get("title")),
        "publisher": _as_text(publisher.get("name") if isinstance(publisher, dict) else publisher),
        "landing": fulltext,
        "oa": ({
            "status": "open", "landing": fulltext, "pdf": None,
            "license": None, "version": "publishedVersion",
            "host_type": "publisher", "source": "DOAJ",
        } if fulltext else None),
        "source": "DOAJ",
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
                    (doi,title,abstract,keywords,publication_year,document_type,journal,publisher,
                     oa_status,oa_license,landing_page_url,pdf_url,pdf_url_verified)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (doi) DO UPDATE SET
                    title=EXCLUDED.title,
                    abstract=COALESCE(NULLIF(EXCLUDED.abstract,''),articles.abstract),
                    keywords=COALESCE(NULLIF(EXCLUDED.keywords,''),articles.keywords),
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
                (record["doi"],record["title"],record.get("abstract"),record.get("keywords"),
                 record["year"],record.get("document_type"),record.get("journal"),
                 record.get("publisher"),oa["status"],oa.get("license"),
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
                           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (article_id,oa.get("host_type"),oa.get("version"),url,is_pdf,oa.get("license"),oa.get("source") or "Unpaywall"),
                    )
    return article_id


def run_pilot(year=2025, limit=None, page_size=25):
    """Index all API-returnable records for the selected year in fixed-size pages.

    Page size is per API request, not a total record cap. Scopus COMPLETE
    supports a maximum of 25 records per request.
    """
    year = int(year)
    page_size = int(page_size)
    if page_size != 25:
        raise ValueError("AUORR uses 25 records per API request for Scopus COMPLETE pagination.")
    summary = {
        "year": year, "records_per_api_request": page_size,
        "record_limit_per_database": "all available API records" if limit is None else int(limit),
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
                        (provider, f"AUORR indexing for publication year {year}; {page_size} records per API request; all API-returnable records"),
                    )
                    log_id = cur.fetchone()["id"]
            fetched = fetcher(year, limit, page_size=page_size)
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
                        oa = _openalex(record["doi"])

                    # DOAJ supplements missing bibliographic metadata and is
                    # the final OA-location fallback when its article record
                    # supplies a full-text landing link.
                    if (not oa or not record.get("abstract") or not record.get("keywords")
                            or not record.get("authors") or not record.get("publisher")
                            or not record.get("journal")):
                        doaj = _doaj_metadata(record["doi"])
                        if doaj:
                            for field in ("abstract", "keywords", "authors", "publisher", "journal", "landing"):
                                if not record.get(field) and doaj.get(field):
                                    record[field] = doaj[field]
                            if not oa and doaj.get("oa"):
                                oa = doaj["oa"]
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
    summary["note"] = (f"Page size: {page_size} records per API request; no fixed 25-record total cap. Retrieval is paginated; actual coverage remains subject to "
                       "the provider API subscription, result-window rules, rate limits and daily quotas. "
                       "Only OA-confirmed records from Unpaywall, OpenAlex or DOAJ are saved.")
    return summary
