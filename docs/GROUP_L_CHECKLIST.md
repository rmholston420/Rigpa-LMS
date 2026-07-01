# Group L — Deferred Lint / Rename Sweep

Running checklist of items intentionally postponed by earlier Phase 1 groups.
Each entry MUST be resolved (or explicitly re-deferred with rationale) before
Group L closes Phase 1.

## From Group F — APEX promotion (commit pending)

The spec for Group F (paste.txt §1.F1) prescribes:

```bash
git mv backend/src/rigpa/domains/goals backend/src/rigpa/domains/apex
grep -r "domains.goals" backend/src/ --include="*.py" -l \
  | xargs sed -i 's/domains\.goals/domains.apex/g'
```

This was **not executed** in Group F because the spec did not account for:

1. `backend/src/rigpa/domains/apex/` already existed (added Group C) with the
   `Intention` and `Resource` ORM models — `git mv goals apex` would clobber
   it.
2. `backend/src/rigpa/domains/goals/` is a complete legacy domain with its
   own router (`/api/v1/goals`), executor, simulation, supervisor, and
   adapters. Four other domains reverse-depend on it:

   - `domains/admin/service.py` (`from rigpa.domains.goals.models import Goal`)
   - `domains/dashboard/service.py` (`Goal` ORM queries)
   - `domains/governance/service.py` (`get_supervisor`)
   - `domains/agents/service.py` (`ADAPTER_REGISTRY`)

   Plus 7 test files under `tests/domains/test_goals_*.py`.

3. Renaming `Goal` → `Intention` is a *semantic* refactor, not a textual
   `sed`. The legacy `Goal` model is a user-facing task tracker; the APEX
   `Intention` is the kernel target-trajectory primitive. They are different
   concepts.

### Resolution (Group L — 2026-06-30)

**Option A adopted.** `domains/goals/` is kept as a coexisting legacy
user-facing task tracker alongside the APEX `Intention` primitive. Rationale:

1. Four other domains reverse-depend on the legacy `Goal` ORM model
   (`admin`, `dashboard`, `governance`, `agents`) plus 7 test files.
   Reworking them out of scope for Phase 1.
2. `Intention` and `Goal` model genuinely different concepts (kernel
   target-trajectory vs. user task tracker) per the analysis above; the
   spec's `sed` rename would have collapsed them incorrectly.
3. The spec acceptance criterion for Group F was *capability* (APEX
   Protocols, query-service stub, MeditationState enum) — all of which
   landed under `domains/apex/`. The textual `grep` rename was only a
   migration aid and is superseded by the capability test.

**Status:**

- [x] `domains/goals/` retained as legacy (HTTP contract `/api/v1/goals`
      unchanged).
- [x] APEX `Intention` is the canonical kernel target-trajectory primitive;
      new code consumes APEX, not `Goal`.
- [x] `backend/src/rigpa/db/registry.py` legacy comment rewritten to reflect
      the coexistence model (no longer claims a rename happened).
- [x] `docs/schemas/goal.json` documents Goal as a legacy alias of the
      Intention schema for any external consumer that still emits Goal
      payloads.
- [ ] Phase 2+ may revisit Option B (full deletion) once `admin`,
      `dashboard`, `governance`, and `agents` migrate off the legacy `Goal`
      ORM. That migration is tracked separately, not as a Phase 1 blocker.

## Notes

- Group F's *new* APEX surface (Protocols, query-service stub, MeditationState
  enum) shipped under the existing `domains/apex/` and `protocols/meditation`
  paths. None of the spec's *capability* acceptance tests required the
  directory rename — only the textual `grep` acceptance did.
- `apex.protocols.Resource` is exported as an alias of `ResourceProtocol` so
  spec-literal imports keep working; the canonical name is `ResourceProtocol`
  to disambiguate from `apex.models.Resource` (the ORM).
