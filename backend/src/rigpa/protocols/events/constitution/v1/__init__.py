"""Constitution domain event schemas — v1 (Phase 1)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["ConstitutionAmendedPayload"]


class ConstitutionAmendedPayload(BaseModel):
    """``constitution.amended`` — fired by governance amend-flow router (Phase 10)."""

    model_config = ConfigDict(extra="forbid")

    from_version: int = Field(ge=0)
    to_version: int = Field(ge=0)
    amended_by: str = Field(min_length=1)
    amendment_summary: str = Field(min_length=1)
    jcs_json_sha256: str = Field(
        min_length=64,
        max_length=64,
        description="SHA-256 hex digest of the canonical JCS JSON",
    )
    amended_at: datetime
