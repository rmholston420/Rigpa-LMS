"""Tolerant JSON extraction for LLM outputs.

# Provenance:
#   source        rmholston420/uia-research-agent/src/tools/parsing.py
#   commit        64debd10f2b3cfd7843e38cb38e0c26399d25ec4
#   retrieved_at  2026-07-01T09:20:00Z
#   license       unlicensed (repo has no LICENSE)
#   trust_tier    1 (rmholston420-owned; ADR-033 §trust_tier)
#   modifications extracted the helper into a stand-alone module and
#                 renamed from private ``_extract_json_object`` (Slice
#                 4.3 kept it private inside ``nodes/scope.py``) to
#                 public ``extract_json_object``. Behaviour and error
#                 message wording are unchanged so the Slice 4.3 tests
#                 keep passing after the import is rewritten.

The single public helper, :func:`extract_json_object`, scans a text
blob for the first balanced ``{...}`` slab and parses it. LLMs
occasionally wrap JSON in markdown fences or preface it with prose
despite explicit "output JSON only" instructions; a substring extract
is the cheapest reliable defence.
"""

from __future__ import annotations

import json
from typing import Any

__all__ = ["extract_json_object"]


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first JSON object embedded in ``text``.

    We scan for the first ``{`` and the last ``}`` and parse the
    enclosed slab. Raises :class:`ValueError` if no balanced object is
    found, and re-raises :class:`json.JSONDecodeError` unchanged when
    the slab looks like a brace pair but is not valid JSON.

    The semantics are intentionally stricter than a general JSON
    extractor: we assume exactly one top-level object per response, per
    the pipeline prompts (SCOPE, planner, subagent) which all end with
    "Output ONE JSON object only."
    """
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"No JSON object found in LLM output: {text[:200]!r}")
    slab = text[start : end + 1]
    return json.loads(slab)
