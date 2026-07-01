"""ADR-035 wikilink extractor.

Parses ``[[target]]`` and ``[[target|display]]`` patterns from Markdown note
bodies. The regex is the **binding constant** from ADR-035 and Phase 2 §4 line
378 — changing it requires a new ADR because downstream consumers (Gnosis
citation graph, VLife knowledge-graph twin) rely on this exact shape.

Design notes:

* The extractor is a pure function of the input string; it holds no state
  and does no I/O. Resolution to note IDs is the job of
  :mod:`rigpa_knowsys.services.graph_service` — this module only produces
  ``(raw_target, anchor_text)`` pairs plus the raw ``[[…]]`` span for
  telemetry.
* Order is preserved and duplicates are kept (the caller may deduplicate
  after mapping raw targets to note IDs; broken vs. resolved links are
  distinguishable only after that mapping).
* Nesting is not supported (wikilinks in the wild do not nest); the regex
  refuses ``[`` and ``]`` inside the target and display slots so that a
  malformed ``[[a[[b]]]]`` does not swallow the outer brackets.

The rejected/malformed patterns tested in
:func:`tests.test_watcher.test_wikilink_regex_rejects_malformed` are:

* ``[single brackets]`` — Markdown link, not a wikilink.
* ``[[unclosed`` — dangling opener.
* ``unopened]]`` — dangling closer.
* ``[[]]`` — empty target.
* ``[[ | display]]`` — whitespace-only target.
* ``[[a[[b]]]]`` — nested brackets in target.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Binding regex (ADR-035; Phase 2 §4 line 378) — DO NOT ALTER without a new ADR.
# ---------------------------------------------------------------------------

WIKILINK_PATTERN: str = r"\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]"

_WIKILINK_RE: re.Pattern[str] = re.compile(WIKILINK_PATTERN)


@dataclass(frozen=True, slots=True)
class Wikilink:
    """One extracted wikilink occurrence.

    Attributes:
        raw_target: The raw target text between ``[[`` and ``|`` (or ``]]``
            when no display alias is present), before whitespace
            normalisation. Persisted in ``notes_links.raw_target``.
        anchor_text: The display text: the pipe-suffix if present, else
            ``raw_target``. Persisted in ``notes_links.anchor_text``.
        span: ``(start, end)`` byte offsets in the input string, useful for
            in-place substitution during PARA-folder rewrites (Slice 2.10)
            and for tests that assert extraction order.
    """

    raw_target: str
    anchor_text: str
    span: tuple[int, int]


def extract_wikilinks(body: str) -> list[Wikilink]:
    """Return every ``[[wikilink]]`` occurrence in ``body`` in source order.

    The empty-body case returns an empty list — never ``None``.

    The extraction is intentionally lenient about whitespace inside the
    target (Markdown editors add stray spaces around ``|``); consumers
    should call :func:`normalise_target` before looking up ``notes.title``.
    """
    if not body:
        return []
    results: list[Wikilink] = []
    for match in _WIKILINK_RE.finditer(body):
        raw_target = match.group(1)
        # A group(2)-less match happens when the optional ``|display`` slot
        # is absent; re-parse the raw match text to extract it robustly.
        full = match.group(0)  # includes the surrounding [[ ]]
        inner = full[2:-2]  # strip [[ ]]
        if "|" in inner:
            raw_lhs, _, alias = inner.partition("|")
            anchor_text = alias.strip()
        else:
            raw_lhs = raw_target
            anchor_text = raw_lhs.strip()
        # Reject empty / whitespace-only targets (the regex allows them via
        # the ``[^\[\]|]+`` class matching whitespace characters).
        if not raw_lhs.strip():
            continue
        results.append(
            Wikilink(
                raw_target=raw_lhs.strip(),
                anchor_text=anchor_text or raw_lhs.strip(),
                span=(match.start(), match.end()),
            )
        )
    return results


def normalise_target(raw_target: str) -> str:
    """Return the resolution key for ``raw_target``.

    Whitespace-only and mixed-case forms collapse to a single lookup key so
    ``[[meditation notes]]`` and ``[[Meditation Notes]]`` map to the same
    ``notes.title`` row. Casefold + single-space collapse mirrors the
    behaviour of Obsidian's link resolver, which the vault format inherits.
    """
    return re.sub(r"\s+", " ", raw_target.strip()).casefold()


__all__ = ["WIKILINK_PATTERN", "Wikilink", "extract_wikilinks", "normalise_target"]
