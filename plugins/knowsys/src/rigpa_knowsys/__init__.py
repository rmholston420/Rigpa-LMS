"""rigpa_knowsys — Knowsys plugin package (vault notes, three-vector retrieval).

Slice 2.1 exports the ``KnowsysPlugin`` Protocol-conformant class only.
Subsequent slices expose ``models``, ``db.register_models``, event handlers,
and the MCP server.
"""

from __future__ import annotations

from rigpa_knowsys.plugin import KnowsysPlugin

__all__ = ["KnowsysPlugin"]
__version__ = "0.1.0"
