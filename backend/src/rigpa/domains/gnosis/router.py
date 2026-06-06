"""
rigpa.domains.gnosis.router — deep research API endpoints.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, WebSocket, WebSocketDisconnect

from rigpa.core.security import get_current_user_id
from rigpa.domains.gnosis import schemas
from rigpa.domains.gnosis.pipeline import ResearchJob, ResearchStatus, _jobs, get_job, run_research_pipeline

router = APIRouter(prefix="/gnosis", tags=["gnosis"])


@router.post("/research", status_code=202)
async def start_research(
    payload: schemas.ResearchRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
) -> dict:
    job_id = str(uuid.uuid4())
    job = ResearchJob(
        job_id=job_id,
        status=ResearchStatus.pending,
        question=payload.question,
        created_at=datetime.now(timezone.utc),
    )
    _jobs[job_id] = job
    background_tasks.add_task(
        run_research_pipeline,
        job_id=job_id,
        question=payload.question,
        user_id=user_id,
        store_to_memory=payload.store_to_memory,
    )
    return {"job_id": job_id, "status": "pending"}


@router.get("/research/{job_id}", response_model=schemas.ResearchJob)
async def get_research(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
) -> schemas.ResearchJob:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Research job not found.")
    return job


@router.websocket("/research/{job_id}/stream")
async def stream_research(
    websocket: WebSocket,
    job_id: str,
) -> None:
    await websocket.accept()
    try:
        while True:
            job = get_job(job_id)
            if job is None:
                await websocket.send_text(json.dumps({"error": "Job not found"}))
                break
            await websocket.send_text(job.model_dump_json())
            if job.status in (ResearchStatus.completed, ResearchStatus.failed):
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
