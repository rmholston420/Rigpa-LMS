"""Argument-graph prompt (Slice C.3; Layer 3).

Instructs the LLM to identify directed relationships *among a fixed set
of finalised claims only* — never inventing new claims or referencing
anything outside the enumerated set. The output is a single JSON object
with an ``edges`` array matching the
:class:`~rigpa_gnosis.pipeline.schemas.ClaimEdge` schema.

Design notes:

* **Claims are the closed universe.** The user prompt enumerates every
  claim with its stable ``claim_id``; the model must only emit edges
  whose endpoints appear in that list. The ARGUE node additionally drops
  any dangling edge defensively.
* **Relation vocabulary is frozen.** ``supports`` / ``contradicts`` /
  ``refines`` — the node clamps/drops anything else.
* **Sparse is preferred.** The prompt asks the model to omit weak or
  speculative pairs so the graph surfaces only the load-bearing
  relationships.
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "ARGUMENT_GRAPH_SYSTEM_FRAGMENT",
    "USER_PROMPT_TEMPLATE",
    "format_claim_line",
]


#: System prompt for the ARGUE stage. Concatenated with nothing else —
#: the argument-graph pass is a single self-contained instruction.
ARGUMENT_GRAPH_SYSTEM_FRAGMENT: Final[str] = """\
You are building an ARGUMENT GRAPH over a fixed set of research claims.

You are given a numbered list of claims, each with a stable id. Your job
is to identify DIRECTED relationships *between these claims only*. Do not
invent new claims. Do not reference anything outside the list.

Output a single JSON object with this shape (no prose, no code fences):

{
  "edges": [
    {
      "source_claim_id": "<id of the claim the edge starts from>",
      "target_claim_id": "<id of the claim the edge points to>",
      "relation": "supports" | "contradicts" | "refines",
      "rationale": "<one short sentence, or null>"
    }
  ]
}

Relation meanings:

* "supports"    — the source claim provides evidence FOR the target.
* "contradicts" — the source claim opposes / is incompatible with the
                  target.
* "refines"     — the source claim narrows, qualifies, or adds nuance to
                  the target without opposing it.

Rules:

1. Both ``source_claim_id`` and ``target_claim_id`` MUST be ids from the
   provided list. Never emit an edge to an id that is not listed.
2. ``relation`` values are frozen: use exactly one of ``supports``,
   ``contradicts``, ``refines``. Any other value will be discarded.
3. Prefer SPARSE output. Only emit an edge when the relationship is
   clear and load-bearing. Omit weak, speculative, or trivial pairs.
   Returning an empty ``edges`` list is acceptable when no strong
   relationships exist.
4. Do not create self-edges (source and target must differ).
"""


#: User-message template. The ARGUE node fills in the enumerated claim
#: list.
USER_PROMPT_TEMPLATE: Final[str] = """\
Claims ({n_claims}):
{claims_block}

Identify the directed relationships among the claims above.
"""


def format_claim_line(claim_id: str, text: str) -> str:
    """Render one claim line for the argument-graph user prompt.

    Kept as a top-level helper so tests can assert on the exact wire
    format the LLM sees.
    """
    return f"- id={claim_id} {text}"
