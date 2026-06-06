"""domains/gutoe/pipeline.py — Multi-stage GUTOE synthesis pipeline."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.gutoe.models import GuoteSynthesisJob
from rigpa.domains.gutoe.synthesizer import CrossDomainSynthesizer
from rigpa.domains.gutoe.schemas import SynthesisStage

logger = logging.getLogger(__name__)

_synthesizer = CrossDomainSynthesizer()

DEFAULT_STAGES: list[str] = [
    SynthesisStage.physics,
    SynthesisStage.biology,
    SynthesisStage.consciousness,
    SynthesisStage.emergence,
]


async def run_synthesis_pipeline(
    job_id: uuid.UUID,
    question: str,
    stages: list[str],
    session: AsyncSession,
) -> None:
    """Background task: runs synthesis and persists results."""
    from sqlalchemy import select

    result = await session.execute(
        select(GuoteSynthesisJob).where(GuoteSynthesisJob.id == job_id)
    )
    job = result.scalar_one_or_none()
    if job is None:
        logger.error("Synthesis job %s not found.", job_id)
        return

    job.status = "running"
    await session.commit()

    completed: list[str] = []
    try:
        synthesis = await _synthesizer.synthesize_all(question, stages)
        for s in stages:
            if s in synthesis["stages"]:
                completed.append(s)
        job.status = "completed"
        job.result_json = synthesis
        job.stages_completed = completed
    except Exception as exc:  # noqa: BLE001
        logger.exception("Synthesis pipeline failed for job %s", job_id)
        job.status = "failed"
        job.error_message = str(exc)
    finally:
        await session.commit()
