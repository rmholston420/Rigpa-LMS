"""Tests for ``rigpa.domains.governance.mcp_tokens`` (Group I - Slice 1.I2).

Covers:

* ``MCPTokenClaims`` strict validation.
* ``mint_mcp_token`` claim shape, ttl handling, and input validation.
* ``decode_mcp_token`` happy path + every documented failure mode.
* ``require_mcp_token`` FastAPI dependency end-to-end via TestClient.
* ``POST /api/v1/governance/mcp/tokens`` integration.
"""

from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient
from pydantic import SecretStr

from rigpa.core.secrets import SecretSettings, load_secrets
from rigpa.domains.governance.mcp_tokens import (
    MCPTokenClaims,
    MCPTokenError,
    decode_mcp_token,
    mint_mcp_token,
    require_mcp_token,
)
from rigpa.domains.governance.mcp_tokens.service import ISSUER, JWT_ALGORITHM

pytestmark = pytest.mark.phase1


# Fixtures ---------------------------------------------------------------


@pytest.fixture
def secrets() -> SecretSettings:
    return SecretSettings(
        jwt_secret=SecretStr("unit-test-signing-secret"),
        constitution_ed25519_private_key_pem=SecretStr("not-used-here"),
        litellm_api_key=SecretStr(""),
        mcp_token_salt=SecretStr("salt"),
    )


# MCPTokenClaims ---------------------------------------------------------


def test_claims_scopes_splits_on_space() -> None:
    claims = MCPTokenClaims(
        iss=ISSUER,
        sub="u1",
        aud="audX",
        scope="read write admin",
        iat=1,
        exp=2,
        jti="j",
    )
    assert claims.scopes() == ["read", "write", "admin"]


def test_claims_scopes_empty_string_returns_empty_list() -> None:
    claims = MCPTokenClaims(iss=ISSUER, sub="u1", aud="audX", scope="", iat=1, exp=2, jti="j")
    assert claims.scopes() == []


def test_claims_rejects_extra_fields() -> None:
    with pytest.raises(Exception):
        MCPTokenClaims.model_validate(
            {
                "iss": ISSUER,
                "sub": "u",
                "aud": "a",
                "scope": "",
                "iat": 1,
                "exp": 2,
                "jti": "j",
                "rogue": "x",
            }
        )


# mint_mcp_token ---------------------------------------------------------


def _decode_raw(token: str, secret: str, aud: str) -> dict[str, Any]:
    return jwt.decode(
        token,
        secret,
        algorithms=[JWT_ALGORITHM],
        audience=aud,
        issuer=ISSUER,
    )


def test_mint_token_round_trip(secrets: SecretSettings) -> None:
    token = mint_mcp_token(
        sub="user-42",
        aud="echo-server",
        scope=["read", "write"],
        secrets=secrets,
        ttl_seconds=120,
    )
    raw = _decode_raw(token, secrets.jwt_secret.get_secret_value(), "echo-server")
    assert raw["iss"] == ISSUER
    assert raw["sub"] == "user-42"
    assert raw["aud"] == "echo-server"
    assert raw["scope"] == "read write"
    assert raw["exp"] - raw["iat"] == 120
    assert isinstance(raw["jti"], str) and raw["jti"]


def test_mint_token_empty_scope_yields_empty_string(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="a", scope=[], secrets=secrets, ttl_seconds=60)
    raw = _decode_raw(token, secrets.jwt_secret.get_secret_value(), "a")
    assert raw["scope"] == ""


def test_mint_token_rejects_empty_sub(secrets: SecretSettings) -> None:
    with pytest.raises(ValueError):
        mint_mcp_token(sub="", aud="a", scope=[], secrets=secrets)


def test_mint_token_rejects_empty_aud(secrets: SecretSettings) -> None:
    with pytest.raises(ValueError):
        mint_mcp_token(sub="u", aud="", scope=[], secrets=secrets)


def test_mint_token_rejects_nonpositive_ttl(secrets: SecretSettings) -> None:
    with pytest.raises(ValueError):
        mint_mcp_token(sub="u", aud="a", scope=[], secrets=secrets, ttl_seconds=0)


def test_mint_token_rejects_scope_with_space(secrets: SecretSettings) -> None:
    with pytest.raises(ValueError):
        mint_mcp_token(sub="u", aud="a", scope=["bad scope"], secrets=secrets)


def test_mint_token_unique_jti(secrets: SecretSettings) -> None:
    t1 = mint_mcp_token(sub="u", aud="a", scope=[], secrets=secrets)
    t2 = mint_mcp_token(sub="u", aud="a", scope=[], secrets=secrets)
    r1 = _decode_raw(t1, secrets.jwt_secret.get_secret_value(), "a")
    r2 = _decode_raw(t2, secrets.jwt_secret.get_secret_value(), "a")
    assert r1["jti"] != r2["jti"]


# decode_mcp_token -------------------------------------------------------


def test_decode_token_happy_path(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="srv", scope=["x"], secrets=secrets)
    claims = decode_mcp_token(token, expected_aud="srv", secrets=secrets)
    assert isinstance(claims, MCPTokenClaims)
    assert claims.sub == "u"
    assert claims.aud == "srv"
    assert claims.scopes() == ["x"]


def test_decode_token_empty_string_raises(secrets: SecretSettings) -> None:
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token("", expected_aud="srv", secrets=secrets)
    assert exc.value.reason == "missing_token"


def test_decode_token_wrong_audience(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="srv-A", scope=[], secrets=secrets)
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv-B", secrets=secrets)
    assert exc.value.reason == "invalid_audience"


