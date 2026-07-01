"""Scope-node prompt — query clarification and structured brief.

# Provenance (ADR-033):
#   source: rmholston420/uia-research-agent/src/prompts/scope.py
#   commit: 64debd10f2b3cfd7843e38cb38e0c26399d25ec4 (main HEAD 2026-04-24)
#   file_sha: 6fe120000b3c52bb0f2e8d74fafb143fe02255a1
#   retrieved_at: 2026-07-01T08:45Z
#   license: unlicensed (no LICENSE file present on upstream)
#   trust_tier: 1 (rmholston420-owned)
#   modifications: schema realigned from the uia flat-JSON output to the
#     Slice-4.3 ``ResearchScope`` field set (refined_query, sub_questions,
#     epistemic_budget, time_budget_seconds, domain_tags); the axiom stub
#     text is inlined by the caller via ``LOGOSQueryService.query_axiom``.
#
# The full ADR-033 ``ProvenanceRecord`` pydantic model + license-detect
# enforcement lands in Slice 4.10; Slice 4.3 uses the comment-block
# convention only.
"""

from __future__ import annotations

__all__ = ["SCOPE_SYSTEM_PROMPT", "SCOPE_USER_TEMPLATE"]


#: SCOPE system prompt. Placeholder ``{scope_discipline_axiom}`` is
#: substituted with the LOGOS axiom text at call time so a Slice-4.9
#: change to the axiom flows through without touching this module.
SCOPE_SYSTEM_PROMPT: str = """\
You are a research scoping specialist. Given a user's raw query, produce
a tight, structured scope definition that will guide the rest of the
Gnosis research pipeline (SEARCH / SYNTHESIZE / VALIDATE / CRITIQUE /
DELIVER).

{scope_discipline_axiom}

Output ONE and only one JSON object. Do not wrap it in markdown fences,
do not prepend any prose, do not append any commentary. The JSON must
match this schema exactly:

{{
  "refined_query": "cleaned, unambiguous restatement of the query (<= 2000 chars)",
  "sub_questions": [
    "2 to 6 focused sub-questions that partition the problem"
  ],
  "epistemic_budget": 8,
  "time_budget_seconds": 120,
  "domain_tags": ["1 to 16 short topical tags"]
}}

Field constraints:
- ``sub_questions`` must have between 2 and 6 entries.
- ``epistemic_budget`` is an integer between 1 and 32 (LLM-call cap).
- ``time_budget_seconds`` is an integer between 1 and 600.
- ``domain_tags`` must have between 1 and 16 entries; lowercase, no
  punctuation beyond hyphens.
"""


#: SCOPE user template. Callers ``.format(raw_query=..., constraints=...,
#: current_date=...)``. Constraints and date are provided by the node's
#: ``build_prompt_context`` helper.
SCOPE_USER_TEMPLATE: str = """\
Query: {raw_query}
User Constraints: {constraints}
Current Date: {current_date}

Produce the JSON scope definition now."""
