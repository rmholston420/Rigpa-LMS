"""rigpa.core.graph — Pluggable graph store abstraction (ADR-017).

Group C — Slice 1.C2.

This package defines the :class:`GraphClient` Protocol and ships two adapters:

* :mod:`rigpa.core.graph.kuzu` — primary, embedded KuzuDB (the Vela fork is the
  preferred runtime; this adapter falls back to PyPI ``kuzu``).
* :mod:`rigpa.core.graph.neo4j` — fallback adapter for environments where
  KuzuDB is unavailable or a hosted graph is preferred.

Backend selection is governed by the ``RIGPA_GRAPH_BACKEND`` env var (values
``kuzu`` (default) or ``neo4j``). Wiring into GUTOE is deferred to Group H.

The ``kuzu`` package is declared as an *optional* backend dependency in
``backend/pyproject.toml`` (``[project.optional-dependencies] graph``). The
adapter imports ``kuzu`` lazily so a fresh ``uv sync`` without the ``graph``
extra still loads the Protocol and stub classes cleanly.
"""

from __future__ import annotations

from rigpa.core.graph.kuzu import KuzuGraphClient
from rigpa.core.graph.neo4j import Neo4jGraphClient
from rigpa.core.graph.protocol import GraphClient

__all__ = ["GraphClient", "KuzuGraphClient", "Neo4jGraphClient"]
