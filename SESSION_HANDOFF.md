# SESSION_HANDOFF.md — rewrite at end of every session

## Slice 5.5 — Magi council orchestrator (branch `phase/5.5-magi-orchestrator`)

Slice 5.5 is **COMPLETE**. Next entry point = **Slice 5.6** (meditation tone
subscriber) / **5.7** (Gnosis evidence) / **5.8** (real governance policy).

New module — `plugins/magi/src/rigpa_magi/orchestrator.py::ModelCouncil`
implements the frozen `ModelCouncilProtocol` (`fan_out` / `resolve` /
`stream_response`). All dependencies are **injected** — the orchestrator
imports NO kernel package (its only backend import is the frozen
`rigpa.protocols.events.magi.v1` payload contract):

- **LLM seam** — an injected async callable `(list[ChatMessage], model) -> str`.
  `MagiPlugin._kernel_llm` adapts it to the kernel `LiteLLMGateway`
  (`rigpa.core.llm.get_gateway().chat(..., workload_hint="interactive")`) at
  runtime; tests inject a mock. `ChatMessage` is a local kernel-free
  role/content dataclass, converted to `rigpa.core.llm.LLMMessage` only in the
  composition root. NOTE: the ADR-016 gateway routes by workload hint, so the
  councillor's `model` is carried but not yet passed through (the default
  gateway is still a `NotImplementedError` stub until a late Phase 1 slice).
- **Event publisher port** — injected async `(topic, json-payload) -> None`.
  `MagiPlugin._kernel_publish` adapts it to `get_event_bus().publish`.
- Reuses the 5.3 `InputSanitizer` (inbound message AND model reply) and the
  5.4 pure `resolve()` free function.

**fan_out** — selects enabled councillors named in `councillor_ids`
(unknown id → `ValueError`; empty selection → `ValueError`), sanitises the
message, emits `magi.council.started`, then dispatches one bounded
(`asyncio.Semaphore(max_concurrency)`), timed (`asyncio.timeout`), isolated
LLM call per councillor inside a single `TaskGroup`. Emits one
`magi.member.replied` per councillor in ROSTER ORDER, returns surviving claims
in roster order. Context attachments are appended to the USER turn inside a
`<context>` block — never interpolated into the system prompt.

**Q1 failure isolation** — each task body catches its own exception/timeout and
returns an abstain `_Outcome` (a bare `TaskGroup` would cancel siblings on the
first raise). Abstains → `member.replied` with `confidence=0`, excluded from
claims. FLOOR: zero survivors → `resolve` skips the pure function and returns
an explicit failure `CouncilResolution`, still emitting `magi.council.resolved`.

**Decisions**: Q1 = per-councillor failure isolation (abstain, not cascade);
Q2 = fixed `confidence=1.0` for every claim (`# TODO(5.x)` calibration);
Q3 = `max_concurrency=8`; Q4 = SSE route shipped.

**SSE route** — `POST /magi/council` (`plugins/magi/src/rigpa_magi/router.py`,
mounted in `MagiPlugin.startup`). Runs fan_out → resolve → `stream_response`,
returns `text/event-stream` `data:` frames + a terminal `event: done` frame
via a plain `StreamingResponse` (no `sse-starlette` dependency added). Emits
`magi.message.sent` after delivery. Selection errors → HTTP 400 before the
stream opens. Ready-to-run curl:

```bash
curl -N -X POST http://localhost:8000/magi/council \
  -H 'Content-Type: application/json' \
  -d '{"thread_id":"t1","user_message":"What is the nature of mind?","strategy":"MAJORITY","councillor_ids":["caspar","balthasar","melchior"],"context_attachments":[]}'
```

**New settings** (`RIGPA_PLUGIN_MAGI_*`): `per_councillor_timeout_s` (float,
default 30.0, `gt=0`), `max_concurrency` (int, default 8, `ge=1`).