def test_decode_token_bad_signature(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="srv", scope=[], secrets=secrets)
    other = SecretSettings(
        jwt_secret=SecretStr("different-secret"),
        constitution_ed25519_private_key_pem=SecretStr("x"),
    )
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv", secrets=other)
    assert exc.value.reason == "invalid_token"


def test_decode_token_expired(secrets: SecretSettings) -> None:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "sub": "u",
        "aud": "srv",
        "scope": "",
        "iat": now - 200,
        "exp": now - 100,
        "jti": "abc",
    }
    token = jwt.encode(payload, secrets.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv", secrets=secrets)
    assert exc.value.reason == "expired"


def test_decode_token_wrong_issuer(secrets: SecretSettings) -> None:
    now = int(time.time())
    payload = {
        "iss": "someone-else",
        "sub": "u",
        "aud": "srv",
        "scope": "",
        "iat": now,
        "exp": now + 60,
        "jti": "abc",
    }
    token = jwt.encode(payload, secrets.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv", secrets=secrets)
    assert exc.value.reason == "invalid_issuer"


def test_decode_token_missing_required_claim(secrets: SecretSettings) -> None:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "sub": "u",
        "aud": "srv",
        "scope": "",
        "iat": now,
        "exp": now + 60,
        # jti omitted
    }
    token = jwt.encode(payload, secrets.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv", secrets=secrets)
    assert exc.value.reason == "missing_claim"


def test_decode_token_insufficient_scope(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="srv", scope=["read"], secrets=secrets)
    with pytest.raises(MCPTokenError) as exc:
        decode_mcp_token(token, expected_aud="srv", secrets=secrets, required_scope="write")
    assert exc.value.reason == "insufficient_scope"


def test_decode_token_required_scope_present(secrets: SecretSettings) -> None:
    token = mint_mcp_token(sub="u", aud="srv", scope=["read", "write"], secrets=secrets)
    claims = decode_mcp_token(token, expected_aud="srv", secrets=secrets, required_scope="write")
    assert "write" in claims.scopes()


# require_mcp_token FastAPI dependency -----------------------------------


def _build_app(secrets: SecretSettings) -> FastAPI:
    app = FastAPI()

    dep = require_mcp_token(expected_aud="srv", required_scope="read")

    @app.get("/echo")
    async def echo(claims: MCPTokenClaims = Depends(dep)) -> dict[str, str]:
        return {"sub": claims.sub, "aud": claims.aud}

    app.dependency_overrides[load_secrets] = lambda: secrets
    return app


def test_dependency_accepts_valid_token(secrets: SecretSettings) -> None:
    app = _build_app(secrets)
    token = mint_mcp_token(sub="u-1", aud="srv", scope=["read"], secrets=secrets)
    with TestClient(app) as c:
        r = c.get("/echo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json() == {"sub": "u-1", "aud": "srv"}


def test_dependency_rejects_missing_header(secrets: SecretSettings) -> None:
    app = _build_app(secrets)
    with TestClient(app) as c:
        r = c.get("/echo")
    assert r.status_code == 401
    assert r.headers.get("WWW-Authenticate") == "Bearer"


def test_dependency_rejects_non_bearer(secrets: SecretSettings) -> None:
    app = _build_app(secrets)
    with TestClient(app) as c:
        r = c.get("/echo", headers={"Authorization": "Basic abc"})
    assert r.status_code == 401


def test_dependency_rejects_insufficient_scope(secrets: SecretSettings) -> None:
    app = _build_app(secrets)
    token = mint_mcp_token(sub="u", aud="srv", scope=["other"], secrets=secrets)
    with TestClient(app) as c:
        r = c.get("/echo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "insufficient_scope"


# POST /api/v1/governance/mcp/tokens -------------------------------------


@pytest.mark.asyncio
async def test_mint_endpoint_returns_token(
    client: AsyncClient,
    auth_headers: dict[str, str],
    secrets: SecretSettings,
) -> None:
    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[load_secrets] = lambda: secrets
    try:
        r = await client.post(
            "/api/v1/governance/mcp/tokens",
            headers=auth_headers,
            json={"aud": "demo-mcp", "scope": ["read", "write"], "ttl_seconds": 600},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["token_type"] == "Bearer"
        assert body["aud"] == "demo-mcp"
        assert body["scope"] == "read write"
        assert body["expires_in"] == 600
        claims = decode_mcp_token(body["access_token"], expected_aud="demo-mcp", secrets=secrets)
        assert claims.aud == "demo-mcp"
    finally:
        app.dependency_overrides.pop(load_secrets, None)


@pytest.mark.asyncio
async def test_mint_endpoint_requires_auth(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/governance/mcp/tokens",
        json={"aud": "x", "scope": [], "ttl_seconds": 60},
    )
    assert r.status_code in (401, 403)


@pytest.mark.asyncio
async def test_mint_endpoint_rejects_invalid_payload(
    client: AsyncClient,
    auth_headers: dict[str, str],
    secrets: SecretSettings,
) -> None:
    app = client._transport.app  # type: ignore[attr-defined]
    app.dependency_overrides[load_secrets] = lambda: secrets
    try:
        r = await client.post(
            "/api/v1/governance/mcp/tokens",
            headers=auth_headers,
            json={"aud": "", "scope": [], "ttl_seconds": 60},
        )
        assert r.status_code == 422
    finally:
        app.dependency_overrides.pop(load_secrets, None)
