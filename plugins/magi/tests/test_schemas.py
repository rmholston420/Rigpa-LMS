"""Unit tests for the Magi council data contracts (Slice 5.2)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from rigpa_magi.schemas import (
    CouncillorClaim,
    CouncilRequest,
    CouncilResolution,
    EvidenceAttachment,
    MagiCouncillor,
    PolicySnapshot,
    ResolutionStrategy,
    ToneDirective,
)


def _councillor(**overrides: object) -> MagiCouncillor:
    base: dict[str, object] = {
        "id": "caspar",
        "model": "ollama/llama3.2:3b",
        "system_prompt": "You are Caspar.",
        "weight": 1.0,
        "role": "caspar",
    }
    base.update(overrides)
    return MagiCouncillor(**base)  # type: ignore[arg-type]


class TestResolutionStrategy:
    def test_all_members(self) -> None:
        assert {s.value for s in ResolutionStrategy} == {
            "UNANIMOUS",
            "MAJORITY",
            "WEIGHTED",
            "FIRST_HIGH_CONFIDENCE",
            "ARBITER",
        }

    def test_str_enum_value_equality(self) -> None:
        assert ResolutionStrategy.MAJORITY == "MAJORITY"


class TestMagiCouncillor:
    def test_minimal_instantiation_defaults(self) -> None:
        c = _councillor()
        assert c.tools == []
        assert c.memory_pointer is None
        assert c.enabled is True

    def test_frozen_rejects_mutation(self) -> None:
        c = _councillor()
        with pytest.raises(ValidationError):
            c.weight = 0.5  # type: ignore[misc]

    def test_negative_weight_rejected(self) -> None:
        with pytest.raises(ValidationError):
            _councillor(weight=-0.1)

    @pytest.mark.parametrize("good_weight", [0.0, 0.5, 1.0, 1.2, 3.0])
    def test_non_negative_weight_accepted(self, good_weight: float) -> None:
        # weight is a relative influence multiplier, not a probability, so
        # values >1 (e.g. the ethicist's 1.2) are valid.
        assert _councillor(weight=good_weight).weight == good_weight


class TestEvidenceAttachment:
    def test_instantiation(self) -> None:
        e = EvidenceAttachment(gnosis_report_id="r1", summary="s")
        assert e.citations == []

    def test_frozen(self) -> None:
        e = EvidenceAttachment(gnosis_report_id="r1", summary="s")
        with pytest.raises(ValidationError):
            e.summary = "x"  # type: ignore[misc]


class TestCouncilRequest:
    def test_instantiation_with_attachment(self) -> None:
        req = CouncilRequest(
            thread_id="t1",
            user_message="hi",
            strategy=ResolutionStrategy.WEIGHTED,
            councillor_ids=["caspar"],
            context_attachments=[EvidenceAttachment(gnosis_report_id="r1", summary="s")],
        )
        assert req.strategy is ResolutionStrategy.WEIGHTED
        assert req.context_attachments[0].gnosis_report_id == "r1"

    def test_frozen(self) -> None:
        req = CouncilRequest(
            thread_id="t1",
            user_message="hi",
            strategy=ResolutionStrategy.MAJORITY,
            councillor_ids=[],
        )
        with pytest.raises(ValidationError):
            req.user_message = "bye"  # type: ignore[misc]


class TestCouncillorClaim:
    def test_instantiation(self) -> None:
        claim = CouncillorClaim(
            councillor_id="caspar",
            sanitised_content="ok",
            confidence=0.9,
            latency_ms=12.5,
        )
        assert claim.evidence_refs == []

    @pytest.mark.parametrize("bad", [-0.01, 1.01])
    def test_confidence_out_of_range_rejected(self, bad: float) -> None:
        with pytest.raises(ValidationError):
            CouncillorClaim(
                councillor_id="c",
                sanitised_content="x",
                confidence=bad,
                latency_ms=1.0,
            )

    def test_frozen(self) -> None:
        claim = CouncillorClaim(
            councillor_id="c",
            sanitised_content="x",
            confidence=0.5,
            latency_ms=1.0,
        )
        with pytest.raises(ValidationError):
            claim.confidence = 0.1  # type: ignore[misc]


class TestCouncilResolution:
    def test_instantiation(self) -> None:
        res = CouncilResolution(
            council_id="cid",
            strategy_used=ResolutionStrategy.MAJORITY,
            resolved_content="answer",
            dissent_summary=None,
        )
        assert res.evidence_refs == []

    def test_frozen(self) -> None:
        res = CouncilResolution(
            council_id="cid",
            strategy_used=ResolutionStrategy.MAJORITY,
            resolved_content="answer",
            dissent_summary="dissent",
        )
        with pytest.raises(ValidationError):
            res.resolved_content = "x"  # type: ignore[misc]


class TestToneDirective:
    def test_defaults(self) -> None:
        t = ToneDirective(meditation_state=None)
        assert t.pacing_modifier == 1.0
        assert t.style_hint == ""

    def test_frozen(self) -> None:
        t = ToneDirective(meditation_state="calm")
        with pytest.raises(ValidationError):
            t.style_hint = "x"  # type: ignore[misc]


class TestPolicySnapshot:
    def test_instantiation_uses_policy_text(self) -> None:
        snap = PolicySnapshot(
            version="1.0.0",
            policy_text="allow all",
            loaded_at=datetime.now(UTC),
        )
        assert snap.policy_text == "allow all"

    def test_frozen(self) -> None:
        snap = PolicySnapshot(
            version="1.0.0",
            policy_text="allow all",
            loaded_at=datetime.now(UTC),
        )
        with pytest.raises(ValidationError):
            snap.version = "2.0.0"  # type: ignore[misc]
