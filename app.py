import streamlit as st
from database import get_connection, test_connection, get_schema_status
from services.api_clients import test_scopus, test_wos, test_unpaywall

st.set_page_config(page_title="AUORR | Alliance University", page_icon="📚", layout="wide")

st.markdown("""
<style>
:root { --au-maroon:#74172b; --au-deep:#4d0d1b; --au-gold:#c9a45c; --au-ink:#202735; --au-muted:#687386; }
.block-container {max-width:1280px; padding:0 2.1rem 2.4rem;}
#MainMenu, footer {visibility:hidden;}
header[data-testid="stHeader"] {background:transparent;}
.au-topline {height:6px;background:var(--au-gold);margin:0 -2.1rem 0;}
.au-header {background:linear-gradient(112deg,var(--au-deep),var(--au-maroon) 68%,#91364a);color:#fff;padding:26px 34px 24px;margin:0 -2.1rem 28px;box-shadow:0 5px 18px rgba(45,10,20,.16);}
.au-brandrow {display:flex;align-items:center;gap:16px;}
.au-logo {width:54px;height:54px;border:1px solid rgba(255,255,255,.5);border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:28px;background:rgba(255,255,255,.09);}
.au-brand {font-size:29px;font-weight:800;letter-spacing:.5px;line-height:1.1;}
.au-sub {font-size:13px;opacity:.9;margin-top:6px;letter-spacing:.2px;}
.au-headerline {height:1px;background:rgba(255,255,255,.22);margin:18px 0 12px;}
.au-nav {font-size:12px;letter-spacing:1.3px;text-transform:uppercase;opacity:.9;}
.au-hero {text-align:center;padding:18px 12px 10px;}
.au-hero h1 {font-size:34px;color:var(--au-maroon);font-weight:750;margin:0 0 8px;}
.au-hero p {font-size:15px;color:var(--au-muted);margin:0 auto;max-width:760px;}
.au-searchpanel {background:#fff;border:1px solid #e4e7ec;border-radius:14px;padding:22px 24px;box-shadow:0 10px 30px rgba(25,35,50,.06);margin:18px auto 22px;max-width:980px;}
div[data-testid="stForm"] {border:0;padding:0;}
.stButton>button[kind="primary"],button[kind="primary"] {background:var(--au-maroon);border-color:var(--au-maroon);color:white;border-radius:8px;font-weight:650;min-height:43px;}
.stButton>button[kind="primary"]:hover {background:var(--au-deep);border-color:var(--au-deep);}
div[data-testid="stTextInput"] input {border-radius:8px;min-height:43px;}
div[data-testid="stExpander"] {border:1px solid #e4e7ec;border-radius:10px;background:#fff;}
.au-section-title {font-size:22px;color:var(--au-maroon);font-weight:750;margin:8px 0 4px;}
.au-result-count {background:#f7f3ef;border-left:4px solid var(--au-gold);padding:11px 15px;border-radius:5px;margin:12px 0 18px;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-color:#e5e7eb!important;border-radius:12px!important;}
.au-footer {background:#f4f1ed;border-top:4px solid var(--au-gold);padding:20px 26px;border-radius:8px;color:#4b5563;font-size:13px;margin-top:38px;line-height:1.7;}
.au-footer strong {color:var(--au-maroon);}
.au-admin-note {background:#f8f5f1;padding:12px 16px;border-radius:8px;border-left:4px solid var(--au-gold);}
.result-title {font-size:18px;font-weight:700;color:var(--au-maroon);}
@media(max-width:700px){.block-container{padding-left:1rem;padding-right:1rem}.au-header{margin-left:-1rem;margin-right:-1rem;padding:20px}.au-brand{font-size:23px}.au-hero h1{font-size:27px}}
</style>
""", unsafe_allow_html=True)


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
            OR EXISTS (SELECT 1 FROM article_authors aa JOIN authors au ON au.id=aa.author_id
                       WHERE aa.article_id=a.id AND au.display_name ILIKE %s)
        )""")
        params.extend([term] * 7)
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
    st.markdown("""
      <div class="au-topline"></div>
      <div class="au-header">
        <div class="au-brandrow">
          <div class="au-logo">📚</div>
          <div>
            <div class="au-brand">AUORR</div>
            <div class="au-sub">ALLIANCE UNIVERSITY OPEN RESEARCH DISCOVERY</div>
          </div>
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


# A separate route keeps administration out of the public discovery interface.
is_admin_route = st.query_params.get("view", "") == "admin"
render_header()
if is_admin_route:
    if st.session_state.get("auorr_admin_authenticated"):
        render_admin()
    elif admin_login():
        st.rerun()
    render_footer()
    st.stop()

st.markdown("""
<div class="au-hero">
  <h1>Discover Research</h1>
  <p>Explore scholarly articles indexed in Scopus and Web of Science, with links to legally available open-access full text.</p>
</div>
""", unsafe_allow_html=True)
st.markdown('<div class="au-searchpanel">', unsafe_allow_html=True)
with st.form("public_discovery_form"):
    qcol, bcol = st.columns([5,1])
    with qcol:
        query = st.text_input("Search articles", placeholder="Enter title, keyword, author, DOI or journal...")
    with bcol:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        submitted = st.form_submit_button("Search", type="primary", use_container_width=True)
    with st.expander("Advanced search", expanded=False):
        ac1, ac2 = st.columns(2)
        with ac1:
            adv_author = st.text_input("Author name")
            adv_subject = st.text_input("Subject / research area")
            adv_journal = st.text_input("Journal title")
        with ac2:
            adv_publisher = st.text_input("Publisher")
            adv_doi = st.text_input("DOI (exact or partial)")
            adv_document_types = st.multiselect("Document type", ["Article","Review","Conference Paper","Book Chapter"])
        adv_year = st.slider("Publication year", 2000, 2026, (2020,2026))
