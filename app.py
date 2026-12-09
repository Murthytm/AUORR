import streamlit as st
from database import get_connection, test_connection, get_schema_status
from services.api_clients import test_scopus, test_wos, test_unpaywall

st.set_page_config(
    page_title="AUORR | Alliance University",
    page_icon="📚",
    layout="wide",
)

st.title("AUORR")

st.caption("Alliance University Open Research Discovery")

with st.expander("System status – Neon database", expanded=False):
    if st.button("Test database connection", key="test_neon"):
        try:
            status = test_connection()
            schema = get_schema_status()
            st.success("Neon PostgreSQL connection successful.")
            st.write({
                "database": status["database_name"],
                "database_user": status["database_user"],
                "server_time": str(status["server_time"]),
            })
            if schema["missing"]:
                st.error("Some required tables are missing: " + ", ".join(schema["missing"]))
            else:
                st.success("All six required AUORR tables are present.")
        except Exception as exc:
            st.error(f"Database test failed: {exc}")
            st.info("Check DATABASE_URL in Streamlit Secrets and confirm schema.sql was executed in the production branch.")
with st.expander("2025 indexing pilot – maximum 25 records per database", expanded=True):
    st.warning(
        "This pilot searches Scopus and Web of Science, checks each DOI with Unpaywall, "
        "and stores metadata only for records with an OA location. It never downloads or hosts PDFs."
    )
    confirm_pilot = st.checkbox(
        "I understand this will write eligible 2025 article metadata into the Neon database.",
        key="confirm_2025_pilot",
    )
    if st.button("Run 2025 pilot (up to 25 per database)", type="primary", disabled=not confirm_pilot):
        try:
            from services.ingest import run_pilot
            with st.spinner("Searching both indexes and checking OA locations…"):
                pilot_result = run_pilot(year=2025, limit=25)
            st.session_state["auorr_pilot_result"] = pilot_result
        except Exception as exc:
            st.error(f"Pilot could not start: {exc}")
    if "auorr_pilot_result" in st.session_state:
        st.subheader("Latest pilot results")
        st.json(st.session_state["auorr_pilot_result"])

