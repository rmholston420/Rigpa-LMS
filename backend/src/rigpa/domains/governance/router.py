"""
rigpa.domains.governance.router — VSM governance & audit endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.secrets import SecretSettings, load_secrets
from rigpa.core.security import get_current_user_id
from rigpa.domains.governance import schemas, service
from rigpa.domains.governance.mcp_tokens import mint_mcp_token

router = APIRouter()


@router.get("/vsm/status", response_model=schemas.VSMStatusResponse)
async def vsm_status(
    session: AsyncSession = Depends(get_session),
) -> schemas.VSMStatusResponse:
    svc = service.VSMGovernanceService(session)
    return await svc.get_status()


@router.post(
    "/constitution/rules", response_model=schemas.ConstitutionRuleResponse, status_code=201
)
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


@router.post(
    "/mcp/tokens",
    response_model=schemas.MCPTokenMintResponse,
    status_code=201,
)
async def mint_mcp_token_endpoint(
    payload: schemas.MCPTokenMintRequest,
    user_id: str = Depends(get_current_user_id),
    secrets: SecretSettings = Depends(load_secrets),
) -> schemas.MCPTokenMintResponse:
    """Mint an MCP OAuth JWT bound to *aud* on behalf of the caller (ADR-011a).

    The signing secret never leaves :class:`SecretSettings`; the response
    exposes only the compact JWT, its lifetime, audience, and the encoded
    scope string so the caller can echo claims without re-decoding.
    """
    token = mint_mcp_token(
        sub=user_id,
        aud=payload.aud,
        scope=payload.scope,
        secrets=secrets,
        ttl_seconds=payload.ttl_seconds,
    )
    return schemas.MCPTokenMintResponse(
        access_token=token,
        token_type="Bearer",
        expires_in=payload.ttl_seconds,
        aud=payload.aud,
        scope=" ".join(payload.scope),
    )
