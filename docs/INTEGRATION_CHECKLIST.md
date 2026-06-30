# Layer 8 — Final Integration Test Runbook

Run this checklist **in order** after completing all migration phases
(Steps 8.1–8.8).  Every step must pass before moving to the next.

---

## Prerequisites

```bash
cd ~/Rigpa-v3/backend
uv sync                     # Ensure all deps installed
podman network exists rigpa_lms.network || podman network create rigpa_lms.network
```

---

## Step 1 — Unit test suite (`make test`)

```bash
make test
```

**Pass criteria:**
- Zero `FAILED` lines in output
- `Total coverage: ≥ 80%` in final line
- No `ERROR` in test collection phase

If coverage drops below 80%, run:

```bash
uv run coverage html
# Open htmlcov/index.html — find uncovered modules and add unit tests
```

---

## Step 2 — Lint (`make lint`)

```bash
make lint
```

**Pass criteria:**
- Zero ruff errors (`ruff check .` exits 0)
- Zero mypy errors (`mypy src/rigpa_lms` exits 0)

Auto-fix ruff issues first:

```bash
uv run ruff check --fix .
uv run ruff format .
```

---

## Step 3 — Database + migration + dev server

```bash
make db-up        # Start Qdrant, Neo4j, Redis via Podman
make migrate      # Run Alembic migrations (creates tables)
make dev          # Start uvicorn dev server on :8000
```

**Pass criteria:**
- `make db-up`: all three containers reach `healthy` status
- `make migrate`: `alembic upgrade head` completes with no errors
- `make dev`: uvicorn logs `rigpa_started` with no `ERROR` or `Exception` lines

```bash
# Verify server is responding
curl -s http://localhost:8000/health | python3 -m json.tool
# Expected: {"status": "ok", ...}
```

---

## Step 4 — Swagger UI smoke test

1. Open `http://localhost:8000/docs` in a browser.
2. Click **Authorize** — enter valid credentials.
3. For every endpoint group in the sidebar, expand one endpoint and
   click **Try it out → Execute**.
4. Verify: **no response returns HTTP 500**.

Endpoint groups to cover:

| Group | Example endpoint |
|---|---|
| auth | `POST /api/v1/auth/login` |
| admin | `GET /api/v1/admin/users` |
| agents | `GET /api/v1/agents/` |
| dashboard | `GET /api/v1/dashboard/` |
| goals | `GET /api/v1/goals/` |
| gutoe | `GET /api/v1/gutoe/health` |
| magi | `GET /api/v1/magi/deliberations` |
| memory | `GET /api/v1/memory/entries` |
| gnosis | `GET /api/v1/gnosis/documents` |
| governance | `GET /api/v1/governance/policies` |
| practice | `GET /api/v1/practice/sessions` |
| integrations | `GET /api/v1/integrations/` |

Acceptable non-500 status codes: 200, 201, 204, 401, 403, 404, 422.

---

## Step 5 — Clean-machine bootstrap

Run on a fresh VM or a machine with no prior Rigpa installation:

```bash
git clone https://github.com/rmholston420/Rigpa-v3.git
cd Rigpa-v3
bash scripts/install.sh --dev
```

**Pass criteria:**
- Script completes without error
- `make test` passes on the fresh clone
- `make dev` starts the server on `:8000`
- `curl http://localhost:8000/health` returns `{"status": "ok"}`

---

## Rollback

If any step fails after a migration, rollback the database:

```bash
uv run alembic downgrade -1    # One step back
# or
uv run alembic downgrade base  # Full rollback to empty schema
```

Then fix the failing migration and re-run `make migrate`.
