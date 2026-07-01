"""rigpa.core.secrets_meta_model — Secrets metadata table (Group C / ADR-012).

This module declares the :class:`SecretsMeta` ORM. It stores *metadata only*
about secrets — never the raw secret values themselves. The encrypted blob
lives in ``infra/secrets/secrets.age`` (Group I); this table tracks
``key_name``, last-rotation timestamp, and a SHA-256 ``checksum`` of the
encrypted blob so callers can detect rotations without decrypting.

Group I builds the encrypt/decrypt module and rotation CLI; Group C only lays
the ORM + migration so the schema is ready when those land.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, String

from rigpa.db.base import Base

__all__ = ["SecretsMeta"]


class SecretsMeta(Base):
    """Metadata for an age-encrypted secret (ADR-012).

    NEVER store raw secret values in this table. ``checksum`` is the
    SHA-256 hex digest of the encrypted blob, used to detect rotations.
    """

    __tablename__ = "secrets_meta"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    key_name = Column(String(128), nullable=False, unique=True)
    last_rotated_at = Column(DateTime(timezone=True), nullable=True)
    checksum = Column(String(64), nullable=True)
