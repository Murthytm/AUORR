hero_bg = (
    f"background-image:linear-gradient(115deg,rgba(11,26,59,.94),rgba(20,42,87,.88) 50%,rgba(29,58,115,.80)),url('{AU_BACKGROUND_URI}');"
    "background-size:cover;background-position:center;"
    if AU_BACKGROUND_URI else ""
)
st.markdown(f"""
<div class="au-hero" style="{hero_bg}">
  <div class="au-wrap">
    <div class="au-hero-copy">
      <div class="au-eyebrow">Alliance University · Central Library</div>
      <h1>Discover. Explore. <em>Access.</em></h1>
      <p>Search scholarly research publications indexed in Scopus and Web of Science,
         and follow verified links to legally available open-access full text.</p>
    </div>
    <div class="au-hero-visual">
      <img src="{AU_SEARCH_IMAGE_URI}" alt="Alliance University library and scholarly research" />
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

with st.form("public_discovery_form"):
    st.markdown("<div class='au-eyebrow' style='color:#4d628f;margin-bottom:6px'>Start your research discovery</div>", unsafe_allow_html=True)
    search_mode = st.radio("Search mode", ["Simple search", "Advanced search"], horizontal=True, label_visibility="collapsed")
    qcol, bcol = st.columns([5, 1.25])
    with qcol:
        query = st.text_input("Search articles", placeholder="Enter a title, keyword, author, DOI or journal…", label_visibility="collapsed")
    with bcol:
        submitted = st.form_submit_button("Search catalogue →", type="primary", use_container_width=True)
    adv_author = adv_subject = adv_journal = adv_publisher = adv_doi = ""
    adv_document_types = []
    adv_year = (2000, 2026)
    if search_mode == "Advanced search":
        st.divider()
        st.markdown("**Advanced search · refine your query before searching**")
        ac1, ac2, ac3 = st.columns(3)
        with ac1:
            st.caption("1 · PEOPLE & TOPIC")
            adv_author = st.text_input("Author")
            adv_subject = st.text_input("Subject / research area")
        with ac2:
            st.caption("2 · PUBLICATION")
            adv_journal = st.text_input("Journal title")
            adv_publisher = st.text_input("Publisher")
            adv_doi = st.text_input("DOI")
        with ac3:
            st.caption("3 · LIMITS")
            adv_document_types = st.multiselect("Document type", ["Article", "Review", "Conference Paper", "Book Chapter"])
            adv_year = st.slider("Publication year", 2000, 2026, (2020, 2026))

st.markdown("""
<div class='au-trust'>
  <span>Verified indexing evidence</span><span>Legal open-access links</span><span>Metadata-based discovery</span>
</div>
""", unsafe_allow_html=True)

if stats_html:
    st.markdown(f'<div class="au-stats au-stats-below">{stats_html.replace("<div class=\'au-stats\'>","").replace("</div>","",1)}</div>', unsafe_allow_html=True)

PLE & TOPIC")
            adv_author = st.text_input("Author")
            adv_subject = st.text_input("Subject / research area")
        with ac2:
            st.caption("2 · PUBLICATION")
            adv_journal = st.text_input("Journal title")
            adv_publisher = st.text_input("Publisher")
            adv_doi = st.text_input("DOI")
        with ac3:
            st.caption("3 · LIMITS")
            adv_document_types = st.multiselect("Document type", ["Article", "Review", "Conference Paper", "Book Chapter"])
            adv_year = st.slider("Publication year", 2000, 2026, (2020, 2026))

st.markdown("""
<div class='au-trust'>
  <span>Verified indexing evidence</span><span>Legal open-access links</span><span>Metadata-based discovery</span>
</div>
""", unsafe_allow_html=True)

if submitted:
    try:
        with st.spinner("Searching the AUORR catalogue..."):
            search_term = query.strip() or adv_doi.strip()
            records = search_articles(
                query=search_term, author=adv_author, subject=adv_subject,
                journal=adv_journal, publisher=adv_publisher,
                document_types=adv_document_types,
                year_from=adv_year[0], year_to=adv_year[1],
            )
        st.session_state["public_search_records"] = records
        st.session_state["public_search_query"] = query or adv_doi
        st.session_state["public_search_filters"] = {
            "author": adv_author, "subject": adv_subject, "journal": adv_journal,
            "publisher": adv_publisher, "doi": adv_doi,
            "document_types": adv_document_types, "year": adv_year,
        }
        st.session_state["result_limit"] = PAGE_SIZE
        for key in ["result_index_filter", "result_oa_filter", "result_license_filter", "result_year_filter", "result_type_filter",
                    "result_subject_filter", "result_author_filter", "result_journal_filter", "result_publisher_filter",
                    "result_host_filter", "result_version_filter", "result_pdf_filter"]:
            st.session_state.pop(key, None)
        st.query_params["view"] = "results"
        st.rerun()
    except Exception as exc:
        st.error(f"Search failed: {exc}")
        st.info("Please check the database connection or contact the library administrator.")

render_footer()
