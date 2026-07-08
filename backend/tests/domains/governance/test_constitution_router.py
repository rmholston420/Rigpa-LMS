from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from rigpa.core.database import get_session
from rigpa.domains.governance.constitution import router as router_module
from rigpa.domains.governance.constitution.models import ConstitutionAmendment
from rigpa.domains.governance.constitution.router import router

pytestmark = pytest.mark.anyio("asyncio")

SQLITE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="function")
async def db_engine() -> AsyncGenerator[AsyncEngine, None]:
    engine = create_async_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    async with engine.begin() as conn:
        from rigpa.domains.governance.constitution.models import ConstitutionAmendment

        await conn.run_sync(ConstitutionAmendment.__table__.create)
    yield engine
    async with engine.begin() as conn:
        from rigpa.domains.governance.constitution.models import ConstitutionAmendment

        await conn.run_sync(ConstitutionAmendment.__table__.drop)
    await engine.dispose()


@pytest.fixture(scope="function")
async def session_factory(
    db_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )


@pytest.fixture(scope="function")
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


@pytest.fixture(scope="function")
async def client(
    db_engine: AsyncEngine,
) -> AsyncGenerator[AsyncClient, None]:
    app = FastAPI()
    app.include_router(router)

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
    ) as c:
        yield c

    app.dependency_overrides.clear()


async def test_get_current_returns_genesis_version(client: AsyncClient) -> None:
    response = await client.get("/api/v1/governance/constitution/current")
    assert response.status_code == 200
    assert response.json()["version_number"] == 1


async def test_get_versions_returns_a_list(client: AsyncClient) -> None:
    response = await client.get("/api/v1/governance/constitution/versions")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert response.json()[0]["version_number"] == 1


async def test_get_version_1_returns_version_1(client: AsyncClient) -> None:
    response = await client.get("/api/v1/governance/constitution/versions/1")
    assert response.status_code == 200
    assert response.json()["version_number"] == 1


async def test_diff_from_0_to_1_returns_http_422_from_query_validation(
    client: AsyncClient,
) -> None:
    response = await client.get("/api/v1/governance/constitution/diff?from_version=0&to_version=1")
    assert response.status_code == 422


async def test_amend_without_proposed_yaml_field_returns_http_422(
    client: AsyncClient,
) -> None:
    response = await client.post("/api/v1/governance/constitution/amend", json={})
    assert response.status_code == 422


async def test_amend_returns_persisted_challenge(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    response = await client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert response.status_code == 201
    body = response.json()
    assert "challenge_id" in body
    assert body["canonical_json"]
    assert body["instructions"]

    challenge_id = UUID(body["challenge_id"])
    amendment = await db_session.scalar(
        select(ConstitutionAmendment).where(ConstitutionAmendment.challenge_id == challenge_id)
    )
    assert amendment is not None
    assert amendment.status == "pending"
    assert amendment.proposed_version_number == 2


async def test_amend_sign_unknown_challenge_returns_http_404(
    client: AsyncClient,
) -> None:
    response = await client.post(
        f"/api/v1/governance/constitution/amend/{uuid4()}/sign",
        json={"jws_signature": "not-base64!!"},
    )
    assert response.status_code == 404


async def test_amend_sign_with_tampered_jws_returns_http_403(
    client: AsyncClient,
) -> None:
    create_response = await client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert create_response.status_code == 201
    challenge_id = create_response.json()["challenge_id"]

    response = await client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "not-base64!!"},
    )
    assert response.status_code == 403


async def test_amend_sign_happy_path_returns_http_200(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_response = await client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert create_response.status_code == 201
    challenge_id = create_response.json()["challenge_id"]

    class AlwaysValidVerifier:
        def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
            return True

    monkeypatch.setattr(router_module, "verifier", AlwaysValidVerifier())

    response = await client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ratified"
    assert response.json()["version_number"] == 2

    amendment = await db_session.scalar(
        select(ConstitutionAmendment).where(
            ConstitutionAmendment.challenge_id == UUID(challenge_id)
        )
    )
    assert amendment is not None
    assert amendment.status == "ratified"
    assert amendment.jws_signature == "placeholder"
    assert amendment.completed_at is not None


async def test_amend_sign_replay_returns_http_409(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_response = await client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert create_response.status_code == 201
    challenge_id = create_response.json()["challenge_id"]

    class AlwaysValidVerifier:
        def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
            return True

    monkeypatch.setattr(router_module, "verifier", AlwaysValidVerifier())

    first = await client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert first.status_code == 200

    second = await client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert second.status_code == 409


async def test_amend_sign_expired_returns_http_410(
    client: AsyncClient,
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_response = await client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert create_response.status_code == 201
    challenge_id = UUID(create_response.json()["challenge_id"])

    amendment = await db_session.scalar(
        select(ConstitutionAmendment).where(ConstitutionAmendment.challenge_id == challenge_id)
    )
    assert amendment is not None
    amendment.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    class AlwaysValidVerifier:
        def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
            return True

    monkeypatch.setattr(router_module, "verifier", AlwaysValidVerifier())

    response = await client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert response.status_code == 410

    async with session_factory() as verify_session:
        refreshed = await verify_session.scalar(
            select(ConstitutionAmendment).where(
                ConstitutionAmendment.challenge_id == challenge_id
            )
        )
        assert refreshed is not None
        assert refreshed.status == "expired"
        assert refreshed.completed_at is not None
