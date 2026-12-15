from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=5,         # connections kept open and reused
        max_overflow=5,      # extra connections allowed under load
        pool_timeout=10,     # seconds to wait for a free connection
        pool_pre_ping=True,  # test a connection before using it
        pool_recycle=1800,   # replace connections older than 30 minutes
        connect_args={"connect_timeout": 5},  # fail fast if the DB is down
    )


def check_database() -> dict:
    """Readiness probe: can we reach Postgres, and is pgvector installed?"""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            has_vector = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
        return {"status": "ok", "pgvector": bool(has_vector)}
    except Exception:
        # Never leak connection details to whoever calls the endpoint
        return {"status": "unavailable", "pgvector": False}