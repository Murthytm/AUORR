import streamlit as st
from database import get_connection, initialize_database
from services.search import search_articles

st.set_page_config(page_title="AUORR | Alliance University", page_icon="📚", layout="wide")

st.title("AUORR")
st.caption("Alliance University Open Research Discovery")
st.write("Discover legally available open-access research articles indexed in Scopus and/or Web of Science.")

with st.sidebar:
    st.header("Refine search")
    indexing = st.multiselect("Indexing database", ["Scopus", "Web of Science", "Both"])
    oa_type = st.multiselect("Open-access type", ["Gold", "Hybrid", "Green", "Bronze", "Diamond"])
    year_from, year_to = st.slider("Publication year", 2000, 2026, (2020, 2026))
    document_types = st.multiselect("Document type", ["Article", "Review", "Conference Paper", "Book Chapter"])
    subject = st.text_input("Subject")
    author = st.text_input("Author")
    journal = st.text_input("Journal")
    publisher = st.text_input("Publisher")

query = st.text_input("Search articles", placeholder="Enter title, keywords, author, DOI or journal")
col1, col2 = st.columns([1, 5])
with col1:
    search_clicked = st.button("Search", type="primary", use_container_width=True)
with col2:
    st.caption("Search is enabled after a database is configured and populated.")

if search_clicked:
    try:
        rows = search_articles(
            query=query, indexing=indexing, oa_type=oa_type,
            year_from=year_from, year_to=year_to,
            document_types=document_types, subject=subject,
            author=author, journal=journal, publisher=publisher
        )
        if not rows:
            st.info("No matching records found. Connect and synchronise authorised data sources to populate AUORR.")
        for row in rows:
            with st.container(border=True):
                st.subheader(row.get("title") or "Untitled record")
                st.write(f"{row.get('authors') or 'Author details unavailable'} · {row.get('publication_year') or 'Year unavailable'}")
                st.caption(f"{row.get('journal') or 'Journal unavailable'} | {row.get('publisher') or 'Publisher unavailable'}")
                badges = []
                if row.get("scopus_indexed"):
                    badges.append("Scopus")
                if row.get("wos_indexed"):
                    badges.append("Web of Science")
                if row.get("oa_status"):
                    badges.append(f"OA: {row['oa_status']}")
                st.write(" · ".join(badges) if badges else "Indexing / OA status not verified")
                if row.get("doi"):
                    st.markdown(f"[DOI / publisher page](https://doi.org/{row['doi']})")
                if row.get("pdf_url") and row.get("pdf_url_verified"):
                    st.markdown(f"[📄 Open publisher-hosted PDF]({row['pdf_url']})")
                st.caption("AUORR links to the source document. It does not download, upload, or host article PDFs.")
    except Exception as exc:
        st.error(f"Search could not be completed: {exc}")

st.divider()
st.subheader("About AUORR")
st.write(
    "AUORR is designed to discover open-access scholarly records and link users to the "
    "publisher or other authorised full-text location. Scopus and Web of Science labels "
    "must be based on authorised database records or verified exports—not inferred from "
    "OpenAlex, Crossref, or Unpaywall."
)
