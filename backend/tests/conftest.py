"""Core shared test fixtures for the Rigpa-v3 backend test suite.

All fixtures here are available to every test file under backend/tests/.
The test database is SQLite in-memory (aiosqlite) — no PostgreSQL required.
External services (Neo4j, Redis) are configured but will fail gracefully.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool

from rigpa.main import create_app
from rigpa.core.database import get_session
from rigpa.db.base import Base

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def test_settings():
    """Override Settings for the test session — SQLite, no real hardware."""
    from rigpa.core.config import Settings

    return Settings(
        database_url=TEST_DB_URL,
        secret_key="test-secret-key-32-chars-minimum!!",
        rigpa_env="test",
        rigpa_plugin_neurolink_enabled=False,
        neo4j_uri="bolt://localhost:7687",   # graceful failure expected
        redis_url="redis://localhost:6379",   # graceful failure expected
    )


@pytest_asyncio.fixture(scope="session")
async def test_engine(test_settings):  # noqa: ARG001
    """Session-scoped async engine backed by SQLite :memory:.

    Creates all tables once per test session and drops them at teardown.
    Using StaticPool ensures the same in-memory database is shared across
    all connections within the session.
    """
    engine = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    """Function-scoped async SQLAlchemy session.

    Each test gets a fresh session. expire_on_commit=False prevents
    lazy-load errors when accessing attributes after session close.
    """
    async_session = async_sessionmaker(test_engine, expire_on_commit=False)
    async with async_session() as session:
        yield session


@pytest_asyncio.fixture
async def client(test_settings, test_engine):
    """Function-scoped HTTPX AsyncClient wired to the FastAPI test app.

    The ``get_session`` dependency is overridden to use the in-memory SQLite
    engine so that no live database is required.
    """
    app = create_app()

    async_session = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session():
        async with async_session() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    """Register a fresh test user and return valid Bearer auth headers.

    Uses a unique email per invocation so parallel tests do not collide.
    """
    import uuid

    unique = uuid.uuid4().hex[:8]
    email = f"fixture-{unique}@test.local"
    username = f"fixture_{unique}"
    password = "FixturePass!99"

    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": password},
    )
    assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
