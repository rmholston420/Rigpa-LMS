"""
rigpa.db.base — SQLAlchemy declarative base and shared mixins.

All domain models should inherit from ``Base`` and optionally mix in
``TimestampMixin`` for automatic ``created_at`` / ``updated_at`` tracking.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, String
from sqlalchemy.orm import DeclarativeBase


def _utcnow() -> datetime:
    """Return a timezone-aware UTC timestamp.

    Applied Python-side so defaults work identically across dialects
    (SQLite has no ``now()`` SQL function; Postgres does).
    """
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """
    Shared declarative base for all SQLAlchemy models.

    Import this in every domain ``models.py``::

        from rigpa.db.base import Base

        class UserModel(Base):
            __tablename__ = "users"
            ...
    """


class TimestampMixin:
    """
    Adds ``created_at`` and ``updated_at`` columns to any model.

    Defaults are applied Python-side (``default`` / ``onupdate``) so they
    work uniformly on every backend. The previous ``server_default=func.now()``
    compiled to the SQL ``now()`` function, which exists in Postgres but not
    in SQLite, breaking every INSERT into a timestamped table on SQLite.
    """

    created_at = Column(
        DateTime(timezone=True),
        default=_utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=_utcnow,
        onupdate=_utcnow,
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    """
    Adds a UUID ``id`` primary key column.

    Uses Python-side UUID generation so IDs are available before the
    INSERT is flushed to the database.
    """

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        nullable=False,
    )
