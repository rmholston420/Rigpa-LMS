"""Tests for the SYNTHESIZE stage (Slice 4.5).

Verifies the five acceptance assertions from ``phase-04-gnosis-plugin.md`` §4.E:

1. Given fixture SearchResult rows, synthesis returns SynthesisOutput
   with ``len(claims) >= 1``.
2. Every Claim has a non-None ``provenance.source_url``.
3. Every Claim has a non-empty ``claim_embedding``.
4. ``ProvenanceRecord`` is importable from ``rigpa.protocols.provenance``
   (not from ``rigpa_gnosis``). (See also
   ``backend/tests/protocols/test_provenance.py`` for the kernel-side
   version of this contract.)
5. ``license_detect`` returns ``"Apache-2.0"`` for a fixture URL that
   contains Apache-header content.

Plus the structured-output fallback path (regex extractor) is exercised
so we don't regress the graceful-degradation behaviour the pipeline
depends on.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from rigpa.core.events import get_event_bus
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa.protocols.provenance import ProvenanceRecord, license_detect
from rigpa_gnosis.pipeline.nodes.synthesize import (
    ResearchSynthesizeNode,
    SynthesizeNodeError,
    run_synthesize,
)
from rigpa_gnosis.pipeline.schemas import (
    ResearchScope,
    SearchResult,
    SynthesisOutput,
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
    domain_tags=["dzogchen"],
)


def _mk_result(
    *,
    idx: int,
    url: str | None = None,
    source: str = "open_web",
    snippet: str = "",
    relevance: float = 0.8,
) -> SearchResult:
    return SearchResult(
        result_id=f"r-{idx}",
        source=source,
        url=url or f"https://example.com/{idx}",
        title=f"Result {idx}",
        snippet=snippet or f"Snippet body for result {idx}.",
        relevance_score=relevance,
        credibility_score=0.5,
        retrieved_at=datetime(2026, 7, 1, 12, 0, tzinfo=UTC).isoformat(),
    )


DEFAULT_SYNTH_JSON: dict[str, Any] = {
    "synthesis_prose": (
        "Rigpa is defined in Dzogchen as pristine awareness [1]. "
        "It is distinguished from ordinary mind (sems) [2]."
    ),
    "claims": [
        {"text": "Rigpa is defined in Dzogchen as pristine awareness.", "citation_index": 1},
        {"text": "Rigpa is distinguished from ordinary mind (sems).", "citation_index": 2},
    ],
    "citation_list": ["https://example.com/1", "https://example.com/2"],
}


class FakeSynthGateway:
    """Records LLM calls and returns a canned synthesis JSON."""

    def __init__(
        self,
        *,
        payload: dict[str, Any] | None = None,
        wrap_in_prose: bool = False,
        raw_override: str | None = None,
    ) -> None:
        self._payload = payload if payload is not None else DEFAULT_SYNTH_JSON
        self._wrap = wrap_in_prose
        self._raw = raw_override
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
        if self._raw is not None:
            body = self._raw
        else:
            body = json.dumps(self._payload)
            if self._wrap:
                body = f"Sure:\n```json\n{body}\n```\ndone."
        return LLMResponse(content=body, model="fake-synthesizer", finish_reason="stop")


class FakeEmbedding:
    """Deterministic embedding stub — 8-dim vectors so tests can eyeball.

    Mirrors the real ``EmbeddingService`` *batch* contract: takes a
    ``list[str]`` and returns one dense vector per input
    (``list[list[float]]``). This shape is what caught the DELIVER
    ``claim_embedding.0 … input_type=list`` regression — a stub that
    returned a bare ``list[float]`` for a single ``str`` hid the bug.
    """

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(
        self,
        texts: list[str],
        *,
        model: str = "BAAI/bge-base-en-v1.5",
        workload_hint: str = "batch",
    ) -> list[list[float]]:
        del model, workload_hint
        self.calls.append(list(texts))
        # Simple deterministic hash-derived vector per input; length > 0
        # is all the acceptance criterion cares about.
        return [
            [float((sum(t.encode("utf-8")) + i) % 100) / 100.0 for i in range(8)]
            for t in texts
        ]


@pytest.fixture
def initial_state() -> GnosisState:
    return GnosisState(
        thread_id="thread-syn",
        raw_query=DEFAULT_SCOPE.refined_query,
        scope=DEFAULT_SCOPE,
        all_sources=[_mk_result(idx=i) for i in range(1, 6)],
        current_stage="SEARCH",
        error_log=[],
    )


@pytest.fixture(autouse=True)
def _reset_event_bus_and_gateway():
    from rigpa.core.llm.gateway import LiteLLMGateway

    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()
    set_gateway(LiteLLMGateway())


# ---------------------------------------------------------------------------
# Acceptance assertions (spec §4.E)
# ---------------------------------------------------------------------------


class TestSynthesizeAcceptance:
    """Spec assertions #1–#3, #5."""

    async def test_1_claims_len_gte_one(self, initial_state: GnosisState) -> None:
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(
            embedding_service=FakeEmbedding(), publish_event=False
        )
        delta = await node(initial_state)
        synthesis = delta["synthesis"]
        assert isinstance(synthesis, SynthesisOutput)
        assert len(synthesis.claims) >= 1

    async def test_2_every_claim_has_source_url(self, initial_state: GnosisState) -> None:
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(
            embedding_service=FakeEmbedding(), publish_event=False
        )
        delta = await node(initial_state)
        for claim in delta["synthesis"].claims:
            assert isinstance(claim.provenance, ProvenanceRecord)
            assert claim.provenance.source_url

    async def test_3_every_claim_has_non_empty_embedding(
        self, initial_state: GnosisState
    ) -> None:
        set_gateway(FakeSynthGateway())
        embedder = FakeEmbedding()
        node = ResearchSynthesizeNode(embedding_service=embedder, publish_event=False)
        delta = await node(initial_state)
        for claim in delta["synthesis"].claims:
            assert len(claim.claim_embedding) > 0
        assert embedder.calls  # each claim triggered an embed call

    async def test_claim_embedding_is_flat_list_of_floats(
        self, initial_state: GnosisState
    ) -> None:
        """Regression: DELIVER Claim must get a flat ``list[float]``.

        ``EmbeddingService.embed`` is a batch API (``list[str]`` ->
        ``list[list[float]]``). Assigning that batch straight to
        ``Claim.claim_embedding`` produced a nested ``[[...]]`` and the
        ``claim_embedding.0 … input_type=list`` pydantic error when the
        report reached DELIVER. ``_embed_claim`` must unwrap the
        per-claim vector so every element is a real float.
        """
        set_gateway(FakeSynthGateway())
        embedder = FakeEmbedding()  # returns batch shape list[list[float]]
        node = ResearchSynthesizeNode(embedding_service=embedder, publish_event=False)
        delta = await node(initial_state)
        claims = delta["synthesis"].claims
        assert claims  # sanity: the fake gateway yields at least one claim
        for claim in claims:
            assert claim.claim_embedding
            assert all(
                isinstance(component, float) for component in claim.claim_embedding
            ), f"claim {claim.claim_id} embedding is nested, not flat"
        # The stub was called once per claim, each with a one-element batch.
        assert embedder.calls
        assert all(len(call) == 1 for call in embedder.calls)

    async def test_5_license_detect_apache(self) -> None:
        snippet = "Apache License, Version 2.0, January 2004"
        assert license_detect("https://github.com/foo/LICENSE", snippet) == "Apache-2.0"


