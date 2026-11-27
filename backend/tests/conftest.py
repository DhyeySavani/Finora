from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.db.session import engine
from app.main import create_app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient instance for endpoint tests."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provide a real PostgreSQL session wrapped in a rolled-back outer transaction.

    Uses SAVEPOINTs so tests calling `db.commit()` (such as `seed_database`)
    execute real PostgreSQL SQL & constraints without mutating persisted data.
    """
    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
