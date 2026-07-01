"""Central Knowsys model registry (G-02, ADR-022, mirrors ``rigpa.db.registry``).

``register_models()`` is the single entry point that makes every Knowsys
ORM model known to the shared kernel ``Base.metadata``. The kernel's Alembic
env and the Knowsys plugin's own Alembic env (Slice 2.3) both call this
before any autogenerate or FK resolution runs.

Contract:

- Import-only side effects; no DDL is emitted here.
- Idempotent \u2014 Python's import cache makes the second call a no-op.
- No cross-plugin FKs are declared by any imported module (ADR-007).

To add a new Knowsys model, define it under ``rigpa_knowsys.models.*``,
export it from ``rigpa_knowsys.models.__init__``, and it will be picked up
here through the star-style re-export.
"""

from __future__ import annotations

from rigpa.db.base import Base

__all__ = ["Base", "register_models"]


def register_models() -> None:
    """Import every Knowsys ORM model so ``Base.metadata`` is complete.

    Idempotent. Safe to call from multiple entry points (kernel bootstrap,
    Alembic ``env.py``, tests).
    """
    # The side effect of importing the package is that every module listed
    # in ``rigpa_knowsys.models.__init__`` is loaded, which in turn attaches
    # its ORM classes to the shared ``Base.metadata`` registry.
    import rigpa_knowsys.models  # noqa: F401
