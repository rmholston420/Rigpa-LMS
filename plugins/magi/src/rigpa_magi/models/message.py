"""``magi_messages`` — one conversation turn within a thread (Slice 5.9).

Each row is a ``user`` or ``assistant`` turn. Content is the *sanitised* text
(the sandbox strips injection markers before persistence). ``evidence_refs`` and
``tone_directive`` are optional JSONB blobs mirroring the 5.7 evidence and 5.6
tone seams. The composite ``(thread_id, created_at DESC)`` index (D2) backs the
keyset-paginated history query in
:class:`~rigpa_magi.services.message_service.MessageService`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from rigpa.db.base import Base
from sqlalchemy import DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

__all__ = ["MagiMessage"]


class MagiMessage(Base):
    """A single ``user``/``assistant`` turn belonging to a thread."""

    __tablename__ = "magi_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    # Intra-plugin FK is permitted (ADR-007). CASCADE so archiving/deleting a
    # thread reaps its messages.
    thread_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("magi_threads.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(Text, nullable=False, doc="'user' | 'assistant'.")
    content: Mapped[str] = mapped_column(Text, nullable=False, doc="Sanitised turn text.")
    evidence_refs: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    tone_directive: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        # Backs the thread-isolated, newest-first keyset pagination query (D2).
        Index(
            "ix_magi_messages_thread_created_desc",
            "thread_id",
            text("created_at DESC"),
        ),
    )
