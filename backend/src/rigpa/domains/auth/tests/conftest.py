"""
backend/src/rigpa/domains/auth/tests/conftest.py
────────────────────────────────────────────────
Shared async pytest fixtures for the auth domain.
All tests run against SQLite in-memory via aiosqlite.

Notes:
- All email addresses use @example.com — pydantic email-validator rejects
  reserved/special-use TLDs like .local and .test.
- existing_user is inserted via the same engine that http_client uses so
  both see the same in-memory database.
"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from rigpa.db.base import Base
from rigpa.domains.auth.models import User
from rigpa.core.security import hash_password

SQLITE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="function")
async def db_engine():
    """Fresh SQLite in-memory engine per test function."""
    engine = create_async_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture(scope="function")
async def db_session(db_engine) -> AsyncSession:
    """Async session bound to the in-memory SQLite engine."""
    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    async with factory() as session:
        yield session


@pytest.fixture(scope="function")
async def http_client(db_engine):
    """
    HTTPX AsyncClient wired to the FastAPI app with the SQLite DB overridden.
    Uses the same db_engine as existing_user so inserts are visible to the app.
    """
    from rigpa.main import create_app
    from rigpa.core.database import get_session

    app = create_app()

    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )

    async def override_get_session():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def existing_user(db_engine) -> User:
    """
    A pre-existing active user inserted directly into the DB.
    Uses db_engine (not db_session) so it is committed and visible to
    the http_client fixture which shares the same engine.

    Email uses @example.com — pydantic rejects .test/.local TLDs.
    """
    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        user = User(
            email="lama@example.com",
            username="lama",
            hashed_password=hash_password("Rigpa2025!"),
            display_name="Test Lama",
            is_active=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def auth_headers(http_client, existing_user) -> dict[str, str]:
    """Bearer token headers for the existing_user fixture."""
    resp = await http_client.post(
        "/api/v1/auth/login",
        json={"email": "lama@example.com", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
