"""
rigpa.api.v1.router
————————————————————
Root API v1 router. Domain routers are registered here per layer.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()

# Domain routers registered here as layers are built:
#
# from rigpa.domains.auth.router import router as auth_router
# router.include_router(auth_router, prefix="/auth", tags=["auth"])
