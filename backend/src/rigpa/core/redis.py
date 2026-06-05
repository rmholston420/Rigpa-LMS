"""
rigpa.core.redis
─────────────────
Async Redis client (redis-py with hiredis accelerator).
"""
from __future__ import annotations

import redis.asyncio as aioredis

from rigpa.core.config import settings
from rigpa.core.logging import get_logger

log = get_logger(__name__)

__all__ = ["get_redis", "check_redis_health", "close_redis"]

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Return the process-level async Redis singleton (lazy init)."""
    global _redis  # noqa: PLW0603
    if _redis is None:
        _redis = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _redis


async def close_redis() -> None:
    global _redis  # noqa: PLW0603
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def check_redis_health() -> bool:
    try:
        pong = await get_redis().ping()
        return pong is True
    except Exception as exc:
        log.error("redis_health_check_failed", error=str(exc))
        return False


async def get_redis_dep() -> aioredis.Redis:
    """FastAPI dependency that yields the Redis singleton."""
    return get_redis()
