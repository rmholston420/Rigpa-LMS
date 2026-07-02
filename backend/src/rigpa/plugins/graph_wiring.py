"""Kernel-side wiring that binds a concrete graph client at startup (ADR-017).

Slice C. knowsys's ingest backlink-resync (``resync_backlinks_for_note`` →
``resync_note_links``) writes a note's ``[[wikilinks]]`` into whichever
:class:`GraphClient` it finds on ``app.state.graph_client``, defaulting to its
in-memory :class:`~rigpa_knowsys.services.graph_protocol.NoopGraphClient` when
that attribute is unset. Until now the attribute was never set, so the
property-graph store stayed dormant and only Postgres ``notes_links`` was
populated.

This module lights up the Layer-2 property graph by constructing the kernel's
embedded :class:`~rigpa.core.graph.kuzu.KuzuGraphClient` once at startup and
stashing it on ``app.state.graph_client``. knowsys re-declares a structurally
identical ``GraphClient`` Protocol and picks the client up by duck typing — no
knowsys change is required.

This is purely *additive*: Postgres ``notes_links`` remains authoritative for
backlink reads; the KuzuDB store is a mirror of the same wikilink edges.

Backend selection follows the ``RIGPA_GRAPH_BACKEND`` env var documented in
:mod:`rigpa.core.graph` (``kuzu`` default, ``neo4j`` fallback). Only the
``kuzu`` happy path is wired here; ``neo4j`` is a Phase 1 stub that raises on
use, so selecting it leaves ``app.state.graph_client`` unset.

Graceful no-op contract (mirrors :mod:`rigpa.plugins.embedding_wiring`): a
missing ``kuzu`` package, a failed first connect, or an unhealthy probe must
NEVER break startup. On any such failure we log a structured warning and leave
``app.state.graph_client`` unset so knowsys transparently falls back to its
Noop.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import structlog

from rigpa.core.graph.kuzu import KuzuGraphClient, KuzuNotInstalledError

if TYPE_CHECKING:
    from fastapi import FastAPI

log = structlog.get_logger(__name__)

#: Env var selecting the graph backend (see :mod:`rigpa.core.graph`).
GRAPH_BACKEND_ENV = "RIGPA_GRAPH_BACKEND"
#: Env var overriding the embedded KuzuDB directory.
GRAPH_DB_PATH_ENV = "RIGPA_GRAPH_DB_PATH"

DEFAULT_BACKEND = "kuzu"
#: Local-store default. Matches the house convention of relative dot-dirs for
#: on-disk stores (cf. the SQLite ``./rigpa-dev.db`` default in core.config).
DEFAULT_KUZU_DB_PATH = "./.rigpa/graph/kuzu"


def bind_graph_client(app: FastAPI) -> None:
    """Bind a concrete kernel graph client onto ``app.state.graph_client``.

    Resolves the backend from :data:`GRAPH_BACKEND_ENV` (default ``kuzu``) and,
    for the ``kuzu`` happy path, constructs a :class:`KuzuGraphClient` at the
    :data:`GRAPH_DB_PATH_ENV` path (default :data:`DEFAULT_KUZU_DB_PATH`),
    probes :meth:`~KuzuGraphClient.is_healthy`, and only then sets
    ``app.state.graph_client``.

    Graceful no-op: if ``kuzu`` is not installed, the first connect fails, the
    health probe returns False, or an unsupported backend is selected, the
    function logs a structured ``graph_client_unavailable`` warning and returns
    WITHOUT setting ``app.state.graph_client`` — so knowsys keeps using its
    in-memory Noop and startup is never broken. This function never raises.
    """
    backend = os.environ.get(GRAPH_BACKEND_ENV, DEFAULT_BACKEND).strip().lower()

    if backend == "neo4j":
        # The Neo4j adapter is a Phase 1 stub that raises on first use. Binding
        # it would break knowsys's first per-note graph write, so we leave the
        # client unset and let knowsys fall back to its Noop.
        log.warning(
            "graph_client_unavailable",
            backend="neo4j",
            reason="neo4j adapter is a Phase 1 stub; not yet wired",
        )
        return

    if backend != "kuzu":
        log.warning(
            "graph_client_unavailable",
            backend=backend,
            reason="unknown backend; expected 'kuzu' or 'neo4j'",
        )
        return

    db_path = os.environ.get(GRAPH_DB_PATH_ENV, DEFAULT_KUZU_DB_PATH)

    try:
        client = KuzuGraphClient(db_path)
        healthy = client.is_healthy()
    except KuzuNotInstalledError as exc:
        log.warning("graph_client_unavailable", backend="kuzu", reason=str(exc))
        return
    except Exception as exc:  # noqa: BLE001 — a bad graph store must not break boot.
        log.warning(
            "graph_client_unavailable",
            backend="kuzu",
            db_path=db_path,
            reason=str(exc),
        )
        return

    if not healthy:
        log.warning(
            "graph_client_unavailable",
            backend="kuzu",
            db_path=db_path,
            reason="health probe returned False",
        )
        client.close()
        return

    app.state.graph_client = client
    log.info("graph_client_bound", backend="kuzu", db_path=db_path, healthy=True)


__all__ = [
    "DEFAULT_BACKEND",
    "DEFAULT_KUZU_DB_PATH",
    "GRAPH_BACKEND_ENV",
    "GRAPH_DB_PATH_ENV",
    "bind_graph_client",
]
