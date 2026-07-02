"""Opt-in council persistence seam (Slice 5.9).

:func:`build_council_persister` returns the ``persist_council`` callable the SSE
router awaits *after* streaming (see :func:`rigpa_magi.router.build_router`). It
writes, in one transaction: the triggering user message → the council row → each
councillor reply → the assistant message.

Wiring is opt-in: the plugin only builds a persister when a session factory is
configured. With no factory the router seam stays ``None`` and behaviour is
byte-for-byte the pre-5.9 path (ADR-007 — the seam is additive, events-only
coupling is preserved).

The thread row is expected to already exist (created by the UI / an endpoint via
:class:`~rigpa_magi.services.thread_service.ThreadService`); ``request.thread_id``
must be its UUID. A non-UUID ``thread_id`` is treated as "persistence not
applicable" and skipped rather than raising, so a stray council never breaks the
stream that already completed.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import structlog

from rigpa_magi.services import CouncilService, MessageService, ThreadService

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from rigpa_magi.schemas import CouncillorClaim, CouncilRequest, CouncilResolution

__all__ = ["build_council_persister"]

log = structlog.get_logger(__name__)


def build_council_persister(
    session_factory: async_sessionmaker[AsyncSession],
    model_by_councillor: dict[str, str] | None = None,
) -> Callable[[CouncilRequest, list[CouncillorClaim], CouncilResolution], Awaitable[None]]:
    """Return a ``persist_council`` seam bound to ``session_factory``.

    :param session_factory: Async sessionmaker; one session/transaction is
        opened per persisted council.
    :param model_by_councillor: Optional councillor-id → model-name map (from the
        roster) used to stamp each reply's ``model``. Missing ids fall back to
        ``"unknown"``.
    """
    models = model_by_councillor or {}

    async def persist_council(
        request: CouncilRequest,
        claims: list[CouncillorClaim],
        resolution: CouncilResolution,
    ) -> None:
        try:
            thread_id = uuid.UUID(request.thread_id)
        except (ValueError, AttributeError):
            log.debug("magi_persist_skipped_non_uuid_thread", thread_id=request.thread_id)
            return

        evidence_in = [att.gnosis_report_id for att in request.context_attachments] or None
        evidence_out = list(resolution.evidence_refs) or None

        async with session_factory() as session:
            threads = ThreadService(session)
            messages = MessageService(session)
            councils = CouncilService(session)

            await threads.touch(thread_id)
            user_msg = await messages.append_message(
                thread_id,
                role="user",
                content=request.user_message,
                evidence_refs=evidence_in,
            )
            council = await councils.record_council(
                thread_id=thread_id,
                message_id=user_msg.id,
                strategy_requested=str(request.strategy),
                strategy_used=str(resolution.strategy_used),
                resolved_content=resolution.resolved_content,
                dissent_summary=resolution.dissent_summary,
            )
            for claim in claims:
                await councils.record_councillor_reply(
                    council_id=council.id,
                    councillor_id=claim.councillor_id,
                    model=models.get(claim.councillor_id, "unknown"),
                    sanitised_content=claim.sanitised_content,
                    confidence=claim.confidence,
                    evidence_refs=list(claim.evidence_refs) or None,
                    latency_ms=int(claim.latency_ms),
                )
            await messages.append_message(
                thread_id,
                role="assistant",
                content=resolution.resolved_content,
                evidence_refs=evidence_out,
            )
            await session.commit()

    return persist_council
