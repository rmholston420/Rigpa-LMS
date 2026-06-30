"""HTTP integration tests for /api/v1/lms/* — Phase 1 scaffold."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_lms_health_200(client):
    resp = await client.get("/api/v1/lms/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"domain": "lms", "status": "ok"}


@pytest.mark.asyncio
async def test_lms_health_unauthenticated(client):
    # health is unauthenticated, like every other domain health route
    resp = await client.get("/api/v1/lms/health")
    assert resp.status_code == 200


def test_lms_models_registered():
    """LMS tables are registered in the shared metadata under lms_* names."""
    from rigpa_lms.db.base import Base

    tables = set(Base.metadata.tables)
    assert "lms_practice_sessions" in tables
    assert "lms_curriculum_levels" in tables
    assert "lms_biofeedback_gates" in tables
