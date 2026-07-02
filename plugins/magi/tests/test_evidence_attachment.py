"""Tests for Gnosis evidence attachment (Slice 5.7).

Covers the cache + matcher (:mod:`rigpa_magi.evidence`), the bus subscribers
(:mod:`rigpa_magi.subscribers.gnosis`), and the request-path wiring on
:class:`~rigpa_magi.plugin.MagiPlugin`:

1. Cache populates via mock ``research.started`` + ``stage_complete``; only
   ready entries are eligible for attachment.
2. ``find_relevant``: overlapping keywords → >=1 attachment; no overlap → zero
   attachments and NO error.
3. Citations/refs propagation: a council driven end-to-end with a fake LLM and
   a populated cache resolves with the attached ``thread_id`` in
   ``CouncilResolution.evidence_refs`` (proves the attachment flows through the
   existing orchestrator path from Slice 5.5).
4. No-clobber: a request that already carries attachments is untouched.
5. LRU eviction (>50 entries drops the oldest) and TTL expiry (forced clock).
6. Lifecycle: after shutdown a mock publish does not mutate the cache;
   double-shutdown is safe.
"""

from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from rigpa.core.events import get_event_bus
from rigpa_magi.evidence import EvidenceCache, GnosisEvidenceAttacher
from rigpa_magi.mocks.mock_gnosis import publish_research_started, publish_stage_complete
from rigpa_magi.orchestrator import ChatMessage, ModelCouncil
from rigpa_magi.schemas import (
    CouncilRequest,
    EvidenceAttachment,
    MagiCouncillor,
    ResolutionStrategy,
)
from rigpa_magi.subscribers.gnosis import (
    RESEARCH_STAGE_COMPLETE_TOPIC,
    RESEARCH_STARTED_TOPIC,
    subscribe_gnosis_evidence,
)


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


# ---------------------------------------------------------------------------
# Doubles (MockLLM / FakePublisher pattern mirrored from test_orchestrator)
# ---------------------------------------------------------------------------


class MockLLM:
    """Echoes a fixed reply for every councillor call (no network)."""

    def __init__(self, reply: str = "resolved") -> None:
        self._reply = reply
        self.calls: list[tuple[list[ChatMessage], str]] = []

    async def __call__(self, messages: list[ChatMessage], model: str) -> str:
        self.calls.append((messages, model))
        return self._reply


class FakePublisher:
    """Swallows every published event (topic/payload not asserted here)."""

    async def __call__(self, topic: str, payload: dict[str, object]) -> None:
        del topic, payload


def _councillor(cid: str) -> MagiCouncillor:
    return MagiCouncillor(
        id=cid,
        model="ollama/llama3.2:3b",
        system_prompt=f"You are {cid}. Be concise.",
        weight=1.0,
        role=cid,
    )


def _council() -> ModelCouncil:
    return ModelCouncil(
        roster=[_councillor("caspar")],
        llm=MockLLM(),
        publish=FakePublisher(),
    )


def _request(message: str, attachments: list[EvidenceAttachment] | None = None) -> CouncilRequest:
    return CouncilRequest(
        thread_id="t1",
        user_message=message,
        strategy=ResolutionStrategy.MAJORITY,
        councillor_ids=["caspar"],
        context_attachments=attachments or [],
    )


# ---------------------------------------------------------------------------
# Cache population + eligibility
# ---------------------------------------------------------------------------


class TestCachePopulation:
    async def test_seeded_but_not_ready_is_not_eligible(self) -> None:
        cache = EvidenceCache()
        subscribe_gnosis_evidence(cache)
        await publish_research_started("th-1", "the nature of meditation and mind")
        # No stage_complete yet → seeded, not ready → no attachment.
        assert await cache.find_relevant("meditation mind") == []

    async def test_started_then_stage_complete_is_eligible(self) -> None:
        cache = EvidenceCache()
        subscribe_gnosis_evidence(cache)
        await publish_research_started("th-1", "the nature of meditation and mind")
        await publish_stage_complete("th-1", result_count=7)

        results = await cache.find_relevant("what shapes meditation of the mind")
        assert len(results) == 1
        assert results[0].gnosis_report_id == "th-1"
        assert "meditation" in results[0].summary
        assert "7 results" in results[0].summary
        assert results[0].citations == []

    async def test_stage_complete_without_started_is_noop(self) -> None:
        cache = EvidenceCache()
        subscribe_gnosis_evidence(cache)
        # Completion with no prior started carries no raw_query → graceful no-op.
        await publish_stage_complete("orphan", result_count=3)
        assert await cache.find_relevant("anything at all here") == []


