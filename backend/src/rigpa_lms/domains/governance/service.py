"""
rigpa_lms.domains.governance.service — VSMGovernanceService, ConstitutionService, AuditService.

All three services accept an AsyncSession in __init__ (constructor injection)
to match the router’s instantiation pattern:
    svc = VSMGovernanceService(session)
    await svc.get_status()
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.domains.governance.models import AuditEntry, ConstitutionRule
from rigpa_lms.domains.governance.schemas import (
    AuditEntryResponse,
    AuditLogEntry,
    ConstitutionRuleCreate,
    ConstitutionRuleResponse,
    VSMStatusResponse,
)

log = structlog.get_logger(__name__)


class VSMGovernanceService:
    """Manages system viability levels (VSM 1–5)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_status(self) -> VSMStatusResponse:
        """Return VSM status. Alias for legacy `status()` method."""
        return await self.status()

    async def status(self) -> VSMStatusResponse:
        try:
            from rigpa_lms.domains.goals.supervisor import get_supervisor
            supervisor = get_supervisor()
            active = len(supervisor.active_goal_ids())
        except Exception:
            active = 0
        return VSMStatusResponse(active_goals=active)


class ConstitutionService:
    """Stores and evaluates system rules/constraints."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add_rule(
        self,
        payload: ConstitutionRuleCreate,
    ) -> ConstitutionRuleResponse:
        """Create a new constitution rule. Router-facing method."""
        return await self.create_rule(payload, self.session)

    async def create_rule(
        self,
        payload: ConstitutionRuleCreate,
        session: AsyncSession | None = None,
    ) -> ConstitutionRuleResponse:
        session = session or self.session
        rule = ConstitutionRule(**payload.model_dump())
        session.add(rule)
        await session.flush()
        await session.refresh(rule)
        return ConstitutionRuleResponse.model_validate(rule)

    async def list_rules(self) -> List[ConstitutionRuleResponse]:
        result = await self.session.execute(select(ConstitutionRule))
        return [ConstitutionRuleResponse.model_validate(r) for r in result.scalars().all()]


class AuditService:
    """Logs all privileged operations to the audit trail."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log(
        self,
        actor_id: str,
        action: str,
        resource: Optional[str],
        details: Optional[Dict[str, Any]],
    ) -> None:
        entry = AuditEntry(
            actor_id=actor_id,
            action=action,
            resource=resource,
            details_json=details,
        )
        self.session.add(entry)
        await self.session.flush()
        log.info("audit_logged", actor=actor_id, action=action)

    async def get_log(
        self,
        skip: int = 0,
        limit: int = 100,
    ) -> List[AuditLogEntry]:
        """Router-facing method. Returns AuditLogEntry list."""
        result = await self.session.execute(
            select(AuditEntry)
            .order_by(AuditEntry.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return [
            AuditLogEntry.model_validate(e, from_attributes=True)
            for e in result.scalars().all()
        ]
