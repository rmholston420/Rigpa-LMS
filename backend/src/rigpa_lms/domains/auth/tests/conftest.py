"""
backend/src/rigpa/domains/auth/tests/conftest.py
────────────────────────────────────────────────
Shared async pytest fixtures for the auth domain.
All tests run against SQLite in-memory via aiosqlite.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from rigpa_lms.db.base import Base
from rigpa_lms.domains.auth.models import User
from rigpa_lms.core.security import hash_password

SQLITE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="function")
async def db_engine() -> AsyncGenerator[AsyncEngine, None]:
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
async def db_session(db_engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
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
async def http_client(db_engine: AsyncEngine) -> AsyncGenerator[AsyncClient, None]:
    """
    HTTPX AsyncClient wired to the FastAPI app with the SQLite DB overridden.
    """
    from rigpa_lms.main import create_app
    from rigpa_lms.core.database import get_session

    app = create_app()

    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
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
async def existing_user(db_engine: AsyncEngine) -> User:
    """
    A pre-existing active user inserted directly into the DB.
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
async def auth_headers(
    http_client: AsyncClient, existing_user: User
) -> dict[str, str]:
    """Bearer token headers for the existing_user fixture."""
    resp = await http_client.post(
        "/api/v1/auth/login",
        json={"email": "lama@example.com", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
