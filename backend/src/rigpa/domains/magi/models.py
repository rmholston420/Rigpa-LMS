"""
rigpa.domains.magi.models — Deliberation ORM model.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, JSON, String, Text

from rigpa.db.base import Base, TimestampMixin


class Deliberation(Base, TimestampMixin):
    __tablename__ = "deliberations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), nullable=False, index=True)
    question = Column(Text, nullable=False)
    context_json = Column(JSON, nullable=True)
    caspar_response = Column(Text, nullable=True)
    balthasar_response = Column(Text, nullable=True)
    melchior_response = Column(Text, nullable=True)
    synthesis = Column(Text, nullable=True)
    decision = Column(Text, nullable=True)
    confidence = Column(String(50), nullable=True)
