"""Knowsys service layer (Phase 2 Slice 2.4+).

Services encapsulate business logic between the FastAPI router surface and
the SQLAlchemy ORM. Kept intentionally thin — orchestration and I/O only,
no HTTP concerns and no ORM-schema decisions.
"""
