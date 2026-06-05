"""
rigpa.core.database
────────────────────
Async SQLAlchemy engine, session factory, and FastAPI dependency.

Tests override DATABASE_URL with sqlite+aiosqlite:///:memory: via
the override_db_url() context manager.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from rigpa.core.config import settings
from rigpa.core.logging import get_logger

log = get_logger(__name__)

__all__ = [
    "engine",
    "AsyncSessionLocal",
    "get_db",
    "check_db_health",
    "create_all_tables",
    "drop_all_tables",
]


def _make_engine(url: str | None = None):
    db_url = url or settings.database_url
    connect_args = {}
    if "sqlite" in db_url:
        connect_args["check_same_thread"] = False

    return create_async_engine(
        db_url,
        echo=settings.is_development,
        pool_pre_ping=True,
        pool_size=10 if "postgresql" in db_url else 1,
        max_overflow=20 if "postgresql" in db_url else 0,
        connect_args=connect_args,
    )


engine = _make_engine()

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a transactional AsyncSession, rolling back on unhandled exceptions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_db_health() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(__import__("sqlalchemy").text("SELECT 1"))
        return True
    except Exception as exc:
        log.error("db_health_check_failed", error=str(exc))
        return False


async def create_all_tables() -> None:
    """Create all tables from metadata. Used in tests; prod uses Alembic."""
    from rigpa.db.base import Base  # noqa: PLC0415

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_all_tables() -> None:
    """Drop all tables. Tests only."""
    from rigpa.db.base import Base  # noqa: PLC0415

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@asynccontextmanager
async def override_db_url(url: str):
    """Context manager for tests that need a different database URL."""
    import rigpa.core.database as _db_module  # noqa: PLC0415

    old_engine = _db_module.engine
    old_factory = _db_module.AsyncSessionLocal
    new_engine = _make_engine(url)
    new_factory = async_sessionmaker(
        bind=new_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    _db_module.engine = new_engine
    _db_module.AsyncSessionLocal = new_factory
    try:
        yield new_engine, new_factory
    finally:
        await new_engine.dispose()
        _db_module.engine = old_engine
        _db_module.AsyncSessionLocal = old_factory