with st.expander("Catalogue audit – unique articles and indexing overlap", expanded=True):
    if st.button("Refresh catalogue statistics", key="refresh_catalogue_stats"):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            COUNT(*) AS unique_articles,
                            COUNT(*) FILTER (WHERE publication_year = 2025) AS articles_2025,
                            COUNT(*) FILTER (WHERE oa_status IS NOT NULL) AS oa_articles,
                            COUNT(*) FILTER (WHERE pdf_url_verified = TRUE AND pdf_url IS NOT NULL) AS verified_pdf_links,
                            COUNT(*) FILTER (
                                WHERE EXISTS (
                                    SELECT 1 FROM article_indexing ix
                                    WHERE ix.article_id = articles.id AND ix.database_name='Scopus'
                                )
                            ) AS scopus_articles,
                            COUNT(*) FILTER (
                                WHERE EXISTS (
                                    SELECT 1 FROM article_indexing ix
                                    WHERE ix.article_id = articles.id AND ix.database_name='Web of Science'
                                )
                            ) AS wos_articles,
                            COUNT(*) FILTER (
                                WHERE EXISTS (
                                    SELECT 1 FROM article_indexing ix
                                    WHERE ix.article_id = articles.id AND ix.database_name='Scopus'
                                )
                                AND EXISTS (
                                    SELECT 1 FROM article_indexing ix
                                    WHERE ix.article_id = articles.id AND ix.database_name='Web of Science'
                                )
                            ) AS indexed_in_both
                        FROM articles
                        """
                    )
                    stats = cur.fetchone()
            st.session_state["auorr_catalogue_stats"] = stats
        except Exception as exc:
            st.error(f"Could not audit catalogue: {exc}")
    if "auorr_catalogue_stats" in st.session_state:
        st.json(st.session_state["auorr_catalogue_stats"])
        st.caption(
            "Unique article count is based on DOI-deduplicated article rows. "
            "Scopus and Web of Science counts can overlap; 'indexed_in_both' identifies that overlap."
        )

with st.expander("Article-level validation – DOI, indexing, OA and PDF links", expanded=True):
    audit_term = st.text_input(
        "Find an article by title or DOI",
        key="article_audit_term",
        placeholder="Enter a title keyword or DOI",
    )
    if st.button("Load article validation report", key="load_article_audit"):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            a.id, a.title, a.doi, a.publication_year, a.journal,
                            a.oa_status, a.oa_license, a.landing_page_url,
                            a.pdf_url, a.pdf_url_verified,
                            COALESCE((
                                SELECT string_agg(DISTINCT ix.database_name, ', ' ORDER BY ix.database_name)
                                FROM article_indexing ix WHERE ix.article_id=a.id
                            ), '') AS indexing_sources,
                            COALESCE((
                                SELECT string_agg(DISTINCT au.display_name, ', ' ORDER BY au.display_name)
                                FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                                WHERE aa.article_id=a.id
                            ), '') AS authors,
                            (SELECT COUNT(*) FROM article_indexing ix WHERE ix.article_id=a.id) AS indexing_rows,
                            (SELECT COUNT(*) FROM oa_locations ol WHERE ol.article_id=a.id) AS oa_location_rows
                        FROM articles a
                        WHERE (%s = '' OR a.title ILIKE %s OR COALESCE(a.doi,'') ILIKE %s)
                        ORDER BY a.publication_year DESC NULLS LAST, a.title
                        LIMIT 200
                        """,
                        (audit_term.strip(), f"%{audit_term.strip()}%", f"%{audit_term.strip()}%"),
                    )
                    rows = cur.fetchall()
                    cur.execute(
                        """
                        SELECT COUNT(*) AS duplicate_doi_groups
                        FROM (
                            SELECT lower(trim(doi)) AS normalized_doi
                            FROM articles
                            WHERE doi IS NOT NULL AND trim(doi) <> ''
                            GROUP BY lower(trim(doi))
                            HAVING COUNT(*) > 1
                        ) d
                        """
                    )
                    duplicate_dois = cur.fetchone()["duplicate_doi_groups"]
            st.session_state["auorr_article_audit"] = rows
            st.session_state["auorr_duplicate_dois"] = duplicate_dois
        except Exception as exc:
            st.error(f"Article validation report failed: {exc}")
    if "auorr_article_audit" in st.session_state:
        st.metric("Articles in this report", len(st.session_state["auorr_article_audit"]))
        st.metric("Duplicate normalised DOI groups", st.session_state.get("auorr_duplicate_dois", "Not checked"))
        for article in st.session_state["auorr_article_audit"]:
            with st.container(border=True):
                st.markdown(f"**{article['title']}**")
                st.caption(f"DOI: {article.get('doi') or 'Not available'} · Year: {article.get('publication_year') or 'Unknown'}")
                st.write(f"Authors: {article.get('authors') or 'Not supplied'}")
                st.write(f"Journal: {article.get('journal') or 'Not supplied'}")
                st.write(f"Indexing evidence: {article.get('indexing_sources') or 'No source row'}")
                st.write(f"OA status: {article.get('oa_status') or 'Not recorded'} · Licence: {article.get('oa_license') or 'Not supplied'}")
                st.write(f"Indexing rows: {article.get('indexing_rows')} · OA locations: {article.get('oa_location_rows')}")
                if article.get("landing_page_url"):
                    st.markdown(f"[Open OA landing page]({article['landing_page_url']})")
                if article.get("pdf_url") and article.get("pdf_url_verified"):
                    st.markdown(f"[📄 Open verified PDF]({article['pdf_url']})")
                elif article.get("pdf_url"):
                    st.caption("PDF URL exists but is not verified as a direct PDF link.")
                else:
                    st.caption("No direct PDF URL recorded; use the DOI or OA landing page.")

with st.expander("API connectivity checks", expanded=True):
    st.caption("These checks request a single metadata sample. They do not import records or download PDFs.")
    c1, c2, c3 = st.columns(3)
    if c1.button("Test Scopus API"):
        try:
            result = test_scopus()
            st.success("Scopus API authentication and sample search succeeded.")
            st.json(result)
        except Exception as exc:
            st.error(str(exc))
    if c2.button("Test Web of Science API"):
        try:
            result = test_wos()
            st.success("Web of Science API authentication and sample search succeeded.")
            st.json(result)
        except Exception as exc:
            st.error(str(exc))
    if c3.button("Test Unpaywall"):
        try:
            result = test_unpaywall()
            st.success("Unpaywall API request succeeded.")
            st.json(result)
        except Exception as exc:
            st.error(str(exc))

st.write(
    "Discover legally available open-access research articles verified as indexed "
    "in Scopus and/or Web of Science."
)

