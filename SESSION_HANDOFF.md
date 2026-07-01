# SESSION_HANDOFF.md — rewrite at end of every session

## Phase status

Phase 0: DONE. Phase 1: DONE (kernel cleanup + substrate). Phase 2: READY TO CUT.

## Last green commit

`<to be set on push>` phase/1-M: add plugins/_template canonical scaffold

Preceded by:

- `fcf1ca0` phase/1-L: final docs artefacts, neurolink BrainFlow stub, Phase 1 COMPLETE

## What this follow-up delivers (phase/1-M-plugin-template)

Phase 1's Definition-of-Done referenced a `plugins/_template/` scaffold
(G-20 / §13 / Phase 2 §0 preamble step 8 / Phase 2 §3 prereq check 2)
that was not shipped in Groups A–L. This follow-up branch adds it as a
prerequisite to `phase/2-knowsys-plugin`.

Files added under `plugins/_template/`:

- `README.md` — layout, rename checklist, Protocol contract summary.
- `pyproject.toml` — hatchling build; deliberately omits the
  `[project.entry-points."rigpa.plugins"]` entry (template is not a runtime plugin).
- `src/rigpa_plugin_template/__init__.py` — re-exports `TemplatePlugin`.
- `src/rigpa_plugin_template/plugin.py` — `TemplatePlugin` satisfies the
  `RigpaPlugin` Protocol from `rigpa.core.plugins` (ADR-001, ADR-009): declares
  `name`, `version`, `requires`, `provides`, `kernel_compat`, and async
  `startup` / `shutdown` / `health_check`.
- `src/rigpa_plugin_template/settings.py` — `RIGPA_PLUGIN_TEMPLATE_*` env prefix,
  Pydantic v2 `extra="forbid"` + `frozen=True` (ADR-025).
- `src/rigpa_plugin_template/mcp_server/__init__.py` — optional MCP stub (ADR-011a).
- `migrations/alembic.ini` — per-plugin Alembic config, blank DSN.
- `migrations/env.py` — reads `RIGPA_DATABASE_URL`; `target_metadata = None`.
- `migrations/versions/template_a001_initial.py` — empty no-op revision using
  ADR-022 naming (`<plugin>_a<NNN>_<slug>`).
- `tests/conftest.py` + `tests/test_plugin_contract.py` — 8 Protocol conformance
  tests (isinstance, required attrs, async lifecycle, startup/shutdown
  round-trip, health-check-under-500-ms, importability, no cross-plugin
  imports, asyncio.run smoke).

Verified locally in sandbox:

- `pytest plugins/_template/tests/ -v` — 8 passed in 0.03 s.
- `alembic -c plugins/_template/migrations/alembic.ini history` — shows
  `<base> -> template_a001_initial (head)`.

Deferred to Colossus runtime (sandbox lacks the bits):

- `alembic upgrade head` + `downgrade base` round-trip against live Postgres.
- `ruff / black / mypy --strict` on the new files (CI will cover; matches
  Group L's deferred list).
- `make doctor` end-to-end.
- `pre-commit run --all-files`.
- CI green on GitHub Actions.

## Deviations from spec

- Phase 2 §3 prereq check 2 (`ls plugins/_template/`) expected these files
  as a Phase 1 deliverable but they were missing on `fcf1ca0`. This
  follow-up branch, `phase/1-M-plugin-template`, closes that gap on top
  of `phase/1-kernel-cleanup` so Slice 2.1's `cp -r plugins/_template
  plugins/knowsys` command runs as written.
- `pyproject.toml` in the template intentionally omits the
  `rigpa.plugins` entry point. Adding one would auto-register a no-op
  "template" plugin at kernel boot; forkers add it during rename.
- Local remote URL uses the agent-proxy host (sandbox limitation), not
  the canonical github.com URL — same caveat as Phase 0.

## Phase 2 entry point (unblocked by this branch)

1. Merge `phase/1-M-plugin-template` into `phase/1-kernel-cleanup` (or
   open two PRs to `main`: L then M).
2. `git checkout -b phase/2-knowsys-plugin` from the merged tip.
3. Read `phase-02-knowsys-plugin.md` §0 preamble; run every §3 prereq check.
4. Start Slice 2.1: `cp -r plugins/_template plugins/knowsys` and follow
   the rename checklist in `plugins/_template/README.md`.
5. Rename `TemplatePlugin` → `KnowsysPlugin`; set
   `name="knowsys"`, `requires=("apex",)`, `provides=("notes",
   "vector_search")`, `kernel_compat=">=0.5,<1.0"`.
6. Copy `plugins/_template/tests/test_plugin_contract.py` verbatim into
   `plugins/knowsys/tests/` and update the imported class name — the
   Slice 2.1 acceptance tests are already there.

## Open questions for user

- Confirm the follow-up should land as a small PR on top of
  `phase/1-kernel-cleanup` (recommended, keeps Phase 1 DoD honest)
  rather than being squashed into the existing branch.
- Confirm CI on GitHub Actions is expected to cover
  ruff/black/mypy/bandit for the template files — no separate lint
  workflow needed.
- ColBERT-v2 fastembed model download in Phase 2 Slice 2.5 needs
  outbound network on CI. Confirm before starting Phase 2.
- Phase 4 (Gnosis) is the actual producer of the `EmbeddingService`
  Protocol that Knowsys consumes in Slice 2.5. Confirm whether a local
  fastembed fallback should be wired for Phase 2 only, or whether
  Slice 2.5 should ship with a `MockEmbeddingService` and the real
  binding lands in Phase 4.
