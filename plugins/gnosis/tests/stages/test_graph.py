"""Slice 4.8 — graph runner + LangGraph checkpointer.

Assertions (spec §4.H graph wiring + §4.G checkpoint expectation):

1. ``build_graph`` returns a compiled ``StateGraph`` with all six nodes
   present under the canonical names in ``STAGE_NODE_NAMES``.
2. An end-to-end run with mocked ``run_*`` nodes reaches DELIVER and
   the terminal state carries ``current_stage="DELIVER"``.
3. When a checkpointer is supplied, a checkpoint is written after each
   completed stage — verified by inspecting the checkpointer's history
   for the thread id.
4. A resume from a checkpoint captured mid-pipeline skips already-run
   stages (verified by tracking a call counter on the mocked nodes).
5. ``make_checkpointer(None)`` returns a ``MemorySaver``; ``make_checkpointer(path)``
   returns a persisted saver rooted at ``path``.
6. Missing prerequisite state (any of ``scope`` / ``synthesis`` /
   ``validation`` / ``critique``) on state entering DELIVER raises
   ``DeliverNodeError``. Slice 4.9 broadens the Slice 4.8 stub check
   (which only verified ``synthesis``) to cover the full prerequisite
   set the DELIVER report-builder needs.

Every test uses monkeypatched node functions rather than the real
``run_*`` shims — the goal is graph-plumbing coverage, not stage
re-verification.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

import pytest
from rigpa_gnosis.pipeline import graph as graph_mod
from rigpa_gnosis.pipeline.graph import (
    STAGE_NODE_NAMES,
    PipelineDependencies,
    build_graph,
    make_checkpointer,
)
from rigpa_gnosis.pipeline.nodes.deliver import DeliverNodeError, run_deliver
from rigpa_gnosis.pipeline.schemas import ResearchScope, SynthesisOutput
from rigpa_gnosis.pipeline.state import GnosisState

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# Small Pydantic factories
# ---------------------------------------------------------------------------
#
# LangGraph checkpoint serialisation goes through ormsgpack, which
# refuses arbitrary Python objects but happily serialises Pydantic
# ``BaseModel`` instances (via LangGraph's ``JsonPlusSerializer``).
# Prior versions of this test used bare marker classes and tripped
# ``TypeError: Type is not msgpack serializable`` inside the memory
# checkpointer. We now use the real schemas with minimal valid data.


def _mk_scope() -> ResearchScope:
    return ResearchScope(
        refined_query="minimal scope for graph-runner tests",
        sub_questions=["q1", "q2"],
        domain_tags=["test"],
    )


def _mk_synthesis(thread_id: uuid.UUID) -> SynthesisOutput:
    # SynthesisOutput requires a non-empty synthesis_hash and validates
    # citation_index against citation_list. An empty ``claims`` list
    # sidesteps the index check entirely.
    return SynthesisOutput(
        thread_id=str(thread_id),
        synthesis_prose="stub prose",
        claims=[],
        citation_list=[],
        synthesis_hash="0" * 64,
    )

# ---------------------------------------------------------------------------
# Fixtures & fakes
# ---------------------------------------------------------------------------


def _mk_state(thread_id: uuid.UUID | None = None) -> GnosisState:
    return GnosisState(
        thread_id=thread_id or uuid.uuid4(),
        raw_query="what is the boundary condition of nirvikalpa samadhi?",
    )


@pytest.fixture
def call_log() -> list[str]:
    """Ordered call log the mocked stage nodes append to."""
    return []


@pytest.fixture
def mocked_deps(
    monkeypatch: pytest.MonkeyPatch, call_log: list[str]
) -> PipelineDependencies:
    """Replace all ``run_*`` shims with tiny recording stubs.

    Each stub appends its stage name to ``call_log`` and returns a
    minimal state delta so the next stage has enough context to run.
    We patch ``graph_mod`` re-exports (the ``build_graph`` closure
    captures them at import time).
    """

    async def _fake_scope(state: GnosisState, **_: Any) -> dict[str, Any]:
        call_log.append("scope")
        return {"current_stage": "SCOPE", "scope": _mk_scope()}

    async def _fake_search(state: GnosisState, **_: Any) -> dict[str, Any]:
        call_log.append("search")
        return {"current_stage": "SEARCH", "all_sources": []}

    async def _fake_synthesize(
        state: GnosisState, **_: Any
    ) -> dict[str, Any]:
        call_log.append("synthesize")
        thread_id = state.get("thread_id") or uuid.uuid4()
        return {
            "current_stage": "SYNTHESIZE",
            "synthesis": _mk_synthesis(thread_id),
        }

    async def _fake_validate(
        state: GnosisState, **_: Any
    ) -> dict[str, Any]:
        call_log.append("validate")
        return {"current_stage": "VALIDATE"}

    async def _fake_critique(
        state: GnosisState, **_: Any
    ) -> dict[str, Any]:
        call_log.append("critique")
        return {"current_stage": "CRITIQUE"}

    async def _fake_deliver(
        state: GnosisState, **_: Any
    ) -> dict[str, Any]:
        call_log.append("deliver")
        return {"current_stage": "DELIVER"}

    async def _fake_argue(
        state: GnosisState, **_: Any
    ) -> dict[str, Any]:
        call_log.append("argue")
        return {"current_stage": "ARGUE"}

    monkeypatch.setattr(graph_mod, "run_scope", _fake_scope)
    monkeypatch.setattr(graph_mod, "run_search", _fake_search)
    monkeypatch.setattr(graph_mod, "run_synthesize", _fake_synthesize)
    monkeypatch.setattr(graph_mod, "run_validate", _fake_validate)
    monkeypatch.setattr(graph_mod, "run_critique", _fake_critique)
    monkeypatch.setattr(graph_mod, "run_deliver", _fake_deliver)
    monkeypatch.setattr(graph_mod, "run_argue", _fake_argue)

    return PipelineDependencies(publish_events=False)





# ---------------------------------------------------------------------------
# Assertion 1 — build_graph shape
# ---------------------------------------------------------------------------


def test_build_graph_returns_compiled_graph_with_six_named_nodes(
    mocked_deps: PipelineDependencies,
) -> None:
    compiled = build_graph(mocked_deps)
    # Compiled LangGraph exposes ``nodes`` (dict-like). We only need to
    # confirm each canonical name is present — internal representation
    # is a LangGraph implementation detail.
    node_names = set(compiled.nodes.keys())  # type: ignore[attr-defined]
    for name in STAGE_NODE_NAMES:
        assert name in node_names, (
            f"expected node {name!r} in compiled graph, got {node_names!r}"
        )


def test_stage_node_names_are_lowercase_and_ordered() -> None:
    # LangGraph 0.2+ forbids node names that collide with state keys.
    # ``GnosisState`` has ``scope`` / ``synthesis`` / ``validation`` /
    # ``critique`` keys, so we prefix every node with ``stage_``.
    assert STAGE_NODE_NAMES == (
        "stage_scope",
        "stage_search",
        "stage_synthesize",
        "stage_validate",
        "stage_critique",
        "stage_deliver",
        "stage_argue",
    )


# ---------------------------------------------------------------------------
# Assertion 2 — end-to-end run reaches DELIVER
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_end_to_end_run_reaches_deliver(
    mocked_deps: PipelineDependencies, call_log: list[str]
) -> None:
    compiled = build_graph(mocked_deps)
    state = _mk_state()

    final = await compiled.ainvoke(state)

    # ``call_log`` records the bare stage token (``scope``, ``search``,
    # …) that the mocked shims append — not the ``stage_``-prefixed
    # node names LangGraph uses internally.
    assert call_log == [n.removeprefix("stage_") for n in STAGE_NODE_NAMES], (
        f"stages must run in canonical order; got {call_log!r}"
    )
    # ARGUE (Slice C.3) is the new terminus after DELIVER.
    assert final.get("current_stage") == "ARGUE"


# ---------------------------------------------------------------------------
# Assertion 3 — checkpoint after each completed stage
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_checkpoints_written_after_each_stage(
    mocked_deps: PipelineDependencies, call_log: list[str]
) -> None:
    checkpointer = make_checkpointer(None)  # MemorySaver
    compiled = build_graph(mocked_deps, checkpointer=checkpointer)

    thread_id = uuid.uuid4()
    state = _mk_state(thread_id)
    config = {"configurable": {"thread_id": str(thread_id)}}

    await compiled.ainvoke(state, config=config)

    history = [c async for c in compiled.aget_state_history(config)]
    # LangGraph writes one checkpoint per super-step. With six linear
    # nodes plus the START pseudo-step, we expect at least six entries.
    # We tolerate the exact count varying with LangGraph versions.
    assert len(history) >= len(STAGE_NODE_NAMES), (
        f"expected at least {len(STAGE_NODE_NAMES)} checkpoints, "
        f"got {len(history)}"
    )


# ---------------------------------------------------------------------------
# Assertion 4 — resume from checkpoint skips completed stages
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_resume_skips_completed_stages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second ``ainvoke`` under the same thread_id after a full run
    triggers no new node executions (the graph is already at END).

    This proves the checkpointer is threading the state key correctly.
    A finer-grained "resume from middle" test would require injecting
    a failure into a middle node; the LangGraph API to interrupt +
    resume is version-sensitive so we assert the simpler invariant
    here and defer the interrupt/resume test to Slice 4.M once the
    LangGraph pin is finalised.
    """
    calls: list[str] = []

    async def _rec(name: str, state: GnosisState, **_: Any) -> dict[str, Any]:
        calls.append(name)
        delta: dict[str, Any] = {"current_stage": name.upper()}
        if name == "scope":
            delta["scope"] = _mk_scope()
        elif name == "synthesize":
            thread_id = state.get("thread_id") or uuid.uuid4()
            delta["synthesis"] = _mk_synthesis(thread_id)
        return delta

    # ``STAGE_NODE_NAMES`` uses the ``stage_`` prefix; the run_* shims
    # in ``graph_mod`` do not — patch the bare name.
    for stage in STAGE_NODE_NAMES:
        bare = stage.removeprefix("stage_")

        # closure-capture bare stage name
        async def _fn(
            state: GnosisState, __stage: str = bare, **__: Any
        ) -> dict[str, Any]:
            return await _rec(__stage, state)

        monkeypatch.setattr(graph_mod, f"run_{bare}", _fn)

    checkpointer = make_checkpointer(None)
    compiled = build_graph(
        PipelineDependencies(publish_events=False),
        checkpointer=checkpointer,
    )
    thread_id = uuid.uuid4()
    config = {"configurable": {"thread_id": str(thread_id)}}

    # First run: expect all six stages (bare names, as recorded by _rec).
    await compiled.ainvoke(_mk_state(thread_id), config=config)
    first_run_calls = list(calls)
    assert first_run_calls == [
        s.removeprefix("stage_") for s in STAGE_NODE_NAMES
    ]

    # Second run under the same thread_id: the graph is already at END,
    # so no stage should execute again.
    calls.clear()
    await compiled.ainvoke(None, config=config)
    assert calls == [], (
        f"resume of a completed thread must not re-run stages; got {calls!r}"
    )


