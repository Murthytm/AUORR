import streamlit as st
from database import get_connection, test_connection, get_schema_status
from services.api_clients import test_scopus, test_wos, test_unpaywall

st.set_page_config(
    page_title="AUORR | Alliance University",
    page_icon="📚",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; padding-bottom: 3rem;}
    .auorr-subtitle {color: #6b7280; margin-top: -0.7rem; margin-bottom: 1.2rem;}
    .auorr-result {padding: 0.2rem 0;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📚 AUORR")
st.markdown(
    '<div class="auorr-subtitle">Alliance University Open Research Discovery</div>',
    unsafe_allow_html=True,
)
st.info(
    "Discover open-access research records verified against Scopus and/or Web of Science. "
    "AUORR stores article metadata and links to authorised full text; it does not host PDFs."
)

def search_articles(
    query="", indexing=None, oa_type=None, year_from=None, year_to=None,
    document_types=None, subject="", author="", journal="", publisher=""
):
    conditions = ["1=1"]
    params = []

    if query.strip():
        term = f"%{query.strip()}%"
        conditions.append(
            """(
                a.title ILIKE %s
                OR COALESCE(a.abstract, '') ILIKE %s
                OR COALESCE(a.doi, '') ILIKE %s
                OR COALESCE(a.subject, '') ILIKE %s
                OR COALESCE(a.journal, '') ILIKE %s
                OR COALESCE(a.publisher, '') ILIKE %s
                OR EXISTS (
                    SELECT 1
                    FROM article_authors aa
                    JOIN authors au ON au.id = aa.author_id
                    WHERE aa.article_id = a.id
                      AND au.display_name ILIKE %s
                )
            )"""
        )
        params.extend([term, term, term, term, term, term, term])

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
                SELECT 1 FROM article_authors aa
                JOIN authors au ON au.id = aa.author_id
                WHERE aa.article_id = a.id AND au.display_name ILIKE %s
            )
        """)
        params.append(f"%{author.strip()}%")
    if oa_type:
        conditions.append("LOWER(COALESCE(a.oa_status, '')) = ANY(%s)")
        params.append([value.lower() for value in oa_type])

    sql = f"""
        SELECT a.*,
            COALESCE((
                SELECT string_agg(au.display_name, ', ' ORDER BY aa.author_position)
                FROM article_authors aa
                JOIN authors au ON au.id = aa.author_id
                WHERE aa.article_id = a.id
            ), '') AS authors,
            EXISTS (
                SELECT 1 FROM article_indexing ix
                WHERE ix.article_id = a.id AND ix.database_name = 'Scopus'
            ) AS scopus_indexed,
            EXISTS (
                SELECT 1 FROM article_indexing ix
                WHERE ix.article_id = a.id AND ix.database_name = 'Web of Science'
            ) AS wos_indexed
        FROM articles a
        WHERE {" AND ".join(conditions)}
        ORDER BY a.publication_year DESC NULLS LAST, a.title
        LIMIT 200
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            records = cur.fetchall()

    if indexing:
        selected = set(indexing)
        if "Both" in selected:
            records = [r for r in records if r["scopus_indexed"] and r["wos_indexed"]]
        else:
            records = [
                r for r in records
                if (("Scopus" in selected and r["scopus_indexed"])
                    or ("Web of Science" in selected and r["wos_indexed"]))
            ]
    return records


def get_catalogue_stats():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE oa_status IS NOT NULL) AS oa_records,
                    COUNT(*) FILTER (WHERE pdf_url_verified AND pdf_url IS NOT NULL) AS verified_pdfs,
                    COUNT(*) FILTER (WHERE EXISTS (
                        SELECT 1 FROM article_indexing ix
                        WHERE ix.article_id=articles.id AND ix.database_name='Scopus'
                    )) AS scopus_records,
                    COUNT(*) FILTER (WHERE EXISTS (
                        SELECT 1 FROM article_indexing ix
                        WHERE ix.article_id=articles.id AND ix.database_name='Web of Science'
                    )) AS wos_records
                FROM articles
            """)
            return cur.fetchone()


discover_tab, audit_tab, admin_tab = st.tabs(
    ["🔎 Discover articles", "✔ Catalogue validation", "⚙ Administration"]
)

with discover_tab:
    st.subheader("Search the open-access catalogue")
    st.caption("Search across article titles, abstracts, DOIs, subjects, journals, publishers and author names. Leave the search box empty to browse all available records.")

    with st.form("auorr_search_form"):
        query = st.text_input(
            "Search",
            placeholder="e.g. artificial intelligence, climate change, 10.1016/...",
        )
        f1, f2, f3 = st.columns(3)
        with f1:
            indexing = st.multiselect(
                "Indexing source",
                ["Scopus", "Web of Science", "Both"],
                help="Choose Both to show records verified in both databases.",
            )
            oa_type = st.multiselect(
                "Open-access route",
                ["Gold", "Hybrid", "Green", "Bronze", "Diamond"],
            )
        with f2:
            year_from, year_to = st.slider(
                "Publication year",
                min_value=2000,
                max_value=2026,
                value=(2020, 2026),
            )
            document_types = st.multiselect(
                "Document type",
                ["Article", "Review", "Conference Paper", "Book Chapter"],
            )
        with f3:
            author = st.text_input("Author name")
            journal = st.text_input("Journal title")
            publisher = st.text_input("Publisher")
        subject = st.text_input("Subject / research area")
        submitted = st.form_submit_button("Search catalogue", type="primary")

    if submitted:
        try:
            with st.spinner("Searching the AUORR catalogue…"):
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
            st.session_state["auorr_search_results"] = results
            st.session_state["auorr_search_query"] = query
        except Exception as exc:
            st.error(f"Search failed: {exc}")
            st.info("Check the Neon database connection and confirm that the schema is available.")

    if "auorr_search_results" in st.session_state:
        results = st.session_state["auorr_search_results"]
        st.divider()
        st.subheader("Search results")
        st.write(f"**{len(results)}** record(s) found (maximum 200 shown).")
        if not results:
            st.warning("No matching records found. Try broader keywords or remove some filters.")
        for number, item in enumerate(results, start=1):
            with st.container(border=True):
                st.markdown(f"**{number}. {item.get('title') or 'Title unavailable'}**")
                st.write(
                    f"{item.get('authors') or 'Author details unavailable'}"
                    f" · {item.get('publication_year') or 'Year unavailable'}"
                )
                st.caption(
                    f"{item.get('journal') or 'Journal not supplied'}"
                    f" · {item.get('publisher') or 'Publisher not supplied'}"
                )
                badges = []
                if item.get("scopus_indexed"):
                    badges.append("Scopus verified")
                if item.get("wos_indexed"):
                    badges.append("Web of Science verified")
                if item.get("oa_status"):
                    badges.append(f"Open access: {item['oa_status']}")
                if badges:
                    st.success(" | ".join(badges))
                else:
                    st.warning("Indexing or open-access evidence is incomplete.")

                doi = item.get("doi")
                pdf_url = item.get("pdf_url")
                landing_url = item.get("landing_page_url")
                link_cols = st.columns(3)
                if doi:
                    doi_url = doi if doi.startswith("http") else f"https://doi.org/{doi}"
                    link_cols[0].markdown(f"[🔗 DOI / Publisher page]({doi_url})")
                if pdf_url and item.get("pdf_url_verified"):
                    link_cols[1].markdown(f"[📄 Open verified PDF]({pdf_url})")
                elif landing_url:
                    link_cols[1].markdown(f"[🌐 Open OA full-text page]({landing_url})")
                else:
                    link_cols[1].caption("No verified full-text link")
                with st.expander("View article metadata"):
                    st.write("**Abstract**")
                    st.write(item.get("abstract") or "Abstract not available.")
                    st.write(f"**Document type:** {item.get('document_type') or 'Not supplied'}")
                    st.write(f"**Subject:** {item.get('subject') or 'Not supplied'}")
                    st.write(f"**OA licence:** {item.get('oa_license') or 'Not supplied'}")
                    st.write(f"**DOI:** {doi or 'Not available'}")
                    st.write(
                        "**PDF link status:** "
                        + ("Verified direct PDF URL" if item.get("pdf_url_verified") else "Not verified")
                    )
        st.caption("AUORR links to authorised publisher or repository sources. Article PDFs are not stored on AUORR.")

with audit_tab:
    st.subheader("Catalogue overview")
    if st.button("Refresh catalogue summary", key="refresh_catalogue_summary"):
        try:
            st.session_state["auorr_stats"] = get_catalogue_stats()
        except Exception as exc:
            st.error(f"Could not read catalogue statistics: {exc}")

    if "auorr_stats" in st.session_state:
        stats = st.session_state["auorr_stats"]
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total articles", stats["total"])
        m2.metric("OA records", stats["oa_records"])
        m3.metric("Scopus", stats["scopus_records"])
        m4.metric("Web of Science", stats["wos_records"])
        m5.metric("Verified PDFs", stats["verified_pdfs"])
    else:
        st.info("Select **Refresh catalogue summary** to load the latest counts.")

    st.divider()
    st.subheader("Article-level validation")
    audit_term = st.text_input(
        "Filter by title or DOI",
        key="article_audit_term",
        placeholder="Leave blank to list all records",
    )
    if st.button("Load validation records", key="load_article_audit"):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT a.id, a.title, a.doi, a.publication_year, a.journal,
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
                    """, (audit_term.strip(), f"%{audit_term.strip()}%", f"%{audit_term.strip()}%"))
                    rows = cur.fetchall()
                    cur.execute("""
                        SELECT COUNT(*) AS duplicate_doi_groups FROM (
                            SELECT lower(trim(doi)) AS normalized_doi
                            FROM articles WHERE doi IS NOT NULL AND trim(doi) <> ''
                            GROUP BY lower(trim(doi)) HAVING COUNT(*) > 1
                        ) d
                    """)
                    duplicate_dois = cur.fetchone()["duplicate_doi_groups"]
                    cur.execute("""
                        SELECT database_name, COUNT(DISTINCT article_id) AS articles,
                               COUNT(*) AS evidence_rows
                        FROM article_indexing GROUP BY database_name ORDER BY database_name
                    """)
                    source_counts = cur.fetchall()
            st.session_state["auorr_article_audit"] = rows
            st.session_state["auorr_duplicate_dois"] = duplicate_dois
            st.session_state["auorr_source_counts"] = source_counts
        except Exception as exc:
            st.error(f"Validation report failed: {exc}")

    if "auorr_article_audit" in st.session_state:
        st.metric("Records displayed", len(st.session_state["auorr_article_audit"]))
        st.metric("Duplicate normalised DOI groups", st.session_state.get("auorr_duplicate_dois", "Not checked"))
        st.write("**Indexing evidence summary**")
        st.dataframe(st.session_state.get("auorr_source_counts", []), use_container_width=True)
        for article in st.session_state["auorr_article_audit"]:
            with st.container(border=True):
                st.markdown(f"**{article['title']}**")
                st.caption(f"DOI: {article.get('doi') or 'Missing'} · Year: {article.get('publication_year') or 'Unknown'}")
                st.write(f"Authors: {article.get('authors') or 'Not supplied'}")
                st.write(f"Journal: {article.get('journal') or 'Not supplied'}")
                st.write(f"Indexing evidence: {article.get('indexing_sources') or 'No indexing row'}")
                st.write(f"OA status: {article.get('oa_status') or 'Not recorded'} · Licence: {article.get('oa_license') or 'Not supplied'}")
                st.caption(f"Indexing rows: {article.get('indexing_rows')} · OA locations: {article.get('oa_location_rows')}")
                if article.get("landing_page_url"):
                    st.markdown(f"[Open OA landing page]({article['landing_page_url']})")
                if article.get("pdf_url") and article.get("pdf_url_verified"):
                    st.markdown(f"[📄 Open verified PDF]({article['pdf_url']})")
                elif article.get("pdf_url"):
                    st.caption("PDF URL recorded but not verified as a direct PDF.")
                else:
                    st.caption("No direct PDF URL recorded.")

