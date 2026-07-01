# SESSION_HANDOFF.md — rewrite at end of every session

## Phase status

Phase 0: DONE. Phase 1: DONE (kernel cleanup + substrate). Phase 2: READY TO CUT.

## Last green commit

`<to be set on push>` phase/1-M: add plugins/scaffold canonical scaffold

Preceded by:

- `fcf1ca0` phase/1-L: final docs artefacts, neurolink BrainFlow stub, Phase 1 COMPLETE

## What this follow-up delivers (phase/1-M-plugin-template)

Phase 1's Definition-of-Done referenced a plugin-scaffold directory
(G-20 / §13 / Phase 2 §0 preamble step 8 / Phase 2 §3 prereq check 2)
that was not shipped in Groups A–L. This follow-up branch adds it as a
prerequisite to `phase/2-knowsys-plugin`.

The directory is named `plugins/scaffold/` (not `plugins/_template/`) so
its Alembic revision filenames satisfy the ADR-022 pre-commit hook,
which requires a plain lowercase plugin prefix.

Files added under `plugins/scaffold/`:

- `README.md` — layout, rename checklist, Protocol contract summary.
- `pyproject.toml` — hatchling build; deliberately omits the
  `[project.entry-points."rigpa.plugins"]` entry (scaffold is not a runtime plugin).
- `src/rigpa_plugin_scaffold/__init__.py` — re-exports `ScaffoldPlugin`.
- `src/rigpa_plugin_scaffold/plugin.py` — `ScaffoldPlugin` satisfies the
  `RigpaPlugin` Protocol from `rigpa.core.plugins` (ADR-001, ADR-009): declares
  `name`, `version`, `requires`, `provides`, `kernel_compat`, and async
  `startup` / `shutdown` / `health_check`.
- `src/rigpa_plugin_scaffold/settings.py` — `RIGPA_PLUGIN_SCAFFOLD_*` env prefix,
  Pydantic v2 `extra="forbid"` + `frozen=True` (ADR-025).
- `src/rigpa_plugin_scaffold/mcp_server/__init__.py` — optional MCP stub (ADR-011a).
- `migrations/alembic.ini` — per-plugin Alembic config, blank DSN.
- `migrations/env.py` — reads `RIGPA_DATABASE_URL`; `target_metadata = None`.
- `migrations/versions/scaffold_a00001_initial.py` — empty no-op revision using
  ADR-022 naming (`<plugin>_<hex6-12>_<slug>`).
- `tests/conftest.py` + `tests/test_plugin_contract.py` — 8 Protocol conformance
  tests (isinstance, required attrs, async lifecycle, startup/shutdown
  round-trip, health-check-under-500-ms, importability, no cross-plugin
  imports, asyncio.run smoke).

Also touched:

- `scripts/pre-commit/alembic-naming.py` — added `scaffold` to
  `PLUGIN_NAMES` allow-list so `scaffold_a00001_initial.py` passes
  ADR-022 enforcement.

Verified locally in sandbox:

- `pytest plugins/scaffold/tests/ -v` — 8 passed.
- `alembic -c plugins/scaffold/migrations/alembic.ini history` — shows
  `<base> -> scaffold_a00001_initial (head)`.
- `python3 scripts/pre-commit/alembic-naming.py plugins/scaffold/migrations/versions/scaffold_a00001_initial.py` — PASS.

Deferred to Colossus runtime (sandbox lacks the bits):

- `alembic upgrade head` + `downgrade base` round-trip against live Postgres.
- `pre-commit run --all-files` end-to-end (Group L deferred pre-existing
  lint/mypy debt; see `phase/1-N-lint-debt` scope below).
- `make doctor` end-to-end.
- CI green on GitHub Actions.

## Deviations from spec

- Phase 2 §3 prereq check 2 asks for `ls plugins/_template/`; this
  scaffold ships under `plugins/scaffold/` instead. The Phase 2 spec's
  Slice 2.1 `cp -r plugins/_template plugins/knowsys` command must be
  updated to `cp -r plugins/scaffold plugins/knowsys` at the top of
  Phase 2 work.
- `pyproject.toml` in the scaffold intentionally omits the
  `rigpa.plugins` entry point. Adding one would auto-register a no-op
  "scaffold" plugin at kernel boot; forkers add it during rename.
- Local remote URL uses the agent-proxy host (sandbox limitation), not
  the canonical github.com URL — same caveat as Phase 0.

## Pre-commit / mypy debt (deferred to phase/1-N-lint-debt)

Group L explicitly deferred `pre-commit run --all-files` and
`mypy --strict` to Colossus. Running them on `phase/1-M-plugin-template`
surfaced ~26 pre-existing issues that pre-date this branch:

- 33 `mypy --strict` errors across 13 files under
  `backend/src/rigpa/core/` (config.py, security.py, resilience/*.py,
  auth/*.py, health.py, database.py, secrets.py, valkey.py, kuzu.py,
  redis.py, llm.py, resilience/bulkhead.py). Mostly missing return-type
  annotations and untyped `Callable` decorators.
- `apps/vlifeos/snapshot.py` — 2× ANN101 on a Phase-1 stub.
- `plugins/neurolink/**` — 6× TCH00x + 6× SIM105 (BrainFlow stub).
- `bandit` argv too long — config bug, not code.

Plan: land `phase/1-M-plugin-template` first (adds scaffold + fixes
only its own lint issues); open `phase/1-N-lint-debt` immediately after
to clear the pre-existing list. Do NOT block Phase 2 kickoff on it.

## Phase 2 entry point (unblocked by this branch)

1. Merge `phase/1-M-plugin-template` into `main` (recommended: merge
   commit to preserve per-slice history). Tag `v0.1-phase-1`.
2. `git checkout -b phase/2-knowsys-plugin` from the merged tip.
3. Read `phase-02-knowsys-plugin.md` §0 preamble; run every §3 prereq check.
4. Start Slice 2.1: `cp -r plugins/scaffold plugins/knowsys` and follow
   the rename checklist in `plugins/scaffold/README.md`.
5. Rename `ScaffoldPlugin` → `KnowsysPlugin`; set
   `name="knowsys"`, `requires=("apex",)`, `provides=("notes",
   "vector_search")`, `kernel_compat=">=0.5,<1.0"`.
6. Copy `plugins/scaffold/tests/test_plugin_contract.py` verbatim into
   `plugins/knowsys/tests/` and update the imported class name — the
   Slice 2.1 acceptance tests are already there.
7. Add `knowsys` to `scripts/pre-commit/alembic-naming.py`
   `PLUGIN_NAMES` (already present in current list).

## Open questions for user

- Confirm merge strategy for Phase 1: merge-commit (recommended;
  preserves per-slice history for `git bisect`) vs squash.
- Confirm `phase/1-N-lint-debt` should ship as a separate PR after
  Phase 1 tag (recommended) rather than blocking the Phase 1 merge.
- ColBERT-v2 fastembed model download in Phase 2 Slice 2.5 needs
  outbound network on CI. Confirm before starting Phase 2.
- Phase 4 (Gnosis) is the actual producer of the `EmbeddingService`
  Protocol that Knowsys consumes in Slice 2.5. Confirm whether a local
  fastembed fallback should be wired for Phase 2 only, or whether
  Slice 2.5 should ship with a `MockEmbeddingService` and the real
  binding lands in Phase 4.
