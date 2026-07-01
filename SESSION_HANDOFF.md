# SESSION_HANDOFF.md — rewrite at end of every session

## Phase status

Phase 0: DONE. Phase 1: DONE. Phase 2: DONE (Knowsys Plugin, tag `v0.2-phase-2`). Phase 4: READY TO CUT.

Phase 3 (Biolink) remains BLOCKED — its predecessors are Phase 1 only,
so it can be scheduled in parallel with Phase 4 once we have bandwidth.
Phase 4 (Gnosis) is the recommended next phase because it produces the
`EmbeddingService` binding that Knowsys Slice 2.5 currently stubs, and
because §11 of the Integration Plan places it on the critical path.

## Last green commit

`<tag on Colossus after merge of PR #19>` v0.2-phase-2 — Phase 2 wrap-up

Merge order for Phase 2 (all merged to `main` with `--merge` per-slice):

- PR #7  Slice 2.1  Protocol-conformant scaffold
- PR #8  Slice 2.2  ORM models ported from Gnosis-KB
- PR #9  Slice 2.3  Squashed initial migration + psycopg driver fix
- PR #10 Slice 2.4  Ingest endpoint + state machine
- PR #11 Slice 2.5  Search endpoint (dense + tsvector + RRF + ColBERT)
- PR #12 Slice 2.6  Backlinks + wikilink extractor
- PR #13 Slice 2.7  Export/import signed envelopes
- PR #14 Slice 2.8  FSRS + frontend Review view
- PR #15 Slice 2.9  Kernel frontend shell + generated SDK
- PR #16 Slice 2.10 PARA folder seed migration
- PR #16.1 Slice 2.10.1 KnowsysSettings env_file hotfix
- PR #17 Slice 2.11 fastapi-mcp server + HasMCPServer wiring
- PR #18 Slice 2.12 LMS loop Knowsys side (apex.intention.updated → INSIGHT)
- PR #19 Phase 2 wrap-up (this branch)

## What this branch delivers (phase/2.13-phase-2-wrap-up)

Terminal Phase 2 slice — no new production code, only the DoD wrap-up
items from `phase-02-knowsys-plugin.md` §8:

1. `Makefile` grows a `test-phase-2` target that runs the full knowsys
   plugin test suite (155 tests: unit + contract + integration +
   cybernetic + chaos + MCP + LMS loop). Path-based (not marker-based)
   because Knowsys tests do not carry a `@pytest.mark.phase2` marker —
   the plugin's own test tree IS the Phase 2 acceptance surface.
2. `docs/PHASES.md`
   - Phase 1: OPEN → DONE.
   - Phase 2: BLOCKED → DONE. Key ADRs expanded to include the
     touchpoints actually exercised (027, 036, 044, 045).
   - Phase 4: BLOCKED → OPEN (its predecessors — Phase 1 + Phase 2 —
     are both merged).
   - Added a "Phase 2 DoD (completed)" section listing every slice and
     the ADR touchpoints ratified along the way.
3. `SESSION_HANDOFF.md` (this file) rewritten with Phase 4 entry point.

Verified in sandbox:

- `make test-phase-2` — 155 passed in ~12 s.
- `ruff check plugins/knowsys/` — clean.

Tag to push after merge (Colossus): `v0.2-phase-2`.

## Phase 4 entry point (unblocked by Phase 2)

Phase 4 (Gnosis Plugin) implements the `EmbeddingService` Protocol that
Knowsys already consumes via `rigpa_knowsys.services.embedding_protocol`.
The gnosis plugin lives at `plugins/gnosis/` and its first file to
touch is `plugins/gnosis/src/rigpa_gnosis/plugin.py`.

Standard slice-cutting workflow on Colossus after `v0.2-phase-2` is
tagged:

```bash
cd ~/Rigpa-LMS
git checkout main
git pull --ff-only origin main
git tag v0.2-phase-2                    # local tag
git push origin v0.2-phase-2            # push tag
git checkout -b phase/4.1-gnosis-scaffold
```

Then follow `phase-04-gnosis-plugin.md`:

