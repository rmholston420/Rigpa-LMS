"""Tests for domains/gnosis — service unit tests (mocked pipeline) + HTTP."""
from __future__ import annotations

import asyncio
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from rigpa.domains.gnosis.schemas import (
    ResearchJob,
    ResearchRequest,
    ResearchStatus,
)


class _FakeSession:
    """Async-context session stub for the background research task."""

    async def __aenter__(self) -> "_FakeSession":
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def commit(self) -> None:
        return None


def _fake_graph_state(*, job_id: str) -> dict:
    """A completed ``GnosisState``-shaped dict with a knowsys source."""
    final = SimpleNamespace(
        title="Gamma report",
        executive_summary="Summary of Gamma.",
        knowsys_note_id="note-123",
        sections=[SimpleNamespace(heading="Overview", prose="Gamma prose.")],
        claims=[
            SimpleNamespace(claim_id="c1", text="Gamma is X", citation_index=1),
            SimpleNamespace(claim_id="c2", text="Gamma is Y", citation_index=2),
        ],
        # Layer 3 (Slice C.3): ARGUE-stage claim→claim edges.
        claim_edges=[
            SimpleNamespace(
                source_claim_id="c1",
                target_claim_id="c2",
                relation="supports",
                rationale="c1 backs c2",
            )
        ],
    )
    synthesis = SimpleNamespace(
        synthesis_prose="Gamma synthesis prose.",
        claims=[SimpleNamespace(claim_id="c1", text="Gamma is X", citation_index=1)],
    )
    knowsys_source = SimpleNamespace(
        source="knowsys",
        url="knowsys://note/1",
        title="Gamma note",
        snippet="notes on gamma",
        relevance_score=0.9,
        credibility_score=0.8,
    )
    return {
        "thread_id": job_id,
        "final": final,
        "synthesis": synthesis,
        "all_sources": [knowsys_source],
        "source_degraded": False,
    }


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
    from rigpa.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa.domains.gnosis.service.pipeline.run_research_pipeline",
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
    assert result.result_json["synthesis"] == "deep answer"


@pytest.mark.asyncio
async def test_gnosis_get_research_not_found():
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
        "rigpa.domains.gnosis.service.pipeline.get_job",
        return_value=fake_job,
    ):
        resp = await client.get(
            f"/api/v1/gnosis/research/{job_id}",
            headers=auth_headers,
        )
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_run_research_pipeline_maps_graph_result():
    """The plugin-graph result maps into ``job.result_json`` correctly."""
    from rigpa.domains.gnosis import pipeline as gnosis_pipeline

    job_id = str(uuid.uuid4())
    gnosis_pipeline._jobs[job_id] = ResearchJob(
        id=job_id, user_id="u", question="What about Gamma?"
    )

    fake_deps = object()
    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=_fake_graph_state(job_id=job_id))
    bpd_spy = MagicMock(return_value=fake_deps)

    with patch.object(gnosis_pipeline, "_gnosis_settings",
                      return_value=SimpleNamespace(checkpoint_db_path=None)), \
         patch.object(gnosis_pipeline, "get_session_factory",
                      return_value=lambda: _FakeSession()), \
         patch.object(gnosis_pipeline, "build_pipeline_dependencies", bpd_spy), \
         patch.object(gnosis_pipeline, "build_graph", return_value=fake_graph), \
         patch.object(gnosis_pipeline, "make_checkpointer", return_value=None), \
         patch.object(gnosis_pipeline, "new_initial_state",
                      return_value={"thread_id": job_id}):
        await gnosis_pipeline.run_research_pipeline(
            job_id=job_id,
            question="What about Gamma?",
            user_id="u",
            knowsys_auth_token="caller-bearer",
        )

    job = gnosis_pipeline._jobs[job_id]
    assert job.status == ResearchStatus.completed
    rj = job.result_json
    assert rj["title"] == "Gamma report"
    assert rj["executive_summary"] == "Summary of Gamma."
    assert rj["knowsys_note_id"] == "note-123"
    assert rj["synthesis"] == "Gamma synthesis prose."
    assert rj["degraded"] is False
    assert rj["claims"] == [
        {"claim_id": "c1", "text": "Gamma is X", "citation_index": 1},
        {"claim_id": "c2", "text": "Gamma is Y", "citation_index": 2},
    ]
    assert rj["sections"] == [{"heading": "Overview", "prose": "Gamma prose."}]
    assert any(s["source"] == "knowsys" for s in rj["sources"])

    # Layer 3 (Slice C.3): additive argument-graph block. Nodes mirror the
    # finalised claims; edges carry the mapped source/target keys.
    graph = rj["graph"]
    assert graph["nodes"] == [
        {"id": "c1", "text": "Gamma is X"},
        {"id": "c2", "text": "Gamma is Y"},
    ]
    assert graph["edges"] == [
        {
            "source": "c1",
            "target": "c2",
            "relation": "supports",
            "rationale": "c1 backs c2",
        }
    ]

    # Token-threading: the caller's bearer reaches build_pipeline_dependencies.
    assert bpd_spy.call_args.kwargs["knowsys_auth_token"] == "caller-bearer"

    del gnosis_pipeline._jobs[job_id]


@pytest.mark.asyncio
async def test_start_research_threads_bearer_into_task():
    """``start_research`` forwards the captured bearer into the task."""
    from rigpa.domains.gnosis import service as gnosis_service

    with patch(
        "rigpa.domains.gnosis.service.pipeline.run_research_pipeline",
        new_callable=AsyncMock,
    ) as run_mock, patch("asyncio.create_task", side_effect=_dummy_create_task):
        await gnosis_service.start_research(
            ResearchRequest(question="q"),
            user_id=uuid.uuid4(),
            session=MagicMock(),
            auth_token="secret-bearer",
            embedding_service=None,
        )
    run_mock.assert_called_once()
    assert run_mock.call_args.kwargs["knowsys_auth_token"] == "secret-bearer"


@pytest.mark.asyncio
async def test_run_research_pipeline_failure_sets_error():
    """A graph exception marks the job failed with an error message."""
    from rigpa.domains.gnosis import pipeline as gnosis_pipeline

    job_id = str(uuid.uuid4())
    gnosis_pipeline._jobs[job_id] = ResearchJob(id=job_id, user_id="u", question="q")

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))

    with patch.object(gnosis_pipeline, "_gnosis_settings",
                      return_value=SimpleNamespace(checkpoint_db_path=None)), \
         patch.object(gnosis_pipeline, "get_session_factory",
                      return_value=lambda: _FakeSession()), \
         patch.object(gnosis_pipeline, "build_pipeline_dependencies",
                      return_value=object()), \
         patch.object(gnosis_pipeline, "build_graph", return_value=fake_graph), \
         patch.object(gnosis_pipeline, "make_checkpointer", return_value=None), \
         patch.object(gnosis_pipeline, "new_initial_state",
                      return_value={"thread_id": job_id}):
        await gnosis_pipeline.run_research_pipeline(
            job_id=job_id, question="q", user_id="u"
        )

    job = gnosis_pipeline._jobs[job_id]
    assert job.status == ResearchStatus.failed
    assert "boom" in job.error
    del gnosis_pipeline._jobs[job_id]