**Events** — `register_magi` / `MAGI_SCHEMAS` added to
`backend/src/rigpa/protocols/events/__init__.py` (mirrors `register_gnosis`),
mapping `magi.council.started` / `magi.member.replied` /
`magi.council.resolved` / `magi.message.sent` to their frozen v1 payloads.
`MagiPlugin.startup` registers them best-effort (legacy in-process bus has no
registry — no-op until the durable bus lands).

**Deviation**: the 5.3 `CouncillorSandbox` is NOT reused for fan-out isolation.
Its `TaskGroup` is fail-FAST (any task error cancels the rest and re-raises),
the opposite of the Q1 fail-ISOLATED contract, and it does not append context
attachments, time out a call, or sanitise the reply. The fan-out owns its own
per-councillor pipeline; only the 5.3 `InputSanitizer` is reused.

**Tests**: `plugins/magi/tests/test_orchestrator.py` (24 tests, mock LLM, no
network) → 200 magi tests total, orchestrator.py at 100% coverage.
mypy --strict + ruff clean. `backend/tests/protocols/events/` still green (9).

---

## Slice 5.4 — Magi council resolution strategies (branch `phase/5.4-magi-resolution-strategies`)

Slice 5.4 is **COMPLETE**. Next entry point = **Slice 5.5** (orchestrator /
LLM fan-out / SSE). Ships the pure reconciliation logic only — NO LLM calls,
NO async, NO I/O, NO events, NO persistence, NO cross-plugin imports
(events-only coupling). The Slice 5.5 orchestrator collects `CouncillorClaim`s
and calls `resolve()`.

New module / entry point — `plugins/magi/src/rigpa_magi/resolution.py`:

```
def resolve(strategy, claims, roster, *, council_id, high_confidence_threshold) -> CouncilResolution
```

Pure, deterministic, synchronous. Consumes the frozen `schemas.py` contracts
(`CouncillorClaim`, `MagiCouncillor`, `CouncilResolution`, `ResolutionStrategy`)
unchanged. `strategy_used` on the returned resolution ALWAYS equals the
requested strategy (including `ARBITER` when degraded).

The five strategies:

- **UNANIMOUS** — all claims share one normalised content → that content, no
  dissent. Else → highest-confidence claim's content; dissent names the
  divergent councillors.
- **MAJORITY** — largest normalised-content group wins; dissent lists
  councillors outside the winning group (None if all agree).
- **WEIGHTED** — group score = Σ (councillor weight × claim confidence);
  highest wins. Dissent lists outsiders with their weights.
- **FIRST_HIGH_CONFIDENCE** — first claim in ROSTER order with
  `confidence >= threshold` (boundary qualifies). None qualify → degrade to
  max-confidence claim; dissent notes the threshold miss.
- **ARBITER** — no arbiter role in the seed roster, so it DEGRADES to MAJORITY
  logic but keeps `strategy_used == ARBITER` (honest intent); dissent appends
  "no arbiter seated; degraded to majority".

`resolve()` reorders claims into roster order up front (one claim per
councillor is enforced), so the resolution is a pure function of the claim SET:
any permutation of the same claims — group selection, within-group content,
evidence union — yields an identical `CouncilResolution`, independent of the
order the orchestrator collected them. Tie-break cascade between content groups
(total order → fully deterministic): (1) primary metric (count / weighted score
/ confidence), then (2) summed confidence of the tied group (higher wins), then
(3) roster order — index of the group's first councillor (lower wins).

Three decisions carried into the implementation:

- **Q1 — normalised exact match.** `_normalise = " ".join(content.strip().casefold().split())`
  is the sole content-equality key. No semantic matching.
- **Q2 — contract violations raise `ValueError`.** Empty `claims`, empty
  `roster` while claims exist, an off-roster `councillor_id`, or two claims from
  the same councillor all raise (the 5.5 orchestrator builds both lists together
  with one claim per councillor, so these are programming errors).
- **Q3 — winning-group evidence union.** `evidence_refs` = ordered,
  de-duplicated union of the winning group's claims only.

