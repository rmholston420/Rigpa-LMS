"""practice/service.py — Business logic for practice domain."""
import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.practice.models import PracticeArc, PracticeSession
from rigpa.domains.practice.schemas import (
    PracticeArcCreate,
    PracticeArcResponse,
    PracticeSessionCreate,
    PracticeSessionResponse,
    PracticeSessionUpdate,
    PracticeStats,
)


async def create_session(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: PracticeSessionCreate,
) -> PracticeSessionResponse:
    session = PracticeSession(id=uuid.uuid4(), user_id=user_id, **data.model_dump())
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return PracticeSessionResponse.model_validate(session)


async def list_sessions(
    db: AsyncSession,
    user_id: uuid.UUID,
    skip: int = 0,
    limit: int = 20,
) -> list[PracticeSessionResponse]:
    result = await db.execute(
        select(PracticeSession)
        .where(PracticeSession.user_id == user_id)
        .order_by(PracticeSession.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return [PracticeSessionResponse.model_validate(s) for s in result.scalars().all()]


async def get_session_by_id(
    db: AsyncSession,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
) -> PracticeSessionResponse:
    result = await db.execute(
        select(PracticeSession).where(
            PracticeSession.id == session_id,
            PracticeSession.user_id == user_id,
        )
    )
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return PracticeSessionResponse.model_validate(obj)


async def update_session(
    db: AsyncSession,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    data: PracticeSessionUpdate,
) -> PracticeSessionResponse:
    result = await db.execute(
        select(PracticeSession).where(
            PracticeSession.id == session_id,
            PracticeSession.user_id == user_id,
        )
    )
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(obj, field, value)
    await db.commit()
    await db.refresh(obj)
    return PracticeSessionResponse.model_validate(obj)


async def create_arc(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: PracticeArcCreate,
) -> PracticeArcResponse:
    arc = PracticeArc(id=uuid.uuid4(), user_id=user_id, **data.model_dump())
    db.add(arc)
    await db.commit()
    await db.refresh(arc)
    return PracticeArcResponse.model_validate(arc)


async def list_arcs(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> list[PracticeArcResponse]:
    result = await db.execute(
        select(PracticeArc)
        .where(PracticeArc.user_id == user_id)
        .order_by(PracticeArc.created_at.desc())
    )
    return [PracticeArcResponse.model_validate(a) for a in result.scalars().all()]


async def get_stats(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> PracticeStats:
    count_result = await db.execute(
        select(func.count(PracticeSession.id)).where(PracticeSession.user_id == user_id)
    )
    total_sessions = count_result.scalar() or 0

    minutes_result = await db.execute(
        select(func.sum(PracticeSession.duration_minutes)).where(
            PracticeSession.user_id == user_id
        )
    )
    total_minutes = minutes_result.scalar() or 0

    quality_result = await db.execute(
        select(func.avg(PracticeSession.quality_score)).where(
            PracticeSession.user_id == user_id
        )
    )
    avg_quality = quality_result.scalar()

    type_result = await db.execute(
        select(PracticeSession.practice_type, func.count(PracticeSession.id))
        .where(PracticeSession.user_id == user_id)
        .group_by(PracticeSession.practice_type)
    )
    sessions_by_type = {row[0]: row[1] for row in type_result.all()}

    return PracticeStats(
        total_sessions=total_sessions,
        total_minutes=total_minutes,
        average_quality=avg_quality,
        sessions_by_type=sessions_by_type,
    )
