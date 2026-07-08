from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from rigpa.domains.governance.constitution.schemas import ConstitutionVersionOut


def test_constitution_version_out_accepts_well_formed_payload() -> None:
    payload = ConstitutionVersionOut(
        version_number=1,
        parent_version_number=None,
        ratified_at=datetime.now(timezone.utc),
        ratified_by="genesis",
        yaml_content="version: 1\n",
        json_content='{"version":1}',
        sig_content="abc123",
        is_current=True,
        gutoe_axiom_refs=[],
        policies={},
        cedar_policies=[],
    )
    assert payload.version_number == 1


def test_constitution_version_out_rejects_missing_ratified_by() -> None:
    with pytest.raises(ValidationError):
        ConstitutionVersionOut(
            version_number=1,
            parent_version_number=None,
            ratified_at=datetime.now(timezone.utc),
            ratified_by="",
            yaml_content="version: 1\n",
            json_content='{"version":1}',
            sig_content="abc123",
            is_current=True,
            gutoe_axiom_refs=[],
            policies={},
            cedar_policies=[],
        )


def test_constitution_version_out_rejects_version_zero() -> None:
    with pytest.raises(ValidationError):
        ConstitutionVersionOut(
            version_number=0,
            parent_version_number=None,
            ratified_at=datetime.now(timezone.utc),
            ratified_by="genesis",
            yaml_content="version: 1\n",
            json_content='{"version":1}',
            sig_content="abc123",
            is_current=True,
            gutoe_axiom_refs=[],
            policies={},
            cedar_policies=[],
        )


def test_constitution_version_out_rejects_non_list_cedar_policies() -> None:
    with pytest.raises(ValidationError):
        ConstitutionVersionOut(
            version_number=1,
            parent_version_number=None,
            ratified_at=datetime.now(timezone.utc),
            ratified_by="genesis",
            yaml_content="version: 1\n",
            json_content='{"version":1}',
            sig_content="abc123",
            is_current=True,
            gutoe_axiom_refs=[],
            policies={},
            cedar_policies="not-a-list",
        )