Settings addition (`settings.py`): `high_confidence_threshold: float = 0.75`
with `Field(ge=0, le=1)`, env `RIGPA_PLUGIN_MAGI_HIGH_CONFIDENCE_THRESHOLD`
(feeds `resolve()`'s threshold so the function stays pure/testable).

Verified on a clean local install (`uv sync --all-packages`):

- `uv run pytest plugins/magi/tests/` — **176 passed** (45 new resolution
  tests + `test_settings.py` round-trip for the new field; up from 131).
- `resolution.py` at **100%** coverage (97/97 statements).
- `uv run mypy --strict resolution.py` — clean.
- `uv run ruff check plugins/magi/` — clean (strict S/ANN/D ruleset applies to
  `plugins/magi/src/*`; single-claim/edge paths covered).

Tag to push after merge (Colossus): `phase/5.4-magi-resolution-strategies`.

## Slice 5.3 — councillor sandbox + InputSanitizer prompt-injection isolation (branch `phase/5.3-magi-sandbox-isolation`)

Slice 5.3 is **COMPLETE**. Next entry point = **Slice 5.4** (resolution
strategies). This is the plugin's primary security seam (spec 5.C,
ChangeApprovalTier HUMAN_REQUIRED). Ships the isolation + sanitisation
primitives and the mock policy port only — NO LLM orchestration, NO
resolution strategies, NO persistence, NO real governance enforcement
(all later slices).

What this slice delivers:

1. `plugins/magi/src/rigpa_magi/sandbox.py`:
   - `SanitisedInput` — frozen Pydantic v2 model (`original_hash` = SHA-256
     of raw, `content`, `injection_markers_stripped >= 0`). Raw input is
     **never stored**; the hash is the sole audit link.
   - `InputSanitizer.sanitise(raw)` — deterministic, no I/O. Strips Unicode
     control (Cc) + format (Cf) chars (keeps `\t\n\r`), folds Cyrillic/Greek
     homoglyphs to ASCII for detection, then strips + COUNTS injection
     markers (non-throwing; allow/deny belongs to the policy port). Marker
     set covers the spec's explicit markers + OWASP-LLM01 override phrasings
     + chat-template control tokens + the Agent-Mode-AI/MCP tool-call class.
   - `CouncillorSandbox` — async context manager over a per-call
     `asyncio.TaskGroup`. `run(councillor, gateway)` assembles the call from
     the static `system_prompt` (NEVER interpolated with user content) +
     `sanitised.content` as the user turn, returns a `CouncillorClaim`. Each
     task uses local-only state, so no task can observe a sibling's messages
     or intermediate output; only `CouncillorClaim` objects leave the box.
     TaskGroup gives clean sibling-cancellation on error. Never hits the real
     gateway (D5: `LiteLLMGateway.chat()` raises `NotImplementedError`).
2. `plugins/magi/src/rigpa_magi/policy.py` — mock governance port (D4/Q2):
   `PolicyDecision` `@runtime_checkable` Protocol (`async evaluate(request,
   sanitised) -> PolicyVerdict`), frozen `PolicyVerdict` (`allowed`,
   `reason`, `policy_version`), `AllowAllPolicy` mock (always allowed). Real
   backend implements the Protocol in Slice 5.8 without a contract change.
3. Tests: `plugins/magi/tests/test_sandbox.py` (29-payload injection corpus,
   hash correctness + raw-never-retained, control-char stripping,
   cross-councillor isolation via a message-recording FakeGateway,
   system-prompt-never-interpolated, frozen model) and
   `plugins/magi/tests/test_policy.py` (runtime_checkable conformance,
   AllowAllPolicy allows, `DenyIfMarkersPolicy` test-double denies).

Verified on a clean local install (`uv sync --all-packages --dev`):

- `uv run pytest plugins/magi/tests/ -v` — **118 passed** (72 new).
- New modules at **100%** coverage (`sandbox.py` 70/70, `policy.py` 15/15).
- `mypy --strict` on `sandbox.py` + `policy.py` — clean.
- `ruff check` / `ruff format --check` — clean.
- `bandit -r plugins/magi/src/rigpa_magi/sandbox.py` — **no issues (0 HIGH)**.
- Full suite (`uv run pytest`): **847 passed, 3 skipped, 1 failed** — the
  failure is the known pre-existing `plugins/neurolink/tests/test_eeg_pump.py::test_eeg_pump_updates_hub`
  (EEG timing; untouched, opt-in). No cross-plugin imports added.

