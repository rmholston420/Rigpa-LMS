"""Unit tests for the pure council resolution strategies (Slice 5.4)."""

from __future__ import annotations

import pytest
from rigpa_magi.resolution import _normalise, resolve
from rigpa_magi.schemas import (
    CouncillorClaim,
    CouncilResolution,
    MagiCouncillor,
    ResolutionStrategy,
)

# Seed roster order (seeds/default_councillors.yaml): Caspar, Balthasar, Melchior.
ROSTER: list[MagiCouncillor] = [
    MagiCouncillor(
        id="caspar",
        model="ollama/llama3.2:3b",
        system_prompt="You are Caspar.",
        weight=1.0,
        role="caspar",
    ),
    MagiCouncillor(
        id="balthasar",
        model="ollama/llama3.2:3b",
        system_prompt="You are Balthasar.",
        weight=1.2,
        role="balthasar",
    ),
    MagiCouncillor(
        id="melchior",
        model="ollama/llama3.2:3b",
        system_prompt="You are Melchior.",
        weight=1.0,
        role="melchior",
    ),
]

ALL_STRATEGIES = list(ResolutionStrategy)


def _roster(*, extra: list[MagiCouncillor] | None = None) -> list[MagiCouncillor]:
    return [*ROSTER, *(extra or [])]


def _claim(
    councillor_id: str,
    content: str,
    confidence: float = 0.8,
    *,
    evidence: list[str] | None = None,
    latency_ms: float = 10.0,
) -> CouncillorClaim:
    return CouncillorClaim(
        councillor_id=councillor_id,
        sanitised_content=content,
        confidence=confidence,
        evidence_refs=evidence or [],
        latency_ms=latency_ms,
    )


def _resolve(
    strategy: ResolutionStrategy,
    claims: list[CouncillorClaim],
    roster: list[MagiCouncillor] | None = None,
    *,
    threshold: float = 0.75,
    council_id: str = "council-1",
) -> CouncilResolution:
    return resolve(
        strategy,
        claims,
        roster if roster is not None else _roster(),
        council_id=council_id,
        high_confidence_threshold=threshold,
    )


# --------------------------------------------------------------------------- #
# _normalise helper
# --------------------------------------------------------------------------- #
class TestNormalise:
    def test_trims_casefolds_and_collapses_whitespace(self) -> None:
        assert _normalise("  Hello   WORLD \n") == "hello world"

    def test_equal_after_normalisation(self) -> None:
        assert _normalise("Yes.") == _normalise("  yes.  ")

    def test_distinct_content_stays_distinct(self) -> None:
        assert _normalise("yes") != _normalise("no")


# --------------------------------------------------------------------------- #
# UNANIMOUS
# --------------------------------------------------------------------------- #
class TestUnanimous:
    def test_happy_path_all_agree(self) -> None:
        claims = [
            _claim("caspar", "Proceed"),
            _claim("balthasar", "  proceed  "),
            _claim("melchior", "PROCEED"),
        ]
        res = _resolve(ResolutionStrategy.UNANIMOUS, claims)
        assert res.resolved_content == "Proceed"
        assert res.dissent_summary is None
        assert res.strategy_used is ResolutionStrategy.UNANIMOUS

    def test_dissent_path_names_divergent(self) -> None:
        claims = [
            _claim("caspar", "yes", 0.6),
            _claim("balthasar", "no", 0.9),
            _claim("melchior", "yes", 0.5),
        ]
        res = _resolve(ResolutionStrategy.UNANIMOUS, claims)
        # highest confidence wins the content when not unanimous
        assert res.resolved_content == "no"
        assert res.dissent_summary is not None
        assert "caspar" in res.dissent_summary
        assert "melchior" in res.dissent_summary
        assert "balthasar" not in res.dissent_summary

    def test_evidence_is_winning_group_union(self) -> None:
        claims = [
            _claim("caspar", "go", evidence=["a", "b"]),
            _claim("balthasar", "go", evidence=["b", "c"]),
            _claim("melchior", "go", evidence=["a"]),
        ]
        res = _resolve(ResolutionStrategy.UNANIMOUS, claims)
        assert res.evidence_refs == ["a", "b", "c"]


