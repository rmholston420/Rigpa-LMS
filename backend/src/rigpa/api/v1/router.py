"""
rigpa.api.v1.router
────────────────────
Root API v1 router. Register all domain sub-routers here.
"""
from __future__ import annotations

from fastapi import APIRouter

from rigpa.domains.auth.router import router as auth_router

router = APIRouter()

router.include_router(auth_router, prefix="/auth", tags=["auth"])

# Future domains (uncomment as implemented):
# from rigpa.domains.practice.router import router as practice_router
# router.include_router(practice_router, prefix="/practice", tags=["practice"])
