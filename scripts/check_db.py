from sqlalchemy import create_engine, text

from app.core.config import get_settings

engine = create_engine(get_settings().database_url)

with engine.connect() as conn:
    print(conn.execute(text("SELECT version()")).scalar())
    ext = conn.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
    ).scalar()
    print("pgvector:", ext)