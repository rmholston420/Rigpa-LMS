"""domains/gutoe/models.py — GUTOE ORM models."""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Column, Float, ForeignKey, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID

from rigpa.db.base import Base, TimestampMixin


class GutoeHypothesis(Base, TimestampMixin):
    __tablename__ = "gutoe_hypotheses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=False)
    domain = Column(String(100), nullable=False, index=True)
    axioms = Column(JSON, nullable=True)           # list[str]
    context = Column(JSON, nullable=True)          # dict[str, Any]
    verification_score = Column(Float, nullable=True)
    is_falsified = Column(Boolean, default=False, nullable=False)


class GuoteSynthesisJob(Base, TimestampMixin):
    __tablename__ = "gutoe_synthesis_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    question = Column(Text, nullable=False)
    status = Column(String(50), default="pending", nullable=False, index=True)
    stages_completed = Column(JSON, nullable=True)  # list[str]
    result_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
