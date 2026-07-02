"""PLAN stage — sub-node inside the Gnosis SEARCH stage (Slice 4.4).

# Provenance (ADR-033):
#   source:       rmholston420/uia-research-agent/src/nodes/plan_node.py
#   commit:       64debd10f2b3cfd7843e38cb38e0c26399d25ec4
#   file_sha:     d52496154c89d226e003c0d2ade7a08149038129
#   retrieved_at: 2026-07-01T09:25:00Z
#   license:      unlicensed
#   trust_tier:   1 (rmholston420-owned)
#   modifications:
#     * Ported from the LangChain ``get_planner_llm().invoke(messages)``
#       shape to the Slice 4.3 gateway seam
#       (``get_gateway().chat(messages, workload_hint="batch")``).
#     * Rebound state IO to :class:`GnosisState` (input =
#       ``state["scope"]`` + ``state["raw_query"]``; output = a
#       :class:`PlanOutput` under ``state["plan"]``).
#     * Fallback plan now emits a single :class:`SubTask` with
#       ``source_categories=["web"]``. Slice 4.4 does not consume the
#       ``progress_events`` bus (that's Slice 4.7); structured logging
#       replaces upstream's ``emit_step`` calls.
#     * The class is instantiable (``ResearchPlanNode``) so tests and
#       the graph builder can inject collaborators; ``run_plan`` is the
#       thin functional shim LangGraph wires by name.

Consumes the caller's :class:`~rigpa_gnosis.pipeline.state.GnosisState`
(specifically ``scope`` from the SCOPE stage output); produces an update
dict carrying ``plan`` (the frozen :class:`PlanOutput`) and
``subtasks`` (the concrete list dispatched to the supervisor).
Persistence of the PLAN stage row lives with the SEARCH node — PLAN is
a private substep of SEARCH per phase-04 §4.D and does not emit its own
``gnosis.research.stage_complete`` event.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import structlog
from pydantic import ValidationError
from rigpa.core.llm import LLMMessage, get_gateway

from rigpa_gnosis.pipeline.prompts.planner import (
    PLANNER_SYSTEM_PROMPT,
    PLANNER_USER_TEMPLATE,
)
from rigpa_gnosis.pipeline.schemas import PlanOutput, ResearchScope, SubTask
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object

if TYPE_CHECKING:
    from rigpa_gnosis.pipeline.state import GnosisState

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)


class PlanNodeError(RuntimeError):
    """Raised when the planner cannot produce even a fallback plan.

    In practice we always emit the single-task fallback rather than
    raise, so callers only see this if the state precondition
    (``state["scope"]`` present) is violated.
    """


#: Frozen source-category vocabulary the SEARCH stage supports in
#: Slice 4.4. The planner may request additional categories; the plan
#: node intersects with this whitelist. Slice 4.7+ re-introduces
#: ``scholar`` / ``github`` / ``news`` as their MCP arms land.
_ALLOWED_SOURCES: tuple[str, ...] = ("web", "knowsys", "memory")

#: Concurrency caps by effort level. Match the planner-prompt guidance
#: (LOW/MEDIUM/HIGH taxonomy) and stay within :class:`PlanOutput`'s
#: schema-level cap (``active_subagent_count <= 8``).
_MAX_SUBAGENTS: dict[str, int] = {"low": 1, "medium": 4, "high": 8}

#: Max OODA iterations per subagent by effort level. Advisory in Slice
#: 4.4; the supervisor honours whichever value the planner returns
#: bounded by these caps.
_MAX_ITER: dict[str, int] = {"low": 3, "medium": 6, "high": 12}


class ResearchPlanNode:
    """Callable that runs the PLAN sub-stage.

    A class (not a bare function) so tests can inject a fake gateway or
    a fixed ``current_date``. Instances are cheap to construct; the
    graph builder can instantiate one per compiled graph or per
    request.

    Attributes:
        constraints: User-supplied constraints text passed through to
            the planner user template.
        allowed_sources: Whitelist of source categories the planner may
            emit. Defaults to :data:`_ALLOWED_SOURCES`.
    """

    def __init__(
        self,
        *,
        constraints: str = "",
        allowed_sources: tuple[str, ...] | None = None,
    ) -> None:
        self._constraints = constraints or "None"
        self._allowed_sources = allowed_sources or _ALLOWED_SOURCES

    async def __call__(self, state: GnosisState) -> dict[str, Any]:
        """Execute the PLAN sub-stage and return a state delta.

        Reads ``state["scope"]``; raises :class:`PlanNodeError` if it is
        missing. Never raises for LLM parse errors — the fallback plan
        is always emitted so SEARCH can proceed with reduced coverage.
        """
        scope = state.get("scope")
        if scope is None:
            raise PlanNodeError("state['scope'] is required for PLAN sub-stage")

        try:
            plan = await self._call_planner(scope=scope)
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            _stdlog.warning("plan_stage_parse_fallback: %s", exc)
            plan = self._fallback_plan(scope=scope)
        except NotImplementedError as exc:
            # Unmonkeypatched gateway → configuration bug, not runtime.
            _stdlog.warning("plan_stage_gateway_stub: %s", exc)
            plan = self._fallback_plan(scope=scope)
        except Exception as exc:  # noqa: BLE001 — always fall back
            _stdlog.warning("plan_stage_gateway_error: %s", exc)
            plan = self._fallback_plan(scope=scope)

        # Assign subagent slots and honour the effort-based concurrency cap.
        subtasks = self._assign_slots(plan.subtasks, effort=plan.effort_level)
        active = min(len(subtasks), _MAX_SUBAGENTS[plan.effort_level])
        max_iter = min(plan.max_iterations_per_subagent, _MAX_ITER[plan.effort_level])
        plan = plan.model_copy(
            update={
                "active_subagent_count": active,
                "max_iterations_per_subagent": max_iter,
                "subtasks": subtasks,
            }
        )

        log.info(
            "plan_stage_complete",
            effort=plan.effort_level,
            subtask_count=len(subtasks),
            active_subagent_count=active,
            max_iterations_per_subagent=max_iter,
        )

        return {"plan": plan, "subtasks": subtasks}

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------

    async def _call_planner(self, *, scope: ResearchScope) -> PlanOutput:
        """Call the LLM gateway, parse + validate a :class:`PlanOutput`.

        Uses ``workload_hint="batch"`` (ADR-016) — planning is not
        latency-sensitive relative to the SEARCH fan-out that follows.
        """
        now = datetime.now(UTC)
        user = PLANNER_USER_TEMPLATE.format(
            current_date=now.strftime("%Y-%m-%d"),
            current_year=now.year,
            refined_query=scope.refined_query,
            sub_questions_bullets="\n".join(f"- {q}" for q in scope.sub_questions),
            domain_tags=", ".join(scope.domain_tags),
            constraints=self._constraints,
            allowed_sources=", ".join(self._allowed_sources),
        )
        gateway = get_gateway()
        response = await gateway.chat(
            [
                LLMMessage(role="system", content=PLANNER_SYSTEM_PROMPT),
                LLMMessage(role="user", content=user),
            ],
            workload_hint="batch",
        )
        raw = extract_json_object(response.content)

        # Filter subtask.source_categories to the allowed whitelist.
        for st in raw.get("subtasks") or []:
            cats = [c.lower() for c in (st.get("source_categories") or ["web"])]
            filtered = [c for c in cats if c in self._allowed_sources]
            st["source_categories"] = filtered or ["web"]

        return PlanOutput.model_validate(raw)

    def _fallback_plan(self, *, scope: ResearchScope) -> PlanOutput:
        """Single-subtask plan used when the planner LLM misbehaves.

        Slice 4.4 keeps the fallback minimal: one ``medium`` effort
        subtask carrying the refined query and the SCOPE sub-questions
        as seed queries. Enough for the SEARCH supervisor to dispatch a
        single stub subagent so the pipeline still emits one
        :data:`gnosis.research.stage_complete` for the SEARCH stage.
        """
        seed_queries = [scope.refined_query, *scope.sub_questions][:5]
        subtask = SubTask(
            id="task_1",
            question=scope.refined_query,
            execution_type="parallel",
            effort="medium",
            depends_on=[],
            source_categories=list(self._allowed_sources),
            search_queries=seed_queries,
        )
        return PlanOutput(
            effort_level="medium",
            subtasks=[subtask],
            max_iterations_per_subagent=_MAX_ITER["medium"],
            active_subagent_count=1,
        )

    def _assign_slots(self, subtasks: list[SubTask], *, effort: str) -> list[SubTask]:
        """Fill in ``assigned_to`` for each subtask.

        The planner may leave ``assigned_to`` empty; the supervisor
        needs it populated so its ThreadPoolExecutor can log per-slot
        progress. Uses ``subagent_{i+1}`` for parity with the upstream
        research-agent's naming (Slice 4.3 D19 keeps upstream naming
        where possible).
        """
        del effort  # signature parity for future effort-aware slot
        return [
            st.model_copy(update={"assigned_to": st.assigned_to or f"subagent_{i + 1}"})
            for i, st in enumerate(subtasks)
        ]


async def run_plan(
    state: GnosisState,
    *,
    constraints: str = "",
    allowed_sources: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Functional shim over :class:`ResearchPlanNode` for LangGraph wiring."""
    node = ResearchPlanNode(constraints=constraints, allowed_sources=allowed_sources)
    return await node(state)
