"""Contract tests for SchemaRegistry + 7 bootstrap event schemas (ADR-042)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import BaseModel

from rigpa.core.events.envelope import EventEnvelope
from rigpa.core.events.schema_registry import SchemaRegistry, SchemaValidationError
from rigpa.protocols.events import BOOTSTRAP_SCHEMAS, register_bootstrap

# ---------------------------------------------------------------------------
# Registry mechanics
# ---------------------------------------------------------------------------


@pytest.mark.phase1
class TestSchemaRegistry:
    def test_empty_registry(self):
        reg = SchemaRegistry()
        assert len(reg) == 0
        assert reg.registered_types() == []
        assert "anything" not in reg

    def test_register_and_contains(self):
        class P(BaseModel):
            x: int

        reg = SchemaRegistry()
        reg.register("test.event", P)
        assert "test.event" in reg
        assert reg.is_registered("test.event")
        assert reg.get("test.event") is P

    def test_re_register_overwrites(self):
        class P1(BaseModel):
            x: int

        class P2(BaseModel):
            y: str

        reg = SchemaRegistry()
        reg.register("e", P1)
        reg.register("e", P2)
        assert reg.get("e") is P2

    def test_unregistered_event_raises(self):
        reg = SchemaRegistry()
        env = EventEnvelope(event_type="never.registered", producer_plugin="p")
        with pytest.raises(SchemaValidationError, match="Unregistered event type"):
            reg.validate(env)

    def test_invalid_payload_raises(self):
        class P(BaseModel):
            x: int

        reg = SchemaRegistry()
        reg.register("e", P)
        env = EventEnvelope(event_type="e", producer_plugin="p", payload={"x": "not-an-int"})
        with pytest.raises(SchemaValidationError, match="failed validation"):
            reg.validate(env)

    def test_valid_payload_passes(self):
        class P(BaseModel):
            x: int

        reg = SchemaRegistry()
        reg.register("e", P)
        env = EventEnvelope(event_type="e", producer_plugin="p", payload={"x": 42})
        reg.validate(env)  # no exception


# ---------------------------------------------------------------------------
# Bootstrap schema set
# ---------------------------------------------------------------------------


EXPECTED_BOOTSTRAP_TYPES = {
    "kernel.boot",
    "kernel.degraded",
    "apex.intention.proposed",
    "apex.intention.approved",
    "apex.resource.depleted",
    "meditation.state.changed",
    "constitution.amended",
}


@pytest.mark.phase1
class TestBootstrapSchemas:
    def test_bootstrap_has_seven_types(self):
        assert set(BOOTSTRAP_SCHEMAS.keys()) == EXPECTED_BOOTSTRAP_TYPES
        assert len(BOOTSTRAP_SCHEMAS) == 7

    def test_register_bootstrap_populates_all(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        assert set(reg.registered_types()) == EXPECTED_BOOTSTRAP_TYPES

    def test_all_bootstrap_schemas_are_pydantic_models(self):
        for event_type, schema in BOOTSTRAP_SCHEMAS.items():
            assert issubclass(schema, BaseModel), f"{event_type}: {schema!r}"

    # --- per-event happy-path validation ---------------------------------

    def test_kernel_boot_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="kernel.boot",
            producer_plugin="kernel",
            payload={
                "kernel_version": "0.1.0",
                "plugins_loaded": ["neurolink"],
                "identity_owner": "lawapa.naljor",
                "boot_timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_kernel_degraded_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="kernel.degraded",
            producer_plugin="kernel",
            payload={
                "subsystem": "event_bus",
                "reason": "valkey unreachable",
                "severity": "warning",
                "detected_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_kernel_degraded_invalid_severity_rejected(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="kernel.degraded",
            producer_plugin="kernel",
            payload={
                "subsystem": "db",
                "reason": "timeout",
                "severity": "panic",  # not in Literal
                "detected_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        with pytest.raises(SchemaValidationError):
            reg.validate(env)

    def test_intention_proposed_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="apex.intention.proposed",
            producer_plugin="apex",
            payload={
                "intention_id": "i-1",
                "proposing_domain": "magi",
                "delta": {"field": "value"},
                "tier": "HUMAN_REVIEW",
                "proposed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_intention_approved_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="apex.intention.approved",
            producer_plugin="apex",
            payload={
                "intention_id": "i-1",
                "approval_id": "a-1",
                "approved_by": "user",
                "approved_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_resource_depleted_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="apex.resource.depleted",
            producer_plugin="apex",
            payload={
                "resource_kind": "time",
                "resource_id": "today",
                "balance_at_depletion": 0.0,
                "unit": "minutes",
                "depleted_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_meditation_state_changed_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="meditation.state.changed",
            producer_plugin="neurolink",
            payload={
                "previous_state": "ACTIVE",
                "new_state": "DEEP",
                "session_id": None,
                "duration_seconds": 120.5,
                "changed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_constitution_amended_payload_validates(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="constitution.amended",
            producer_plugin="governance",
            payload={
                "from_version": 1,
                "to_version": 2,
                "amended_by": "user",
                "amendment_summary": "Add new axiom",
                "jcs_json_sha256": "a" * 64,
                "amended_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        reg.validate(env)

    def test_constitution_amended_bad_hash_length_rejected(self):
        reg = SchemaRegistry()
        register_bootstrap(reg)
        env = EventEnvelope(
            event_type="constitution.amended",
            producer_plugin="governance",
            payload={
                "from_version": 1,
                "to_version": 2,
                "amended_by": "user",
                "amendment_summary": "x",
                "jcs_json_sha256": "tooshort",
                "amended_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        with pytest.raises(SchemaValidationError):
            reg.validate(env)
