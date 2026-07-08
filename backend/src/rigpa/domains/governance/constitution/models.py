from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, JSON, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from rigpa.db.base import Base

# Portable JSON type: JSON on SQLite, JSONB on Postgres
JSON_VARIANT = JSON().with_variant(JSONB, "postgresql")


class ConstitutionVersion(Base):
    __tablename__ = "constitutionversions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    parent_version_number: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    yaml_path: Mapped[str] = mapped_column(Text, nullable=False)
    json_path: Mapped[str] = mapped_column(Text, nullable=False)
    sig_path: Mapped[str] = mapped_column(Text, nullable=False)
    ratified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ratified_by: Mapped[str] = mapped_column(Text, nullable=False)

    # Every clause must cite a GUTOE axiom; stored as JSON in tests, JSONB in Postgres
    gutoe_axiom_refs: Mapped[list[dict]] = mapped_column(
        JSON_VARIANT, nullable=False, default=list
    )

    # Free-form policy section and Cedar policy bundle; kept as JSON/JSONB
    policies: Mapped[dict] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    cedar_policies: Mapped[list[str]] = mapped_column(
        JSON_VARIANT, nullable=False, default=list
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ConstitutionAmendment(Base):
    __tablename__ = "constitution_amendments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','signed','ratified','rejected','expired')",
            name="ck_constitution_amendments_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    challenge_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True, index=True, default=uuid.uuid4
    )
    proposed_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_yaml_content: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_json_content: Mapped[str] = mapped_column(Text, nullable=False)
    jws_signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    ratified_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
