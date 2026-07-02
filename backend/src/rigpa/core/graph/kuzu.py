"""rigpa.core.graph.kuzu — KuzuDB adapter (primary graph backend, ADR-017).

Group C — Slice 1.C2.

The adapter wraps an embedded KuzuDB database file. KuzuDB speaks Cypher and
runs in-process, which is ideal for the kernel's needs (no extra container,
no network hop, trivial backup — just copy the directory).

The ``kuzu`` package is **optional**: declared under
``[project.optional-dependencies] graph`` in ``backend/pyproject.toml``. To
enable, install with ``uv sync --extra graph``. When the dependency is not
installed the class still imports cleanly; construction raises a clear
:class:`RuntimeError` instead of an ``ImportError`` at module load time.

Identifier safety
-----------------
KuzuDB does not support parameter binding for node labels or relationship
types. Every label / type that flows from caller input is passed through
:func:`_validate_label` which enforces a strict ``^[A-Za-z_][A-Za-z0-9_]*$``
shape (ASCII only). Property dicts use Kuzu's native parameter binding via
the ``$key`` placeholder, so user data never gets concatenated into Cypher.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover — type-checking only
    import kuzu  # noqa: F401

__all__ = ["KuzuGraphClient", "KuzuNotInstalledError"]


_LABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class KuzuNotInstalledError(RuntimeError):
    """Raised when the ``kuzu`` package is missing.

    Install the optional graph extra::

        uv sync --extra graph
    """


def _validate_label(label: str, kind: str) -> str:
    """Validate a Cypher label/rel-type. Returns ``label`` if valid."""
    if not isinstance(label, str) or not _LABEL_RE.match(label):
        raise ValueError(
            f"Invalid {kind} {label!r}: must match ^[A-Za-z_][A-Za-z0-9_]*$ (ASCII)"
        )
    return label


class KuzuGraphClient:
    """Embedded KuzuDB :class:`~rigpa.core.graph.protocol.GraphClient`.

    Parameters
    ----------
    db_path:
        Filesystem path to the Kuzu database directory. Will be created if it
        does not exist.
    read_only:
        Open in read-only mode (useful for replicas / queries-only workers).

    Notes
    -----
    The Kuzu Python API is currently synchronous. Callers that need to invoke
    this client from an async context should dispatch to a thread executor.
    """

    def __init__(self, db_path: str | Path, *, read_only: bool = False) -> None:
        self._db_path = Path(db_path)
        self._read_only = read_only
        self._db: Any | None = None
        self._conn: Any | None = None

    # ── lifecycle ────────────────────────────────────────────────────────────

    def _ensure_connected(self) -> None:
        if self._conn is not None:
            return
        try:
            import kuzu  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover — env dependent
            raise KuzuNotInstalledError(
                "kuzu is not installed. Install the optional graph extra: "
                "uv sync --extra graph"
            ) from exc

        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = kuzu.Database(str(self._db_path), read_only=self._read_only)
        self._conn = kuzu.Connection(self._db)
        self._init_schema()

    def _init_schema(self) -> None:
        """Declare the Note node table and LINKS_TO rel table (schema-first).

        KuzuDB is strongly typed: nodes and edges cannot be written until their
        node/rel *tables* are declared. We create them idempotently on every
        connect (``IF NOT EXISTS`` is supported in kuzu 0.11.x). A read-only
        replica must never attempt schema writes, so DDL is skipped when
        ``self._read_only`` is set.
        """
        if self._read_only or self._conn is None:
            return
        self._conn.execute(
            "CREATE NODE TABLE IF NOT EXISTS Note(id STRING, PRIMARY KEY(id))"
        )
        self._conn.execute(
            "CREATE REL TABLE IF NOT EXISTS "
            "LINKS_TO(FROM Note TO Note, anchor_text STRING, created_at STRING)"
        )

    def close(self) -> None:
        # Kuzu Python bindings release resources on garbage collection; we just
        # drop our references so a subsequent _ensure_connected re-opens cleanly.
        self._conn = None
        self._db = None

    # ── GraphClient surface ──────────────────────────────────────────────────

    def query_cypher(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        self._ensure_connected()
        if self._conn is None:  # pragma: no cover
            raise RuntimeError("kuzu connection not established")
        result = self._conn.execute(cypher, parameters=params or {})
        rows: list[dict[str, Any]] = []
        # Kuzu's QueryResult exposes get_next() + has_next(); column names via
        # get_column_names(). We materialise eagerly for predictable semantics.
        try:
            columns = result.get_column_names()
        except AttributeError:  # pragma: no cover — older bindings
            columns = []
        while result.has_next():
            values = result.get_next()
            rows.append(dict(zip(columns, values, strict=False)))
        return rows

    def add_node(self, label: str, props: dict[str, Any]) -> str:
        _validate_label(label, "node label")
        # Caller can override id; default to a fresh UUID.
        node_id = str(props.get("id") or uuid.uuid4())
        if label == "Note":
            # The Note table (declared in _init_schema) holds only ``id``.
            # MERGE keeps repeated ingests idempotent; extra props are not part
            # of the Note schema and are intentionally ignored.
            self.query_cypher(
                "MERGE (n:Note {id: $id}) RETURN n.id AS id", {"id": node_id}
            )
            return node_id
        # Non-Note labels require their own CREATE NODE TABLE to be declared by
        # the caller before use (only Note is declared by this client).
        bound = {**props, "id": node_id}
        placeholders = ", ".join(f"{k}: ${k}" for k in bound)
        cypher = f"CREATE (n:{label} {{{placeholders}}}) RETURN n.id AS id"
        self.query_cypher(cypher, bound)
        return node_id

    def add_edge(
        self,
        from_id: str,
        to_id: str,
        rel_type: str,
        props: dict[str, Any] | None = None,
    ) -> None:
        _validate_label(rel_type, "relationship type")
        bound = {"_from": from_id, "_to": to_id, **(props or {})}
        prop_clause = ""
        if props:
            keys = ", ".join(f"{k}: ${k}" for k in props)
            prop_clause = f" {{{keys}}}"
        # KuzuDB is schema-first: an unlabeled MATCH cannot resolve ``a.id``.
        # MERGE both endpoints as :Note (creating them if absent — knowsys does
        # not pre-create endpoint nodes) then CREATE the typed edge. rel_type
        # must have a matching REL TABLE; only LINKS_TO is declared here.
        cypher = (
            "MERGE (a:Note {id: $_from}) "
            "MERGE (b:Note {id: $_to}) "
            f"CREATE (a)-[:{rel_type}{prop_clause}]->(b)"
        )
        self.query_cypher(cypher, bound)

    def is_healthy(self) -> bool:
        try:
            self._ensure_connected()
            self.query_cypher("RETURN 1 AS ok")
            return True
        except Exception:  # pragma: no cover — health probe must never raise
            return False
