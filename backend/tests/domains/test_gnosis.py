"""Tests for domains/gnosis — service unit tests (mocked pipeline) + HTTP."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from rigpa.domains.gnosis.schemas import (
    ResearchJobResponse,
    ResearchRequest,
    ResearchStatus,
)


def _make_job_response(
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


def _make_pipeline_job(
    *,
    status: ResearchStatus = ResearchStatus.pending,
    question: str = "What is rigpa?",
    job_id: str | None = None,
    user_id: str | None = None,
) -> MagicMock:
    """Build a mock ResearchJob (pipeline internal model)."""
    job = MagicMock()
    job.id = job_id or str(uuid.uuid4())
    job.user_id = user_id or str(uuid.uuid4())
    job.question = question
    job.status = status
    job.synthesis = None
    job.verified_claims = []
    job.sub_questions = []
    job.error = None
    return job


@pytest.mark.asyncio
async def test_gnosis_service_unit():
    """start_research enqueues pipeline.run_research_pipeline and returns pending."""
    from rigpa.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa.domains.gnosis.service.pipeline.run_research_pipeline",
        new_callable=AsyncMock,
    ), patch(
        "rigpa.domains.gnosis.service.asyncio.create_task",
    ):
        result = await gnosis_service.start_research(
            ResearchRequest(question="What is rigpa?"),
            user_id=uuid.uuid4(),
            session=MagicMock(),
        )
    assert result.status == ResearchStatus.pending
    assert result.question == "What is rigpa?"


@pytest.mark.asyncio
async def test_gnosis_get_research_unit():
    """get_research returns a ResearchJobResponse built from pipeline.get_job."""
    from rigpa.domains.gnosis import service as gnosis_service

    job_id = uuid.uuid4()
    fake_job = _make_pipeline_job(
        status=ResearchStatus.completed,
        question="test",
        job_id=str(job_id),
    )
    fake_job.synthesis = "deep answer"
    fake_job.verified_claims = ["claim1"]
    fake_job.sub_questions = ["sub q"]

    with patch(
        "rigpa.domains.gnosis.service.pipeline.get_job",
        return_value=fake_job,
    ):
        result = await gnosis_service.get_research(
            job_id=job_id,
            user_id=uuid.uuid4(),
            session=MagicMock(),
        )
    assert result.status == ResearchStatus.completed
    assert result.result_json is not None
    assert result.result_json["synthesis"] == "deep answer"


@pytest.mark.asyncio
async def test_gnosis_get_research_not_found():
    """get_research raises 404 when job does not exist."""
    from fastapi import HTTPException
    from rigpa.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa.domains.gnosis.service.pipeline.get_job",
        return_value=None,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await gnosis_service.get_research(
                job_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                session=MagicMock(),
            )
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_gnosis_ingest(client: AsyncClient, auth_headers: dict):
    with patch(
        "rigpa.domains.gnosis.service.pipeline.run_research_pipeline",
        new_callable=AsyncMock,
    ), patch(
        "rigpa.domains.gnosis.service.asyncio.create_task",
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
    fake_job = _make_pipeline_job(
        status=ResearchStatus.completed,
        question="q",
        job_id=str(job_id),
    )
    fake_job.synthesis = "ok"

    with patch(
        "rigpa.domains.gnosis.service.pipeline.get_job",
        return_value=fake_job,
    ):
        resp = await client.get(
            f"/api/v1/gnosis/research/{job_id}",
            headers=auth_headers,
        )
    assert resp.status_code in (200, 404)
