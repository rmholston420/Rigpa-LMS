"""Extended service-layer tests for domains/goals/service.py.

Tests create/list/get/update/pause/resume/delete/start_execution/list_steps
using the async SQLAlchemy in-memory DB session fixture.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from rigpa_lms.domains.goals.schemas import GoalCreate, GoalUpdate


async def _svc():
    """Lazy import so collection never fails even if executor import breaks."""
    from rigpa_lms.domains.goals import service
    return service


async def _create(session, title="Test Goal", priority=5, uid=None):
    svc = await _svc()
    uid = uid or f"u-{uuid.uuid4().hex[:8]}"
    goal = await svc.create_goal(
        user_id=uid, payload=GoalCreate(title=title, priority=priority), session=session
    )
    return goal, uid


# ── create ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_goal_returns_response(db_session):
    goal, _ = await _create(db_session)
    assert goal.title == "Test Goal"
    assert goal.status == "pending"
    assert goal.priority == 5


@pytest.mark.asyncio
async def test_create_goal_assigns_id(db_session):
    goal, _ = await _create(db_session)
    assert goal.id is not None
    assert len(goal.id) > 0


# ── list ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_goals_empty(db_session):
    svc = await _svc()
    uid = f"empty-{uuid.uuid4().hex[:8]}"
    results = await svc.list_goals(user_id=uid, session=db_session)
    assert results == []


@pytest.mark.asyncio
async def test_list_goals_returns_all_created(db_session):
    svc = await _svc()
    uid = f"list-{uuid.uuid4().hex[:8]}"
    for i in range(3):
        await svc.create_goal(uid, GoalCreate(title=f"G{i}"), db_session)
    results = await svc.list_goals(user_id=uid, session=db_session)
    assert len(results) == 3


@pytest.mark.asyncio
async def test_list_goals_status_filter(db_session):
    svc = await _svc()
    uid = f"filt-{uuid.uuid4().hex[:8]}"
    await svc.create_goal(uid, GoalCreate(title="P"), db_session)
    results = await svc.list_goals(uid, db_session, status_filter="pending")
    assert all(g.status == "pending" for g in results)


@pytest.mark.asyncio
async def test_list_goals_wrong_status_empty(db_session):
    svc = await _svc()
    uid = f"nf-{uuid.uuid4().hex[:8]}"
    await svc.create_goal(uid, GoalCreate(title="X"), db_session)
    results = await svc.list_goals(uid, db_session, status_filter="completed")
    assert results == []


# ── get ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_goal_found(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session, title="Findable")
    fetched = await svc.get_goal(uid, goal.id, db_session)
    assert fetched.id == goal.id


@pytest.mark.asyncio
async def test_get_goal_not_found_raises_404(db_session):
    svc = await _svc()
    with pytest.raises(HTTPException) as exc_info:
        await svc.get_goal("nobody", str(uuid.uuid4()), db_session)
    assert exc_info.value.status_code == 404


# ── update ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_goal_title(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session, title="Old")
    updated = await svc.update_goal(uid, goal.id, GoalUpdate(title="New"), db_session)
    assert updated.title == "New"


@pytest.mark.asyncio
async def test_update_goal_priority(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session, priority=5)
    updated = await svc.update_goal(uid, goal.id, GoalUpdate(priority=1), db_session)
    assert updated.priority == 1


@pytest.mark.asyncio
async def test_update_goal_not_found_raises(db_session):
    svc = await _svc()
    with pytest.raises(HTTPException) as exc_info:
        await svc.update_goal("nobody", str(uuid.uuid4()), GoalUpdate(title="x"), db_session)
    assert exc_info.value.status_code == 404


# ── pause / resume ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pause_goal(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    paused = await svc.pause_goal(uid, goal.id, db_session)
    assert paused.status == "paused"


@pytest.mark.asyncio
async def test_resume_paused_goal(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    await svc.pause_goal(uid, goal.id, db_session)
    resumed = await svc.resume_goal(uid, goal.id, db_session)
    assert resumed.status == "pending"


@pytest.mark.asyncio
async def test_resume_not_paused_raises_409(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.resume_goal(uid, goal.id, db_session)
    assert exc_info.value.status_code == 409


# ── delete ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_goal(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    await svc.delete_goal(uid, goal.id, db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.get_goal(uid, goal.id, db_session)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_not_found_raises(db_session):
    svc = await _svc()
    with pytest.raises(HTTPException):
        await svc.delete_goal("nobody", str(uuid.uuid4()), db_session)


# ── list_steps ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_steps_empty(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    steps = await svc.list_steps(uid, goal.id, db_session)
    assert steps == []


@pytest.mark.asyncio
async def test_list_steps_goal_not_found_raises(db_session):
    svc = await _svc()
    with pytest.raises(HTTPException) as exc_info:
        await svc.list_steps("nobody", str(uuid.uuid4()), db_session)
    assert exc_info.value.status_code == 404


# ── start_execution ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_execution_sets_running(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    started = await svc.start_execution(uid, goal.id, db_session)
    assert started.status == "running"


@pytest.mark.asyncio
async def test_start_execution_already_running_raises_409(db_session):
    svc = await _svc()
    goal, uid = await _create(db_session)
    await svc.start_execution(uid, goal.id, db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.start_execution(uid, goal.id, db_session)
    assert exc_info.value.status_code == 409
