"""
rigpa.domains.practice.models — PracticeSession, PracticeArc ORM models.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text

from rigpa.db.base import Base, TimestampMixin


class PracticeSession(Base, TimestampMixin):
    __tablename__ = "practice_sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    practice_type = Column(String(100), nullable=False)  # e.g. "dzogchen", "tonglen"
    duration_minutes = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    eeg_session_id = Column(String(255), nullable=True)
    quality_score = Column(Float, nullable=True)


class PracticeArc(Base, TimestampMixin):
    __tablename__ = "practice_arcs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    target_sessions = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
