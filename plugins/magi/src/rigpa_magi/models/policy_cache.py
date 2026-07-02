"""``magi_policy_cache`` — durable snapshot of a loaded constitution (Slice 5.9).

Persists the compiled policy text for a given constitution version so a restart
does not have to recompile from ``IDENTITY.toml``. Exactly one row is expected
to be active at a time; the partial index enforces cheap "current policy"
lookups. This is the durable counterpart to the in-memory ``PolicyCache`` the
5.8 plugin holds — nothing here changes the 5.8 evaluation path.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import Boolean, DateTime, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["MagiPolicyCache"]


class MagiPolicyCache(Base):
    """A cached, versioned constitution policy snapshot."""

    __tablename__ = "magi_policy_cache"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    constitution_version: Mapped[int] = mapped_column(Integer, nullable=False)
    cedar_policy_text: Mapped[str] = mapped_column(Text, nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )

    __table_args__ = (
        # Partial index: cheap lookup of the single active snapshot.
        Index(
            "ix_magi_policy_cache_active",
            "is_active",
            postgresql_where=text("is_active = true"),
        ),
    )
