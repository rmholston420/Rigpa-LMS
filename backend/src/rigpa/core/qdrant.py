"""
rigpa.core.qdrant — Async Qdrant client singleton.

Provides:
    - ``get_qdrant_client()``   lazy singleton accessor
    - ``close_qdrant_client()`` called on app shutdown
"""

from __future__ import annotations

import structlog
from qdrant_client import AsyncQdrantClient

from rigpa.core.config import settings

log = structlog.get_logger(__name__)

_client: AsyncQdrantClient | None = None


def get_qdrant_client() -> AsyncQdrantClient:
    """Return the shared AsyncQdrantClient, creating it on first call."""
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=settings.qdrant_url)
    return _client


async def close_qdrant_client() -> None:
    """Close the Qdrant client on shutdown."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
        log.info("qdrant_client_closed")
