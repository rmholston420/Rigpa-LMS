"""pgvector-backed implementation of :class:`VectorStore` (ADRs 019, 036).

Phase 1 scaffold. The schema for each collection is::

    CREATE TABLE IF NOT EXISTS <collection> (
        id      TEXT PRIMARY KEY,
        vector  VECTOR(<dim>),
        payload JSONB NOT NULL DEFAULT '{}'::jsonb
    );
    CREATE INDEX IF NOT EXISTS <collection>_vec_ivfflat
        ON <collection> USING ivfflat (vector vector_cosine_ops) WITH (lists = 100);

The ``vector`` extension is created in the kernel bootstrap migration
(``0001_kernel_bootstrap``, Group C). This module does NOT create
collections eagerly; the first :meth:`upsert` for a collection creates the
table and the IVFFlat index lazily. Production code SHOULD pre-create
collections at deploy time so the IVFFlat ``lists`` parameter can be tuned.

NOTE: this is a deliberately minimal Phase 1 scaffold. The full caller wiring
lands in Phase 2 (Knowsys plugin) which is the first heavy consumer.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from rigpa.core.vectors.protocol import VectorStore

_IDENT_LEADING = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
_IDENT_REST = _IDENT_LEADING | frozenset("0123456789")


def _validate_identifier(name: str) -> str:
    """Reject collection names that aren't safe to interpolate into DDL.

    SQLAlchemy ``text()`` does not parameterise identifiers; we restrict
    collection names to **ASCII** ``[A-Za-z_][A-Za-z0-9_]{0,62}`` to defang
    SQL injection through the collection argument. Unicode letters are
    deliberately rejected — ``str.isalpha()`` would accept ``é`` / ``ï``
    which Postgres folds in surprising ways and may bypass identifier
    quoting in some drivers.
    """
    if not name or len(name) > 63:
        raise ValueError(f"invalid collection name (length): {name!r}")
    if name[0] not in _IDENT_LEADING:
        raise ValueError(f"invalid collection name (leading char): {name!r}")
    for ch in name[1:]:
        if ch not in _IDENT_REST:
            raise ValueError(f"invalid collection name (char {ch!r}): {name!r}")
    return name


class PgVectorStore(VectorStore):
    """pgvector implementation of the :class:`VectorStore` Protocol."""

    def __init__(self, engine: AsyncEngine, default_dim: int = 1536) -> None:
        """Initialise the store.

        Args:
            engine: An async SQLAlchemy engine pointing at the Phase 1
                Postgres (TimescaleDB image with the ``vector`` extension).
            default_dim: Default vector dimensionality for collections
                created lazily by :meth:`upsert`. Override per-collection
                by pre-creating the table at deploy time.
        """
        self._engine = engine
        self._default_dim = default_dim

    async def _ensure_collection(self, collection: str, dim: int) -> None:
        col = _validate_identifier(collection)
        async with self._engine.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE TABLE IF NOT EXISTS {col} ("
                    "id TEXT PRIMARY KEY, "
                    f"vector vector({dim}), "
                    "payload JSONB NOT NULL DEFAULT '{}'::jsonb)"
                )
            )
            await conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS {col}_vec_ivfflat "
                    f"ON {col} USING ivfflat (vector vector_cosine_ops) "
                    "WITH (lists = 100)"
                )
            )

    async def upsert(
        self,
        collection: str,
        id: str,
        vector: list[float],
        payload: dict[str, Any],
    ) -> None:
        col = _validate_identifier(collection)
        await self._ensure_collection(col, dim=len(vector) or self._default_dim)
        vec_literal = "[" + ",".join(repr(float(x)) for x in vector) + "]"
        async with self._engine.begin() as conn:
            await conn.execute(
                text(
                    f"INSERT INTO {col} (id, vector, payload) "
                    "VALUES (:id, CAST(:vec AS vector), CAST(:payload AS jsonb)) "
                    "ON CONFLICT (id) DO UPDATE "
                    f"  SET vector = EXCLUDED.vector, payload = EXCLUDED.payload"
                ),
                {"id": id, "vec": vec_literal, "payload": json.dumps(payload)},
            )

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filter: dict[str, Any] | None = None,  # noqa: A002
    ) -> list[dict[str, Any]]:
        col = _validate_identifier(collection)
        vec_literal = "[" + ",".join(repr(float(x)) for x in query_vector) + "]"
        params: dict[str, Any] = {"vec": vec_literal, "limit": int(limit)}
        where_clause = ""
        if filter:
            # Backend-agnostic key/value equality filter against the payload JSONB.
            # Each (k, v) becomes:  payload @> '{"k": v}'::jsonb
            checks = []
            for i, (k, v) in enumerate(filter.items()):
                pname = f"f{i}"
                checks.append(f"payload @> CAST(:{pname} AS jsonb)")
                params[pname] = json.dumps({k: v})
            where_clause = " WHERE " + " AND ".join(checks)
        sql = (
            f"SELECT id, payload, 1 - (vector <=> CAST(:vec AS vector)) AS score "
            f"FROM {col}{where_clause} "
            "ORDER BY vector <=> CAST(:vec AS vector) "
            "LIMIT :limit"
        )
        async with self._engine.connect() as conn:
            result = await conn.execute(text(sql), params)
            rows = result.mappings().all()
        return [
            {"id": row["id"], "score": float(row["score"]), "payload": row["payload"]}
            for row in rows
        ]

    async def delete(self, collection: str, id: str) -> None:
        col = _validate_identifier(collection)
        async with self._engine.begin() as conn:
            await conn.execute(
                text(f"DELETE FROM {col} WHERE id = :id"),
                {"id": id},
            )

    async def is_healthy(self) -> bool:
        try:
            async with self._engine.connect() as conn:
                result = await conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                )
                row = result.first()
                return row is not None
        except Exception:  # noqa: BLE001 - health probe must never raise
            return False