Tag to push after merge (Colossus): `phase/5.3-magi-sandbox-isolation`.

## Slice 5.2 — councillor schema + seed roster + startup loader (branch `phase/5.2-magi-councillor-schema`)

Slice 5.2 is **COMPLETE**. Next entry point = **Slice 5.3** (sandbox /
InputSanitizer + mock PolicyDecision port). Pure data-contract slice: no
orchestration, no persistence, no cross-plugin imports (ADR-007,
events-only).

What this slice delivers:

1. `plugins/magi/src/rigpa_magi/schemas.py` — 8 Pydantic v2 frozen models
   (`MagiCouncillor`, `CouncilRequest`, `CouncillorClaim`,
   `CouncilResolution`, `ToneDirective`, `EvidenceAttachment`,
   `PolicySnapshot`) + `ResolutionStrategy` StrEnum. `CouncillorClaim` is
   the standardised spelling. `PolicySnapshot` uses `policy_text` (Cedar
   dropped, D4).
2. `plugins/magi/src/rigpa_magi/protocol.py` — `ModelCouncilProtocol`
   (`@runtime_checkable`); `stream_response` docstring notes the 5.5
   chunking approach (D5, no native token stream). mypy `--strict` clean.
3. `backend/src/rigpa/protocols/events/magi/{__init__.py,v1/*}` — the four
   council event data contracts (`council_started`, `member_replied`,
   `council_resolved`, `message_sent`), mirroring the gnosis/v1 payload
   convention (frozen, `extra="forbid"`, `emitted_at`, `payload_version`).
   `register_magi()` / `publish_*` shims are DEFERRED to 5.5 — not called,
   not added to `events/__init__.py`.
4. `plugins/magi/seeds/default_councillors.yaml` — the 3 salvaged personas
   (Caspar / Balthasar / Melchior) with system prompts copied VERBATIM
   from `backend/src/rigpa/domains/magi/service.py::AGENT_PERSONAS`. Model
   `ollama/llama3.2:3b` (matches `settings.ollama_default_model`). All
   weights 1.0 (MagiCouncillor bounds weight to `[0, 1]`, so the spec's
   1.2 ethos weighting cannot apply). No arbiter → `ARBITER` degrades to
   `MAJORITY` in 5.4.
5. `MagiPlugin.startup()` — parses the YAML into validated councillors,
   held IN MEMORY on the instance (no DB; persistence is 5.9). Enforces
   weight bounds, id uniqueness, and the `max_councillors` cap on the
   active subset. `enabled: false` parsed but excluded from
   `plugin.councillors`. Settings override the YAML seed when present.
6. Tests: `plugins/magi/tests/test_schemas.py`,
   `test_seed_loader.py`, `backend/tests/protocols/events/test_magi_v1_schemas.py`.

Verified on a clean local install (`uv sync` + dev/`--all-packages`):

- `uv run pytest plugins/magi/tests/` + the magi event test — **53 passed**.
- Full backend suite (`pytest backend/ --cov=backend/src`) — **866 passed,
  3 skipped**, coverage **79.18%** in this sandbox. NOTE: the sandbox
  lacks Colossus's heavy ML/optional deps, so LLM/vector/gutoe paths do
  not execute; the pristine base commit measures **78.94%** here, i.e. the
  sub-80 is pre-existing and environmental. This slice's diff is
  coverage-POSITIVE (+0.24%; all 4 event modules at 100%). On Colossus
  (full deps, baseline 84.60%) the 80% gate holds.
- `ruff check` / `ruff format --check` / `mypy --strict` (schemas +
  protocol) — clean.
- Pre-existing unrelated flaky failure:
  `plugins/neurolink/tests/test_eeg_pump.py::test_eeg_pump_updates_hub`
  fails on the base commit too (EEG timing; neurolink is opt-in).

Tag to push after merge (Colossus): `phase/5.2-magi-councillor-schema`.

