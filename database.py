import os
import psycopg
from psycopg.rows import dict_row

def get_connection():
    database_url = st_secret_or_env("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured in Streamlit Secrets.")
    return psycopg.connect(database_url, row_factory=dict_row)

def st_secret_or_env(key):
    try:
        import streamlit as st
        value = st.secrets.get(key)
        if value:
            return value
    except Exception:
        pass
    return os.getenv(key)

def initialize_database():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, encoding="utf-8") as handle:
        sql = handle.read()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
