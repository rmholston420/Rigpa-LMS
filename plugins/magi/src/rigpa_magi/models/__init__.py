"""SQLAlchemy ORM models for the Magi plugin (Slice 5.9 — conversation persistence).

All five ``magi_*`` tables inherit from the shared kernel
:class:`rigpa.db.base.Base` so they land in the same ``Base.metadata`` the
central Alembic env walks (D1). No cross-plugin foreign keys and no cross-plugin
imports (ADR-007) — ``principal_id`` is a logical UUID with no DB FK. Intra-magi
FKs (thread → message → council → reply) use ``ON DELETE CASCADE``.

These are distinct from the untouched legacy kernel
:class:`rigpa.domains.magi.models.Deliberation` (D3) — different table names, no
collision.
"""

from __future__ import annotations

from rigpa_magi.models.council import MagiCouncil
from rigpa_magi.models.councillor_reply import MagiCouncillorReply
from rigpa_magi.models.message import MagiMessage
from rigpa_magi.models.policy_cache import MagiPolicyCache
from rigpa_magi.models.thread import MagiThread

__all__ = [
    "MagiCouncil",
    "MagiCouncillorReply",
    "MagiMessage",
    "MagiPolicyCache",
    "MagiThread",
]
