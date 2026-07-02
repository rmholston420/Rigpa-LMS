"""
rigpa.core.qdrant — Async Qdrant client singleton.

Provides:
    - ``get_qdrant_client()``    lazy singleton accessor
    - ``check_qdrant_health()``  liveness probe
    - ``close_qdrant_client()``  called on app shutdown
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


async def check_qdrant_health() -> bool:
    """Return True if Qdrant is reachable."""
    try:
        client = get_qdrant_client()
        await client.get_collections()  # lightweight liveness call
        return True
    except Exception as exc:  # noqa: BLE001
        log.error("qdrant_health_check_failed", error=str(exc))
        return False


async def close_qdrant_client() -> None:
    """Close the Qdrant client on shutdown."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
        log.info("qdrant_client_closed")
