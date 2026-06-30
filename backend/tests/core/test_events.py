"""Tests for core/events — EventBus publish/subscribe.

NB: types.py exports module-level string constants, not an enum.
Handlers receive (event_type: str, payload: Any) per bus.py signature.
"""
from __future__ import annotations

import pytest
from rigpa_lms.core.events.bus import EventBus, get_event_bus
import rigpa_lms.core.events.types as event_types


@pytest.mark.asyncio
async def test_eventbus_publish_no_subscribers():
    """Publishing with no subscribers must not raise."""
    bus = EventBus()
    await bus.publish(event_types.GOAL_CREATED, {"goal_id": "abc"})


@pytest.mark.asyncio
async def test_eventbus_subscribe_and_receive():
    """Subscriber callback is invoked on matching event."""
    bus = EventBus()
    received: list = []

    async def handler(event_type: str, payload: dict) -> None:
        received.append(payload)

    bus.subscribe(event_types.GOAL_CREATED, handler)
    await bus.publish(event_types.GOAL_CREATED, {"goal_id": "xyz"})
    assert len(received) == 1
    assert received[0]["goal_id"] == "xyz"


@pytest.mark.asyncio
async def test_eventbus_multiple_subscribers():
    bus = EventBus()
    calls: list = []

    async def h1(et, p):
        calls.append("h1")

    async def h2(et, p):
        calls.append("h2")

    bus.subscribe(event_types.GOAL_STARTED, h1)
    bus.subscribe(event_types.GOAL_STARTED, h2)
    await bus.publish(event_types.GOAL_STARTED, {})
    assert "h1" in calls and "h2" in calls


@pytest.mark.asyncio
async def test_eventbus_wrong_event_type_not_received():
    bus = EventBus()
    received: list = []

    async def handler(et, p):
        received.append(p)

    bus.subscribe(event_types.GOAL_CREATED, handler)
    await bus.publish(event_types.GOAL_COMPLETED, {})
    assert len(received) == 0


@pytest.mark.asyncio
async def test_eventbus_unsubscribe():
    bus = EventBus()
    calls: list = []

    async def handler(et, p):
        calls.append(p)

    bus.subscribe(event_types.GOAL_CREATED, handler)
    bus.unsubscribe(event_types.GOAL_CREATED, handler)
    await bus.publish(event_types.GOAL_CREATED, {"x": 1})
    assert len(calls) == 0


@pytest.mark.asyncio
async def test_eventbus_clear():
    bus = EventBus()
    calls: list = []

    async def handler(et, p):
        calls.append(p)

    bus.subscribe(event_types.MEMORY_STORED, handler)
    bus.clear()
    await bus.publish(event_types.MEMORY_STORED, {})
    assert len(calls) == 0


@pytest.mark.asyncio
async def test_event_type_constants_are_strings():
    assert isinstance(event_types.GOAL_CREATED, str)
    assert isinstance(event_types.USER_REGISTERED, str)
    assert isinstance(event_types.EEG_STATE_CHANGED, str)
    assert isinstance(event_types.GOVERNANCE_POLICY_UPDATED, str)


@pytest.mark.asyncio
async def test_get_event_bus_singleton():
    b1 = get_event_bus()
    b2 = get_event_bus()
    assert b1 is b2
