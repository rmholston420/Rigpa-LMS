"""Tests for the PLAN sub-stage (Slice 4.4).

The PLAN node is a private sub-step of SEARCH — it does not emit its
own ``gnosis.research.stage_complete`` event and does not persist
anything on its own (SEARCH's persistence helper writes both).

The tests here focus on:

1. Happy path — a well-formed planner JSON is validated into a
   :class:`PlanOutput` and subtasks receive ``assigned_to`` slots.
2. Fallback path — a mangled JSON response produces the single-subtask
   fallback so SEARCH can still run.
3. Gateway-stub path — the default ``NotImplementedError`` from the
   Slice-4.3 :class:`LiteLLMGateway` triggers the fallback (rather
   than exploding).
4. Source-category whitelist — planner-suggested categories outside
   the Slice-4.4 vocabulary are filtered out.
5. Effort-based concurrency caps — planners cannot over-schedule
   subagents beyond the effort-level cap.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa_gnosis.pipeline.nodes.plan import (
    _MAX_ITER,
    _MAX_SUBAGENTS,
    PlanNodeError,
    run_plan,
)
from rigpa_gnosis.pipeline.schemas import PlanOutput, ResearchScope, SubTask
from rigpa_gnosis.pipeline.state import GnosisState

# ---------------------------------------------------------------------------
# Fixtures / doubles
# ---------------------------------------------------------------------------


DEFAULT_SCOPE = ResearchScope(
    refined_query="What is rigpa in Dzogchen?",
    sub_questions=[
        "How does Dzogchen define rigpa?",
        "How is rigpa distinguished from sems?",
    ],
    domain_tags=["dzogchen", "phenomenology"],
)


DEFAULT_PLAN_JSON: dict[str, Any] = {
    "effort_level": "medium",
    "subtasks": [
        {
            "id": "task_1",
            "question": "How does Dzogchen define rigpa phenomenologically?",
            "execution_type": "parallel",
            "effort": "medium",
            "depends_on": [],
            "source_categories": ["web", "knowsys"],
            "search_queries": ["rigpa phenomenology dzogchen", "primary sources rigpa"],
        },
        {
            "id": "task_2",
            "question": "What differentiates rigpa from sems?",
            "execution_type": "parallel",
            "effort": "medium",
            "depends_on": [],
            "source_categories": ["web"],
            "search_queries": ["rigpa vs sems dzogchen"],
        },
    ],
    "max_iterations_per_subagent": 6,
    "active_subagent_count": 2,
}


class FakePlanGateway:
    """Deterministic planner-LLM substitute (parity with test_scope's FakeGateway)."""

    def __init__(
        self,
        payload: dict[str, Any] | None = None,
        *,
        wrap_in_prose: bool = False,
        raise_exc: Exception | None = None,
    ) -> None:
        self._payload = payload if payload is not None else DEFAULT_PLAN_JSON
        self._wrap = wrap_in_prose
        self._raise = raise_exc
        self.calls = 0

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "batch",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        self.calls += 1
        del messages, temperature, max_output_tokens
        if self._raise is not None:
            raise self._raise
        body = json.dumps(self._payload)
        if self._wrap:
            body = f"Sure, here is the plan:\n```json\n{body}\n```\nThat's it."
        return LLMResponse(content=body, model="fake-planner", finish_reason="stop")


@pytest.fixture
def initial_state() -> GnosisState:
    return GnosisState(
        thread_id="thread-abc",
        raw_query=DEFAULT_SCOPE.refined_query,
        scope=DEFAULT_SCOPE,
        current_stage="SCOPE",
        error_log=[],
    )


@pytest.fixture
def _reset_gateway_after():
    yield
    from rigpa.core.llm.gateway import LiteLLMGateway

    set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


class TestPlanNodeHappyPath:
    async def test_returns_plan_output_with_subtasks(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        gw = FakePlanGateway()
        set_gateway(gw)
        delta = await run_plan(initial_state)
        assert gw.calls == 1
        assert isinstance(delta["plan"], PlanOutput)
        assert len(delta["subtasks"]) == 2
        assert all(isinstance(st, SubTask) for st in delta["subtasks"])

    async def test_planner_output_wrapped_in_prose(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        set_gateway(FakePlanGateway(wrap_in_prose=True))
        delta = await run_plan(initial_state)
        assert delta["plan"].effort_level == "medium"

    async def test_subagent_slots_assigned(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        set_gateway(FakePlanGateway())
        delta = await run_plan(initial_state)
        slots = [st.assigned_to for st in delta["subtasks"]]
        assert slots == ["subagent_1", "subagent_2"]

    async def test_workload_hint_is_batch(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        """PLAN is not latency-sensitive; ADR-016 hint must be ``batch``."""

        seen_hint: list[WorkloadHint] = []

        class HintCapture(FakePlanGateway):
            async def chat(  # type: ignore[override]
                self,
                messages: list[LLMMessage],
                *,
                workload_hint: WorkloadHint = "batch",
                temperature: float = 0.0,
                max_output_tokens: int | None = None,
            ) -> LLMResponse:
                seen_hint.append(workload_hint)
                return await super().chat(
                    messages,
                    workload_hint=workload_hint,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )

        set_gateway(HintCapture())
        await run_plan(initial_state)
        assert seen_hint == ["batch"]


# ---------------------------------------------------------------------------
# Fallback path
# ---------------------------------------------------------------------------


class TestPlanNodeFallback:
    async def test_mangled_json_produces_fallback(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        class BrokenGateway:
            async def chat(self, *args: Any, **kwargs: Any) -> LLMResponse:  # noqa: ANN401
                return LLMResponse(content="not-json at all", model="x", finish_reason="stop")

        set_gateway(BrokenGateway())
        delta = await run_plan(initial_state)
        # Single-subtask fallback.
        assert len(delta["subtasks"]) == 1
        assert delta["subtasks"][0].id == "task_1"
        # Seed queries include the refined query + scope sub-questions.
        seeds = delta["subtasks"][0].search_queries
        assert DEFAULT_SCOPE.refined_query in seeds

    async def test_gateway_stub_produces_fallback(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        """The Slice-4.3 ``LiteLLMGateway`` stub raises ``NotImplementedError``.

        PLAN treats this as a configuration bug at runtime and falls
        back rather than exploding — the SEARCH stage still needs to
        emit exactly one ``gnosis.research.stage_complete`` per thread.
        """
        # LiteLLMGateway is now a real Ollama implementation; inject an
        # explicit NotImplementedError stub to exercise the fallback path.
        class _StubGateway:
            async def chat(self, *a, **kw):
                raise NotImplementedError("stub")

        set_gateway(_StubGateway())
        delta = await run_plan(initial_state)
        assert len(delta["subtasks"]) == 1

    async def test_runtime_exception_produces_fallback(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        set_gateway(FakePlanGateway(raise_exc=RuntimeError("upstream 502")))
        delta = await run_plan(initial_state)
        assert len(delta["subtasks"]) == 1

    async def test_missing_scope_raises(
        self,
        _reset_gateway_after: None,
    ) -> None:
        set_gateway(FakePlanGateway())
        state: GnosisState = GnosisState(thread_id="t", raw_query="q")  # no scope
        with pytest.raises(PlanNodeError, match="state\\['scope'\\]"):
            await run_plan(state)


# ---------------------------------------------------------------------------
# Whitelist + caps
# ---------------------------------------------------------------------------


class TestPlanNodeGuards:
    async def test_planner_categories_intersected_with_whitelist(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        payload = {
            **DEFAULT_PLAN_JSON,
            "subtasks": [
                {
                    **DEFAULT_PLAN_JSON["subtasks"][0],
                    "source_categories": ["web", "scholar", "github"],
                },
            ],
        }
        set_gateway(FakePlanGateway(payload=payload))
        delta = await run_plan(initial_state)
        cats = delta["subtasks"][0].source_categories
        # ``scholar`` / ``github`` are outside the Slice-4.4 whitelist.
        assert set(cats).issubset({"web", "knowsys", "memory"})
        assert "web" in cats

    async def test_empty_category_list_falls_back_to_web(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        payload = {
            **DEFAULT_PLAN_JSON,
            "subtasks": [
                {
                    **DEFAULT_PLAN_JSON["subtasks"][0],
                    "source_categories": ["scholar", "news"],
                },
            ],
        }
        set_gateway(FakePlanGateway(payload=payload))
        delta = await run_plan(initial_state)
        assert delta["subtasks"][0].source_categories == ["web"]

    async def test_effort_cap_bounds_active_subagent_count(
        self,
        initial_state: GnosisState,
        _reset_gateway_after: None,
    ) -> None:
        # LOW effort with 3 subtasks → active_subagent_count clamped to 1.
        payload = {
            "effort_level": "low",
            "subtasks": [
                {**DEFAULT_PLAN_JSON["subtasks"][0], "id": f"task_{i}"}
                for i in range(1, 4)
            ],
            "max_iterations_per_subagent": 8,
            "active_subagent_count": 8,
        }
        set_gateway(FakePlanGateway(payload=payload))
        delta = await run_plan(initial_state)
        assert delta["plan"].active_subagent_count == _MAX_SUBAGENTS["low"]
        assert delta["plan"].max_iterations_per_subagent == _MAX_ITER["low"]
