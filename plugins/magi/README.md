# plugins/magi — Rigpa-LMS Magi council plugin

The Magi plugin hosts the councillor council (Phase 5). **Slice 5.1 ships a
pure scaffold only** — a Protocol-conformant plugin with settings and an
empty initial migration. There is no councillor schema, no roster, no
persistence tables, and no council logic yet; those land in Slice 5.2+.

Cloned from `plugins/scaffold` per that directory's rename checklist and
mirrors the shipped conventions of `plugins/gnosis`.

## Layout

```
plugins/magi/
├── pyproject.toml                                  # hatchling build; rigpa.plugins entry point
├── README.md
├── src/
│   └── rigpa_magi/
│       ├── __init__.py                             # exports MagiPlugin
│       ├── plugin.py                               # RigpaPlugin Protocol impl (ADR-001)
│       ├── settings.py                             # RIGPA_PLUGIN_MAGI_* env (Pydantic v2)
│       └── mcp_server/
│           └── __init__.py                         # optional MCP server (HasMCPServer)
├── migrations/
│   ├── alembic.ini                                 # per-plugin Alembic config
│   ├── env.py                                      # empty target metadata (no tables)
│   └── versions/
│       └── magi_a00001_initial.py                  # ADR-022 naming; empty revision
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_plugin_contract.py                     # RigpaPlugin Protocol conformance
    └── test_settings.py                            # RIGPA_PLUGIN_MAGI_* env coverage
```

## Plugin identity

- `name = "magi"`, `version = "0.1.0"`
- `requires = ()`, `provides = ()` (no capabilities exported by the scaffold)
- `kernel_compat = ">=0.5,<1.0"` (matches Gnosis/Knowsys)
- Entry point: `magi = "rigpa_magi.plugin:MagiPlugin"` under `rigpa.plugins`

## Settings

`MagiSettings` (env prefix `RIGPA_PLUGIN_MAGI_`, Pydantic v2, `extra="forbid"`):

| Field | Default |
| --- | --- |
| `enabled` | `True` |
| `max_councillors` | `9` |
| `default_resolution_strategy` | `"MAJORITY"` |
| `council_rate_limit_per_day` | `200` |
| `first_token_p50_ms` | `800` |
| `first_token_p99_ms` | `3000` |
| `attention_proxy_max_messages_per_30m` | `20` |

## Non-goals (Slice 5.1)

- No councillor schema or seed roster (5.2).
- No persistence tables — the initial migration is empty (5.9).
- No router endpoints, orchestrator, LLM, or SSE surface (5.5+).
- No cross-plugin imports (ADR-007; events-only coupling).
