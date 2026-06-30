"""
rigpa_lms.core.neo4j — Async Neo4j driver singleton.

Provides:
    - ``get_neo4j_driver()``   lazy singleton accessor
    - ``close_neo4j_driver()`` called on app shutdown
"""

from __future__ import annotations

import structlog
from neo4j import AsyncDriver, AsyncGraphDatabase

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)

_driver: AsyncDriver | None = None


def get_neo4j_driver() -> AsyncDriver:
    """Return the shared AsyncDriver, creating it on first call."""
    global _driver
    if _driver is None:
        _driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=("neo4j", settings.neo4j_password),
        )
    return _driver


async def close_neo4j_driver() -> None:
    """Close the Neo4j driver on shutdown."""
    global _driver
    if _driver is not None:
        await _driver.close()
        _driver = None
        log.info("neo4j_driver_closed")
