"""Phase 1 Group C — Slice 1.C2 contract tests for :mod:`rigpa.core.graph`.

Live KuzuDB / Neo4j behaviour is exercised on Colossus (where the optional
``graph`` extra is installed and a real DB directory is present). These tests
cover what runs cleanly in the sandbox: the Protocol shape, label validator,
and the stub adapters' import surface.
"""

from __future__ import annotations

import pytest

from rigpa.core.graph import GraphClient, KuzuGraphClient, Neo4jGraphClient
from rigpa.core.graph.kuzu import KuzuNotInstalledError, _validate_label
from rigpa.core.graph.neo4j import Neo4jBackendNotConfigured


@pytest.mark.phase1
class TestGraphClientProtocol:
    """ADR-017: :class:`GraphClient` is a runtime-checkable Protocol."""

    def test_kuzu_client_satisfies_protocol(self, tmp_path) -> None:
        client = KuzuGraphClient(tmp_path / "graph.kuzu")
        assert isinstance(client, GraphClient)

    def test_neo4j_client_satisfies_protocol(self) -> None:
        assert isinstance(Neo4jGraphClient(), GraphClient)

    def test_incomplete_class_fails_isinstance(self) -> None:
        class Incomplete:
            def query_cypher(self, c, p=None):  # type: ignore[no-untyped-def]
                return []

            # missing: add_node, add_edge, is_healthy, close

        assert not isinstance(Incomplete(), GraphClient)


@pytest.mark.phase1
class TestLabelValidator:
    """Labels and rel-types interpolate into Cypher; the validator defangs SQLi."""

    @pytest.mark.parametrize(
        "label",
        ["User", "Concept", "_internal", "axiom_v2", "A1_b2", "MERGE_RULE"],
    )
    def test_accepts_safe_labels(self, label: str) -> None:
        assert _validate_label(label, "node label") == label

    @pytest.mark.parametrize(
        "label",
        [
            "",
            "1Concept",  # leading digit
            "User Name",  # space
            "User;DROP TABLE users",
            "User`",
            "Concept-v2",  # hyphen
            "概念",  # non-ASCII
            "café",  # non-ASCII letter
        ],
    )
    def test_rejects_unsafe_labels(self, label: str) -> None:
        with pytest.raises(ValueError, match="Invalid"):
            _validate_label(label, "node label")


@pytest.mark.phase1
class TestKuzuClientLazyImport:
    """The Kuzu adapter must not import ``kuzu`` at module load.

    A fresh ``uv sync`` (without the ``graph`` extra) must still let the
    kernel start; the import error is deferred until the first call.
    """

    def test_construction_is_side_effect_free(self, tmp_path) -> None:
        client = KuzuGraphClient(tmp_path / "graph.kuzu")
        # No DB connection yet; private handles are still ``None``.
        assert client._db is None
        assert client._conn is None

    def test_is_healthy_returns_false_when_kuzu_missing(
        self, tmp_path, monkeypatch
    ) -> None:
        """If kuzu is not installed, is_healthy must return False, never raise."""
        client = KuzuGraphClient(tmp_path / "graph.kuzu")

        # Force the import path to fail regardless of whether the optional
        # extra happens to be installed in this environment.
        import builtins

        real_import = builtins.__import__

        def _fail_kuzu(name, *a, **kw):  # type: ignore[no-untyped-def]
            if name == "kuzu":
                raise ImportError("simulated: kuzu not installed")
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", _fail_kuzu)
        assert client.is_healthy() is False

    def test_query_cypher_raises_when_kuzu_missing(
        self, tmp_path, monkeypatch
    ) -> None:
        client = KuzuGraphClient(tmp_path / "graph.kuzu")

        import builtins

        real_import = builtins.__import__

        def _fail_kuzu(name, *a, **kw):  # type: ignore[no-untyped-def]
            if name == "kuzu":
                raise ImportError("simulated: kuzu not installed")
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", _fail_kuzu)
        with pytest.raises(KuzuNotInstalledError):
            client.query_cypher("RETURN 1")


@pytest.mark.phase1
class TestNeo4jStub:
    """The Neo4j adapter is a stub: import is safe, use raises."""

    def test_construction_is_cheap(self) -> None:
        client = Neo4jGraphClient(uri="bolt://localhost:7687")
        assert client._uri == "bolt://localhost:7687"

    def test_is_healthy_returns_false(self) -> None:
        assert Neo4jGraphClient().is_healthy() is False

    def test_close_is_noop(self) -> None:
        # Should not raise.
        Neo4jGraphClient().close()

    @pytest.mark.parametrize(
        "method, args",
        [
            ("query_cypher", ("RETURN 1", None)),
            ("add_node", ("Concept", {"k": "v"})),
            ("add_edge", ("a", "b", "REL", None)),
        ],
    )
    def test_methods_raise_not_configured(self, method, args) -> None:
        client = Neo4jGraphClient()
        with pytest.raises(Neo4jBackendNotConfigured):
            getattr(client, method)(*args)
