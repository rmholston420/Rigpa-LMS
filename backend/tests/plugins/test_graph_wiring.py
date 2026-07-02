"""Slice C — kernel graph-client binding.

Covers the branches of
:func:`rigpa.plugins.graph_wiring.bind_graph_client`:

* backend ``kuzu`` + healthy client → ``app.state.graph_client`` is set and the
  bound client structurally satisfies BOTH the kernel and the knowsys
  ``GraphClient`` Protocols (duck-typing seam stays compatible);
* ``kuzu`` not installed (``KuzuNotInstalledError``) → graceful no-op, unset;
* ``kuzu`` present but unhealthy probe → graceful no-op, unset, client closed;
* backend ``neo4j`` → warning + unset (the raising stub is never bound);
* unknown backend → warning + unset.

The construction/health branches are exercised by monkeypatching the
``KuzuGraphClient`` symbol in the wiring module so the suite runs without the
optional ``kuzu`` extra installed. One test uses a real tmp-path
``KuzuGraphClient`` guarded by ``importorskip`` when the extra IS present.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI

from rigpa.core.graph.kuzu import KuzuNotInstalledError
from rigpa.core.graph.protocol import GraphClient as KernelGraphClient
from rigpa.plugins import graph_wiring
from rigpa.plugins.graph_wiring import (
    GRAPH_BACKEND_ENV,
    GRAPH_DB_PATH_ENV,
    bind_graph_client,
)


class _FakeKuzuClient:
    """Structural stand-in for KuzuGraphClient satisfying GraphClient."""

    def __init__(self, db_path: str, *, healthy: bool = True) -> None:
        self.db_path = db_path
        self._healthy = healthy
        self.closed = False

    def query_cypher(
        self, cypher: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return []

    def add_node(self, label: str, props: dict[str, Any]) -> str:
        return "node"

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        rel_type: str,
        props: dict[str, Any] | None = None,
    ) -> None:
        return None

    def is_healthy(self) -> bool:
        return self._healthy

    def close(self) -> None:
        self.closed = True


def test_bind_kuzu_healthy_sets_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """backend=kuzu + healthy → client bound and structurally a GraphClient."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "kuzu")
    monkeypatch.setenv(GRAPH_DB_PATH_ENV, "/tmp/rigpa-test-graph")
    monkeypatch.setattr(
        graph_wiring, "KuzuGraphClient", lambda db_path: _FakeKuzuClient(db_path)
    )
    app = FastAPI()

    bind_graph_client(app)

    client = app.state.graph_client
    assert isinstance(client, _FakeKuzuClient)
    assert client.db_path == "/tmp/rigpa-test-graph"
    # Duck-typing seam: the bound client must satisfy the kernel Protocol AND
    # the knowsys re-declared Protocol so the two stay compatible.
    assert isinstance(client, KernelGraphClient)
    # knowsys re-declares a structurally equivalent Protocol; assert the bound
    # client satisfies it too when knowsys is importable (skipped in the
    # backend-only suite, which keeps rigpa_knowsys off the path).
    knowsys_proto = pytest.importorskip(
        "rigpa_knowsys.services.graph_protocol"
    )
    assert isinstance(client, knowsys_proto.GraphClient)


def test_bind_kuzu_not_installed_is_graceful_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing kuzu package → no client, no exception."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "kuzu")

    def _raise(db_path: str) -> Any:
        raise KuzuNotInstalledError("kuzu is not installed")

    monkeypatch.setattr(graph_wiring, "KuzuGraphClient", _raise)
    app = FastAPI()

    bind_graph_client(app)

    assert not hasattr(app.state, "graph_client")


def test_bind_kuzu_construction_error_is_graceful_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """First-connect failure → no client, no exception."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "kuzu")

    def _raise(db_path: str) -> Any:
        raise RuntimeError("cannot open db")

    monkeypatch.setattr(graph_wiring, "KuzuGraphClient", _raise)
    app = FastAPI()

    bind_graph_client(app)

    assert not hasattr(app.state, "graph_client")


def test_bind_kuzu_unhealthy_is_graceful_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unhealthy probe → no client bound and the client is closed."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "kuzu")
    created: list[_FakeKuzuClient] = []

    def _make(db_path: str) -> _FakeKuzuClient:
        client = _FakeKuzuClient(db_path, healthy=False)
        created.append(client)
        return client

    monkeypatch.setattr(graph_wiring, "KuzuGraphClient", _make)
    app = FastAPI()

    bind_graph_client(app)

    assert not hasattr(app.state, "graph_client")
    assert created and created[0].closed is True


def test_bind_neo4j_backend_leaves_client_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """backend=neo4j → the raising stub is never bound."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "neo4j")
    app = FastAPI()

    bind_graph_client(app)

    assert not hasattr(app.state, "graph_client")


def test_bind_unknown_backend_leaves_client_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown backend value → warning + unset, no exception."""
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "dgraph")
    app = FastAPI()

    bind_graph_client(app)

    assert not hasattr(app.state, "graph_client")


def test_bind_real_kuzu_when_extra_installed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """When the optional `kuzu` extra IS installed, a real client binds."""
    pytest.importorskip("kuzu")
    monkeypatch.setenv(GRAPH_BACKEND_ENV, "kuzu")
    monkeypatch.setenv(GRAPH_DB_PATH_ENV, str(tmp_path / "kuzu"))
    app = FastAPI()

    bind_graph_client(app)

    client = app.state.graph_client
    assert client.is_healthy() is True
    assert isinstance(client, KernelGraphClient)
    client.close()
