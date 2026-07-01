"""``notes_ingest_jobs`` — async ingestion job tracker (Phase 2 §5, Slice 2.4).

Not present in Gnosis-KB; introduced in Rigpa-LMS to make ingest
crash-resumable (cybernetic recovery contract per Slice 2.6/2.12). A row is
created on upload with ``state='QUEUED'``, transitions through
``PROCESSING`` \u2192 ``PARSED`` \u2192 ``EMBEDDED`` \u2192 ``LINKED`` \u2192 ``DONE``, and
records ``FAILED`` with ``error_detail`` if any step raises.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import CHAR, BigInteger, DateTime, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class NoteIngestJob(Base):
    """Tracks one ingest attempt for an uploaded file."""

    __tablename__ = "notes_ingest_jobs"

    # Python-side ``default=uuid.uuid4`` ensures every new row has a PK
    # populated before flush without a DB round-trip. The Postgres
    # ``server_default`` is retained so hand-authored INSERTs still get a
    # UUID (e.g. ``psql`` / migrations replaying legacy data).
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    # Nullable until ingest succeeds and a ``Note`` row is written.
    note_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'QUEUED'"),
        doc="One of: QUEUED, PROCESSING, PARSED, EMBEDDED, LINKED, DONE, FAILED.",
    )
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        Index("ix_notes_ingest_jobs_state", "state"),
        Index("ix_notes_ingest_jobs_content_hash", "content_hash"),
        Index("ix_notes_ingest_jobs_created_at_desc", text("created_at DESC")),
    )


__all__ = ["NoteIngestJob"]
