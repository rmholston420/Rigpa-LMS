"""
rigpa.domains.magi.service — MAGIService: 3-agent council deliberation.

The router instantiates with constructor injection:
    svc = MAGIService(session)
    await svc.deliberate_and_persist(question, context, user_id)
    await svc.get_deliberation(deliberation_id)
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Dict

import structlog
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.config import settings
from rigpa.domains.magi.models import Deliberation
from rigpa.domains.magi.schemas import AgentVote, MAGIDecision, MAGIDecisionResponse

log = structlog.get_logger(__name__)

AGENT_PERSONAS = {
    "Caspar": (
        "You are Caspar, the scientist among the Magi. "
        "Evaluate this question from a rigorous, empirical, systems-science perspective. "
        "Be concise and precise."
    ),
    "Balthasar": (
        "You are Balthasar, the ethicist among the Magi. "
        "Evaluate this question from an ethical, relational, and care-ethics perspective. "
        "Be concise and thoughtful."
    ),
    "Melchior": (
        "You are Melchior, the contemplative among the Magi. "
        "Evaluate this question from a Buddhist and contemplative wisdom perspective. "
        "Be concise and insightful."
    ),
}


def _extract_json(raw: str) -> dict[str, Any]:
    """Extract first JSON object from *raw* (a ``str``, not a dict)."""
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        return json.loads(raw[start:end])  # type: ignore[no-any-return]
    except (ValueError, json.JSONDecodeError):
        return {}


class MAGIService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Public router-facing methods ────────────────────────────────────────────────

    async def deliberate_and_persist(
        self,
        question: str,
        context: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> MAGIDecisionResponse:
        """Run the three-agent deliberation, persist to DB, return response."""
        results: list[AgentVote] = list(
            await asyncio.gather(
                self._run_agent("Caspar", question, context),
                self._run_agent("Balthasar", question, context),
                self._run_agent("Melchior", question, context),
            )
        )
        decision = await self._synthesize(question, results)

        delib = Deliberation(
            user_id=str(user_id),
            question=question,
            context_json=context,
            caspar_response=results[0].response,
            balthasar_response=results[1].response,
            melchior_response=results[2].response,
            synthesis=decision.synthesis,
            decision=decision.decision,
            confidence=decision.confidence,
        )
        self.session.add(delib)
        await self.session.flush()
        await self.session.refresh(delib)
        return MAGIDecisionResponse.model_validate(delib)

    async def get_deliberation(
        self,
        deliberation_id: uuid.UUID,
    ) -> MAGIDecisionResponse:
        """Fetch a persisted deliberation by ID."""
        result = await self.session.execute(
            select(Deliberation).where(Deliberation.id == str(deliberation_id))
        )
        delib = result.scalar_one_or_none()
        if delib is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Deliberation {deliberation_id} not found.",
            )
        return MAGIDecisionResponse.model_validate(delib)

    # ── Legacy method (kept for backward compat) ────────────────────────────────────

    async def deliberate(
        self,
        question: str,
        context: Dict[str, Any],
        user_id: str,
        session: AsyncSession | None = None,
    ) -> MAGIDecisionResponse:
        """Legacy signature: passes session explicitly. Delegates to deliberate_and_persist."""
        return await self.deliberate_and_persist(
            question, context, uuid.UUID(user_id) if isinstance(user_id, str) else user_id
        )

    # ── Private helpers ───────────────────────────────────────────────────────────────

    async def _run_agent(
        self, name: str, question: str, context: Dict[str, Any]
    ) -> AgentVote:
        from rigpa.core.llm import get_llm_client

        client = get_llm_client()
        persona = AGENT_PERSONAS[name]
        prompt = (
            f"{persona}\n\nContext: {context}\n\nQuestion: {question}\n\nYour evaluation:"
        )
        try:
            # generate() returns str
            response: str = await client.generate(
                prompt=prompt, model=settings.ollama_default_model
            )
        except Exception as exc:
            log.warning("magi_agent_failed", agent=name, error=str(exc))
            response = f"[{name} unavailable: {exc}]"
        return AgentVote(agent=name, response=response)

    async def _synthesize(
        self,
        question: str,
        votes: list[AgentVote],
    ) -> MAGIDecision:
        from rigpa.core.llm import get_llm_client

        client = get_llm_client()
        votes_text = "\n".join(f"{v.agent}: {v.response}" for v in votes)
        prompt = (
            f"Three advisors have evaluated this question: {question}\n\n"
            f"{votes_text}\n\n"
            f"Synthesize their perspectives into:\n"
            f"1. A one-paragraph synthesis\n"
            f"2. A clear decision/recommendation\n"
            f"3. Confidence level: high, medium, or low\n"
            f'Format as JSON: {{"synthesis": ..., "decision": ..., "confidence": ...}}'
        )
        try:
            raw: str = await client.generate(
                prompt=prompt, model=settings.ollama_default_model
            )
            data = _extract_json(raw)
            if not data:
                raise ValueError("empty JSON")
        except Exception:
            data = {
                "synthesis": votes_text,
                "decision": "No consensus",
                "confidence": "low",
            }

        return MAGIDecision(
            question=question,
            votes=votes,
            synthesis=str(data.get("synthesis", "")),
            decision=str(data.get("decision", "")),
            confidence=str(data.get("confidence", "low")),
        )
