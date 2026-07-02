"""Tests for the ARGUE stage — claim→claim argument graph (Slice C.3).

Acceptance assertions:

1. Given a fake gateway returning well-formed edge JSON, ARGUE attaches
   typed :class:`ClaimEdge` instances to ``report.claim_edges``.
2. Graceful degradation: a gateway that raises, or returns garbage, or
   the feature flag being off, all yield an EMPTY edge list — the node
   never raises and the run completes.
3. Dangling edges (endpoints not in the finalised claim set), self-edges,
   and unknown relations are dropped.
4. Sparse output (empty ``edges``) is honoured verbatim.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from rigpa.core.llm import LLMMessage, LLMResponse, WorkloadHint, set_gateway
from rigpa.protocols.provenance import ProvenanceRecord
from rigpa_gnosis.pipeline.nodes.argue import ResearchArgueNode, run_argue
from rigpa_gnosis.pipeline.schemas import (
    Claim,
    ClaimEdge,
    CritiqueReport,
    ReportSection,
    ResearchReport,
    ResearchScope,
    ValidationReport,
)
from rigpa_gnosis.pipeline.state import GnosisState

# ---------------------------------------------------------------------------
# Factories / doubles
# ---------------------------------------------------------------------------

_SCOPE = ResearchScope(
    refined_query="What is rigpa in Dzogchen?",
    sub_questions=["a?", "b?"],
    domain_tags=["dzogchen"],
)

#: Settings double with the live-model gate ON (ARGUE runs extraction).
_LIVE = SimpleNamespace(phase_4_live_model=True)


def _mk_claim(idx: int) -> Claim:
    return Claim(
        claim_id=f"claim-{idx}",
        text=f"Claim number {idx}.",
        provenance=ProvenanceRecord(
            source_url=f"https://example-{idx}.com/doc",
            retrieval_timestamp=datetime(2026, 7, 1, tzinfo=UTC),
            embedding_model_id="BAAI/bge-base-en-v1.5",
            confidence=0.9,
            trust_tier=3,
            license=None,
            commit_sha=None,
        ),
        claim_embedding=[0.1, 0.2, 0.3],
        citation_index=idx,
    )


def _mk_report(n_claims: int, *, thread_id: str = "thread-argue") -> ResearchReport:
    claims = [_mk_claim(i) for i in range(1, n_claims + 1)]
    return ResearchReport(
        thread_id=thread_id,
        title="Report",
        executive_summary="",
        sections=[ReportSection(heading="H", prose="", claims=claims)],
        claims=claims,
        critique_report=CritiqueReport(
            thread_id=thread_id, critique_notes=[], post_critique_gate_passed=True
        ),
        validation_report=ValidationReport(
            thread_id=thread_id,
            total_claims=n_claims,
            failed_claims=0,
            rejection_fraction=0.0,
            gate_passed=True,
            claim_results=[],
        ),
        scope=_SCOPE,
        completed_at=datetime(2026, 7, 1, tzinfo=UTC),
    )


class FakeArgueGateway:
    """Records LLM calls and returns a canned argument-graph JSON."""

    def __init__(
        self,
        *,
        payload: dict[str, Any] | None = None,
        raw_override: str | None = None,
        raises: bool = False,
    ) -> None:
        self._payload = payload if payload is not None else {"edges": []}
        self._raw = raw_override
        self._raises = raises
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
        assert workload_hint == "batch", "ARGUE must use batch workload"
        if self._raises:
            raise RuntimeError("gateway boom")
        body = self._raw if self._raw is not None else json.dumps(self._payload)
        return LLMResponse(content=body, model="fake-argue", finish_reason="stop")


def _mk_state(report: ResearchReport) -> GnosisState:
    return GnosisState(thread_id=report.thread_id, raw_query="q", final=report)


# ---------------------------------------------------------------------------
# Assertion 1 — typed edges from a well-formed gateway
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_argue_attaches_typed_edges() -> None:
    report = _mk_report(3)
    payload = {
        "edges": [
            {
                "source_claim_id": "claim-1",
                "target_claim_id": "claim-2",
                "relation": "supports",
                "rationale": "1 backs 2",
            },
            {
                "source_claim_id": "claim-2",
                "target_claim_id": "claim-3",
                "relation": "contradicts",
                "rationale": None,
            },
        ]
    }
    set_gateway(FakeArgueGateway(payload=payload))

    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)

    assert delta["current_stage"] == "ARGUE"
    edges = delta["final"].claim_edges
    assert len(edges) == 2
    assert all(isinstance(e, ClaimEdge) for e in edges)
    assert edges[0].source_claim_id == "claim-1"
    assert edges[0].relation == "supports"
    assert edges[0].rationale == "1 backs 2"
    assert edges[1].relation == "contradicts"
    assert edges[1].rationale is None


# ---------------------------------------------------------------------------
# Assertion 2 — graceful degradation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_argue_empty_when_gateway_raises() -> None:
    report = _mk_report(3)
    set_gateway(FakeArgueGateway(raises=True))
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    assert delta["final"].claim_edges == []


@pytest.mark.asyncio
async def test_argue_empty_on_garbage_output() -> None:
    report = _mk_report(3)
    set_gateway(FakeArgueGateway(raw_override="not json at all <<<"))
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    assert delta["final"].claim_edges == []


@pytest.mark.asyncio
async def test_argue_skipped_when_flag_off() -> None:
    report = _mk_report(3)
    gw = FakeArgueGateway(
        payload={
            "edges": [
                {
                    "source_claim_id": "claim-1",
                    "target_claim_id": "claim-2",
                    "relation": "supports",
                    "rationale": None,
                }
            ]
        }
    )
    set_gateway(gw)
    # Flag off (default SimpleNamespace has no attr → getattr default False).
    delta = await run_argue(
        _mk_state(report), settings=SimpleNamespace(), publish_event=False
    )
    assert delta["final"].claim_edges == []
    assert gw.calls == 0, "gateway must not be called when flag is off"


@pytest.mark.asyncio
async def test_argue_empty_when_no_final_report() -> None:
    state = GnosisState(thread_id="t", raw_query="q")
    delta = await run_argue(state, settings=_LIVE, publish_event=False)
    assert delta == {"current_stage": "ARGUE"}


# ---------------------------------------------------------------------------
# Assertion 3 — dangling / self / unknown edges dropped
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_argue_drops_dangling_self_and_unknown_edges() -> None:
    report = _mk_report(2)
    payload = {
        "edges": [
            # dangling: claim-9 not in the set
            {
                "source_claim_id": "claim-1",
                "target_claim_id": "claim-9",
                "relation": "supports",
            },
            # self-edge
            {
                "source_claim_id": "claim-1",
                "target_claim_id": "claim-1",
                "relation": "refines",
            },
            # unknown relation
            {
                "source_claim_id": "claim-1",
                "target_claim_id": "claim-2",
                "relation": "sarcasm",
            },
            # valid — should survive
            {
                "source_claim_id": "claim-2",
                "target_claim_id": "claim-1",
                "relation": "refines",
            },
        ]
    }
    set_gateway(FakeArgueGateway(payload=payload))
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    edges = delta["final"].claim_edges
    assert len(edges) == 1
    assert edges[0].source_claim_id == "claim-2"
    assert edges[0].target_claim_id == "claim-1"
    assert edges[0].relation == "refines"


@pytest.mark.asyncio
async def test_argue_dedupes_repeated_triples() -> None:
    report = _mk_report(2)
    dup = {
        "source_claim_id": "claim-1",
        "target_claim_id": "claim-2",
        "relation": "supports",
    }
    set_gateway(FakeArgueGateway(payload={"edges": [dup, dict(dup)]}))
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    assert len(delta["final"].claim_edges) == 1


# ---------------------------------------------------------------------------
# Assertion 4 — sparse (empty) output honoured
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_argue_empty_edges_when_model_returns_none() -> None:
    report = _mk_report(3)
    set_gateway(FakeArgueGateway(payload={"edges": []}))
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    assert delta["final"].claim_edges == []


@pytest.mark.asyncio
async def test_argue_single_claim_skips_extraction() -> None:
    report = _mk_report(1)
    gw = FakeArgueGateway()
    set_gateway(gw)
    delta = await run_argue(_mk_state(report), settings=_LIVE, publish_event=False)
    assert delta["final"].claim_edges == []
    assert gw.calls == 0


@pytest.mark.asyncio
async def test_argue_node_class_parity() -> None:
    """The OO node and the functional shim behave identically."""
    report = _mk_report(2)
    set_gateway(FakeArgueGateway(payload={"edges": []}))
    node = ResearchArgueNode(settings=_LIVE, publish_event=False)
    delta = await node(_mk_state(report))
    assert delta["current_stage"] == "ARGUE"
