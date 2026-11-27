from functools import lru_cache
import json
from pathlib import Path

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repo root (.env may live in Finora/.env or Finora/backend/.env)
_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", _BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Finora API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Stored as raw string so both comma-separated and JSON-array env values work cleanly.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "finora"
    postgres_user: str = "finora_user"
    postgres_password: str = "change_me_local_password"
    database_url: str | None = None

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b-instruct"
    ollama_timeout_seconds: float = 120.0
    ollama_num_ctx: int = 4096
    ollama_num_predict: int = 768
    ollama_keep_alive: str = "15m"

    ollama_embed_model: str = "nomic-embed-text"
    ollama_embed_dimensions: int = 768
    ollama_embed_timeout_seconds: float = 60.0
    rag_max_upload_bytes: int = 5 * 1024 * 1024
    rag_chunk_size_chars: int = 900
    rag_chunk_overlap_chars: int = 150
    rag_search_default_top_k: int = 5
    rag_search_max_top_k: int = 20

    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_timeout_seconds: float = 30.0
    agent_max_iterations: int = 5
    agent_max_history_messages: int = 20

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS origins from either a JSON array or comma-separated string."""
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @computed_field
    @property
    def resolved_database_url(self) -> str:
        """Return explicit DATABASE_URL or assemble one from PostgreSQL fields."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
