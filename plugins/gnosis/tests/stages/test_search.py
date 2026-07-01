"""Tests for the SEARCH stage (Slice 4.4).

Slice 4.4 ships structural scaffolding: the SEARCH fan-out arms are
stubs. These tests exercise the supervisor's behaviour by injecting
fake arms:

* Happy path — with fake arms wired for all three (open_web / knowsys /
  memory), SEARCH returns a deduped, ranked list of :class:`SearchResult`.
* Degraded path — if any arm raises, SEARCH still completes with
  ``source_degraded=True`` and emits its stage_complete event
  (acceptance criterion #4).
* Event path — the ``gnosis.research.stage_complete`` envelope carries
  ``stage="SEARCH"`` and ``result_count`` (acceptance criterion #5).
* PLAN delegation — a fake planner short-circuits the LLM path so the
  SEARCH tests do not need a gateway monkeypatch.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from rigpa.core.events import get_event_bus
from rigpa_gnosis.pipeline.nodes.plan import ResearchPlanNode
from rigpa_gnosis.pipeline.nodes.search import (
    ResearchSearchNode,
    SearchArmNotImplementedError,
    SearchNodeError,
    _rank_and_dedup,
    _result_id_for,
    run_search,
)
from rigpa_gnosis.pipeline.schemas import (
    PlanOutput,
    ResearchScope,
    SearchResult,
    SubTask,
)
from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import STAGE_COMPLETE_TOPIC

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


class FakePlanNode(ResearchPlanNode):
    """Skip the LLM — return a hard-coded :class:`PlanOutput`.

    Lets SEARCH tests focus on the supervisor's fan-out semantics
    without wiring a gateway monkeypatch per test.
    """

    def __init__(self, plan: PlanOutput) -> None:
        super().__init__()
        self._plan = plan

    async def __call__(self, state: GnosisState) -> dict[str, Any]:  # type: ignore[override]
        return {"plan": self._plan, "subtasks": list(self._plan.subtasks)}


def _make_plan(source_categories: list[str] | None = None) -> PlanOutput:
    cats = source_categories or ["web", "knowsys", "memory"]
    return PlanOutput(
        effort_level="medium",
        subtasks=[
            SubTask(
                id="task_1",
                question="How does Dzogchen define rigpa?",
                execution_type="parallel",
                effort="medium",
                depends_on=[],
                assigned_to="subagent_1",
                source_categories=cats,
                search_queries=["rigpa dzogchen"],
            )
        ],
        max_iterations_per_subagent=6,
        active_subagent_count=1,
    )


def _make_result(source: str, url: str, *, rel: float = 0.5, cred: float = 0.5) -> SearchResult:
    return SearchResult(
        result_id=_result_id_for(url, source),
        source=source,
        url=url,
        title=f"{source} result",
        snippet="stub snippet",
        relevance_score=rel,
        credibility_score=cred,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


@pytest.fixture
def initial_state() -> GnosisState:
    return GnosisState(
        thread_id="thread-search-abc",
        raw_query=DEFAULT_SCOPE.refined_query,
        scope=DEFAULT_SCOPE,
        current_stage="SCOPE",
        error_log=[],
        all_sources=[],
        failed_urls=set(),
        source_degraded=False,
    )


# ---------------------------------------------------------------------------
# Happy path — all three arms succeed
# ---------------------------------------------------------------------------


class TestSearchNodeHappyPath:
    async def test_returns_deduped_ranked_results(
        self, initial_state: GnosisState
    ) -> None:
        async def fake_web(_st: SubTask) -> list[SearchResult]:
            return [_make_result("open_web", "https://example.com/a", rel=0.8, cred=0.7)]

        async def fake_knowsys(_st: SubTask) -> list[SearchResult]:
            return [_make_result("knowsys", "knowsys://note/1", rel=0.5, cred=0.9)]

        async def fake_memory(_st: SubTask) -> list[SearchResult]:
            return [_make_result("memory", "memory://vec/xyz", rel=0.3, cred=0.6)]

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan()),
            open_web=fake_web,
            knowsys=fake_knowsys,
            memory=fake_memory,
            session=None,
            publish_event=False,
        )
        delta = await node(initial_state)
        results: list[SearchResult] = delta["all_sources"]
        assert len(results) == 3
        # Ranked by (relevance + credibility) desc.
        assert results[0].source == "open_web"  # 0.8 + 0.7 = 1.5
        assert results[1].source == "knowsys"  # 0.5 + 0.9 = 1.4
        assert results[2].source == "memory"  # 0.3 + 0.6 = 0.9
        assert delta["source_degraded"] is False
        assert delta["current_stage"] == "SEARCH"

    async def test_arm_selection_honours_source_categories(
        self, initial_state: GnosisState
    ) -> None:
        """A subtask restricted to ``["knowsys"]`` only dispatches the knowsys arm."""
        called = {"open_web": 0, "knowsys": 0, "memory": 0}

        async def fake_web(_st: SubTask) -> list[SearchResult]:
            called["open_web"] += 1
            return []

        async def fake_knowsys(_st: SubTask) -> list[SearchResult]:
            called["knowsys"] += 1
            return [_make_result("knowsys", "knowsys://note/only")]

        async def fake_memory(_st: SubTask) -> list[SearchResult]:
            called["memory"] += 1
            return []

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan(source_categories=["knowsys"])),
            open_web=fake_web,
            knowsys=fake_knowsys,
            memory=fake_memory,
            session=None,
            publish_event=False,
        )
        await node(initial_state)
        assert called == {"open_web": 0, "knowsys": 1, "memory": 0}

    async def test_web_alias_dispatches_open_web(
        self, initial_state: GnosisState
    ) -> None:
        """The planner emits ``["web"]``; the SEARCH supervisor routes to open_web."""
        called = {"open_web": 0}

        async def fake_web(_st: SubTask) -> list[SearchResult]:
            called["open_web"] += 1
            return [_make_result("open_web", "https://example.com/x")]

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan(source_categories=["web"])),
            open_web=fake_web,
            knowsys=None,  # default stubs
            memory=None,
            session=None,
            publish_event=False,
        )
        await node(initial_state)
        assert called["open_web"] == 1


# ---------------------------------------------------------------------------
# Degraded path
# ---------------------------------------------------------------------------


class TestSearchNodeDegraded:
    async def test_all_stub_arms_produce_degraded(
        self, initial_state: GnosisState
    ) -> None:
        """Slice-4.4 default: all three arms are stubs → source_degraded=True."""
        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan()),
            session=None,
            publish_event=False,
        )
        delta = await node(initial_state)
        assert delta["all_sources"] == []
        assert delta["source_degraded"] is True

    async def test_one_arm_fails_others_survive(
        self, initial_state: GnosisState
    ) -> None:
        async def fake_web(_st: SubTask) -> list[SearchResult]:
            return [_make_result("open_web", "https://example.com/a")]

        async def broken_knowsys(_st: SubTask) -> list[SearchResult]:
            raise RuntimeError("knowsys MCP 500")

        async def fake_memory(_st: SubTask) -> list[SearchResult]:
            return [_make_result("memory", "memory://vec/xyz")]

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan()),
            open_web=fake_web,
            knowsys=broken_knowsys,
            memory=fake_memory,
            session=None,
            publish_event=False,
        )
        delta = await node(initial_state)
        # open_web + memory results survive; knowsys is degraded.
        sources = {r.source for r in delta["all_sources"]}
        assert sources == {"open_web", "memory"}
        assert delta["source_degraded"] is True

    async def test_arm_timeout_produces_degraded(
        self, initial_state: GnosisState
    ) -> None:
        import asyncio

        async def slow_arm(_st: SubTask) -> list[SearchResult]:
            await asyncio.sleep(5.0)
            return []

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan(source_categories=["knowsys"])),
            knowsys=slow_arm,
            session=None,
            publish_event=False,
            arm_timeout=0.05,
        )
        delta = await node(initial_state)
        assert delta["source_degraded"] is True
        assert delta["all_sources"] == []


# ---------------------------------------------------------------------------
# Event emission
# ---------------------------------------------------------------------------


class TestSearchNodeEventEmission:
    async def test_publishes_stage_complete_with_result_count(
        self, initial_state: GnosisState
    ) -> None:
        received: list[tuple[str, Any]] = []

        async def handler(event_type: str, payload: Any) -> None:
            received.append((event_type, payload))

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        async def fake_web(_st: SubTask) -> list[SearchResult]:
            return [_make_result("open_web", "https://example.com/a")]

        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan(source_categories=["web"])),
            open_web=fake_web,
            session=None,
            publish_event=True,
        )
        await node(initial_state)
        assert len(received) == 1
        _, payload = received[0]
        assert payload["stage"] == "SEARCH"
        assert payload["status"] == "COMPLETE"
        assert payload["thread_id"] == "thread-search-abc"
        assert payload["scope_hash"] == DEFAULT_SCOPE.scope_hash
        assert payload["result_count"] == 1

    async def test_missing_thread_id_raises(self) -> None:
        node = ResearchSearchNode(
            planner=FakePlanNode(_make_plan()),
            session=None,
            publish_event=False,
        )
        state = GnosisState(raw_query="q", scope=DEFAULT_SCOPE)
        with pytest.raises(SearchNodeError, match="thread_id"):
            await node(state)


# ---------------------------------------------------------------------------
# Dedup + ranking helpers
# ---------------------------------------------------------------------------


class TestDedupAndRank:
    def test_dedup_by_result_id_first_wins(self) -> None:
        r1 = _make_result("open_web", "https://example.com/a", rel=0.9)
        r2 = _make_result("open_web", "https://example.com/a", rel=0.1)  # same id
        r3 = _make_result("knowsys", "knowsys://note/1", rel=0.5)
        merged = _rank_and_dedup([r1, r2, r3])
        assert len(merged) == 2

    def test_stable_ranking_by_scores(self) -> None:
        low = _make_result("open_web", "https://a.example", rel=0.1, cred=0.1)
        high = _make_result("knowsys", "https://b.example", rel=0.9, cred=0.9)
        mid = _make_result("memory", "https://c.example", rel=0.5, cred=0.5)
        ranked = _rank_and_dedup([low, mid, high])
        assert [r.source for r in ranked] == ["knowsys", "memory", "open_web"]

    def test_stub_arm_error_class(self) -> None:
        # Sanity: the sentinel error subclass we rely on.
        assert issubclass(SearchArmNotImplementedError, NotImplementedError)


# ---------------------------------------------------------------------------
# Functional shim
# ---------------------------------------------------------------------------


class TestRunSearchShim:
    async def test_shim_delegates_to_node(self, initial_state: GnosisState) -> None:
        async def fake_web(_st: SubTask) -> list[SearchResult]:
            return [_make_result("open_web", "https://example.com/z")]

        # Inject a fake planner via a pre-monkeypatched module attribute.
        # ``run_search`` accepts planner/open_web/... kwargs.
        delta = await run_search(
            initial_state,
            planner=FakePlanNode(_make_plan(source_categories=["web"])),
            open_web=fake_web,
            session=None,
            publish_event=False,
        )
        assert len(delta["all_sources"]) == 1
