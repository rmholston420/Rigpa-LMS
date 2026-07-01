"""LOGOSQueryService — Slice 4.3 stub (real service lands in Slice 4.9).

The Gnosis research pipeline expects a small vocabulary of axiom lookups
(``research.scope_discipline``, later ``research.search_discipline``, etc.)
that the SCOPE stage inlines into its LLM system prompt to keep threads
anchored to policy. The real service (Slice 4.9) reads from the LOGOS
knowledge graph and enforces provenance; Slice 4.3 returns the string
constants defined in :mod:`rigpa.protocols.axioms.research` verbatim.

The class-based shape mirrors the eventual service so the SCOPE-node
call site can stay untouched when Slice 4.9 swaps the implementation.
"""

from __future__ import annotations

from rigpa.protocols.axioms.research import AXIOMS

__all__ = ["LOGOSQueryService", "UnknownAxiomError"]


class UnknownAxiomError(KeyError):
    """Raised when ``query_axiom`` receives a key not in the axiom registry.

    Distinct from a bare :class:`KeyError` so pipeline nodes can catch it
    without accidentally swallowing dict misuse elsewhere.
    """


class LOGOSQueryService:
    """Slice 4.3 stub for the real LOGOS query service (Slice 4.9).

    Only ``query_axiom`` is implemented. Additional lookup methods
    (concepts, principles, etc.) will be added when their consumers land.
    """

    def query_axiom(self, key: str) -> str:
        """Return the canonical axiom text for ``key``.

        Args:
            key: Dotted axiom identifier (e.g. ``research.scope_discipline``).

        Raises:
            UnknownAxiomError: if ``key`` is not registered.

        TODO(slice-4.9): swap this in-memory lookup for the LOGOS-graph
        backed service with full provenance and audit logging.
        """
        try:
            return AXIOMS[key]
        except KeyError as exc:
            raise UnknownAxiomError(
                f"Unknown axiom key: {key!r}. Register in "
                f"rigpa.protocols.axioms.research.AXIOMS."
            ) from exc
