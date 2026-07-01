"""Tests for the outbox → Valkey Streams relay worker."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from rigpa.core.events.envelope import EventEnvelope
from rigpa.core.events.kernel_bus import KernelEventBus
from rigpa.core.events.models import EventsOutbox
from rigpa.core.events.relay import dispatch_pending
from rigpa.core.events.schema_registry import SchemaRegistry
from rigpa.core.events.valkey import InMemoryStreamClient, ValkeyStreamsAdapter
from rigpa.db.base import Base
from rigpa.db.registry import register_models
from rigpa.protocols.events import register_bootstrap


@pytest_asyncio.fixture
async def engine():
    register_models()
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    maker = async_sessionmaker(engine, expire_on_commit=False)

    @contextlib.asynccontextmanager
    async def factory():
        async with maker() as session:
            yield session

    return factory


@pytest.fixture
def registry():
    reg = SchemaRegistry()
    register_bootstrap(reg)
    return reg


def _boot_env() -> EventEnvelope:
    return EventEnvelope(
        event_type="kernel.boot",
        producer_plugin="kernel",
        payload={
            "kernel_version": "0.1.0",
            "plugins_loaded": [],
            "identity_owner": "t",
            "boot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_relay_dispatches_pending_rows(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    client = InMemoryStreamClient()
    adapter = ValkeyStreamsAdapter(client)

    # Publish three events
    for _ in range(3):
        await bus.publish(_boot_env())

    async with session_factory() as session:
        dispatched = await dispatch_pending(session, adapter)
    assert dispatched == 3

    # Valkey stream now has 3 entries
    entries = client.stream("rigpa:events:kernel.boot")
    assert len(entries) == 3

    # All outbox rows are stamped dispatched_at
    async with session_factory() as session:
        rows = (await session.execute(select(EventsOutbox))).scalars().all()
        rows = list(rows)
        assert len(rows) == 3
        assert all(r.dispatched_at is not None for r in rows)


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_relay_skips_already_dispatched(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    adapter = ValkeyStreamsAdapter(InMemoryStreamClient())
    await bus.publish(_boot_env())

    async with session_factory() as session:
        first = await dispatch_pending(session, adapter)
    assert first == 1

    async with session_factory() as session:
        second = await dispatch_pending(session, adapter)
    assert second == 0  # idempotent — no pending rows remain


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_relay_returns_zero_when_empty(session_factory):
    adapter = ValkeyStreamsAdapter(InMemoryStreamClient())
    async with session_factory() as session:
        n = await dispatch_pending(session, adapter)
    assert n == 0


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_relay_orders_by_created_at(session_factory, registry):
    """Relay must dispatch rows in creation order (FIFO)."""
    bus = KernelEventBus(session_factory, registry)
    client = InMemoryStreamClient()
    adapter = ValkeyStreamsAdapter(client)

    envs = []
    for i in range(3):
        env = _boot_env()
        # Mutate payload so we can identify ordering downstream
        env.payload["plugins_loaded"] = [f"p{i}"]
        envs.append(env)
        await bus.publish(env)

    async with session_factory() as session:
        await dispatch_pending(session, adapter)

    entries = client.stream("rigpa:events:kernel.boot")
    # Each entry stores the JSON-serialized payload; first one in must be first dispatched.
    import json

    decoded = [json.loads(e[1]["payload"]) for e in entries]
    assert [d["payload"]["plugins_loaded"][0] for d in decoded] == ["p0", "p1", "p2"]
