"""
rigpa.domains.agents.models — AgentDefinition, AgentRun ORM models.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, ForeignKey, JSON, String, Text

from rigpa.db.base import Base, TimestampMixin


class AgentDefinition(Base, TimestampMixin):
    __tablename__ = "agent_definitions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    capabilities = Column(JSON, nullable=True)  # list of capability strings
    config_json = Column(JSON, nullable=True)


class AgentRun(Base, TimestampMixin):
    __tablename__ = "agent_runs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_id = Column(String(36), ForeignKey("agent_definitions.id"), nullable=False, index=True)
    status = Column(String(50), default="pending", nullable=False)
    input_json = Column(JSON, nullable=True)
    output_json = Column(JSON, nullable=True)
    goal_id = Column(String(36), ForeignKey("goals.id"), nullable=True)