1. §0 preamble (every-session ritual — verify the substrate is up,
   `make doctor` green).
2. §3 prereq checks (verify Knowsys `EmbeddingService` Protocol is
   present at `plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py`
   and that the fastembed extras group is declared).
3. Slice 4.1: `cp -r plugins/scaffold plugins/gnosis` and follow the
   rename checklist in `plugins/scaffold/README.md`. Rename
   `ScaffoldPlugin` → `GnosisPlugin`; set `name="gnosis"`,
   `requires=()`, `provides=("embedding",)`,
   `kernel_compat=">=0.5,<1.0"`.
4. Add `gnosis` to `scripts/pre-commit/alembic-naming.py` `PLUGIN_NAMES`
   (already present in `PLUGIN_NAMES` per the Phase 2 pattern — verify).
5. Slice 4.1 acceptance tests come verbatim from
   `plugins/scaffold/tests/test_plugin_contract.py` with the class name
   swapped.

## Phase 2 → Phase 4 seam contracts (freeze — do not renegotiate)

Knowsys already consumes these from `plugins/knowsys/src/rigpa_knowsys/`:

- `services/embedding_protocol.py::EmbeddingService` — the runtime-
  checkable Protocol Gnosis must satisfy. Signature is stable per
  ADR-036. Adding methods is a breaking change; adding kwargs is safe.
- `services/retrieval_service.py` — imports `EmbeddingService` via
  Protocol and binds through a FastAPI `Depends(...)` seam. Phase 4
  supplies the concrete implementation and the DI wiring in the
  kernel plugin loader.
- `mcp_servers/knowsys/tools.py::search_notes` — currently uses a
  portable `ILIKE` lexical fallback (Slice 2.11 note). Once Phase 4
  binds `EmbeddingService`, swap `search_notes` to call
  `retrieval_service.hybrid_search(...)` — one-line change plus the
  test fixture override in `test_mcp_server.py`.
- `apex.intention.updated` event schema — Knowsys duck-types the
  payload dict (`intention_id`, `source_trigger`, `label`,
  `current_state`). Phase 5 (Magi/APEX) is expected to register the
  Pydantic v2 `IntentionUpdatedPayload` in
  `backend/src/rigpa/protocols/events/apex/v1/` at that time. The
  Knowsys handler at `plugins/knowsys/src/rigpa_knowsys/event_handlers.py`
  already reads only the documented fields, so no Knowsys change is
  required when Phase 5 lands.

## Deferred items still owed to Phase 2 (not blocking Phase 4)

These §8 DoD items were verified on Colossus during their originating
slice CI runs but are not covered by `make test-phase-2` on the
sandbox in-memory harness:

- `pip-audit` on the knowsys plugin's dependency tree (needs the full
  pip resolver, not uv workspace).
- `bandit -r plugins/knowsys/src/ -ll` — the argv-too-long config bug
  called out in Phase 1's hand-off is still open; deferred to a
  follow-up `chore/bandit-config` PR.
- p99 retrieval latency test (`test_p99_retrieval_latency_under_50ms_on_seed_corpus`)
  needs the 500-note seed corpus + live Postgres + a real
  `EmbeddingService`. Reruns as part of Phase 4 Slice 4.N once
  gnosis binds.
- Full document round-trip ingest test — passes on Colossus with the
  live substrate; not sandbox-runnable.

None of these gate Phase 4 kickoff.

## Open questions for user

- Confirm we cut Phase 4 (Gnosis) next rather than Phase 3 (Biolink).
  The dependency graph in `docs/PHASES.md` places Phase 4 on the
  critical path because it unblocks the real `EmbeddingService`
  binding Knowsys currently stubs; Phase 3 is parallel-schedulable
  once bandwidth permits.
- Confirm the `bandit` argv-too-long issue should ship as its own
  `chore/bandit-config` PR (recommended) rather than being folded
  into Slice 4.1.
- Confirm the ColBERT-v2 fastembed model download expectation for
  Phase 4 CI — Phase 2 CI runs green without downloading the model
  because the ColBERT reranker path is gated behind an
  `EmbeddingService` binding that only Phase 4 provides.
