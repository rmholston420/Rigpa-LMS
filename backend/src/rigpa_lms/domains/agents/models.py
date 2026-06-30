"""
rigpa_lms.domains.agents.models — AgentDefinition, AgentRun ORM models.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.types import JSON as SAJSON
from sqlalchemy.orm import Mapped, mapped_column

from rigpa_lms.db.base import Base, TimestampMixin


class AgentDefinition(Base, TimestampMixin):
    __tablename__ = "agent_definitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    capabilities: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    config_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)


class AgentRun(Base, TimestampMixin):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id: Mapped[str] = mapped_column(String(36), ForeignKey("agent_definitions.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    input_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    output_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    goal_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("goals.id"), nullable=True)
