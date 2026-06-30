"""Unit tests for EventEnvelope — round-trip serialization + field validation."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from rigpa.core.events.envelope import EventEnvelope


@pytest.mark.phase1
class TestEventEnvelope:
    def test_minimum_required_fields(self):
        env = EventEnvelope(event_type="kernel.boot", producer_plugin="kernel")
        assert env.event_type == "kernel.boot"
        assert env.producer_plugin == "kernel"
        assert env.schema_version == "v1"
        assert env.payload == {}

    def test_default_event_id_is_uuid(self):
        env = EventEnvelope(event_type="t", producer_plugin="p")
        # Round-trips through uuid.UUID without raising → valid UUID4.
        uuid.UUID(env.event_id)

    def test_default_occurred_at_is_utc(self):
        env = EventEnvelope(event_type="t", producer_plugin="p")
        assert env.occurred_at.tzinfo is not None
        assert env.occurred_at.utcoffset() == timezone.utc.utcoffset(env.occurred_at)

    def test_payload_round_trip_json(self):
        env = EventEnvelope(
            event_type="apex.intention.proposed",
            producer_plugin="apex",
            payload={"intention_id": "i1", "tier": "ADVISORY"},
        )
        as_json = env.model_dump_json()
        decoded = json.loads(as_json)
        assert decoded["event_type"] == "apex.intention.proposed"
        assert decoded["payload"] == {"intention_id": "i1", "tier": "ADVISORY"}

    def test_round_trip_via_model_dump(self):
        env = EventEnvelope(
            event_type="kernel.boot",
            producer_plugin="kernel",
            payload={"k": 1},
        )
        dumped = env.model_dump(mode="json")
        # Re-construct from dumped dict
        env2 = EventEnvelope.model_validate(dumped)
        assert env2.event_id == env.event_id
        assert env2.event_type == env.event_type
        assert env2.payload == env.payload

    def test_empty_event_type_rejected(self):
        with pytest.raises(ValidationError):
            EventEnvelope(event_type="", producer_plugin="p")

    def test_empty_producer_rejected(self):
        with pytest.raises(ValidationError):
            EventEnvelope(event_type="t", producer_plugin="")

    def test_extra_fields_forbidden(self):
        with pytest.raises(ValidationError):
            EventEnvelope(
                event_type="t",
                producer_plugin="p",
                trace_id="not-allowed-here",  # type: ignore[call-arg]
            )

    def test_explicit_event_id_preserved(self):
        eid = str(uuid.uuid4())
        env = EventEnvelope(event_id=eid, event_type="t", producer_plugin="p")
        assert env.event_id == eid

    def test_custom_schema_version_preserved(self):
        env = EventEnvelope(
            event_type="t",
            producer_plugin="p",
            schema_version="v2",
        )
        assert env.schema_version == "v2"

    def test_explicit_occurred_at(self):
        ts = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        env = EventEnvelope(event_type="t", producer_plugin="p", occurred_at=ts)
        assert env.occurred_at == ts
