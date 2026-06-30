"""
rigpa_lms.core.qdrant — Async Qdrant client singleton.

Provides:
    - ``get_qdrant_client()``   lazy singleton accessor
    - ``close_qdrant_client()`` called on app shutdown
"""

from __future__ import annotations

import structlog
from qdrant_client import AsyncQdrantClient

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)

_client: AsyncQdrantClient | None = None


def get_qdrant_client() -> AsyncQdrantClient:
    """Return the shared AsyncQdrantClient, creating it on first call."""
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=settings.qdrant_url)
    return _client


async def check_qdrant_health() -> bool:
    """Return True if Qdrant is reachable, False otherwise.

    Non-fatal: callers (e.g. the /health endpoint) treat a False result as a
    degraded-but-acceptable state rather than a hard failure, so test/CI
    environments without a running Qdrant still get a 200 response.
    """
    try:
        await get_qdrant_client().get_collections()
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("qdrant_health_check_failed", error=str(exc))
        return False


async def close_qdrant_client() -> None:
    """Close the Qdrant client on shutdown."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
        log.info("qdrant_client_closed")
