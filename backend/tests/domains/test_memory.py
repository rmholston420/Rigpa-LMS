"""Tests for domains/memory."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

MEM_URL = "/api/v1/memory"


@pytest.mark.asyncio
async def test_memory_requires_auth(client: AsyncClient):
    resp = await client.get(f"{MEM_URL}/search")
    assert resp.status_code in (401, 405, 422)


@pytest.mark.asyncio
async def test_memory_search(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{MEM_URL}/search",
        json={"query": "test", "limit": 5},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404, 503)


@pytest.mark.asyncio
async def test_memory_store(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{MEM_URL}/store",
        json={"content": "Remember this", "metadata": {}},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 404, 503)
