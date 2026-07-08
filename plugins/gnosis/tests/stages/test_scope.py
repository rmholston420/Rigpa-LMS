"""Slice 4.3 SCOPE stage — unit and behavioural tests.

Covers the acceptance criteria enumerated in
``slice-4.3-planning.md`` §Acceptance:

1. Deterministic fixture: ``raw_query="What is the nature of rigpa in Dzogchen?"``
   → ``ResearchScope`` with ``2 ≤ len(sub_questions) ≤ 6``.
2. ``scope_hash`` stable across two identical inputs.
3. SCOPE row persisted to ``research_stages`` with ``stage="SCOPE"`` and
   ``status="COMPLETE"`` (deferred to Slice 4.4 for real DB; here we
   assert the persistence helper's SQL shape via a session mock).
4. ``gnosis.research.stage_complete`` emitted with ``stage="SCOPE"``.
5. Alembic migration round-trip is covered by
   ``backend/tests/plugins/test_gnosis_migrations.py`` (existing) once
   the migration lands.
6. Slice 4.2 + 4.2.1 tests remain green (verified by the full suite).

The gateway is monkeypatched in every test via ``set_gateway`` so no
network / model deps run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import ValidationError
from rigpa.core.events import get_event_bus
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa_gnosis.pipeline.nodes.scope import (
    ResearchScopeNode,
    ScopeNodeError,
    run_scope,
)
from rigpa_gnosis.pipeline.schemas import (
    DEFAULT_EPISTEMIC_BUDGET,
    DEFAULT_TIME_BUDGET_SECONDS,
    ResearchScope,
)
from rigpa_gnosis.pipeline.state import GnosisState, new_initial_state
from rigpa_gnosis.pipeline.utils.parsing import extract_json_object as _extract_json_object
from rigpa_gnosis.services.events import STAGE_COMPLETE_TOPIC
from rigpa_gnosis.services.logos_query import (
    LOGOSQueryService,
    UnknownAxiomError,
)

# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------


DEFAULT_LLM_JSON: dict[str, Any] = {
    "refined_query": "What is rigpa in Dzogchen and how is it distinguished from ordinary mind?",
    "sub_questions": [
        "How does Dzogchen define rigpa phenomenologically?",
        "What differentiates rigpa from sems (ordinary mind)?",
        "Which primary sources establish the rigpa/sems distinction?",
    ],
    "epistemic_budget": 8,
    "time_budget_seconds": 120,
    "domain_tags": ["dzogchen", "phenomenology", "tibetan-buddhism"],
}


@dataclass
class _RecordedCall:
    """One captured ``chat`` invocation."""

    messages: list[LLMMessage]
    workload_hint: WorkloadHint
    temperature: float
    max_output_tokens: int | None


class FakeGateway:
    """Deterministic LiteLLM gateway substitute.

    Returns a canned JSON payload wrapped in prose so the test verifies
    that ``_extract_json_object`` copes with real-world LLM output.
    """

    def __init__(self, payload: dict[str, Any] | None = None, *, wrap_in_prose: bool = False) -> None:
        self._payload = payload if payload is not None else DEFAULT_LLM_JSON
        self._wrap = wrap_in_prose
        self.calls: list[_RecordedCall] = []

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "interactive",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        self.calls.append(
            _RecordedCall(
                messages=list(messages),
                workload_hint=workload_hint,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
        )
        body = json.dumps(self._payload)
        if self._wrap:
            body = f"Here is the scope:\n```json\n{body}\n```\nThat should do it."
        return LLMResponse(content=body, model="fake-model", finish_reason="stop")


class RaisingGateway:
    """Gateway that raises a non-``NotImplementedError`` — simulates provider failure."""

    async def chat(self, *args: Any, **kwargs: Any) -> LLMResponse:  # noqa: ANN401
        raise RuntimeError("upstream 502")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_event_bus():
    """Ensure a clean EventBus between tests so publish assertions are hermetic."""
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


@pytest.fixture()
def fake_gateway() -> FakeGateway:
    gw = FakeGateway()
    set_gateway(gw)
    yield gw
    # Reset to the hard-fail default so a later test that forgets to
    # inject a gateway fails loudly instead of leaking this fake.
    from rigpa.core.llm.gateway import LiteLLMGateway

    set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# LOGOSQueryService stub
# ---------------------------------------------------------------------------


class TestLOGOSQueryServiceStub:
    def test_scope_axiom_returns_non_empty_string(self) -> None:
        svc = LOGOSQueryService()
        text = svc.query_axiom("research.scope_discipline")
        assert isinstance(text, str)
        assert len(text) > 20  # not the empty-string placeholder

    def test_unknown_axiom_raises_typed_error(self) -> None:
        svc = LOGOSQueryService()
        with pytest.raises(UnknownAxiomError):
            svc.query_axiom("research.does_not_exist")


# ---------------------------------------------------------------------------
# JSON extraction
# ---------------------------------------------------------------------------


class TestExtractJsonObject:
    def test_plain_json(self) -> None:
        assert _extract_json_object('{"a": 1}') == {"a": 1}

    def test_json_with_leading_prose(self) -> None:
        text = 'Sure! Here is the scope: {"a": 1, "b": [2, 3]} — enjoy.'
        assert _extract_json_object(text) == {"a": 1, "b": [2, 3]}

    def test_json_in_markdown_fence(self) -> None:
        text = 'Here you go:\n```json\n{"a": 1}\n```\nDone.'
        assert _extract_json_object(text) == {"a": 1}

    def test_no_json_raises(self) -> None:
        with pytest.raises(ValueError):
            _extract_json_object("no braces at all here")

    def test_malformed_json_raises(self) -> None:
        with pytest.raises(json.JSONDecodeError):
            _extract_json_object("{'not json': True}")


# ---------------------------------------------------------------------------
# ResearchScope schema
# ---------------------------------------------------------------------------


class TestResearchScope:
    def test_construct_with_defaults(self) -> None:
        scope = ResearchScope(
            refined_query="q",
            sub_questions=["a", "b"],
            domain_tags=["x"],
        )
        assert scope.epistemic_budget == DEFAULT_EPISTEMIC_BUDGET
        assert scope.time_budget_seconds == DEFAULT_TIME_BUDGET_SECONDS
        assert len(scope.scope_hash) == 64
        assert all(c in "0123456789abcdef" for c in scope.scope_hash)

    def test_scope_hash_deterministic(self) -> None:
        args = dict(
            refined_query="same",
            sub_questions=["p", "q"],
            domain_tags=["t"],
        )
        a = ResearchScope(**args)
        b = ResearchScope(**args)
        assert a.scope_hash == b.scope_hash

    def test_scope_hash_changes_with_query(self) -> None:
        a = ResearchScope(refined_query="a", sub_questions=["x", "y"], domain_tags=["t"])
        b = ResearchScope(refined_query="b", sub_questions=["x", "y"], domain_tags=["t"])
        assert a.scope_hash != b.scope_hash

    def test_frozen_model(self) -> None:
        scope = ResearchScope(refined_query="q", sub_questions=["a", "b"], domain_tags=["t"])
        with pytest.raises(ValidationError):
            scope.refined_query = "other"  # type: ignore[misc]

    def test_extra_fields_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ResearchScope(
                refined_query="q",
                sub_questions=["a", "b"],
                domain_tags=["t"],
                bogus_field="x",  # type: ignore[call-arg]
            )

    @pytest.mark.parametrize(
        "sub_questions",
        [
            [],  # too few
            ["only-one"],  # still too few
            [f"q{i}" for i in range(7)],  # too many
        ],
    )
    def test_sub_questions_length_constraint(self, sub_questions: list[str]) -> None:
        with pytest.raises(ValidationError):
            ResearchScope(
                refined_query="q",
                sub_questions=sub_questions,
                domain_tags=["t"],
            )

    def test_epistemic_budget_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            ResearchScope(
                refined_query="q",
                sub_questions=["a", "b"],
                domain_tags=["t"],
                epistemic_budget=0,
            )

    def test_hash_stable_across_serialisation_roundtrip(self) -> None:
        original = ResearchScope(
            refined_query="q",
            sub_questions=["a", "b", "c"],
            domain_tags=["t1", "t2"],
        )
        dumped = original.model_dump()
        restored = ResearchScope(**dumped)
        assert restored.scope_hash == original.scope_hash


# ---------------------------------------------------------------------------
# GnosisState
# ---------------------------------------------------------------------------


class TestGnosisState:
    def test_new_initial_state_populates_thread_id(self) -> None:
        state = new_initial_state("what is x?")
        assert state["raw_query"] == "what is x?"
        assert len(state["thread_id"]) == 32  # uuid4 hex
        assert state["current_stage"] == "init"

    def test_explicit_thread_id_preserved(self) -> None:
        state = new_initial_state("q", thread_id="abc123")
        assert state["thread_id"] == "abc123"


# ---------------------------------------------------------------------------
# ResearchScopeNode — happy path + errors
# ---------------------------------------------------------------------------


class TestResearchScopeNode:
    async def test_happy_path_returns_delta(self, fake_gateway: FakeGateway) -> None:
        state = new_initial_state("What is rigpa?")
        node = ResearchScopeNode(publish_event=False)
        delta = await node(state)

        assert set(delta.keys()) == {"scope", "current_stage"}
        assert delta["current_stage"] == "SCOPE"
        scope = delta["scope"]
        assert isinstance(scope, ResearchScope)
        assert 2 <= len(scope.sub_questions) <= 6

    async def test_gateway_called_with_interactive_workload_hint(
        self, fake_gateway: FakeGateway
    ) -> None:
        state = new_initial_state("What is rigpa?")
        await ResearchScopeNode(publish_event=False)(state)

        assert len(fake_gateway.calls) == 1
        call = fake_gateway.calls[0]
        # ADR-016 pins the hint for user-facing SCOPE.
        assert call.workload_hint == "interactive"
        # Two messages: system + user.
        assert len(call.messages) == 2
        assert call.messages[0].role == "system"
        assert call.messages[1].role == "user"

    async def test_axiom_text_inlined_in_system_prompt(
        self, fake_gateway: FakeGateway
    ) -> None:
        state = new_initial_state("What is rigpa?")
        await ResearchScopeNode(publish_event=False)(state)

        system_content = fake_gateway.calls[0].messages[0].content
        # The scope-discipline axiom text should be present verbatim.
        assert "Scope discipline" in system_content

    async def test_wraps_llm_output_in_prose_ok(self) -> None:
        # A gateway that returns JSON wrapped in prose still parses.
        gw = FakeGateway(wrap_in_prose=True)
        set_gateway(gw)
        try:
            state = new_initial_state("q")
            delta = await ResearchScopeNode(publish_event=False)(state)
            assert isinstance(delta["scope"], ResearchScope)
        finally:
            from rigpa.core.llm.gateway import LiteLLMGateway

            set_gateway(LiteLLMGateway())

    async def test_missing_thread_id_raises(self, fake_gateway: FakeGateway) -> None:
        state: GnosisState = {"raw_query": "q"}  # type: ignore[typeddict-item]
        with pytest.raises(ScopeNodeError, match="thread_id"):
            await ResearchScopeNode()(state)

    async def test_missing_raw_query_raises(self, fake_gateway: FakeGateway) -> None:
        state: GnosisState = {"thread_id": "t"}  # type: ignore[typeddict-item]
        with pytest.raises(ScopeNodeError, match="raw_query"):
            await ResearchScopeNode()(state)

    async def test_unmonkeypatched_gateway_raises_typed(self) -> None:
        # Inject a gateway that raises LLMCallError (simulating an unreachable
        # Ollama backend) so the test stays hermetic regardless of whether
        # a local Ollama server is running.
        from rigpa.core.llm import LLMCallError

        class _OfflineGateway:
            async def chat(self, *a, **kw):
                raise LLMCallError("connection refused — offline stub")

        set_gateway(_OfflineGateway())
        state = new_initial_state("q")
        with pytest.raises(ScopeNodeError, match="gateway call failed"):
            await ResearchScopeNode()(state)

    async def test_gateway_exception_surfaces_as_scope_error(self) -> None:
        set_gateway(RaisingGateway())
        try:
            state = new_initial_state("q")
            with pytest.raises(ScopeNodeError, match="gateway call failed"):
                await ResearchScopeNode(publish_event=False)(state)
        finally:
            from rigpa.core.llm.gateway import LiteLLMGateway

            set_gateway(LiteLLMGateway())

    async def test_bad_json_surfaces_as_scope_error(self) -> None:
        class BadJsonGateway:
            async def chat(self, *args: Any, **kwargs: Any) -> LLMResponse:  # noqa: ANN401
                return LLMResponse(content="not json at all", model="x")

        set_gateway(BadJsonGateway())
        try:
            state = new_initial_state("q")
            with pytest.raises(ScopeNodeError, match="invalid JSON"):
                await ResearchScopeNode(publish_event=False)(state)
        finally:
            from rigpa.core.llm.gateway import LiteLLMGateway

            set_gateway(LiteLLMGateway())

    async def test_schema_violation_surfaces_as_scope_error(self) -> None:
        # LLM returns valid JSON but with only 1 sub_question (violates min_length=2).
        payload = dict(DEFAULT_LLM_JSON, sub_questions=["only one"])
        set_gateway(FakeGateway(payload=payload))
        try:
            state = new_initial_state("q")
            with pytest.raises(ScopeNodeError, match="schema validation"):
                await ResearchScopeNode(publish_event=False)(state)
        finally:
            from rigpa.core.llm.gateway import LiteLLMGateway

            set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# Event publication
# ---------------------------------------------------------------------------


class TestScopeEventPublication:
    async def test_publishes_stage_complete(self, fake_gateway: FakeGateway) -> None:
        received: list[tuple[str, Any]] = []

        async def handler(event_type: str, payload: Any) -> None:
            received.append((event_type, payload))

        bus = get_event_bus()
        bus.subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = new_initial_state("What is rigpa?")
        delta = await run_scope(state)

        assert len(received) == 1
        event_type, payload = received[0]
        assert event_type == STAGE_COMPLETE_TOPIC
        assert payload["stage"] == "SCOPE"
        assert payload["status"] == "COMPLETE"
        assert payload["thread_id"] == state["thread_id"]
        assert payload["scope_hash"] == delta["scope"].scope_hash
        assert payload["payload_version"] == 1

    async def test_publish_event_false_skips_bus(self, fake_gateway: FakeGateway) -> None:
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            received.append((event_type, payload))

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)

        state = new_initial_state("q")
        await run_scope(state, publish_event=False)

        assert received == []


# ---------------------------------------------------------------------------
# Persistence helper (session mock)
# ---------------------------------------------------------------------------


class _RecordingResult:
    """Minimal ``Result`` stand-in supporting ``.scalar_one_or_none()``."""

    def scalar_one_or_none(self) -> None:
        return None


class _RecordingSession:
    """Minimal AsyncSession stand-in for the Slice-4.4 ORM persistence path.

    Records ``get`` lookups and ``add`` insertions so the test can assert
    that both the ``research_threads`` and ``research_stages`` rows are
    materialised. Returns ``None`` from ``get`` and an empty result from
    ``execute(select(...))`` so the node exercises the create branch.
    """

    def __init__(self) -> None:
        self.gets: list[tuple[Any, Any]] = []
        self.added: list[Any] = []
        self.executions: list[Any] = []
        self.flushes: int = 0

    async def get(self, model: Any, ident: Any) -> Any:
        self.gets.append((model, ident))
        return None

    async def execute(self, statement: Any) -> _RecordingResult:
        self.executions.append(statement)
        return _RecordingResult()

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    async def flush(self) -> None:
        self.flushes += 1


class TestScopePersistence:
    async def test_persistence_writes_thread_and_stage_rows(
        self, fake_gateway: FakeGateway
    ) -> None:
        from rigpa_gnosis.models.research import ResearchStage, ResearchThread

        session = _RecordingSession()
        state = new_initial_state("q", thread_id="abc")
        await ResearchScopeNode(session=session, publish_event=False)(state)  # type: ignore[arg-type]

        # Thread lookup then stage lookup — 1 get + 1 execute(select).
        assert len(session.gets) == 1
        assert session.gets[0][0] is ResearchThread
        assert session.gets[0][1] == "abc"
        assert len(session.executions) == 1

        # Two ORM inserts: one ResearchThread + one ResearchStage.
        assert len(session.added) == 2
        thread_row = next(r for r in session.added if isinstance(r, ResearchThread))
        stage_row = next(r for r in session.added if isinstance(r, ResearchStage))

        assert thread_row.thread_id == "abc"
        assert stage_row.thread_id == "abc"
        assert stage_row.stage == "SCOPE"
        assert stage_row.status == "COMPLETE"
        assert len(stage_row.scope_hash) == 64

    async def test_no_session_skips_persistence(self, fake_gateway: FakeGateway) -> None:
        # Just make sure the no-session path doesn't crash.
        state = new_initial_state("q")
        delta = await ResearchScopeNode(publish_event=False)(state)
        assert "scope" in delta


# ---------------------------------------------------------------------------
# Determinism spot-check across two invocations
# ---------------------------------------------------------------------------


class TestScopeDeterminism:
    async def test_identical_input_same_hash(self, fake_gateway: FakeGateway) -> None:
        state1 = new_initial_state("Q", thread_id="t1")
        state2 = new_initial_state("Q", thread_id="t2")

        d1 = await ResearchScopeNode(publish_event=False)(state1)
        d2 = await ResearchScopeNode(publish_event=False)(state2)

        # Same LLM output (fake is deterministic) → same scope_hash across
        # threads. thread_id is not part of the hash.
        assert d1["scope"].scope_hash == d2["scope"].scope_hash



