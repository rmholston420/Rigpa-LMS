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

### Action items for Group L

- [ ] Decide canonical disposition for `domains/goals/`:
  - **Option A:** Rename directory to `domains/goals_legacy/` (or
    `apex_legacy/`); update the 4 reverse-deps + 7 test files + API router;
    keep HTTP contract `/api/v1/goals` for backward compat or migrate to
    `/api/v1/goals_legacy/`.
  - **Option B:** Delete `domains/goals/` outright. Requires reworking
    admin/dashboard/governance/agents to use APEX `Intention` and removing
    the `/api/v1/goals` router. Cleaner, more invasive.
- [ ] Drop the legacy `goals` and `goal_steps` tables from the kernel
      bootstrap migration (or write a new migration that drops them) if
      Option B is chosen.
- [ ] Remove the legacy `# noqa: F401  (legacy — renamed to apex in Group F)`
      registry comment in `backend/src/rigpa/db/registry.py`.
- [ ] After resolution, `grep -r "domains.goals" backend/src/` should match
      the spec's acceptance criterion (empty for Option B; intentional for
      Option A).

## Notes

- Group F's *new* APEX surface (Protocols, query-service stub, MeditationState
  enum) shipped under the existing `domains/apex/` and `protocols/meditation`
  paths. None of the spec's *capability* acceptance tests required the
  directory rename — only the textual `grep` acceptance did.
- `apex.protocols.Resource` is exported as an alias of `ResourceProtocol` so
  spec-literal imports keep working; the canonical name is `ResourceProtocol`
  to disambiguate from `apex.models.Resource` (the ORM).