with admin_tab:
    st.subheader("Administration and system checks")
    with st.expander("Neon database connection", expanded=False):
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
                    st.error("Missing tables: " + ", ".join(schema["missing"]))
                else:
                    st.success("All six required AUORR tables are present.")
            except Exception as exc:
                st.error(f"Database test failed: {exc}")

    with st.expander("API connectivity checks", expanded=False):
        st.caption("These checks request a small metadata sample. They do not import records or download PDFs.")
        c1, c2, c3 = st.columns(3)
        if c1.button("Test Scopus API"):
            try:
                st.success("Scopus API connection successful.")
                st.json(test_scopus())
            except Exception as exc:
                st.error(str(exc))
        if c2.button("Test Web of Science API"):
            try:
                st.success("Web of Science API connection successful.")
                st.json(test_wos())
            except Exception as exc:
                st.error(str(exc))
        if c3.button("Test Unpaywall"):
            try:
                st.success("Unpaywall API connection successful.")
                st.json(test_unpaywall())
            except Exception as exc:
                st.error(str(exc))

    with st.expander("2025 indexing pilot – maximum 25 records per database", expanded=False):
        st.warning(
            "This is a limited pilot. It searches both indexes, checks DOI records with Unpaywall, "
            "and saves metadata for records with an OA location. It does not download or host PDFs."
        )
        confirm_pilot = st.checkbox(
            "I understand this will write eligible 2025 article metadata into Neon.",
            key="confirm_2025_pilot",
        )
        if st.button("Run 2025 pilot (up to 25 per database)", disabled=not confirm_pilot):
            try:
                from services.ingest import run_pilot
                with st.spinner("Searching indexes and checking OA locations…"):
                    pilot_result = run_pilot(year=2025, limit=25)
                st.session_state["auorr_pilot_result"] = pilot_result
            except Exception as exc:
                st.error(f"Pilot could not start: {exc}")
        if "auorr_pilot_result" in st.session_state:
            st.json(st.session_state["auorr_pilot_result"])

st.divider()
st.caption(
    "Alliance University · AUORR | Indexing labels are based on authorised Scopus / Web of Science records. "
    "Unpaywall identifies OA locations but does not independently establish database indexing."
)
