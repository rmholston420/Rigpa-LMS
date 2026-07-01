"""Regex-based citation extractor — fallback for SYNTHESIZE structured output.

When the LLM's structured JSON output fails pydantic validation, the
SYNTHESIZE node falls back to this regex extractor. It handles the two
degradation modes we observe in practice:

* JSON with mismatched braces or trailing commentary — recover by
  parsing the raw prose for ``[N]`` markers.
* JSON missing the ``claims`` array — recover by re-splitting the
  ``synthesis_prose`` on sentence boundaries and treating each sentence
  that ends with a citation marker as a claim.

The fallback is deliberately conservative: if it cannot find at least
one ``[N]`` marker, it returns an empty list rather than fabricating
citation indexes. The SYNTHESIZE node then treats this as a hard
failure and logs ``structured_output_failed=True``.
"""

from __future__ import annotations

import re
from typing import Final

__all__ = [
    "CITATION_RE",
    "SENTENCE_SPLIT_RE",
    "extract_citation_indices",
    "extract_claims_from_prose",
]


#: Matches ``[1]`` … ``[99]`` (up to two digits — deep research rarely
#: needs more than 99 sources; higher indices are accepted but treated
#: as a single marker to keep the state small).
CITATION_RE: Final[re.Pattern[str]] = re.compile(r"\[(\d{1,3})\]")

#: Sentence splitter — deliberately naïve. We accept over-splitting on
#: abbreviations because each fragment is still individually citation-
#: bearing; false-positive splits produce redundant claims, not wrong
#: ones.
SENTENCE_SPLIT_RE: Final[re.Pattern[str]] = re.compile(r"(?<=[\.\?\!])\s+")


def extract_citation_indices(text: str) -> list[int]:
    """Return the 1-based citation indices referenced in ``text`` in order.

    Duplicates are preserved so the caller can reason about how often a
    given source was cited. Callers that want unique indices should
    ``dict.fromkeys(...)`` the result.
    """
    return [int(m.group(1)) for m in CITATION_RE.finditer(text)]


def extract_claims_from_prose(prose: str) -> list[tuple[str, int]]:
    """Split ``prose`` into ``(claim_text, citation_index)`` pairs.

    A "claim" is a sentence-terminated fragment that ends with (or
    contains) at least one ``[N]`` marker. When a sentence contains
    multiple markers the first is chosen as the ``citation_index`` —
    the SYNTHESIZE node prefers deterministic first-cite over multi-
    cite because downstream VALIDATE evaluates one cited source per
    claim (Slice 4.6).
    """
    claims: list[tuple[str, int]] = []
    for sentence in SENTENCE_SPLIT_RE.split(prose.strip()):
        sentence = sentence.strip()
        if not sentence:
            continue
        indices = extract_citation_indices(sentence)
        if not indices:
            continue
        # Strip the trailing citation markers from the claim text so
        # VALIDATE's cosine check embeds the assertion, not the marker.
        # Collapse any whitespace runs introduced by the removal, then
        # trim a stray leading space before terminal punctuation (e.g.
        # ``"Foo [1]."`` → ``"Foo ."`` → ``"Foo."``).
        cleaned = CITATION_RE.sub("", sentence)
        cleaned = re.sub(r"\s+([\.\?\!,;:])", r"\1", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned.endswith(".") or cleaned.endswith("?") or cleaned.endswith("!"):
            cleaned = cleaned[:-1].rstrip()
        if cleaned.endswith("("):
            cleaned = cleaned[:-1].rstrip()
        if cleaned:
            claims.append((cleaned, indices[0]))
    return claims
