"""Wikilink resolution + backlink graph write path (Slice 2.6).

Given a source note, this service:

1. Extracts every ``[[wikilink]]`` from the body via
   :func:`~rigpa_knowsys.services.wikilink_extractor.extract_wikilinks`.
2. Resolves each raw target to a ``notes.id`` by title lookup
   (case-insensitive, whitespace-collapsed).
3. Replaces the source note's existing ``notes_links`` rows with the
   freshly extracted set (delete-then-insert; simplest correct semantics
   for a slice that runs at note-write cadence, not per-keystroke).
4. Emits one :data:`~rigpa_knowsys.services.events.NOTE_LINKED_TOPIC`
   event per extracted link.
5. Writes a ``LINKS_TO`` edge into the injected :class:`GraphClient`
   (KuzuDB in production; :class:`NoopGraphClient` in Slice 2.6 tests).

It also owns the *broken-link resolver*: when a new note is created, any
``notes_links`` row whose ``raw_target`` (normalised) matches the new
title is updated in place \u2014 ``target_note_id`` is set, ``is_broken`` is
flipped to ``False`` \u2014 and a fresh ``knowsys.note.linked`` event is
emitted so consumers can update their citation graphs.

The service is deliberately dialect-tolerant: title lookup uses
``func.lower(func.trim(...))`` so the SQLite fallback in tests behaves
identically to Postgres.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import delete, func, select, update

from rigpa_knowsys.models import Note, NoteLink
from rigpa_knowsys.services.events import NoteLinkedPayload, publish_note_linked
from rigpa_knowsys.services.graph_protocol import GraphClient
from rigpa_knowsys.services.wikilink_extractor import (
    Wikilink,
    extract_wikilinks,
    normalise_target,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LinkResult:
    """One outcome of processing a single ``[[wikilink]]`` extraction."""

    source_note_id: uuid.UUID
    target_note_id: uuid.UUID | None
    anchor_text: str
    raw_target: str
    is_broken: bool


@dataclass(frozen=True, slots=True)
class ResyncResult:
    """Return value of :func:`resync_note_links` \u2014 audit-friendly summary."""

    source_note_id: uuid.UUID
    links_written: int
    broken_count: int
    results: tuple[LinkResult, ...]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def resync_note_links(
    session: AsyncSession,
    *,
    source_note_id: uuid.UUID,
    body: str,
    graph_client: GraphClient,
    emit_events: bool = True,
) -> ResyncResult:
    """Replace the source note's ``notes_links`` rows with a fresh extraction.

    Args:
        session: Open async session; caller owns the transaction (this
            function does not commit).
        source_note_id: The ``notes.id`` whose body was written.
        body: The note body to parse. Empty body \u2192 all existing rows are
            deleted and no new rows written.
        graph_client: KuzuDB / noop adapter; receives a ``LINKS_TO`` edge
            per non-broken wikilink.
        emit_events: Set ``False`` in tests that assert on the DB state
            without wiring the shared :class:`EventBus`. Default ``True``.

    Returns:
        A :class:`ResyncResult` summarising the operation.
    """
    # 1. Clear existing rows for this source.
    await session.execute(delete(NoteLink).where(NoteLink.source_note_id == source_note_id))

    wikilinks = extract_wikilinks(body)
    if not wikilinks:
        return ResyncResult(
            source_note_id=source_note_id,
            links_written=0,
            broken_count=0,
            results=(),
        )

    # 2. Resolve every raw target in a single title lookup. Case- and
    #    whitespace-normalised titles keep the lookup dialect-portable.
    unique_targets = {normalise_target(w.raw_target) for w in wikilinks}
    title_rows = (
        (
            await session.execute(
                select(Note.id, Note.title).where(
                    func.lower(func.trim(Note.title)).in_(unique_targets)
                )
            )
        )
        .tuples()
        .all()
    )
    title_to_id: dict[str, uuid.UUID] = {
        normalise_target(title): note_id for note_id, title in title_rows
    }

    # 3. Insert one notes_links row per extracted wikilink; emit event per row.
    results: list[LinkResult] = []
    now = datetime.now()
    for wl in wikilinks:
        target_id = title_to_id.get(normalise_target(wl.raw_target))
        is_broken = target_id is None
        session.add(
            NoteLink(
                id=uuid.uuid4(),
                source_note_id=source_note_id,
                target_note_id=target_id,
                anchor_text=wl.anchor_text,
                raw_target=wl.raw_target,
                is_broken=is_broken,
                created_at=now,
            )
        )
        results.append(
            LinkResult(
                source_note_id=source_note_id,
                target_note_id=target_id,
                anchor_text=wl.anchor_text,
                raw_target=wl.raw_target,
                is_broken=is_broken,
            )
        )
        # 4. KuzuDB edge \u2014 only for resolved (non-broken) links; broken
        #    edges have no target node.
        if target_id is not None:
            try:
                graph_client.add_edge(
                    from_id=str(source_note_id),
                    to_id=str(target_id),
                    rel_type="LINKS_TO",
                    props={"anchor_text": wl.anchor_text, "created_at": now.isoformat()},
                )
            except Exception as exc:  # pragma: no cover \u2014 graph store best-effort
                log.warning(
                    "graph_edge_write_failed",
                    source=str(source_note_id),
                    target=str(target_id),
                    error=str(exc),
                )

    await session.flush()

    # 5. Emit events (best-effort; publish() swallows handler errors).
    if emit_events:
        for r in results:
            await publish_note_linked(
                NoteLinkedPayload(
                    source_note_id=r.source_note_id,
                    target_note_id=r.target_note_id,
                    anchor_text=r.anchor_text,
                    is_broken=r.is_broken,
                )
            )

    broken_count = sum(1 for r in results if r.is_broken)
    log.info(
        "wikilinks_resynced",
        source_note_id=str(source_note_id),
        total=len(results),
        broken=broken_count,
    )
    return ResyncResult(
        source_note_id=source_note_id,
        links_written=len(results),
        broken_count=broken_count,
        results=tuple(results),
    )


async def resolve_broken_links_for_note(
    session: AsyncSession,
    *,
    note_id: uuid.UUID,
    title: str,
    graph_client: GraphClient,
    emit_events: bool = True,
) -> list[LinkResult]:
    """Re-target broken links whose ``raw_target`` now matches ``title``.

    Called on note creation / rename. Finds every ``notes_links`` row where
    ``is_broken=True`` and ``lower(trim(raw_target)) == normalised(title)``,
    updates ``target_note_id`` in place, flips ``is_broken`` to ``False``,
    writes the corresponding KuzuDB edge, and (optionally) emits one
    :data:`NOTE_LINKED_TOPIC` event per resolution.

    Returns the list of :class:`LinkResult` for every row that was fixed
    (empty list \u2014 not ``None`` \u2014 when nothing matched).
    """
    key = normalise_target(title)
    rows = (
        (
            await session.execute(
                select(NoteLink.id, NoteLink.source_note_id, NoteLink.anchor_text).where(
                    NoteLink.is_broken.is_(True),
                    func.lower(func.trim(NoteLink.raw_target)) == key,
                )
            )
        )
        .tuples()
        .all()
    )
    if not rows:
        return []

    ids = [row[0] for row in rows]
    await session.execute(
        update(NoteLink).where(NoteLink.id.in_(ids)).values(target_note_id=note_id, is_broken=False)
    )
    await session.flush()

    results: list[LinkResult] = []
    now_iso = datetime.now().isoformat()
    for _row_id, source_note_id, anchor_text in rows:
        try:
            graph_client.add_edge(
                from_id=str(source_note_id),
                to_id=str(note_id),
                rel_type="LINKS_TO",
                props={"anchor_text": anchor_text, "created_at": now_iso},
            )
        except Exception as exc:  # pragma: no cover \u2014 graph store best-effort
            log.warning(
                "graph_edge_write_failed",
                source=str(source_note_id),
                target=str(note_id),
                error=str(exc),
            )
        result = LinkResult(
            source_note_id=source_note_id,
            target_note_id=note_id,
            anchor_text=anchor_text,
            raw_target=title,
            is_broken=False,
        )
        results.append(result)
        if emit_events:
            await publish_note_linked(
                NoteLinkedPayload(
                    source_note_id=source_note_id,
                    target_note_id=note_id,
                    anchor_text=anchor_text,
                    is_broken=False,
                )
            )

    log.info(
        "broken_links_resolved",
        target_note_id=str(note_id),
        resolved=len(results),
        title=title,
    )
    return results


async def get_backlinks(
    session: AsyncSession,
    *,
    note_id: uuid.UUID,
) -> list[LinkResult]:
    """Return all ``notes_links`` rows whose ``target_note_id == note_id``.

    Slice 2.6 reads from Postgres (the authoritative store); KuzuDB is a
    denormalised twin used by GUTOE reasoning paths in later phases.
    """
    rows = (
        (
            await session.execute(
                select(
                    NoteLink.source_note_id,
                    NoteLink.target_note_id,
                    NoteLink.anchor_text,
                    NoteLink.raw_target,
                    NoteLink.is_broken,
                )
                .where(NoteLink.target_note_id == note_id)
                .order_by(NoteLink.created_at.desc())
            )
        )
        .tuples()
        .all()
    )
    return [
        LinkResult(
            source_note_id=source_id,
            target_note_id=target_id,
            anchor_text=anchor,
            raw_target=raw_target,
            is_broken=is_broken,
        )
        for source_id, target_id, anchor, raw_target, is_broken in rows
    ]


# For plugin-contract tests that check `resync_note_links` and
# `resolve_broken_links_for_note` are directly importable.
__all__ = [
    "LinkResult",
    "ResyncResult",
    "get_backlinks",
    "resolve_broken_links_for_note",
    "resync_note_links",
]

# --- Wikilink type re-export for consumer convenience ---------------------
# Keeps ``from rigpa_knowsys.services.graph_service import Wikilink`` alive
# in case a downstream slice imports the extractor result type through the
# graph service surface. The reference here is intentional to avoid the
# "imported but unused" warning under strict-ish ruff configs.
_WIKILINK_TYPE_ANCHOR: type[Wikilink] = Wikilink
