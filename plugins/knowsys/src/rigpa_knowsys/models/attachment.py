"""``notes_attachments`` — file attachments linked to notes (Phase 2 §5).

Ported from ``gnosis.models.attachment.Attachment`` with these changes:

- Integer PK → UUID PK (§5).
- ``note_id`` bug fixed: was ``String(20)`` in Gnosis-KB, now proper ``UUID``.
- ``filename`` retained (Gnosis-KB's ``original_filename`` was redundant).
- ``file_path`` → ``storage_path`` (§5 naming).
- ``file_size`` (INTEGER) → ``size_bytes`` (BIGINT) — attachments can
  exceed 2 GiB (OCR PDFs, screen recordings).
- ``extracted_text`` dropped — extraction is streamed at read time via
  the ingest pipeline; storing it here duplicated the vault body.
- ``uploaded_at`` → ``created_at``.
- Added ``content_hash CHAR(64) UNIQUE`` for dedup on ingest replay.
- No SQLAlchemy ``relationship()`` — service layer joins on ``note_id``.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import CHAR, BigInteger, DateTime, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class NoteAttachment(Base):
    """A binary attachment (image, audio, PDF) referenced by a note."""

    __tablename__ = "notes_attachments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    note_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        Index("ix_notes_attachments_note_id", "note_id"),
        Index("ix_notes_attachments_content_hash", "content_hash"),
    )


__all__ = ["NoteAttachment"]
