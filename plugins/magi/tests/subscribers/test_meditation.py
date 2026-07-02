"""Tests for the ``meditation.state.changed`` subscriber (Slice 5.6).

Verifies the subscriber-only slice: the Magi plugin stores the latest
:class:`~rigpa.protocols.meditation.MeditationState` observed off the shared
in-process EventBus. No gating or prompt injection is exercised (later slices).

Covers:

1. All six ``MeditationState`` values resolve and store correctly.
2. Unknown/empty ``new_state`` → no crash, state unchanged, warning logged.
3. Both dict and attribute-object payload shapes are handled.
4. Integration: ``plugin.startup`` → publish → ``plugin.meditation_state`` set.
5. Lifecycle: ``shutdown`` removes the handler; double-shutdown safe.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from rigpa.core.events import get_event_bus
from rigpa.protocols.events.meditation.v1 import MeditationStateChangedPayload
from rigpa.protocols.meditation import MeditationState
from rigpa_magi.subscribers.meditation import (
    MEDITATION_STATE_CHANGED_TOPIC,
    handle_meditation_state_changed,
    subscribe_meditation_state_changed,
)

if TYPE_CHECKING:
    from rigpa_magi.plugin import MagiPlugin


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


def _payload(new_state: str, previous_state: str = "ACTIVE") -> dict:
    return MeditationStateChangedPayload(
        previous_state=previous_state,
        new_state=new_state,
        session_id="sess-1",
        duration_seconds=12.5,
        changed_at=datetime.now(UTC),
    ).model_dump(mode="json")


class _Recorder:
    def __init__(self) -> None:
        self.state: MeditationState | None = None

    def __call__(self, state: MeditationState) -> None:
        self.state = state


# ---------------------------------------------------------------------------
# Direct handler tests
# ---------------------------------------------------------------------------


class TestHandleMeditationStateChanged:
    @pytest.mark.parametrize("state", list(MeditationState))
    async def test_all_states_resolve_and_store(self, state: MeditationState) -> None:
        rec = _Recorder()
        await handle_meditation_state_changed(
            MEDITATION_STATE_CHANGED_TOPIC, {"new_state": state.value}, rec
        )
        assert rec.state == state

    async def test_unknown_state_does_not_crash_and_leaves_state(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING)
        rec = _Recorder()
        await handle_meditation_state_changed(
            MEDITATION_STATE_CHANGED_TOPIC, {"new_state": "NOT_A_STATE"}, rec
        )
        assert rec.state is None
        assert any(
            "magi_meditation_state_changed_unknown_state" in r.getMessage() for r in caplog.records
        )

    async def test_empty_state_does_not_crash_and_leaves_state(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING)
        rec = _Recorder()
        await handle_meditation_state_changed(
            MEDITATION_STATE_CHANGED_TOPIC, {"new_state": ""}, rec
        )
        assert rec.state is None
        assert any(
            "magi_meditation_state_changed_missing_new_state" in r.getMessage()
            for r in caplog.records
        )

    async def test_dict_payload_shape(self) -> None:
        rec = _Recorder()
        await handle_meditation_state_changed(
            MEDITATION_STATE_CHANGED_TOPIC,
            {"new_state": MeditationState.RIGPA.value},
            rec,
        )
        assert rec.state == MeditationState.RIGPA

    async def test_attr_object_payload_shape(self) -> None:
        @dataclass
        class Shim:
            new_state: str

        rec = _Recorder()
        await handle_meditation_state_changed(
            MEDITATION_STATE_CHANGED_TOPIC,
            Shim(new_state=MeditationState.VIPASHYANA.value),
            rec,
        )
        assert rec.state == MeditationState.VIPASHYANA


# ---------------------------------------------------------------------------
# Bus wiring
# ---------------------------------------------------------------------------


class TestSubscribeMeditationStateChanged:
    async def test_subscribe_registers_and_delivers(self) -> None:
        rec = _Recorder()
        handler = subscribe_meditation_state_changed(rec)
        bus = get_event_bus()
        assert handler in bus._handlers[MEDITATION_STATE_CHANGED_TOPIC]  # noqa: SLF001
        await bus.publish(MEDITATION_STATE_CHANGED_TOPIC, _payload(MeditationState.ENTERING.value))
        assert rec.state == MeditationState.ENTERING


# ---------------------------------------------------------------------------
# Plugin lifecycle / integration
# ---------------------------------------------------------------------------


class TestPluginLifecycle:
    async def test_startup_then_publish_sets_state(self, plugin: MagiPlugin) -> None:
        await plugin.startup(FastAPI())
        try:
            assert plugin.meditation_state is None
            await get_event_bus().publish(
                MEDITATION_STATE_CHANGED_TOPIC,
                _payload(MeditationState.SHAMATHA.value),
            )
            assert plugin.meditation_state == MeditationState.SHAMATHA
        finally:
            await plugin.shutdown()

    async def test_shutdown_unsubscribes(self, plugin: MagiPlugin) -> None:
        await plugin.startup(FastAPI())
        handler = plugin._meditation_handler  # noqa: SLF001
        await plugin.shutdown()
        bus = get_event_bus()
        assert handler not in bus._handlers.get(MEDITATION_STATE_CHANGED_TOPIC, [])  # noqa: SLF001
        # A publish after shutdown must not change the stored state.
        await bus.publish(
            MEDITATION_STATE_CHANGED_TOPIC, _payload(MeditationState.INTEGRATION.value)
        )
        assert plugin.meditation_state is None

    async def test_double_shutdown_is_safe(self, plugin: MagiPlugin) -> None:
        await plugin.startup(FastAPI())
        await plugin.shutdown()
        # Second shutdown must not raise even though the handler ref is cleared.
        await plugin.shutdown()
        assert plugin._meditation_handler is None  # noqa: SLF001
