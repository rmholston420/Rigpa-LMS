"""Core note-related tables for the Knowsys plugin.

Defines ``notes``, ``notes_embeddings``, ``notes_tags``, and
``notes_tag_associations`` (Phase 2 Slice 2.2 §5).

Single-user model per ADR-002 — no ``owner_id`` / ``tenant_id`` / ``namespace``
columns. The kernel ``users.id`` FK is a logical string reference; no DB-level
FK constraint is declared (ADR-007).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from rigpa.db.base import Base
from sqlalchemy import (
    CHAR,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

# ---------------------------------------------------------------------------
# notes
# ---------------------------------------------------------------------------


class Note(Base):
    """Primary note record. See Phase 2 §5 ``notes`` for the column contract."""

    __tablename__ = "notes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # PostgreSQL-generated tsvector for full-text search (`GIN(body_tsv)`).
    body_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', body)", persisted=True),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'note'"),
        doc="One of: 'note', 'folder', 'insight', 'flashcard'.",
    )
    para_folder: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("'00-inbox'"),
    )
    content_hash: Mapped[str | None] = mapped_column(CHAR(64), unique=True, nullable=True)
    external_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    gutoe_concept_urn: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        doc="Populated by Magi in Phase 5; logical URN reference, no cross-plugin FK.",
    )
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
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        doc="Soft-delete timestamp; tombstoned in 80-meta/.",
    )

    __table_args__ = (
        Index("ix_notes_body_tsv_gin", "body_tsv", postgresql_using="gin"),
        Index("ix_notes_para_folder", "para_folder"),
        Index("ix_notes_type", "type"),
        Index("ix_notes_created_at_desc", text("created_at DESC")),
        Index(
            "ix_notes_external_ref",
            "external_ref",
            postgresql_where=text("external_ref IS NOT NULL"),
        ),
    )


# ---------------------------------------------------------------------------
# notes_embeddings — pgvector(768), bge-base-en-v1.5 (ADR-036)
# ---------------------------------------------------------------------------

NOTE_EMBEDDING_DIM = 768


class NoteEmbedding(Base):
    """Dense vector row for a note.

    Populated exclusively via ``EmbeddingService`` (ADR-036 — gnosis is the sole
    embedding authority; Knowsys never imports a concrete embedding client).
    """

    __tablename__ = "notes_embeddings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    # No DB FK constraint (ADR-007); logical reference to ``notes.id``.
    note_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(NOTE_EMBEDDING_DIM),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        server_default=text("'BAAI/bge-base-en-v1.5'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    __table_args__ = (
        # HNSW cosine index for approximate nearest neighbour search.
        Index(
            "ix_notes_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_notes_embeddings_note_id", "note_id"),
    )


# ---------------------------------------------------------------------------
# notes_tags + notes_tag_associations
# ---------------------------------------------------------------------------


class NoteTag(Base):
    """Unique tag name; join table :class:`NoteTagAssoc` links tags to notes."""

    __tablename__ = "notes_tags"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class NoteTagAssoc(Base):
    """Composite-PK association row between ``notes`` and ``notes_tags``.

    Both columns reference tables inside this plugin, so the FK constraints
    are permitted (ADR-007 only forbids cross-plugin FKs).
    """

    __tablename__ = "notes_tag_associations"

    note_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notes.id"),
        primary_key=True,
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notes_tags.id"),
        primary_key=True,
    )

    __table_args__ = (Index("ix_notes_tag_associations_tag_id", "tag_id"),)


__all__ = [
    "NOTE_EMBEDDING_DIM",
    "Note",
    "NoteEmbedding",
    "NoteTag",
    "NoteTagAssoc",
]
