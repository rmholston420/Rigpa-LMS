"""Persistence services for the Magi plugin (Slice 5.9).

Thin, session-scoped service objects over the ``magi_*`` tables. Each takes an
``AsyncSession`` and flushes (never commits) so callers compose writes in one
transaction owned by the ``get_session`` dependency or the persistence seam.
"""

from __future__ import annotations

from rigpa_magi.services.council_service import CouncilService
from rigpa_magi.services.message_service import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MessagePage,
    MessageService,
)
from rigpa_magi.services.thread_service import ThreadService

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "CouncilService",
    "MessagePage",
    "MessageService",
    "ThreadService",
]
