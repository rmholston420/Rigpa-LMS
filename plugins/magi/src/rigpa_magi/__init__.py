"""rigpa_magi — Magi council plugin for Rigpa-LMS.

Slice 5.1 ships the Protocol-conformant scaffold only: no councillor
schema, no roster, no persistence tables. Those land in Slice 5.2+.
Package cloned from ``plugins/scaffold`` per ``plugins/scaffold/README.md``.
"""

from __future__ import annotations

from rigpa_magi.plugin import MagiPlugin

__all__ = ["MagiPlugin"]
__version__ = "0.1.0"
