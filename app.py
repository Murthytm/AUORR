import streamlit as st
import base64
from pathlib import Path
from database import get_connection, test_connection, get_schema_status
from services.api_clients import test_scopus, test_wos, test_unpaywall

st.set_page_config(page_title="AUORR | Alliance University", page_icon="📚", layout="wide")

# Branding images are stored in the repository under /assets.
ASSET_DIR = Path(__file__).parent / "assets"
def asset_data_uri(filename, mime):
    path = ASSET_DIR / filename
    if not path.exists():
        return ""
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")

AU_LOGO_URI = asset_data_uri("alliance-university-naac-logo.png", "image/png")
AU_BACKGROUND_URI = asset_data_uri("alliance-campus-background.jpg", "image/jpeg")


st.markdown("""
<style>
:root {--au-maroon:#74172b;--au-deep:#4d0d1b;--au-gold:#c9a45c;--au-ink:#202735;--au-muted:#687386;}
.block-container {max-width:100%!important;width:100%!important;padding:0 3.2vw 2.5rem!important;}
#MainMenu,footer {visibility:hidden;}
header[data-testid="stHeader"] {background:transparent;}
div[data-testid="stAppViewContainer"] {
 background:#f4f5f7;
 background-image:none;
}
div[data-testid="stMain"] {background:transparent;}
.au-topline {height:6px;background:var(--au-gold);margin:0 -3.2vw;}
.au-header {background:linear-gradient(110deg,rgba(77,13,27,.98),rgba(116,23,43,.97));color:#fff;padding:22px 3.2vw 20px;margin:0 -3.2vw 26px;box-shadow:0 5px 20px rgba(45,10,20,.2);}
.au-brandrow {display:flex;align-items:center;gap:16px;}
.au-logo {width:56px;height:56px;border:1px solid rgba(255,255,255,.5);border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:29px;background:rgba(255,255,255,.1);}
.au-brand {font-size:31px;font-weight:800;letter-spacing:.5px;line-height:1.1;}
.au-sub {font-size:13px;opacity:.92;margin-top:6px;letter-spacing:.2px;}
.au-headerline {height:1px;background:rgba(255,255,255,.24);margin:16px 0 11px;}
.au-nav {font-size:12px;letter-spacing:1.3px;text-transform:uppercase;opacity:.95;}
.au-hero {display:flex;align-items:center;justify-content:space-between;gap:28px;text-align:left;padding:clamp(24px,4vw,52px);min-height:330px;background:linear-gradient(110deg,#fff 0%,#fffaf8 65%,#f7eef0 100%);border:1px solid #eee5e6;border-radius:18px;margin:10px auto 18px;max-width:1500px;box-shadow:0 10px 30px rgba(25,30,40,.07);overflow:hidden;}
.au-hero-copy {flex:1;min-width:0;max-width:760px;}
.au-hero h1 {font-size:clamp(32px,3.7vw,52px);color:var(--au-maroon);font-weight:850;margin:0 0 12px;line-height:1.12;}
.au-hero p {font-size:clamp(15px,1.35vw,18px);color:#343b49;margin:0;max-width:690px;font-weight:500;line-height:1.6;}
.au-hero-art {width:min(31%,330px);max-height:310px;object-fit:contain;filter:drop-shadow(0 12px 18px rgba(74,20,35,.12));}
.au-searchpanel {background:#fff;border:1px solid #e9e5e6;border-radius:16px;padding:clamp(18px,2.5vw,30px);box-shadow:0 10px 28px rgba(31,25,25,.07);margin:0 auto 24px;max-width:1120px;}
.au-wizard-label {font-size:12px;letter-spacing:1.1px;text-transform:uppercase;color:#8a5360;font-weight:750;margin-bottom:8px;}
.au-trustrow {display:flex;justify-content:center;gap:30px;flex-wrap:wrap;color:#5e3440;font-size:13px;margin:18px auto 4px;}
@media(max-width:760px){.au-hero{display:block;text-align:center;min-height:0;padding:26px 18px}.au-hero-art{width:190px;max-height:190px;margin:18px auto 0}.au-hero-copy{margin:auto}.au-trustrow{gap:12px}}
div[data-testid="stForm"] {border:0;padding:0;}
.stButton>button[kind="primary"],button[kind="primary"] {background:var(--au-maroon);border-color:var(--au-maroon);color:white;border-radius:9px;font-weight:700;min-height:46px;}
.stButton>button[kind="primary"]:hover {background:var(--au-deep);border-color:var(--au-deep);}
div[data-testid="stTextInput"] input {border-radius:9px;min-height:46px;background:#fff;}
div[data-testid="stExpander"] {border:1px solid #e4e7ec;border-radius:11px;background:rgba(255,255,255,.94);}
.au-section-title {font-size:25px;color:var(--au-maroon);font-weight:800;margin:10px 0 4px;}
.au-result-count {background:rgba(255,255,255,.94);border-left:4px solid var(--au-gold);padding:13px 17px;border-radius:7px;margin:12px 0 18px;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-color:#e5e7eb!important;border-radius:13px!important;background:rgba(255,255,255,.94);}
.result-title {font-size:19px;font-weight:750;color:var(--au-maroon);}
.au-footer {background:linear-gradient(110deg,rgba(77,13,27,.98),rgba(116,23,43,.97));border-top:4px solid var(--au-gold);padding:22px 3vw;border-radius:8px;color:#fff;font-size:13px;margin:40px -3.2vw 0;line-height:1.75;}
.au-footer strong {color:#fff;}
@media(max-width:700px){.block-container{padding-left:1rem!important;padding-right:1rem!important}.au-header{margin-left:-1rem;margin-right:-1rem;padding:20px}.au-brand{font-size:24px}.au-hero{padding-top:40px;min-height:auto}.au-hero h1{font-size:30px}.au-footer{margin-left:-1rem;margin-right:-1rem}}
</style>
""".replace("__AU_BG__", AU_BACKGROUND_URI), unsafe_allow_html=True)


