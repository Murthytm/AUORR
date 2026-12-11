"""Credential and entitlement checks for AUORR metadata APIs.

These functions retrieve one sample metadata record only. They do not ingest
or store records and never download article full text.
"""
import os
import requests


def _secret(name: str):
    try:
        import streamlit as st
        value = st.secrets.get(name)
        if value:
            return str(value).strip()
    except Exception:
        pass
    return os.getenv(name, "").strip()


def _response_summary(response, provider: str):
    if response.status_code == 401:
        raise RuntimeError(f"{provider}: authentication failed (HTTP 401). Check the API key.")
    if response.status_code == 403:
        raise RuntimeError(
            f"{provider}: access denied (HTTP 403). The key may be valid, but this API "
            "or institutional entitlement may not be enabled for it."
        )
    if response.status_code == 429:
        raise RuntimeError(f"{provider}: rate/quota limit reached (HTTP 429). Try again later.")
    response.raise_for_status()
    return response.json()


def test_scopus():
    key = _secret("SCOPUS_API_KEY")
    if not key:
        raise RuntimeError("SCOPUS_API_KEY is missing from Streamlit Secrets.")
    response = requests.get(
        "https://api.elsevier.com/content/search/scopus",
        headers={"X-ELS-APIKey": key, "Accept": "application/json"},
        params={"query": "TITLE-ABS-KEY(research)", "count": 1, "start": 0},
        timeout=30,
    )
    data = _response_summary(response, "Scopus")
    search_results = data.get("search-results", {})
    entries = search_results.get("entry", [])
    if not isinstance(entries, list):
        entries = [entries]
    return {
        "provider": "Scopus",
        "status": "connected",
        "total_results": search_results.get("opensearch:totalResults", "Not supplied"),
        "sample_title": (entries[0].get("dc:title") if entries else None),
    }


def test_wos():
    key = _secret("WOS_API_KEY")
    if not key:
        raise RuntimeError("WOS_API_KEY is missing from Streamlit Secrets.")
    response = requests.get(
        "https://api.clarivate.com/apis/wos-starter/v1/documents",
        headers={"X-ApiKey": key, "Accept": "application/json"},
        params={"q": "TS=(research)", "db": "WOS", "limit": 1, "page": 1},
        timeout=30,
    )
    data = _response_summary(response, "Web of Science")
    hits = data.get("hits", [])
    if not isinstance(hits, list):
        hits = []
    first = hits[0] if hits else {}
    title = first.get("title")
    if isinstance(title, dict):
        title = title.get("value") or title.get("content")
    return {
        "provider": "Web of Science",
        "status": "connected",
        "total_results": data.get("metadata", {}).get("total", "Not supplied"),
        "sample_title": title,
    }


def test_unpaywall():
    email = _secret("UNPAYWALL_EMAIL")
    if not email:
        raise RuntimeError("UNPAYWALL_EMAIL is missing from Streamlit Secrets.")
    response = requests.get(
        "https://api.unpaywall.org/v2/10.1038/nature12373",
        params={"email": email},
        headers={"Accept": "application/json"},
        timeout=30,
    )
    data = _response_summary(response, "Unpaywall")
    return {
        "provider": "Unpaywall",
        "status": "connected",
        "oa_status": data.get("oa_status"),
        "has_best_oa_location": bool(data.get("best_oa_location")),
    }


def test_openalex():
    key = _secret("OPENALEX_API_KEY")
    if not key:
        raise RuntimeError("OPENALEX_API_KEY is missing from Streamlit Secrets.")
    response = requests.get(
        "https://api.openalex.org/works/https://doi.org/10.1038/nature12373",
        params={"api_key": key},
        headers={"Accept": "application/json"},
        timeout=30,
    )
    data = _response_summary(response, "OpenAlex")
    oa = data.get("open_access") or {}
    best = data.get("best_oa_location") or {}
    return {
        "provider": "OpenAlex",
        "status": "connected",
        "is_open_access": bool(oa.get("is_oa")),
        "oa_status": oa.get("oa_status"),
        "has_landing_page": bool(best.get("landing_page_url")),
        "has_pdf_link": bool(best.get("pdf_url")),
    }



def test_doaj():
    """Check the public DOAJ article search API; no API key is required."""
    response = requests.get(
        "https://doaj.org/api/v4/search/articles/doi:10.1371/journal.pone.0000001",
        headers={"Accept": "application/json", "User-Agent": "AUORR/1.0"},
        timeout=30,
    )
    data = _response_summary(response, "DOAJ")
    results = data.get("results") or []
    first = (results[0].get("bibjson") or {}) if results else {}
    return {
        "provider": "DOAJ",
        "status": "connected",
        "authentication": "Public API; no key required",
        "sample_record_found": bool(results),
        "sample_title": first.get("title"),
        "has_abstract": bool(first.get("abstract")),
        "has_authors": bool(first.get("author")),
        "has_keywords": bool(first.get("keywords")),
    }
