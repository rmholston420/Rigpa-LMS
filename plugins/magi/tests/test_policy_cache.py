"""Tests for the Constitution Policy Cache (Slice 5.8).

Covers the in-memory :class:`~rigpa_magi.policy.PolicyCache`, the concrete
:class:`~rigpa_magi.policy.ConstitutionPolicy`, the ``constitution.amended``
subscriber (:mod:`rigpa_magi.subscribers.constitution`), and the opt-in router
policy seam (:func:`rigpa_magi.router.build_router`).

Spec-vs-repo drift (repo reality wins): the real bus topic is
``constitution.amended`` (NOT ``governance.constitution.amended``); there is no
Cedar, so the policy is allow-all but stamps the REAL constitution version.
Persistence is in-memory only (DB deferred to Slice 5.9). The real
``IDENTITY.toml`` is NEVER touched — tests point the loader at a temp file via
the ``RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH`` env override or inject a fake
loader.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from time import perf_counter
from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from rigpa.core.events import get_event_bus
from rigpa.protocols.events.constitution.v1 import ConstitutionAmendedPayload
from rigpa_magi.policy import (
    ConstitutionPolicy,
    PolicyCache,
    PolicyDecision,
    PolicySnapshot,
    PolicyVerdict,
)
from rigpa_magi.router import build_router
from rigpa_magi.sandbox import SanitisedInput
from rigpa_magi.schemas import CouncilRequest, MagiCouncillor, ResolutionStrategy
from rigpa_magi.subscribers.constitution import (
    CONSTITUTION_AMENDED_TOPIC,
    handle_constitution_amended,
    subscribe_constitution,
)

if TYPE_CHECKING:
    from pathlib import Path

    from rigpa_magi.plugin import MagiPlugin

_HASH64 = "a" * 64


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_identity(path: Path, version: str) -> None:
    """Write a minimal constitution TOML with ``[schema].version = version``."""
    path.write_text(f'[schema]\nversion = "{version}"\n', encoding="utf-8")


def _amended_payload(from_version: int, to_version: int) -> dict:
    return ConstitutionAmendedPayload(
        from_version=from_version,
        to_version=to_version,
        amended_by="user",
        amendment_summary="test amendment",
        jcs_json_sha256=_HASH64,
        amended_at=datetime.now(UTC),
    ).model_dump(mode="json")


def _request(message: str = "what is the nature of mind") -> CouncilRequest:
    return CouncilRequest(
        thread_id="t1",
        user_message=message,
        strategy=ResolutionStrategy.MAJORITY,
        councillor_ids=["caspar"],
    )


def _sanitised() -> SanitisedInput:
    return SanitisedInput(original_hash=_HASH64, content="clean", injection_markers_stripped=0)


# ---------------------------------------------------------------------------
# Cold load
# ---------------------------------------------------------------------------


class TestColdLoad:
    async def test_startup_load_reads_version_from_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        identity = tmp_path / "IDENTITY.toml"
        _write_identity(identity, "3.1.0")
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(identity))

        cache = PolicyCache()
        await cache.load()
        assert cache.snapshot is not None
        assert cache.snapshot.version == 3
        assert len(cache.snapshot.jcs_json_sha256) == 64
        assert cache.snapshot.loaded_at.tzinfo is not None

    async def test_injected_loader_is_used(self) -> None:
        async def loader() -> PolicySnapshot:
            return PolicySnapshot(version=42, jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC))

        cache = PolicyCache(loader=loader)
        await cache.load()
        assert cache.snapshot is not None
        assert cache.snapshot.version == 42


# ---------------------------------------------------------------------------
# Graceful degradation
# ---------------------------------------------------------------------------


class TestGracefulDegrade:
    async def test_missing_file_degrades_to_version_zero(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        missing = tmp_path / "does_not_exist.toml"
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(missing))
        cache = PolicyCache()
        await cache.load()  # must not raise
        assert cache.snapshot is not None
        assert cache.snapshot.version == 0


# ---------------------------------------------------------------------------
# Reload on amend event
# ---------------------------------------------------------------------------


class TestReloadOnAmend:
    async def test_amend_event_reloads_snapshot_to_new_version(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        identity = tmp_path / "IDENTITY.toml"
        _write_identity(identity, "1.0.0")
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(identity))

        cache = PolicyCache()
        await cache.load()
        assert cache.snapshot.version == 1

        subscribe_constitution(cache)
        # The amend flow rewrites IDENTITY.toml, then fires the event.
        _write_identity(identity, "2.0.0")
        await get_event_bus().publish(CONSTITUTION_AMENDED_TOPIC, _amended_payload(1, 2))
        assert cache.snapshot.version == 2  # spec acceptance: version match

    async def test_reload_swaps_even_on_version_mismatch(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        seq = [1, 5]

        async def loader() -> PolicySnapshot:
            return PolicySnapshot(
                version=seq.pop(0), jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC)
            )

        cache = PolicyCache(loader=loader)
        await cache.load()
        caplog.set_level(logging.WARNING)
        await cache.reload(expected_version=99)  # loader yields 5, not 99
        assert cache.snapshot.version == 5


# ---------------------------------------------------------------------------
# Reload latency (<200ms)
# ---------------------------------------------------------------------------


class TestReloadLatency:
    async def test_reload_under_200ms(self) -> None:
        cache = PolicyCache.__test_instance__()
        started = perf_counter()
        await cache.reload()
        elapsed_ms = (perf_counter() - started) * 1000.0
        assert elapsed_ms < 200, f"reload took {elapsed_ms:.2f}ms"


# ---------------------------------------------------------------------------
# Atomicity: concurrent readers never observe a partial/None snapshot
# ---------------------------------------------------------------------------


class TestAtomicity:
    async def test_concurrent_readers_see_complete_snapshot(self) -> None:
        versions = iter(range(1, 10_000))

        async def loader() -> PolicySnapshot:
            await asyncio.sleep(0)  # yield so readers interleave with the swap
            return PolicySnapshot(
                version=next(versions), jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC)
            )

        cache = PolicyCache(loader=loader)
        await cache.load()

        async def reader() -> None:
            for _ in range(200):
                snap = cache.snapshot
                assert snap is not None
                assert len(snap.jcs_json_sha256) == 64  # complete, never partial
                await asyncio.sleep(0)

        async def reloader() -> None:
            for _ in range(50):
                await cache.reload()

        await asyncio.gather(reader(), reader(), reader(), reloader())


# ---------------------------------------------------------------------------
# ConstitutionPolicy: version stamping + port conformance
# ---------------------------------------------------------------------------


class TestConstitutionPolicy:
    async def test_evaluate_stamps_real_version(self) -> None:
        async def loader() -> PolicySnapshot:
            return PolicySnapshot(version=7, jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC))

        cache = PolicyCache(loader=loader)
        await cache.load()
        policy = ConstitutionPolicy(cache)
        verdict = await policy.evaluate(_request(), _sanitised())
        assert verdict.allowed is True
        assert verdict.policy_version == "7"
        assert "v7" in verdict.reason

    async def test_evaluate_before_load_reports_not_loaded(self) -> None:
        policy = ConstitutionPolicy(PolicyCache(loader=_never_loader))
        verdict = await policy.evaluate(_request(), _sanitised())
        assert verdict.allowed is True
        assert verdict.policy_version == "0"

    async def test_council_after_reload_uses_new_version(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        identity = tmp_path / "IDENTITY.toml"
        _write_identity(identity, "1.0.0")
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(identity))
        cache = PolicyCache()
        await cache.load()
        policy = ConstitutionPolicy(cache)

        _write_identity(identity, "4.0.0")
        await cache.reload(expected_version=4)
        verdict = await policy.evaluate(_request(), _sanitised())
        assert verdict.policy_version == "4"

    def test_port_conformance_isinstance(self) -> None:
        cache = PolicyCache()
        assert isinstance(ConstitutionPolicy(cache), PolicyDecision)


async def _never_loader() -> PolicySnapshot:  # pragma: no cover - never awaited
    raise AssertionError("loader must not be called before load()")


# ---------------------------------------------------------------------------
# Subscriber: defensive handling
# ---------------------------------------------------------------------------


class TestHandlerDefensive:
    async def test_missing_to_version_no_crash_no_reload(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        calls = {"n": 0}

        async def loader() -> PolicySnapshot:
            calls["n"] += 1
            return PolicySnapshot(version=1, jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC))

        cache = PolicyCache(loader=loader)
        await cache.load()
        assert calls["n"] == 1
        caplog.set_level(logging.WARNING)
        await handle_constitution_amended(
            CONSTITUTION_AMENDED_TOPIC, {"amended_by": "user"}, cache=cache
        )
        assert calls["n"] == 1  # no reload
        assert any(
            "magi_constitution_amended_missing_to_version" in r.getMessage() for r in caplog.records
        )

    async def test_attr_object_payload_reloads(self) -> None:
        from dataclasses import dataclass

        seq = [1, 3]

        async def loader() -> PolicySnapshot:
            return PolicySnapshot(
                version=seq.pop(0), jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC)
            )

        cache = PolicyCache(loader=loader)
        await cache.load()

        @dataclass
        class Shim:
            to_version: int

        await handle_constitution_amended(
            CONSTITUTION_AMENDED_TOPIC, Shim(to_version=3), cache=cache
        )
        assert cache.snapshot.version == 3


# ---------------------------------------------------------------------------
# Router opt-in seam (decision D6)
# ---------------------------------------------------------------------------


class _RecordingLLM:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, messages: list, model: str) -> str:
        del messages, model
        self.calls += 1
        return "resolved"


class _FakePublisher:
    async def __call__(self, topic: str, payload: dict) -> None:
        del topic, payload


def _make_council_factory(llm: _RecordingLLM):
    from rigpa_magi.orchestrator import ModelCouncil

    calls = {"n": 0}

    def factory() -> ModelCouncil:
        calls["n"] += 1
        return ModelCouncil(
            roster=[
                MagiCouncillor(
                    id="caspar",
                    model="ollama/llama3.2:3b",
                    system_prompt="You are caspar.",
                    weight=1.0,
                    role="caspar",
                )
            ],
            llm=llm,
            publish=_FakePublisher(),
        )

    return factory, calls


class TestRouterSeam:
    def test_none_policy_behaviour_unchanged(self) -> None:
        llm = _RecordingLLM()
        factory, calls = _make_council_factory(llm)
        app = FastAPI()
        app.include_router(build_router(factory))
        with TestClient(app) as client:
            resp = client.post("/magi/council", json=_request().model_dump(mode="json"))
        assert resp.status_code == 200
        assert calls["n"] == 1
        assert llm.calls == 1

    def test_allow_all_constitution_policy_runs_council(self) -> None:
        llm = _RecordingLLM()
        factory, calls = _make_council_factory(llm)

        async def loader() -> PolicySnapshot:
            return PolicySnapshot(version=9, jcs_json_sha256=_HASH64, loaded_at=datetime.now(UTC))

        cache = PolicyCache(loader=loader)
        asyncio.run(cache.load())
        policy = ConstitutionPolicy(cache)

        app = FastAPI()
        app.include_router(build_router(factory, None, policy.evaluate))
        with TestClient(app) as client:
            resp = client.post("/magi/council", json=_request().model_dump(mode="json"))
        assert resp.status_code == 200
        assert llm.calls == 1

    def test_deny_policy_rejects_before_fan_out(self) -> None:
        llm = _RecordingLLM()
        factory, calls = _make_council_factory(llm)

        async def deny(request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
            del request, sanitised
            return PolicyVerdict(allowed=False, reason="denied by test", policy_version="1")

        app = FastAPI()
        app.include_router(build_router(factory, None, deny))
        with TestClient(app) as client:
            resp = client.post("/magi/council", json=_request().model_dump(mode="json"))
        assert resp.status_code == 403
        assert resp.json()["detail"] == "denied by test"
        assert calls["n"] == 0  # council never built
        assert llm.calls == 0  # LLM never invoked


# ---------------------------------------------------------------------------
# Plugin lifecycle
# ---------------------------------------------------------------------------


class TestPluginLifecycle:
    async def test_startup_loads_snapshot_and_subscribes(
        self, plugin: MagiPlugin, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        identity = tmp_path / "IDENTITY.toml"
        _write_identity(identity, "1.0.0")
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(identity))
        await plugin.startup(FastAPI())
        try:
            assert plugin._policy_cache.snapshot is not None  # noqa: SLF001
            assert plugin._policy_cache.snapshot.version == 1  # noqa: SLF001
            handler = plugin._constitution_handler  # noqa: SLF001
            assert handler in get_event_bus()._handlers[CONSTITUTION_AMENDED_TOPIC]  # noqa: SLF001

            _write_identity(identity, "2.0.0")
            await get_event_bus().publish(CONSTITUTION_AMENDED_TOPIC, _amended_payload(1, 2))
            assert plugin._policy_cache.snapshot.version == 2  # noqa: SLF001
        finally:
            await plugin.shutdown()

    async def test_shutdown_stops_reload_and_is_idempotent(
        self, plugin: MagiPlugin, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        identity = tmp_path / "IDENTITY.toml"
        _write_identity(identity, "1.0.0")
        monkeypatch.setenv("RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH", str(identity))
        await plugin.startup(FastAPI())
        handler = plugin._constitution_handler  # noqa: SLF001
        await plugin.shutdown()

        bus = get_event_bus()
        assert handler not in bus._handlers.get(CONSTITUTION_AMENDED_TOPIC, [])  # noqa: SLF001
        assert plugin._constitution_handler is None  # noqa: SLF001

        # A publish after shutdown must not reload (version stays 1).
        _write_identity(identity, "5.0.0")
        await bus.publish(CONSTITUTION_AMENDED_TOPIC, _amended_payload(1, 5))
        assert plugin._policy_cache.snapshot.version == 1  # noqa: SLF001

        await plugin.shutdown()  # double-shutdown safe
        assert plugin._constitution_handler is None  # noqa: SLF001
