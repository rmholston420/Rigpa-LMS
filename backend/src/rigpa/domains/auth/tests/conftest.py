"""
backend/src/rigpa/domains/auth/tests/conftest.py
────────────────────────────────────────────────
Shared async pytest fixtures for the auth domain.
All tests run against SQLite in-memory via aiosqlite.
No PostgreSQL, no real Redis, no real Ollama.
"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from rigpa.db.base import Base
from rigpa.domains.auth.models import User  # ensure table is registered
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
    """
    from rigpa.main import create_app  # noqa: PLC0415
    from rigpa.core.database import get_db  # noqa: PLC0415

    app = create_app()

    factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )

    async def override_get_db():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    # Wire in auth router for tests
    from rigpa.domains.auth.router import router as auth_router  # noqa: PLC0415
    app.include_router(auth_router, prefix="/api/v1/auth")

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
async def existing_user(db_session: AsyncSession) -> User:
    """A pre-existing active user inserted directly into the DB."""
    user = User(
        email="lama@rigpa.test",
        username="lama",
        hashed_password=hash_password("Rigpa2025!"),
        display_name="Test Lama",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
async def auth_headers(http_client, existing_user) -> dict[str, str]:
    """Bearer token headers for the existing_user fixture."""
    resp = await http_client.post(
        "/api/v1/auth/token",
        data={"username": "lama", "password": "Rigpa2025!"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
