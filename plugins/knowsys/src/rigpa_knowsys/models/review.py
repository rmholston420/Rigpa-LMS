"""``notes_review_cards`` \u2014 FSRS spaced repetition scheduler state (Phase 2 \u00a75, ADR-018).

**Substantive scheduler swap** from Gnosis-KB:

- Gnosis-KB used SM-2 (``easiness``, ``interval``, ``repetitions``, ``last_quality``).
- Rigpa-LMS uses **FSRS** per ADR-018: ``stability``, ``difficulty``,
  ``scheduled_days``, ``reps``, ``lapses``, ``state`` \u2208
  {``NEW``, ``LEARNING``, ``REVIEW``, ``RELEARNING``}.

Structural changes:

- Gnosis-KB used ``note_id`` as the PK (one card per note). \u00a75 gives each
  card its own ``id UUID`` PK and treats ``note_id`` as a separately-indexed
  column so a single note can have multiple flashcards (front/back pairs).
- Added ``front`` / ``back`` text columns for the flashcard itself.
- ``due_date`` remains but is now defaulted to ``current_date`` at DB level.
- Added ``last_review TIMESTAMPTZ`` timestamp for the most recent grade event.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from rigpa.db.base import Base
from sqlalchemy import Date, DateTime, Float, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class ReviewCard(Base):
    """One FSRS-scheduled flashcard derived from a note."""

    __tablename__ = "notes_review_cards"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    note_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    front: Mapped[str] = mapped_column(Text, nullable=False)
    back: Mapped[str] = mapped_column(Text, nullable=False)

    # --- FSRS state (ADR-018) --------------------------------------------
    stability: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        server_default=text("0.0"),
    )
    difficulty: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        server_default=text("0.0"),
    )
    scheduled_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    reps: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    lapses: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    state: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'NEW'"),
        doc="One of: NEW, LEARNING, REVIEW, RELEARNING.",
    )

    # --- scheduling ------------------------------------------------------
    due_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        server_default=text("current_date"),
    )
    last_review: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        Index("ix_notes_review_cards_note_id", "note_id"),
        Index("ix_notes_review_cards_due_date", "due_date"),
        Index("ix_notes_review_cards_state", "state"),
    )


__all__ = ["ReviewCard"]
