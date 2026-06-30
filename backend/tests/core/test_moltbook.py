"""Tests for the Moltbook six-channel scaffold (ADR-028, Slice 1.K2)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from rigpa.core.events.valkey import InMemoryStreamClient
from rigpa.core.moltbook import (
    SPECULATIVE_ONLY,
    MoltbookChannel,
    MoltbookClient,
    MoltbookMessage,
)

pytestmark = pytest.mark.phase1


# ---------------------------------------------------------------------------
# Channel enum
# ---------------------------------------------------------------------------


class TestMoltbookChannel:
    def test_all_six_channels_present(self) -> None:
        expected = {"GOSSIP", "DEBATE", "PROPOSAL", "OBSERVATION", "SIGNAL", "DREAM"}
        assert {c.name for c in MoltbookChannel} == expected

    def test_channel_values_are_stream_keys(self) -> None:
        for channel in MoltbookChannel:
            assert channel.value.startswith("moltbook:")
            assert channel.value == f"moltbook:{channel.name.lower()}"

    def test_channel_is_string_enum(self) -> None:
        # Pass-through to client.xadd expects str — guard regression.
        assert isinstance(MoltbookChannel.GOSSIP.value, str)
        assert MoltbookChannel.GOSSIP == "moltbook:gossip"

    def test_dream_is_speculative_only(self) -> None:
        assert MoltbookChannel.DREAM in SPECULATIVE_ONLY

    def test_no_other_channel_is_speculative(self) -> None:
        non_dream = {c for c in MoltbookChannel if c is not MoltbookChannel.DREAM}
        assert not (non_dream & SPECULATIVE_ONLY)

    def test_speculative_only_is_frozenset(self) -> None:
        assert isinstance(SPECULATIVE_ONLY, frozenset)


# ---------------------------------------------------------------------------
# MoltbookMessage
# ---------------------------------------------------------------------------


class TestMoltbookMessage:
    def test_defaults_populate_id_and_timestamp(self) -> None:
        msg = MoltbookMessage(sender="agent-a", payload={"k": 1})
        assert isinstance(msg.message_id, UUID)
        assert msg.message_id.version == 4
        assert msg.timestamp.tzinfo is UTC

    def test_frozen_disallows_mutation(self) -> None:
        msg = MoltbookMessage(sender="agent-a", payload={})
        with pytest.raises(Exception):  # noqa: PT011 — pydantic ValidationError
            msg.sender = "other"  # type: ignore[misc]

    def test_extra_fields_forbidden(self) -> None:
        with pytest.raises(Exception):  # noqa: PT011
            MoltbookMessage(sender="a", payload={}, channel="x")  # type: ignore[call-arg]

    def test_to_fields_serialises_payload_as_sorted_json(self) -> None:
        msg = MoltbookMessage(sender="agent-a", payload={"b": 2, "a": 1})
        fields = msg.to_fields()
        assert json.loads(fields["payload"]) == {"a": 1, "b": 2}
        # Sorted keys → deterministic stream entry.
        assert fields["payload"] == '{"a": 1, "b": 2}'

    def test_round_trip_through_fields(self) -> None:
        original = MoltbookMessage(
            sender="planner",
            payload={"goal": "x", "weights": [0.1, 0.9]},
        )
        rehydrated = MoltbookMessage.from_fields(original.to_fields())
        assert rehydrated == original

    def test_from_fields_decodes_bytes(self) -> None:
        msg_id = uuid4()
        ts = datetime.now(UTC)
        raw = {
            b"message_id": str(msg_id).encode(),
            b"sender": b"raw-bytes-agent",
            b"payload": b'{"x":42}',
            b"timestamp": ts.isoformat().encode(),
        }
        # Real redis returns bytes-keyed dicts; from_fields handles values.
        rehydrated = MoltbookMessage.from_fields({k.decode(): v for k, v in raw.items()})
        assert rehydrated.sender == "raw-bytes-agent"
        assert rehydrated.payload == {"x": 42}


# ---------------------------------------------------------------------------
# MoltbookClient
# ---------------------------------------------------------------------------


class TestMoltbookClient:
    @pytest.mark.asyncio
    async def test_publish_returns_entry_id(self) -> None:
        client = MoltbookClient(InMemoryStreamClient())
        msg = MoltbookMessage(sender="a", payload={"x": 1})
        entry_id = await client.publish(MoltbookChannel.GOSSIP, msg)
        assert isinstance(entry_id, str)
        assert entry_id  # non-empty

    @pytest.mark.asyncio
    async def test_publish_read_round_trip(self) -> None:
        backend = InMemoryStreamClient()
        client = MoltbookClient(backend)
        m1 = MoltbookMessage(sender="a", payload={"i": 1})
        m2 = MoltbookMessage(sender="b", payload={"i": 2})
        await client.publish(MoltbookChannel.DEBATE, m1)
        await client.publish(MoltbookChannel.DEBATE, m2)

        read = await client.read(MoltbookChannel.DEBATE)
        assert read == [m1, m2]

    @pytest.mark.asyncio
    async def test_read_isolates_by_channel(self) -> None:
        backend = InMemoryStreamClient()
        client = MoltbookClient(backend)
        gossip = MoltbookMessage(sender="g", payload={"on": "gossip"})
        debate = MoltbookMessage(sender="d", payload={"on": "debate"})
        await client.publish(MoltbookChannel.GOSSIP, gossip)
        await client.publish(MoltbookChannel.DEBATE, debate)

        assert await client.read(MoltbookChannel.GOSSIP) == [gossip]
        assert await client.read(MoltbookChannel.DEBATE) == [debate]
        assert await client.read(MoltbookChannel.DREAM) == []

    @pytest.mark.asyncio
    async def test_publish_respects_maxlen(self) -> None:
        recorded: dict[str, object] = {}

        class _Recorder:
            async def xadd(
                self,
                name: str,
                fields: dict[str, object],
                *,
                maxlen: int | None = None,
                approximate: bool = False,
            ) -> str:
                recorded["name"] = name
                recorded["maxlen"] = maxlen
                recorded["approximate"] = approximate
                return "1-0"

            async def xrange(
                self,
                name: str,
                min: str = "-",
                max: str = "+",
                count: int | None = None,
            ) -> list[tuple[str, dict[str, object]]]:
                return []

        client = MoltbookClient(_Recorder(), maxlen=100)
        await client.publish(
            MoltbookChannel.OBSERVATION,
            MoltbookMessage(sender="probe", payload={"hz": 256}),
        )
        assert recorded["name"] == "moltbook:observation"
        assert recorded["maxlen"] == 100
        assert recorded["approximate"] is True

    def test_is_speculative_classifies_dream(self) -> None:
        assert MoltbookClient.is_speculative(MoltbookChannel.DREAM) is True
        assert MoltbookClient.is_speculative(MoltbookChannel.PROPOSAL) is False
        assert MoltbookClient.is_speculative(MoltbookChannel.SIGNAL) is False
