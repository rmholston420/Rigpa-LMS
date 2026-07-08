"""FastAPI SSE surface for the Magi council (Slice 5.5, decision Q4).

Exposes a single ``POST /magi/council`` route that accepts a
:class:`~rigpa_magi.schemas.CouncilRequest` body, drives one
:class:`~rigpa_magi.orchestrator.ModelCouncil` through fan-out → resolve →
stream, and returns the resolved content as Server-Sent Events
(``text/event-stream``). No native token stream (reconciliation D5): the
completed resolution is chunked into ``data:`` frames followed by a terminal
``event: done`` frame.

The route builds a fresh :class:`ModelCouncil` per request via the injected
``make_council`` factory so per-council state (the ``council_id`` threaded
from fan-out to resolve) never races across concurrent requests. Selection
failures (unknown / disabled councillor ids) surface as HTTP 400 *before* the
stream opens; the response body itself carries only well-formed SSE frames.

``sse-starlette`` is intentionally NOT a dependency — frames are formatted by
hand over a plain :class:`~starlette.responses.StreamingResponse`.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Runtime imports (NOT TYPE_CHECKING): under ``from __future__ import annotations``
# FastAPI/pydantic resolve route + response-model annotations at request time via
# this module's globals, so every type named in a route signature or DTO
# (CouncilRequest, AsyncSession, SimpleNamespace, datetime) must be importable here.
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_magi.sandbox import InputSanitizer
from rigpa_magi.schemas import CouncilRequest  # noqa: TC001
from rigpa_magi.services import DEFAULT_LIMIT, MAX_LIMIT, MessageService, ThreadService

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from rigpa_magi.models import MagiMessage
    from rigpa_magi.orchestrator import ModelCouncil
    from rigpa_magi.policy import PolicyVerdict
    from rigpa_magi.sandbox import SanitisedInput
    from rigpa_magi.schemas import CouncilResolution

    #: Optional request-path hook that populates ``context_attachments`` from
    #: cached Gnosis evidence before fan-out (Slice 5.7). Returns the request to
    #: use — either the original (no-clobber) or a copy carrying attachments.
    AttachEvidence = Callable[[CouncilRequest], Awaitable[CouncilRequest]]

    #: Optional governance gate evaluated before fan-out (Slice 5.8). Conforms
    #: to :meth:`~rigpa_magi.policy.PolicyDecision.evaluate`; a verdict with
    #: ``allowed=False`` rejects the request before the council runs.
    EvaluatePolicy = Callable[[CouncilRequest, SanitisedInput], Awaitable[PolicyVerdict]]

    from rigpa_magi.schemas import CouncillorClaim

    #: Optional persistence seam run *after* the resolution has streamed (Slice
    #: 5.9). Receives the request, the surviving councillor claims and the final
    #: resolution; writes the conversation rows. ``None`` → no DB writes (the
    #: pre-5.9 behaviour, byte-for-byte).
    PersistCouncil = Callable[
        [CouncilRequest, "list[CouncillorClaim]", CouncilResolution], Awaitable[None]
    ]


log = structlog.get_logger(__name__)


def _sse_delta(chunk: str) -> str:
    """Format one resolved-content chunk as an SSE ``data:`` frame."""
    return f"data: {json.dumps({'delta': chunk})}\n\n"


def _sse_done(resolution: CouncilResolution) -> str:
    """Format the terminal ``event: done`` SSE frame for ``resolution``."""
    body = json.dumps(
        {
            "council_id": resolution.council_id,
            "strategy_used": str(resolution.strategy_used),
            "dissent_summary": resolution.dissent_summary,
            "evidence_refs": list(resolution.evidence_refs),
        }
    )
    return f"event: done\ndata: {body}\n\n"


def build_router(
    make_council: Callable[[], ModelCouncil],
    attach_evidence: AttachEvidence | None = None,
    evaluate_policy: EvaluatePolicy | None = None,
    persist_council: PersistCouncil | None = None,
) -> APIRouter:
    """Return an :class:`APIRouter` exposing ``POST /magi/council`` as SSE.

    :param make_council: Zero-arg factory returning a fresh
        :class:`~rigpa_magi.orchestrator.ModelCouncil` per request. Injected
        so the composition root supplies the kernel-wired council and tests
        supply one with a mock LLM and a fake publisher.
    :param attach_evidence: Optional async hook (Slice 5.7) that populates
        ``request.context_attachments`` from cached Gnosis evidence before
        fan-out. When ``None`` the request is used verbatim; the orchestrator's
        existing evidence path (decision D4) then carries any attachments
        through unchanged.
    :param evaluate_policy: Optional governance gate (Slice 5.8, decision D6).
        When ``None`` the behaviour is byte-for-byte the pre-5.8 path. When
        provided, the request's user message is sanitised and the gate is
        awaited *before* fan-out; a verdict with ``allowed=False`` returns HTTP
        403 and the council never runs.
    :param persist_council: Optional persistence seam (Slice 5.9). When ``None``
        the behaviour is byte-for-byte the pre-5.9 path — no DB writes. When
        provided, it is awaited *after* the resolution has fully streamed and
        the delivery signal fired, so persistence never sits inside the token
        stream and never delays the first byte.
    """
    router = APIRouter()
    sanitizer = InputSanitizer() if evaluate_policy is not None else None

    @router.post("/magi/council")
    async def council(request: CouncilRequest) -> StreamingResponse:
        """Deliberate over ``request`` and stream the resolution as SSE."""
        if attach_evidence is not None:
            request = await attach_evidence(request)
        if evaluate_policy is not None and sanitizer is not None:
            sanitised = sanitizer.sanitise(request.user_message)
            verdict = await evaluate_policy(request, sanitised)
            if not verdict.allowed:
                raise HTTPException(status_code=403, detail=verdict.reason)
        orchestrator = make_council()
        try:
            claims = await orchestrator.fan_out(request)
            resolution = await orchestrator.resolve(claims, request.strategy)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        async def event_stream() -> AsyncIterator[str]:
            async for chunk in orchestrator.stream_response(resolution):
                yield _sse_delta(chunk)
            yield _sse_done(resolution)
            # Post-stream tail: the resolution has already fully streamed, so a
            # failure here must never surface as a mid-stream server error. Any
            # delivery-signal or persistence exception is logged and swallowed.
            try:
                await orchestrator.notify_delivered(resolution, request.thread_id)
                if persist_council is not None:
                    await persist_council(request, claims, resolution)
            except Exception:
                log.exception(
                    "magi_post_stream_tail_failed",
                    thread_id=request.thread_id,
                    council_id=resolution.council_id,
                )

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return router


class MessageOut(BaseModel):
    """One message row as returned by the history endpoint."""

    id: uuid.UUID
    thread_id: uuid.UUID
    role: str
    content: str
    evidence_refs: Any | None = None
    tone_directive: Any | None = None
    created_at: datetime

    @classmethod
    def from_model(cls, message: MagiMessage) -> MessageOut:
        """Project a :class:`~rigpa_magi.models.message.MagiMessage` to the DTO."""
        return cls(
            id=message.id,
            thread_id=message.thread_id,
            role=message.role,
            content=message.content,
            evidence_refs=message.evidence_refs,
            tone_directive=message.tone_directive,
            created_at=message.created_at,
        )


class MessagePageOut(BaseModel):
    """A newest-first page of thread history plus the next-page cursor."""

    messages: list[MessageOut]
    next_cursor: str | None = None


def build_threads_router() -> APIRouter:
    """Return the additive ``/api/v1/magi`` threads router (Slice 5.9).

    Exposes ``GET /threads/{thread_id}/messages`` — cursor-paginated,
    thread-isolated history. Mounted by the plugin at prefix ``/api/v1/magi``.
    Purely additive: it neither imports nor alters the SSE council route.
    """
    # Deferred import so merely importing this module never constructs the
    # kernel Postgres engine (mirrors the plugin's lazy-import discipline).
    from rigpa.core.auth.dependencies import get_current_user
    from rigpa.core.database import get_session

    router = APIRouter(prefix="/api/v1/magi", tags=["magi-threads"])

    @router.get("/threads/{thread_id}/messages", response_model=MessagePageOut)
    async def get_messages(
        thread_id: uuid.UUID,
        session: AsyncSession = Depends(get_session),  # noqa: B008  (FastAPI DI)
        current_user: SimpleNamespace = Depends(get_current_user),  # noqa: B008
        cursor: str | None = None,
        limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    ) -> MessagePageOut:
        """Return one newest-first page of ``thread_id``'s messages.

        Principal-scoped: the caller may only read a thread they own. Ownership
        is resolved via ``ThreadService.get_thread(thread_id, principal_id)``,
        which returns ``None`` for a non-existent OR foreign thread — so a wrong
        principal gets HTTP 404 (never 403), leaking neither existence nor
        contents of another principal's thread.
        """
        principal_id = uuid.UUID(current_user.id)
        svc = ThreadService(session)
        thread = await svc.get_thread(thread_id, principal_id)
        if thread is None:
            # New client-generated thread id → empty page (not yet persisted).
            # Thread exists but owned by another principal → 404 (no info leak).
            if not await svc.exists_anywhere(thread_id):
                return MessagePageOut(messages=[], next_cursor=None)
            raise HTTPException(status_code=404, detail="Thread not found")
        service = MessageService(session)
        try:
            page = await service.get_history(thread_id, limit=limit, cursor=cursor)
        except ValueError as exc:  # malformed cursor
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return MessagePageOut(
            messages=[MessageOut.from_model(m) for m in page.messages],
            next_cursor=page.next_cursor,
        )

    return router
