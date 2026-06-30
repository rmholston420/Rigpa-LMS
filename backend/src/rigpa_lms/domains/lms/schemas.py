"""domains/lms/schemas.py — Pydantic schemas for the LMS domain.

Phase 1 scaffold: response models are added alongside endpoints in a later
phase.
"""
from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    domain: str
    status: str
