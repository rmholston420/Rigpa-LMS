# plugins/scaffold — Rigpa-LMS plugin scaffold

Canonical starting point for every new Rigpa-LMS plugin. Copy this directory,
rename `scaffold` → `<yourname>` and `rigpa_plugin_scaffold` → `rigpa_<yourname>`,
then implement.

Referenced by:

- ADR-001 (Protocol plugin contract)
- ADR-005 (monorepo plugins as siblings)
- ADR-007 (no cross-plugin foreign keys)
- ADR-009 (plugin dependency declarations)
- ADR-022 (Alembic revision naming)
- ADR-024 (spec slicing) + `docs/SLICE_TEMPLATE.md`
- ADR-025 (Python coding standard) + `docs/CODING_STANDARD.md`
- G-20 (plugin scaffold as Phase 1 deliverable)

## Canonical layout

```
plugins/<name>/
├── pyproject.toml                                  # hatchling build; rigpa.plugins entry point
├── README.md
├── src/
│   └── rigpa_<name>/
│       ├── __init__.py                             # exports the Plugin class
│       ├── plugin.py                               # RigpaPlugin Protocol impl (ADR-001)
│       ├── settings.py                             # RIGPA_PLUGIN_<NAME>_* env (Pydantic v2)
│       └── mcp_server/
│           └── __init__.py                         # optional MCP server (HasMCPServer)
├── migrations/
│   ├── alembic.ini                                 # per-plugin Alembic config
│   ├── env.py                                      # imports plugin models only
│   └── versions/
│       └── <name>_<hex6-12>_initial.py             # ADR-022 naming (empty in scaffold)
└── tests/
    ├── __init__.py
    ├── conftest.py
    └── test_plugin_contract.py                     # RigpaPlugin Protocol conformance
```

## Rename checklist

When forking this scaffold into `plugins/<name>/`:

1. Rename directory `plugins/scaffold/` → `plugins/<name>/`.
2. Rename package `src/rigpa_plugin_scaffold/` → `src/rigpa_<name>/`.
3. In `pyproject.toml`: update `name`, `description`, `[project.entry-points."rigpa.plugins"]`
   entry, and `[tool.hatch.build.targets.wheel] packages`.
4. In `src/rigpa_<name>/plugin.py`: rename class `ScaffoldPlugin` → `<Name>Plugin`
   and set `name`, `version`, `requires`, `provides`, `kernel_compat`.
5. In `src/rigpa_<name>/settings.py`: change env prefix
   `RIGPA_PLUGIN_SCAFFOLD_` → `RIGPA_PLUGIN_<NAME>_`.
6. Rename `migrations/versions/scaffold_a00001_initial.py` → `<name>_<hex>_initial.py`
   and update `revision = "<name>_<hex>_initial"` per ADR-022.
7. In `tests/test_plugin_contract.py`: update import path and class name.
8. Register the plugin in the workspace root `pyproject.toml` if not auto-discovered.
9. Add the new plugin name to `scripts/pre-commit/alembic-naming.py`
   `PLUGIN_NAMES` allow-list.

## Protocol contract

Every plugin must satisfy the runtime-checkable `RigpaPlugin` Protocol from
`rigpa.core.plugins` (ADR-001, ADR-009):

- `name: str` — snake_case identifier
- `version: str` — semver
- `requires: tuple[str, ...]` — plugin names that must load first
- `provides: tuple[str, ...]` — capability tags
- `kernel_compat: str` — PEP 440 spec, e.g. `">=0.1,<1.0"`
- `async startup(app: FastAPI) -> None`
- `async shutdown() -> None`
- `async health_check() -> dict[str, Any]`

Optional capability Protocols the scaffold stubs are compatible with:

- `HasRouter.get_router() -> APIRouter`
- `HasMCPServer.get_mcp_server() -> object`
- `HasMigrations.migrations_path: Path`
- `HasEventHandlers.get_event_handlers() -> dict[str, object]`

The scaffold's `test_plugin_contract.py` proves the base Protocol is
satisfied and that `health_check()` returns in under 500 ms.

## Non-goals

- No live database access from the scaffold. `migrations/versions/` ships an
  empty revision so `alembic upgrade head` / `downgrade base` is a valid
  round-trip; real plugins replace it.
- No cross-plugin foreign keys (ADR-007). The scaffold's Alembic env does not
  import the shared `Base.metadata` — plugin models opt in explicitly.
- Not a runtime plugin. `pyproject.toml` deliberately omits the
  `rigpa.plugins` entry point so the scaffold cannot be accidentally loaded
  by the kernel.