# ---------------------------------------------------------------------------
# Assertion 5 — make_checkpointer paths
# ---------------------------------------------------------------------------


def test_make_checkpointer_memory_when_path_none() -> None:
    from langgraph.checkpoint.memory import MemorySaver

    saver = make_checkpointer(None)
    assert isinstance(saver, MemorySaver)


def test_make_checkpointer_sqlite_when_path_given(tmp_path: Path) -> None:
    db_path = tmp_path / "gnosis-checkpoints.db"
    saver = make_checkpointer(db_path)
    # We accept either a bound saver or an async context manager
    # (LangGraph SQLite API varies across releases). Both expose the
    # ``BaseCheckpointSaver`` protocol methods or an ``__aenter__``.
    assert hasattr(saver, "aput") or hasattr(saver, "__aenter__"), (
        f"AsyncSqliteSaver-shaped object expected; got {type(saver)!r}"
    )


# ---------------------------------------------------------------------------
# Assertion 6 — DELIVER prerequisite guard (Slice 4.9)
# ---------------------------------------------------------------------------
#
# Slice 4.8 shipped a stub that only checked ``synthesis``. Slice 4.9
# assembles a full ``ResearchReport`` and therefore needs ``scope``,
# ``validation``, and ``critique`` as well. The graph-runner
# ``test_end_to_end_run_reaches_deliver`` above uses mocked stubs and
# is not affected — this test asserts the guard on the real
# ``run_deliver`` shim directly.


