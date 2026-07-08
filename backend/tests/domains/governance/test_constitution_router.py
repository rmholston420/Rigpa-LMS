from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from rigpa.domains.governance.constitution import router as router_module
from rigpa.domains.governance.constitution.router import router


def build_client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_get_current_returns_genesis_version() -> None:
    client = build_client()
    response = client.get("/api/v1/governance/constitution/current")
    assert response.status_code == 200
    assert response.json()["version_number"] == 1


def test_get_versions_returns_a_list() -> None:
    client = build_client()
    response = client.get("/api/v1/governance/constitution/versions")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert response.json()[0]["version_number"] == 1


def test_get_version_1_returns_version_1() -> None:
    client = build_client()
    response = client.get("/api/v1/governance/constitution/versions/1")
    assert response.status_code == 200
    assert response.json()["version_number"] == 1


def test_diff_from_0_to_1_returns_http_422_from_query_validation() -> None:
    client = build_client()
    response = client.get("/api/v1/governance/constitution/diff?from_version=0&to_version=1")
    assert response.status_code == 422


def test_amend_without_proposed_yaml_field_returns_http_422() -> None:
    client = build_client()
    response = client.post("/api/v1/governance/constitution/amend", json={})
    assert response.status_code == 422


def test_amend_returns_challenge() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    assert response.status_code == 201
    body = response.json()
    assert "challenge_id" in body
    assert body["canonical_json"]
    assert body["instructions"]


def test_amend_sign_unknown_challenge_returns_http_404() -> None:
    client = build_client()
    response = client.post(
        f"/api/v1/governance/constitution/amend/{uuid4()}/sign",
        json={"jws_signature": "not-base64!!"},
    )
    assert response.status_code == 404


def test_amend_sign_with_tampered_jws_returns_http_403() -> None:
    client = build_client()
    create_response = client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    challenge_id = create_response.json()["challenge_id"]
    response = client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "not-base64!!"},
    )
    assert response.status_code == 403


def test_amend_sign_happy_path_returns_http_200(monkeypatch: pytest.MonkeyPatch) -> None:
    client = build_client()
    create_response = client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    challenge_id = create_response.json()["challenge_id"]

    class AlwaysValidVerifier:
        def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
            return True

    monkeypatch.setattr(router_module, "verifier", AlwaysValidVerifier())

    response = client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ratified"
    assert response.json()["version_number"] == 2


def test_amend_sign_replay_returns_http_409(monkeypatch: pytest.MonkeyPatch) -> None:
    client = build_client()
    create_response = client.post(
        "/api/v1/governance/constitution/amend",
        json={"proposed_yaml": "version: 2\nsummary: test amendment\n"},
    )
    challenge_id = create_response.json()["challenge_id"]

    class AlwaysValidVerifier:
        def verify(self, canonical_json: bytes, signature_b64: str) -> bool:
            return True

    monkeypatch.setattr(router_module, "verifier", AlwaysValidVerifier())

    first = client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/v1/governance/constitution/amend/{challenge_id}/sign",
        json={"jws_signature": "placeholder"},
    )
    assert second.status_code == 409
