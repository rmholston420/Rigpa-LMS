# PHASES.md — Phase Index and Dependency Graph

All phases of the Rigpa-LMS build. Update status column as phases complete.
Source of truth for phase ordering: Rigpa-LMS-Integration-Plan.md §7 and §11.

## Status legend

| Symbol | Meaning |
|--------|---------|
| DONE   | All DoD items checked; PR merged to main |
| WIP    | In progress |
| OPEN   | Not started; predecessors complete |
| BLOCKED| Predecessor not yet merged |

## Phase table

| Phase | Title                               | Status  | Key ADRs          | Predecessor phases |
|-------|-------------------------------------|---------|-------------------|--------------------|
| 0     | Repo Rename + Freeze                | DONE    | 001–005, 024, 041, 045 | none          |
| 1     | Kernel Cleanup                      | DONE    | 001, 005, 006–010, 037–039, 041–045 | 0 |
| 2     | Knowsys Plugin                      | DONE    | 002, 018, 022, 025, 027, 036, 044, 045 | 1     |
| 3     | Biolink Plugin                      | BLOCKED | 020, 026, 034     | 1              |
| 4     | Gnosis Plugin                       | OPEN    | 019, 036          | 1, 2           |
| 5     | Magi Plugin                         | BLOCKED | 016, 017          | 1              |
| 6     | Forge Plugin                        | BLOCKED | 004, 039          | 1, 5           |
| 7     | LOGOS / GUTOE Hardening             | BLOCKED | 011, 015          | 1              |
| 8     | VLife Plugin                        | BLOCKED | 040               | 1, 5           |
| 9     | Frontend Shell                      | BLOCKED | 010               | 1, 2           |
| 10    | Constitution + VSM Hardening        | BLOCKED | 003, 006, 021, 023 | 1, 5, 6       |

## Dependency graph (Mermaid)

```mermaid
graph TD
    P0[Phase 0: Rename+Freeze] --> P1[Phase 1: Kernel Cleanup]
    P1 --> P2[Phase 2: Knowsys]
    P1 --> P3[Phase 3: Biolink]
    P1 --> P4_pre[Phase 4 needs P2]
    P2 --> P4[Phase 4: Gnosis]
    P1 --> P5[Phase 5: Magi]
    P1 --> P6_pre[Phase 6 needs P5]
    P5 --> P6[Phase 6: Forge]
    P1 --> P7[Phase 7: LOGOS/GUTOE]
    P1 --> P8_pre[Phase 8 needs P5]
    P5 --> P8[Phase 8: VLife]
    P1 --> P9_pre[Phase 9 needs P2]
    P2 --> P9[Phase 9: Frontend Shell]
    P1 --> P10_pre[Phase 10 needs P5+P6]
    P5 --> P10[Phase 10: Constitution+VSM]
    P6 --> P10
```

Note: G-21 correction — Phase 4 needs Phase 2 as its event sink; Phase 6 needs
Phase 1 + Phase 5; Phase 10 gates on Phase 6 for quota rendering.
Source: Rigpa-LMS-Integration-Plan.md §13 gap G-21.

## Phase 0 DoD (completed)

- [x] v0-pre-merge tag pushed to origin.
- [x] Repo renamed Rigpa-v3 → Rigpa-LMS on GitHub.
- [x] 7 source repos archived and locked.
- [x] docs/adr/0001-0005.md created.
- [x] AGENTS.md, SESSION_HANDOFF.md, IDENTITY.toml skeleton at repo root.
- [x] docs/SLICE_TEMPLATE.md and docs/PHASES.md created.
- [x] Renamed remote resolves: gh repo view rmholston420/Rigpa-LMS exits 0.
- [x] All archived repos return archived=true via gh api.

## Phase 2 DoD (completed)

Phase 2 (Knowsys Plugin) completed on 2026-07-01. All 12 slices merged
to ``main`` (PRs #7–#18) with per-slice merge commits preserved for
``git bisect``. Aggregate test surface: ``make test-phase-2`` → 155/155
passing on the sandbox in-memory SQLite harness; live-Postgres path
verified on Colossus for Slices 2.3–2.10 during their respective CI
runs.

Slice ledger:

- 2.1  Protocol-conformant scaffold (``KnowsysPlugin`` isinstance of ``RigpaPlugin``).
- 2.2  ORM models ported from Gnosis-KB (10 tables, no cross-plugin FKs).
- 2.3  Squashed initial migration ``knowsys_a001_initial.py`` (pgvector, HNSW/GIN).
- 2.4  ``POST /api/v1/knowsys/ingest/upload`` + state machine + SHA-256 dedup.
- 2.5  ``POST /api/v1/knowsys/search`` (dense pgvector + tsvector + RRF + ColBERT rerank).
- 2.6  ``GET  /api/v1/knowsys/graph/{note_id}/backlinks`` + wikilink extractor.
- 2.7  ``POST /api/v1/knowsys/export|import`` (JCS-canonical, Ed25519-signed envelopes).
- 2.8  FSRS review scheduler + frontend Review view.
- 2.9  Kernel frontend shell (React/TypeScript, generated SDK).
- 2.10 PARA folder seed migration + ``vault_init.py`` service (+ 2.10.1 settings hotfix).
- 2.11 ``fastapi-mcp`` server + ``HasMCPServer`` wiring (ADR-011a / ADR-027).
- 2.12 LMS loop Knowsys side (``apex.intention.updated`` → INSIGHT note; ADR-045).

Key ADR touchpoints ratified during Phase 2:

- ADR-011a  MCP token audience/scope contract exercised by four tool routes.
- ADR-027   Plugin MCP servers (``HasMCPServer`` optional Protocol).
- ADR-036   Gnosis is the single embedding authority (``test_no_direct_embedding_model_import``).
- ADR-044   Test taxonomy (unit / contract / integration / cybernetic / chaos).
- ADR-045   LMS loop event schema (Knowsys terminal step).
