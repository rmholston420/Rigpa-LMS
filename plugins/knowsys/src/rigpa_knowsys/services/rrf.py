"""Reciprocal Rank Fusion (RRF) — combine dense + sparse ranked lists.

Slice 2.5 §4 line 342 formula::

    score(doc) = sum over ranked-lists L of  1 / (rank_L(doc) + k)

Where ``k`` is a smoothing constant (Cormack, Clarke, Buettcher 2009
suggested 60; kept as :data:`RRF_K_DEFAULT`). Ranks are 1-based: the
first document in a list contributes ``1 / (1 + k)``, the second
``1 / (2 + k)``, and so on. Documents missing from a list simply do
not contribute a term from that list — their score reflects only the
lists they *did* appear in.

Two design choices worth naming:

1. **Tie-break is deterministic.** The final ordering is
   ``(-score, first-list-appearance-rank, note_id)``. Given identical
   inputs (Python dict insertion order is preserved), tests can pin
   an exact output order without depending on ``sorted``'s stability.

2. **Empty-list tolerant.** Either input may be empty; the union of
   docs still fuses correctly. The chaos test
   ``test_search_returns_degraded_results_when_embeddings_missing``
   (Phase 2 §7) relies on RRF collapsing to the sparse list when the
   dense list is empty.

The module is intentionally pure: no DB, no async, no logging. It
takes two lists of ``note_id`` (or any hashable identifier) and
returns a fused ranked list of the same type. Retrieval-service code
that needs richer per-doc metadata (title, snippet, source score)
merges the RRF output against the original candidate rows.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

#: Smoothing constant from Cormack et al. 2009. Slice 2.5 §4 line 342 pins
#: this to 60. Exposed so callers may vary it in benchmarks / A/B tests.
RRF_K_DEFAULT: int = 60


@dataclass(frozen=True, slots=True)
class RankedItem[IdT]:
    """Result of an RRF fusion: an identifier with its fused score."""

    identifier: IdT
    score: float


def reciprocal_rank_fusion[IdT](
    ranked_lists: Sequence[Sequence[IdT]],
    *,
    k: int = RRF_K_DEFAULT,
) -> list[RankedItem[IdT]]:
    """Fuse ``ranked_lists`` into a single ranked list by RRF.

    Args:
        ranked_lists: One or more ranked lists of identifiers. Ranks
            are inferred from list position (0-th element has rank 1).
        k: Smoothing constant. Higher ``k`` softens the difference
            between top-ranked and mid-ranked items. Must be ``>= 1``
            (validated to prevent divide-by-zero for the first item).

    Returns:
        List of :class:`RankedItem` in descending fused-score order.
        The union of identifiers across all input lists is returned;
        no truncation is performed here (callers pick ``top_k``).

    Raises:
        ValueError: If ``k < 1``.
    """
    if k < 1:
        raise ValueError(f"RRF k must be >= 1 (got {k})")

    # Aggregated fused scores keyed by identifier. Python dict preserves
    # insertion order, which is used below as the deterministic tie-break.
    scores: dict[IdT, float] = {}
    first_seen_rank: dict[IdT, int] = {}

    for ranked in ranked_lists:
        for zero_based_rank, identifier in enumerate(ranked):
            one_based_rank = zero_based_rank + 1
            contribution = 1.0 / (one_based_rank + k)
            scores[identifier] = scores.get(identifier, 0.0) + contribution
            # Track the *earliest* rank at which each id was seen across
            # any list; used as a stable secondary key for ties.
            if identifier not in first_seen_rank:
                first_seen_rank[identifier] = one_based_rank

    # Deterministic sort: highest score first, then earliest first-seen
    # rank, then identifier repr (last-resort stable key for exotic id
    # types where the previous two keys are still tied).
    ordered = sorted(
        scores.items(),
        key=lambda pair: (-pair[1], first_seen_rank[pair[0]], repr(pair[0])),
    )
    return [RankedItem(identifier=ident, score=score) for ident, score in ordered]


__all__ = [
    "RRF_K_DEFAULT",
    "RankedItem",
    "reciprocal_rank_fusion",
]
