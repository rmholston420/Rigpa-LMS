"""
rigpa.domains.gnosis.service — Thin service layer over the Gnosis pipeline.

The router imports `service` from this package; this module delegates
real work to `pipeline.py` so the router stays thin.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.gnosis import pipeline
from rigpa.domains.gnosis.schemas import ResearchJobResponse, ResearchRequest


async def start_research(
    payload: ResearchRequest,
    user_id: UUID,
    session: AsyncSession,
) -> ResearchJobResponse:
    return await pipeline.start_research(payload, user_id, session)


async def get_research(
    job_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> ResearchJobResponse:
    return await pipeline.get_research(job_id, user_id, session)


async def stream_research(job_id: UUID, websocket: WebSocket) -> None:
    await pipeline.stream_research(job_id, websocket)
