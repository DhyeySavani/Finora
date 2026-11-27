import logging
import math
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingConfigurationError(RuntimeError):
    """Raised when embedding settings (model, URL, dimensions) are invalid."""


class EmbeddingUnavailableError(RuntimeError):
    """Raised when the local embedding service is unreachable."""


class EmbeddingModelNotFoundError(RuntimeError):
    """Raised when the configured Ollama embedding model is missing locally."""


class EmbeddingTimeoutError(RuntimeError):
    """Raised when the local embedding request times out."""


class EmbeddingProviderError(RuntimeError):
    """Raised on upstream embedding API failures or invalid vector payloads."""


class EmbeddingProvider(Protocol):
    """Abstraction for generating dense semantic vectors locally."""

    model: str
    dimensions: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed one or more document chunks into normalized float vectors."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a single natural-language search query."""


class OllamaEmbeddingProvider:
    """Local Ollama `/api/embed` provider (default: nomic-embed-text, 768 dimensions)."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.model = (self._settings.ollama_embed_model or "").strip()
        self.dimensions = int(self._settings.ollama_embed_dimensions)
        self._base_url = (self._settings.ollama_base_url or "").strip().rstrip("/")
        self._transport = transport

    def _validate_config(self) -> None:
        if not self._base_url:
            raise EmbeddingConfigurationError(
                "OLLAMA_BASE_URL is not configured on the backend."
            )
        if not self.model:
            raise EmbeddingConfigurationError(
                "OLLAMA_EMBED_MODEL is not configured on the backend."
            )
        if self.dimensions <= 0:
            raise EmbeddingConfigurationError(
                "OLLAMA_EMBED_DIMENSIONS must be a positive integer."
            )

    def _post_embed(self, inputs: list[str]) -> list[list[float]]:
        self._validate_config()
        if not inputs:
            return []

        endpoint = f"{self._base_url}/api/embed"
        payload: dict[str, Any] = {
            "model": self.model,
            "input": inputs,
            "keep_alive": self._settings.ollama_keep_alive,
        }

        client_kwargs: dict[str, Any] = {
            "timeout": self._settings.ollama_embed_timeout_seconds
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            with httpx.Client(**client_kwargs) as client:
                response = client.post(endpoint, json=payload)
        except httpx.TimeoutException as exc:
            logger.warning("Ollama embedding request timed out for model=%s", self.model)
            raise EmbeddingTimeoutError(
                "Local Ollama embedding request timed out."
            ) from exc
        except httpx.RequestError as exc:
            logger.warning(
                "Ollama embedding service unreachable at %s: %s",
                self._base_url,
                exc.__class__.__name__,
            )
            raise EmbeddingUnavailableError(
                "Local Ollama embedding service is unavailable."
            ) from exc

        if response.status_code == 404:
            raise EmbeddingModelNotFoundError(
                f"Configured Ollama embedding model '{self.model}' was not found locally. "
                f"Run: ollama pull {self.model}"
            )
        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.json().get("error") or "")
            except ValueError:
                detail = ""
            if response.status_code == 400 and "not found" in detail.lower():
                raise EmbeddingModelNotFoundError(
                    f"Configured Ollama embedding model '{self.model}' was not found locally."
                )
            raise EmbeddingProviderError(
                f"Ollama embedding service returned HTTP {response.status_code}."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise EmbeddingProviderError(
                "Ollama embedding service returned non-JSON response."
            ) from exc

        raw_embeddings = body.get("embeddings") if isinstance(body, dict) else None
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(inputs):
            raise EmbeddingProviderError(
                "Ollama embedding response count did not match input batch size."
            )

        validated: list[list[float]] = []
        for vec in raw_embeddings:
            if not isinstance(vec, list) or len(vec) != self.dimensions:
                actual_dim = len(vec) if isinstance(vec, list) else "invalid"
                raise EmbeddingProviderError(
                    f"Embedding vector dimension mismatch: expected {self.dimensions}, got {actual_dim}."
                )
            clean_vec: list[float] = []
            for num in vec:
                if isinstance(num, bool) or not isinstance(num, (int, float)):
                    raise EmbeddingProviderError(
                        "Embedding vector contained non-numeric component."
                    )
                fnum = float(num)
                if not math.isfinite(fnum):
                    raise EmbeddingProviderError(
                        "Embedding vector contained NaN or infinite component."
                    )
                clean_vec.append(fnum)
            validated.append(clean_vec)

        return validated

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate 768-d embeddings for document passages."""
        prefixed = [f"search_document: {t.strip()}" for t in texts if t and t.strip()]
        if len(prefixed) != len(texts):
            raise EmbeddingProviderError("Cannot embed empty document chunk text.")
        return self._post_embed(prefixed)

    def embed_query(self, text: str) -> list[float]:
        """Generate a 768-d embedding for a semantic retrieval query."""
        cleaned = (text or "").strip()
        if not cleaned:
            raise EmbeddingProviderError("Cannot embed empty search query.")
        vectors = self._post_embed([f"search_query: {cleaned}"])
        return vectors[0]


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Instantiate the configured local Ollama embedding provider."""
    return OllamaEmbeddingProvider(settings)
