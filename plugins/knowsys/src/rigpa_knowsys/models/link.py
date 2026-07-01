"""``notes_links`` — directional wikilinks between notes (Phase 2 §5).

Ported from ``gnosis.models.link.Link`` in Gnosis-KB, with the following
substantive changes:

- Integer PK → UUID PK (§5).
- ``source_id`` / ``target_id`` (``String(20)``) → ``source_note_id`` /
  ``target_note_id`` (``UUID``); ``target_note_id`` is now nullable so
  broken links can be recorded without dropping their anchor.
- ``link_text`` → ``anchor_text``; ``link_type`` dropped (Knowsys links
  are always wikilinks — Slice 2.6 formalises the parser).
- Added ``raw_target`` (the original ``[[…]]`` text before resolution) and
  ``is_broken`` boolean so the Slice 2.6 backlink graph can flag orphans.
- Added ``created_at`` timestamp; no cross-plugin FKs (ADR-007) and no
  cascading ``relationship()`` — deletes are managed at service layer.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import Boolean, DateTime, Index, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class NoteLink(Base):
    """A directional wikilink extracted from ``[[target]]`` patterns in note bodies."""

    __tablename__ = "notes_links"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    # Logical reference to ``notes.id`` — no DB FK (ADR-007-consistent
    # single-plugin choice: keep the model surface uniform with cross-plugin
    # references that will exist in later slices).
    source_note_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    target_note_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        doc="NULL if the wikilink is broken (no matching note title).",
    )
    anchor_text: Mapped[str] = mapped_column(Text, nullable=False)
    raw_target: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="Original wikilink target text before resolution (e.g. 'Meditation Notes').",
    )
    is_broken: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        Index("ix_notes_links_source_note_id", "source_note_id"),
        Index(
            "ix_notes_links_target_note_id",
            "target_note_id",
            postgresql_where=text("target_note_id IS NOT NULL"),
        ),
        Index("ix_notes_links_is_broken", "is_broken"),
    )


__all__ = ["NoteLink"]
