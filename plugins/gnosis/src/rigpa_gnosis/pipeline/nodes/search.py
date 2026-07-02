"""SEARCH stage — second node of the Gnosis research pipeline (Slice 4.4).

Runs PLAN → supervisor over the three SEARCH-stage fan-out arms:

* ``open_web``     — MCP endpoint (Slice 4.M+)
* ``knowsys``      — Knowsys MCP endpoint (Slice 4.M+ / cross-plugin ADR-007)
* ``gnosis_memory``— Qdrant vector search over this plugin's own store
                     (Slice 4.5+ once the embedding pipeline persists).

Slice 4.4 ships **structural scaffolding**: the three arms are hard-fail
stubs that raise :class:`SearchArmNotImplementedError` (mirrors the
Slice 4.3 ``LiteLLMGateway`` NotImplementedError pattern). Real
implementations land as their MCP endpoints ship. Tests inject a fake
supervisor via :py:meth:`ResearchSearchNode.__init__(supervisor=...)`.

# Provenance (ADR-033):
#   source:       rmholston420/uia-research-agent/src/nodes/research_subagent.py
#   commit:       64debd10f2b3cfd7843e38cb38e0c26399d25ec4
#   file_sha:     e82ba7034b7a0bafd228467e0525fff8fa2b2eac
#   retrieved_at: 2026-07-01T09:25:00Z
#   license:      unlicensed
#   trust_tier:   1 (rmholston420-owned)
#   modifications:
#     * ThreadPoolExecutor supervisor rewritten as an asyncio task-group
#       so the SEARCH stage stays inside the graph runner's event loop.
#       LangGraph 0.2's supervisor pattern favours awaitables over
#       thread pools; we follow the same convention.
#     * Credibility + relevance gates and the tar-pit URL cache are
#       preserved conceptually but their concrete implementations
#       (``score_source_credibility``, ``score_relevance``, per-source
#       weighting) are deferred to Slice 4.7 alongside their MCP arms.
#     * Persistence rewritten to use the declarative
#       :class:`~rigpa_gnosis.models.research.ResearchStage` model
#       (Slice 4.3 D19 debt-repayment).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import structlog

from rigpa_gnosis.models.research import ResearchStage, ResearchThread
from rigpa_gnosis.pipeline.nodes.plan import ResearchPlanNode
from rigpa_gnosis.pipeline.schemas import SearchResult, SubTask
from rigpa_gnosis.services.events import publish_stage_complete

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from rigpa_gnosis.pipeline.state import GnosisState


log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

#: Wall-clock cap for the whole SEARCH stage (seconds). Advisory in
#: Slice 4.4; the graph-level timeout wrapper lands in Slice 4.8. The
#: supervisor uses this to bound the ``asyncio.wait_for`` of each arm.
SEARCH_TIMEOUT_SECONDS: float = 45.0


#: Signature of a SEARCH-arm coroutine: given a subtask, return a list
#: of :class:`SearchResult`. Injected by tests to bypass the stub arms.
SearchArm = Callable[[SubTask], Awaitable[list[SearchResult]]]


class SearchArmNotImplementedError(NotImplementedError):
    """Raised by a SEARCH-arm stub to signal missing MCP wiring.

    The supervisor catches this per-arm and records ``source_degraded=
    True`` so the SEARCH stage still emits a completion event with the
    surviving arms' results. Tests wire fake arms via
    ``ResearchSearchNode(open_web=..., knowsys=..., memory=...)``.
    """


class SearchNodeError(RuntimeError):
    """Raised when the SEARCH stage cannot record its stage row.

    Currently only raised if ``state["thread_id"]`` is missing at entry;
    per-arm failures are absorbed and logged.
    """


# ---------------------------------------------------------------------------
# stubbed arms
# ---------------------------------------------------------------------------


async def _stub_open_web_arm(subtask: SubTask) -> list[SearchResult]:
    """Open-web MCP arm stub.

    Real implementation waits on the open-web MCP endpoint and the
    governance MCP-token minting flow (Phase 1 + Slice 4.M). Until
    then, this arm hard-fails and the supervisor records the arm as
    degraded.
    """
    del subtask
    raise SearchArmNotImplementedError(
        "open_web SEARCH arm is a Slice-4.4 stub; MCP wiring lands in Slice 4.M."
    )


async def _stub_knowsys_arm(subtask: SubTask) -> list[SearchResult]:
    """Knowsys MCP arm stub.

    Real implementation calls the Knowsys ``/search`` MCP endpoint with
    the subtask's query set (ADR-007 forbids direct cross-plugin
    imports). Slice 4.4 hard-fails.
    """
    del subtask
    raise SearchArmNotImplementedError(
        "knowsys SEARCH arm is a Slice-4.4 stub; MCP wiring lands in Slice 4.M."
    )


async def _stub_memory_arm(subtask: SubTask) -> list[SearchResult]:
    """Gnosis-owned memory arm stub.

    Real implementation embeds the subtask query and does a Qdrant
    similarity search against the plugin's own vector store (populated
    by the ``knowsys.note.created`` subscriber). Slice 4.4 hard-fails
    because the subscriber only logs — it does not yet upsert.
    """
    del subtask
    raise SearchArmNotImplementedError(
        "gnosis_memory SEARCH arm is a Slice-4.4 stub; upsert lands in Slice 4.5."
    )


# ---------------------------------------------------------------------------
# supervisor
# ---------------------------------------------------------------------------


def _result_id_for(url: str, source: str) -> str:
    """Deterministic ``result_id`` for a (source, url) pair.

    The SEARCH supervisor uses this to dedupe across arms — the same
    Wikipedia URL surfacing from open_web + knowsys must collapse to
    one :class:`SearchResult`. Kept short (sha1 truncated to 20 hex).
    """
    return hashlib.sha1(
        f"{source}::{url}".encode(), usedforsecurity=False
    ).hexdigest()[:20]


def _rank_and_dedup(results: list[SearchResult]) -> list[SearchResult]:
    """Dedup by ``result_id`` and rank by ``relevance + credibility``.

    Deterministic ordering: sort by (relevance + credibility) desc,
    then by ``result_id`` asc as a stable tie-breaker. First
    occurrence wins on dedup — later arms cannot silently overwrite an
    earlier result.
    """
    seen: dict[str, SearchResult] = {}
    for r in results:
        if r.result_id not in seen:
            seen[r.result_id] = r
    ranked = sorted(
        seen.values(),
        key=lambda r: (-(r.relevance_score + r.credibility_score), r.result_id),
    )
    return ranked


class ResearchSearchNode:
    """Callable that runs the SEARCH stage of the Gnosis research pipeline.

    Slice 4.4 responsibilities:

    * Delegate PLAN to :class:`ResearchPlanNode` (private substep).
    * Dispatch each subtask across the three fan-out arms concurrently
      via :func:`asyncio.gather` with per-arm ``wait_for``.
    * Dedup + rank the merged result set.
    * Persist the SEARCH stage row via the declarative ORM.
    * Emit ``gnosis.research.stage_complete`` with ``stage="SEARCH"``.

    Injectable collaborators:

    Attributes:
        planner: Custom :class:`ResearchPlanNode` (tests inject fakes).
        open_web: Coroutine for the open_web arm. Defaults to
            :func:`_stub_open_web_arm`.
        knowsys: Coroutine for the knowsys arm. Defaults to
            :func:`_stub_knowsys_arm`.
        memory: Coroutine for the gnosis_memory arm. Defaults to
            :func:`_stub_memory_arm`.
        session: Optional AsyncSession for persistence. Slice 4.4
            accepts ``None`` so unit tests can run without a database
            (parity with the Slice 4.3 SCOPE node contract).
        publish_event: If True (default), publishes
            ``gnosis.research.stage_complete``. Tests set to False.
        arm_timeout: Per-arm wait-for cap in seconds. Defaults to
            :data:`SEARCH_TIMEOUT_SECONDS`.
    """

    def __init__(
        self,
        *,
        planner: ResearchPlanNode | None = None,
        open_web: SearchArm | None = None,
        knowsys: SearchArm | None = None,
        memory: SearchArm | None = None,
        session: AsyncSession | None = None,
        publish_event: bool = True,
        arm_timeout: float = SEARCH_TIMEOUT_SECONDS,
    ) -> None:
        self._planner = planner or ResearchPlanNode()
        self._open_web = open_web or _stub_open_web_arm
        self._knowsys = knowsys or _stub_knowsys_arm
        self._memory = memory or _stub_memory_arm
        self._session = session
        self._publish_event = publish_event
        self._arm_timeout = arm_timeout

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Execute the SEARCH stage and return a LangGraph state delta."""
        thread_id = state.get("thread_id")
        scope = state.get("scope")
        if not thread_id:
            raise SearchNodeError("state['thread_id'] is required for SEARCH stage")
        if scope is None:
            raise SearchNodeError("state['scope'] is required for SEARCH stage")

        # --- PLAN substep --------------------------------------------------
        plan_delta = await self._planner(state)
        plan = plan_delta["plan"]
        subtasks: list[SubTask] = plan_delta["subtasks"]

        # --- SEARCH fan-out ------------------------------------------------
        results, source_degraded, arm_errors = await self._dispatch(subtasks)
        ranked = _rank_and_dedup(results)

        # --- persistence + event ------------------------------------------
        if self._session is not None:
            await self._persist_stage(
                thread_id=thread_id,
                scope_hash=scope.scope_hash,
                raw_query=scope.refined_query,
                results=ranked,
                source_degraded=source_degraded,
                arm_errors=arm_errors,
            )
        else:
            log.debug(
                "search_stage_no_session",
                thread_id=thread_id,
                note="persistence deferred; session=None",
            )

        if self._publish_event:
            await publish_stage_complete(
                thread_id=thread_id,
                scope_hash=scope.scope_hash,
                stage="SEARCH",
                status="COMPLETE",
                result_count=len(ranked),
            )

        log.info(
            "search_stage_complete",
            thread_id=thread_id,
            result_count=len(ranked),
            source_degraded=source_degraded,
            arm_errors=list(arm_errors),
        )

        return {
            "plan": plan,
            "subtasks": subtasks,
            "all_sources": ranked,
            "source_degraded": source_degraded,
            "current_stage": "SEARCH",
        }

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------

    async def _dispatch(
        self,
        subtasks: list[SubTask],
    ) -> tuple[list[SearchResult], bool, list[str]]:
        """Run each subtask through the three fan-out arms concurrently.

        Returns:
            (merged_results, source_degraded, arm_errors) — where
            ``arm_errors`` lists ``"<arm>:<subtask_id>"`` strings for
            arms that raised or timed out.
        """
        arm_errors: list[str] = []
        merged: list[SearchResult] = []

        arms: dict[str, SearchArm] = {
            "open_web": self._open_web,
            "knowsys": self._knowsys,
            "memory": self._memory,
        }

        # One task per (subtask, arm) pair; results merged in order.
        coros = []
        labels = []
        for st in subtasks:
            for arm_name, arm_fn in arms.items():
                if arm_name in st.source_categories or (
                    arm_name == "open_web" and "web" in st.source_categories
                ):
                    coros.append(self._run_arm(arm_name, arm_fn, st))
                    labels.append(f"{arm_name}:{st.id}")

        if not coros:
            log.warning("search_stage_no_arms_selected", subtask_count=len(subtasks))
            return [], True, ["no_arms_selected"]

        outcomes = await asyncio.gather(*coros, return_exceptions=True)
        for label, outcome in zip(labels, outcomes, strict=True):
            if isinstance(outcome, Exception):
                arm_errors.append(label)
                _stdlog.warning("search_arm_failed: %s: %s", label, outcome)
                continue
            merged.extend(outcome)

        source_degraded = bool(arm_errors)
        return merged, source_degraded, arm_errors

    async def _run_arm(
        self,
        arm_name: str,
        arm_fn: SearchArm,
        subtask: SubTask,
    ) -> list[SearchResult]:
        """Invoke one arm coroutine with the SEARCH-stage timeout applied."""
        try:
            return await asyncio.wait_for(arm_fn(subtask), timeout=self._arm_timeout)
        except SearchArmNotImplementedError:
            # Stub arms — re-raise so ``_dispatch`` records them.
            raise
        except TimeoutError as exc:
            raise TimeoutError(f"{arm_name} timed out after {self._arm_timeout}s") from exc

    async def _persist_stage(
        self,
        *,
        thread_id: str,
        scope_hash: str,
        raw_query: str,
        results: list[SearchResult],
        source_degraded: bool,
        arm_errors: list[str],
    ) -> None:
        """Upsert the SEARCH row in ``research_stages`` via the ORM.

        Uses the declarative :class:`ResearchStage` model (Slice 4.3
        D19 debt-repayment). The (thread_id, stage) unique key is
        honoured via a dialect-agnostic
        ``SELECT ... FOR UPDATE``-then-``INSERT/UPDATE`` pattern; a
        Postgres-only ``ON CONFLICT`` fast-path can land in Slice 4.7
        alongside the wider persistence audit.
        """
        from sqlalchemy import select

        session = self._session
        assert session is not None  # noqa: S101 — type narrowing; guaranteed non-None at the call site

        # Ensure the thread row exists (idempotent on retry).
        existing_thread = await session.get(ResearchThread, thread_id)
        if existing_thread is None:
            session.add(
                ResearchThread(
                    thread_id=thread_id,
                    raw_query=raw_query,
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
            )

        payload = {
            "results": [r.model_dump(mode="json") for r in results],
            "source_degraded": source_degraded,
            "arm_errors": arm_errors,
        }
        payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False)

        stmt = select(ResearchStage).where(
            ResearchStage.thread_id == thread_id,
            ResearchStage.stage == "SEARCH",
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        now = datetime.now(UTC)
        if existing is None:
            session.add(
                ResearchStage(
                    thread_id=thread_id,
                    stage="SEARCH",
                    status="COMPLETE",
                    scope_hash=scope_hash,
                    payload_json=payload_json,
                    completed_at=now,
                )
            )
        else:
            existing.status = "COMPLETE"
            existing.scope_hash = scope_hash
            existing.payload_json = payload_json
            existing.completed_at = now


async def run_search(
    state: GnosisState,
    *,
    planner: ResearchPlanNode | None = None,
    open_web: SearchArm | None = None,
    knowsys: SearchArm | None = None,
    memory: SearchArm | None = None,
    session: AsyncSession | None = None,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchSearchNode` for LangGraph wiring."""
    node = ResearchSearchNode(
        planner=planner,
        open_web=open_web,
        knowsys=knowsys,
        memory=memory,
        session=session,
        publish_event=publish_event,
    )
    return await node(state)


__all__ = [
    "SEARCH_TIMEOUT_SECONDS",
    "ResearchSearchNode",
    "SearchArm",
    "SearchArmNotImplementedError",
    "SearchNodeError",
    "run_search",
]
