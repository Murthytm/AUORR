import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


REQUIRED_TABLES = {
    "articles",
    "authors",
    "article_authors",
    "article_indexing",
    "oa_locations",
    "sync_logs",
}


def st_secret_or_env(key: str):
    """Read credentials from Streamlit Secrets first, then environment variables."""
    try:
        import streamlit as st

        value = st.secrets.get(key)
        if value:
            return value
    except Exception:
        pass
    return os.getenv(key)


def get_connection():
    database_url = st_secret_or_env("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing. Add it under Streamlit Community Cloud "
            "→ App settings → Secrets."
        )

    if "sslmode=" not in database_url:
        separator = "&" if "?" in database_url else "?"
        database_url = f"{database_url}{separator}sslmode=require"

    return psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=15,
        application_name="AUORR-Streamlit",
    )


def test_connection():
    """Test the Neon connection and return safe server details."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 AS ok, current_database() AS database_name, "
                "current_user AS database_user, "
                "current_timestamp AS server_time"
            )
            return cur.fetchone()


def get_schema_status():
    """Check whether the required AUORR tables exist."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                """
            )
            existing = {row["table_name"] for row in cur.fetchall()}

    return {
        "existing": sorted(existing & REQUIRED_TABLES),
        "missing": sorted(REQUIRED_TABLES - existing),
    }


def initialize_database():
    """Apply schema.sql safely; its CREATE statements are idempotent."""
    schema_path = Path(__file__).resolve().parent / "schema.sql"
    if not schema_path.is_file():
        raise FileNotFoundError(f"Database schema not found: {schema_path}")

    sql = schema_path.read_text(encoding="utf-8")
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()

    return get_schema_status()
