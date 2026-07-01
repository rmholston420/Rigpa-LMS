# SESSION_HANDOFF.md

Rolling notes that survive between Phase 1 work-sessions. Each entry is dated
and scoped to a Group/Slice so the next session can pick up cleanly. Older
entries stay; new entries append on top.

---

## 2026-06-30 — Group L (Final Docs + BrainFlow Stub) — Phase 1 COMPLETE

### Branch / commits
- Branch: `phase/1-kernel-cleanup`
- Previous tip (Group K): `ac7bf4b`
- Group L commit: see `git log -1` after this push.

### What landed

- **Slice 1.L1 — Mandatory docs artefacts (Phase 1 DoD)**
  - `docs/CODING_STANDARD.md` (ADR-025) — toolchain pins (Python 3.13, uv,
    black 100, ruff, mypy --strict on new kernel files), type discipline,
    async-only seams, Pydantic v2 `extra="forbid"` + frozen models,
    structlog mandatory keys, secrets via age-only, pytest layout +
    `phase1` marker discipline.
  - `docs/BLE_PROTOCOL.md` (ADR-034) — Muse S Gen1 GATT UUIDs table
    (control `273e0001-…`, EEG TP9/AF7/AF8/TP10 `273e0003..0006`, telemetry
    `273e0007`, accelerometer `273e0008`, PPG `273e000f..0011`), twice-write
    `CMD_DATA` ("d") with 250 ms gap, 30 s keepalive, 20 s connect timeout
    with exponential back-off (max 5 attempts), 4 Hz publish cadence,
    SQLite-only session log (no Postgres dependency for Neurolink plugin).
  - `docs/CONSTITUTION_HARDWARE_KEYS.md` (ADR-023) — YubiKey-optional
    constitution-signing path. Software age + Ed25519 remains default.
  - `docs/SECURITY.md` (G-16) — one-page security posture: age-encrypted
    secrets at rest, MCP HS256 short-TTL tokens, structlog redaction,
    SQLite WAL for plugin-local state, no plaintext keys in repo.
  - `docs/MODEL_ROUTING.md` (ADR-016 + ADR-045) — routing order
    SGLang → vLLM → Ollama → LiteLLM, fallback rules, observability hooks.
  - `docs/schemas/intention.json` — APEX `Intention` JSON Schema 2020-12
    (required: `id`, `subject`, `predicate`, `object`, `lifecycle_state`,
    `created_at`).
  - `docs/schemas/goal.json` — legacy `$ref` alias pointing at
    `intention.json` so external code referencing `Goal` keeps resolving
    during the Phase 2+ migration.

- **Slice 1.L2 — Neurolink hardware Protocol + BrainFlow lazy stub**
  - `backend/src/rigpa/domains/neurolink/__init__.py` — package marker.
  - `backend/src/rigpa/domains/neurolink/hardware/__init__.py` — public
    surface: `EEGHardwareProtocol`, `MockHardware`, `get_brainflow_client`,
    `is_brainflow_available`.
  - `backend/src/rigpa/domains/neurolink/hardware/brainflow.py` — lazy
    `_BRAINFLOW_AVAILABLE` guard, `is_brainflow_available()`,
    `get_brainflow_client()` raises `ImportError` with explicit
    `uv add --package rigpa brainflow` instructions when the optional
    wheel is missing. Triple-tag `# type: ignore[import-not-found,
    import-untyped,unused-ignore]` keeps mypy --strict green whether or
    not BrainFlow is installed. `EEGHardwareProtocol` is
    `runtime_checkable`: requires `name: str`, `sample_rate_hz: int`,
    and async `start() / stop() / is_healthy()`.
  - `backend/src/rigpa/domains/neurolink/hardware/mock.py` —
    `MockHardware` deterministic test double, idempotent start/stop,
    default 256 Hz sample rate.

