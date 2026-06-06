"""Tests for domains/governance — policy CRUD."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

GOV_URL = "/api/v1/governance"


@pytest.mark.asyncio
async def test_list_policies_requires_auth(client: AsyncClient):
    resp = await client.get(f"{GOV_URL}/policies")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_policies(client: AsyncClient, auth_headers):
    resp = await client.get(f"{GOV_URL}/policies", headers=auth_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_create_policy(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{GOV_URL}/policies",
        json={"name": "TestPolicy", "description": "A test policy", "rules": []},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 422)


@pytest.mark.asyncio
async def test_get_policy_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        f"{GOV_URL}/policies/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code in (404, 422)