def search_articles(query="", indexing=None, oa_type=None, year_from=None, year_to=None,
                    document_types=None, subject="", author="", journal="", publisher=""):
    conditions = ["1=1"]
    params = []
    if query.strip():
        term = f"%{query.strip()}%"
        conditions.append("""(
            a.title ILIKE %s OR COALESCE(a.abstract,'') ILIKE %s
            OR COALESCE(a.doi,'') ILIKE %s OR COALESCE(a.subject,'') ILIKE %s
            OR COALESCE(a.journal,'') ILIKE %s OR COALESCE(a.publisher,'') ILIKE %s
            OR COALESCE(a.document_type,'') ILIKE %s OR COALESCE(a.oa_status,'') ILIKE %s
            OR COALESCE(a.oa_license,'') ILIKE %s OR COALESCE(a.landing_page_url,'') ILIKE %s
            OR COALESCE(a.pdf_url,'') ILIKE %s
            OR EXISTS (SELECT 1 FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                       WHERE aa.article_id=a.id AND (au.display_name ILIKE %s OR COALESCE(au.orcid,'') ILIKE %s))
            OR EXISTS (SELECT 1 FROM article_indexing ix WHERE ix.article_id=a.id
                       AND (ix.database_name ILIKE %s OR COALESCE(ix.source_record_id,'') ILIKE %s
                            OR ix.verification_source ILIKE %s))
            OR EXISTS (SELECT 1 FROM oa_locations ol WHERE ol.article_id=a.id
                       AND (COALESCE(ol.host_type,'') ILIKE %s OR COALESCE(ol.version,'') ILIKE %s
                            OR COALESCE(ol.license,'') ILIKE %s OR ol.url ILIKE %s
                            OR COALESCE(ol.evidence_source,'') ILIKE %s))
        )""")
        params.extend([term] * 21)
    for value, column in [(subject,"subject"),(journal,"journal"),(publisher,"publisher")]:
        if value.strip():
            conditions.append(f"COALESCE(a.{column},'') ILIKE %s")
            params.append(f"%{value.strip()}%")
    if author.strip():
        conditions.append("""EXISTS (SELECT 1 FROM article_authors aa
            JOIN authors au ON au.id=aa.author_id
            WHERE aa.article_id=a.id AND au.display_name ILIKE %s)""")
        params.append(f"%{author.strip()}%")
    if year_from is not None:
        conditions.append("(a.publication_year IS NULL OR a.publication_year >= %s)")
        params.append(year_from)
    if year_to is not None:
        conditions.append("(a.publication_year IS NULL OR a.publication_year <= %s)")
        params.append(year_to)
    if document_types:
        conditions.append("a.document_type = ANY(%s)")
        params.append(document_types)
    if oa_type:
        conditions.append("LOWER(COALESCE(a.oa_status,'')) = ANY(%s)")
        params.append([v.lower() for v in oa_type])

    sql = f"""
        SELECT a.*,
          COALESCE((SELECT string_agg(au.display_name, ', ' ORDER BY aa.author_position)
                    FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                    WHERE aa.article_id=a.id),'') AS authors,
          COALESCE((SELECT string_agg(DISTINCT au.orcid, ', ')
                    FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                    WHERE aa.article_id=a.id AND au.orcid IS NOT NULL),'') AS author_orcids,
          COALESCE((SELECT string_agg(DISTINCT ix.database_name, ', ')
                    FROM article_indexing ix WHERE ix.article_id=a.id),'') AS indexing_sources,
          COALESCE((SELECT string_agg(DISTINCT ix.verification_source, ', ')
                    FROM article_indexing ix WHERE ix.article_id=a.id),'') AS indexing_evidence,
          COALESCE((SELECT string_agg(DISTINCT ix.source_record_id, ', ')
                    FROM article_indexing ix WHERE ix.article_id=a.id AND ix.source_record_id IS NOT NULL),'') AS source_record_ids,
          COALESCE((SELECT string_agg(DISTINCT ol.host_type, ', ')
                    FROM oa_locations ol WHERE ol.article_id=a.id AND ol.host_type IS NOT NULL),'') AS oa_hosts,
          COALESCE((SELECT string_agg(DISTINCT ol.version, ', ')
                    FROM oa_locations ol WHERE ol.article_id=a.id AND ol.version IS NOT NULL),'') AS oa_versions,
          COALESCE((SELECT string_agg(DISTINCT ol.license, ', ')
                    FROM oa_locations ol WHERE ol.article_id=a.id AND ol.license IS NOT NULL),'') AS location_licenses,
          EXISTS(SELECT 1 FROM article_indexing ix WHERE ix.article_id=a.id AND ix.database_name='Scopus') AS scopus_indexed,
          EXISTS(SELECT 1 FROM article_indexing ix WHERE ix.article_id=a.id AND ix.database_name='Web of Science') AS wos_indexed
        FROM articles a WHERE {" AND ".join(conditions)}
        ORDER BY a.publication_year DESC NULLS LAST, a.title LIMIT 500
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def get_catalogue_stats():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT COUNT(*) AS total,
                  COUNT(*) FILTER (WHERE oa_status IS NOT NULL) AS oa_records,
                  COUNT(*) FILTER (WHERE pdf_url_verified AND pdf_url IS NOT NULL) AS verified_pdfs,
                  COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM article_indexing ix
                    WHERE ix.article_id=articles.id AND ix.database_name='Scopus')) AS scopus_records,
                  COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM article_indexing ix
                    WHERE ix.article_id=articles.id AND ix.database_name='Web of Science')) AS wos_records
                FROM articles
            """)
            return cur.fetchone()


