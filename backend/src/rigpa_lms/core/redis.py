"""
rigpa_lms.core.redis — Async Redis client singleton.

Provides:
    - ``get_redis()``          lazy singleton accessor
    - ``check_redis_health()`` liveness probe
    - ``close_redis()``        called on app shutdown
"""

from __future__ import annotations

import structlog
from redis.asyncio import Redis

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)

_redis: Redis | None = None


def get_redis() -> Redis:
    """Return the shared Redis client, creating it on first call."""
    global _redis
    if _redis is None:
        _redis = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis


async def check_redis_health() -> bool:
    """Return True if Redis is reachable."""
    try:
        r = get_redis()
        await r.ping()
        return True
    except Exception as exc:
        log.error("redis_health_check_failed", error=str(exc))
        return False


async def close_redis() -> None:
    """Close the Redis connection on shutdown."""
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
        log.info("redis_closed")