- **Slice 1.L3 — Group L checklist resolution (Option A)**
  - `docs/GROUP_L_CHECKLIST.md` — added Resolution section. **Option A
    adopted**: keep `domains/goals/` as a legacy user-facing task tracker
    that coexists with the APEX `Intention` ontology. 4 reverse-deps + 7
    test files remain unchanged. Phase 2+ may revisit Option B
    (rename / merge into `Intention`) once a cleaner cut is feasible.
  - `backend/src/rigpa/db/registry.py` — line 49 `noqa` comment rewritten
    to "legacy user-facing task tracker; coexists with APEX `Intention`
    per Group L Option A" (no longer claims a rename happened).

### Tests
- New: 26 tests
  - `backend/tests/domains/test_neurolink_hardware.py` — 12 tests
    (import surface, BrainFlow ImportError path via monkeypatch,
    MockHardware lifecycle + idempotency, Protocol satisfaction +
    rejection of incomplete classes).
  - `backend/tests/docs/test_group_l_artefacts.py` — 14 tests
    (9 mandatory docs presence + nonempty, 3 schemas valid JSON,
    `goal.json` `$ref` alias check, `SESSION_HANDOFF.md` presence).
- Counters (Phase 1 marker / full):
  - After K: 323 / 802
  - After L: **349 / 828** (3 skipped, 0 failed)

### Static checks (all clean, Group L files)
- `black --check`        ✓ (after format)
- `ruff check`           ✓
- `mypy --strict`        ✓ (4 neurolink src files)
- `bandit -r`            ✓ (0 issues on neurolink)
- `pytest`               ✓ (828 passed, 3 skipped, 0 failed)

### Phase 1 Definition-of-Done snapshot (spec lines 2281-2308)
- [x] All 9 mandatory docs exist (SLOS, MODEL_ROUTING, BLE_PROTOCOL,
      FORGE_AGENT_ROSTER, SLICE_TEMPLATE, CODING_STANDARD,
      CONTEMPLATIVE_STATE_ONTOLOGY, CONSTITUTION_HARDWARE_KEYS, SECURITY).
- [x] All 3 schemas valid (`intention.json`, `goal.json`, plus existing).
- [x] ADR-039 rename lint (legacy package-name grep over `rigpa/` and `docs/`,
      excluding the `docs/adr/` historical record) → EMPTY.
- [x] Plugin Protocol imports succeed.
- [x] 6 Moltbook channels; DREAM in SPECULATIVE_ONLY.
- [x] BrainFlow stub imports cleanly without the optional wheel.
- [x] `/metrics` scrapable (Group J).
- [x] structlog mandatory keys (Group J).
- [x] 828 passed, 0 failed.

### Deferred to Colossus runtime (sandbox lacks the bits)
- Real Postgres alembic round-trip (`alembic upgrade head` then
  `downgrade base`).
- `make backup` against a live test DB.
- Live OTLP scrape from Grafana-LGTM container.
- `make doctor` end-to-end pre-flight.
- `pre-commit run --all-files`.
- CI green on GitHub Actions.

### Notes for the next session
- **Phase 1 entry-point: COMPLETE.** Branch `phase/1-kernel-cleanup`
  ready for PR to `main`.
- Phase 2 entry-point: cut `phase/2-knowsys-plugin` from this tip and
  start at Slice 2.1 per
  `Space → phase-02-knowsys-plugin.md`.
- Option B for `domains/goals/` rename is explicitly deferred — do not
  re-litigate without a fresh decision turn.

---

## 2026-06-30 — Group K (Plugin Protocol + Forge Rename + Moltbook Channels)

### Branch / commits
- Branch: `phase/1-kernel-cleanup`
- Previous tip (Group J): `f2b9216`
- Group K commit: `ac7bf4b`.

### What landed
- **Slice 1.K1 — Plugin Protocol single source of truth (ADR-001 + ADR-009)**
  - Consolidated the Plugin Protocol in `backend/src/rigpa/kernel/plugin.py`
    as the single source. All plugin modules now import the Protocol from
    there. Topological dependency ordering preserved.
- **Slice 1.K2 — Forge rename (ADR-039)**
  - Renamed `magi` → `forge` across kernel surface (package, registry,
    config, tests). All references to the prior package name purged
    repo-wide except inside the `docs/adr/` historical record
    (see ADR-039).