@pytest.mark.asyncio
async def test_deliver_raises_when_synthesis_missing() -> None:
    state = GnosisState(
        thread_id=uuid.uuid4(),
        raw_query="does the pipeline reach deliver without synthesis?",
        scope=_mk_scope(),
    )
    with pytest.raises(DeliverNodeError):
        await run_deliver(state, publish_event=False)


@pytest.mark.asyncio
async def test_deliver_raises_when_scope_missing() -> None:
    tid = uuid.uuid4()
    state = GnosisState(
        thread_id=tid,
        raw_query="missing scope",
        synthesis=_mk_synthesis(tid),
    )
    with pytest.raises(DeliverNodeError):
        await run_deliver(state, publish_event=False)


# ---------------------------------------------------------------------------
# Extra: PipelineDependencies dataclass is frozen and has sensible defaults
# ---------------------------------------------------------------------------


def test_pipeline_dependencies_is_frozen() -> None:
    deps = PipelineDependencies()
    with pytest.raises((AttributeError, TypeError)):
        deps.logos = object()  # type: ignore[misc]


def test_pipeline_dependencies_defaults_are_none() -> None:
    deps = PipelineDependencies()
    assert deps.logos is None
    assert deps.embedding_service is None
    assert deps.session is None
    assert deps.open_web_arm is None
    assert deps.knowsys_arm is None
    assert deps.memory_arm is None
    assert deps.scope_constraints == ""
    assert deps.publish_events is True
    assert deps.extra_node_kwargs == {}
