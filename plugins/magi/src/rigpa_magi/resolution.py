"""Pure council resolution strategies for the Magi council (Slice 5.4).

Reconciles a list of :class:`~rigpa_magi.schemas.CouncillorClaim` objects into
a single :class:`~rigpa_magi.schemas.CouncilResolution` under one of the five
:class:`~rigpa_magi.schemas.ResolutionStrategy` members. The logic is pure,
deterministic and synchronous: no LLM calls, no async, no I/O, no events, no
persistence, and no imports from other plugins (ADR: events-only cross-plugin
coupling). The council orchestrator (Slice 5.5) fans out to councillors and
then calls :func:`resolve` with the collected claims.

Design decisions carried from the Slice 5.4 plan:

* **Q1 — normalised exact match.** Content is grouped/compared after
  :func:`_normalise` (trim, casefold, collapse internal whitespace). No
  semantic matching.
* **Q2 — contract violations raise.** An empty ``claims`` list, an empty
  ``roster`` while claims exist, a claim whose ``councillor_id`` is not in
  ``roster``, or two claims from the same councillor all raise
  :class:`ValueError`. In Slice 5.5 the orchestrator builds the claim and
  roster lists together (one claim per seated councillor), so these are
  programming errors, not runtime conditions.
* **Q3 — winning-group evidence union.** A resolution's ``evidence_refs`` is
  the ordered, de-duplicated union of the winning group's claims only.

:func:`resolve` reorders the claims into roster order up front (one claim per
councillor is enforced, so this is a total order), and every downstream step —
group selection, the within-group representative content, and the evidence-ref
union — reads that roster-ordered list. The resolution is therefore a pure
function of the claim *set*: any permutation of the same claims yields an
identical :class:`~rigpa_magi.schemas.CouncilResolution`, independent of the
order in which the orchestrator collected them. The tie-break cascade between
content groups is likewise a total order: (1) the strategy's primary metric,
then (2) summed confidence of the tied group (higher wins), then (3) roster
order — the index in ``roster`` of the group's first councillor (lower wins).
"""

from __future__ import annotations

from rigpa_magi.schemas import (
    CouncillorClaim,
    CouncilResolution,
    MagiCouncillor,
    ResolutionStrategy,
)


def _normalise(content: str) -> str:
    """Return ``content`` trimmed, casefolded, with internal whitespace collapsed.

    This is the sole content-equality key used for grouping across every
    strategy (Q1: normalised exact match, no semantic matching).
    """
    return " ".join(content.strip().casefold().split())


def _dedup_evidence(claims: list[CouncillorClaim]) -> list[str]:
    """Return the first-seen-ordered, de-duplicated union of evidence refs."""
    seen: dict[str, None] = {}
    for claim in claims:
        for ref in claim.evidence_refs:
            if ref not in seen:
                seen[ref] = None
    return list(seen)


def _validate(claims: list[CouncillorClaim], roster: list[MagiCouncillor]) -> dict[str, int]:
    """Validate the inputs and return a councillor-id → roster-index map.

    Raises :class:`ValueError` on any contract violation (Q2): empty claims,
    empty roster while claims exist, a claim referencing an off-roster
    councillor, or two claims from the same councillor. The orchestrator
    (Slice 5.5) fans out one claim per seated councillor, so a duplicate
    ``councillor_id`` is a programming error, not a runtime condition — and
    forbidding it keeps the roster-order tie-break a total order.
    """
    if not claims:
        raise ValueError("cannot resolve an empty claims list")
    if not roster:
        raise ValueError("cannot resolve with an empty roster while claims exist")
    roster_index = {councillor.id: i for i, councillor in enumerate(roster)}
    seen: set[str] = set()
    for claim in claims:
        if claim.councillor_id not in roster_index:
            raise ValueError(f"claim references off-roster councillor {claim.councillor_id!r}")
        if claim.councillor_id in seen:
            raise ValueError(f"duplicate claim from councillor {claim.councillor_id!r}")
        seen.add(claim.councillor_id)
    return roster_index


def _group_by_content(
    claims: list[CouncillorClaim],
) -> dict[str, list[CouncillorClaim]]:
    """Group claims by normalised content, preserving first-seen key order."""
    groups: dict[str, list[CouncillorClaim]] = {}
    for claim in claims:
        groups.setdefault(_normalise(claim.sanitised_content), []).append(claim)
    return groups


def _first_roster_index(group: list[CouncillorClaim], roster_index: dict[str, int]) -> int:
    """Return the lowest roster index among a group's councillors."""
    return min(roster_index[claim.councillor_id] for claim in group)


