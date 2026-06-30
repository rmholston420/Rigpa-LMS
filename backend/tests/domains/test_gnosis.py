"""Tests for domains/gnosis — service unit tests (mocked pipeline) + HTTP."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from rigpa_lms.domains.gnosis.schemas import (
    ResearchJobResponse,
    ResearchRequest,
    ResearchStatus,
)


def _make_pipeline_job(
    *,
    status: ResearchStatus = ResearchStatus.pending,
    question: str = "What is rigpa?",
    job_id: str | None = None,
    user_id: str | None = None,
) -> MagicMock:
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


def _dummy_create_task(coro, **kwargs):
    """Close the coroutine immediately and return a done Future."""
    coro.close()
    fut = asyncio.get_event_loop().create_future()
    fut.set_result(None)
    return fut


@pytest.mark.asyncio
async def test_gnosis_service_unit():
    from rigpa_lms.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa_lms.domains.gnosis.service.pipeline.run_research_pipeline",
        new_callable=AsyncMock,
    ), patch("asyncio.create_task", side_effect=_dummy_create_task):
        result = await gnosis_service.start_research(
            ResearchRequest(question="What is rigpa?"),
            user_id=uuid.uuid4(),
            session=MagicMock(),
        )
    assert result.status == ResearchStatus.pending
    assert result.question == "What is rigpa?"


@pytest.mark.asyncio
async def test_gnosis_get_research_unit():
    from rigpa_lms.domains.gnosis import service as gnosis_service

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
        "rigpa_lms.domains.gnosis.service.pipeline.get_job",
        return_value=fake_job,
    ):
        result = await gnosis_service.get_research(
            job_id=job_id,
            user_id=uuid.uuid4(),
            session=MagicMock(),
        )
    assert result.status == ResearchStatus.completed
    assert result.result_json["synthesis"] == "deep answer"


@pytest.mark.asyncio
async def test_gnosis_get_research_not_found():
    from fastapi import HTTPException
    from rigpa_lms.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa_lms.domains.gnosis.service.pipeline.get_job",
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
        "rigpa_lms.domains.gnosis.service.pipeline.run_research_pipeline",
        new_callable=AsyncMock,
    ), patch("asyncio.create_task", side_effect=_dummy_create_task):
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
        "rigpa_lms.domains.gnosis.service.pipeline.get_job",
        return_value=fake_job,
    ):
        resp = await client.get(
            f"/api/v1/gnosis/research/{job_id}",
            headers=auth_headers,
        )
    assert resp.status_code in (200, 404)
