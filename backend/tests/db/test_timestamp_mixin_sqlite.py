"""Regression test for the DB-portable ``TimestampMixin`` defaults.

Previously ``TimestampMixin`` used ``server_default=func.now()`` /
``onupdate=func.now()``, which compile to the SQL ``now()`` function. That
function exists in Postgres but NOT in SQLite, so every INSERT/UPDATE into a
timestamped table failed on SQLite with::

    sqlite3.OperationalError: unknown function: now()

CI never caught it because the test job runs against a real Postgres service.
This test reproduces the exact failing scenario on ``sqlite+aiosqlite`` and
asserts both columns are populated (timezone-aware) on insert, and that a
subsequent update bumps ``updated_at``.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import String
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.pool import StaticPool

from rigpa.db.base import Base, TimestampMixin


class _TimestampProbe(TimestampMixin, Base):
    """Minimal model exercising ``TimestampMixin`` in isolation."""

    __tablename__ = "_timestamp_probe"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)


@pytest.mark.asyncio
async def test_timestamp_mixin_populated_on_sqlite() -> None:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        async with engine.begin() as conn:
            await conn.run_sync(_TimestampProbe.metadata.create_all)

        session_factory = async_sessionmaker(engine, expire_on_commit=False)

        async with session_factory() as session:
            row = _TimestampProbe(id="probe-1", name="first")
            session.add(row)
            # The failing path was the flush/INSERT ... RETURNING on SQLite.
            await session.flush()

            assert row.created_at is not None
            assert row.updated_at is not None
            # DateTime(timezone=True) columns must carry tzinfo.
            assert row.created_at.tzinfo is not None
            assert row.updated_at.tzinfo is not None

            created_at = row.created_at
            first_updated_at = row.updated_at

            # Ensure a measurable clock tick so the onupdate bump is visible.
            await asyncio.sleep(0.01)

            row.name = "second"
            await session.flush()

            assert row.updated_at > first_updated_at
            # created_at must remain stable across the update.
            assert row.created_at == created_at
    finally:
        await engine.dispose()
