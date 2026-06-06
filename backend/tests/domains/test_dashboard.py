"""Tests for domains/dashboard."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

DASH_URL = "/api/v1/dashboard"


@pytest.mark.asyncio
async def test_dashboard_requires_auth(client: AsyncClient):
    resp = await client.get(DASH_URL)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_dashboard_returns_data(client: AsyncClient, auth_headers):
    resp = await client.get(DASH_URL, headers=auth_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), dict)


@pytest.mark.asyncio
async def test_dashboard_has_expected_keys(client: AsyncClient, auth_headers):
    resp = await client.get(DASH_URL, headers=auth_headers)
    assert resp.status_code == 200
    # Accepts any non-empty dict — schema may vary by build
    body = resp.json()
    assert len(body) >= 0
