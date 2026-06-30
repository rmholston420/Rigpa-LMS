"""domains/lms/router.py — LMS domain HTTP routes.

Phase 1 scaffold: exposes a single ``GET /health`` liveness route. Real
curriculum / biofeedback endpoints are added in a later phase.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"domain": "lms", "status": "ok"}
