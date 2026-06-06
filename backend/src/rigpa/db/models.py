"""
rigpa.db.models — Central model registry.

Import every ORM model here so SQLAlchemy's shared metadata always knows
about all tables when any session performs a flush or DDL operation.

This file must be imported before any session is used — it is imported
at the top of ``rigpa.main`` to guarantee this for both the request
lifecycle and background tasks.

Add new domain models here as they are created.
"""

# Auth / users — must come first because other tables FK to 'users'
from rigpa.domains.auth.models import User  # noqa: F401

# Goals
from rigpa.domains.goals.models import Goal, GoalStep  # noqa: F401

__all__ = ["User", "Goal", "GoalStep"]
