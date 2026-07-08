from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from rigpa.db.base import Base


class ConstitutionVersion(Base):
    __tablename__ = "constitutionversions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    parent_version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    yaml_path: Mapped[str] = mapped_column(Text, nullable=False)
    json_path: Mapped[str] = mapped_column(Text, nullable=False)
    sig_path: Mapped[str] = mapped_column(Text, nullable=False)
    ratified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ratified_by: Mapped[str] = mapped_column(Text, nullable=False)
    gutoe_axiom_refs: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    policies: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    cedar_policies: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
