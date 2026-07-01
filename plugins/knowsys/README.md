# plugins/knowsys — Rigpa-LMS Knowsys plugin

Vault-first notes, PARA folders, three-vector retrieval, FSRS review. Knowsys
is the second real plugin in Rigpa-LMS after `neurolink`, built in Phase 2
on top of the v0.5 kernel API frozen at tag `v0.1-phase-1`.

## Status

Slice 2.1 (scaffold rename) — done. Slices 2.2 – 2.12 land models,
migrations, ingest, retrieval, MCP server, and the LMS loop.

## Referenced by

- ADR-001 (Protocol plugin contract)
- ADR-002 (single-user Knowsys vaults)
- ADR-007 (no cross-plugin foreign keys)
- ADR-009 (plugin dependency declarations)
- ADR-010 (frontend extension contract)
- ADR-011a (MCP OAuth JWT + input-schema validation)
- ADR-016 – ADR-023 (Knowsys domain ADRs)
- ADR-022 (Alembic revision naming: `knowsys_<hex>_<slug>`)
- ADR-025 (Python coding standard)
- ADR-027 (Knowsys three-vector retrieval)
- ADR-035 (vault as source of truth)
- ADR-036 (two-tier vector DB; gnosis is the sole embedding authority)
- ADR-041 (IDENTITY.toml at kernel boot)
- ADR-044 (test taxonomy)
- ADR-045 (uv 0.11.19 pin)

## Layout

```
plugins/knowsys/
├── pyproject.toml                                  # hatchling build; rigpa.plugins entry point
├── README.md
├── src/
│   └── rigpa_knowsys/
│       ├── __init__.py                             # exports KnowsysPlugin
│       ├── plugin.py                               # RigpaPlugin Protocol impl (ADR-001)
│       ├── settings.py                             # RIGPA_PLUGIN_KNOWSYS_* env (Pydantic v2)
│       └── mcp_server/
│           └── __init__.py                         # MCP server stub (Slice 2.11)
├── migrations/
│   ├── alembic.ini                                 # per-plugin Alembic config
│   ├── env.py                                      # imports Knowsys models only (Slice 2.3)
│   └── versions/                                   # populated in Slice 2.3
└── tests/
    ├── __init__.py
    ├── conftest.py
    └── test_plugin_contract.py                     # Slice 2.1 contract + ADR-036 invariant
```

## Plugin contract (Slice 2.1)

`KnowsysPlugin` declares:

- `name = "knowsys"`
- `requires = ("apex",)` — consumes `apex.intention.updated` (Slice 2.12)
- `provides = ("notes", "vector_search")` — read side for other plugins
- `kernel_compat = ">=0.5,<1.0"` — targets the Phase 1 frozen API

`health_check()` returns in under 500 ms without touching I/O (Slice 2.1
acceptance budget). Real dependency checks (Postgres, pgvector, KuzuDB, MCP
server) are added in later slices while staying inside the budget.

## ADR-036 invariant

Knowsys **must never** import an embedding-model client directly. Gnosis
is the single embedding authority. The only permitted embedding path is
`rigpa_knowsys.services.embedding_protocol.EmbeddingService` (introduced in
a later slice).

The `test_no_direct_embedding_model_import` contract test AST-walks every
file under `src/rigpa_knowsys/` and asserts none of them import
`fastembed`, `sentence_transformers`, `openai`, `anthropic`, `cohere`, or
any other model client.

## Running tests

```bash
# From repo root (workspace-aware):
uv sync
uv run --package rigpa-knowsys pytest plugins/knowsys/tests -v
```
