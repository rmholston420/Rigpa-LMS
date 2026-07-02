"""Slice 4.6 integration — knowsys ``/search`` returns 200 once bound.

Exercises the kernel binding end-to-end against the real knowsys search
router over an in-memory SQLite database:

* with a gnosis provider bound via
  :func:`rigpa.plugins.embedding_wiring.bind_embedding_provider`, the
  endpoint returns **200** (not its built-in 503), with the documented
  envelope shape (``degraded=true`` pre-Slice-4.5 because
  ``notes_embeddings`` is empty);
* with NO provider bound, the endpoint preserves its 503 self-guard.

SQLite compatibility shims mirror ``test_retrieval.py`` / ``test_ingest.py``:
``TSVECTOR → TEXT``, ``Vector → BLOB``, strip ``Computed`` clauses.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from rigpa.core.database import get_session
from rigpa.db.base import Base
from rigpa.plugins.embedding_wiring import bind_embedding_provider
from rigpa.plugins.registry import PluginRegistry
from rigpa_gnosis.plugin import GnosisPlugin
from rigpa_knowsys.db import register_models
from rigpa_knowsys.routers.search import (
    get_embedding_service as knowsys_get_embedding_service,
)
from rigpa_knowsys.routers.search import router as search_router
from rigpa_knowsys.services.embedding_protocol import EmbeddingService
from tests.mocks.mock_embedding_service import MockEmbeddingService
from sqlalchemy import event
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@compiles(TSVECTOR, "sqlite")  # type: ignore[misc]
def _compile_tsvector_sqlite(_type: TSVECTOR, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(Vector, "sqlite")  # type: ignore[misc]
def _compile_vector_sqlite(_type: Vector, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(CreateColumn, "sqlite")  # type: ignore[misc]
def _compile_create_column_sqlite(element: CreateColumn, compiler: object, **kw: object) -> str:
    column = element.element
    if column.computed is not None:
        computed = column.computed
        column.computed = None
        try:
            return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]
        finally:
            column.computed = computed
    return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function(  # type: ignore[attr-defined]
        "now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat()
    )
    dbapi_conn.create_function(  # type: ignore[attr-defined]
        "gen_random_uuid", 0, lambda: str(_uuid.uuid4())
    )


@pytest_asyncio.fixture
async def test_engine() -> AsyncIterator[object]:
    register_models()
    engine = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(engine.sync_engine, "connect", _install_sqlite_functions)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    event.remove(engine.sync_engine, "connect", _install_sqlite_functions)
    await engine.dispose()


def _build_app(test_engine: object) -> FastAPI:
    app = FastAPI()
    app.include_router(search_router, prefix="/api/v1/knowsys")

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session
    return app


@pytest.mark.asyncio
async def test_bind_registers_override_and_app_state(test_engine: object) -> None:
    """bind_embedding_provider installs the knowsys override + app.state."""
    app = _build_app(test_engine)

    gnosis = GnosisPlugin()
    await gnosis.startup(app)
    registry = PluginRegistry()
    registry.register(gnosis)

    bind_embedding_provider(app, registry)

    assert knowsys_get_embedding_service in app.dependency_overrides
    bound = app.dependency_overrides[knowsys_get_embedding_service]()
    assert isinstance(bound, EmbeddingService)
    assert isinstance(app.state.embedding_service, EmbeddingService)
    assert app.state.embedding_service is gnosis.get_embedding_service()


@pytest.mark.asyncio
async def test_search_returns_200_when_provider_bound(test_engine: object) -> None:
    """With gnosis bound, /search returns 200 (degraded=true pre-4.5)."""
    app = _build_app(test_engine)

    gnosis = GnosisPlugin()
    await gnosis.startup(app)
    registry = PluginRegistry()
    registry.register(gnosis)

    bind_embedding_provider(app, registry)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/api/v1/knowsys/search",
            json={"query": "vault sync", "top_k": 5},
        )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "results" in body and isinstance(body["results"], list)
    assert "retrieval_duration_ms" in body
    assert body["degraded"] is True  # notes_embeddings empty until Slice 4.5


@pytest.mark.asyncio
async def test_search_returns_503_when_provider_absent(test_engine: object) -> None:
    """With no provider bound, the endpoint preserves its 503 self-guard."""
    app = _build_app(test_engine)

    # Graceful no-op: empty registry leaves the built-in dependency intact.
    bind_embedding_provider(app, PluginRegistry())

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/api/v1/knowsys/search",
            json={"query": "vault sync", "top_k": 5},
        )

    assert resp.status_code == 503, resp.text


# ---------------------------------------------------------------------------
# Regression: the dependency override must expose NO deep-copied parameter
# default (would-be 500 under the LIVE ONNX backend). See the historical bug
# where the override was ``lambda svc=service: svc`` — FastAPI treated ``svc``
# as a query param and called ``deepcopy(field.default)`` on every request,
# raising ``TypeError: cannot pickle ...InferenceSession`` for the live model.
# A bare ``lambda: service`` has no signature params, so nothing is deepcopied.
# ---------------------------------------------------------------------------


class _UnpicklableEmbeddingService(MockEmbeddingService):
    """EmbeddingService that refuses to be deep-copied.

    Mimics gnosis's live ColBERT/fastembed service, which holds an
    ``onnxruntime.InferenceSession`` that cannot be pickled/deep-copied.
    Subclasses the deterministic mock so ``embed`` / ``embed_tokens``
    still work and Protocol conformance holds; only ``__deepcopy__`` is
    overridden to raise, exactly as ``deepcopy`` would on the ONNX
    session.
    """

    def __deepcopy__(self, _memo: object) -> "_UnpicklableEmbeddingService":
        raise TypeError(
            "cannot pickle 'onnxruntime.capi.onnxruntime_pybind11_state."
            "InferenceSession' object"
        )


class _StubEmbeddingProvider:
    """Minimal plugin advertising the ``embedding`` capability."""

    name = "stub_embedding_provider"
    version = "0.0.0"
    requires: tuple[str, ...] = ()
    provides: tuple[str, ...] = ("embedding",)
    kernel_compat = ">=0.1,<1.0"

    def __init__(self) -> None:
        self._service = _UnpicklableEmbeddingService()

    async def startup(self, app: FastAPI) -> None:  # pragma: no cover - trivial
        return None

    async def shutdown(self) -> None:  # pragma: no cover - trivial
        return None

    async def health_check(self) -> dict[str, object]:  # pragma: no cover - trivial
        return {"status": "ok"}

    def get_embedding_service(self) -> _UnpicklableEmbeddingService:
        return self._service


@pytest.mark.asyncio
async def test_search_does_not_500_with_unpicklable_service(test_engine: object) -> None:
    """Override must not deepcopy the (unpicklable) live service per request.

    Would FAIL with the old ``lambda svc=service: svc`` override (500,
    ``cannot pickle ... InferenceSession``) and PASS with the bare
    ``lambda: service`` closure — without needing fastembed/onnxruntime.
    """
    app = _build_app(test_engine)

    registry = PluginRegistry()
    registry.register(_StubEmbeddingProvider())

    bind_embedding_provider(app, registry)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        resp = await client.post(
            "/api/v1/knowsys/search",
            json={"query": "vault sync", "top_k": 5},
        )

    # The bug surfaced as a 500 with a deepcopy/pickle TypeError in the body.
    assert resp.status_code != 500, resp.text
    assert "cannot pickle" not in resp.text
    assert "deepcopy" not in resp.text
    # A correctly-wired override drives the endpoint to its normal 200
    # envelope (degraded=true — notes_embeddings empty on this engine).
    assert resp.status_code == 200, resp.text
