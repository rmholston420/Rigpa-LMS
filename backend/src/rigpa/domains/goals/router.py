"""Goals domain top-level router.

Registers all goal sub-routers under /goals/.
"""
from __future__ import annotations

from fastapi import APIRouter

from rigpa.domains.goals.simulation import router as simulation_router

router = APIRouter(prefix="/goals", tags=["goals"])

# Mount simulation sub-router at /goals/simulations/
router.include_router(simulation_router)
