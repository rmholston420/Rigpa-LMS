"""In-process Gnosis evidence cache + attacher (Slice 5.7).

The Magi council enriches each :class:`~rigpa_magi.schemas.CouncilRequest`
with the most relevant recent Gnosis research it has observed on the shared
in-process :class:`~rigpa.core.events.EventBus`. This module owns the cache
and the keyword-overlap matcher; the bus edge lives in
:mod:`rigpa_magi.subscribers.gnosis` and the request-path wiring in
:meth:`rigpa_magi.plugin.MagiPlugin.startup`.

Spec-vs-repo drift (repo reality wins per the precedence rule): the phase
spec describes a single ``gnosis.report.completed`` event carrying a finished
report. No such event exists on ``main``. Instead the real Gnosis pipeline
book-ends a thread with ``gnosis.research.started`` (which carries the
``raw_query`` — the text this cache matches against) and
``gnosis.research.stage_complete`` (the completion signal that flips an entry
to ``ready``). Decision D1 therefore keys the cache on ``thread_id`` and maps
the spec's ``report.completed`` onto ``research.started(query)`` +
``stage_complete(completion)``.

Matching is pure keyword overlap (decision D2 — NO embeddings): a user
message and a cached ``raw_query`` are lowercased, split on non-alphanumeric
runs, stripped of trivial stopwords, and scored by the size of their token
intersection. Zero overlap yields an empty result set, never an error.

The report id on an :class:`~rigpa_magi.schemas.EvidenceAttachment` is the
``thread_id`` string (decision D3 — ``gnosis_report_id`` is a ``str``).
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rigpa_magi.schemas import EvidenceAttachment

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "EvidenceCache",
    "GnosisEvidenceAttacher",
]

#: Default LRU capacity — recent research threads only; persistence is 5.9.
_DEFAULT_MAXSIZE = 50
#: Default freshness window in seconds (1 hour): stale research is dropped.
_DEFAULT_TTL_S = 3600.0

#: Trivial tokens dropped before scoring so common connective words do not
#: manufacture spurious overlap between a query and a message.
_STOPWORDS: frozenset[str] = frozenset(
    {"the", "a", "an", "is", "of", "and", "to", "in", "on", "for", "with"}
)


def _tokenise(text: str) -> set[str]:
    """Lowercase ``text``, split on non-alphanumeric runs, drop stopwords."""
    token = ""
    tokens: set[str] = set()
    for char in text.lower():
        if char.isalnum():
            token += char
        elif token:
            tokens.add(token)
            token = ""
    if token:
        tokens.add(token)
    return tokens - _STOPWORDS


@dataclass
class _Entry:
    """One cached research thread keyed by ``thread_id``.

    ``ready`` starts ``False`` at seed time (``research.started``) and flips
    ``True`` on completion (``research.stage_complete``); only ready entries
    are eligible for attachment. ``created_at`` is a clock reading used for
    TTL eviction, so it tracks the injected clock, not wall time.
    """

    raw_query: str
    created_at: float
    ready: bool = False
    result_count: int | None = None
    scope_hash: str | None = None


class EvidenceCache:
    """Async-safe LRU+TTL cache of recent Gnosis research threads.

    Keyed on ``thread_id``. Bounded to ``maxsize`` entries (LRU eviction on
    insert past the cap) and ``ttl_s`` seconds of freshness (lazy eviction on
    access). All public methods take an :class:`asyncio.Lock` so the bus
    handlers and the request path never race.

    The ``clock`` is injectable so tests can force TTL expiry deterministically
    without sleeping; it defaults to :func:`time.monotonic`.
    """

    def __init__(
        self,
        *,
        maxsize: int = _DEFAULT_MAXSIZE,
        ttl_s: float = _DEFAULT_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._maxsize = maxsize
        self._ttl_s = ttl_s
        self._clock = clock
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = asyncio.Lock()

    def _is_expired(self, entry: _Entry, now: float) -> bool:
        return (now - entry.created_at) > self._ttl_s

    def _purge_expired(self, now: float) -> None:
        stale = [tid for tid, entry in self._entries.items() if self._is_expired(entry, now)]
        for tid in stale:
            del self._entries[tid]

    async def seed(self, thread_id: str, raw_query: str, user_id: str = "") -> None:
        """Record a newly-opened research thread (``research.started``).

        Creates or refreshes the entry for ``thread_id`` with the query text
        used for keyword matching. The entry is NOT yet eligible for
        attachment — it becomes eligible only once :meth:`mark_ready` fires.
        ``user_id`` is accepted for API parity with the event payload but is
        not used for matching in this slice.
        """
        del user_id  # not part of keyword matching in 5.7; kept for parity
        async with self._lock:
            now = self._clock()
            self._purge_expired(now)
            existing = self._entries.get(thread_id)
            if existing is not None:
                existing.raw_query = raw_query
                existing.created_at = now
                self._entries.move_to_end(thread_id)
            else:
                self._entries[thread_id] = _Entry(raw_query=raw_query, created_at=now)
                self._entries.move_to_end(thread_id)
            while len(self._entries) > self._maxsize:
                self._entries.popitem(last=False)  # drop the oldest (LRU)

    async def mark_ready(
        self, thread_id: str, result_count: int | None = None, scope_hash: str | None = None
    ) -> None:
        """Flip a seeded thread to eligible (``research.stage_complete``).

        No-op when ``thread_id`` was never seeded (a completion without a
        preceding ``research.started`` carries no ``raw_query`` to match on),
        so it fails gracefully rather than caching an unmatchable entry.
        """
        async with self._lock:
            now = self._clock()
            self._purge_expired(now)
            entry = self._entries.get(thread_id)
            if entry is None:
                return
            entry.ready = True
            entry.result_count = result_count
            entry.scope_hash = scope_hash
            self._entries.move_to_end(thread_id)

    async def find_relevant(self, user_message: str, top_k: int = 3) -> list[EvidenceAttachment]:
        """Return the ``top_k`` ready entries most relevant to ``user_message``.

        Scores every ready, non-expired entry by keyword-overlap count against
        its ``raw_query`` (decision D2). Entries with zero overlap are
        excluded, so an unrelated message yields an empty list — never an
        error. Ties break toward the more recently touched entry (LRU order).
        """
        wanted = _tokenise(user_message)
        if not wanted:
            return []
        async with self._lock:
            now = self._clock()
            self._purge_expired(now)
            scored: list[tuple[int, int, str, _Entry]] = []
            # Enumerate in LRU order so a stable index tie-breaks by recency
            # (most-recently-touched entries sit at the end of the OrderedDict).
            for position, (thread_id, entry) in enumerate(self._entries.items()):
                if not entry.ready:
                    continue
                score = len(wanted & _tokenise(entry.raw_query))
                if score > 0:
                    scored.append((score, position, thread_id, entry))
            scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
            return [self._to_attachment(tid, entry) for _, _, tid, entry in scored[:top_k]]

    @staticmethod
    def _to_attachment(thread_id: str, entry: _Entry) -> EvidenceAttachment:
        """Render a ready entry as an :class:`EvidenceAttachment` (decision D3)."""
        # ``result_count`` is optional on ``stage_complete``; guard the None so
        # the summary stays readable. Citations are empty for now — these
        # events carry no citation source yet (real citations land in 5.9).
        count = entry.result_count if entry.result_count is not None else "?"
        return EvidenceAttachment(
            gnosis_report_id=thread_id,
            summary=f"Research: {entry.raw_query} ({count} results)",
            citations=[],
        )


class GnosisEvidenceAttacher:
    """Thin facade over an :class:`EvidenceCache` exposing the match surface.

    The spec names both a cache and an attacher; the attacher is the seam the
    request path talks to so the cache internals stay private. It owns no state
    beyond the wrapped cache.
    """

    def __init__(self, cache: EvidenceCache) -> None:
        self._cache = cache

    async def find_relevant(self, user_message: str, top_k: int = 3) -> list[EvidenceAttachment]:
        """Delegate to the wrapped cache's keyword-overlap matcher."""
        return await self._cache.find_relevant(user_message, top_k=top_k)
