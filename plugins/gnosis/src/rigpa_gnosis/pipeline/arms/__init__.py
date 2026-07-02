"""Concrete SEARCH-stage fan-out arms for the Gnosis research pipeline.

Slice 4.4 shipped the SEARCH supervisor with three hard-fail stub arms
(``open_web`` / ``knowsys`` / ``memory``) that raise
:class:`~rigpa_gnosis.pipeline.nodes.search.SearchArmNotImplementedError`.
This package holds the real arm implementations as their retrieval
surfaces come online.

Slices 4.5–4.6 made Knowsys dense retrieval live, so this package first
lands :class:`~rigpa_gnosis.pipeline.arms.knowsys_arm.KnowsysSearchArm`.
``open_web`` and ``gnosis_memory`` remain stubs (still blocked on the
open-web MCP + governance token minting and the Qdrant upsert
subscriber respectively).
"""

from __future__ import annotations

from rigpa_gnosis.pipeline.arms.knowsys_arm import KnowsysSearchArm

__all__ = ["KnowsysSearchArm"]