## Maintenance — CI/workspace-install fix (branch `phase/5.ci-workspace-green`)

Fixes red `main` CI job "Lint + Type-check + Test". Two pre-existing
failures, root-caused to the workspace install gap, not test logic:

1. **`rigpa_gnosis` / `rigpa_magi` not installed by `uv sync`.** The uv
   workspace listed `plugins/*` as members and `[tool.uv.sources]`, but
   (a) `uv.lock` was stale — its `[manifest].members` omitted
   `rigpa-gnosis` and `rigpa-magi` (never regenerated when the plugins
   shipped), and (b) the workspace-root package declared **no**
   dependencies, so a plain `uv sync` installed nothing and `uv sync` from
   `backend/` installed only the `rigpa` member. Fix: added the always-on
   members (`rigpa`, `rigpa-gnosis`, `rigpa-knowsys`, `rigpa-magi`) to root
   `[project].dependencies` (neurolink stays opt-in), regenerated
   `uv.lock`, switched CI's install step to `uv sync --all-packages --dev`,
   and pointed `scripts/install.sh` at the repo root. Verified on a clean
   `.venv`: `uv sync` then `python -c "import rigpa_gnosis; import rigpa_magi"`
   succeeds; `test_provenance.py::...test_not_re_exported_from_gnosis_plugin`
   passes.
2. **Stray `tektos` references.** `docs/Rigpa-LMS-Integration-Plan.md` still
   used the pre-ADR-039 name; applied the binding Tektos→Forge rename
   (ADR-039, §20.3 / bootstrap item 45) so
   `test_no_tektos_references_outside_adr` passes.

Full backend suite after fix: **809 passed, 3 skipped, coverage 84.60%**.

## Phase status

Phase 0: DONE. Phase 1: DONE. Phase 2: DONE (Knowsys Plugin, tag `v0.2-phase-2`).
Phase 4: DONE (Gnosis Plugin, tag `phase/4-closed`). Phase 5: IN PROGRESS.

Phase 3 (Biolink) remains BLOCKED — its predecessors are Phase 1 only,
so it can be scheduled in parallel with Phase 5 once we have bandwidth.
Phase 5 (Magi council) is the current phase: it consumes the
`EmbeddingService` binding shipped by Phase 4 (Gnosis) for councillor
evidence retrieval and registers the APEX `apex.intention.updated`
schema that Knowsys already duck-types.

## Last green commit

`<tag on Colossus after merge of this PR>` — Slice 5.1 Magi plugin scaffold.

Phase 4 (Gnosis) closed at tag `phase/4-closed`. Phase 5 opens with the
Magi plugin scaffold (this PR).

## What this branch delivers (phase/5.1-magi-plugin-scaffold)

Slice 5.1 — **pure scaffold** for the Magi council plugin. No business
logic, no councillor schema, no roster, no persistence tables. Cloned
from `plugins/scaffold` per `plugins/scaffold/README.md` and mirrors the
shipped conventions of `plugins/gnosis`:

1. `plugins/magi/` created with the canonical plugin layout:
   - `pyproject.toml` — project name `rigpa-magi`; entry point
     `magi = "rigpa_magi.plugin:MagiPlugin"` under `rigpa.plugins`.
   - `src/rigpa_magi/{__init__.py,plugin.py,settings.py,mcp_server/__init__.py}`.
   - `migrations/{alembic.ini,env.py,versions/magi_a00001_initial.py}` —
     the initial migration is EMPTY (no tables; tables land in Slice 5.9).
   - `tests/{__init__.py,conftest.py,test_plugin_contract.py,test_settings.py}`.
2. `MagiPlugin`: `name="magi"`, `requires=()`, `provides=()`,
   `kernel_compat=">=0.5,<1.0"` (matches Gnosis/Knowsys). `startup()` is a
   no-op stub ("Roster seed loader wired in Slice 5.2"); `health_check()`
   returns healthy in <500 ms.
