"""
rigpa.domains.auth.tests.conftest
──────────────────────────────────
Shared pytest fixtures for the auth domain.

Database: sqlite+aiosqlite:///:memory:  (never touches PostgreSQL)
All fixtures are async and session-scoped where safe.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from rigpa.db.base import Base
from rigpa.domains.auth.models import User  # registers table in metadata
from rigpa.main import create_app

SQLITE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    """Fresh in-memory SQLite engine per test function."""
    engine = create_async_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine):
    """AsyncSession bound to the in-memory engine."""
    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def client(db_engine):
    """
    AsyncClient wired to the FastAPI app with the SQLite override.

    The app's get_db dependency is overridden to use the test engine.
    """
    from rigpa.core import database as db_module  # noqa: PLC0415

    app = create_app()

    # Override the session factory on the module singleton
    test_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    original_factory = db_module.AsyncSessionLocal
    db_module.AsyncSessionLocal = test_factory

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

    db_module.AsyncSessionLocal = original_factory


@pytest_asyncio.fixture(scope="function")
async def registered_user(client) -> dict:
    """Register a test user and return the response JSON."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "lama@rigpa.test",
            "display_name": "Test Lama",
            "password": "correct-horse-battery",
        },
    )
    assert resp.status_code == 201
    return resp.json()


@pytest_asyncio.fixture(scope="function")
async def auth_token(client, registered_user) -> str:
    """Obtain a valid JWT for the registered test user."""
    resp = await client.post(
        "/api/v1/auth/token",
        json={
            "email": "lama@rigpa.test",
            "password": "correct-horse-battery",
        },
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest_asyncio.fixture(scope="function")
async def auth_headers(auth_token) -> dict:
    """Authorization header dict for authenticated requests."""
    return {"Authorization": f"Bearer {auth_token}"}
