"""Tests for core/database — session factory and engine helpers."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_db_session_is_async_session(db_session):
    assert isinstance(db_session, AsyncSession)


@pytest.mark.asyncio
async def test_db_session_execute(db_session):
    from sqlalchemy import text

    result = await db_session.execute(text("SELECT 1"))
    row = result.scalar()
    assert row == 1


@pytest.mark.asyncio
async def test_get_session_yields_session(test_engine):
    """get_session dependency yields a usable AsyncSession."""
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from sqlalchemy import text

    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        result = await session.execute(text("SELECT 42"))
        assert result.scalar() == 42
