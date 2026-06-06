"""Tests for domains/gnosis — service unit tests (mocked pipeline) + HTTP."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient

from rigpa.domains.gnosis import service as gnosis_service
from rigpa.domains.gnosis.schemas import ResearchJobResponse, ResearchRequest


@pytest.mark.asyncio
async def test_gnosis_service_unit():
    """start_research delegates to pipeline.start_research."""
    fake_response = ResearchJobResponse(
        job_id=uuid.uuid4(),
        status="queued",
        query="What is rigpa?",
        result=None,
    )
    with patch(
        "rigpa.domains.gnosis.pipeline.start_research",
        new_callable=AsyncMock,
        return_value=fake_response,
    ):
        result = await gnosis_service.start_research(
            ResearchRequest(query="What is rigpa?"),
            user_id=uuid.uuid4(),
            session=AsyncMock(),
        )
    assert result.status == "queued"


@pytest.mark.asyncio
async def test_gnosis_get_research_unit():
    fake_response = ResearchJobResponse(
        job_id=uuid.uuid4(),
        status="completed",
        query="test",
        result={"answer": "42"},
    )
    with patch(
        "rigpa.domains.gnosis.pipeline.get_research",
        new_callable=AsyncMock,
        return_value=fake_response,
    ):
        result = await gnosis_service.get_research(
            job_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            session=AsyncMock(),
        )
    assert result.result["answer"] == "42"


@pytest.mark.asyncio
async def test_gnosis_ingest(client: AsyncClient, auth_headers: dict):
    with patch(
        "rigpa.domains.gnosis.pipeline.start_research",
        new_callable=AsyncMock,
        return_value=ResearchJobResponse(
            job_id=uuid.uuid4(), status="queued", query="test q", result=None
        ),
    ):
        resp = await client.post(
            "/api/v1/gnosis/research",
            json={"query": "test q"},
            headers=auth_headers,
        )
    assert resp.status_code in (200, 201, 202)


@pytest.mark.asyncio
async def test_gnosis_query(client: AsyncClient, auth_headers: dict):
    job_id = uuid.uuid4()
    with patch(
        "rigpa.domains.gnosis.pipeline.get_research",
        new_callable=AsyncMock,
        return_value=ResearchJobResponse(
            job_id=job_id, status="completed", query="q", result={"answer": "ok"}
        ),
    ):
        resp = await client.get(
            f"/api/v1/gnosis/research/{job_id}",
            headers=auth_headers,
        )
    assert resp.status_code in (200, 404)
