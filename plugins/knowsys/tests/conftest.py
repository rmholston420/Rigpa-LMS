"""Shared fixtures for the Knowsys plugin test suite.

Also ensures the repo root is on ``sys.path`` so tests under this
directory can import the top-level ``mcp_servers/`` package regardless
of whether pytest is invoked from the repo root or from
``plugins/knowsys/``.

Slice 2.12: the ``plugin`` fixture now pre-binds ``_session_factory``
to a no-op stub so ``plugin.startup(FastAPI())`` in existing lifecycle
tests does not try to import :mod:`rigpa.core.database` and construct
a real Postgres engine. Tests that need a real (in-memory) session
factory override the attribute before calling ``startup``.
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

# ``plugins/knowsys/tests/conftest.py`` → parents[3] is the repo root.
# Insert only if missing so we never clobber an operator-set order.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from rigpa_knowsys.plugin import KnowsysPlugin  # noqa: E402  — must follow sys.path fixup.


class _NullAsyncSession:
    """Minimal async-session stub used by lifecycle-only tests.

    Only the methods the Slice 2.12 handler touches on the happy path
    (``execute``/``add``/``commit``/``refresh``) are implemented, and
    they no-op. The stub is only reached if a test both calls
    ``plugin.startup(app)`` **and** publishes ``apex.intention.updated``
    without first swapping in a real session factory — which is not
    a supported flow.
    """

    async def __aenter__(self) -> _NullAsyncSession:  # noqa: D401 — protocol shim.
        return self

    async def __aexit__(self, *_exc: Any) -> None:  # noqa: ANN401 — protocol shim.
        return None

    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:  # noqa: ANN401
        msg = "_NullAsyncSession.execute called — inject a real factory for LMS-loop tests"
        raise RuntimeError(msg)

    def add(self, *_args: Any, **_kwargs: Any) -> None:  # noqa: ANN401
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, *_args: Any, **_kwargs: Any) -> None:  # noqa: ANN401
        return None


@asynccontextmanager
async def _null_session_context() -> AsyncIterator[_NullAsyncSession]:
    yield _NullAsyncSession()


def _null_session_factory() -> Any:  # noqa: ANN401 — stubs the sessionmaker call.
    return _null_session_context()


@pytest.fixture(autouse=True)
def _reset_event_bus() -> AsyncIterator[None] | Any:  # noqa: ANN401
    """Clear the shared in-process ``EventBus`` between tests.

    The kernel exposes a module-level singleton
    (:func:`rigpa.core.events.get_event_bus`). Without this fixture,
    Slice 2.12 subscriptions from one test would leak into the next,
    producing spurious ``knowsys.note.created`` emissions and
    duplicate handler dispatch.
    """
    from rigpa.core.events import get_event_bus

    get_event_bus().clear()
    yield
    get_event_bus().clear()


@pytest.fixture
def plugin() -> KnowsysPlugin:
    """Return a fresh :class:`KnowsysPlugin` instance for each test.

    The stubbed ``_session_factory`` keeps existing lifecycle tests
    (``test_startup_shutdown_round_trip``) hermetic — startup no longer
    reaches for the kernel database module. Tests that actually
    exercise the LMS-loop handler override ``plugin._session_factory``
    with an in-memory ``async_sessionmaker`` before calling ``startup``.
    """
    instance = KnowsysPlugin()
    instance._session_factory = _null_session_factory  # type: ignore[assignment]
    return instance
