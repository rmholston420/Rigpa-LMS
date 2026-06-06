"""
HTTP integration tests for /api/v1/gutoe/* endpoints.
"""
from __future__ import annotations

import pytest


# ── health ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_gutoe_health_200(client, auth_headers):
    resp = await client.get("/api/v1/gutoe/health", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["domain"] == "gutoe"
    assert body["status"] == "ok"


@pytest.mark.asyncio
async def test_gutoe_health_no_auth(client):
    # health is unauthenticated
    resp = await client.get("/api/v1/gutoe/health")
    assert resp.status_code == 200


# ── axioms list ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_axioms_200(client, auth_headers):
    resp = await client.get("/api/v1/gutoe/axioms", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "axiom_sets" in body
    assert "default" in body["axiom_sets"]


@pytest.mark.asyncio
async def test_list_axioms_requires_auth(client):
    resp = await client.get("/api/v1/gutoe/axioms")
    assert resp.status_code in (401, 403)


@pytest.mark.asyncio
async def test_list_axioms_contains_strict(client, auth_headers):
    resp = await client.get("/api/v1/gutoe/axioms", headers=auth_headers)
    assert "strict" in resp.json()["axiom_sets"]


@pytest.mark.asyncio
async def test_list_axioms_contains_permissive(client, auth_headers):
    resp = await client.get("/api/v1/gutoe/axioms", headers=auth_headers)
    assert "permissive" in resp.json()["axiom_sets"]


# ── pipeline stages ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_pipeline_stages_200(client, auth_headers):
    resp = await client.get("/api/v1/gutoe/pipeline/stages", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "stages" in body
    assert isinstance(body["stages"], list)


@pytest.mark.asyncio
async def test_list_pipeline_stages_requires_auth(client):
    resp = await client.get("/api/v1/gutoe/pipeline/stages")
    assert resp.status_code in (401, 403)


# ── run ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_gutoe_200(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {"prompt": "test"}, "axiom_set": "default"},
        headers=auth_headers,
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_run_gutoe_response_has_run_id(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {}, "axiom_set": "default"},
        headers=auth_headers,
    )
    assert "run_id" in resp.json()


@pytest.mark.asyncio
async def test_run_gutoe_verified_true(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {}, "axiom_set": "default"},
        headers=auth_headers,
    )
    assert resp.json()["verified"] is True


@pytest.mark.asyncio
async def test_run_gutoe_no_error(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {"x": 1}, "axiom_set": "permissive"},
        headers=auth_headers,
    )
    assert resp.json()["error"] is None


@pytest.mark.asyncio
async def test_run_gutoe_axiom_set_echoed(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {}, "axiom_set": "strict"},
        headers=auth_headers,
    )
    assert resp.json()["axiom_set"] == "strict"


@pytest.mark.asyncio
async def test_run_gutoe_requires_auth(client):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {}, "axiom_set": "default"},
    )
    assert resp.status_code in (401, 403)


@pytest.mark.asyncio
async def test_run_gutoe_empty_input(client, auth_headers):
    resp = await client.post(
        "/api/v1/gutoe/run",
        json={"input_data": {}},
        headers=auth_headers,
    )
    assert resp.status_code == 200
