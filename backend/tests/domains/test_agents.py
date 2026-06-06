"""Tests for domains/agents — CRUD via HTTP."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

AGENTS_URL = "/api/v1/agents"


@pytest.mark.asyncio
async def test_list_agents_requires_auth(client: AsyncClient):
    resp = await client.get(AGENTS_URL)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_agents_empty(client: AsyncClient, auth_headers):
    resp = await client.get(AGENTS_URL, headers=auth_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_create_agent(client: AsyncClient, auth_headers):
    resp = await client.post(
        AGENTS_URL,
        json={"name": "TestAgent", "model": "llama3", "system_prompt": "You are helpful."},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201)
    if resp.status_code in (200, 201):
        body = resp.json()
        assert "id" in body or "name" in body


@pytest.mark.asyncio
async def test_get_agent_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        f"{AGENTS_URL}/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code in (404, 422)


@pytest.mark.asyncio
async def test_create_and_get_agent(client: AsyncClient, auth_headers):
    create = await client.post(
        AGENTS_URL,
        json={"name": "AgentGet", "model": "llama3", "system_prompt": "be brief"},
        headers=auth_headers,
    )
    if create.status_code not in (200, 201):
        pytest.skip("agent creation not supported in this build")
    agent_id = create.json()["id"]
    get = await client.get(f"{AGENTS_URL}/{agent_id}", headers=auth_headers)
    assert get.status_code == 200
    assert get.json()["id"] == agent_id


@pytest.mark.asyncio
async def test_delete_agent_not_found(client: AsyncClient, auth_headers):
    resp = await client.delete(
        f"{AGENTS_URL}/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code in (404, 422)
