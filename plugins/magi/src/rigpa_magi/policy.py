"""Mock governance port for the Magi council sandbox (Slice 5.3).

Mock port per reconciliation D4/Q2: no Cedar, no constitution-signing, no
real enforcement in this slice. :class:`PolicyDecision` defines the seam
that later fan-out (Slice 5.5) routes through; the real backend
(constitution-signing *or* Cedar) implements this Protocol in Slice 5.8
without changing the contract.

The port is deliberately governance-neutral: it takes the immutable
:class:`~rigpa_magi.schemas.CouncilRequest` and the audited
:class:`~rigpa_magi.sandbox.SanitisedInput` and returns a
:class:`PolicyVerdict`. The allow/deny decision lives here — the sanitiser
only strips and counts injection markers, it never rejects.
"""

from __future__ import annotations

import asyncio
import hashlib
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import structlog
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from rigpa_magi.sandbox import SanitisedInput
    from rigpa_magi.schemas import CouncilRequest

log = structlog.get_logger(__name__)

#: Repo-root ``IDENTITY.toml`` — the S5 constitutional layer (READ-ONLY). This
#: module lives at ``plugins/magi/src/rigpa_magi/policy.py`` so the repo root is
#: four parents up. Overridable via ``MagiSettings.constitution_path``
#: (env ``RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH``).
_DEFAULT_CONSTITUTION_PATH: Path = Path(__file__).resolve().parents[4] / "IDENTITY.toml"


class PolicyVerdict(BaseModel):
    """The outcome of a :class:`PolicyDecision` evaluation.

    Frozen value object so a verdict can be cached and attached to an
    audit record without risk of later mutation.
    """

    model_config = ConfigDict(frozen=True)

    allowed: bool
    reason: str = ""
    policy_version: str | None = None


