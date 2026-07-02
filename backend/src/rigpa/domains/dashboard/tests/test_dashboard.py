"""tests/test_dashboard.py — Dashboard service unit tests."""
from __future__ import annotations

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from rigpa.domains.dashboard.schemas import (
    ActiveGoalSummary,
    DashboardPayload,
    RecentPracticeSession,
    SystemHealthSummary,
)
from rigpa.domains.dashboard.service import DashboardService


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


@pytest.mark.asyncio
async def test_dashboard_service_returns_payload(mock_session: AsyncMock) -> None:
    user_id = uuid.uuid4()
    svc = DashboardService(mock_session)

    # Use plain async lambdas bound directly — no MethodType so no extra self arg.
    async def _mock_goals(_self: object, _uid: uuid.UUID) -> list[ActiveGoalSummary]:
        return []

    async def _mock_sessions(
        _self: object, _uid: uuid.UUID, limit: int = 5
    ) -> list[RecentPracticeSession]:
        return []

    async def _mock_health(_self: object) -> SystemHealthSummary:
        return SystemHealthSummary(
            database="ok", redis="ok", qdrant="ok", neo4j="ok", llm="ok", overall="ok"
        )

    async def _mock_streak(_self: object, _uid: uuid.UUID) -> int:
        return 7

    async def _mock_count(_self: object, _uid: uuid.UUID) -> int:
        return 42

    import types

    svc._get_active_goals = types.MethodType(_mock_goals, svc)  # type: ignore[method-assign]
    svc._get_recent_sessions = types.MethodType(_mock_sessions, svc)  # type: ignore[method-assign]
    svc._get_system_health = types.MethodType(_mock_health, svc)  # type: ignore[method-assign]
    svc._get_practice_streak = types.MethodType(_mock_streak, svc)  # type: ignore[method-assign]
    svc._count_completed_goals = types.MethodType(_mock_count, svc)  # type: ignore[method-assign]

    payload = await svc.get_dashboard(user_id)

    assert isinstance(payload, DashboardPayload)
    assert payload.user_id == user_id
    assert payload.practice_streak_days == 7
    assert payload.total_goals_completed == 42
    assert payload.system_health.overall == "ok"
    assert payload.system_health.qdrant == "ok"
    assert isinstance(payload.generated_at, datetime)


@pytest.mark.asyncio
async def test_system_health_all_ok(mock_session: AsyncMock) -> None:
    svc = DashboardService(mock_session)
    with (
        patch("rigpa.core.database.check_db_health", AsyncMock(return_value=True)),
        patch("rigpa.core.redis.check_redis_health", AsyncMock(return_value=True)),
        patch("rigpa.core.qdrant.check_qdrant_health", AsyncMock(return_value=True)),
    ):
        health = await svc._get_system_health()

    assert health.database == "ok"
    assert health.redis == "ok"
    assert health.qdrant == "ok"
    assert health.overall == "ok"


@pytest.mark.asyncio
async def test_system_health_qdrant_down_degrades_overall(mock_session: AsyncMock) -> None:
    svc = DashboardService(mock_session)
    with (
        patch("rigpa.core.database.check_db_health", AsyncMock(return_value=True)),
        patch("rigpa.core.redis.check_redis_health", AsyncMock(return_value=True)),
        patch("rigpa.core.qdrant.check_qdrant_health", AsyncMock(return_value=False)),
    ):
        health = await svc._get_system_health()

    assert health.qdrant == "down"
    assert health.overall == "degraded"
