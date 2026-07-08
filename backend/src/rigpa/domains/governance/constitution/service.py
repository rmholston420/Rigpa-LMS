from __future__ import annotations

import difflib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from rigpa.domains.governance.constitution.schemas import (
    AmendChallengeOut,
    AmendRatifiedOut,
    ConstitutionDiffOut,
    ConstitutionVersionOut,
)
from rigpa.domains.governance.constitution.signing import canonicalize


@dataclass
class AmendmentChallenge:
    challenge_id: UUID
    proposed_yaml: str
    canonical_json: str
    expires_at: datetime
    status: str
    version_number: int


class ConstitutionService:
    def __init__(self, base_path: Path | None = None) -> None:
        self.base_path = base_path or Path(__file__).parent
        self.versions_path = self.base_path / "versions"
        self._challenges: dict[UUID, AmendmentChallenge] = {}

    def _artifact_path(self, name: str) -> Path:
        path = self.versions_path / name
        if not path.exists():
            raise FileNotFoundError(
                f"Constitution artifact not found: {path}. "
                f"Expected checked-in files under constitution/versions/."
            )
        return path

    def _read_version(self, version_number: int) -> ConstitutionVersionOut:
        if version_number != 1:
            raise KeyError(f"constitution version {version_number} not found")

        yaml_path = self._artifact_path("v0001.yaml")
        json_path = self._artifact_path("v0001.json")
        sig_path = self._artifact_path("v0001.sig")

        return ConstitutionVersionOut(
            version_number=1,
            parent_version_number=None,
            ratified_at=datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            ratified_by="genesis",
            yaml_content=yaml_path.read_text(encoding="utf-8"),
            json_content=json_path.read_text(encoding="utf-8"),
            sig_content=sig_path.read_text(encoding="utf-8").strip(),
            is_current=True,
            gutoe_axiom_refs=[],
            policies={},
            cedar_policies=[],
        )

    def get_current(self) -> ConstitutionVersionOut:
        return self._read_version(1)

    def list_versions(self) -> list[ConstitutionVersionOut]:
        return [self._read_version(1)]

    def get_version(self, version_number: int) -> ConstitutionVersionOut:
        return self._read_version(version_number)

    def diff_versions(self, from_version: int, to_version: int) -> ConstitutionDiffOut:
        left = self.get_version(from_version)
        right = self.get_version(to_version)
        diff = list(
            difflib.unified_diff(
                left.yaml_content.splitlines(),
                right.yaml_content.splitlines(),
                fromfile=f"v{from_version:04d}.yaml",
                tofile=f"v{to_version:04d}.yaml",
                lineterm="",
            )
        )
        return ConstitutionDiffOut(
            from_version=from_version,
            to_version=to_version,
            diff_lines=diff,
        )

    def create_amendment_challenge(self, proposed_yaml: str) -> AmendChallengeOut:
        proposed_yaml = proposed_yaml.strip()
        if not proposed_yaml:
            raise ValueError("proposed_yaml must not be blank")

        next_version = 2
        payload = {
            "proposed_version_number": next_version,
            "proposed_yaml": proposed_yaml,
        }
        canonical_json = canonicalize(payload).decode("utf-8")
        challenge_id = uuid4()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

        self._challenges[challenge_id] = AmendmentChallenge(
            challenge_id=challenge_id,
            proposed_yaml=proposed_yaml,
            canonical_json=canonical_json,
            expires_at=expires_at,
            status="pending",
            version_number=next_version,
        )

        return AmendChallengeOut(
            challenge_id=challenge_id,
            canonical_json=canonical_json,
            expires_at=expires_at,
            instructions="Sign canonical_json and POST it to /api/v1/governance/constitution/amend/{challenge_id}/sign",
        )

    def get_challenge_canonical_json(self, challenge_id: UUID) -> bytes:
        challenge = self._challenges.get(challenge_id)
        if challenge is None:
            raise KeyError(f"challenge {challenge_id} not found")
        return challenge.canonical_json.encode("utf-8")

    def ratify_amendment(
        self,
        challenge_id: UUID,
        ratified_by: str = "operator",
    ) -> AmendRatifiedOut:
        challenge = self._challenges.get(challenge_id)
        if challenge is None:
            raise KeyError(f"challenge {challenge_id} not found")

        if challenge.status != "pending":
            raise RuntimeError(f"challenge {challenge_id} already {challenge.status}")

        if challenge.expires_at < datetime.now(timezone.utc):
            challenge.status = "expired"
            raise TimeoutError(f"challenge {challenge_id} expired")

        challenge.status = "ratified"
        now = datetime.now(timezone.utc)

        return AmendRatifiedOut(
            challenge_id=challenge.challenge_id,
            version_number=challenge.version_number,
            ratified_at=now,
            ratified_by=ratified_by,
            status=challenge.status,
        )
