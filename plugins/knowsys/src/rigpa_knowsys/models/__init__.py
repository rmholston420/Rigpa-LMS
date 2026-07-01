"""SQLAlchemy ORM models for the Knowsys plugin (Phase 2 Slice 2.2, §5).

All models inherit from the shared kernel :class:`rigpa.db.base.Base` so
their tables land in the same ``Base.metadata`` the kernel's Alembic env
walks. No cross-plugin foreign keys (ADR-007). No multi-tenant / namespace
columns (ADR-002 spirit — single-user Knowsys vaults).

Import order below is significant: relationship targets must be importable
before back-populated relationships resolve on first ``configure_mappers``.
"""

from __future__ import annotations

from rigpa_knowsys.models.attachment import NoteAttachment
from rigpa_knowsys.models.export import ExportEnvelope
from rigpa_knowsys.models.ingest import NoteIngestJob
from rigpa_knowsys.models.link import NoteLink
from rigpa_knowsys.models.note import Note, NoteEmbedding, NoteTag, NoteTagAssoc
from rigpa_knowsys.models.query import SavedQuery
from rigpa_knowsys.models.review import ReviewCard

__all__ = [
    "ExportEnvelope",
    "Note",
    "NoteAttachment",
    "NoteEmbedding",
    "NoteIngestJob",
    "NoteLink",
    "NoteTag",
    "NoteTagAssoc",
    "ReviewCard",
    "SavedQuery",
]
