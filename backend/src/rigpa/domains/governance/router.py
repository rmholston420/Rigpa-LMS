"""
rigpa.domains.governance.router — governance API endpoints.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.governance import schemas
from rigpa.domains.governance.service import AuditService, ConstitutionService, VSMGovernanceService

router = APIRouter(prefix="/governance", tags=["governance"])

_vsm = VSMGovernanceService()
_constitution = ConstitutionService()
_audit = AuditService()


@router.get("/vsm/status", response_model=schemas.VSMStatusResponse)
async def vsm_status() -> schemas.VSMStatusResponse:
    return await _vsm.status()


@router.post("/constitution/rules", response_model=schemas.ConstitutionRuleResponse, status_code=201)
async def create_rule(
    payload: schemas.ConstitutionRuleCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.ConstitutionRuleResponse:
    result = await _constitution.create_rule(payload, db)
    await _audit.log(user_id, "create_rule", payload.name, None, db)
    return result


@router.get("/audit/log", response_model=List[schemas.AuditEntryResponse])
async def audit_log(
    limit: int = 100,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.AuditEntryResponse]:
    return await _audit.get_log(db, limit=limit)
