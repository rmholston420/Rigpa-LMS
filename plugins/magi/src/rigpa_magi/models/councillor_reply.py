"""``magi_councillor_replies`` — one councillor's reply within a council (Slice 5.9).

Records each seated councillor's sanitised response for a
:class:`~rigpa_magi.models.council.MagiCouncil`, including its model, optional
confidence, evidence refs, latency and (for an abstain) an error message. The
``council_id`` index backs the "replies for this council" lookup.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from rigpa.db.base import Base
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["MagiCouncillorReply"]


class MagiCouncillorReply(Base):
    """A single councillor's sanitised reply inside a council deliberation."""

    __tablename__ = "magi_councillor_replies"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    council_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("magi_councils.id", ondelete="CASCADE"),
        nullable=False,
    )
    councillor_id: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    sanitised_content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_refs: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (Index("ix_magi_councillor_replies_council_id", "council_id"),)
