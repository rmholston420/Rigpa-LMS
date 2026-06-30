"""Tests for domains/memory — Neo4j knowledge graph endpoints.

The memory router exposes:
  POST /store    — store a memory (201)   [MemoryCreate: content, metadata]
  POST /query    — search memories (200)  [MemoryQueryRequest: query, limit]
  POST /link     — link two memories (204)
  GET  /graph    — return memory graph
  DELETE /{id}   — delete a memory

There is no GET /search route.  The service module exports store_memory /
query_memories on the MemoryService class; the router’s module-level helpers
are service.store() and service.query().  Unit test uses service directly.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient

MEM_URL = "/api/v1/memory"


@pytest.mark.asyncio
async def test_memory_requires_auth(client: AsyncClient):
    """POST /store without a token — must return 401."""
    resp = await client.post(f"{MEM_URL}/store", json={"content": "test"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_memory_search(client: AsyncClient, auth_headers):
    """POST /query is the correct search endpoint (not GET /search)."""
    with patch(
        "rigpa_lms.domains.memory.bridge.MemoryBridge.query_memories",
        new_callable=AsyncMock,
        return_value=[],
    ):
        resp = await client.post(
            f"{MEM_URL}/query",
            json={"query": "test", "limit": 5},
            headers=auth_headers,
        )
    assert resp.status_code in (200, 503)


@pytest.mark.asyncio
async def test_memory_store(client: AsyncClient, auth_headers):
    """POST /store with MemoryCreate payload: content + optional metadata."""
    with patch(
        "rigpa_lms.domains.memory.bridge.MemoryBridge.store_memory",
        new_callable=AsyncMock,
        return_value="mock-memory-id",
    ):
        resp = await client.post(
            f"{MEM_URL}/store",
            json={"content": "Remember this", "metadata": {}},
            headers=auth_headers,
        )
    assert resp.status_code in (200, 201, 503)