3. `MagiSettings` (env prefix `RIGPA_PLUGIN_MAGI_`, Pydantic v2,
   `extra="forbid"`) with the Slice 5.1 default field surface
   (`enabled`, `max_councillors`, `default_resolution_strategy`,
   `council_rate_limit_per_day`, `first_token_p50_ms`,
   `first_token_p99_ms`, `attention_proxy_max_messages_per_30m`).
4. Root `pyproject.toml`: `rigpa-magi` added to `[tool.uv.sources]` and
   `plugins/magi` added to the pytest `pythonpath`.
5. `backend/src/rigpa/domains/magi/` left untouched as a salvage
   reference (rigpa-v0.1 Magi council + GUTOE axioms). Not imported.

Verified in sandbox:

- `uv run --project . python -m pytest plugins/magi/tests/ -q` — 12 passed.
- `uv run ruff check plugins/magi/` — clean.
- `uv run ruff format --check plugins/magi/` — clean.
- Alembic `upgrade head` → `downgrade base` round-trips on a fresh
  SQLite DB (empty revision, no tables created).
- `magi` discovered via the `rigpa.plugins` entry point; `MagiPlugin`
  loads and `isinstance(MagiPlugin(), RigpaPlugin)` is True.
- `scripts/pre-commit/alembic-naming.py` accepts `magi_a00001_initial.py`
  (`magi` already in the `PLUGIN_NAMES` allow-list).

Tag to push after merge (Colossus): `phase/5.1-magi-scaffold`.

## Phase 5 entry point → Slice 5.2 (councillor schema + seed)

Slice 5.1 (this PR) is the clean foundation. The next entry point is
**Slice 5.2 — councillor schema + seed roster**. First files to touch:

- `plugins/magi/src/rigpa_magi/models/` (new) — the councillor / council
  ORM models (Slice 5.9 wires the persistence tables; 5.2 defines the
  schema surface the roster seed populates).
- `plugins/magi/migrations/versions/magi_a00002_*.py` (new) — the first
  non-empty migration once the councillor tables are designed.
- `plugins/magi/src/rigpa_magi/plugin.py::MagiPlugin.startup` — replace
  the no-op with the roster seed loader.

Standard slice-cutting workflow on Colossus after this PR merges:

```bash
cd ~/Rigpa-LMS
git checkout main
git pull --ff-only origin main
git checkout -b phase/5.2-magi-councillor-schema
```

Then follow `phase-05-magi-plugin.md`:

1. §0 preamble (every-session ritual — verify the substrate is up,
   `make doctor` green).
2. Design the councillor schema + seed roster per the Phase 5 spec.
3. Slice 5.2 acceptance: councillor schema present, seed roster loads at
   `startup`, contract test still green, `health_check` still <500 ms.

Later Phase 5 slices (do NOT pull forward into 5.1/5.2):
sandbox/governance (5.3), resolution strategies (5.4),
orchestrator/LLM/SSE (5.5), meditation/constitution subscribers
(5.6/5.8), Gnosis evidence (5.7), persistence tables (5.9), cognitive
axis (5.10), frontend + chat router (5.11).

## Seam contracts (freeze — do not renegotiate)

- `apex.intention.updated` event schema — Knowsys duck-types the payload
  dict (`intention_id`, `source_trigger`, `label`, `current_state`).
  Phase 5 (Magi/APEX) is expected to register the Pydantic v2
  `IntentionUpdatedPayload` in
  `backend/src/rigpa/protocols/events/apex/v1/` in a later slice. The
  Knowsys handler at
  `plugins/knowsys/src/rigpa_knowsys/event_handlers.py` reads only the
  documented fields, so no Knowsys change is required.
- `EmbeddingService` Protocol
  (`plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py`),
  bound to Gnosis's concrete `LocalEmbeddingService` in Phase 4 — Magi's
  Gnosis-evidence slice (5.7) consumes it via the frozen seam, not a
  plugin edge (ADR-007: events-only cross-plugin coupling).

## Open questions for user

- Confirm we cut Phase 5 (Magi) as the current phase rather than Phase 3
  (Biolink). Phase 3 is parallel-schedulable once bandwidth permits.
