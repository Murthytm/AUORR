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
