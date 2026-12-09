import base64
import html
from pathlib import Path

import streamlit as st

from database import get_connection, test_connection, get_schema_status
from services.api_clients import test_scopus, test_wos, test_unpaywall

st.set_page_config(page_title="AUORR | Alliance University", page_icon="📚", layout="wide")

# ──────────────────────────────────────────────────────────────────────────────
# Assets
# ──────────────────────────────────────────────────────────────────────────────
ASSET_DIR = Path(__file__).parent / "assets"
PAGE_SIZE = 25


def asset_data_uri(filename, mime):
    path = ASSET_DIR / filename
    if not path.exists():
        return ""
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


AU_LOGO_URI = asset_data_uri("alliance-university-naac-logo.png", "image/png")
AU_BACKGROUND_URI = asset_data_uri("alliance-campus-background.jpg", "image/jpeg")


def esc(value):
    """HTML-escape any database value before placing it into markup."""
    return html.escape(str(value), quote=True) if value is not None else ""


def safe_url(url):
    """Only allow http(s) links to be rendered as clickable."""
    url = (url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


# ──────────────────────────────────────────────────────────────────────────────
# Design system
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Playfair+Display:wght@600;700;800&display=swap');

:root{
  --au-maroon:#74172b; --au-deep:#4d0d1b; --au-darker:#33080f;
  --au-gold:#c9a45c;   --au-gold-soft:#f3e9d2;
  --au-ink:#1d2433;    --au-body:#3b4455; --au-muted:#6b7487;
  --au-line:#e8e3e4;   --au-bg:#f6f4f4;   --au-card:#ffffff;
  --au-green:#17694a;  --au-green-bg:#e6f4ed;
  --au-blue:#1f4e8c;   --au-blue-bg:#e8f0fb;
  --au-radius:16px;
}

/* ── Base ── */
.stApp{font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;color:var(--au-body);}
div[data-testid="stAppViewContainer"]{background:var(--au-bg);}
div[data-testid="stMain"]{background:transparent;}
#MainMenu,footer{visibility:hidden;}
header[data-testid="stHeader"]{background:transparent;height:0;}
.block-container{max-width:100%!important;width:100%!important;padding:0 0 0!important;}
.au-wrap{max-width:1240px;margin:0 auto;padding:0 28px;}
h1,h2,h3{font-family:'Playfair Display',Georgia,serif;color:var(--au-maroon);letter-spacing:-.01em;}

/* Constrain Streamlit content to the page width, while header/hero/footer stay full-bleed */
div[data-testid="stMainBlockContainer"]{padding:0!important;}
div[data-testid="stVerticalBlock"]>div[data-testid="stElementContainer"]:has(.au-bleed){width:100%;}
.au-page{max-width:1240px;margin:0 auto;padding:0 28px;}

/* ── Top bar / header ── */
.au-topline{height:5px;background:linear-gradient(90deg,var(--au-gold),#e3c88b,var(--au-gold));}
.au-logobar{background:#fff;border-bottom:1px solid var(--au-line);padding:10px 0;}
.au-logobar img{display:block;max-width:1050px;width:100%;max-height:104px;object-fit:contain;margin:0 auto;}
.au-logo-fallback{color:var(--au-maroon);font:800 26px 'Playfair Display',serif;text-align:center;padding:14px 0;letter-spacing:.5px;}
.au-navbar{background:linear-gradient(110deg,var(--au-darker),var(--au-deep) 45%,var(--au-maroon));color:#fff;box-shadow:0 6px 22px rgba(45,10,20,.22);}
.au-navbar .au-wrap{display:flex;align-items:center;justify-content:space-between;gap:20px;padding-top:15px;padding-bottom:15px;flex-wrap:wrap;}
.au-portal{display:flex;flex-direction:column;}
.au-portal b{font:700 20px 'Playfair Display',serif;letter-spacing:.2px;}
.au-portal span{font-size:11px;letter-spacing:1.6px;text-transform:uppercase;opacity:.8;margin-top:3px;}
.au-nav{display:flex;gap:6px;flex-wrap:wrap;}
.au-nav span{font-size:12px;font-weight:600;letter-spacing:1.1px;text-transform:uppercase;padding:8px 14px;border-radius:999px;color:rgba(255,255,255,.88);}
.au-nav span.on{background:rgba(255,255,255,.14);color:#fff;box-shadow:inset 0 -2px 0 var(--au-gold);}

/* ── Hero ── */
.au-hero{position:relative;color:#fff;padding:78px 0 128px;overflow:hidden;
  background:linear-gradient(115deg,var(--au-darker) 0%,var(--au-deep) 50%,var(--au-maroon) 100%);}
.au-hero::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:radial-gradient(circle at 85% 20%,rgba(201,164,92,.22),transparent 46%);}
.au-hero .au-wrap{position:relative;z-index:2;display:flex;align-items:center;justify-content:space-between;gap:40px;}
.au-hero-copy{flex:1;min-width:0;max-width:780px;}
.au-eyebrow{display:inline-flex;align-items:center;gap:9px;font-size:12px;font-weight:600;letter-spacing:1.8px;text-transform:uppercase;color:var(--au-gold);margin-bottom:18px;}
.au-eyebrow::before{content:"";width:34px;height:2px;background:var(--au-gold);}
.au-hero h1{font-size:clamp(38px,4.6vw,66px);line-height:1.06;color:#fff!important;margin:0 0 20px;font-weight:800;}
.au-hero h1 em{font-style:normal;color:var(--au-gold);}
.au-hero p{font-size:clamp(16px,1.35vw,19px);line-height:1.7;color:rgba(255,255,255,.88);margin:0;max-width:660px;}
.au-hero-art{width:min(30%,330px);max-height:300px;object-fit:contain;border-radius:22px;background:rgba(255,255,255,.96);padding:14px;box-shadow:0 22px 50px rgba(0,0,0,.35);}
.au-stats{display:flex;gap:14px;flex-wrap:wrap;margin-top:34px;}
.au-stat{min-width:128px;padding:14px 20px;border-radius:14px;background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.2);backdrop-filter:blur(4px);}
.au-stat b{display:block;font:700 28px 'Playfair Display',serif;color:#fff;line-height:1.1;}
.au-stat span{font-size:11px;letter-spacing:1.2px;text-transform:uppercase;color:rgba(255,255,255,.75);}

/* ── Search card (the Streamlit form) ── */
div[data-testid="stForm"]{background:#fff;border:1px solid var(--au-line)!important;border-radius:20px;padding:26px 30px 22px!important;
  box-shadow:0 24px 60px rgba(45,10,20,.16);max-width:1100px;margin:-82px auto 0;position:relative;z-index:6;}
.au-search-head{max-width:1100px;margin:0 auto;}
div[data-testid="stTextInput"] input{border-radius:11px;min-height:50px;background:#fff;border:1.5px solid #ddd6d8;font-size:15px;}
div[data-testid="stTextInput"] input:focus{border-color:var(--au-maroon);box-shadow:0 0 0 3px rgba(116,23,43,.14);}
div[data-testid="stTextInput"] label p,div[data-testid="stSlider"] label p,div[data-testid="stMultiSelect"] label p{font-weight:600;color:var(--au-ink);font-size:13px;}
.stButton>button[kind="primary"],button[kind="primary"],button[kind="primaryFormSubmit"]{
  background:linear-gradient(135deg,var(--au-maroon),var(--au-deep));border:0;color:#fff;border-radius:11px;font-weight:700;min-height:50px;
  letter-spacing:.2px;box-shadow:0 8px 18px rgba(116,23,43,.28);transition:transform .15s,box-shadow .15s;}
.stButton>button[kind="primary"]:hover,button[kind="primaryFormSubmit"]:hover{transform:translateY(-1px);box-shadow:0 12px 24px rgba(116,23,43,.36);color:#fff;}
.stButton>button[kind="secondary"]{border-radius:10px;border:1.5px solid #d9cfd2;color:var(--au-maroon);font-weight:600;}
.stButton>button[kind="secondary"]:hover{border-color:var(--au-maroon);color:var(--au-deep);background:#fbf3f5;}

/* ── Sections ── */
.au-trust{display:flex;justify-content:center;gap:34px;flex-wrap:wrap;margin:26px auto 6px;font-size:13px;font-weight:600;color:#5e3440;}
.au-trust span::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--au-gold);margin-right:9px;vertical-align:middle;}
.au-section{max-width:1240px;margin:56px auto 0;padding:0 28px;}
.au-section h2{font-size:34px;margin:0 0 6px;font-weight:700;}
.au-section .lead{color:var(--au-muted);font-size:16px;margin:0 0 28px;max-width:640px;}
.au-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;}
.au-feature{background:#fff;border:1px solid var(--au-line);border-radius:var(--au-radius);padding:28px 26px;box-shadow:0 8px 26px rgba(31,25,25,.05);
  border-top:4px solid var(--au-gold);transition:transform .2s,box-shadow .2s;}
.au-feature:hover{transform:translateY(-3px);box-shadow:0 16px 36px rgba(31,25,25,.1);}
.au-feature .num{width:42px;height:42px;border-radius:12px;background:var(--au-gold-soft);color:var(--au-maroon);font:700 19px 'Playfair Display',serif;display:flex;align-items:center;justify-content:center;margin-bottom:16px;}
.au-feature h3{font-size:20px;margin:0 0 8px;color:var(--au-ink);font-weight:700;}
.au-feature p{margin:0;line-height:1.65;font-size:14.5px;color:var(--au-body);}

/* ── Results ── */
.au-page-title{font:700 34px 'Playfair Display',serif;color:var(--au-maroon);margin:34px 0 4px;}
.au-crumb{font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:var(--au-muted);font-weight:600;margin-top:30px;}
.au-result-count{background:#fff;border:1px solid var(--au-line);border-left:5px solid var(--au-gold);padding:14px 20px;border-radius:12px;margin:8px 0 18px;
  box-shadow:0 4px 14px rgba(31,25,25,.04);color:var(--au-ink);}
.au-result-count b{color:var(--au-maroon);font-size:18px;}
div[data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--au-line)!important;border-radius:14px!important;background:#fff;box-shadow:0 4px 16px rgba(31,25,25,.04);}
.result-no{display:inline-block;font-size:11px;font-weight:700;letter-spacing:1px;color:var(--au-muted);text-transform:uppercase;margin-bottom:4px;}
.result-title{font:700 20px/1.35 'Playfair Display',serif;color:var(--au-maroon);margin-bottom:6px;}
.result-authors{font-size:14.5px;color:var(--au-ink);font-weight:500;margin-bottom:3px;}
.result-meta{font-size:13px;color:var(--au-muted);margin-bottom:12px;}
.au-pills{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;}
.pill{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:700;letter-spacing:.3px;padding:5px 12px;border-radius:999px;}
.pill.scopus{background:#fdf0e1;color:#9a4d00;}
.pill.wos{background:var(--au-blue-bg);color:var(--au-blue);}
.pill.oa{background:var(--au-green-bg);color:var(--au-green);}
.pill.year{background:#f1eef0;color:#5d5560;}
.au-actions{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:4px;}
.au-btn{display:inline-block;text-decoration:none!important;font-size:13px;font-weight:700;padding:9px 16px;border-radius:9px;border:1.5px solid var(--au-maroon);color:var(--au-maroon)!important;background:#fff;transition:all .15s;}
.au-btn:hover{background:#fbf3f5;}
.au-btn.solid{background:var(--au-maroon);color:#fff!important;}
.au-btn.solid:hover{background:var(--au-deep);}
.au-btn.muted{border-color:#d9d3d5;color:var(--au-muted)!important;cursor:default;}
div[data-testid="stExpander"]{border:1px solid var(--au-line);border-radius:11px;background:#fcfbfb;}
div[data-testid="stSidebar"]{display:none;}

/* ── Footer ── */
.au-footer{margin-top:80px;background:linear-gradient(110deg,var(--au-darker),var(--au-deep) 55%,var(--au-maroon));border-top:5px solid var(--au-gold);color:rgba(255,255,255,.86);font-size:13.5px;line-height:1.75;}
.au-footer .au-wrap{padding-top:44px;padding-bottom:20px;}
.au-fgrid{display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:40px;}
.au-footer h4{font:700 17px 'Playfair Display',serif;color:#fff;margin:0 0 10px;}
.au-footer h5{font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:var(--au-gold);margin:0 0 10px;font-weight:700;}
.au-footer a{color:rgba(255,255,255,.86);text-decoration:none;}
.au-footer a:hover{color:var(--au-gold);}
.au-fbottom{border-top:1px solid rgba(255,255,255,.18);margin-top:30px;padding-top:16px;font-size:12px;opacity:.8;display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;}

/* ── Admin ── */
.au-admin-title{font:700 32px 'Playfair Display',serif;color:var(--au-maroon);margin:30px 0 2px;}
div[data-testid="stMetric"]{background:#fff;border:1px solid var(--au-line);border-radius:14px;padding:16px 18px;border-top:4px solid var(--au-gold);}
button[data-baseweb="tab"]{font-weight:600;}

/* ── Responsive ── */
@media(max-width:900px){
  .au-grid{grid-template-columns:1fr;} .au-fgrid{grid-template-columns:1fr;gap:22px;}
  .au-hero{padding:48px 0 112px;} .au-hero .au-wrap{display:block;}
  .au-hero-art{display:block;width:190px;margin:26px 0 0;} .au-nav{display:none;}
  div[data-testid="stForm"]{margin-left:14px;margin-right:14px;padding:20px 16px!important;}
}
</style>
""", unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────────────────────────
# Data access (unchanged logic)
# ──────────────────────────────────────────────────────────────────────────────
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
    for value, column in [(subject, "subject"), (journal, "journal"), (publisher, "publisher")]:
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


@st.cache_data(ttl=600, show_spinner=False)
def cached_public_stats():
    """Homepage counters. Fails silently so the landing page never breaks."""
    try:
        return dict(get_catalogue_stats())
    except Exception:
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Shared layout pieces
# ──────────────────────────────────────────────────────────────────────────────
def render_header(active="Scholarly discovery"):
    logo_html = (
        f'<img src="{AU_LOGO_URI}" alt="Alliance University NAAC A+ logo">'
        if AU_LOGO_URI else
        '<div class="au-logo-fallback">ALLIANCE UNIVERSITY · NAAC A+</div>'
    )
    nav_items = ["Central Library", "Scholarly discovery", "Open access research"]
    nav = "".join(f'<span class="{"on" if n == active else ""}">{n}</span>' for n in nav_items)
    st.markdown(f"""
      <div class="au-topline"></div>
      <div class="au-logobar"><div class="au-wrap">{logo_html}</div></div>
      <div class="au-navbar"><div class="au-wrap">
        <div class="au-portal"><b>Open Access Scholar Research Publications</b>
          <span>Alliance University · Central Library</span></div>
        <div class="au-nav">{nav}</div>
      </div></div>
    """, unsafe_allow_html=True)


def render_footer():
    st.markdown("""
      <div class="au-footer"><div class="au-wrap">
        <div class="au-fgrid">
          <div>
            <h4>Alliance University · Central Library</h4>
            AUORR – Alliance University Open Research Discovery.<br>
            Discover scholarly literature through verified indexing records and legally
            available open-access links. AUORR stores bibliographic metadata only; article
            PDFs remain on their original publisher or repository platforms.
          </div>
          <div>
            <h5>Discover</h5>
            Scopus-indexed research<br>Web of Science-indexed research<br>Open-access full text
          </div>
          <div>
            <h5>Library</h5>
            Central Library<br>Scholarly discovery<br>
            <a href="?view=admin">Administrator sign-in</a>
          </div>
        </div>
        <div class="au-fbottom">
          <span>© Alliance University · Central Library. All rights reserved.</span>
          <span>Metadata-based discovery · Legal open-access links only</span>
        </div>
      </div></div>
    """, unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────────────────────────
# Admin
# ──────────────────────────────────────────────────────────────────────────────
def admin_login():
    st.markdown("<div class='au-page'><div class='au-admin-title'>AUORR Administration</div></div>", unsafe_allow_html=True)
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
    st.markdown("<div class='au-admin-title'>Administration dashboard</div>", unsafe_allow_html=True)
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
            for col, label, key in zip(cols, ["Articles", "OA records", "Scopus", "Web of Science", "Verified PDFs"],
                                       ["total", "oa_records", "scopus_records", "wos_records", "verified_pdfs"]):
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
                st.json({"database": status["database_name"], "server_time": str(status["server_time"]),
                         "existing_tables": schema["existing"], "missing_tables": schema["missing"]})
            except Exception as exc:
                st.error(f"Database check failed: {exc}")
    with tabs[2]:
        c1, c2, c3 = st.columns(3)
        if c1.button("Test Scopus"):
            try:
                st.json(test_scopus())
            except Exception as exc:
                st.error(str(exc))
        if c2.button("Test Web of Science"):
            try:
                st.json(test_wos())
            except Exception as exc:
                st.error(str(exc))
        if c3.button("Test Unpaywall"):
            try:
                st.json(test_unpaywall())
            except Exception as exc:
                st.error(str(exc))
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


# ──────────────────────────────────────────────────────────────────────────────
# Result card
# ──────────────────────────────────────────────────────────────────────────────
def render_result_card(number, item):
    with st.container(border=True):
        pills = []
        if item.get("publication_year"):
            pills.append(f'<span class="pill year">{esc(item["publication_year"])}</span>')
        if item.get("scopus_indexed"):
            pills.append('<span class="pill scopus">✓ Scopus indexed</span>')
        if item.get("wos_indexed"):
            pills.append('<span class="pill wos">✓ Web of Science indexed</span>')
        if item.get("oa_status"):
            pills.append(f'<span class="pill oa">Open access · {esc(item["oa_status"])}</span>')

        doi = item.get("doi")
        actions = []
        if doi:
            doi_url = safe_url(doi if doi.startswith("http") else f"https://doi.org/{doi}")
            if doi_url:
                actions.append(f'<a class="au-btn" href="{esc(doi_url)}" target="_blank" rel="noopener noreferrer">DOI / Publisher page ↗</a>')
        pdf_url = safe_url(item.get("pdf_url"))
        landing = safe_url(item.get("landing_page_url"))
        if pdf_url and item.get("pdf_url_verified"):
            actions.append(f'<a class="au-btn solid" href="{esc(pdf_url)}" target="_blank" rel="noopener noreferrer">📄 Open verified PDF</a>')
        elif landing:
            actions.append(f'<a class="au-btn solid" href="{esc(landing)}" target="_blank" rel="noopener noreferrer">Open OA full-text page ↗</a>')
        else:
            actions.append('<span class="au-btn muted">No verified PDF link</span>')

        st.markdown(f"""
          <div class="result-no">Result {number}</div>
          <div class="result-title">{esc(item.get('title') or 'Title unavailable')}</div>
          <div class="result-authors">{esc(item.get('authors') or 'Author details unavailable')}</div>
          <div class="result-meta">{esc(item.get('journal') or 'Journal not supplied')} · {esc(item.get('publisher') or 'Publisher not supplied')}</div>
          <div class="au-pills">{''.join(pills)}</div>
          <div class="au-actions">{''.join(actions)}</div>
        """, unsafe_allow_html=True)

        with st.expander("Article details"):
            st.write("**Abstract**")
            st.write(item.get("abstract") or "Abstract not available.")
            c1, c2 = st.columns(2)
            with c1:
                st.write(f"**Document type:** {item.get('document_type') or 'Not supplied'}")
                st.write(f"**Subject:** {item.get('subject') or 'Not supplied'}")
                st.write(f"**OA licence:** {item.get('oa_license') or 'Not supplied'}")
                st.write(f"**OA location licence(s):** {item.get('location_licenses') or 'Not supplied'}")
                st.write(f"**OA host(s):** {item.get('oa_hosts') or 'Not supplied'}")
                st.write(f"**OA version(s):** {item.get('oa_versions') or 'Not supplied'}")
            with c2:
                st.write(f"**Author ORCID(s):** {item.get('author_orcids') or 'Not supplied'}")
                st.write(f"**Indexing sources:** {item.get('indexing_sources') or 'Not supplied'}")
                st.write(f"**Index verification evidence:** {item.get('indexing_evidence') or 'Not supplied'}")
                st.write(f"**Source record ID(s):** {item.get('source_record_ids') or 'Not supplied'}")
                st.write(f"**PDF URL verified:** {'Yes' if item.get('pdf_url') and item.get('pdf_url_verified') else 'No'}")
                st.write(f"**DOI:** {doi or 'Not available'}")
            st.write(f"**Landing page:** {item.get('landing_page_url') or 'Not supplied'}")


# ──────────────────────────────────────────────────────────────────────────────
# Routing
# ──────────────────────────────────────────────────────────────────────────────
view = st.query_params.get("view", "home")
render_header()

# ── Admin ──
if view == "admin":
    st.markdown("<div class='au-page'>", unsafe_allow_html=True)
    _, centre, _ = st.columns([0.1, 4, 0.1])
    with centre:
        if st.session_state.get("auorr_admin_authenticated"):
            render_admin()
        elif admin_login():
            st.rerun()
    render_footer()
    st.stop()

# ── Results ──
if view == "results":
    _, page, _ = st.columns([0.1, 4, 0.1])
    with page:
        if "public_search_records" not in st.session_state:
            st.warning("Please start by searching the catalogue.")
            if st.button("Back to search", type="primary"):
                st.query_params["view"] = "home"
                st.rerun()
            render_footer()
            st.stop()

        q = st.session_state.get("public_search_query") or ""
        st.markdown("<div class='au-crumb'>Home › Search results</div>", unsafe_allow_html=True)
        st.markdown(
            f"<div class='au-page-title'>{'Results for “' + esc(q) + '”' if q else 'Search results'}</div>",
            unsafe_allow_html=True,
        )
        if st.button("← New search", key="back_to_search"):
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
            license_filter = st.multiselect(
                "OA licence",
                facet_values("oa_license") + [x for x in facet_values("location_licenses") if x not in facet_values("oa_license")],
                key="result_license_filter")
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
                for key in ["result_index_filter", "result_oa_filter", "result_license_filter", "result_year_filter", "result_type_filter",
                            "result_subject_filter", "result_author_filter", "result_journal_filter", "result_publisher_filter",
                            "result_host_filter", "result_version_filter", "result_pdf_filter"]:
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
                f"<div class='au-result-count'><b>{len(filtered):,} results</b> "
                f"from {len(all_records):,} retrieved records</div>",
                unsafe_allow_html=True,
            )
            if not filtered:
                st.info("No records match the selected filters. Clear filters or broaden your search.")
            limit = st.session_state.get("result_limit", PAGE_SIZE)
            for number, item in enumerate(filtered[:limit], 1):
                render_result_card(number, item)
            if len(filtered) > limit:
                st.caption(f"Showing {limit} of {len(filtered):,} results")
                if st.button("Load more results", key="load_more_results", type="primary"):
                    st.session_state["result_limit"] = limit + PAGE_SIZE
                    st.rerun()
        render_footer()
    st.stop()

# ── Home ──
stats = cached_public_stats()
stats_html = ""
if stats:
    chips = [("Records", stats["total"]), ("Scopus indexed", stats["scopus_records"]),
             ("Web of Science", stats["wos_records"]), ("Verified PDFs", stats["verified_pdfs"])]
    stats_html = '<div class="au-stats">' + "".join(
        f'<div class="au-stat"><b>{int(v):,}</b><span>{label}</span></div>' for label, v in chips) + "</div>"

illustration_path = ASSET_DIR / "auorr_search_illustration.jpg.b64"
art_html = ""
if illustration_path.exists():
    illustration_uri = "data:image/jpeg;base64," + illustration_path.read_text(encoding="utf-8").strip()
    art_html = f'<img class="au-hero-art" src="{illustration_uri}" alt="Research discovery illustration">'

hero_bg = (
    f"background-image:linear-gradient(115deg,rgba(51,8,15,.94),rgba(77,13,27,.88) 50%,rgba(116,23,43,.80)),url('{AU_BACKGROUND_URI}');"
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
      {stats_html}
    </div>
    {art_html}
  </div>
</div>
""", unsafe_allow_html=True)

with st.form("public_discovery_form"):
    st.markdown("<div class='au-eyebrow' style='color:#8a5360;margin-bottom:6px'>Start your research discovery</div>", unsafe_allow_html=True)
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
<div class="au-section">
  <h2>How AUORR works</h2>
  <p class="lead">A trusted route from a research question to legally available full text.</p>
  <div class="au-grid">
    <div class="au-feature"><div class="num">1</div><h3>Search the catalogue</h3>
      <p>Look up titles, authors, DOIs, journals and subjects — or use the advanced wizard to narrow by publisher, document type and year.</p></div>
    <div class="au-feature"><div class="num">2</div><h3>Check the indexing evidence</h3>
      <p>Every record shows whether it is indexed in Scopus and Web of Science, with the verification source behind it.</p></div>
    <div class="au-feature"><div class="num">3</div><h3>Open the full text legally</h3>
      <p>Follow verified open-access links straight to the publisher or repository. AUORR stores metadata only, never the PDFs.</p></div>
  </div>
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
