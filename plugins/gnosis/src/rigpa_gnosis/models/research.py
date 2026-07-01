"""Declarative ORM models for Gnosis research-pipeline tables (Slice 4.4).

Mirrors the ``gnosis_a00002_research_tables`` Alembic migration one-for-one:

* :class:`ResearchThread` — one row per user research invocation.
* :class:`ResearchStage`  — one row per (thread, stage) pair.

Design notes
------------

* We reuse the shared ``rigpa.db.base.Base`` declarative base (same as
  Knowsys' ``Note`` model) so the kernel-level ``AsyncSession`` machinery
  sees these tables in its metadata without a second registry.
* ADR-007 forbids cross-plugin FKs; both tables here are Gnosis-owned so
  the within-plugin ``research_stages.thread_id → research_threads.thread_id``
  FK is permitted.
* ``thread_id`` is a plain ``String(64)`` (the ``uuid4().hex`` string
  LangGraph will key its checkpoint by), not a UUID column. This matches
  the migration and sidesteps a driver-level ``bytes``/``str`` round-trip
  in the ``ON CONFLICT`` path Slice 4.3 exercised.
* ``payload_json`` is text (JSON serialised at the application layer) so
  the same shape works on Postgres and SQLite CI runs.
* The single ``UniqueConstraint(thread_id, stage)`` matches
  ``uq_research_stages_thread_stage`` from the migration — the SCOPE node
  and SEARCH node both key their upserts off it.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import CHAR, DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

__all__ = ["ResearchStage", "ResearchThread"]


class ResearchThread(Base):
    """One research thread (a single user invocation of the pipeline).

    Attributes:
        thread_id: Durable identifier for the thread; also the LangGraph
            checkpoint key. Stored as ``String(64)`` (see module docstring).
        raw_query: The user's original question, unchanged.
        created_at: Row insert timestamp.
        updated_at: Last-touched timestamp; refreshed by the caller when
            a new stage lands.
    """

    __tablename__ = "research_threads"

    thread_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    raw_query: Mapped[str] = mapped_column(Text, nullable=False)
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

    stages: Mapped[list[ResearchStage]] = relationship(
        "ResearchStage",
        back_populates="thread",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ResearchStage(Base):
    """One (thread, stage) pair — a single completed pipeline stage.

    Retries overwrite in place via ``ON CONFLICT (thread_id, stage) DO
    UPDATE`` at the SQL layer; the ORM equivalent is
    :func:`sqlalchemy.dialects.postgresql.insert(...).on_conflict_do_update`.
    Slice 4.4 nodes still perform the upsert inside their persistence
    helpers (see :py:meth:`ResearchScopeNode._persist_stage`).

    Attributes:
        id: Server-generated UUID primary key.
        thread_id: FK → ``research_threads.thread_id``.
        stage: One of ``SCOPE`` / ``SEARCH`` / ``SYNTHESIZE`` /
            ``VALIDATE`` / ``CRITIQUE`` / ``DELIVER``.
        status: ``COMPLETE`` or ``ERROR``.
        scope_hash: sha256 hex of the frozen :class:`ResearchScope`.
            Nullable per the migration; every SCOPE row sets it, downstream
            stages inherit it via the LangGraph state.
        payload_json: JSON-encoded stage payload (``ResearchScope`` for
            SCOPE, a list of :class:`SearchResult` for SEARCH, etc.).
        completed_at: Wall-clock timestamp of stage completion.
        created_at: Row insert timestamp.
    """

    __tablename__ = "research_stages"
    __table_args__ = (
        UniqueConstraint("thread_id", "stage", name="uq_research_stages_thread_stage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    thread_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_threads.thread_id", ondelete="CASCADE"),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    payload_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'{}'"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )

    thread: Mapped[ResearchThread] = relationship(
        "ResearchThread",
        back_populates="stages",
        lazy="joined",
    )
