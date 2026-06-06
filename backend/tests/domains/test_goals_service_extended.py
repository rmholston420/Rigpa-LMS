"""
Extended service-layer tests for domains/goals/service.py.
Covers update, pause, resume, delete, start_execution, list_steps,
and edge cases not in the original test_goals_service.py.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from rigpa.domains.goals import service as svc
from rigpa.domains.goals.schemas import GoalCreate, GoalUpdate, GoalStatus


def _uid():
    return f"svc-user-{uuid.uuid4().hex[:8]}"


async def _create(session, user_id=None, title="Test Goal", priority=5):
    uid = user_id or _uid()
    payload = GoalCreate(title=title, priority=priority)
    return await svc.create_goal(user_id=uid, payload=payload, session=session), uid


# ── create ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_goal_status_pending(db_session):
    goal, _ = await _create(db_session)
    assert goal.status == "pending"


@pytest.mark.asyncio
async def test_create_goal_title_stored(db_session):
    goal, _ = await _create(db_session, title="Dharma Study")
    assert goal.title == "Dharma Study"


@pytest.mark.asyncio
async def test_create_goal_priority_stored(db_session):
    goal, _ = await _create(db_session, priority=2)
    assert goal.priority == 2


@pytest.mark.asyncio
async def test_create_goal_returns_goal_response(db_session):
    from rigpa.domains.goals.schemas import GoalResponse
    goal, _ = await _create(db_session)
    assert isinstance(goal, GoalResponse)


# ── list ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_goals_empty_for_new_user(db_session):
    results = await svc.list_goals(user_id=_uid(), session=db_session)
    assert results == []


@pytest.mark.asyncio
async def test_list_goals_returns_created(db_session):
    uid = _uid()
    await svc.create_goal(uid, GoalCreate(title="G1"), db_session)
    await svc.create_goal(uid, GoalCreate(title="G2"), db_session)
    results = await svc.list_goals(user_id=uid, session=db_session)
    assert len(results) == 2


@pytest.mark.asyncio
async def test_list_goals_isolated_by_user(db_session):
    uid_a, uid_b = _uid(), _uid()
    await svc.create_goal(uid_a, GoalCreate(title="A-Goal"), db_session)
    results = await svc.list_goals(user_id=uid_b, session=db_session)
    assert all(g.user_id == uid_b for g in results)


@pytest.mark.asyncio
async def test_list_goals_status_filter_pending(db_session):
    uid = _uid()
    await svc.create_goal(uid, GoalCreate(title="Pending"), db_session)
    results = await svc.list_goals(uid, db_session, status_filter="pending")
    assert all(g.status == "pending" for g in results)


@pytest.mark.asyncio
async def test_list_goals_status_filter_no_match(db_session):
    uid = _uid()
    await svc.create_goal(uid, GoalCreate(title="Pending"), db_session)
    results = await svc.list_goals(uid, db_session, status_filter="completed")
    assert results == []


# ── get ───────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_goal_returns_correct_id(db_session):
    goal, uid = await _create(db_session)
    fetched = await svc.get_goal(uid, goal.id, db_session)
    assert fetched.id == goal.id


@pytest.mark.asyncio
async def test_get_goal_not_found_raises_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.get_goal(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_goal_wrong_user_raises_404(db_session):
    goal, uid = await _create(db_session)
    with pytest.raises(HTTPException) as exc:
        await svc.get_goal(_uid(), goal.id, db_session)  # different user
    assert exc.value.status_code == 404


# ── update ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_title(db_session):
    goal, uid = await _create(db_session, title="Old")
    updated = await svc.update_goal(uid, goal.id, GoalUpdate(title="New"), db_session)
    assert updated.title == "New"


@pytest.mark.asyncio
async def test_update_priority(db_session):
    goal, uid = await _create(db_session, priority=5)
    updated = await svc.update_goal(uid, goal.id, GoalUpdate(priority=1), db_session)
    assert updated.priority == 1


@pytest.mark.asyncio
async def test_update_not_found_raises_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.update_goal(_uid(), str(uuid.uuid4()), GoalUpdate(title="X"), db_session)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_update_preserves_other_fields(db_session):
    goal, uid = await _create(db_session, title="Keep", priority=3)
    updated = await svc.update_goal(uid, goal.id, GoalUpdate(priority=1), db_session)
    assert updated.title == "Keep"


# ── pause ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pause_sets_paused_status(db_session):
    goal, uid = await _create(db_session)
    paused = await svc.pause_goal(uid, goal.id, db_session)
    assert paused.status == "paused"


@pytest.mark.asyncio
async def test_pause_not_found_raises_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.pause_goal(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404


# ── resume ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_resume_paused_goal(db_session):
    goal, uid = await _create(db_session)
    await svc.pause_goal(uid, goal.id, db_session)
    resumed = await svc.resume_goal(uid, goal.id, db_session)
    assert resumed.status == "pending"


@pytest.mark.asyncio
async def test_resume_not_paused_raises_409(db_session):
    goal, uid = await _create(db_session)  # status is pending
    with pytest.raises(HTTPException) as exc:
        await svc.resume_goal(uid, goal.id, db_session)
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_resume_not_found_raises_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.resume_goal(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404


# ── delete ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_goal_removes_it(db_session):
    goal, uid = await _create(db_session)
    await svc.delete_goal(uid, goal.id, db_session)
    with pytest.raises(HTTPException) as exc:
        await svc.get_goal(uid, goal.id, db_session)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_not_found_raises_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.delete_goal(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404


# ── start_execution ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_execution_sets_running(db_session):
    goal, uid = await _create(db_session)
    started = await svc.start_execution(uid, goal.id, db_session)
    assert started.status == "running"


@pytest.mark.asyncio
async def test_start_execution_already_running_409(db_session):
    goal, uid = await _create(db_session)
    await svc.start_execution(uid, goal.id, db_session)
    with pytest.raises(HTTPException) as exc:
        await svc.start_execution(uid, goal.id, db_session)
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_start_execution_not_found_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.start_execution(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404


# ── list_steps ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_steps_empty(db_session):
    goal, uid = await _create(db_session)
    steps = await svc.list_steps(uid, goal.id, db_session)
    assert steps == []


@pytest.mark.asyncio
async def test_list_steps_not_found_404(db_session):
    with pytest.raises(HTTPException) as exc:
        await svc.list_steps(_uid(), str(uuid.uuid4()), db_session)
    assert exc.value.status_code == 404
