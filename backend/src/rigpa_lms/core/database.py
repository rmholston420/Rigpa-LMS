"""
rigpa_lms.core.database — Async SQLAlchemy engine and session factory.

Provides:
    - ``engine``                async engine singleton
    - ``AsyncSessionLocal``     sessionmaker
    - ``get_session()``         FastAPI dependency (yields an AsyncSession)
    - ``get_session_factory()`` returns the sessionmaker for background tasks
    - ``check_db_health()``     liveness probe used by /health
    - ``close_engine()``        called on app shutdown
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from rigpa_lms.core.config import settings

log = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Engine — created once per process
# ---------------------------------------------------------------------------

_engine_kwargs: dict = {
    "echo": not settings.is_production,
}

# SQLite doesn't support pool_size / max_overflow; PostgreSQL does
if not settings.database_url.startswith("sqlite"):
    _engine_kwargs["pool_size"] = 10
    _engine_kwargs["max_overflow"] = 20

engine = create_async_engine(
    settings.database_url,
    **_engine_kwargs,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Yield a single AsyncSession per request, then close it.

    Usage::

        @router.get("/things")
        async def list_things(session: AsyncSession = Depends(get_session)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the sessionmaker for use in background tasks.

    Background tasks cannot use the ``get_session`` FastAPI dependency
    because they run outside the request/response lifecycle.  Instead,
    they should call this function and open their own session::

        factory = get_session_factory()
        async with factory() as session:
            ...
    """
    return AsyncSessionLocal


# ---------------------------------------------------------------------------
# Health probe
# ---------------------------------------------------------------------------

async def check_db_health() -> bool:
    """Return True if the database is reachable, False otherwise."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        log.error("db_health_check_failed", error=str(exc))
        return False


# ---------------------------------------------------------------------------
# Shutdown
# ---------------------------------------------------------------------------

async def close_engine() -> None:
    """Dispose the engine connection pool on shutdown."""
    await engine.dispose()
    log.info("db_engine_closed")