- Confirm the Slice 5.2 councillor schema design before the migration is
  authored (5.2 defines the persistence surface that 5.9 tables realise).
- Confirm whether the salvaged rigpa-v0.1 Magi council code under
  `backend/src/rigpa/domains/magi/` should be mined for the 5.2 roster
  seed or re-specified from scratch.

---
Session update 2026-07-09

- Status
  - Magi persistence repair completed and pushed to main. [local-session]
  - Working tree clean after reverting unintended frontend drift. [local-session]

- Last green commit
  - 0994031 fix(magi): enable persistence seam and normalize principal UUIDs [local-session]

- Completed this session
  - Set the Magi plugin session factory before router mount so the council persistence seam is active at startup. [local-session]
  - Normalized current_user.id to uuid.UUID in the Magi thread-history path so principal-scoped lookups do not fail when auth supplies string IDs. [local-session]
  - Verified live behavior: /magi/council now persists message history and /api/v1/magi/threads/{thread_id}/messages returns the expected user and assistant rows. [local-session]
  - Verified tests: conversation persistence, policy cache, and orchestrator regressions passed. [local-session]
  - Verified full plugin suite: uv run pytest plugins/magi/tests -v -> 276 passed. [local-session]

- Files changed
  - plugins/magi/src/rigpa_magi/plugin.py [local-session]
  - plugins/magi/src/rigpa_magi/router.py [local-session]

- Repo notes
  - Temporary .bak files removed. [local-session]
  - Unintended change in frontend/src/plugins/magi/hooks/useSSEStream.ts reverted; no remaining diff. [local-session]
  - Phase-5 spec drift remains: make test-phase-5 is referenced in the spec but not present in the current repo. [spec]
  - Phase-5 spec drift remains: plugins/magi/frontend/ is referenced in the spec but does not exist in the current repo layout. [spec]

- Open questions
  - Reconcile Phase-5 spec paths and targets with the actual repo layout before any frontend-specific Magi follow-up. [spec]

- Next session entry point
  - Start from main.
  - First checks: git status --short ; uv run pytest plugins/magi/tests/test_conversation_persistence.py -v
  - If documenting completion, update PR/phase notes to record the persistence seam fix and principal UUID normalization. [local-session]


---
Session update 2026-07-09

- Status
  - Magi persistence repair completed and pushed to main.
  - Working tree clean after reverting unintended frontend drift.

- Last green commit
  - 0994031 fix(magi): enable persistence seam and normalize principal UUIDs

- Completed this session
  - Set the Magi plugin session factory before router mount so the council persistence seam is active at startup.
  - Normalized current_user.id to uuid.UUID in the Magi thread-history path so principal-scoped lookups do not fail when auth supplies string IDs.
  - Verified live behavior: /magi/council now persists message history and /api/v1/magi/threads/{thread_id}/messages returns the expected user and assistant rows.
  - Verified tests: conversation persistence, policy cache, and orchestrator regressions passed.
  - Verified full plugin suite: uv run pytest plugins/magi/tests -v -> 276 passed.

- Files changed
  - plugins/magi/src/rigpa_magi/plugin.py
  - plugins/magi/src/rigpa_magi/router.py

- Repo notes
  - Temporary .bak files removed.
  - Unintended change in frontend/src/plugins/magi/hooks/useSSEStream.ts reverted; no remaining diff.
  - Phase-5 spec drift remains: make test-phase-5 is referenced in the spec but not present in the current repo.
  - Phase-5 spec drift remains: plugins/magi/frontend/ is referenced in the spec but does not exist in the current repo layout.

- Open questions
  - Reconcile Phase-5 spec paths and targets with the actual repo layout before any frontend-specific Magi follow-up.

- Next session entry point
  - Start from main.
  - First checks: git status --short ; uv run pytest plugins/magi/tests/test_conversation_persistence.py -v
  - If documenting completion, update PR/phase notes to record the persistence seam fix and principal UUID normalization.

- 2026-07-09: docs/session-notes/2026-07-09-magi-persistence-hotfix.md

---
Session update 2026-07-09

- Status
  - Magi persistence repair completed and pushed to main.
  - Working tree clean after reverting unintended frontend drift.

