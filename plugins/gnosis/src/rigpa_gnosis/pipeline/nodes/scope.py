"""SCOPE stage — first node of the Gnosis research pipeline (Slice 4.3).

# Provenance (ADR-033):
#   source: rmholston420/uia-research-agent/src/nodes/scope_node.py
#   commit: 64debd10f2b3cfd7843e38cb38e0c26399d25ec4 (main HEAD 2026-04-24)
#   file_sha: 61fed85e78fbb3af3b9fb6102fff6ab9087b209d
#   retrieved_at: 2026-07-01T08:45Z
#   license: unlicensed (no LICENSE file present on upstream)
#   trust_tier: 1 (rmholston420-owned)
#   modifications:
#     * LangChain ``get_planner_llm()`` replaced with the ADR-016 gateway
#       stub (``rigpa.core.llm.get_gateway().chat(..., workload_hint="interactive")``).
#     * Output schema realigned to Slice 4.3's ``ResearchScope`` fields
#       (refined_query / sub_questions / budgets / domain_tags), and the
#       ``scope_hash`` derived by the pydantic after-validator.
#     * ``check_prior_research`` / ``emit_step`` dropped — memory lookup
#       is a Slice 4.5+ concern; progress events flow through the shared
#       kernel EventBus (``gnosis.research.stage_complete``).
#     * Slice 4.4 update: raw-SQL ``_persist_stage`` replaced with the
#       declarative :class:`~rigpa_gnosis.models.research.ResearchStage`
#       ORM path (D19 debt-repayment). Private ``_extract_json_object``
#       extracted to :mod:`rigpa_gnosis.pipeline.utils.parsing` so PLAN
#       and subagent nodes can share it.

Consumes the caller's :class:`~rigpa_gnosis.pipeline.state.GnosisState`
(specifically ``thread_id`` + ``raw_query``); produces an update dict
carrying ``scope`` (the frozen :class:`ResearchScope`) and
``current_stage="SCOPE"``. Persistence to ``research_stages`` and
publication of ``gnosis.research.stage_complete`` happen inside
:py:meth:`ResearchScopeNode.__call__` so the LangGraph adaptor stays a
thin wrapper.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import structlog

from rigpa.core.llm import LLMMessage, get_gateway
from rigpa_gnosis.models.research import ResearchStage, ResearchThread
from rigpa_gnosis.pipeline.prompts.scope import (
    SCOPE_SYSTEM_PROMPT,
    SCOPE_USER_TEMPLATE,
)
from rigpa_gnosis.pipeline.schemas import ResearchScope
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object
from rigpa_gnosis.services.events import publish_stage_complete
from rigpa_gnosis.services.logos_query import LOGOSQueryService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)


class ScopeNodeError(RuntimeError):
    """Raised when the SCOPE stage cannot produce a valid ``ResearchScope``.

    Callers catch this to record ``status=ERROR`` on the stage event and
    surface a diagnostic to the graph runner.
    """


class ResearchScopeNode:
    """Callable that runs the SCOPE stage of the Gnosis research pipeline.

    A class (not a bare function) so we can inject collaborators — the
    LOGOS service, an optional ``AsyncSession`` for persistence, and a
    custom ``constraints`` string — at construction while keeping the
    LangGraph ``__call__(state) -> state_delta`` contract.

    Instances are cheap to construct; the graph builder can instantiate
    one per compiled graph or per request, either works.

    Attributes:
        logos: LOGOS query service (Slice 4.3 stub, Slice 4.9 real).
        session: Optional AsyncSession for persisting the stage row to
            ``research_stages``. Slice 4.3 accepts ``None`` so unit
            tests can run without a database; production wiring lands
            in Slice 4.4 alongside the graph runner.
        constraints: User-supplied constraints text passed through to
            the SCOPE user template.
        publish_event: If True (default), publishes
            ``gnosis.research.stage_complete`` on the kernel EventBus.
            Tests set this to False when they want to inspect state
            without side-effects.
    """

    def __init__(
        self,
        *,
        logos: LOGOSQueryService | None = None,
        session: AsyncSession | None = None,
        constraints: str = "",
        publish_event: bool = True,
    ) -> None:
        self._logos = logos or LOGOSQueryService()
        self._session = session
        self._constraints = constraints or "None"
        self._publish_event = publish_event

    async def __call__(self, state: GnosisState) -> dict:
        """Execute the SCOPE stage and return a LangGraph state delta.

        Reads ``state["thread_id"]`` and ``state["raw_query"]``; raises
        :class:`ScopeNodeError` if either is missing. Emits a
        ``gnosis.research.stage_complete`` event on the shared EventBus
        with ``stage="SCOPE"`` and the frozen ``scope_hash``.

        Returns the delta ``{"scope": ResearchScope, "current_stage":
        "SCOPE"}`` that LangGraph merges into the running state.
        """
        thread_id = state.get("thread_id")
        raw_query = state.get("raw_query")
        if not thread_id:
            raise ScopeNodeError("state['thread_id'] is required for SCOPE stage")
        if not raw_query:
            raise ScopeNodeError("state['raw_query'] is required for SCOPE stage")

        scope = await self._scope_query(raw_query=raw_query)

        # Slice 4.3 defers real ORM persistence to Slice 4.4 (when the
        # graph runner + session fixtures land). If a session is passed
        # in, persist; otherwise skip and log. See D19 in
        # phase-04-reconciliation.md for the rationale.
        if self._session is not None:
            await self._persist_stage(
                session=self._session,
                thread_id=thread_id,
                scope=scope,
            )
        else:
            log.debug(
                "scope_stage_no_session",
                thread_id=thread_id,
                note="persistence deferred to Slice 4.4",
            )

        if self._publish_event:
            await publish_stage_complete(
                thread_id=thread_id,
                scope_hash=scope.scope_hash,
                stage="SCOPE",
                status="COMPLETE",
            )

        log.info(
            "scope_stage_complete",
            thread_id=thread_id,
            scope_hash=scope.scope_hash,
            sub_question_count=len(scope.sub_questions),
            domain_tag_count=len(scope.domain_tags),
        )

        return {
            "scope": scope,
            "current_stage": "SCOPE",
        }

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------

    async def _scope_query(self, *, raw_query: str) -> ResearchScope:
        """Call the LLM gateway and parse a :class:`ResearchScope`.

        Wraps parse + validation errors into :class:`ScopeNodeError` so
        the pipeline can decide whether to retry or bail. Gateway calls
        pass ``workload_hint="interactive"`` (ADR-016) — SCOPE is a
        user-facing latency-sensitive stage.
        """
        axiom = self._logos.query_axiom("research.scope_discipline")
        system = SCOPE_SYSTEM_PROMPT.format(scope_discipline_axiom=axiom)
        user = SCOPE_USER_TEMPLATE.format(
            raw_query=raw_query,
            constraints=self._constraints,
            current_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        )
        gateway = get_gateway()
        try:
            response = await gateway.chat(
                [LLMMessage(role="system", content=system), LLMMessage(role="user", content=user)],
                workload_hint="interactive",
            )
        except NotImplementedError as exc:
            # Unmonkeypatched gateway → this is a configuration bug, not
            # a runtime failure. Surface loudly.
            raise ScopeNodeError(
                "LiteLLM gateway is a stub; production wiring lands in "
                "Phase 1. Tests must inject a fake via "
                "rigpa.core.llm.set_gateway(...)."
            ) from exc
        except Exception as exc:  # noqa: BLE001 — surface all gateway errors
            _stdlog.warning("scope_stage_gateway_error: %s", exc)
            raise ScopeNodeError(f"SCOPE gateway call failed: {exc}") from exc

        try:
            data = extract_json_object(response.content)
        except (ValueError, json.JSONDecodeError) as exc:
            raise ScopeNodeError(
                f"SCOPE LLM returned invalid JSON: {response.content[:200]!r}"
            ) from exc

        try:
            return ResearchScope(**data)
        except Exception as exc:  # pydantic ValidationError, plus fallbacks
            raise ScopeNodeError(
                f"SCOPE LLM output failed schema validation: {exc}. "
                f"Raw payload: {data!r}"
            ) from exc

    async def _persist_stage(
        self,
        *,
        session: AsyncSession,
        thread_id: str,
        scope: ResearchScope,
    ) -> None:
        """Upsert the SCOPE row in ``research_stages`` via the declarative ORM.

        Slice 4.4 repays D19 by dropping the Slice-4.3 raw-SQL escape
        hatch. Uses a dialect-agnostic
        ``SELECT``-then-``INSERT/UPDATE`` pattern so the same code path
        works on the Postgres production dialect and the SQLite CI
        dialect. ADR-007's within-plugin FK carve-out still applies:
        both ``research_threads`` and ``research_stages`` are Gnosis-
        owned.
        """
        from sqlalchemy import select

        now = datetime.now(timezone.utc)

        # Ensure the thread row exists (idempotent).
        existing_thread = await session.get(ResearchThread, thread_id)
        if existing_thread is None:
            session.add(
                ResearchThread(
                    thread_id=thread_id,
                    raw_query=scope.refined_query,
                    created_at=now,
                    updated_at=now,
                )
            )

        stmt = select(ResearchStage).where(
            ResearchStage.thread_id == thread_id,
            ResearchStage.stage == "SCOPE",
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            session.add(
                ResearchStage(
                    thread_id=thread_id,
                    stage="SCOPE",
                    status="COMPLETE",
                    scope_hash=scope.scope_hash,
                    payload_json=scope.model_dump_json(),
                    completed_at=now,
                )
            )
        else:
            existing.status = "COMPLETE"
            existing.scope_hash = scope.scope_hash
            existing.payload_json = scope.model_dump_json()
            existing.completed_at = now


async def run_scope(
    state: GnosisState,
    *,
    logos: LOGOSQueryService | None = None,
    session: AsyncSession | None = None,
    constraints: str = "",
    publish_event: bool = True,
) -> dict:
    """Functional shim over :class:`ResearchScopeNode` for LangGraph wiring.

    LangGraph's ``StateGraph.add_node`` accepts either a callable or a
    dedicated node object; this helper exists so a graph builder can
    write ``g.add_node("scope", run_scope)`` and stay close to the uia
    convention. Instantiating a fresh node per invocation is cheap.
    """
    node = ResearchScopeNode(
        logos=logos,
        session=session,
        constraints=constraints,
        publish_event=publish_event,
    )
    return await node(state)
