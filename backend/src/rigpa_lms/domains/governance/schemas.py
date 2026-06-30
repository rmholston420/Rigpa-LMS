"""
rigpa_lms.domains.governance.schemas — Pydantic v2 models.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict


class VSMStatusResponse(BaseModel):
    level_1_ops: str = "operational"
    level_2_coord: str = "operational"
    level_3_control: str = "operational"
    level_4_intelligence: str = "operational"
    level_5_policy: str = "operational"
    active_goals: int = 0
    system_viable: bool = True


class ConstitutionRuleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    rule_json: Optional[Dict[str, Any]] = None


class ConstitutionRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str]
    rule_json: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class AuditEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: str
    action: str
    resource: Optional[str]
    details_json: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: datetime


# Router alias
AuditLogEntry = AuditEntryResponse
