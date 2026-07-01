"""rigpa_plugin_scaffold — canonical Rigpa-LMS plugin scaffold.

Copy this package to ``plugins/<name>/src/rigpa_<name>/`` and rename symbols
per ``plugins/scaffold/README.md``.
"""

from __future__ import annotations

from rigpa_plugin_scaffold.plugin import ScaffoldPlugin

__all__ = ["ScaffoldPlugin"]
__version__ = "0.1.0"
