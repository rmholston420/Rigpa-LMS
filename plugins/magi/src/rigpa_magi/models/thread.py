"""``magi_threads`` — conversation thread root (Slice 5.9).

A thread groups a sequence of :class:`~rigpa_magi.models.message.MagiMessage`
turns for one principal. ``principal_id`` is a *logical* UUID reference (ADR-007
— no cross-plugin DB FK); there is deliberately no ``ForeignKey`` to any kernel
``users`` table. Soft-delete is a nullable ``archived_at`` timestamp.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import DateTime, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["MagiThread"]


class MagiThread(Base):
    """One conversation thread owned by a single logical principal."""

    __tablename__ = "magi_threads"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    # Logical reference only — NO DB FK (ADR-007). Scopes every thread to its
    # owning principal so history queries can never leak across principals.
    principal_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Soft-delete timestamp; NULL means the thread is active.",
    )
