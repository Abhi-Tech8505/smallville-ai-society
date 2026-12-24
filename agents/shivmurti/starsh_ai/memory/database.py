"""PostgreSQL connections and versioned migrations."""
from pathlib import Path
import psycopg

def connect(dsn):
    if not dsn:
        raise ValueError("DATABASE_URL is required")
    return psycopg.connect(dsn, connect_timeout=5)

def migrate(dsn):
    with connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(617001)")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        for version, filename in ((1, "001_initial.sql"), (2, "002_memory_limit_index.sql")):
            if conn.execute("SELECT 1 FROM schema_migrations WHERE version=%s", (version,)).fetchone() is None:
                conn.execute((Path(__file__).resolve().parents[1] / "migrations" / filename).read_text())
        if conn.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone() is None:
            raise RuntimeError("pgvector unavailable")
