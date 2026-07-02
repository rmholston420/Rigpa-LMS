"""``magi_councils`` — one deliberation bound to a triggering message (Slice 5.9).

A council row records how the orchestrator reconciled a single
:class:`~rigpa_magi.schemas.CouncilRequest`: which strategy was requested vs.
actually used (they diverge when e.g. ``ARBITER`` degrades to ``MAJORITY``), the
resolved content, any dissent summary, deadlock/deliberation counters and timing.
Its councillor replies live in
:class:`~rigpa_magi.models.councillor_reply.MagiCouncillorReply`.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import DateTime, ForeignKey, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["MagiCouncil"]


class MagiCouncil(Base):
    """One council deliberation over a triggering user message."""

    __tablename__ = "magi_councils"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    thread_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("magi_threads.id", ondelete="CASCADE"),
        nullable=False,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("magi_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    strategy_requested: Mapped[str] = mapped_column(Text, nullable=False)
    strategy_used: Mapped[str] = mapped_column(Text, nullable=False)
    resolved_content: Mapped[str] = mapped_column(Text, nullable=False)
    dissent_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadlock_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
