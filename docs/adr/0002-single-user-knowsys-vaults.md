# ADR-002 — Single-user with Knowsys-vault sharing primitives

**Status:** Ratified 2026-06-29

**Decision:** Rigpa-LMS is a single-user personal LMS. Multi-tenant logic is not
carried forward. Sharing happens only at the Knowsys vault level, where individual
notes or collections can be exported, signed, and optionally imported by another
Rigpa-LMS instance.

**Consequences:**

- Drop from Gnosis-KB during Phase 2: `core/namespace.py`, multi-user logic in
  `core/auth.py`, the `users` table beyond a single principal, `routers/users.py`,
  and multi-tenant filters across all routers.
- Keep the `shared_vault` data model, reinterpreted as a vault-export envelope (a
  signed bundle of notes with provenance) instead of a multi-tenant share.
- Auth simplifies to: one user, one JWT issuer, one principal. Roles still exist
  for agent personas in VLife, but tenant isolation does not.
- Migration squash for Knowsys collapses 8 alembic migrations into a single-user
  `001_initial_knowsys.py`.
- VLife personas are not users — they are agent identities owned by the single user.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-002), ratified 2026-06-29.