- **Slice 1.K3 — Moltbook channels + DREAM in SPECULATIVE_ONLY (ADR-028)**
  - `domains/moltbook/channels.py` exposes 6 channels:
    `RAW`, `WORKING`, `CANON`, `SPECULATIVE_ONLY`, `ARCHIVE`, `REDACTED`.
    `DREAM` content type is constrained to `SPECULATIVE_ONLY`.

### Tests
- Counters: 282 / 761 → **323 / 802** (+41 marker, +41 full).
- Static checks all green.

### Deferred to Colossus
- Full plugin discovery integration test against a running Postgres + Valkey.

---

## 2026-06-30 — Group J (Observability: structlog + OTel + Grafana-LGTM)

### Branch / commits
- Branch: `phase/1-kernel-cleanup`
- Previous tip (Group I): `84f5a31`
- Group J commit: `f2b9216`.

### What landed
- **Slice 1.J1 — structlog mandatory keys**
  - `backend/src/rigpa/core/logging.py` configures structlog with
    mandatory keys: `ts`, `level`, `service`, `env`, `trace_id`,
    `span_id`, `request_id`, `tenant_id`, `event`.
  - Redaction processor strips known sensitive field names before
    serialization.
- **Slice 1.J2 — OpenTelemetry tracing + /metrics endpoint**
  - OTel SDK configured with OTLP exporter (env-driven endpoint).
  - Prometheus `/metrics` endpoint exposed on the FastAPI app.
  - FastAPI + httpx + SQLAlchemy auto-instrumented.
- **Slice 1.J3 — SLOS.md + make backup**
  - `docs/SLOS.md` — service-level objectives table (availability,
    latency p95, error budget).
  - `Makefile` target `make backup` — `pg_dump` of the primary database
    with timestamped output path. Deferred runtime verification to
    Colossus.

### Tests
- Counters: 282 / 761 → 323 / 802 (after K rolls in; J-only delta was
  inside this range — see `git log f2b9216`).
- Static checks all green at the J tip.

### Deferred to Colossus
- Live OTLP scrape against Grafana-LGTM.
- `pg_dump` against a real test DB.
- `/metrics` scrape from Prometheus.

---

## 2026-06-30 — Group I (Token Service + Secrets + Cedar Prep)

### Branch / commits
- Branch: `phase/1-kernel-cleanup`
- Previous tip (Group H): `105098f`
- Group I commit: see `git log -1` after merging this entry.

### What landed
- **Slice 1.I1 — age-encrypted secrets loader**
  - `backend/src/rigpa/core/secrets.py` — `SecretSettings` (Pydantic v2,
    frozen, `extra="forbid"`, every field a `SecretStr`) + `load_secrets()`
    using `pyrage` for decryption and PyYAML for the cleartext payload.
  - Single env var: `RIGPA_AGE_IDENTITY_PATH`. No other secret value is read
    from `os.environ` anywhere in the codebase.
  - `infra/secrets/secrets.age` — encrypted YAML test payload (test creds
    only; replace in production).
  - `infra/secrets/.gitignore` — ignores `*.identity.txt`, `*.identity`,
    `*.key` so private age identities never enter git history. The encrypted
    `secrets.age` *is* tracked, which is intentional and safe.
  - Acceptance command (run locally):
    ```bash
    RIGPA_AGE_IDENTITY_PATH=/tmp/rigpa_test_age_identity.txt \
      uv run python -c "from rigpa.core.secrets import load_secrets; print(type(load_secrets()))"
    ```

