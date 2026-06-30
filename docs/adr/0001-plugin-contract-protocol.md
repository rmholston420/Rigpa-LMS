# ADR-001 — Plugin contract is Protocol-based

**Status:** Ratified 2026-06-29

**Decision:** Adopt the runtime-checkable Protocol form defined in
docs/PLUGIN_API.md. Retire the ABC in
`backend/src/rigpa/plugins/base.py`.

**Consequences:**

- Phase 1 must delete `plugins/base.py`'s ABC and replace it with the Protocol
  from plan §4.4.
- Optional capability Protocols (`HasRouter`, `HasMCPServer`, `HasMigrations`,
  `HasEventHandlers`) live alongside the base in `rigpa.core.plugins`.
- The existing `plugins/neurolink/` example satisfies the new Protocol with one
  rename: `health` → `health_check`.
- The loader keeps using `isinstance(instance, RigpaPlugin)` — Python's
  `@runtime_checkable` makes this work without subclassing.

**Source:** Rigpa-LMS-Integration-Plan.md §10 (ADR-001), ratified 2026-06-29.
