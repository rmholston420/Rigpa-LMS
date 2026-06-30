"""
rigpa_lms.domains.agents.service — agent registry business logic.
"""
from __future__ import annotations

from typing import List

import structlog
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.domains.agents.models import AgentDefinition, AgentRun
from rigpa_lms.domains.agents.schemas import (
    AgentCreate,
    AgentResponse,
    AgentRunRequest,
    AgentRunResponse,
)

log = structlog.get_logger(__name__)


async def register_agent(
    payload: AgentCreate,
    session: AsyncSession,
) -> AgentResponse:
    agent = AgentDefinition(**payload.model_dump())
    session.add(agent)
    await session.flush()
    await session.refresh(agent)
    return AgentResponse.model_validate(agent)


async def list_agents(session: AsyncSession) -> List[AgentResponse]:
    result = await session.execute(
        select(AgentDefinition).order_by(AgentDefinition.name)
    )
    return [AgentResponse.model_validate(a) for a in result.scalars().all()]


async def run_agent(
    agent_id: str,
    payload: AgentRunRequest,
    session: AsyncSession,
) -> AgentRunResponse:
    result = await session.execute(
        select(AgentDefinition).where(AgentDefinition.id == agent_id)
    )
    agent = result.scalars().first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")

    run = AgentRun(
        agent_id=agent_id,
        status="running",
        input_json=payload.input_json,
        goal_id=payload.goal_id,
    )
    session.add(run)
    await session.flush()

    # Dispatch to the adapter matching the agent name (if any)
    try:
        from rigpa_lms.domains.goals.adapters import ADAPTER_REGISTRY
        adapter_cls = ADAPTER_REGISTRY.get(agent.name)
        if adapter_cls:
            output = await adapter_cls().run(payload.input_json or {})
        else:
            output = {"note": "no adapter registered for this agent"}
        run.status = "completed"
        run.output_json = output
    except Exception as exc:
        run.status = "failed"
        run.output_json = {"error": str(exc)}

    await session.flush()
    await session.refresh(run)
    return AgentRunResponse.model_validate(run)


async def list_runs(
    agent_id: str,
    session: AsyncSession,
) -> List[AgentRunResponse]:
    result = await session.execute(
        select(AgentRun).where(AgentRun.agent_id == agent_id).order_by(AgentRun.created_at.desc())
    )
    return [AgentRunResponse.model_validate(r) for r in result.scalars().all()]


async def get_run(
    run_id: str,
    session: AsyncSession,
) -> AgentRunResponse:
    result = await session.execute(
        select(AgentRun).where(AgentRun.id == run_id)
    )
    run = result.scalars().first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return AgentRunResponse.model_validate(run)
