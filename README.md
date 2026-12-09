# AUORR — Alliance University Open Research Discovery

Cloud-first starter project for a discovery portal covering legally available open-access research articles verified as indexed in Scopus and/or Web of Science.

## Important design rules

- Scopus and Web of Science status must come from authorised API records or verified database exports.
- OpenAlex, Crossref and Unpaywall can enrich metadata or identify OA locations; they do **not** establish Scopus or Web of Science indexing.
- Display a PDF link only when a direct PDF URL has been checked and its OA status/version is appropriately evidenced.
- Link to the publisher or other authorised OA host. AUORR does not download, upload, or store article PDFs.
- Never bypass a paywall or infer an OA licence.

## Cloud deployment

1. Create a GitHub repository named `AUORR` and upload these files.
2. Create a free-tier PostgreSQL project in Neon.
3. In Neon, run `schema.sql` in the SQL Editor.
4. Deploy this repository using Streamlit Community Cloud (`https://share.streamlit.io`).
5. Add `DATABASE_URL` to the app's Streamlit Secrets. Do not commit credentials to GitHub.
6. Add API credentials only when the University confirms entitlement and API access.

Example Streamlit Secrets:

```toml
DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DB?sslmode=require"
UNPAYWALL_EMAIL = "your-authorised-contact-email"
SCOPUS_API_KEY = "..."
WOS_API_KEY = "..."
```

Only add keys for services for which the institution has valid access. Keep secrets out of source code, issues, and public repositories.

## Current status

This is an initial application scaffold. It includes a search interface and PostgreSQL schema, but does not yet synchronise Scopus, Web of Science, OpenAlex, Crossref or Unpaywall records. It contains no fabricated article records. Configure and test the authorised data integrations before presenting indexing labels or PDF links to users.

## Suggested next development stages

1. Confirm institutional Scopus and Web of Science API access or export workflow.
2. Implement source-specific import and verification services.
3. Add OA location discovery and direct-PDF validation.
4. Build a dedicated article details page and richer filters.
5. Add scheduled synchronisation, audit logs, deduplication and link rechecking.
