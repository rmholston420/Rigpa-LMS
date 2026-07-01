"""``notes_export_envelopes`` \u2014 signed vault export ledger (Phase 2 \u00a75, Slice 2.7).

Not present in Gnosis-KB; new in Rigpa-LMS. Each successful export writes
one row containing the JCS-canonicalised envelope hash and its Ed25519
signature so import-side verification can prove the export was produced by
the constitution key (see Slice 2.7, ADR-042/043/044).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from rigpa.db.base import Base
from sqlalchemy import CHAR, DateTime, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class ExportEnvelope(Base):
    """One signed vault-export envelope."""

    __tablename__ = "notes_export_envelopes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    note_count: Mapped[int] = mapped_column(Integer, nullable=False)
    signature: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="Base64-encoded Ed25519 signature over envelope_json_hash.",
    )
    envelope_json_hash: Mapped[str] = mapped_column(
        CHAR(64),
        nullable=False,
        doc="SHA-256 hex digest of the JCS-canonicalised envelope body.",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


__all__ = ["ExportEnvelope"]
