"""Research-pipeline axioms (LOGOS keys under ``research.*``).

Slice 4.3 defines a single axiom (``research.scope_discipline``) consumed by
the SCOPE stage prompt. Later Phase 4 slices add axioms as their stages
land (``research.search_discipline``, ``research.validation_discipline``,
etc.). The ``LOGOSQueryService`` stub in
:mod:`rigpa_gnosis.services.logos_query` returns the string constants
defined here verbatim; the real service (Slice 4.9) will load them from
the LOGOS knowledge graph and enforce provenance.

The strings themselves are intentionally short and imperative — they are
inlined into LLM system prompts and long text bloats the token budget.
"""

from __future__ import annotations

__all__ = ["AXIOMS", "SCOPE_DISCIPLINE"]


#: Scoping-discipline axiom text. Read by the SCOPE stage's system prompt
#: so a research thread stays anchored to its charter.
SCOPE_DISCIPLINE: str = (
    "Scope discipline: keep the refined query specific, bounded, and "
    "answerable. Produce 2-6 focused sub-questions that partition the "
    "problem cleanly. Prefer narrow, verifiable claims over sweeping "
    "generalities. Declare an epistemic budget (LLM-call cap) and a "
    "wall-clock budget aligned with the query's difficulty."
)


#: Registry of axiom-key → axiom-text for LOGOSQueryService's stub lookup.
#: Slice 4.9 replaces this with a graph-backed loader.
AXIOMS: dict[str, str] = {
    "research.scope_discipline": SCOPE_DISCIPLINE,
}
