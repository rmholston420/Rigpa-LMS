"""``notes_saved_queries`` \u2014 persisted Dataview-style query dashboards.

Ported from ``gnosis.models.saved_query.SavedQuery``. The Phase 2 spec lists
``SavedQuery`` in Slice 2.2's ORM contract (line 240) but does not enumerate
its columns in \u00a75 (unlike the other nine tables). The schema below is the
Gnosis-KB port with these deltas:

- Integer PK \u2192 UUID PK (aligned with sibling tables).
- ``query`` \u2192 ``query_dsl`` (clarity; body is a Dataview-style DSL string).
- ``owner_id`` and the ``User`` relationship dropped (ADR-002 single-user).
- ``updated_at`` gained a DB-side ``onupdate``-style default kept simple
  (Slice 2.4 service layer sets it explicitly on write; DB just seeds).

If \u00a75 is amended to enumerate ``notes_saved_queries`` explicitly in a later
revision, adjust here and update the Slice 2.3 migration in lockstep.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import DateTime, Index, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class SavedQuery(Base):
    """A named, persisted Dataview-style query dashboard."""

    __tablename__ = "notes_saved_queries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    query_dsl: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="Dataview-style DSL string, e.g. FROM 10-zettelkasten WHERE status=draft.",
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''"),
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

    __table_args__ = (Index("ix_notes_saved_queries_name", "name"),)


__all__ = ["SavedQuery"]
