"""
rigpa_lms.domains.magi.models — Deliberation ORM model.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import String, Text
from sqlalchemy.types import JSON as SAJSON
from sqlalchemy.orm import Mapped, mapped_column

from rigpa_lms.db.base import Base, TimestampMixin


class Deliberation(Base, TimestampMixin):
    __tablename__ = "deliberations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    context_json: Mapped[Any] = mapped_column(SAJSON, nullable=True)
    caspar_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    balthasar_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    melchior_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    synthesis: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(50), nullable=True)
