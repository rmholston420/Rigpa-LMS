"""Knowsys data seed migrations (Slice 2.10+).

Kept separate from ``migrations/versions/`` (Alembic schema migrations) so
seeds can be re-run independently of DDL upgrades. Every module here must
be idempotent — see ``knowsys_seed_para_folders`` for the reference shape.
"""