def search_articles(
    query="", indexing=None, oa_type=None, year_from=None, year_to=None,
    document_types=None, subject="", author="", journal="", publisher=""
):
    """Search the PostgreSQL catalogue. No external API is called from this page."""
    conditions = ["1=1"]
    params = []

    if query.strip():
        term = f"%{query.strip()}%"
        conditions.append(
            "(a.title ILIKE %s OR COALESCE(a.abstract, '') ILIKE %s "
            "OR COALESCE(a.doi, '') ILIKE %s)"
        )
        params.extend([term, term, term])

    if year_from is not None:
        conditions.append("(a.publication_year IS NULL OR a.publication_year >= %s)")
        params.append(year_from)
    if year_to is not None:
        conditions.append("(a.publication_year IS NULL OR a.publication_year <= %s)")
        params.append(year_to)
    if document_types:
        conditions.append("a.document_type = ANY(%s)")
        params.append(document_types)
    if subject.strip():
        conditions.append("COALESCE(a.subject, '') ILIKE %s")
        params.append(f"%{subject.strip()}%")
    if journal.strip():
        conditions.append("COALESCE(a.journal, '') ILIKE %s")
        params.append(f"%{journal.strip()}%")
    if publisher.strip():
        conditions.append("COALESCE(a.publisher, '') ILIKE %s")
        params.append(f"%{publisher.strip()}%")
    if author.strip():
        conditions.append("""
            EXISTS (
                SELECT 1
                FROM article_authors aa
                JOIN authors au ON au.id = aa.author_id
                WHERE aa.article_id = a.id
                  AND au.display_name ILIKE %s
            )
        """)
        params.append(f"%{author.strip()}%")
    if oa_type:
        conditions.append("a.oa_status = ANY(%s)")
        params.append(oa_type)

    sql = f"""
        SELECT
            a.*,
            COALESCE((
                SELECT string_agg(au.display_name, ', ' ORDER BY aa.author_position)
                FROM article_authors aa
                JOIN authors au ON au.id = aa.author_id
                WHERE aa.article_id = a.id
            ), '') AS authors,
            EXISTS (
                SELECT 1 FROM article_indexing ix
                WHERE ix.article_id = a.id
                  AND ix.database_name = 'Scopus'
            ) AS scopus_indexed,
            EXISTS (
                SELECT 1 FROM article_indexing ix
                WHERE ix.article_id = a.id
                  AND ix.database_name = 'Web of Science'
            ) AS wos_indexed
        FROM articles a
        WHERE {" AND ".join(conditions)}
        ORDER BY a.publication_year DESC NULLS LAST, a.title
        LIMIT 100
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            records = cur.fetchall()

    if indexing:
        selected = set(indexing)
        if "Both" in selected:
            records = [
                row for row in records
                if row["scopus_indexed"] and row["wos_indexed"]
            ]
        else:
            records = [
                row for row in records
                if (
                    ("Scopus" in selected and row["scopus_indexed"])
                    or (
                        "Web of Science" in selected
                        and row["wos_indexed"]
                    )
                )
            ]
    return records


with st.sidebar:
    st.header("Refine search")
    indexing = st.multiselect(
        "Indexing database", ["Scopus", "Web of Science", "Both"]
    )
    oa_type = st.multiselect(
        "Open-access type", ["Gold", "Hybrid", "Green", "Bronze", "Diamond"]
    )
    year_from, year_to = st.slider(
        "Publication year", min_value=2000, max_value=2026, value=(2020, 2026)
    )
    document_types = st.multiselect(
        "Document type",
        ["Article", "Review", "Conference Paper", "Book Chapter"],
    )
    subject = st.text_input("Subject")
    author = st.text_input("Author")
    journal = st.text_input("Journal")
    publisher = st.text_input("Publisher")

query = st.text_input(
    "Search articles",
    placeholder="Enter title, keywords, author, DOI or journal",
)
search_clicked = st.button("Search", type="primary")

if search_clicked:
    try:
        results = search_articles(
            query=query,
            indexing=indexing,
            oa_type=oa_type,
            year_from=year_from,
            year_to=year_to,
            document_types=document_types,
            subject=subject,
            author=author,
            journal=journal,
            publisher=publisher,
        )

        if not results:
            st.info(
                "No matching records found. Confirm that the Neon database "
                "schema has been created and authorised records have been imported."
            )

        for item in results:
            with st.container(border=True):
                st.subheader(item.get("title") or "Untitled record")
                st.write(
                    f"{item.get('authors') or 'Author details unavailable'}"
                    f" · {item.get('publication_year') or 'Year unavailable'}"
                )
                st.caption(
                    f"{item.get('journal') or 'Journal unavailable'}"
                    f" | {item.get('publisher') or 'Publisher unavailable'}"
                )

                labels = []
                if item.get("scopus_indexed"):
                    labels.append("Scopus indexed")
                if item.get("wos_indexed"):
                    labels.append("Web of Science indexed")
                if item.get("oa_status"):
                    labels.append(f"OA: {item['oa_status']}")
                st.write(" · ".join(labels) or "Indexing / OA status not verified")

                doi = item.get("doi")
                if doi:
                    doi_url = doi if doi.startswith("http") else f"https://doi.org/{doi}"
                    st.markdown(f"[DOI / publisher page]({doi_url})")

                pdf_url = item.get("pdf_url")
                if pdf_url and item.get("pdf_url_verified"):
                    st.markdown(f"[📄 Open verified full-text PDF]({pdf_url})")

                st.caption(
                    "AUORR links to the publisher or another authorised source. "
                    "It does not download, upload, or host article PDFs."
                )

    except Exception as exc:
        st.error(f"Could not search the catalogue: {exc}")
        st.info(
            "Check that DATABASE_URL is set in Streamlit Secrets and that "
            "schema.sql has been executed in your Neon SQL Editor."
        )

st.divider()
st.subheader("About AUORR")
st.write(
    "Scopus and Web of Science labels must be based on authorised indexing "
    "records or verified exports. OpenAlex, Crossref and Unpaywall may enrich "
    "metadata or identify open-access locations, but do not prove Scopus or "
    "Web of Science indexing."
)