def _summed_confidence(group: list[CouncillorClaim]) -> float:
    """Return the summed confidence of a group's claims."""
    return sum(claim.confidence for claim in group)


def _dissent_councillors(
    winning: list[CouncillorClaim],
    claims: list[CouncillorClaim],
) -> list[CouncillorClaim]:
    """Return claims (in roster-fanned order) that fall outside the winner."""
    winning_ids = {claim.councillor_id for claim in winning}
    return [claim for claim in claims if claim.councillor_id not in winning_ids]


def _single_claim_resolution(
    claim: CouncillorClaim, strategy: ResolutionStrategy, council_id: str
) -> CouncilResolution:
    """Return the trivial resolution for a lone claim (no dissent possible)."""
    return CouncilResolution(
        council_id=council_id,
        strategy_used=strategy,
        resolved_content=claim.sanitised_content,
        dissent_summary=None,
        evidence_refs=list(claim.evidence_refs),
    )


def _highest_confidence_claim(
    claims: list[CouncillorClaim], roster_index: dict[str, int]
) -> CouncillorClaim:
    """Return the max-confidence claim, breaking ties by roster order."""
    return min(claims, key=lambda c: (-c.confidence, roster_index[c.councillor_id]))


def _resolve_unanimous(
    claims: list[CouncillorClaim],
    roster_index: dict[str, int],
    council_id: str,
) -> CouncilResolution:
    """UNANIMOUS: require every claim to share one normalised content."""
    groups = _group_by_content(claims)
    if len(groups) == 1:
        winning = next(iter(groups.values()))
        return CouncilResolution(
            council_id=council_id,
            strategy_used=ResolutionStrategy.UNANIMOUS,
            resolved_content=winning[0].sanitised_content,
            dissent_summary=None,
            evidence_refs=_dedup_evidence(winning),
        )
    top = _highest_confidence_claim(claims, roster_index)
    diverged = _dissent_councillors([top], claims)
    names = ", ".join(claim.councillor_id for claim in diverged)
    return CouncilResolution(
        council_id=council_id,
        strategy_used=ResolutionStrategy.UNANIMOUS,
        resolved_content=top.sanitised_content,
        dissent_summary=f"not unanimous; diverging councillors: {names}",
        evidence_refs=list(top.evidence_refs),
    )


def _resolve_majority(
    claims: list[CouncillorClaim],
    roster_index: dict[str, int],
    council_id: str,
    strategy_used: ResolutionStrategy,
    dissent_prefix: str = "",
) -> CouncilResolution:
    """MAJORITY: largest group wins; used directly and by degraded ARBITER."""
    groups = _group_by_content(claims)
    winning = min(
        groups.values(),
        key=lambda g: (-len(g), -_summed_confidence(g), _first_roster_index(g, roster_index)),
    )
    outside = _dissent_councillors(winning, claims)
    dissent = _format_dissent_names(outside, dissent_prefix)
    return CouncilResolution(
        council_id=council_id,
        strategy_used=strategy_used,
        resolved_content=winning[0].sanitised_content,
        dissent_summary=dissent,
        evidence_refs=_dedup_evidence(winning),
    )


def _resolve_weighted(
    claims: list[CouncillorClaim],
    roster: list[MagiCouncillor],
    roster_index: dict[str, int],
    council_id: str,
) -> CouncilResolution:
    """WEIGHTED: group score = Σ (councillor weight × claim confidence)."""
    weight_of = {councillor.id: councillor.weight for councillor in roster}
    groups = _group_by_content(claims)

    def score(group: list[CouncillorClaim]) -> float:
        return sum(weight_of[c.councillor_id] * c.confidence for c in group)

    winning = min(
        groups.values(),
        key=lambda g: (-score(g), -_summed_confidence(g), _first_roster_index(g, roster_index)),
    )
    outside = _dissent_councillors(winning, claims)
    if outside:
        parts = ", ".join(
            f"{claim.councillor_id} (weight {weight_of[claim.councillor_id]})" for claim in outside
        )
        dissent: str | None = f"outside winning group: {parts}"
    else:
        dissent = None
    return CouncilResolution(
        council_id=council_id,
        strategy_used=ResolutionStrategy.WEIGHTED,
        resolved_content=winning[0].sanitised_content,
        dissent_summary=dissent,
        evidence_refs=_dedup_evidence(winning),
    )


