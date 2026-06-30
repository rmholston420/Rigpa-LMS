"""
rigpa_lms.domains.practice.service — Buddhist practice business logic.
"""
from __future__ import annotations

from typing import List
from uuid import UUID

import structlog
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.domains.practice.models import PracticeArc, PracticeSession
from rigpa_lms.domains.practice.schemas import (
    PracticeArcCreate,
    PracticeArcResponse,
    PracticeSessionCreate,
    PracticeSessionResponse,
    PracticeSessionUpdate,
    PracticeStats,
)

log = structlog.get_logger(__name__)


async def create_session(
    payload: PracticeSessionCreate,
    user_id: UUID,
    session: AsyncSession,
) -> PracticeSessionResponse:
    uid = str(user_id)
    ps = PracticeSession(user_id=uid, **payload.model_dump())
    session.add(ps)
    await session.flush()
    await session.refresh(ps)
    log.info("practice_session_created", user_id=uid, practice_type=payload.practice_type)
    return PracticeSessionResponse.model_validate(ps)


async def list_sessions(
    user_id: UUID,
    session: AsyncSession,
    skip: int = 0,
    limit: int = 50,
) -> List[PracticeSessionResponse]:
    uid = str(user_id)
    result = await session.execute(
        select(PracticeSession)
        .where(PracticeSession.user_id == uid)
        .order_by(PracticeSession.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return [PracticeSessionResponse.model_validate(r) for r in result.scalars().all()]


async def get_session(
    session_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> PracticeSessionResponse:
    result = await session.execute(
        select(PracticeSession).where(
            PracticeSession.id == str(session_id),
            PracticeSession.user_id == str(user_id),
        )
    )
    ps = result.scalars().first()
    if not ps:
        raise HTTPException(status_code=404, detail="Practice session not found.")
    return PracticeSessionResponse.model_validate(ps)


async def update_session(
    session_id: UUID,
    payload: PracticeSessionUpdate,
    user_id: UUID,
    session: AsyncSession,
) -> PracticeSessionResponse:
    result = await session.execute(
        select(PracticeSession).where(
            PracticeSession.id == str(session_id),
            PracticeSession.user_id == str(user_id),
        )
    )
    ps = result.scalars().first()
    if not ps:
        raise HTTPException(status_code=404, detail="Practice session not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ps, field, value)
    await session.flush()
    await session.refresh(ps)
    return PracticeSessionResponse.model_validate(ps)


async def create_arc(
    payload: PracticeArcCreate,
    user_id: UUID,
    session: AsyncSession,
) -> PracticeArcResponse:
    uid = str(user_id)
    arc = PracticeArc(user_id=uid, **payload.model_dump())
    session.add(arc)
    await session.flush()
    await session.refresh(arc)
    log.info("practice_arc_created", user_id=uid, arc_name=payload.name)
    return PracticeArcResponse.model_validate(arc)


async def list_arcs(
    user_id: UUID,
    session: AsyncSession,
) -> List[PracticeArcResponse]:
    uid = str(user_id)
    result = await session.execute(
        select(PracticeArc)
        .where(PracticeArc.user_id == uid)
        .order_by(PracticeArc.created_at.desc())
    )
    return [PracticeArcResponse.model_validate(r) for r in result.scalars().all()]


async def get_stats(
    user_id: UUID,
    session: AsyncSession,
) -> PracticeStats:
    uid = str(user_id)
    total_result = await session.execute(
        select(
            func.count(PracticeSession.id),
            func.coalesce(func.sum(PracticeSession.duration_minutes), 0),
            func.avg(PracticeSession.quality_score),
        ).where(PracticeSession.user_id == uid)
    )
    row = total_result.one()
    arc_result = await session.execute(
        select(func.count(PracticeArc.id)).where(
            PracticeArc.user_id == uid,
            PracticeArc.is_active == True,  # noqa: E712
        )
    )
    active_arcs = arc_result.scalar_one()
    return PracticeStats(
        total_sessions=row[0] or 0,
        total_minutes=row[1] or 0,
        average_quality=row[2],
        active_arcs=active_arcs or 0,
    )
