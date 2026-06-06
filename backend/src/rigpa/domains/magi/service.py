"""
rigpa.domains.magi.service — MAGIService: 3-agent council deliberation.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.config import settings
from rigpa.domains.magi.models import Deliberation
from rigpa.domains.magi.schemas import AgentVote, DeliberationResponse, MAGIDecision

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


class MAGIService:
    async def deliberate(
        self,
        question: str,
        context: Dict[str, Any],
        user_id: str,
        session: AsyncSession,
    ) -> DeliberationResponse:
        results = await asyncio.gather(
            self._run_agent("Caspar", question, context),
            self._run_agent("Balthasar", question, context),
            self._run_agent("Melchior", question, context),
        )
        decision = await self._synthesize(question, results)

        delib = Deliberation(
            user_id=user_id,
            question=question,
            context_json=context,
            caspar_response=results[0].response,
            balthasar_response=results[1].response,
            melchior_response=results[2].response,
            synthesis=decision.synthesis,
            decision=decision.decision,
            confidence=decision.confidence,
        )
        session.add(delib)
        await session.flush()
        await session.refresh(delib)
        return DeliberationResponse.model_validate(delib)

    async def _run_agent(self, name: str, question: str, context: Dict[str, Any]) -> AgentVote:
        from rigpa.core.llm import get_llm_client

        client = get_llm_client()
        persona = AGENT_PERSONAS[name]
        prompt = (
            f"{persona}\n\nContext: {context}\n\nQuestion: {question}\n\nYour evaluation:"
        )
        try:
            response = await client.generate(prompt=prompt, model=settings.ollama_default_model)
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
            f"Format as JSON: {{\"synthesis\": ..., \"decision\": ..., \"confidence\": ...}}"
        )
        try:
            raw = await client.generate(prompt=prompt, model=settings.ollama_default_model)
            import json
            start = raw.index("{")
            end = raw.rindex("}") + 1
            data = json.loads(raw[start:end])
        except Exception:
            data = {"synthesis": votes_text, "decision": "No consensus", "confidence": "low"}

        return MAGIDecision(
            question=question,
            votes=votes,
            synthesis=data.get("synthesis", ""),
            decision=data.get("decision", ""),
            confidence=data.get("confidence", "low"),
        )