st.markdown('</div>', unsafe_allow_html=True)

if submitted:
    try:
        with st.spinner("Searching the AUORR catalogue..."):
            search_term = query.strip() or adv_doi.strip()
            records = search_articles(query=search_term, author=adv_author, subject=adv_subject,
                journal=adv_journal, publisher=adv_publisher, document_types=adv_document_types,
                year_from=adv_year[0], year_to=adv_year[1])
        st.session_state["public_search_records"] = records
        st.session_state["public_search_query"] = query
        st.session_state["public_search_filters"] = {
            "author":adv_author,"subject":adv_subject,"journal":adv_journal,
            "publisher":adv_publisher,"doi":adv_doi,"document_types":adv_document_types,
            "year":adv_year
        }
    except Exception as exc:
        st.error(f"Search failed: {exc}")
        st.info("Please check the database connection or contact the library administrator.")

if "public_search_records" in st.session_state:
    all_records = st.session_state["public_search_records"]
    st.divider()
    st.subheader("Search results")
    st.caption(f"Search: {st.session_state.get('public_search_query') or 'All available records'}")
    st.write(f"**{len(all_records)}** record(s) retrieved. Use the result filters below to refine your results.")
    with st.expander("Filter search results", expanded=True):
        fc1,fc2,fc3,fc4 = st.columns(4)
        with fc1:
            index_filter = st.multiselect("Indexing database",["Scopus","Web of Science","Both"],key="result_index_filter")
        with fc2:
            oa_filter = st.multiselect("Open-access route",["Gold","Hybrid","Green","Bronze","Diamond"],key="result_oa_filter")
        with fc3:
            years = sorted({r["publication_year"] for r in all_records if r.get("publication_year")}, reverse=True)
            year_filter = st.multiselect("Publication year",years,key="result_year_filter")
        with fc4:
            types = sorted({r["document_type"] for r in all_records if r.get("document_type")})
            type_filter = st.multiselect("Document type",types,key="result_type_filter")
    filtered = []
    for item in all_records:
        if index_filter:
            if "Both" in index_filter:
                if not (item["scopus_indexed"] and item["wos_indexed"]): continue
            elif not (("Scopus" in index_filter and item["scopus_indexed"]) or
                      ("Web of Science" in index_filter and item["wos_indexed"])): continue
        if oa_filter and (item.get("oa_status") or "").lower() not in [x.lower() for x in oa_filter]: continue
        if year_filter and item.get("publication_year") not in year_filter: continue
        if type_filter and item.get("document_type") not in type_filter: continue
        filtered.append(item)
    st.write(f"**{len(filtered)}** record(s) after filters.")
    if not filtered:
        st.warning("No results match the selected filters. Clear one or more filters.")
    for n,item in enumerate(filtered,1):
        with st.container(border=True):
            st.markdown(f"<div class='result-title'>{n}. {item.get('title') or 'Title unavailable'}</div>",unsafe_allow_html=True)
            st.write(f"{item.get('authors') or 'Author details unavailable'} · {item.get('publication_year') or 'Year unavailable'}")
            st.caption(f"{item.get('journal') or 'Journal not supplied'} · {item.get('publisher') or 'Publisher not supplied'}")
            badges=[]
            if item.get("scopus_indexed"): badges.append("Scopus indexed")
            if item.get("wos_indexed"): badges.append("Web of Science indexed")
            if item.get("oa_status"): badges.append(f"OA: {item['oa_status']}")
            if badges: st.success(" · ".join(badges))
            links=st.columns(3)
            doi=item.get("doi")
            if doi:
                doi_url=doi if doi.startswith("http") else f"https://doi.org/{doi}"
                links[0].markdown(f"[DOI / Publisher page]({doi_url})")
            if item.get("pdf_url") and item.get("pdf_url_verified"):
                links[1].markdown(f"[📄 Open verified PDF]({item['pdf_url']})")
            elif item.get("landing_page_url"):
                links[1].markdown(f"[Open OA full-text page]({item['landing_page_url']})")
            else:
                links[1].caption("No verified PDF link")
            with st.expander("Article details"):
                st.write("**Abstract**")
                st.write(item.get("abstract") or "Abstract not available.")
                st.write(f"**Document type:** {item.get('document_type') or 'Not supplied'}")
                st.write(f"**Subject:** {item.get('subject') or 'Not supplied'}")
                st.write(f"**OA licence:** {item.get('oa_license') or 'Not supplied'}")
                st.write(f"**DOI:** {doi or 'Not available'}")
    if not filtered:
        st.caption("Try clearing the result filters or changing the search terms.")

render_footer()
st.markdown("<div style='text-align:center;font-size:12px;color:#7b8190;margin-top:8px'><a href='?view=admin'>Administrator sign-in</a></div>",unsafe_allow_html=True)
