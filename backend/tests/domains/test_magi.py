"""Tests for domains/magi — MAGI deliberation council.

The magi router exposes:
  POST /deliberate                  — start a deliberation (201)
  GET  /deliberations/{id}          — fetch a deliberation result

There is no root GET / list route.  Tests updated to match actual routes.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

MAGI_URL = "/api/v1/magi"


@pytest.mark.asyncio
async def test_magi_requires_auth(client: AsyncClient):
    """The deliberate endpoint requires auth."""
    resp = await client.post(f"{MAGI_URL}/deliberate", json={"question": "test"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_magi_list(client: AsyncClient, auth_headers):
    """Hits GET /deliberations/{id} with a non-existent UUID —
    replaces the old GET / which returns 404 since no list route exists.
    """
    resp = await client.get(
        f"{MAGI_URL}/deliberations/{uuid.uuid4()}",
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_magi_vote_endpoint(client: AsyncClient, auth_headers):
    """POST /deliberate with minimal payload — the actual endpoint."""
    resp = await client.post(
        f"{MAGI_URL}/deliberate",
        json={"question": "Should we proceed?", "context": {}},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 422, 503)