def render_header():
    logo_html = (
        f'<img src="{AU_LOGO_URI}" alt="Alliance University NAAC A+ logo" '
        'style="display:block;width:100%;max-width:1050px;max-height:132px;object-fit:contain;margin:auto;">'
        if AU_LOGO_URI else
        '<div style="color:#74172b;font-size:26px;font-weight:800;text-align:center;">ALLIANCE UNIVERSITY · NAAC A+</div>'
    )
    st.markdown(f"""
      <div class="au-topline"></div>
      <div class="au-header">
        <div style="width:100%;background:#fff;border-radius:12px;padding:8px 18px;box-shadow:0 2px 12px rgba(0,0,0,.12);">
          {logo_html}
        </div>
        <div style="text-align:center;padding:20px 8px 4px;">
          <div class="au-brand">Open Access Scholar Research Publications</div>
          <div class="au-sub">ALLIANCE UNIVERSITY · CENTRAL LIBRARY</div>
        </div>
        <div class="au-headerline"></div>
        <div class="au-nav">CENTRAL LIBRARY&nbsp;&nbsp; | &nbsp;&nbsp;SCHOLARLY DISCOVERY&nbsp;&nbsp; | &nbsp;&nbsp;OPEN ACCESS RESEARCH</div>
      </div>
    """, unsafe_allow_html=True)


