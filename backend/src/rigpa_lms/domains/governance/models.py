"""
rigpa_lms.domains.governance.models — ConstitutionRule, AuditEntry ORM models.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Column, JSON, String, Text

from rigpa_lms.db.base import Base, TimestampMixin


class ConstitutionRule(Base, TimestampMixin):
    __tablename__ = "constitution_rules"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    rule_json = Column(JSON, nullable=True)


class AuditEntry(Base, TimestampMixin):
    __tablename__ = "audit_entries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor_id = Column(String(36), nullable=False, index=True)
    action = Column(String(255), nullable=False)
    resource = Column(String(255), nullable=True)
    details_json = Column(JSON, nullable=True)
