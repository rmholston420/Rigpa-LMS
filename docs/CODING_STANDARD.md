# Rigpa-LMS Python Coding Standard (ADR-025)

This is the canonical Python coding standard for the Rigpa-LMS monorepo.
Every kernel module and every plugin MUST conform. The rules below are
mechanically enforced by the toolchain wherever possible; the rest live as
review-time obligations.

---

## 1 · Toolchain

| Tool        | Pin              | Purpose                                  |
| ----------- | ---------------- | ---------------------------------------- |
| Python      | 3.13.x           | Runtime + type evaluation                |
| uv          | 0.11.x           | Dependency + workspace management        |
| black       | 25.x             | Formatter (line length 100, py313)       |
| ruff        | 0.6+             | Linter (replaces flake8/isort/pyupgrade) |
| mypy        | 1.10+ `--strict` | Static typing for kernel + protocols     |
| pytest      | 9.x              | Unit + integration test runner           |
| bandit      | 1.7+             | Static security scan                     |
| pip-audit   | 2.7+             | Dependency vulnerability scan            |
| pre-commit  | 4.x              | Local guard rail                         |

All tool versions are pinned in `backend/pyproject.toml` and `uv.lock`.

---

## 2 · Style baseline

- **Formatter:** `black --line-length 100 --target-version py313`. No
  manual reflowing of `black`-formatted code.
- **Imports:** `ruff` sorts and de-duplicates. Group order: stdlib →
  third-party → first-party (`rigpa.*`). Use `from __future__ import
  annotations` in every module so all annotations are lazy.
- **Strings:** double quotes by default; single quotes only inside an
  expression already using doubles. f-strings preferred over `%` / `.format`.
- **Indentation:** four spaces. No tabs.
- **Trailing whitespace:** none. Files end with a single newline.

---

## 3 · Type discipline

- `mypy --strict` runs against `backend/src/rigpa/kernel`,
  `backend/src/rigpa/protocols`, and `backend/src/rigpa/core`. New code in
  these trees MUST be strict-clean.
- Domain code under `backend/src/rigpa/domains/` is checked under default
  mypy. Strictness is encouraged per-module via `# mypy: strict` headers as
  domains stabilise.
- Public APIs (anything reachable from a router, an MCP tool, or a Protocol
  declared in `core/`) MUST have full type signatures including return
  types. `Any` requires a comment justifying the leak.
- Use `from __future__ import annotations`. Never quote a forward reference
  by hand once that import is present.

---

## 4 · Naming and structure

- Packages: `snake_case`. Modules: `snake_case`.
- Classes: `PascalCase`. Functions, variables, constants used internally:
  `snake_case`. Module-level constants: `UPPER_SNAKE_CASE`.
- One Protocol per file (or a tight cluster) under `rigpa.core.*`. Each
  Protocol declared with `@runtime_checkable` when callers actually need
  `isinstance()`; structural Protocols meant only for type-checking are not
  decorated.
- Routers live in `backend/src/rigpa/api/v1/` and in each plugin's
  `router.py`. The kernel mounts plugin routers via `HasRouter`.
- Tests mirror the source tree: `backend/src/rigpa/foo/bar.py` → tests in
  `backend/tests/foo/test_bar.py`. The `phase1` mark gates Phase 1 work.

---

## 5 · Async, errors, and resources

- All I/O paths are async. Synchronous I/O in async code is a review-block
  unless explicitly justified (e.g. CPU-bound number crunching wrapped in
  `asyncio.to_thread`).
- Never bare-`except`. Catch the narrowest exception you can name. Re-raise
  with `raise ... from exc` to preserve the chain.
- Every long-lived resource (DB pool, HTTP client, Valkey client,
  Prometheus registry) has a single owner created in the FastAPI lifespan
  and torn down in the same lifespan.
- Background tasks created with `asyncio.create_task` must be tracked and
  cancelled in the lifespan shutdown.

---

## 6 · Data models

- Pydantic v2 everywhere. `BaseModel` subclasses set
  `model_config = ConfigDict(frozen=True, extra="forbid")` for envelopes
  and immutable value objects; mutable models opt out explicitly.
- ORM models live alongside their domain, never inside `core/`. Cross-
  plugin foreign keys are forbidden (ADR-007); cross-domain references go
  through events or service interfaces.
- All datetimes are UTC `datetime.datetime` objects with `tzinfo=UTC`.
  Serialise as ISO-8601 with explicit `+00:00`.

---

## 7 · Logging and observability

- Application logs use `structlog` configured by
  `rigpa.core.observability.configure_observability` (ADR-013a).
- Every log event MUST carry the five mandatory keys (`plugin`,
  `request_id`, `user_id`, `trace_id`, `event`); the structlog processor
  fills them automatically when bound on the request scope.
- Tracing + metrics flow through OpenTelemetry; instruments come from
  `rigpa.core.observability.metrics.get_meter()` /
  `rigpa.core.observability.tracing.get_tracer()`.
- Prometheus counters live on the singleton registry returned by
  `prometheus_registry()`. Never instantiate `CollectorRegistry()` outside
  that module.

---

## 8 · Security and secrets

- Secrets only enter the process via `rigpa.core.secrets.load_secrets()`
  (ADR-012). Reading `os.environ` for secret values is a CI-blocker.
- The single secrets-config env var is `RIGPA_AGE_IDENTITY_PATH`. All other
  configuration lives in `secrets.age` or non-secret Pydantic Settings.
- Constitution material is signed per ADR-006 / ADR-006a (JCS + Ed25519);
  hardware keys per ADR-023.
- `bandit -r backend/src/rigpa -ll` MUST exit zero. Medium-or-above
  findings get `# nosec BNNN: <one-line justification>` only with reviewer
  sign-off.

---

## 9 · Testing

- Default test command: `cd backend && uv run pytest`. Phase-scoped runs
  use the `phase1` marker.
- Every new module ships unit tests in the mirrored test path. Public
  behaviour is covered; private helpers are tested only when their failure
  surface is not reachable through the public API.
- Async tests use `pytest-asyncio` `@pytest.mark.asyncio`. Test fixtures
  share resources via session-scoped factories where safe.
- External dependencies (Valkey, Postgres, LLM) are exercised through
  protocol-level fakes (`InMemoryStreamClient`, etc.) for unit tests;
  containerised real backends are reserved for `tests/integration/`.

---

## 10 · Commits and review

- Every group commit message follows the pattern shown in the Phase 1 spec:
  ```
  phase/N-X: <one-line summary>

  Slice N.X1 ...
  Slice N.X2 ...

  Tests
  - ...

  Static checks
  - black / ruff / mypy --strict / bandit
  ```
- ASCII-only commit messages. Multi-paragraph bodies that list Slices,
  Tests, Static checks, Test counts, Spec deviations, Verified locally,
  Deferred items, and Next.
- Every push to a long-lived branch requires green static checks and a
  green full-suite `pytest` run.

---

## 11 · References

- ADR-025 — Coding standard
- ADR-001 / ADR-009 — Plugin contract
- ADR-007 — No cross-plugin FKs
- ADR-012 — age secrets
- ADR-013a — OTel + structlog
- `docs/SLICE_TEMPLATE.md` — slice input format
- `docs/SECURITY.md` — operator-facing security summary
