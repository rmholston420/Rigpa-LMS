"""api/v1/router.py — Declarative router table for all domains."""
from fastapi import APIRouter

from rigpa_lms.domains.auth.router import router as auth_router
from rigpa_lms.domains.practice.router import router as practice_router
from rigpa_lms.domains.goals.router import router as goals_router
from rigpa_lms.domains.memory.router import router as memory_router
from rigpa_lms.domains.gnosis.router import router as gnosis_router
from rigpa_lms.domains.governance.router import router as governance_router
from rigpa_lms.domains.agents.router import router as agents_router
from rigpa_lms.domains.magi.router import router as magi_router
from rigpa_lms.domains.gutoe.router import router as gutoe_router
from rigpa_lms.domains.integrations.router import router as integrations_router
from rigpa_lms.domains.dashboard.router import router as dashboard_router
from rigpa_lms.domains.admin.router import router as admin_router
from rigpa_lms.domains.lms.router import router as lms_router

v1_router = APIRouter()

v1_router.include_router(auth_router,         prefix="/auth",         tags=["auth"])
v1_router.include_router(practice_router,     prefix="/practice",     tags=["practice"])
v1_router.include_router(goals_router,        prefix="/goals",        tags=["goals"])
v1_router.include_router(memory_router,       prefix="/memory",       tags=["memory"])
v1_router.include_router(gnosis_router,       prefix="/gnosis",       tags=["gnosis"])
v1_router.include_router(governance_router,   prefix="/governance",   tags=["governance"])
v1_router.include_router(agents_router,       prefix="/agents",       tags=["agents"])
v1_router.include_router(magi_router,         prefix="/magi",         tags=["magi"])
v1_router.include_router(gutoe_router,        prefix="/gutoe",        tags=["gutoe"])
v1_router.include_router(integrations_router, prefix="/integrations", tags=["integrations"])
v1_router.include_router(dashboard_router,    prefix="/dashboard",    tags=["dashboard"])
v1_router.include_router(admin_router,        prefix="/admin",        tags=["admin"])
v1_router.include_router(lms_router,          prefix="/lms",          tags=["lms"])
