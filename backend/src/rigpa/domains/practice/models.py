"""practice/models.py — PracticeSession and PracticeArc ORM models."""
import uuid

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from rigpa.db.base import Base, TimestampMixin


class PracticeSession(Base, TimestampMixin):
    __tablename__ = "practice_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    practice_type = Column(String(100), nullable=False)
    duration_minutes = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    eeg_session_id = Column(String(255), nullable=True)
    quality_score = Column(Float, nullable=True)


class PracticeArc(Base, TimestampMixin):
    __tablename__ = "practice_arcs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    target_sessions = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