# ---------------------------------------------------------------------------
# Keyword-overlap matching (decision D2)
# ---------------------------------------------------------------------------


class TestFindRelevant:
    async def _ready_cache(self) -> EvidenceCache:
        cache = EvidenceCache()
        await cache.seed("th-med", "meditation and the nature of awareness")
        await cache.mark_ready("th-med", result_count=4)
        return cache

    async def test_overlap_returns_attachment(self) -> None:
        cache = await self._ready_cache()
        results = await cache.find_relevant("how do I deepen my awareness")
        assert [r.gnosis_report_id for r in results] == ["th-med"]

    async def test_no_overlap_returns_empty_no_error(self) -> None:
        cache = await self._ready_cache()
        assert await cache.find_relevant("quarterly revenue projections") == []

    async def test_stopwords_alone_do_not_match(self) -> None:
        cache = await self._ready_cache()
        # Only stopwords overlap ("and", "the", "of") → no real signal.
        assert await cache.find_relevant("the and of to in") == []

    async def test_top_k_orders_by_overlap_then_recency(self) -> None:
        cache = EvidenceCache()
        await cache.seed("weak", "awareness")
        await cache.mark_ready("weak", result_count=1)
        await cache.seed("strong", "awareness meditation mind")
        await cache.mark_ready("strong", result_count=2)

        results = await cache.find_relevant("awareness meditation mind practice", top_k=2)
        assert [r.gnosis_report_id for r in results] == ["strong", "weak"]

    async def test_top_k_limits_results(self) -> None:
        cache = EvidenceCache()
        for i in range(5):
            tid = f"th-{i}"
            await cache.seed(tid, f"meditation topic{i}")
            await cache.mark_ready(tid, result_count=i)
        results = await cache.find_relevant("meditation", top_k=3)
        assert len(results) == 3

    async def test_missing_result_count_guarded_in_summary(self) -> None:
        cache = EvidenceCache()
        await cache.seed("th-x", "awareness practice")
        await cache.mark_ready("th-x")  # result_count defaults to None
        results = await cache.find_relevant("awareness")
        assert results[0].summary == "Research: awareness practice (? results)"


# ---------------------------------------------------------------------------
# GnosisEvidenceAttacher facade
# ---------------------------------------------------------------------------


class TestAttacherFacade:
    async def test_facade_delegates_to_cache(self) -> None:
        cache = EvidenceCache()
        await cache.seed("th-1", "meditation awareness")
        await cache.mark_ready("th-1", result_count=2)
        attacher = GnosisEvidenceAttacher(cache)
        results = await attacher.find_relevant("awareness")
        assert [r.gnosis_report_id for r in results] == ["th-1"]


# ---------------------------------------------------------------------------
# End-to-end: attachment flows through the orchestrator's evidence path
# ---------------------------------------------------------------------------


class TestEndToEndPropagation:
    async def test_attached_thread_id_reaches_resolution_evidence_refs(self) -> None:
        cache = EvidenceCache()
        await cache.seed("th-med", "the nature of meditation and the mind")
        await cache.mark_ready("th-med", result_count=5)

        async def attach(request: CouncilRequest) -> CouncilRequest:
            if request.context_attachments:
                return request
            attachments = await cache.find_relevant(request.user_message)
            return request.model_copy(update={"context_attachments": attachments})

        enriched = await attach(_request("what is the nature of mind"))
        assert [a.gnosis_report_id for a in enriched.context_attachments] == ["th-med"]

        council = _council()
        claims = await council.fan_out(enriched)
        resolution = await council.resolve(claims, enriched.strategy)
        assert "th-med" in resolution.evidence_refs


# ---------------------------------------------------------------------------
# No-clobber (plugin request-path hook)
# ---------------------------------------------------------------------------


