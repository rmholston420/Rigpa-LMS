"""domains/gutoe/models.py — GUTOE ORM models.

All PKs and FKs use String(36) (UUID stored as text) to match users.id
which is also String(36) in auth/models.py.

Group C — Slice 1.C1 added :class:`Axiom` (the GUTOE axiom store backing the
URN-resolved concept space — ADR-015). Group H wires the URN parser, signed
revisions, and seed axioms.
"""
from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    func,
)

from rigpa.db.base import Base, TimestampMixin


class GutoeHypothesis(Base, TimestampMixin):
    __tablename__ = "gutoe_hypotheses"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=False)
    domain = Column(String(100), nullable=False, index=True)
    axioms = Column(JSON, nullable=True)            # list[str]
    context = Column(JSON, nullable=True)           # dict[str, Any]
    verification_score = Column(Float, nullable=True)
    is_falsified = Column(Boolean, default=False, nullable=False)


class GuoteSynthesisJob(Base, TimestampMixin):
    __tablename__ = "gutoe_synthesis_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    question = Column(Text, nullable=False)
    status = Column(String(50), default="pending", nullable=False, index=True)
    stages_completed = Column(JSON, nullable=True)  # list[str]
    result_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)


class Axiom(Base):
    """GUTOE axiom store (ADR-015 — Group C — Slice 1.C1).

    Each row holds one signed, URN-addressable axiom. The URN follows
    ``urn:gutoe:<namespace>:<slug>.v<n>`` (Group H wires the parser). The
    ``content`` column carries the parsed YAML body as a JSON dict.
    """

    __tablename__ = "axioms"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    urn = Column(String(256), nullable=False, unique=True)
    namespace = Column(String(128), nullable=False)
    slug = Column(String(128), nullable=False)
    version = Column(Integer, nullable=False, server_default="1")
    content = Column(JSON, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
