CREATE TABLE IF NOT EXISTS articles (
    id BIGSERIAL PRIMARY KEY,
    doi TEXT UNIQUE,
    title TEXT NOT NULL,
    abstract TEXT,
    publication_year INTEGER,
    document_type TEXT,
    journal TEXT,
    publisher TEXT,
    subject TEXT,
    oa_status TEXT,
    oa_license TEXT,
    landing_page_url TEXT,
    pdf_url TEXT,
    pdf_url_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS authors (
    id BIGSERIAL PRIMARY KEY,
    display_name TEXT NOT NULL,
    orcid TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS article_authors (
    article_id BIGINT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    author_id BIGINT NOT NULL REFERENCES authors(id) ON DELETE CASCADE,
    author_position INTEGER,
    PRIMARY KEY (article_id, author_id)
);

CREATE TABLE IF NOT EXISTS article_indexing (
    id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    database_name TEXT NOT NULL CHECK (database_name IN ('Scopus', 'Web of Science')),
    source_record_id TEXT,
    verification_source TEXT NOT NULL,
    verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (article_id, database_name, source_record_id)
);

CREATE TABLE IF NOT EXISTS oa_locations (
    id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    host_type TEXT,
    version TEXT,
    url TEXT NOT NULL,
    is_pdf BOOLEAN NOT NULL DEFAULT FALSE,
    license TEXT,
    evidence_source TEXT,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sync_logs (
    id BIGSERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    records_seen INTEGER DEFAULT 0,
    records_added INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'started',
    message TEXT
);

CREATE INDEX IF NOT EXISTS idx_articles_year ON articles(publication_year);
CREATE INDEX IF NOT EXISTS idx_articles_title ON articles USING GIN (to_tsvector('english', title));
CREATE INDEX IF NOT EXISTS idx_indexing_database ON article_indexing(database_name);

ALTER TABLE articles ADD COLUMN IF NOT EXISTS keywords TEXT;
