"""domains/dashboard/service.py — Dashboard aggregation service."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.dashboard.schemas import (
    ActiveGoalSummary,
    DashboardPayload,
    EEGStatusSummary,
    RecentPracticeSession,
    SystemHealthSummary,
)
from rigpa.domains.goals.models import Goal
from rigpa.domains.practice.models import PracticeSession


class DashboardService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_dashboard(self, user_id: uuid.UUID) -> DashboardPayload:
        active_goals = await self._get_active_goals(user_id)
        recent_sessions = await self._get_recent_sessions(user_id)
        health = await self._get_system_health()
        streak = await self._get_practice_streak(user_id)
        total_completed = await self._count_completed_goals(user_id)

        return DashboardPayload(
            user_id=user_id,
            active_goals=active_goals,
            recent_practice_sessions=recent_sessions,
            system_health=health,
            eeg_status=EEGStatusSummary(connected=False, session_active=False),
            practice_streak_days=streak,
            total_goals_completed=total_completed,
            generated_at=datetime.now(tz=timezone.utc),
        )

    async def _get_active_goals(self, user_id: uuid.UUID) -> list[ActiveGoalSummary]:
        result = await self.session.execute(
            select(Goal)
            .where(Goal.user_id == str(user_id), Goal.status.in_(["pending", "running", "paused"]))
            .order_by(Goal.priority.asc(), Goal.updated_at.desc())
            .limit(10)
        )
        summaries: list[ActiveGoalSummary] = []
        for g in result.scalars():
            # Use __dict__ access via scalars — updated_at is a Mapped[datetime] so
            # cast explicitly for mypy in the pre-Mapped-column transition period.
            summaries.append(
                ActiveGoalSummary(
                    id=uuid.UUID(str(g.id)),
                    title=str(g.title),
                    status=str(g.status),
                    priority=int(g.priority),
                    updated_at=datetime.fromisoformat(str(g.updated_at))
                    if isinstance(g.updated_at, str)
                    else g.updated_at,  # type: ignore[arg-type]
                )
            )
        return summaries

    async def _get_recent_sessions(
        self, user_id: uuid.UUID, limit: int = 5
    ) -> list[RecentPracticeSession]:
        result = await self.session.execute(
            select(PracticeSession)
            .where(PracticeSession.user_id == str(user_id))
            .order_by(PracticeSession.created_at.desc())
            .limit(limit)
        )
        sessions: list[RecentPracticeSession] = []
        for s in result.scalars():
            sessions.append(
                RecentPracticeSession(
                    id=uuid.UUID(str(s.id)),
                    practice_type=str(s.practice_type),
                    duration_minutes=int(s.duration_minutes)
                    if s.duration_minutes is not None
                    else None,
                    quality_score=float(s.quality_score)
                    if s.quality_score is not None
                    else None,
                    created_at=datetime.fromisoformat(str(s.created_at))
                    if isinstance(s.created_at, str)
                    else s.created_at,  # type: ignore[arg-type]
                )
            )
        return sessions

    async def _get_system_health(self) -> SystemHealthSummary:
        from rigpa.core.database import check_db_health
        from rigpa.core.qdrant import check_qdrant_health
        from rigpa.core.redis import check_redis_health

        def _status(ok: bool) -> str:
            return "ok" if ok else "down"

        statuses: dict[str, str] = {
            # Real liveness probes — each helper swallows exceptions and returns
            # False, so a failing check degrades to "down" rather than raising
            # out of the dashboard endpoint.
            "database": _status(await check_db_health()),
            "redis": _status(await check_redis_health()),
            "qdrant": _status(await check_qdrant_health()),
            # neo4j/llm have no cheap health helper yet — placeholder "ok" until
            # live checks exist.
            "neo4j": "ok",
            "llm": "ok",
        }
        overall = "ok" if all(v == "ok" for v in statuses.values()) else "degraded"
        return SystemHealthSummary(
            database=statuses["database"],
            redis=statuses["redis"],
            qdrant=statuses["qdrant"],
            neo4j=statuses["neo4j"],
            llm=statuses["llm"],
            overall=overall,
        )

    async def _get_practice_streak(self, user_id: uuid.UUID) -> int:
        from datetime import date, timedelta

        result = await self.session.execute(
            select(func.date(PracticeSession.created_at))
            .where(PracticeSession.user_id == str(user_id))
            .order_by(func.date(PracticeSession.created_at).desc())
            .distinct()
            .limit(365)
        )
        dates = [r[0] for r in result]
        if not dates:
            return 0
        streak = 0
        current = date.today()
        for d in dates:
            if isinstance(d, str):
                from datetime import date as date_cls
                d = date_cls.fromisoformat(d)
            if d == current or d == current - timedelta(days=streak):
                streak += 1
            else:
                break
        return streak

    async def _count_completed_goals(self, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(Goal)
            .where(Goal.user_id == str(user_id), Goal.status == "completed")
        )
        return result.scalar_one() or 0
