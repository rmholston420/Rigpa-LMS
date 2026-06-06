"""Tests for core/events — EventBus publish/subscribe."""
from __future__ import annotations

import pytest
from rigpa.core.events.bus import EventBus
from rigpa.core.events.types import EventType


@pytest.mark.asyncio
async def test_eventbus_publish_no_subscribers():
    """Publishing with no subscribers must not raise."""
    bus = EventBus()
    await bus.publish(EventType.GOAL_CREATED, {"goal_id": "abc"})


@pytest.mark.asyncio
async def test_eventbus_subscribe_and_receive():
    """Subscriber callback is invoked on matching event."""
    bus = EventBus()
    received: list = []

    async def handler(payload: dict) -> None:
        received.append(payload)

    bus.subscribe(EventType.GOAL_CREATED, handler)
    await bus.publish(EventType.GOAL_CREATED, {"goal_id": "xyz"})
    assert len(received) == 1
    assert received[0]["goal_id"] == "xyz"


@pytest.mark.asyncio
async def test_eventbus_multiple_subscribers():
    bus = EventBus()
    calls: list = []

    async def h1(p):
        calls.append("h1")

    async def h2(p):
        calls.append("h2")

    bus.subscribe(EventType.GOAL_UPDATED, h1)
    bus.subscribe(EventType.GOAL_UPDATED, h2)
    await bus.publish(EventType.GOAL_UPDATED, {})
    assert "h1" in calls and "h2" in calls


@pytest.mark.asyncio
async def test_eventbus_wrong_event_type_not_received():
    bus = EventBus()
    received: list = []

    async def handler(p):
        received.append(p)

    bus.subscribe(EventType.GOAL_CREATED, handler)
    await bus.publish(EventType.GOAL_DELETED, {})
    assert len(received) == 0


@pytest.mark.asyncio
async def test_event_types_are_strings():
    for et in EventType:
        assert isinstance(et.value, str)
