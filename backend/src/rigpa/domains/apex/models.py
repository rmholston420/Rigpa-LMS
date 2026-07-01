"""rigpa.domains.apex.models — APEX ORM stubs (Group C — Slice 1.C1).

This module declares the SQLAlchemy mapping for the two kernel APEX tables:

* :class:`Intention` — unified target-trajectory model. Every domain that wants
  to express "I want X to look like Y by time Z" persists an Intention here.
  Change-approval policy is carried per-row in ``change_approval_tier``
  (HUMAN_REQUIRED | HUMAN_REVIEW | AUTONOMOUS — see ADR-043).
* :class:`Resource` — APEX resource-balance ledger. ``kind`` is one of the six
  canonical resource kinds (time, money, attention, compute, knowledge, energy).

These are deliberately thin ORM stubs in Phase 1. Group F adds the query
service, the ``Resource`` Protocol, and the ``ChangeApprovalProtocol``. The
shape below MUST match the column list in the
``0001_kernel_bootstrap`` Alembic migration — both are derived from
spec §4 Slice 1.C1 and ADR-014.

All primary keys use ``String(36)`` (UUID-as-text) for parity with
``rigpa.domains.auth.models.User.id`` which other domains FK against. The
migration itself uses native ``sa.UUID()`` columns with ``gen_random_uuid()``
as the server default — both representations are wire-compatible because
PostgreSQL UUIDs serialise as 36-char canonical text.
"""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, Column, DateTime, Numeric, String, func

from rigpa.db.base import Base

__all__ = ["Intention", "Resource"]


class Intention(Base):
    """APEX unified intention model (ADR-014).

    A row describes a target trajectory ("subject ought to look like
    target_trajectory by time_horizon") owned by ``owning_domain`` and gated by
    ``change_approval_tier``.
    """

    __tablename__ = "intentions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subject = Column(String(64), nullable=False)  # resource kind or domain target
    target_trajectory = Column(JSON, nullable=False)
    current_state = Column(JSON, nullable=False)
    time_horizon = Column(DateTime(timezone=True), nullable=True)
    owning_domain = Column(String(64), nullable=False)
    change_approval_tier = Column(
        String(32),
        nullable=False,
        server_default="HUMAN_REVIEW",
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Resource(Base):
    """APEX resource-balance ledger row (ADR-014).

    ``kind`` is one of: time, money, attention, compute, knowledge, energy.
    ``current_balance`` is stored as ``NUMERIC(20,4)`` to avoid float drift in
    long-horizon accumulations.
    """

    __tablename__ = "resources"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    kind = Column(String(64), nullable=False)
    current_balance = Column(Numeric(20, 4), nullable=False)
    unit = Column(String(32), nullable=False)
    meta = Column(JSON, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
