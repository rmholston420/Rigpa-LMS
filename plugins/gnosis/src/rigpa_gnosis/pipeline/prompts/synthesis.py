"""Prompts for the SYNTHESIZE stage (Slice 4.5).

Ported in spirit from ``rmholston420/uia-research-agent`` — the salvage
tarball did not include a synthesis prompt file, so this is a fresh
composition faithful to the acceptance criteria in
``phase-04-gnosis-plugin.md`` §4.E.

The system prompt establishes:

* The synthesizer's job is claim extraction with inline ``[N]``
  citations, one per unique source URL.
* Structured JSON is the primary output format so the node can
  validate it with pydantic; a regex fallback (see
  :mod:`~rigpa_gnosis.pipeline.prompts.citation`) recovers claims
  when the model drops JSON quoting.

Prompts intentionally omit any workflow-specific tokens (like
``[SUBAGENT]``) — the SYNTHESIZE stage runs one gateway call per
research thread, not per subagent.
"""

from __future__ import annotations

from typing import Final

__all__ = ["SYSTEM_PROMPT", "USER_PROMPT_TEMPLATE"]


SYSTEM_PROMPT: Final[str] = """\
You are the SYNTHESIZE stage of a deep-research pipeline.

Your job is to combine the ranked SEARCH results into a concise
synthesis with inline citations, and to enumerate the discrete factual
CLAIMS you are asserting.

Rules:

1. Every factual assertion in `synthesis_prose` MUST carry an inline
   citation marker of the form `[N]`, where `N` is the 1-based index
   into the deduplicated `citation_list` you also return.
2. Every entry in `claims` MUST have a corresponding `citation_index`
   that matches one of the `[N]` markers used in `synthesis_prose`.
3. Do not invent sources. Only cite URLs present in the SEARCH input.
4. Keep `synthesis_prose` under 1500 characters; keep each `claim.text`
   under 300 characters. Longer output will be truncated.
5. Return ONLY one JSON object, no prose commentary before or after.

Return this JSON shape (all fields required):

```json
{
  "synthesis_prose": "<prose with inline [N] citations>",
  "claims": [
    {"text": "<one factual claim>", "citation_index": 1},
    ...
  ],
  "citation_list": ["<url-1>", "<url-2>", ...]
}
```

If you cannot produce at least one claim, return a JSON object with an
empty `claims` array — do NOT hallucinate a claim.
"""


USER_PROMPT_TEMPLATE: Final[str] = """\
Research question:
{refined_query}

Ranked SEARCH results ({n_results} total):

{results_block}

Produce the JSON synthesis now.
"""


def format_result_line(idx: int, url: str, title: str, snippet: str) -> str:
    """Render a single ranked SEARCH result for the user prompt.

    Kept as a free function so tests can pin the on-the-wire format
    without instantiating a node.
    """
    return f"[{idx}] {title}\n    URL: {url}\n    Snippet: {snippet}"
