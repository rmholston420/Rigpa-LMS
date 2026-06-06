"""Integration tests for the /health and /healthz endpoints.

Uses the ``client`` fixture which mounts the full FastAPI app against an
in-memory SQLite database.  No live Postgres, Redis, or Neo4j is required.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_returns_ok(client: AsyncClient):
    """GET /health must return HTTP 200 with a 'status' key."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data


@pytest.mark.asyncio
async def test_healthz_alias(client: AsyncClient):
    """GET /healthz is an alias for /health and must also return 200."""
    resp = await client.get("/healthz")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_health_status_field_is_string(client: AsyncClient):
    """The 'status' field must be a non-empty string."""
    resp = await client.get("/health")
    data = resp.json()
    assert isinstance(data["status"], str)
    assert len(data["status"]) > 0


@pytest.mark.asyncio
async def test_health_no_auth_required(client: AsyncClient):
    """Health endpoint must be publicly accessible (no Authorization header)."""
    resp = await client.get("/health")
    # Must NOT return 401 or 403
    assert resp.status_code not in (401, 403)


@pytest.mark.asyncio
async def test_healthz_no_auth_required(client: AsyncClient):
    """Healthz alias must also be publicly accessible."""
    resp = await client.get("/healthz")
    assert resp.status_code not in (401, 403)
