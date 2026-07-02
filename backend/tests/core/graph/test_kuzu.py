"""Real-kuzu integration tests for :class:`KuzuGraphClient` (Slice C.1).

These reproduce the Collosus ``Binder exception: Cannot find property id for
a.`` failure and prove the schema-first fix: the client now declares the Note
node table and LINKS_TO rel table on connect, and ``add_edge`` MERGEs both
endpoint nodes as ``:Note`` before creating the typed edge.

Every test is guarded by ``importorskip("kuzu")`` so the backend-only suite
(without the optional ``graph`` extra) skips them cleanly.
"""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("kuzu")

from rigpa.core.graph.kuzu import KuzuGraphClient  # noqa: E402


def test_add_edge_writes_and_reads_back(tmp_path: Any) -> None:
    """add_edge must not raise (previously: Binder exception) and round-trip."""
    client = KuzuGraphClient(tmp_path / "kuzu")
    assert client.is_healthy() is True

    client.add_edge(
        from_id="uuid-a",
        to_id="uuid-b",
        rel_type="LINKS_TO",
        props={"anchor_text": "B", "created_at": "2026-07-02T00:00:00"},
    )

    rows = client.query_cypher(
        "MATCH (a:Note)-[r:LINKS_TO]->(b:Note) "
        "RETURN a.id AS src, b.id AS dst, r.anchor_text AS anchor"
    )
    assert rows == [{"src": "uuid-a", "dst": "uuid-b", "anchor": "B"}]
    client.close()


def test_cross_links_produce_two_edges(tmp_path: Any) -> None:
    """a->b and b->a mirror the Collosus Epsilon/Theta cross-link case."""
    client = KuzuGraphClient(tmp_path / "kuzu")

    client.add_edge(
        from_id="epsilon",
        to_id="theta",
        rel_type="LINKS_TO",
        props={"anchor_text": "Theta", "created_at": "2026-07-02T00:00:00"},
    )
    client.add_edge(
        from_id="theta",
        to_id="epsilon",
        rel_type="LINKS_TO",
        props={"anchor_text": "Epsilon", "created_at": "2026-07-02T00:00:01"},
    )

    rows = client.query_cypher(
        "MATCH (a:Note)-[r:LINKS_TO]->(b:Note) "
        "RETURN a.id AS src, b.id AS dst ORDER BY src"
    )
    assert rows == [
        {"src": "epsilon", "dst": "theta"},
        {"src": "theta", "dst": "epsilon"},
    ]
    client.close()


def test_reconnect_schema_init_is_idempotent(tmp_path: Any) -> None:
    """Re-opening the same db must not error on the pre-existing tables."""
    path = tmp_path / "kuzu"

    first = KuzuGraphClient(path)
    first.add_edge(
        from_id="a",
        to_id="b",
        rel_type="LINKS_TO",
        props={"anchor_text": "B", "created_at": "2026-07-02T00:00:00"},
    )
    first.close()

    second = KuzuGraphClient(path)
    assert second.is_healthy() is True  # re-runs DDL against existing tables
    second.add_edge(
        from_id="b",
        to_id="c",
        rel_type="LINKS_TO",
        props={"anchor_text": "C", "created_at": "2026-07-02T00:00:01"},
    )

    rows = second.query_cypher(
        "MATCH (a:Note)-[r:LINKS_TO]->(b:Note) RETURN count(r) AS n"
    )
    assert rows == [{"n": 2}]
    second.close()


def test_add_node_note_merges_idempotently(tmp_path: Any) -> None:
    """add_node(label='Note') MERGEs on id and returns the id."""
    client = KuzuGraphClient(tmp_path / "kuzu")

    node_id = client.add_node("Note", {"id": "note-1"})
    assert node_id == "note-1"
    # MERGE again: no duplicate row.
    assert client.add_node("Note", {"id": "note-1"}) == "note-1"

    rows = client.query_cypher("MATCH (n:Note) RETURN count(n) AS n")
    assert rows == [{"n": 1}]
    client.close()
