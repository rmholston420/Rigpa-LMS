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
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

# Runtime import: FastAPI resolves the body model at request time, so
# CouncilRequest must not move into a TYPE_CHECKING block.
from rigpa_magi.sandbox import InputSanitizer
from rigpa_magi.schemas import CouncilRequest  # noqa: TC001

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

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
            await orchestrator.notify_delivered(resolution, request.thread_id)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return router
