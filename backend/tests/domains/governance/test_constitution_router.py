from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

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


def test_amend_without_jws_signature_field_returns_http_422() -> None:
    client = build_client()
    response = client.post("/api/v1/governance/constitution/amend", json={})
    assert response.status_code == 422


def test_amend_sign_with_tampered_jws_returns_http_403() -> None:
    client = build_client()
    response = client.post(
        "/api/v1/governance/constitution/amend/abc/sign",
        json={"jws_signature": "not-base64!!"},
    )
    assert response.status_code == 403