- Last green commit
  - 0994031 fix(magi): enable persistence seam and normalize principal UUIDs

- Completed this session
  - Set the Magi plugin session factory before router mount so the council persistence seam is active at startup.
  - Normalized current_user.id to uuid.UUID in the Magi thread-history path so principal-scoped lookups do not fail when auth supplies string IDs.
  - Verified live behavior: /magi/council now persists message history and /api/v1/magi/threads/{thread_id}/messages returns the expected user and assistant rows.
  - Verified tests: conversation persistence, policy cache, and orchestrator regressions passed.
  - Verified full plugin suite: uv run pytest plugins/magi/tests -v -> 276 passed.

- Files changed
  - plugins/magi/src/rigpa_magi/plugin.py
  - plugins/magi/src/rigpa_magi/router.py

- Repo notes
  - Temporary .bak files removed.
  - Unintended change in frontend/src/plugins/magi/hooks/useSSEStream.ts reverted; no remaining diff.
  - Phase-5 spec drift remains: make test-phase-5 is referenced in the spec but not present in the current repo.
  - Phase-5 spec drift remains: plugins/magi/frontend/ is referenced in the spec but does not exist in the current repo layout.

- Open questions
  - Reconcile Phase-5 spec paths and targets with the actual repo layout before any frontend-specific Magi follow-up.

- Next session entry point
  - Start from main.
  - First checks: git status --short ; uv run pytest plugins/magi/tests/test_conversation_persistence.py -v
  - If documenting completion, update PR/phase notes to record the persistence seam fix and principal UUID normalization.

- 2026-07-09: docs/session-notes/2026-07-09-magi-persistence-hotfix.md

---
Session update 2026-07-09

- Status
  - Magi thread lifecycle and persistence flow repaired end-to-end.
  - Frontend build green; full frontend test suite green.
  - Live browser verification succeeded against backend logs.

- Completed this session
  - Added pre-stream thread creation in the Magi frontend flow so a real backend thread exists before the first council request.
  - Switched thread creation onto the authenticated Rigpa SDK path instead of raw fetch so bearer-token middleware is applied.
  - Used a narrow local cast around POST /api/v1/magi/threads because the generated frontend OpenAPI paths are stale and do not yet include this live backend route.
  - Updated ChatPane frontend tests to mock the SDK-backed thread creation path.
  - Verified frontend: npm run build succeeded and vitest passed 31 files / 150 tests.
  - Verified live backend flow: POST /api/v1/magi/threads -> 201, GET thread messages -> 200, POST /magi/council -> 200, persistence tail committed successfully with inserts into magi_messages, magi_councils, and magi_councillor_replies.

- Files changed
  - frontend/src/plugins/magi/store.ts
  - frontend/tests/magi/ChatPane.test.tsx

- Root cause
  - The frontend originally sent the first council request without first creating a backend thread row, which contributed to post-stream persistence failure.
  - A first attempt using raw fetch to create the thread failed at runtime with 401 because it bypassed the SDK auth middleware.
  - The correct runtime path was the typed SDK with bearer-token middleware, but the generated frontend OpenAPI schema is stale and omits POST /api/v1/magi/threads, so a narrow cast was required.

- Evidence
  - Latest backend log shows successful thread insert + 201 Created for POST /api/v1/magi/threads.
  - Latest backend log shows GET /api/v1/magi/threads/{thread_id}/messages -> 200.
  - Latest backend log shows POST /magi/council -> 200 followed by COMMIT after inserts into magi_messages, magi_councils, magi_councillor_replies, and assistant message persistence.

- Remaining cleanup
  - Regenerate or repair frontend OpenAPI schema/types so /api/v1/magi/threads is present in generated paths and remove the local cast in magi/store.ts.
  - Optional: clean up lingering React act(...) warnings in magi frontend tests.

- Next session entry point
  - Start from main.
  - First checks:
    - git status --short
    - cd frontend && npm run build && npm test
  - If doing cleanup, inspect generated SDK schema coverage for Magi thread endpoints before touching runtime logic.

