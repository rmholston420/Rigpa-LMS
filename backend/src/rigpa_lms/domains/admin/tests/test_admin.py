"""tests/test_admin.py — Admin service unit tests."""
from __future__ import annotations

import pytest

from rigpa_lms.domains.admin.schemas import FeatureFlag, FeatureFlagUpdate
from rigpa_lms.domains.admin.service import AdminService, _FEATURE_FLAGS


@pytest.fixture
def mock_session():
    from unittest.mock import AsyncMock
    return AsyncMock()


def test_list_feature_flags(mock_session) -> None:
    svc = AdminService(mock_session)
    flags = svc.list_feature_flags()
    assert isinstance(flags, list)
    assert all(isinstance(f, FeatureFlag) for f in flags)
    assert len(flags) > 0


def test_update_feature_flag_enabled(mock_session) -> None:
    svc = AdminService(mock_session)
    # Ensure flag exists
    flag_name = "magi_deliberation"
    original = _FEATURE_FLAGS[flag_name].enabled
    update = FeatureFlagUpdate(enabled=not original)
    result = svc.update_feature_flag(flag_name, update)
    assert result is not None
    assert result.enabled == (not original)
    # Restore
    svc.update_feature_flag(flag_name, FeatureFlagUpdate(enabled=original))


def test_update_nonexistent_flag_returns_none(mock_session) -> None:
    svc = AdminService(mock_session)
    result = svc.update_feature_flag("nonexistent_flag_xyz", FeatureFlagUpdate(enabled=True))
    assert result is None