def render_footer():
    st.markdown("""
      <div class="au-footer">
        <b>Alliance University · Central Library</b><br>
        AUORR – Alliance University Open Research Discovery<br>
        Discover scholarly literature through verified indexing records and legally available open-access links.
        AUORR stores bibliographic metadata only; article PDFs remain on their original publisher or repository platforms.
      </div>
    """, unsafe_allow_html=True)


def admin_login():
    st.title("AUORR Administration")
    st.caption("Restricted area for authorised library administrators.")
    expected = st.secrets.get("AUORR_ADMIN_PASSWORD", "")
    if not expected:
        st.error("Admin access is not configured. Add AUORR_ADMIN_PASSWORD in Streamlit App settings → Secrets.")
        return False
    with st.form("admin_login_form"):
        password = st.text_input("Administrator password", type="password")
        login = st.form_submit_button("Sign in", type="primary")
    if login:
        if password and password == expected:
            st.session_state["auorr_admin_authenticated"] = True
            st.success("Administrator access granted.")
        else:
            st.error("Incorrect administrator password.")
    return st.session_state.get("auorr_admin_authenticated", False)


def render_admin():
    st.title("Administration dashboard")
    st.caption("Private management interface · authorised personnel only")
    if st.button("Sign out", key="admin_signout"):
        st.session_state["auorr_admin_authenticated"] = False
        st.rerun()
    tabs = st.tabs(["Dashboard & validation", "Database", "API checks", "Indexing pilot"])
    with tabs[0]:
        if st.button("Refresh catalogue statistics"):
            try:
                st.session_state["admin_stats"] = get_catalogue_stats()
            except Exception as exc:
                st.error(f"Could not load statistics: {exc}")
        if "admin_stats" in st.session_state:
            s = st.session_state["admin_stats"]
            cols = st.columns(5)
            for col, label, key in zip(cols, ["Articles","OA records","Scopus","Web of Science","Verified PDFs"],
                                       ["total","oa_records","scopus_records","wos_records","verified_pdfs"]):
                col.metric(label, s[key])
        if st.button("Run read-only article validation"):
            try:
                with get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("""
                          SELECT a.title,a.doi,a.publication_year,a.journal,a.oa_status,a.oa_license,
                            a.pdf_url,a.pdf_url_verified,
                            COALESCE((SELECT string_agg(DISTINCT ix.database_name, ', ')
                              FROM article_indexing ix WHERE ix.article_id=a.id),'') AS sources,
                            COALESCE((SELECT string_agg(DISTINCT au.display_name, ', ')
                              FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                              WHERE aa.article_id=a.id),'') AS authors
                          FROM articles a ORDER BY a.publication_year DESC NULLS LAST,a.title LIMIT 500
                        """)
                        st.session_state["admin_validation_rows"] = cur.fetchall()
                        cur.execute("""SELECT database_name,COUNT(DISTINCT article_id) AS articles,COUNT(*) AS evidence_rows
                                       FROM article_indexing GROUP BY database_name ORDER BY database_name""")
                        st.session_state["admin_source_counts"] = cur.fetchall()
                st.success("Read-only validation completed.")
            except Exception as exc:
                st.error(f"Validation failed: {exc}")
        if "admin_validation_rows" in st.session_state:
            st.write("Indexing evidence summary")
            st.dataframe(st.session_state.get("admin_source_counts", []), use_container_width=True)
            st.dataframe(st.session_state["admin_validation_rows"], use_container_width=True)
    with tabs[1]:
        if st.button("Test Neon database"):
            try:
                status, schema = test_connection(), get_schema_status()
                st.success("Neon connection successful.")
                st.json({"database":status["database_name"],"server_time":str(status["server_time"]),
                         "existing_tables":schema["existing"],"missing_tables":schema["missing"]})
            except Exception as exc:
                st.error(f"Database check failed: {exc}")
    with tabs[2]:
        c1,c2,c3 = st.columns(3)
        if c1.button("Test Scopus"):
            try: st.json(test_scopus())
            except Exception as exc: st.error(str(exc))
        if c2.button("Test Web of Science"):
            try: st.json(test_wos())
            except Exception as exc: st.error(str(exc))
        if c3.button("Test Unpaywall"):
            try: st.json(test_unpaywall())
            except Exception as exc: st.error(str(exc))
    with tabs[3]:
        st.warning("Pilot operation writes eligible article metadata to Neon. It does not download or store PDF files.")
        year = st.number_input("Publication year", min_value=2000, max_value=2026, value=2025)
        limit = st.number_input("Maximum records per database", min_value=1, max_value=25, value=25)
        confirm = st.checkbox("I authorise this metadata indexing operation.")
        if st.button("Run indexing pilot", disabled=not confirm):
            try:
                from services.ingest import run_pilot
                with st.spinner("Checking Scopus, Web of Science and OA locations..."):
                    st.json(run_pilot(year=int(year), limit=int(limit)))
            except Exception as exc:
                st.error(f"Indexing pilot failed: {exc}")


