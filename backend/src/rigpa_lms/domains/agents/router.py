"""
rigpa_lms.domains.agents.router — Agent registry endpoints.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.core.database import get_session
from rigpa_lms.core.security import get_current_user_id
from rigpa_lms.domains.agents import schemas, service

router = APIRouter()


@router.post("", response_model=schemas.AgentDefinitionResponse, status_code=201)
async def register_agent(
    payload: schemas.AgentDefinitionCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.AgentDefinitionResponse:
    return await service.register_agent(payload, session)


@router.get("", response_model=list[schemas.AgentDefinitionResponse])
async def list_agents(
    session: AsyncSession = Depends(get_session),
) -> list[schemas.AgentDefinitionResponse]:
    return await service.list_agents(session)


@router.post("/{agent_id}/run", response_model=schemas.AgentRunResponse, status_code=201)
async def run_agent(
    agent_id: UUID,
    payload: schemas.AgentRunCreate,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> schemas.AgentRunResponse:
    # service.run_agent expects str — convert UUID at the router boundary
    return await service.run_agent(str(agent_id), payload, session)


@router.get("/{agent_id}/runs", response_model=list[schemas.AgentRunResponse])
async def list_runs(
    agent_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> list[schemas.AgentRunResponse]:
    return await service.list_runs(str(agent_id), session)


@router.get("/runs/{run_id}", response_model=schemas.AgentRunResponse)
async def get_run(
    run_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> schemas.AgentRunResponse:
    return await service.get_run(str(run_id), session)
