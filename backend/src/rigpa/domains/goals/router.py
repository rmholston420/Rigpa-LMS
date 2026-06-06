"""Goals domain router — mounts all goals sub-routers."""
from fastapi import APIRouter

from rigpa.domains.goals.simulation import router as simulation_router

router = APIRouter(prefix="/goals", tags=["goals"])
router.include_router(simulation_router)
