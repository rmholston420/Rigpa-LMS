# plugins/gnosis — Rigpa-LMS embedding service

Gnosis is the retrieval-side embedding plugin for Rigpa-LMS. It owns
dense (`bge-base-en-v1.5`, 768-dim) and ColBERT-v2 token (128-dim)
embeddings behind the `EmbeddingService` Protocol frozen in Phase 2
(`plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py`,
PR #11).

Slice 4.1 delivers the Protocol-conformant plugin scaffold only. Live
model loading, HTTP surface, MCP server, and cross-plugin wiring land in
Slices 4.2–4.13 per `docs/Rigpa-LMS-Integration-Plan.md`.

Referenced by:

- ADR-001 (Protocol plugin contract)
- ADR-005 (monorepo plugins as siblings)
- ADR-007 (no cross-plugin foreign keys)
- ADR-009 (plugin dependency declarations)
- ADR-022 (Alembic revision naming)
- ADR-025 (Python coding standard)
- `docs/Rigpa-LMS-Integration-Plan.md` — Phase 4 (Gnosis) plan

## Slice 4.1 scope

- `GnosisPlugin` class satisfying the runtime-checkable `RigpaPlugin`
  Protocol.
- `requires = ()` — Gnosis has no runtime plugin dependencies. Knowsys
  consumes the `EmbeddingService` via the frozen Protocol seam, not via
  a plugin-loader edge (which would introduce a cycle).
- `provides = ("embedding",)` — capability tag matching the Protocol
  surface Knowsys queries against.
- `kernel_compat = ">=0.5,<1.0"` — matches Knowsys.
- Empty Alembic migration (`gnosis_a00001_initial`) that round-trips
  `upgrade head` / `downgrade base` on a fresh database.
- Empty MCP server module (removed if not adopted by Slice 4.12).
- Protocol-conformance test suite mirroring Knowsys / scaffold.

Non-goals for Slice 4.1:

- No `EmbeddingService` implementation (Slice 4.2 lands
  `LocalEmbeddingService` with dense + `embed_tokens()` for ColBERT).
- No HTTP router (Slice 4.7).
- No MCP tools (Slice 4.12).
- No cross-plugin imports of `rigpa_knowsys` (ADR-007). Knowsys owns the
  Protocol; Gnosis imports it, but the `test_no_cross_plugin_imports`
  contract test asserts we do not leak the concrete Knowsys package
  surface.

## Layout

```
plugins/gnosis/
├── pyproject.toml                                  # hatchling build; rigpa.plugins entry point
├── README.md
├── src/
│   └── rigpa_gnosis/
│       ├── __init__.py                             # exports GnosisPlugin
│       ├── plugin.py                               # RigpaPlugin Protocol impl (ADR-001)
│       ├── settings.py                             # RIGPA_PLUGIN_GNOSIS_* env (Pydantic v2)
│       └── mcp_server/
│           └── __init__.py                         # placeholder (Slice 4.12)
├── migrations/
│   ├── alembic.ini                                 # per-plugin Alembic config
│   ├── env.py                                      # imports plugin models only
│   └── versions/
│       └── gnosis_a00001_initial.py                # ADR-022 naming (empty)
└── tests/
    ├── __init__.py
    ├── conftest.py
    └── test_plugin_contract.py                     # RigpaPlugin Protocol conformance
```

## Protocol contract

`GnosisPlugin` satisfies `rigpa.core.plugins.RigpaPlugin` (ADR-001):

- `name = "gnosis"`
- `version = "0.1.0"`
- `requires = ()`
- `provides = ("embedding",)`
- `kernel_compat = ">=0.5,<1.0"`
- `async startup(app: FastAPI) -> None`
- `async shutdown() -> None`
- `async health_check() -> dict[str, Any]`

The Slice 4.1 `startup`/`shutdown` are no-ops so `health_check()` stays
under the 500 ms Phase 2 budget without touching I/O. Slice 4.2 will
add lazy model-loader wiring gated by `PHASE_4_LIVE_MODEL=1`.

## Testing

```
cd plugins/gnosis && uv run pytest -x
```

Or the future Phase 4 aggregate (added in Slice 4.13):

```
make test-phase-4
```

## Non-goals

- No live database access from Slice 4.1. The initial revision is empty
  so `alembic upgrade head` / `downgrade base` is a valid round-trip;
  Slice 4.4 populates it if any Gnosis-owned tables are required.
- No cross-plugin foreign keys (ADR-007). Gnosis and Knowsys share
  logical UUID references only.
- No hard runtime dependency on Knowsys. Gnosis imports the
  `EmbeddingService` Protocol type at type-check time only, so it can
  be reused by any future plugin that needs embeddings.
