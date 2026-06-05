"""
rigpa.api.v1.router
────────────────────
Root API v1 router. Each domain contributes its own sub-router here.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()

# Domain routers registered here as domains are built in later layers.
# from rigpa.domains.auth.router import router as auth_router
# from rigpa.domains.practice.router import router as practice_router
# router.include_router(auth_router,     prefix="/auth",     tags=["auth"])
# router.include_router(practice_router, prefix="/practice", tags=["practice"])