class TestNoClobber:
    async def test_existing_attachments_preserved_cache_not_consulted(self) -> None:
        plugin = _plugin_with_cache()
        # Poison the cache: if it were consulted it would return this entry.
        await plugin._evidence_cache.seed("cached", "meditation mind awareness")  # noqa: SLF001
        await plugin._evidence_cache.mark_ready("cached", result_count=9)  # noqa: SLF001

        supplied = EvidenceAttachment(gnosis_report_id="caller", summary="s", citations=[])
        request = _request("meditation mind awareness", attachments=[supplied])
        result = await plugin._attach_evidence(request)  # noqa: SLF001

        assert result is request  # untouched, cache never consulted
        assert [a.gnosis_report_id for a in result.context_attachments] == ["caller"]

    async def test_empty_attachments_populated_from_cache(self) -> None:
        plugin = _plugin_with_cache()
        await plugin._evidence_cache.seed("cached", "meditation mind awareness")  # noqa: SLF001
        await plugin._evidence_cache.mark_ready("cached", result_count=9)  # noqa: SLF001

        result = await plugin._attach_evidence(_request("awareness of mind"))  # noqa: SLF001
        assert [a.gnosis_report_id for a in result.context_attachments] == ["cached"]

    async def test_no_match_leaves_request_untouched(self) -> None:
        plugin = _plugin_with_cache()
        await plugin._evidence_cache.seed("cached", "meditation mind")  # noqa: SLF001
        await plugin._evidence_cache.mark_ready("cached", result_count=1)  # noqa: SLF001
        request = _request("quarterly revenue projections")
        result = await plugin._attach_evidence(request)  # noqa: SLF001
        assert result is request
        assert result.context_attachments == []


def _plugin_with_cache():
    from rigpa_magi.plugin import MagiPlugin

    return MagiPlugin()


# ---------------------------------------------------------------------------
# LRU + TTL eviction
# ---------------------------------------------------------------------------


class TestEviction:
    async def test_lru_drops_oldest_past_cap(self) -> None:
        cache = EvidenceCache()  # default maxsize=50
        for i in range(51):
            tid = f"th-{i}"
            await cache.seed(tid, f"meditation token{i}")
            await cache.mark_ready(tid, result_count=i)
        # th-0 was the oldest insert → evicted once the 51st landed.
        assert await cache.find_relevant("token0") == []
        assert [r.gnosis_report_id for r in await cache.find_relevant("token50")] == ["th-50"]

    async def test_ttl_expiry_with_forced_clock(self) -> None:
        now = [1000.0]
        cache = EvidenceCache(ttl_s=100.0, clock=lambda: now[0])
        await cache.seed("th-1", "meditation awareness")
        await cache.mark_ready("th-1", result_count=1)
        assert [r.gnosis_report_id for r in await cache.find_relevant("awareness")] == ["th-1"]

        now[0] = 1101.0  # advance past the TTL window
        assert await cache.find_relevant("awareness") == []


# ---------------------------------------------------------------------------
# Plugin lifecycle
# ---------------------------------------------------------------------------


class TestPluginLifecycle:
    async def test_startup_publish_populates_then_shutdown_stops(self) -> None:
        plugin = _plugin_with_cache()
        await plugin.startup(FastAPI())
        try:
            await publish_research_started("th-1", "the nature of meditation and mind")
            await publish_stage_complete("th-1", result_count=3)
            found = await plugin._evidence_cache.find_relevant("meditation mind")  # noqa: SLF001
            assert [r.gnosis_report_id for r in found] == ["th-1"]
        finally:
            await plugin.shutdown()

        # After shutdown, a publish must not mutate the cache.
        await publish_research_started("th-2", "awareness and the breath")
        await publish_stage_complete("th-2", result_count=1)
        assert await plugin._evidence_cache.find_relevant("awareness breath") == []  # noqa: SLF001

    async def test_shutdown_unsubscribes_both_topics(self) -> None:
        plugin = _plugin_with_cache()
        await plugin.startup(FastAPI())
        started, stage_complete = plugin._gnosis_handlers  # noqa: SLF001
        await plugin.shutdown()
        bus = get_event_bus()
        assert started not in bus._handlers.get(RESEARCH_STARTED_TOPIC, [])  # noqa: SLF001
        assert stage_complete not in bus._handlers.get(  # noqa: SLF001
            RESEARCH_STAGE_COMPLETE_TOPIC, []
        )
        assert plugin._gnosis_handlers is None  # noqa: SLF001

    async def test_double_shutdown_is_safe(self) -> None:
        plugin = _plugin_with_cache()
        await plugin.startup(FastAPI())
        await plugin.shutdown()
        await plugin.shutdown()  # must not raise
        assert plugin._gnosis_handlers is None  # noqa: SLF001


# ---------------------------------------------------------------------------
# Async-safety smoke: concurrent seeds/reads never race the lock
# ---------------------------------------------------------------------------


async def test_concurrent_access_is_safe() -> None:
    cache = EvidenceCache()

    async def writer(i: int) -> None:
        tid = f"th-{i}"
        await cache.seed(tid, f"meditation token{i}")
        await cache.mark_ready(tid, result_count=i)

    await asyncio.gather(*(writer(i) for i in range(20)))
    results = await cache.find_relevant("meditation")
    assert len(results) == 3  # top_k default
