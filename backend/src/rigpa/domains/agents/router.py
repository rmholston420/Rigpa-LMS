"""
rigpa.domains.agents.router — agent registry API endpoints.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.database import get_session
from rigpa.core.security import get_current_user_id
from rigpa.domains.agents import schemas, service

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("", response_model=schemas.AgentResponse, status_code=201)
async def register(
    payload: schemas.AgentCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.AgentResponse:
    return await service.register_agent(payload, db)


@router.get("", response_model=List[schemas.AgentResponse])
async def list_agents(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.AgentResponse]:
    return await service.list_agents(db)


@router.post("/{agent_id}/run", response_model=schemas.AgentRunResponse)
async def run(
    agent_id: str,
    payload: schemas.AgentRunRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.AgentRunResponse:
    return await service.run_agent(agent_id, payload, db)


@router.get("/{agent_id}/runs", response_model=List[schemas.AgentRunResponse])
async def list_runs(
    agent_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> List[schemas.AgentRunResponse]:
    return await service.list_runs(agent_id, db)


@router.get("/runs/{run_id}", response_model=schemas.AgentRunResponse)
async def get_run(
    run_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_session),
) -> schemas.AgentRunResponse:
    return await service.get_run(run_id, db)
