"""§7 pipeline integration test — Slice 4.M-a (D27).

Drives the full six-stage Gnosis research pipeline end-to-end against
the deterministic fixture corpus in
``plugins/gnosis/tests/fixtures/deterministic_corpus/``. This is the
first test in the suite that exercises ``build_graph`` with real
``run_*`` shims (all prior graph tests monkeypatched the node functions
to keep the plumbing coverage focused).

Spec reference: ``phase-04-gnosis-plugin.md`` §7 line 728 (single test
in the "Pipeline Integration Tests" bullet) and §7 line 114 + 268
(≥20 deterministic corpus fixtures).

Acceptance assertions (spec §7 line 728, unpacked):

1. All six stages complete — terminal state carries
   ``current_stage="DELIVER"`` and ``state["final"]`` is a
   :class:`ResearchReport`.
2. Final :class:`ResearchReport` has ``len(claims) >= 1``.
3. Every claim has a non-None ``provenance.source_url``.
4. ``gnosis.embedding.ready`` is emitted (visible on the in-process
   event bus) — mirrors spec §4.H "seam" note that this event only
   fires after a confirmed Qdrant upsert.

The test uses:

- A **multiplexed FakeGateway** that routes on distinctive tokens in
  the system prompt (``research scoping specialist`` → SCOPE JSON,
  ``research planning agent`` → PLAN JSON, ``SYNTHESIZE stage`` →
  SYNTHESIS JSON, ``REFLECTION MODE`` → CRITIQUE JSON). This avoids
  reintroducing per-stage gateway fixtures and keeps a single
  ``set_gateway`` install for the whole run.
- A ``FakePipelineEmbedding`` that mirrors the ``FakeEmbedding`` in
  ``tests/stages/test_synthesize.py`` (deterministic 8-dim hash-derived
  vectors — dimension is unconstrained by the pipeline and the Qdrant
  upserter derives it from the first claim).
- Fake SEARCH arms that filter the loaded corpus by ``source`` and
  return the matching :class:`SearchResult` rows for whatever subtask
  they are handed.
- A stub LOGOS that returns a fixed axiom for every key (SCOPE and
  CRITIQUE both call ``query_axiom``).
- A stub :class:`AsyncQdrantClient` mirroring the shape used in
  ``tests/stages/test_deliver.py`` so DELIVER's Qdrant upsert path is
  exercised and ``embedding.ready`` fires under real (not stubbed)
  ``run_deliver``.
- ``GnosisSettings(validate_cosine_threshold=-1.0)`` so hash-derived
  embeddings (which have no semantic relationship to the corpus
  snippets) still pass the VALIDATE cosine gate.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from rigpa.core.events import get_event_bus
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa_gnosis.pipeline.graph import (
    PipelineDependencies,
    build_graph,
)
from rigpa_gnosis.pipeline.schemas import (
    ResearchReport,
    SearchResult,
    SubTask,
)
from rigpa_gnosis.pipeline.state import new_initial_state
from rigpa_gnosis.services.events import EMBEDDING_READY_TOPIC
from rigpa_gnosis.services.qdrant_upserter import QdrantClaimUpserter
from rigpa_gnosis.settings import GnosisSettings

# ---------------------------------------------------------------------------
# Fixture-corpus loader
# ---------------------------------------------------------------------------


_CORPUS_DIR = Path(__file__).parent / "fixtures" / "deterministic_corpus"


def _load_corpus() -> list[SearchResult]:
    """Load every ``*.json`` fixture as a :class:`SearchResult`.

    Kept as a module-level helper (not a pytest fixture) so callers can
    partition by ``source`` before injection into the SEARCH arms.
    """
    results: list[SearchResult] = []
    for path in sorted(_CORPUS_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        results.append(SearchResult(**data))
    return results


# ---------------------------------------------------------------------------
# Canned JSON payloads per LLM stage
# ---------------------------------------------------------------------------
#
# The payloads reference URLs that MUST also appear as SearchResult
# rows in the corpus — VALIDATE looks each citation up in
# ``url_to_source`` (built from ``state.all_sources``) and only claims
# whose cited URL resolves back to a SearchResult can be corroborated.


SCOPE_JSON: dict[str, Any] = {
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


PLAN_JSON: dict[str, Any] = {
    "effort_level": "medium",
    "subtasks": [
        {
            "id": "task_1",
            "question": "How does Dzogchen define rigpa phenomenologically?",
            "execution_type": "parallel",
            "effort": "medium",
            "depends_on": [],
            "source_categories": ["web", "knowsys", "memory"],
            "search_queries": [
                "rigpa phenomenology dzogchen",
                "primary sources rigpa",
            ],
        },
        {
            "id": "task_2",
            "question": "What differentiates rigpa from sems?",
            "execution_type": "parallel",
            "effort": "medium",
            "depends_on": [],
            "source_categories": ["web", "knowsys", "memory"],
            "search_queries": ["rigpa vs sems dzogchen"],
        },
    ],
    "max_iterations_per_subagent": 6,
    "active_subagent_count": 2,
}


# Two claims, each cited to a URL that lives in the corpus. The
# citation_list mirrors ``all_sources`` URL ordering by claim reference:
# citation_index 1 → citation_list[0], citation_index 2 → citation_list[1].
SYNTH_JSON: dict[str, Any] = {
    "synthesis_prose": (
        "In Dzogchen, rigpa is defined as pristine, non-conceptual "
        "awareness intrinsic to the mind's nature [1]. It is "
        "distinguished from sems, the ordinary grasping mind that "
        "fabricates dualistic experience [2]."
    ),
    "claims": [
        {
            "text": (
                "In Dzogchen, rigpa is pristine, non-conceptual awareness "
                "intrinsic to the mind's nature."
            ),
            "citation_index": 1,
        },
        {
            "text": (
                "Rigpa is distinguished from sems, the ordinary grasping "
                "mind that fabricates dualistic experience."
            ),
            "citation_index": 2,
        },
    ],
    # Both URLs must be present in the loaded corpus so VALIDATE's
    # ``url_to_source`` lookup succeeds. wiki-rigpa-01 and
    # lh-longchenpa-14 come from two independent domains
    # (en.wikipedia.org, www.lotsawahouse.org) → multi-source
    # corroboration is satisfiable by the ADR-030 gate as well.
    "citation_list": [
        "https://en.wikipedia.org/wiki/Rigpa",
        "https://www.lotsawahouse.org/tibetan-masters/longchenpa/precious-treasury",
    ],
}


CRITIQUE_JSON: dict[str, Any] = {
    "critique_notes": [],
    "humility_warranted": False,
}


# ---------------------------------------------------------------------------
# Multiplexed FakeGateway
# ---------------------------------------------------------------------------


class _MultiplexedGateway:
    """Single gateway that routes to the right JSON per LLM stage.

    Routing looks at the ``system`` message content — each of the four
    LLM-using stages has a distinctive marker string in its system
    prompt (see ``pipeline/prompts/*.py``). This is more robust than
    routing on ``workload_hint`` (SCOPE uses ``interactive``, PLAN /
    SYNTHESIZE / CRITIQUE all use ``batch``).
    """

    def __init__(self) -> None:
        self.call_counts: dict[str, int] = {
            "scope": 0,
            "plan": 0,
            "synthesize": 0,
            "critique": 0,
        }

    async def chat(
        self,
        messages: list[LLMMessage],
        *,
        workload_hint: WorkloadHint = "batch",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
    ) -> LLMResponse:
        del workload_hint, temperature, max_output_tokens
        system = ""
        for msg in messages:
            if msg.role == "system":
                system = msg.content
                break

        if "research scoping specialist" in system:
            self.call_counts["scope"] += 1
            payload = SCOPE_JSON
            model = "fake-scope"
        elif "research planning agent" in system:
            self.call_counts["plan"] += 1
            payload = PLAN_JSON
            model = "fake-plan"
        elif "SYNTHESIZE stage" in system:
            self.call_counts["synthesize"] += 1
            payload = SYNTH_JSON
            model = "fake-synth"
        elif "REFLECTION MODE" in system:
            self.call_counts["critique"] += 1
            payload = CRITIQUE_JSON
            model = "fake-critique"
        else:  # pragma: no cover — defensive; would surface an unknown stage
            raise AssertionError(
                f"Unrecognised system prompt for FakeGateway routing: "
                f"{system[:200]!r}"
            )

        return LLMResponse(
            content=json.dumps(payload),
            model=model,
            finish_reason="stop",
        )


# ---------------------------------------------------------------------------
# Fake embedding, LOGOS, SEARCH arms, Qdrant client
# ---------------------------------------------------------------------------


class _FakePipelineEmbedding:
    """Deterministic 8-dim embedding — mirrors ``FakeEmbedding`` in
    ``tests/stages/test_synthesize.py``.

    Mirrors the real ``EmbeddingService`` *batch* contract (and the
    ``LiveEmbeddingService`` str-coercion): takes a ``list[str]`` and
    returns one dense vector per input (``list[list[float]]``). A bare
    ``str`` is coerced to a one-element list, matching
    ``LiveEmbeddingService.embed``. This batch shape is what surfaces
    the DELIVER ``claim_embedding.0 … input_type=list`` regression a
    flat-returning stub would hide.

    The pipeline does not constrain the embedding dimension (Qdrant
    upsert derives it from the first claim), so 8 dims is enough to
    exercise the cosine-gate arithmetic while keeping the vectors
    legible in a failure trace.
    """

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(
        self,
        texts: list[str] | str,
        *,
        model: str = "BAAI/bge-base-en-v1.5",
        workload_hint: str = "batch",
    ) -> list[list[float]]:
        del model, workload_hint
        if isinstance(texts, str):
            texts = [texts]
        self.calls.append(list(texts))
        # Same deterministic hash-derived vector as
        # tests/stages/test_synthesize.py::FakeEmbedding.
        return [
            [float((sum(t.encode("utf-8")) + i) % 100) / 100.0 for i in range(8)]
            for t in texts
        ]


class _StubLogos:
    """Returns a fixed axiom for every key.

    SCOPE calls ``query_axiom("research.scope_discipline")``; CRITIQUE
    reads a different key but the concrete string is only used for
    prompt interpolation, so a single canned response is safe.

    NB: the real :class:`LOGOSQueryService.query_axiom` is *sync*, not
    async — an ``async def`` here silently produces a coroutine object
    that both consumers format straight into the system prompt without
    awaiting (SCOPE at scope.py:127, CRITIQUE at critique.py:434). This
    stub matches the sync contract to avoid the resulting
    ``coroutine was never awaited`` RuntimeWarning.
    """

    def query_axiom(self, key: str) -> str:
        del key
        return "AXIOM: pursue truth with epistemic humility."


class _CorpusArm:
    """SEARCH arm that returns corpus rows matching a given source label."""

    def __init__(self, source: str, corpus: list[SearchResult]) -> None:
        self._source = source
        self._results = [r for r in corpus if r.source == source]

    async def __call__(self, subtask: SubTask) -> list[SearchResult]:
        del subtask
        return list(self._results)


class _StubAsyncQdrantClient:
    """Minimal :class:`AsyncQdrantClient` stand-in.

    Mirrors the ``_StubAsyncQdrantClient`` in
    ``tests/stages/test_deliver.py`` — records ``upsert`` /
    ``create_collection`` calls and simulates a warm collection so the
    upserter never enters its ``create_collection`` fallback in this
    happy-path test.
    """

    def __init__(self) -> None:
        self.upserts: list[dict[str, Any]] = []
        self.creations: list[dict[str, Any]] = []

    async def get_collection(self, collection_name: str) -> Any:
        return {"name": collection_name}

    async def create_collection(
        self, *, collection_name: str, vectors_config: Any
    ) -> None:
        self.creations.append(
            {"collection_name": collection_name, "vectors_config": vectors_config}
        )

    async def upsert(
        self,
        *,
        collection_name: str,
        points: list[Any],
        wait: bool = True,
    ) -> None:
        self.upserts.append(
            {"collection_name": collection_name, "points": points, "wait": wait}
        )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_bus_and_gateway():
    """Clean event bus + restore the real LiteLLM gateway after each test.

    Mirrors the fixture in ``tests/stages/test_synthesize.py`` so the
    kernel-wide singletons never leak between test files.
    """
    from rigpa.core.llm.gateway import LiteLLMGateway

    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()
    set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# Acceptance test — spec §7 line 728
# ---------------------------------------------------------------------------


async def test_full_pipeline_roundtrip_on_deterministic_corpus() -> None:
    """Drive the six-stage graph end-to-end and check the §7 assertions."""
    # --- corpus load & sanity ---------------------------------------------
    corpus = _load_corpus()
    assert len(corpus) >= 20, (
        f"§7 requires ≥20 deterministic corpus fixtures; found {len(corpus)}"
    )

    # Two independent domains must be present so VALIDATE's multi-source
    # gate can be satisfied even when embeddings are hash-derived.
    domains = {r.url.split("/")[2] for r in corpus}
    assert len(domains) >= 2, (
        f"corpus must cover ≥2 domains for multi-source corroboration; "
        f"found {domains}"
    )

    # --- captured events --------------------------------------------------
    embedding_ready_events: list[dict[str, Any]] = []

    async def _capture_embedding_ready(
        event_type: str, payload: dict[str, Any]
    ) -> None:
        del event_type
        embedding_ready_events.append(payload)

    bus = get_event_bus()
    bus.subscribe(EMBEDDING_READY_TOPIC, _capture_embedding_ready)

    # --- LLM gateway ------------------------------------------------------
    gateway = _MultiplexedGateway()
    set_gateway(gateway)

    # --- dependencies -----------------------------------------------------
    embedding_service = _FakePipelineEmbedding()
    qdrant_client = _StubAsyncQdrantClient()
    upserter = QdrantClaimUpserter(
        client=qdrant_client,  # type: ignore[arg-type]
        collection_name="rigpa_gnosis_test",
    )
    settings = GnosisSettings(validate_cosine_threshold=-1.0)

    deps = PipelineDependencies(
        logos=_StubLogos(),
        embedding_service=embedding_service,  # type: ignore[arg-type]
        session=None,  # no persistence — SCOPE/SEARCH/DELIVER all degrade
        open_web_arm=_CorpusArm("open_web", corpus),
        knowsys_arm=_CorpusArm("knowsys", corpus),
        memory_arm=_CorpusArm("memory", corpus),
        scope_constraints="",
        settings=settings,
        publish_events=True,
        extra_node_kwargs={
            # DELIVER needs the upserter to fire ``embedding.ready``.
            "deliver": {"qdrant_upserter": upserter},
        },
    )

    graph = build_graph(deps)

    initial_state = new_initial_state(
        thread_id="thread-integration-4Ma",
        raw_query="What is rigpa in Dzogchen and how is it distinguished from ordinary mind?",
    )

    # --- run --------------------------------------------------------------
    final_state = await graph.ainvoke(initial_state)

    # --- Assertion 1: all six stages completed ---------------------------
    assert final_state["current_stage"] == "DELIVER", (
        f"expected pipeline to terminate at DELIVER; got "
        f"current_stage={final_state['current_stage']!r}"
    )
    # Every LLM-using stage was hit exactly once (SCOPE / PLAN /
    # SYNTHESIZE / CRITIQUE) — implicit proof the graph traversed all
    # non-DELIVER LLM edges. VALIDATE + DELIVER are non-LLM so we
    # verify them below via the state delta.
    assert gateway.call_counts["scope"] == 1
    assert gateway.call_counts["plan"] == 1
    assert gateway.call_counts["synthesize"] == 1
    assert gateway.call_counts["critique"] == 1

    # SEARCH populated ``all_sources`` from the corpus.
    assert final_state.get("all_sources"), (
        "SEARCH must populate state['all_sources'] from the corpus arms"
    )
    # VALIDATE ran and produced a validation report.
    assert final_state.get("validation") is not None, (
        "VALIDATE must populate state['validation']"
    )
    # CRITIQUE ran and produced a critique report.
    assert final_state.get("critique") is not None, (
        "CRITIQUE must populate state['critique']"
    )

    # --- Assertion 2: ResearchReport has ≥1 claim ------------------------
    report = final_state.get("final")
    assert isinstance(report, ResearchReport), (
        f"DELIVER must set state['final'] to a ResearchReport; got "
        f"{type(report).__name__}"
    )
    assert len(report.claims) >= 1, (
        f"§7 requires ≥1 claim on the final report; got "
        f"{len(report.claims)}"
    )

    # --- Assertion 3: every claim has non-None provenance.source_url -----
    for claim in report.claims:
        assert claim.provenance is not None, (
            f"claim {claim.claim_id} missing provenance"
        )
        assert claim.provenance.source_url is not None, (
            f"claim {claim.claim_id} has None provenance.source_url"
        )
        # Belt-and-braces: URLString / str — must be non-empty.
        assert str(claim.provenance.source_url), (
            f"claim {claim.claim_id} has empty provenance.source_url"
        )

    # --- Assertion 4: gnosis.embedding.ready emitted ---------------------
    assert embedding_ready_events, (
        f"DELIVER must emit {EMBEDDING_READY_TOPIC!r} after a "
        f"successful Qdrant upsert (spec §4.H seam note)"
    )
    # One upsert for the batch of validated claims.
    assert len(qdrant_client.upserts) == 1, (
        f"Qdrant upsert must be called exactly once; called "
        f"{len(qdrant_client.upserts)} times"
    )
    upsert_call = qdrant_client.upserts[0]
    assert upsert_call["collection_name"] == "rigpa_gnosis_test"
    assert len(upsert_call["points"]) == len(report.claims), (
        "one Qdrant point per report claim"
    )