# --------------------------------------------------------------------------- #
# MAJORITY
# --------------------------------------------------------------------------- #
class TestMajority:
    def test_happy_path_clear_majority(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
            _claim("melchior", "no"),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.resolved_content == "yes"
        assert res.dissent_summary is not None
        assert "melchior" in res.dissent_summary

    def test_all_agree_no_dissent(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
            _claim("melchior", "yes"),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.dissent_summary is None

    def test_evidence_only_from_winning_group(self) -> None:
        claims = [
            _claim("caspar", "yes", evidence=["w1"]),
            _claim("balthasar", "yes", evidence=["w2"]),
            _claim("melchior", "no", evidence=["loser"]),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.evidence_refs == ["w1", "w2"]
        assert "loser" not in res.evidence_refs


# --------------------------------------------------------------------------- #
# WEIGHTED
# --------------------------------------------------------------------------- #
class TestWeighted:
    def test_happy_path_weighted_score_wins(self) -> None:
        # balthasar weight 1.2 tips a single-vote group over a two-vote group.
        claims = [
            _claim("caspar", "yes", 0.4),
            _claim("melchior", "yes", 0.4),
            _claim("balthasar", "no", 0.9),
        ]
        # yes score = 1.0*0.4 + 1.0*0.4 = 0.8; no score = 1.2*0.9 = 1.08
        res = _resolve(ResolutionStrategy.WEIGHTED, claims)
        assert res.resolved_content == "no"
        assert res.dissent_summary is not None
        assert "caspar" in res.dissent_summary
        assert "melchior" in res.dissent_summary

    def test_dissent_lists_weights(self) -> None:
        claims = [
            _claim("caspar", "yes", 0.9),
            _claim("balthasar", "yes", 0.9),
            _claim("melchior", "no", 0.9),
        ]
        res = _resolve(ResolutionStrategy.WEIGHTED, claims)
        assert res.dissent_summary is not None
        assert "melchior" in res.dissent_summary
        assert "1.0" in res.dissent_summary

    def test_all_agree_no_dissent(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
        ]
        res = _resolve(ResolutionStrategy.WEIGHTED, claims)
        assert res.dissent_summary is None

    def test_zero_weight_contributes_nothing(self) -> None:
        roster = [
            MagiCouncillor(
                id="caspar",
                model="m",
                system_prompt="p",
                weight=0.0,
                role="caspar",
            ),
            ROSTER[1],
            ROSTER[2],
        ]
        # caspar weight 0 → "yes" group scores 0 despite high confidence.
        claims = [
            _claim("caspar", "yes", 1.0),
            _claim("balthasar", "no", 0.5),
        ]
        res = _resolve(ResolutionStrategy.WEIGHTED, claims, roster)
        assert res.resolved_content == "no"


# --------------------------------------------------------------------------- #
# FIRST_HIGH_CONFIDENCE
# --------------------------------------------------------------------------- #
class TestFirstHighConfidence:
    def test_happy_path_first_in_roster_order(self) -> None:
        claims = [
            _claim("melchior", "m", 0.99),
            _claim("caspar", "c", 0.8),
            _claim("balthasar", "b", 0.9),
        ]
        # roster order: caspar first among those >= 0.75.
        res = _resolve(ResolutionStrategy.FIRST_HIGH_CONFIDENCE, claims)
        assert res.resolved_content == "c"
        assert res.dissent_summary is None

    def test_boundary_confidence_exactly_threshold_qualifies(self) -> None:
        claims = [
            _claim("caspar", "c", 0.75),
            _claim("balthasar", "b", 0.99),
        ]
        res = _resolve(ResolutionStrategy.FIRST_HIGH_CONFIDENCE, claims, threshold=0.75)
        assert res.resolved_content == "c"

    def test_degrade_to_max_confidence_when_none_qualify(self) -> None:
        claims = [
            _claim("caspar", "c", 0.5),
            _claim("balthasar", "b", 0.6),
            _claim("melchior", "m", 0.4),
        ]
        res = _resolve(ResolutionStrategy.FIRST_HIGH_CONFIDENCE, claims, threshold=0.75)
        assert res.resolved_content == "b"
        assert res.dissent_summary is not None
        assert "threshold" in res.dissent_summary

    def test_zero_weight_councillor_can_still_win(self) -> None:
        roster = [
            MagiCouncillor(id="caspar", model="m", system_prompt="p", weight=0.0, role="caspar"),
            ROSTER[1],
        ]
        claims = [
            _claim("caspar", "c", 0.9),
            _claim("balthasar", "b", 0.99),
        ]
        res = _resolve(ResolutionStrategy.FIRST_HIGH_CONFIDENCE, claims, roster)
        assert res.resolved_content == "c"


# --------------------------------------------------------------------------- #
# ARBITER (degrades to majority, keeps strategy_used == ARBITER)
# --------------------------------------------------------------------------- #
class TestArbiter:
    def test_degrades_to_majority_behaviour(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
            _claim("melchior", "no"),
        ]
        res = _resolve(ResolutionStrategy.ARBITER, claims)
        assert res.resolved_content == "yes"

    def test_strategy_used_stays_arbiter(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "no"),
        ]
        res = _resolve(ResolutionStrategy.ARBITER, claims)
        assert res.strategy_used is ResolutionStrategy.ARBITER

    def test_dissent_notes_degrade(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
            _claim("melchior", "no"),
        ]
        res = _resolve(ResolutionStrategy.ARBITER, claims)
        assert res.dissent_summary is not None
        assert "no arbiter seated" in res.dissent_summary
        assert "melchior" in res.dissent_summary

    def test_degrade_note_present_even_without_dissent(self) -> None:
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
        ]
        res = _resolve(ResolutionStrategy.ARBITER, claims)
        assert res.dissent_summary == "no arbiter seated; degraded to majority"


# --------------------------------------------------------------------------- #
# Tie-break cascade
# --------------------------------------------------------------------------- #
class TestTieBreaks:
    def test_count_tie_broken_by_summed_confidence(self) -> None:
        # Two singleton groups (count tie); higher summed confidence wins.
        claims = [
            _claim("caspar", "yes", 0.6),
            _claim("balthasar", "no", 0.9),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.resolved_content == "no"

    def test_confidence_tie_broken_by_roster_order(self) -> None:
        # Count tie AND summed-confidence tie → roster order decides (caspar<balthasar).
        claims = [
            _claim("caspar", "yes", 0.7),
            _claim("balthasar", "no", 0.7),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.resolved_content == "yes"

    def test_weighted_score_tie_broken_by_roster_order(self) -> None:
        # Equal weighted scores (1.0*0.5 each) → roster order (caspar) wins.
        roster = [ROSTER[0], ROSTER[2]]  # caspar, melchior both weight 1.0
        claims = [
            _claim("caspar", "yes", 0.5),
            _claim("melchior", "no", 0.5),
        ]
        res = _resolve(ResolutionStrategy.WEIGHTED, claims, roster)
        assert res.resolved_content == "yes"


# --------------------------------------------------------------------------- #
# Edge cases / contract violations
# --------------------------------------------------------------------------- #
class TestEdgeCases:
    @pytest.mark.parametrize("strategy", ALL_STRATEGIES)
    def test_single_claim_returned_as_is(self, strategy: ResolutionStrategy) -> None:
        claims = [_claim("caspar", "solo", 0.1, evidence=["e1"])]
        res = _resolve(strategy, claims)
        assert res.resolved_content == "solo"
        assert res.dissent_summary is None
        assert res.evidence_refs == ["e1"]
        assert res.strategy_used is strategy

    def test_empty_claims_raises(self) -> None:
        with pytest.raises(ValueError, match="empty claims"):
            _resolve(ResolutionStrategy.MAJORITY, [])

    def test_empty_roster_with_claims_raises(self) -> None:
        with pytest.raises(ValueError, match="empty roster"):
            resolve(
                ResolutionStrategy.MAJORITY,
                [_claim("caspar", "x")],
                [],
                council_id="c",
                high_confidence_threshold=0.75,
            )

    def test_off_roster_claim_raises(self) -> None:
        claims = [_claim("caspar", "x"), _claim("stranger", "y")]
        with pytest.raises(ValueError, match="off-roster"):
            _resolve(ResolutionStrategy.MAJORITY, claims)

    def test_duplicate_councillor_id_raises(self) -> None:
        claims = [_claim("caspar", "x"), _claim("caspar", "y")]
        with pytest.raises(ValueError, match="duplicate"):
            _resolve(ResolutionStrategy.MAJORITY, claims)

    def test_zero_weight_still_counts_for_majority(self) -> None:
        roster = [
            MagiCouncillor(id="caspar", model="m", system_prompt="p", weight=0.0, role="caspar"),
            ROSTER[1],
            ROSTER[2],
        ]
        claims = [
            _claim("caspar", "yes"),
            _claim("balthasar", "yes"),
            _claim("melchior", "no"),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims, roster)
        assert res.resolved_content == "yes"

    def test_council_id_is_passed_through(self) -> None:
        res = _resolve(
            ResolutionStrategy.MAJORITY,
            [_claim("caspar", "x"), _claim("balthasar", "x")],
            council_id="custom-id",
        )
        assert res.council_id == "custom-id"


# --------------------------------------------------------------------------- #
# Determinism + shared invariants
# --------------------------------------------------------------------------- #
class TestDeterminism:
    def test_same_input_yields_equal_resolution(self) -> None:
        claims = [
            _claim("caspar", "yes", 0.7, evidence=["a"]),
            _claim("balthasar", "no", 0.7, evidence=["b"]),
            _claim("melchior", "yes", 0.7),
        ]
        first = _resolve(ResolutionStrategy.WEIGHTED, claims)
        second = _resolve(ResolutionStrategy.WEIGHTED, claims)
        assert first == second

    @pytest.mark.parametrize("strategy", ALL_STRATEGIES)
    def test_shared_invariants(self, strategy: ResolutionStrategy) -> None:
        claims = [
            _claim("caspar", "yes", 0.8, evidence=["a"]),
            _claim("balthasar", "no", 0.6, evidence=["b"]),
            _claim("melchior", "yes", 0.9),
        ]
        res = _resolve(strategy, claims)
        assert res.resolved_content != ""
        assert res.strategy_used is strategy
        assert res.council_id == "council-1"
        # frozen / immutable
        with pytest.raises(Exception):  # noqa: B017, PT011
            res.resolved_content = "mutated"  # type: ignore[misc]

    def test_evidence_dedup_preserves_first_seen_order(self) -> None:
        claims = [
            _claim("caspar", "yes", evidence=["x", "y"]),
            _claim("balthasar", "yes", evidence=["y", "z", "x"]),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.evidence_refs == ["x", "y", "z"]

    @pytest.mark.parametrize("strategy", [ResolutionStrategy.MAJORITY, ResolutionStrategy.WEIGHTED])
    def test_reorder_invariant_for_agreeing_group(self, strategy: ResolutionStrategy) -> None:
        # caspar and balthasar agree on normalised content but differ in
        # original casing and evidence order; melchior dissents. Resolving the
        # same claims in reversed arrival order must yield an identical
        # resolution — content, evidence order and dissent are all a pure
        # function of roster order, not input order.
        claims = [
            _claim("caspar", "Yes", 0.8, evidence=["x", "y"]),
            _claim("balthasar", "yes", 0.8, evidence=["y", "z"]),
            _claim("melchior", "no", 0.8, evidence=["w"]),
        ]
        forward = _resolve(strategy, claims)
        reverse = _resolve(strategy, list(reversed(claims)))
        assert forward == reverse

    def test_within_group_representative_is_roster_first(self) -> None:
        # Winning "yes" group = {caspar (roster 0), balthasar (roster 1)} whose
        # originals diverge ("Yes" vs "yes"). The roster-first councillor's
        # original casing wins, and the evidence union is in roster order —
        # regardless of the arrival order of the claims.
        claims = [
            _claim("balthasar", "yes", 0.8, evidence=["y", "z"]),
            _claim("caspar", "Yes", 0.8, evidence=["x", "y"]),
            _claim("melchior", "no", 0.8, evidence=["w"]),
        ]
        res = _resolve(ResolutionStrategy.MAJORITY, claims)
        assert res.resolved_content == "Yes"
        assert res.evidence_refs == ["x", "y", "z"]
