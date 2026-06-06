"""domains/admin/models.py — Admin domain ORM models."""
from __future__ import annotations

import uuid

from sqlalchemy import Column, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID

from rigpa.db.base import Base, TimestampMixin


class AuditLog(Base, TimestampMixin):
    """Immutable audit log for privileged admin operations."""
    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    action = Column(String(255), nullable=False, index=True)
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String(255), nullable=True)
    detail_json = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
