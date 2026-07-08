from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConstitutionVersionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_number: int = Field(gt=0)
    parent_version_number: int | None = None
    ratified_at: datetime
    ratified_by: str = Field(min_length=1)
    yaml_content: str
    json_content: str
    sig_content: str
    is_current: bool
    gutoe_axiom_refs: list[dict] = Field(default_factory=list)
    policies: dict = Field(default_factory=dict)
    cedar_policies: list[str] = Field(default_factory=list)

    @field_validator("ratified_by")
    @classmethod
    def validate_ratified_by(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("ratified_by must not be blank")
        return value


class ConstitutionDiffOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_version: int = Field(gt=0)
    to_version: int = Field(gt=0)
    diff_lines: list[str]


class AmendSignatureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jws_signature: str = Field(min_length=1)