# Separate public search, results and administrator views.
view = st.query_params.get("view", "home")
render_header()

if view == "admin":
    if st.session_state.get("auorr_admin_authenticated"):
        render_admin()
    elif admin_login():
        st.rerun()
    render_footer()
    st.stop()

if view == "results":
    if "public_search_records" not in st.session_state:
        st.warning("Please start by searching the catalogue.")
        if st.button("Back to search", type="primary"):
            st.query_params["view"] = "home"
            st.rerun()
        render_footer()
        st.stop()

    st.markdown("<div class='au-section-title'>Search results</div>", unsafe_allow_html=True)
    st.caption("Refine your search using the filters in the left panel.")
    if st.button("← Back to search", key="back_to_search"):
        st.query_params["view"] = "home"
        st.rerun()

    all_records = st.session_state["public_search_records"]
    left, main = st.columns([1, 3.2], gap="large")
    with left:
        st.markdown("### Refine results")
        st.caption("Select filters to narrow the retrieved records.")
        def facet_values(field):
            return sorted({str(row.get(field)).strip() for row in all_records
                           if row.get(field) is not None and str(row.get(field)).strip()}, key=str.casefold)
        index_filter = st.multiselect("Indexing database", ["Scopus", "Web of Science", "Both"], key="result_index_filter")
        oa_filter = st.multiselect("Open-access status", facet_values("oa_status"), key="result_oa_filter")
        license_filter = st.multiselect("OA licence", facet_values("oa_license") + [x for x in facet_values("location_licenses") if x not in facet_values("oa_license")], key="result_license_filter")
        year_filter = st.multiselect("Publication year", sorted({r["publication_year"] for r in all_records if r.get("publication_year")}, reverse=True), key="result_year_filter")
        type_filter = st.multiselect("Document type", facet_values("document_type"), key="result_type_filter")
        subject_filter = st.multiselect("Subject", facet_values("subject"), key="result_subject_filter")
        journal_filter = st.multiselect("Journal", facet_values("journal"), key="result_journal_filter")
        publisher_filter = st.multiselect("Publisher", facet_values("publisher"), key="result_publisher_filter")
        author_filter = st.text_input("Author name contains", key="result_author_filter")
        host_filter = st.multiselect("Open-access host", facet_values("oa_hosts"), key="result_host_filter")
        version_filter = st.multiselect("Open-access version", facet_values("oa_versions"), key="result_version_filter")
        pdf_filter = st.selectbox("PDF availability", ["All records", "Verified PDF available", "No verified PDF"], key="result_pdf_filter")
        if st.button("Clear filters", key="clear_result_filters"):
            for key in ["result_index_filter","result_oa_filter","result_license_filter","result_year_filter","result_type_filter",
                        "result_subject_filter","result_author_filter","result_journal_filter","result_publisher_filter",
                        "result_host_filter","result_version_filter","result_pdf_filter"]:
                st.session_state.pop(key, None)
            st.rerun()

    filtered = []
    for item in all_records:
        if index_filter:
            if "Both" in index_filter:
                if not (item.get("scopus_indexed") and item.get("wos_indexed")):
                    continue
            elif not (("Scopus" in index_filter and item.get("scopus_indexed")) or
                      ("Web of Science" in index_filter and item.get("wos_indexed"))):
                continue
        if oa_filter and str(item.get("oa_status") or "").strip() not in oa_filter:
            continue
        available_licenses = {x.strip() for x in (str(item.get("oa_license") or "") + "," + str(item.get("location_licenses") or "")).split(",") if x.strip()}
        if license_filter and not available_licenses.intersection(license_filter):
            continue
        if year_filter and item.get("publication_year") not in year_filter:
            continue
        if type_filter and item.get("document_type") not in type_filter:
            continue
        if subject_filter and item.get("subject") not in subject_filter:
            continue
        if journal_filter and item.get("journal") not in journal_filter:
            continue
        if publisher_filter and item.get("publisher") not in publisher_filter:
            continue
        if author_filter and author_filter.lower() not in (item.get("authors") or "").lower():
            continue
        if host_filter and not {x.strip() for x in (item.get("oa_hosts") or "").split(",") if x.strip()}.intersection(host_filter):
            continue
        if version_filter and not {x.strip() for x in (item.get("oa_versions") or "").split(",") if x.strip()}.intersection(version_filter):
            continue
        has_pdf = bool(item.get("pdf_url") and item.get("pdf_url_verified"))
        if pdf_filter == "Verified PDF available" and not has_pdf:
            continue
        if pdf_filter == "No verified PDF" and has_pdf:
            continue
        filtered.append(item)

    with main:
        st.markdown(
            f"<div class='au-result-count'><b>{len(filtered)} results</b> from {len(all_records)} retrieved records</div>",
            unsafe_allow_html=True
        )
        if not filtered:
            st.info("No records match the selected filters. Clear filters or broaden your search.")
        for number, item in enumerate(filtered, 1):
            with st.container(border=True):
                st.markdown(f"<div class='result-title'>{number}. {item.get('title') or 'Title unavailable'}</div>", unsafe_allow_html=True)
                st.write(f"{item.get('authors') or 'Author details unavailable'} · {item.get('publication_year') or 'Year unavailable'}")
                st.caption(f"{item.get('journal') or 'Journal not supplied'} · {item.get('publisher') or 'Publisher not supplied'}")
                badges = []
                if item.get("scopus_indexed"):
                    badges.append("Scopus indexed")
                if item.get("wos_indexed"):
                    badges.append("Web of Science indexed")
                if item.get("oa_status"):
                    badges.append(f"Open access: {item['oa_status']}")
                if badges:
                    st.success(" · ".join(badges))
                link_cols = st.columns(3)
                doi = item.get("doi")
                if doi:
                    doi_url = doi if doi.startswith("http") else f"https://doi.org/{doi}"
                    link_cols[0].markdown(f"[DOI / Publisher page]({doi_url})")
                if item.get("pdf_url") and item.get("pdf_url_verified"):
                    link_cols[1].markdown(f"[📄 Open verified PDF]({item['pdf_url']})")
                elif item.get("landing_page_url"):
                    link_cols[1].markdown(f"[Open OA full-text page]({item['landing_page_url']})")
                else:
                    link_cols[1].caption("No verified PDF link")
                with st.expander("Article details"):
                    st.write("**Abstract**")
                    st.write(item.get("abstract") or "Abstract not available.")
                    st.write(f"**Document type:** {item.get('document_type') or 'Not supplied'}")
                    st.write(f"**Subject:** {item.get('subject') or 'Not supplied'}")
                    st.write(f"**OA licence:** {item.get('oa_license') or 'Not supplied'}")
                    st.write(f"**OA location licence(s):** {item.get('location_licenses') or 'Not supplied'}")
                    st.write(f"**OA host(s):** {item.get('oa_hosts') or 'Not supplied'}")
                    st.write(f"**OA version(s):** {item.get('oa_versions') or 'Not supplied'}")
                    st.write(f"**Author ORCID(s):** {item.get('author_orcids') or 'Not supplied'}")
                    st.write(f"**Indexing sources:** {item.get('indexing_sources') or 'Not supplied'}")
                    st.write(f"**Index verification evidence:** {item.get('indexing_evidence') or 'Not supplied'}")
                    st.write(f"**Source record ID(s):** {item.get('source_record_ids') or 'Not supplied'}")
                    st.write(f"**Landing page:** {item.get('landing_page_url') or 'Not supplied'}")
                    st.write(f"**PDF URL verified:** {'Yes' if item.get('pdf_url') and item.get('pdf_url_verified') else 'No'}")
                    st.write(f"**DOI:** {doi or 'Not available'}")
    render_footer()
    st.stop()

