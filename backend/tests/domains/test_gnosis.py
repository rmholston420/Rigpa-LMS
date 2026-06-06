"""Tests for domains/gnosis — service unit tests (mocked pipeline) + HTTP."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient

from rigpa.domains.gnosis import service as gnosis_service
from rigpa.domains.gnosis.schemas import (
    ResearchJobResponse,
    ResearchRequest,
    ResearchStatus,
)


def _make_job(
    *,
    status: ResearchStatus = ResearchStatus.pending,
    question: str = "What is rigpa?",
    result_json: dict | None = None,
    user_id: uuid.UUID | None = None,
) -> ResearchJobResponse:
    """Build a valid ResearchJobResponse with all required fields."""
    now = datetime.now(timezone.utc)
    return ResearchJobResponse(
        id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        question=question,
        status=status,
        stages_completed=[],
        result_json=result_json,
        error_message=None,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_gnosis_service_unit():
    """start_research delegates to pipeline.start_research."""
    fake_response = _make_job(status=ResearchStatus.pending, question="What is rigpa?")
    with patch(
        "rigpa.domains.gnosis.pipeline.start_research",
        new_callable=AsyncMock,
        return_value=fake_response,
    ):
        result = await gnosis_service.start_research(
            ResearchRequest(question="What is rigpa?"),
            user_id=uuid.uuid4(),
            session=AsyncMock(),
        )
    assert result.status == ResearchStatus.pending


@pytest.mark.asyncio
async def test_gnosis_get_research_unit():
    fake_response = _make_job(
        status=ResearchStatus.completed,
        question="test",
        result_json={"answer": "42"},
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
    assert result.result_json["answer"] == "42"


@pytest.mark.asyncio
async def test_gnosis_ingest(client: AsyncClient, auth_headers: dict):
    with patch(
        "rigpa.domains.gnosis.pipeline.start_research",
        new_callable=AsyncMock,
        return_value=_make_job(question="test q"),
    ):
        resp = await client.post(
            "/api/v1/gnosis/research",
            json={"question": "test q"},
            headers=auth_headers,
        )
    assert resp.status_code in (200, 201, 202)


@pytest.mark.asyncio
async def test_gnosis_query(client: AsyncClient, auth_headers: dict):
    job_id = uuid.uuid4()
    with patch(
        "rigpa.domains.gnosis.pipeline.get_research",
        new_callable=AsyncMock,
        return_value=_make_job(question="q", result_json={"answer": "ok"}),
    ):
        resp = await client.get(
            f"/api/v1/gnosis/research/{job_id}",
            headers=auth_headers,
        )
    assert resp.status_code in (200, 404)