# ---------------------------------------------------------------------------
# Provenance & embedding integration
# ---------------------------------------------------------------------------


class TestSynthesizeProvenance:
    async def test_trust_tier_default_open_web(self, initial_state: GnosisState) -> None:
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(publish_event=False)
        delta = await node(initial_state)
        # All fixtures are open_web sources.
        for claim in delta["synthesis"].claims:
            assert claim.provenance.trust_tier == 3

    async def test_trust_tier_knowsys_is_tier_1(self, initial_state: GnosisState) -> None:
        # Rewrite the first source to be a knowsys arm.
        initial_state["all_sources"][0] = _mk_result(
            idx=1, url="knowsys://note/abc", source="knowsys"
        )
        payload = {
            "synthesis_prose": "Internal knowledge says X [1].",
            "claims": [{"text": "Internal knowledge says X.", "citation_index": 1}],
            "citation_list": ["knowsys://note/abc"],
        }
        set_gateway(FakeSynthGateway(payload=payload))
        node = ResearchSynthesizeNode(publish_event=False)
        delta = await node(initial_state)
        assert delta["synthesis"].claims[0].provenance.trust_tier == 1

    async def test_license_populated_from_snippet(self, initial_state: GnosisState) -> None:
        initial_state["all_sources"][0] = _mk_result(
            idx=1,
            url="https://github.com/foo/LICENSE",
            snippet="Apache License, Version 2.0, January 2004",
        )
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(publish_event=False)
        delta = await node(initial_state)
        # At least one claim inherits the Apache license.
        licenses = [c.provenance.license for c in delta["synthesis"].claims]
        assert "Apache-2.0" in licenses


