"""domains/lms/service.py — LMS domain business logic.

Phase 1 scaffold: service methods (curriculum progression, biofeedback gate
evaluation) are implemented in a later phase.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession


class LMSService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
