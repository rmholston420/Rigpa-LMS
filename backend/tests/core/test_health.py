"""Integration tests for the /health and /healthz endpoints.

Uses the ``client`` fixture which mounts the full FastAPI app against an
in-memory SQLite database.  No live Postgres, Redis, or Neo4j is required.

All external dependency checks (DB, Redis) are patched to return True so
the health endpoint always returns 200/ok in test runs.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch


@pytest.fixture(autouse=True)
def _patch_health_checks():
    """Patch all external health-check coroutines to succeed in every test."""
    with (
        patch(
            "rigpa.core.health.check_db_health",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "rigpa.core.health.check_redis_health",
            new_callable=AsyncMock,
            return_value=True,
        ),
    ):
        yield


@pytest.mark.asyncio
async def test_health_returns_ok(client: AsyncClient):
    """GET /health must return HTTP 200 with a 'status' key."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data


@pytest.mark.asyncio
async def test_healthz_alias(client: AsyncClient):
    """GET /healthz is an alias liveness probe and must return 200."""
    resp = await client.get("/healthz")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_health_status_is_ok_when_all_pass(client: AsyncClient):
    """When all checks pass the status field must be 'ok'."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_health_status_field_is_string(client: AsyncClient):
    """The 'status' field must be a non-empty string."""
    resp = await client.get("/health")
    data = resp.json()
    assert isinstance(data["status"], str)
    assert len(data["status"]) > 0


@pytest.mark.asyncio
async def test_health_checks_block_present(client: AsyncClient):
    """The response must contain a 'checks' dict with 'database' and 'redis'."""
    resp = await client.get("/health")
    data = resp.json()
    assert "checks" in data
    assert "database" in data["checks"]
    assert "redis" in data["checks"]


@pytest.mark.asyncio
async def test_health_degraded_when_db_fails(client: AsyncClient):
    """When the DB check fails the endpoint must return 503 with status 'degraded'."""
    with patch(
        "rigpa.core.health.check_db_health",
        new_callable=AsyncMock,
        return_value=False,
    ):
        resp = await client.get("/health")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"


@pytest.mark.asyncio
async def test_health_no_auth_required(client: AsyncClient):
    """Health endpoint must be publicly accessible (no Authorization header)."""
    resp = await client.get("/health")
    assert resp.status_code not in (401, 403)


@pytest.mark.asyncio
async def test_healthz_no_auth_required(client: AsyncClient):
    """Healthz alias must also be publicly accessible."""
    resp = await client.get("/healthz")
    assert resp.status_code not in (401, 403)
