"""APEX domain event schemas — v1 (Phase 1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "IntentionApprovedPayload",
    "IntentionProposedPayload",
    "ResourceDepletedPayload",
]


class IntentionProposedPayload(BaseModel):
    """``apex.intention.proposed`` — fired by ChangeApprovalProtocol.propose()."""

    model_config = ConfigDict(extra="forbid")

    intention_id: str = Field(min_length=1)
    proposing_domain: str = Field(min_length=1)
    delta: dict[str, Any] = Field(default_factory=dict)
    tier: str = Field(min_length=1, description="ChangeApprovalTier value")
    proposed_at: datetime


class IntentionApprovedPayload(BaseModel):
    """``apex.intention.approved`` — fired by APEX after user or AUTONOMOUS approval."""

    model_config = ConfigDict(extra="forbid")

    intention_id: str = Field(min_length=1)
    approval_id: str = Field(min_length=1)
    approved_by: str = Field(min_length=1, description="'user' or 'autonomous'")
    approved_at: datetime


class ResourceDepletedPayload(BaseModel):
    """``apex.resource.depleted`` — fired when current_balance crosses zero."""

    model_config = ConfigDict(extra="forbid")

    resource_kind: str = Field(
        min_length=1,
        description="time | money | attention | compute | knowledge | energy",
    )
    resource_id: str = Field(min_length=1)
    balance_at_depletion: float
    unit: str = Field(min_length=1)
    depleted_at: datetime
