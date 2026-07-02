"""Environment-driven settings for the Gnosis plugin.

Env prefix: ``RIGPA_PLUGIN_GNOSIS_*``. Uses Pydantic v2 +
pydantic-settings per ADR-025. Slice 4.2 adds the model identifiers,
the ``phase_4_live_model`` gate flag, and the MCP port (reserved for
Slice 4.12; nothing binds to it yet). All fields keep ``extra="forbid"``
so typos fail fast.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GnosisSettings(BaseSettings):
    """Environment-driven settings for the Gnosis embedding plugin.

    Slice 4.3 will start honouring ``dense_model`` / ``colbert_model``
    when the live backend lands. Slice 4.2 only reads
    ``phase_4_live_model`` to decide which flavour of
    :class:`LocalEmbeddingService` to construct in
    :py:meth:`GnosisPlugin.startup`.

    ``env_file`` is intentionally NOT set here: pydantic-settings loads every
    key from a dotenv file into a case-insensitive namespace and only THEN
    applies ``env_prefix`` — which means non-prefixed keys like ``RIGPA_ENV``
    or ``SECRET_KEY`` (both live in the kernel's ``.env``) trip
    ``extra="forbid"`` at construction time. Kernel bootstrap (or the
    developer's shell) is responsible for loading ``.env`` into the process
    environment; plugin settings then read only real OS env vars, which
    ``env_prefix`` filters correctly. This mirrors the Knowsys pattern
    (see ``rigpa_knowsys.settings``).
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_GNOSIS_",
        extra="forbid",
        frozen=True,
    )

    enabled: bool = Field(
        default=True,
        description="Master enable switch for the Gnosis plugin.",
    )

    dense_model: str = Field(
        default="bge-base-en-v1.5",
        description=(
            "Dense sentence-embedding model identifier. 768-dim per "
            "ADR-036. Honoured by the live backend in Slice 4.3."
        ),
    )

    colbert_model: str = Field(
        default="colbert-v2",
        description=(
            "ColBERT token-embedding model identifier. 128-dim per "
            "ADR-036. Honoured by the live backend in Slice 4.3."
        ),
    )

    phase_4_live_model: bool = Field(
        default=False,
        description=(
            "Gate for lazy download / activation of the real fastembed "
            "+ colbert-ai backends. Slice 4.2 accepts the flag and logs "
            "a warning; live weights are wired in Slice 4.3."
        ),
    )

    mcp_port: int = Field(
        default=8012,
        description=(
            "Port reserved for the Gnosis MCP server (Slice 4.12). "
            "Chosen to avoid the Knowsys MCP port (8011)."
        ),
        ge=1,
        le=65535,
    )

    validate_cosine_threshold: float = Field(
        default=0.65,
        description=(
            "Claim-vs-evidence cosine-similarity threshold for the "
            "VALIDATE stage (Slice 4.6). Below this value a claim is "
            "flagged for corroboration; multi-source corroboration "
            "(≥2 independent domains) can still lift it. Env var: "
            "``RIGPA_PLUGIN_GNOSIS_VALIDATE_COSINE_THRESHOLD``."
        ),
        ge=-1.0,
        le=1.0,
    )

    knowsys_writeback_url: str = Field(
        default="http://localhost:8011/notes",
        description=(
            "Knowsys MCP notes endpoint (spec §4.H, ADR-027). DELIVER "
            "posts a note here on every successful research thread "
            "completion. Non-fatal on network failure or 5xx — the "
            "pipeline continues with ``knowsys_note_id=None`` and logs "
            "``knowsys_writeback_failed=True``. Env var: "
            "``RIGPA_PLUGIN_GNOSIS_KNOWSYS_WRITEBACK_URL``."
        ),
    )

    knowsys_writeback_timeout_seconds: float = Field(
        default=5.0,
        description=(
            "HTTP timeout for the Knowsys write-back call. Kept short "
            "because the call is non-fatal — blocking the caller for "
            "more than a few seconds on a degraded Knowsys defeats the "
            "purpose of the non-fatal path."
        ),
        gt=0.0,
    )

    knowsys_search_url: str = Field(
        default="http://localhost:8000/api/v1/knowsys/search",
        description=(
            "Knowsys retrieval endpoint (spec §4.D, ADR-007). The SEARCH "
            "stage's ``knowsys`` arm POSTs ``{query, top_k}`` here per "
            "sub-task query and maps the hits to ``SearchResult``s. "
            "Non-fatal on network failure, non-200, or ``degraded=true`` — "
            "the arm returns ``[]`` and the supervisor marks the source "
            "degraded. Env var: "
            "``RIGPA_PLUGIN_GNOSIS_KNOWSYS_SEARCH_URL``."
        ),
    )

    knowsys_search_timeout_seconds: float = Field(
        default=5.0,
        description=(
            "HTTP timeout for a single Knowsys search call. Kept short "
            "because the arm is non-fatal — blocking the SEARCH supervisor "
            "on a degraded Knowsys defeats the purpose of the fail-open "
            "contract."
        ),
        gt=0.0,
    )

    knowsys_search_auth_token: str | None = Field(
        default=None,
        description=(
            "Optional bearer token attached to the SEARCH arm's request "
            "to the Knowsys ``/search`` router. The live router is gated "
            "by JWT auth middleware and returns 401 without a valid "
            "``Authorization: Bearer <token>`` header. Left ``None`` on "
            "the dev path (the arm then omits the header — the deferred-"
            "auth default). Set it once the governance token issuer lands "
            "so the arm authenticates without any code change. Env var: "
            "``RIGPA_PLUGIN_GNOSIS_KNOWSYS_SEARCH_AUTH_TOKEN``."
        ),
    )

    knowsys_search_top_k: int = Field(
        default=10,
        description=(
            "``top_k`` sent to the Knowsys search endpoint per query. "
            "Bounded upstream at 100 by the router; the arm defaults to a "
            "modest fan-in so a single sub-task cannot flood SYNTHESIZE."
        ),
        ge=1,
        le=100,
    )

    qdrant_url: str = Field(
        default="http://127.0.0.1:6333",
        description=(
            "Qdrant URL used by the DELIVER claim-embedding upsert ("
            "Slice 4.10). Defaults to the kernel default so single-node "
            "development just works; production overrides via env."
        ),
    )

    qdrant_collection_name: str = Field(
        default="rigpa_gnosis",
        description=(
            "Qdrant collection that holds DELIVER-stage claim embeddings "
            "(spec §4.H seam note). Slice 4.10 upserts one point per "
            "claim keyed by ``claim_id``. Downstream Magi/Forge consumers "
            "read from this collection."
        ),
        min_length=1,
        max_length=64,
    )

    checkpoint_db_path: Path | None = Field(
        default=None,
        description=(
            "Filesystem path for the LangGraph SQLite checkpointer used by "
            "the Gnosis research pipeline (Slice 4.8, spec §4.G risk note). "
            "When ``None`` (the default), the pipeline uses an in-process "
            "``MemorySaver`` — suitable for tests and single-invocation "
            "runs. Pointing at a file (e.g. ``/var/lib/rigpa/gnosis/"
            "checkpoints.db``) enables resume-after-crash semantics between "
            "the SEARCH+SYNTHESIZE-complete and CRITIQUE stages. Env var: "
            "``RIGPA_PLUGIN_GNOSIS_CHECKPOINT_DB_PATH``."
        ),
    )
