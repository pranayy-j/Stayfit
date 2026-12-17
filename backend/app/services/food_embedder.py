"""Embed food names with Voyage AI, to find a food already in the calorie chart by meaning.

Uses the voyageai SDK directly, not langchain-voyageai: that wrapper (0.4.1) calls the
synchronous tokenizer for every text inside its async methods (the first call downloads a
Hugging Face tokenizer, blocking the event loop) and builds its client with no retries and no
timeout, with no setting to change either.
"""

import logging
from collections.abc import Sequence
from typing import Literal

from voyageai.client_async import AsyncClient
from voyageai.error import VoyageError

from app.config import settings
from app.models.food_name import EMBEDDING_DIMENSIONS

logger = logging.getLogger(__name__)

MODEL = "voyage-4"
TIMEOUT_SECONDS = 30.0
# Retries after the first try; the SDK retries rate limits, 5xx and timeouts with backoff.
MAX_RETRIES = 3


class EmbeddingError(Exception):
    """Voyage could not embed the texts (misconfiguration or API failure)."""


_client: AsyncClient | None = None


def _get_client() -> AsyncClient:
    global _client
    if _client is None:
        if not settings.voyage_api_key:
            raise EmbeddingError("VOYAGE_API_KEY is not configured")
        _client = AsyncClient(
            api_key=settings.voyage_api_key, max_retries=MAX_RETRIES, timeout=TIMEOUT_SECONDS
        )
    return _client


async def close_client() -> None:
    # The SDK opens an HTTP session per request, so there is nothing to close.
    global _client
    _client = None


async def _embed(
    texts: Sequence[str], input_type: Literal["query", "document"]
) -> list[list[float]]:
    if not texts:
        return []
    try:
        result = await _get_client().embed(
            list(texts),
            model=MODEL,
            input_type=input_type,
            output_dimension=EMBEDDING_DIMENSIONS,
        )
    except VoyageError as e:
        # The type only: messages can carry the texts, which are user content.
        raise EmbeddingError(type(e).__name__) from e
    if len(result.embeddings) != len(texts):
        raise EmbeddingError(f"Voyage returned {len(result.embeddings)} of {len(texts)} embeddings")
    logger.debug("Embedded %d %ss with %s", len(texts), input_type, MODEL)
    return result.embeddings


async def embed_queries(names: Sequence[str]) -> list[list[float]]:
    """Embed new food names, to search the chart with. Raises EmbeddingError."""
    return await _embed(names, "query")


async def embed_names(names: Sequence[str]) -> list[list[float]]:
    """Embed names of chart foods, to be stored and searched. Raises EmbeddingError."""
    return await _embed(names, "document")
