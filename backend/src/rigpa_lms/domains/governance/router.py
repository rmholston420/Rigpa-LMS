"""
rigpa_lms.domains.governance.router — VSM governance & audit endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.governance import schemas, service

router = APIRouter()


@router.get("/vsm/status", response_model=schemas.VSMStatusResponse)
async def vsm_status(
    session: AsyncSession = Depends(get_session),
) -> schemas.VSMStatusResponse:
    svc = service.VSMGovernanceService(session)
    return await svc.get_status()


@router.post("/constitution/rules", response_model=schemas.ConstitutionRuleResponse, status_code=201)
async def add_rule(
    payload: schemas.ConstitutionRuleCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.ConstitutionRuleResponse:
    svc = service.ConstitutionService(session)
    return await svc.add_rule(payload)


@router.get("/audit/log", response_model=list[schemas.AuditLogEntry])
async def audit_log(
    skip: int = 0,
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[schemas.AuditLogEntry]:
    svc = service.AuditService(session)
    return await svc.get_log(skip=skip, limit=limit)