def _resolve_first_high_confidence(
    claims: list[CouncillorClaim],
    roster: list[MagiCouncillor],
    roster_index: dict[str, int],
    council_id: str,
    high_confidence_threshold: float,
) -> CouncilResolution:
    """FIRST_HIGH_CONFIDENCE: first claim in roster order that clears the bar."""
    ordered = sorted(claims, key=lambda c: roster_index[c.councillor_id])
    for claim in ordered:
        if claim.confidence >= high_confidence_threshold:
            return CouncilResolution(
                council_id=council_id,
                strategy_used=ResolutionStrategy.FIRST_HIGH_CONFIDENCE,
                resolved_content=claim.sanitised_content,
                dissent_summary=None,
                evidence_refs=list(claim.evidence_refs),
            )
    fallback = _highest_confidence_claim(claims, roster_index)
    return CouncilResolution(
        council_id=council_id,
        strategy_used=ResolutionStrategy.FIRST_HIGH_CONFIDENCE,
        resolved_content=fallback.sanitised_content,
        dissent_summary=(
            f"no claim met the {high_confidence_threshold} confidence threshold; "
            f"degraded to highest-confidence claim ({fallback.councillor_id})"
        ),
        evidence_refs=list(fallback.evidence_refs),
    )


def _resolve_arbiter(
    claims: list[CouncillorClaim],
    roster_index: dict[str, int],
    council_id: str,
) -> CouncilResolution:
    """ARBITER: no arbiter seated in the seed roster, so degrade to MAJORITY.

    ``strategy_used`` stays :attr:`ResolutionStrategy.ARBITER` to record the
    honest requested intent, and the degrade note is appended to the dissent.
    """
    return _resolve_majority(
        claims,
        roster_index,
        council_id,
        strategy_used=ResolutionStrategy.ARBITER,
        dissent_prefix="no arbiter seated; degraded to majority",
    )


def _format_dissent_names(outside: list[CouncillorClaim], prefix: str) -> str | None:
    """Join dissenting councillor ids, optionally behind a degrade prefix."""
    if outside:
        names = ", ".join(claim.councillor_id for claim in outside)
        body = f"outside winning group: {names}"
        return f"{prefix}; {body}" if prefix else body
    return prefix or None


def resolve(
    strategy: ResolutionStrategy,
    claims: list[CouncillorClaim],
    roster: list[MagiCouncillor],
    *,
    council_id: str,
    high_confidence_threshold: float,
) -> CouncilResolution:
    """Reconcile ``claims`` into one :class:`CouncilResolution` under ``strategy``.

    :param strategy: The requested reconciliation strategy. The returned
        resolution's ``strategy_used`` always equals this value, including
        ``ARBITER`` even when it degrades to majority logic.
    :param claims: The councillors' sanitised claims. Must be non-empty.
    :param roster: The seated councillors, in roster order (used for weights
        and tie-breaks). Must be non-empty and cover every claim's
        ``councillor_id``.
    :param council_id: The id stamped onto the resolution (caller-controlled
        so the Slice 5.5 orchestrator owns it).
    :param high_confidence_threshold: The ``>=`` bar for
        ``FIRST_HIGH_CONFIDENCE`` (a value exactly at the threshold qualifies).
    :raises ValueError: On any contract violation (empty claims, empty roster
        while claims exist, an off-roster claim, or two claims from the same
        councillor).
    """
    roster_index = _validate(claims, roster)
    # Reorder claims into roster order once, up front, so every downstream
    # step — group selection, the within-group representative content, and the
    # evidence-ref union — is a pure function of roster order rather than the
    # caller's arrival order. ``sorted`` is stable, so the resolution is now
    # identical for any input permutation of the same claims.
    claims = sorted(claims, key=lambda c: roster_index[c.councillor_id])

    if len(claims) == 1:
        return _single_claim_resolution(claims[0], strategy, council_id)

    if strategy is ResolutionStrategy.UNANIMOUS:
        return _resolve_unanimous(claims, roster_index, council_id)
    if strategy is ResolutionStrategy.MAJORITY:
        return _resolve_majority(claims, roster_index, council_id, ResolutionStrategy.MAJORITY)
    if strategy is ResolutionStrategy.WEIGHTED:
        return _resolve_weighted(claims, roster, roster_index, council_id)
    if strategy is ResolutionStrategy.FIRST_HIGH_CONFIDENCE:
        return _resolve_first_high_confidence(
            claims, roster, roster_index, council_id, high_confidence_threshold
        )
    return _resolve_arbiter(claims, roster_index, council_id)