@runtime_checkable
class PolicyDecision(Protocol):
    """The governance seam gating council fan-out.

    ``@runtime_checkable`` so the kernel and tests can assert structural
    conformance (``isinstance(obj, PolicyDecision)``) without importing a
    concrete backend. The real backend arrives in Slice 5.8.
    """

    async def evaluate(self, request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
        """Decide whether ``request`` may proceed given its ``sanitised`` input."""
        ...


class AllowAllPolicy:
    """In-memory mock policy that permits every request (D4/Q2).

    Ships as the default so the sandbox is exercisable end-to-end before
    real governance lands. It carries no enforcement logic — deny paths are
    proven by test doubles only until Slice 5.8.
    """

    async def evaluate(self, request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
        """Allow every request; the real allow/deny logic lands in Slice 5.8."""
        del request, sanitised
        return PolicyVerdict(allowed=True, reason="allow-all mock", policy_version="mock-0")


# ===========================================================================
# Slice 5.8 — Constitution Policy Cache (ADDITIVE; nothing above is modified)
# ===========================================================================


@dataclass(frozen=True)
class PolicySnapshot:
    """An immutable snapshot of the active constitution version + integrity.

    The phase spec models a snapshot as ``cedar_policy_text``; there is no
    Cedar in this repo (no ``cedar-policy`` dependency, no policy DSL), so that
    field is intentionally *substituted* by the constitution :attr:`version`
    plus a :attr:`jcs_json_sha256` integrity hash. That pair is sufficient for
    the Slice 5.8 seam: the council stamps the real version on every verdict
    and the hash lets a later slice detect drift. Real Cedar-style deny
    enforcement is deferred — the repo defines no deny rule-set.

    Frozen so a cached snapshot cannot be mutated after an atomic swap; readers
    that captured the old reference keep observing a complete, consistent view.
    """

    #: Constitution version (integer). Matches the ``to_version`` int carried by
    #: :class:`~rigpa.protocols.events.constitution.v1.ConstitutionAmendedPayload`.
    version: int
    #: SHA-256 hex digest binding the snapshot to the source bytes it was built
    #: from (integrity, not signing). 64 lowercase hex chars.
    jcs_json_sha256: str
    #: When this snapshot was built (tz-aware UTC).
    loaded_at: datetime


def _parse_constitution(path: Path) -> PolicySnapshot:
    """Build a :class:`PolicySnapshot` from the constitution TOML at ``path``.

    Version rule (documented, deterministic): the constitution version is the
    leading integer (major component) of ``[schema].version`` — e.g. the draft
    ``"0.1.0"`` maps to ``0``, consistent with an unratified draft being v0.
    Integrity rule: :attr:`jcs_json_sha256` is the SHA-256 hex digest of the
    raw file bytes (there is no JCS/JSON form of the TOML to canonicalise;
    hashing the bytes is deterministic and drift-sensitive).
    """
    raw_bytes = path.read_bytes()
    data = tomllib.loads(raw_bytes.decode("utf-8"))
    schema_version = str(data.get("schema", {}).get("version", "0"))
    major = schema_version.split(".", 1)[0]
    version = int(major) if major.isdigit() else 0
    digest = hashlib.sha256(raw_bytes).hexdigest()
    return PolicySnapshot(version=version, jcs_json_sha256=digest, loaded_at=datetime.now(UTC))


def _default_snapshot() -> PolicySnapshot:
    """Degraded snapshot used when the constitution file is missing (version 0)."""
    return PolicySnapshot(
        version=0,
        jcs_json_sha256="0" * 64,
        loaded_at=datetime.now(UTC),
    )


def _default_loader() -> Callable[[], Awaitable[PolicySnapshot]]:
    """Build the production loader that reads the repo-root ``IDENTITY.toml``.

    Resolves the path from :class:`~rigpa_magi.settings.MagiSettings`
    (``constitution_path`` / env ``RIGPA_PLUGIN_MAGI_CONSTITUTION_PATH``),
    falling back to the repo-root default. A missing file degrades gracefully
    to :func:`_default_snapshot` (version 0) and logs — it never crashes
    startup (the file is READ-ONLY and NEVER modified here).
    """

    async def load() -> PolicySnapshot:
        from rigpa_magi.settings import MagiSettings

        configured = MagiSettings().constitution_path
        path = Path(configured) if configured is not None else _DEFAULT_CONSTITUTION_PATH
        try:
            snapshot = _parse_constitution(path)
        except FileNotFoundError:
            log.warning("magi_constitution_missing", path=str(path), fallback_version=0)
            return _default_snapshot()
        log.info("magi_constitution_loaded", path=str(path), version=snapshot.version)
        return snapshot

    return load


class PolicyCache:
    """In-memory cache of the active :class:`PolicySnapshot` (Slice 5.8, D4).

    Held on the plugin instance (NO DB, NO ``magi_policy_cache`` table, NO
    Alembic migration this slice — persistence is deferred to Slice 5.9). The
    snapshot is loaded once at startup and atomically reloaded on the
    ``constitution.amended`` bus event.

    Atomicity: a reload builds the new snapshot fully *outside* the lock, then
    holds :attr:`_lock` only for the single reference assignment (the swap). A
    binding to an attribute is atomic in CPython, so :attr:`snapshot` reads
    lock-free and every reader observes either the whole old snapshot or the
    whole new one — never a partial. Lock-hold is a single assignment, well
    under the <200ms reload budget.
    """

    def __init__(self, loader: Callable[[], Awaitable[PolicySnapshot]] | None = None) -> None:
        """Build the cache.

        :param loader: async snapshot factory; injectable for tests. Defaults
            to the production loader that reads the repo-root ``IDENTITY.toml``.
        """
        self._loader: Callable[[], Awaitable[PolicySnapshot]] = loader or _default_loader()
        self._snapshot: PolicySnapshot | None = None
        self._lock: asyncio.Lock = asyncio.Lock()

    @property
    def snapshot(self) -> PolicySnapshot | None:
        """The current snapshot, read lock-free (reference read is atomic)."""
        return self._snapshot

    async def load(self) -> None:
        """Cold-load the initial snapshot under the lock (idempotent-safe)."""
        snapshot = await self._loader()
        async with self._lock:
            self._snapshot = snapshot

    async def reload(self, expected_version: int | None = None) -> None:
        """Rebuild the snapshot and atomically swap the reference.

        The (potentially slow) load runs *before* acquiring the lock; only the
        reference assignment is guarded, keeping concurrent readers unblocked
        and the lock-hold well under the <200ms budget. If ``expected_version``
        is supplied and disagrees with the freshly loaded version, the mismatch
        is logged but the fresh snapshot is still swapped in (the file on disk
        is authoritative).
        """
        snapshot = await self._loader()
        if expected_version is not None and snapshot.version != expected_version:
            log.warning(
                "magi_constitution_version_mismatch",
                expected=expected_version,
                loaded=snapshot.version,
            )
        async with self._lock:
            self._snapshot = snapshot

    @classmethod
    def __test_instance__(cls) -> PolicyCache:
        """Return a cache wired to a fast in-memory loader, pre-loaded (tests).

        The loader returns a fixed version-1 snapshot with no file I/O, so
        :meth:`reload` is deterministic and fast (bench harness helper).
        """

        async def _fake_loader() -> PolicySnapshot:
            return PolicySnapshot(
                version=1,
                jcs_json_sha256="1" * 64,
                loaded_at=datetime.now(UTC),
            )

        cache = cls(loader=_fake_loader)
        cache._snapshot = PolicySnapshot(
            version=1, jcs_json_sha256="1" * 64, loaded_at=datetime.now(UTC)
        )
        return cache


class ConstitutionPolicy:
    """Concrete :class:`PolicyDecision` backed by a :class:`PolicyCache` (D2/D5).

    Conforms structurally to the runtime-checkable :class:`PolicyDecision`
    Protocol without changing that contract. Allow-all semantics are preserved
    (the repo defines no deny rule-set and there is no Cedar), but the verdict
    now stamps the REAL constitution version from the cached snapshot. Real
    deny enforcement is deferred — undefined in the repo this slice.
    """

    def __init__(self, cache: PolicyCache) -> None:
        self._cache = cache

    async def evaluate(self, request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
        """Allow the request, stamping the active constitution version.

        Reads the cache lock-free. If no snapshot has loaded yet, falls back to
        version 0 with a reason noting the not-yet-loaded state.
        """
        del request, sanitised
        snapshot = self._cache.snapshot
        if snapshot is None:
            return PolicyVerdict(
                allowed=True, reason="constitution not yet loaded", policy_version="0"
            )
        return PolicyVerdict(
            allowed=True,
            reason=f"constitution v{snapshot.version} active",
            policy_version=str(snapshot.version),
        )
