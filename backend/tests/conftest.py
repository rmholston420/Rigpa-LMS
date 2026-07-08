"""Core shared test fixtures for the Rigpa-v3 backend test suite.

All fixtures here are available to every test file under backend/tests/.
The test database is SQLite in-memory (aiosqlite) — no PostgreSQL required.
External services (Neo4j, Redis) are configured but will fail gracefully.

Password policy (from UserCreate validator):
  - min 8 chars, at least one uppercase, at least one digit.
All fixture passwords use the canonical: TestPass1!

Email domain: always @example.com — email-validator >=2.0 rejects .local TLDs
by default (deliverability check).  example.com is an IANA-reserved domain
that every compliant validator accepts unconditionally.
"""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool

from rigpa.main import create_app
from rigpa.core.database import get_session
from rigpa.db.base import Base

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"
TEST_PASSWORD = "TestPass1!"


@pytest.fixture(scope="session")
def test_settings():
    from rigpa.core.config import Settings
    return Settings(
        database_url=TEST_DB_URL,
        secret_key="test-secret-key-32-chars-minimum!!",
        rigpa_env="test",
        rigpa_plugin_neurolink_enabled=False,
        neo4j_uri="bolt://localhost:7687",
        redis_url="redis://localhost:6379",
    )


@pytest_asyncio.fixture(scope="session")
async def test_engine(test_settings):  # noqa: ARG001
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
    async_session = async_sessionmaker(test_engine, expire_on_commit=False)
    async with async_session() as session:
        yield session


@pytest_asyncio.fixture
async def client(test_settings, test_engine):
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

    Uses @example.com — IANA-reserved, always accepted by email-validator.
    Password satisfies all three validators: len>=8, uppercase, digit.
    """
    unique = uuid.uuid4().hex[:8]
    email = f"fixture-{unique}@example.com"
    username = f"fixture_{unique}"

    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": TEST_PASSWORD},
    )
    assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
import pytest

@pytest.fixture
def anyio_backend() -> str:
    """
    Pin AnyIO's backend selection to asyncio for backend tests.

    Our async stack (FastAPI, HTTPX, SQLAlchemy async engine, sqlite+aiosqlite)
    is built on asyncio, not Trio. AnyIO's pytest plugin can parametrize tests
    across multiple backends; constraining it to 'asyncio' avoids running
    asyncio-only code under non-asyncio event loops.
    """
    return "asyncio"
