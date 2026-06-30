"""
rigpa_lms.domains.gnosis.service — Thin service layer over the Gnosis pipeline.

The router imports `service` from this package; this module delegates
real work to `pipeline.py` so the router stays thin.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.domains.gnosis import pipeline
from rigpa_lms.domains.gnosis.schemas import ResearchJob, ResearchJobResponse, ResearchRequest, ResearchStatus


async def start_research(
    payload: ResearchRequest,
    user_id: uuid.UUID,
    session: AsyncSession,
) -> ResearchJobResponse:
    job_id = str(uuid.uuid4())
    job = ResearchJob(
        id=job_id,
        user_id=str(user_id),
        question=payload.question,
        status=ResearchStatus.pending,
    )
    pipeline._jobs[job_id] = job

    import asyncio
    asyncio.create_task(
        pipeline.run_research_pipeline(
            job_id=job_id,
            question=payload.question,
            user_id=str(user_id),
        )
    )

    now = datetime.now(tz=timezone.utc)
    return ResearchJobResponse(
        id=uuid.UUID(job_id),
        user_id=user_id,
        question=payload.question,
        status=ResearchStatus.pending,
        created_at=now,
        updated_at=now,
    )


async def get_research(
    job_id: uuid.UUID,
    user_id: uuid.UUID,
    session: AsyncSession,
) -> ResearchJobResponse:
    from fastapi import HTTPException, status as http_status
    job = pipeline.get_job(str(job_id))
    if job is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Research job {job_id} not found.",
        )
    now = datetime.now(tz=timezone.utc)
    return ResearchJobResponse(
        id=uuid.UUID(job.id),
        user_id=user_id,
        question=job.question,
        status=job.status,
        result_json={
            "synthesis": job.synthesis,
            "verified_claims": job.verified_claims,
            "sub_questions": job.sub_questions,
        } if job.status == ResearchStatus.completed else None,
        error_message=job.error or None,
        created_at=now,
        updated_at=now,
    )


async def stream_research(job_id: uuid.UUID, websocket: WebSocket) -> None:
    import asyncio
    job = pipeline.get_job(str(job_id))
    if job is None:
        await websocket.close(code=4004)
        return
    while job.status in (ResearchStatus.pending, ResearchStatus.running):
        await websocket.send_json({"status": job.status.value})
        await asyncio.sleep(1)
    await websocket.send_json({
        "status": job.status.value,
        "synthesis": job.synthesis,
        "verified_claims": job.verified_claims,
        "error": job.error,
    })
