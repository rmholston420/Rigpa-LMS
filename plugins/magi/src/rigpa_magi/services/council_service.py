"""``CouncilService`` — persistence helpers for councils + replies (Slice 5.9).

Records a :class:`~rigpa_magi.models.council.MagiCouncil` for one deliberation
and its per-councillor
:class:`~rigpa_magi.models.councillor_reply.MagiCouncillorReply` rows. Kept
separate from :class:`~rigpa_magi.services.message_service.MessageService` so the
message write path stays free of council concerns.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from rigpa_magi.models import MagiCouncil, MagiCouncillorReply

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["CouncilService"]


class CouncilService:
    """Persist council deliberations and their councillor replies."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record_council(
        self,
        thread_id: uuid.UUID,
        message_id: uuid.UUID,
        strategy_requested: str,
        strategy_used: str,
        resolved_content: str,
        dissent_summary: str | None = None,
        deadlock_count: int = 0,
        duration_ms: int | None = None,
    ) -> MagiCouncil:
        """Insert one council row for a deliberation and return it."""
        council = MagiCouncil(
            thread_id=thread_id,
            message_id=message_id,
            strategy_requested=strategy_requested,
            strategy_used=strategy_used,
            resolved_content=resolved_content,
            dissent_summary=dissent_summary,
            deadlock_count=deadlock_count,
            duration_ms=duration_ms,
        )
        self._session.add(council)
        await self._session.flush()
        return council

    async def record_councillor_reply(
        self,
        council_id: uuid.UUID,
        councillor_id: str,
        model: str,
        sanitised_content: str,
        confidence: float | None = None,
        evidence_refs: Any | None = None,
        latency_ms: int | None = None,
        error_msg: str | None = None,
    ) -> MagiCouncillorReply:
        """Insert one councillor-reply row under ``council_id`` and return it."""
        reply = MagiCouncillorReply(
            council_id=council_id,
            councillor_id=councillor_id,
            model=model,
            sanitised_content=sanitised_content,
            confidence=confidence,
            evidence_refs=evidence_refs,
            latency_ms=latency_ms,
            error_msg=error_msg,
        )
        self._session.add(reply)
        await self._session.flush()
        return reply
