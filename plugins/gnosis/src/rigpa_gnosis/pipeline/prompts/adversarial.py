"""Adversarial prompt (Slice 4.7 — new; §4.G).

Explicitly instructs the LLM to find the strongest counter-argument to
each top-level claim. The output is a JSON object with a
``critique_notes`` array — one entry per input claim — matching the
:class:`~rigpa_gnosis.pipeline.schemas.CritiqueNote` schema.

Design notes:

* **One call per synthesis.** §4.G caps CRITIQUE at one LLM call per
  research thread; the prompt asks for the full ``critique_notes``
  matrix in a single response.
* **Recommendation vocabulary is frozen.** ``accept`` / ``weaken`` /
  ``reject`` — the model must not invent new values (the CRITIQUE
  node clamps unknown values to ``accept`` and logs a warning).
* **Challenge strength is 0..1.** The model estimates how strong the
  counter-argument is; the CRITIQUE node uses this only for logging
  in Slice 4.7 (Slice 4.9 will use it to weight the humility caveat).
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "ADVERSARIAL_SYSTEM_FRAGMENT",
    "USER_PROMPT_TEMPLATE",
    "format_claim_line",
]


#: The adversarial half of the CRITIQUE system prompt. Concatenated
#: with the reflection fragment by :class:`ResearchCritiqueNode`.
ADVERSARIAL_SYSTEM_FRAGMENT: Final[str] = """\
--- ADVERSARIAL MODE ---

For every claim, find the strongest counter-argument you can. Do not
default to "accept" — the point of this pass is to stress-test the
synthesis before it ships.

Output a single JSON object with this shape (no prose, no code
fences):

{
  "critique_notes": [
    {
      "claim_id": "<claim id>",
      "challenge_strength": <float in [0.0, 1.0]>,
      "counter_argument": "<one paragraph max>",
      "recommendation": "accept" | "weaken" | "reject"
    }
  ],
  "humility_warranted": <true | false>
}

Rules:

1. Include one entry per input claim. Do not skip claims.
2. ``recommendation`` values are frozen: use exactly one of
   ``accept``, ``weaken``, ``reject``. Any other value will be
   discarded.
3. ``reject`` is the strongest signal — use it only when the claim is
   materially unsupported or contradicted by other evidence in the
   research thread.
4. ``humility_warranted`` is a synthesis-level flag. Set it ``true``
   only when the topic sits in a domain of genuine, well-known
   uncertainty (contested empirical claims, thin evidence bases,
   multiple incompatible frameworks). The CRITIQUE node inlines the
   configured humility caveat when this is ``true``.
"""


#: User-message template. The CRITIQUE node fills in the refined query
#: (from :attr:`ResearchScope.refined_query`), the synthesis prose,
#: and the enumerated claim list.
USER_PROMPT_TEMPLATE: Final[str] = """\
Refined research query:
{refined_query}

Synthesis prose:
{synthesis_prose}

Claims under review ({n_claims}):
{claims_block}
"""


def format_claim_line(claim_id: str, text: str, citation_index: int) -> str:
    """Render one claim line for the adversarial user prompt.

    Kept as a top-level helper so tests can assert on the exact wire
    format the LLM sees.
    """
    return f"- id={claim_id} [{citation_index}] {text}"
