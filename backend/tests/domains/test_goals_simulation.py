"""
Tests for domains/goals/simulation.py — canonical simulation router.
Uses the shared in-memory _SIMULATIONS store; no DB required beyond auth.

NOTE: _SIMULATIONS is module-level so state leaks across tests in the same
process.  Unique goal_ids and labels are used where isolation matters.
"""
from __future__ import annotations

import pytest

VALID_PAYLOAD = {
    "goal_id": "goal-sim-001",
    "config": {
        "scenario": "baseline",
        "steps": 3,
        "seed": 42,
        "parameters": {},
    },
    "label": "test-sim",
}


async def _post(client, auth_headers, payload=None):
    return await client.post(
        "/api/v1/goals/simulations",
        json=payload or VALID_PAYLOAD,
        headers=auth_headers,
    )


# ── Create ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_simulation_201(client, auth_headers):
    resp = await _post(client, auth_headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "pending"
    assert body["goal_id"] == "goal-sim-001"
    assert "id" in body


@pytest.mark.asyncio
async def test_create_simulation_config_echoed(client, auth_headers):
    resp = await _post(client, auth_headers)
    assert resp.status_code == 201
    cfg = resp.json()["config"]
    assert cfg["scenario"] == "baseline"
    assert cfg["steps"] == 3
    assert cfg["seed"] == 42


@pytest.mark.asyncio
async def test_create_simulation_label_stored(client, auth_headers):
    resp = await _post(client, auth_headers)
    assert resp.json()["label"] == "test-sim"


@pytest.mark.asyncio
async def test_create_simulation_no_label(client, auth_headers):
    payload = {**VALID_PAYLOAD, "label": None}
    resp = await _post(client, auth_headers, payload)
    assert resp.status_code == 201
    assert resp.json()["label"] is None


# ── List ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_simulations_returns_list(client, auth_headers):
    await _post(client, auth_headers)
    resp = await client.get("/api/v1/goals/simulations", headers=auth_headers)
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_list_simulations_filter_by_goal(client, auth_headers):
    unique = "unique-goal-filter-xyz"
    await _post(client, auth_headers, {**VALID_PAYLOAD, "goal_id": unique})
    resp = await client.get(
        f"/api/v1/goals/simulations?goal_id={unique}", headers=auth_headers
    )
    assert resp.status_code == 200
    for sim in resp.json():
        assert sim["goal_id"] == unique


@pytest.mark.asyncio
async def test_list_simulations_limit(client, auth_headers):
    for _ in range(3):
        await _post(client, auth_headers)
    resp = await client.get(
        "/api/v1/goals/simulations?skip=0&limit=2", headers=auth_headers
    )
    assert resp.status_code == 200
    assert len(resp.json()) <= 2


@pytest.mark.asyncio
async def test_list_simulations_status_filter(client, auth_headers):
    await _post(client, auth_headers)
    resp = await client.get(
        "/api/v1/goals/simulations?status=pending", headers=auth_headers
    )
    assert resp.status_code == 200
    for sim in resp.json():
        assert sim["status"] == "pending"


# ── Scenarios ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_scenarios_200(client, auth_headers):
    resp = await client.get("/api/v1/goals/simulations/scenarios", headers=auth_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_list_scenarios_contains_baseline(client, auth_headers):
    resp = await client.get("/api/v1/goals/simulations/scenarios", headers=auth_headers)
    keys = {s["key"] for s in resp.json()}
    assert "baseline" in keys


@pytest.mark.asyncio
async def test_list_scenarios_contains_goal_pursuit(client, auth_headers):
    resp = await client.get("/api/v1/goals/simulations/scenarios", headers=auth_headers)
    keys = {s["key"] for s in resp.json()}
    assert "goal_pursuit" in keys


@pytest.mark.asyncio
async def test_list_scenarios_contains_adversarial(client, auth_headers):
    resp = await client.get("/api/v1/goals/simulations/scenarios", headers=auth_headers)
    keys = {s["key"] for s in resp.json()}
    assert "adversarial" in keys


@pytest.mark.asyncio
async def test_list_scenarios_has_description(client, auth_headers):
    resp = await client.get("/api/v1/goals/simulations/scenarios", headers=auth_headers)
    for s in resp.json():
        assert "description" in s
        assert len(s["description"]) > 0


# ── Get ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_simulation_found(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.get(f"/api/v1/goals/simulations/{sim_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == sim_id


@pytest.mark.asyncio
async def test_get_simulation_not_found(client, auth_headers):
    resp = await client.get(
        "/api/v1/goals/simulations/does-not-exist-xyz", headers=auth_headers
    )
    assert resp.status_code == 404


# ── Batch ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_batch_create_201(client, auth_headers):
    payloads = [VALID_PAYLOAD, {**VALID_PAYLOAD, "label": "batch-2"}]
    resp = await client.post(
        "/api/v1/goals/simulations/batch", json=payloads, headers=auth_headers
    )
    assert resp.status_code == 201
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_batch_create_all_pending(client, auth_headers):
    payloads = [VALID_PAYLOAD] * 3
    resp = await client.post(
        "/api/v1/goals/simulations/batch", json=payloads, headers=auth_headers
    )
    for sim in resp.json():
        assert sim["status"] == "pending"


@pytest.mark.asyncio
async def test_batch_exceeds_20_returns_422(client, auth_headers):
    payloads = [VALID_PAYLOAD] * 21
    resp = await client.post(
        "/api/v1/goals/simulations/batch", json=payloads, headers=auth_headers
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_batch_single_item(client, auth_headers):
    resp = await client.post(
        "/api/v1/goals/simulations/batch", json=[VALID_PAYLOAD], headers=auth_headers
    )
    assert resp.status_code == 201
    assert len(resp.json()) == 1


# ── Run ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_re_enqueues(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.post(
        f"/api/v1/goals/simulations/{sim_id}/run", headers=auth_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_run_not_found(client, auth_headers):
    resp = await client.post(
        "/api/v1/goals/simulations/ghost-sim/run", headers=auth_headers
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_run_clears_previous_result(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.post(
        f"/api/v1/goals/simulations/{sim_id}/run", headers=auth_headers
    )
    body = resp.json()
    assert body["result"] is None
    assert body["error"] is None


# ── Cancel ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_pending_sim(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.post(
        f"/api/v1/goals/simulations/{sim_id}/cancel", headers=auth_headers
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_cancel_already_cancelled_409(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    await client.post(f"/api/v1/goals/simulations/{sim_id}/cancel", headers=auth_headers)
    resp = await client.post(
        f"/api/v1/goals/simulations/{sim_id}/cancel", headers=auth_headers
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_cancel_not_found(client, auth_headers):
    resp = await client.post(
        "/api/v1/goals/simulations/no-such-sim/cancel", headers=auth_headers
    )
    assert resp.status_code == 404


# ── Steps ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_steps_pending_sim_409(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.get(
        f"/api/v1/goals/simulations/{sim_id}/steps", headers=auth_headers
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_steps_not_found(client, auth_headers):
    resp = await client.get(
        "/api/v1/goals/simulations/ghost/steps", headers=auth_headers
    )
    assert resp.status_code == 404


# ── Delete ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_204(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    resp = await client.delete(
        f"/api/v1/goals/simulations/{sim_id}", headers=auth_headers
    )
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_delete_then_get_404(client, auth_headers):
    sim_id = (await _post(client, auth_headers)).json()["id"]
    await client.delete(f"/api/v1/goals/simulations/{sim_id}", headers=auth_headers)
    resp = await client.get(f"/api/v1/goals/simulations/{sim_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_not_found(client, auth_headers):
    resp = await client.delete(
        "/api/v1/goals/simulations/ghost-del", headers=auth_headers
    )
    assert resp.status_code == 404
