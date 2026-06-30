"""domains/gutoe/models.py — GUTOE ORM models.

All PKs and FKs use String(36) (UUID stored as text) to match users.id
which is also String(36) in auth/models.py.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Column, Float, ForeignKey, JSON, String, Text

from rigpa_lms.db.base import Base, TimestampMixin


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
