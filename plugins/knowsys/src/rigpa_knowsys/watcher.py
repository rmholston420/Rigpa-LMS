"""Vault file watcher (Slice 2.6, ADR-035).

Watches ``vault/`` for ``.md`` writes with :mod:`watchfiles` and dispatches
each debounced batch to a callback that reads the file, resolves the note
by ``vault/relative/path`` (or by title), and calls
:func:`~rigpa_knowsys.services.graph_service.resync_note_links`.

The watcher itself is deliberately thin \u2014 it owns the debounce timer and
the file-read hop, nothing else. Tests exercise the wikilink pipeline by
invoking :func:`process_vault_event` directly with a synthetic file path;
the live-``watchfiles`` loop is exercised in Colossus integration only
(spec Slice 2.6 line 396 ``pytest -v``).

Design:

* :class:`WikilinkWatcher` accepts a ``resolve_note_id`` async callable so
  vault-layout policy (Slice 2.10 PARA folders) stays outside this file.
* Debounce is 200 ms (spec line 375); implemented via ``watchfiles.awatch``
  ``debounce=200`` \u2014 no bespoke timer needed.
* The watcher tolerates concurrent writes on the same path: it collates
  a batch, deduplicates paths, then processes each once per batch.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import structlog

from rigpa_knowsys.services.graph_service import resync_note_links

if TYPE_CHECKING:
    import asyncio
    import uuid
    from collections.abc import AsyncIterator, Callable

    from sqlalchemy.ext.asyncio import AsyncSession

    from rigpa_knowsys.services.graph_protocol import GraphClient

log = structlog.get_logger(__name__)

# Debounce window from Phase 2 Slice 2.6 spec line 375. Exposed so tests
# can dial it lower if they choose to exercise the live watcher.
WATCHER_DEBOUNCE_MS: int = 200


class NoteResolver(Protocol):
    """Callable returned by the plugin host that maps ``path \u2192 note_id``.

    Slice 2.6 uses a title-based resolver in tests; Slice 2.10 (PARA
    folders) supplies a path-based one. Returning ``None`` skips the file
    without an error (typical for scratch buffers or unlinked drafts).
    """

    async def __call__(self, session: AsyncSession, path: Path) -> uuid.UUID | None: ...


class SessionFactory(Protocol):
    """Callable that yields a new :class:`AsyncSession` per invocation."""

    def __call__(self) -> AsyncSession: ...


# ---------------------------------------------------------------------------
# Single-event processor \u2014 the unit tests target this directly.
# ---------------------------------------------------------------------------


async def process_vault_event(
    path: Path,
    *,
    session: AsyncSession,
    graph_client: GraphClient,
    resolve_note_id: NoteResolver,
) -> None:
    """Read ``path`` and resync its wikilinks.

    Silently skips paths that don't exist, aren't ``.md``, or resolve to
    ``None`` (unknown note). Errors during file I/O are logged and
    swallowed \u2014 the watcher must not die on one bad file.
    """
    if path.suffix.lower() != ".md":
        return
    if not path.exists():
        # File was deleted between the fs event and our read \u2014 not our
        # problem; the graph-service's `resync_note_links` handles the
        # deleted-note case when the plugin catches ``notes.deleted``.
        return
    try:
        body = path.read_text(encoding="utf-8")
    except OSError as exc:  # pragma: no cover \u2014 rare in the sandbox
        log.warning("vault_read_failed", path=str(path), error=str(exc))
        return

    note_id = await resolve_note_id(session, path)
    if note_id is None:
        log.debug("vault_note_unresolved", path=str(path))
        return

    await resync_note_links(
        session,
        source_note_id=note_id,
        body=body,
        graph_client=graph_client,
    )


# ---------------------------------------------------------------------------
# Live watcher \u2014 wraps ``watchfiles.awatch`` and dispatches per batch.
# ---------------------------------------------------------------------------


class WikilinkWatcher:
    """Long-running ``vault/`` observer.

    The watcher does not own a database session; it calls the injected
    ``session_factory`` per batch so failures on one write cannot poison
    subsequent ones. Cancellation is cooperative: cancel the task returned
    by :meth:`run` (or its enclosing ``asyncio.TaskGroup``).
    """

    def __init__(
        self,
        *,
        vault_root: Path,
        session_factory: SessionFactory,
        graph_client: GraphClient,
        resolve_note_id: NoteResolver,
        debounce_ms: int = WATCHER_DEBOUNCE_MS,
    ) -> None:
        self.vault_root = vault_root
        self._session_factory = session_factory
        self._graph_client = graph_client
        self._resolve_note_id = resolve_note_id
        self._debounce_ms = debounce_ms

    async def run(
        self,
        *,
        stop_event: asyncio.Event | None = None,
        awatch: Callable[..., AsyncIterator[set[tuple[Any, str]]]] | None = None,
    ) -> None:
        """Consume file-change batches until cancelled.

        Args:
            stop_event: Optional ``asyncio.Event``; the watcher exits when
                it is set. When ``None``, the watcher runs until cancelled.
            awatch: Optional injection point \u2014 tests substitute a mock
                async iterator here. Production uses ``watchfiles.awatch``.
        """
        if awatch is None:
            # Import lazily so unit tests that don't hit run() need not
            # install ``watchfiles``.
            from watchfiles import awatch as _awatch

            awatch = _awatch  # type: ignore[assignment]

        assert awatch is not None  # noqa: S101 \u2014 defensive; hint for type-checkers

        async for changes in awatch(
            str(self.vault_root),
            stop_event=stop_event,
            debounce=self._debounce_ms,
        ):
            paths = {Path(p) for _change, p in changes}
            for path in paths:
                async with self._session_factory() as session:  # type: ignore[misc]
                    try:
                        await process_vault_event(
                            path,
                            session=session,
                            graph_client=self._graph_client,
                            resolve_note_id=self._resolve_note_id,
                        )
                        await session.commit()
                    except Exception as exc:
                        # A broken batch item must not kill the watcher.
                        log.error(
                            "vault_watcher_batch_item_failed",
                            path=str(path),
                            error=str(exc),
                        )
                        await session.rollback()


__all__ = [
    "WATCHER_DEBOUNCE_MS",
    "NoteResolver",
    "SessionFactory",
    "WikilinkWatcher",
    "process_vault_event",
]
