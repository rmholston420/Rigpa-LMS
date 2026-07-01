"""rigpa.db.registry — Central SQLAlchemy model registry (G-02 fix, ADR-022).

Single source of truth for SQLAlchemy ``Base.metadata``. Call :func:`register_models`
exactly once at kernel startup (or at the top of ``alembic/env.py``) before any
Alembic autogenerate run, foreign-key resolution, or session flush.

Why this exists
---------------
Plugins and domains can land in any order, and Python import order alone is not
a reliable contract for "all models are loaded". Without a central registry,
Alembic's ``--autogenerate`` will silently miss tables and FKs will fail to
resolve at runtime. ``register_models()`` makes the contract explicit: a single
function whose body lists every model module the kernel knows about.

Adding a model
--------------
1. Define the SQLAlchemy class in ``rigpa.domains.<domain>.models`` (or
   ``rigpa.core.<area>.models``) using :class:`rigpa.db.base.Base`.
2. Import that module here (``noqa: F401`` is required — the import has the
   side effect of registering the model with ``Base.metadata``).
3. The next ``alembic revision --autogenerate`` will pick it up.

This module imports lazily (inside the function body) so that simply importing
``rigpa.db.registry`` does not pull every domain into memory.
"""

from __future__ import annotations

from rigpa.db.base import Base

__all__ = ["Base", "register_models"]


def register_models() -> None:
    """Import every kernel/domain/plugin model so ``Base.metadata`` is complete.

    Idempotent. Safe to call multiple times — Python's import cache makes the
    second call a no-op.
    """
    # ── kernel / cross-cutting ───────────────────────────────────────────────
    import rigpa.core.events.models  # noqa: F401
    import rigpa.core.secrets_meta_model  # noqa: F401

    # ── domains (alphabetical) ───────────────────────────────────────────────
    import rigpa.domains.admin.models  # noqa: F401
    import rigpa.domains.agents.models  # noqa: F401
    import rigpa.domains.apex.models  # noqa: F401
    import rigpa.domains.auth.models  # noqa: F401
    import rigpa.domains.goals.models  # noqa: F401  (legacy user-facing task tracker; coexists with APEX Intention per Group L Option A)
    import rigpa.domains.goals.models_vsm  # noqa: F401
    import rigpa.domains.governance.models  # noqa: F401
    import rigpa.domains.gutoe.models  # noqa: F401
    import rigpa.domains.magi.models  # noqa: F401
    import rigpa.domains.practice.models  # noqa: F401
