from __future__ import annotations

import difflib
from datetime import datetime, timezone
from pathlib import Path

from rigpa.domains.governance.constitution.schemas import (
    ConstitutionDiffOut,
    ConstitutionVersionOut,
)


class ConstitutionService:
    def __init__(self, base_path: Path | None = None) -> None:
        self.base_path = base_path or Path(__file__).parent
        self.versions_path = self.base_path / "versions"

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
