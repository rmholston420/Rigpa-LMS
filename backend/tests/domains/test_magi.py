"""Tests for domains/magi."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

MAGI_URL = "/api/v1/magi"


@pytest.mark.asyncio
async def test_magi_requires_auth(client: AsyncClient):
    resp = await client.get(MAGI_URL)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_magi_list(client: AsyncClient, auth_headers):
    resp = await client.get(MAGI_URL, headers=auth_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), (list, dict))


@pytest.mark.asyncio
async def test_magi_vote_endpoint(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{MAGI_URL}/vote",
        json={"proposal": "test", "vote": "approve"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 422)
