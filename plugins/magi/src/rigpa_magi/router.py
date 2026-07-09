from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.core.auth.dependencies import get_current_user
from rigpa.core.database import get_session

from rigpa_magi.sandbox import InputSanitizer
from rigpa_magi.schemas import CouncilRequest  # noqa: TC001
from rigpa_magi.services import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MessageService,
    ThreadService,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from rigpa_magi.models import MagiMessage
    from rigpa_magi.orchestrator import ModelCouncil
    from rigpa_magi.policy import PolicyVerdict
    from rigpa_magi.sandbox import SanitisedInput
    from rigpa_magi.schemas import CouncilResolution, CouncillorClaim

    AttachEvidence = Callable[[CouncilRequest], Awaitable[CouncilRequest]]
    EvaluatePolicy = Callable[[CouncilRequest, SanitisedInput], Awaitable["PolicyVerdict"]]
    PersistCouncil = Callable[
        [CouncilRequest, list["CouncillorClaim"], "CouncilResolution"], Awaitable[None]
    ]

log = structlog.get_logger(__name__)

class ThreadCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None


class ThreadOut(BaseModel):
    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime



def sse_delta_chunk(delta: str) -> str:
    return f"data: {json.dumps({'delta': delta})}\n\n"


def sse_done_resolution(resolution: "CouncilResolution") -> str:
    body = json.dumps(
        {
            "council_id": str(resolution.council_id),
            "strategy_used": str(resolution.strategy_used),
            "dissent_summary": resolution.dissent_summary,
            "evidence_refs": list(resolution.evidence_refs),
        }
    )
    return f"event: done\ndata: {body}\n\n"


def build_router(
    make_council: Callable[[], "ModelCouncil"],
    attach_evidence: "AttachEvidence | None" = None,
    evaluate_policy: "EvaluatePolicy | None" = None,
    persist_council: "PersistCouncil | None" = None,
) -> APIRouter:
    router = APIRouter()
    sanitizer = InputSanitizer() if evaluate_policy is not None else None

    @router.post(
        "/api/v1/magi/threads",
        response_model=ThreadOut,
        status_code=201,
        tags=["magi-threads"],
    )
    async def create_thread(
        payload: ThreadCreateRequest,
        session: AsyncSession = Depends(get_session),
        current_user = Depends(get_current_user),
    ) -> ThreadOut:
        now = datetime.now(UTC)
        row = (
            await session.execute(
                text(
                    """
                    INSERT INTO magi_threads (
                        id,
                        principal_id,
                        title,
                        created_at,
                        updated_at,
                        archived_at
                    )
                    VALUES (:id, :principal_id, :title, :created_at, :updated_at, NULL)
                    RETURNING id, title, created_at, updated_at
                    """
                ),
                {
                    "id": uuid.uuid4(),
                    "principal_id": current_user.id,
                    "title": payload.title,
                    "created_at": now,
                    "updated_at": now,
                },
            )
        ).mappings().one()
        await session.commit()
        return ThreadOut(
            id=row["id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @router.post("/magi/council")
    async def council(
        request: CouncilRequest,
        session: AsyncSession = Depends(get_session),
        context: SimpleNamespace = Depends(lambda: SimpleNamespace()),
    ) -> StreamingResponse:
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
                yield sse_delta_chunk(chunk)
            yield sse_done_resolution(resolution)
            try:
                await orchestrator.notify_delivered(resolution, request.thread_id)
                if persist_council is not None:
                    await persist_council(request, claims, resolution)
            except Exception:
                log.exception(
                    "magi post-stream tail failed",
                    thread_id=request.thread_id,
                    council_id=resolution.council_id,
                )

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return router


class MessageOut(BaseModel):
    id: str
    thread_id: str
    role: str
    content: str
    evidence_refs: list[str] | None = None
    tone_directive: dict[str, Any] | None = None
    created_at: datetime


class MessagePageOut(BaseModel):
    """A newest-first page of thread history plus the next-page cursor."""

    messages: list[MessageOut]
    next_cursor: str | None = None


def build_threads_router() -> APIRouter:
    """Return the additive /api/v1/magi threads router (Slice 5.9)."""

    router = APIRouter()
    @router.get(
        "/api/v1/magi/threads/{thread_id}/messages",
        response_model=MessagePageOut,
        tags=["magi-threads"],
        summary="Get messages",
        description=(
            "Return one newest-first page of ``thread_id``'s messages.\n\n"
            "Principal-scoped: the caller may only read a thread they own. "
            "Ownership is resolved via "
            "``ThreadService.get_thread(thread_id, principal_id)``, which "
            "returns ``None`` for a non-existent OR foreign thread — so a "
            "wrong principal gets HTTP 404 (never 403), leaking neither "
            "existence nor contents of another principal's thread."
        ),
    )
    async def get_messages(
        thread_id: uuid.UUID,
        cursor: str | None = Query(default=None),
        limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
        session: AsyncSession = Depends(get_session),
        current_user = Depends(get_current_user),
    ) -> MessagePageOut:
        thread_service = ThreadService(session)
        message_service = MessageService(session)
        try:
            principal_id = current_user.id if isinstance(current_user.id, uuid.UUID) else uuid.UUID(str(current_user.id))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(status_code=404, detail="thread not found")
        thread = await thread_service.get_thread(thread_id, principal_id)
        if thread is None:
            raise HTTPException(status_code=404, detail="thread not found")

        page = await message_service.get_history(
            thread_id=thread_id,
            cursor=cursor,
            limit=limit,
        )
        return MessagePageOut(
            messages=[
                MessageOut(
                    id=str(m.id),
                    thread_id=str(m.thread_id),
                    role=m.role,
                    content=m.content,
                    evidence_refs=m.evidence_refs,
                    tone_directive=m.tone_directive,
                    created_at=m.created_at,
                )
                for m in page.messages
            ],
            next_cursor=page.next_cursor,
        )

    return router
