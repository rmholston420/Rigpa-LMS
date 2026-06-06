"""tests/test_dashboard.py — Dashboard service unit tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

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

    # Patch internal methods to avoid DB
    svc._get_active_goals = AsyncMock(return_value=[])
    svc._get_recent_sessions = AsyncMock(return_value=[])
    svc._get_system_health = AsyncMock(
        return_value=SystemHealthSummary(
            database="ok", redis="ok", neo4j="ok", llm="ok", overall="ok"
        )
    )
    svc._get_practice_streak = AsyncMock(return_value=7)
    svc._count_completed_goals = AsyncMock(return_value=42)

    payload = await svc.get_dashboard(user_id)

    assert isinstance(payload, DashboardPayload)
    assert payload.user_id == user_id
    assert payload.practice_streak_days == 7
    assert payload.total_goals_completed == 42
    assert payload.system_health.overall == "ok"
    assert isinstance(payload.generated_at, datetime)
