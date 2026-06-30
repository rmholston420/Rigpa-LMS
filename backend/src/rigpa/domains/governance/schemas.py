"""
rigpa.domains.governance.schemas — Pydantic v2 models.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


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


class MCPTokenMintRequest(BaseModel):
    """Request payload for ``POST /api/v1/governance/mcp/tokens`` (ADR-011a)."""

    model_config = ConfigDict(extra="forbid")

    aud: str = Field(..., min_length=1, description="MCP server audience identifier.")
    scope: List[str] = Field(
        default_factory=list,
        description="OAuth scopes to encode into the token.",
    )
    ttl_seconds: int = Field(
        default=3600,
        gt=0,
        le=86_400,
        description="Token lifetime in seconds; capped at 24 hours.",
    )


class MCPTokenMintResponse(BaseModel):
    """Response payload for the MCP token mint endpoint."""

    model_config = ConfigDict(extra="forbid")

    access_token: str = Field(..., description="Compact-serialization JWT.")
    token_type: str = Field(default="Bearer", description="OAuth 2.0 token type.")
    expires_in: int = Field(..., description="Lifetime in seconds.")
    aud: str = Field(..., description="Audience the token is bound to.")
    scope: str = Field(..., description="Space-separated scopes encoded into the token.")