# Homepage: minimal discovery landing page with a guided search wizard.
illustration_path = ASSET_DIR / "auorr_search_illustration.jpg.b64"
illustration_uri = ""
if illustration_path.exists():
    illustration_uri = "data:image/jpeg;base64," + illustration_path.read_text(encoding="utf-8").strip()
art_html = f'<img class="au-hero-art" src="{illustration_uri}" alt="AI-generated research assistant illustration">' if illustration_uri else ""
st.markdown(f"""
<div class="au-hero">
  <div class="au-hero-copy">
    <div class="au-wizard-label">ALLIANCE UNIVERSITY · CENTRAL LIBRARY</div>
    <h1>Discover. Explore. Access.</h1>
    <p>Search scholarly research publications indexed in Scopus and Web of Science, and follow verified links to legally available open-access full text.</p>
  </div>
  {art_html}
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="au-searchpanel">', unsafe_allow_html=True)
st.markdown("<div class='au-wizard-label'>START YOUR RESEARCH DISCOVERY</div>", unsafe_allow_html=True)
with st.form("public_discovery_form"):
    search_mode = st.radio("Search mode", ["Simple search", "Advanced search"], horizontal=True, label_visibility="collapsed")
    qcol, bcol = st.columns([5, 1])
    with qcol:
        query = st.text_input("Search articles", placeholder="Enter a title, keyword, author, DOI or journal...")
    with bcol:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        submitted = st.form_submit_button("Search catalogue →", type="primary", use_container_width=True)
    adv_author = adv_subject = adv_journal = adv_publisher = adv_doi = ""
    adv_document_types = []
    adv_year = (2000, 2026)
    if search_mode == "Advanced search":
        st.divider()
        st.markdown("**Advanced search wizard · refine your query before searching**")
        step1, step2, step3 = st.columns(3)
        step1.caption("1 · PEOPLE")
        step2.caption("2 · PUBLICATION")
        step3.caption("3 · LIMITS")
        ac1, ac2, ac3 = st.columns(3)
        with ac1:
            adv_author = st.text_input("Author")
            adv_subject = st.text_input("Subject / research area")
        with ac2:
            adv_journal = st.text_input("Journal title")
            adv_publisher = st.text_input("Publisher")
            adv_doi = st.text_input("DOI")
        with ac3:
            adv_document_types = st.multiselect("Document type", ["Article", "Review", "Conference Paper", "Book Chapter"])
            adv_year = st.slider("Publication year", 2000, 2026, (2020, 2026))
st.markdown("</div>", unsafe_allow_html=True)
st.markdown("<div class='au-trustrow'><span>✓ Verified indexing evidence</span><span>↗ Legal open-access links</span><span>⌕ Metadata-based discovery</span></div>", unsafe_allow_html=True)

if submitted:
    try:
        with st.spinner("Searching the AUORR catalogue..."):
            search_term = query.strip() or adv_doi.strip()
            records = search_articles(
                query=search_term, author=adv_author, subject=adv_subject,
                journal=adv_journal, publisher=adv_publisher,
                document_types=adv_document_types,
                year_from=adv_year[0], year_to=adv_year[1]
            )
        st.session_state["public_search_records"] = records
        st.session_state["public_search_query"] = query or adv_doi
        st.session_state["public_search_filters"] = {
            "author": adv_author, "subject": adv_subject, "journal": adv_journal,
            "publisher": adv_publisher, "doi": adv_doi,
            "document_types": adv_document_types, "year": adv_year
        }
        for key in ["result_index_filter","result_oa_filter","result_year_filter","result_type_filter",
                    "result_author_filter","result_journal_filter","result_publisher_filter"]:
            st.session_state.pop(key, None)
        st.query_params["view"] = "results"
        st.rerun()
    except Exception as exc:
        st.error(f"Search failed: {exc}")
        st.info("Please check the database connection or contact the library administrator.")

render_footer()
st.markdown("<div style='text-align:center;font-size:12px;color:#7b8190;margin-top:8px'><a href='?view=admin'>Administrator sign-in</a></div>", unsafe_allow_html=True)
