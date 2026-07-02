"""The concrete Magi council orchestrator (Slice 5.5).

:class:`ModelCouncil` implements :class:`~rigpa_magi.protocol.ModelCouncilProtocol`:
it fans a :class:`~rigpa_magi.schemas.CouncilRequest` out to the selected
councillors concurrently, reconciles their claims through the pure Slice 5.4
:func:`rigpa_magi.resolution.resolve` free function, and streams the resolved
content back as chunks (reconciliation D5 — no native token stream).

Dependencies are **injected** (ADR-007: events-only cross-plugin coupling).
The orchestrator imports no kernel package: the LLM client is an injected
async callable, the event publisher is an injected async port, and the event
*payload* schemas come from the frozen ``rigpa.protocols.events.magi.v1``
contract (the only backend import — the shared event contract, not a plugin).
The plugin composition root (``MagiPlugin.startup``) adapts the real kernel
gateway and event bus to these seams; tests inject fakes with no network.

Key decisions carried from the Slice 5.5 plan:

* **Q1 — failure isolation.** Each councillor runs inside its own try/except
  so an exception or timeout becomes an *abstain* (a ``magi.member.replied``
  marker with ``confidence=0``) rather than cancelling its siblings. A bare
  ``asyncio.TaskGroup`` cancels all tasks on the first raise, so each task
  body swallows its own failure and returns an :class:`_Outcome`. If *every*
  councillor abstains, ``resolve`` produces an explicit failure resolution
  (it never calls the pure ``resolve`` with an empty claim list) and still
  emits ``magi.council.resolved``.
* **Q2 — fixed confidence.** Every successful claim carries ``confidence=1.0``
  in Slice 5.5; real per-claim calibration is deferred.
* **Q3 — bounded concurrency.** An ``asyncio.Semaphore`` sized by
  ``settings.max_concurrency`` (default 8) gates the fan-out.

Isolation note: Slice 5.3's :class:`~rigpa_magi.sandbox.CouncillorSandbox`
gives fail-fast ``TaskGroup`` semantics (any task error cancels the rest and
re-raises), which is the opposite of the Q1 fail-*isolated* contract this
slice needs, and it neither appends context attachments, times out a call,
nor sanitises the model reply. The fan-out therefore owns its own
per-councillor pipeline while reusing the 5.3
:class:`~rigpa_magi.sandbox.InputSanitizer` for both the inbound message and
the model reply (defence in depth).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import structlog
from rigpa.protocols.events.magi.v1 import (
    CouncilResolvedPayload,
    CouncilStartedPayload,
    MemberRepliedPayload,
    MessageSentPayload,
)

from rigpa_magi.policy import AllowAllPolicy
from rigpa_magi.resolution import resolve as resolve_claims
from rigpa_magi.sandbox import InputSanitizer
from rigpa_magi.schemas import (
    CouncillorClaim,
    CouncilResolution,
    MagiCouncillor,
)
from rigpa_magi.settings import MagiSettings

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from rigpa_magi.policy import PolicyDecision
    from rigpa_magi.schemas import (
        CouncilRequest,
        EvidenceAttachment,
        ResolutionStrategy,
    )

log = structlog.get_logger(__name__)

# --- event topics (ADR-042 / rigpa.protocols.events.magi.v1) --------------
COUNCIL_STARTED_TOPIC = "magi.council.started"
MEMBER_REPLIED_TOPIC = "magi.member.replied"
COUNCIL_RESOLVED_TOPIC = "magi.council.resolved"
MESSAGE_SENT_TOPIC = "magi.message.sent"

#: Fixed chunk size (characters) for :meth:`ModelCouncil.stream_response`.
#: Chunking a completed string (D5) — the concatenation of every yielded
#: chunk is byte-for-byte equal to ``resolved_content``.
_STREAM_CHUNK_SIZE = 120


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """A single LLM chat turn — an OpenAI-compatible role/content pair."""

    role: str
    content: str


if TYPE_CHECKING:
    #: The injected LLM seam: ``(messages, model) -> reply content``.
    LLMClient = Callable[[list[ChatMessage], str], Awaitable[str]]
    #: The injected event publisher: ``(topic, json-payload) -> None``.
    PublishPort = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class _Outcome:
    """The isolated result of one councillor's fan-out task.

    Exactly one of ``claim`` / ``failure_reason`` is populated. A populated
    ``claim`` is a success; a populated ``failure_reason`` is an abstain
    (exception or timeout). ``latency_ms`` is measured in both cases.
    """

    councillor_id: str
    latency_ms: float
    claim: CouncillorClaim | None = None
    failure_reason: str | None = None


class ModelCouncil:
    """Concurrent, failure-isolated Magi council orchestrator (Slice 5.5).

    Conforms structurally to
    :class:`~rigpa_magi.protocol.ModelCouncilProtocol`. Construct one per
    request (the ``_council_id`` / selection state set by :meth:`fan_out`
    is consumed by :meth:`resolve`, so a single instance is not safe to
    share across concurrent councils).
    """

    def __init__(
        self,
        *,
        roster: list[MagiCouncillor],
        llm: LLMClient,
        publish: PublishPort,
        policy: PolicyDecision | None = None,
        sanitizer: InputSanitizer | None = None,
        settings: MagiSettings | None = None,
    ) -> None:
        """Wire the orchestrator to its injected dependencies.

        :param roster: The seated councillors, in roster order. Used for
            selection, weights and the resolution tie-break; must cover
            every fanned-out councillor id.
        :param llm: Async callable ``(messages, model) -> reply`` — the
            injected LLM seam (a mock in tests, a kernel-gateway adapter in
            production).
        :param publish: Async event-publisher port ``(topic, payload)``.
        :param policy: Governance seam gating fan-out; defaults to
            :class:`~rigpa_magi.policy.AllowAllPolicy` (real governance is
            Slice 5.8).
        :param sanitizer: Injection sanitiser reused for the inbound message
            and the model reply; defaults to a fresh
            :class:`~rigpa_magi.sandbox.InputSanitizer`.
        :param settings: Plugin settings (timeouts, concurrency, threshold);
            defaults to environment-driven :class:`MagiSettings`.
        """
        self._roster = list(roster)
        self._roster_ids = {c.id for c in self._roster}
        self._llm = llm
        self._publish = publish
        self._policy = policy if policy is not None else AllowAllPolicy()
        self._sanitizer = sanitizer if sanitizer is not None else InputSanitizer()
        self._settings = settings if settings is not None else MagiSettings()
        # Per-council state threaded from fan_out to resolve (see class doc).
        self._council_id: str | None = None
        self._thread_id: str | None = None
        self._selected: list[MagiCouncillor] = []
        self._failures: list[str] = []

    # ------------------------------------------------------------------
    # fan_out
    # ------------------------------------------------------------------

    async def fan_out(self, request: CouncilRequest) -> list[CouncillorClaim]:
        """Fan ``request`` out to the selected councillors; return their claims.

        Selects the enabled councillors named in ``request.councillor_ids``
        (unknown id → :class:`ValueError`; empty selection → ``ValueError``),
        sanitises the user message, emits ``magi.council.started``, dispatches
        one bounded, timed, isolated LLM call per councillor, emits one
        ``magi.member.replied`` per councillor (successes and abstains alike,
        in roster order), and returns the surviving claims in roster order.
        Abstains are excluded from the returned claims.
        """
        selected = self._select(request.councillor_ids)
        sanitised = self._sanitizer.sanitise(request.user_message)
        if sanitised.injection_markers_stripped:
            log.info(
                "council_input_sanitised",
                thread_id=request.thread_id,
                injection_markers_stripped=sanitised.injection_markers_stripped,
            )

        council_id = uuid.uuid4().hex
        self._council_id = council_id
        self._thread_id = request.thread_id
        self._selected = selected

        await self._emit_started(council_id, request, [c.id for c in selected])

        evidence_refs = [att.gnosis_report_id for att in request.context_attachments]
        user_turn = self._build_user_turn(sanitised.content, request.context_attachments)
        semaphore = asyncio.Semaphore(self._settings.max_concurrency)

        outcomes: dict[str, _Outcome] = {}
        async with asyncio.TaskGroup() as group:
            tasks = {
                councillor.id: group.create_task(
                    self._run_councillor(councillor, user_turn, evidence_refs, semaphore)
                )
                for councillor in selected
            }
        for councillor_id, task in tasks.items():
            outcomes[councillor_id] = task.result()

        # Emit member.replied and collect claims in roster order for a
        # deterministic transcript (resolve() is order-invariant, so this is
        # purely for clean logs/events).
        claims: list[CouncillorClaim] = []
        self._failures = []
        for councillor in selected:
            outcome = outcomes[councillor.id]
            await self._emit_member_replied(council_id, outcome)
            if outcome.claim is not None:
                claims.append(outcome.claim)
            else:
                self._failures.append(f"{councillor.id}: {outcome.failure_reason}")
        return claims

    def _select(self, requested_ids: list[str]) -> list[MagiCouncillor]:
        """Resolve requested ids to enabled councillors, in roster order.

        :raises ValueError: If an id is not on the roster, or if no enabled
            councillor is selected.
        """
        for councillor_id in requested_ids:
            if councillor_id not in self._roster_ids:
                raise ValueError(f"unknown councillor id: {councillor_id!r}")
        wanted = set(requested_ids)
        selected = [c for c in self._roster if c.id in wanted and c.enabled]
        if not selected:
            raise ValueError("no enabled councillors selected for this council")
        return selected

    @staticmethod
    def _build_user_turn(sanitised_message: str, attachments: list[EvidenceAttachment]) -> str:
        """Assemble the user turn: sanitised message + delimited context.

        Evidence attachments are appended inside an explicit ``<context>``
        block, never interpolated into a councillor's system prompt (the
        ``test_system_prompt_never_interpolated_with_user_content`` invariant).
        """
        if not attachments:
            return sanitised_message
        lines = [sanitised_message, "", "<context>"]
        lines.extend(f"[evidence:{att.gnosis_report_id}] {att.summary}" for att in attachments)
        lines.append("</context>")
        return "\n".join(lines)

    async def _run_councillor(
        self,
        councillor: MagiCouncillor,
        user_turn: str,
        evidence_refs: list[str],
        semaphore: asyncio.Semaphore,
    ) -> _Outcome:
        """Invoke one councillor in isolation, returning its :class:`_Outcome`.

        Bounds concurrency via ``semaphore``, times the LLM call out at
        ``settings.per_councillor_timeout_s``, sanitises the reply, and
        converts any exception or timeout into an abstain outcome so the
        sibling tasks in the fan-out ``TaskGroup`` are never cancelled (Q1).
        """
        async with semaphore:
            started = time.perf_counter()
            try:
                async with asyncio.timeout(self._settings.per_councillor_timeout_s):
                    messages = [
                        ChatMessage(role="system", content=councillor.system_prompt),
                        ChatMessage(role="user", content=user_turn),
                    ]
                    reply = await self._llm(messages, councillor.model)
                latency_ms = (time.perf_counter() - started) * 1000.0
                sanitised_reply = self._sanitizer.sanitise(reply)
                claim = CouncillorClaim(
                    councillor_id=councillor.id,
                    sanitised_content=sanitised_reply.content,
                    # TODO(5.x): real confidence calibration (Q2 fixes 1.0 for 5.5).
                    confidence=1.0,
                    evidence_refs=list(evidence_refs),
                    latency_ms=latency_ms,
                )
                return _Outcome(councillor_id=councillor.id, latency_ms=latency_ms, claim=claim)
            except TimeoutError:
                latency_ms = (time.perf_counter() - started) * 1000.0
                log.warning(
                    "councillor_timeout",
                    councillor_id=councillor.id,
                    timeout_s=self._settings.per_councillor_timeout_s,
                )
                return _Outcome(
                    councillor_id=councillor.id,
                    latency_ms=latency_ms,
                    failure_reason="timeout",
                )
            except Exception as exc:  # noqa: BLE001 — Q1: isolate any councillor failure.
                latency_ms = (time.perf_counter() - started) * 1000.0
                log.warning(
                    "councillor_failed",
                    councillor_id=councillor.id,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )
                return _Outcome(
                    councillor_id=councillor.id,
                    latency_ms=latency_ms,
                    failure_reason=f"{type(exc).__name__}: {exc}",
                )

    # ------------------------------------------------------------------
    # resolve
    # ------------------------------------------------------------------

    async def resolve(
        self, claims: list[CouncillorClaim], strategy: ResolutionStrategy
    ) -> CouncilResolution:
        """Reconcile ``claims`` into one resolution and emit ``council.resolved``.

        Delegates to the pure Slice 5.4 :func:`rigpa_magi.resolution.resolve`
        over the councillors selected in :meth:`fan_out`. When ``claims`` is
        empty (every councillor abstained), produces an explicit failure
        resolution instead of calling the pure function (which forbids an
        empty claim list) — and still emits ``magi.council.resolved``.
        """
        council_id = self._council_id or uuid.uuid4().hex
        thread_id = self._thread_id or "unknown"
        if not claims:
            resolution = self._failure_resolution(council_id, strategy)
        else:
            resolution = resolve_claims(
                strategy,
                claims,
                self._selected,
                council_id=council_id,
                high_confidence_threshold=self._settings.high_confidence_threshold,
            )
        await self._emit_resolved(resolution, thread_id)
        return resolution

    def _failure_resolution(
        self, council_id: str, strategy: ResolutionStrategy
    ) -> CouncilResolution:
        """Build the explicit total-failure resolution (every councillor abstained)."""
        failures = "; ".join(self._failures) if self._failures else "all councillors abstained"
        return CouncilResolution(
            council_id=council_id,
            strategy_used=strategy,
            resolved_content=(
                "The council could not reach a resolution: every councillor failed to respond."
            ),
            dissent_summary=f"total council failure — {failures}",
            evidence_refs=[],
        )

    # ------------------------------------------------------------------
    # stream_response
    # ------------------------------------------------------------------

    async def stream_response(self, resolution: CouncilResolution) -> AsyncIterator[str]:
        """Stream ``resolution.resolved_content`` back in fixed-size chunks.

        No native token stream (D5): the completed content string is sliced
        into ``_STREAM_CHUNK_SIZE`` chunks whose concatenation is byte-for-byte
        equal to ``resolved_content``. Empty content yields nothing.
        """
        content = resolution.resolved_content
        for start in range(0, len(content), _STREAM_CHUNK_SIZE):
            yield content[start : start + _STREAM_CHUNK_SIZE]

    # ------------------------------------------------------------------
    # message.sent (delivery signal — driven by the SSE route)
    # ------------------------------------------------------------------

    async def notify_delivered(self, resolution: CouncilResolution, thread_id: str) -> None:
        """Emit ``magi.message.sent`` after the resolved content reached the caller."""
        payload = MessageSentPayload(
            council_id=resolution.council_id,
            thread_id=thread_id,
            content_length=len(resolution.resolved_content),
            emitted_at=_now(),
        )
        await self._publish(MESSAGE_SENT_TOPIC, payload.model_dump(mode="json"))

    # ------------------------------------------------------------------
    # event emitters
    # ------------------------------------------------------------------

    async def _emit_started(
        self, council_id: str, request: CouncilRequest, councillor_ids: list[str]
    ) -> None:
        payload = CouncilStartedPayload(
            council_id=council_id,
            thread_id=request.thread_id,
            strategy=str(request.strategy),
            councillor_ids=councillor_ids,
            emitted_at=_now(),
        )
        await self._publish(COUNCIL_STARTED_TOPIC, payload.model_dump(mode="json"))

    async def _emit_member_replied(self, council_id: str, outcome: _Outcome) -> None:
        claim = outcome.claim
        payload = MemberRepliedPayload(
            council_id=council_id,
            councillor_id=outcome.councillor_id,
            confidence=claim.confidence if claim is not None else 0.0,
            latency_ms=outcome.latency_ms,
            evidence_ref_count=len(claim.evidence_refs) if claim is not None else 0,
            emitted_at=_now(),
        )
        await self._publish(MEMBER_REPLIED_TOPIC, payload.model_dump(mode="json"))

    async def _emit_resolved(self, resolution: CouncilResolution, thread_id: str) -> None:
        payload = CouncilResolvedPayload(
            council_id=resolution.council_id,
            thread_id=thread_id,
            strategy_used=str(resolution.strategy_used),
            has_dissent=resolution.dissent_summary is not None,
            evidence_ref_count=len(resolution.evidence_refs),
            emitted_at=_now(),
        )
        await self._publish(COUNCIL_RESOLVED_TOPIC, payload.model_dump(mode="json"))


def _now() -> datetime:
    """Return the current UTC, tz-aware timestamp for an event envelope."""
    return datetime.now(UTC)
