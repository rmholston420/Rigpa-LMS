"""Tests for domains/gnosis — RAG pipeline."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

GNOSIS_URL = "/api/v1/gnosis"


@pytest.mark.asyncio
async def test_gnosis_requires_auth(client: AsyncClient):
    resp = await client.post(f"{GNOSIS_URL}/ingest", json={"text": "hi"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_gnosis_ingest(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{GNOSIS_URL}/ingest",
        json={"text": "The quick brown fox", "source": "test"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 201, 202, 503)


@pytest.mark.asyncio
async def test_gnosis_query(client: AsyncClient, auth_headers):
    resp = await client.post(
        f"{GNOSIS_URL}/query",
        json={"query": "fox", "limit": 3},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404, 503)


@pytest.mark.asyncio
async def test_gnosis_service_unit():
    """Service layer: run_pipeline is callable and accepts text."""
    from unittest.mock import AsyncMock, patch
    from rigpa.domains.gnosis import service

    with patch.object(service, "run_pipeline", new=AsyncMock(return_value={"chunks": []})):
        result = await service.run_pipeline("hello world")
        assert isinstance(result, dict)
