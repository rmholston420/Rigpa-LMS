from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa.domains.governance.constitution.models import ConstitutionAmendment
from rigpa.domains.governance.constitution.schemas import AmendChallengeOut, AmendRatifiedOut
from rigpa.domains.governance.constitution.signing import canonicalize
from rigpa.core.events.envelope import EventEnvelope
from rigpa.core.events.kernel_bus import KernelEventBus
from rigpa.core.events.schema_registry import SchemaRegistry
from rigpa.protocols.events import register_bootstrap


class AmendmentNotFoundError(KeyError):
    pass


class AmendmentExpiredError(TimeoutError):
    pass


class AmendmentConflictError(RuntimeError):
    pass


class ConstitutionAmendService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        base_path: Path | None = None,
        event_bus: KernelEventBus | None = None,
    ) -> None:
        self.session = session
        self.base_path = base_path or Path(__file__).parent
        self.versions_path = self.base_path / "versions"
        self.event_bus = event_bus

    async def _next_version_number(self) -> int:
        current = await self.session.scalar(select(func.max(ConstitutionAmendment.proposed_version_number)))
        if current is None:
            return 2
        return int(current) + 1

    async def create_amendment_challenge(self, proposed_yaml: str) -> AmendChallengeOut:
        proposed_yaml = proposed_yaml.strip()
        if not proposed_yaml:
            raise ValueError("proposed_yaml must not be blank")

        next_version = await self._next_version_number()
        payload = {
            "proposed_version_number": next_version,
            "proposed_yaml": proposed_yaml,
        }
        canonical_json = canonicalize(payload).decode("utf-8")
        challenge_id = uuid4()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

        amendment = ConstitutionAmendment(
            challenge_id=challenge_id,
            proposed_version_number=next_version,
            proposed_yaml_content=proposed_yaml,
            proposed_json_content=canonical_json,
            status="pending",
            expires_at=expires_at,
        )
        self.session.add(amendment)
        await self.session.flush()

        return AmendChallengeOut(
            challenge_id=challenge_id,
            canonical_json=canonical_json,
            expires_at=expires_at,
            instructions="Sign canonical_json and POST it to /api/v1/governance/constitution/amend/{challenge_id}/sign",
        )

    async def get_challenge_canonical_json(self, challenge_id: UUID) -> bytes:
        amendment = await self.session.scalar(
            select(ConstitutionAmendment).where(ConstitutionAmendment.challenge_id == challenge_id)
        )
        if amendment is None:
            raise AmendmentNotFoundError(f"challenge {challenge_id} not found")
        return amendment.proposed_json_content.encode("utf-8")

    async def ratify_amendment(
        self,
        challenge_id: UUID,
        *,
        jws_signature: str,
        ratified_by: str = "operator",
    ) -> AmendRatifiedOut:
        amendment = await self.session.scalar(
            select(ConstitutionAmendment).where(ConstitutionAmendment.challenge_id == challenge_id)
        )
        if amendment is None:
            raise AmendmentNotFoundError(f"challenge {challenge_id} not found")

        if amendment.status != "pending":
            raise AmendmentConflictError(f"challenge {challenge_id} already {amendment.status}")

        now = datetime.now(timezone.utc)
        expires_at = amendment.expires_at
        # Normalize both sides to naive UTC before comparison to support backends
        # that persist offset-naive datetimes (e.g., SQLite in tests).
        if expires_at.tzinfo is not None:
            expires_at_cmp = expires_at.astimezone(timezone.utc).replace(tzinfo=None)
            now_cmp = now.replace(tzinfo=None)
        else:
            expires_at_cmp = expires_at
            now_cmp = now.replace(tzinfo=None)

        if expires_at_cmp < now_cmp:
            amendment.status = "expired"
            amendment.completed_at = now
            await self.session.commit()
            raise AmendmentExpiredError(f"challenge {challenge_id} expired")

        amendment.jws_signature = jws_signature
        amendment.status = "ratified"
        amendment.completed_at = now
        await self.session.flush()

        if self.event_bus is not None:
            registry = SchemaRegistry()
            register_bootstrap(registry)
            self.event_bus._registry = registry  # align with existing bootstrap registration in tests
            envelope = EventEnvelope(
                event_type="constitution.amended",
                producer_plugin="governance",
                payload={
                    "from_version": amendment.proposed_version_number - 1,
                    "to_version": amendment.proposed_version_number,
                    "amended_by": ratified_by,
                    "amendment_summary": amendment.proposed_yaml_content.splitlines()[0][:200]
                    if amendment.proposed_yaml_content.splitlines()
                    else "constitution amended",
                    "jcs_json_sha256": hashlib.sha256(
                        amendment.proposed_json_content.encode("utf-8")
                    ).hexdigest(),
                    "amended_at": now,
                },
            )
            await self.event_bus.publish(envelope, session=self.session)

        return AmendRatifiedOut(
            challenge_id=amendment.challenge_id,
            version_number=amendment.proposed_version_number,
            ratified_at=now,
            ratified_by=ratified_by,
            status=amendment.status,
        )
