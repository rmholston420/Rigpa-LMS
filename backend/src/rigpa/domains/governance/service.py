"""
rigpa.domains.governance.service — VSMGovernanceService, ConstitutionService, AuditService.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.governance.models import AuditEntry, ConstitutionRule
from rigpa.domains.governance.schemas import (
    AuditEntryResponse,
    ConstitutionRuleCreate,
    ConstitutionRuleResponse,
    VSMStatusResponse,
)

log = structlog.get_logger(__name__)


class VSMGovernanceService:
    """Manages system viability levels (VSM 1–5)."""

    async def status(self) -> VSMStatusResponse:
        from rigpa.domains.goals.supervisor import get_supervisor
        supervisor = get_supervisor()
        active = len(supervisor.active_goal_ids())
        return VSMStatusResponse(active_goals=active)


class ConstitutionService:
    """Stores and evaluates system rules/constraints."""

    async def create_rule(
        self,
        payload: ConstitutionRuleCreate,
        session: AsyncSession,
    ) -> ConstitutionRuleResponse:
        rule = ConstitutionRule(**payload.model_dump())
        session.add(rule)
        await session.flush()
        await session.refresh(rule)
        return ConstitutionRuleResponse.model_validate(rule)

    async def list_rules(
        self,
        session: AsyncSession,
    ) -> List[ConstitutionRuleResponse]:
        result = await session.execute(select(ConstitutionRule))
        return [ConstitutionRuleResponse.model_validate(r) for r in result.scalars().all()]


class AuditService:
    """Logs all privileged operations to the audit trail."""

    async def log(
        self,
        actor_id: str,
        action: str,
        resource: Optional[str],
        details: Optional[Dict[str, Any]],
        session: AsyncSession,
    ) -> None:
        entry = AuditEntry(
            actor_id=actor_id,
            action=action,
            resource=resource,
            details_json=details,
        )
        session.add(entry)
        await session.flush()
        log.info("audit_logged", actor=actor_id, action=action)

    async def get_log(
        self,
        session: AsyncSession,
        limit: int = 100,
    ) -> List[AuditEntryResponse]:
        result = await session.execute(
            select(AuditEntry)
            .order_by(AuditEntry.created_at.desc())
            .limit(limit)
        )
        return [AuditEntryResponse.model_validate(e) for e in result.scalars().all()]
