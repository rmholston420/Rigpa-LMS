"""Contract tests for KernelEventBus (ADR-008).

These tests use a hermetic SQLite in-memory engine so the outbox round-trip
is exercised end-to-end without depending on the global conftest fixtures.
"""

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
from rigpa.core.events.schema_registry import (
    SchemaRegistry,
    SchemaValidationError,
)
from rigpa.db.base import Base
from rigpa.db.registry import register_models
from rigpa.protocols.events import register_bootstrap

# ---------------------------------------------------------------------------
# Hermetic SQLite + session factory
# ---------------------------------------------------------------------------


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


def _valid_boot_envelope() -> EventEnvelope:
    return EventEnvelope(
        event_type="kernel.boot",
        producer_plugin="kernel",
        payload={
            "kernel_version": "0.1.0",
            "plugins_loaded": [],
            "identity_owner": "test",
            "boot_timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Contract: schema validation BEFORE outbox write
# ---------------------------------------------------------------------------


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_publish_unregistered_type_raises_before_outbox_write(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    env = EventEnvelope(
        event_type="totally.unregistered",
        producer_plugin="x",
        payload={"k": "v"},
    )
    with pytest.raises(SchemaValidationError):
        await bus.publish(env)

    async with session_factory() as session:
        rows = (await session.execute(select(EventsOutbox))).scalars().all()
        assert list(rows) == []


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_publish_invalid_payload_raises_before_outbox_write(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    env = EventEnvelope(
        event_type="kernel.degraded",
        producer_plugin="kernel",
        payload={"subsystem": "db", "reason": "x", "severity": "panic", "detected_at": "x"},
    )
    with pytest.raises(SchemaValidationError):
        await bus.publish(env)

    async with session_factory() as session:
        rows = (await session.execute(select(EventsOutbox))).scalars().all()
        assert list(rows) == []


# ---------------------------------------------------------------------------
# Contract: valid envelope creates outbox row
# ---------------------------------------------------------------------------


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_publish_writes_outbox_row(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    env = _valid_boot_envelope()
    await bus.publish(env)

    async with session_factory() as session:
        rows = (await session.execute(select(EventsOutbox))).scalars().all()
        rows = list(rows)
        assert len(rows) == 1
        assert rows[0].stream == "kernel.boot"
        assert rows[0].schema_version == "v1"
        assert rows[0].payload["producer_plugin"] == "kernel"
        assert rows[0].dispatched_at is None


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_publish_with_caller_session_does_not_commit(session_factory, registry):
    """When the caller passes its own session, the bus must NOT commit.

    The outbox row only appears after the caller commits — true transactional
    outbox semantics.
    """
    bus = KernelEventBus(session_factory, registry)

    async with session_factory() as caller_session:
        await bus.publish(_valid_boot_envelope(), session=caller_session)
        # Another session sees nothing yet (transaction not committed).
        async with session_factory() as observer:
            rows = (await observer.execute(select(EventsOutbox))).scalars().all()
            assert list(rows) == []
        await caller_session.commit()

    async with session_factory() as observer:
        rows = (await observer.execute(select(EventsOutbox))).scalars().all()
        assert len(list(rows)) == 1


# ---------------------------------------------------------------------------
# In-process fan-out
# ---------------------------------------------------------------------------


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_subscribe_receives_envelope(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    queue = bus.subscribe("kernel.boot")
    env = _valid_boot_envelope()
    await bus.publish(env)
    received = await queue.get()
    assert received.event_id == env.event_id


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_unsubscribe_stops_delivery(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    queue = bus.subscribe("kernel.boot")
    bus.unsubscribe("kernel.boot", queue)
    await bus.publish(_valid_boot_envelope())
    assert queue.empty()


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_subscribe_isolation_per_event_type(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    boot_q = bus.subscribe("kernel.boot")
    degraded_q = bus.subscribe("kernel.degraded")
    await bus.publish(_valid_boot_envelope())
    assert not boot_q.empty()
    assert degraded_q.empty()


@pytest.mark.phase1
@pytest.mark.asyncio
async def test_local_subscriber_count(session_factory, registry):
    bus = KernelEventBus(session_factory, registry)
    assert bus.local_subscriber_count("kernel.boot") == 0
    bus.subscribe("kernel.boot")
    bus.subscribe("kernel.boot")
    assert bus.local_subscriber_count("kernel.boot") == 2
