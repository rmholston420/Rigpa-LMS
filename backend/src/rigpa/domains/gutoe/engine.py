"""domains/gutoe/engine.py — Core GUTOE reasoning engine."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.gutoe.axioms import AXIOMS, get_axioms_for_domain
from rigpa.domains.gutoe.models import GutoeHypothesis, GuoteSynthesisJob
from rigpa.domains.gutoe.schemas import (
    HypothesisCreate,
    HypothesisResponse,
    ResearchStatus,
    SynthesisJobCreate,
    SynthesisJobResponse,
)
from rigpa.domains.gutoe.verifiers import HypothesisVerifier

_verifier = HypothesisVerifier()


class GutoeEngine:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Hypotheses ────────────────────────────────────────────────────────────

    async def create_hypothesis(
        self, user_id: uuid.UUID, payload: HypothesisCreate
    ) -> HypothesisResponse:
        hyp = GutoeHypothesis(
            user_id=user_id,
            title=payload.title,
            description=payload.description,
            domain=payload.domain,
            axioms=payload.axioms,
            context=payload.context,
        )
        self.session.add(hyp)
        await self.session.commit()
        await self.session.refresh(hyp)
        return HypothesisResponse.model_validate(hyp)

    async def list_hypotheses(
        self, user_id: uuid.UUID, domain: str | None = None
    ) -> list[HypothesisResponse]:
        q = select(GutoeHypothesis).where(GutoeHypothesis.user_id == user_id)
        if domain:
            q = q.where(GutoeHypothesis.domain == domain)
        result = await self.session.execute(q.order_by(GutoeHypothesis.created_at.desc()))
        return [HypothesisResponse.model_validate(r) for r in result.scalars()]

    async def verify_hypothesis(self, hypothesis_id: uuid.UUID) -> HypothesisResponse:
        result = await self.session.execute(
            select(GutoeHypothesis).where(GutoeHypothesis.id == hypothesis_id)
        )
        hyp = result.scalar_one()
        domain_axioms = get_axioms_for_domain(hyp.domain)
        vr = await _verifier.verify(
            hyp.title,
            hyp.description,
            hyp.domain,
            [a.statement for a in domain_axioms],
        )
        hyp.verification_score = vr.score
        hyp.is_falsified = vr.is_falsified
        await self.session.commit()
        await self.session.refresh(hyp)
        return HypothesisResponse.model_validate(hyp)

    # ── Synthesis Jobs ────────────────────────────────────────────────────────

    async def create_synthesis_job(
        self, user_id: uuid.UUID, payload: SynthesisJobCreate
    ) -> SynthesisJobResponse:
        job = GuoteSynthesisJob(
            user_id=user_id,
            question=payload.question,
            status=ResearchStatus.pending,
            stages_completed=[],
        )
        self.session.add(job)
        await self.session.commit()
        await self.session.refresh(job)
        return SynthesisJobResponse.model_validate(job)

    async def get_synthesis_job(
        self, job_id: uuid.UUID
    ) -> SynthesisJobResponse:
        result = await self.session.execute(
            select(GuoteSynthesisJob).where(GuoteSynthesisJob.id == job_id)
        )
        job = result.scalar_one()
        return SynthesisJobResponse.model_validate(job)

    async def list_synthesis_jobs(
        self, user_id: uuid.UUID
    ) -> list[SynthesisJobResponse]:
        result = await self.session.execute(
            select(GuoteSynthesisJob)
            .where(GuoteSynthesisJob.user_id == user_id)
            .order_by(GuoteSynthesisJob.created_at.desc())
        )
        return [SynthesisJobResponse.model_validate(j) for j in result.scalars()]
