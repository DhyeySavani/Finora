import os
from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.session import check_database_health


def test_health_ok_when_database_connected(client, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /health returns 200 and connected status when DB check succeeds."""
    monkeypatch.setattr(
        "app.api.routes.health.check_database_health",
        lambda: {"connected": True, "pgvector_enabled": True, "error": None},
    )

    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "Finora API"
    assert data["database"] == {
        "connected": True,
        "pgvector_enabled": True,
        "error": None,
    }


def test_health_degraded_when_database_unreachable(client, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /health returns 503 and degraded status when DB check fails."""
    monkeypatch.setattr(
        "app.api.routes.health.check_database_health",
        lambda: {"connected": False, "pgvector_enabled": False, "error": "OperationalError"},
    )

    response = client.get("/health")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["database"]["connected"] is False
    assert data["database"]["error"] == "OperationalError"


def test_cors_allows_local_vite_origin(client, monkeypatch: pytest.MonkeyPatch) -> None:
    """CORS headers allow requests from the local Vite dev server."""
    monkeypatch.setattr(
        "app.api.routes.health.check_database_health",
        lambda: {"connected": True, "pgvector_enabled": True, "error": None},
    )

    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_settings_parse_cors_and_database_url() -> None:
    """Settings resolve comma-separated CORS origins and fallback DB URL."""
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:3000, http://127.0.0.1:3000",
        postgres_host="db",
        postgres_port=5432,
        postgres_db="finora",
        postgres_user="finora_user",
        postgres_password="placeholder_password",
        database_url=None,
    )
    assert settings.cors_origins_list == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert (
        settings.resolved_database_url
        == "postgresql+psycopg://finora_user:placeholder_password@db:5432/finora"
    )


def test_env_example_exists_with_placeholders() -> None:
    """Ensure .env.example is present at repo root without real credentials."""
    repo_root = Path(__file__).resolve().parents[2]
    env_example = repo_root / ".env.example"
    assert env_example.exists()
    content = env_example.read_text(encoding="utf-8")
    assert "DATABASE_URL=" in content
    assert "CORS_ORIGINS=" in content
    assert "change_me_local_password" in content


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_DB_TESTS") != "1",
    reason="Set RUN_LIVE_DB_TESTS=1 with PostgreSQL running to verify live DB connectivity.",
)
def test_live_postgres_and_pgvector_connection() -> None:
    """Verify real PostgreSQL 16 and pgvector connectivity when DB is running."""
    status = check_database_health()
    assert status["connected"] is True, f"Database unreachable: {status}"
    assert status["pgvector_enabled"] is True, f"pgvector extension missing: {status}"
