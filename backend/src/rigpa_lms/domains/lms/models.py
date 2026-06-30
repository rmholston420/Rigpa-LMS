"""domains/lms/models.py — LMS domain ORM models.

Phase 1 scaffold: minimal table definitions (``__tablename__`` + ``id`` PK).
Columns are fleshed out in a later phase. Table names are ``lms_``-prefixed to
avoid colliding with the ``practice`` domain's ``practice_sessions`` table in
the shared ``Base`` metadata.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, String

from rigpa_lms.db.base import Base


class PracticeSession(Base):
    __tablename__ = "lms_practice_sessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class CurriculumLevel(Base):
    __tablename__ = "lms_curriculum_levels"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


class BiofeedbackGate(Base):
    __tablename__ = "lms_biofeedback_gates"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
