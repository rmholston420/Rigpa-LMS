"""
rigpa.domains.goals.models — Goal and GoalStep ORM models.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, ForeignKey, Integer, JSON, String, Text

from rigpa.db.base import Base, TimestampMixin


class Goal(Base, TimestampMixin):
    __tablename__ = "goals"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="pending", nullable=False, index=True)
    priority = Column(Integer, default=5, nullable=False)
    context_json = Column(JSON, nullable=True)
    result_json = Column(JSON, nullable=True)


class GoalStep(Base, TimestampMixin):
    __tablename__ = "goal_steps"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    goal_id = Column(String(36), ForeignKey("goals.id"), nullable=False, index=True)
    step_number = Column(Integer, nullable=False)
    adapter_name = Column(String(100), nullable=False)
    status = Column(String(50), default="pending", nullable=False)
    input_json = Column(JSON, nullable=True)
    output_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
