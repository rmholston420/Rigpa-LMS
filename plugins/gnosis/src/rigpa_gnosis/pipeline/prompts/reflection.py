"""Reflection prompt (Slice 4.7).

# Provenance:
#   source        rmholston420/uia-research-agent/src/prompts/reflection.py
#   commit        64debd10f2b3cfd7843e38cb38e0c26399d25ec4
#   retrieved_at  2026-07-01T10:20:00Z
#   license       unlicensed (repo has no LICENSE)
#   trust_tier    1 (rmholston420-owned; ADR-033 §trust_tier)
#   modifications distilled to a static SYSTEM_PROMPT + template pair.
#                 The salvage source used a per-thread reflection object;
#                 CRITIQUE runs it once per synthesis (one LLM call), so
#                 we drop the mutable state and keep the pure text.

The reflection prompt asks the model to step back from the synthesis
and identify: (a) claims where the underlying evidence is thin,
(b) alternative framings the synthesis dismisses, (c) domain-knowledge
gaps the synthesis papered over. Its output is the *reflective* half
of CRITIQUE; the *adversarial* half lives in
:mod:`~rigpa_gnosis.pipeline.prompts.adversarial`.

The CRITIQUE node combines both prompts in a single LLM call (one
system message concatenating both, plus a user message with the
synthesis payload). §4.G's call-budget note explicitly caps CRITIQUE
at one LLM call per synthesis (not per claim).
"""

from __future__ import annotations

from typing import Final

__all__ = ["REFLECTION_SYSTEM_FRAGMENT"]


#: The reflection half of the CRITIQUE system prompt. Concatenated with
#: the adversarial fragment by :class:`ResearchCritiqueNode`.
REFLECTION_SYSTEM_FRAGMENT: Final[str] = """\
--- REFLECTION MODE ---

Step back from the synthesis. Read each claim as if you did not
generate it. For every claim ask:

1. Is the cited evidence sufficient to warrant this claim on its own,
   or is the claim leaning on the surrounding prose for plausibility?
2. Which alternative framings does the synthesis quietly dismiss?
   Name at least one for each contested claim.
3. Where is domain-specific expertise thin? Flag claims that require
   specialist knowledge the retrieved sources may not carry.

Reflection is diagnostic, not prescriptive: you do not need to
propose fixes here. The adversarial pass (below) proposes the
recommendation.
"""
