# Rigpa-LMS — Life Management System

**Integration plan for unifying all GitHub repositories under one backbone-and-plugin architecture.**

Owner: `rmholston420` · Drafted: 2026-06-29 · Status: **Architecture decision record v1.3** (2026 best-practices research integrated; ADRs 016-023 added + amendments to 006/008/011/013)

---

## 1 · Executive Summary

You currently maintain **9 repositories** that have organically grown into overlapping copies of the same idea: a sovereign, locally-run, privacy-first personal operating system that fuses contemplative practice, knowledge work, autonomous agents, EEG biofeedback, and an axiomatic worldview engine.

The good news: **[Rigpa-v3](https://github.com/rmholston420/Rigpa-v3) is already 70–80% of the target architecture.** It has:

- An async **FastAPI factory with lifespan management** ([backend/src/rigpa/main.py](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/main.py))
- A **formal `RigpaPlugin` protocol + entry-point loader** ([docs/PLUGIN_API.md](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/PLUGIN_API.md))
- A clean **domain-sliced layout** (`auth`, `practice`, `goals`, `memory`, `gnosis`, `governance`, `agents`, `magi`, `gutoe`, `integrations`, `dashboard`, `admin`)
- An **in-process async event bus** ([core/events/bus.py](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/core/events/bus.py))
- **Podman-rootless infrastructure via Quadlet units** ([infra/quadlet/](https://github.com/rmholston420/Rigpa-v3/tree/main/infra/quadlet))
- A working **plugin example** (`plugins/neurolink/`) that proves the contract end-to-end
- **Resilience primitives** (circuit breaker, bulkhead, retry, rate limiter, dead letter, timeout, decorators)

The bad news: **the rich domain logic lives in older repos** (Rigpa-v2, Gnosis-KB, Neurolink-v1, rigpa-v0.1, MythOS, MuseLink, uia-research-agent) that haven't been migrated into the v3 plugin/domain skeleton.

**Recommended path:** Rename Rigpa-v3 → **Rigpa-LMS**, keep it as the **kernel**, and migrate each older repo into either a **core domain** or a **versioned plugin**, governed by a VSM control loop.

---

## 2 · Repository Inventory

| # | Repo | Last push | Stack | Role in Rigpa-LMS |
|---|------|-----------|-------|-------------------|
| 1 | **[Rigpa-v3](https://github.com/rmholston420/Rigpa-v3)** | 2026-06-30 | FastAPI · SQLAlchemy 2 async · Podman · entry-point plugins | **→ Becomes the Rigpa-LMS kernel.** |
| 2 | **[Gnosis-KB](https://github.com/rmholston420/Gnosis-KB)** | 2026-06-26 | FastAPI · PostgreSQL · Qdrant · LightRAG · MCP · React | **→ Knowsys plugin** (Knowledge Management System). |
| 3 | **[Neurolink-v1](https://github.com/rmholston420/Neurolink-v1)** | 2026-06-19 | FastAPI · DSP (ASR/ICA/PPG/fNIRS) · Muse S/Athena · BLE · LSL | **→ Biolink plugin** (full Biofeedback layer under Healthlink). |
| 4 | **[neurolink](https://github.com/rmholston420/neurolink)** | 2026-06-09 | empty | **→ Archive.** |
| 5 | **[Rigpa-v2](https://github.com/rmholston420/Rigpa-v2)** | 2026-06-08 | FastAPI monolith · 5 domain mix · resilience routers · GUTOE workers | **→ Salvage agents, axioms, contemplative engine, then archive.** |
| 6 | **[MuseLink](https://github.com/rmholston420/MuseLink)** | 2026-06-04 | FastAPI · BLE · EA-1 scoring · SQLite · React | **→ Merge into Biolink** (reference implementation for standalone Muse mode). |
| 7 | **[rigpa-v0.1](https://github.com/rmholston420/rigpa-v0.1)** | 2026-05-12 | FastAPI · LangGraph · Neo4j · Cognee · GEPA · 9-agent council | **→ Mine for Magi council agents, GUTOE axiom store, journey/digital-twin engine, then archive.** |
| 8 | **[uia-research-agent](https://github.com/rmholston420/uia-research-agent)** | 2026-04-24 | LangGraph · planner/subagent/reflection · Streamlit · SearXNG · Ollama | **→ Becomes Gnosis (Deep Research Agent) plugin.** |
| 9 | **[MythOS](https://github.com/rmholston420/MythOS)** | 2026-04-22 | FastAPI · life-events DB · arc/origin/journey/values | **→ Becomes the VLife plugin** (Digital Human Simulation / Digital Twin / Agent Management). |

---

## 3 · Target Module Taxonomy

Per your specification, Rigpa-LMS has 10 named subsystems plus the kernel and governance layer:

| Subsystem | Modeled on | Role | Layer |
|-----------|------------|------|-------|
| **Tektos** (a.k.a. Forge) | Perplexity Computer | Software engineering / coding engine / app builder | Plugin |
| **Gnosis** | Perplexity Deep Research | Deep multi-source research agent | Plugin |
| **Magi** | Perplexity Model Council | Model council + personal assistant interface | Plugin (UX is the primary chat UI) |
| **Cetana** (formerly APEX) | — | Resource Management System; **absorbs Tektos goal/task system** | Core domain |
| **VLife** | — | Agent Management + Digital Twin + Digital Human Simulation | Plugin |
| **Knowsys** (formerly Gnosis-KB / Rigpa-Gnosis) | — | Knowledge Management System (PKB) | Plugin |
| **Healthlink** | — | Health Management System (umbrella) | Plugin |
| **Biolink** | Muse | Biofeedback Management System; **includes Neurolink** (EEG meditation app) | Sub-plugin of Healthlink |
| **GUTOE** | — | Grand Unified Theory of Everything; ontology + worldview + axiomatization | Core domain (kernel-adjacent) |
| **VSM** | Beer's Viable System Model | Overall governance (System 1–5) | Kernel layer |

The renaming in your spec — APEX → Cetana, Gnosis-KB → Knowsys, Forge → Tektos — must be reflected in the **kernel's domain names** before the migration begins. Rigpa-v3 currently has a domain called `gnosis` that is actually the *research agent*. That will be renamed to `gnosis` (research) and a new `knowsys` domain/plugin will hold what used to be Gnosis-KB.

---

## 4 · Backbone-and-Plugin Architecture

### 4.1 Layered view

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Layer 6 — Edge / UX                              │
│   React-TS shell · Magi chat UI · Tektos editor · dashboards        │
└─────────────────────────────────────────────────────────────────────┘
                                  │
┌─────────────────────────────────────────────────────────────────────┐
│                    Layer 5 — Plugins (rigpa.plugins entry-points)   │
│  knowsys · gnosis · tektos · magi · biolink · healthlink · vlife    │
└─────────────────────────────────────────────────────────────────────┘
                                  │
┌─────────────────────────────────────────────────────────────────────┐
│                Layer 4 — Core Domains (rigpa.domains.*)             │
│  auth · cetana (goals/resources) · practice · memory · gutoe ·      │
│  governance · agents · integrations · dashboard · admin             │
└─────────────────────────────────────────────────────────────────────┘
                                  │
┌─────────────────────────────────────────────────────────────────────┐
│                Layer 3 — Kernel Services (rigpa.core.*)             │
│  config · database · llm (vLLM→Ollama) · events · qdrant · neo4j ·  │
│  redis · auth/jwt · resilience · plugins (loader + registry)        │
└─────────────────────────────────────────────────────────────────────┘
                                  │
┌─────────────────────────────────────────────────────────────────────┐
│                Layer 2 — Substrate                                  │
│  Podman Quadlets (Docker fallback) · Postgres · Qdrant · Neo4j ·    │
│  Redis · vLLM · Ollama · SearXNG · MCP servers · LSL                │
└─────────────────────────────────────────────────────────────────────┘
                                  │
┌─────────────────────────────────────────────────────────────────────┐
│                Layer 1 — VSM Governance                             │
│  S1 ops · S2 coordination · S3 control · S4 intelligence · S5       │
│  policy (cuts across every layer above)                             │
└─────────────────────────────────────────────────────────────────────┘
```

### 4.2 What is "kernel" vs "plugin"?

A subsystem belongs in the **kernel** when:

1. Every other subsystem may depend on it (auth, config, db, events, llm).
2. It carries cross-cutting invariants (governance, resilience).
3. It expresses the user's ontology and identity layer (GUTOE, Cetana).

A subsystem is a **plugin** when:

1. It can be uninstalled or version-bumped without breaking other subsystems.
2. It owns hardware (Biolink → BLE devices) or expensive external connections (Tektos → containerised exec, Gnosis → SearXNG).
3. It is feature-flagged off in headless / minimal deployments.

Magi is the **edge case**: the *council orchestrator* is a plugin, but the *chat interface* is the canonical UI shell. We treat orchestration as a plugin and the UI as part of Layer 6.

### 4.3 The kernel contract is already written

[`docs/PLUGIN_API.md`](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/PLUGIN_API.md) defines the contract every Rigpa-LMS plugin must satisfy. The Protocol is:

```python
@runtime_checkable
class RigpaPlugin(Protocol):
    name: str                                  # unique
    async def startup(self, app: FastAPI): ...
    async def shutdown(self) -> None: ...
    async def health_check(self) -> bool: ...
```

There is currently a **mild inconsistency** between the docs (Protocol with `startup/shutdown/health_check`) and `plugins/base.py` (ABC with `setup/teardown/health_check` plus `name`/`version` properties). One must win before migration starts. Recommendation: **adopt the Protocol form from the docs** because Protocols compose better with optional plugin features (router export, MCP server export, settings export) via additional Protocols.

### 4.4 Recommended plugin contract for Rigpa-LMS

```python
# rigpa.core.plugins
@runtime_checkable
class RigpaPlugin(Protocol):
    name: str
    version: str
    async def startup(self, app: FastAPI) -> None: ...
    async def shutdown(self) -> None: ...
    async def health_check(self) -> dict: ...

@runtime_checkable
class HasRouter(Protocol):
    def get_router(self) -> APIRouter: ...

@runtime_checkable
class HasMCPServer(Protocol):
    def get_mcp_server(self) -> MCPServer: ...

@runtime_checkable
class HasMigrations(Protocol):
    migrations_path: Path                      # alembic dir owned by plugin

@runtime_checkable
class HasEventHandlers(Protocol):
    def get_event_handlers(self) -> dict[str, EventHandler]: ...
```

The loader checks each plugin against the base `RigpaPlugin` Protocol; optional Protocols are detected at startup with `isinstance(plugin, HasRouter)` etc. This lets a plugin opt into capabilities incrementally.

---

## 5 · Subsystem → Source Mapping

### 5.1 Knowsys (Knowledge Management System)

**Source:** [Gnosis-KB](https://github.com/rmholston420/Gnosis-KB) → `plugins/knowsys/`

**Salvage list (all under `backend/gnosis/` in source):**
- `services/embeddings.py`, `vector_store.py`, `hybrid_search.py`, `graph_rag.py`, `fts.py` — **the RAG stack**
- `services/document_parser.py`, `markdown_parser.py`, `ingest_queue.py`, `vault_sync.py` — **ingestion**
- `core/sm2.py` (SuperMemo SM-2 spaced repetition), `routers/review.py`, `models/review.py` — **spaced-repetition review system**
- `models/note.py`, `tag.py`, `link.py`, `attachment.py`, `saved_query.py`, `shared_vault.py`
- `routers/notes.py`, `tags.py`, `search.py`, `graph.py`, `ingest.py`, `query.py`, `ai.py`, `vault.py`, `export.py`, `ws.py`
- `frontend/` (the only React UI you have that's substantially built)

**Drop:** Gnosis-KB's `auth`, `users`, `admin`, `rate_limit`, `namespace`, `events`, `logging`, `middleware`, `exceptions` — all of these duplicate Rigpa-v3 kernel services.

**Rename:** Everything `gnosis_*` in module names → `knowsys_*`. The neurolink router inside Gnosis-KB (`routers/neurolink.py`) is removed; Biolink owns that surface.

### 5.2 Gnosis (Deep Research Agent)

**Source:** [uia-research-agent](https://github.com/rmholston420/uia-research-agent) + `Rigpa-v3 backend/src/rigpa/domains/gnosis/` → `plugins/gnosis/`

**Salvage list:**
- `src/graph.py`, `nodes/plan_node.py`, `scope_node.py`, `research_subagent.py`, `reflection_node.py`, `synthesis_node.py`, `citation_node.py`, `report_node.py` — **the LangGraph research pipeline**
- `src/prompts/` — **all prompts** (planner, scope, subagent, reflection, synthesis, report_writer, citation)
- `src/tools/search.py`, `extractor.py`, `parsing.py`, `relevance.py`, `credibility.py` — **research toolchain**
- `src/scheduler/scheduler.py`, `src/weights.py` — concurrency + adaptive weights
- Rigpa-v3's existing `domains/gnosis/pipeline.py`, `service.py`, `router.py` — **API surface to keep**

**Drop:** Streamlit UI (`ui/`); the React shell takes over. Keep Streamlit only as a dev-mode debugger.

**Key integration:** Gnosis is a *consumer* of Knowsys — research results are written back as Knowsys notes with `[Source](url)` citations, then the SM-2 review queue can include flashcards generated from research findings.

### 5.3 Magi (Model Council + Assistant UI)

**Source:** Rigpa-v3 `domains/magi/` + rigpa-v0.1 `agents/` → `plugins/magi/`

**Salvage from rigpa-v0.1:**
- `agents/ethos_generator.py`, `kairos_generator.py`, `logos_generator.py`, `nous_generator.py`, `pneuma_generator.py`, `sophia_generator.py` — **the 6 council generators**
- `agents/critic.py`, `falsifier.py`, `synthesizer.py`, `ontologist.py`, `ethics_council.py`, `kom_bridge_auditor.py` — **the dialectic layer**
- `orchestrator/graph.py`, `orchestrator/streaming.py` — orchestration runtime

**Council protocol:**
1. User submits a prompt to `POST /api/v1/magi/council`.
2. Magi fans out to N model endpoints (configurable; default = local vLLM + Ollama + optionally Perplexity/Anthropic/OpenAI via `domains/integrations`).
3. Critic + Falsifier review each response.
4. Synthesizer produces a single answer; Ethics Council vetoes if needed; Ontologist tags concepts back into Knowsys.
5. Response is streamed back via SSE.

**Magi is the default chat surface** — it sits in front of every other plugin as a router/dispatcher.

### 5.4 Tektos / Forge (Coding Engine)

**Source:** Rigpa-v3 `domains/integrations/browser_agent.py` + `github_nexus.py` + workers/ + **NEW** → `plugins/tektos/`

**Existing assets:**
- `backend/src/rigpa/domains/integrations/browser_agent.py` — browser automation
- `backend/src/rigpa/domains/integrations/github_nexus.py` — GitHub orchestration
- `infra/quadlet/rigpa-worktrees.volume` — git worktree volume already provisioned
- `mcp_servers/` directory — ready for an MCP server that exposes Tektos tools

**What's missing (build new):**
- **Sandboxed exec runtime** — a Podman quadlet template (`tektos-job@.container`) that runs each coding task in an ephemeral container with a worktree bind mount.
- **Spec → Plan → Diff → PR pipeline** modeled on Perplexity Computer.
- **Tool registry** for: file I/O, bash, search, git, gh, test runner, lint, container build.
- **Loop modes:** plan-only / patch-only / iterate-until-tests-pass.

**Important:** Tektos' goal/task management is migrated to **Cetana** (next section). Tektos only owns the *execution* layer.

### 5.5 Cetana (Resource Management System, formerly APEX)

**Source:** Rigpa-v3 `domains/goals/` → renamed to `domains/cetana/`

**Why Cetana absorbs Tektos goals:** Rigpa-v3 already has the right primitives: `models.py`, `models_vsm.py`, `executor.py`, `supervisor.py`, `simulation.py`, `adapters.py`. The `_vsm` suffix shows VSM modelling has begun. Tektos jobs become *executors* attached to Cetana goals — the goal *defines* the outcome, Tektos *delivers* it.

**Resource registry covers:**
- Time blocks (calendar)
- Compute budgets (GPU/CPU minutes, vLLM tokens)
- Attention budgets (number of council calls / day)
- Hardware (Muse device availability via Biolink)
- Money (optional integration with Plaid or local CSV import)

**Public surface:** `/api/v1/cetana/goals`, `/cetana/tasks`, `/cetana/resources`, `/cetana/budgets`.

### 5.6 Biolink (Biofeedback) — includes Neurolink

**Source:** [Neurolink-v1](https://github.com/rmholston420/Neurolink-v1) + [MuseLink](https://github.com/rmholston420/MuseLink) + Rigpa-v3 `plugins/neurolink/` → `plugins/biolink/` (with `plugins/biolink/neurolink/` sub-module)

**Salvage list:**
- All of Neurolink-v1's `backend/src/neurolink/dsp/` — **the entire DSP pipeline** (ASR, ICA stand-ins, artifact_detector, bandpower, breathing, cardiac_regression, fnirs, ocular_regression, ppg, online_filter, spherical_spline, classifiers, decoders, derived_eeg, imu, bad_channels, baseline, filter_toggles, pipeline)
- `hardware/{muse_s, muse_athena}/` — both BLE + LSL adapters
- `hardware/mock.py` — **never remove**; tests depend on it
- `eeg_pump.py`, `hub.py`, `calibration.py`, `ea1_scorer.py`, `focus_state.py`, `fatigue.py`
- `routers/stage0..stage3b.py` — the staged-pipeline API surface
- MuseLink `practice_tracker/adaptive_engine.py`, `lci_service.py` — LCI scoring

**Structure inside Biolink:**
```
plugins/biolink/
  src/rigpa_biolink/
    plugin.py
    router.py                 # /api/v1/biolink
    neurolink/                # EEG meditation sub-system (was Muse-modelled app)
      hardware/{muse_s,muse_athena,mock,base}.py
      dsp/                    # full DSP pipeline
      sessions/               # session_mgr, ea1_scorer, lci
      mcp_server/server.py    # exposes neurolink as MCP
    hrv/                      # placeholder for HRV biofeedback (Polar H10 etc.)
    gsr/                      # placeholder for galvanic skin response
    pyproject.toml            # entry point: biolink = "rigpa_biolink.plugin:BiolinkPlugin"
```

**Biolink emits events** on the kernel event bus (`biolink.eeg.frame`, `biolink.session.started`, `biolink.fatigue.detected`) which **Cetana subscribes to** for adaptive scheduling, **Magi** subscribes to for context-aware responses, and **Knowsys** subscribes to for auto-tagging notes with EEG state.

### 5.7 Healthlink (Health Management — umbrella)

**Source:** **NEW** — no existing repo covers this in full → `plugins/healthlink/`

Biolink is one of Healthlink's children. Other planned children (all stubbed initially):
- **Sleep** — Oura / Whoop / Apple Health import
- **Nutrition** — meal log + macro tracking
- **Movement** — workout log + HRV-aware load monitoring
- **Vitals** — blood pressure, weight, labs (FHIR import if available)
- **Mental** — practice (already in core), mood journal, screen time

**Recommended:** Healthlink is its own plugin but **declares Biolink as a hard dependency** in `pyproject.toml`. Other Healthlink sub-modules are *soft* (each is its own internal sub-plugin within Healthlink).

### 5.8 VLife (Agent Management + Digital Twin + Digital Human Simulation)

**Source:** [MythOS](https://github.com/rmholston420/MythOS) + rigpa-v0.1 `journey/digital_twin.py` → `plugins/vlife/`

**Salvage from MythOS:**
- `app/data/life_events_db.py`, `data/chapters.py`
- `models/origin_orm.py`, `origin_arc_orm.py` — narrative arcs
- `services/autobiography_parser.py`, `event_classifier.py`, `extraction_service.py`, `wizard_service.py`
- `api/v1/routes_arc.py`, `routes_journey.py`, `routes_origin.py`, `routes_values.py`, `routes_wizard.py`, `routes_agents.py`

**Salvage from rigpa-v0.1:**
- `journey/digital_twin.py`, `quest_engine.py`, `depth_tier_controller.py`, `engine.py`

**VLife is the agent management system:** every long-running agent (Magi councillors, Tektos workers, Gnosis researchers, Cetana supervisors) registers as a VLife "persona" with attributes (model, system prompt, tools, memory pointer). The Digital Twin = a personalised VLife persona of the *user*, populated from MythOS life-event extraction and continuously updated from Knowsys, Biolink, and Cetana signals.

### 5.9 GUTOE (Grand Unified Theory of Everything)

**Source:** Rigpa-v3 `domains/gutoe/` (already exists, well-developed) + rigpa-v0.1 `axioms/`, `pamc/`, `kom/`, `gepa/` → **stays as core domain** `domains/gutoe/`

Rigpa-v3 already has `axioms.py`, `engine.py`, `pipeline.py`, `synthesizer.py`, `verifiers.py`. rigpa-v0.1 adds:
- `axioms/contemplative_constitutional.py`, `ethics_axioms.py`, `axiomizer_adapters.py`
- `pamc/invariants.py` (Process-Axiom-Model-Check)
- `kom/bridges.py`, `bridge_auditor.py` (Knowledge-Ontology-Model bridges)

**GUTOE is core, not plugin** because every other subsystem reads the ontology:
- Magi tags responses with GUTOE concepts
- Knowsys uses GUTOE for canonical concept IDs
- Cetana goal templates derive from GUTOE meta-categories
- Biolink session types map to GUTOE practice axioms

### 5.10 VSM (Viable System Model) — Governance

**Source:** Rigpa-v3 `domains/governance/` + `domains/goals/models_vsm.py` + Rigpa-v2 resilience routers → **stays as a kernel cross-cut**

VSM maps cleanly onto the architecture:

| VSM | Rigpa-LMS realisation |
|-----|----------------------|
| **S1 — Operations** | Each plugin's routers (Tektos jobs, Biolink sessions, Gnosis runs, Knowsys notes…) |
| **S2 — Coordination** | The kernel event bus (`rigpa.core.events`) — prevents oscillation between plugins |
| **S3 — Control** | `domains/governance` — policies, feature flags, rate limits, quotas, audit log |
| **S3* — Audit** | `domains/governance/audit.py` (new) — sampling + invariant checks |
| **S4 — Intelligence** | Magi council + Gnosis research — environment scanning, scenario planning |
| **S5 — Policy / Identity** | GUTOE axioms + user constitution — sets the values that S3 enforces |

Concretely: when a Tektos job exceeds compute budget, S3 (governance) reads from Cetana (S1 resource ledger), consults S5 (GUTOE axiom: "never auto-merge unverified code"), and pauses the job. The event flows over the bus, S2 coordinates the pause across other plugins (Magi cancels the in-flight council, Biolink drops to passive mode).

---

## 6 · Runtime Stack

### 6.1 LLM gateway: vLLM primary, Ollama fallback

Current state: `rigpa.core.llm` is hard-wired to Ollama. This must be refactored into a provider-agnostic gateway.

**Proposed `rigpa.core.llm` redesign:**

```python
# rigpa/core/llm/__init__.py
class LLMClient(Protocol):
    async def generate(self, prompt, model=None, **opts) -> dict: ...
    async def chat(self, messages, model=None, **opts) -> dict: ...
    async def embed(self, input, model=None) -> dict: ...
    async def is_healthy(self) -> bool: ...

# rigpa/core/llm/vllm.py     — primary
# rigpa/core/llm/ollama.py    — fallback (current implementation, kept as-is)
# rigpa/core/llm/gateway.py   — failover wrapper
```

**Gateway logic:**

```python
class LLMGateway:
    def __init__(self, primary: LLMClient, fallback: LLMClient):
        self._primary, self._fallback = primary, fallback

    async def chat(self, *args, **kw):
        if await self._primary.is_healthy():
            try:
                return await self._primary.chat(*args, **kw)
            except (httpx.HTTPError, asyncio.TimeoutError) as e:
                log.warning("llm_primary_failed_falling_back", error=str(e))
        return await self._fallback.chat(*args, **kw)
```

The existing `get_llm_client()` alias keeps working — only its return type changes. The resilience primitives in `rigpa.core.resilience` (circuit_breaker, retry, timeout) already exist and should wrap the primary path.

**Quadlet additions** (in `infra/quadlet/`):
- `vllm.container` — primary, GPU-attached (`AddDevice=nvidia.com/gpu=all`).
- Keep existing `ollama.service` as fallback (CPU or smaller GPU).

vLLM model selection lives in `settings.vllm_default_model` (`pydantic-settings`, prefix `RIGPA_VLLM_`). Per-plugin model routing (Magi council asks each councillor a different model) goes through `domains/agents/` model registry, **not** environment variables.

### 6.2 Container runtime: Podman primary, Docker fallback

Rigpa-v3 already uses Podman rootless via Quadlets ([deploy/quadlets/](https://github.com/rmholston420/Rigpa-v3/tree/main/deploy/quadlets), [infra/quadlet/](https://github.com/rmholston420/Rigpa-v3/tree/main/infra/quadlet)). Docker fallback requires:

1. A **single Makefile target** (`make up`) that detects runtime:
   ```makefile
   RUNTIME ?= $(shell command -v podman >/dev/null 2>&1 && echo podman || echo docker)
   COMPOSE = $(RUNTIME)-compose
   ```
2. A **single `compose.yml`** (already exists as `compose.dev.yml`) that works under both `podman-compose` and `docker compose`.
3. **Quadlets are Podman-only** — they remain the *production* deployment path. A small `scripts/quadlets-to-compose.py` codegen tool generates an equivalent `compose.prod.yml` from the quadlet units for Docker users.
4. Container images stay **OCI-compatible** — no Docker-specific instructions.

**Recommended**: in `pyproject.toml` workspace metadata, document Podman ≥ 4.4 (for Quadlet) as the supported path; Docker is best-effort.

### 6.3 Persistence

| Store | Use | Container |
|-------|-----|-----------|
| PostgreSQL | All relational state (auth, goals, sessions, notes metadata) | `rigpa-postgres` |
| Qdrant | Vector embeddings (Knowsys, Gnosis, memory) | `rigpa-qdrant` |
| Neo4j | Concept graph (GUTOE, Knowsys link graph) | `rigpa-neo4j` |
| Redis | Cache, JWT revocation, event-bus pub/sub if scaled out | `rigpa-redis` |
| LanceDB volume | Cold-storage embeddings backup | `rigpa-lancedb.volume` (already declared) |
| SQLite | Plugin-local stores (e.g. MuseLink-style standalone session log) | bind-mount per plugin |

All five already have quadlet units in [infra/quadlet/](https://github.com/rmholston420/Rigpa-v3/tree/main/infra/quadlet).

### 6.4 MCP servers

`mcp_servers/eeg_mcp/` is already scaffolded. Each plugin that wants to expose itself to external MCP clients (Claude Desktop, Cursor, Perplexity Computer) implements the `HasMCPServer` Protocol and ships an MCP server alongside its router. Initial set:

| Plugin | MCP exposes |
|--------|-------------|
| Knowsys | `search_notes`, `create_note`, `get_review_queue`, `list_tags` |
| Gnosis | `start_research`, `get_research_status`, `get_report` |
| Tektos | `plan_change`, `apply_patch`, `run_tests`, `open_pr` |
| Biolink/Neurolink | `start_session`, `get_band_powers`, `get_focus_state` |
| Cetana | `list_goals`, `create_task`, `get_budget` |
| Knowsys + Gnosis + GUTOE | a unified `concept_lookup` |

---

## 7 · Migration Plan (10 phases)

Each phase ends with a green CI on the kernel repo. No phase requires all earlier phases to be merged — they can run in parallel branches.

### Phase 0 — Repo rename + freeze

- Rename **Rigpa-v3 → Rigpa-LMS** on GitHub (preserves history & URLs via redirect).
- Update package name `rigpa` → keep as `rigpa` (it's the Python module; renaming would break every import). The *project* is Rigpa-LMS; the *package* stays `rigpa`.
- Archive (do not delete) `neurolink` (empty), `Rigpa-v2`, `rigpa-v0.1`, `MythOS`, `MuseLink`, `uia-research-agent` once their content is migrated. Leave them readable; lock pushes.

### Phase 1 — Kernel cleanup

- Resolve the Protocol-vs-ABC plugin contract inconsistency (§4.3).
- Rename `domains/goals` → `domains/cetana`; add `domains/cetana/resources.py` and `domains/cetana/budgets.py`.
- Add LLM gateway (§6.1): refactor `core/llm.py` into `core/llm/` package; introduce `core/llm/gateway.py`; add `core/llm/vllm.py`; keep `core/llm/ollama.py` (extract existing code).
- Add `infra/quadlet/vllm.container`.
- Add `scripts/quadlets-to-compose.py` codegen and `compose.prod.yml` output.
- Ship `make up RUNTIME=podman|docker` detection.

### Phase 2 — Knowsys plugin

- Create `plugins/knowsys/` skeleton with the canonical layout.
- Port models, services, routers from Gnosis-KB (§5.1).
- Squash Gnosis-KB's 8 alembic migrations into one `001_initial_knowsys.py` under `plugins/knowsys/migrations/`.
- Wire SM-2 review router under `/api/v1/knowsys/review`.
- Mount Gnosis-KB's React frontend into the kernel UI shell (Phase 9).

### Phase 3 — Biolink plugin (absorbing Neurolink + MuseLink)

- Use the existing `plugins/neurolink/` as the base; rename package to `rigpa_biolink`.
- Move the entire Neurolink-v1 DSP module into `plugins/biolink/src/rigpa_biolink/neurolink/dsp/`.
- Add MuseLink's `practice_tracker/` and `session_service.py` under `plugins/biolink/src/rigpa_biolink/neurolink/sessions/`.
- Wire MCP server (already scaffolded).
- Publish events: `biolink.eeg.frame`, `biolink.session.started/stopped`, `biolink.fatigue.detected`, `biolink.calibration.complete`.

### Phase 4 — Gnosis plugin

- Create `plugins/gnosis/` from uia-research-agent + Rigpa-v3's existing `domains/gnosis/`.
- Migrate the LangGraph pipeline behind a `RigpaPlugin` entry point.
- Replace Streamlit UI with a React tab in the kernel shell.
- Bind `gnosis.report.completed` event → Knowsys note ingestion.

### Phase 5 — Magi plugin

- Promote `domains/magi` to `plugins/magi/`.
- Port council generators + critic + falsifier + synthesizer from rigpa-v0.1 `agents/`.
- Define `MagiCouncillor` schema (model, system prompt, weight, role).
- SSE streaming endpoint at `/api/v1/magi/council/stream`.

### Phase 6 — Tektos plugin

- New plugin `plugins/tektos/`.
- Wrap the existing `domains/integrations/browser_agent.py` and `github_nexus.py` as Tektos tools.
- Add Quadlet template `tektos-job@.container` for sandboxed job execution.
- Wire to Cetana: every Tektos job is created from a Cetana task with `executor="tektos"`.
- MCP server exposing the coding toolset.

### Phase 7 — VLife plugin

- Port MythOS chapters, life-events DB, arc/origin/journey/values, wizard service.
- Define `VLifePersona` model + registry; every agent (Magi councillor, Tektos worker, Gnosis researcher, Cetana supervisor) registers itself on startup.
- Digital Twin endpoint that aggregates user-state from Knowsys + Biolink + Cetana + GUTOE.

### Phase 8 — Healthlink plugin

- Thin umbrella plugin that declares Biolink as a hard dependency.
- Stub sub-plugins for sleep/nutrition/movement/vitals/mental (each can ship later as its own entry point).

### Phase 9 — UI consolidation

- Single React-TS shell in `frontend/` (currently empty in Rigpa-v3).
- Tabs: Magi (chat), Knowsys (notes), Gnosis (research), Tektos (jobs), Biolink (sessions), Cetana (goals/resources), VLife (twin), Healthlink (dashboard), Admin.
- Shared design system (Tailwind + Radix or shadcn).
- Imports the React UIs already built in Gnosis-KB and adapts them.

### Phase 10 — VSM governance hardening

- Audit log under `domains/governance/audit.py`.
- Quota enforcement decorators (already half-built in `core/resilience/rate_limiter.py`).
- S5 constitution endpoint (`/api/v1/governance/constitution`) — reads from GUTOE axioms.
- Dashboard panel showing S1-S5 status in real time.

---

## 8 · Cross-cutting Conventions

These are non-negotiable across all subsystems:

1. **No glob imports, no auto-discovery beyond entry points.** Every import is explicit. (Already enforced in [`docs/ARCHITECTURE.md`](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/ARCHITECTURE.md).)
2. **All settings via `pydantic-settings`** under a namespaced prefix. Plugin settings use `RIGPA_PLUGIN_<NAME>_*`. Never read `os.environ` directly.
3. **All async** — no `run_until_complete`, no blocking IO in request path.
4. **Mock adapters are first-class** — `MockAdapter` replaces all hardware in tests; `RIGPA_PLUGIN_<NAME>_HARDWARE=false` is the default.
5. **Migrations are owned by their domain or plugin** — kernel migrations in `backend/src/rigpa/db/migrations/`; plugin migrations under `plugins/<name>/migrations/` with the plugin's own alembic config.
6. **Events are the only cross-plugin coupling.** Plugins do not import from each other's internals. The kernel event bus (`rigpa.core.events`) is the sole shared channel.
7. **Every plugin must implement `health_check()` in < 500 ms.** Aggregated by `/health`.
8. **OpenAPI is the public contract.** The React shell is generated against `openapi.json`. No undocumented routes.
9. **Citations carry through** — Gnosis reports → Knowsys notes preserve `[Source](url)` markdown citations end-to-end.
10. **The VSM map is the ground truth for governance debates.** When two plugins disagree on a policy, escalate via S3 → S5 → resolved by GUTOE axiom, not by code.

---

## 9 · What to Build First

If you can only do four things this week:

1. **Phase 0**: rename Rigpa-v3 → Rigpa-LMS, archive duplicates.
2. **Phase 1**: ship the LLM gateway (vLLM primary, Ollama fallback) + Podman/Docker detection. This unblocks everything downstream.
3. **Phase 2**: Knowsys plugin. It's the highest-information-density port (Gnosis-KB is the most mature non-v3 codebase) and it has a working React UI you can mount into the empty `frontend/`.
4. **Phase 3**: Biolink plugin. The kernel already has `plugins/neurolink/` scaffolding — finish by absorbing the full Neurolink-v1 DSP stack and MuseLink session logic. Once Biolink emits events, every later phase benefits.

Everything else (Gnosis, Magi, Tektos, VLife, Healthlink, UI shell, VSM hardening) can layer on top in the order that fits your weekly intentions.

---

## 10 · Resolved Decisions (ADR-001 through ADR-005)

These decisions were ratified by the project owner on 2026-06-29 and are now binding on every phase below. Any later change requires a follow-up ADR, not silent drift.

### ADR-001 — Plugin contract is Protocol-based

**Decision:** Adopt the runtime-checkable Protocol form defined in [`docs/PLUGIN_API.md`](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/PLUGIN_API.md). Retire the ABC in `backend/src/rigpa/plugins/base.py`.

**Consequences:**
- Phase 1 must delete `plugins/base.py`'s ABC and replace it with the Protocol from §4.4.
- Optional capability Protocols (`HasRouter`, `HasMCPServer`, `HasMigrations`, `HasEventHandlers`) live alongside the base in `rigpa.core.plugins`.
- The existing `plugins/neurolink/` example already uses duck-typed methods (`startup` / `shutdown` / `health`) — it satisfies the new Protocol with one rename: `health` → `health_check`.
- The loader keeps using `isinstance(instance, RigpaPlugin)` — Python's `@runtime_checkable` makes this work without subclassing.

### ADR-002 — Single-user with Knowsys-vault sharing primitives

**Decision:** Rigpa-LMS is a single-user personal LMS. Multi-tenant logic is **not** carried forward. Sharing happens only at the Knowsys vault level, where individual notes or collections can be exported, signed, and optionally imported by another Rigpa-LMS instance.

**Consequences:**
- Drop from Gnosis-KB during Phase 2: `core/namespace.py`, multi-user logic in `core/auth.py`, the `users` table beyond a single principal, `routers/users.py`, and multi-tenant filters across all routers.
- **Keep** the `shared_vault` data model — but reinterpret it as a *vault-export envelope* (a signed bundle of notes with provenance) instead of a multi-tenant share.
- Auth simplifies to: one user, one JWT issuer, one principal. Roles still exist (for agent personas in VLife), but tenant isolation does not.
- Migration squash for Knowsys collapses the 8 alembic migrations into a single-user `001_initial_knowsys.py`.
- VLife personas are *not* users — they're agent identities owned by the single user.

### ADR-003 — Constitution as signed versioned doc under `domains/governance/constitution/`

**Decision:** The S5 user constitution lives as a versioned YAML + Markdown document tree, rendered from GUTOE axioms, edited via the Magi UI, and JWT-signed by the user on every amendment.

**Layout:**

```
backend/src/rigpa/domains/governance/constitution/
├── current.yaml                  # symlink → versions/v0007.yaml
├── versions/
│   ├── v0001.yaml                # genesis constitution
│   ├── v0001.md                  # human-readable render
│   ├── v0001.sig                 # detached JWS signature over v0001.yaml
│   ├── v0002.yaml
│   ├── v0002.md
│   ├── v0002.sig
│   └── …
├── amendments/
│   └── 2026-06-29T22:15:00Z__v0006-to-v0007.json
└── schema.json                   # JSON Schema for the YAML
```

**Schema (sketch):**

```yaml
version: 7
parent: 6
ratified_at: 2026-06-29T22:15:00Z
ratified_by: rmholston420
gutoe_axiom_refs:                # every constitution clause must cite a GUTOE axiom
  - axiom: gutoe.ethics.nonharm.v1
    clause: "Tektos never auto-merges code without explicit user approval."
  - axiom: gutoe.epistemics.citations.v1
    clause: "Gnosis reports must preserve [Source](url) citations end-to-end."
policies:
  s3_control:
    rate_limits: { magi_council_per_day: 200, tektos_jobs_per_day: 50 }
    quotas:      { vllm_tokens_per_day: 10_000_000 }
  s5_identity:
    practice_minimum_minutes_per_day: 20
    biolink_session_consent: required
```

**API surface:**

| Route | Behaviour |
|---|---|
| `GET  /api/v1/governance/constitution/current` | Returns latest version + signature |
| `GET  /api/v1/governance/constitution/versions` | List all versions |
| `GET  /api/v1/governance/constitution/versions/{v}` | Fetch a specific version |
| `POST /api/v1/governance/constitution/amend` | Proposes an amendment, returns a JWS challenge |
| `POST /api/v1/governance/constitution/amend/{challenge_id}/sign` | User submits signed JWS; new version is ratified |
| `GET  /api/v1/governance/constitution/diff?from=6&to=7` | Structured diff |

**Consequences:**
- New core domain submodule: `domains/governance/constitution/` (service + router + verifier).
- Phase 10 (VSM hardening) gains a hard prerequisite: this submodule ships first.
- Magi UI gets a dedicated **Constitution tab** with a diff viewer and signing flow.
- `governance.service` exposes `enforce(policy_path, context)` consumed by decorators in `core/resilience` and by every plugin's rate-limit gates.
- Constitution amendments emit `governance.constitution.amended` on the event bus; Cetana resets daily counters, Magi reloads policy cache, Tektos re-checks queued jobs against the new rules.
- The JWS keypair is the **same** as the user JWT signing key — one identity, one signature primitive.
- An unsigned amendment is **rejected at the router**, not at the service layer. This invariant is tested explicitly.

### ADR-004 — Ephemeral Tektos sandboxes with bind-mounted worktree

**Decision:** Every Tektos job runs in an ephemeral Podman container created from a Quadlet template, with the per-job worktree bind-mounted from the existing `rigpa-worktrees.volume`.

**Quadlet template** (`infra/quadlet/tektos-job@.container`):

```ini
[Unit]
Description=Tektos job %i
After=rigpa.target

[Container]
Image=localhost/rigpa-tektos-runner:latest
ContainerName=tektos-job-%i
Volume=rigpa-worktrees.volume:/workspace/%i:Z
Environment=TEKTOS_JOB_ID=%i
Environment=RIGPA_API_URL=http://rigpa-backend:8000
Network=rigpa.network
# Hard limits — S3 governance enforces these from constitution
MemoryMax=4G
CPUQuota=200%
# No host network, no privileged, rootless
NoNewPrivileges=true
ReadOnly=true
ReadWritePaths=/workspace/%i /tmp
RemoveOnExit=true

[Service]
TimeoutStartSec=30
TimeoutStopSec=60
Restart=no

[Install]
WantedBy=default.target
```

**Job lifecycle:**

```
1. User → Cetana task created with executor="tektos"
2. Tektos plugin → creates worktree at $WORKTREES/<job_id>/ via `git worktree add`
3. Tektos → `systemctl --user start tektos-job@<job_id>.service`
4. Container runs the plan→patch→test loop, posts results to RIGPA_API_URL
5. On exit: container is auto-removed; worktree persists for inspection
6. After N days (constitution policy) → worktree is garbage-collected
```

**Consequences:**
- New image build: `infra/images/tektos-runner/Containerfile` — includes `git`, `gh`, `uv`, `pytest`, `ruff`, language toolchains, and the Tektos agent runtime.
- Phase 6 ships the Quadlet template + the image build + a `tektos.sandbox.runner` module on the host side that calls `systemctl --user`.
- Resource limits (`MemoryMax`, `CPUQuota`) are **rendered from the constitution** at quadlet-write time, not hard-coded. The `governance.service` writes a generated `tektos-job@.container.d/quota.conf` drop-in on every constitution amendment.
- Docker fallback path: the `quadlets-to-compose.py` codegen emits a `docker run --rm` equivalent with `--memory` / `--cpus` flags. Loses systemd journal integration but functionally equivalent.
- The sandbox **cannot** reach Postgres / Qdrant / Neo4j directly — only the backend HTTP API. Enforced by `Network=rigpa.network` plus an iptables rule in the network unit.
- The worktree volume already exists ([`infra/quadlet/rigpa-worktrees.volume`](https://github.com/rmholston420/Rigpa-v3/blob/main/infra/quadlet/rigpa-worktrees.volume)) — no new infra.

### ADR-005 — Monorepo with `plugins/` siblings

**Decision:** Rigpa-LMS is a single monorepo. Plugins live as sibling directories under `plugins/`. No plugin gets its own GitHub repo for the foreseeable future.

**Workspace layout (final):**

```
Rigpa-LMS/                            # renamed from Rigpa-v3
├── pyproject.toml                    # workspace root, uv workspaces enabled
├── Makefile                          # `make up`, `make test`, `make migrate`
├── compose.dev.yml                   # Podman + Docker compatible
├── compose.prod.yml                  # generated from quadlets
├── backend/                          # the kernel — package name `rigpa`
│   ├── pyproject.toml
│   ├── src/rigpa/
│   │   ├── core/                     # config, db, llm, events, plugins, resilience…
│   │   ├── domains/                  # auth, cetana, practice, memory, gutoe,
│   │   │                             # governance, agents, integrations,
│   │   │                             # dashboard, admin
│   │   ├── api/v1/router.py
│   │   ├── db/migrations/            # kernel migrations only
│   │   └── main.py
│   └── tests/
├── plugins/                          # sibling plugin packages
│   ├── knowsys/        pyproject.toml + src/rigpa_knowsys/ + migrations/
│   ├── gnosis/         pyproject.toml + src/rigpa_gnosis/
│   ├── magi/           pyproject.toml + src/rigpa_magi/
│   ├── tektos/         pyproject.toml + src/rigpa_tektos/
│   ├── biolink/        pyproject.toml + src/rigpa_biolink/   (Neurolink lives inside)
│   ├── healthlink/     pyproject.toml + src/rigpa_healthlink/
│   └── vlife/          pyproject.toml + src/rigpa_vlife/
├── frontend/                         # single React-TS shell
│   ├── package.json
│   └── src/
├── mcp_servers/                      # MCP entry points exported by plugins
├── infra/
│   ├── quadlet/                      # Podman production deploy
│   ├── images/                       # Containerfiles (tektos-runner, etc.)
│   └── postgres-init/
├── deploy/quadlets/                  # composed deployment quadlets
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PLUGIN_API.md
│   ├── INTEGRATION_CHECKLIST.md
│   ├── adr/                          # ← new: ADRs ratified here
│   │   ├── 0001-plugin-contract-protocol.md
│   │   ├── 0002-single-user-knowsys-vaults.md
│   │   ├── 0003-constitution-signed-yaml.md
│   │   ├── 0004-tektos-ephemeral-sandboxes.md
│   │   └── 0005-monorepo-plugins-siblings.md
│   └── VSM_MAP.md
├── scripts/                          # quadlets-to-compose.py, etc.
└── workers/                          # long-running background workers
```

**Workspace mechanics:**
- Use **uv workspaces**: the root `pyproject.toml` declares `[tool.uv.workspace] members = ["backend", "plugins/*"]`. One lock file, one virtualenv, all plugins editable-installed.
- Each plugin declares its entry point in its own `pyproject.toml`:
  ```toml
  [project.entry-points."rigpa.plugins"]
  knowsys = "rigpa_knowsys.plugin:KnowsysPlugin"
  ```
- Plugin migrations stay **inside the plugin**; the kernel discovers them via the `HasMigrations` Protocol at startup and runs `alembic upgrade head` against each plugin's migration tree (separate alembic versions tables per plugin to avoid collisions).
- CI runs `pytest` per workspace member in parallel; a single `pytest -q` at root runs everything.

**Consequences:**
- No `git submodule`, no cross-repo PRs, no version-pinning churn during the first year.
- Refactors that touch the kernel contract plus multiple plugins land as **one atomic PR** — this is the main reason for monorepo.
- The 6 source repos being archived (Gnosis-KB, Neurolink-v1, Rigpa-v2, MuseLink, rigpa-v0.1, MythOS, uia-research-agent) keep their git history readable but receive no new commits — Phase 0 marks them archived and locked.
- If a plugin ever needs to ship to PyPI independently (e.g. someone external wants `rigpa-biolink`), the per-plugin `pyproject.toml` already allows `uv build plugins/biolink` to produce a standalone wheel.
- The `frontend/` directory is a single React-TS app, **not** one app per plugin. Each plugin contributes a feature module via a documented frontend extension point (covered in Phase 9).

---

## 11 · Decision-driven Phase Adjustments

These small deltas to §7 follow directly from the five ADRs above:

| Phase | Addition / change |
|---|---|
| **Phase 0** | Add `docs/adr/0001..0005.md` capturing the ratified decisions verbatim. |
| **Phase 1** | Delete `plugins/base.py` ABC; install the Protocol from §4.4 + four optional Protocols (ADR-001). Rename `NeurolinkPlugin.health` → `health_check` (ADR-001). Add `pyproject.toml` workspace root + `uv` workspace config (ADR-005). |
| **Phase 2** | Strip all multi-tenant / namespace code from the Knowsys port; reinterpret `shared_vault` as a signed export envelope (ADR-002). Squash to one initial migration. |
| **Phase 6** | Ship `infra/quadlet/tektos-job@.container` template + `infra/images/tektos-runner/Containerfile` + a `tektos.sandbox.runner` module that calls `systemctl --user` (ADR-004). Wire `Network=rigpa.network` isolation. |
| **Phase 10** | First deliverable is `domains/governance/constitution/` with schema, router, JWS verifier, and Magi UI tab (ADR-003). This now **gates** the rest of Phase 10. |

---

## 12 · Bootstrap Checklist (Week 1, ADRs applied)

A concrete, ordered checklist you can hand to Tektos (or do by hand) the moment the rename lands:

1. **Repo rename**: Rigpa-v3 → Rigpa-LMS on GitHub.
2. **Archive** the 6 source repos (read-only, no deletion).
3. **Add `docs/adr/` directory** with the five ratified ADRs above.
4. **Root `pyproject.toml`** with `[tool.uv.workspace] members = ["backend", "plugins/*"]`.
5. **Rename** `backend/src/rigpa/domains/goals/` → `domains/cetana/`. Add empty `resources.py` and `budgets.py`.
6. **Delete** `backend/src/rigpa/plugins/base.py` (the ABC). **Replace** with `backend/src/rigpa/core/plugins.py` exporting the Protocol + four optional Protocols from §4.4.
7. **Refactor** `backend/src/rigpa/core/llm.py` into the `core/llm/` package with `gateway.py`, `vllm.py`, `ollama.py`.
8. **Add** `infra/quadlet/vllm.container`.
9. **Add** `scripts/quadlets-to-compose.py` and generate `compose.prod.yml`.
10. **Bump** the existing `plugins/neurolink/` plugin: rename `health` → `health_check`; rename package to `rigpa_biolink` and move the neurolink content one level deeper under `plugins/biolink/src/rigpa_biolink/neurolink/`.
11. **Smoke-test** `make up` under both `RUNTIME=podman` and `RUNTIME=docker`.
12. **Green CI** on the renamed kernel — this is the gate that opens Phase 2.

---

## 13 · Pre-Build Gap Review

A full re-read of §1–§12 against the current state of [Rigpa-v3](https://github.com/rmholston420/Rigpa-v3) (especially [`core/auth/jwt.py`](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/core/auth/jwt.py) and [`db/models.py`](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/db/models.py)) surfaced the following gaps. Items in **Critical** must be resolved before Phase 1 ships; **Important** items should land alongside the phase that first consumes them; **Nice-to-have** items can defer past Phase 6.

### 13.1 Critical gaps (block or destabilize Phase 1–2)

**G-01 · ADR-003 conflates JWT auth key with constitution JWS signing key.** ADR-003 says *"The JWS keypair is the same as the user JWT signing key — one identity, one signature primitive."* But [`core/auth/jwt.py`](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/core/auth/jwt.py) defaults to HS256 (symmetric secret), which is **not a keypair** — a constitution signed under HS256 can be forged by anyone who can read the backend secret. Resolved by **ADR-006** below: constitution uses a separate EdDSA keypair the user holds; JWT may stay HS256 for session tokens.

**G-02 · Central SQLAlchemy model registry is incomplete.** [`db/models.py`](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/db/models.py) only registers `User`, `Goal`, `GoalStep`. Every other domain (practice, memory, agents, magi, governance, gutoe) and every plugin's models must be importable into the shared `Base.metadata` for FK resolution and Alembic autogenerate to work. Phase 1 must add a `register_models()` convention that every domain/plugin implements, called by the kernel at startup.

**G-03 · Per-plugin Alembic with cross-plugin FKs is unsound.** §8 convention 5 gives each plugin its own `alembic_version` table. That is correct for *within-plugin* tables. The moment a Cetana `goal` FKs a Tektos `job`, two independent migration histories must be ordered against each other — Alembic has no native support for this. Resolved by **ADR-007**: cross-plugin FKs are forbidden; plugins reference each other only by logical IDs and events.

**G-04 · Event bus is in-process only.** [`core/events/bus.py`](https://github.com/rmholston420/Rigpa-v3/blob/main/backend/src/rigpa/core/events/bus.py) loses every event on process restart. A missed `governance.constitution.amended` leaves stale quota caches in every plugin; a missed `gnosis.report.completed` means a research result never lands in Knowsys. Resolved by **ADR-008**: Postgres `events_outbox` table + Redis Streams for at-least-once delivery; in-process fan-out becomes a cache only.

### 13.2 Important improvements (avoid pain in Phase 3–6)

**G-05 · Plugin dependency declaration is missing.** §4.4's Protocol has no `requires` field, yet §5.7 declares "Healthlink declares Biolink as a hard dependency." Without a formal field, load ordering is alphabetic by accident. Resolved by **ADR-009**: add `requires: tuple[str, ...]` and `provides: tuple[str, ...]` to the base Protocol; loader does topological sort.

**G-06 · Frontend extension point is named but never specified.** ADR-005 promises "a documented frontend extension point (covered in Phase 9)" but Phase 9 just lists tabs. Resolved by **ADR-010**: route registration `{ path, lazy, label, icon }`, design-token contract (CSS variables shared across plugin chunks), state isolation (Zustand slice namespace per plugin), and a generated TypeScript SDK from `openapi.json`.

**G-07 · MCP server authentication is undefined.** §6.4 exposes 6 MCP servers but never says how Claude Desktop or Cursor authenticate. Resolved by **ADR-011**: localhost-only binding + per-client bearer tokens minted by `domains/governance`; no public binding without an explicit constitution clause.

**G-08 · Testing taxonomy and CI matrix are not codified.** The plan never states the unit/integration/e2e split, coverage targets, mock fixtures for LLM/Qdrant/Neo4j/BLE, or per-plugin CI matrix. Generalize the Neurolink `MockAdapter` pattern (§8 conv. 4): every plugin ships a `mocks/` module mirroring its hardware and external surface. CI: `pytest backend` plus `pytest plugins/<name>` per plugin in parallel, plus one end-to-end `pytest -q` job with the full graph wired.

**G-09 · Observability convention is absent.** Rigpa-v0.1 used Langfuse; the plan inherits nothing. Resolved by **ADR-013**: `structlog` JSON output with mandatory keys (`plugin`, `request_id`, `user_id`, `trace_id`), Prometheus `/metrics` per plugin, OpenTelemetry traces with the LLM gateway as a first-class span.

**G-10 · Secrets management is not addressed.** Plaid tokens, GitHub PATs, Oura keys, EdDSA private keys, optional vLLM API keys — the plan says "never read `os.environ`" but never specifies where secrets actually live. Resolved by **ADR-012**: age-encrypted `infra/secrets/secrets.age` decrypted at startup into a Pydantic `SecretSettings` object.

**G-11 · Backup/restore is unmentioned.** A sovereign LMS that cannot atomically snapshot Postgres + Qdrant + Neo4j + LanceDB + constitution + Tektos worktrees is fragile. Resolved by **ADR-014**: `make backup` produces a single timestamped tarball; `make restore` reverses it; each plugin implements a `backup()` / `restore()` hook.

**G-12 · Rollback and feature-flag story.** §8 convention 5 mentions feature flags exist in `domains/governance` but Phase 7–10 never use them. Each plugin should ship behind `RIGPA_PLUGIN_<NAME>_ENABLED=false` by default until promoted, with runtime flags exposed by the governance domain for staged rollouts.

**G-13 · Canonical schemas are not defined.** The plan references `EventEnvelope`, `Note`, `Goal`, `VLifePersona`, `MagiCouncillor` but no schema bodies. Add `docs/schemas/` with Pydantic models or JSON Schema for each; every plugin spec links to them.

**G-14 · GUTOE concept ID scheme is undefined.** §5.9 says "Knowsys uses GUTOE for canonical concept IDs" but never specifies the format. Resolved by **ADR-015**: `urn:gutoe:<namespace>:<slug>.v<n>` resolves to a YAML file under `domains/gutoe/concepts/`. This becomes the foreign-key surface across Knowsys ↔ Gnosis ↔ Magi tagging.

### 13.3 Nice-to-have (defer past Phase 6)

**G-15 · Performance budgets.** Only `health_check < 500 ms` is stated. Add: Magi chat first-token p50 < 800 ms / p99 < 3 s; Biolink EEG frame end-to-end latency < 50 ms (real-time biofeedback constraint inherited from Neurolink-v1); Gnosis report p99 < 5 min; Tektos job startup < 10 s.

**G-16 · Security threat model.** No mention of CSRF on the React shell, file-upload validation for Knowsys ingestion, prompt-injection isolation between Magi councillors, or plugin malicious-code containment (entry points run with full kernel privileges). Write a one-page `docs/SECURITY.md` covering these for Phase 1.

**G-17 · Hardware lifecycle.** Biolink owns BLE devices but the plan never specifies behavior when Muse disconnects mid-session, drops frames, or is paired by another OS process. Lift Neurolink-v1's existing reconnect logic into the canonical Biolink contract.

**G-18 · Plugin SemVer + kernel compatibility.** Plugins have `version: str` but no compatibility policy. Adopt: each plugin declares `kernel_compat: ">=0.3,<0.4"`; loader rejects incompatible plugins at startup.

**G-19 · License and open-source posture.** Not mentioned anywhere. Pick Apache-2.0 or AGPL-3.0 before any code is migrated to clarify whether external contributors may submit plugins.

**G-20 · uv workspace + Alembic ergonomics.** Each plugin needs its own `alembic.ini` and `env.py` pointing at the workspace-shared `DATABASE_URL`. Ship a templated `plugins/_template/` directory in Phase 1 that any new plugin copies from.

**G-21 · Phase dependency graph is slightly oversold.** §7 says "no phase requires earlier ones" — but Phase 4 (Gnosis) needs Phase 2 (Knowsys) as its event sink, Phase 6 (Tektos) needs Phase 1 (LLM gateway, Cetana rename) and Phase 5 (Magi for plan critique) for end-to-end utility, and Phase 10 (constitution) is needed by Phase 6 since quotas render from it. Add an explicit Mermaid dependency graph in `docs/PHASES.md`.

---

## 14 · Additional Decisions (ADR-006 through ADR-015)

ADRs 006–008 are **Phase 1 blockers** — they change deliverables 4–7 of the §12 bootstrap checklist. ADRs 009–010 must be ratified before Phase 2 (Knowsys is the first plugin to consume them). The rest can be drafted alongside their first consuming phase but are recorded here for completeness.

### ADR-006 — Constitution signing key separate from JWT auth key

**Decision:** The S5 user constitution is signed by an **EdDSA (Ed25519) keypair the user holds**, not by the backend's JWT signing key. The JWT subsystem may continue to use HS256 for session tokens; constitution signatures use detached JWS over the canonical YAML serialization, verified against the user's published Ed25519 public key.

**Consequences:**
- Supersedes the final bullet of ADR-003 ("The JWS keypair is the **same** as the user JWT signing key"). That bullet is hereby retracted.
- New module: `backend/src/rigpa/domains/governance/constitution/signing.py` — handles canonical YAML serialization, JWS detached signature creation/verification.
- Key material lives under `infra/secrets/constitution.ed25519.age` (see ADR-012). The public key is checked into the repo at `domains/governance/constitution/pubkey.pem`.
- An unsigned amendment is rejected at the router (ADR-003 invariant preserved). A mismatched-signature amendment is rejected at the verifier.
- Constitution signatures survive backend-secret rotation and remain valid across restores.
- Phase 1 deliverable: add the signing module and the public key file; Phase 10 wires the amend flow.

### ADR-007 — No cross-plugin foreign keys

**Decision:** Plugins reference each other only by **logical IDs carried in events** and read via API calls. Cross-plugin foreign keys at the database level are forbidden. Each plugin's tables FK only to other tables within the same plugin (plus the kernel's `users` table, which is universal).

**Consequences:**
- Example: Cetana's `goal.executor_job_id` is a `str`, not a FK to `tektos.job.id`. Validity is best-effort; orphaned references are reconciled by the governance audit job.
- Per-plugin Alembic remains correct — no cross-history ordering is needed.
- Cross-plugin queries go through the kernel event bus (ADR-008) or through HTTP calls to the other plugin's router.
- Add a CI lint rule: any FK in `plugins/<a>/migrations/` that names a table outside `<a>` (other than `users`) fails the build.
- Reinforces §8 convention 6 ("events are the only cross-plugin coupling").

### ADR-008 — Durable event bus (outbox + Redis Streams)

**Decision:** Replace the in-process `core/events/bus.py` with a two-layer design: an in-process fan-out cache for low-latency intra-request dispatch, backed by a **Postgres `events_outbox` table + Redis Streams** for at-least-once delivery and replay. Subscribers track per-stream cursors in Postgres.

**Consequences:**
- New table `events_outbox(id, stream, payload jsonb, created_at, dispatched_at)` — migration owned by the kernel.
- New table `event_subscriptions(subscriber, stream, last_seen_id)` — kernel-owned.
- Publishers write to `events_outbox` inside the same DB transaction as their domain write (transactional outbox pattern); a relay worker pumps outbox → Redis Streams; subscribers consume from Redis with idempotency keys.
- All published events carry an `event_id` (uuid7), `occurred_at`, `producer_plugin`, `schema_version` envelope.
- Phase 1 deliverable: ship the outbox table, the relay worker, and a `KernelEventBus` adapter that preserves the existing `publish()` / `subscribe()` API so plugins don't need to change.
- Redis container already exists in §6.3.
- The `EventEnvelope` schema lands in `docs/schemas/event_envelope.json` (closes G-13 for events).

### ADR-009 — Plugin dependency and capability declarations

**Decision:** Extend the base `RigpaPlugin` Protocol with three new fields:

```python
@runtime_checkable
class RigpaPlugin(Protocol):
    name: str
    version: str
    requires: tuple[str, ...]            # other plugin names that must load first
    provides: tuple[str, ...]            # capability tags this plugin offers
    kernel_compat: str                   # PEP 440 spec, e.g. ">=0.3,<0.4"
    async def startup(self, app: FastAPI) -> None: ...
    async def shutdown(self) -> None: ...
    async def health_check(self) -> dict: ...
```

**Consequences:**
- The loader performs a topological sort by `requires` before invoking `startup()`. Cycles fail loudly.
- Healthlink declares `requires = ("biolink",)`; Gnosis declares `provides = ("research",)`; Knowsys declares `provides = ("notes", "vector_search")`.
- `kernel_compat` is checked against the running kernel version at load time; incompatible plugins are skipped with a clear error.
- Updates §4.4's Protocol definition; ADR-001's runtime-checkable model is preserved.
- Folds G-18 (SemVer) and G-05 (dependency declaration) together.

### ADR-010 — Frontend extension contract

**Decision:** Each plugin contributes to the React-TS shell via a **documented extension contract**:

```ts
export interface RigpaFrontendPlugin {
  name: string;                       // matches backend plugin name
  routes: Array<{
    path: string;                     // e.g. "/knowsys/notes/:id"
    label: string;                    // tab/menu label
    icon: string;                     // lucide-react icon name
    lazy: () => Promise<{ default: React.ComponentType }>;
  }>;
  stateNamespace: string;             // zustand slice key, must equal plugin name
  designTokens?: Record<string, string>; // optional CSS variable overrides
}
```

**Consequences:**
- One TypeScript SDK is generated from `openapi.json` at build time; all plugin UIs consume it (no hand-rolled API clients).
- Design tokens live in `frontend/src/design/tokens.css` as CSS variables; plugins may override within their own route subtree only.
- State isolation: each plugin gets one Zustand slice keyed by `stateNamespace`; cross-plugin state access goes through documented selectors only.
- Lazy chunks: every plugin route is code-split so disabling a plugin removes its bundle.
- Phase 9 deliverable: ship the shell + extension loader + generated SDK pipeline; Phase 2 (Knowsys) is the first consumer.

### ADR-011 — MCP server authentication and binding

**Decision:** All MCP servers exposed by Rigpa-LMS plugins bind to **`127.0.0.1` only** by default and require a **per-client bearer token** minted by `domains/governance`. Public binding requires an explicit constitution clause (`policies.s3_control.mcp_public_binding: allowed`).

**Consequences:**
- New endpoint: `POST /api/v1/governance/mcp/tokens` — mints a token bound to a client name and a capability subset.
- Token format: opaque random 256-bit string, stored hashed in Postgres; carried by MCP clients in an `Authorization: Bearer …` header (MCP supports custom headers).
- Revocation: `DELETE /api/v1/governance/mcp/tokens/{id}` invalidates immediately.
- Magi UI gets an MCP tokens panel (list, mint, revoke).
- The `eeg_mcp` server scaffolding in `mcp_servers/` is updated to read tokens from the governance service at startup.
- Phase 1 deliverable: ship the token service + middleware; per-plugin MCP servers consume it as they ship in Phases 2, 3, 4, 6.

### ADR-012 — Secrets stored as age-encrypted file

**Decision:** All secrets — EdDSA constitution key, OAuth tokens, third-party API keys, MCP token signing salt, JWT secret — live in a single **age-encrypted file** at `infra/secrets/secrets.age`. The file is decrypted at backend startup into a Pydantic `SecretSettings` object held in memory only.

**Consequences:**
- New module: `backend/src/rigpa/core/secrets.py` — wraps `pyrage` decryption + Pydantic parsing.
- The user's age identity (e.g. `~/.config/rigpa/identity.txt`) is referenced via `RIGPA_AGE_IDENTITY_PATH` — the only env var the secrets layer reads.
- `secrets.age` is committed to the repo (it is encrypted); identities are never committed.
- Rotation: re-encrypt with `age -e -i identity.txt -o secrets.age secrets.yaml`; restart backend.
- Backups (ADR-014) include `secrets.age` automatically.
- §8 convention 2 ("never read `os.environ` directly") is preserved — secrets flow through `SecretSettings`, not env vars.
- Phase 1 deliverable: ship the secrets module + an initial `secrets.age` containing only the JWT secret and the EdDSA constitution key.

### ADR-013 — Observability stack

**Decision:** Adopt three pillars uniformly across kernel and plugins:
1. **Structured logging** via `structlog` with JSON output. Mandatory keys on every log line: `plugin`, `request_id`, `user_id`, `trace_id`, `event` (the log event name).
2. **Metrics** via `prometheus-client`. Each plugin exposes `/api/v1/<plugin>/metrics`; the kernel aggregates at `/metrics`.
3. **Tracing** via OpenTelemetry. The LLM gateway, event bus publish/consume, plugin `startup`/`shutdown`, and every router handler are first-class spans. Default exporter: OTLP to a local container; configurable.

**Consequences:**
- New module: `backend/src/rigpa/core/observability/` — sets up `structlog`, Prometheus registry, OTel provider.
- Every plugin's `startup()` registers its own metrics; the kernel's resilience decorators emit standard metrics (circuit breaker state, retry count, timeouts).
- A new Quadlet unit `infra/quadlet/otel-collector.container` ships the local collector; optional, runs by default.
- Magi councillor latencies, Gnosis pipeline node durations, Biolink frame-processing histograms become visible end-to-end.
- Phase 1 deliverable: the observability core module + structlog config + a sample dashboard JSON for Grafana under `infra/dashboards/`.

### ADR-014 — Atomic backup and restore

**Decision:** Ship `make backup` and `make restore` Makefile targets that snapshot **all persistent state** (Postgres dumps, Qdrant snapshots, Neo4j dumps, LanceDB volume, Tektos worktrees, constitution tree, `secrets.age`) into a single timestamped tarball under `backups/rigpa-lms-YYYYMMDD-HHMMSS.tar.zst`.

**Consequences:**
- Each plugin implements an optional `BackupHook` Protocol (`async def backup(self, dest: Path) -> None` / `restore`).
- The kernel orchestrates: pauses event-bus relay → flushes outbox → fans out to plugin hooks → snapshots stores → resumes.
- Restore is the reverse and includes Alembic version checks per plugin (`alembic current` must match the manifest).
- A `backup-manifest.json` at the tarball root records plugin versions, kernel version, schema versions of all events, and `secrets.age` checksum.
- Doubles as the GDPR-style "export everything I own" path.
- Phase 1 deliverable: ship `make backup` for Postgres only; later phases extend per-store as they come online.

### ADR-015 — GUTOE concept URN scheme

**Decision:** Every canonical concept managed by GUTOE is identified by a URN of the form:

```
urn:gutoe:<namespace>:<slug>.v<n>
```

where `<namespace>` is dotted (e.g. `ethics.nonharm`, `epistemics.citations`, `practice.shamatha`), `<slug>` is kebab-case, and `<n>` is a monotonically increasing integer. Each URN dereferences to a YAML file at `domains/gutoe/concepts/<namespace>/<slug>.v<n>.yaml`.

**Consequences:**
- Knowsys note tags, Magi response annotations, Gnosis report concept extractions, Cetana goal templates, and constitution `gutoe_axiom_refs` (ADR-003) all use this URN format.
- New module: `domains/gutoe/concepts/__init__.py` — URN parser/resolver, caches the YAML tree at startup.
- Versioning: a concept's `v2` may supersede `v1` but `v1` files are never deleted; consumers may pin to a version or follow latest via `urn:gutoe:<namespace>:<slug>` (no `.v` suffix = latest).
- Constitution amendments that cite a `vN` concept pin to that version permanently (audit trail preserved).
- Phase 1 deliverable: the URN parser + resolver + a starter set of 10–20 axioms migrated from rigpa-v0.1's `axioms/`.

---

## 15 · Updated Phase 1 Bootstrap Checklist (post-gap-review)

The original §12 checklist is preserved. These items extend it to absorb the new ADRs:

13. **Add `register_models()` convention** in every domain `__init__.py`; kernel imports them at startup so `Base.metadata` is complete before Alembic runs (G-02).
14. **Add the `events_outbox` table** + relay worker + `KernelEventBus` adapter (ADR-008). Existing `core/events/bus.py` API is preserved.
15. **Extend the `RigpaPlugin` Protocol** with `requires`, `provides`, `kernel_compat` (ADR-009). Add topological-sort loader.
16. **Add `core/secrets.py`** + initial `infra/secrets/secrets.age` with JWT secret and EdDSA constitution key (ADR-012, ADR-006).
17. **Add `core/observability/`** with structlog + Prometheus + OTel scaffolding (ADR-013).
18. **Add `domains/governance/mcp_tokens/`** service + middleware (ADR-011) so later MCP servers have something to call.
19. **Add `domains/gutoe/concepts/` URN parser** + 10–20 starter axioms (ADR-015).
20. **Add `make backup` Makefile target** covering Postgres at minimum (ADR-014).
21. **Add `docs/SECURITY.md`** one-pager covering CSRF, file uploads, prompt injection, plugin containment (G-16).
22. **Add `docs/schemas/event_envelope.json`** + `docs/schemas/note.json` + `docs/schemas/goal.json` (G-13).
23. **Add CI lint** rejecting cross-plugin FKs in migrations (ADR-007).
24. **Pick a license** (Apache-2.0 recommended) and add `LICENSE` (G-19).

Deliverables 13–17 are **hard blockers** for Phase 2. Deliverables 18–24 may land in parallel with Phase 2.

---

## 16 · Research Validation (2026 Best Practices)

A global validation pass against 2025–2026 primary sources (see `/home/user/workspace/research/Rigpa-LMS-best-practices-2026.md` for the full 388-line report with 50+ inline citations) confirmed most of v1.2's architecture and surfaced ten changes worth ratifying before build. The user's open-question answers (2026-06-29) are: keep Qdrant; use KuzuDB with a Neo4j fallback; ship Cedar policy in v1.3.

### 16.1 Decisions confirmed unchanged

These choices held up under research:

- **ADR-001 / ADR-009** — runtime-checkable Protocol + entry-point loader. Defensible; `pluggy` is additive (cross-cutting hook dispatch) but not a replacement ([Eli Bendersky, 2026](https://eli.thegreenplace.net/2026/plugins-case-study-pluggy/)).
- **ADR-002** — single-user posture, unchanged.
- **ADR-004** — Quadlet + rootless Podman + ephemeral Tektos sandboxes. Firecracker offers stronger isolation but requires KVM as a hard host dependency; for single-user threat model, rootless Podman with `--network=none` and CDI GPU passthrough is the pragmatic optimum ([Zylos sandbox isolation 2026](https://zylos.ai/research/2026-05-03-sandbox-isolation-patterns-ai-agents)).
- **ADR-005** — uv workspaces monorepo. Confirmed production-ready ([Talk Python ep. 540, 2026](https://talkpython.fm/episodes/show/540/modern-python-monorepo-with-uv-and-prek)).
- **ADR-007** — no cross-plugin FKs. Unchanged.
- **ADR-012** — `age`-encrypted secrets file. Correct starting point; SOPS+age is the upgrade path if per-plugin structured secrets emerge ([Hey! Linux, Feb 2026](https://blog.heylinux.com/en/2026/02/using-sops-age-to-encrypt-files/)).
- **ADR-014** — atomic backup tarball. Unchanged.
- **ADR-015** — GUTOE URN scheme. Unchanged.
- **VSM framing** — well-supported in 2025–2026 agentic-systems literature ([Hilbert, Feb 2026](https://www.agent.nhilbert.de/posts/six-projects-one-architecture.html); [Gorelkin, Nov 2025](https://medium.com/@magorelkin/stafford-beers-viable-system-model-for-building-enterprise-agentic-systems-81982d6f59c0)). Not cargo-culted.
- **LightRAG for Knowsys** — stays. HippoRAG-2 outperforms on multi-hop benchmarks but has weaker ecosystem support; LightRAG is the right balance for local-first ([arXiv 2506.05690, June 2026](https://arxiv.org/html/2506.05690v3); [LightRAG EMNLP 2025](https://aclanthology.org/2025.findings-emnlp.568.pdf)).
- **LangGraph for Gnosis** — stays. Purpose-built for planner→subagent→reflection→synthesis pipelines ([ZenML alternatives analysis 2026](https://www.zenml.io/blog/langgraph-alternatives)).
- **Hand-rolled council for Magi** — stays. Falsifier-driven decision pattern is well-grounded ([Hexisteme notes](https://hexisteme.github.io/notes/falsifier-driven-ai.html)); adopting AutoGen/LangGraph solely for council isn't worth the dependency cost.
- **Qdrant retained** — user decision, pending realistic vector-corpus size growth beyond pgvector's <10M sweet spot.

### 16.2 Decisions amended or added

Ten changes ratified into the plan as ADRs 016–023 (new) and amendments to 006/008/011/013 (existing). See §17 for full ADR text.

---

## 17 · Additional Decisions (ADR-016 through ADR-023, plus amendments)

ADRs 016, 017, 018, and the amendments to 006, 008, 011 are **Phase 1 / Phase 2 blockers** — they change substrate choices that ripple through every later phase. ADR-013 amendment and ADRs 019–023 may land alongside their first consuming phase.

### ADR-006a — Constitution canonical payload is JCS JSON (amends ADR-006)

**Decision:** YAML remains the human-editable source for the constitution, but the **signed payload is canonical JSON per RFC 8785 (JCS)**, not YAML. A `rigpa-constitution canonicalize` CLI command serializes the YAML to JCS JSON; the detached Ed25519 JWS signature covers that canonical JSON. All three artifacts (`vNNNN.yaml`, `vNNNN.json`, `vNNNN.sig`) live together in `domains/governance/constitution/versions/`.

**Rationale:** There is no stable YAML canonicalization standard. PyYAML, ruamel.yaml, and strictyaml produce different byte sequences for semantically identical structures, which would break signature verification across library versions. JCS (RFC 8785) is the canonical-JSON standard, supported by the Python `jcs` library, and is the basis of [the IETF JWS/CT draft](https://www.ietf.org/archive/id/draft-jordan-jws-ct-02.html).

**Consequences:**
- New CLI: `rigpa-constitution canonicalize <vNNNN.yaml> -> <vNNNN.json>`.
- New CLI: `rigpa-constitution sign <vNNNN.json> -> <vNNNN.sig>` using the Ed25519 key from ADR-006.
- New CLI: `rigpa-constitution verify <vNNNN.json> <vNNNN.sig>`.
- The amend-flow router serializes the proposed YAML to JCS JSON server-side and returns the JCS JSON as the challenge to be signed (not the YAML).
- All three files (`yaml`, `json`, `sig`) are tracked in git together; the YAML is the source of truth for human edits, the JSON is the source of truth for signatures.
- Add `jcs` to backend dependencies.

### ADR-008a — Valkey replaces Redis throughout the substrate (amends ADR-008)

**Decision:** All references to `redis` in the substrate are replaced with **Valkey** (Linux Foundation fork). Container images change from `redis` to `valkey/valkey`; settings prefix becomes `RIGPA_VALKEY_*`. The transactional outbox pattern (Postgres `events_outbox` → Streams) is unchanged; the Streams API is identical.

**Rationale:** Redis's March 2024 SSPL relicensing is non-OSI-compliant. Valkey is already the production default on AWS ElastiCache Serverless, GCP Memorystore, and Akamai, with full Redis API/protocol compatibility ([PkgPulse 2026](https://www.pkgpulse.com/guides/valkey-vs-keydb-vs-dragonfly-redis-alternatives-2026); [Dev.to, 2026](https://dev.to/synsun/redis-vs-valkey-in-2026-what-the-license-fork-actually-changed-1kni)). For a sovereign open-source project, keeping a non-OSI dependency is a values mismatch. Zero migration cost since no code has been written yet.

**Consequences:**
- New Quadlet unit: `infra/quadlet/valkey.container` (replaces `redis.container`).
- `compose.dev.yml` and `compose.prod.yml` use `valkey/valkey:8.0` image.
- Python client stays `redis-py` (works against Valkey unchanged), or migrates to `valkey-py` once it reaches feature parity. Recommend `redis-py` initially for ecosystem breadth.
- All settings keys: `RIGPA_REDIS_*` → `RIGPA_VALKEY_*`.
- Update §6.3 persistence table and the Layer-2 substrate diagram.

### ADR-011a — MCP servers use OAuth 2.0 Resource Server JWTs; add aggregating proxy (amends ADR-011)

**Decision:** MCP server bearer tokens become **OAuth 2.0 JWTs per RFC 9728 (Resource Server) and RFC 8707 (Resource Indicators)**, minted by `domains/governance/mcp_tokens/` with `aud` and `scope` claims. Additionally, the kernel exposes a single **aggregating MCP proxy** at `127.0.0.1:<port>/mcp` that routes tool calls to the correct per-plugin MCP server, so external clients (Claude Desktop, Cursor, Perplexity Computer) configure one connection instead of six.

**Rationale:** The [June 2025 MCP spec update](https://auth0.com/blog/mcp-specs-update-all-about-auth/) formally classifies MCP servers as OAuth 2.0 Resource Servers. The [2026 security statistics report](https://www.practical-devsecops.com/mcp-security-statistics-2026-report/) shows 30–82% of public MCP servers carry exploitable flaws and only 8.5% use OAuth, with multiple 2025–2026 RCE CVEs from prompt-injection via MCP tool calls ([Agent Mode AI, May 2026](https://agentmodeai.com/prompt-injection-rce-threshold-semantic-kernel-mcp-cves/)). The aggregator pattern is established by [lastmile-ai/mcp-agent](https://github.com/lastmile-ai/mcp-agent).

**Consequences:**
- `POST /api/v1/governance/mcp/tokens` mints a JWT with `iss`, `sub`, `aud` (target plugin's MCP server identifier), `scope` (tool subset), `iat`, and short `exp` (1 hour default).
- Each plugin's MCP server validates `aud` matches its own identifier and `scope` includes the requested tool.
- Token revocation list stored in Postgres; checked on every request (cache 60s).
- New module: `backend/src/rigpa/mcp_proxy/` — listens on a single port, exposes a unified MCP surface, dispatches to per-plugin servers over Unix sockets.
- Transport: **stdio** for in-process/local agent use (Magi, Gnosis calling Knowsys); **HTTP-Streamable** for the aggregator proxy and any external clients ([Apigene 2026](https://apigene.ai/blog/mcp-sse-vs-stdio)).
- **All MCP tool handlers must validate input schemas server-side** and treat every tool argument as untrusted — explicit countermeasure against the 2025–2026 prompt-injection CVE class.
- Public binding (binding outside `127.0.0.1`) requires an explicit constitution policy clause `policies.s3_control.mcp_public_binding: allowed` (already in ADR-011); now enforced via Cedar (ADR-021).

### ADR-013a — OTLP-push to Grafana LGTM all-in-one (amends ADR-013)

**Decision:** Replace the per-plugin Prometheus `/metrics` scrape requirement with **OTLP-push to a Grafana LGTM (Loki/Grafana/Tempo/Mimir) all-in-one container**. The plugin Protocol no longer requires a `/metrics` endpoint; instead the kernel injects an `OTelMeterProvider` and `OTelTracerProvider` into each plugin's `startup()`, and structlog logs are bridged to OTel logs.

**Rationale:** For a single-user local-first app, running separate Prometheus, Loki, and Tempo instances is heavyweight. The [Grafana LGTM all-in-one container](https://github.com/grafana/docker-otel-lgtm) bundles the full stack as a single image, OTel SDK overhead is <3% CPU ([Elastic EDOT benchmark](https://www.elastic.co/docs/reference/opentelemetry/edot-sdks/python/overhead)), and OTLP-push eliminates the scrape coordination problem across multiple plugin processes.

**Consequences:**
- New Quadlet unit: `infra/quadlet/grafana-lgtm.container` (replaces any standalone Prometheus / Loki / Tempo / Mimir units).
- `core/observability/` configures one `OTLPMetricExporter`, one `OTLPSpanExporter`, and one OTel log handler, all pointing at the local LGTM endpoint (default `localhost:4317`).
- structlog stays as the logging library; configure the OTel log bridge so structlog events flow into Loki via OTLP.
- The Prometheus client library is removed from kernel dependencies; if a plugin really wants a Prometheus endpoint (for an external scraper), it ships its own optional `HasMetricsEndpoint` Protocol implementation.
- **Langfuse stays as the LLM-specific tracing tool** (already used in rigpa-v0.1, deep LangChain/LangGraph integration). Langfuse and Tempo coexist: Langfuse for prompt-level observability, Tempo for kernel-level OTel traces. Add `core/observability/langfuse.py` to emit GenAI semantic-convention spans into both.

### ADR-016 — LLM gateway priority: SGLang primary, vLLM secondary, Ollama tertiary

**Decision:** The LLM gateway dispatches to **SGLang first**, falls back to vLLM, then to Ollama. The Protocol from §6.1 is unchanged; only the priority order in `core/llm/gateway.py` changes. A `workload_hint` parameter (`"interactive"`, `"batch"`, `"embedding"`) lets the gateway prefer vLLM for `"batch"` workloads with unique prompts.

**Rationale:** SGLang's RadixAttention cache reuse delivers a [29% throughput edge over vLLM on H100s](https://particula.tech/blog/sglang-vs-vllm-inference-engine-comparison) and [up to 6.4× gains on prefix-heavy workloads](https://www.spheron.network/blog/vllm-vs-tensorrt-llm-vs-sglang-benchmarks/). Rigpa-LMS's workload mix — Magi multi-turn council, Gnosis multi-hop RAG, Knowsys embedding/search — is dominated by prefix-heavy patterns. SGLang exposes the same OpenAI-compatible API as vLLM, so the gateway abstraction needs no contract change. Ollama remains the graceful-degradation tier ([OpenAI compatibility confirmed](https://docs.ollama.com/api/openai-compatibility)). TGI was [deprecated by Hugging Face for new deployments in December 2025](https://techsy.io/en/blog/vllm-vs-sglang) and is not a path forward.

**Consequences:**
- New module: `core/llm/sglang.py` — `LLMClient` implementation.
- New Quadlet unit: `infra/quadlet/sglang.container` — GPU-attached, primary. vLLM Quadlet stays as secondary.
- `core/llm/gateway.py` priority order: `[sglang, vllm, ollama]`.
- Add `workload_hint: Literal["interactive", "batch", "embedding"]` to `LLMGateway.chat()` and `.generate()`; default `"interactive"`.
- Add a `force_engine` override for the rare case where a specific engine is required (e.g., a model only loaded in one engine).
- Settings: `RIGPA_SGLANG_*` (URL, default model, timeouts) added alongside existing `RIGPA_VLLM_*` and `RIGPA_OLLAMA_*`.
- **Open caveat:** SGLang's model support matrix is smaller than vLLM's for encoder-decoder and sparse MoE models. The gateway's `is_healthy()` + per-model registry in `domains/agents/` must skip SGLang when a model isn't loaded there and fall through to vLLM.

### ADR-017 — KuzuDB (Vela fork) replaces Neo4j as primary graph store; Neo4j fallback

**Decision:** The primary graph store for GUTOE concepts and the Knowsys link graph becomes **embedded KuzuDB via the [`Vela-Engineering/kuzu` fork](https://github.com/Vela-Engineering/kuzu)**. Neo4j Community is retained as a **fallback adapter** behind the same graph Protocol, selectable via `RIGPA_GRAPH_BACKEND=kuzu|neo4j` (default `kuzu`).

**Rationale:** [KuzuDB outperforms Neo4j by 374× on 2nd-degree path queries](https://vela.partners/blog/kuzudb-ai-agent-memory-graph-database) and runs fully in-process — no server, no port, no auth, no 50GB Community Edition cap. The original `kuzudb/kuzu` repo was archived October 2025; the `Vela-Engineering/kuzu` fork is actively maintained with concurrent-write support for multi-agent scenarios. For a single-user system the embedded model is a strict improvement. Keeping Neo4j as a fallback hedges against the fork's longer-term maintenance risk (Open Question #2 in §13).

**Consequences:**
- New module: `core/graph/__init__.py` defining a `GraphClient` Protocol with `query_cypher(...)`, `add_node(...)`, `add_edge(...)`, `traverse(...)`.
- New module: `core/graph/kuzu.py` — primary implementation against the Vela fork.
- New module: `core/graph/neo4j.py` — fallback adapter, kept for plug-in compatibility.
- KuzuDB persists to a single directory; included in `make backup` tarball as `infra/data/kuzu/`.
- Remove `infra/quadlet/neo4j.container` from default deployment; keep as `infra/quadlet/neo4j.container.optional` for users who select the Neo4j backend.
- Update §6.3 persistence table.
- **Migration path if upstream maintenance resumes:** the kuzu Python API is stable across the fork; switching from Vela fork to upstream is a `pyproject.toml` dependency change.
- Add `kuzu` (Vela fork) to backend dependencies; mark `neo4j` driver as optional.

### ADR-018 — FSRS replaces SM-2 as the spaced-repetition algorithm in Knowsys

**Decision:** Knowsys's spaced-repetition scheduling uses **FSRS (Free Spaced Repetition Scheduler)** rather than SM-2. The Knowsys `review` router and models are designed around the FSRS state model from the start; the SM-2 implementation salvaged from Gnosis-KB is kept only as a reference for migrating any pre-existing review data.

**Rationale:** [Anki itself switched to FSRS as the default algorithm in v23.10](https://faqs.ankiweb.net/what-spaced-repetition-algorithm); SM-2 is now the legacy fallback. FSRS is based on the DSR (Difficulty-Stability-Retrievability) model and is empirically more accurate across multiple population studies. The [`open-spaced-repetition/fsrs4anki`](https://github.com/open-spaced-repetition/fsrs4anki) implementation is the reference; a Python port `py-fsrs` is available.

**Consequences:**
- New module: `plugins/knowsys/src/rigpa_knowsys/review/fsrs.py` — wraps the `py-fsrs` library.
- Card model fields change from SM-2's `ease_factor, interval, repetition` to FSRS's `stability, difficulty, scheduled_days, reps, lapses, state`.
- Daily review endpoint: `GET /api/v1/knowsys/review/queue` returns FSRS-scheduled cards.
- Review submit endpoint: `POST /api/v1/knowsys/review/{card_id}` accepts a rating `{1=again, 2=hard, 3=good, 4=easy}`; the FSRS scheduler computes the next interval.
- Initial migration `001_initial_knowsys.py` (ADR-002 squash) ships with the FSRS schema directly — no SM-2 → FSRS data conversion in the codebase. Source-data conversion is a one-off script.
- Add `py-fsrs` to the Knowsys plugin's dependencies.

### ADR-019 — Vector store remains Qdrant (decision deferred; pgvector evaluation note)

**Decision:** **Qdrant is retained** as the primary vector store for Knowsys, Gnosis, and `core/memory`. The pgvector simplification is **deferred** pending year-one corpus size data.

**Rationale:** Per the user's open-question answer (2026-06-29), Qdrant stays. The [pgvector vs Qdrant comparison](https://encore.dev/articles/pgvector-vs-qdrant) shows pgvector is competitive under ~10M vectors; above that, Qdrant's HNSW/filtering edge widens. Until year-one corpus growth is measured, Qdrant's headroom is worth the extra process.

**Consequences:**
- §6.3 unchanged for Qdrant.
- LanceDB cold-storage role retained as ADR-014 backup format (Qdrant snapshots → tarball inclusion).
- A `core/vectors/` Protocol abstraction is still introduced (parallel structure to `core/graph/` from ADR-017), so a future pgvector swap is a fallback adapter change, not an API change.
- **Trigger for re-evaluation:** if the combined corpus across Knowsys + Gnosis + memory + GUTOE concept embeddings stays under 5M vectors for 6 months post-launch, reconsider pgvector via a follow-up ADR.

### ADR-020 — BrainFlow as Biolink primary hardware abstraction; muse-lsl/amused as secondary

**Decision:** The Biolink plugin uses **BrainFlow's board API** as its primary hardware abstraction. The Muse-specific paths (`muse-lsl` for Muse S Gen1, [`amused`](https://www.reddit.com/r/museheadband/comments/1mz4jxh/we_reversed_the_muse_s_ble_protocol_introducing/) for Muse S Athena once it stabilizes) are secondary adapters used only when BrainFlow doesn't cover a needed feature (e.g., fNIRS streams from Athena).

**Rationale:** [BrainFlow already abstracts Muse, OpenBCI, Neurosity Crown, and Emotiv behind a unified board API](https://neurosity.co/guides/neurosity-crown-vs-openbci); building on it gives hardware diversity from day one rather than locking into Muse-only. LSL stays as the canonical transport for the DSP pipeline ([biorXiv LSL 2024](https://www.biorxiv.org/content/10.1101/2024.02.13.580071v1.full)). The Muse S Athena fNIRS pipeline is kept design-ready but flagged "ships when `amused` matures" — the [Athena spec sheet confirms fNIRS sensors](https://5.imimg.com/data5/SELLER/Doc/2025/6/520576136/IG/YC/WL/14158318/muse-s-athena-eeg-fnirs-technology-headband.pdf) but Interaxon has released no official SDK.

**Consequences:**
- Biolink's hardware layer reorganizes around BrainFlow:
  ```
  plugins/biolink/src/rigpa_biolink/
    hardware/
      brainflow.py             # primary adapter (Muse, OpenBCI, Neurosity, Emotiv)
      muse_lsl.py              # Muse S Gen1 direct (used when BrainFlow loses calibration)
      amused.py                # Muse S Athena BLE direct (placeholder until lib matures)
      mock.py                  # unchanged
  ```
- The Neurolink-v1 DSP pipeline (ASR, ICA stand-ins, artifact_detector, bandpower, breathing, cardiac_regression, fnirs, ocular_regression, ppg) is preserved; only the hardware ingestion layer changes.
- Phase 3 (Biolink) Day-1 deliverable: BrainFlow + Muse S Gen1 + mock adapter. Athena fNIRS is a stretch-goal contingent on `amused` stability.
- Add `brainflow` to the Biolink plugin's dependencies.
- Hardware-disconnect recovery (G-17 from §13) implemented at the BrainFlow adapter layer with exponential-backoff reconnect.

### ADR-021 — Constitution policy section in Cedar; governs agent tool-access at runtime

**Decision:** The S5 constitution (ADR-003) gains a machine-readable `policy:` section expressed in **Cedar policy language**. At every agent tool-invocation boundary (Tektos job start, Magi council call, Biolink session begin, Gnosis research start, MCP tool dispatch), the kernel evaluates the Cedar policy against the call context. A `deny` decision is enforced at the router/dispatcher level. The descriptive YAML/Markdown clauses from ADR-003 remain unchanged for value statements that are not directly executable.

**Rationale:** Cedar (Amazon, open-source) is an authorization policy language with a small, formally-verified evaluator embeddable in Python via [the `cedar-policy` PyO3 bindings](https://crates.io/crates/cedar-policy). Unlike OPA/Rego, Cedar has no daemon, no infrastructure overhead, and a much shorter learning curve ([Red Hat, March 2026](https://next.redhat.com/2026/03/20/eliminating-the-rego-tax-how-ai-orchestrators-automate-kubernetes-compliance/)). For Rigpa-LMS, this turns the governance constitution from a descriptive document into an actually-enforced policy engine.

**Constitution schema extension:**

```yaml
version: 8
parent: 7
ratified_at: 2026-06-29T23:00:00Z
ratified_by: rmholston420
gutoe_axiom_refs:
  - axiom: urn:gutoe:ethics.nonharm.v1
    clause: "Tektos never auto-merges code without explicit user approval."
policies:
  s3_control:
    rate_limits: { magi_council_per_day: 200, tektos_jobs_per_day: 50 }
    mcp_public_binding: denied
  s5_identity:
    practice_minimum_minutes_per_day: 20
    biolink_session_consent: required
  cedar:                            # NEW — machine-evaluated
    - |
      permit (
        principal == User::"rmholston420",
        action == Action::"InvokeTool",
        resource == Tool::"tektos.apply_patch"
      ) when { context.requires_human_approval == true };
    - |
      forbid (
        principal,
        action == Action::"InvokeTool",
        resource == Tool::"tektos.merge_pr"
      ) unless { context.user_signed_approval == true };
```

**Consequences:**
- New module: `core/governance/cedar/` — wraps `cedar-policy` PyO3 bindings.
- The Cedar policies in the constitution are loaded at kernel startup and recompiled on every `governance.constitution.amended` event (ADR-008 event bus).
- Every plugin's tool dispatcher (Tektos jobs, Magi council, Gnosis runs, MCP handlers, Biolink session start) calls `core/governance/cedar/evaluate(principal, action, resource, context)` before executing; a `Forbid` decision raises `PolicyDenied` which the router translates to HTTP 403.
- The `core/governance/decorators.py` gets `@requires_cedar_permit(action, resource)` for declarative use on FastAPI endpoints.
- The Cedar policies are part of the **signed payload** (ADR-006a JCS JSON) — tampering with them invalidates the signature.
- Add `cedar-policy` to backend dependencies.
- **Open caveat (Open Question #3 from §13):** validate that the `cedar-policy` PyO3 binding installs cleanly in the uv workspace and works in the FastAPI async context before Phase 10 ships.

### ADR-022 — Alembic revision file naming convention; enforced by pre-commit

**Decision:** Per-plugin Alembic revision files use a **plugin-prefixed naming convention**: `{plugin_name}_{revision_id}_{short_slug}.py` (e.g. `knowsys_a3f1c7_initial.py`, `biolink_b8e2d4_add_calibration_table.py`). A pre-commit hook in the monorepo root validates the convention.

**Rationale:** Multiple Alembic histories in one workspace can produce filename collisions, especially when two plugins generate migrations on the same day. [The standard Alembic "multiple bases" pattern](https://alembic.sqlalchemy.org/en/latest/cookbook.html) doesn't address this; the recommendation from canonical Q&A ([SO 60435157](https://stackoverflow.com/questions/60435157/alembic-sqlalchemy-and-multiple-apps-inside-a-project)) is to namespace filenames.

**Consequences:**
- New file: `scripts/pre-commit/alembic-naming.py` — rejects revision files that don't match `^(knowsys|gnosis|magi|tektos|biolink|healthlink|vlife)_[a-f0-9]{6,12}_[a-z0-9_]+\.py$`.
- Add to `.pre-commit-config.yaml`.
- Per-plugin Alembic `env.py` sets `file_template = "%%(plugin)s_%%(rev)s_%%(slug)s"` (Alembic supports custom file templates).
- Document in `docs/PLUGIN_MIGRATIONS.md`.

### ADR-023 — Optional YubiKey-backed Ed25519 signing for constitution; software key remains default

**Decision:** The constitution Ed25519 signing key (ADR-006 + ADR-006a) may **optionally** be hardware-backed by a YubiKey or other PIV/OpenPGP smartcard. The software key in `infra/secrets/secrets.age` (ADR-012) remains the default. Selection is by config: `RIGPA_CONSTITUTION_SIGNER=software|yubikey` (default `software`).

**Rationale:** For a personal constitution expressing axiomatic values that govern AI behavior, hardware-backing is a meaningful sovereignty statement. [Yubico documents Ed25519 signing on YubiKey 5+ via PIV or OpenPGP](https://developers.yubico.com/YubiHSM2/Commands/Sign_Eddsa.html), and the [YubiKey EVM signer example](https://storopoli.com/posts/2026-01-04-evm-yubikeys.html) demonstrates the integration pattern. The JWS format is unchanged; only the signing oracle differs.

**Consequences:**
- New module: `core/governance/signing/yubikey.py` — uses `python-pykcs11` or `yubikey-manager` to mediate signing.
- The amend-flow router calls a `ConstitutionSigner` Protocol; software and YubiKey implementations satisfy the same interface.
- Public key is checked into the repo (`pubkey.pem`) regardless of which signer produced it.
- Phase 10 (governance hardening) ships software signer first; YubiKey signer is a follow-on user-opt-in feature documented in `docs/CONSTITUTION_HARDWARE_KEYS.md`.
- Add `python-pykcs11` as an **optional** dependency (only required if YubiKey signer is selected).

---

## 18 · Phase 1 Bootstrap Checklist (v1.3 — post-research extensions)

The §12 and §15 checklists are preserved. These items extend them to absorb the v1.3 ADRs:

25. **Replace Redis with Valkey** in all Quadlets, compose files, and settings prefixes (ADR-008a). Drop `infra/quadlet/redis.container`; add `infra/quadlet/valkey.container`.
26. **Add JCS canonicalization CLI** (`rigpa-constitution canonicalize|sign|verify`) and a `core/governance/constitution/canonical.py` module using the `jcs` library (ADR-006a). Phase 10's amend-flow ratifies the JCS JSON, not the YAML.
27. **Add MCP OAuth JWT minting** to `domains/governance/mcp_tokens/` (`aud`, `scope`, short `exp`) per RFC 9728; add input-schema validation middleware for all MCP tool handlers (ADR-011a).
28. **Add `core/llm/sglang.py`** + `infra/quadlet/sglang.container`; reorder gateway priority to `[sglang, vllm, ollama]`; add `workload_hint` parameter (ADR-016).
29. **Add `core/graph/` Protocol + `kuzu.py`** primary adapter (Vela fork) + `neo4j.py` fallback adapter; remove Neo4j from default Quadlets, keep as `.optional` (ADR-017).
30. **Schema Knowsys's review system around FSRS from day one** (ADR-018); use `py-fsrs`; do not implement SM-2 in production code.
31. **Add `core/vectors/` Protocol abstraction** wrapping Qdrant (ADR-019) so a future pgvector swap is an adapter change, not an API change.
32. **Add `core/observability/` with OTel SDK only** (no Prometheus client); deploy `infra/quadlet/grafana-lgtm.container`; bridge structlog to OTel logs; add Langfuse OTel GenAI spans (ADR-013a).
33. **Add Cedar policy module** (`core/governance/cedar/`) with `cedar-policy` PyO3 binding; wire `evaluate(principal, action, resource, context)` into router decorators; include Cedar policies in the JCS-signed constitution payload (ADR-021).
34. **Add `scripts/pre-commit/alembic-naming.py`** + per-plugin Alembic `file_template` setting (ADR-022).
35. **Refactor Biolink hardware layer around BrainFlow** as primary; keep muse-lsl/amused as secondary adapters; add reconnect-with-backoff at the adapter layer (ADR-020).
36. **Document optional YubiKey signing path** in `docs/CONSTITUTION_HARDWARE_KEYS.md`; software signer ships in Phase 10 first (ADR-023).

**New Phase-1 blocker set (v1.3):** items 13–17 (from §15) + items 25–29 + 32–33. These are substrate-level choices that ripple through every later phase.
**Parallel-ok items:** 18–24 (from §15) + 30–31 + 34–36 may land alongside their first consuming phase.

---


## 19 · Spec-Driven Engineering Standard + Build Specs Adoption (v1.4)

v1.4 absorbs twelve attached specification documents (≈8,200 lines) into the canonical plan. The five engineering meta-docs establish a project-wide spec-driven coding discipline; the seven domain specs replace ad-hoc descriptions in earlier sections with concrete constants, immutable protocols, exact algorithms, and ready-to-execute SLICE breakdowns. This section summarises adoption; ADRs 024–035 record the binding decisions.

### 19.1 · Spec slicing and coding standard

Tektos accepts work only in the form of a 5-axis spec slice. The five boundaries are:

1. **Business capability** — one externally observable outcome per slice.
2. **Architectural seam** — slice never crosses a kernel ↔ plugin or plugin ↔ plugin contract; cross-cutting work becomes multiple coordinated slices.
3. **Data contract** — every slice declares its input/output schemas (pydantic models or SQLAlchemy types) and migration impact up front.
4. **Execution risk** — slices carrying I/O, external calls, or persistence are tagged; the safe execution loop applies (plan → diff preview → dry-run → apply → verify).
5. **Verification scope** — every slice ships with the test set that proves it (AAA, TDD where feasible, property-based for invariants).

`docs/SLICE_TEMPLATE.md` is the canonical input format for any Tektos task. Slices below ≈5–20 LOC of net change or above ≈300 LOC are rejected for re-slicing.

The Python coding standard is binding across every kernel and plugin module:

- **Layout**: `src/` package layout, no top-level imports of plugin code from the kernel, no circular imports.
- **Tooling**: Ruff + Black + mypy (`--strict` on kernel, `--non-strict` permitted only in research spikes) + pytest + Bandit + pip-audit. Pre-commit enforces all five.
- **Function shape**: 5–20 lines, 0–3 positional params (use dataclasses or pydantic for more). Single responsibility; raise-low, catch-high.
- **Style**: PEP 8 + PEP 257 docstrings on every public symbol; type hints everywhere; no `Any` in public signatures.
- **Logging**: structured (structlog → OTel bridge from ADR-013a) with correlation IDs propagated across plugin boundaries.
- **Security**: prompt injection treated as untrusted input by default; never interpolate untrusted strings into shell, SQL, or LLM system prompts without an explicit allow-list step.
- **Testing pyramid**: 70 % unit / 20 % integration / 10 % e2e; mutation testing on governance and Biolink scoring code.

`docs/CODING_STANDARD.md` carries the full text; ADR-024 and ADR-025 record the decisions.

### 19.2 · Biolink EA-1 correction and BLE protocol freeze

The Standalone-Meditation-App and neurolink-app-spec documents jointly identify a real bug in the existing Biolink/Neurolink design that v1.3 inherited unchanged: the v2 EA-1 scorer has five criteria (alpha ≥ 0.25, theta ≥ 0.15, region in {C, D, E}, motion_rms < 0.5, contact ≥ 0.5; eligible if score ≥ 0.60), but the current `eeg_pump.py` never populates FAA (frontal alpha asymmetry) or FMt (frontal-midline theta). The score is therefore mathematically capped at 3/5 and the meditation-state classifier cannot fire the higher states. The fix is to integrate v0.1's `muse_compute.derived_eeg()`:

- `FAA = ln(alpha_AF8) − ln(alpha_AF7)` over a 4 s windowed mean.
- `FMt = theta at FPz` from the Muse S AUX channel.
- Per-channel ring buffers (256 Hz × 4 s) maintained in the BLE adapter, not the scorer.
- A `RIGPA_EEG_SOURCE` env var with values `mock | lsl | ble` selects the source contract; the scorer is source-agnostic.
- FMt is gated on AUX-channel hardware presence (Muse 2 lacks AUX); when unavailable, the EA-1 weight redistributes to the remaining four criteria and the slice logs `fmt_unavailable=True`.

The dual classifier remains canonical: v0.1's 6-region map (A=Nigredo, B/C=Albedo, D=Citrinitas, E=Rubedo, F=Coagulatio; Rubedo → Multiplicatio when alpha ≥ 0.35 + theta ≥ 0.15 + faa ≥ −0.05) runs only for `muse_ble` source; v2's 8-region map runs for every source. Both write to the same `MeditationFrame` schema.

The BLE protocol constants are **IMMUTABLE** and documented in `docs/BLE_PROTOCOL.md`:

- Service/characteristic UUIDs `273e0001..0011-4c4d-454d-96be-f03bac821358`.
- `CMD_DATA` must be **double-sent with a 250 ms gap** (known Muse firmware quirk).
- `KEEPALIVE` every 30 s; reconnect timeout 20 s with exponential backoff capped at 5 attempts before surfacing to the user.
- Publish rate 4 Hz on the SSE channel via `asyncio.Queue` fanout.
- p50 preset (4-channel EEG @ 256 Hz + PPG @ 64 Hz + IMU @ 52 Hz) is the default.
- SQLite session log only; no per-frame storage in any other store.

Any Tektos slice that touches these constants requires the Provenance/Compliance agent's sign-off and a regression test in `tests/biolink/test_ble_protocol_invariants.py`.

ADR-026 records the EA-1 correction; ADR-034 records the BLE protocol freeze.

### 19.3 · Tektos definitive build spec

`forge_complete_build_spec.md` and the Autonomous-App-Agent-Builder blueprint together replace plan v1.3 §10's high-level Tektos description with a definitive build spec. The binding choices:

**Agent roster (14 roles, all required for Tier-1 builds):** Orchestrator, Policy, Researcher, Architect, Planner, Backend coder, Frontend coder, DevOps, Tester, Debugger, Reviewer/Critic, Benchmark evaluator, Prompt optimizer, Provenance/compliance. Tier-2 builds may drop Researcher and Benchmark evaluator; no other role is optional.

**Default policy profile (`podman-first`):**

- `hard_constraints`: Podman, rootless preferred, no `:latest` tags, no `host` network in production, no privileged containers, no `--cap-add SYS_ADMIN`.
- `soft_preferences`: Quadlet over compose for production, compose for dev, single-binary services where possible, OTel everywhere.
- `review_rules`: human review required for any constitution change (ADR-006/021), any BLE-protocol-adjacent change (ADR-034), any Cedar policy change.

**VSM recursion:** the Viable Systems Model applies at three nesting levels — deployment (the LMS as a whole), node (each plugin), and job (each Tektos build). System 1–5 roles repeat at each level; the Algedonic signal escalates upward when a child VSM's Policy agent flags a constraint violation.

**LLM tiering with RouteLLM:** boilerplate → `qwen2.5-coder:7b`; features → `qwen2.5-coder:14b`; architecture and debug → `qwen2.5-coder:32b`; research and reasoning → `deepseek-r1:32b` or `qwq:32b`. A deterministic fast-path bypasses RouteLLM for trivial cases (e.g., type-only edits → 7b). The 5 % evidence gate from ADR-030 applies to any prompt update; updates below threshold are reverted automatically.

**Trusted-source provenance:** every reused snippet, library function, or scaffold carries a `ProvenanceRecord {source_url, commit_sha, license, retrieved_at, trust_tier}`. License detection runs before any merge. The user's own repos under `rmholston420` and Rigpa-v2 are pre-trusted as first-party at trust_tier=1.

**Indexing and prompt optimisation:** Tree-sitter + LSP build the per-project code index; DSPy MIPROv2 optimises agent prompts against the Benchmark evaluator's outputs; LlamaFirewall is the default guardrail option for any agent that executes generated code.

ADRs 031, 032, 033 record these decisions.

### 19.4 · Knowsys retrieval and vault discipline

The Gnosis-KB and gnosis-app specs tighten plan v1.3 §6 considerably. The binding choices:

**Three-vector hybrid retrieval:**

1. Dense — BAAI/bge-base-en-v1.5 (768-dim) via fastembed; cosine similarity in Qdrant.
2. Sparse — Qdrant native BM25 over the same collection.
3. Late-interaction rerank — ColBERT v2 (128-dim) with MAX_SIM scoring over the top candidates.

Reciprocal Rank Fusion combines dense + sparse to a top-50; ColBERT rerank reduces to top-20; a final LLM-as-judge pass (cheapest tier) selects top-10 for the user.

**LightRAG dual-level retrieval** provides the long-context fallback for "explore this whole topic" queries; activates when the LLM-as-judge confidence on the top-10 falls below threshold.

**Vault-as-source-of-truth:** `.md` files in the PARA-organised vault (`00-inbox/`, `10-projects/`, `20-areas/`, `30-resources/`, `40-archive/`, `80-meta/`) are canonical. PostgreSQL and Qdrant are caches rebuildable from the vault. Writes use the atomic pattern: write `.tmp` → `os.replace` → emit watcher event. Soft-delete only; tombstones in `80-meta/`.

**Wikilink regex** (binding for the watcher): `\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]`.

**fastapi-mcp** auto-exposes Knowsys tools on port 8011; MCP OAuth JWT minting (ADR-011a) gates access.

**Version pins** (Phase-1 binding): Python 3.12, FastAPI 0.115, Qdrant 1.13, lightrag-hku 1.3, fastembed 0.3, TipTap 2.5, Vite 6, Tailwind 3.4.

The 17-SLICE breakdown in gnosis-app-spec.md (Infrastructure → Auth → Note CRUD → Vault Watcher → Graph → Search → Ingest → AI/LightRAG → MCP → Frontend → Editor → Search UI → Graph UI → AI UI → Inbox/Daily → Settings → Hardening) is the Phase-2 Knowsys execution order.

**Cannibalisation repos** (each carries a `ProvenanceRecord`): pallas, qdrant-rag-mcp, fastapi/full-stack-fastapi-template, fastapi_mcp, react-force-graph, FlashRAG, local-rag-ollama.

ADRs 027 and 035 record these decisions.

### 19.5 · Moltbook channels and meditation as system state

The Rigpa-v2 microservices redesign formalises two structures that v1.3 mentioned only loosely:

**Moltbook six channels:** GOSSIP (low-confidence agent chatter), DEBATE (multi-agent argumentation), PROPOSAL (formal change requests), OBSERVATION (sensor and probe data), SIGNAL (system-health and Algedonic), DREAM (speculative-only synthesis). DREAM never auto-promotes to operational Neo4j/Kùzu; promotion requires a PROPOSAL passing the §11 governance loop.

**MeditationState enum** as a first-class kernel state alongside the runtime/governance states: `ACTIVE | ENTERING | SHAMATHA | VIPASHYANA | RIGPA | INTEGRATION`. Plugins may subscribe via the kernel event bus; scheduled tasks pause during SHAMATHA/VIPASHYANA/RIGPA by default unless tagged `meditation_safe=True`.

**Daily meditation cadence** as a system default: morning 30 m / midday 10 m / evening 20 m. The cadence is editable per-user but the scheduler treats meditation slots as protected.

**Dream journal** is a separate store (Knowsys `30-resources/dream-journal/`) and never enters the operational knowledge graph automatically.

ADRs 028 and 029 record these decisions.

### 19.6 · Self-improvement epistemic pipeline

The Rigpa-v2 redesign defines a six-stage epistemic pipeline that v1.4 adopts as the canonical learning loop:

1. **ENCOUNTER** — new evidence, error, or anomaly arrives.
2. **RECOGNIZE** — Knowsys retrieval finds prior related state.
3. **ARCHITECT** — Magi council debates the change shape.
4. **BUILD** — Tektos produces the slice.
5. **VALIDATE** — three suites run: ethics (Policy agent + Cedar), self-model (does the change preserve declared identity?), meditation (does live Biolink show no regression in baseline EA-1 over 7 days?).
6. **LEVEL UP** — only if measured improvement ≥ 5 % on the relevant benchmark and all three VALIDATE suites pass.

The 5 % gate applies to prompt updates, agent-roster changes, retrieval-stack tweaks, and governance-policy edits. Failed runs are reverted automatically and logged to Moltbook's OBSERVATION channel.

ADR-030 records this decision.

### 19.7 · v1.4 ADRs (024–035)

- **ADR-024 — Spec slicing is canonical Tektos input.** Five-axis slice template in `docs/SLICE_TEMPLATE.md`. Tektos rejects non-conforming work.
- **ADR-025 — Python coding standard.** Ruff + Black + mypy + pytest + Bandit + pip-audit, pre-commit enforced; PEP 8/257; functions 5–20 lines / 0–3 params; raise-low-catch-high; structured logging with correlation IDs. Full text in `docs/CODING_STANDARD.md`.
- **ADR-026 — Biolink EA-1 FAA/FMt activation.** Integrate v0.1 `muse_compute.derived_eeg()`; per-channel ring buffers in the BLE adapter; `RIGPA_EEG_SOURCE` env var; FMt hardware-gated on AUX presence; dual classifier (6-region for `muse_ble`, 8-region always) writes shared `MeditationFrame`.
- **ADR-027 — Knowsys three-vector hybrid retrieval.** Dense (bge-base 768d) + sparse (Qdrant BM25) + ColBERT-v2 MAX_SIM rerank with RRF top-50 → top-20 → top-10. LightRAG dual-level fallback. fastapi-mcp on port 8011.
- **ADR-028 — Moltbook six channels.** GOSSIP/DEBATE/PROPOSAL/OBSERVATION/SIGNAL/DREAM. DREAM is speculative-only and never auto-promoted to the operational graph.
- **ADR-029 — Meditation as first-class system state.** `MeditationState` enum on the kernel event bus; daily cadence morning 30m / midday 10m / evening 20m; dream journal stored separately from the operational graph.
- **ADR-030 — Six-stage epistemic pipeline with ≥5 % evidence gate.** ENCOUNTER → RECOGNIZE → ARCHITECT → BUILD → VALIDATE → LEVEL UP. VALIDATE runs ethics + self-model + meditation regression suites. Failures auto-revert.
- **ADR-031 — Tektos required agent roster (14 roles).** All required for Tier-1 builds; Tier-2 may drop Researcher + Benchmark evaluator. VSM recursive at deployment/node/job levels.
- **ADR-032 — Tektos LLM tiering.** 7b boilerplate / 14b features / 32b architecture-debug / reasoning model for research. RouteLLM plus deterministic fast-path. 5 % gate on any prompt update.
- **ADR-033 — Trusted-source provenance.** `ProvenanceRecord {source_url, commit_sha, license, retrieved_at, trust_tier}` on every reused snippet; license detection before merge; `rmholston420` repos and Rigpa-v2 pre-trusted at trust_tier=1.
- **ADR-034 — Muse BLE protocol IMMUTABLE.** UUIDs, CMD_DATA double-send 250ms gap, KEEPALIVE 30s, RECONNECT 20s with backoff, PUBLISH 4Hz, p50 preset, SQLite session log only. Documented in `docs/BLE_PROTOCOL.md`; regression-tested in `tests/biolink/test_ble_protocol_invariants.py`; any change requires Provenance/Compliance sign-off.
- **ADR-035 — Vault-as-source-of-truth for Knowsys.** `.md` files canonical under PARA; PostgreSQL + Qdrant are caches; atomic writes (`.tmp` → `os.replace`); soft-delete with tombstones; wikilink regex `\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]`.

### 19.8 · Phase-1 bootstrap additions (v1.4)

Extending §18:

37. **Adopt `docs/SLICE_TEMPLATE.md` and `docs/CODING_STANDARD.md`** (ADRs 024–025) before any Phase-2 work begins; wire Ruff/Black/mypy/pytest/Bandit/pip-audit into pre-commit and CI.
38. **Patch Biolink EA-1** (ADR-026): integrate `muse_compute.derived_eeg()`, add per-channel ring buffers, add `RIGPA_EEG_SOURCE` env var, hardware-gate FMt. Ship with `tests/biolink/test_ea1_scoring.py` covering all five criteria.
39. **Freeze BLE protocol** (ADR-034): write `docs/BLE_PROTOCOL.md` and `tests/biolink/test_ble_protocol_invariants.py` before any further BLE work.
40. **Add `docs/TEKTOS_AGENT_ROSTER.md`** and the `podman-first` policy profile file (ADR-031); wire the 14 agent classes as Tektos plugin entry points.
41. **Wire Knowsys three-vector retrieval** (ADR-027) with the pinned versions; build the watcher with the binding wikilink regex (ADR-035); seed PARA folders.
42. **Implement Moltbook six channels** (ADR-028) as Redis/Valkey streams with channel-level ACLs; `MeditationState` enum on the kernel event bus (ADR-029).
43. **Stand up the six-stage epistemic pipeline** scaffolding (ADR-030); VALIDATE suites may start as stubs but the 5 % gate runs from day one.
44. **Add `ProvenanceRecord` schema and license-detection step** to the Tektos merge gate (ADR-033); seed the trusted-source registry with the user's `rmholston420` repos.

**New Phase-1 blocker set (v1.4):** items 13–17 (from §15) + items 25–29 + 32–33 + **37–40**. Items 37 (standards) and 38–40 (Biolink bug fix + BLE freeze + Tektos roster) are now considered substrate-level: they ripple through every later phase and must land before Phase 2 opens.
**Parallel-ok items:** 18–24 + 30–31 + 34–36 + **41–44** may land alongside their first consuming phase.

---


## 20 · Vector/DB Benchmarks, APEX-as-Will, VLifeOS Tier 3, Personal Assistant North Star, and Build Discipline (v1.5)

v1.5 absorbs a deep-review conversation (≈3,873 lines) that benchmarked vector and general database options, reframed APEX as the Will/Intention layer (cetanā), confirmed the Tektos→Forge rename and consolidated the domain count to five plus APEX, introduced VLifeOS as a Tier 3 application on top of Rigpa, restated the North Star as a Personal Assistant + Life Management System for a Tibetan Buddhist Lama who is also a systems scientist and developer, and codified a build discipline of slices over phases with explicit routing and runtime defaults. ADRs 036–045 record the binding decisions. Where v1.5 amends earlier ADRs, the amendment is called out explicitly.

### 20.1 · Vector and general database benchmarks (ADR-036, ADR-037)

The review produced concrete benchmark thresholds that replace the qualitative "use pgvector first" guidance in earlier sections with measured ceilings:

- **pgvector** — p50 ≈ 12ms, p99 ≈ 45ms, comfortable up to 2–5M vectors on a single PostgreSQL instance; zero new infrastructure; sufficient for Knowsys, gnosis seed corpora, and magi prompt caches in Phase 1–6.
- **Qdrant** — p50 ≈ 4ms, p99 ≈ 15ms, Recall@10 ≈ 0.97, ≈3.8GB RAM per 1M vectors; scales to 50M+ vectors; recommended once gnosis or magi RAG workloads cross 5M vectors or require multi-tenant payload filters.
- **Milvus** — billions-scale but operationally heavy; rejected at solo-developer scale.
- **Chroma** — sub-1M scale, prototyping-only; not approved for production paths.

The binding decision is the **two-tier strategy** (ADR-036): pgvector is the default for every domain until per-domain metrics cross the 5M-vector or p99 ≥ 50ms threshold, at which point that domain migrates to Qdrant via a Knowsys-owned adapter. Embedding ownership stays with gnosis (single embedding authority).

For general storage, the review confirmed:

- **TimescaleDB extension** on PostgreSQL (Apache 2.0, zero new infra) is enabled by default for all time-series surfaces — Biolink EEG features, Moltbook channel history, APEX Intention trajectories (ADR-037). The container image becomes `timescale/timescaledb:latest-pg16` in `infra/podman-compose.yml` and `infra/docker-compose.yml`.
- **FerretDB** (Apache 2.0, MongoDB API on PostgreSQL) is an optional escape hatch for any plugin requiring a document API without adding a real Mongo dependency.
- **Neo4j Community** remains the GUTOE ontology store; ArangoDB is rejected to avoid adding a second graph engine.

### 20.2 · APEX as Universal Resource and Will (cetanā) (ADR-038)

APEX (formerly Cetana) is promoted from "financial resource manager" to the **Will / Intention layer** of Rigpa. The semantic anchor is cetanā — the Buddhist factor that conditions intentional action.

- **Resource abstraction** — money, time, attention, compute, knowledge, and energy all share the same formal structure (current balance, projected balance, allocation policy, depletion alerts, replenishment plan). APEX exposes a single `Resource` protocol with concrete implementations for each kind.
- **Unified `Intention` model** — replaces the separate Goal and Resource Budget concepts. An `Intention` carries: subject (resource), target trajectory, current state, time horizon, owning domain, and a `ChangeApprovalTier` (see ADR-043). Goals, budgets, and habits all collapse to `Intention` rows.
- **APEX = privileged domain** alongside the backbone. It is the human interface to S3 (operational control) and the only domain authorised to mutate `Intention` rows on the user's behalf. Other domains read via `IntentionQueryService` and propose changes through the `ChangeApprovalProtocol`.

This amends ADR-006 and ADR-013: where prior ADRs described Cetana as a finance-and-resources plugin, v1.5 promotes it to a privileged domain on par with the backbone, and renames Cetana → APEX in code, docs, and infra labels.

### 20.3 · Domain consolidation to five plus APEX, Tektos → Forge (ADR-039)

The review surfaced that τέκτων means builder/craftsman; Tektos was always meant to be Forge. v1.5 makes the rename binding and consolidates the domain count.

- **Final domain list**: `neurolink`, `gnosis`, `magi`, `gutoe`, `forge` (formerly `tektos`), plus `apex` as the privileged domain.
- **Subsystem reconciliation** — Biolink is the BLE/hardware adapter sub-package of neurolink; Knowsys is the retrieval/embedding sub-package of gnosis; Healthlink is a neurolink plugin; VSM governance lives in the kernel (S1–S5) rather than as a separate domain.
- **VLifeOS** is not a domain — it is a Tier 3 application that consumes the platform (see ADR-040).
- **Repo and import path rename** — `rigpa/domains/tektos/` → `rigpa/domains/forge/`; Tektos agent roster (ADR-031) is renamed to `docs/FORGE_AGENT_ROSTER.md`; all ADR text referring to Tektos as the build engine is amended to read "Forge (formerly Tektos)" on first mention per ADR. This amends ADRs 026, 030, 031, 033, 034, 035.

### 20.4 · VLifeOS as Tier 3 application; TwinStateSnapshot (ADR-040, ADR-041)

v1.5 adopts a three-tier stack:

- **Tier 1 — Infrastructure**: PostgreSQL+TimescaleDB+pgvector, Qdrant (when triggered), Neo4j, Redis/Valkey, Podman/Docker, Prometheus/Grafana/Loki, LiteLLM, Ollama, vLLM (future).
- **Tier 2 — Platform (Rigpa)**: kernel (S1–S5), the five domains, APEX, plugin contracts, event bus, protocols.
- **Tier 3 — Applications**: **VLifeOS** is the canonical Tier 3 application — the user-facing digital twin. MythOS remains a prototype that informs VLifeOS design (gold #c9941a, slate-blue palette).

The platform exposes a `TwinStateSnapshot` API (ADR-040) — a single read-only surface that aggregates state across the user's bio/cognitive/contemplative/epistemic/intentional/resources/developmental axes. The snapshot is the canonical state surface for VLifeOS and any future Tier 3 app:

- `biological` — Biolink EEG features, HRV, sleep proxies.
- `cognitive` — magi council recent decisions, attention proxies.
- `contemplative` — `MeditationState` enum + ContemplativeStateOntology (ADR-041) tags.
- `epistemic` — gnosis confidence/uncertainty maps over current investigations.
- `intentional` — APEX `Intention` rows with current/projected trajectories.
- `resources` — APEX resource balances across the six kinds.
- `developmental` — long-horizon trends across all of the above.

A **simulation engine** lets VLifeOS run "what-if" trajectories against the snapshot using LOGOS axioms as simulation physics. Interventions are tested in simulation before being committed as `Intention` mutations.

ADR-041 makes two artefacts binding repo content:

- `IDENTITY.toml` at the repo root — the S5 constitutional layer (user identity, vows, non-negotiables, tone). Read at kernel boot; any domain may query but only APEX may propose changes (HUMAN_REQUIRED tier).
- `docs/CONTEMPLATIVE_STATE_ONTOLOGY.md` + a `ContemplativeState` protocol in `rigpa/protocols/contemplative.py` — required by the neurolink JourneyEngine state machine.

### 20.5 · Eight-category gap analysis (ADR-042, ADR-043, ADR-044)

The review's gap analysis surfaced concrete pieces that v1.5 commits to landing in or before Phase 2. The biggest three become ADRs:

- **ADR-042 — Versioned inter-domain event schemas**. All cross-domain events are Pydantic v2 models in `rigpa/protocols/events/<domain>/v<major>/`. The S2 EventBus rejects any payload that does not validate against a registered schema. A `SchemaRegistry` enforces semver: minor bumps are backwards-compatible, major bumps require a `DegradationManifest` entry per consuming domain.
- **ADR-043 — ChangeApprovalProtocol three tiers**. Every `Intention` mutation, plugin install, and Forge merge carries a tier:
  - `AUTONOMOUS` — Forge may apply without prompting (low-risk, reversible, fully-tested).
  - `HUMAN_REVIEW` — Forge prepares the change and waits for a single user accept/reject.
  - `HUMAN_REQUIRED` — only the user may originate; Forge may only assist.
  Tiers are declared at slice authoring time and verified at merge.
- **ADR-044 — Observability stack**. **Prometheus + Grafana + Loki** on Colossus, OpenTelemetry as the transport. Every domain ships a `metrics/` directory with a default dashboard JSON; the kernel exposes `/metrics`. SLOs (p95 latency, error budget, EventBus lag) are declared in `docs/SLOS.md`.

The remaining gap items land as Phase-1 bootstrap additions (items 45–52 below), not as new ADRs, since each is a concrete artefact rather than an architectural decision: `DegradationManifest` per domain, `JourneyEngine` state machine in neurolink, `EEGHardwareProtocol` abstraction, `ModelCouncilProtocol` with resolution strategies, `LOGOSQueryService` for runtime axiom queries, `GoalOntology` extension in LOGOS, `BackupService` (pg_dump + neo4j-admin dump + Qdrant snapshots) on a daily Podman timer, `docs/UIA_RIGPA_MAPPING.md` (prevents framework drift), `docs/ARCHITECTURE.md` as a living doc, and a testing taxonomy of **unit / contract / integration / cybernetic / chaos**.

Additionally, magi is confirmed as the **primary conversation interface** (the user-facing surface). A relational/sangha concern lives in APEX as a `CommitmentPlugin` (commitments to other people are a resource kind).

### 20.6 · Personal Assistant / LMS North Star (ADR-045 preamble)

The unifying question for every design choice is restored as a binding test:

> Does this make Rigpa-LMS a better Personal Assistant and Life Management System for a Tibetan Buddhist Lama who is also a systems scientist and developer?

Operationally this means the system is **proactive** rather than reactive:

- Continuous `TwinStateSnapshot` keeps the platform aware of current state without the user having to ask.
- **Goal stewardship** — APEX surfaces drifting `Intention` rows and proposes corrections at the appropriate `ChangeApprovalTier`.
- **Resource advocacy** — APEX flags resource depletion (attention, energy, time) before it becomes a crisis.
- Maps cleanly to the VSM metasystem managing the user's viability: S4 (gnosis + magi) watches the environment, S3 (APEX) manages resources, S5 (`IDENTITY.toml`) holds identity, S2 (EventBus) coordinates, S1 (domains + plugins) executes.

### 20.7 · Build discipline: slices over phases, LiteLLM, Podman-Compose dev (ADR-045)

ADR-045 codifies the build discipline that the review surfaced:

- **Slices over phases for features** — Phase 1 (scaffold) stays a phase because it is substrate. From Phase 2 onward, feature work is sliced per the 5-axis spec slice (§19.1). **Slice 2** is the working LMS loop end-to-end (one EEG sample in → one TwinStateSnapshot row → one APEX Intention update → one magi reply out) by day 3 of Phase 2.
- **One Computer session per slice/phase**; commit between sessions. `AGENTS.md` at the repo root holds standing context for any agent (Forge, Computer, Claude Code, Codex). `SESSION_HANDOFF.md` is rewritten at the end of each session to seed the next.
- **LiteLLM as the routing layer now**; vLLM swap later via env var. The model URL and key are read from `LITELLM_BASE_URL` / `LITELLM_API_KEY`; switching to a direct vLLM endpoint is a config change, not a refactor. Ollama remains the local fallback.
- **Podman Compose for dev, Docker Compose for CI**. The two compose files share a `docker-compose.common.yml` base and override only the runtime-specific lines (network mode, rootless flags). Kubernetes is explicitly deferred.

### 20.8 · ADRs 036–045

- **ADR-036** — Two-tier vector DB. pgvector default until a domain crosses 5M vectors or p99 ≥ 50ms; then that domain migrates to Qdrant via a Knowsys-owned adapter. Embedding ownership stays with gnosis.
- **ADR-037** — TimescaleDB extension on PostgreSQL by default for all time-series surfaces; container image `timescale/timescaledb:latest-pg16` in both compose files.
- **ADR-038** — APEX (formerly Cetana) is the Will/Intention layer (cetanā); unified `Intention` model; APEX is a privileged domain alongside the backbone and the only writer of `Intention` rows. Amends ADRs 006 and 013.
- **ADR-039** — Final domain list is five plus APEX: `neurolink`, `gnosis`, `magi`, `gutoe`, `forge`. Tektos → Forge rename is binding. Amends ADRs 026, 030, 031, 033, 034, 035.
- **ADR-040** — Three-tier stack (Infrastructure / Rigpa platform / VLifeOS application); `TwinStateSnapshot` API is the canonical state surface; simulation engine uses LOGOS axioms as physics.
- **ADR-041** — `IDENTITY.toml` (S5 constitutional layer) and `docs/CONTEMPLATIVE_STATE_ONTOLOGY.md` + `ContemplativeState` protocol are binding repo artefacts; neurolink JourneyEngine consumes the protocol.
- **ADR-042** — Versioned Pydantic v2 inter-domain event schemas in `rigpa/protocols/events/<domain>/v<major>/`; `SchemaRegistry` enforces semver; S2 EventBus rejects unregistered payloads.
- **ADR-043** — `ChangeApprovalProtocol` three tiers (AUTONOMOUS / HUMAN_REVIEW / HUMAN_REQUIRED); tiers declared at slice authoring and verified at merge.
- **ADR-044** — Observability stack: Prometheus + Grafana + Loki on Colossus, OpenTelemetry transport; per-domain `metrics/` with default dashboards; SLOs in `docs/SLOS.md`.
- **ADR-045** — Build discipline: slices over phases from Phase 2 onward; one Computer session per slice; LiteLLM routing layer (vLLM later via env var); Podman Compose dev, Docker Compose CI, defer Kubernetes.

### 20.9 · Phase-1 bootstrap additions (v1.5)

Extending §18 and §19.8:

45. **Rename `rigpa/domains/tektos/` → `rigpa/domains/forge/`** and update all imports, ADR references, and docs (ADR-039). Add a one-time `git mv` slice; CI fails until no `tektos` references remain outside ADR amendment text.
46. **Add `IDENTITY.toml` at the repo root and `docs/CONTEMPLATIVE_STATE_ONTOLOGY.md`** with the `ContemplativeState` protocol in `rigpa/protocols/contemplative.py` (ADR-041). Kernel boot reads `IDENTITY.toml` and refuses to start if it is missing or fails schema validation.
47. **Promote APEX to a privileged domain** (ADR-038): add `rigpa/domains/apex/` with the unified `Intention` model, `Resource` protocol, `IntentionQueryService`, and `ChangeApprovalProtocol` (ADR-043). Remove the standalone Goal / Resource Budget concepts from earlier modules.
48. **Add versioned event schemas and `SchemaRegistry`** (ADR-042) in `rigpa/protocols/events/`; wire the S2 EventBus to reject unregistered payloads; add `tests/protocols/test_event_schema_registry.py`.
49. **Enable TimescaleDB extension** by default (ADR-037): swap `postgres:16` → `timescale/timescaledb:latest-pg16` in `infra/podman-compose.yml` and `infra/docker-compose.yml`; add `CREATE EXTENSION IF NOT EXISTS timescaledb;` to the kernel bootstrap migration.
50. **Stand up Prometheus + Grafana + Loki + OpenTelemetry** on Colossus (ADR-044); kernel exposes `/metrics`; seed `docs/SLOS.md` with p95 latency, error budget, and EventBus lag SLOs.
51. **Wire LiteLLM as the routing layer** (ADR-045): every magi/forge model call goes through `LITELLM_BASE_URL` / `LITELLM_API_KEY`; add `docs/MODEL_ROUTING.md` documenting the env-var swap path to vLLM.
52. **Add `TwinStateSnapshot` API and stub VLifeOS Tier 3 entry point** (ADR-040): `rigpa/protocols/twin_state.py` exposes the snapshot; a thin `apps/vlifeos/` scaffold consumes it; the simulation engine is a stub until LOGOS axiom query lands.
53. **Adopt the build discipline** (ADR-045): add `AGENTS.md`, `SESSION_HANDOFF.md`, and `docs/SLICE_TEMPLATE.md` updates noting slices-over-phases from Phase 2; configure Podman Compose for dev and Docker Compose for CI sharing a `docker-compose.common.yml` base.

**New Phase-1 blocker set (v1.5):** items 13–17 (from §15) + 25–29 + 32–33 + 37–40 + **45–49**. Items 45–49 are substrate-level: the Forge rename, `IDENTITY.toml`, APEX promotion, event-schema registry, and TimescaleDB default ripple through every later slice and must land before Phase 2 opens.
**Parallel-ok items:** 18–24 + 30–31 + 34–36 + 41–44 + **50–53** may land alongside their first consuming slice.

---

*This document was generated by analysing all 9 GitHub repositories under [rmholston420](https://github.com/rmholston420), reading each repo's tree structure, top-level docs, kernel modules, plugin contract definitions, and infrastructure files, absorbing twelve attached specification documents (≈8,200 lines) covering engineering standards, Biolink/Neurolink, Tektos/Forge, and Knowsys, and absorbing a deep-review conversation (≈3,873 lines) covering vector/DB benchmarks, APEX-as-Will, the Tektos→Forge rename, VLifeOS as a Tier 3 application, an eight-category gap analysis, the Personal Assistant / Life Management System North Star, and slices-over-phases build discipline. Source files referenced are linked inline; the [Rigpa-v3 ARCHITECTURE.md](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/ARCHITECTURE.md) and [PLUGIN_API.md](https://github.com/rmholston420/Rigpa-v3/blob/main/docs/PLUGIN_API.md) are the canonical kernel documents that this plan extends. v1.2 added §13 (Pre-Build Gap Review), §14 (ADRs 006–015), and §15 (updated bootstrap checklist). v1.3 added §16 (Research Validation), §17 (ADRs 016–023 + amendments to 006/008/011/013), and §18 (updated bootstrap checklist). v1.4 added §19 (Spec-Driven Engineering Standard + Build Specs Adoption, ADRs 024–035, and Phase-1 bootstrap items 37–44). v1.5 adds §20 (Vector/DB Benchmarks, APEX-as-Will, VLifeOS Tier 3, Personal Assistant North Star, and Build Discipline, ADRs 036–045 with amendments to 006/013/026/030/031/033/034/035, and Phase-1 bootstrap items 45–53).*
