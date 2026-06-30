"""
rigpa_lms.db.models — Central model registry.

Import every ORM model here so SQLAlchemy's shared metadata always knows
about all tables when any session performs a flush or DDL operation.

This file must be imported before any session is used — it is imported
at the top of ``rigpa_lms.main`` to guarantee this for both the request
lifecycle and background tasks.

Add new domain models here as they are created.
"""

# Auth / users — must come first because other tables FK to 'users'
from rigpa_lms.domains.auth.models import User  # noqa: F401

# Goals
from rigpa_lms.domains.goals.models import Goal, GoalStep  # noqa: F401

# LMS — curriculum + biofeedback gating (Phase 1 scaffold)
from rigpa_lms.domains.lms.models import (  # noqa: F401
    BiofeedbackGate,
    CurriculumLevel,
    PracticeSession,
)

__all__ = [
    "User",
    "Goal",
    "GoalStep",
    "BiofeedbackGate",
    "CurriculumLevel",
    "PracticeSession",
]
