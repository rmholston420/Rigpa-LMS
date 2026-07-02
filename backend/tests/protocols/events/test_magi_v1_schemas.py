"""Contract tests for the Magi v1 event payloads (Slice 5.2).

The four payloads are pure data contracts (registration + emit sites are
deferred to Slice 5.5). These tests assert each instantiates and survives a
JSON round-trip.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from rigpa.protocols.events.magi.v1 import (
    CouncilResolvedPayload,
    CouncilStartedPayload,
    MemberRepliedPayload,
    MessageSentPayload,
)

_NOW = datetime(2026, 7, 2, 12, 0, 0, tzinfo=timezone.utc)


def _payloads() -> list[object]:
    return [
        CouncilStartedPayload(
            council_id="c1",
            thread_id="t1",
            strategy="MAJORITY",
            councillor_ids=["caspar", "balthasar", "melchior"],
            emitted_at=_NOW,
        ),
        MemberRepliedPayload(
            council_id="c1",
            councillor_id="caspar",
            confidence=0.87,
            latency_ms=142.0,
            evidence_ref_count=2,
            emitted_at=_NOW,
        ),
        CouncilResolvedPayload(
            council_id="c1",
            thread_id="t1",
            strategy_used="MAJORITY",
            has_dissent=True,
            evidence_ref_count=3,
            emitted_at=_NOW,
        ),
        MessageSentPayload(
            council_id="c1",
            thread_id="t1",
            content_length=256,
            emitted_at=_NOW,
        ),
    ]


@pytest.mark.parametrize("payload", _payloads())
def test_payload_json_round_trip(payload: object) -> None:
    dumped = payload.model_dump(mode="json")  # type: ignore[attr-defined]
    restored = type(payload).model_validate(dumped)  # type: ignore[attr-defined]
    assert restored == payload
    assert dumped["payload_version"] == 1


@pytest.mark.parametrize("payload", _payloads())
def test_payload_is_frozen(payload: object) -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        payload.council_id = "mutated"  # type: ignore[attr-defined]


def test_extra_field_rejected() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        MessageSentPayload(
            council_id="c1",
            thread_id="t1",
            emitted_at=_NOW,
            unexpected="nope",  # type: ignore[call-arg]
        )
