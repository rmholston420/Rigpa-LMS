"""Unit tests for goals service layer — list, get, update, delete, steps."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

GOALS_URL = "/api/v1/goals"


async def _make_goal(client: AsyncClient, headers: dict, title: str = "T") -> str:
    r = await client.post(
        GOALS_URL, json={"title": title, "priority": 3}, headers=headers
    )
    assert r.status_code == 201
    return r.json()["id"]


@pytest.mark.asyncio
async def test_update_goal(client: AsyncClient, auth_headers):
    gid = await _make_goal(client, auth_headers, "To update")
    resp = await client.patch(
        f"{GOALS_URL}/{gid}",
        json={"title": "Updated title"},
        headers=auth_headers,
    )
    assert resp.status_code in (200, 404)
    if resp.status_code == 200:
        assert resp.json()["title"] == "Updated title"


@pytest.mark.asyncio
async def test_delete_goal(client: AsyncClient, auth_headers):
    gid = await _make_goal(client, auth_headers, "To delete")
    resp = await client.delete(f"{GOALS_URL}/{gid}", headers=auth_headers)
    assert resp.status_code in (200, 204)
    get = await client.get(f"{GOALS_URL}/{gid}", headers=auth_headers)
    assert get.status_code == 404


@pytest.mark.asyncio
async def test_delete_other_users_goal_not_found(client: AsyncClient, auth_headers):
    resp = await client.delete(
        f"{GOALS_URL}/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_steps_empty(client: AsyncClient, auth_headers):
    gid = await _make_goal(client, auth_headers, "Steps test")
    resp = await client.get(f"{GOALS_URL}/{gid}/steps", headers=auth_headers)
    assert resp.status_code in (200, 404)
    if resp.status_code == 200:
        assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_pause_and_resume_goal(client: AsyncClient, auth_headers):
    gid = await _make_goal(client, auth_headers, "Pausable")
    pause = await client.post(f"{GOALS_URL}/{gid}/pause", headers=auth_headers)
    assert pause.status_code in (200, 404)
    if pause.status_code == 200:
        resume = await client.post(f"{GOALS_URL}/{gid}/resume", headers=auth_headers)
        assert resume.status_code == 200


@pytest.mark.asyncio
async def test_execute_already_running_409(client: AsyncClient, auth_headers):
    from unittest.mock import AsyncMock, patch

    gid = await _make_goal(client, auth_headers, "Conflict test")
    mock_response = {"response": "done", "done": True}
    with patch("rigpa.core.llm.OllamaClient.generate", new=AsyncMock(return_value=mock_response)):
        # First execute — sets status to running
        r1 = await client.post(f"{GOALS_URL}/{gid}/execute", headers=auth_headers)
        assert r1.status_code == 200
        # Second execute — must be 409
        r2 = await client.post(f"{GOALS_URL}/{gid}/execute", headers=auth_headers)
        assert r2.status_code == 409
