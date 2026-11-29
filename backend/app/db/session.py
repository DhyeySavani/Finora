from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL."""
    settings = get_settings()
    return create_engine(
        database_url or settings.resolved_database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
        future=True,
    )


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and ensure cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(target_engine: Engine | None = None) -> dict[str, Any]:
    """Verify database connectivity and whether the pgvector extension is available."""
    db_engine = target_engine or engine
    try:
        with db_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            vector_ext = conn.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one_or_none()
        return {
            "connected": True,
            "pgvector_enabled": vector_ext == "vector",
            "error": None,
        }
    except SQLAlchemyError as exc:
        return {
            "connected": False,
            "pgvector_enabled": False,
            "error": str(exc.__class__.__name__),
        }
