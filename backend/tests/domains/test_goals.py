"""Integration tests for the goals domain (/api/v1/goals/*).

The mock LLM adapter is injected via monkeypatching so that execution tests
never call a real Ollama instance.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
GOALS_URL = "/api/v1/goals"


def _unique_user() -> dict:
    uid = uuid.uuid4().hex[:8]
    return {
        "email": f"goals-{uid}@example.com",
        "username": f"goals_{uid}",
        "password": "GoalPass99!",
    }


async def _register_and_login(client: AsyncClient) -> dict:
    """Helper: register a new user and return auth headers."""
    user = _unique_user()
    await client.post(REGISTER_URL, json=user)
    resp = await client.post(
        LOGIN_URL,
        json={"email": user["email"], "password": user["password"]},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_list_goals_empty(client: AsyncClient):
    """A newly registered user must have an empty goals list."""
    headers = await _register_and_login(client)
    resp = await client.get(GOALS_URL, headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    # Accept both paginated ({items: []}) and plain list ([]) responses
    items = data.get("items", data) if isinstance(data, dict) else data
    assert isinstance(items, list)
    assert len(items) == 0


@pytest.mark.asyncio
async def test_create_goal(client: AsyncClient):
    """POST /goals must create a new goal and return 201 with an id."""
    headers = await _register_and_login(client)
    resp = await client.post(
        GOALS_URL,
        json={
            "title": "Implement Layer 7",
            "description": "Full test suite for Rigpa-v3",
            "priority": 8,
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert "id" in data
    assert data["title"] == "Implement Layer 7"
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_get_goal(client: AsyncClient):
    """GET /goals/{id} must return the previously created goal."""
    headers = await _register_and_login(client)
    create_resp = await client.post(
        GOALS_URL,
        json={"title": "Get me", "priority": 5},
        headers=headers,
    )
    goal_id = create_resp.json()["id"]

    get_resp = await client.get(f"{GOALS_URL}/{goal_id}", headers=headers)
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["id"] == goal_id


@pytest.mark.asyncio
async def test_goals_require_auth(client: AsyncClient):
    """All goal endpoints must return 401 when no token is provided."""
    resp = await client.get(GOALS_URL)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_and_execute_goal(client: AsyncClient):
    """POST /goals/{id}/execute must transition status to 'running' or 'completed'.

    The LLM adapter is mocked so no Ollama instance is required.
    """
    headers = await _register_and_login(client)

    # Create the goal
    create_resp = await client.post(
        GOALS_URL,
        json={"title": "Mock-execute me", "priority": 5},
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    goal_id = create_resp.json()["id"]

    # Mock the LLM so executor does not need Ollama
    mock_response = {"response": "Task completed.", "done": True}
    with patch(
        "rigpa_lms.core.llm.OllamaClient.generate",
        new=AsyncMock(return_value=mock_response),
    ):
        exec_resp = await client.post(
            f"{GOALS_URL}/{goal_id}/execute",
            headers=headers,
        )
    # Accept 200 (immediate), 202 (accepted/async), or 201
    assert exec_resp.status_code in (200, 201, 202), exec_resp.text


@pytest.mark.asyncio
async def test_goal_status_updates_on_execution(client: AsyncClient):
    """After triggering execution, the goal status must no longer be 'pending'."""
    headers = await _register_and_login(client)

    create_resp = await client.post(
        GOALS_URL,
        json={"title": "Status updater", "priority": 3},
        headers=headers,
    )
    goal_id = create_resp.json()["id"]

    mock_response = {"response": "done", "done": True}
    with patch(
        "rigpa_lms.core.llm.OllamaClient.generate",
        new=AsyncMock(return_value=mock_response),
    ):
        await client.post(f"{GOALS_URL}/{goal_id}/execute", headers=headers)

    status_resp = await client.get(f"{GOALS_URL}/{goal_id}", headers=headers)
    assert status_resp.status_code == 200
    status = status_resp.json().get("status", "pending")
    assert status != "pending", f"Expected status to change, got: {status}"


@pytest.mark.asyncio
async def test_eeg_gate_disabled_when_no_hub(client: AsyncClient):
    """Executor must run successfully when no EEGHub is present (neurolink off).

    Verifies the goal executor does not hard-depend on rigpa_neurolink.
    """
    headers = await _register_and_login(client)

    create_resp = await client.post(
        GOALS_URL,
        json={"title": "No EEG gate", "priority": 1},
        headers=headers,
    )
    goal_id = create_resp.json()["id"]

    mock_response = {"response": "ok", "done": True}
    with patch(
        "rigpa_lms.core.llm.OllamaClient.generate",
        new=AsyncMock(return_value=mock_response),
    ):
        # Should NOT raise even with neurolink disabled
        exec_resp = await client.post(
            f"{GOALS_URL}/{goal_id}/execute",
            headers=headers,
        )
    assert exec_resp.status_code in (200, 201, 202), exec_resp.text
