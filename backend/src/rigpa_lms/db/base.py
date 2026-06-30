"""
rigpa_lms.db.base — SQLAlchemy declarative base and shared mixins.

All domain models should inherit from ``Base`` and optionally mix in
``TimestampMixin`` for automatic ``created_at`` / ``updated_at`` tracking.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, String, func
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    Shared declarative base for all SQLAlchemy models.

    Import this in every domain ``models.py``::

        from rigpa_lms.db.base import Base

        class UserModel(Base):
            __tablename__ = "users"
            ...
    """


class TimestampMixin:
    """
    Adds ``created_at`` and ``updated_at`` columns to any model.

    ``server_default`` means the database sets the value on INSERT;
    ``onupdate`` triggers an update on every UPDATE statement.
    """

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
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
