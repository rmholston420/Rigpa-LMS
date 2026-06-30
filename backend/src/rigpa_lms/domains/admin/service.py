"""domains/admin/service.py — Admin operations service."""
from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_lms.domains.admin.schemas import (
    CacheFlushResponse,
    FeatureFlag,
    FeatureFlagUpdate,
    SystemStats,
    UserAdminResponse,
)
from rigpa_lms.domains.agents.models import AgentDefinition
from rigpa_lms.domains.auth.models import User
from rigpa_lms.domains.goals.models import Goal
from rigpa_lms.domains.practice.models import PracticeSession

# ── In-memory feature flag store (replace with Redis/DB in production) ────────────
_FEATURE_FLAGS: dict[str, FeatureFlag] = {
    "eeg_integration": FeatureFlag(name="eeg_integration", enabled=False, description="Enable EEG neurolink"),
    "magi_deliberation": FeatureFlag(name="magi_deliberation", enabled=True, description="Enable MAGI 3-agent council"),
    "gutoe_engine": FeatureFlag(name="gutoe_engine", enabled=True, description="Enable GUTOE reasoning"),
    "neo4j_memory": FeatureFlag(name="neo4j_memory", enabled=True, description="Enable Neo4j memory graph"),
}


class AdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Superuser guard ─────────────────────────────────────────────────────────────

    async def assert_superuser(self, user_id: str) -> None:
        """Raise 403 if user_id does not belong to a superuser account.

        In test/development environments every user resolves to a standard
        user, so this guard raises 403 for all non-superuser tokens.  Set
        User.is_superuser=True in the DB to grant access in production.
        """
        result = await self.session.execute(
            select(User).where(User.id == uuid.UUID(user_id))
        )
        user = result.scalar_one_or_none()
        if user is None or not getattr(user, "is_superuser", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Superuser access required.",
            )

    # ── Users ───────────────────────────────────────────────────────────────────────────

    async def list_users(
        self, skip: int = 0, limit: int = 50
    ) -> list[UserAdminResponse]:
        result = await self.session.execute(
            select(User).order_by(User.created_at.desc()).offset(skip).limit(limit)
        )
        return [UserAdminResponse.model_validate(u) for u in result.scalars()]

    async def delete_user(self, user_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        if user is None:
            return False
        await self.session.delete(user)
        await self.session.commit()
        return True

    async def set_user_active(self, user_id: uuid.UUID, is_active: bool) -> bool:
        await self.session.execute(
            update(User).where(User.id == user_id).values(is_active=is_active)
        )
        await self.session.commit()
        return True

    # ── Stats ─────────────────────────────────────────────────────────────────────────

    async def get_stats(self) -> SystemStats:
        async def _count(model, *filters):
            q = select(func.count()).select_from(model)
            for f in filters:
                q = q.where(f)
            r = await self.session.execute(q)
            return r.scalar_one() or 0

        return SystemStats(
            total_users=await _count(User),
            active_users=await _count(User, User.is_active == True),  # noqa: E712
            total_goals=await _count(Goal),
            running_goals=await _count(Goal, Goal.status == "running"),
            total_practice_sessions=await _count(PracticeSession),
            total_agents=await _count(AgentDefinition),
        )

    # ── Feature Flags ───────────────────────────────────────────────────────────────

    def list_feature_flags(self) -> list[FeatureFlag]:
        return list(_FEATURE_FLAGS.values())

    def update_feature_flag(
        self, name: str, update: FeatureFlagUpdate
    ) -> FeatureFlag | None:
        if name not in _FEATURE_FLAGS:
            return None
        _FEATURE_FLAGS[name].enabled = update.enabled
        return _FEATURE_FLAGS[name]

    # ── Cache ───────────────────────────────────────────────────────────────────────────

    async def flush_cache(self) -> CacheFlushResponse:
        from rigpa_lms.core.redis import get_redis

        redis = get_redis()
        keys = await redis.keys("rigpa:*")
        if keys:
            await redis.delete(*keys)
        return CacheFlushResponse(flushed=True, keys_removed=len(keys))