# ---------------------------------------------------------------------------
# Structured-output resiliency
# ---------------------------------------------------------------------------


class TestSynthesizeParsingFallback:
    async def test_wrapped_in_prose_json_is_recovered(
        self, initial_state: GnosisState
    ) -> None:
        set_gateway(FakeSynthGateway(wrap_in_prose=True))
        node = ResearchSynthesizeNode(publish_event=False)
        delta = await node(initial_state)
        assert len(delta["synthesis"].claims) >= 1

    async def test_regex_fallback_recovers_cited_sentences(
        self, initial_state: GnosisState, caplog: pytest.LogCaptureFixture
    ) -> None:
        import logging

        caplog.set_level(logging.WARNING)
        # Malformed body — no valid JSON at all, just prose with [N]
        # markers. The regex fallback must recover at least one claim.
        raw = "Rigpa points to pristine awareness [1]. Sems is different [2]."
        set_gateway(FakeSynthGateway(raw_override=raw))
        node = ResearchSynthesizeNode(publish_event=False)
        delta = await node(initial_state)
        assert len(delta["synthesis"].claims) >= 1
        assert any(
            "structured_output_failed" in rec.getMessage() for rec in caplog.records
        )

    async def test_regex_fallback_no_citations_raises(
        self, initial_state: GnosisState
    ) -> None:
        set_gateway(FakeSynthGateway(raw_override="prose with no citation markers"))
        node = ResearchSynthesizeNode(publish_event=False)
        with pytest.raises(SynthesizeNodeError):
            await node(initial_state)


# ---------------------------------------------------------------------------
# Event emission
# ---------------------------------------------------------------------------


class TestSynthesizeEventEmission:
    async def test_stage_complete_emitted_with_result_count(
        self, initial_state: GnosisState
    ) -> None:
        received: list[Any] = []

        async def handler(event_type: str, payload: Any) -> None:
            del event_type
            received.append(payload)

        get_event_bus().subscribe(STAGE_COMPLETE_TOPIC, handler)
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(
            embedding_service=FakeEmbedding(), publish_event=True
        )
        delta = await node(initial_state)
        assert received, "expected one stage_complete envelope"
        envelope = received[0]
        assert envelope["stage"] == "SYNTHESIZE"
        assert envelope["result_count"] == len(delta["synthesis"].claims)


# ---------------------------------------------------------------------------
# Guardrails
# ---------------------------------------------------------------------------


class TestSynthesizeGuardrails:
    async def test_no_thread_id_raises(self) -> None:
        state: GnosisState = GnosisState(all_sources=[_mk_result(idx=1)])
        set_gateway(FakeSynthGateway())
        with pytest.raises(SynthesizeNodeError):
            await run_synthesize(state, publish_event=False)

    async def test_no_search_results_raises(self) -> None:
        state: GnosisState = GnosisState(thread_id="t", all_sources=[])
        set_gateway(FakeSynthGateway())
        with pytest.raises(SynthesizeNodeError):
            await run_synthesize(state, publish_event=False)

    async def test_synthesis_hash_is_deterministic(
        self, initial_state: GnosisState
    ) -> None:
        set_gateway(FakeSynthGateway())
        node = ResearchSynthesizeNode(publish_event=False)
        d1 = await node(initial_state)
        d2 = await node(initial_state)
        assert d1["synthesis"].synthesis_hash == d2["synthesis"].synthesis_hash

    async def test_functional_shim_returns_delta(
        self, initial_state: GnosisState
    ) -> None:
        set_gateway(FakeSynthGateway())
        delta = await run_synthesize(initial_state, publish_event=False)
        assert "synthesis" in delta
        assert delta["current_stage"] == "SYNTHESIZE"
