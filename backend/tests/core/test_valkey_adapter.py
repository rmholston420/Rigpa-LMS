"""Unit tests for ValkeyStreamsAdapter + InMemoryStreamClient."""

from __future__ import annotations

import pytest

from rigpa.core.events.valkey import (
    InMemoryStreamClient,
    StreamClient,
    ValkeyStreamsAdapter,
)


@pytest.mark.phase1
class TestInMemoryStreamClient:
    @pytest.mark.asyncio
    async def test_xadd_returns_entry_id(self):
        client = InMemoryStreamClient()
        entry_id = await client.xadd("s", {"a": "1"})
        assert isinstance(entry_id, str)
        assert "-" in entry_id

    @pytest.mark.asyncio
    async def test_xadd_then_xrange_round_trip(self):
        client = InMemoryStreamClient()
        await client.xadd("s", {"k": "v1"})
        await client.xadd("s", {"k": "v2"})
        entries = await client.xrange("s")
        assert len(entries) == 2
        assert entries[0][1]["k"] == "v1"
        assert entries[1][1]["k"] == "v2"

    @pytest.mark.asyncio
    async def test_xrange_count_limit(self):
        client = InMemoryStreamClient()
        for i in range(5):
            await client.xadd("s", {"i": str(i)})
        entries = await client.xrange("s", count=2)
        assert len(entries) == 2

    @pytest.mark.asyncio
    async def test_maxlen_trims_oldest(self):
        client = InMemoryStreamClient()
        for i in range(5):
            await client.xadd("s", {"i": str(i)}, maxlen=3)
        entries = await client.xrange("s")
        assert len(entries) == 3
        # Oldest two trimmed: remaining values are 2, 3, 4
        values = [e[1]["i"] for e in entries]
        assert values == ["2", "3", "4"]

    def test_implements_stream_client_protocol(self):
        assert isinstance(InMemoryStreamClient(), StreamClient)


@pytest.mark.phase1
class TestValkeyStreamsAdapter:
    @pytest.mark.asyncio
    async def test_stream_name_prefix(self):
        adapter = ValkeyStreamsAdapter(InMemoryStreamClient(), stream_prefix="rigpa:events")
        assert adapter.stream_name("kernel.boot") == "rigpa:events:kernel.boot"

    @pytest.mark.asyncio
    async def test_publish_writes_to_underlying_stream(self):
        client = InMemoryStreamClient()
        adapter = ValkeyStreamsAdapter(client)
        entry_id = await adapter.publish("kernel.boot", '{"v":1}')
        assert entry_id.startswith("0-")
        entries = client.stream("rigpa:events:kernel.boot")
        assert len(entries) == 1
        assert entries[0][1]["payload"] == '{"v":1}'
        assert entries[0][1]["event_type"] == "kernel.boot"

    @pytest.mark.asyncio
    async def test_read_recent_returns_published(self):
        client = InMemoryStreamClient()
        adapter = ValkeyStreamsAdapter(client)
        await adapter.publish("apex.intention.proposed", '{"id":"i1"}')
        await adapter.publish("apex.intention.proposed", '{"id":"i2"}')
        entries = await adapter.read_recent("apex.intention.proposed")
        assert len(entries) == 2
