"""
rigpa_lms.domains.goals.models — Goal and GoalStep ORM models.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.types import JSON as SAJSON
from sqlalchemy.orm import Mapped, mapped_column

from rigpa_lms.db.base import Base, TimestampMixin


class Goal(Base, TimestampMixin):
    __tablename__ = "goals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    context_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    result_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)


class GoalStep(Base, TimestampMixin):
    __tablename__ = "goal_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    goal_id: Mapped[str] = mapped_column(String(36), ForeignKey("goals.id"), nullable=False, index=True)
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    adapter_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    input_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    output_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