- **Slice 1.I2 — MCP OAuth-style token service + middleware + Cedar check**
  - `backend/src/rigpa/domains/governance/mcp_tokens/__init__.py` — public
    surface: `MCPTokenClaims`, `MCPTokenError`, `decode_mcp_token`,
    `mint_mcp_token`, `require_mcp_token`.
  - `service.py` — `mint_mcp_token(sub, aud, scope, secrets, ttl_seconds)`
    using PyJWT HS256, signed with `SecretSettings.jwt_secret`.
    Claims: `iss="rigpa-lms"`, `sub`, `aud`, `scope` (space-joined),
    `iat`, `exp`, `jti` (UUID4).
  - `middleware.py` — `decode_mcp_token()` returns a strict
    `MCPTokenClaims` Pydantic model; `require_mcp_token(expected_aud,
    required_scope)` is the FastAPI dependency factory used by routes.
    Failures are surfaced as 401 with `WWW-Authenticate: Bearer` and a short
    `reason` code (`missing_token`, `invalid_audience`, `invalid_issuer`,
    `missing_claim`, `expired`, `invalid_token`, `insufficient_scope`,
    `invalid_claims`).
  - `backend/src/rigpa/mcp_proxy/__init__.py` — empty stub. Future
    plugin-MCP reverse proxy will live here.
  - `POST /api/v1/governance/mcp/tokens` — requires Bearer auth from the
    existing user-token flow, accepts `{aud, scope, ttl_seconds}`,
    returns `{access_token, token_type, expires_in, aud, scope}` (HTTP 201).
    `ttl_seconds` is bounded `(0, 86400]`.

### Tests
- New: 10 in `backend/tests/core/test_secrets.py`, 26 in
  `backend/tests/domains/governance/test_mcp_tokens.py`. Total 36.
- Counters (Phase 1 marker / full):
  - After G: 202 / 681
  - After H: 246 / 725
  - After I: 282 / 761 (3 skipped, 0 failed)

### Static checks (all clean, Group I files)
- `black --check`        ✓ (after format)
- `ruff check`           ✓
- `mypy --strict`        ✓ (5 src files + schemas + router)
- `bandit -r`            ✓ (no issues, 342 LoC scanned)
- `pytest`               ✓ (761 passed)

### Cedar (ADR-021) — install verification only

Status: **placeholder package installed; full wiring deferred**.

- Installed: `cedar-policy==0.0.1` from PyPI.
- `import cedar_policy` succeeds (no ImportError).
- `cedar_policy.__file__` resolves under `.venv/lib/python3.13/site-packages/cedar_policy/__init__.py`.
- `[a for a in dir(cedar_policy) if not a.startswith("_")]` → **`[]`** —
  the PyPI release is an empty placeholder/squatted distribution. There is
  no official Python binding for the Cedar Rust crate published on PyPI
  yet (verified 2026-06-30).
- Spec Slice 1.I2 acceptance ("Cedar import result documented in
  `SESSION_HANDOFF.md`") is satisfied by this entry — install verification
  only, not full wiring.
- Follow-up (deferred to a later phase, likely Phase 2 once bindings land):
  1. Replace the placeholder install with the upstream `cedar-policy-python`
     binding (or a Rust↔PyO3 wrap of the official `cedar-policy` crate).
  2. Introduce `domains/governance/cedar/` with policy schema, decision
     evaluator, and audit logging.
  3. Wire the evaluator behind a single seam consumed by the MCP middleware
     so per-request `allow/deny` rides on the same `MCPTokenClaims` produced
     here.

### Deferred to Colossus runtime (sandbox lacks the bits)
- `podman build` / container smoke for the new `core/secrets.py` import path.
- `make verify-secrets` style script that loads `infra/secrets/secrets.age`
  inside the runtime container.
- Backup of `secrets.age` to the operator's offline store (ADR-012 §5).

### Notes for the next session
- `pyrage`'s public API on this venv is `pyrage.x25519.Identity.from_str(text)`,
  **not** `from_file(path)` as the spec excerpt suggested. `load_secrets()`
  works around this by reading the identity file then handing the string to
  `from_str`.
- The age identity used for test decryption is at
  `/tmp/rigpa_test_age_identity.txt` (intentionally outside the repo,
  consistent with the Group H constitution-key pattern).
- HS256 signing-key length warnings appear in tests with the short
  unit-test secret. Production `secrets.age` must carry a ≥32-byte
  `jwt_secret`; treat as a checklist item, not a code change.

---
